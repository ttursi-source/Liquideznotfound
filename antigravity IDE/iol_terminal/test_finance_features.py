from __future__ import annotations

import asyncio
from datetime import date, timedelta
from unittest.mock import AsyncMock

import httpx
import numpy as np
import pytest

import ai_agents
import iol_client
import terminal_server
from portfolio_monte_carlo import PortfolioSimulationError, simulate_portfolio


def _price_history(symbol: str, daily_returns: list[float]) -> list[dict[str, object]]:
    price = 100.0
    points = []
    for index, daily_return in enumerate([0.0, *daily_returns]):
        price *= 1 + daily_return
        points.append(
            {
                "date": (date(2025, 1, 1) + timedelta(days=index)).isoformat(),
                "close": price,
            }
        )
    return points


def test_portfolio_simulation_uses_current_weights_and_joint_history() -> None:
    shared = [((index % 7) - 3) / 1000 for index in range(40)]
    histories = {
        "AAA": _price_history("AAA", shared),
        "BBB": _price_history("BBB", [value * 1.5 for value in shared]),
    }

    result = simulate_portfolio(
        [{"symbol": "AAA", "value": 750}, {"symbol": "BBB", "value": 250}],
        histories,
        horizon_months=3,
        scenarios=100,
        snapshot_at="2026-04-20T12:00:00+00:00",
        rng=np.random.default_rng(11),
    )

    assert result["starting_value"] == 1000
    assert result["observations"] == 40
    assert result["data_from"] == "2025-01-01"
    assert result["data_to"] == "2025-02-10"
    assert result["weights"] == [
        {"symbol": "AAA", "weight_pct": 75.0},
        {"symbol": "BBB", "weight_pct": 25.0},
    ]
    assert len(result["series"]) == 4
    assert all(point["p10"] <= point["p50"] <= point["p90"] for point in result["series"])


def test_portfolio_simulation_fails_for_missing_asset_history() -> None:
    with pytest.raises(PortfolioSimulationError, match="BBB"):
        simulate_portfolio(
            [{"symbol": "AAA", "value": 100}, {"symbol": "BBB", "value": 50}],
            {"AAA": _price_history("AAA", [0.01] * 40)},
            horizon_months=12,
            scenarios=500,
        )


def test_portfolio_simulation_requires_thirty_joint_returns() -> None:
    with pytest.raises(PortfolioSimulationError, match="30 retornos"):
        simulate_portfolio(
            [{"symbol": "AAA", "value": 100}],
            {"AAA": _price_history("AAA", [0.01] * 12)},
            horizon_months=12,
            scenarios=500,
        )


def _api_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=terminal_server.app),
        base_url="http://test",
    )


def test_grok_without_server_key_does_not_send_message(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    mocked = AsyncMock()
    monkeypatch.setattr(terminal_server.ai_agents, "run_grok_chat", mocked)

    async def scenario() -> tuple[httpx.Response, httpx.Response]:
        async with _api_client() as client:
            status = await client.get("/api/grok/status")
            response = await client.post(
                "/api/grok/chat",
                json={"message": "Pregunta de prueba", "consent": True},
            )
            return status, response

    status, response = asyncio.run(scenario())

    assert status.json()["configured"] is False
    assert response.status_code == 503
    assert "no se envió" in response.json()["error"]
    mocked.assert_not_awaited()


def test_grok_endpoint_rejects_portfolio_context_and_sends_only_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("XAI_API_KEY", "server-only-test-key")
    sent_messages: list[str] = []

    async def fake_grok(message: str) -> tuple[str, str, None]:
        sent_messages.append(message)
        return "Respuesta de prueba", "grok-test", None

    monkeypatch.setattr(terminal_server.ai_agents, "run_grok_chat", fake_grok)

    async def scenario() -> tuple[httpx.Response, httpx.Response]:
        async with _api_client() as client:
            rejected = await client.post(
                "/api/grok/chat",
                json={
                    "message": "Pregunta de prueba",
                    "consent": True,
                    "holdings": [{"symbol": "AAA", "value": 100}],
                },
            )
            response = await client.post(
                "/api/grok/chat",
                json={"message": "¿Qué es la diversificación?", "consent": True},
            )
            return rejected, response

    rejected, response = asyncio.run(scenario())

    assert rejected.status_code == 422
    assert response.status_code == 200
    assert sent_messages == ["¿Qué es la diversificación?"]


def test_grok_requires_explicit_consent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XAI_API_KEY", "server-only-test-key")
    mocked = AsyncMock()
    monkeypatch.setattr(terminal_server.ai_agents, "run_grok_chat", mocked)

    async def scenario() -> httpx.Response:
        async with _api_client() as client:
            return await client.post(
                "/api/grok/chat",
                json={"message": "Pregunta de prueba", "consent": False},
            )

    response = asyncio.run(scenario())

    assert response.status_code == 403
    mocked.assert_not_awaited()


def test_portfolio_assistant_does_not_use_grok_for_account_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("XAI_API_KEY", "server-only-test-key")
    for name in ("NVIDIA_API_KEY", "NGC_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    llm_call = AsyncMock()
    monkeypatch.setattr(ai_agents, "_call_openai_compat", llm_call)

    asyncio.run(
        ai_agents.run_portfolio_assistant(
            question="Resumí mi cartera",
            holdings=[{"symbol": "AAA", "value": 1000, "currency": "ARS"}],
        )
    )

    llm_call.assert_not_awaited()


def test_live_portfolio_simulation_requires_iol_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    class Disconnected:
        is_connected = False

    monkeypatch.setattr(terminal_server, "_get_request_iol_clients", lambda _request: (Disconnected(), Disconnected()))

    async def scenario() -> httpx.Response:
        async with _api_client() as client:
            return await client.post(
                "/api/portfolio/monte-carlo/current",
                json={"horizon_months": 12, "scenarios": 500},
            )

    response = asyncio.run(scenario())

    assert response.status_code == 401
    assert "Conectá tu cuenta IOL" in response.json()["error"]


def test_live_portfolio_simulation_reports_missing_mcp_history_without_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class ConnectedMcp:
        is_connected = True

        async def get_portfolio_and_balances(self, _ccl: float) -> dict[str, object]:
            return {
                "assets": [{"symbol": "AAA", "value": 1000}],
                "balances": {"total_cash_ars": 0, "total_cash_usd": 0},
                "ccl": 0,
                "aum_history": [],
            }

    class DisconnectedRest:
        is_connected = False

    async def fake_dolar() -> dict[str, float]:
        return {"ccl": 0}

    monkeypatch.setattr(terminal_server, "_get_request_iol_clients", lambda _request: (ConnectedMcp(), DisconnectedRest()))
    monkeypatch.setattr(terminal_server, "fetch_dolar_rates", fake_dolar)

    async def scenario() -> httpx.Response:
        async with _api_client() as client:
            return await client.post(
                "/api/portfolio/monte-carlo/current",
                json={"horizon_months": 12, "scenarios": 500},
            )

    response = asyncio.run(scenario())

    assert response.status_code == 422
    assert "No se reemplazó por datos sintéticos" in response.json()["error"]


def test_live_portfolio_simulation_runs_with_mcp_history(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    history = _price_history("AAA", [0.002 if index % 2 else -0.001 for index in range(40)])

    class ConnectedMcp:
        is_connected = True

        async def get_portfolio_and_balances(self, _ccl: float) -> dict[str, object]:
            return {
                "assets": [{"symbol": "AAA", "value": 1000}],
                "balances": {"total_cash_ars": 0, "total_cash_usd": 0},
                "ccl": 1200,
                "aum_history": [
                    {"date": point["date"], "valuation_ars": point["close"] * 10}
                    for point in history
                ],
            }

        def export_session(self) -> None:
            return None

    class DisconnectedRest:
        is_connected = False

        def export_session(self) -> None:
            return None

    async def fake_dolar() -> dict[str, float]:
        return {"ccl": 1200}

    monkeypatch.setattr(
        terminal_server,
        "_get_request_iol_clients",
        lambda _request: (ConnectedMcp(), DisconnectedRest()),
    )
    monkeypatch.setattr(terminal_server, "fetch_dolar_rates", fake_dolar)

    async def scenario() -> httpx.Response:
        async with _api_client() as client:
            return await client.post(
                "/api/portfolio/monte-carlo/current",
                json={"horizon_months": 3, "scenarios": 100},
            )

    response = asyncio.run(scenario())

    assert response.status_code == 200
    result = response.json()
    assert result["method"] == "aum_history"
    assert result["starting_value"] == 1000
    assert result["horizon_months"] == 3
    assert result["observations"] == 40
    assert len(result["series"]) == 4


@pytest.mark.parametrize(
    ("asset_value", "cash_ars", "expected_error"),
    [
        (-100, 0, "valor negativo"),
        (100, -150, "saldo neto en efectivo es negativo"),
    ],
)
def test_live_portfolio_simulation_rejects_unrepresentable_positions(
    monkeypatch: pytest.MonkeyPatch,
    asset_value: float,
    cash_ars: float,
    expected_error: str,
) -> None:
    class ConnectedMcp:
        is_connected = True

        async def get_portfolio_and_balances(self, _ccl: float) -> dict[str, object]:
            return {
                "assets": [{"symbol": "AAA", "value": asset_value}],
                "balances": {"total_cash_ars": cash_ars, "total_cash_usd": 0},
                "ccl": 0,
                "aum_history": [],
            }

    class DisconnectedRest:
        is_connected = False

    async def fake_dolar() -> dict[str, float]:
        return {"ccl": 0}

    monkeypatch.setattr(terminal_server, "_get_request_iol_clients", lambda _request: (ConnectedMcp(), DisconnectedRest()))
    monkeypatch.setattr(terminal_server, "fetch_dolar_rates", fake_dolar)

    async def scenario() -> httpx.Response:
        async with _api_client() as client:
            return await client.post(
                "/api/portfolio/monte-carlo/current",
                json={"horizon_months": 12, "scenarios": 500},
            )

    response = asyncio.run(scenario())

    assert response.status_code == 422
    assert expected_error in response.json()["error"]


def test_iol_historical_endpoint_parses_adjusted_closes() -> None:
    client = iol_client.IOLSessionClient()
    client._access_token = "test-token"
    client._request = AsyncMock(
        return_value=httpx.Response(
            200,
            json=[
                {"fecha": "2025-01-02T00:00:00", "cierre": 123.5},
                {"fecha": "invalid", "cierre": 200},
                {"fecha": "2025-01-03", "cierre": 0},
            ],
        )
    )

    async def scenario() -> list[dict[str, object]]:
        return await client.get_historical_prices(
            "bcba",
            "YPFD",
            "2025-01-01",
            "2025-01-31",
        )

    points = asyncio.run(scenario())

    assert points == [{"date": "2025-01-02", "close": 123.5}]
    client._request.assert_awaited_once_with(
        "GET",
        "/api/bCBA/Titulos/YPFD/Cotizacion/seriehistorica/"
        "2025-01-01/2025-01-31/ajustada",
    )


def test_investing_quote_feed_marks_missing_daily_change_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(terminal_server, "_BATCH_QUOTE_CACHE", {})

    async def fake_dolar() -> dict[str, float]:
        return {"ccl": 1200.0}

    yahoo_response = {
        "quoteResponse": {
            "result": [
                {
                    "symbol": "AAA",
                    "shortName": "Alpha",
                    "regularMarketPrice": 123.45,
                    "regularMarketChangePercent": 2.5,
                    "regularMarketTime": 1797090000,
                    "currency": "USD",
                    "exchange": "NMS",
                    "marketCap": 1_000_000_000,
                },
                {
                    "symbol": "BBB",
                    "shortName": "Beta",
                    "regularMarketPrice": 90.0,
                    "currency": "USD",
                    "exchange": "NMS",
                    "marketCap": 1_000_000_000,
                },
            ]
        }
    }
    monkeypatch.setattr(terminal_server, "fetch_dolar_rates", fake_dolar)
    monkeypatch.setattr(
        terminal_server.yahoo_client,
        "get_json",
        AsyncMock(return_value=yahoo_response),
    )

    async def scenario() -> httpx.Response:
        async with _api_client() as client:
            return await client.get("/api/investing/quotes?symbols=AAA,BBB")

    response = asyncio.run(scenario())
    payload = response.json()

    assert response.status_code == 200
    assert payload["source"] == "Yahoo Finance"
    assert payload["queried_at"]
    assert payload["quotes"]["AAA"]["daily_change_available"] is True
    assert payload["quotes"]["AAA"]["market_time"] == 1797090000
    assert payload["quotes"]["BBB"]["daily_change_available"] is False
    assert payload["quotes"]["BBB"]["market_time"] is None
