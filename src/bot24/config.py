"""Environment-based application configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True, slots=True)
class Settings:
    environment: str
    database_path: Path
    heartbeat_interval_seconds: float
    api_host: str
    api_port: int
    api_token: str

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        interval = float(os.getenv("BOT_HEARTBEAT_INTERVAL_SECONDS", "30"))
        port = int(os.getenv("BOT_API_PORT", "8080"))
        if interval < 1:
            raise ValueError("BOT_HEARTBEAT_INTERVAL_SECONDS must be at least 1")
        if not 1 <= port <= 65535:
            raise ValueError("BOT_API_PORT must be between 1 and 65535")
        return cls(
            environment=os.getenv("BOT_ENVIRONMENT", "development"),
            database_path=Path(os.getenv("BOT_DATABASE_PATH", "data/bot.db")),
            heartbeat_interval_seconds=interval,
            api_host=os.getenv("BOT_API_HOST", "127.0.0.1"),
            api_port=port,
            api_token=os.getenv("BOT_API_TOKEN", "").strip(),
        )
