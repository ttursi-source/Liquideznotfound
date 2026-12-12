"""Bot de carteras de largo plazo sobre las sugerencias de la terminal. Solo plan: nunca envía órdenes.

    python suggestion_bot.py                 arma las carteras de riesgo bajo, medio y alto
    python suggestion_bot.py --revisar       aplica las reglas de venta al último plan
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
import numpy as np
import pandas as pd
import quantstats as qs

from bot_rules import BUY, RULES, sell_signal
from iol_readonly import connect
from quant_analytics import _compute_ghostfolio_health, _fetch_yf_daily_closes

HERE = Path(__file__).resolve().parent
PLAN = HERE / "data" / "bot_plan.json"
REPORT = HERE.parents[1] / "docs" / "bot_carteras.md"
MIN_WEIGHT = 0.03
MAX_SPREAD = 0.01

PROFILES = {
    "bajo": dict(min_analysts=10, max_dd=35, min_upside=3, cap=0.12, min_n=10, sector=0.25, arg=0.10,
                 vol_q=0.33, cash=0.20, corr=0.35, stop=0.15),
    "medio": dict(min_analysts=5, max_dd=100, min_upside=10, cap=0.15, min_n=8, sector=0.30, arg=0.25,
                  vol_q=0.50, cash=0.10, corr=0.45, stop=0.25),
    "alto": dict(min_analysts=0, max_dd=100, min_upside=3, cap=0.20, min_n=6, sector=0.35, arg=0.40,
                 vol_q=None, cash=0.05, corr=0.55, stop=0.35),
}



async def load_suggestions(url: str) -> dict:
    async with httpx.AsyncClient(timeout=150) as http:
        r = await http.get(f"{url}/api/iol/suggestions", params={"min_drawdown": 0})
    r.raise_for_status()
    return r.json()


async def load_market(client, tickers):
    """Cierres diarios en ARS (2 años) y puntas de BCBA para cada ticker."""
    gate = asyncio.Semaphore(5)
    today = date.today()

    async def one(sym):
        async with gate:
            try:
                h = await client.call_tool("get_price_history", {
                    "symbol": sym, "market": "BCBA",
                    "from_date": str(today - timedelta(days=730)), "to_date": str(today)})
                q = await client.call_tool("get_asset_quote", {"symbol": sym, "market": "BCBA", "term": "t1"})
                bars = h.get("bars") or []
                closes = pd.Series([b["close"] for b in bars],
                                   index=pd.to_datetime([b["date"] for b in bars]), dtype=float)
                closes = closes[closes > 0]
                closes = closes[~closes.index.duplicated(keep="last")].sort_index()
                bid = (q.get("bids") or [{}])[0].get("price")
                ask = (q.get("asks") or [{}])[0].get("price")
                return sym, closes, {"last": q["trade"]["lot_price"]["value"], "bid": bid, "ask": ask}
            except Exception as exc:  # un ticker sin datos no frena al resto
                print(f"  sin datos de {sym}: {str(exc)[:100]}")
                return sym, pd.Series(dtype=float), None

    out = await asyncio.gather(*[one(t) for t in tickers])
    return {s: c for s, c, _ in out}, {s: q for s, _, q in out}


def metrics(rets: pd.Series, rf_annual: float, bench: pd.Series | None = None) -> dict:
    m = {
        "sortino": float(qs.stats.sortino(rets, rf=rf_annual)),
        "sharpe": float(qs.stats.sharpe(rets, rf=rf_annual)),
        "max_drawdown_pct": float(qs.stats.max_drawdown(rets)) * 100,
        "annual_volatility_pct": float(qs.stats.volatility(rets)) * 100,
        "total_return_pct": float((1 + rets).prod() - 1) * 100,
        "cagr_pct": float((1 + rets).prod() ** (252 / len(rets)) - 1) * 100,
    }
    if bench is not None:
        m["benchmark_return_pct"] = float((1 + bench).prod() - 1) * 100
    return {k: round(v, 2) for k, v in m.items()}


def optimize(rets: pd.DataFrame, meta: dict, p: dict, rf_daily: float, samples=30000, seed=7):
    """Cartera de máximo Sortino (semidesviación bajo caución) que cumple los límites del perfil."""
    rng = np.random.default_rng(seed)
    R = rets.to_numpy()
    T, N = R.shape
    invested = 1 - p["cash"]
    sectors = sorted({meta[s]["sector"] for s in rets.columns})
    S = np.array([[meta[s]["sector"] == x for s in rets.columns] for x in sectors], dtype=float)
    arg = np.array([meta[s]["category"] == "ARG" for s in rets.columns], dtype=float)
    cov = np.cov(R.T) * 252
    corr = np.corrcoef(R.T)
    ind_vol = R.std(axis=0, ddof=1) * math.sqrt(252)
    vol_cap = float(np.quantile(ind_vol, p["vol_q"])) if p["vol_q"] else np.inf

    def score(W, corr_cap, v_cap):
        held = W > 1e-9
        ok = held.sum(1) >= p["min_n"]
        ok &= W.max(1) <= p["cap"] + 1e-9
        ok &= np.where(held, W, 1).min(1) >= MIN_WEIGHT - 1e-9
        ok &= (W @ S.T).max(1) <= p["sector"] + 1e-9
        ok &= W @ arg <= p["arg"] + 1e-9
        ok &= np.sqrt(np.einsum("ij,jk,ik->i", W, cov, W)) <= v_cap
        sq = (W ** 2).sum(1)
        ok &= (np.einsum("ij,jk,ik->i", W, corr, W) - sq) / (W.sum(1) ** 2 - sq + 1e-12) <= corr_cap
        excess = W @ R.T + p["cash"] * rf_daily - rf_daily
        down = np.sqrt((np.minimum(excess, 0) ** 2).mean(1))
        return np.where(ok, excess.mean(1) / (down + 1e-12) * math.sqrt(252), -np.inf)

    def random_batch(m):
        W = np.zeros((m, N))
        for i in range(m):
            k = rng.integers(p["min_n"], min(p["min_n"] + 6, N) + 1)
            idx = rng.choice(N, k, replace=False)
            W[i, idx] = rng.dirichlet(np.full(k, 4.0)) * invested
        return W

    for relax in range(5):
        corr_cap, v_cap = p["corr"] + 0.1 * relax, vol_cap + 0.05 * relax
        best, best_s = None, -np.inf
        for _ in range(samples // 5000):
            W = random_batch(5000)
            s = score(W, corr_cap, v_cap)
            if s.max() > best_s:
                best, best_s = W[s.argmax()].copy(), float(s.max())
        if best is None:
            continue
        for _ in range(300):  # refinamiento: mover peso entre dos activos
            W = np.repeat(best[None, :], 400, axis=0)
            rows = np.arange(400)
            src = rng.choice(np.flatnonzero(best > 0), 400)
            dst = rng.integers(0, N, 400)
            amt = np.where(rng.random(400) < 0.2, W[rows, src], np.minimum(rng.random(400) * 0.03, W[rows, src]))
            W[rows, src] -= amt
            W[rows, dst] += amt
            W[W < 1e-9] = 0
            s = score(W, corr_cap, v_cap)
            if s.max() > best_s + 1e-6:
                best, best_s = W[s.argmax()].copy(), float(s.max())
        weights = {sym: float(w) for sym, w in zip(rets.columns, best) if w > 0}
        return weights, {"corr_max": round(corr_cap, 2), "relajado": relax}
    raise RuntimeError("Ninguna cartera cumple los límites")


def candidates(items, p, available):
    """Filtra las sugerencias; si no alcanzan para diversificar, amplía la caída máxima permitida."""
    max_dd = p["max_dd"]
    while True:
        out = [i for i in items
               if i["iol_ticker"] in available and i["consensus_label"] in BUY
               and i["analyst_count"] >= p["min_analysts"]
               and (i["upside_target_pct"] or 0) >= p["min_upside"]
               and abs(i["drawdown_52w_pct"]) <= max_dd]
        if len(out) >= p["min_n"] + 4 or max_dd >= 100:
            return out, max_dd
        max_dd += 5


def health(holdings, m):
    return _compute_ghostfolio_health(holdings, m)


def series(weights, cash, rets, rf_daily):
    return (rets[list(weights)] * pd.Series(weights)).sum(axis=1) + cash * rf_daily


async def build(url: str) -> None:
    sugg = await load_suggestions(url)
    items = sugg["items"]
    meta = {i["iol_ticker"]: i for i in items}
    print(f"{len(items)} sugerencias ({sugg['updated_at']})")

    client = await connect()
    await client.initialize_session()
    today = str(date.today())
    orders = lambda r: len(r.get("movements") or [])
    before = orders(await client.call_tool("get_activities", {"start_date": today, "end_date": today}))
    rates = (await client.call_tool("get_caucion_rates", {}))
    rates = rates.get("result", rates) if isinstance(rates, dict) else rates
    tna = min(rates, key=lambda r: r["days"])["rate"] / 100
    rf_daily = (1 + tna / 365) ** (365 / 252) - 1
    rf_annual = (1 + rf_daily) ** 252 - 1

    closes, quotes = await load_market(client, list(dict.fromkeys([*meta, "SPY"])))
    account = await client.get_portfolio_and_balances(sugg["ccl"])
    after = orders(await client.call_tool("get_activities", {"start_date": today, "end_date": today}))

    calendar = closes["SPY"].index
    frame, excluded = {}, []
    for sym in meta:
        c = closes[sym]
        if len(c) < 0.8 * len(calendar) or not quotes[sym]:
            excluded.append(sym)
            continue
        r = c.reindex(calendar).ffill().pct_change()
        frame[sym] = r.where(r.abs() <= 0.35, 0.0)  # saltos mayores: cambios de ratio, no retornos
    rets = pd.DataFrame(frame).iloc[1:].fillna(0.0)
    spy = closes["SPY"].pct_change().iloc[1:]
    spy = spy.where(spy.abs() <= 0.35, 0.0)
    async with httpx.AsyncClient(timeout=20) as http:
        merv = await _fetch_yf_daily_closes(http, "^MERV", "2y")
    merval = merv.reindex(calendar).ffill().pct_change().iloc[1:].fillna(0.0) if len(merv) > 100 else None

    total = account["total_valuation"]
    cut = len(rets) * 2 // 3
    plan = {"generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "capital_ars": total,
            "caucion_tna_pct": round(tna * 100, 2), "ordenes_enviadas": after - before,
            "ruedas": len(rets), "desde": str(rets.index[0].date()), "hasta": str(rets.index[-1].date()),
            "excluidos": excluded, "reglas": RULES, "perfiles": {}}
    plan["benchmarks"] = {"S&P 500 (CEDEAR SPY, ARS)": metrics(spy, rf_annual)}
    if merval is not None:
        plan["benchmarks"]["Merval (ARS)"] = metrics(merval, rf_annual)

    holdings = [{"symbol": a["name"], "value": a["value"], "asset_class": a["category"],
                 "currency": a["currency"]} for a in account["assets"]]
    cash_rets = pd.Series(rf_daily if holdings else 0.0, index=rets.index)
    current = {"total_return_pct": 0.0, "benchmark_return_pct": metrics(spy, rf_annual)["total_return_pct"],
               "sharpe": 0.0, "max_drawdown_pct": 0.0}
    plan["cartera_actual"] = {"activos": holdings, "salud": health(holdings, current)}
    del cash_rets

    for name, base in PROFILES.items():
        p = dict(base)
        for attempt in range(4):
            picks, max_dd = candidates(items, p, rets.columns)
            sub = rets[[i["iol_ticker"] for i in picks]]
            weights, info = optimize(sub, meta, p, rf_daily)
            port = series(weights, p["cash"], rets, rf_daily)
            m = metrics(port, rf_annual, spy)
            hold = [{"symbol": s, "value": w * total,
                     "asset_class": "CEDEARs" if meta[s]["category"] == "CEDEAR" or meta[s]["instrument_label"].startswith("CEDEAR") else "Acciones",
                     "currency": "USD" if meta[s]["instrument_label"].startswith("CEDEAR") else "ARS"}
                    for s, w in weights.items()]
            hold.append({"symbol": "CAUCION", "value": p["cash"] * total, "asset_class": "Liquidez", "currency": "ARS"})
            h = health(hold, m)
            print(f"{name}: sortino {m['sortino']} salud {h['grade']} ({h['score']})")
            if h["score"] >= 68 or attempt == 3:
                break
            p.update(min_n=p["min_n"] + 1, cap=round(p["cap"] * 0.9, 3))

        # Prueba fuera de muestra: pesos calculados con los primeros 2/3, medidos en el último tercio
        train_w, _ = optimize(sub.iloc[:cut], meta, p, rf_daily)
        oos = metrics(series(train_w, p["cash"], rets.iloc[cut:], rf_daily), rf_annual, spy.iloc[cut:])

        positions = []
        for sym, w in sorted(weights.items(), key=lambda kv: -kv[1]):
            i, q = meta[sym], quotes[sym]
            price = q["ask"] or q["last"]
            spread = (q["ask"] - q["bid"]) / q["ask"] if q["ask"] and q["bid"] else None
            qty = int(w * total // price)
            positions.append({
                "ticker": sym, "sector": i["sector"], "peso_pct": round(w * 100, 1),
                "monto_ars": round(qty * price), "cantidad": qty, "precio_limite": price,
                "tramos": [qty - 2 * (qty // 3), qty // 3, qty // 3],
                "spread_pct": round(spread * 100, 2) if spread is not None else None,
                "senal": "ESPERAR (spread alto)" if spread and spread > MAX_SPREAD else "COMPRAR 1er tramo",
                "upside_pct": i["upside_target_pct"], "consenso": i["consensus_label"],
                "analistas": i["analyst_count"], "tesis": i["headline_thesis"],
                "objetivo_ars": round(price * (1 + i["upside_target_pct"] / 100)),
                "sma200_ars": round(float(closes[sym].tail(200).mean()), 2),
                "stop_ars": round(price * (1 - p["stop"])), "strikes": 0,
            })
        plan["perfiles"][name] = {
            "limites": {k: p[k] for k in ("cap", "min_n", "sector", "arg", "cash", "stop")},
            "caida_max_candidatos_pct": max_dd, "candidatos": len(picks), "optimizacion": info,
            "liquidez_pct": round(p["cash"] * 100), "metricas": m, "fuera_de_muestra": oos,
            "salud": h, "posiciones": positions}

    PLAN.parent.mkdir(exist_ok=True)
    PLAN.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text(render(plan), encoding="utf-8")
    print(f"Órdenes nuevas durante la corrida: {after - before}\n{REPORT}")


def render(plan) -> str:
    def row(name, m, extra=""):
        return (f"| {name} | {m['sortino']} | {m['sharpe']} | {m['max_drawdown_pct']}% | "
                f"{m['annual_volatility_pct']}% | {m['cagr_pct']}% |{extra}")

    head = ["| Cartera | Sortino | Sharpe | Max DD | Volatilidad | CAGR | Salud |", "|---|---|---|---|---|---|---|"]
    out = [
        "# Carteras de largo plazo sobre las sugerencias de IOL", "",
        f"Generado {plan['generated_at']} · capital ARS {plan['capital_ars']:,.0f} · caución {plan['caucion_tna_pct']}% TNA "
        f"(tasa de referencia del Sortino) · {plan['ruedas']} ruedas en pesos ({plan['desde']} a {plan['hasta']}).",
        "", "**No se envió ninguna orden.** Es un plan.", "",
        "**Lo más importante:** el resumen de 2 años está optimizado sobre esos mismos datos y por eso se ve bien. "
        "La prueba fuera de muestra, más abajo, es la que mide si el método generaliza.", "",
        "## Resumen (2 años, dentro de muestra)", "", *head]
    for n, p in plan["perfiles"].items():
        out.append(row(f"Riesgo {n}", p["metricas"], f" {p['salud']['grade']} ({p['salud']['score']}) |"))
    for n, m in plan["benchmarks"].items():
        out.append(row(n, m, " - |"))
    h = plan["cartera_actual"]["salud"]
    out += ["", f"Cartera actual de la cuenta: salud {h['grade']} ({h['score']}).", "",
            "## Prueba fuera de muestra", "",
            "Pesos calculados con los primeros 2/3 del período y medidos en el último tercio.", "",
            "| Cartera | Sortino | Sharpe | Max DD | Volatilidad | CAGR | Retorno del tramo vs SPY |",
            "|---|---|---|---|---|---|---|"]
    for n, p in plan["perfiles"].items():
        o = p["fuera_de_muestra"]
        out.append(row(f"Riesgo {n}", o, f" {o['total_return_pct']}% vs {o['benchmark_return_pct']}% |"))
    out += ["", "**Límite honesto:** las candidatas se eligieron con datos de hoy (analistas y caída actual), así que "
            "ninguna de las dos tablas prueba que el método vaya a rendir en el futuro. Las métricas suponen pesos "
            "rebalanceados a diario, sin comisiones ni dividendos."]
    for n, p in plan["perfiles"].items():
        out += ["", f"## Riesgo {n}", "",
                f"{len(p['posiciones'])} activos + {p['liquidez_pct']}% en caución. Candidatas: {p['candidatos']} "
                f"(caída máxima admitida {p['caida_max_candidatos_pct']}%). Correlación media máxima "
                f"{p['optimizacion']['corr_max']}.", "",
                "| Ticker | Sector | Peso | Cantidad | Límite ARS | Upside | Objetivo ARS | Stop ARS | Señal |",
                "|---|---|---|---|---|---|---|---|---|"]
        out += [f"| {x['ticker']} | {x['sector']} | {x['peso_pct']}% | {x['cantidad']} | {x['precio_limite']:,.0f} | "
                f"{x['upside_pct']}% | {x['objetivo_ars']:,.0f} | {x['stop_ars']:,.0f} | {x['senal']} |"
                for x in p["posiciones"]]
        out += ["", "Salud Ghostfolio:"] + [f"- {c['pillar']}: {c['status']}. {c['detail']}" for c in p["salud"]["checks"]]
    out += ["", "## Cuándo compra y cuándo vende", ""] + [f"- {r}" for r in plan["reglas"]]
    if plan["excluidos"]:
        out += ["", f"Excluidos por historial insuficiente: {', '.join(plan['excluidos'])}."]
    return "\n".join(out) + "\n"


async def review(url: str) -> None:
    """Revisión mensual: aplica las reglas de venta a las posiciones del último plan."""
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    sugg = {i["iol_ticker"]: i for i in (await load_suggestions(url))["items"]}
    client = await connect()
    await client.initialize_session()
    tickers = sorted({x["ticker"] for p in plan["perfiles"].values() for x in p["posiciones"]})
    closes, quotes = await load_market(client, tickers)
    days = (date.today() - date.fromisoformat(plan["generated_at"][:10])).days
    for name, p in plan["perfiles"].items():
        print(f"\nRiesgo {name}")
        for x in p["posiciones"]:
            sym = x["ticker"]
            if not quotes[sym]:
                print(f"  {sym}: sin cotización")
                continue
            s = sugg.get(sym)  # fuera de la lista: ya no está castigada, no implica tesis rota
            action, why, x["strikes"] = sell_signal(
                quotes[sym]["last"], x["precio_limite"], x["objetivo_ars"], closes[sym].tail(200).mean(),
                s["consensus_label"] if s else x["consenso"], s["upside_target_pct"] if s else None,
                x["strikes"], days, p["limites"]["stop"])
            print(f"  {sym:6} {action:12} {why}")
    PLAN.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", default="http://127.0.0.1:8080", help="terminal con /api/iol/suggestions")
    ap.add_argument("--revisar", action="store_true")
    args = ap.parse_args()
    asyncio.run(review(args.url) if args.revisar else build(args.url))
