from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient

from bot24.api import create_app
from bot24.config import Settings


def settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_path=tmp_path / "bot.db",
        heartbeat_interval_seconds=60,
        api_host="127.0.0.1",
        api_port=8080,
        api_token="api-test-token",
        paper_starting_cash=Decimal("100.00"),
        ibkr_enabled=False,
    )


def test_paper_account_is_private_and_starts_with_one_hundred(tmp_path):
    with TestClient(create_app(settings(tmp_path))) as client:
        assert client.get("/api/paper/account").status_code == 401
        response = client.get(
            "/api/paper/account",
            headers={"Authorization": "Bearer api-test-token"},
        )
        assert response.status_code == 200
        assert response.json()["account"]["equity"] == "100.00"
        assert response.json()["account"]["live_trading"] is False


def test_ibkr_connect_is_disabled_until_opted_in(tmp_path):
    with TestClient(create_app(settings(tmp_path))) as client:
        response = client.post(
            "/api/broker/ibkr/connect",
            headers={"Authorization": "Bearer api-test-token"},
        )
        assert response.status_code == 503
        assert "IBKR is disabled" in response.json()["detail"]


def test_paper_entry_requires_ibkr_and_authentication(tmp_path):
    with TestClient(create_app(settings(tmp_path))) as client:
        payload = {
            "symbol": "AAPL",
            "sec_type": "STK",
            "exchange": "SMART",
            "currency": "USD",
            "direction": "long",
            "quantity": "1",
            "stop_price": "90",
            "target_price": "110",
        }
        assert client.post("/api/paper/orders", json=payload).status_code == 401
        response = client.post(
            "/api/paper/orders",
            json=payload,
            headers={"Authorization": "Bearer api-test-token"},
        )
        assert response.status_code == 503
