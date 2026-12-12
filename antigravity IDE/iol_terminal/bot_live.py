"""El bot en la web: evalúa el plan guardado con precios de IOL y consenso actuales. Solo lectura."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import demo_account
from bot_rules import RULES, MIN_UPSIDE, buy_signal

PLAN = Path(__file__).resolve().parent / "data" / "bot_plan.json"


async def _quotes(tickers):
    client = await demo_account.mcp_client()
    await client.initialize_session()
    gate = asyncio.Semaphore(6)

    async def one(sym):
        async with gate:
            q = await client.call_tool("get_asset_quote", {"symbol": sym, "market": "BCBA", "term": "t1"})
            return sym, {"bid": (q.get("bids") or [{}])[0].get("price"),
                         "ask": (q.get("asks") or [{}])[0].get("price"),
                         "last": q["trade"]["lot_price"]["value"]}

    pairs = await asyncio.gather(*[one(t) for t in tickers], return_exceptions=True)
    return dict(p for p in pairs if isinstance(p, tuple))


async def evaluate(suggestions, public_quotes) -> dict:
    """`suggestions` es una corutina que devuelve las sugerencias de la terminal."""
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    tickers = sorted({x["ticker"] for p in plan["perfiles"].values() for x in p["posiciones"]})

    async def safe(coro, seconds):
        try:
            return await asyncio.wait_for(coro, seconds)
        except Exception:
            return None

    quotes, sugg = await asyncio.gather(
        safe(_quotes(tickers) if demo_account.is_configured() else asyncio.sleep(0, {}), 8),
        safe(suggestions, 18),
    )
    source = "IOL" if quotes else None
    if not quotes:  # sin cuenta IOL: precio público de BYMA, sin puntas
        public = await safe(public_quotes([f"{t}.BA" for t in tickers]), 8) or {}
        quotes = {t: {"bid": None, "ask": None, "last": public[f"{t}.BA"]["price"]}
                  for t in tickers if f"{t}.BA" in public}
        source = "Yahoo Finance (BYMA)" if quotes else None
    live = {i["iol_ticker"]: i for i in (sugg or {}).get("items", [])}
    for name, p in plan["perfiles"].items():
        for x in p["posiciones"]:
            q = (quotes or {}).get(x["ticker"])
            if not q:
                x["precio_actual"], x["motivo"] = None, "sin cotización en vivo; señal del plan"
                continue
            price = q["ask"] or q["last"]
            spread = (q["ask"] - q["bid"]) / q["ask"] if q["ask"] and q["bid"] else None
            consensus = live.get(x["ticker"], {}).get("consensus_label") or x["consenso"]
            x["precio_actual"] = price
            x["senal"], x["motivo"] = buy_signal(price, spread, x["objetivo_ars"], consensus, MIN_UPSIDE[name])
    plan["reglas"] = RULES
    plan["fuente_precios"] = source
    plan.pop("cartera_actual", None)
    return plan
