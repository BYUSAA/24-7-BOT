"""Asynchronous background worker."""

from __future__ import annotations

import asyncio
import logging

from bot24.database import Database

logger = logging.getLogger(__name__)


class BotEngine:
    def __init__(self, database: Database, interval_seconds: float) -> None:
        self.database = database
        self.interval_seconds = interval_seconds
        self._stop_event = asyncio.Event()
        self._enabled_event = asyncio.Event()
        self._enabled_event.set()
        self._paused = False

    @property
    def is_paused(self) -> bool:
        return self._paused

    async def perform_bot_work(self) -> None:
        """Add the bot's domain-specific task here after requirements are defined."""
        self.database.record_heartbeat()
        logger.info("Heartbeat cycle completed")

    async def run(self) -> None:
        self.database.set_status("running")
        self.database.add_event("INFO", "Bot worker started")
        logger.info("Bot worker started")
        try:
            while not self._stop_event.is_set():
                if not self._enabled_event.is_set():
                    await self._enabled_event.wait()
                    continue
                try:
                    await self.perform_bot_work()
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.exception("Bot work cycle failed")
                    self.database.record_error(f"{type(exc).__name__}: {exc}")
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=self.interval_seconds)
                except TimeoutError:
                    pass
        finally:
            self.database.set_status("stopped")
            self.database.add_event("INFO", "Bot worker stopped")
            logger.info("Bot worker stopped")

    def pause(self) -> None:
        if not self._paused:
            self._paused = True
            self._enabled_event.clear()
            self.database.set_status("paused")
            self.database.add_event("INFO", "Bot worker paused")

    def resume(self) -> None:
        if self._paused:
            self._paused = False
            self.database.set_status("running")
            self.database.add_event("INFO", "Bot worker resumed")
            self._enabled_event.set()

    def stop(self) -> None:
        self._stop_event.set()
        self._enabled_event.set()
