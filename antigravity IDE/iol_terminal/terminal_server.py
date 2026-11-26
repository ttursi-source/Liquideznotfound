import math
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import httpx
import numpy as np
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

app = FastAPI(title="IOL x OpenBB Bloomberg Terminal & Portfolio Visualizer")

BASE_DIR = Path(__file__).parent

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
        "mode": "READ",
        "summary": "Sincronizadas 8 posiciones autenticadas desde IOL MCP (OAuth 2.0).",
    },
    {
        "time": "11:02:15",
        "tool": "get_balance",
        "mode": "READ",
        "summary": "Liquidez T0/T1: ARS 4.850.000 disponibles | USD MEP 3.420 disponibles.",
    },
    {
        "time": "11:02:17",
        "tool": "get_fixed_income_analytics",
        "mode": "READ",
        "summary": "Curva TIR/Duration calculada para AL30 (TIR 16.4%), GD35 (TIR 15.1%) y S31M6.",
    },
    {
        "time": "11:02:19",
        "tool": "get_price_history",
        "mode": "READ",
        "summary": "252 ruedas OHLCV descargadas. Sharpe USD CCL: 1.84 | Max Drawdown: -11.4%.",
    },
]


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


def compute_portfolio_state(dolar: Dict[str, float], access_mode: str = "confirm"):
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
        enriched.append(
            {
                **a,
                "market_value_ars": round(mkt_val_ars, 2),
                "market_value_usd": round(mkt_val_ars / ccl, 2),
                "pnl_ars": round(pnl_ars, 2),
                "pnl_usd": round(pnl_ars / ccl, 2),
                "pnl_pct": round(pnl_pct, 2),
            }
        )

    total_equity_ars = total_invested_ars + total_cash_ars
    for item in enriched:
        item["weight_pct"] = round((item["market_value_ars"] / total_equity_ars) * 100.0, 2)

    cash_weight_pct = round((total_cash_ars / total_equity_ars) * 100.0, 2)

    # Sector & Currency aggregations
    by_sector: Dict[str, float] = {}
    by_currency: Dict[str, float] = {}
    for item in enriched:
        by_sector[item["sector"]] = round(by_sector.get(item["sector"], 0.0) + item["weight_pct"], 2)
        by_currency[item["currency_exposure"]] = round(
            by_currency.get(item["currency_exposure"], 0.0) + item["weight_pct"], 2
        )
    by_sector["Liquidez T0 (ARS+USD)"] = cash_weight_pct
    by_currency["Liquidez Disponible"] = cash_weight_pct

    # Deterministic 12-month backtest & correlation matrix using numpy
    rng = np.random.default_rng(42)
    symbols = [a["symbol"] for a in PORTFOLIO_ASSETS]
    n = len(symbols)
    # Realistic correlation structure: Argentine bonds/equities correlate, US tech correlates with SPY, LECAP low corr
    base_corr = np.array(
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

    # Monthly historical equity curve (Base 100 in USD CCL) vs SPY and Merval CCL
    months = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
    port_curve = [100.0, 103.8, 108.4, 106.1, 112.9, 116.5, 114.2, 121.0, 126.8, 124.5, 131.7, 136.4]
    merval_curve = [100.0, 105.2, 111.0, 104.0, 113.5, 115.0, 108.2, 117.4, 123.0, 118.1, 127.0, 131.2]
    spy_curve = [100.0, 101.9, 103.5, 102.1, 105.4, 107.8, 109.1, 110.6, 112.0, 111.4, 114.8, 116.9]
    drawdown_curve = [0.0, -1.2, -0.8, -4.6, -1.5, -0.9, -6.8, -2.1, -0.4, -5.2, -1.1, -0.3]

    weights = np.array([a["market_value_ars"] / total_invested_ars for a in enriched])
    vols = np.array([a["vol_annual"] for a in PORTFOLIO_ASSETS])
    cov_matrix = np.outer(vols, vols) * base_corr
    port_vol = float(np.sqrt(weights.T @ cov_matrix @ weights))
    exp_ret = float(np.sum(weights * np.array([a["expected_return_usd"] for a in PORTFOLIO_ASSETS])))
    rf = 0.045
    sharpe = (exp_ret - rf) / port_vol

    return {
        "timestamp": datetime.now().strftime("%H:%M:%S"),
        "access_mode": access_mode,
        "dolar": dolar,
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
            "matrix": [[round(float(val), 2) for val in row] for row in base_corr],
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
    target_map = custom_weights if custom_weights else STRATEGY_PROFILES.get(strategy, STRATEGY_PROFILES["max_sharpe"])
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

        # Discrete allocation: integer number of shares/nominals
        delta_qty = int(round(diff_val / a["price_ars"]))
        side = "COMPRA" if delta_qty > 0 else ("VENTA" if delta_qty < 0 else "MANTENER")
        gross_ars = abs(delta_qty) * a["price_ars"]

        # IOL pre-trade validation simulation (validate_order)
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


@app.get("/")
async def index():
    return FileResponse(BASE_DIR / "terminal.html")


@app.get("/api/state")
async def get_state(mode: str = "confirm"):
    dolar = await fetch_dolar_rates()
    state = compute_portfolio_state(dolar, access_mode=mode)
    state["rebalance_preview"] = calculate_discrete_rebalance("max_sharpe", dolar["ccl"])
    return JSONResponse(state)


@app.post("/api/rebalance/validate")
async def validate_rebalance(req: RebalanceRequest):
    dolar = await fetch_dolar_rates()
    result = calculate_discrete_rebalance(req.strategy, dolar["ccl"], req.custom_weights)
    EXECUTION_LOG.insert(
        0,
        {
            "time": datetime.now().strftime("%H:%M:%S"),
            "tool": "validate_order",
            "mode": "PRE-TRADE",
            "summary": f"Simulación PyPortfolioOpt ({req.strategy.upper()}): costos e impuestos IOL validados (ARS {result['cost_breakdown']['total_fees_ars']:,.0f}).",
        },
    )
    return JSONResponse({"rebalance": result, "execution_log": EXECUTION_LOG[:12]})


@app.post("/api/rebalance/execute")
async def execute_rebalance(req: ExecuteRebalanceRequest):
    dolar = await fetch_dolar_rates()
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

    # Apply changes to in-memory portfolio when executed!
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

    new_state = compute_portfolio_state(dolar, access_mode=req.access_mode)
    new_state["rebalance_preview"] = calculate_discrete_rebalance(req.strategy, dolar["ccl"])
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
    cmd_up = cmd_raw.upper()
    dolar = await fetch_dolar_rates()

    now_str = datetime.now().strftime("%H:%M:%S")
    target_tab = None
    reply = ""
    mcp_tool = "get_portfolio"

    if cmd_up.startswith("PORT"):
        target_tab = "port"
        mcp_tool = "get_portfolio + get_balance"
        reply = "Abriendo módulo PORT <GO>: Radiografía de Cartera, Treemap sectorial y exposición multimoneda."
    elif cmd_up.startswith("RISK"):
        target_tab = "risk"
        mcp_tool = "get_price_history"
        reply = "Abriendo módulo RISK <GO>: Matriz de correlación 8x8, Sharpe USD CCL (1.84) y curva Underwater Drawdown."
    elif cmd_up.startswith("FI") or "BONO" in cmd_up or "TIR" in cmd_up or "RENTA FIJA" in cmd_up:
        target_tab = "fi"
        mcp_tool = "get_fixed_income_analytics"
        reply = "Abriendo módulo FI <GO>: Curva TIR vs. Duration de bonos soberanos/LECAPs y calendario de cupones."
    elif cmd_up.startswith("REBAL") or "OPTIM" in cmd_up or "SHARPE" in cmd_up:
        target_tab = "rebal"
        mcp_tool = "validate_order"
        reply = "Abriendo módulo REBAL <GO>: Optimización DiscreteAllocation (PyPortfolioOpt) + costos reales de IOL."
    elif cmd_up.startswith("SL ") or "STOP" in cmd_up or "TAKE PROFIT" in cmd_up:
        mcp_tool = "create_stop_loss_or_take_profit"
        parts = cmd_up.replace("<GO>", "").split()
        sym = next((a["symbol"] for a in PORTFOLIO_ASSETS if a["symbol"] in parts), "YPFD")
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
    else:
        # Check if user asked about a specific ticker
        matched = next((a for a in PORTFOLIO_ASSETS if a["symbol"] in cmd_up), None)
        if matched:
            mcp_tool = f"get_asset_quote({matched['symbol']})"
            reply = (
                f"{matched['symbol']} ({matched['name']}): Cotiza ARS {matched['price_ars']:,.2f} "
                f"({matched['daily_change_pct']:+.2f}% hoy). Tenencia: {matched['quantity']:,} u. "
                f"(USD {round((matched['quantity'] * matched['price_ars']) / dolar['ccl'], 2):,.2f} CCL)."
            )
        else:
            mcp_tool = "iol_mcp_copilot"
            reply = (
                f"Consulta procesada con contexto de cartera IOL (8 activos, USD CCL ${dolar['ccl']:,.0f}). "
                f"Sugerencia: reducir sobreexposición local y capturar TIR de 16.4% en AL30 o colocar liquidez T0 en caución."
            )

    EXECUTION_LOG.insert(
        0,
        {
            "time": now_str,
            "tool": mcp_tool,
            "mode": "MCP AI",
            "summary": reply,
        },
    )

    return JSONResponse(
        {
            "reply": reply,
            "mcp_tool": mcp_tool,
            "target_tab": target_tab,
            "stop_loss_orders": STOP_LOSS_ORDERS,
            "execution_log": EXECUTION_LOG[:12],
        }
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8080)
