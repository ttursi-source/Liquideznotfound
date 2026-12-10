"""
Global Macro, Commodities & Geopolitical Situation Monitor.
Inspired by koala73/worldmonitor — combines real-time macro/energy/risk assets,
multi-source geopolitical & economic news feeds, and maritime chokepoint / regional risk scoring.
"""

from __future__ import annotations

import asyncio
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any

import httpx

_WORLD_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}

MACRO_TICKERS = [
    {"symbol": "BZ=F", "label": "Brent Oil", "cat": "Energy", "unit": "USD/bbl"},
    {"symbol": "CL=F", "label": "WTI Crude", "cat": "Energy", "unit": "USD/bbl"},
    {"symbol": "NG=F", "label": "Natural Gas", "cat": "Energy", "unit": "USD"},
    {"symbol": "GC=F", "label": "Gold", "cat": "Safe Haven", "unit": "USD/oz"},
    {"symbol": "SI=F", "label": "Silver", "cat": "Safe Haven", "unit": "USD/oz"},
    {"symbol": "^VIX", "label": "VIX Fear Index", "cat": "Risk", "unit": "pts"},
    {"symbol": "^TNX", "label": "US 10Y Yield", "cat": "Rates", "unit": "%"},
    {"symbol": "DX-Y.NYB", "label": "US Dollar (DXY)", "cat": "FX", "unit": "idx"},
    {"symbol": "^GSPC", "label": "S&P 500", "cat": "Equities", "unit": "pts"},
    {"symbol": "EEM", "label": "Emerging Markets", "cat": "Equities", "unit": "USD"},
    {"symbol": "BTC-USD", "label": "Bitcoin", "cat": "Crypto", "unit": "USD"},
    {"symbol": "^MERV", "label": "S&P Merval", "cat": "Argentina", "unit": "ARS"},
]

RSS_FEEDS = [
    ("BBC World", "Global", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    (
        "Geopolitics & Energy",
        "Geopolitics",
        "https://news.google.com/rss/search?q=(geopolitics+OR+oil+OR+strait+OR+tariffs+OR+sanctions+OR+central+bank)&hl=en-US&gl=US&ceid=US:en",
    ),
    (
        "Argentina & LatAm Macro",
        "LatAm",
        "https://news.google.com/rss/search?q=(economia+argentina+OR+merval+OR+bcra+OR+riesgo+pais+OR+fmi)&hl=es-419&gl=AR&ceid=AR:es-419",
    ),
]

HOTSPOTS_TEMPLATE = [
    {
        "id": "hormuz",
        "name": "Estrecho de Ormuz & Medio Oriente",
        "region": "Middle East",
        "type": "Chokepoint / Energía",
        "x": 635,
        "y": 238,
        "keywords": ["iran", "hormuz", "israel", "gaza", "middle east", "opec", "oil", "saudi", "yemen", "red sea"],
        "assets": ["BZ=F", "CL=F", "XOM", "CVX", "GC=F"],
        "base_level": 68,
        "impact": "20% del petróleo marítimo global · Sensibilidad directa en Brent, oro y energía (XOM/YPF/VIST).",
    },
    {
        "id": "suez",
        "name": "Mar Rojo & Canal de Suez",
        "region": "Middle East",
        "type": "Ruta Marítima",
        "x": 588,
        "y": 244,
        "keywords": ["suez", "red sea", "shipping", "houthi", "freight", "container", "maritime"],
        "assets": ["BZ=F", "ZIM", "MAERSK"],
        "base_level": 62,
        "impact": "12% del comercio global · Presión sobre fletes marítimos, inflación de bienes y cadenas de suministro.",
    },
    {
        "id": "ukraine",
        "name": "Europa del Este & Energía UE",
        "region": "Europe",
        "type": "Conflicto / Commodities",
        "x": 565,
        "y": 146,
        "keywords": ["ukraine", "russia", "nato", "gas", "europe", "sanctions", "wheat", "grain"],
        "assets": ["NG=F", "LMT", "RTX", "GC=F"],
        "base_level": 64,
        "impact": "Gas europeo, granos, defensa (LMT/RTX) y primas de riesgo geopolítico en Europa.",
    },
    {
        "id": "taiwan",
        "name": "Estrecho de Taiwán & Semiconductores",
        "region": "Asia-Pacific",
        "type": "Chokepoint / Tech",
        "x": 808,
        "y": 242,
        "keywords": ["taiwan", "china", "semiconductor", "chip", "tsmc", "south china sea", "beijing", "tariff"],
        "assets": ["TSM", "NVDA", "AAPL", "AMD", "ASML"],
        "base_level": 56,
        "impact": ">60% de chips avanzados globales · Riesgo crítico para NVDA, AAPL, TSM y tecnología.",
    },
    {
        "id": "us_fed",
        "name": "Wall Street · Fed & Aranceles EE.UU.",
        "region": "Americas",
        "type": "Política Monetaria",
        "x": 272,
        "y": 182,
        "keywords": ["fed", "powell", "trump", "tariff", "inflation", "treasury", "wall street", "recession", "rate"],
        "assets": ["^TNX", "DX-Y.NYB", "^GSPC", "^VIX"],
        "base_level": 54,
        "impact": "Tasas US 10Y, fortaleza del dólar (DXY) y valuación de tecnológicas y emergentes.",
    },
    {
        "id": "panama",
        "name": "Canal de Panamá",
        "region": "Americas",
        "type": "Ruta Marítima",
        "x": 268,
        "y": 286,
        "keywords": ["panama", "canal", "drought", "trade", "latam"],
        "assets": ["CL=F", "NG=F"],
        "base_level": 38,
        "impact": "5% del comercio mundial y corredor clave de GNL y commodities entre Atlántico y Pacífico.",
    },
    {
        "id": "argentina",
        "name": "Argentina · BCRA, Merval & Vaca Muerta",
        "region": "LatAm",
        "type": "Macro Emergente",
        "x": 325,
        "y": 412,
        "keywords": ["argentina", "bcra", "merval", "fmi", "imf", "riesgo", "milei", "dolar", "cepo", "bonos", "ypf"],
        "assets": ["^MERV", "YPF", "GGAL", "PAM", "VIST"],
        "base_level": 52,
        "impact": "Riesgo país, brecha MEP/CCL, flujo de bonos soberanos (AL30/GD30) y exportación energética.",
    },
    {
        "id": "malacca",
        "name": "Estrecho de Malaca & Asia Pacífico",
        "region": "Asia-Pacific",
        "type": "Ruta Comercial",
        "x": 768,
        "y": 302,
        "keywords": ["malacca", "singapore", "india", "japan", "boj", "yen", "asia"],
        "assets": ["EEM", "BZ=F"],
        "base_level": 40,
        "impact": "Principal arteria energética hacia China, Japón y Corea; sensibilidad al yen y flujos EM.",
    },
]

YF_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
}


async def _fetch_yf_macro_quote(client: httpx.AsyncClient, item: dict[str, str]) -> dict[str, Any]:
    sym = item["symbol"]
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=5d&interval=1d"
    try:
        r = await client.get(url, headers=YF_HEADERS)
        if r.status_code != 200:
            return {**item, "price": None, "change_pct": 0.0}
        meta = (r.json().get("chart", {}).get("result") or [{}])[0].get("meta", {})
        price = float(meta.get("regularMarketPrice") or 0)
        prev = float(meta.get("chartPreviousClose") or meta.get("previousClose") or 0)
        chg = ((price - prev) / prev) * 100.0 if (price > 0 and prev > 0) else 0.0
        return {
            **item,
            "price": round(price, 2) if price > 0 else None,
            "change_pct": round(chg, 2),
        }
    except Exception:
        return {**item, "price": None, "change_pct": 0.0}


def _classify_headline(title: str, default_region: str) -> tuple[str, str, list[str]]:
    low = title.lower()
    tags: list[str] = []
    if any(k in low for k in ("oil", "opec", "brent", "crude", "gas", "energy", "petroleo")):
        tags.append("Energy/Oil")
    if any(k in low for k in ("fed", "rate", "inflation", "treasury", "central bank", "bcra", "tasas", "inflacion")):
        tags.append("Rates/Macro")
    if any(k in low for k in ("war", "missile", "strike", "attack", "military", "conflict", "sanction", "crisis")):
        tags.append("Geopolitics")
    if any(k in low for k in ("tariff", "trade", "china", "chip", "taiwan", "semiconductor", "export")):
        tags.append("Trade/Tech")
    if any(k in low for k in ("argentina", "merval", "riesgo pais", "fmi", "dolar", "ypf", "milei")):
        tags.append("Argentina")
    if any(k in low for k in ("gold", "bitcoin", "dollar", "dxy", "bond", "bonos")):
        tags.append("FX/SafeHaven")
    if not tags:
        tags.append("Global")

    severity = "MONITOR"
    if any(k in low for k in ("war", "missile", "strike", "emergency", "crash", "surge", "sanction", "default", "crisis")):
        severity = "CRITICAL"
    elif any(k in low for k in ("tariff", "oil", "fed", "inflation", "tension", "threat", "riesgo", "fmi", "opec")):
        severity = "ELEVATED"

    region = default_region
    if any(k in low for k in ("iran", "israel", "gaza", "saudi", "yemen", "red sea", "hormuz")):
        region = "Middle East"
    elif any(k in low for k in ("ukraine", "russia", "europe", "eu ", "nato", "uk ")):
        region = "Europe"
    elif any(k in low for k in ("china", "taiwan", "japan", "korea", "india", "asia")):
        region = "Asia-Pacific"
    elif any(k in low for k in ("argentina", "brazil", "mexico", "chile", "latam", "merval", "bcra")):
        region = "LatAm"
    elif any(k in low for k in ("us ", "u.s.", "fed ", "wall street", "trump", "washington")):
        region = "Americas"

    return region, severity, tags[:3]


async def _fetch_rss_feed(client: httpx.AsyncClient, source: str, default_region: str, url: str) -> list[dict[str, Any]]:
    try:
        r = await client.get(url, headers=YF_HEADERS)
        if r.status_code != 200:
            return []
        root = ET.fromstring(r.text)
        items: list[dict[str, Any]] = []
        for it in root.findall(".//item")[:14]:
            title = (it.findtext("title") or "").strip()
            link = (it.findtext("link") or "").strip()
            pub = (it.findtext("pubDate") or "").strip()
            if not title:
                continue
            region, severity, tags = _classify_headline(title, default_region)
            items.append(
                {
                    "title": title,
                    "link": link,
                    "published": pub[:25],
                    "source": source,
                    "region": region,
                    "severity": severity,
                    "tags": tags,
                }
            )
        return items
    except Exception:
        return []


async def get_world_monitor(force_refresh: bool = False) -> dict[str, Any]:
    now = time.time()
    if not force_refresh and _WORLD_CACHE["data"] and (now - _WORLD_CACHE["ts"] < 180):
        return _WORLD_CACHE["data"]

    async with httpx.AsyncClient(timeout=14.0, follow_redirects=True) as client:
        macro_tasks = [_fetch_yf_macro_quote(client, m) for m in MACRO_TICKERS]
        rss_tasks = [_fetch_rss_feed(client, src, reg, url) for src, reg, url in RSS_FEEDS]
        riesgo_task = client.get("https://api.argentinadatos.com/v1/finanzas/indices/riesgo-pais/ultimo")
        all_results = await asyncio.gather(*macro_tasks, *rss_tasks, riesgo_task, return_exceptions=True)

    n_macro = len(MACRO_TICKERS)
    n_rss = len(RSS_FEEDS)
    macro_quotes = [x for x in all_results[:n_macro] if isinstance(x, dict)]
    headlines: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    for batch in all_results[n_macro : n_macro + n_rss]:
        if isinstance(batch, list):
            for h in batch:
                key = h["title"].lower()[:70]
                if key not in seen_titles:
                    seen_titles.add(key)
                    headlines.append(h)

    riesgo_pais_val = None
    riesgo_res = all_results[-1]
    if not isinstance(riesgo_res, Exception) and riesgo_res.status_code == 200:
        try:
            riesgo_pais_val = float(riesgo_res.json().get("valor") or 0)
        except Exception:
            riesgo_pais_val = None

    # Sort headlines: CRITICAL first, then ELEVATED, then MONITOR
    sev_rank = {"CRITICAL": 0, "ELEVATED": 1, "MONITOR": 2}
    headlines.sort(key=lambda h: sev_rank.get(h["severity"], 2))

    # Extract key macro indicators for global stress scoring
    q_by_sym = {q["symbol"]: q for q in macro_quotes}
    vix = (q_by_sym.get("^VIX") or {}).get("price") or 18.0
    brent_chg = abs((q_by_sym.get("BZ=F") or {}).get("change_pct") or 0.0)
    gold_chg = (q_by_sym.get("GC=F") or {}).get("change_pct") or 0.0
    sp_chg = (q_by_sym.get("^GSPC") or {}).get("change_pct") or 0.0

    # Score global hotspots dynamically using headline keyword matches + live market stress
    all_titles_low = [h["title"].lower() for h in headlines]
    hotspots: list[dict[str, Any]] = []
    for hs in HOTSPOTS_TEMPLATE:
        matched_headlines = [
            h["title"]
            for h, low in zip(headlines, all_titles_low)
            if any(kw in low for kw in hs["keywords"])
        ]
        score = hs["base_level"] + min(24, len(matched_headlines) * 5)
        if hs["id"] in ("hormuz", "suez") and brent_chg >= 2.0:
            score += 8
        if hs["id"] == "us_fed" and vix >= 22:
            score += 10
        if hs["id"] == "argentina" and riesgo_pais_val:
            if riesgo_pais_val >= 1100:
                score += 16
            elif riesgo_pais_val <= 650:
                score -= 10
        score = max(15, min(98, int(round(score))))
        level = "CRITICAL" if score >= 75 else ("ELEVATED" if score >= 55 else "MONITOR")
        hotspots.append(
            {
                "id": hs["id"],
                "name": hs["name"],
                "region": hs["region"],
                "type": hs["type"],
                "x": hs["x"],
                "y": hs["y"],
                "score": score,
                "level": level,
                "assets": hs["assets"],
                "impact": hs["impact"],
                "signals_count": len(matched_headlines),
                "top_signals": matched_headlines[:3],
            }
        )

    # Composite Global Tension / Risk Regime Index (0..100)
    vix_component = min(40.0, max(5.0, (vix - 10.0) * 1.4))
    oil_component = min(20.0, brent_chg * 4.0)
    crit_component = min(25.0, sum(1 for h in headlines if h["severity"] == "CRITICAL") * 4.5)
    safe_haven_component = min(15.0, max(0.0, gold_chg * 3.5 + (-sp_chg * 2.0)))
    global_risk_index = int(round(max(12, min(96, vix_component + oil_component + crit_component + safe_haven_component))))
    if global_risk_index >= 68:
        regime = "RISK-OFF / TENSIÓN ALTA"
    elif global_risk_index >= 42:
        regime = "CAUTELA / VOLATILIDAD MODERADA"
    else:
        regime = "RISK-ON / CALMA RELATIVA"

    result = {
        "updated_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "WorldMonitor Engine (Yahoo Finance Macro + Multi-RSS Geopolitics + ArgentinaDatos)",
        "global_risk_index": global_risk_index,
        "regime": regime,
        "riesgo_pais_arg": riesgo_pais_val,
        "macro_assets": macro_quotes,
        "hotspots": hotspots,
        "headlines": headlines[:30],
    }
    _WORLD_CACHE["ts"] = now
    _WORLD_CACHE["data"] = result
    return result
