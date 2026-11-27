import asyncio
import math
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import numpy as np
import pandas as pd
import pandas_ta as ta
import scipy.optimize as sco
from curl_cffi.requests import AsyncSession
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

import openbb_famafrench
import openbb_federal_reserve

app = FastAPI(title="IOL Terminal — Live Market & Research")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).parent
ROOT_DIR = BASE_DIR.parent.parent

YAHOO_HEADERS = {"User-Agent": "Mozilla/5.0"}
EXCHANGE_LABELS = {
    "NMS": "NASDAQ",
    "NGM": "NASDAQ",
    "NAS": "NASDAQ",
    "NCM": "NASDAQ",
    "NYQ": "NYSE",
    "PCX": "NYSE Arca",
    "ASE": "NYSE American",
    "BUE": "BYMA",
    "CCC": "Crypto",
    "SAO": "B3",
    "LSE": "LSE",
    "MEX": "BMV",
}

MARKET_BENCHMARKS = [
    ("^GSPC", "S&P 500"),
    ("^IXIC", "Nasdaq"),
    ("^DJI", "Dow Jones"),
    ("^MERV", "S&P Merval"),
    ("^VIX", "VIX"),
    ("GC=F", "Oro"),
    ("CL=F", "WTI"),
    ("BTC-USD", "Bitcoin"),
]

# Short-TTL response caches (strictly for avoiding duplicate network calls within the same minute)
_SEARCH_CACHE: Dict[str, Any] = {}
_QUOTE_CACHE: Dict[str, Any] = {}
_DOLAR_CACHE: Dict[str, Any] = {"ts": 0.0, "data": None}
_MACRO_CACHE: Dict[str, Any] = {"ts": 0.0, "data": None}
_SPARK_CACHE: Dict[str, Any] = {}
_BATCH_QUOTE_CACHE: Dict[str, Any] = {}
_CORR_CACHE: Dict[str, Any] = {}
_MARKET_MAP_CACHE: Dict[str, Any] = {}
_PROFILE_CACHE: Dict[str, Any] = {}
_INDUSTRY_PEERS_CACHE: Dict[str, Any] = {}
_POLITICIANS_CACHE: Dict[str, Any] = {"ts": 0.0, "data": None}
_CEOS_CACHE: Dict[str, Any] = {"ts": 0.0, "data": None}
_BANKS_CACHE: Dict[str, Any] = {"ts": 0.0, "data": None}
_SEC_13F_CACHE: Dict[str, Any] = {}
_TRADERS_CACHE: Dict[str, Any] = {"ts": 0.0, "data": None}

SEC_HEADERS = {"User-Agent": "IOLTerminal research@iolterminal.local"}

ICONIC_CEO_SYMBOLS: List[str] = [
    "NVDA", "AAPL", "MSFT", "META", "AMZN", "TSLA", "GOOGL",
    "JPM", "PLTR", "CRM", "ORCL", "NFLX", "AMD", "LLY",
]

BANK_WATCH_SYMBOLS: List[str] = [
    "NVDA", "AAPL", "MSFT", "AMZN", "GOOGL", "META", "TSLA", "AMD",
    "AVGO", "PLTR", "JPM", "KO", "LLY", "YPF", "MELI", "VIST",
]

SEC_13F_FUNDS: Dict[str, Dict[str, str]] = {
    "berkshire": {"id": "berkshire", "name": "Berkshire Hathaway", "manager": "Warren Buffett", "cik": "0001067983"},
    "bridgewater": {"id": "bridgewater", "name": "Bridgewater Associates", "manager": "Ray Dalio", "cik": "0001350694"},
    "appaloosa": {"id": "appaloosa", "name": "Appaloosa Management", "manager": "David Tepper", "cik": "0001656456"},
    "coatue": {"id": "coatue", "name": "Coatue Management", "manager": "Philippe Laffont", "cik": "0001135730"},
    "ark": {"id": "ark", "name": "ARK Invest", "manager": "Cathie Wood", "cik": "0001697748"},
    "pershing": {"id": "pershing", "name": "Pershing Square", "manager": "Bill Ackman", "cik": "0001336528"},
}

INDEX_UNIVERSES: Dict[str, Dict[str, Any]] = {
    "sp500": {
        "id": "sp500",
        "label": "S&P 500",
        "region": "EE.UU.",
        "benchmark": "^GSPC",
        "symbols": [
            "NVDA", "AAPL", "MSFT", "AMZN", "GOOGL", "META", "BRK-B", "TSLA",
            "AVGO", "LLY", "JPM", "V", "XOM", "UNH", "MA", "COST", "HD", "PG",
            "WMT", "JNJ", "NFLX", "BAC", "CRM", "ABBV", "CVX", "KO", "ORCL",
            "AMD", "MRK", "PEP", "CSCO", "MCD", "IBM", "CAT", "GE", "NEE",
        ],
    },
    "nasdaq100": {
        "id": "nasdaq100",
        "label": "Nasdaq 100",
        "region": "Tech / Growth",
        "benchmark": "^IXIC",
        "symbols": [
            "NVDA", "AAPL", "MSFT", "AMZN", "META", "AVGO", "TSLA", "GOOGL",
            "COST", "NFLX", "AMD", "TMUS", "CSCO", "LIN", "ISRG", "PEP",
            "ADBE", "QCOM", "TXN", "INTU", "AMGN", "BKNG", "AMAT", "HON",
            "PANW", "MU", "ARM", "MELI", "PLTR", "CRWD",
        ],
    },
    "dow30": {
        "id": "dow30",
        "label": "Dow Jones 30",
        "region": "Industriales EE.UU.",
        "benchmark": "^DJI",
        "symbols": [
            "AAPL", "AMGN", "AMZN", "AXP", "BA", "CAT", "CRM", "CSCO", "CVX",
            "DIS", "GS", "HD", "HON", "IBM", "JNJ", "JPM", "KO", "MCD", "MMM",
            "MRK", "MSFT", "NKE", "NVDA", "PG", "SHW", "TRV", "UNH", "V", "VZ",
            "WMT",
        ],
    },
    "merval": {
        "id": "merval",
        "label": "S&P Merval (ARG)",
        "region": "Argentina",
        "benchmark": "^MERV",
        "symbols": [
            "YPF", "GGAL", "BMA", "PAM", "VIST", "TGS", "CEPU", "BBAR", "SUPV",
            "LOMA", "TEO", "EDN", "CRESY", "IRS", "MELI", "GLOB", "DESP", "TX",
            "ALUA.BA", "BYMA.BA", "COME.BA", "TRAN.BA",
        ],
    },
    "latam": {
        "id": "latam",
        "label": "LatAm & Brasil",
        "region": "Emergentes LatAm",
        "benchmark": "EWZ",
        "symbols": [
            "VALE", "PBR", "ITUB", "NU", "BBD", "ABEV", "EBR", "SBS", "GGB",
            "SQM", "BSAC", "BCH", "EC", "CIB", "AMX", "FMX", "PAC", "ASR",
            "CPA", "PAGS",
        ],
    },
    "global": {
        "id": "global",
        "label": "Europa & Asia",
        "region": "Global Ex-US",
        "benchmark": "VEU",
        "symbols": [
            "TSM", "ASML", "NVO", "SAP", "TM", "SHEL", "AZN", "HSBC", "NVS",
            "BABA", "SONY", "TTE", "UL", "BP", "RIO", "BHP", "SHOP", "SPOT",
            "PDD", "SNY", "SAN", "RY",
        ],
    },
}

CORR_DIVERSE_POOL: List[str] = [
    "NVDA", "MSFT", "AAPL", "KO", "PG", "JNJ", "WMT", "XOM", "CVX", "JPM",
    "LLY", "NEE", "NEM", "AEM", "YPF", "MELI", "VALE", "BABA", "VZ", "TLT",
    "GLD", "UUP", "VIXY", "SH", "SQQQ",
]


class YahooLiveClient:
    """Async Yahoo Finance client managing browser-impersonated session cookies and crumb."""

    def __init__(self) -> None:
        self._session: Optional[AsyncSession] = None
        self._crumb: Optional[str] = None
        self._lock = asyncio.Lock()

    async def _ensure_session(self) -> AsyncSession:
        if self._session is None:
            self._session = AsyncSession(impersonate="chrome")
        return self._session

    async def get_crumb(self, force_refresh: bool = False) -> Optional[str]:
        async with self._lock:
            if self._crumb and not force_refresh:
                return self._crumb
            session = await self._ensure_session()
            try:
                try:
                    await session.get("https://query2.finance.yahoo.com/v1/finance/search?q=AAPL", timeout=5)
                except Exception:
                    await session.get("https://fc.yahoo.com", timeout=5)
                resp = await session.get("https://query1.finance.yahoo.com/v1/test/getcrumb", timeout=6)
                if resp.status_code == 200 and resp.text and "Too Many" not in resp.text:
                    self._crumb = resp.text.strip()
                    return self._crumb
            except Exception:
                pass
            return None

    async def get_json(self, url: str, params: Optional[Dict[str, Any]] = None, needs_crumb: bool = False) -> Optional[Dict[str, Any]]:
        session = await self._ensure_session()
        req_params = dict(params or {})
        if needs_crumb:
            crumb = await self.get_crumb()
            if not crumb:
                return None
            req_params["crumb"] = crumb

        try:
            resp = await session.get(url, params=req_params, timeout=8)
            if needs_crumb and resp.status_code in (401, 403):
                crumb = await self.get_crumb(force_refresh=True)
                if not crumb:
                    return None
                req_params["crumb"] = crumb
                resp = await session.get(url, params=req_params, timeout=8)
            if resp.status_code == 200:
                return resp.json()
        except Exception:
            return None
        return None


yahoo_client = YahooLiveClient()


def _fmt_or_none(obj: Optional[Dict[str, Any]], key: str) -> Optional[str]:
    if not isinstance(obj, dict):
        return None
    val = obj.get(key)
    if isinstance(val, dict):
        return val.get("fmt") or (str(val["raw"]) if val.get("raw") is not None else None)
    if val is not None:
        return str(val)
    return None


def _raw_or_none(obj: Optional[Dict[str, Any]], key: str) -> Optional[float]:
    if not isinstance(obj, dict):
        return None
    val = obj.get(key)
    if isinstance(val, dict) and val.get("raw") is not None:
        try:
            return float(val["raw"])
        except (TypeError, ValueError):
            return None
    if isinstance(val, (int, float)):
        return float(val)
    return None


async def fetch_dolar_rates() -> Dict[str, float]:
    now = datetime.now().timestamp()
    if _DOLAR_CACHE["data"] and (now - _DOLAR_CACHE["ts"] < 180):
        return _DOLAR_CACHE["data"]

    rates: Dict[str, float] = {}
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.get("https://dolarapi.com/v1/dolares")
            if resp.status_code == 200:
                for item in resp.json():
                    casa = (item.get("casa") or "").lower()
                    venta = float(item.get("venta") or 0)
                    if venta > 0:
                        if "contadoconliqui" in casa:
                            rates["ccl"] = venta
                        elif "bolsa" in casa:
                            rates["mep"] = venta
                        elif "oficial" in casa:
                            rates["oficial"] = venta
                        elif "mayorista" in casa:
                            rates["mayorista"] = venta
    except Exception:
        pass

    if rates:
        _DOLAR_CACHE["ts"] = now
        _DOLAR_CACHE["data"] = rates
    return rates or (_DOLAR_CACHE["data"] or {})


async def fetch_openbb_macro_data() -> Dict[str, Any]:
    """Fetch live US Treasury Yield Curve, SOFR, and Fama-French factors via OpenBB."""
    now = datetime.now().timestamp()
    if _MACRO_CACHE["data"] and (now - _MACRO_CACHE["ts"] < 900):
        return _MACRO_CACHE["data"]

    yield_curve: List[Dict[str, Any]] = []
    sofr_pct: Optional[float] = None
    famafrench: Dict[str, Any] = {}

    async def load_yc():
        nonlocal yield_curve
        try:
            yc_fetcher = openbb_federal_reserve.federal_reserve_provider.fetcher_dict["FederalReserveYieldCurve"]
            yc_res = await asyncio.wait_for(yc_fetcher.fetch_data({}, {}), timeout=4.5)
            parsed = []
            for item in yc_res or []:
                d = item.model_dump() if hasattr(item, "model_dump") else dict(item)
                rate_val = float(d.get("rate") or 0.0)
                parsed.append(
                    {
                        "maturity": str(d.get("maturity", "")),
                        "maturity_years": float(d.get("maturity_years") or 1.0),
                        "rate_pct": round(rate_val * 100.0 if rate_val < 1.0 else rate_val, 2),
                    }
                )
            yield_curve = parsed
        except Exception:
            pass

    async def load_sofr():
        nonlocal sofr_pct
        try:
            sofr_fetcher = openbb_federal_reserve.federal_reserve_provider.fetcher_dict["FederalReserveSOFR"]
            sofr_res = await asyncio.wait_for(sofr_fetcher.fetch_data({}, {}), timeout=4.5)
            if sofr_res:
                last_s = sofr_res[-1].model_dump() if hasattr(sofr_res[-1], "model_dump") else dict(sofr_res[-1])
                r_val = float(last_s.get("rate") or 0.0)
                sofr_pct = round(r_val * 100.0 if r_val < 1.0 else r_val, 2)
        except Exception:
            pass

    async def load_ff():
        nonlocal famafrench
        try:
            ff_fetcher = openbb_famafrench.famafrench_provider.fetcher_dict["FamaFrenchFactors"]
            ff_res = await asyncio.wait_for(ff_fetcher.fetch_data({"frequency": "monthly"}, {}), timeout=4.5)
            records = getattr(ff_res, "result", ff_res)
            if records:
                last_ff = records[-1].model_dump() if hasattr(records[-1], "model_dump") else dict(records[-1])
                famafrench = {
                    "date": str(last_ff.get("date", "")),
                    "mkt_rf": round(float(last_ff.get("mkt_rf") or 0.0), 2),
                    "smb": round(float(last_ff.get("smb") or 0.0), 2),
                    "hml": round(float(last_ff.get("hml") or 0.0), 2),
                    "rf": round(float(last_ff.get("rf") or 0.0), 2),
                }
        except Exception:
            pass

    await asyncio.gather(load_yc(), load_sofr(), load_ff())
    data = {
        "yield_curve": yield_curve,
        "sofr_rate": sofr_pct,
        "famafrench": famafrench,
    }
    if yield_curve or sofr_pct is not None:
        _MACRO_CACHE["ts"] = now
        _MACRO_CACHE["data"] = data
    return data


async def search_live(query: str) -> List[Dict[str, str]]:
    """Query Yahoo Finance live search API for any global stock, ETF, ADR, index, or crypto."""
    q = query.strip()
    if not q:
        return []
    key = q.upper()
    now = datetime.now().timestamp()
    cached = _SEARCH_CACHE.get(key)
    if cached and (now - cached["ts"] < 180):
        return cached["results"]

    payload = await yahoo_client.get_json(
        "https://query2.finance.yahoo.com/v1/finance/search",
        params={"q": q, "quotesCount": 12, "newsCount": 0},
    )
    results: List[Dict[str, str]] = []
    seen = set()
    allowed = {"EQUITY", "ETF", "INDEX", "CRYPTOCURRENCY", "MUTUALFUND", "FUTURE"}
    if payload:
        for item in payload.get("quotes", []):
            qtype = (item.get("quoteType") or "").upper()
            sym = (item.get("symbol") or "").upper()
            if not sym or qtype not in allowed or sym in seen:
                continue
            seen.add(sym)
            exch_code = (item.get("exchange") or "").upper()
            exch_name = EXCHANGE_LABELS.get(exch_code, item.get("exchDisp") or exch_code or "Mercado")
            name = item.get("shortname") or item.get("longname") or sym
            results.append(
                {
                    "symbol": sym,
                    "name": name,
                    "exchange": exch_name,
                    "type": qtype,
                }
            )
    _SEARCH_CACHE[key] = {"ts": now, "results": results}
    return results


PERIOD_CONFIG: Dict[str, tuple] = {
    "1D": ("1d", "5m", "%H:%M", 252 * 78, "1 Día"),
    "5D": ("5d", "15m", "%d/%m %H:%M", 252 * 26, "5 Días"),
    "1M": ("1mo", "1d", "%Y-%m-%d", 252, "1 Mes"),
    "3M": ("3mo", "1d", "%Y-%m-%d", 252, "3 Meses"),
    "6M": ("6mo", "1d", "%Y-%m-%d", 252, "6 Meses"),
    "YTD": ("ytd", "1d", "%Y-%m-%d", 252, "YTD"),
    "1A": ("1y", "1d", "%Y-%m-%d", 252, "1 Año"),
    "5A": ("5y", "1wk", "%Y-%m-%d", 52, "5 Años"),
    "MAX": ("max", "1mo", "%Y-%m", 12, "Máximo"),
}


async def _fetch_chart_raw(
    symbol: str,
    range_str: str = "1y",
    interval: str = "1d",
    period1: Optional[int] = None,
    period2: Optional[int] = None,
) -> Optional[Dict[str, Any]]:
    params: Dict[str, Any] = {"interval": interval}
    if period1 is not None and period2 is not None:
        params["period1"] = period1
        params["period2"] = period2
    else:
        params["range"] = range_str

    data = await yahoo_client.get_json(
        f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
        params=params,
    )
    if not data:
        return None
    return (data.get("chart", {}).get("result") or [None])[0]


def _parse_chart_df(chart_res: Dict[str, Any], date_fmt: str = "%Y-%m-%d") -> Optional[pd.DataFrame]:
    timestamps = chart_res.get("timestamp") or []
    quotes = (chart_res.get("indicators", {}).get("quote") or [{}])[0]
    closes_raw = quotes.get("close") or []
    highs_raw = quotes.get("high") or []
    lows_raw = quotes.get("low") or []
    opens_raw = quotes.get("open") or []
    vols_raw = quotes.get("volume") or []

    rows = []
    for idx, ts in enumerate(timestamps):
        c = closes_raw[idx] if idx < len(closes_raw) else None
        if c is None:
            continue
        h = highs_raw[idx] if idx < len(highs_raw) and highs_raw[idx] is not None else c
        l = lows_raw[idx] if idx < len(lows_raw) and lows_raw[idx] is not None else c
        o = opens_raw[idx] if idx < len(opens_raw) and opens_raw[idx] is not None else c
        v = vols_raw[idx] if idx < len(vols_raw) and vols_raw[idx] is not None else 0
        rows.append(
            {
                "date": datetime.fromtimestamp(ts).strftime(date_fmt),
                "open": float(o),
                "high": float(h),
                "low": float(l),
                "close": float(c),
                "volume": int(v),
            }
        )
    if not rows:
        return None
    if len(rows) == 1:
        rows.append(dict(rows[0]))
    return pd.DataFrame(rows)


def _summarize_period_df(
    symbol: str,
    df: pd.DataFrame,
    meta: Dict[str, Any],
    period_code: str,
    period_label: str,
    ann_factor: float,
) -> Dict[str, Any]:
    closes = df["close"].astype(float)
    highs = df["high"].astype(float)
    lows = df["low"].astype(float)
    vols = df["volume"].astype(int)

    end_price = round(float(meta.get("regularMarketPrice") or closes.iloc[-1]) if period_code == "1D" else float(closes.iloc[-1]), 2)
    start_price = round(float(meta.get("chartPreviousClose") or closes.iloc[0]) if period_code == "1D" else float(closes.iloc[0]), 2)
    change_abs = round(end_price - start_price, 2)
    change_pct = round(((end_price / start_price) - 1.0) * 100.0, 2) if start_price > 0 else 0.0

    pct_rets = closes.pct_change().dropna()
    volatility_pct = round(float(pct_rets.std() * math.sqrt(ann_factor) * 100.0), 2) if len(pct_rets) > 2 else 0.0
    max_drawdown_pct = round(float(((closes / closes.cummax()) - 1.0).min() * 100.0), 2)

    return {
        "symbol": symbol,
        "period": period_code,
        "period_label": period_label,
        "start_price": start_price,
        "end_price": end_price,
        "change_abs": change_abs,
        "change_pct": change_pct,
        "high": round(float(highs.max()), 2),
        "low": round(float(lows.min()), 2),
        "volume": int(vols.sum()),
        "volatility_pct": volatility_pct,
        "max_drawdown_pct": max_drawdown_pct,
        "series": {
            "dates": df["date"].tolist(),
            "close": [round(float(x), 2) for x in closes],
        },
    }


async def fetch_period_history(
    symbol: str,
    period: str = "1A",
    start: Optional[str] = None,
    end: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    sym = symbol.strip().upper()
    if start and end:
        try:
            dt_start = datetime.strptime(start, "%Y-%m-%d")
            dt_end = datetime.strptime(end, "%Y-%m-%d").replace(hour=23, minute=59, second=59)
        except ValueError:
            return None
        if dt_end < dt_start:
            return None
        days = (dt_end - dt_start).days
        if days <= 2:
            interval, date_fmt, ann_factor = "5m", "%d/%m %H:%M", 252 * 78
        elif days <= 10:
            interval, date_fmt, ann_factor = "15m", "%d/%m %H:%M", 252 * 26
        elif days <= 730:
            interval, date_fmt, ann_factor = "1d", "%Y-%m-%d", 252
        else:
            interval, date_fmt, ann_factor = "1wk", "%Y-%m-%d", 52

        chart_res = await _fetch_chart_raw(
            sym,
            interval=interval,
            period1=int(dt_start.timestamp()),
            period2=int(dt_end.timestamp()),
        )
        if not chart_res and interval in ("5m", "15m"):
            interval, date_fmt, ann_factor = "1d", "%Y-%m-%d", 252
            chart_res = await _fetch_chart_raw(
                sym,
                interval=interval,
                period1=int(dt_start.timestamp()),
                period2=int(dt_end.timestamp()),
            )
        if not chart_res:
            return None
        df = _parse_chart_df(chart_res, date_fmt=date_fmt)
        if df is None:
            return None
        return _summarize_period_df(
            symbol=str((chart_res.get("meta") or {}).get("symbol") or sym).upper(),
            df=df,
            meta=chart_res.get("meta") or {},
            period_code="CUSTOM",
            period_label=f"{start} → {end}",
            ann_factor=ann_factor,
        )

    period_code = period.strip().upper()
    rng, interval, date_fmt, ann_factor, period_label = PERIOD_CONFIG.get(period_code, PERIOD_CONFIG["1A"])
    chart_res = await _fetch_chart_raw(sym, range_str=rng, interval=interval)
    df = _parse_chart_df(chart_res, date_fmt=date_fmt) if chart_res else None
    if df is None and interval in ("5m", "15m"):
        chart_res = await _fetch_chart_raw(sym, range_str=rng, interval="1h")
        df = _parse_chart_df(chart_res, date_fmt="%d/%m %H:%M") if chart_res else None
        ann_factor = 252 * 7
    if not chart_res or df is None:
        return None
    return _summarize_period_df(
        symbol=str((chart_res.get("meta") or {}).get("symbol") or sym).upper(),
        df=df,
        meta=chart_res.get("meta") or {},
        period_code=period_code if period_code in PERIOD_CONFIG else "1A",
        period_label=period_label,
        ann_factor=ann_factor,
    )


_SUMMARY_CACHE: Dict[str, Any] = {}
BA_ADR_MAP = {
    "YPFD": "YPF",
    "PAMP": "PAM",
    "TXAR": "TX",
    "CRES": "CRESY",
    "IRSA": "IRS",
    "TECO2": "TEO",
    "TGSU2": "TGS",
}
ACTION_ES_MAP = {
    "up": "Sube",
    "down": "Baja",
    "init": "Inicia",
    "main": "Mantiene",
    "reit": "Reitera",
}


def _map_rating_label(rec_key: Optional[str], strong_buy: int, buy: int, hold: int, sell: int, strong_sell: int) -> str:
    key = (rec_key or "").lower()
    if key == "strong_buy":
        return "Compra Fuerte"
    if key == "buy":
        return "Comprar"
    if key == "hold":
        return "Mantener"
    if key == "underperform" or key == "sell":
        return "Vender"
    if key == "strong_sell":
        return "Venta Fuerte"
    total = strong_buy + buy + hold + sell + strong_sell
    if total == 0:
        return "Sin Consenso"
    bull = strong_buy + buy
    bear = sell + strong_sell
    if strong_buy > buy and bull > total * 0.6:
        return "Compra Fuerte"
    if bull > hold and bull > bear:
        return "Comprar"
    if bear > hold and bear > bull:
        return "Vender"
    return "Mantener"


def _parse_ownership_list(items: List[Dict[str, Any]], limit: int) -> List[Dict[str, Any]]:
    out = []
    for item in (items or [])[:limit]:
        org = item.get("organization")
        if not org:
            continue
        out.append(
            {
                "organization": org,
                "pct_held": _fmt_or_none(item, "pctHeld") or "—",
                "shares": _fmt_or_none(item, "position") or "—",
                "value": _fmt_or_none(item, "value") or "—",
                "pct_change": _fmt_or_none(item, "pctChange") or "0.00%",
                "pct_change_raw": _raw_or_none(item, "pctChange") or 0.0,
                "report_date": _fmt_or_none(item, "reportDate") or "",
            }
        )
    return out


async def _fetch_quote_summary_bundle(symbol: str) -> Dict[str, Any]:
    sym_up = symbol.upper()
    now = datetime.now().timestamp()
    cached = _SUMMARY_CACHE.get(sym_up)
    if cached and (now - cached["ts"] < 180):
        return cached["data"]

    mods = (
        "price,summaryDetail,defaultKeyStatistics,financialData,assetProfile,"
        "institutionOwnership,fundOwnership,majorHoldersBreakdown,recommendationTrend,upgradeDowngradeHistory"
    )
    data = await yahoo_client.get_json(
        f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{sym_up}",
        params={"modules": mods},
        needs_crumb=True,
    )
    res = ((data or {}).get("quoteSummary", {}).get("result") or [None])[0]
    if not res:
        return {"fundamentals": {}, "investor_consensus": {}}

    price_m = res.get("price") or {}
    sd = res.get("summaryDetail") or {}
    ks = res.get("defaultKeyStatistics") or {}
    fd = res.get("financialData") or {}
    ap = res.get("assetProfile") or {}
    mh = res.get("majorHoldersBreakdown") or {}
    inst_list = _parse_ownership_list(((res.get("institutionOwnership") or {}).get("ownershipList") or []), 10)
    fund_list = _parse_ownership_list(((res.get("fundOwnership") or {}).get("ownershipList") or []), 8)
    trend0 = (((res.get("recommendationTrend") or {}).get("trend") or [{}])[0]) or {}
    ud_hist = ((res.get("upgradeDowngradeHistory") or {}).get("history") or [])[:10]

    target_mean_raw = _raw_or_none(fd, "targetMeanPrice")
    target_low_raw = _raw_or_none(fd, "targetLowPrice")
    target_high_raw = _raw_or_none(fd, "targetHighPrice")
    target_median_raw = _raw_or_none(fd, "targetMedianPrice")
    curr_raw = _raw_or_none(fd, "currentPrice") or _raw_or_none(price_m, "regularMarketPrice")
    target_currency = price_m.get("currency") or "USD"
    underlying_symbol = None

    # Fallback to underlying ADR for .BA tickers when institutional/analyst breakdown is absent locally
    if sym_up.endswith(".BA") and not inst_list:
        base_code = sym_up[:-3]
        adr_sym = BA_ADR_MAP.get(base_code, base_code)
        adr_mods = "institutionOwnership,fundOwnership,majorHoldersBreakdown,recommendationTrend,upgradeDowngradeHistory,financialData,price"
        adr_data = await yahoo_client.get_json(
            f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{adr_sym}",
            params={"modules": adr_mods},
            needs_crumb=True,
        )
        adr_res = ((adr_data or {}).get("quoteSummary", {}).get("result") or [None])[0]
        if adr_res:
            underlying_symbol = adr_sym
            mh = adr_res.get("majorHoldersBreakdown") or mh
            inst_list = _parse_ownership_list(((adr_res.get("institutionOwnership") or {}).get("ownershipList") or []), 10)
            fund_list = _parse_ownership_list(((adr_res.get("fundOwnership") or {}).get("ownershipList") or []), 8)
            adr_trend = (((adr_res.get("recommendationTrend") or {}).get("trend") or [{}])[0]) or {}
            if adr_trend:
                trend0 = adr_trend
            adr_ud = ((adr_res.get("upgradeDowngradeHistory") or {}).get("history") or [])[:10]
            if adr_ud:
                ud_hist = adr_ud
            adr_fd = adr_res.get("financialData") or {}
            adr_price = adr_res.get("price") or {}
            if _raw_or_none(adr_fd, "targetMeanPrice"):
                target_mean_raw = _raw_or_none(adr_fd, "targetMeanPrice")
                target_low_raw = _raw_or_none(adr_fd, "targetLowPrice")
                target_high_raw = _raw_or_none(adr_fd, "targetHighPrice")
                target_median_raw = _raw_or_none(adr_fd, "targetMedianPrice")
                curr_raw = _raw_or_none(adr_fd, "currentPrice") or _raw_or_none(adr_price, "regularMarketPrice") or curr_raw
                target_currency = adr_price.get("currency") or "USD"

    upside_pct = None
    if target_mean_raw and curr_raw and curr_raw > 0:
        upside_pct = round(((target_mean_raw / curr_raw) - 1.0) * 100.0, 2)

    rec_key = (fd.get("recommendationKey") or "").replace("_", " ").upper() or None
    sb = int(trend0.get("strongBuy") or 0)
    b = int(trend0.get("buy") or 0)
    h = int(trend0.get("hold") or 0)
    s = int(trend0.get("sell") or 0)
    ss = int(trend0.get("strongSell") or 0)
    tot_analysts = sb + b + h + s + ss

    firm_actions = []
    for u in ud_hist:
        firm = u.get("firm")
        if not firm:
            continue
        ts = u.get("epochGradeDate")
        dt_str = datetime.fromtimestamp(ts).strftime("%Y-%m-%d") if ts else ""
        act_raw = (u.get("action") or "").lower()
        pt = u.get("currentPriceTarget")
        firm_actions.append(
            {
                "date": dt_str,
                "firm": firm,
                "action": ACTION_ES_MAP.get(act_raw, "Actualiza"),
                "to_grade": u.get("toGrade") or "—",
                "from_grade": u.get("fromGrade") or "",
                "price_target": round(float(pt), 2) if isinstance(pt, (int, float)) and pt > 0 else None,
            }
        )

    fundamentals = {
        "market_cap": _fmt_or_none(price_m, "marketCap") or _fmt_or_none(sd, "totalAssets"),
        "enterprise_value": _fmt_or_none(ks, "enterpriseValue"),
        "trailing_pe": _fmt_or_none(sd, "trailingPE"),
        "forward_pe": _fmt_or_none(sd, "forwardPE") or _fmt_or_none(ks, "forwardPE"),
        "peg_ratio": _fmt_or_none(ks, "pegRatio"),
        "price_to_book": _fmt_or_none(ks, "priceToBook"),
        "ev_to_ebitda": _fmt_or_none(ks, "enterpriseToEbitda"),
        "dividend_yield": _fmt_or_none(sd, "dividendYield") or _fmt_or_none(sd, "trailingAnnualDividendYield"),
        "beta": _fmt_or_none(sd, "beta") or _fmt_or_none(ks, "beta"),
        "total_revenue": _fmt_or_none(fd, "totalRevenue"),
        "revenue_growth": _fmt_or_none(fd, "revenueGrowth"),
        "gross_margins": _fmt_or_none(fd, "grossMargins"),
        "operating_margins": _fmt_or_none(fd, "operatingMargins"),
        "profit_margins": _fmt_or_none(fd, "profitMargins"),
        "roe": _fmt_or_none(fd, "returnOnEquity"),
        "roa": _fmt_or_none(fd, "returnOnAssets"),
        "eps_trailing": _fmt_or_none(ks, "trailingEps"),
        "eps_forward": _fmt_or_none(ks, "forwardEps"),
        "total_cash": _fmt_or_none(fd, "totalCash"),
        "total_debt": _fmt_or_none(fd, "totalDebt"),
        "debt_to_equity": _fmt_or_none(fd, "debtToEquity"),
        "free_cashflow": _fmt_or_none(fd, "freeCashflow"),
        "target_mean": _fmt_or_none(fd, "targetMeanPrice"),
        "target_high": _fmt_or_none(fd, "targetHighPrice"),
        "target_low": _fmt_or_none(fd, "targetLowPrice"),
        "upside_pct": upside_pct,
        "recommendation": rec_key,
        "num_analysts": _fmt_or_none(fd, "numberOfAnalystOpinions"),
        "sector": ap.get("sector"),
        "industry": ap.get("industry"),
        "country": ap.get("country"),
        "employees": f"{ap['fullTimeEmployees']:,}".replace(",", ".") if ap.get("fullTimeEmployees") else None,
        "website": ap.get("website"),
    }

    investor_consensus = {
        "underlying_symbol": underlying_symbol,
        "holders_summary": {
            "institutions_pct": _fmt_or_none(mh, "institutionsPercentHeld") or "—",
            "insiders_pct": _fmt_or_none(mh, "insidersPercentHeld") or "—",
            "institutions_count": _fmt_or_none(mh, "institutionsCount") or "—",
        },
        "institutions": inst_list,
        "funds": fund_list,
        "analyst_ratings": {
            "strong_buy": sb,
            "buy": b,
            "hold": h,
            "sell": s,
            "strong_sell": ss,
            "total_analysts": tot_analysts,
            "consensus_label": _map_rating_label(fd.get("recommendationKey"), sb, b, h, s, ss),
            "recommendation_mean": _raw_or_none(fd, "recommendationMean"),
        },
        "price_targets": {
            "currency": target_currency,
            "current": round(curr_raw, 2) if curr_raw else None,
            "low": round(target_low_raw, 2) if target_low_raw else None,
            "mean": round(target_mean_raw, 2) if target_mean_raw else None,
            "median": round(target_median_raw, 2) if target_median_raw else None,
            "high": round(target_high_raw, 2) if target_high_raw else None,
            "upside_pct": upside_pct,
        },
        "firm_actions": firm_actions,
    }

    out = {"fundamentals": fundamentals, "investor_consensus": investor_consensus}
    _SUMMARY_CACHE[sym_up] = {"ts": now, "data": out}
    return out


def _verdict_label(buy: int, sell: int) -> str:
    diff = buy - sell
    total = buy + sell
    if total == 0:
        return "Neutral"
    if diff >= max(3, int(total * 0.5)):
        return "Compra Fuerte"
    if diff > 0:
        return "Comprar"
    if diff <= -max(3, int(total * 0.5)):
        return "Venta Fuerte"
    if diff < 0:
        return "Vender"
    return "Neutral"


def _compute_technical_consensus(df: pd.DataFrame) -> Dict[str, Any]:
    closes = df["close"].astype(float)
    highs = df["high"].astype(float)
    lows = df["low"].astype(float)
    last_close = float(closes.iloc[-1])

    ma_buy = ma_sell = 0
    for length in (10, 20, 50, 100, 200):
        if len(closes) >= length:
            ema_s = ta.ema(closes, length=length)
            sma_s = ta.sma(closes, length=length)
            for series in (ema_s, sma_s):
                if series is not None and not pd.isna(series.iloc[-1]):
                    if last_close > float(series.iloc[-1]):
                        ma_buy += 1
                    else:
                        ma_sell += 1

    osc_buy = osc_neutral = osc_sell = 0
    rsi_s = ta.rsi(closes, length=14)
    if rsi_s is not None and not pd.isna(rsi_s.iloc[-1]):
        rv = float(rsi_s.iloc[-1])
        if rv < 35:
            osc_buy += 1
        elif rv > 68:
            osc_sell += 1
        else:
            osc_neutral += 1

    macd_df = ta.macd(closes, fast=12, slow=26, signal=9)
    if macd_df is not None and not macd_df.empty:
        hcol = [c for c in macd_df.columns if c.startswith("MACDh_")][0]
        hv = float(macd_df[hcol].bfill().iloc[-1])
        if hv > 0:
            osc_buy += 1
        elif hv < 0:
            osc_sell += 1
        else:
            osc_neutral += 1

    stoch_df = ta.stoch(highs, lows, closes, k=14, d=3, smooth_k=3)
    if stoch_df is not None and not stoch_df.empty:
        kcol = [c for c in stoch_df.columns if c.startswith("STOCHk_")][0]
        kv = float(stoch_df[kcol].bfill().iloc[-1])
        if kv < 25:
            osc_buy += 1
        elif kv > 75:
            osc_sell += 1
        else:
            osc_neutral += 1

    cci_s = ta.cci(highs, lows, closes, length=20)
    if cci_s is not None and not pd.isna(cci_s.iloc[-1]):
        cv = float(cci_s.iloc[-1])
        if cv < -100:
            osc_buy += 1
        elif cv > 100:
            osc_sell += 1
        else:
            osc_neutral += 1

    roc_s = ta.roc(closes, length=10)
    if roc_s is not None and not pd.isna(roc_s.iloc[-1]):
        rocv = float(roc_s.iloc[-1])
        if rocv > 0.5:
            osc_buy += 1
        elif rocv < -0.5:
            osc_sell += 1
        else:
            osc_neutral += 1

    tot_buy = ma_buy + osc_buy
    tot_sell = ma_sell + osc_sell
    return {
        "ma_summary": {"buy": ma_buy, "neutral": 0, "sell": ma_sell, "label": _verdict_label(ma_buy, ma_sell)},
        "osc_summary": {"buy": osc_buy, "neutral": osc_neutral, "sell": osc_sell, "label": _verdict_label(osc_buy, osc_sell)},
        "overall": {"buy": tot_buy, "neutral": osc_neutral, "sell": tot_sell, "label": _verdict_label(tot_buy, tot_sell)},
    }


async def _fetch_news(symbol: str) -> List[Dict[str, str]]:
    data = await yahoo_client.get_json(
        "https://query2.finance.yahoo.com/v1/finance/search",
        params={"q": symbol, "quotesCount": 0, "newsCount": 8},
    )
    items = []
    if data:
        for n in data.get("news", []):
            title = n.get("title")
            link = n.get("link")
            if not title or not link:
                continue
            ts = n.get("providerPublishTime")
            pub_str = datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M") if ts else ""
            items.append(
                {
                    "title": title,
                    "publisher": n.get("publisher") or "Mercado",
                    "link": link,
                    "published_at": pub_str,
                }
            )
    return items


def _build_live_quote_payload(
    chart_res: Dict[str, Any],
    df: pd.DataFrame,
    fundamentals: Dict[str, Any],
    news: List[Dict[str, str]],
    ccl: Optional[float],
    rf_sofr_pct: Optional[float],
) -> Dict[str, Any]:
    meta_raw = chart_res.get("meta") or {}
    closes = df["close"].astype(float)
    highs = df["high"].astype(float)
    lows = df["low"].astype(float)

    symbol = str(meta_raw.get("symbol") or "").upper()
    currency = str(meta_raw.get("currency") or "USD").upper()
    price = float(meta_raw.get("regularMarketPrice") or closes.iloc[-1])
    prev_close = float(closes.iloc[-2]) if len(closes) >= 2 else float(meta_raw.get("chartPreviousClose") or price)
    daily_chg = ((price / prev_close) - 1.0) * 100.0 if prev_close > 0 else 0.0

    price_ars = round(price if currency == "ARS" else (price * ccl if ccl else price), 2)
    price_usd = round((price / ccl if (currency == "ARS" and ccl) else (price if currency != "ARS" else 0.0)), 2)

    rsi_s = ta.rsi(closes, length=14)
    bb_df = ta.bbands(closes, length=20, std=2.0)
    macd_df = ta.macd(closes, fast=12, slow=26, signal=9)
    ema20_s = ta.ema(closes, length=20)
    ema50_s = ta.ema(closes, length=50)
    sma200_s = ta.sma(closes, length=200) if len(closes) >= 200 else None
    atr_s = ta.atr(highs, lows, closes, length=14)

    last_close = float(closes.iloc[-1])
    rsi_val = round(float(rsi_s.iloc[-1]), 2) if rsi_s is not None and not pd.isna(rsi_s.iloc[-1]) else 50.0
    ema20_val = round(float(ema20_s.iloc[-1]), 2) if ema20_s is not None and not pd.isna(ema20_s.iloc[-1]) else price
    ema50_val = round(float(ema50_s.iloc[-1]), 2) if ema50_s is not None and not pd.isna(ema50_s.iloc[-1]) else price
    sma200_val = round(float(sma200_s.iloc[-1]), 2) if sma200_s is not None and not pd.isna(sma200_s.iloc[-1]) else None
    atr_val = round(float(atr_s.iloc[-1]), 2) if atr_s is not None and not pd.isna(atr_s.iloc[-1]) else 0.0

    if bb_df is not None and not bb_df.empty:
        bbl_col = [c for c in bb_df.columns if c.startswith("BBL_")][0]
        bbm_col = [c for c in bb_df.columns if c.startswith("BBM_")][0]
        bbu_col = [c for c in bb_df.columns if c.startswith("BBU_")][0]
        bbp_col = [c for c in bb_df.columns if c.startswith("BBP_")][0]
        bb_lower = round(float(bb_df[bbl_col].bfill().iloc[-1]), 2)
        bb_mid = round(float(bb_df[bbm_col].bfill().iloc[-1]), 2)
        bb_upper = round(float(bb_df[bbu_col].bfill().iloc[-1]), 2)
        bb_pct = round(float(bb_df[bbp_col].bfill().iloc[-1]) * 100.0, 1)
        tail_bbu = [round(float(x), 2) for x in bb_df[bbu_col].bfill()]
        tail_bbl = [round(float(x), 2) for x in bb_df[bbl_col].bfill()]
    else:
        bb_lower = bb_mid = bb_upper = round(price, 2)
        bb_pct = 50.0
        tail_bbu = [round(float(x), 2) for x in closes]
        tail_bbl = [round(float(x), 2) for x in closes]

    if macd_df is not None and not macd_df.empty:
        macd_col = [c for c in macd_df.columns if c.startswith("MACD_")][0]
        macdh_col = [c for c in macd_df.columns if c.startswith("MACDh_")][0]
        macds_col = [c for c in macd_df.columns if c.startswith("MACDs_")][0]
        macd_val = round(float(macd_df[macd_col].bfill().iloc[-1]), 3)
        macd_hist = round(float(macd_df[macdh_col].bfill().iloc[-1]), 3)
        macd_sig = round(float(macd_df[macds_col].bfill().iloc[-1]), 3)
    else:
        macd_val = macd_hist = macd_sig = 0.0

    if rsi_val < 35 and macd_hist > 0:
        signal = "Compra Fuerte"
    elif rsi_val > 72:
        signal = "Sobrecompra"
    elif last_close > ema20_val and (ema20_val >= ema50_val or macd_hist > 0):
        signal = "Alcista"
    elif last_close < ema50_val and macd_hist < 0:
        signal = "Bajista"
    else:
        signal = "Neutral"

    pct_rets = closes.pct_change().dropna()
    vol_annual_pct = round(float(pct_rets.std() * math.sqrt(252) * 100.0), 2) if len(pct_rets) > 2 else 0.0
    max_dd_pct = round(float(((closes / closes.cummax()) - 1.0).min() * 100.0), 2) if len(closes) > 1 else 0.0

    def period_ret(bars: int) -> float:
        idx = max(0, len(closes) - 1 - bars)
        base = float(closes.iloc[idx])
        return round(((price / base) - 1.0) * 100.0, 2) if base > 0 else 0.0

    ret_1y = period_ret(len(closes) - 1)
    rf = (rf_sofr_pct / 100.0) if rf_sofr_pct is not None else 0.04
    sharpe_1y = round(((ret_1y / 100.0) - rf) / (vol_annual_pct / 100.0), 2) if vol_annual_pct > 0 else 0.0

    mkt_time = meta_raw.get("regularMarketTime")
    updated_at = datetime.fromtimestamp(mkt_time).strftime("%Y-%m-%d %H:%M") if mkt_time else datetime.now().strftime("%Y-%m-%d %H:%M")

    exch_code = (meta_raw.get("exchangeName") or "").upper()
    exch_label = EXCHANGE_LABELS.get(exch_code, meta_raw.get("fullExchangeName") or exch_code or "Mercado")

    return {
        "symbol": symbol,
        "name": meta_raw.get("shortName") or meta_raw.get("longName") or symbol,
        "exchange": exch_label,
        "type": meta_raw.get("instrumentType") or "EQUITY",
        "currency": currency,
        "price": round(price, 2),
        "price_ars": price_ars if ccl or currency == "ARS" else None,
        "price_usd": price_usd if ccl or currency != "ARS" else None,
        "daily_change_pct": round(daily_chg, 2),
        "day_low": round(float(meta_raw.get("regularMarketDayLow") or lows.iloc[-1]), 2),
        "day_high": round(float(meta_raw.get("regularMarketDayHigh") or highs.iloc[-1]), 2),
        "high_52w": round(float(meta_raw.get("fiftyTwoWeekHigh") or highs.max()), 2),
        "low_52w": round(float(meta_raw.get("fiftyTwoWeekLow") or lows.min()), 2),
        "volume": int(meta_raw.get("regularMarketVolume") or df["volume"].iloc[-1] or 0),
        "updated_at": updated_at,
        "vol_annual_pct": vol_annual_pct,
        "max_drawdown_pct": max_dd_pct,
        "sharpe_1y": sharpe_1y,
        "returns": {
            "1W": period_ret(5),
            "1M": period_ret(21),
            "3M": period_ret(63),
            "6M": period_ret(126),
            "1Y": ret_1y,
        },
        "indicators": {
            "rsi_14": rsi_val,
            "ema_20": ema20_val,
            "ema_50": ema50_val,
            "sma_200": sma200_val,
            "atr_14": atr_val,
            "bb_lower": bb_lower,
            "bb_mid": bb_mid,
            "bb_upper": bb_upper,
            "bb_percent": bb_pct,
            "macd": macd_val,
            "macd_signal": macd_sig,
            "macd_hist": macd_hist,
            "quant_signal": signal,
        },
        "fundamentals": fundamentals,
        "news": news,
        "series": {
            "dates": df["date"].tolist(),
            "close": [round(float(x), 2) for x in closes],
            "bb_upper": tail_bbu,
            "bb_lower": tail_bbl,
            "ema_20": [round(float(x), 2) for x in ema20_s.bfill()],
            "ema_50": [round(float(x), 2) for x in ema50_s.bfill()],
            "rsi_14": [round(float(x), 1) for x in rsi_s.bfill()],
        },
    }


async def resolve_symbol_and_chart(query_or_symbol: str) -> Optional[Dict[str, Any]]:
    """Resolve any ticker or company name to its live Yahoo Finance 1Y chart payload."""
    raw = query_or_symbol.strip()
    if not raw:
        return None
    sym = raw.upper()

    if " " not in sym:
        res = await _fetch_chart_raw(sym, "1y")
        if res and _parse_chart_df(res) is not None:
            return res
        if "." not in sym:
            res_ba = await _fetch_chart_raw(f"{sym}.BA", "1y")
            if res_ba and _parse_chart_df(res_ba) is not None:
                return res_ba

    matches = await search_live(raw)
    if matches:
        res_match = await _fetch_chart_raw(matches[0]["symbol"], "1y")
        if res_match and _parse_chart_df(res_match) is not None:
            return res_match
    return None


async def fetch_live_stock_bundle(query_or_symbol: str) -> Optional[Dict[str, Any]]:
    raw = query_or_symbol.strip()
    if not raw:
        return None
    now = datetime.now().timestamp()
    cache_key = raw.upper()
    cached = _QUOTE_CACHE.get(cache_key)
    if cached and (now - cached["ts"] < 60):
        return cached["data"]

    chart_res = await resolve_symbol_and_chart(raw)
    if not chart_res:
        return None
    df = _parse_chart_df(chart_res)
    if df is None:
        return None

    resolved_sym = str((chart_res.get("meta") or {}).get("symbol") or cache_key).upper()
    dolar, macro, summary_bundle, news = await asyncio.gather(
        fetch_dolar_rates(),
        fetch_openbb_macro_data(),
        _fetch_quote_summary_bundle(resolved_sym),
        _fetch_news(resolved_sym),
    )

    payload = _build_live_quote_payload(
        chart_res=chart_res,
        df=df,
        fundamentals=summary_bundle.get("fundamentals") or {},
        news=news,
        ccl=dolar.get("ccl"),
        rf_sofr_pct=macro.get("sofr_rate"),
    )
    payload["investor_consensus"] = summary_bundle.get("investor_consensus") or {}
    payload["technical_consensus"] = _compute_technical_consensus(df)
    payload["history"] = _summarize_period_df(
        symbol=resolved_sym,
        df=df,
        meta=chart_res.get("meta") or {},
        period_code="1A",
        period_label="1 Año",
        ann_factor=252,
    )
    _QUOTE_CACHE[cache_key] = {"ts": now, "data": payload}
    _QUOTE_CACHE[resolved_sym] = {"ts": now, "data": payload}
    return payload


async def _fetch_index_snapshot(symbol: str, label: str) -> Optional[Dict[str, Any]]:
    data = await yahoo_client.get_json(
        f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
        params={"range": "5d", "interval": "1d"},
    )
    if not data:
        return None
    res = (data.get("chart", {}).get("result") or [None])[0]
    if not res:
        return None
    meta = res.get("meta") or {}
    closes = [c for c in ((res.get("indicators", {}).get("quote") or [{}])[0].get("close") or []) if c is not None]
    price = float(meta.get("regularMarketPrice") or (closes[-1] if closes else 0.0))
    prev = float(closes[-2]) if len(closes) >= 2 else float(meta.get("chartPreviousClose") or price)
    chg_pct = ((price / prev) - 1.0) * 100.0 if prev > 0 else 0.0
    return {
        "symbol": symbol,
        "name": label,
        "currency": meta.get("currency") or "USD",
        "price": round(price, 2),
        "change_pct": round(chg_pct, 2),
    }


class CompareRequest(BaseModel):
    symbols: List[str]


# --- ROUTES FOR BOTH INTERFACES ---
@app.get("/")
@app.get("/terminal")
async def terminal_index():
    return FileResponse(BASE_DIR / "terminal.html", headers={"Cache-Control": "no-store"})


@app.get("/clara")
@app.get("/index.html")
async def light_station_index():
    return FileResponse(ROOT_DIR / "index.html")


@app.get("/styles.css")
async def light_station_css():
    return FileResponse(ROOT_DIR / "styles.css", media_type="text/css")


@app.get("/app.js")
async def light_station_js():
    return FileResponse(ROOT_DIR / "app.js", media_type="application/javascript")


@app.get("/favicon.svg")
async def light_station_favicon():
    return FileResponse(ROOT_DIR / "favicon.svg", media_type="image/svg+xml")


# --- LIVE MARKET ENDPOINTS ---
@app.get("/api/stocks/search")
async def search_stocks(q: str = Query(default="", max_length=80)):
    results = await search_live(q)
    return JSONResponse({"results": results})


@app.get("/api/stocks/quote/{symbol}")
@app.get("/api/openbb/asset/{symbol}")
async def get_stock_quote(symbol: str):
    payload = await fetch_live_stock_bundle(symbol)
    if not payload:
        return JSONResponse(
            {"error": f"No se encontró '{symbol}' en mercados globales."},
            status_code=404,
        )
    return JSONResponse({"quote": payload, "ta": payload})


@app.get("/api/stocks/history/{symbol}")
async def get_stock_history(
    symbol: str,
    period: str = Query(default="1A"),
    start: Optional[str] = Query(default=None),
    end: Optional[str] = Query(default=None),
):
    if start and not end:
        end = datetime.now().strftime("%Y-%m-%d")
    hist = await fetch_period_history(symbol, period=period, start=start, end=end)
    if not hist:
        return JSONResponse(
            {"error": f"Sin datos históricos para '{symbol}' en ese período."},
            status_code=404,
        )
    return JSONResponse({"history": hist})


def _safe_finite(val: Any, default: Optional[float] = None) -> Optional[float]:
    if val is None:
        return default
    try:
        f = float(val)
        return f if math.isfinite(f) else default
    except (TypeError, ValueError):
        return default


async def _fetch_batch_quotes(symbols: List[str], ccl: float) -> Dict[str, Dict[str, Any]]:
    """Fetch live Yahoo Finance v7 batch quotes with short-TTL per-symbol caching."""
    now = datetime.now().timestamp()
    deduped = list(dict.fromkeys([s.strip().upper() for s in symbols if s.strip()]))
    out: Dict[str, Dict[str, Any]] = {}
    missing: List[str] = []

    for sym in deduped:
        cached = _BATCH_QUOTE_CACHE.get(sym)
        if cached and (now - cached["ts"] < 90):
            out[sym] = cached["data"]
        else:
            missing.append(sym)

    if missing:
        chunks = [missing[i : i + 35] for i in range(0, len(missing), 35)]
        payloads = await asyncio.gather(
            *[
                yahoo_client.get_json(
                    "https://query1.finance.yahoo.com/v7/finance/quote",
                    params={"symbols": ",".join(chunk)},
                    needs_crumb=True,
                )
                for chunk in chunks
            ]
        )
        for payload in payloads:
            if not payload:
                continue
            for item in payload.get("quoteResponse", {}).get("result", []):
                sym = str(item.get("symbol") or "").upper()
                price = _safe_finite(item.get("regularMarketPrice"))
                if not sym or price is None or price <= 0:
                    continue
                currency = str(item.get("currency") or "USD").upper()
                chg_1d = _safe_finite(item.get("regularMarketChangePercent"), 0.0) or 0.0
                chg_50d_raw = _safe_finite(item.get("fiftyDayAverageChangePercent"))
                chg_50d = round(chg_50d_raw * 100.0, 2) if chg_50d_raw is not None else 0.0
                chg_1y = _safe_finite(item.get("fiftyTwoWeekChangePercent"))
                if chg_1y is None:
                    chg_200d = _safe_finite(item.get("twoHundredDayAverageChangePercent"))
                    chg_1y = round(chg_200d * 100.0, 2) if chg_200d is not None else 0.0

                raw_mcap = _safe_finite(item.get("marketCap")) or _safe_finite(item.get("totalAssets")) or 1.5e9
                mcap_usd = (raw_mcap / ccl) if (currency == "ARS" and ccl > 0) else raw_mcap
                pe_val = _safe_finite(item.get("trailingPE")) or _safe_finite(item.get("forwardPE"))
                exch_code = str(item.get("exchange") or "").upper()

                rec = {
                    "symbol": sym,
                    "name": item.get("shortName") or item.get("longName") or sym,
                    "price": round(price, 2),
                    "currency": currency,
                    "change_1d": round(chg_1d, 2),
                    "change_50d": round(chg_50d, 2),
                    "change_1y": round(chg_1y, 2),
                    "market_cap_usd": round(float(mcap_usd), 0),
                    "volume": int(_safe_finite(item.get("regularMarketVolume"), 0) or 0),
                    "pe": round(pe_val, 2) if (pe_val is not None and pe_val > 0) else None,
                    "exchange": EXCHANGE_LABELS.get(exch_code, item.get("fullExchangeName") or exch_code or "Mercado"),
                }
                out[sym] = rec
                _BATCH_QUOTE_CACHE[sym] = {"ts": now, "data": rec}

    return out


async def _fetch_spark_closes(symbols: List[str], range_str: str = "6mo") -> pd.DataFrame:
    """Fetch aligned daily closing prices via parallel v8/finance/spark batches."""
    now = datetime.now().timestamp()
    deduped = list(dict.fromkeys([s.strip().upper() for s in symbols if s.strip()]))
    series_map: Dict[str, pd.Series] = {}
    missing: List[str] = []

    for sym in deduped:
        cached = _SPARK_CACHE.get((sym, range_str))
        if cached and (now - cached["ts"] < 180):
            series_map[sym] = cached["series"]
        else:
            missing.append(sym)

    if missing:
        chunks = [missing[i : i + 15] for i in range(0, len(missing), 15)]
        payloads = await asyncio.gather(
            *[
                yahoo_client.get_json(
                    "https://query1.finance.yahoo.com/v8/finance/spark",
                    params={"symbols": ",".join(chunk), "range": range_str, "interval": "1d"},
                )
                for chunk in chunks
            ]
        )
        for payload in payloads:
            if not isinstance(payload, dict):
                continue
            for raw_sym, body in payload.items():
                if not isinstance(body, dict):
                    continue
                sym = str(body.get("symbol") or raw_sym).upper()
                timestamps = body.get("timestamp") or []
                closes = body.get("close") or []
                pts: List[tuple] = []
                for ts, c in zip(timestamps, closes):
                    cf = _safe_finite(c)
                    if cf is None or cf <= 0:
                        continue
                    dt_str = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")
                    pts.append((dt_str, cf))
                if len(pts) < 5:
                    continue
                idx = [p[0] for p in pts]
                vals = [p[1] for p in pts]
                s = pd.Series(vals, index=idx, name=sym)
                s = s[~s.index.duplicated(keep="last")]
                series_map[sym] = s
                _SPARK_CACHE[(sym, range_str)] = {"ts": now, "series": s}

    ordered = [series_map[s] for s in deduped if s in series_map]
    if not ordered:
        return pd.DataFrame()
    return pd.concat(ordered, axis=1, join="outer").sort_index().ffill(limit=2)


async def _fetch_recommended_peers(symbol: str) -> List[str]:
    """Fetch live peer tickers recommended by Yahoo Finance for a symbol."""
    data = await yahoo_client.get_json(
        f"https://query2.finance.yahoo.com/v6/finance/recommendationsbysymbol/{symbol}",
    )
    if not data:
        return []
    res = (data.get("finance") or {}).get("result") or []
    if not res or not isinstance(res[0], dict):
        return []
    recs = res[0].get("recommendedSymbols") or []
    return [str(r.get("symbol")).upper() for r in recs if r.get("symbol")][:6]


async def _fetch_profiles_batch(symbols: List[str]) -> Dict[str, Dict[str, Optional[str]]]:
    """Fetch live industry & sector metadata for a list of symbols via assetProfile (6h cache)."""
    now = datetime.now().timestamp()
    deduped = list(dict.fromkeys([s.strip().upper() for s in symbols if s.strip()]))
    out: Dict[str, Dict[str, Optional[str]]] = {}
    missing: List[str] = []

    for sym in deduped:
        cached = _PROFILE_CACHE.get(sym)
        if cached and (now - cached["ts"] < 21600):
            out[sym] = cached["data"]
        else:
            missing.append(sym)

    if missing:
        async def _load_one(sym: str) -> tuple:
            data = await yahoo_client.get_json(
                f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{sym}",
                params={"modules": "assetProfile"},
                needs_crumb=True,
            )
            ap = {}
            if data:
                res = (data.get("quoteSummary") or {}).get("result") or []
                if res and isinstance(res[0], dict):
                    ap = res[0].get("assetProfile") or {}
            prof = {
                "industry": ap.get("industry") or None,
                "industry_key": ap.get("industryKey") or None,
                "sector": ap.get("sector") or None,
                "sector_key": ap.get("sectorKey") or None,
            }
            return sym, prof

        results = await asyncio.gather(*[_load_one(sym) for sym in missing])
        for sym, prof in results:
            out[sym] = prof
            _PROFILE_CACHE[sym] = {"ts": now, "data": prof}

    return out


async def _fetch_industry_peers(industry_key: Optional[str]) -> List[str]:
    """Fetch top live companies in the exact same Yahoo Finance industry."""
    if not industry_key:
        return []
    now = datetime.now().timestamp()
    cached = _INDUSTRY_PEERS_CACHE.get(industry_key)
    if cached and (now - cached["ts"] < 21600):
        return cached["symbols"]

    data = await yahoo_client.get_json(
        f"https://query1.finance.yahoo.com/v1/finance/industries/{industry_key}",
        needs_crumb=True,
    )
    peers: List[str] = []
    if data and isinstance(data.get("data"), dict):
        body = data["data"]
        for bucket in (body.get("topCompanies") or [], body.get("topPerformingCompanies") or []):
            for comp in bucket:
                sym = str(comp.get("symbol") or "").strip().upper()
                if sym and sym not in peers:
                    peers.append(sym)
                if len(peers) >= 10:
                    break
            if len(peers) >= 10:
                break

    _INDUSTRY_PEERS_CACHE[industry_key] = {"ts": now, "symbols": peers}
    return peers


def _is_same_industry(
    prof_a: Dict[str, Optional[str]],
    prof_b: Dict[str, Optional[str]],
) -> bool:
    ka, kb = prof_a.get("industry_key"), prof_b.get("industry_key")
    if ka and kb:
        return ka == kb
    ia, ib = prof_a.get("industry"), prof_b.get("industry")
    if ia and ib:
        return ia.strip().lower() == ib.strip().lower()
    return False


def _pick_balanced_symbols(stocks: List[Dict[str, Any]], selected_indices: List[str], limit: int = 24) -> List[str]:
    """Select top market-cap symbols across all chosen indices in round-robin order."""
    if len(stocks) <= limit:
        return [s["symbol"] for s in stocks]
    by_idx: Dict[str, List[str]] = {idx_id: [] for idx_id in selected_indices}
    for st in stocks:
        by_idx.setdefault(st["index_id"], []).append(st["symbol"])
    picked: List[str] = []
    seen = set()
    round_i = 0
    while len(picked) < limit:
        added = False
        for idx_id in selected_indices:
            bucket = by_idx.get(idx_id) or []
            if round_i < len(bucket):
                sym = bucket[round_i]
                if sym not in seen:
                    picked.append(sym)
                    seen.add(sym)
                    if len(picked) >= limit:
                        break
                added = True
        if not added:
            break
        round_i += 1
    return picked


@app.get("/api/stocks/correlations/{symbol}")
async def get_stock_correlations(symbol: str, period: str = Query(default="6M")):
    raw = symbol.strip()
    if not raw:
        return JSONResponse({"error": "Indicá un ticker válido."}, status_code=400)

    period_map = {"1M": "1mo", "3M": "3mo", "6M": "6mo", "1A": "1y"}
    period_code = period.strip().upper()
    if period_code not in period_map:
        period_code = "6M"
    range_str = period_map[period_code]

    now = datetime.now().timestamp()
    raw_up = raw.upper()
    target_sym = raw_up
    cached_q = _QUOTE_CACHE.get(raw_up)
    if cached_q and (now - cached_q["ts"] < 180):
        target_sym = cached_q["data"]["symbol"]
    else:
        resolved_chart = await resolve_symbol_and_chart(raw)
        if resolved_chart:
            target_sym = str((resolved_chart.get("meta") or {}).get("symbol") or raw_up).upper()

    corr_cache_key = (target_sym, period_code)
    cached_corr = _CORR_CACHE.get(corr_cache_key)
    if cached_corr and (now - cached_corr["ts"] < 180):
        return JSONResponse(cached_corr["data"])

    dolar, peers, target_profiles = await asyncio.gather(
        fetch_dolar_rates(),
        _fetch_recommended_peers(target_sym),
        _fetch_profiles_batch([target_sym]),
    )
    target_prof = dict(target_profiles.get(target_sym) or {})
    if not target_prof.get("industry_key") and target_sym.endswith(".BA"):
        adr_sym = BA_ADR_MAP.get(target_sym[:-3])
        if adr_sym:
            adr_profs = await _fetch_profiles_batch([adr_sym])
            if adr_profs.get(adr_sym):
                target_prof = dict(adr_profs[adr_sym])

    target_industry = target_prof.get("industry")
    target_industry_key = target_prof.get("industry_key")
    target_sector = target_prof.get("sector")
    target_sector_key = target_prof.get("sector_key")

    industry_peers = await _fetch_industry_peers(target_industry_key)
    industry_peers_set = set(industry_peers)

    ccl = float(dolar.get("ccl") or 1200.0)
    peers_set = set(peers)
    candidates = [target_sym] + [
        s for s in dict.fromkeys(industry_peers[:8] + peers[:6] + CORR_DIVERSE_POOL) if s != target_sym
    ][:32]

    closes_df, quotes_map, cand_profiles = await asyncio.gather(
        _fetch_spark_closes(candidates, range_str=range_str),
        _fetch_batch_quotes(candidates, ccl),
        _fetch_profiles_batch([c for c in candidates if c != target_sym]),
    )

    if closes_df.empty or target_sym not in closes_df.columns:
        return JSONResponse(
            {"error": f"No se pudieron calcular relaciones para '{symbol}'."},
            status_code=404,
        )

    rets = closes_df.pct_change(fill_method=None)
    s_target = rets[target_sym]
    min_obs = 8 if period_code == "1M" else 15
    items: List[Dict[str, Any]] = []

    for cand in candidates:
        if cand == target_sym or cand not in rets.columns:
            continue
        pair = pd.concat([s_target, rets[cand]], axis=1).dropna()
        if len(pair) < min_obs:
            continue
        r = _safe_finite(pair.iloc[:, 0].corr(pair.iloc[:, 1]))
        if r is None or abs(r) > 1.0:
            continue
        qm = quotes_map.get(cand) or {}
        c_prof = cand_profiles.get(cand) or {}
        c_ind = c_prof.get("industry") or (target_industry if cand in industry_peers_set else None)
        c_sec = c_prof.get("sector") or (target_sector if cand in industry_peers_set else None)
        same_ind = bool(
            (target_industry_key and cand in industry_peers_set)
            or _is_same_industry(target_prof, c_prof)
        )
        same_sec = bool(
            same_ind
            or (target_sector_key and c_prof.get("sector_key") == target_sector_key)
        )
        items.append(
            {
                "symbol": cand,
                "name": qm.get("name") or cand,
                "price": qm.get("price"),
                "currency": qm.get("currency") or "USD",
                "change_1d": qm.get("change_1d", 0.0),
                "change_1y": qm.get("change_1y", 0.0),
                "corr": round(r, 3),
                "is_peer": cand in peers_set or cand in industry_peers_set,
                "industry": c_ind or "ETF / Macro",
                "sector": c_sec or "Mercado",
                "same_industry": same_ind,
                "same_sector": same_sec,
            }
        )

    def _pick_balanced_corr(arr: List[Dict[str, Any]], reverse_sort: bool, limit: int = 12) -> List[Dict[str, Any]]:
        ordered = sorted(arr, key=lambda x: x["corr"], reverse=reverse_sort)
        same = [x for x in ordered if x["same_industry"]][:6]
        other = [x for x in ordered if not x["same_industry"]][:6]
        chosen_syms = {x["symbol"] for x in same + other}
        rest = [x for x in ordered if x["symbol"] not in chosen_syms]
        merged = (same + other + rest)[:limit]
        return sorted(merged, key=lambda x: x["corr"], reverse=reverse_sort)

    positive = _pick_balanced_corr([x for x in items if x["corr"] > 0], reverse_sort=True, limit=12)
    negative = _pick_balanced_corr([x for x in items if x["corr"] < 0], reverse_sort=False, limit=12)
    tq = quotes_map.get(target_sym) or {}

    payload = {
        "symbol": target_sym,
        "name": tq.get("name") or target_sym,
        "industry": target_industry or "ETF / Índice",
        "sector": target_sector or "Mercado",
        "price": tq.get("price"),
        "currency": tq.get("currency") or "USD",
        "change_1d": tq.get("change_1d", 0.0),
        "period": period_code,
        "positive": positive,
        "negative": negative,
    }
    _CORR_CACHE[corr_cache_key] = {"ts": now, "data": payload}
    return JSONResponse(payload)


@app.get("/api/market/map")
async def get_market_map(
    indices: str = Query(default="sp500,merval"),
    metric: str = Query(default="1D"),
):
    raw_idx = indices.strip().lower()
    if raw_idx == "all":
        selected_indices = list(INDEX_UNIVERSES.keys())
    else:
        selected_indices = list(
            dict.fromkeys(
                [part.strip() for part in raw_idx.split(",") if part.strip() in INDEX_UNIVERSES]
            )
        )
    if not selected_indices:
        selected_indices = ["sp500"]

    metric_code = metric.strip().upper()
    if metric_code not in ("1D", "50D", "1A"):
        metric_code = "1D"

    available_indices = [
        {
            "id": v["id"],
            "label": v["label"],
            "region": v["region"],
            "count": len(v["symbols"]),
        }
        for v in INDEX_UNIVERSES.values()
    ]

    now = datetime.now().timestamp()
    cache_key = tuple(selected_indices)
    cached_map = _MARKET_MAP_CACHE.get(cache_key)
    if cached_map and (now - cached_map["ts"] < 120):
        base = cached_map["data"]
    else:
        symbol_meta: Dict[str, tuple] = {}
        ordered_syms: List[str] = []
        for idx_id in selected_indices:
            idx_obj = INDEX_UNIVERSES[idx_id]
            for s in idx_obj["symbols"]:
                if s not in symbol_meta:
                    symbol_meta[s] = (idx_id, idx_obj["label"])
                    ordered_syms.append(s)

        dolar = await fetch_dolar_rates()
        ccl = float(dolar.get("ccl") or 1200.0)
        quotes_map = await _fetch_batch_quotes(ordered_syms, ccl)
        if not quotes_map:
            return JSONResponse(
                {"error": "No se pudieron obtener cotizaciones en vivo para los índices seleccionados."},
                status_code=502,
            )

        stocks_raw: List[Dict[str, Any]] = []
        for s in ordered_syms:
            qm = quotes_map.get(s)
            if not qm:
                continue
            idx_id, idx_label = symbol_meta[s]
            stocks_raw.append(
                {
                    "symbol": qm["symbol"],
                    "name": qm["name"],
                    "price": qm["price"],
                    "currency": qm["currency"],
                    "change_1d": qm["change_1d"],
                    "change_50d": qm["change_50d"],
                    "change_1y": qm["change_1y"],
                    "market_cap_usd": qm["market_cap_usd"],
                    "pe": qm["pe"],
                    "index_id": idx_id,
                    "index_label": idx_label,
                }
            )
        stocks_raw.sort(key=lambda x: x["market_cap_usd"], reverse=True)

        corr_syms = _pick_balanced_symbols(stocks_raw, selected_indices, limit=24)
        closes_df, net_profiles = await asyncio.gather(
            _fetch_spark_closes(corr_syms, range_str="6mo"),
            _fetch_profiles_batch(corr_syms),
        )
        pos_pairs: List[Dict[str, Any]] = []
        neg_pairs: List[Dict[str, Any]] = []
        net_links: List[Dict[str, Any]] = []

        if not closes_df.empty and len(closes_df.columns) >= 2:
            corr_df = closes_df.pct_change(fill_method=None).corr(min_periods=15)
            cols = list(corr_df.columns)
            all_pos: List[Dict[str, Any]] = []
            all_neg: List[Dict[str, Any]] = []
            for i in range(len(cols)):
                for j in range(i + 1, len(cols)):
                    val = _safe_finite(corr_df.iloc[i, j])
                    if val is None or abs(val) > 1.0:
                        continue
                    pa = net_profiles.get(cols[i]) or {}
                    pb = net_profiles.get(cols[j]) or {}
                    pair_obj = {
                        "source": cols[i],
                        "target": cols[j],
                        "corr": round(val, 3),
                        "same_industry": _is_same_industry(pa, pb),
                    }
                    if val > 0:
                        all_pos.append(pair_obj)
                    elif val < 0:
                        all_neg.append(pair_obj)

            all_pos.sort(key=lambda x: x["corr"], reverse=True)
            all_neg.sort(key=lambda x: x["corr"])
            pos_pairs = all_pos[:12]
            neg_pairs = all_neg[:12]

            strong_pos = [x for x in all_pos if x["corr"] >= 0.35][:22]
            if len(strong_pos) < 10:
                strong_pos = all_pos[:14]
            net_links = strong_pos + all_neg[:18]

        stock_by_sym = {st["symbol"]: st for st in stocks_raw}
        net_nodes = [
            {
                "symbol": st["symbol"],
                "name": st["name"],
                "price": st["price"],
                "currency": st["currency"],
                "change_1d": st["change_1d"],
                "change_50d": st["change_50d"],
                "change_1y": st["change_1y"],
                "market_cap_usd": st["market_cap_usd"],
                "index_id": st["index_id"],
                "index_label": st["index_label"],
                "industry": (net_profiles.get(st["symbol"]) or {}).get("industry") or "Mercado",
                "sector": (net_profiles.get(st["symbol"]) or {}).get("sector") or "Mercado",
            }
            for st in stocks_raw
            if st["symbol"] in set(corr_syms) and st["symbol"] in stock_by_sym
        ]
        # Group nodes by index for cleaner radial ordering
        net_nodes.sort(key=lambda n: (n["index_id"], -n["market_cap_usd"]))

        base = {
            "stocks_raw": stocks_raw,
            "correlations": {
                "nodes": net_nodes,
                "links": net_links,
                "top_positive_pairs": pos_pairs,
                "top_negative_pairs": neg_pairs,
            },
        }
        _MARKET_MAP_CACHE[cache_key] = {"ts": now, "data": base}

    metric_field = {"1D": "change_1d", "50D": "change_50d", "1A": "change_1y"}[metric_code]
    stocks_out = [
        {**st, "metric_change": st.get(metric_field, 0.0)} for st in base["stocks_raw"]
    ]

    return JSONResponse(
        {
            "available_indices": available_indices,
            "selected_indices": selected_indices,
            "metric": metric_code,
            "total_stocks": len(stocks_out),
            "stocks": stocks_out,
            "correlations": base["correlations"],
        }
    )


class _OpenInsiderTableParser(HTMLParser):
    """Extract clean rows from OpenInsider tinytable HTML tables."""

    def __init__(self) -> None:
        super().__init__()
        self.in_tbl = False
        self.in_row = False
        self.in_cell = False
        self.rows: List[List[str]] = []
        self.cur_row: List[str] = []
        self.cur_cell: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[tuple]) -> None:
        attrs_d = dict(attrs)
        if tag == "table" and "tinytable" in (attrs_d.get("class") or ""):
            self.in_tbl = True
        elif self.in_tbl and tag == "tr":
            self.in_row = True
            self.cur_row = []
        elif self.in_row and tag in ("td", "th"):
            self.in_cell = True
            self.cur_cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "table" and self.in_tbl:
            self.in_tbl = False
        elif tag == "tr" and self.in_row:
            self.in_row = False
            if self.cur_row:
                self.rows.append(self.cur_row)
        elif tag in ("td", "th") and self.in_cell:
            self.in_cell = False
            self.cur_row.append(" ".join("".join(self.cur_cell).split()))

    def handle_data(self, data: str) -> None:
        if self.in_cell:
            self.cur_cell.append(data)


def _parse_money_float(txt: str) -> float:
    cleaned = re.sub(r"[^0-9.\-]", "", txt or "")
    try:
        val = abs(float(cleaned))
        return val if math.isfinite(val) else 0.0
    except ValueError:
        return 0.0


def _clean_13f_issuer_query(name: str) -> str:
    tokens = re.sub(r"[^A-Za-z0-9\s&.-]", " ", (name or "").upper()).split()
    drop_suffixes = {"INC", "CORP", "CO", "LTD", "PLC", "COM", "NEW", "CL", "A", "B", "C", "HLDGS", "DEL", "NV", "SA", "LP"}
    while len(tokens) > 1 and tokens[-1] in drop_suffixes:
        tokens.pop()
    return " ".join(tokens).strip() or name


async def _fetch_openinsider_feed(url: str, limit: int = 25) -> List[Dict[str, Any]]:
    try:
        session = await yahoo_client._ensure_session()
        resp = await session.get(url, timeout=8)
        if resp.status_code != 200:
            return []
        parser = _OpenInsiderTableParser()
        parser.feed(resp.text)
        rows = parser.rows[1:] if len(parser.rows) > 1 else []
        out: List[Dict[str, Any]] = []
        for row in rows:
            if len(row) < 13:
                continue
            ticker = row[3].strip().upper()
            if not ticker:
                continue
            trade_type = row[7].strip()
            is_buy = trade_type.upper().startswith("P") or "PURCHASE" in trade_type.upper()
            out.append(
                {
                    "filing_date": row[1][:10],
                    "trade_date": row[2][:10],
                    "symbol": ticker,
                    "company": row[4],
                    "insider": row[5],
                    "title": row[6] or "Insider",
                    "action": "Compra" if is_buy else "Venta",
                    "is_buy": is_buy,
                    "price": row[8],
                    "qty": row[9],
                    "delta_own": row[11] or "—",
                    "value_text": row[12],
                    "value_usd": round(_parse_money_float(row[12]), 0),
                }
            )
            if len(out) >= limit:
                break
        return out
    except Exception:
        return []


async def _fetch_sec_13f_holdings(cik_int: str, acc_nodash: str) -> Dict[tuple, Dict[str, Any]]:
    """Download and aggregate an official SEC 13F-HR XML infotable by (cusip, put_call)."""
    session = await yahoo_client._ensure_session()
    idx_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/index.json"
    r_idx = await session.get(idx_url, headers=SEC_HEADERS, timeout=8)
    if r_idx.status_code != 200:
        return {}
    items = (r_idx.json().get("directory") or {}).get("item") or []
    xml_names = [
        it["name"]
        for it in items
        if str(it.get("name") or "").lower().endswith(".xml")
        and "primary_doc" not in str(it.get("name") or "").lower()
    ]
    if not xml_names:
        return {}

    r_xml = await session.get(
        f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{xml_names[0]}",
        headers=SEC_HEADERS,
        timeout=12,
    )
    if r_xml.status_code != 200:
        return {}

    root = ET.fromstring(r_xml.text)
    ns = {"ns": root.tag.split("}")[0].strip("{")} if "}" in root.tag else {}
    entries = root.findall(".//ns:infoTable", ns) if ns else root.findall(".//infoTable")

    def _txt(el: ET.Element, tag: str) -> str:
        child = el.find(f"ns:{tag}", ns) if ns else el.find(tag)
        return child.text.strip() if (child is not None and child.text) else ""

    agg: Dict[tuple, Dict[str, Any]] = {}
    for entry in entries:
        issuer = _txt(entry, "nameOfIssuer")
        cusip = _txt(entry, "cusip").upper()
        put_call = _txt(entry, "putCall").upper()
        val_raw = _safe_finite(_txt(entry, "value"), 0.0) or 0.0
        sh_el = entry.find("ns:shrsOrPrnAmt/ns:sshPrnamt", ns) if ns else entry.find("shrsOrPrnAmt/sshPrnamt")
        shares_raw = int(_safe_finite(sh_el.text if sh_el is not None else 0, 0.0) or 0)
        if not cusip or val_raw <= 0:
            continue
        key = (cusip, put_call)
        if key not in agg:
            agg[key] = {
                "cusip": cusip,
                "issuer": issuer,
                "put_call": put_call or None,
                "value_usd": val_raw,
                "shares": shares_raw,
            }
        else:
            agg[key]["value_usd"] += val_raw
            agg[key]["shares"] += shares_raw
    return agg


@app.get("/api/smart-money/politicians")
async def get_smart_money_politicians(refresh: bool = Query(default=False)):
    now = datetime.now().timestamp()
    if not refresh and _POLITICIANS_CACHE["data"] and (now - _POLITICIANS_CACHE["ts"] < 300):
        return JSONResponse(_POLITICIANS_CACHE["data"])

    try:
        session = await yahoo_client._ensure_session()
        resp = await session.get("https://bff.capitoltrades.com/trades?page=1&pageSize=45", timeout=8)
        if resp.status_code != 200:
            return JSONResponse({"error": "No se pudieron obtener operaciones políticas en vivo."}, status_code=502)
        raw_rows = (resp.json() or {}).get("data") or []
    except Exception:
        return JSONResponse({"error": "Error consultando CapitolTrades en vivo."}, status_code=502)

    trades: List[Dict[str, Any]] = []
    buy_count = 0
    sell_count = 0
    buy_vol = 0.0
    sell_vol = 0.0
    ticker_agg: Dict[str, Dict[str, Any]] = {}

    party_map = {"democrat": ("Demócrata", "D"), "republican": ("Republicano", "R")}
    owner_map = {"self": "Propio", "spouse": "Cónyuge", "joint": "Conjunto", "child": "Familiar"}

    for item in raw_rows:
        pol = item.get("politician") or {}
        issuer_obj = item.get("issuer") or {}
        asset_obj = item.get("asset") or {}
        raw_ticker = issuer_obj.get("issuerTicker") or asset_obj.get("assetTicker") or ""
        sym = raw_ticker.split(":")[0].strip().upper() if raw_ticker else ""

        tx_type = str(item.get("txType") or "").lower()
        is_buy = tx_type == "buy"
        is_sell = tx_type == "sell"
        action_es = "Compra" if is_buy else ("Venta" if is_sell else "Intercambio")

        val_usd = _safe_finite(item.get("value"), 0.0) or 0.0
        if is_buy:
            buy_count += 1
            buy_vol += val_usd
        elif is_sell:
            sell_count += 1
            sell_vol += val_usd

        if sym and re.match(r"^[A-Z0-9.-]{1,10}$", sym):
            if sym not in ticker_agg:
                ticker_agg[sym] = {
                    "symbol": sym,
                    "issuer": issuer_obj.get("issuerName") or sym,
                    "buys": 0,
                    "sells": 0,
                    "total_value_usd": 0.0,
                }
            if is_buy:
                ticker_agg[sym]["buys"] += 1
            elif is_sell:
                ticker_agg[sym]["sells"] += 1
            ticker_agg[sym]["total_value_usd"] += val_usd

        first_n = pol.get("nickname") or pol.get("firstName") or ""
        last_n = pol.get("lastName") or ""
        pol_name = f"{first_n} {last_n}".strip() or "Legislador"
        party_raw = str(pol.get("party") or "").lower()
        party_es, party_code = party_map.get(party_raw, ("Independiente", "I"))
        chamber_es = "Senado" if str(item.get("chamber") or pol.get("chamber") or "").lower() == "senate" else "Cámara"

        trades.append(
            {
                "symbol": sym or "—",
                "issuer": issuer_obj.get("issuerName") or "Activo",
                "politician": pol_name,
                "party": party_es,
                "party_code": party_code,
                "chamber": chamber_es,
                "state": str(pol.get("_stateId") or "").upper(),
                "action": action_es,
                "is_buy": is_buy,
                "is_sell": is_sell,
                "owner": owner_map.get(str(item.get("owner") or "").lower(), "Propio"),
                "value_usd": round(val_usd, 0),
                "price": _safe_finite(item.get("price")),
                "tx_date": str(item.get("txDate") or "")[:10],
                "filing_date": str(item.get("filingDate") or "")[:10],
                "reporting_gap": item.get("reportingGap"),
                "filing_url": item.get("filingURL") or "",
            }
        )

    top_tickers = sorted(
        ticker_agg.values(),
        key=lambda x: (x["buys"] + x["sells"], x["total_value_usd"]),
        reverse=True,
    )[:8]

    payload = {
        "summary": {
            "total_trades": len(trades),
            "buy_count": buy_count,
            "sell_count": sell_count,
            "buy_volume_usd": round(buy_vol, 0),
            "sell_volume_usd": round(sell_vol, 0),
        },
        "top_tickers": top_tickers,
        "trades": trades,
    }
    _POLITICIANS_CACHE["ts"] = now
    _POLITICIANS_CACHE["data"] = payload
    return JSONResponse(payload)


@app.get("/api/smart-money/ceos")
async def get_smart_money_ceos(refresh: bool = Query(default=False)):
    now = datetime.now().timestamp()
    if not refresh and _CEOS_CACHE["data"] and (now - _CEOS_CACHE["ts"] < 600):
        return JSONResponse(_CEOS_CACHE["data"])

    async def _fetch_iconic_for_sym(sym: str) -> List[Dict[str, Any]]:
        data = await yahoo_client.get_json(
            f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{sym}",
            params={"modules": "insiderTransactions"},
            needs_crumb=True,
        )
        if not data:
            return []
        res0 = ((data.get("quoteSummary") or {}).get("result") or [{}])[0]
        txs = (res0.get("insiderTransactions") or {}).get("transactions") or []
        out: List[Dict[str, Any]] = []
        for t in txs:
            rel = str(t.get("filerRelation") or "")
            rel_low = rel.lower()
            if not any(k in rel_low for k in ("chief executive", "ceo", "chairman", "president", "founder", "chief financial", "cfo")):
                continue
            txt = str(t.get("transactionText") or "")
            txt_low = txt.lower()
            if not txt_low or "gift" in txt_low or "award" in txt_low or "grant" in txt_low:
                continue
            if "sale" not in txt_low and "purchase" not in txt_low and "sold" not in txt_low and "bought" not in txt_low:
                continue
            val_raw = _safe_finite((t.get("value") or {}).get("raw"), 0.0) or 0.0
            shares_raw = int(_safe_finite((t.get("shares") or {}).get("raw"), 0.0) or 0)
            if val_raw <= 0 and shares_raw <= 0:
                continue
            epoch = int(_safe_finite((t.get("startDate") or {}).get("raw"), 0.0) or 0)
            is_buy = ("purchase" in txt_low or "bought" in txt_low) and "sale" not in txt_low
            out.append(
                {
                    "symbol": sym,
                    "insider": t.get("filerName") or "Ejecutivo",
                    "relation": rel,
                    "date": (t.get("startDate") or {}).get("fmt") or "",
                    "epoch": epoch,
                    "action": "Compra" if is_buy else "Venta",
                    "is_buy": is_buy,
                    "shares": shares_raw,
                    "value_usd": round(val_raw, 0),
                    "note": txt,
                }
            )
            if len(out) >= 4:
                break
        return out

    ceo_buys_task = _fetch_openinsider_feed("http://openinsider.com/latest-ceo-cfo-purchases-25k", limit=25)
    top_sales_task = _fetch_openinsider_feed("http://openinsider.com/top-insider-sales-of-the-week", limit=20)
    iconic_results = await asyncio.gather(
        ceo_buys_task,
        top_sales_task,
        *[_fetch_iconic_for_sym(s) for s in ICONIC_CEO_SYMBOLS],
    )
    ceo_buys = iconic_results[0]
    top_sales = iconic_results[1]
    iconic_ceos: List[Dict[str, Any]] = []
    for sub in iconic_results[2:]:
        iconic_ceos.extend(sub)
    iconic_ceos.sort(key=lambda x: x.get("epoch", 0), reverse=True)

    payload = {
        "iconic_ceos": iconic_ceos[:35],
        "ceo_buys": ceo_buys,
        "top_sales": top_sales,
    }
    _CEOS_CACHE["ts"] = now
    _CEOS_CACHE["data"] = payload
    return JSONResponse(payload)


@app.get("/api/smart-money/banks")
async def get_smart_money_banks(refresh: bool = Query(default=False)):
    now = datetime.now().timestamp()
    if not refresh and _BANKS_CACHE["data"] and (now - _BANKS_CACHE["ts"] < 600):
        return JSONResponse(_BANKS_CACHE["data"])

    async def _fetch_sym_actions(sym: str) -> List[Dict[str, Any]]:
        data = await yahoo_client.get_json(
            f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{sym}",
            params={"modules": "upgradeDowngradeHistory"},
            needs_crumb=True,
        )
        if not data:
            return []
        res0 = ((data.get("quoteSummary") or {}).get("result") or [{}])[0]
        hist = (res0.get("upgradeDowngradeHistory") or {}).get("history") or []
        out: List[Dict[str, Any]] = []
        for h in hist[:6]:
            epoch = int(_safe_finite(h.get("epochGradeDate"), 0.0) or 0)
            act_raw = str(h.get("action") or "").lower()
            out.append(
                {
                    "symbol": sym,
                    "epoch": epoch,
                    "date": datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%Y-%m-%d") if epoch else "",
                    "bank": h.get("firm") or "Banco / Firma",
                    "action_raw": act_raw,
                    "action": ACTION_ES_MAP.get(act_raw, act_raw.capitalize() or "Revisión"),
                    "from_grade": h.get("fromGrade") or "",
                    "to_grade": h.get("toGrade") or "—",
                    "prior_target": _safe_finite(h.get("priorPriceTarget")),
                    "current_target": _safe_finite(h.get("currentPriceTarget")),
                    "target_action": h.get("priceTargetAction") or "",
                }
            )
        return out

    per_sym = await asyncio.gather(*[_fetch_sym_actions(s) for s in BANK_WATCH_SYMBOLS])
    actions: List[Dict[str, Any]] = []
    for chunk in per_sym:
        actions.extend(chunk)
    actions.sort(key=lambda x: x["epoch"], reverse=True)
    actions = actions[:55]

    upgrades = sum(1 for a in actions if a["action_raw"] == "up")
    downgrades = sum(1 for a in actions if a["action_raw"] == "down")
    maintains = len(actions) - upgrades - downgrades

    payload = {
        "summary": {"total": len(actions), "upgrades": upgrades, "downgrades": downgrades, "maintains": maintains},
        "available_funds": list(SEC_13F_FUNDS.values()),
        "bank_actions": actions,
    }
    _BANKS_CACHE["ts"] = now
    _BANKS_CACHE["data"] = payload
    return JSONResponse(payload)


@app.get("/api/smart-money/13f/{fund_id}")
async def get_smart_money_13f(fund_id: str, refresh: bool = Query(default=False)):
    fid = fund_id.strip().lower()
    fund = SEC_13F_FUNDS.get(fid)
    if not fund:
        return JSONResponse({"error": f"Fondo '{fund_id}' no encontrado."}, status_code=404)

    now = datetime.now().timestamp()
    cached = _SEC_13F_CACHE.get(fid)
    if not refresh and cached and (now - cached["ts"] < 21600):
        return JSONResponse(cached["data"])

    cik = fund["cik"]
    cik_int = str(int(cik))
    try:
        session = await yahoo_client._ensure_session()
        sub_resp = await session.get(f"https://data.sec.gov/submissions/CIK{cik}.json", headers=SEC_HEADERS, timeout=8)
        if sub_resp.status_code != 200:
            return JSONResponse({"error": f"SEC EDGAR devolvió HTTP {sub_resp.status_code} para {fund['name']}."}, status_code=502)
        recent = (sub_resp.json().get("filings") or {}).get("recent") or {}
        forms = recent.get("form") or []
        idxs = [i for i, f in enumerate(forms) if f == "13F-HR"][:2]
        if not idxs:
            return JSONResponse({"error": f"Sin presentaciones 13F-HR para {fund['name']}."}, status_code=404)
        latest_idx = idxs[0]
        latest_date = recent["filingDate"][latest_idx]
        latest_acc = recent["accessionNumber"][latest_idx].replace("-", "")
        prev_date = recent["filingDate"][idxs[1]] if len(idxs) > 1 else None
        prev_acc = recent["accessionNumber"][idxs[1]].replace("-", "") if len(idxs) > 1 else None
    except Exception:
        return JSONResponse({"error": f"Error consultando SEC EDGAR para {fund['name']}."}, status_code=502)

    cur_agg, prev_agg = await asyncio.gather(
        _fetch_sec_13f_holdings(cik_int, latest_acc),
        _fetch_sec_13f_holdings(cik_int, prev_acc) if prev_acc else asyncio.sleep(0, result={}),
    )
    if not cur_agg:
        return JSONResponse({"error": f"No se pudo leer la tabla 13F de {fund['name']}."}, status_code=502)

    total_value = sum(v["value_usd"] for v in cur_agg.values())
    holdings: List[Dict[str, Any]] = []
    for key, cur in cur_agg.items():
        prev = prev_agg.get(key) if prev_agg else None
        cur_sh = cur["shares"]
        prev_sh = prev["shares"] if prev else 0
        if not prev_agg:
            status = "ACTUAL"
            delta_pct = None
        elif prev is None:
            status = "NUEVA"
            delta_pct = None
        elif prev_sh > 0 and cur_sh > prev_sh * 1.01:
            status = "AUMENTÓ"
            delta_pct = round(((cur_sh / prev_sh) - 1.0) * 100.0, 1)
        elif prev_sh > 0 and cur_sh < prev_sh * 0.99:
            status = "REDUJO"
            delta_pct = round(((cur_sh / prev_sh) - 1.0) * 100.0, 1)
        else:
            status = "MANTUVO"
            delta_pct = 0.0

        weight_pct = round((cur["value_usd"] / total_value) * 100.0, 2) if total_value > 0 else 0.0
        holdings.append(
            {
                "cusip": cur["cusip"],
                "issuer": cur["issuer"],
                "search_name": _clean_13f_issuer_query(cur["issuer"]),
                "put_call": cur["put_call"],
                "value_usd": round(cur["value_usd"], 0),
                "shares": cur_sh,
                "weight_pct": weight_pct,
                "status": status,
                "delta_pct": delta_pct,
            }
        )
    holdings.sort(key=lambda x: x["value_usd"], reverse=True)

    exits: List[Dict[str, Any]] = []
    if prev_agg:
        exited = [v for k, v in prev_agg.items() if k not in cur_agg]
        exited.sort(key=lambda x: x["value_usd"], reverse=True)
        for ex in exited[:12]:
            exits.append(
                {
                    "issuer": ex["issuer"],
                    "search_name": _clean_13f_issuer_query(ex["issuer"]),
                    "prev_value_usd": round(ex["value_usd"], 0),
                    "prev_shares": ex["shares"],
                }
            )

    payload = {
        "fund": fund,
        "filing_date": latest_date,
        "prev_filing_date": prev_date,
        "total_value_usd": round(total_value, 0),
        "total_positions": len(holdings),
        "holdings": holdings[:40],
        "exits": exits,
    }
    _SEC_13F_CACHE[fid] = {"ts": now, "data": payload}
    return JSONResponse(payload)


@app.get("/api/smart-money/traders")
async def get_smart_money_traders(refresh: bool = Query(default=False)):
    now = datetime.now().timestamp()
    if not refresh and _TRADERS_CACHE["data"] and (now - _TRADERS_CACHE["ts"] < 90):
        return JSONResponse(_TRADERS_CACHE["data"])

    async def _fetch_screener(scr_id: str, count: int) -> List[Dict[str, Any]]:
        data = await yahoo_client.get_json(
            "https://query1.finance.yahoo.com/v1/finance/screener/predefined/saved",
            params={"scrIds": scr_id, "count": count},
            needs_crumb=True,
        )
        if not data:
            await asyncio.sleep(0.25)
            data = await yahoo_client.get_json(
                "https://query1.finance.yahoo.com/v1/finance/screener/predefined/saved",
                params={"scrIds": scr_id, "count": count},
                needs_crumb=True,
            )
        if not data:
            return []
        quotes = ((data.get("finance") or {}).get("result") or [{}])[0].get("quotes") or []
        out: List[Dict[str, Any]] = []
        for q in quotes:
            sym = str(q.get("symbol") or "").strip().upper()
            price = _safe_finite(q.get("regularMarketPrice"))
            if not sym or price is None:
                continue
            vol = int(_safe_finite(q.get("regularMarketVolume"), 0.0) or 0)
            avg3m = int(_safe_finite(q.get("averageDailyVolume3Month"), 0.0) or 0)
            vol_ratio = round(vol / avg3m, 2) if avg3m > 0 else None
            out.append(
                {
                    "symbol": sym,
                    "name": q.get("shortName") or q.get("longName") or sym,
                    "price": round(price, 2),
                    "currency": str(q.get("currency") or "USD").upper(),
                    "change_1d": round(_safe_finite(q.get("regularMarketChangePercent"), 0.0) or 0.0, 2),
                    "volume": vol,
                    "avg_vol_3m": avg3m,
                    "vol_ratio": vol_ratio,
                    "market_cap_usd": round(_safe_finite(q.get("marketCap"), 0.0) or 0.0, 0),
                }
            )
        return out

    most_actives, most_shorted, day_gainers, day_losers = await asyncio.gather(
        _fetch_screener("most_actives", 15),
        _fetch_screener("most_shorted_stocks", 12),
        _fetch_screener("day_gainers", 12),
        _fetch_screener("day_losers", 12),
    )

    payload = {
        "most_actives": most_actives,
        "most_shorted": most_shorted,
        "day_gainers": day_gainers,
        "day_losers": day_losers,
    }
    if all(payload.values()):
        _TRADERS_CACHE["ts"] = now
        _TRADERS_CACHE["data"] = payload
    return JSONResponse(payload)


@app.get("/api/macro")
async def get_macro():
    dolar, macro, *indices = await asyncio.gather(
        fetch_dolar_rates(),
        fetch_openbb_macro_data(),
        *[_fetch_index_snapshot(sym, lbl) for sym, lbl in MARKET_BENCHMARKS],
    )
    return JSONResponse(
        {
            "dolar": dolar,
            "sofr_rate": macro.get("sofr_rate"),
            "us_yield_curve": macro.get("yield_curve") or [],
            "famafrench": macro.get("famafrench") or {},
            "indices": [idx for idx in indices if idx is not None],
        }
    )


@app.post("/api/compare")
async def compare_stocks(req: CompareRequest):
    cleaned = [s.strip() for s in req.symbols if s.strip()][:8]
    if len(cleaned) < 2:
        return JSONResponse({"error": "Ingresá al menos 2 tickers para comparar."}, status_code=400)

    chart_results, macro = await asyncio.gather(
        asyncio.gather(*[resolve_symbol_and_chart(s) for s in cleaned]),
        fetch_openbb_macro_data(),
    )

    series_map: Dict[str, pd.Series] = {}
    resolved_names: Dict[str, str] = {}
    for raw_sym, chart_res in zip(cleaned, chart_results):
        if not chart_res:
            return JSONResponse({"error": f"No se encontró '{raw_sym}'."}, status_code=404)
        df = _parse_chart_df(chart_res)
        if df is None:
            return JSONResponse({"error": f"Sin historial suficiente para '{raw_sym}'."}, status_code=404)
        meta = chart_res.get("meta") or {}
        sym = str(meta.get("symbol") or raw_sym).upper()
        if sym in series_map:
            continue
        resolved_names[sym] = meta.get("shortName") or sym
        series_map[sym] = pd.Series(df["close"].values, index=df["date"].values, name=sym)

    if len(series_map) < 2:
        return JSONResponse({"error": "Ingresá al menos 2 tickers distintos válidos."}, status_code=400)

    price_df = pd.concat(series_map.values(), axis=1, join="inner").dropna()
    if len(price_df) < 20:
        return JSONResponse({"error": "Menos de 20 ruedas comunes entre los activos elegidos."}, status_code=400)

    syms = list(price_df.columns)
    rets = price_df.pct_change().dropna()
    mu = (rets.mean() * 252.0).values
    cov = (rets.cov() * 252.0).values
    corr = rets.corr()
    rf = (macro.get("sofr_rate") / 100.0) if macro.get("sofr_rate") is not None else 0.04

    base100 = {
        sym: [round(float((v / price_df[sym].iloc[0]) * 100.0), 2) for v in price_df[sym].values]
        for sym in syms
    }

    n = len(syms)
    bounds = [(0.0, 1.0) for _ in range(n)]
    cons = ({"type": "eq", "fun": lambda w: np.sum(w) - 1.0},)
    init_w = np.ones(n) / n

    def neg_sharpe(w):
        p_ret = float(np.dot(w, mu))
        p_vol = float(np.sqrt(np.dot(w.T, np.dot(cov, w))))
        return -(p_ret - rf) / max(p_vol, 1e-6)

    def port_var(w):
        return float(np.dot(w.T, np.dot(cov, w)))

    res_sharpe = sco.minimize(neg_sharpe, init_w, method="SLSQP", bounds=bounds, constraints=cons)
    res_minvol = sco.minimize(port_var, init_w, method="SLSQP", bounds=bounds, constraints=cons)

    w_sharpe = res_sharpe.x if res_sharpe.success else init_w
    w_minvol = res_minvol.x if res_minvol.success else init_w

    stats = []
    for i, sym in enumerate(syms):
        r_1y = ((price_df[sym].iloc[-1] / price_df[sym].iloc[0]) - 1.0) * 100.0
        vol_y = float(np.sqrt(cov[i, i]) * 100.0)
        sh = ((mu[i] - rf) / np.sqrt(cov[i, i])) if cov[i, i] > 0 else 0.0
        stats.append(
            {
                "symbol": sym,
                "name": resolved_names[sym],
                "ret_1y_pct": round(float(r_1y), 2),
                "vol_annual_pct": round(vol_y, 2),
                "sharpe": round(float(sh), 2),
                "weight_max_sharpe_pct": round(float(w_sharpe[i] * 100.0), 1),
                "weight_min_vol_pct": round(float(w_minvol[i] * 100.0), 1),
            }
        )

    return JSONResponse(
        {
            "symbols": syms,
            "dates": price_df.index.tolist(),
            "base100": base100,
            "correlation": [[round(float(corr.iloc[r, c]), 2) for c in range(n)] for r in range(n)],
            "stats": stats,
        }
    )


class SimItem(BaseModel):
    symbol: str
    qty: float


class PortfolioSimulateRequest(BaseModel):
    current_holdings: List[SimItem] = []
    cart_items: List[SimItem] = []


def _calc_bucket_metrics(
    qty_map: Dict[str, float],
    price_df: pd.DataFrame,
    meta_map: Dict[str, Dict[str, Any]],
    rf: float,
    ccl: float,
) -> Dict[str, Any]:
    active_syms = [s for s, q in qty_map.items() if q > 0 and s in meta_map]
    if not active_syms:
        return {
            "total_usd": 0.0,
            "total_ars": 0.0,
            "ret_1y_pct": 0.0,
            "vol_annual_pct": 0.0,
            "max_drawdown_pct": 0.0,
            "sharpe": 0.0,
            "weights": {},
            "sector_weights": {},
            "curve_base100": [],
        }

    vals_usd = {s: qty_map[s] * meta_map[s]["price_usd"] for s in active_syms}
    total_usd = sum(vals_usd.values())
    total_ars = total_usd * ccl

    weights = {s: round((vals_usd[s] / total_usd) * 100.0, 2) if total_usd > 0 else 0.0 for s in active_syms}
    sector_weights: Dict[str, float] = {}
    for s in active_syms:
        sec = meta_map[s]["sector"]
        sector_weights[sec] = round(sector_weights.get(sec, 0.0) + weights[s], 2)

    ret_1y_pct = round(
        sum((vals_usd[s] / total_usd) * meta_map[s]["ret_1y_pct"] for s in active_syms) if total_usd > 0 else 0.0,
        2,
    )

    vol_annual_pct = 0.0
    max_drawdown_pct = 0.0
    sharpe = 0.0
    curve_base100: List[float] = []

    if not price_df.empty and all(s in price_df.columns for s in active_syms) and len(price_df) >= 5:
        sub_df = price_df[active_syms]
        w_vec = np.array([vals_usd[s] / total_usd for s in active_syms])
        rets_df = sub_df.pct_change().dropna()
        if len(rets_df) >= 3:
            cov = (rets_df.cov() * 252.0).values
            port_vol = float(np.sqrt(np.dot(w_vec.T, np.dot(cov, w_vec))))
            vol_annual_pct = round(port_vol * 100.0, 2)
            mu_port = float(np.dot(w_vec, (rets_df.mean() * 252.0).values))
            sharpe = round((mu_port - rf) / port_vol, 2) if port_vol > 0 else 0.0

        norm_df = sub_df.divide(sub_df.iloc[0]) * 100.0
        port_curve = (norm_df * w_vec).sum(axis=1)
        curve_base100 = [round(float(v), 2) for v in port_curve.values]
        max_drawdown_pct = round(float(((port_curve / port_curve.cummax()) - 1.0).min() * 100.0), 2)

    return {
        "total_usd": round(total_usd, 2),
        "total_ars": round(total_ars, 2),
        "ret_1y_pct": ret_1y_pct,
        "vol_annual_pct": vol_annual_pct,
        "max_drawdown_pct": max_drawdown_pct,
        "sharpe": sharpe,
        "weights": weights,
        "sector_weights": sector_weights,
        "curve_base100": curve_base100,
    }


@app.post("/api/portfolio/simulate")
async def simulate_portfolio(req: PortfolioSimulateRequest):
    cur_map: Dict[str, float] = {}
    for item in req.current_holdings:
        if item.qty > 0 and item.symbol.strip():
            s = item.symbol.strip().upper()
            cur_map[s] = cur_map.get(s, 0.0) + float(item.qty)

    cart_map: Dict[str, float] = {}
    for item in req.cart_items:
        if item.qty > 0 and item.symbol.strip():
            s = item.symbol.strip().upper()
            cart_map[s] = cart_map.get(s, 0.0) + float(item.qty)

    all_raw_syms = sorted(set(list(cur_map.keys()) + list(cart_map.keys())))
    if not all_raw_syms:
        return JSONResponse({"error": "Agregá al menos una acción al carrito o cartera."}, status_code=400)

    dolar, macro, *bundles = await asyncio.gather(
        fetch_dolar_rates(),
        fetch_openbb_macro_data(),
        *[fetch_live_stock_bundle(s) for s in all_raw_syms],
    )
    ccl = float(dolar.get("ccl") or 1200.0)
    rf = (macro.get("sofr_rate") / 100.0) if macro.get("sofr_rate") is not None else 0.04

    meta_map: Dict[str, Dict[str, Any]] = {}
    series_map: Dict[str, pd.Series] = {}
    norm_cur: Dict[str, float] = {}
    norm_cart: Dict[str, float] = {}

    for raw_sym, q in zip(all_raw_syms, bundles):
        if not q:
            return JSONResponse({"error": f"No se encontró '{raw_sym}'."}, status_code=404)
        rsym = q["symbol"]
        price_usd = float(q["price_usd"]) if q.get("price_usd") else (float(q["price"]) / ccl if q["currency"] == "ARS" else float(q["price"]))
        meta_map[rsym] = {
            "symbol": rsym,
            "name": q["name"],
            "sector": (q.get("fundamentals") or {}).get("sector") or q.get("type") or "Mercado",
            "currency": q["currency"],
            "price": float(q["price"]),
            "price_usd": price_usd,
            "ret_1y_pct": float((q.get("returns") or {}).get("1Y") or 0.0),
        }
        norm_cur[rsym] = norm_cur.get(rsym, 0.0) + cur_map.get(raw_sym, 0.0)
        norm_cart[rsym] = norm_cart.get(rsym, 0.0) + cart_map.get(raw_sym, 0.0)

        s_dates = (q.get("series") or {}).get("dates") or []
        s_close = (q.get("series") or {}).get("close") or []
        if s_dates and s_close:
            adj_close = [float(v) / ccl if q["currency"] == "ARS" else float(v) for v in s_close]
            series_map[rsym] = pd.Series(adj_close, index=s_dates, name=rsym)

    price_df = pd.concat(series_map.values(), axis=1, join="inner").dropna() if series_map else pd.DataFrame()

    after_map = {s: norm_cur.get(s, 0.0) + norm_cart.get(s, 0.0) for s in meta_map.keys()}
    before_metrics = _calc_bucket_metrics(norm_cur, price_df, meta_map, rf, ccl)
    after_metrics = _calc_bucket_metrics(after_map, price_df, meta_map, rf, ccl)

    positions = []
    for sym in sorted(meta_map.keys(), key=lambda s: after_metrics["weights"].get(s, 0.0), reverse=True):
        m = meta_map[sym]
        cq = norm_cur.get(sym, 0.0)
        kq = norm_cart.get(sym, 0.0)
        tq = cq + kq
        wb = before_metrics["weights"].get(sym, 0.0)
        wa = after_metrics["weights"].get(sym, 0.0)
        positions.append(
            {
                "symbol": sym,
                "name": m["name"],
                "sector": m["sector"],
                "currency": m["currency"],
                "price": m["price"],
                "price_usd": round(m["price_usd"], 2),
                "current_qty": cq,
                "cart_qty": kq,
                "total_qty": tq,
                "value_before_usd": round(cq * m["price_usd"], 2),
                "value_after_usd": round(tq * m["price_usd"], 2),
                "weight_before_pct": wb,
                "weight_after_pct": wa,
                "delta_weight_pct": round(wa - wb, 2),
            }
        )

    all_sectors = sorted(set(list(before_metrics["sector_weights"].keys()) + list(after_metrics["sector_weights"].keys())))
    sectors = [
        {
            "sector": sec,
            "before_pct": before_metrics["sector_weights"].get(sec, 0.0),
            "after_pct": after_metrics["sector_weights"].get(sec, 0.0),
            "delta_pct": round(after_metrics["sector_weights"].get(sec, 0.0) - before_metrics["sector_weights"].get(sec, 0.0), 2),
        }
        for sec in sorted(all_sectors, key=lambda x: after_metrics["sector_weights"].get(x, 0.0), reverse=True)
    ]

    return JSONResponse(
        {
            "ccl": ccl,
            "has_current": sum(norm_cur.values()) > 0,
            "before": before_metrics,
            "after": after_metrics,
            "positions": positions,
            "sectors": sectors,
            "dates": price_df.index.tolist() if not price_df.empty else [],
        }
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8080)
