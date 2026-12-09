from pathlib import Path

from fastapi.testclient import TestClient

from bot24.api import create_app
from bot24.config import Settings


def make_settings(tmp_path: Path, token: str = "test-secret") -> Settings:
    return Settings(
        environment="test",
        database_path=tmp_path / "bot.db",
        heartbeat_interval_seconds=60,
        api_host="127.0.0.1",
        api_port=8080,
        api_token=token,
    )


def test_health_dashboard_and_status(tmp_path: Path) -> None:
    with TestClient(create_app(make_settings(tmp_path))) as client:
        assert client.get("/").status_code == 200
        health = client.get("/healthz")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        status = client.get("/api/status")
        assert status.status_code == 200
        assert status.json()["status"] == "running"
        assert status.json()["cycle_count"] >= 1


def test_control_requires_bearer_token(tmp_path: Path) -> None:
    with TestClient(create_app(make_settings(tmp_path))) as client:
        assert client.post("/api/control/pause").status_code == 401
        headers = {"Authorization": "Bearer test-secret"}
        assert client.post("/api/control/pause", headers=headers).json()["status"] == "paused"
        assert client.get("/api/status").json()["paused"] is True
        assert client.post("/api/control/resume", headers=headers).json()["status"] == "running"
        assert client.get("/api/status").json()["paused"] is False


def test_controls_disabled_without_token(tmp_path: Path) -> None:
    with TestClient(create_app(make_settings(tmp_path, token=""))) as client:
        response = client.post("/api/control/pause")
        assert response.status_code == 503
