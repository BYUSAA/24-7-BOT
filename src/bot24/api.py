"""FastAPI application, health endpoints, and private control API."""

from __future__ import annotations

import asyncio
import hmac
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.responses import FileResponse

from bot24.config import Settings
from bot24.database import Database
from bot24.engine import BotEngine

DASHBOARD_FILE = Path(__file__).with_name("dashboard.html")


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        database = Database(app_settings.database_path)
        database.initialize()
        engine = BotEngine(database, app_settings.heartbeat_interval_seconds)
        application.state.database = database
        application.state.engine = engine
        worker_task = asyncio.create_task(engine.run(), name="bot24-worker")
        try:
            yield
        finally:
            engine.stop()
            try:
                await asyncio.wait_for(worker_task, timeout=5)
            except TimeoutError:
                worker_task.cancel()
                with suppress(asyncio.CancelledError):
                    await worker_task

    application = FastAPI(
        title="24-7-BOT",
        version="0.1.0",
        description="Private monitoring and control API for the 24-7-BOT worker.",
        lifespan=lifespan,
    )
    application.state.settings = app_settings

    def require_control_token(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> None:
        expected = request.app.state.settings.api_token
        if not expected:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Control endpoints are disabled. Set BOT_API_TOKEN.",
            )
        prefix = "Bearer "
        if not authorization or not authorization.startswith(prefix):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="A valid bearer token is required.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        supplied = authorization[len(prefix):].strip()
        if not supplied or not hmac.compare_digest(supplied, expected):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="A valid bearer token is required.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    @application.get("/", include_in_schema=False)
    async def dashboard() -> FileResponse:
        return FileResponse(DASHBOARD_FILE, media_type="text/html")

    @application.get("/healthz")
    async def health(request: Request) -> dict[str, object]:
        database: Database = request.app.state.database
        if not database.check():
            raise HTTPException(status_code=503, detail="Database health check failed")
        return {"status": "ok", "database": "ok"}

    @application.get("/api/status")
    async def get_status(request: Request) -> dict[str, object]:
        database: Database = request.app.state.database
        engine: BotEngine = request.app.state.engine
        return {
            **database.get_state(),
            "paused": engine.is_paused,
            "environment": request.app.state.settings.environment,
        }

    @application.get("/api/events")
    async def get_events(request: Request, limit: int = 50) -> dict[str, object]:
        database: Database = request.app.state.database
        return {"events": database.list_events(limit)}

    @application.post("/api/control/pause")
    async def pause_worker(
        request: Request,
        _authorized: None = Depends(require_control_token),
    ) -> dict[str, str]:
        engine: BotEngine = request.app.state.engine
        engine.pause()
        return {"status": "paused"}

    @application.post("/api/control/resume")
    async def resume_worker(
        request: Request,
        _authorized: None = Depends(require_control_token),
    ) -> dict[str, str]:
        engine: BotEngine = request.app.state.engine
        engine.resume()
        return {"status": "running"}

    return application


app = create_app()
