"""Live quantitative screener for IOL-tradable stocks (CEDEARs & Acciones ARG)
with high historical downside (drawdown from 52W high) and strong upside potential.
"""

from __future__ import annotations

import asyncio
import math
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd
import ta_compat as ta

# Curated liquid stocks actively traded on IOL (InvertirOnline):
# (yahoo_symbol, iol_ticker, category, label_instrument, sector_fallback)
IOL_UNIVERSE: List[Tuple[str, str, str, str, str]] = [
    # --- Acciones Argentinas (BYMA / ADRs operables en IOL) ---
    ("YPF", "YPFD", "ARG", "Acción ARG / ADR en IOL", "Energía"),
    ("GGAL", "GGAL", "ARG", "Acción ARG / ADR en IOL", "Finanzas"),
    ("BMA", "BMA", "ARG", "Acción ARG / ADR en IOL", "Finanzas"),
    ("PAM", "PAMP", "ARG", "Acción ARG / ADR en IOL", "Energía y Utilities"),
    ("VIST", "VIST", "ARG", "CEDEAR / ADR ARG en IOL", "Energía"),
    ("TGS", "TGSU2", "ARG", "Acción ARG / ADR en IOL", "Energía y Gas"),
    ("CEPU", "CEPU", "ARG", "Acción ARG / ADR en IOL", "Utilities"),
    ("BBAR", "BBAR", "ARG", "Acción ARG / ADR en IOL", "Finanzas"),
    ("SUPV", "SUPV", "ARG", "Acción ARG / ADR en IOL", "Finanzas"),
    ("LOMA", "LOMA", "ARG", "Acción ARG / ADR en IOL", "Materiales"),
    ("TEO", "TECO2", "ARG", "Acción ARG / ADR en IOL", "Telecomunicaciones"),
    ("EDN", "EDN", "ARG", "Acción ARG / ADR en IOL", "Utilities"),
    ("CRESY", "CRES", "ARG", "Acción ARG / ADR en IOL", "Agro y Real Estate"),
    ("IRS", "IRSA", "ARG", "Acción ARG / ADR en IOL", "Real Estate"),
    ("MELI", "MELI", "ARG", "CEDEAR / Tech ARG en IOL", "E-Commerce y Fintech"),
    ("GLOB", "GLOB", "ARG", "CEDEAR / Tech ARG en IOL", "Tecnología IT"),
    ("BIOX", "BIOX", "ARG", "CEDEAR / AgroTech ARG en IOL", "AgroTech"),
    ("TX", "TXAR", "ARG", "Acción ARG / ADR en IOL", "Siderurgia"),
    ("ALUA.BA", "ALUA", "ARG", "Acción ARG (BYMA) en IOL", "Materiales"),
    ("BYMA.BA", "BYMA", "ARG", "Acción ARG (BYMA) en IOL", "Finanzas"),
    ("COME.BA", "COME", "ARG", "Acción ARG (BYMA) en IOL", "Holding Industrial"),
    ("TRAN.BA", "TRAN", "ARG", "Acción ARG (BYMA) en IOL", "Utilities"),
    # --- CEDEARs Tech / Semis / Software en IOL ---
    ("NVDA", "NVDA", "CEDEAR", "CEDEAR en IOL", "Semiconductores"),
    ("AAPL", "AAPL", "CEDEAR", "CEDEAR en IOL", "Tecnología"),
    ("MSFT", "MSFT", "CEDEAR", "CEDEAR en IOL", "Software y Cloud"),
    ("GOOGL", "GOOGL", "CEDEAR", "CEDEAR en IOL", "Tecnología"),
    ("AMZN", "AMZN", "CEDEAR", "CEDEAR en IOL", "E-Commerce y Cloud"),
    ("META", "META", "CEDEAR", "CEDEAR en IOL", "Tecnología"),
    ("TSLA", "TSLA", "CEDEAR", "CEDEAR en IOL", "Automotriz y Energía"),
    ("AMD", "AMD", "CEDEAR", "CEDEAR en IOL", "Semiconductores"),
    ("INTC", "INTC", "CEDEAR", "CEDEAR en IOL", "Semiconductores"),
    ("QCOM", "QCOM", "CEDEAR", "CEDEAR en IOL", "Semiconductores"),
    ("AVGO", "AVGO", "CEDEAR", "CEDEAR en IOL", "Semiconductores"),
    ("MU", "MU", "CEDEAR", "CEDEAR en IOL", "Semiconductores"),
    ("ADBE", "ADBE", "CEDEAR", "CEDEAR en IOL", "Software"),
    ("CRM", "CRM", "CEDEAR", "CEDEAR en IOL", "Software Cloud"),
    ("ORCL", "ORCL", "CEDEAR", "CEDEAR en IOL", "Software y Cloud"),
    ("NFLX", "NFLX", "CEDEAR", "CEDEAR en IOL", "Streaming"),
    ("PYPL", "PYPL", "CEDEAR", "CEDEAR en IOL", "Fintech"),
    ("SHOP", "SHOP", "CEDEAR", "CEDEAR en IOL", "E-Commerce"),
    ("SPOT", "SPOT", "CEDEAR", "CEDEAR en IOL", "Streaming"),
    ("UBER", "UBER", "CEDEAR", "CEDEAR en IOL", "Movilidad y Tech"),
    ("ABNB", "ABNB", "CEDEAR", "CEDEAR en IOL", "Turismo Digital"),
    ("PLTR", "PLTR", "CEDEAR", "CEDEAR en IOL", "Software e IA"),
    ("SNOW", "SNOW", "CEDEAR", "CEDEAR en IOL", "Cloud Data"),
    ("PANW", "PANW", "CEDEAR", "CEDEAR en IOL", "Ciberseguridad"),
    ("ARM", "ARM", "CEDEAR", "CEDEAR en IOL", "Semiconductores"),
    ("COIN", "COIN", "CEDEAR", "CEDEAR en IOL", "Fintech / Cripto"),
    ("DIS", "DIS", "CEDEAR", "CEDEAR en IOL", "Entretenimiento"),
    ("CSCO", "CSCO", "CEDEAR", "CEDEAR en IOL", "Redes y Tech"),
    ("IBM", "IBM", "CEDEAR", "CEDEAR en IOL", "Tecnología"),
    # --- CEDEARs Salud / Farma en IOL ---
    ("LLY", "LLY", "CEDEAR", "CEDEAR en IOL", "Farmacéutica"),
    ("UNH", "UNH", "CEDEAR", "CEDEAR en IOL", "Salud"),
    ("JNJ", "JNJ", "CEDEAR", "CEDEAR en IOL", "Salud"),
    ("PFE", "PFE", "CEDEAR", "CEDEAR en IOL", "Farmacéutica"),
    ("MRK", "MRK", "CEDEAR", "CEDEAR en IOL", "Farmacéutica"),
    ("ABBV", "ABBV", "CEDEAR", "CEDEAR en IOL", "Farmacéutica"),
    ("NVO", "NVO", "CEDEAR", "CEDEAR en IOL", "Farmacéutica"),
    ("BMY", "BMY", "CEDEAR", "CEDEAR en IOL", "Farmacéutica"),
    ("AMGN", "AMGN", "CEDEAR", "CEDEAR en IOL", "Biotecnología"),
    ("MRNA", "MRNA", "CEDEAR", "CEDEAR en IOL", "Biotecnología"),
    # --- CEDEARs Consumo / Retail / Industriales en IOL ---
    ("NKE", "NKE", "CEDEAR", "CEDEAR en IOL", "Consumo"),
    ("SBUX", "SBUX", "CEDEAR", "CEDEAR en IOL", "Consumo"),
    ("KO", "KO", "CEDEAR", "CEDEAR en IOL", "Consumo Masivo"),
    ("PEP", "PEP", "CEDEAR", "CEDEAR en IOL", "Consumo Masivo"),
    ("MCD", "MCD", "CEDEAR", "CEDEAR en IOL", "Consumo"),
    ("WMT", "WMT", "CEDEAR", "CEDEAR en IOL", "Retail"),
    ("COST", "COST", "CEDEAR", "CEDEAR en IOL", "Retail"),
    ("HD", "HD", "CEDEAR", "CEDEAR en IOL", "Retail"),
    ("PG", "PG", "CEDEAR", "CEDEAR en IOL", "Consumo Masivo"),
    ("TGT", "TGT", "CEDEAR", "CEDEAR en IOL", "Retail"),
    ("BA", "BA", "CEDEAR", "CEDEAR en IOL", "Aeroespacial"),
    ("CAT", "CAT", "CEDEAR", "CEDEAR en IOL", "Industrial"),
    ("DE", "DE", "CEDEAR", "CEDEAR en IOL", "Maquinaria"),
    ("F", "F", "CEDEAR", "CEDEAR en IOL", "Automotriz"),
    ("GM", "GM", "CEDEAR", "CEDEAR en IOL", "Automotriz"),
    # --- CEDEARs Finanzas en IOL ---
    ("JPM", "JPM", "CEDEAR", "CEDEAR en IOL", "Banca"),
    ("BAC", "BAC", "CEDEAR", "CEDEAR en IOL", "Banca"),
    ("GS", "GS", "CEDEAR", "CEDEAR en IOL", "Banca de Inversión"),
    ("V", "V", "CEDEAR", "CEDEAR en IOL", "Pagos"),
    ("MA", "MA", "CEDEAR", "CEDEAR en IOL", "Pagos"),
    ("BRK-B", "BRKB", "CEDEAR", "CEDEAR en IOL", "Holding Financiero"),
    ("C", "C", "CEDEAR", "CEDEAR en IOL", "Banca"),
    ("NU", "NU", "CEDEAR", "CEDEAR en IOL", "Fintech LatAm"),
    # --- CEDEARs Energía / Materiales / Global / China / Brasil en IOL ---
    ("XOM", "XOM", "CEDEAR", "CEDEAR en IOL", "Energía"),
    ("CVX", "CVX", "CEDEAR", "CEDEAR en IOL", "Energía"),
    ("SLB", "SLB", "CEDEAR", "CEDEAR en IOL", "Servicios Petroleros"),
    ("HAL", "HAL", "CEDEAR", "CEDEAR en IOL", "Servicios Petroleros"),
    ("OXY", "OXY", "CEDEAR", "CEDEAR en IOL", "Energía"),
    ("VALE", "VALE", "CEDEAR", "CEDEAR en IOL", "Minería Brasil"),
    ("PBR", "PBR", "CEDEAR", "CEDEAR en IOL", "Energía Brasil"),
    ("NEM", "NEM", "CEDEAR", "CEDEAR en IOL", "Minería Oro"),
    ("FCX", "FCX", "CEDEAR", "CEDEAR en IOL", "Minería Cobre"),
    ("BABA", "BABA", "CEDEAR", "CEDEAR en IOL", "Tech China"),
    ("JD", "JD", "CEDEAR", "CEDEAR en IOL", "E-Commerce China"),
    ("BIDU", "BIDU", "CEDEAR", "CEDEAR en IOL", "Tech e IA China"),
    ("PDD", "PDD", "CEDEAR", "CEDEAR en IOL", "E-Commerce China"),
    ("TSM", "TSM", "CEDEAR", "CEDEAR en IOL", "Semiconductores"),
    ("ASML", "ASML", "CEDEAR", "CEDEAR en IOL", "Semiconductores"),
    ("SAP", "SAP", "CEDEAR", "CEDEAR en IOL", "Software Europa"),
    ("SONY", "SONY", "CEDEAR", "CEDEAR en IOL", "Tecnología Japón"),
    ("ITUB", "ITUB", "CEDEAR", "CEDEAR en IOL", "Banca Brasil"),
    ("BBD", "BBD", "CEDEAR", "CEDEAR en IOL", "Banca Brasil"),
    ("ABEV", "ABEV", "CEDEAR", "CEDEAR en IOL", "Consumo Brasil"),
]

IOL_META_BY_SYM: Dict[str, Dict[str, str]] = {
    sym: {
        "symbol": sym,
        "iol_ticker": iol_tk,
        "category": cat,
        "instrument_label": inst_lbl,
        "sector_fallback": sec,
    }
    for sym, iol_tk, cat, inst_lbl, sec in IOL_UNIVERSE
}

_SUGGESTIONS_CACHE: Dict[str, Any] = {"ts": 0.0, "data": None}


def _safe_num(val: Any) -> Optional[float]:
    if val is None:
        return None
    if isinstance(val, dict):
        val = val.get("raw")
    try:
        f = float(val)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, v))


def _map_rec_es(rec_key: Optional[str], rec_mean: Optional[float]) -> str:
    rk = (rec_key or "").strip().lower()
    mapping = {
        "strong_buy": "Compra Fuerte",
        "buy": "Compra",
        "outperform": "Compra",
        "hold": "Mantener",
        "underperform": "Subponderar",
        "sell": "Venta",
    }
    if rk in mapping:
        return mapping[rk]
    if rec_mean is not None:
        if rec_mean <= 1.75:
            return "Compra Fuerte"
        if rec_mean <= 2.45:
            return "Compra"
        if rec_mean <= 3.25:
            return "Mantener"
        return "Venta"
    return "Sin consenso"


def _fmt_es(n: float, dec: int = 1) -> str:
    return f"{n:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _build_justifications(item: Dict[str, Any], ccl: float) -> Tuple[str, str, List[Dict[str, str]], str]:
    """Generate transparent, data-grounded Spanish thesis, bullet justifications, and risk note."""
    dd = abs(item["drawdown_52w_pct"])
    up_tgt = item.get("upside_target_pct")
    rec_high = item.get("recovery_to_high_pct") or 0.0
    sma200 = item.get("dist_sma200_pct")
    rsi = item.get("rsi_14")
    fwd_pe = item.get("forward_pe")
    tr_pe = item.get("trailing_pe")
    roe = item.get("roe_pct")
    op_margin = item.get("operating_margin_pct")
    rev_g = item.get("revenue_growth_pct")
    div_y = item.get("dividend_yield_pct")
    n_analysts = item.get("analyst_count") or 0
    buy_pct = item.get("buy_ratio_pct")
    rec_label = item.get("consensus_label") or "Sin consenso"
    curr = item.get("currency") or "USD"
    price = item["price"]
    high52 = item["high_52w"]
    target_mean = item.get("target_mean")
    target_high = item.get("target_high")
    debt_eq = item.get("debt_to_equity")
    cat = item["category"]

    # Badge selection
    if up_tgt is not None and up_tgt >= 30 and dd >= 25:
        badge = "Alta Asimetría · Castigo + Consenso"
    elif rsi is not None and rsi <= 35 and dd >= 18:
        badge = "Sobreventa Técnica · Rebote Potencial"
    elif cat == "ARG" and dd >= 20:
        badge = "Oportunidad ARG · Reversión Cíclica"
    elif fwd_pe is not None and 0 < fwd_pe <= 15 and dd >= 18:
        badge = "Value Castigada · Múltiplo Bajo"
    elif up_tgt is not None and up_tgt >= 20:
        badge = "Potencial Alcista · Consenso Favorable"
    else:
        badge = "Corrección con Potencial de Recuperación"

    # Headline thesis
    if up_tgt is not None and n_analysts > 0:
        pe_part = f" con P/E futuro de {_fmt_es(fwd_pe, 1)}x" if (fwd_pe and fwd_pe > 0) else ""
        headline = (
            f"Retrocedió {_fmt_es(dd, 1)}% desde su máximo anual, pero el consenso de {n_analysts} analistas "
            f"proyecta +{_fmt_es(up_tgt, 1)}% de suba{pe_part}."
        )
    else:
        headline = (
            f"Acumula un castigo de -{_fmt_es(dd, 1)}% desde su máximo de 52 semanas "
            f"(+{_fmt_es(rec_high, 1)}% de recorrido potencial solo para volver a máximos)."
        )

    justifications: List[Dict[str, str]] = []

    # 1. Downside / Drawdown justification
    sma_txt = ""
    if sma200 is not None and sma200 < -2:
        sma_txt = f" Además cotiza {_fmt_es(abs(sma200), 1)}% por debajo de su media de 200 ruedas (descuento frente a su tendencia de largo plazo)."
    elif sma200 is not None and sma200 >= 0:
        sma_txt = f" Ya comenzó a estabilizarse (+{_fmt_es(sma200, 1)}% sobre la media de 200 ruedas)."
    justifications.append(
        {
            "tag": "DOWNSIDE",
            "title": f"Castigo de -{_fmt_es(dd, 1)}% desde máximo anual",
            "detail": (
                f"Cotiza en {curr} {_fmt_es(price, 2)} frente a un máximo de 52 semanas de {curr} {_fmt_es(high52, 2)}. "
                f"Solo recuperar su máximo previo implicaría una suba de +{_fmt_es(rec_high, 1)}%.{sma_txt}"
            ),
        }
    )

    # 2. Upside / Analyst Consensus justification
    if target_mean is not None and up_tgt is not None:
        high_part = (
            f" El escenario más optimista apunta a {curr} {_fmt_es(target_high, 2)} (+{_fmt_es((target_high / price - 1) * 100, 1)}%)."
            if (target_high and target_high > target_mean)
            else ""
        )
        buy_part = (
            f" El {_fmt_es(buy_pct, 0)}% recomienda Compra/Compra Fuerte."
            if (buy_pct is not None and n_analysts >= 2)
            else ""
        )
        justifications.append(
            {
                "tag": "UPSIDE",
                "title": f"Precio objetivo consenso: +{_fmt_es(up_tgt, 1)}% ({rec_label})",
                "detail": (
                    f"{n_analysts} analistas fijan un target medio de {curr} {_fmt_es(target_mean, 2)}.{buy_part}{high_part}"
                ),
            }
        )
    else:
        justifications.append(
            {
                "tag": "UPSIDE",
                "title": f"Potencial de reversión técnica de +{_fmt_es(rec_high, 1)}%",
                "detail": (
                    f"Sin cobertura extensa de targets en Wall Street; la tesis de upside se apoya en la brecha "
                    f"contra su máximo anual ({curr} {_fmt_es(high52, 2)}) y su valuación relativa."
                ),
            }
        )

    # 3. Valuation & Fundamentals justification
    fund_bits: List[str] = []
    if fwd_pe and fwd_pe > 0:
        if tr_pe and tr_pe > fwd_pe * 1.12:
            fund_bits.append(
                f"P/E futuro de {_fmt_es(fwd_pe, 1)}x vs. actual {_fmt_es(tr_pe, 1)}x (el mercado descuenta expansión de ganancias)"
            )
        else:
            fund_bits.append(f"P/E proyectado de {_fmt_es(fwd_pe, 1)}x")
    elif tr_pe and tr_pe > 0:
        fund_bits.append(f"P/E histórico de {_fmt_es(tr_pe, 1)}x")

    if roe is not None and roe > 0:
        fund_bits.append(f"ROE de {_fmt_es(roe, 1)}%")
    if op_margin is not None and op_margin > 0:
        fund_bits.append(f"margen operativo de {_fmt_es(op_margin, 1)}%")
    if rev_g is not None and rev_g > 0:
        fund_bits.append(f"ingresos creciendo +{_fmt_es(rev_g, 1)}% interanual")
    if div_y is not None and div_y >= 1.5:
        fund_bits.append(f"dividendo anual de {_fmt_es(div_y, 2)}%")

    if fund_bits:
        justifications.append(
            {
                "tag": "FUNDAMENTALES",
                "title": "Respaldo de valuación y rentabilidad",
                "detail": "; ".join(fund_bits).capitalize() + ".",
            }
        )

    # 4. Technical / Timing justification
    if rsi is not None:
        if rsi <= 32:
            tech_title = f"Zona de sobreventa marcada (RSI 14: {_fmt_es(rsi, 1)})"
            tech_detail = "El oscilador RSI(14) refleja fatiga vendedora extrema; históricamente aumenta la probabilidad de rebote técnico."
        elif rsi <= 45:
            tech_title = f"Presión bajista moderada (RSI 14: {_fmt_es(rsi, 1)})"
            tech_detail = "Cotiza en zona baja de momentum sin estar sobrecomprada, ofreciendo punto de entrada escalonado."
        elif rsi <= 60:
            tech_title = f"Momentum en transición (RSI 14: {_fmt_es(rsi, 1)})"
            tech_detail = "El activo intenta formar piso técnico tras la caída acumulada en el último año."
        else:
            tech_title = f"Rebote ya iniciado (RSI 14: {_fmt_es(rsi, 1)})"
            tech_detail = "Muestra tracción alcista reciente, aunque todavía conserva descuento frente a máximos de 52 semanas."
        justifications.append({"tag": "TÉCNICO", "title": tech_title, "detail": tech_detail})

    # 5. IOL access note
    ars_ref = f" (equiv. ref. ARS {_fmt_es(price * ccl, 0)} al CCL)" if (curr == "USD" and ccl > 0) else ""
    justifications.append(
        {
            "tag": "IOL",
            "title": f"Operable en IOL como {item['iol_ticker']} ({item['instrument_label']})",
            "detail": f"Disponible en InvertirOnline bajo ticker local {item['iol_ticker']} · cotización de referencia {curr} {_fmt_es(price, 2)}{ars_ref}.",
        }
    )

    # Honest Risk Counterpoint
    risks: List[str] = []
    if cat == "ARG":
        risks.append("Alta volatilidad y sensibilidad al riesgo país / tipo de cambio argentino.")
    if dd >= 45:
        risks.append("Caída superior al 45%: conviene validar que no exista deterioro estructural del negocio (evitar 'cuchillo cayendo').")
    if rev_g is not None and rev_g < 0:
        risks.append(f"Ingresos en contracción ({_fmt_es(rev_g, 1)}% YoY), lo que puede demorar la recuperación.")
    if debt_eq is not None and debt_eq > 150:
        risks.append(f"Apalancamiento elevado (Deuda/Patrimonio {_fmt_es(debt_eq, 0)}%).")
    if not risks:
        risks.append("Una acción castigada puede permanecer barata más tiempo del esperado; diversificar y usar horizonte de mediano/largo plazo.")

    return badge, headline, justifications, " ".join(risks[:2])


async def compute_iol_suggestions(
    yahoo_client: Any,
    fetch_dolar_rates: Callable[[], Any],
    fetch_spark_closes: Callable[[List[str], str], Any],
    category: str = "all",
    min_drawdown: float = 10.0,
    sort_by: str = "score",
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """Screen IOL-tradable stocks for strongest drawdown + upside asymmetry with live justifications."""
    now = datetime.now().timestamp()
    if not force_refresh and _SUGGESTIONS_CACHE["data"] and (now - _SUGGESTIONS_CACHE["ts"] < 300):
        base = _SUGGESTIONS_CACHE["data"]
    else:
        dolar = await fetch_dolar_rates()
        ccl = float((dolar or {}).get("ccl") or 1200.0)

        all_syms = [row[0] for row in IOL_UNIVERSE]
        chunks = [all_syms[i : i + 35] for i in range(0, len(all_syms), 35)]
        quote_payloads = await asyncio.gather(
            *[
                yahoo_client.get_json(
                    "https://query1.finance.yahoo.com/v7/finance/quote",
                    params={"symbols": ",".join(chunk)},
                    needs_crumb=True,
                )
                for chunk in chunks
            ]
        )

        stage1: List[Dict[str, Any]] = []
        for payload in quote_payloads:
            if not payload:
                continue
            for item in payload.get("quoteResponse", {}).get("result", []):
                sym = str(item.get("symbol") or "").upper()
                meta = IOL_META_BY_SYM.get(sym)
                if not meta:
                    continue
                price = _safe_num(item.get("regularMarketPrice"))
                high_52w = _safe_num(item.get("fiftyTwoWeekHigh"))
                low_52w = _safe_num(item.get("fiftyTwoWeekLow"))
                if not price or price <= 0 or not high_52w or high_52w <= 0:
                    continue

                dd_pct = ((price / high_52w) - 1.0) * 100.0  # negative when below 52w high
                rec_high_pct = ((high_52w / price) - 1.0) * 100.0
                sma200_raw = _safe_num(item.get("twoHundredDayAverageChangePercent"))
                sma50_raw = _safe_num(item.get("fiftyDayAverageChangePercent"))
                dist_sma200 = round(sma200_raw * 100.0, 2) if sma200_raw is not None else None
                dist_sma50 = round(sma50_raw * 100.0, 2) if sma50_raw is not None else None
                chg_1d = _safe_num(item.get("regularMarketChangePercent")) or 0.0
                tr_pe = _safe_num(item.get("trailingPE"))
                fwd_pe = _safe_num(item.get("forwardPE"))
                p_book = _safe_num(item.get("priceToBook"))
                div_raw = _safe_num(item.get("dividendYield"))
                div_pct = round(div_raw, 2) if (div_raw is not None and div_raw < 30) else None
                mcap = _safe_num(item.get("marketCap")) or 0.0
                currency = str(item.get("currency") or "USD").upper()
                mcap_usd = (mcap / ccl) if (currency == "ARS" and ccl > 0) else mcap

                rating_str = str(item.get("averageAnalystRating") or "")
                rating_num = None
                if rating_str:
                    try:
                        rating_num = float(rating_str.split("-")[0].strip())
                    except Exception:
                        rating_num = None

                # Preliminary rank to select top beaten-down finalists for Stage 2 deep summary
                dd_abs = max(0.0, -dd_pct)
                prelim = dd_abs * 1.4
                if rating_num is not None:
                    prelim += max(0.0, (3.2 - rating_num) * 18.0)
                if fwd_pe is not None and 2 < fwd_pe < 25:
                    prelim += (25.0 - fwd_pe) * 0.6
                if dist_sma200 is not None and dist_sma200 < 0:
                    prelim += min(25.0, abs(dist_sma200) * 0.4)

                stage1.append(
                    {
                        "symbol": sym,
                        "iol_ticker": meta["iol_ticker"],
                        "category": meta["category"],
                        "instrument_label": meta["instrument_label"],
                        "sector_fallback": meta["sector_fallback"],
                        "name": item.get("shortName") or item.get("longName") or sym,
                        "currency": currency,
                        "price": round(price, 2),
                        "change_1d": round(chg_1d, 2),
                        "high_52w": round(high_52w, 2),
                        "low_52w": round(low_52w, 2) if low_52w else None,
                        "drawdown_52w_pct": round(dd_pct, 2),
                        "recovery_to_high_pct": round(rec_high_pct, 2),
                        "dist_sma200_pct": dist_sma200,
                        "dist_sma50_pct": dist_sma50,
                        "trailing_pe": round(tr_pe, 2) if (tr_pe and tr_pe > 0) else None,
                        "forward_pe": round(fwd_pe, 2) if (fwd_pe and fwd_pe > 0) else None,
                        "price_to_book": round(p_book, 2) if (p_book and p_book > 0) else None,
                        "dividend_yield_pct": div_pct,
                        "market_cap_usd": round(mcap_usd, 0),
                        "rating_num_v7": rating_num,
                        "rating_str_v7": rating_str,
                        "_prelim": prelim,
                    }
                )

        # Pick top beaten-down candidates across both CEDEARs and ARG stocks for deep Stage 2 analysis
        cedears_s1 = sorted(
            [x for x in stage1 if x["category"] == "CEDEAR" and x["drawdown_52w_pct"] <= -6.0],
            key=lambda x: x["_prelim"],
            reverse=True,
        )[:22]
        arg_s1 = sorted(
            [x for x in stage1 if x["category"] == "ARG" and x["drawdown_52w_pct"] <= -5.0],
            key=lambda x: x["_prelim"],
            reverse=True,
        )[:14]
        finalists = cedears_s1 + arg_s1
        finalist_syms = [x["symbol"] for x in finalists]

        # Stage 2: Parallel quoteSummary (targets, analyst consensus, fundamentals) + 3mo spark for RSI(14)
        async def _load_summary(sym: str) -> Tuple[str, Dict[str, Any]]:
            data = await yahoo_client.get_json(
                f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{sym}",
                params={"modules": "financialData,assetProfile,recommendationTrend"},
                needs_crumb=True,
            )
            if not data:
                return sym, {}
            res = (data.get("quoteSummary") or {}).get("result") or []
            if not res or not isinstance(res[0], dict):
                return sym, {}
            return sym, res[0]

        summary_pairs, spark_df = await asyncio.gather(
            asyncio.gather(*[_load_summary(s) for s in finalist_syms]),
            fetch_spark_closes(finalist_syms, "3mo"),
        )
        summary_map = dict(summary_pairs)

        # Compute RSI(14) per symbol
        rsi_map: Dict[str, Optional[float]] = {}
        if isinstance(spark_df, pd.DataFrame) and not spark_df.empty:
            for sym in finalist_syms:
                if sym in spark_df.columns:
                    s_clean = spark_df[sym].dropna()
                    if len(s_clean) >= 16:
                        try:
                            rsi_s = ta.rsi(s_clean, length=14)
                            if rsi_s is not None and not rsi_s.dropna().empty:
                                val = float(rsi_s.dropna().iloc[-1])
                                if math.isfinite(val):
                                    rsi_map[sym] = round(val, 1)
                        except Exception:
                            pass

        enriched: List[Dict[str, Any]] = []
        for row in finalists:
            sym = row["symbol"]
            price = row["price"]
            s_obj = summary_map.get(sym) or {}
            fin = s_obj.get("financialData") or {}
            prof = s_obj.get("assetProfile") or {}
            rec_trend = (s_obj.get("recommendationTrend") or {}).get("trend") or []

            target_mean = _safe_num(fin.get("targetMeanPrice"))
            target_high = _safe_num(fin.get("targetHighPrice"))
            target_low = _safe_num(fin.get("targetLowPrice"))
            n_analysts = int(_safe_num(fin.get("numberOfAnalystOpinions")) or 0)
            rec_mean = _safe_num(fin.get("recommendationMean")) or row.get("rating_num_v7")
            rec_key = fin.get("recommendationKey")

            buy_cnt = 0
            total_rec_cnt = 0
            if rec_trend and isinstance(rec_trend[0], dict):
                t0 = rec_trend[0]
                sb = int(_safe_num(t0.get("strongBuy")) or 0)
                b = int(_safe_num(t0.get("buy")) or 0)
                h = int(_safe_num(t0.get("hold")) or 0)
                sl = int(_safe_num(t0.get("sell")) or 0)
                ssl = int(_safe_num(t0.get("strongSell")) or 0)
                buy_cnt = sb + b
                total_rec_cnt = sb + b + h + sl + ssl
            buy_ratio_pct = round((buy_cnt / total_rec_cnt) * 100.0, 1) if total_rec_cnt > 0 else None

            upside_target_pct = (
                round(((target_mean / price) - 1.0) * 100.0, 2)
                if (target_mean and target_mean > 0 and price > 0)
                else None
            )
            upside_high_pct = (
                round(((target_high / price) - 1.0) * 100.0, 2)
                if (target_high and target_high > 0 and price > 0)
                else None
            )

            rev_g_raw = _safe_num(fin.get("revenueGrowth"))
            roe_raw = _safe_num(fin.get("returnOnEquity"))
            opm_raw = _safe_num(fin.get("operatingMargins"))
            debt_eq = _safe_num(fin.get("debtToEquity"))

            rev_g_pct = round(rev_g_raw * 100.0, 1) if rev_g_raw is not None else None
            roe_pct = round(roe_raw * 100.0, 1) if roe_raw is not None else None
            opm_pct = round(opm_raw * 100.0, 1) if opm_raw is not None else None
            rsi_14 = rsi_map.get(sym)
            consensus_label = _map_rec_es(rec_key, rec_mean)

            # Skip stocks where Wall Street consensus sees ZERO or negative upside (unless no analysts cover)
            if upside_target_pct is not None and upside_target_pct < 3.0:
                continue

            # --- 4-Pillar Composite Score (0–100) ---
            dd_abs = abs(row["drawdown_52w_pct"])
            # Pillar 1: Downside magnitude (sweet spot 15% - 65% drawdown + below SMA 200)
            downside_sc = _clamp((dd_abs / 55.0) * 85.0)
            if row["dist_sma200_pct"] is not None and row["dist_sma200_pct"] < 0:
                downside_sc = _clamp(downside_sc + min(15.0, abs(row["dist_sma200_pct"]) * 0.5))

            # Pillar 2: Upside potential (consensus target upside + recovery to 52W high)
            if upside_target_pct is not None:
                upside_sc = _clamp((upside_target_pct / 50.0) * 78.0 + min(22.0, row["recovery_to_high_pct"] * 0.25))
            else:
                upside_sc = _clamp((row["recovery_to_high_pct"] / 80.0) * 72.0)

            # Pillar 3: Analyst conviction
            if rec_mean is not None:
                cons_sc = _clamp(((3.5 - rec_mean) / 2.3) * 75.0)
                if n_analysts >= 10:
                    cons_sc = _clamp(cons_sc + 15.0)
                elif n_analysts >= 4:
                    cons_sc = _clamp(cons_sc + 8.0)
                if buy_ratio_pct is not None and buy_ratio_pct >= 65:
                    cons_sc = _clamp(cons_sc + 10.0)
            else:
                cons_sc = 48.0

            # Pillar 4: Quality, Valuation & Technical Timing
            qt_sc = 42.0
            fwd_pe = row["forward_pe"]
            tr_pe = row["trailing_pe"]
            if fwd_pe is not None and fwd_pe > 0:
                if fwd_pe <= 14:
                    qt_sc += 22.0
                elif fwd_pe <= 22:
                    qt_sc += 14.0
                elif fwd_pe <= 32:
                    qt_sc += 6.0
                if tr_pe is not None and tr_pe > fwd_pe * 1.1:
                    qt_sc += 8.0
            if roe_pct is not None and roe_pct >= 12:
                qt_sc += 10.0
            if opm_pct is not None and opm_pct >= 10:
                qt_sc += 8.0
            if rev_g_pct is not None and rev_g_pct > 5:
                qt_sc += 8.0
            if rsi_14 is not None:
                if rsi_14 <= 32:
                    qt_sc += 16.0
                elif rsi_14 <= 44:
                    qt_sc += 10.0
                elif rsi_14 >= 68:
                    qt_sc -= 8.0
            qt_sc = _clamp(qt_sc)

            opportunity_score = round(
                downside_sc * 0.30 + upside_sc * 0.35 + cons_sc * 0.15 + qt_sc * 0.20,
                1,
            )

            out_item: Dict[str, Any] = {
                "symbol": sym,
                "iol_ticker": row["iol_ticker"],
                "name": row["name"],
                "category": row["category"],
                "instrument_label": row["instrument_label"],
                "sector": prof.get("sector") or row["sector_fallback"],
                "industry": prof.get("industry") or row["sector_fallback"],
                "currency": row["currency"],
                "price": price,
                "price_ars": round(price * ccl, 0) if row["currency"] == "USD" else price,
                "change_1d": row["change_1d"],
                "high_52w": row["high_52w"],
                "low_52w": row["low_52w"],
                "drawdown_52w_pct": row["drawdown_52w_pct"],
                "recovery_to_high_pct": row["recovery_to_high_pct"],
                "dist_sma200_pct": row["dist_sma200_pct"],
                "dist_sma50_pct": row["dist_sma50_pct"],
                "target_mean": round(target_mean, 2) if target_mean else None,
                "target_high": round(target_high, 2) if target_high else None,
                "target_low": round(target_low, 2) if target_low else None,
                "upside_target_pct": upside_target_pct,
                "upside_high_pct": upside_high_pct,
                "analyst_count": n_analysts,
                "consensus_label": consensus_label,
                "recommendation_mean": round(rec_mean, 2) if rec_mean else None,
                "buy_ratio_pct": buy_ratio_pct,
                "trailing_pe": tr_pe,
                "forward_pe": fwd_pe,
                "price_to_book": row["price_to_book"],
                "roe_pct": roe_pct,
                "operating_margin_pct": opm_pct,
                "revenue_growth_pct": rev_g_pct,
                "dividend_yield_pct": row["dividend_yield_pct"],
                "debt_to_equity": round(debt_eq, 1) if debt_eq is not None else None,
                "rsi_14": rsi_14,
                "market_cap_usd": row["market_cap_usd"],
                "opportunity_score": opportunity_score,
                "pillars": {
                    "downside": round(downside_sc),
                    "upside": round(upside_sc),
                    "consensus": round(cons_sc),
                    "quality_tech": round(qt_sc),
                },
            }

            badge, headline, justifications, risk_note = _build_justifications(out_item, ccl)
            out_item["badge"] = badge
            out_item["headline_thesis"] = headline
            out_item["justifications"] = justifications
            out_item["risk_note"] = risk_note
            enriched.append(out_item)

        enriched.sort(key=lambda x: x["opportunity_score"], reverse=True)
        base = {
            "updated_at": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "ccl": ccl,
            "universe_scanned": len(stage1),
            "items": enriched,
        }
        _SUGGESTIONS_CACHE["ts"] = now
        _SUGGESTIONS_CACHE["data"] = base

    # Apply requested filter & sort
    cat_norm = (category or "all").strip().upper()
    filtered = [
        it
        for it in base["items"]
        if (cat_norm == "ALL" or it["category"] == cat_norm)
        and abs(it["drawdown_52w_pct"]) >= max(0.0, float(min_drawdown))
    ]

    sort_key = (sort_by or "score").strip().lower()
    if sort_key == "downside":
        filtered.sort(key=lambda x: x["drawdown_52w_pct"])  # most negative first
    elif sort_key == "upside":
        filtered.sort(
            key=lambda x: (
                x["upside_target_pct"] if x["upside_target_pct"] is not None else x["recovery_to_high_pct"]
            ),
            reverse=True,
        )
    elif sort_key == "rsi":
        filtered.sort(key=lambda x: x["rsi_14"] if x["rsi_14"] is not None else 99.0)
    else:
        filtered.sort(key=lambda x: x["opportunity_score"], reverse=True)

    avg_dd = round(sum(x["drawdown_52w_pct"] for x in filtered) / len(filtered), 1) if filtered else 0.0
    ups_vals = [x["upside_target_pct"] for x in filtered if x["upside_target_pct"] is not None]
    avg_up = round(sum(ups_vals) / len(ups_vals), 1) if ups_vals else 0.0

    return {
        "updated_at": base["updated_at"],
        "ccl": base["ccl"],
        "universe_scanned": base["universe_scanned"],
        "total_opportunities": len(filtered),
        "avg_drawdown_pct": avg_dd,
        "avg_upside_pct": avg_up,
        "items": filtered,
    }
