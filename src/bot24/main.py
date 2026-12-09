"""Application entry point."""

from __future__ import annotations

import logging

import uvicorn

from bot24.config import Settings


def main() -> None:
    settings = Settings.from_env()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    uvicorn.run(
        "bot24.api:app",
        host=settings.api_host,
        port=settings.api_port,
        log_level="info",
        access_log=True,
    )


if __name__ == "__main__":
    main()
