"""FastAPI application, IBKR read-only data adapter, and local paper ledger."""

from __future__ import annotations

import asyncio
import hmac
from contextlib import asynccontextmanager, suppress
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from bot24.broker.ibkr import IBKRConfig, IBKRReadOnlyClient, IBKRUnavailable
from bot24.config import Settings
from bot24.database import Database
from bot24.engine import BotEngine
from bot24.trading.models import Direction
from bot24.trading.paper import PaperBroker, PaperTradingError

DASHBOARD_FILE = Path(__file__).with_name("dashboard.html")


class ContractRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9.\-]+$")
    sec_type: Literal["STK", "CASH", "FUT", "IND"] = "STK"
    exchange: str = Field(default="SMART", min_length=1, max_length=20)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    expiry: str | None = Field(default=None, pattern=r"^\d{6}(\d{2})?$")


class PaperEntryRequest(ContractRequest):
    direction: Literal["long", "short"]
    quantity: Decimal = Field(gt=0)
    stop_price: Decimal = Field(gt=0)
    target_price: Decimal = Field(gt=0)


class PaperCloseRequest(ContractRequest):
    quantity: Decimal | None = Field(default=None, gt=0)


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        database = Database(app_settings.database_path)
        database.initialize()
        engine = BotEngine(database, app_settings.heartbeat_interval_seconds)
        paper = PaperBroker(
            database.path,
            starting_cash=app_settings.paper_starting_cash,
            slippage_bps=app_settings.paper_slippage_bps,
            commission_bps=app_settings.paper_commission_bps,
        )
        paper.initialize()
        ibkr = IBKRReadOnlyClient(IBKRConfig(
            enabled=app_settings.ibkr_enabled,
            host=app_settings.ibkr_host,
            port=app_settings.ibkr_port,
            client_id=app_settings.ibkr_client_id,
            timeout_seconds=app_settings.ibkr_timeout_seconds,
        ))
        application.state.database = database
        application.state.engine = engine
        application.state.paper = paper
        application.state.ibkr = ibkr
        worker_task = asyncio.create_task(engine.run(), name="bot24-worker")
        try:
            yield
        finally:
            engine.stop()
            ibkr.disconnect()
            try:
                await asyncio.wait_for(worker_task, timeout=5)
            except TimeoutError:
                worker_task.cancel()
                with suppress(asyncio.CancelledError):
                    await worker_task

    application = FastAPI(
        title="24-7-BOT",
        version="0.2.0",
        description=(
            "IBKR read-only market-data connection and a separate local $100 paper portfolio. "
            "No broker order submission is implemented."
        ),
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
        return {"status": "ok", "database": "ok", "live_trading": False}

    @application.get("/api/status")
    async def get_status(request: Request) -> dict[str, object]:
        database: Database = request.app.state.database
        engine: BotEngine = request.app.state.engine
        return {
            **database.get_state(),
            "paused": engine.is_paused,
            "environment": request.app.state.settings.environment,
            "live_trading": False,
        }

    @application.get("/api/events")
    async def get_events(request: Request, limit: int = 50) -> dict[str, object]:
        database: Database = request.app.state.database
        return {"events": database.list_events(limit)}

    @application.post("/api/control/pause")
    async def pause_worker(request: Request, _authorized: None = Depends(require_control_token)) -> dict[str, str]:
        engine: BotEngine = request.app.state.engine
        engine.pause()
        return {"status": "paused"}

    @application.post("/api/control/resume")
    async def resume_worker(request: Request, _authorized: None = Depends(require_control_token)) -> dict[str, str]:
        engine: BotEngine = request.app.state.engine
        engine.resume()
        return {"status": "running"}

    @application.get("/api/broker/ibkr/status")
    async def ibkr_status(request: Request, _authorized: None = Depends(require_control_token)) -> dict[str, object]:
        ibkr: IBKRReadOnlyClient = request.app.state.ibkr
        return ibkr.status()

    @application.post("/api/broker/ibkr/connect")
    async def ibkr_connect(request: Request, _authorized: None = Depends(require_control_token)) -> dict[str, object]:
        ibkr: IBKRReadOnlyClient = request.app.state.ibkr
        try:
            return await asyncio.to_thread(ibkr.connect)
        except IBKRUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @application.post("/api/broker/ibkr/disconnect")
    async def ibkr_disconnect(request: Request, _authorized: None = Depends(require_control_token)) -> dict[str, object]:
        ibkr: IBKRReadOnlyClient = request.app.state.ibkr
        return ibkr.disconnect()

    @application.post("/api/broker/ibkr/quote")
    async def ibkr_quote(
        payload: ContractRequest,
        request: Request,
        _authorized: None = Depends(require_control_token),
    ) -> dict[str, object]:
        ibkr: IBKRReadOnlyClient = request.app.state.ibkr
        paper: PaperBroker = request.app.state.paper
        try:
            quote = await asyncio.to_thread(
                ibkr.market_snapshot,
                payload.symbol, payload.sec_type, payload.exchange,
                payload.currency, payload.expiry,
            )
            auto_exit = paper.update_mark(payload.symbol, Decimal(str(quote["price"])))
            if auto_exit:
                quote["paper_auto_exit"] = auto_exit
            return quote
        except (IBKRUnavailable, ValueError, PaperTradingError) as exc:
            raise HTTPException(status_code=503 if isinstance(exc, IBKRUnavailable) else 400, detail=str(exc)) from exc

    @application.get("/api/broker/ibkr/history")
    async def ibkr_history(
        request: Request,
        _authorized: None = Depends(require_control_token),
        symbol: str = Query(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9.\-]+$"),
        sec_type: Literal["STK", "CASH", "FUT", "IND"] = "STK",
        exchange: str = "SMART",
        currency: str = "USD",
        duration: str = "1 D",
        bar_size: str = "5 mins",
        what_to_show: Literal["TRADES", "MIDPOINT", "BID", "ASK"] = "TRADES",
        use_rth: bool = True,
        expiry: str | None = None,
    ) -> dict[str, object]:
        ibkr: IBKRReadOnlyClient = request.app.state.ibkr
        try:
            bars = await asyncio.to_thread(
                ibkr.historical_bars, symbol, sec_type, exchange, currency,
                duration, bar_size, what_to_show, use_rth, expiry,
            )
            return {"symbol": symbol.upper(), "bars": bars, "count": len(bars), "source": "IBKR TWS API"}
        except (IBKRUnavailable, ValueError) as exc:
            raise HTTPException(status_code=503 if isinstance(exc, IBKRUnavailable) else 400, detail=str(exc)) from exc

    @application.get("/api/paper/account")
    async def paper_account(request: Request, _authorized: None = Depends(require_control_token)) -> dict[str, object]:
        paper: PaperBroker = request.app.state.paper
        return {"account": paper.account_state(), "positions": paper.positions()}

    @application.get("/api/paper/orders")
    async def paper_orders(
        request: Request,
        _authorized: None = Depends(require_control_token),
        limit: int = Query(default=50, ge=1, le=200),
    ) -> dict[str, object]:
        paper: PaperBroker = request.app.state.paper
        return {"orders": paper.orders(limit)}

    @application.post("/api/paper/orders")
    async def paper_open_order(
        payload: PaperEntryRequest,
        request: Request,
        _authorized: None = Depends(require_control_token),
    ) -> dict[str, object]:
        ibkr: IBKRReadOnlyClient = request.app.state.ibkr
        paper: PaperBroker = request.app.state.paper
        try:
            quote = await asyncio.to_thread(
                ibkr.market_snapshot,
                payload.symbol, payload.sec_type, payload.exchange,
                payload.currency, payload.expiry,
            )
            result = paper.open_position(
                symbol=payload.symbol,
                sec_type=payload.sec_type,
                exchange=payload.exchange,
                currency=payload.currency,
                direction=Direction(payload.direction),
                quantity=payload.quantity,
                reference_price=Decimal(str(quote["price"])),
                stop_price=payload.stop_price,
                target_price=payload.target_price,
                expiry=payload.expiry,
            )
            result["market_quote"] = quote
            if result["status"] == "REJECTED":
                raise HTTPException(status_code=409, detail=result)
            return result
        except HTTPException:
            raise
        except (IBKRUnavailable, PaperTradingError, ValueError, InvalidOperation) as exc:
            code = 503 if isinstance(exc, IBKRUnavailable) else 400
            raise HTTPException(status_code=code, detail=str(exc)) from exc

    @application.post("/api/paper/positions/close")
    async def paper_close_position(
        payload: PaperCloseRequest,
        request: Request,
        _authorized: None = Depends(require_control_token),
    ) -> dict[str, object]:
        ibkr: IBKRReadOnlyClient = request.app.state.ibkr
        paper: PaperBroker = request.app.state.paper
        try:
            quote = await asyncio.to_thread(
                ibkr.market_snapshot,
                payload.symbol, payload.sec_type, payload.exchange,
                payload.currency, payload.expiry,
            )
            result = paper.close_position(
                symbol=payload.symbol,
                reference_price=Decimal(str(quote["price"])),
                quantity=payload.quantity,
            )
            result["market_quote"] = quote
            return result
        except (IBKRUnavailable, PaperTradingError, ValueError, InvalidOperation) as exc:
            code = 503 if isinstance(exc, IBKRUnavailable) else 400
            raise HTTPException(status_code=code, detail=str(exc)) from exc

    return application


app = create_app()
