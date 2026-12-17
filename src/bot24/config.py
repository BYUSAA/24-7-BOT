"""Environment-based application configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from dotenv import load_dotenv

PAPER_TWS_PORTS = {7497, 4002}


def _decimal_env(name: str, default: str) -> Decimal:
    try:
        value = Decimal(os.getenv(name, default))
    except InvalidOperation as exc:
        raise ValueError(f"{name} must be a valid decimal number") from exc
    if not value.is_finite() or value <= 0:
        raise ValueError(f"{name} must be finite and greater than zero")
    return value


@dataclass(frozen=True, slots=True)
class Settings:
    environment: str
    database_path: Path
    heartbeat_interval_seconds: float
    api_host: str
    api_port: int
    api_token: str
    ibkr_enabled: bool = False
    ibkr_host: str = "127.0.0.1"
    ibkr_port: int = 7497
    ibkr_client_id: int = 27
    ibkr_timeout_seconds: float = 10.0
    paper_starting_cash: Decimal = Decimal("100.00")
    paper_slippage_bps: Decimal = Decimal("5")
    paper_commission_bps: Decimal = Decimal("1")

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        interval = float(os.getenv("BOT_HEARTBEAT_INTERVAL_SECONDS", "30"))
        port = int(os.getenv("BOT_API_PORT", "8080"))
        ibkr_port = int(os.getenv("IBKR_PORT", "7497"))
        client_id = int(os.getenv("IBKR_CLIENT_ID", "27"))
        timeout = float(os.getenv("IBKR_TIMEOUT_SECONDS", "10"))
        ibkr_host = os.getenv("IBKR_HOST", "127.0.0.1").strip()
        if interval < 1:
            raise ValueError("BOT_HEARTBEAT_INTERVAL_SECONDS must be at least 1")
        if not 1 <= port <= 65535:
            raise ValueError("BOT_API_PORT must be between 1 and 65535")
        if ibkr_port not in PAPER_TWS_PORTS:
            raise ValueError("IBKR_PORT must be a paper port: 7497 (TWS) or 4002 (IB Gateway)")
        if ibkr_host not in {"127.0.0.1", "localhost"}:
            raise ValueError("IBKR_HOST must be localhost; remote TWS sockets are disabled")
        if client_id < 1:
            raise ValueError("IBKR_CLIENT_ID must be a positive integer")
        if timeout < 2 or timeout > 60:
            raise ValueError("IBKR_TIMEOUT_SECONDS must be between 2 and 60")

        return cls(
            environment=os.getenv("BOT_ENVIRONMENT", "development"),
            database_path=Path(os.getenv("BOT_DATABASE_PATH", "data/bot.db")),
            heartbeat_interval_seconds=interval,
            api_host=os.getenv("BOT_API_HOST", "127.0.0.1"),
            api_port=port,
            api_token=os.getenv("BOT_API_TOKEN", "").strip(),
            ibkr_enabled=os.getenv("IBKR_ENABLED", "false").lower() in {"1", "true", "yes"},
            ibkr_host=ibkr_host,
            ibkr_port=ibkr_port,
            ibkr_client_id=client_id,
            ibkr_timeout_seconds=timeout,
            paper_starting_cash=_decimal_env("PAPER_STARTING_CASH", "100.00"),
            paper_slippage_bps=_decimal_env("PAPER_SLIPPAGE_BPS", "5"),
            paper_commission_bps=_decimal_env("PAPER_COMMISSION_BPS", "1"),
        )
