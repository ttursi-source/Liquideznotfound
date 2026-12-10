"""
Argentina Macro (DolarAPI + ArgentinaDatos) and BYMA Open Data client.
Inspired by enzonotario/dolarapi.com, argentinadatos.com, carvalab/openbymadata, and franco-lamas/PyOBD.
Lightweight async httpx implementation — 100% compatible with Vercel serverless.
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime
from typing import Any

import httpx

DOLARAPI_URL = "https://dolarapi.com/v1/dolares"
ARGDATOS_BASE = "https://api.argentinadatos.com/v1"
BYMA_BASE = "https://open.bymadata.com.ar/vanoms-be-core/rest/api/bymadata/free"

BYMA_HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://open.bymadata.com.ar",
    "Referer": "https://open.bymadata.com.ar/",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
}

BYMA_PANELS = {
    "public-bonds": {"label": "Bonos Soberanos", "payload": {"excludeZeroPxAndQty": True, "T1": True, "T0": False}},
    "lebacs": {"label": "Letras / LECAPs", "payload": {"excludeZeroPxAndQty": True, "T1": True, "T0": False}},
    "leading-equity": {"label": "Panel Líder (Merval)", "payload": {"excludeZeroPxAndQty": True, "T1": True, "T0": False}},
    "cedears": {"label": "CEDEARs BYMA", "payload": {"excludeZeroPxAndQty": True, "T1": True, "T0": False}},
    "options": {"label": "Opciones BYMA", "payload": {"excludeZeroPxAndQty": True, "T1": True, "T0": False}},
    "cauciones": {"label": "Cauciones", "payload": {"excludeZeroPxAndQty": False}},
}

_MACRO_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}
_BYMA_CACHE: dict[str, tuple[float, Any]] = {}


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        if val is None or val == "":
            return default
        f = float(val)
        return f if f == f else default
    except Exception:
        return default


async def _fetch_json(client: httpx.AsyncClient, url: str) -> Any:
    try:
        r = await client.get(url)
        if r.status_code == 200:
            return r.json()
    except Exception:
        return None
    return None


async def get_argentina_macro(force_refresh: bool = False) -> dict[str, Any]:
    now = time.time()
    if not force_refresh and _MACRO_CACHE["data"] and (now - _MACRO_CACHE["ts"] < 180):
        return _MACRO_CACHE["data"]

    async with httpx.AsyncClient(timeout=14.0, follow_redirects=True) as client:
        (
            dolares_raw,
            inflacion_raw,
            inf_interanual_raw,
            riesgo_hist_raw,
            plazo_fijo_raw,
            fci_ult_raw,
            fci_pen_raw,
        ) = await asyncio.gather(
            _fetch_json(client, DOLARAPI_URL),
            _fetch_json(client, f"{ARGDATOS_BASE}/finanzas/indices/inflacion"),
            _fetch_json(client, f"{ARGDATOS_BASE}/finanzas/indices/inflacionInteranual"),
            _fetch_json(client, f"{ARGDATOS_BASE}/finanzas/indices/riesgo-pais"),
            _fetch_json(client, f"{ARGDATOS_BASE}/finanzas/tasas/plazoFijo"),
            _fetch_json(client, f"{ARGDATOS_BASE}/finanzas/fci/mercadoDinero/ultimo"),
            _fetch_json(client, f"{ARGDATOS_BASE}/finanzas/fci/mercadoDinero/penultimo"),
        )

    # 1. Dólares + brechas
    dolares: list[dict[str, Any]] = []
    oficial_venta = 0.0
    mep_venta = 0.0
    ccl_venta = 0.0
    blue_venta = 0.0
    if isinstance(dolares_raw, list):
        for d in dolares_raw:
            casa = str(d.get("casa", "")).lower()
            compra = _safe_float(d.get("compra"))
            venta = _safe_float(d.get("venta"))
            if casa == "oficial":
                oficial_venta = venta
            elif casa == "bolsa":
                mep_venta = venta
            elif casa == "contadoconliqui":
                ccl_venta = venta
            elif casa == "blue":
                blue_venta = venta
            dolares.append(
                {
                    "casa": casa,
                    "nombre": d.get("nombre") or casa.title(),
                    "compra": round(compra, 2),
                    "venta": round(venta, 2),
                    "spread_pct": round(((venta - compra) / compra) * 100, 2) if compra > 0 else 0.0,
                    "fecha": d.get("fechaActualizacion", ""),
                }
            )

    for d in dolares:
        if oficial_venta > 0 and d["casa"] != "oficial":
            d["brecha_oficial_pct"] = round(((d["venta"] - oficial_venta) / oficial_venta) * 100, 2)
        else:
            d["brecha_oficial_pct"] = 0.0

    # 2. Inflación (últimos 18 meses + interanual)
    inflacion_mensual: list[dict[str, Any]] = []
    if isinstance(inflacion_raw, list):
        for row in inflacion_raw[-18:]:
            inflacion_mensual.append(
                {
                    "fecha": str(row.get("fecha", ""))[:7],
                    "fecha_full": str(row.get("fecha", "")),
                    "valor": round(_safe_float(row.get("valor")), 2),
                }
            )

    inf_interanual = None
    if isinstance(inf_interanual_raw, list) and inf_interanual_raw:
        last_yoy = inf_interanual_raw[-1]
        inf_interanual = {
            "fecha": str(last_yoy.get("fecha", ""))[:7],
            "valor": round(_safe_float(last_yoy.get("valor")), 2),
        }

    # 3. Riesgo País (actual + últimos 45 registros)
    riesgo_pais_hist: list[dict[str, Any]] = []
    riesgo_actual = None
    if isinstance(riesgo_hist_raw, list) and riesgo_hist_raw:
        tail = riesgo_hist_raw[-45:]
        for row in tail:
            riesgo_pais_hist.append(
                {"fecha": str(row.get("fecha", "")), "valor": round(_safe_float(row.get("valor")), 1)}
            )
        cur = tail[-1]
        prev = tail[-2] if len(tail) >= 2 else cur
        val_cur = _safe_float(cur.get("valor"))
        val_prev = _safe_float(prev.get("valor"))
        riesgo_actual = {
            "valor": round(val_cur, 0),
            "fecha": str(cur.get("fecha", "")),
            "delta_bps": round(val_cur - val_prev, 1),
            "delta_pct": round(((val_cur - val_prev) / val_prev) * 100, 2) if val_prev > 0 else 0.0,
        }

    # 4. Plazos Fijos (top bancos ordenados por TNA)
    plazos_fijos: list[dict[str, Any]] = []
    if isinstance(plazo_fijo_raw, list):
        for row in plazo_fijo_raw:
            tna_c = _safe_float(row.get("tnaClientes"))
            tna_nc = _safe_float(row.get("tnaNoClientes"))
            # ArgentinaDatos returns 0.21 for 21%
            tna_c_pct = round(tna_c * 100 if tna_c <= 2.5 else tna_c, 2)
            tna_nc_pct = round(tna_nc * 100 if tna_nc <= 2.5 else tna_nc, 2)
            if tna_c_pct <= 0 and tna_nc_pct <= 0:
                continue
            plazos_fijos.append(
                {
                    "entidad": row.get("entidad", ""),
                    "tna_clientes": tna_c_pct,
                    "tna_no_clientes": tna_nc_pct,
                    "tea_estimada": round(((1 + (tna_c_pct / 100) / 12) ** 12 - 1) * 100, 2),
                    "tem": round(tna_c_pct / 12, 2),
                    "enlace": row.get("enlace", ""),
                }
            )
        plazos_fijos.sort(key=lambda x: x["tna_clientes"], reverse=True)

    # 5. FCIs Money Market (calculando TNA anualizada entre último y penúltimo VCP)
    fci_top: list[dict[str, Any]] = []
    if isinstance(fci_ult_raw, list) and isinstance(fci_pen_raw, list):
        pen_map: dict[str, dict[str, Any]] = {}
        for row in fci_pen_raw:
            name = str(row.get("fondo", "")).strip()
            if name:
                pen_map[name] = row

        for row in fci_ult_raw:
            name = str(row.get("fondo", "")).strip()
            vcp_u = _safe_float(row.get("vcp"))
            patrimonio = _safe_float(row.get("patrimonio"))
            fecha_u = str(row.get("fecha", ""))
            pen = pen_map.get(name)
            if not pen or vcp_u <= 0:
                continue
            vcp_p = _safe_float(pen.get("vcp"))
            fecha_p = str(pen.get("fecha", ""))
            if vcp_p <= 0 or vcp_u <= vcp_p:
                continue
            days = 1
            try:
                dt_u = datetime.strptime(fecha_u[:10], "%Y-%m-%d")
                dt_p = datetime.strptime(fecha_p[:10], "%Y-%m-%d")
                days = max(1, (dt_u - dt_p).days)
            except Exception:
                days = 1
            if days > 10:
                continue
            daily_ret = (vcp_u / vcp_p) - 1.0
            tna_pct = daily_ret * (365.0 / days) * 100.0
            if 5.0 <= tna_pct <= 120.0:
                fci_top.append(
                    {
                        "fondo": name,
                        "fecha": fecha_u[:10],
                        "vcp": round(vcp_u, 4),
                        "tna_est": round(tna_pct, 2),
                        "tem_est": round(tna_pct / 12.0, 2),
                        "patrimonio_ars": round(patrimonio, 0),
                    }
                )
        fci_top.sort(key=lambda x: (x["patrimonio_ars"] > 0, x["tna_est"]), reverse=True)

    # Compute 12M accumulated inflation for Vista Clara benchmark comparison
    inf_12m_acum = 0.0
    if len(inflacion_mensual) >= 12:
        factor = 1.0
        for m in inflacion_mensual[-12:]:
            factor *= 1.0 + (m["valor"] / 100.0)
        inf_12m_acum = round((factor - 1.0) * 100.0, 2)

    result = {
        "updated_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": ["dolarapi.com", "argentinadatos.com"],
        "summary": {
            "oficial_venta": oficial_venta,
            "blue_venta": blue_venta,
            "mep_venta": mep_venta,
            "ccl_venta": ccl_venta,
            "brecha_mep_pct": round(((mep_venta - oficial_venta) / oficial_venta) * 100, 2) if oficial_venta > 0 else 0.0,
            "brecha_ccl_pct": round(((ccl_venta - oficial_venta) / oficial_venta) * 100, 2) if oficial_venta > 0 else 0.0,
            "canje_ccl_mep_pct": round(((ccl_venta - mep_venta) / mep_venta) * 100, 2) if mep_venta > 0 else 0.0,
            "ultimo_ipc_mensual": inflacion_mensual[-1] if inflacion_mensual else None,
            "ipc_interanual": inf_interanual,
            "ipc_12m_acum_pct": inf_12m_acum,
            "riesgo_pais": riesgo_actual,
            "mejor_pf_tna": plazos_fijos[0]["tna_clientes"] if plazos_fijos else None,
            "mejor_pf_entidad": plazos_fijos[0]["entidad"] if plazos_fijos else None,
            "mejor_fci_tna": fci_top[0]["tna_est"] if fci_top else None,
        },
        "dolares": dolares,
        "inflacion_mensual": inflacion_mensual,
        "riesgo_pais_hist": riesgo_pais_hist,
        "plazos_fijos": plazos_fijos[:20],
        "fci_money_market": fci_top[:25],
    }
    _MACRO_CACHE["ts"] = now
    _MACRO_CACHE["data"] = result
    return result


def _normalize_byma_row(row: dict[str, Any], panel: str) -> dict[str, Any]:
    sym = str(row.get("symbol", "")).strip()
    last = _safe_float(row.get("trade")) or _safe_float(row.get("settlementPrice")) or _safe_float(row.get("closingPrice"))
    prev = _safe_float(row.get("previousClosingPrice")) or _safe_float(row.get("previousSettlementPrice"))
    imbalance = _safe_float(row.get("imbalance"))
    if prev > 0 and last > 0:
        chg_pct = ((last - prev) / prev) * 100.0
    else:
        chg_pct = imbalance * 100.0 if abs(imbalance) < 1.5 else imbalance

    bid = _safe_float(row.get("bidPrice"))
    ask = _safe_float(row.get("offerPrice"))
    spread_pct = ((ask - bid) / bid) * 100.0 if (bid > 0 and ask > 0 and ask >= bid) else 0.0
    vol_amount = _safe_float(row.get("volumeAmount"))
    vol_qty = _safe_float(row.get("tradeVolume")) or _safe_float(row.get("volume"))

    return {
        "symbol": sym,
        "panel": panel,
        "currency": str(row.get("denominationCcy") or "ARS"),
        "last": round(last, 4 if last < 10 else 2),
        "prev_close": round(prev, 4 if prev < 10 else 2),
        "change_pct": round(chg_pct, 2),
        "bid": round(bid, 4 if bid < 10 else 2),
        "ask": round(ask, 4 if ask < 10 else 2),
        "bid_qty": int(_safe_float(row.get("quantityBid"))),
        "ask_qty": int(_safe_float(row.get("quantityOffer"))),
        "spread_pct": round(spread_pct, 2),
        "high": round(_safe_float(row.get("tradingHighPrice")), 2),
        "low": round(_safe_float(row.get("tradingLowPrice")), 2),
        "volume_qty": int(vol_qty),
        "volume_amount": round(vol_amount, 2),
        "maturity": str(row.get("maturityDate") or ""),
        "days_to_maturity": int(_safe_float(row.get("daysToMaturity"))),
        "trade_hour": str(row.get("tradeHour") or ""),
        "settlement": "CI" if str(row.get("settlementType")) == "1" else "24h",
    }


async def get_byma_panel(
    panel: str = "public-bonds",
    limit: int = 80,
    search: str = "",
    force_refresh: bool = False,
) -> dict[str, Any]:
    panel_key = panel if panel in BYMA_PANELS else "public-bonds"
    now = time.time()
    cached = _BYMA_CACHE.get(panel_key)
    raw_items: list[dict[str, Any]] | None = None

    if not force_refresh and cached and (now - cached[0] < 60):
        raw_items = cached[1]

    if raw_items is None:
        cfg = BYMA_PANELS[panel_key]
        async with httpx.AsyncClient(timeout=14.0, follow_redirects=True) as client:
            r = await client.post(
                f"{BYMA_BASE}/{panel_key}",
                headers=BYMA_HEADERS,
                json=cfg["payload"],
            )
            r.raise_for_status()
            payload = r.json()
            arr = payload.get("data", []) if isinstance(payload, dict) else (payload if isinstance(payload, list) else [])
            normalized = [_normalize_byma_row(x, panel_key) for x in arr if isinstance(x, dict) and x.get("symbol")]
            normalized.sort(key=lambda x: (x["volume_amount"], x["volume_qty"]), reverse=True)
            raw_items = normalized
            _BYMA_CACHE[panel_key] = (now, raw_items)

    # Calculate implicit MEP/CCL from sovereign bonds when viewing public-bonds
    implied_fx: list[dict[str, Any]] = []
    if panel_key == "public-bonds" and raw_items:
        by_sym = {it["symbol"].upper(): it for it in raw_items if it["last"] > 0}
        for base in ("AL30", "GD30", "AL35", "GD35", "AE38"):
            ars = by_sym.get(base)
            usd_d = by_sym.get(f"{base}D")
            usd_c = by_sym.get(f"{base}C")
            if ars and (usd_d or usd_c):
                implied_fx.append(
                    {
                        "bono": base,
                        "ars": ars["last"],
                        "usd_mep": usd_d["last"] if usd_d else None,
                        "usd_ccl": usd_c["last"] if usd_c else None,
                        "mep_implicito": round(ars["last"] / usd_d["last"], 2) if (usd_d and usd_d["last"] > 0) else None,
                        "ccl_implicito": round(ars["last"] / usd_c["last"], 2) if (usd_c and usd_c["last"] > 0) else None,
                    }
                )

    filtered = raw_items
    q = (search or "").strip().upper()
    if q:
        filtered = [it for it in raw_items if q in it["symbol"].upper() or q in it["currency"].upper()]

    return {
        "panel": panel_key,
        "panel_label": BYMA_PANELS[panel_key]["label"],
        "available_panels": [{"id": k, "label": v["label"]} for k, v in BYMA_PANELS.items()],
        "total_count": len(filtered),
        "implied_fx": implied_fx,
        "items": filtered[: max(1, min(limit, 250))],
        "source": "BYMA Open Data (open.bymadata.com.ar)",
    }


# Official BYMA CEDEAR conversion ratios (CEDEARs per 1 underlying US share)
CEDEAR_RATIOS: dict[str, tuple[str, float]] = {
    "AAPL": ("AAPL", 20.0),
    "MSFT": ("MSFT", 30.0),
    "NVDA": ("NVDA", 24.0),
    "GOOGL": ("GOOGL", 58.0),
    "AMZN": ("AMZN", 144.0),
    "META": ("META", 24.0),
    "TSLA": ("TSLA", 15.0),
    "MELI": ("MELI", 120.0),
    "KO": ("KO", 5.0),
    "SPY": ("SPY", 20.0),
    "QQQ": ("QQQ", 20.0),
    "DIA": ("DIA", 20.0),
    "EWZ": ("EWZ", 2.0),
    "AMD": ("AMD", 10.0),
    "NFLX": ("NFLX", 48.0),
    "DIS": ("DIS", 12.0),
    "V": ("V", 18.0),
    "MA": ("MA", 33.0),
    "JPM": ("JPM", 15.0),
    "BAC": ("BAC", 4.0),
    "WMT": ("WMT", 18.0),
    "JNJ": ("JNJ", 15.0),
    "XOM": ("XOM", 10.0),
    "CVX": ("CVX", 16.0),
    "PFE": ("PFE", 4.0),
    "INTC": ("INTC", 5.0),
    "BABA": ("BABA", 9.0),
    "NU": ("NU", 2.0),
    "VALE": ("VALE", 2.0),
    "PBR": ("PBR", 1.0),
    "GLOB": ("GLOB", 18.0),
    "VIST": ("VIST", 3.0),
    "COIN": ("COIN", 27.0),
    "PLTR": ("PLTR", 3.0),
    "ORCL": ("ORCL", 3.0),
    "AVGO": ("AVGO", 39.0),
    "BRKB": ("BRK-B", 22.0),
    "PEP": ("PEP", 18.0),
    "MCD": ("MCD", 24.0),
    "NKE": ("NKE", 12.0),
    "SBUX": ("SBUX", 12.0),
    "UBER": ("UBER", 2.0),
    "SHOP": ("SHOP", 107.0),
    "SPOT": ("SPOT", 28.0),
    "TSM": ("TSM", 9.0),
    "QCOM": ("QCOM", 11.0),
    "IBM": ("IBM", 15.0),
    "CSCO": ("CSCO", 5.0),
    "PG": ("PG", 15.0),
    "UNH": ("UNH", 33.0),
    "LLY": ("LLY", 56.0),
    "ABBV": ("ABBV", 10.0),
    "COST": ("COST", 48.0),
    "HD": ("HD", 32.0),
    "GOLD": ("GOLD", 2.0),
    "GLD": ("GLD", 50.0),
}

_ARB_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}
_BONDS_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}

YF_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
}


async def _fetch_us_price(client: httpx.AsyncClient, yf_sym: str) -> tuple[str, float, float]:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yf_sym}?range=2d&interval=1d"
    try:
        r = await client.get(url, headers=YF_HEADERS)
        if r.status_code != 200:
            return yf_sym, 0.0, 0.0
        meta = (r.json().get("chart", {}).get("result") or [{}])[0].get("meta", {})
        px = _safe_float(meta.get("regularMarketPrice"))
        prev = _safe_float(meta.get("chartPreviousClose") or meta.get("previousClose"))
        chg = ((px - prev) / prev) * 100.0 if (px > 0 and prev > 0) else 0.0
        return yf_sym, px, chg
    except Exception:
        return yf_sym, 0.0, 0.0


async def get_cedear_arbitrage(force_refresh: bool = False) -> dict[str, Any]:
    now = time.time()
    if not force_refresh and _ARB_CACHE["data"] and (now - _ARB_CACHE["ts"] < 90):
        return _ARB_CACHE["data"]

    byma_res, macro_res = await asyncio.gather(
        get_byma_panel("cedears", limit=250, force_refresh=force_refresh),
        get_argentina_macro(force_refresh=False),
    )

    byma_items = byma_res.get("items") or []
    # Match ARS CEDEAR species (exclude D/C USD suffixes)
    ars_map: dict[str, dict[str, Any]] = {}
    for it in byma_items:
        sym = it["symbol"].upper()
        if sym in CEDEAR_RATIOS and it["currency"] == "ARS" and it["last"] > 0:
            ars_map[sym] = it

    # Take up to 40 most-liquid matched CEDEARs
    active_syms = sorted(ars_map.keys(), key=lambda s: ars_map[s]["volume_amount"], reverse=True)[:40]

    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
        us_results = await asyncio.gather(
            *[_fetch_us_price(client, CEDEAR_RATIOS[s][0]) for s in active_syms]
        )

    us_map = {yf_s: (px, chg) for yf_s, px, chg in us_results if px > 0}
    ref_ccl = _safe_float((macro_res.get("summary") or {}).get("ccl_venta"), 0.0)

    raw_rows: list[dict[str, Any]] = []
    for sym in active_syms:
        yf_sym, ratio = CEDEAR_RATIOS[sym]
        if yf_sym not in us_map:
            continue
        us_px, us_chg = us_map[yf_sym]
        b_it = ars_map[sym]
        ars_px = b_it["last"]
        ccl_impl = (ars_px * ratio) / us_px
        # Guard against stale ratio / corporate split outlier
        if ref_ccl > 0 and not (ref_ccl * 0.72 <= ccl_impl <= ref_ccl * 1.32):
            continue
        raw_rows.append(
            {
                "symbol": sym,
                "us_symbol": yf_sym,
                "ratio": ratio,
                "ars_price": round(ars_px, 2),
                "us_price_usd": round(us_px, 2),
                "ars_change_pct": b_it["change_pct"],
                "us_change_pct": round(us_chg, 2),
                "ccl_implicito": round(ccl_impl, 2),
                "volume_ars": b_it["volume_amount"],
                "spread_pct": b_it["spread_pct"],
            }
        )

    if not raw_rows:
        return {
            "median_ccl": ref_ccl,
            "ref_ccl_dolarapi": ref_ccl,
            "count": 0,
            "items": [],
            "source": "BYMA Open Data + Yahoo Finance",
        }

    ccls_sorted = sorted(r["ccl_implicito"] for r in raw_rows)
    mid = len(ccls_sorted) // 2
    median_ccl = ccls_sorted[mid] if len(ccls_sorted) % 2 == 1 else (ccls_sorted[mid - 1] + ccls_sorted[mid]) / 2.0

    for r in raw_rows:
        dev = ((r["ccl_implicito"] - median_ccl) / median_ccl) * 100.0
        r["desvio_pct"] = round(dev, 2)
        if dev <= -0.75:
            r["estado"] = "BARATO"
        elif dev >= 0.75:
            r["estado"] = "CARO"
        else:
            r["estado"] = "EN LÍNEA"

    # Sort cheapest implied CCL first (best arbitrage opportunities on top!)
    raw_rows.sort(key=lambda x: x["desvio_pct"])

    result = {
        "median_ccl": round(median_ccl, 2),
        "ref_ccl_dolarapi": round(ref_ccl, 2),
        "cheapest": raw_rows[0],
        "most_expensive": raw_rows[-1],
        "count": len(raw_rows),
        "items": raw_rows,
        "source": "BYMA Open Data (CEDEARs ARS) + Yahoo Finance (Subyacente USD)",
    }
    _ARB_CACHE["ts"] = now
    _ARB_CACHE["data"] = result
    return result


# Argentine Sovereign Dollar Bonds (Step-up restructured 2020 schedules)
# Each entry: law, maturity_year, residual_vn (per 100 original VN as of late 2026), coupon_annual_pct, amort_per_sem_pct, next_pay_date
SOVEREIGN_BONDS_SPEC: dict[str, dict[str, Any]] = {
    "AL29": {"law": "Ley ARG", "maturity": "2029-07-09", "residual_vn": 60.0, "coupon_pct": 1.00, "amort_sem_vn": 10.0, "next_pay": "2027-01-09"},
    "GD29": {"law": "Ley NY",  "maturity": "2029-07-09", "residual_vn": 60.0, "coupon_pct": 1.00, "amort_sem_vn": 10.0, "next_pay": "2027-01-09"},
    "AL30": {"law": "Ley ARG", "maturity": "2030-07-09", "residual_vn": 64.0, "coupon_pct": 0.75, "amort_sem_vn": 8.0,  "next_pay": "2027-01-09"},
    "GD30": {"law": "Ley NY",  "maturity": "2030-07-09", "residual_vn": 64.0, "coupon_pct": 0.75, "amort_sem_vn": 8.0,  "next_pay": "2027-01-09"},
    "AL35": {"law": "Ley ARG", "maturity": "2035-07-09", "residual_vn": 100.0, "coupon_pct": 4.125, "amort_sem_vn": 0.0, "next_pay": "2027-01-09"},
    "GD35": {"law": "Ley NY",  "maturity": "2035-07-09", "residual_vn": 100.0, "coupon_pct": 4.125, "amort_sem_vn": 0.0, "next_pay": "2027-01-09"},
    "AE38": {"law": "Ley ARG", "maturity": "2038-01-09", "residual_vn": 100.0, "coupon_pct": 5.00, "amort_sem_vn": 0.0, "next_pay": "2027-01-09"},
    "GD38": {"law": "Ley NY",  "maturity": "2038-01-09", "residual_vn": 100.0, "coupon_pct": 5.00, "amort_sem_vn": 0.0, "next_pay": "2027-01-09"},
    "AL41": {"law": "Ley ARG", "maturity": "2041-07-09", "residual_vn": 100.0, "coupon_pct": 3.50, "amort_sem_vn": 0.0, "next_pay": "2027-01-09"},
    "GD41": {"law": "Ley NY",  "maturity": "2041-07-09", "residual_vn": 100.0, "coupon_pct": 3.50, "amort_sem_vn": 0.0, "next_pay": "2027-01-09"},
}


def _solve_bond_ytm_pct(price_usd_per_100: float, spec: dict[str, Any]) -> tuple[float, float, float]:
    """
    Solve approximate annualized TIR (YTM %) via bisection on semi-annual cash flows
    per 100 original VN, returning (tir_pct, parity_pct, next_payment_usd_per_100).
    """
    if price_usd_per_100 <= 1.0:
        return 0.0, 0.0, 0.0
    now_dt = datetime.utcnow()
    mat_dt = datetime.strptime(spec["maturity"], "%Y-%m-%d")
    years_left = max(0.25, (mat_dt - now_dt).days / 365.25)
    n_sem = max(1, int(round(years_left * 2)))
    vn = float(spec["residual_vn"])
    cpn_rate = float(spec["coupon_pct"]) / 100.0
    amort_sem = float(spec["amort_sem_vn"])

    # Build remaining semi-annual cash flows
    flows: list[tuple[float, float]] = []
    rem_vn = vn
    for k in range(1, n_sem + 1):
        t_yr = k * 0.5
        interest = rem_vn * (cpn_rate / 2.0)
        if k == n_sem:
            principal = rem_vn
        elif amort_sem > 0:
            principal = min(rem_vn, amort_sem)
        else:
            # Bullet/back-loaded amortization approximation in final 5 years
            principal = (vn / 10.0) if (n_sem - k < 10) else 0.0
            principal = min(rem_vn, principal)
        rem_vn = max(0.0, rem_vn - principal)
        flows.append((t_yr, interest + principal))

    next_pay_usd = flows[0][1] if flows else 0.0
    parity_pct = (price_usd_per_100 / vn) * 100.0 if vn > 0 else 0.0

    # Bisection for annual yield r in [-0.15, 0.85]
    lo, hi = -0.15, 0.85
    for _ in range(42):
        mid = (lo + hi) / 2.0
        pv = sum(cf / ((1.0 + mid) ** t) for t, cf in flows)
        if pv > price_usd_per_100:
            lo = mid
        else:
            hi = mid
    tir_pct = ((lo + hi) / 2.0) * 100.0
    return round(tir_pct, 2), round(parity_pct, 2), round(next_pay_usd, 2)


async def get_sovereign_bonds_analytics(force_refresh: bool = False) -> dict[str, Any]:
    now = time.time()
    if not force_refresh and _BONDS_CACHE["data"] and (now - _BONDS_CACHE["ts"] < 90):
        return _BONDS_CACHE["data"]

    panel_res = await get_byma_panel("public-bonds", limit=250, force_refresh=force_refresh)
    by_sym = {it["symbol"].upper(): it for it in (panel_res.get("items") or []) if it["last"] > 0}

    # Estimate reference MEP from AL30/GD30 if a bond only traded in ARS today
    ref_mep = 0.0
    for fx in panel_res.get("implied_fx") or []:
        if fx.get("mep_implicito"):
            ref_mep = float(fx["mep_implicito"])
            break

    bonds_out: list[dict[str, Any]] = []
    for sym, spec in SOVEREIGN_BONDS_SPEC.items():
        ars_it = by_sym.get(sym)
        usd_it = by_sym.get(f"{sym}D")
        ccl_it = by_sym.get(f"{sym}C")
        if not ars_it and not usd_it:
            continue

        # BYMA quotes sovereign bonds per 100 VN (e.g. AL30 ~ 105,000 ARS, AL30D ~ 64.5 USD or 6450 cents? Normalize!)
        ars_px = ars_it["last"] if ars_it else 0.0
        usd_px = usd_it["last"] if usd_it else 0.0
        # Normalize USD price per 100 VN (BYMA sometimes quotes per 100 VN as ~64.0 or ~6400)
        if usd_px > 250:
            usd_px = usd_px / 100.0
        if usd_px <= 0 and ars_px > 0 and ref_mep > 0:
            # ars_px per 100 VN / ref_mep = usd per 100 VN
            usd_px = (ars_px / 100.0) / ref_mep * 100.0 if ars_px > 5000 else ars_px / ref_mep

        # Normalize ARS price per 100 VN for implied MEP
        mep_impl = None
        if ars_px > 0 and usd_px > 0:
            raw_ratio = ars_px / usd_px
            mep_impl = round(raw_ratio / 100.0, 2) if raw_ratio > 20000 else round(raw_ratio, 2)

        tir_pct, parity_pct, next_pay_usd = _solve_bond_ytm_pct(usd_px, spec)
        current_yield = round((spec["residual_vn"] * (spec["coupon_pct"] / 100.0) / usd_px) * 100.0, 2) if usd_px > 0 else 0.0

        bonds_out.append(
            {
                "symbol": sym,
                "law": spec["law"],
                "maturity": spec["maturity"],
                "residual_vn": spec["residual_vn"],
                "coupon_pct": spec["coupon_pct"],
                "price_ars": round(ars_px, 2) if ars_px else None,
                "price_usd": round(usd_px, 2) if usd_px else None,
                "change_pct": (usd_it["change_pct"] if usd_it else ars_it["change_pct"]) if (usd_it or ars_it) else 0.0,
                "parity_pct": parity_pct,
                "tir_pct": tir_pct,
                "current_yield_pct": current_yield,
                "next_pay_date": spec["next_pay"],
                "next_pay_usd": next_pay_usd,
                "mep_implicito": mep_impl,
                "volume_ars": ars_it["volume_amount"] if ars_it else 0.0,
            }
        )

    bonds_out.sort(key=lambda x: x["tir_pct"], reverse=True)
    result = {
        "count": len(bonds_out),
        "ref_mep": round(ref_mep, 2) if ref_mep else None,
        "bonds": bonds_out,
        "source": "BYMA Open Data + Flujo Descontado Soberanos ARG",
    }
    _BONDS_CACHE["ts"] = now
    _BONDS_CACHE["data"] = result
    return result

