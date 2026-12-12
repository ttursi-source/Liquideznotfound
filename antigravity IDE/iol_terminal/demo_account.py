"""Shared read-only view of the team's simulated IOL account.

The simulated market is only reachable through the IOL MCP (the REST API returns the holder's
regular account), so this uses an OAuth refresh token obtained once with connect_demo.py.

IOL rotates that token on every use. The latest one is kept in Redis (Upstash / Vercel KV REST
API) when configured, otherwise in .demo_state.json, which only works on a long-lived host.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

import httpx

from iol_client import IOLSessionClient
from iol_mcp_client import MCP_ORIGIN, IOLMCPClient
from session_crypto import seal_payload, unseal_payload

DISPLAY_USER = "Mercado Simulado IOL"
CACHE_SECONDS = 20.0
STATE_KEY = "hackiol:demo:mcp"
ROOT = Path(__file__).resolve().parents[2]
SEED_FILE = ROOT / ".env.demo"
STATE_FILE = ROOT / ".demo_state.json"
TMP_STATE_FILE = Path(tempfile.gettempdir()) / "hackiol_demo_state.json"

# Placeholder that marks a request as belonging to the shared account. It never logs in.
SHARED = IOLSessionClient()

_cache: Dict[str, Tuple[float, Any]] = {}
_locks: Dict[int, asyncio.Lock] = {}
_mem_state: Optional[Dict[str, Any]] = None


def _seed() -> Tuple[str, str]:
    """(client_id, refresh_token) from the environment, or from .env.demo when running locally."""
    values = dict(os.environ)
    if not values.get("IOL_DEMO_REFRESH_TOKEN") and SEED_FILE.exists():
        for line in SEED_FILE.read_text(encoding="utf-8").splitlines():
            key, sep, val = line.partition("=")
            if sep:
                values[key.strip()] = val.strip()
    return values.get("IOL_DEMO_CLIENT_ID", ""), values.get("IOL_DEMO_REFRESH_TOKEN", "")


def is_configured() -> bool:
    return all(_seed())


def is_shared(rest_client: IOLSessionClient) -> bool:
    return rest_client is SHARED


def status_dict() -> Dict[str, Any]:
    return {
        "connected": True,
        "mode": "demo",
        "read_only": True,
        "user": DISPLAY_USER,
        "connected_at": None,
    }


def _redis() -> Optional[Tuple[str, str]]:
    url = os.environ.get("KV_REST_API_URL") or os.environ.get("UPSTASH_REDIS_REST_URL")
    token = os.environ.get("KV_REST_API_TOKEN") or os.environ.get("UPSTASH_REDIS_REST_TOKEN")
    return (url, token) if url and token else None


async def _redis_cmd(*command: str) -> Any:
    url, token = _redis()
    async with httpx.AsyncClient(timeout=10.0) as http:
        resp = await http.post(url, json=list(command), headers={"Authorization": f"Bearer {token}"})
    resp.raise_for_status()
    return resp.json().get("result")


async def _load_state() -> Optional[Dict[str, Any]]:
    if _redis():
        raw = await _redis_cmd("GET", STATE_KEY)
        if not raw:
            return _mem_state
        # Redis holds it encrypted.
        return unseal_payload(raw, max_age=None)
    candidates: List[Dict[str, Any]] = []
    if _mem_state:
        candidates.append(_mem_state)
    for path in (TMP_STATE_FILE, STATE_FILE):
        try:
            if path.exists():
                parsed = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(parsed, dict):
                    candidates.append(parsed)
        except Exception:
            continue
    if not candidates:
        return None
    return max(candidates, key=lambda item: float(item.get("expires_at") or 0.0))


async def _save_state(state: Dict[str, Any]) -> None:
    global _mem_state
    _mem_state = dict(state)
    if _redis():
        await _redis_cmd("SET", STATE_KEY, seal_payload(state))
        return
    serialized = json.dumps(state)
    for path in (STATE_FILE, TMP_STATE_FILE):
        try:
            path.write_text(serialized, encoding="utf-8")
            return
        except OSError:
            continue


def _lock() -> asyncio.Lock:
    """One lock per event loop: serverless runtimes may use a new loop between invocations."""
    loop_id = id(asyncio.get_running_loop())
    if loop_id not in _locks:
        _locks.clear()
        _locks[loop_id] = asyncio.Lock()
    return _locks[loop_id]


async def _access_token(rejected: str = "") -> Tuple[str, str]:
    """Return (client_id, access_token), rotating the refresh token when the access one is stale."""
    client_id, seed_token = _seed()
    seed_id = hashlib.sha256(seed_token.encode()).hexdigest()[:16]

    def usable(state: Optional[Dict[str, Any]]) -> bool:
        return bool(
            state and state.get("seed") == seed_id and state.get("access_token") != rejected
            and time.time() < state.get("expires_at", 0)
        )

    state = await _load_state()
    if usable(state):
        return client_id, state["access_token"]

    if _redis():
        # Another instance may be rotating right now; two refreshes would burn the token.
        for _ in range(40):
            if await _redis_cmd("SET", STATE_KEY + ":lock", "1", "NX", "EX", "20"):
                break
            await asyncio.sleep(0.5)
        else:
            raise RuntimeError("La cuenta simulada está ocupada. Reintentá en unos segundos.")
    try:
        state = await _load_state()
        if usable(state):
            return client_id, state["access_token"]
        same_seed = state and state.get("seed") == seed_id
        refresh_token = state["refresh_token"] if same_seed else seed_token
        async with httpx.AsyncClient(timeout=20.0) as http:
            resp = await http.post(
                f"{MCP_ORIGIN}/token",
                data={"grant_type": "refresh_token", "refresh_token": refresh_token,
                      "client_id": client_id, "resource": MCP_ORIGIN},
                headers={"Accept": "application/json"},
            )
        if resp.status_code != 200:
            raise RuntimeError("El acceso a la cuenta simulada venció. Volvé a correr connect_demo.py.")
        payload = resp.json()
        await _save_state({
            "seed": seed_id,
            "access_token": payload["access_token"],
            "refresh_token": payload.get("refresh_token") or refresh_token,
            "expires_at": time.time() + max(60.0, float(payload.get("expires_in") or 900) - 60.0),
        })
        return client_id, payload["access_token"]
    finally:
        if _redis():
            await _redis_cmd("DEL", STATE_KEY + ":lock")


async def mcp_client(rejected: str = "") -> IOLMCPClient:
    """A client holding only an access token, so it can never rotate the refresh token itself."""
    client_id, token = await _access_token(rejected)
    return IOLMCPClient.from_session(
        {"mode": "mcp", "access_token": token, "client_id": client_id, "expires_at": time.time() + 600}
    )


async def _cached(key: str, fetch: Callable[[IOLMCPClient], Awaitable[Any]]) -> Any:
    async with _lock():
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
            return hit[1]
        client = await mcp_client()
        token = client._access_token
        try:
            value = await fetch(client)
        except PermissionError:
            value = await fetch(await mcp_client(rejected=token))
        _cache[key] = (time.monotonic(), value)
        return value


def _cash_asset(currency: str, value_ars: float, native: float) -> Dict[str, Any]:
    return {
        "id": f"cash-{currency.lower()}",
        "name": f"Efectivo {currency}",
        "symbol": "$" if currency == "ARS" else "U$",
        "description": "Saldo en la cuenta",
        "category": "Liquidez",
        "units": round(native, 2),
        "unit_price": round(value_ars / native, 4) if native else 0,
        "value": round(value_ars, 2),
        "value_native": round(native, 2),
        "currency": currency,
        "daily": 0.0,
        "returns": {"1M": 0.0, "3M": 0.0, "6M": 0.0, "1A": 0.0},
    }


async def _fetch_portfolio(client: IOLMCPClient, ccl: float) -> Dict[str, Any]:
    data = await client.get_portfolio_and_balances(ccl)
    # The client swallows per-tool failures; an empty total means IOL did not answer.
    if not data.get("total_valuation") and not data.get("assets"):
        await client.call_tool("get_balance", {})
    # IOL's total includes cash, which is not a position. Add it so the page matches the account.
    cash = data.get("total_valuation", 0.0) - sum(a["value"] for a in data["assets"])
    usd = data["balances"].get("total_cash_usd") or 0.0
    usd_ars = min(usd * data.get("ccl", ccl), max(cash, 0.0))
    if usd_ars > 0:
        data["assets"].append(_cash_asset("USD", usd_ars, usd))
    if cash - usd_ars > 1:
        data["assets"].append(_cash_asset("ARS", cash - usd_ars, cash - usd_ars))
    return data


async def get_portfolio(ccl: float) -> Dict[str, Any]:
    data = await _cached("portfolio", lambda client: _fetch_portfolio(client, ccl))
    return {**data, "status": status_dict()}


async def get_operations() -> List[Dict[str, Any]]:
    return await _cached("operations", lambda client: client.get_operations())
