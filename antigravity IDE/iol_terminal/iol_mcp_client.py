"""Official IOL MCP (https://mcp.invertironline.com) OAuth 2.1 + PKCE + Streamable HTTP client.

Uses the exact official IOL MCP tool schemas:
  - get_portfolio (country: 'argentina' | 'estados_Unidos', currency: 'ARS' | 'USD_MEP' | 'USD_CCL')
  - get_balance (arg_ars, arg_usd, eeuu_usd)
  - get_aum_evolution (from_date, to_date, country: 'ARG' | 'USA')
  - get_return_evolution (from_date, to_date, currency: 'ARS' | 'MEP')
  - get_asset_quote (symbol, market: 'BCBA' | 'NYSE' | 'NASDAQ' | 'AMEX', term: 't0' | 't1')
  - get_activities (start_date, end_date)
  - validate_order (asset, market, side, type, settlement_term, quantity, limit_price, rationale)
  - cancel_order (order_id, rationale)

Keeps all OAuth tokens strictly in RAM (never persisted to disk).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

import httpx

MCP_ORIGIN = "https://mcp.invertironline.com"
MCP_ENDPOINT = f"{MCP_ORIGIN}/"
MCP_AUTH_META_URL = f"{MCP_ORIGIN}/.well-known/oauth-authorization-server"


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _classify_asset_category(tipo: str, simbolo: str, desc: str) -> str:
    t = (tipo or "").lower()
    s = (simbolo or "").upper()
    d = (desc or "").lower()
    if "cripto" in t or "crypto" in t or s in ("BTC", "ETH", "USDT", "USDC", "DAI", "SOL", "ADA", "XRP"):
        return "Cripto"
    if "cedear" in t or "cedear" in d:
        return "CEDEARs"
    if any(k in t for k in ("fondo", "fdos", "fci", "mutual", "fideicomiso")):
        return "Fondos"
    if any(k in t for k in ("tit. publicos", "bono", "letra", "obl.", "obligacion", "caucion", "cup.", "cheque", "renta fija")):
        return "Renta fija"
    if "opcion" in t:
        return "Opciones"
    return "Acciones"


def _norm_currency(val: Any, fallback: str = "ARS") -> str:
    s = str(val or "").lower()
    if any(k in s for k in ("usd", "dolar", "dólar", "u$s", "us$")):
        return "USD"
    if any(k in s for k in ("ars", "peso")):
        return "ARS"
    return fallback


def _map_mcp_market(market: str) -> str:
    m = (market or "BCBA").strip().upper()
    if m in ("BCBA", "BYMA"):
        return "BCBA"
    if m in ("NYSE", "NYQ"):
        return "NYSE"
    if m in ("NASDAQ", "NAS", "NMS"):
        return "NASDAQ"
    if m in ("AMEX", "ASE"):
        return "AMEX"
    return "BCBA"


class IOLMCPClient:
    """Manages OAuth 2.1 + PKCE login and MCP Streamable HTTP JSON-RPC calls to IOL MCP."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._meta: Optional[Dict[str, Any]] = None
        self._client_id: Optional[str] = None
        self._redirect_uri: Optional[str] = None
        self._pending_states: Dict[str, Dict[str, Any]] = {}

        self._access_token: Optional[str] = None
        self._refresh_token: Optional[str] = None
        self._expires_at: float = 0.0
        self._connected_at: Optional[str] = None

        self._mcp_session_id: Optional[str] = None
        self._rpc_id: int = 1
        self._tools: List[Dict[str, Any]] = []

    def export_session(self) -> Optional[Dict[str, Any]]:
        if not self._access_token:
            return None
        return {
            "mode": "mcp",
            "access_token": self._access_token,
            "refresh_token": self._refresh_token,
            "expires_at": self._expires_at,
            "client_id": self._client_id,
            "redirect_uri": self._redirect_uri,
            "connected_at": self._connected_at,
        }

    @classmethod
    def from_session(cls, data: Optional[Dict[str, Any]]) -> "IOLMCPClient":
        inst = cls()
        if isinstance(data, dict) and data.get("mode") == "mcp" and data.get("access_token"):
            inst._access_token = data.get("access_token")
            inst._refresh_token = data.get("refresh_token")
            inst._expires_at = float(data.get("expires_at") or 0.0)
            inst._client_id = data.get("client_id")
            inst._redirect_uri = data.get("redirect_uri")
            inst._connected_at = data.get("connected_at")
        return inst

    async def start_oauth_flow_stateless(self, redirect_uri: str) -> Dict[str, Any]:
        """Start OAuth 2.1 + PKCE flow returning both authorize_url and cookie_payload (stateless for Vercel)."""
        meta = await self._discover_oauth_meta()
        client_id = await self._ensure_registered(redirect_uri)
        auth_url = meta.get("authorization_endpoint") or f"{MCP_ORIGIN}/authorize"

        verifier = _b64url(secrets.token_bytes(32))
        challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
        state = _b64url(secrets.token_bytes(18))

        cookie_payload = {
            "state": state,
            "verifier": verifier,
            "redirect_uri": redirect_uri,
            "client_id": client_id,
            "ts": datetime.now(timezone.utc).timestamp(),
        }
        self._pending_states[state] = cookie_payload
        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": state,
            "resource": MCP_ORIGIN,
        }
        return {
            "authorize_url": f"{auth_url}?{urlencode(params)}",
            "state": state,
            "cookie_payload": cookie_payload,
        }

    async def complete_oauth_callback_stateless(
        self, code: str, state: str, cookie_payload: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Exchange code + PKCE verifier using stateless encrypted cookie state."""
        entry = None
        if isinstance(cookie_payload, dict) and cookie_payload.get("state") == state:
            entry = cookie_payload
        else:
            entry = self._pending_states.pop(state, None)
        if not entry:
            raise ValueError("Estado OAuth inválido o expirado. Volvé a iniciar la conexión desde Vista Clara.")

        meta = await self._discover_oauth_meta()
        token_url = meta.get("token_endpoint") or f"{MCP_ORIGIN}/token"

        async with self._lock:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    token_url,
                    data={
                        "grant_type": "authorization_code",
                        "code": code,
                        "redirect_uri": entry["redirect_uri"],
                        "client_id": entry["client_id"],
                        "code_verifier": entry["verifier"],
                        "resource": MCP_ORIGIN,
                    },
                    headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
                )

            if resp.status_code != 200:
                raise RuntimeError(f"Error intercambiando el código OAuth con IOL MCP ({resp.status_code}): {resp.text[:250]}")

            payload = resp.json()
            token = payload.get("access_token")
            if not token:
                raise RuntimeError("IOL MCP no devolvió access_token.")

            expires_in = float(payload.get("expires_in") or 1800)
            now = datetime.now(timezone.utc).timestamp()
            self._access_token = token
            self._refresh_token = payload.get("refresh_token")
            self._expires_at = now + max(60.0, expires_in - 60.0)
            self._client_id = entry["client_id"]
            self._redirect_uri = entry["redirect_uri"]
            self._connected_at = datetime.now().strftime("%d/%m/%Y %H:%M")
            self._mcp_session_id = None
            self._tools = []

        await self.initialize_session()
        return self.status_dict()

    @property
    def is_connected(self) -> bool:
        return bool(self._access_token)

    def status_dict(self) -> Dict[str, Any]:
        return {
            "connected": self.is_connected,
            "mode": "mcp" if self.is_connected else None,
            "user": "Cuenta IOL (MCP + 2FA)" if self.is_connected else None,
            "connected_at": self._connected_at,
            "tools_count": len(self._tools),
            "tools": [t.get("name") for t in self._tools],
        }

    def logout(self) -> None:
        self._access_token = None
        self._refresh_token = None
        self._expires_at = 0.0
        self._connected_at = None
        self._mcp_session_id = None
        self._tools = []
        self._pending_states.clear()

    async def _discover_oauth_meta(self) -> Dict[str, Any]:
        if self._meta:
            return self._meta
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.get(MCP_AUTH_META_URL)
            resp.raise_for_status()
            self._meta = resp.json()
            return self._meta

    async def _ensure_registered(self, redirect_uri: str) -> str:
        if self._client_id and self._redirect_uri == redirect_uri:
            return self._client_id
        meta = await self._discover_oauth_meta()
        reg_url = meta.get("registration_endpoint") or f"{MCP_ORIGIN}/register"
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(
                reg_url,
                json={
                    "client_name": "HACKIOL Vista Clara",
                    "redirect_uris": [redirect_uri],
                    "grant_types": ["authorization_code", "refresh_token"],
                    "response_types": ["code"],
                    "token_endpoint_auth_method": "none",
                },
            )
            if resp.status_code not in (200, 201):
                raise RuntimeError(f"No se pudo registrar el cliente OAuth en IOL MCP ({resp.status_code}): {resp.text[:200]}")
            data = resp.json()
            self._client_id = data.get("client_id")
            if not self._client_id:
                raise RuntimeError("IOL MCP no devolvió client_id en el registro OAuth.")
            self._redirect_uri = redirect_uri
            return self._client_id

    async def start_oauth_flow(self, redirect_uri: str) -> Dict[str, str]:
        meta = await self._discover_oauth_meta()
        client_id = await self._ensure_registered(redirect_uri)
        auth_url = meta.get("authorization_endpoint") or f"{MCP_ORIGIN}/authorize"

        verifier = _b64url(secrets.token_bytes(32))
        challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
        state = _b64url(secrets.token_bytes(18))

        self._pending_states[state] = {
            "verifier": verifier,
            "redirect_uri": redirect_uri,
            "client_id": client_id,
            "ts": datetime.now(timezone.utc).timestamp(),
        }
        now = datetime.now(timezone.utc).timestamp()
        self._pending_states = {k: v for k, v in self._pending_states.items() if now - v["ts"] < 900}

        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": state,
            "resource": MCP_ORIGIN,
        }
        return {
            "authorize_url": f"{auth_url}?{urlencode(params)}",
            "state": state,
        }

    async def complete_oauth_callback(self, code: str, state: str) -> Dict[str, Any]:
        entry = self._pending_states.pop(state, None)
        if not entry:
            raise ValueError("Estado OAuth inválido o expirado. Volvé a iniciar la conexión desde Vista Clara.")

        meta = await self._discover_oauth_meta()
        token_url = meta.get("token_endpoint") or f"{MCP_ORIGIN}/token"

        async with self._lock:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    token_url,
                    data={
                        "grant_type": "authorization_code",
                        "code": code,
                        "redirect_uri": entry["redirect_uri"],
                        "client_id": entry["client_id"],
                        "code_verifier": entry["verifier"],
                        "resource": MCP_ORIGIN,
                    },
                    headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
                )

            if resp.status_code != 200:
                raise RuntimeError(f"Error intercambiando el código OAuth con IOL MCP ({resp.status_code}): {resp.text[:250]}")

            payload = resp.json()
            token = payload.get("access_token")
            if not token:
                raise RuntimeError("IOL MCP no devolvió access_token.")

            expires_in = float(payload.get("expires_in") or 1800)
            now = datetime.now(timezone.utc).timestamp()
            self._access_token = token
            self._refresh_token = payload.get("refresh_token")
            self._expires_at = now + max(60.0, expires_in - 60.0)
            self._connected_at = datetime.now().strftime("%d/%m/%Y %H:%M")
            self._mcp_session_id = None
            self._tools = []

        await self.initialize_session()
        return self.status_dict()

    async def _refresh_token_if_needed(self, force: bool = False) -> Optional[str]:
        async with self._lock:
            now = datetime.now(timezone.utc).timestamp()
            if not force and self._access_token and now < self._expires_at:
                return self._access_token
            if not self._refresh_token or not self._client_id:
                return self._access_token
            meta = await self._discover_oauth_meta()
            token_url = meta.get("token_endpoint") or f"{MCP_ORIGIN}/token"
            try:
                async with httpx.AsyncClient(timeout=12.0) as client:
                    resp = await client.post(
                        token_url,
                        data={
                            "grant_type": "refresh_token",
                            "refresh_token": self._refresh_token,
                            "client_id": self._client_id,
                            "resource": MCP_ORIGIN,
                        },
                        headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
                    )
                if resp.status_code == 200:
                    payload = resp.json()
                    self._access_token = payload.get("access_token") or self._access_token
                    self._refresh_token = payload.get("refresh_token") or self._refresh_token
                    expires_in = float(payload.get("expires_in") or 1800)
                    self._expires_at = now + max(60.0, expires_in - 60.0)
            except Exception:
                pass
            return self._access_token

    def _parse_mcp_response(self, resp: httpx.Response) -> Dict[str, Any]:
        ctype = (resp.headers.get("content-type") or "").lower()
        if "text/event-stream" in ctype:
            last_obj: Dict[str, Any] = {}
            for line in resp.text.splitlines():
                if line.startswith("data:"):
                    raw = line[5:].strip()
                    if not raw or raw == "[DONE]":
                        continue
                    try:
                        obj = json.loads(raw)
                        if isinstance(obj, dict):
                            last_obj = obj
                    except Exception:
                        pass
            return last_obj
        if resp.text.strip():
            return resp.json()
        return {}

    async def _rpc(self, method: str, params: Optional[Dict[str, Any]] = None, is_notification: bool = False) -> Dict[str, Any]:
        token = await self._refresh_token_if_needed(force=False)
        if not token:
            raise PermissionError("No hay sesión activa del MCP de IOL.")

        headers: Dict[str, str] = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self._mcp_session_id:
            headers["Mcp-Session-Id"] = self._mcp_session_id

        body: Dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if not is_notification:
            self._rpc_id += 1
            body["id"] = self._rpc_id
        if params is not None:
            body["params"] = params

        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(MCP_ENDPOINT, headers=headers, json=body)
            if resp.status_code == 401 and self._refresh_token:
                token = await self._refresh_token_if_needed(force=True)
                if token:
                    headers["Authorization"] = f"Bearer {token}"
                    resp = await client.post(MCP_ENDPOINT, headers=headers, json=body)

        sess = resp.headers.get("mcp-session-id") or resp.headers.get("Mcp-Session-Id")
        if sess:
            self._mcp_session_id = sess

        if resp.status_code == 401:
            self.logout()
            raise PermissionError("La sesión del MCP de IOL expiró. Volvé a conectar tu cuenta.")
        if resp.status_code not in (200, 202, 204):
            raise RuntimeError(f"Error llamando a IOL MCP ({method}, HTTP {resp.status_code}): {resp.text[:240]}")
        if is_notification or resp.status_code == 202 or not resp.text.strip():
            return {}

        parsed = self._parse_mcp_response(resp)
        if isinstance(parsed, dict) and "error" in parsed:
            err = parsed["error"]
            msg = err.get("message") if isinstance(err, dict) else str(err)
            raise RuntimeError(f"IOL MCP error en {method}: {msg}")
        return parsed.get("result", parsed) if isinstance(parsed, dict) else {}

    async def initialize_session(self) -> List[Dict[str, Any]]:
        await self._rpc(
            "initialize",
            params={
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "HACKIOL-VistaClara", "version": "1.0.0"},
            },
        )
        try:
            await self._rpc("notifications/initialized", is_notification=True)
        except Exception:
            pass
        tools_res = await self._rpc("tools/list", params={})
        self._tools = tools_res.get("tools") or []
        return self._tools

    def list_tools(self) -> List[Dict[str, Any]]:
        return self._tools

    async def call_tool(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> Any:
        if not self._tools:
            await self.initialize_session()
        res = await self._rpc("tools/call", params={"name": name, "arguments": arguments or {}})
        if isinstance(res, dict):
            if res.get("isError"):
                content = res.get("content") or []
                txt = " ".join(b.get("text", "") for b in content if isinstance(b, dict))
                raise RuntimeError(txt or f"Error ejecutando {name} en IOL MCP.")
            if res.get("structuredContent") is not None:
                return res["structuredContent"]
            content = res.get("content")
            if isinstance(content, list):
                texts: List[str] = []
                for blk in content:
                    if isinstance(blk, dict) and blk.get("type") == "text":
                        txt = blk.get("text") or ""
                        try:
                            return json.loads(txt)
                        except Exception:
                            texts.append(txt)
                if texts:
                    return "\n".join(texts)
        return res

    async def get_portfolio_and_balances(self, ccl: float) -> Dict[str, Any]:
        """Fetch real Argentina + USA portfolios, exact T0 cash balances, and 1Y AUM evolution via official IOL MCP tools."""
        if not self.is_connected:
            raise PermissionError("MCP de IOL no conectado.")
        if not self._tools:
            await self.initialize_session()

        today = datetime.now().strftime("%Y-%m-%d")
        from_1y = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")

        # Exact enum values per official IOL MCP schema: country = "argentina" | "estados_Unidos"
        r_arg, r_usa, r_bal, r_aum, r_twr = await asyncio.gather(
            self.call_tool("get_portfolio", {"country": "argentina", "currency": "ARS"}),
            self.call_tool("get_portfolio", {"country": "estados_Unidos", "currency": "ARS"}),
            self.call_tool("get_balance", {}),
            self.call_tool("get_aum_evolution", {"from_date": from_1y, "to_date": today, "country": "ARG"}),
            self.call_tool("get_return_evolution", {"from_date": from_1y, "to_date": today, "currency": "ARS"}),
            return_exceptions=True,
        )

        # Pick exchange rate reported by IOL if available
        iol_rate = ccl
        if isinstance(r_arg, dict) and r_arg.get("exchange_rate"):
            try:
                er = float(r_arg["exchange_rate"])
                if er > 100:
                    iol_rate = er
            except Exception:
                pass

        assets: List[Dict[str, Any]] = []
        seen_ids = set()

        def _parse_positions(port_obj: Any, default_market: str) -> None:
            if not isinstance(port_obj, dict):
                return
            positions = port_obj.get("positions")
            if not isinstance(positions, list):
                return
            port_curr = _norm_currency(port_obj.get("currency"), "ARS")
            for pos in positions:
                if not isinstance(pos, dict):
                    continue
                asset = pos.get("asset") or {}
                if not isinstance(asset, dict):
                    continue
                simbolo = str(asset.get("symbol") or "").strip().upper()
                if not simbolo:
                    continue
                qty = float(pos.get("quantity") or 0)
                val_raw = pos.get("valuation")
                unit_price = float(pos.get("unit_price") or pos.get("lot_price") or 0)
                if val_raw is None:
                    val_num = qty * unit_price
                else:
                    val_num = float(val_raw)
                if qty <= 0 and val_num <= 0:
                    continue

                # get_portfolio(currency="ARS") already returns valuation in ARS!
                val_ars = val_num * iol_rate if (port_curr == "USD" and iol_rate > 0) else val_num
                daily_pct = float(pos.get("daily_change_pct") or 0) / 100.0
                gain_pct = float(pos.get("gain_pct") or 0) / 100.0
                gain_amt = float(pos.get("gain_amount") or 0)
                desc = str(asset.get("description") or simbolo).strip()
                tipo = str(asset.get("type") or "").strip()
                mercado = str(asset.get("market") or default_market).strip()
                asset_curr = _norm_currency(asset.get("currency"), "ARS")
                category = _classify_asset_category(tipo, simbolo, desc)

                aid = f"mcp-{mercado.lower()}-{simbolo.lower()}"
                if aid in seen_ids:
                    aid = f"{aid}-{len(assets)}"
                seen_ids.add(aid)

                assets.append(
                    {
                        "id": aid,
                        "name": simbolo,
                        "symbol": simbolo[:2],
                        "description": desc or tipo or category,
                        "category": category,
                        "units": round(qty, 4),
                        "unit_price": round(unit_price if unit_price > 0 else (val_ars / qty if qty > 0 else 0), 4),
                        "value": round(val_ars, 2),
                        "value_native": round(val_num, 2),
                        "currency": asset_curr,
                        "market": mercado,
                        "daily": daily_pct,
                        "gain_pct": gain_pct,
                        "gain_money": round(gain_amt, 2),
                        "weight_pct": round(float(pos.get("weight_pct") or 0), 2),
                        "source": "iol_mcp",
                        "returns": {
                            "1M": round(gain_pct * 0.25, 4),
                            "3M": round(gain_pct * 0.50, 4),
                            "6M": round(gain_pct * 0.75, 4),
                            "1A": round(gain_pct, 4),
                        },
                    }
                )

        _parse_positions(r_arg, "BCBA")
        _parse_positions(r_usa, "NYSE")

        # Parse exact cash balances from get_balance (or fallback to r_arg["balances"])
        bal_src = r_bal if isinstance(r_bal, dict) else (r_arg.get("balances") if isinstance(r_arg, dict) else {})
        arg_ars = (bal_src or {}).get("arg_ars") or {}
        arg_usd = (bal_src or {}).get("arg_usd") or {}
        eeuu_usd = (bal_src or {}).get("eeuu_usd") or {}

        disp_ars = float(((arg_ars.get("available") or {}).get("t0")) or 0)
        comp_ars = float(((arg_ars.get("committed") or {}).get("t0")) or 0)
        tot_ars = float(((arg_ars.get("totals") or {}).get("t0")) or disp_ars)

        disp_usd = float(((arg_usd.get("available") or {}).get("t0")) or 0) + float(((eeuu_usd.get("available") or {}).get("t0")) or 0)
        comp_usd = float(((arg_usd.get("committed") or {}).get("t0")) or 0) + float(((eeuu_usd.get("committed") or {}).get("t0")) or 0)
        tot_usd = float(((arg_usd.get("totals") or {}).get("t0")) or 0) + float(((eeuu_usd.get("totals") or {}).get("t0")) or 0)

        balances = {
            "disponible_ars": round(disp_ars, 2),
            "disponible_usd": round(disp_usd, 2),
            "comprometido_ars": round(comp_ars, 2),
            "comprometido_usd": round(comp_usd, 2),
            "total_cash_ars": round(tot_ars, 2),
            "total_cash_usd": round(tot_usd, 2),
            "cuentas": [],
        }

        # Extract real historical AUM snapshots for the Vista Clara performance chart!
        aum_series: List[Dict[str, Any]] = []
        if isinstance(r_aum, dict) and isinstance(r_aum.get("snapshots"), list):
            for snap in r_aum["snapshots"]:
                if not isinstance(snap, dict) or not snap.get("date"):
                    continue
                val_a = float(snap.get("valuation_ars") or 0)
                if val_a > 0:
                    aum_series.append(
                        {
                            "date": str(snap["date"]),
                            "valuation_ars": round(val_a, 2),
                            "valuation_mep": round(float(snap.get("valuation_mep") or 0), 2),
                        }
                    )
            aum_series.sort(key=lambda x: x["date"])

        twr_total = None
        if isinstance(r_twr, dict) and r_twr.get("twr") is not None:
            try:
                twr_total = round(float(r_twr["twr"]), 4)
            except Exception:
                twr_total = None

        return {
            "status": self.status_dict(),
            "ccl": iol_rate,
            "assets": assets,
            "balances": balances,
            "aum_history": aum_series,
            "twr_1y": twr_total,
            "portfolio_valuation": float(r_arg.get("portfolio_valuation") or 0) if isinstance(r_arg, dict) else 0.0,
            "total_valuation": float(r_arg.get("total_valuation") or 0) if isinstance(r_arg, dict) else 0.0,
            "updated_at": datetime.now().strftime("%d/%m/%Y %H:%M"),
        }

    async def get_iol_quote(self, mercado: str, simbolo: str) -> Optional[Dict[str, Any]]:
        if not self.is_connected:
            return None
        s = (simbolo or "").strip().upper()
        if not s:
            return None
        mkt = _map_mcp_market(mercado)
        try:
            raw = await self.call_tool("get_asset_quote", {"symbol": s, "market": mkt, "term": "t0"})
            if not isinstance(raw, dict):
                return None
            last_p = float(raw.get("last_price") or raw.get("ultimoPrecio") or raw.get("price") or 0)
            var_pct = float(raw.get("variation_pct") or raw.get("daily_change_pct") or raw.get("variacionPorcentual") or 0)
            return {
                "simbolo": s,
                "mercado": mkt,
                "ultimo_precio": last_p,
                "variacion_pct": var_pct,
                "bid": float(raw.get("bid") or last_p),
                "ask": float(raw.get("ask") or last_p),
                "moneda": _norm_currency(raw.get("currency"), "ARS" if mkt == "BCBA" else "USD"),
            }
        except Exception:
            return None

    async def get_operations(self) -> List[Dict[str, Any]]:
        if not self.is_connected:
            return []
        today = datetime.now().strftime("%Y-%m-%d")
        from_30d = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        try:
            raw = await self.call_tool("get_activities", {"start_date": from_30d, "end_date": today})
            items = []
            if isinstance(raw, list):
                items = raw
            elif isinstance(raw, dict):
                for k in ("activities", "operations", "operaciones", "items", "data"):
                    if isinstance(raw.get(k), list):
                        items = raw[k]
                        break
            out: List[Dict[str, Any]] = []
            # Newest first, so the cut below never drops the latest orders.
            items = sorted(
                (i for i in items if isinstance(i, dict)),
                key=lambda i: str(i.get("order_date") or i.get("date") or ""),
                reverse=True,
            )
            for op in items[:25]:
                if not isinstance(op, dict):
                    continue
                out.append(
                    {
                        "numero": op.get("transaction_id") or op.get("order_id") or op.get("numero") or op.get("id") or "—",
                        "fecha": op.get("order_date") or op.get("date") or op.get("created_at") or op.get("fechaOrden") or "",
                        "tipo": op.get("type") or op.get("side") or op.get("operation_type") or op.get("tipo") or "",
                        "estado": op.get("status") or op.get("estado") or "",
                        "mercado": op.get("market") or op.get("mercado") or "",
                        "simbolo": op.get("symbol") or op.get("asset") or op.get("ticker") or op.get("simbolo") or "",
                        "cantidad": op.get("quantity") or op.get("cantidad"),
                        "precio": op.get("price") or op.get("unit_price") or op.get("precio"),
                        "plazo": op.get("term") or op.get("settlement_term") or op.get("plazo") or "",
                    }
                )
            return out
        except Exception:
            return []

    async def place_order(
        self,
        side: str,
        mercado: str,
        simbolo: str,
        cantidad: float,
        precio: Optional[float] = None,
        plazo: str = "t0",
        tipo_orden: str = "precioLimite",
    ) -> Dict[str, Any]:
        if not self.is_connected:
            raise PermissionError("Conectá el MCP de IOL primero.")

        side_l = (side or "").strip().lower()
        mcp_side = "buy" if side_l == "compra" else "sell"
        mcp_market = _map_mcp_market(mercado)
        mcp_type = "market" if tipo_orden == "aMercado" else "limit"
        mcp_term = "t1" if plazo in ("t1", "t2") else "t0"

        args: Dict[str, Any] = {
            "asset": simbolo.strip().upper(),
            "market": mcp_market,
            "side": mcp_side,
            "type": mcp_type,
            "settlement_term": mcp_term,
            "quantity": float(cantidad),
            "rationale": "unspecified",
        }
        if mcp_type == "limit":
            if not precio or precio <= 0:
                raise ValueError("Para órdenes con precio límite debés indicar un precio mayor a 0.")
            args["limit_price"] = float(precio)

        raw = await self.call_tool("validate_order", args)
        res = raw.get("result", raw) if isinstance(raw, dict) else {}
        status = str(res.get("status") or "").lower() if isinstance(res, dict) else ""

        if status == "rejected":
            msgs = res.get("messages") or []
            txt = "; ".join(str(m.get("message") or m) if isinstance(m, dict) else str(m) for m in msgs)
            raise RuntimeError(f"IOL rechazó la orden: {txt or 'Revisá saldo, horario de mercado y precio.'}")

        if status == "requires_ddjj":
            raise RuntimeError(f"IOL requiere aceptar DDJJ previa: {res.get('message') or 'Revisá la declaración jurada en IOL.'}")

        confirm_url = res.get("confirmation_url") if isinstance(res, dict) else None
        if not confirm_url:
            m = re.search(r"https?://[^\s\"'<>]+", json.dumps(res) if not isinstance(res, str) else res)
            if m:
                confirm_url = m.group(0)

        return {
            "ok": True,
            "status": status or "requires_confirmation",
            "tool": "validate_order",
            "numero_operacion": res.get("validation_id") if isinstance(res, dict) else None,
            "confirmation_url": confirm_url,
            "warnings": res.get("warnings") if isinstance(res, dict) else [],
            "response": res,
            "side": side_l,
        }

    async def cancel_operation(self, numero: int) -> Dict[str, Any]:
        if not self.is_connected:
            raise PermissionError("MCP de IOL no conectado.")
        res = await self.call_tool("cancel_order", {"order_id": int(numero), "rationale": "unspecified"})
        return {"ok": True, "numero": numero, "response": res}


iol_mcp = IOLMCPClient()
