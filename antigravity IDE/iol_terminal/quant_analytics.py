"""
QuantStats-style Institutional Tear Sheet & Ghostfolio-style Portfolio Health Analytics.
Inspired by ranaroussi/quantstats and ghostfolio/ghostfolio.
Pure numpy + pandas implementation — zero heavy plotting/scipy dependencies,
100% compatible with Vercel serverless and works on both live IOL and demo portfolios.
"""

from __future__ import annotations

import asyncio
import math
from datetime import datetime
from typing import Any

import httpx
import numpy as np
import pandas as pd

YF_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
}

# Map common IOL / Argentine tickers to Yahoo Finance symbols for real historical return reconstruction
IOL_TO_YF_MAP = {
    "YPFD": "YPF",
    "GGAL": "GGAL",
    "PAMP": "PAM",
    "BMA": "BMA",
    "BBAR": "BBAR",
    "SUPV": "SUPV",
    "EDN": "EDN",
    "CEPU": "CEPU",
    "TGSU2": "TGS",
    "TECO2": "TEO",
    "LOMA": "LOMA",
    "CRES": "CRESY",
    "IRSA": "IRS",
    "ALUA": "ALUA.BA",
    "TXAR": "TXAR.BA",
    "BYMA": "BYMA.BA",
    "COME": "COME.BA",
    "TGNO4": "TGNO4.BA",
    "TRAN": "TRAN.BA",
    "VALO": "VALO.BA",
    "AL30": "ARGT",
    "AL30D": "ARGT",
    "GD30": "ARGT",
    "GD30D": "ARGT",
    "AE38": "ARGT",
    "BTC": "BTC-USD",
    "ETH": "ETH-USD",
    "SOL": "SOL-USD",
    "USDT": "SHV",
    "USDC": "SHV",
    "DAI": "SHV",
    "SPY": "SPY",
    "QQQ": "QQQ",
    "DIA": "DIA",
    "EWZ": "EWZ",
    "GLD": "GLD",
}


def _resolve_yf_symbol(sym: str, asset_class: str = "") -> str:
    s = (sym or "").strip().upper()
    if not s:
        return "SPY"
    if s in IOL_TO_YF_MAP:
        return IOL_TO_YF_MAP[s]
    ac = (asset_class or "").lower()
    if "cripto" in ac or "crypto" in ac:
        return f"{s}-USD" if not s.endswith("-USD") else s
    if "bono" in ac or "renta fija" in ac or "letra" in ac:
        return "EMB"
    if "fondo" in ac or "fci" in ac:
        return "SHV"
    return s


async def _fetch_yf_daily_closes(client: httpx.AsyncClient, symbol: str, range_str: str = "1y") -> pd.Series:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range={range_str}&interval=1d"
    try:
        r = await client.get(url, headers=YF_HEADERS)
        if r.status_code != 200:
            return pd.Series(dtype=float)
        res = (r.json().get("chart", {}).get("result") or [None])[0]
        if not res:
            return pd.Series(dtype=float)
        ts = res.get("timestamp") or []
        closes = ((res.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
        if not ts or not closes:
            return pd.Series(dtype=float)
        dates = [datetime.utcfromtimestamp(t).strftime("%Y-%m-%d") for t in ts]
        s = pd.Series(closes, index=pd.to_datetime(dates), dtype=float).dropna()
        s = s[~s.index.duplicated(keep="last")].sort_index()
        return s
    except Exception:
        return pd.Series(dtype=float)


def _compute_ghostfolio_health(
    holdings: list[dict[str, Any]],
    metrics: dict[str, Any],
    arg_macro: dict[str, Any] | None = None,
) -> dict[str, Any]:
    total_val = sum(max(0.0, float(h.get("value") or 0.0)) for h in holdings)
    if total_val <= 0:
        return {"score": 50, "grade": "C", "checks": [], "exposure": {}}

    weights = sorted([max(0.0, float(h.get("value") or 0.0)) / total_val for h in holdings], reverse=True)
    hhi = sum(w * w for w in weights)
    top1_pct = weights[0] * 100.0 if weights else 0.0
    n_pos = len([w for w in weights if w > 0.005])

    # Currency & asset-class breakdown
    usd_val = 0.0
    ars_val = 0.0
    by_class: dict[str, float] = {}
    for h in holdings:
        v = max(0.0, float(h.get("value") or 0.0))
        cls = str(h.get("asset_class") or "Acciones")
        by_class[cls] = by_class.get(cls, 0.0) + v
        cur = str(h.get("currency") or "").upper()
        cls_low = cls.lower()
        # CEDEARs, Crypto, USD stocks & USD bonds provide hard-currency (USD/CCL) coverage
        if cur in ("USD", "USDT", "USDC") or any(k in cls_low for k in ("cedear", "cripto", "crypto", "etf", "eeuu", "us")):
            usd_val += v
        else:
            ars_val += v

    usd_cov_pct = round((usd_val / total_val) * 100.0, 1)
    ars_cov_pct = round((ars_val / total_val) * 100.0, 1)

    checks: list[dict[str, Any]] = []
    score = 0

    # 1. Diversification
    if n_pos >= 6 and top1_pct <= 28:
        div_pts, div_status = 25, "OPTIMO"
        div_msg = f"Buena diversificación ({n_pos} activos; mayor posición {top1_pct:.1f}%)."
    elif n_pos >= 4 and top1_pct <= 40:
        div_pts, div_status = 18, "ACEPTABLE"
        div_msg = f"Concentración moderada ({n_pos} activos; top-1 pesa {top1_pct:.1f}%)."
    else:
        div_pts, div_status = 9, "ALERTA"
        div_msg = f"Alta concentración: tu mayor posición concentra el {top1_pct:.1f}% de la cartera."
    score += div_pts
    checks.append({"pillar": "Diversificación", "status": div_status, "points": div_pts, "max_points": 25, "detail": div_msg})

    # 2. Hard-currency / USD Hedge (key for Argentine investors)
    if 35 <= usd_cov_pct <= 85:
        fx_pts, fx_status = 20, "OPTIMO"
        fx_msg = f"Cobertura cambiaria balanceada: {usd_cov_pct:.1f}% en activos USD/CCL/Cripto vs {ars_cov_pct:.1f}% ARS."
    elif usd_cov_pct > 85:
        fx_pts, fx_status = 16, "ACEPTABLE"
        fx_msg = f"Cartera fuertemente dolarizada ({usd_cov_pct:.1f}% en moneda dura/CEDEARs/cripto)."
    else:
        fx_pts, fx_status = 10, "ALERTA"
        fx_msg = f"Exposición elevada a pesos ({ars_cov_pct:.1f}% ARS). Considerá sumar CEDEARs o bonos en USD."
    score += fx_pts
    checks.append({"pillar": "Cobertura USD / CCL", "status": fx_status, "points": fx_pts, "max_points": 20, "detail": fx_msg})

    # 3. Asset class balance
    n_classes = len([k for k, v in by_class.items() if v / total_val >= 0.05])
    if n_classes >= 3:
        cls_pts, cls_status = 20, "OPTIMO"
        cls_msg = f"Balance multi-activo saludable ({n_classes} clases con peso ≥ 5%)."
    elif n_classes == 2:
        cls_pts, cls_status = 14, "ACEPTABLE"
        cls_msg = f"Exposición en {n_classes} clases de activos. Podés diversificar con renta fija o ETFs."
    else:
        cls_pts, cls_status = 8, "ALERTA"
        cls_msg = "Cartera concentrada en una sola clase de activo."
    score += cls_pts
    checks.append({"pillar": "Balance por Clase", "status": cls_status, "points": cls_pts, "max_points": 20, "detail": cls_msg})

    # 4. Risk-Adjusted Efficiency (Sharpe & Drawdown)
    sharpe = float(metrics.get("sharpe") or 0.0)
    max_dd = abs(float(metrics.get("max_drawdown_pct") or 0.0))
    if sharpe >= 1.0 and max_dd <= 20:
        eff_pts, eff_status = 20, "OPTIMO"
        eff_msg = f"Relación riesgo/retorno sobresaliente (Sharpe {sharpe:.2f}, Max Drawdown -{max_dd:.1f}%)."
    elif sharpe >= 0.4:
        eff_pts, eff_status = 14, "ACEPTABLE"
        eff_msg = f"Eficiencia positiva (Sharpe {sharpe:.2f}, caída máxima -{max_dd:.1f}%)."
    else:
        eff_pts, eff_status = 7, "ALERTA"
        eff_msg = f"Volatilidad alta frente al retorno (Sharpe {sharpe:.2f}, Max DD -{max_dd:.1f}%)."
    score += eff_pts
    checks.append({"pillar": "Eficiencia Riesgo/Retorno", "status": eff_status, "points": eff_pts, "max_points": 20, "detail": eff_msg})

    # 5. Benchmark / Real Return Check
    port_ret = float(metrics.get("total_return_pct") or 0.0)
    bench_ret = float(metrics.get("benchmark_return_pct") or 0.0)
    ipc_12m = None
    if arg_macro and arg_macro.get("summary"):
        ipc_12m = arg_macro["summary"].get("ipc_12m_acum_pct")
    if port_ret >= bench_ret:
        bm_pts, bm_status = 15, "OPTIMO"
        bm_msg = f"Supera al benchmark ({port_ret:+.1f}% vs {bench_ret:+.1f}%)."
    elif port_ret > 0:
        bm_pts, bm_status = 10, "ACEPTABLE"
        bm_msg = f"Retorno positivo ({port_ret:+.1f}%), por debajo del benchmark ({bench_ret:+.1f}%)."
    else:
        bm_pts, bm_status = 5, "ALERTA"
        bm_msg = f"Rendimiento negativo en el período ({port_ret:+.1f}% vs benchmark {bench_ret:+.1f}%)."
    if ipc_12m:
        bm_msg += f" Inflación ARG 12M ref.: {ipc_12m:.1f}%."
    score += bm_pts
    checks.append({"pillar": "Desempeño vs Benchmark", "status": bm_status, "points": bm_pts, "max_points": 15, "detail": bm_msg})

    grade = "A+" if score >= 90 else ("A" if score >= 80 else ("B" if score >= 68 else ("C" if score >= 55 else "D")))
    return {
        "score": int(score),
        "grade": grade,
        "hhi_index": round(hhi, 3),
        "top1_weight_pct": round(top1_pct, 1),
        "positions_count": n_pos,
        "exposure": {
            "usd_hard_pct": usd_cov_pct,
            "ars_local_pct": ars_cov_pct,
            "by_class": [
                {"name": k, "pct": round((v / total_val) * 100.0, 1), "value": round(v, 2)}
                for k, v in sorted(by_class.items(), key=lambda kv: kv[1], reverse=True)
            ],
        },
        "checks": checks,
    }


async def compute_portfolio_quantstats(
    holdings: list[dict[str, Any]],
    benchmark: str = "^GSPC",
    period: str = "1y",
    arg_macro: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not holdings:
        holdings = [
            {"symbol": "SPY", "value": 3000, "asset_class": "CEDEARs", "currency": "USD"},
            {"symbol": "AAPL", "value": 2500, "asset_class": "CEDEARs", "currency": "USD"},
            {"symbol": "YPF", "value": 2000, "asset_class": "Acciones", "currency": "USD"},
            {"symbol": "GGAL", "value": 1500, "asset_class": "Acciones", "currency": "ARS"},
            {"symbol": "BTC", "value": 1000, "asset_class": "Cripto", "currency": "USD"},
        ]

    # Map top 15 holdings by value to Yahoo symbols
    cleaned = sorted(
        [h for h in holdings if float(h.get("value") or 0) > 0],
        key=lambda x: float(x.get("value") or 0),
        reverse=True,
    )[:15]
    total_v = sum(float(h["value"]) for h in cleaned)
    weights_by_yf: dict[str, float] = {}
    for h in cleaned:
        yf_sym = _resolve_yf_symbol(h.get("symbol", ""), h.get("asset_class", ""))
        weights_by_yf[yf_sym] = weights_by_yf.get(yf_sym, 0.0) + (float(h["value"]) / total_v)

    range_str = period if period in ("6mo", "1y", "2y") else "1y"
    bench_sym = benchmark if benchmark in ("^GSPC", "^MERV", "QQQ", "EEM") else "^GSPC"
    all_syms = list(weights_by_yf.keys())
    if bench_sym not in all_syms:
        all_syms.append(bench_sym)

    async with httpx.AsyncClient(timeout=14.0, follow_redirects=True) as client:
        series_list = await asyncio.gather(*[_fetch_yf_daily_closes(client, s, range_str) for s in all_syms])

    series_map = {s: ser for s, ser in zip(all_syms, series_list) if len(ser) >= 20}
    bench_series = series_map.get(bench_sym)

    # Build aligned daily returns DataFrame for available portfolio tickers
    avail_weights = {s: w for s, w in weights_by_yf.items() if s in series_map}
    if not avail_weights and bench_series is not None:
        avail_weights = {bench_sym: 1.0}
    if not avail_weights:
        return {"error": "No se pudieron obtener series históricas para calcular el Tear Sheet."}

    w_sum = sum(avail_weights.values())
    norm_w = {s: w / w_sum for s, w in avail_weights.items()}

    df_prices = pd.DataFrame({s: series_map[s] for s in norm_w.keys()}).ffill().dropna()
    df_rets = df_prices.pct_change().dropna()
    port_rets = sum(df_rets[s] * w for s, w in norm_w.items())
    port_rets = pd.Series(port_rets, index=df_rets.index).dropna()

    if len(port_rets) < 15:
        return {"error": "Historial insuficiente para calcular estadísticas cuantitativas."}

    # Align benchmark returns
    if bench_series is not None and len(bench_series) >= 20:
        b_rets = bench_series.pct_change().dropna().reindex(port_rets.index).fillna(0.0)
    else:
        b_rets = pd.Series(0.0, index=port_rets.index)

    # Core QuantStats calculations
    n_days = len(port_rets)
    ann_factor = 252.0
    cum_port = (1.0 + port_rets).cumprod()
    cum_bench = (1.0 + b_rets).cumprod()

    total_ret = float(cum_port.iloc[-1] - 1.0)
    bench_total_ret = float(cum_bench.iloc[-1] - 1.0)
    years = max(n_days / ann_factor, 0.1)
    cagr = float((cum_port.iloc[-1] ** (1.0 / years)) - 1.0) if cum_port.iloc[-1] > 0 else -1.0

    mean_daily = float(port_rets.mean())
    std_daily = float(port_rets.std(ddof=1)) if n_days > 1 else 0.0
    ann_vol = std_daily * math.sqrt(ann_factor)
    rf_daily = 0.042 / ann_factor  # 4.2% US Treasury risk-free reference
    sharpe = ((mean_daily - rf_daily) / std_daily) * math.sqrt(ann_factor) if std_daily > 1e-9 else 0.0

    downside = port_rets[port_rets < 0]
    down_std = float(np.sqrt((downside ** 2).mean())) if len(downside) > 0 else 0.0
    sortino = ((mean_daily - rf_daily) / down_std) * math.sqrt(ann_factor) if down_std > 1e-9 else 0.0

    # Drawdown & Underwater series
    running_max = cum_port.cummax()
    dd_series = (cum_port / running_max) - 1.0
    max_dd = float(dd_series.min())
    calmar = (cagr / abs(max_dd)) if abs(max_dd) > 1e-6 else 0.0

    # Max drawdown duration in trading days
    max_dd_dur = 0
    cur_dur = 0
    for v in dd_series:
        if v < -1e-6:
            cur_dur += 1
            if cur_dur > max_dd_dur:
                max_dd_dur = cur_dur
        else:
            cur_dur = 0

    # VaR & CVaR (95%)
    var_95 = float(np.percentile(port_rets, 5))
    tail_losses = port_rets[port_rets <= var_95]
    cvar_95 = float(tail_losses.mean()) if len(tail_losses) > 0 else var_95

    # Beta, Alpha & Correlation vs Benchmark
    cov = float(np.cov(port_rets, b_rets)[0][1]) if len(b_rets) > 1 else 0.0
    b_var = float(np.var(b_rets, ddof=1)) if len(b_rets) > 1 else 0.0
    beta = cov / b_var if b_var > 1e-10 else 1.0
    alpha_ann = (cagr - (0.042 + beta * (bench_total_ret / years - 0.042)))
    corr = float(port_rets.corr(b_rets)) if b_var > 1e-10 else 0.0
    if corr != corr:
        corr = 0.0

    gains = float(port_rets[port_rets > 0].sum())
    losses = abs(float(port_rets[port_rets < 0].sum()))
    profit_factor = gains / losses if losses > 1e-9 else (3.0 if gains > 0 else 0.0)
    win_rate_daily = float((port_rets > 0).mean() * 100.0)

    # Monthly Returns Heatmap Matrix
    monthly_rets = (1.0 + port_rets).resample("ME").prod() - 1.0
    win_rate_monthly = float((monthly_rets > 0).mean() * 100.0) if len(monthly_rets) > 0 else 0.0
    best_month = float(monthly_rets.max() * 100.0) if len(monthly_rets) > 0 else 0.0
    worst_month = float(monthly_rets.min() * 100.0) if len(monthly_rets) > 0 else 0.0

    heatmap_by_year: dict[int, dict[int, float]] = {}
    for dt, val in monthly_rets.items():
        yr = int(dt.year)
        mo = int(dt.month)
        heatmap_by_year.setdefault(yr, {})[mo] = round(float(val) * 100.0, 2)

    monthly_heatmap: list[dict[str, Any]] = []
    for yr in sorted(heatmap_by_year.keys()):
        months = [heatmap_by_year[yr].get(m) for m in range(1, 13)]
        ytd_factor = 1.0
        for mv in months:
            if mv is not None:
                ytd_factor *= 1.0 + (mv / 100.0)
        monthly_heatmap.append(
            {
                "year": yr,
                "months": months,
                "ytd_pct": round((ytd_factor - 1.0) * 100.0, 2),
            }
        )

    # Downsample chart curves to ~90 points for fast crisp SVG rendering
    step = max(1, len(cum_port) // 90)
    idxs = list(range(0, len(cum_port), step))
    if idxs[-1] != len(cum_port) - 1:
        idxs.append(len(cum_port) - 1)

    equity_curve = [
        {
            "date": cum_port.index[i].strftime("%Y-%m-%d"),
            "portfolio_pct": round(float(cum_port.iloc[i] - 1.0) * 100.0, 2),
            "benchmark_pct": round(float(cum_bench.iloc[i] - 1.0) * 100.0, 2),
            "drawdown_pct": round(float(dd_series.iloc[i]) * 100.0, 2),
        }
        for i in idxs
    ]

    metrics = {
        "total_return_pct": round(total_ret * 100.0, 2),
        "benchmark_return_pct": round(bench_total_ret * 100.0, 2),
        "cagr_pct": round(cagr * 100.0, 2),
        "annual_volatility_pct": round(ann_vol * 100.0, 2),
        "sharpe": round(sharpe, 2),
        "sortino": round(sortino, 2),
        "calmar": round(calmar, 2),
        "max_drawdown_pct": round(max_dd * 100.0, 2),
        "max_dd_duration_days": int(max_dd_dur),
        "var_95_pct": round(var_95 * 100.0, 2),
        "cvar_95_pct": round(cvar_95 * 100.0, 2),
        "win_rate_daily_pct": round(win_rate_daily, 1),
        "win_rate_monthly_pct": round(win_rate_monthly, 1),
        "best_day_pct": round(float(port_rets.max()) * 100.0, 2),
        "worst_day_pct": round(float(port_rets.min()) * 100.0, 2),
        "best_month_pct": round(best_month, 2),
        "worst_month_pct": round(worst_month, 2),
        "beta": round(beta, 2),
        "alpha_annual_pct": round(alpha_ann * 100.0, 2),
        "correlation": round(corr, 2),
        "profit_factor": round(profit_factor, 2),
    }

    health = _compute_ghostfolio_health(holdings, metrics, arg_macro)

    bench_labels = {"^GSPC": "S&P 500", "^MERV": "S&P Merval", "QQQ": "Nasdaq 100 (QQQ)", "EEM": "Emergentes (EEM)"}
    return {
        "benchmark": bench_sym,
        "benchmark_label": bench_labels.get(bench_sym, bench_sym),
        "period": range_str,
        "tickers_analyzed": list(norm_w.keys()),
        "metrics": metrics,
        "monthly_heatmap": monthly_heatmap,
        "equity_curve": equity_curve,
        "ghostfolio_health": health,
        "source": "QuantStats Engine + Ghostfolio Health Audit",
    }
