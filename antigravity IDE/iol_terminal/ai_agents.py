"""
Multi-Agent Financial Debate (TradingAgents), Deep Autonomous Research (Dexter) & Portfolio Advisor.
Inspired by:
  - TauricResearch/TradingAgents (Fundamental, Technical, News/Sentiment, Bull vs. Bear, Risk Manager)
  - virattt/dexter (Plan -> Gather -> Verify -> Synthesize autonomous research trace)

Primary AI Providers:
  1. NVIDIA NIM (`https://integrate.api.nvidia.com/v1/chat/completions` — verified active models:
     `nvidia/nemotron-3.5-lightning-30b-a3b`, `nvidia/nemotron-3-ultra-550b-a55b`, `mistralai/mistral-large-4-1t-a52b`)
  2. xAI Grok (`https://api.x.ai/v1/chat/completions` — `grok-4.7`, `grok-4`, `grok-3`)
  3. Google Gemini 3.8 Flash (`gemini-3.8-flash` via Interactions API) as optional fallback
  4. Quantitative Live-Data Engine when no API key is configured.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime
from typing import Any

import httpx

NVIDIA_CHAT_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
NVIDIA_MODELS = [
    "nvidia/nemotron-3.5-lightning-30b-a3b",
    "nvidia/nemotron-3-ultra-550b-a55b",
    "mistralai/mistral-large-4-1t-a52b",
]

XAI_CHAT_URL = "https://api.x.ai/v1/chat/completions"
XAI_MODELS = [
    "grok-4.7",
    "grok-4",
    "grok-3",
]

GEMINI_INTERACTIONS_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
GEMINI_MODEL_ID = "gemini-3.8-flash"
GEMINI_API_REVISION = "2026-05-20"


def get_ai_provider_status() -> dict[str, Any]:
    if os.environ.get("NVIDIA_API_KEY") or os.environ.get("NGC_API_KEY"):
        return {"configured": True, "provider": "nvidia", "label": f"NVIDIA NIM ({NVIDIA_MODELS[0]})"}
    if os.environ.get("XAI_API_KEY") or os.environ.get("GROK_API_KEY"):
        return {"configured": True, "provider": "grok", "label": f"xAI Grok ({XAI_MODELS[0]})"}
    if os.environ.get("GEMINI_API_KEY"):
        return {"configured": True, "provider": "gemini", "label": f"Gemini ({GEMINI_MODEL_ID})"}
    return {"configured": False, "provider": None, "label": "Sin API Key en servidor (podés pegar tu key NVIDIA NIM o Grok)"}


def _f(val: Any, default: float = 0.0) -> float:
    try:
        if val is None:
            return default
        x = float(val)
        return x if x == x else default
    except Exception:
        return default


def _fmt_num(val: Any, dec: int = 2, suffix: str = "") -> str:
    if val is None:
        return "N/D"
    try:
        x = float(val)
        if x != x:
            return "N/D"
        return f"{x:,.{dec}f}{suffix}".replace(",", "X").replace(".", ",").replace("X", ".")
    except Exception:
        return "N/D"


def _fmt_compact_usd(val: Any) -> str:
    x = _f(val, 0.0)
    if x <= 0:
        return "N/D"
    if x >= 1e12:
        return f"USD {x / 1e12:.2f}T"
    if x >= 1e9:
        return f"USD {x / 1e9:.2f}B"
    if x >= 1e6:
        return f"USD {x / 1e6:.1f}M"
    return f"USD {x:,.0f}"


def _strip_think_and_fences(raw: str) -> str:
    txt = re.sub(r"<think>[\s\S]*?</think>", "", raw or "", flags=re.IGNORECASE).strip()
    if txt.startswith("```"):
        txt = txt.split("\n", 1)[-1]
        if txt.endswith("```"):
            txt = txt[:-3]
    return txt.strip()


def _resolve_key_and_provider(
    api_key: str | None = None,
    provider: str | None = None,
    *,
    allow_grok: bool = True,
) -> tuple[str, str]:
    k = (api_key or "").strip()
    p = (provider or "").strip().lower()
    if k:
        resolved_provider = ""
        if p in ("nvidia", "grok", "xai", "gemini"):
            resolved_provider = "grok" if p == "xai" else p
        elif k.startswith("xai-"):
            resolved_provider = "grok"
        elif k.startswith("nvapi-"):
            resolved_provider = "nvidia"
        elif k.startswith("AIza"):
            resolved_provider = "gemini"
        else:
            resolved_provider = "nvidia"
        if resolved_provider != "grok" or allow_grok:
            return k, resolved_provider

    nv = (os.environ.get("NVIDIA_API_KEY") or os.environ.get("NGC_API_KEY") or "").strip()
    if nv:
        return nv, "nvidia"
    xai = (os.environ.get("XAI_API_KEY") or os.environ.get("GROK_API_KEY") or "").strip()
    if xai and allow_grok:
        return xai, "grok"
    gem = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if gem:
        return gem, "gemini"
    return "", ""


async def _call_openai_compat(
    url: str,
    api_key: str,
    models: list[str],
    system_prompt: str,
    user_prompt: str,
) -> tuple[str | None, str | None, str | None]:
    """Returns (content_text, model_used, error_msg)."""
    last_err: str | None = None
    async with httpx.AsyncClient(timeout=26.0) as client:
        for model_id in models:
            try:
                r = await client.post(
                    url,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                    },
                    json={
                        "model": model_id,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "temperature": 0.25,
                        "max_tokens": 900,
                    },
                )
                if r.status_code == 200:
                    data = r.json()
                    msg = ((data.get("choices") or [{}])[0].get("message") or {})
                    content = (msg.get("content") or "").strip()
                    if content:
                        return _strip_think_and_fences(content), model_id, None
                elif r.status_code in (401, 403):
                    return None, None, f"API Key inválida o sin permisos (HTTP {r.status_code}). Verificá tu clave."
                else:
                    last_err = f"HTTP {r.status_code} en {model_id}"
            except Exception as exc:
                last_err = str(exc)
    return None, None, last_err


async def _call_llm(
    system_prompt: str,
    user_prompt: str,
    api_key: str | None = None,
    provider: str | None = None,
    expect_json: bool = False,
    allow_grok: bool = True,
) -> tuple[Any, str | None, str | None]:
    """
    Unified LLM caller prioritizing NVIDIA NIM and xAI Grok.
    Returns (parsed_or_text, engine_label, error_msg).
    """
    key, prov = _resolve_key_and_provider(api_key, provider, allow_grok=allow_grok)
    if not key:
        return None, None, None

    raw_text: str | None = None
    engine_label: str | None = None
    err_msg: str | None = None

    if prov == "nvidia":
        raw_text, used_model, err_msg = await _call_openai_compat(
            NVIDIA_CHAT_URL, key, NVIDIA_MODELS, system_prompt, user_prompt
        )
        if used_model:
            engine_label = f"NVIDIA NIM · {used_model}"
    elif prov == "grok":
        raw_text, used_model, err_msg = await _call_openai_compat(
            XAI_CHAT_URL, key, XAI_MODELS, system_prompt, user_prompt
        )
        if used_model:
            engine_label = f"xAI Grok · {used_model}"
    elif prov == "gemini":
        try:
            async with httpx.AsyncClient(timeout=24.0) as client:
                r = await client.post(
                    GEMINI_INTERACTIONS_URL,
                    headers={
                        "x-goog-api-key": key,
                        "Content-Type": "application/json",
                        "Api-Revision": GEMINI_API_REVISION,
                    },
                    json={"model": GEMINI_MODEL_ID, "input": f"{system_prompt}\n\n{user_prompt}"},
                )
                if r.status_code == 200:
                    parts: list[str] = []
                    for step in r.json().get("steps", []):
                        if step.get("type") == "model_output":
                            for part in step.get("content", []):
                                if part.get("type") == "text" and part.get("text"):
                                    parts.append(part["text"])
                    raw_text = _strip_think_and_fences("\n".join(parts))
                    engine_label = f"Google Gemini · {GEMINI_MODEL_ID}"
                elif r.status_code in (401, 403):
                    err_msg = f"API Key de Gemini inválida (HTTP {r.status_code})."
        except Exception as exc:
            err_msg = str(exc)

    if not raw_text:
        return None, None, err_msg

    if not expect_json:
        # If model wrapped plain answer inside {"answer": "..."} anyway, unwrap cleanly
        if raw_text.startswith("{"):
            try:
                obj = json.loads(raw_text)
                if isinstance(obj, dict) and obj.get("answer"):
                    return str(obj["answer"]), engine_label, None
            except Exception:
                pass
        return raw_text, engine_label, None

    # Parse JSON response (tolerating leading/trailing text around {...})
    try:
        return json.loads(raw_text), engine_label, None
    except Exception:
        m = re.search(r"\{[\s\S]*\}", raw_text)
        if m:
            try:
                return json.loads(m.group(0)), engine_label, None
            except Exception:
                pass
    return None, engine_label, None


def get_grok_chat_status() -> dict[str, Any]:
    configured = bool((os.environ.get("XAI_API_KEY") or "").strip())
    return {
        "configured": configured,
        "provider": "xai" if configured else None,
        "model": XAI_MODELS[0] if configured else None,
    }


async def run_grok_chat(message: str) -> tuple[str | None, str | None, str | None]:
    """Send only an explicitly supplied message to Grok using the server-side key."""
    api_key = (os.environ.get("XAI_API_KEY") or "").strip()
    if not api_key:
        return None, None, "El servidor no tiene configurada XAI_API_KEY."
    system_prompt = (
        "Sos Grok, un asistente conversacional. Respondé en español claro y conciso. "
        "No afirmes tener acceso a cuentas, carteras, mercados en vivo ni datos que no estén en el mensaje."
    )
    answer, model, error = await _call_openai_compat(
        XAI_CHAT_URL,
        api_key,
        XAI_MODELS,
        system_prompt,
        message,
    )
    return answer, model, error


def _build_quantitative_trading_agents(
    symbol: str,
    stock_ctx: dict[str, Any],
    sec_ctx: dict[str, Any] | None = None,
) -> dict[str, Any]:
    quote = stock_ctx.get("quote") or {}
    fund = stock_ctx.get("fundamentals") or {}
    tech = stock_ctx.get("technicals") or {}
    news = stock_ctx.get("news") or []

    name = quote.get("name") or symbol
    price = _f(quote.get("price"))
    currency = quote.get("currency") or "USD"
    chg_1d = _f(quote.get("change_pct"))
    hi_52 = _f(quote.get("fifty_two_week_high") or fund.get("fifty_two_week_high"))
    lo_52 = _f(quote.get("fifty_two_week_low") or fund.get("fifty_two_week_low"))
    drawdown_52 = ((price - hi_52) / hi_52) * 100.0 if (price > 0 and hi_52 > 0) else 0.0
    upside_from_lo = ((price - lo_52) / lo_52) * 100.0 if (price > 0 and lo_52 > 0) else 0.0

    pe = fund.get("pe_ratio") or fund.get("trailing_pe")
    fpe = fund.get("forward_pe")
    pb = fund.get("price_to_book")
    roe = fund.get("roe") or fund.get("return_on_equity")
    margin = fund.get("profit_margin")
    rev_growth = fund.get("revenue_growth")
    debt_eq = fund.get("debt_to_equity")
    mcap = fund.get("market_cap") or quote.get("market_cap")
    target_mean = _f(fund.get("target_mean_price"))
    target_upside = ((target_mean - price) / price) * 100.0 if (target_mean > 0 and price > 0) else None
    rec_key = str(fund.get("recommendation_key") or "").upper()

    rsi = tech.get("rsi_14")
    macd = tech.get("macd")
    macd_sig = tech.get("macd_signal")
    sma50 = _f(tech.get("sma_50"))
    sma200 = _f(tech.get("sma_200"))
    vol_30d = tech.get("volatility_30d_pct")

    # Scores per analyst (-2..+2)
    fund_score = 0.0
    fund_points: list[str] = []
    if pe is not None and _f(pe) > 0:
        if _f(pe) < 16:
            fund_score += 1.0
            fund_points.append(f"Valuación atractiva: P/E trailing de {_fmt_num(pe, 1)}x por debajo del promedio de mercado.")
        elif _f(pe) > 38:
            fund_score -= 0.7
            fund_points.append(f"Múltiplo exigente: P/E trailing de {_fmt_num(pe, 1)}x descuenta alto crecimiento futuro.")
        else:
            fund_points.append(f"Múltiplo equilibrado: P/E trailing de {_fmt_num(pe, 1)}x (Forward P/E: {_fmt_num(fpe, 1)}x).")
    if roe is not None:
        roe_pct = _f(roe) * 100 if abs(_f(roe)) <= 2.5 else _f(roe)
        if roe_pct >= 15:
            fund_score += 0.8
            fund_points.append(f"Alta rentabilidad sobre capital (ROE {_fmt_num(roe_pct, 1)}%).")
        elif roe_pct < 5:
            fund_score -= 0.6
            fund_points.append(f"Rentabilidad de capital acotada (ROE {_fmt_num(roe_pct, 1)}%).")
    if rev_growth is not None:
        rg_pct = _f(rev_growth) * 100 if abs(_f(rev_growth)) <= 2.5 else _f(rev_growth)
        if rg_pct >= 10:
            fund_score += 0.7
            fund_points.append(f"Expansión sólida de ingresos interanuales (+{_fmt_num(rg_pct, 1)}%).")
        elif rg_pct < 0:
            fund_score -= 0.8
            fund_points.append(f"Contracción de ingresos recientes ({_fmt_num(rg_pct, 1)}%).")
    if debt_eq is not None and _f(debt_eq) > 150:
        fund_score -= 0.5
        fund_points.append(f"Apalancamiento elevado (Deuda/Patrimonio de {_fmt_num(debt_eq, 1)}%).")
    if sec_ctx and sec_ctx.get("found"):
        ins = sec_ctx.get("insider_summary") or {}
        if ins.get("buy_count", 0) > 0:
            fund_score += 0.4
            fund_points.append(
                f"SEC Form 4 registra {ins['buy_count']} compras directas de insiders por {_fmt_compact_usd(ins.get('buy_value_usd'))}."
            )
        elif ins.get("sell_count", 0) >= 3:
            fund_score -= 0.2
            fund_points.append(
                f"SEC Form 4 muestra {ins['sell_count']} ventas recientes de ejecutivos ({_fmt_compact_usd(ins.get('sell_value_usd'))})."
            )
    if not fund_points:
        fund_points.append(f"Capitalización de {_fmt_compact_usd(mcap)} · Precio actual {currency} {_fmt_num(price, 2)}.")

    # Technical analyst
    tech_score = 0.0
    tech_points: list[str] = []
    if rsi is not None:
        r_val = _f(rsi)
        if r_val <= 35:
            tech_score += 1.0
            tech_points.append(f"RSI(14) en {_fmt_num(r_val, 1)}: zona de sobreventa con potencial rebote táctico.")
        elif r_val >= 70:
            tech_score -= 0.8
            tech_points.append(f"RSI(14) en {_fmt_num(r_val, 1)}: sobrecompra de corto plazo, riesgo de toma de ganancias.")
        else:
            tech_points.append(f"RSI(14) en terreno neutral ({_fmt_num(r_val, 1)}).")
    if sma50 > 0 and sma200 > 0:
        if price > sma50 > sma200:
            tech_score += 0.9
            tech_points.append(f"Estructura alcista confirmada (Precio > SMA50 {_fmt_num(sma50, 2)} > SMA200 {_fmt_num(sma200, 2)}).")
        elif price < sma50 < sma200:
            tech_score -= 0.9
            tech_points.append(f"Tendencia bajista activa (Precio debajo de SMA50 {_fmt_num(sma50, 2)} y SMA200 {_fmt_num(sma200, 2)}).")
        else:
            tech_points.append(f"Transición lateral entre SMA50 ({_fmt_num(sma50, 2)}) y SMA200 ({_fmt_num(sma200, 2)}).")
    if macd is not None and macd_sig is not None:
        if _f(macd) > _f(macd_sig):
            tech_score += 0.4
            tech_points.append("Cruce MACD positivo sobre su línea de señal (momentum comprador).")
        else:
            tech_score -= 0.4
            tech_points.append("MACD debajo de la línea de señal (momentum vendedor vigente).")
    if drawdown_52 < -15:
        tech_points.append(f"Cotiza {_fmt_num(drawdown_52, 1)}% por debajo de su máximo de 52 semanas ({_fmt_num(hi_52, 2)}).")

    # News & Sentiment analyst
    sent_score = 0.0
    sent_points: list[str] = []
    if target_upside is not None:
        if target_upside >= 15:
            sent_score += 1.0
            sent_points.append(
                f"Consenso Wall Street ({rec_key or 'ANALISTAS'}) proyecta precio objetivo {_fmt_num(target_mean, 2)} (+{_fmt_num(target_upside, 1)}% upside)."
            )
        elif target_upside <= -5:
            sent_score -= 0.8
            sent_points.append(
                f"Precio actual supera el objetivo de consenso ({_fmt_num(target_mean, 2)}, {_fmt_num(target_upside, 1)}%)."
            )
        else:
            sent_points.append(f"Precio objetivo consenso en {_fmt_num(target_mean, 2)} ({_fmt_num(target_upside, 1)}%).")

    pos_kw = ("beat", "upgrade", "surge", "record", "growth", "profit", "buy", "sube", "record", "ganancia")
    neg_kw = ("miss", "downgrade", "drop", "lawsuit", "cut", "fall", "loss", "risk", "cae", "perdida", "deuda")
    pos_n = 0
    neg_n = 0
    for art in news[:10]:
        t_low = str(art.get("title") or "").lower()
        if any(k in t_low for k in pos_kw):
            pos_n += 1
        if any(k in t_low for k in neg_kw):
            neg_n += 1
    if news:
        if pos_n > neg_n:
            sent_score += 0.5
            sent_points.append(f"Flujo de {len(news)} titulares recientes con sesgo positivo ({pos_n} catalizadores alcistas vs {neg_n} alertas).")
        elif neg_n > pos_n:
            sent_score -= 0.5
            sent_points.append(f"Flujo de {len(news)} noticias con sesgo defensivo ({neg_n} titulares de cautela vs {pos_n} positivos).")
        else:
            sent_points.append(f"Cobertura mediática mixta ({len(news)} noticias recientes sin consenso direccional extremo).")
    else:
        sent_points.append(f"Variación diaria de {_fmt_num(chg_1d, 2)}% con flujo informativo acotado.")

    # Bull vs Bear structured debate
    bull_args: list[str] = []
    bear_args: list[str] = []

    if target_upside is not None and target_upside > 5:
        bull_args.append(f"Potencial implícito de +{_fmt_num(target_upside, 1)}% hacia el target medio de analistas ({currency} {_fmt_num(target_mean, 2)}).")
    if drawdown_52 <= -12:
        bull_args.append(f"Descuento de {_fmt_num(abs(drawdown_52), 1)}% desde el máximo de 52 semanas mejora la asimetría riesgo/retorno.")
    if roe is not None and (_f(roe) * 100 if abs(_f(roe)) <= 2.5 else _f(roe)) >= 12:
        bull_args.append("Generación de retorno sobre capital superior al costo de oportunidad respalda la tesis de calidad.")
    if rev_growth is not None and (_f(rev_growth) * 100 if abs(_f(rev_growth)) <= 2.5 else _f(rev_growth)) > 5:
        bull_args.append("Crecimiento orgánico de ingresos sostiene expansión de beneficios operativos.")
    if rsi is not None and _f(rsi) < 42:
        bull_args.append(f"Indicador RSI(14) comprimido ({_fmt_num(rsi, 1)}) sugiere agotamiento de presión vendedora.")
    if not bull_args:
        bull_args.append(f"Liquidez institucional ({_fmt_compact_usd(mcap)}) y soporte técnico sobre mínimo anual ({_fmt_num(lo_52, 2)}).")

    if pe is not None and _f(pe) > 30:
        bear_args.append(f"Valuación exigente (P/E {_fmt_num(pe, 1)}x) deja poco margen de error ante desaceleración de márgenes.")
    if sma200 > 0 and price < sma200:
        bear_args.append(f"El precio opera por debajo de la SMA200 ({_fmt_num(sma200, 2)}), confirmando presión estructural de oferta.")
    if debt_eq is not None and _f(debt_eq) > 100:
        bear_args.append(f"Nivel de endeudamiento (D/E {_fmt_num(debt_eq, 1)}%) eleva sensibilidad a tasas altas.")
    if upside_from_lo > 45:
        bear_args.append(f"Acumula +{_fmt_num(upside_from_lo, 1)}% desde el piso de 52 semanas, vulnerable a toma de ganancias.")
    if neg_n > 0:
        bear_args.append(f"Titulares recientes ({neg_n} menciones de cautela) pueden amplificar volatilidad en próximos balances.")
    if not bear_args:
        bear_args.append("Riesgo macro de tasas, compresión de múltiplos sectoriales y volatilidad de mercado.")

    # Composite conviction & Risk Manager verdict
    total_score = fund_score * 0.42 + tech_score * 0.30 + sent_score * 0.28
    conviction = int(round(max(25, min(92, 55 + total_score * 18))))
    if total_score >= 0.85:
        verdict = "COMPRA FUERTE"
        verdict_tone = "up"
        pos_size = "4% - 6% de cartera (entrada escalonada en 2 tramos)"
    elif total_score >= 0.30:
        verdict = "COMPRA"
        verdict_tone = "up"
        pos_size = "3% - 4% de cartera"
    elif total_score >= -0.30:
        verdict = "MANTENER / ESPERAR"
        verdict_tone = "neutral"
        pos_size = "2% - 3% máximo · esperar catalizador o mejor punto de entrada"
    elif total_score >= -0.85:
        verdict = "REDUCIR"
        verdict_tone = "down"
        pos_size = "Recortar exposición o cubrir con stop ajustado"
    else:
        verdict = "VENTA / EVITAR"
        verdict_tone = "down"
        pos_size = "0% nueva exposición · priorizar preservación de capital"

    stop_loss = round(price * 0.92, 2) if price > 0 else None
    take_profit = round(target_mean if target_mean > price * 1.05 else price * 1.16, 2) if price > 0 else None

    return {
        "symbol": symbol,
        "name": name,
        "engine": "TradingAgents Quant Multi-Agent (Datos en Vivo + SEC EDGAR)",
        "model": GEMINI_MODEL_ID,
        "generated_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "verdict": verdict,
        "verdict_tone": verdict_tone,
        "conviction_pct": conviction,
        "risk_plan": {
            "position_size": pos_size,
            "stop_loss_ref": f"{currency} {_fmt_num(stop_loss, 2)} (-8%)" if stop_loss else "N/D",
            "target_ref": f"{currency} {_fmt_num(take_profit, 2)}" if take_profit else "N/D",
            "volatility_note": f"Volatilidad 30D: {_fmt_num(vol_30d, 1)}%" if vol_30d is not None else "Monitorear volatilidad implícita y calendario de balances.",
        },
        "analysts": [
            {
                "role": "Analista Fundamental",
                "bias": "ALCISTA" if fund_score > 0.25 else ("BAJISTA" if fund_score < -0.25 else "NEUTRAL"),
                "points": fund_points,
            },
            {
                "role": "Analista Técnico",
                "bias": "ALCISTA" if tech_score > 0.25 else ("BAJISTA" if tech_score < -0.25 else "NEUTRAL"),
                "points": tech_points,
            },
            {
                "role": "Analista de Noticias y Consenso",
                "bias": "ALCISTA" if sent_score > 0.25 else ("BAJISTA" if sent_score < -0.25 else "NEUTRAL"),
                "points": sent_points,
            },
        ],
        "debate": {
            "bull_thesis": bull_args[:4],
            "bear_thesis": bear_args[:4],
            "synthesis": (
                f"El comité pondera valuación ({_fmt_num(pe, 1)}x P/E), tendencia técnica (RSI {_fmt_num(rsi, 1)}) "
                f"y consenso de mercado para emitir veredicto **{verdict}** con convicción del {conviction}%."
            ),
        },
    }


async def run_trading_agents(
    symbol: str,
    stock_ctx: dict[str, Any],
    sec_ctx: dict[str, Any] | None = None,
    api_key: str | None = None,
    provider: str | None = None,
) -> dict[str, Any]:
    base = _build_quantitative_trading_agents(symbol, stock_ctx, sec_ctx)
    sys_prompt = (
        "Sos un comité institucional de inversión estilo TradingAgents. "
        "Analizá exclusivamente los datos reales provistos y respondé ÚNICAMENTE con un objeto JSON válido."
    )
    user_prompt = (
        f"Activo: {symbol} ({base['name']}). "
        f"Devolvé JSON estricto con claves: "
        f"verdict (COMPRA FUERTE|COMPRA|MANTENER|REDUCIR|VENTA), conviction_pct (int 0-100), "
        f"bull_thesis (array de 3 strings concisos en español con cifras), "
        f"bear_thesis (array de 3 strings concisos en español con cifras), "
        f"synthesis (string de 2 oraciones en español).\n"
        f"DATOS EN VIVO: {json.dumps({'quote': stock_ctx.get('quote'), 'fundamentals': stock_ctx.get('fundamentals'), 'technicals': stock_ctx.get('technicals'), 'sec_insiders': (sec_ctx or {}).get('insider_summary')}, default=str)[:4500]}"
    )
    ai, engine_label, err_msg = await _call_llm(sys_prompt, user_prompt, api_key=api_key, provider=provider, expect_json=True)
    if err_msg:
        base["ai_error"] = err_msg
    if isinstance(ai, dict) and ai.get("bull_thesis") and ai.get("bear_thesis"):
        base["engine"] = f"TradingAgents · {engine_label}"
        if ai.get("verdict"):
            v = str(ai["verdict"]).upper()
            base["verdict"] = v
            base["verdict_tone"] = "up" if "COMPRA" in v else ("down" if ("VENTA" in v or "REDUCIR" in v) else "neutral")
        if isinstance(ai.get("conviction_pct"), (int, float)):
            base["conviction_pct"] = max(10, min(98, int(ai["conviction_pct"])))
        base["debate"]["bull_thesis"] = [str(x) for x in ai["bull_thesis"][:4]]
        base["debate"]["bear_thesis"] = [str(x) for x in ai["bear_thesis"][:4]]
        if ai.get("synthesis"):
            base["debate"]["synthesis"] = str(ai["synthesis"])
    return base


_FINANCE_KEYWORDS = (
    "precio", "valua", "barat", "car", "comprar", "vender", "riesgo", "deuda", "balance", "10-k", "sec",
    "ceo", "insider", "dividendo", "rsi", "macd", "tecnic", "técnic", "fundamental", "target", "objetivo",
    "dolar", "dólar", "mep", "ccl", "cedear", "merval", "ingreso", "revenue", "margen", "roe", "pe ", "p/e",
    "ebitda", "accion", "acción", "subir", "bajar", "invertir", "cartera", "mercado", "competencia", "crecimiento",
    "flujo", "caja", "cash", "eps", "ganancia", "perdida", "pérdida", "noticia", "catalizador", "corto", "largo",
)

_OFFTOPIC_KEYWORDS = (
    "aborto", "religion", "religión", "dios", "futbol", "fútbol", "messi", "mundial", "receta", "cocina",
    "chiste", "poema", "novia", "pareja", "horoscopo", "horóscopo", "astrolog", "sexo", "crimen",
)


def _is_offtopic_non_financial(q_text: str, symbol: str) -> bool:
    low = q_text.lower().strip()
    if any(k in low for k in _OFFTOPIC_KEYWORDS):
        return True
    if symbol.lower() in low:
        return False
    if any(k in low for k in _FINANCE_KEYWORDS):
        return False
    # Short unrelated conversational questions without any finance word
    if len(low.split()) >= 2 and not any(ch.isdigit() for ch in low):
        return True
    return False


async def run_dexter_research(
    symbol: str,
    question: str,
    stock_ctx: dict[str, Any],
    sec_ctx: dict[str, Any] | None = None,
    arg_ctx: dict[str, Any] | None = None,
    api_key: str | None = None,
    provider: str | None = None,
) -> dict[str, Any]:
    q_clean = (question or "").strip() or f"¿Está barata o cara {symbol} y cuáles son los principales riesgos y catalizadores?"
    quote = stock_ctx.get("quote") or {}
    fund = stock_ctx.get("fundamentals") or {}
    tech = stock_ctx.get("technicals") or {}
    news = stock_ctx.get("news") or []

    name = quote.get("name") or symbol
    price = _f(quote.get("price"))
    currency = quote.get("currency") or "USD"
    pe = fund.get("pe_ratio") or fund.get("trailing_pe")
    fpe = fund.get("forward_pe")
    mcap = fund.get("market_cap") or quote.get("market_cap")
    target = _f(fund.get("target_mean_price"))
    upside = ((target - price) / price) * 100.0 if (target > 0 and price > 0) else None
    hi52 = _f(quote.get("fifty_two_week_high") or fund.get("fifty_two_week_high"))
    dd52 = ((price - hi52) / hi52) * 100.0 if (price > 0 and hi52 > 0) else None
    rsi = tech.get("rsi_14")

    steps: list[dict[str, Any]] = [
        {
            "step": 1,
            "phase": "PLAN",
            "tool": "dexter.task_planner",
            "status": "OK",
            "finding": f"Analizar consulta del usuario frente a datos verificados en tiempo real de {symbol} ({name}).",
        },
        {
            "step": 2,
            "phase": "GATHER",
            "tool": "market.quote_and_technicals",
            "status": "OK",
            "finding": f"{symbol} opera en {currency} {_fmt_num(price, 2)} (Cap: {_fmt_compact_usd(mcap)}, RSI14: {_fmt_num(rsi, 1)}, dist. máx 52s: {_fmt_num(dd52, 1, '%')}).",
        },
        {
            "step": 3,
            "phase": "GATHER",
            "tool": "fundamentals.valuation_check",
            "status": "OK",
            "finding": f"P/E trailing {_fmt_num(pe, 1)}x · Forward P/E {_fmt_num(fpe, 1)}x · Target consenso {currency} {_fmt_num(target, 2)} ({_fmt_num(upside, 1, '%')}).",
        },
    ]

    xbrl_note = "Sin emisor directo en SEC EDGAR (activo local/no-US)."
    if sec_ctx and sec_ctx.get("found"):
        revs = (sec_ctx.get("xbrl_financials") or {}).get("revenue") or []
        nis = (sec_ctx.get("xbrl_financials") or {}).get("net_income") or []
        ins = sec_ctx.get("insider_summary") or {}
        if revs:
            last_rev = revs[-1]
            prev_rev = revs[-2] if len(revs) >= 2 else None
            yoy = ((last_rev["val"] - prev_rev["val"]) / prev_rev["val"]) * 100.0 if (prev_rev and prev_rev["val"] > 0) else None
            xbrl_note = (
                f"SEC 10-K FY{last_rev['fy']}: Ingresos auditados {_fmt_compact_usd(last_rev['val'])}"
                + (f" ({yoy:+.1f}% YoY)" if yoy is not None else "")
                + (f", Resultado Neto {_fmt_compact_usd(nis[-1]['val'])}" if nis else "")
                + f". Form 4 insiders: {ins.get('buy_count', 0)} compras / {ins.get('sell_count', 0)} ventas."
            )
        else:
            xbrl_note = f"CIK {sec_ctx.get('cik')} verificado en SEC EDGAR con {len(sec_ctx.get('filings') or [])} presentaciones recientes."

    steps.append(
        {
            "step": 4,
            "phase": "VERIFY",
            "tool": "sec_edgar.xbrl_and_form4",
            "status": "OK" if (sec_ctx and sec_ctx.get("found")) else "INFO",
            "finding": xbrl_note,
        }
    )

    macro_summary = ""
    if arg_ctx and arg_ctx.get("summary"):
        s = arg_ctx["summary"]
        mep = s.get("mep_venta")
        ccl = s.get("ccl_venta")
        rp = (s.get("riesgo_pais") or {}).get("valor")
        macro_summary = f"Contexto ARG: Dólar MEP ARS {_fmt_num(mep, 0)} · CCL ARS {_fmt_num(ccl, 0)} · Riesgo País {_fmt_num(rp, 0)} bps."
        steps.append(
            {
                "step": 5,
                "phase": "VERIFY",
                "tool": "argentina_macro.dolar_and_riesgo",
                "status": "OK",
                "finding": macro_summary,
            }
        )

    verified_metrics = [
        {"metric": "Precio Actual", "value": f"{currency} {_fmt_num(price, 2)}", "source": "Market Live"},
        {"metric": "Capitalización", "value": _fmt_compact_usd(mcap), "source": "Market Live"},
        {"metric": "P/E Trailing / Forward", "value": f"{_fmt_num(pe, 1)}x / {_fmt_num(fpe, 1)}x", "source": "Fundamentals"},
        {"metric": "Target Consenso (12M)", "value": f"{currency} {_fmt_num(target, 2)} ({_fmt_num(upside, 1, '%')})" if target > 0 else "N/D", "source": "Wall Street"},
        {"metric": "RSI(14) / Dist. Máx 52s", "value": f"{_fmt_num(rsi, 1)} / {_fmt_num(dd52, 1, '%')}", "source": "Technicals"},
        {"metric": "Filings SEC EDGAR", "value": f"CIK {sec_ctx['cik']}" if (sec_ctx and sec_ctx.get("found")) else "No aplica (No-US)", "source": "SEC EDGAR"},
    ]

    # 1. Try real LLM via NVIDIA NIM / xAI Grok first!
    sys_prompt = (
        "Sos Dexter, un agente autónomo de investigación financiera institucional. "
        "Respondé en español rioplatense claro, riguroso y directo (2 a 4 párrafos concisos). "
        "Si el usuario hace una pregunta completamente ajena a finanzas, economía, empresas o mercados (por ejemplo temas políticos/sociales personales, deportes, etc.), "
        "aclará con cortesía en 2 líneas que sos un agente dedicado exclusivamente a investigación financiera y ofrecé analizar la valuación, balances SEC o riesgos del activo abierto. "
        "Si la pregunta es financiera o sobre la empresa, respondé exactamente lo preguntado citando las cifras verificadas provistas."
    )
    user_prompt = (
        f"PREGUNTA DEL USUARIO: {q_clean}\n"
        f"ACTIVO ABIERTO: {symbol} ({name})\n"
        f"MÉTRICAS VERIFICADAS: {json.dumps(verified_metrics, ensure_ascii=False)}\n"
        f"FUNDAMENTALES EXTRA: ROE={fund.get('roe')}, Margen={fund.get('profit_margin')}, CrecIngresos={fund.get('revenue_growth')}, DeudaEq={fund.get('debt_to_equity')}\n"
        f"AUDITORÍA SEC: {xbrl_note}\n"
        f"MACRO ARGENTINA: {macro_summary}\n"
        f"ÚLTIMOS TITULARES: {json.dumps([n.get('title') for n in news[:4]], ensure_ascii=False)}"
    )

    ai_text, engine_label, err_msg = await _call_llm(
        sys_prompt, user_prompt, api_key=api_key, provider=provider, expect_json=False
    )

    if isinstance(ai_text, str) and ai_text.strip():
        steps.append(
            {
                "step": len(steps) + 1,
                "phase": "SYNTHESIZE",
                "tool": engine_label or "llm.reasoning",
                "status": "OK",
                "finding": "Síntesis generativa completada sobre métricas verificadas.",
            }
        )
        return {
            "symbol": symbol,
            "name": name,
            "question": q_clean,
            "engine": f"Dexter · {engine_label}",
            "generated_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
            "steps": steps,
            "verified_metrics": verified_metrics,
            "answer": ai_text.strip(),
            "ai_error": err_msg,
        }

    # 2. Smart Fallback when no API key is configured yet
    if _is_offtopic_non_financial(q_clean, symbol):
        offtopic_msg = (
            f"Soy **Dexter**, un agente diseñado exclusivamente para investigación financiera, valuación de activos y auditoría de balances.\n\n"
            f"Tu consulta (*\"{q_clean}\"*) está fuera del ámbito financiero y bursátil, por lo que no emito opiniones al respecto. "
            f"Preguntame sobre múltiplos, riesgos, señales técnicas, dividendos o filings SEC de **{symbol} ({name})** — "
            f"o hacé clic en **⚡ Configurar IA (NVIDIA NIM / Grok)** arriba a la derecha para conectar tu API Key gratuita."
        )
        return {
            "symbol": symbol,
            "name": name,
            "question": q_clean,
            "engine": "Dexter Guardrail (Sin API Key LLM configurada · Modo Cuantitativo)",
            "generated_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
            "steps": [steps[0]],
            "verified_metrics": verified_metrics,
            "answer": offtopic_msg,
            "ai_error": err_msg,
        }

    valuation_view = (
        "valuación comprimida frente a su historial" if (pe is not None and _f(pe) < 16)
        else ("valuación exigente que requiere sostener crecimiento" if (pe is not None and _f(pe) > 32) else "valuación en línea con múltiplos de mercado")
    )
    answer_paragraphs = [
        f"Análisis cuantitativo de **{symbol} ({name})**: cotiza en **{currency} {_fmt_num(price, 2)}** ({_fmt_compact_usd(mcap)}) con {valuation_view} (P/E trailing **{_fmt_num(pe, 1)}x**, Forward P/E **{_fmt_num(fpe, 1)}x**).",
        (
            f"El consenso de Wall Street proyecta un objetivo a 12 meses de **{currency} {_fmt_num(target, 2)}** ({_fmt_num(upside, 1, '%')} frente al precio actual), con RSI(14) en **{_fmt_num(rsi, 1)}** y distancia de **{_fmt_num(dd52, 1, '%')}** respecto al máximo de 52 semanas."
            if target > 0
            else f"Técnicamente, el RSI(14) marca **{_fmt_num(rsi, 1)}** y opera **{_fmt_num(dd52, 1, '%')}** respecto de su máximo de 52 semanas."
        ),
        f"**Auditoría SEC & Macro:** {xbrl_note}" + (f" {macro_summary}" if macro_summary else ""),
    ]
    if news:
        answer_paragraphs.append(f"**Catalizador reciente:** \"{news[0].get('title', '')}\" ({news[0].get('publisher', 'Mercado')}).")

    return {
        "symbol": symbol,
        "name": name,
        "question": q_clean,
        "engine": "Dexter Motor Cuantitativo (Conectá tu API Key NVIDIA NIM o Grok para IA generativa libre)",
        "generated_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "steps": steps,
        "verified_metrics": verified_metrics,
        "answer": "\n\n".join(answer_paragraphs),
        "ai_error": err_msg,
    }


async def run_portfolio_assistant(
    question: str,
    holdings: list[dict[str, Any]],
    balances: dict[str, Any] | None = None,
    quantstats_ctx: dict[str, Any] | None = None,
    arg_macro: dict[str, Any] | None = None,
    is_live_iol: bool = False,
    api_key: str | None = None,
    provider: str | None = None,
) -> dict[str, Any]:
    """
    Live AI Portfolio Advisor for Vista Clara (/clara).
    Prioritizes NVIDIA NIM and xAI Grok APIs, with live-data-grounded fallback.
    """
    q_text = (question or "").strip() or "Resumime el estado de mi cartera, riesgos y cobertura."
    q_low = q_text.lower()

    total_val = sum(max(0.0, _f(h.get("value"))) for h in holdings)
    sorted_h = sorted(holdings, key=lambda x: _f(x.get("value")), reverse=True)
    top1 = sorted_h[0] if sorted_h else None
    top1_pct = (_f(top1.get("value")) / total_val * 100.0) if (top1 and total_val > 0) else 0.0

    # Currency & asset class exposure
    usd_val = 0.0
    ars_val = 0.0
    by_class: dict[str, float] = {}
    for h in holdings:
        v = max(0.0, _f(h.get("value")))
        cls = str(h.get("asset_class") or "Acciones")
        by_class[cls] = by_class.get(cls, 0.0) + v
        cur = str(h.get("currency") or "").upper()
        if cur in ("USD", "USDT", "USDC") or any(k in cls.lower() for k in ("cedear", "cripto", "crypto", "etf")):
            usd_val += v
        else:
            ars_val += v

    usd_pct = (usd_val / total_val * 100.0) if total_val > 0 else 0.0
    ars_pct = (ars_val / total_val * 100.0) if total_val > 0 else 0.0

    macro_sum = (arg_macro or {}).get("summary") or {}
    mep = _f(macro_sum.get("mep_venta"))
    ccl = _f(macro_sum.get("ccl_venta"))
    riesgo_val = _f((macro_sum.get("riesgo_pais") or {}).get("valor"))
    ipc_12m = _f(macro_sum.get("ipc_12m_acum_pct"))

    qs_m = (quantstats_ctx or {}).get("metrics") or {}
    qs_h = (quantstats_ctx or {}).get("ghostfolio_health") or {}
    sharpe = qs_m.get("sharpe")
    max_dd = qs_m.get("max_drawdown_pct")
    port_ret = qs_m.get("total_return_pct")
    bench_ret = qs_m.get("benchmark_return_pct")
    health_score = qs_h.get("score")

    mode_label = "tu cuenta real de IOL" if is_live_iol else "tu cartera actual en Vista Clara"

    # Build tailored data-grounded response in Argentine Spanish
    parts: list[str] = []
    if any(k in q_low for k in ("dolar", "dólar", "mep", "ccl", "cambio", "peso", "ars", "usd", "cobertura")):
        parts.append(
            f"En {mode_label} tenés **{_fmt_num(usd_pct, 1)}% en cobertura moneda dura (USD/CEDEARs/Cripto)** frente a **{_fmt_num(ars_pct, 1)}% en pesos (ARS)**."
        )
        if mep > 0 or ccl > 0:
            parts.append(
                f"Hoy el **Dólar MEP** opera cerca de **ARS {_fmt_num(mep, 0)}** y el **CCL en ARS {_fmt_num(ccl, 0)}** (Riesgo País: **{_fmt_num(riesgo_val, 0)} bps**)."
            )
        if usd_pct < 35:
            parts.append("Tu exposición a pesos es alta: ante un salto cambiario podrías sumar CEDEARs de ETFs (`SPY`/`QQQ`) o bonos soberanos en dólares (`GD30`/`AL30`) para equilibrar.")
        elif usd_pct > 80:
            parts.append("Tu cartera está fuertemente dolarizada: tenés excelente resguardo ante devaluación, aunque en períodos de *carry trade* en pesos puede rendir menos en moneda local.")
        else:
            parts.append("Tu balance cambiario es saludable y te permite capturar upside local sin quedar desprotegido ante volatilidad del tipo de cambio.")
    elif any(k in q_low for k in ("riesgo", "volatil", "drawdown", "concentr", "recort", "sharpe", "peligro")):
        parts.append(
            f"Diagnóstico de riesgo de {mode_label} (Salud Ghostfolio: **{health_score or 'N/D'}/100**): "
            f"tu mayor posición es **{top1['symbol'] if top1 else 'N/D'}** con **{_fmt_num(top1_pct, 1)}%** del total."
        )
        if sharpe is not None:
            parts.append(
                f"Según **QuantStats (1A)**, tu cartera registra **Sharpe {_fmt_num(sharpe, 2)}**, caída máxima (**Max Drawdown**) de **{_fmt_num(max_dd, 1)}%** y retorno acumulado de **{_fmt_num(port_ret, 1)}%** (vs S&P 500 **{_fmt_num(bench_ret, 1)}%**)."
            )
        if top1_pct > 30 and top1:
            parts.append(f"Punto clave: **{top1['symbol']}** supera el 30% de concentración. Recortar gradualmente hacia un tope de 20%–25% y distribuir en renta fija o ETFs diversificados reduciría el drawdown.")
        else:
            parts.append("La concentración por activo está controlada. Para seguir bajando volatilidad podés monitorear correlaciones en la Terminal.")
    elif any(k in q_low for k in ("inflacion", "inflación", "benchmark", "sp500", "s&p", "merval", "rendimiento", "gano", "pierdo")):
        parts.append(
            f"Comparativa de rendimiento de {mode_label}: **{_fmt_num(port_ret, 1)}%** en el último año (calculado por QuantStats sobre tus tenencias) frente a **{_fmt_num(bench_ret, 1)}%** del S&P 500."
        )
        if ipc_12m > 0:
            parts.append(f"Como referencia local, la inflación acumulada de 12 meses en Argentina ronda **{_fmt_num(ipc_12m, 1)}%** y el Riesgo País marca **{_fmt_num(riesgo_val, 0)} bps**.")
        parts.append(f"Tu cobertura USD/CCL actual es de **{_fmt_num(usd_pct, 1)}%**, con {len(sorted_h)} posiciones activas.")
    else:
        top3 = ", ".join(f"{h['symbol']} ({_f(h['value']) / total_val * 100:.0f}%)" for h in sorted_h[:3]) if total_val > 0 else "sin posiciones"
        parts.append(
            f"Resumen en vivo de {mode_label}: **{len(sorted_h)} activos** con principales posiciones en **{top3}**."
        )
        parts.append(
            f"**Cobertura y Salud:** {_fmt_num(usd_pct, 1)}% USD/CEDEARs/Cripto · {_fmt_num(ars_pct, 1)}% ARS · Puntaje Ghostfolio **{health_score or 'N/D'}/100**."
        )
        if sharpe is not None:
            parts.append(
                f"**Métricas QuantStats:** Retorno 1A {_fmt_num(port_ret, 1)}% (S&P 500: {_fmt_num(bench_ret, 1)}%) · Sharpe {_fmt_num(sharpe, 2)} · Max Drawdown {_fmt_num(max_dd, 1)}%."
            )
        if mep > 0:
            parts.append(f"**Macro ARG hoy:** MEP ARS {_fmt_num(mep, 0)} · CCL ARS {_fmt_num(ccl, 0)} · Riesgo País {_fmt_num(riesgo_val, 0)} bps.")

    answer = "\n\n".join(parts)
    engine = "Consultor Cuantitativo (NVIDIA NIM o motor local)"

    if _is_offtopic_non_financial(q_text, "cartera"):
        answer = (
            "Soy tu **Asistente de Cartera**, enfocado exclusivamente en finanzas, gestión de riesgo, inversiones y macroeconomía. "
            "No respondo consultas ajenas al ámbito financiero; preguntame por tu cobertura en dólares, concentración de activos, Sharpe/Drawdown o rendimiento frente a inflación."
        )

    sys_prompt = (
        "Sos el Asistente Financiero IA de Estación de Cartera para un inversor argentino. "
        "Respondé en español rioplatense claro, conciso (máximo 3 párrafos cortos, citando cifras exactas de su cartera, sin asesoramiento financiero regulado). "
        "Si la pregunta no tiene relación con finanzas, inversiones o economía, decliná amablemente en 2 líneas e invitá a consultar sobre la cartera."
    )
    user_prompt = (
        f"PREGUNTA: {q_text}\n"
        f"CARTERA ({mode_label}): top_holdings={sorted_h[:8]}, usd_pct={round(usd_pct,1)}, ars_pct={round(ars_pct,1)}, balances={balances}\n"
        f"QUANTSTATS: {qs_m}\nHEALTH: {qs_h.get('score')}/100 ({qs_h.get('grade')})\n"
        f"MACRO ARG: MEP={mep}, CCL={ccl}, RiesgoPais={riesgo_val}, IPC12M={ipc_12m}"
    )
    ai_text, engine_label, err_msg = await _call_llm(
        sys_prompt,
        user_prompt,
        api_key=api_key,
        provider=provider,
        expect_json=False,
        allow_grok=False,
    )
    if isinstance(ai_text, str) and ai_text.strip():
        answer = ai_text.strip()
        engine = f"Asistente IA · {engine_label}"

    return {
        "answer": answer,
        "engine": engine,
        "ai_error": err_msg,
        "is_live_iol": is_live_iol,
        "context_used": {
            "positions": len(sorted_h),
            "usd_pct": round(usd_pct, 1),
            "health_score": health_score,
            "mep": mep,
            "riesgo_pais": riesgo_val,
        },
    }

