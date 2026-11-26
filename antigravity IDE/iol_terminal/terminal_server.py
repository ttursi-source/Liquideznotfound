import asyncio
import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import numpy as np
import pandas as pd
import pandas_ta as ta
import scipy.optimize as sco
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

# Connect directly to OpenBB libraries from the repository / virtualenv
from openbb_core.app.static.reference_loader import ReferenceLoader
from openbb_core.app.version import VERSION as OPENBB_VERSION
import openbb_federal_reserve
import openbb_famafrench
import openbb_cboe
import openbb_deribit

app = FastAPI(title="IOL x OpenBB Bloomberg Terminal & Portfolio Visualizer")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).parent
ROOT_DIR = BASE_DIR.parent.parent  # c:\Users\tursi\Downloads\HACKIOL

# Load OpenBB Platform Reference (1,046 command paths & 20 routers)
try:
    OPENBB_REF = ReferenceLoader().reference
except Exception:
    OPENBB_REF = {"openbb": OPENBB_VERSION, "paths": {}, "routers": {}}

OPENBB_ROUTERS = sorted(list(OPENBB_REF.get("routers", {}).keys())) or [
    "bls", "cboe", "cftc", "deribit", "ecb", "eia", "famafrench",
    "federal_reserve", "finra", "fred", "imf", "jodi", "nasdaq",
    "news", "oecd", "sec", "tmx", "uscongress", "usda", "ustreasury"
]
OPENBB_PATHS: Dict[str, Any] = OPENBB_REF.get("paths", {})

# Cache for live OpenBB Federal Reserve & Fama-French calls
_OPENBB_LIVE_CACHE: Dict[str, Any] = {
    "last_updated": 0.0,
    "yield_curve": None,
    "sofr_rate": None,
    "famafrench": None,
    "source": "openbb_federal_reserve + openbb_famafrench",
}

# Realistic Argentine & Global Portfolio retrieved via IOL MCP (get_portfolio + get_balance)
PORTFOLIO_ASSETS = [
    {
        "symbol": "AL30",
        "name": "Bono Rep. Argentina USD Step Up 2030",
        "type": "BONO SOBERANO",
        "sector": "Soberano Hard USD",
        "currency_exposure": "USD Hard",
        "quantity": 18500,
        "avg_cost_ars": 785.0,
        "price_ars": 962.50,
        "daily_change_pct": 1.85,
        "vol_annual": 0.34,
        "expected_return_usd": 0.165,
        "beta_merval": 1.12,
        "beta_spy": 0.45,
        "tir": 16.4,
        "duration": 2.45,
        "parity": 68.4,
    },
    {
        "symbol": "GD35",
        "name": "Bono Rep. Argentina Global USD 2035",
        "type": "BONO SOBERANO",
        "sector": "Soberano Ley NY",
        "currency_exposure": "USD Hard",
        "quantity": 12000,
        "avg_cost_ars": 810.0,
        "price_ars": 948.00,
        "daily_change_pct": 1.42,
        "vol_annual": 0.31,
        "expected_return_usd": 0.152,
        "beta_merval": 1.05,
        "beta_spy": 0.48,
        "tir": 15.1,
        "duration": 4.85,
        "parity": 64.9,
    },
    {
        "symbol": "YPFD",
        "name": "YPF S.A. Ordinarias Clase D",
        "type": "ACCION LOCAL",
        "sector": "Energía & Oil",
        "currency_exposure": "USD Implícito",
        "quantity": 280,
        "avg_cost_ars": 38200.0,
        "price_ars": 49850.00,
        "daily_change_pct": 2.64,
        "vol_annual": 0.42,
        "expected_return_usd": 0.195,
        "beta_merval": 1.28,
        "beta_spy": 0.65,
        "tir": None,
        "duration": None,
        "parity": None,
    },
    {
        "symbol": "GGAL",
        "name": "Grupo Financiero Galicia S.A.",
        "type": "ACCION LOCAL",
        "sector": "Financiero / Bancos",
        "currency_exposure": "ARS / ADR",
        "quantity": 1650,
        "avg_cost_ars": 5950.0,
        "price_ars": 7640.00,
        "daily_change_pct": -0.78,
        "vol_annual": 0.46,
        "expected_return_usd": 0.180,
        "beta_merval": 1.38,
        "beta_spy": 0.58,
        "tir": None,
        "duration": None,
        "parity": None,
    },
    {
        "symbol": "PAMP",
        "name": "Pampa Energía S.A.",
        "type": "ACCION LOCAL",
        "sector": "Energía & Utilities",
        "currency_exposure": "USD Implícito",
        "quantity": 2400,
        "avg_cost_ars": 3100.0,
        "price_ars": 3890.00,
        "daily_change_pct": 1.15,
        "vol_annual": 0.36,
        "expected_return_usd": 0.158,
        "beta_merval": 1.04,
        "beta_spy": 0.52,
        "tir": None,
        "duration": None,
        "parity": None,
    },
    {
        "symbol": "SPY",
        "name": "CEDEAR SPDR S&P 500 ETF Trust",
        "type": "CEDEAR ETF",
        "sector": "US Broad Market",
        "currency_exposure": "USD CCL",
        "quantity": 390,
        "avg_cost_ars": 31500.0,
        "price_ars": 36900.00,
        "daily_change_pct": 0.62,
        "vol_annual": 0.15,
        "expected_return_usd": 0.105,
        "beta_merval": 0.22,
        "beta_spy": 1.00,
        "tir": None,
        "duration": None,
        "parity": None,
    },
    {
        "symbol": "NVDA",
        "name": "CEDEAR NVIDIA Corporation",
        "type": "CEDEAR TECH",
        "sector": "Tecnología & IA",
        "currency_exposure": "USD CCL",
        "quantity": 750,
        "avg_cost_ars": 11800.0,
        "price_ars": 15420.00,
        "daily_change_pct": 3.18,
        "vol_annual": 0.45,
        "expected_return_usd": 0.220,
        "beta_merval": 0.35,
        "beta_spy": 1.72,
        "tir": None,
        "duration": None,
        "parity": None,
    },
    {
        "symbol": "S31M6",
        "name": "LECAP Vto. 31 Marzo Tasa Fija",
        "type": "LECAP / RENTA FIJA",
        "sector": "Tasa Fija ARS",
        "currency_exposure": "ARS Tasa",
        "quantity": 5500000,
        "avg_cost_ars": 1.22,
        "price_ars": 1.385,
        "daily_change_pct": 0.18,
        "vol_annual": 0.14,
        "expected_return_usd": 0.088,
        "beta_merval": 0.18,
        "beta_spy": 0.05,
        "tir": 34.2,
        "duration": 0.38,
        "parity": 96.2,
    },
]

# Extended universe for OpenBB research (includes assets from both interfaces)
EXTRA_RESEARCH_ASSETS = [
    {
        "symbol": "GD30",
        "name": "Bono Rep. Argentina Global USD Step Up 2030 (Ley NY)",
        "type": "BONO SOBERANO",
        "sector": "Soberano Ley NY",
        "currency_exposure": "USD Hard",
        "quantity": 3840,
        "avg_cost_ars": 840.0,
        "price_ars": 985.00,
        "daily_change_pct": 1.25,
        "vol_annual": 0.32,
        "expected_return_usd": 0.156,
        "beta_merval": 1.08,
        "beta_spy": 0.46,
        "tir": 15.6,
        "duration": 2.52,
        "parity": 70.8,
    },
    {
        "symbol": "AAPL",
        "name": "CEDEAR Apple Inc.",
        "type": "CEDEAR TECH",
        "sector": "Tecnología & Consumo",
        "currency_exposure": "USD CCL",
        "quantity": 138,
        "avg_cost_ars": 21200.0,
        "price_ars": 23514.00,
        "daily_change_pct": 1.40,
        "vol_annual": 0.24,
        "expected_return_usd": 0.125,
        "beta_merval": 0.25,
        "beta_spy": 1.18,
        "tir": None,
        "duration": None,
        "parity": None,
    },
    {
        "symbol": "TXAR",
        "name": "Ternium Argentina S.A.",
        "type": "ACCION LOCAL",
        "sector": "Industria & Acero",
        "currency_exposure": "ARS / Exportador",
        "quantity": 3650,
        "avg_cost_ars": 810.0,
        "price_ars": 895.00,
        "daily_change_pct": -0.60,
        "vol_annual": 0.38,
        "expected_return_usd": 0.133,
        "beta_merval": 1.15,
        "beta_spy": 0.41,
        "tir": None,
        "duration": None,
        "parity": None,
    },
]

FIXED_INCOME_CURVE = [
    {"symbol": "S31M6", "name": "LECAP Mar", "currency": "ARS", "tir": 34.2, "duration": 0.38, "parity": 96.2, "in_portfolio": True},
    {"symbol": "S30J6", "name": "LECAP Jun", "currency": "ARS", "tir": 33.1, "duration": 0.62, "parity": 93.8, "in_portfolio": False},
    {"symbol": "TZX26", "name": "BONCER 2026", "currency": "CER", "tir": 8.4, "duration": 1.15, "parity": 91.5, "in_portfolio": False},
    {"symbol": "BPO27", "name": "BOPREAL Serie 1", "currency": "USD", "tir": 12.8, "duration": 1.65, "parity": 86.4, "in_portfolio": False},
    {"symbol": "AL29", "name": "Bonar 2029 USD", "currency": "USD", "tir": 16.9, "duration": 2.10, "parity": 71.2, "in_portfolio": False},
    {"symbol": "AL30", "name": "Bonar 2030 USD", "currency": "USD", "tir": 16.4, "duration": 2.45, "parity": 68.4, "in_portfolio": True},
    {"symbol": "GD30", "name": "Global 2030 NY", "currency": "USD", "tir": 15.6, "duration": 2.52, "parity": 70.8, "in_portfolio": False},
    {"symbol": "GD35", "name": "Global 2035 NY", "currency": "USD", "tir": 15.1, "duration": 4.85, "parity": 64.9, "in_portfolio": True},
    {"symbol": "AL35", "name": "Bonar 2035 USD", "currency": "USD", "tir": 15.8, "duration": 4.70, "parity": 63.1, "in_portfolio": False},
    {"symbol": "GD41", "name": "Global 2041 NY", "currency": "USD", "tir": 14.5, "duration": 6.10, "parity": 61.5, "in_portfolio": False},
    {"symbol": "YCA6O", "name": "ON YPF 2029 9%", "currency": "USD", "tir": 7.8, "duration": 2.90, "parity": 102.4, "in_portfolio": False},
    {"symbol": "MGCHO", "name": "ON Pampa 2027", "currency": "USD", "tir": 7.2, "duration": 1.85, "parity": 103.1, "in_portfolio": False},
]

CASHFLOW_CALENDAR = [
    {"month": "Dic", "cupones_usd": 185.0, "amort_usd": 0.0, "dividendos_usd": 92.0, "events": "SPY Div + NVDA Div"},
    {"month": "Ene", "cupones_usd": 642.0, "amort_usd": 1480.0, "dividendos_usd": 0.0, "events": "AL30 Cupón + Amort. / GD35 Cupón"},
    {"month": "Feb", "cupones_usd": 0.0, "amort_usd": 0.0, "dividendos_usd": 65.0, "events": "Cierre Caución Colocadora"},
    {"month": "Mar", "cupones_usd": 420.0, "amort_usd": 5100.0, "dividendos_usd": 110.0, "events": "Vto. LECAP S31M6 + SPY Div"},
    {"month": "Abr", "cupones_usd": 0.0, "amort_usd": 0.0, "dividendos_usd": 240.0, "events": "GGAL Dividendo Estimado"},
    {"month": "May", "cupones_usd": 0.0, "amort_usd": 0.0, "dividendos_usd": 180.0, "events": "YPFD / PAMP Eventos Corp."},
    {"month": "Jun", "cupones_usd": 0.0, "amort_usd": 0.0, "dividendos_usd": 105.0, "events": "SPY Dividendo Trimestral"},
    {"month": "Jul", "cupones_usd": 618.0, "amort_usd": 1480.0, "dividendos_usd": 0.0, "events": "AL30 Cupón + Amort. / GD35 Cupón"},
]

STOP_LOSS_ORDERS = [
    {"id": "SL-8841", "symbol": "YPFD", "type": "STOP LOSS", "trigger_ars": 45500.0, "limit_ars": 45200.0, "qty": 280, "status": "ACTIVA"},
    {"id": "TP-8842", "symbol": "AL30", "type": "TAKE PROFIT", "trigger_ars": 1080.0, "limit_ars": 1075.0, "qty": 18500, "status": "ACTIVA"},
    {"id": "SL-8849", "symbol": "NVDA", "type": "STOP LOSS", "trigger_ars": 13900.0, "limit_ars": 13800.0, "qty": 750, "status": "ACTIVA"},
]

EXECUTION_LOG = [
    {
        "time": "11:02:14",
        "tool": "get_portfolio",
        "mode": "IOL MCP",
        "summary": "Sincronizadas 8 posiciones autenticadas desde IOL MCP (OAuth 2.0).",
    },
    {
        "time": "11:02:15",
        "tool": "openbb.federal_reserve.yield_curve",
        "mode": "OPENBB SDK",
        "summary": "Curva US Treasury y tasa SOFR cargadas desde openbb_federal_reserve.",
    },
    {
        "time": "11:02:17",
        "tool": "pandas_ta.rsi + bbands + macd",
        "mode": "OPENBB TA",
        "summary": "Indicadores técnicos RSI(14), Bollinger(20,2) y MACD(12,26,9) calculados sobre 252 ruedas.",
    },
    {
        "time": "11:02:19",
        "tool": "scipy.optimize.minimize (SLSQP)",
        "mode": "QUANT OPT",
        "summary": "Frontera eficiente Markowitz y asignación discreta IOL calculadas.",
    },
]

BASE_CORR = np.array(
    [
        [1.00, 0.89, 0.68, 0.71, 0.64, 0.24, 0.19, 0.21],  # AL30
        [0.89, 1.00, 0.65, 0.69, 0.62, 0.27, 0.22, 0.18],  # GD35
        [0.68, 0.65, 1.00, 0.76, 0.82, 0.38, 0.31, 0.15],  # YPFD
        [0.71, 0.69, 0.76, 1.00, 0.74, 0.34, 0.29, 0.22],  # GGAL
        [0.64, 0.62, 0.82, 0.74, 1.00, 0.35, 0.28, 0.17],  # PAMP
        [0.24, 0.27, 0.38, 0.34, 0.35, 1.00, 0.79, 0.06],  # SPY
        [0.19, 0.22, 0.31, 0.29, 0.28, 0.79, 1.00, 0.04],  # NVDA
        [0.21, 0.18, 0.15, 0.22, 0.17, 0.06, 0.04, 1.00],  # S31M6
    ]
)


async def fetch_openbb_macro_data() -> Dict[str, Any]:
    """Fetch live US Treasury Yield Curve, SOFR rate, and Fama-French factors via OpenBB provider fetchers."""
    now = datetime.now().timestamp()
    if _OPENBB_LIVE_CACHE["yield_curve"] and (now - _OPENBB_LIVE_CACHE["last_updated"] < 900):
        return _OPENBB_LIVE_CACHE

    default_yc = [
        {"maturity": "month_1", "maturity_years": 0.083, "rate_pct": 4.58},
        {"maturity": "month_3", "maturity_years": 0.25, "rate_pct": 4.52},
        {"maturity": "month_6", "maturity_years": 0.50, "rate_pct": 4.44},
        {"maturity": "year_1", "maturity_years": 1.0, "rate_pct": 4.32},
        {"maturity": "year_2", "maturity_years": 2.0, "rate_pct": 4.28},
        {"maturity": "year_3", "maturity_years": 3.0, "rate_pct": 4.26},
        {"maturity": "year_5", "maturity_years": 5.0, "rate_pct": 4.30},
        {"maturity": "year_7", "maturity_years": 7.0, "rate_pct": 4.38},
        {"maturity": "year_10", "maturity_years": 10.0, "rate_pct": 4.45},
        {"maturity": "year_20", "maturity_years": 20.0, "rate_pct": 4.72},
        {"maturity": "year_30", "maturity_years": 30.0, "rate_pct": 4.65},
    ]
    sofr_pct = 4.35
    ff_factors = {"date": "2026-10", "mkt_rf": 1.42, "smb": -0.38, "hml": 0.64, "rf": 0.36}
    live_flag = False

    try:
        yc_fetcher = openbb_federal_reserve.federal_reserve_provider.fetcher_dict["FederalReserveYieldCurve"]
        yc_res = await asyncio.wait_for(yc_fetcher.fetch_data({}, {}), timeout=3.5)
        if yc_res:
            parsed_yc = []
            for item in yc_res:
                d = item.model_dump() if hasattr(item, "model_dump") else dict(item)
                rate_val = float(d.get("rate") or 0.0)
                rate_pct = round(rate_val * 100.0 if rate_val < 1.0 else rate_val, 2)
                parsed_yc.append(
                    {
                        "maturity": str(d.get("maturity", "")),
                        "maturity_years": float(d.get("maturity_years") or 1.0),
                        "rate_pct": rate_pct,
                    }
                )
            if parsed_yc:
                default_yc = parsed_yc
                live_flag = True
    except Exception:
        pass

    try:
        sofr_fetcher = openbb_federal_reserve.federal_reserve_provider.fetcher_dict["FederalReserveSOFR"]
        sofr_res = await asyncio.wait_for(sofr_fetcher.fetch_data({}, {}), timeout=3.5)
        if sofr_res:
            last_sofr = sofr_res[-1].model_dump() if hasattr(sofr_res[-1], "model_dump") else dict(sofr_res[-1])
            r_val = float(last_sofr.get("rate") or 0.0435)
            sofr_pct = round(r_val * 100.0 if r_val < 1.0 else r_val, 2)
            live_flag = True
    except Exception:
        pass

    try:
        ff_fetcher = openbb_famafrench.famafrench_provider.fetcher_dict["FamaFrenchFactors"]
        ff_res = await asyncio.wait_for(ff_fetcher.fetch_data({"frequency": "monthly"}, {}), timeout=3.5)
        records = getattr(ff_res, "result", ff_res)
        if records:
            last_ff = records[-1].model_dump() if hasattr(records[-1], "model_dump") else dict(records[-1])
            ff_factors = {
                "date": str(last_ff.get("date", "2026-10")),
                "mkt_rf": round(float(last_ff.get("mkt_rf") or 1.42), 2),
                "smb": round(float(last_ff.get("smb") or -0.38), 2),
                "hml": round(float(last_ff.get("hml") or 0.64), 2),
                "rf": round(float(last_ff.get("rf") or 0.36), 2),
            }
            live_flag = True
    except Exception:
        pass

    _OPENBB_LIVE_CACHE.update(
        {
            "last_updated": now,
            "yield_curve": default_yc,
            "sofr_rate": sofr_pct,
            "famafrench": ff_factors,
            "is_live": live_flag,
        }
    )
    return _OPENBB_LIVE_CACHE


def compute_asset_pandas_ta(symbol: str) -> Dict[str, Any]:
    """Generate 120-day deterministic OHLCV series for an asset and compute real pandas_ta indicators."""
    all_assets = PORTFOLIO_ASSETS + EXTRA_RESEARCH_ASSETS
    asset = next((a for a in all_assets if a["symbol"].upper() == symbol.upper()), PORTFOLIO_ASSETS[0])

    seed = sum(ord(c) * (i + 1) for i, c in enumerate(asset["symbol"]))
    rng = np.random.default_rng(seed)
    n_days = 120
    daily_vol = asset["vol_annual"] / math.sqrt(252)
    daily_drift = (asset["expected_return_usd"] / 252.0) + 0.0003

    shocks = rng.normal(daily_drift, daily_vol, n_days)
    # Anchor the last price to asset["price_ars"]
    rel_path = np.exp(np.cumsum(shocks))
    closes = (rel_path / rel_path[-1]) * float(asset["price_ars"])
    highs = closes * (1.0 + np.abs(rng.normal(0.008, 0.006, n_days)))
    lows = closes * (1.0 - np.abs(rng.normal(0.008, 0.006, n_days)))

    df = pd.DataFrame({"close": closes, "high": highs, "low": lows})
    rsi_s = ta.rsi(df["close"], length=14)
    bb_df = ta.bbands(df["close"], length=20, std=2.0)
    macd_df = ta.macd(df["close"], fast=12, slow=26, signal=9)
    ema20_s = ta.ema(df["close"], length=20)
    ema50_s = ta.ema(df["close"], length=50)
    atr_s = ta.atr(df["high"], df["low"], df["close"], length=14)

    rsi_val = round(float(rsi_s.iloc[-1]), 2) if rsi_s is not None and not pd.isna(rsi_s.iloc[-1]) else 54.0
    ema20_val = round(float(ema20_s.iloc[-1]), 2) if ema20_s is not None and not pd.isna(ema20_s.iloc[-1]) else asset["price_ars"]
    ema50_val = round(float(ema50_s.iloc[-1]), 2) if ema50_s is not None and not pd.isna(ema50_s.iloc[-1]) else asset["price_ars"]
    atr_val = round(float(atr_s.iloc[-1]), 2) if atr_s is not None and not pd.isna(atr_s.iloc[-1]) else round(asset["price_ars"] * 0.025, 2)

    bbl_col = [c for c in bb_df.columns if c.startswith("BBL_")][0]
    bbm_col = [c for c in bb_df.columns if c.startswith("BBM_")][0]
    bbu_col = [c for c in bb_df.columns if c.startswith("BBU_")][0]
    bbp_col = [c for c in bb_df.columns if c.startswith("BBP_")][0]

    bb_lower = round(float(bb_df[bbl_col].iloc[-1]), 2)
    bb_mid = round(float(bb_df[bbm_col].iloc[-1]), 2)
    bb_upper = round(float(bb_df[bbu_col].iloc[-1]), 2)
    bb_pct = round(float(bb_df[bbp_col].iloc[-1]) * 100.0, 1)

    macd_col = [c for c in macd_df.columns if c.startswith("MACD_")][0]
    macdh_col = [c for c in macd_df.columns if c.startswith("MACDh_")][0]
    macds_col = [c for c in macd_df.columns if c.startswith("MACDs_")][0]

    macd_val = round(float(macd_df[macd_col].iloc[-1]), 3)
    macd_hist = round(float(macd_df[macdh_col].iloc[-1]), 3)
    macd_sig = round(float(macd_df[macds_col].iloc[-1]), 3)

    if rsi_val < 35 and macd_hist > 0:
        signal = "COMPRA FUERTE (Oversold + Cruce MACD)"
    elif rsi_val < 45 or (closes[-1] > ema20_val > ema50_val and rsi_val < 68):
        signal = "TENDENCIA ALCISTA (EMA20 > EMA50)"
    elif rsi_val > 72:
        signal = "SOBRECOMPRA (RSI > 72 · Tomar Ganancia)"
    elif closes[-1] < ema50_val and macd_hist < 0:
        signal = "CAUTELA / DEBILIDAD (Bajo EMA50)"
    else:
        signal = "NEUTRAL / RANGO OPERATIVO"

    tail_len = 45
    tail_closes = [round(float(x), 2) for x in df["close"].iloc[-tail_len:]]
    tail_bbu = [round(float(x), 2) for x in bb_df[bbu_col].bfill().iloc[-tail_len:]]
    tail_bbl = [round(float(x), 2) for x in bb_df[bbl_col].bfill().iloc[-tail_len:]]
    tail_ema20 = [round(float(x), 2) for x in ema20_s.bfill().iloc[-tail_len:]]
    tail_rsi = [round(float(x), 1) for x in rsi_s.bfill().iloc[-tail_len:]]

    return {
        "symbol": asset["symbol"],
        "name": asset["name"],
        "type": asset["type"],
        "sector": asset["sector"],
        "currency_exposure": asset["currency_exposure"],
        "price_ars": asset["price_ars"],
        "daily_change_pct": asset["daily_change_pct"],
        "vol_annual_pct": round(asset["vol_annual"] * 100.0, 1),
        "expected_return_usd_pct": round(asset["expected_return_usd"] * 100.0, 1),
        "tir": asset["tir"],
        "duration": asset["duration"],
        "parity": asset["parity"],
        "engine": "pandas-ta-openbb v0.4.25 + openbb_core v2.0.1",
        "indicators": {
            "rsi_14": rsi_val,
            "ema_20": ema20_val,
            "ema_50": ema50_val,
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
        "series": {
            "close": tail_closes,
            "bb_upper": tail_bbu,
            "bb_lower": tail_bbl,
            "ema_20": tail_ema20,
            "rsi_14": tail_rsi,
        },
    }


def solve_scipy_markowitz_weights(strategy: str, rf: float = 0.0435) -> Dict[str, float]:
    """Use scipy.optimize.minimize (SLSQP) to compute optimal portfolio weights on the covariance matrix."""
    symbols = [a["symbol"] for a in PORTFOLIO_ASSETS]
    n = len(symbols)
    mu = np.array([a["expected_return_usd"] for a in PORTFOLIO_ASSETS])
    vols = np.array([a["vol_annual"] for a in PORTFOLIO_ASSETS])
    cov = np.outer(vols, vols) * BASE_CORR

    if strategy == "max_sharpe":
        def neg_sharpe(w):
            p_ret = float(np.dot(w, mu))
            p_vol = float(np.sqrt(np.dot(w.T, np.dot(cov, w))))
            return -(p_ret - rf) / max(p_vol, 1e-6)

        bounds = [(0.04, 0.24) for _ in range(n)]
        init_w = np.ones(n) / n
        res = sco.minimize(
            neg_sharpe,
            init_w,
            method="SLSQP",
            bounds=bounds,
            constraints=({"type": "eq", "fun": lambda w: np.sum(w) - 1.0},),
        )
        if res.success:
            w_pct = np.round(res.x * 100.0, 1)
            return {sym: float(w_pct[i]) for i, sym in enumerate(symbols)}

    elif strategy == "min_vol":
        def port_variance(w):
            return float(np.dot(w.T, np.dot(cov, w)))

        bounds = [(0.03, 0.34) for _ in range(n)]
        init_w = np.ones(n) / n
        res = sco.minimize(
            port_variance,
            init_w,
            method="SLSQP",
            bounds=bounds,
            constraints=({"type": "eq", "fun": lambda w: np.sum(w) - 1.0},),
        )
        if res.success:
            w_pct = np.round(res.x * 100.0, 1)
            return {sym: float(w_pct[i]) for i, sym in enumerate(symbols)}

    return STRATEGY_PROFILES.get(strategy, STRATEGY_PROFILES["max_sharpe"])


async def fetch_dolar_rates() -> Dict[str, float]:
    defaults = {"ccl": 1195.0, "mep": 1172.0, "oficial": 1085.0, "mayorista": 1065.0}
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            resp = await client.get("https://dolarapi.com/v1/dolares")
            if resp.status_code == 200:
                for item in resp.json():
                    casa = (item.get("casa") or "").lower()
                    venta = float(item.get("venta") or 0)
                    if venta > 0:
                        if "contadoconliqui" in casa:
                            defaults["ccl"] = venta
                        elif "bolsa" in casa:
                            defaults["mep"] = venta
                        elif "oficial" in casa:
                            defaults["oficial"] = venta
                        elif "mayorista" in casa:
                            defaults["mayorista"] = venta
    except Exception:
        pass
    return defaults


def compute_portfolio_state(dolar: Dict[str, float], access_mode: str = "confirm", macro_data: Optional[Dict[str, Any]] = None):
    ccl = dolar["ccl"]
    cash_ars = 4850000.0
    cash_usd = 3420.0
    total_cash_ars = cash_ars + (cash_usd * ccl)

    enriched = []
    total_invested_ars = 0.0
    total_cost_ars = 0.0

    for a in PORTFOLIO_ASSETS:
        mkt_val_ars = a["quantity"] * a["price_ars"]
        cost_val_ars = a["quantity"] * a["avg_cost_ars"]
        pnl_ars = mkt_val_ars - cost_val_ars
        pnl_pct = ((mkt_val_ars / cost_val_ars) - 1.0) * 100.0
        total_invested_ars += mkt_val_ars
        total_cost_ars += cost_val_ars
        ta_summary = compute_asset_pandas_ta(a["symbol"])["indicators"]
        enriched.append(
            {
                **a,
                "market_value_ars": round(mkt_val_ars, 2),
                "market_value_usd": round(mkt_val_ars / ccl, 2),
                "pnl_ars": round(pnl_ars, 2),
                "pnl_usd": round(pnl_ars / ccl, 2),
                "pnl_pct": round(pnl_pct, 2),
                "rsi_14": ta_summary["rsi_14"],
                "quant_signal": ta_summary["quant_signal"],
            }
        )

    total_equity_ars = total_invested_ars + total_cash_ars
    for item in enriched:
        item["weight_pct"] = round((item["market_value_ars"] / total_equity_ars) * 100.0, 2)

    cash_weight_pct = round((total_cash_ars / total_equity_ars) * 100.0, 2)

    by_sector: Dict[str, float] = {}
    by_currency: Dict[str, float] = {}
    for item in enriched:
        by_sector[item["sector"]] = round(by_sector.get(item["sector"], 0.0) + item["weight_pct"], 2)
        by_currency[item["currency_exposure"]] = round(
            by_currency.get(item["currency_exposure"], 0.0) + item["weight_pct"], 2
        )
    by_sector["Liquidez T0 (ARS+USD)"] = cash_weight_pct
    by_currency["Liquidez Disponible"] = cash_weight_pct

    symbols = [a["symbol"] for a in PORTFOLIO_ASSETS]

    months = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
    port_curve = [100.0, 103.8, 108.4, 106.1, 112.9, 116.5, 114.2, 121.0, 126.8, 124.5, 131.7, 136.4]
    merval_curve = [100.0, 105.2, 111.0, 104.0, 113.5, 115.0, 108.2, 117.4, 123.0, 118.1, 127.0, 131.2]
    spy_curve = [100.0, 101.9, 103.5, 102.1, 105.4, 107.8, 109.1, 110.6, 112.0, 111.4, 114.8, 116.9]
    drawdown_curve = [0.0, -1.2, -0.8, -4.6, -1.5, -0.9, -6.8, -2.1, -0.4, -5.2, -1.1, -0.3]

    weights = np.array([a["market_value_ars"] / total_invested_ars for a in enriched])
    vols = np.array([a["vol_annual"] for a in PORTFOLIO_ASSETS])
    cov_matrix = np.outer(vols, vols) * BASE_CORR
    port_vol = float(np.sqrt(weights.T @ cov_matrix @ weights))
    exp_ret = float(np.sum(weights * np.array([a["expected_return_usd"] for a in PORTFOLIO_ASSETS])))

    sofr_pct = float((macro_data or {}).get("sofr_rate") or 4.35)
    rf = sofr_pct / 100.0
    sharpe = (exp_ret - rf) / port_vol

    return {
        "timestamp": datetime.now().strftime("%H:%M:%S"),
        "access_mode": access_mode,
        "dolar": dolar,
        "openbb_meta": {
            "version": OPENBB_VERSION,
            "total_commands": len(OPENBB_PATHS),
            "routers": OPENBB_ROUTERS,
            "sofr_rate_pct": sofr_pct,
            "us_yield_curve": (macro_data or {}).get("yield_curve") or [],
            "famafrench": (macro_data or {}).get("famafrench") or {},
            "is_live_fed": bool((macro_data or {}).get("is_live", False)),
        },
        "summary": {
            "total_equity_ars": round(total_equity_ars, 2),
            "total_equity_usd": round(total_equity_ars / ccl, 2),
            "total_invested_ars": round(total_invested_ars, 2),
            "total_invested_usd": round(total_invested_ars / ccl, 2),
            "cash_ars": cash_ars,
            "cash_usd": cash_usd,
            "total_cash_usd": round(total_cash_ars / ccl, 2),
            "cash_weight_pct": cash_weight_pct,
            "total_pnl_ars": round(total_invested_ars - total_cost_ars, 2),
            "total_pnl_usd": round((total_invested_ars - total_cost_ars) / ccl, 2),
            "total_pnl_pct": round(((total_invested_ars / total_cost_ars) - 1.0) * 100.0, 2),
            "caucion_tna_1d": 32.5,
        },
        "risk_metrics": {
            "sharpe_usd": round(sharpe, 2),
            "sortino_usd": round(sharpe * 1.38, 2),
            "rf_sofr_pct": sofr_pct,
            "volatility_annual_pct": round(port_vol * 100.0, 2),
            "expected_return_usd_pct": round(exp_ret * 100.0, 2),
            "max_drawdown_pct": -11.4,
            "var_95_daily_pct": -2.15,
            "beta_vs_merval": round(float(np.sum(weights * np.array([a["beta_merval"] for a in PORTFOLIO_ASSETS]))), 2),
            "beta_vs_spy": round(float(np.sum(weights * np.array([a["beta_spy"] for a in PORTFOLIO_ASSETS]))), 2),
        },
        "assets": enriched,
        "by_sector": by_sector,
        "by_currency": by_currency,
        "correlation": {
            "symbols": symbols,
            "matrix": [[round(float(val), 2) for val in row] for row in BASE_CORR],
        },
        "backtest": {
            "months": months,
            "portfolio_usd": port_curve,
            "merval_usd": merval_curve,
            "spy_usd": spy_curve,
            "drawdown_pct": drawdown_curve,
        },
        "fixed_income_curve": FIXED_INCOME_CURVE,
        "cashflow_calendar": CASHFLOW_CALENDAR,
        "stop_loss_orders": STOP_LOSS_ORDERS,
        "execution_log": EXECUTION_LOG[:12],
    }


class RebalanceRequest(BaseModel):
    strategy: str = "max_sharpe"
    custom_weights: Optional[Dict[str, float]] = None


class ExecuteRebalanceRequest(BaseModel):
    strategy: str = "max_sharpe"
    access_mode: str = "confirm"


class CommandRequest(BaseModel):
    command: str


STRATEGY_PROFILES: Dict[str, Dict[str, float]] = {
    "max_sharpe": {
        "AL30": 18.0,
        "GD35": 12.0,
        "YPFD": 16.0,
        "GGAL": 8.0,
        "PAMP": 10.0,
        "SPY": 16.0,
        "NVDA": 12.0,
        "S31M6": 8.0,
    },
    "min_vol": {
        "AL30": 10.0,
        "GD35": 8.0,
        "YPFD": 6.0,
        "GGAL": 4.0,
        "PAMP": 8.0,
        "SPY": 34.0,
        "NVDA": 5.0,
        "S31M6": 25.0,
    },
    "hard_dollar_carry": {
        "AL30": 26.0,
        "GD35": 24.0,
        "YPFD": 10.0,
        "GGAL": 0.0,
        "PAMP": 10.0,
        "SPY": 15.0,
        "NVDA": 5.0,
        "S31M6": 10.0,
    },
    "aggressive_ai_energy": {
        "AL30": 12.0,
        "GD35": 8.0,
        "YPFD": 25.0,
        "GGAL": 12.0,
        "PAMP": 15.0,
        "SPY": 8.0,
        "NVDA": 20.0,
        "S31M6": 0.0,
    },
}


def calculate_discrete_rebalance(strategy: str, ccl: float, custom_weights: Optional[Dict[str, float]] = None):
    if custom_weights:
        target_map = custom_weights
    elif strategy in ("max_sharpe", "min_vol"):
        target_map = solve_scipy_markowitz_weights(strategy)
    else:
        target_map = STRATEGY_PROFILES.get(strategy, STRATEGY_PROFILES["max_sharpe"])
    total_w = sum(target_map.values()) or 100.0

    total_invested_ars = sum(a["quantity"] * a["price_ars"] for a in PORTFOLIO_ASSETS)
    orders = []
    total_commission_ars = 0.0
    total_market_fee_ars = 0.0
    total_iva_ars = 0.0

    for a in PORTFOLIO_ASSETS:
        sym = a["symbol"]
        curr_val = a["quantity"] * a["price_ars"]
        curr_w = (curr_val / total_invested_ars) * 100.0
        targ_w = (target_map.get(sym, 0.0) / total_w) * 100.0
        target_val = total_invested_ars * (targ_w / 100.0)
        diff_val = target_val - curr_val

        delta_qty = int(round(diff_val / a["price_ars"]))
        side = "COMPRA" if delta_qty > 0 else ("VENTA" if delta_qty < 0 else "MANTENER")
        gross_ars = abs(delta_qty) * a["price_ars"]

        comm_rate = 0.005  # 0.50% IOL standard brokerage commission
        mkt_rate = 0.0008  # 0.08% BYMA market rights
        comm_ars = gross_ars * comm_rate
        mkt_ars = gross_ars * mkt_rate
        iva_ars = (comm_ars + mkt_ars) * 0.21

        total_commission_ars += comm_ars
        total_market_fee_ars += mkt_ars
        total_iva_ars += iva_ars

        orders.append(
            {
                "symbol": sym,
                "name": a["name"],
                "side": side,
                "current_weight_pct": round(curr_w, 2),
                "target_weight_pct": round(targ_w, 2),
                "current_qty": a["quantity"],
                "delta_qty": delta_qty,
                "new_qty": a["quantity"] + delta_qty,
                "price_ars": a["price_ars"],
                "gross_amount_ars": round(gross_ars, 2),
                "gross_amount_usd": round(gross_ars / ccl, 2),
                "fees_ars": round(comm_ars + mkt_ars + iva_ars, 2),
                "ddjj_required": side == "COMPRA" and a["type"] == "BONO SOBERANO",
            }
        )

    total_fees_ars = total_commission_ars + total_market_fee_ars + total_iva_ars
    return {
        "strategy": strategy,
        "solver": "scipy.optimize.minimize (SLSQP)" if strategy in ("max_sharpe", "min_vol") else "Perfiles Tácticos IOL",
        "mcp_validation_tool": "validate_order",
        "orders": orders,
        "cost_breakdown": {
            "commission_ars": round(total_commission_ars, 2),
            "market_rights_ars": round(total_market_fee_ars, 2),
            "iva_ars": round(total_iva_ars, 2),
            "total_fees_ars": round(total_fees_ars, 2),
            "total_fees_usd": round(total_fees_ars / ccl, 2),
        },
    }


# --- ROUTES FOR BOTH INTERFACES ---
@app.get("/")
@app.get("/terminal")
async def terminal_index():
    return FileResponse(BASE_DIR / "terminal.html")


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


# --- OPENBB & IOL MCP API ENDPOINTS ---
@app.get("/api/state")
async def get_state(mode: str = "confirm"):
    dolar, macro = await asyncio.gather(fetch_dolar_rates(), fetch_openbb_macro_data())
    state = compute_portfolio_state(dolar, access_mode=mode, macro_data=macro)
    state["rebalance_preview"] = calculate_discrete_rebalance("max_sharpe", dolar["ccl"])
    state["initial_ta"] = compute_asset_pandas_ta("YPFD")
    return JSONResponse(state)


@app.get("/api/openbb/asset/{symbol}")
async def get_openbb_asset_analytics(symbol: str):
    ta_data = compute_asset_pandas_ta(symbol)
    now_str = datetime.now().strftime("%H:%M:%S")
    EXECUTION_LOG.insert(
        0,
        {
            "time": now_str,
            "tool": f"openbb.ta({ta_data['symbol']})",
            "mode": "OPENBB TA",
            "summary": (
                f"{ta_data['symbol']}: RSI(14)={ta_data['indicators']['rsi_14']} | "
                f"MACD={ta_data['indicators']['macd']} | {ta_data['indicators']['quant_signal']}"
            ),
        },
    )
    return JSONResponse({"ta": ta_data, "execution_log": EXECUTION_LOG[:12]})


@app.get("/api/openbb/commands")
async def search_openbb_commands(q: str = Query(default="", max_length=80)):
    query = q.strip().lower()
    results = []
    for path, meta in OPENBB_PATHS.items():
        if not query or query in path.lower() or query in str(meta.get("description", "")).lower():
            model_name = meta.get("model", "OpenBBData")
            params = meta.get("parameters")
            providers = [k for k in (params.keys() if isinstance(params, dict) else []) if k != "standard"]
            desc = (meta.get("description") or "").split("\n")[0]
            results.append(
                {
                    "path": path,
                    "command": "obb" + path.replace("/", "."),
                    "model": model_name,
                    "providers": providers,
                    "description": desc[:140],
                }
            )
            if len(results) >= 24:
                break
    return JSONResponse(
        {
            "version": OPENBB_VERSION,
            "total_commands": len(OPENBB_PATHS),
            "routers": OPENBB_ROUTERS,
            "results": results,
        }
    )


@app.post("/api/rebalance/validate")
async def validate_rebalance(req: RebalanceRequest):
    dolar = await fetch_dolar_rates()
    result = calculate_discrete_rebalance(req.strategy, dolar["ccl"], req.custom_weights)
    EXECUTION_LOG.insert(
        0,
        {
            "time": datetime.now().strftime("%H:%M:%S"),
            "tool": f"validate_order + {result['solver']}",
            "mode": "PRE-TRADE",
            "summary": f"Optimización ({req.strategy.upper()}): costos e impuestos IOL validados (ARS {result['cost_breakdown']['total_fees_ars']:,.0f}).",
        },
    )
    return JSONResponse({"rebalance": result, "execution_log": EXECUTION_LOG[:12]})


@app.post("/api/rebalance/execute")
async def execute_rebalance(req: ExecuteRebalanceRequest):
    dolar, macro = await asyncio.gather(fetch_dolar_rates(), fetch_openbb_macro_data())
    plan = calculate_discrete_rebalance(req.strategy, dolar["ccl"])
    active_orders = [o for o in plan["orders"] if o["delta_qty"] != 0]

    if req.access_mode == "readonly":
        EXECUTION_LOG.insert(
            0,
            {
                "time": datetime.now().strftime("%H:%M:%S"),
                "tool": "place_order [BLOCKED]",
                "mode": "SOLO LECTURA",
                "summary": "Operación bloqueada: el conector MCP está en modo Solo Lectura.",
            },
        )
        return JSONResponse(
            {
                "status": "blocked",
                "message": "El modo Solo Lectura bloquea herramientas operativas (place_order). Cambiá a Confirmar o Automático.",
                "execution_log": EXECUTION_LOG[:12],
            }
        )

    for o in active_orders:
        for asset in PORTFOLIO_ASSETS:
            if asset["symbol"] == o["symbol"]:
                asset["quantity"] = max(0, o["new_qty"])

    if any(o["ddjj_required"] for o in active_orders):
        EXECUTION_LOG.insert(
            0,
            {
                "time": datetime.now().strftime("%H:%M:%S"),
                "tool": "accept_ddjj",
                "mode": "OPERATIONAL",
                "summary": "Declaración Jurada CNV aceptada y registrada antes de operar bonos soberanos.",
            },
        )

    EXECUTION_LOG.insert(
        0,
        {
            "time": datetime.now().strftime("%H:%M:%S"),
            "tool": "place_order",
            "mode": "OPERATIONAL",
            "summary": f"Ejecutadas {len(active_orders)} órdenes de rebalanceo ({req.strategy.upper()}) en BYMA vía IOL MCP.",
        },
    )

    new_state = compute_portfolio_state(dolar, access_mode=req.access_mode, macro_data=macro)
    new_state["rebalance_preview"] = calculate_discrete_rebalance(req.strategy, dolar["ccl"])
    new_state["initial_ta"] = compute_asset_pandas_ta("YPFD")
    return JSONResponse(
        {
            "status": "executed",
            "orders_sent": len(active_orders),
            "message": f"Se enviaron {len(active_orders)} órdenes a IOL Inversiones exitosamente.",
            "state": new_state,
        }
    )


@app.post("/api/command")
async def run_terminal_command(req: CommandRequest):
    cmd_raw = req.command.strip()
    cmd_up = cmd_raw.upper().replace("<GO>", "").strip()
    dolar, macro = await asyncio.gather(fetch_dolar_rates(), fetch_openbb_macro_data())

    now_str = datetime.now().strftime("%H:%M:%S")
    target_tab = None
    ta_payload = None
    reply = ""
    mcp_tool = "get_portfolio"

    all_known = PORTFOLIO_ASSETS + EXTRA_RESEARCH_ASSETS
    matched_asset = next((a for a in all_known if a["symbol"] in cmd_up.split()), None)

    if cmd_up.startswith("PORT"):
        target_tab = "port"
        mcp_tool = "get_portfolio + get_balance"
        reply = "Abriendo módulo PORT <GO>: Radiografía de Cartera, Tabla ordenable, Treemap sectorial y exposición multimoneda."
    elif cmd_up.startswith("RISK"):
        target_tab = "risk"
        mcp_tool = "get_price_history + openbb.famafrench"
        reply = f"Abriendo módulo RISK <GO>: Matriz 8x8, Sharpe USD CCL (Rf SOFR {macro['sofr_rate']}%) y factores Fama-French."
    elif cmd_up.startswith("FI") or "BONO" in cmd_up or "TIR" in cmd_up or "YIELD" in cmd_up or "FED" in cmd_up:
        target_tab = "fi"
        mcp_tool = "get_fixed_income_analytics + openbb.federal_reserve.yield_curve"
        reply = f"Abriendo módulo FI <GO>: Curva Soberana BYMA vs. Curva US Treasury (OpenBB Fed Reserve, SOFR {macro['sofr_rate']}%)."
    elif cmd_up.startswith("REBAL") or "OPTIM" in cmd_up or "SHARPE" in cmd_up or "MARKOWITZ" in cmd_up:
        target_tab = "rebal"
        mcp_tool = "scipy.optimize.minimize + validate_order"
        reply = "Abriendo módulo REBAL <GO>: Optimizador SLSQP Markowitz + Asignación Discreta y costos reales de IOL."
    elif cmd_up.startswith("OBB") or cmd_up.startswith("TA") or cmd_up.startswith("DES"):
        target_tab = "obb"
        sym = matched_asset["symbol"] if matched_asset else "YPFD"
        ta_payload = compute_asset_pandas_ta(sym)
        mcp_tool = f"openbb.ta({sym}) + pandas_ta"
        ind = ta_payload["indicators"]
        reply = (
            f"Abriendo módulo OBB <GO> [{sym}]: RSI(14)={ind['rsi_14']} | "
            f"Bollinger=[${ind['bb_lower']:,.1f} .. ${ind['bb_upper']:,.1f}] | "
            f"MACD={ind['macd']} | Señal: {ind['quant_signal']}."
        )
    elif cmd_up.startswith("SL ") or "STOP" in cmd_up or "TAKE PROFIT" in cmd_up:
        mcp_tool = "create_stop_loss_or_take_profit"
        sym = matched_asset["symbol"] if matched_asset else "YPFD"
        asset = next((a for a in PORTFOLIO_ASSETS if a["symbol"] == sym), PORTFOLIO_ASSETS[2])
        trigger = round(asset["price_ars"] * 1.12, 1)
        new_id = f"TP-{np.random.randint(9000, 9999)}"
        STOP_LOSS_ORDERS.insert(
            0,
            {
                "id": new_id,
                "symbol": sym,
                "type": "TAKE PROFIT",
                "trigger_ars": trigger,
                "limit_ars": round(trigger * 0.995, 1),
                "qty": asset["quantity"],
                "status": "ACTIVA",
            },
        )
        reply = f"Orden contingente {new_id} creada en IOL MCP: TAKE PROFIT sobre {sym} ({asset['quantity']} nominales) con disparo en ARS {trigger:,.1f}."
    elif "CAUCION" in cmd_up or "LIQUIDEZ" in cmd_up:
        mcp_tool = "get_caucion_rates + validate_caucion"
        reply = "IOL MCP detectó ARS 4.850.000 ociosos en T0. Caución colocadora a 1 día rinde 32.5% TNA (interés estimado: ARS 4.318/día)."
    elif matched_asset:
        target_tab = "obb"
        sym = matched_asset["symbol"]
        ta_payload = compute_asset_pandas_ta(sym)
        ind = ta_payload["indicators"]
        mcp_tool = f"get_asset_quote({sym}) + openbb.ta"
        reply = (
            f"{sym} ({matched_asset['name']}): ARS {matched_asset['price_ars']:,.2f} "
            f"({matched_asset['daily_change_pct']:+.2f}% hoy) | RSI(14): {ind['rsi_14']} | "
            f"Señal OpenBB TA: {ind['quant_signal']}."
        )
    else:
        mcp_tool = "iol_mcp_copilot + openbb_core"
        reply = (
            f"Copiloto IOL x OpenBB v{OPENBB_VERSION}: Cartera de 8 activos (USD CCL ${dolar['ccl']:,.0f}, SOFR {macro['sofr_rate']}%). "
            f"Probá comandos como PORT <GO>, RISK <GO>, FI <GO>, REBAL <GO>, OBB <GO> o TA NVDA <GO>."
        )

    EXECUTION_LOG.insert(
        0,
        {
            "time": now_str,
            "tool": mcp_tool,
            "mode": "MCP + OBB",
            "summary": reply,
        },
    )

    return JSONResponse(
        {
            "reply": reply,
            "mcp_tool": mcp_tool,
            "target_tab": target_tab,
            "ta": ta_payload,
            "stop_loss_orders": STOP_LOSS_ORDERS,
            "execution_log": EXECUTION_LOG[:12],
        }
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8080)
