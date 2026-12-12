"""Portfolio-weighted historical bootstrap for the live IOL Monte Carlo mode."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

import numpy as np

MIN_RETURN_OBSERVATIONS = 30
TRADING_DAYS_PER_MONTH = 21


class PortfolioSimulationError(ValueError):
    """Raised when a current portfolio cannot be simulated from available history."""


def _day(value: Any) -> str | None:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value or "")[:10]
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return None


def _normalized_prices(points: Any) -> dict[str, float]:
    if not isinstance(points, list):
        return {}
    prices: dict[str, float] = {}
    for point in points:
        if not isinstance(point, dict):
            continue
        day = _day(point.get("date"))
        try:
            close = float(point.get("close"))
        except (TypeError, ValueError):
            continue
        if day and np.isfinite(close) and close > 0:
            prices[day] = close
    return prices


def simulate_portfolio(
    holdings: list[dict[str, Any]],
    histories: dict[str, list[dict[str, Any]]],
    *,
    horizon_months: int,
    scenarios: int,
    snapshot_at: str | None = None,
    method: str = "joint_prices",
    rng: np.random.Generator | None = None,
) -> dict[str, Any]:
    """Simulate fixed current weights by resampling aligned daily portfolio returns."""
    if not 1 <= horizon_months <= 60:
        raise PortfolioSimulationError("El horizonte debe estar entre 1 y 60 meses.")
    if not 100 <= scenarios <= 1500:
        raise PortfolioSimulationError("La cantidad de escenarios debe estar entre 100 y 1.500.")

    totals: dict[str, float] = {}
    for holding in holdings:
        symbol = str(holding.get("symbol") or "").strip().upper()
        try:
            value = float(holding.get("value"))
        except (TypeError, ValueError):
            continue
        if symbol and np.isfinite(value) and value > 0:
            totals[symbol] = totals.get(symbol, 0.0) + value
    if not totals:
        raise PortfolioSimulationError("La cuenta IOL no tiene posiciones con valor positivo.")

    missing = [symbol for symbol in totals if not histories.get(symbol)]
    if missing:
        raise PortfolioSimulationError(
            "No hay historial de precios disponible para: " + ", ".join(missing[:8]) + "."
        )

    prices_by_symbol = {symbol: _normalized_prices(histories[symbol]) for symbol in totals}
    empty = [symbol for symbol, prices in prices_by_symbol.items() if not prices]
    if empty:
        raise PortfolioSimulationError(
            "El historial no contiene precios utilizables para: " + ", ".join(empty[:8]) + "."
        )

    common_dates = set.intersection(*(set(prices) for prices in prices_by_symbol.values()))
    dates = sorted(common_dates)
    if len(dates) < MIN_RETURN_OBSERVATIONS + 1:
        raise PortfolioSimulationError(
            f"Se necesitan al menos {MIN_RETURN_OBSERVATIONS} retornos diarios conjuntos; "
            f"solo hay {max(0, len(dates) - 1)}."
        )

    symbols = list(totals)
    price_matrix = np.array(
        [[prices_by_symbol[symbol][day] for symbol in symbols] for day in dates],
        dtype=float,
    )
    returns = price_matrix[1:] / price_matrix[:-1] - 1.0
    weights = np.array([totals[symbol] for symbol in symbols], dtype=float)
    starting_value = float(weights.sum())
    weights /= starting_value
    portfolio_returns = returns @ weights
    if not np.all(np.isfinite(portfolio_returns)) or np.any(portfolio_returns <= -1):
        raise PortfolioSimulationError("Los retornos históricos contienen valores inválidos.")

    generator = rng or np.random.default_rng()
    total_days = horizon_months * TRADING_DAYS_PER_MONTH
    sampled_indices = generator.integers(
        0,
        len(portfolio_returns),
        size=(scenarios, total_days),
    )
    sampled_returns = portfolio_returns[sampled_indices]
    paths = starting_value * np.cumprod(1.0 + sampled_returns, axis=1)
    month_indices = np.arange(1, horizon_months + 1) * TRADING_DAYS_PER_MONTH - 1
    percentiles = np.percentile(paths[:, month_indices], [10, 50, 90], axis=0)

    series = [
        {
            "month": 0,
            "p10": starting_value,
            "p50": starting_value,
            "p90": starting_value,
        }
    ]
    for index, month in enumerate(range(1, horizon_months + 1)):
        series.append(
            {
                "month": month,
                "p10": float(percentiles[0, index]),
                "p50": float(percentiles[1, index]),
                "p90": float(percentiles[2, index]),
            }
        )

    assumptions = [
        "Se remuestrean retornos diarios de fechas compartidas; esto conserva la relación histórica entre los activos.",
        "Las ponderaciones actuales se mantienen fijas durante la simulación; se asumen 21 ruedas por mes.",
        "Se excluyen comisiones, impuestos, dividendos, aportes/retiros y variaciones cambiarias entre monedas.",
    ]
    if method == "aum_history":
        assumptions = [
            "Se remuestrea el retorno diario de la valuación agregada IOL en ARS; la sesión no expone historia por activo.",
            "Los movimientos de dinero de la cuenta dentro del período pueden distorsionar los retornos históricos.",
            "Se asumen 21 ruedas por mes; se excluyen comisiones, impuestos y dividendos.",
        ]

    return {
        "snapshot_at": snapshot_at or datetime.now(timezone.utc).isoformat(),
        "data_from": dates[0],
        "data_to": dates[-1],
        "observations": len(returns),
        "scenarios": scenarios,
        "horizon_months": horizon_months,
        "starting_value": starting_value,
        "currency": "ARS",
        "method": method,
        "symbols": symbols,
        "weights": [
            {"symbol": symbol, "weight_pct": round(float(weight * 100), 2)}
            for symbol, weight in zip(symbols, weights)
        ],
        "series": series,
        "assumptions": assumptions,
    }
