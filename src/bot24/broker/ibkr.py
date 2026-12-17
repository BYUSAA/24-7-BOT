"""Read-only Interactive Brokers TWS API adapter.

This module intentionally does not expose order placement, cancellation, or account
funding methods. Order simulation is performed locally by PaperBroker.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from bot24.config import PAPER_TWS_PORTS


class IBKRUnavailable(RuntimeError):
    """Raised when the TWS API cannot be used."""


@dataclass(frozen=True, slots=True)
class IBKRConfig:
    enabled: bool = False
    host: str = "127.0.0.1"
    port: int = 7497
    client_id: int = 27
    timeout_seconds: float = 10.0

    def __post_init__(self) -> None:
        if self.host not in {"127.0.0.1", "localhost"}:
            raise ValueError("IBKR adapter only permits a local TWS/IB Gateway connection")
        if self.port not in PAPER_TWS_PORTS:
            raise ValueError("Only standard IBKR paper ports 7497 and 4002 are permitted")
        if self.client_id < 1:
            raise ValueError("client_id must be positive")
        if not 2 <= self.timeout_seconds <= 60:
            raise ValueError("timeout_seconds must be between 2 and 60")


class IBKRReadOnlyClient:
    """TWS API data client with paper-port-only connection and no order methods."""

    def __init__(self, config: IBKRConfig) -> None:
        self.config = config
        self._app: Any | None = None
        self._thread: threading.Thread | None = None
        self._connected = threading.Event()
        self._lock = threading.RLock()
        self._last_error: str | None = None
        self._next_request_id = 1
        self._quotes: dict[int, dict[str, Any]] = {}
        self._history: dict[int, list[dict[str, Any]]] = {}
        self._request_events: dict[int, threading.Event] = {}
        self._request_errors: dict[int, str] = {}
        self._market_data_type: dict[int, int] = {}

    @staticmethod
    def sdk_available() -> bool:
        try:
            import ibapi.client  # noqa: F401
            import ibapi.wrapper  # noqa: F401
            return True
        except ImportError:
            return False

    @property
    def connected(self) -> bool:
        return self._connected.is_set() and self._app is not None

    def status(self) -> dict[str, Any]:
        return {
            "provider": "Interactive Brokers TWS API",
            "enabled": self.config.enabled,
            "sdk_installed": self.sdk_available(),
            "connected": self.connected,
            "connection_mode": "paper-port / read-only-data",
            "host": self.config.host,
            "port": self.config.port,
            "client_id": self.config.client_id,
            "last_error": self._last_error,
            "order_submission": "not implemented",
        }

    def connect(self) -> dict[str, Any]:
        if not self.config.enabled:
            raise IBKRUnavailable("IBKR is disabled. Set IBKR_ENABLED=true to opt in.")
        if self.connected:
            return self.status()

        try:
            from ibapi.client import EClient
            from ibapi.contract import Contract
            from ibapi.wrapper import EWrapper
        except ImportError as exc:
            raise IBKRUnavailable(
                "The official IBKR TWS API Python client is not installed. "
                "Install it from the TWS API download's source/pythonclient directory."
            ) from exc

        owner = self

        class App(EWrapper, EClient):
            def __init__(self) -> None:
                EClient.__init__(self, self)

            def nextValidId(self, orderId: int) -> None:  # noqa: N802
                owner._connected.set()

            def error(
                self, reqId: int, errorCode: int, errorString: str,
                advancedOrderRejectJson: str = "",
            ) -> None:
                message = f"IBKR error {errorCode}: {errorString}"
                owner._last_error = message
                if errorCode in {2103, 2104, 2105, 2106, 2107, 2108, 2158, 10167}:
                    return
                with owner._lock:
                    if reqId in owner._request_events:
                        owner._request_errors[reqId] = message
                        owner._request_events[reqId].set()

            def tickPrice(self, reqId: int, tickType: int, price: float, attrib: Any) -> None:  # noqa: N802
                with owner._lock:
                    quote = owner._quotes.get(reqId)
                    if quote is None or price <= 0:
                        return
                    keys = {
                        1: "bid", 2: "ask", 4: "last", 6: "high", 7: "low", 9: "close",
                        66: "bid", 67: "ask", 68: "last",
                    }
                    key = keys.get(tickType)
                    if key:
                        quote[key] = float(price)

            def marketDataType(self, reqId: int, marketDataType: int) -> None:  # noqa: N802
                owner._market_data_type[reqId] = marketDataType

            def tickSnapshotEnd(self, reqId: int) -> None:  # noqa: N802
                with owner._lock:
                    event = owner._request_events.get(reqId)
                    if event:
                        event.set()

            def historicalData(self, reqId: int, bar: Any) -> None:  # noqa: N802
                with owner._lock:
                    owner._history.setdefault(reqId, []).append({
                        "date": str(bar.date), "open": float(bar.open),
                        "high": float(bar.high), "low": float(bar.low),
                        "close": float(bar.close),
                        "volume": float(bar.volume) if bar.volume is not None else None,
                        "average": float(bar.average) if bar.average is not None else None,
                        "bar_count": int(bar.barCount),
                    })

            def historicalDataEnd(self, reqId: int, start: str, end: str) -> None:  # noqa: N802
                with owner._lock:
                    event = owner._request_events.get(reqId)
                    if event:
                        event.set()

        app = App()
        self._connected.clear()
        self._last_error = None
        try:
            app.connect(self.config.host, self.config.port, self.config.client_id)
            thread = threading.Thread(target=app.run, name="ibkr-tws-api", daemon=True)
            thread.start()
            self._app = app
            self._thread = thread
            if not self._connected.wait(self.config.timeout_seconds):
                raise IBKRUnavailable(
                    "Timed out waiting for IBKR. Confirm TWS/IB Gateway is logged into PAPER mode "
                    "and API socket access is enabled."
                )
        except Exception:
            try:
                app.disconnect()
            except Exception:
                pass
            self._app = None
            self._thread = None
            raise
        return self.status()

    def disconnect(self) -> dict[str, Any]:
        app = self._app
        self._connected.clear()
        if app is not None:
            try:
                app.disconnect()
            finally:
                self._app = None
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)
        self._thread = None
        return self.status()

    def _new_request(self) -> tuple[int, threading.Event]:
        if not self.connected or self._app is None:
            raise IBKRUnavailable("IBKR is not connected")
        with self._lock:
            req_id = self._next_request_id
            self._next_request_id += 1
            event = threading.Event()
            self._request_events[req_id] = event
            self._request_errors.pop(req_id, None)
            return req_id, event

    @staticmethod
    def _contract(
        symbol: str, sec_type: str = "STK", exchange: str = "SMART",
        currency: str = "USD", expiry: str | None = None,
    ) -> Any:
        if not symbol or len(symbol) > 20 or not symbol.replace(".", "").replace("-", "").isalnum():
            raise ValueError("symbol must contain only letters, numbers, dot, or hyphen")
        sec_type = sec_type.upper()
        allowed = {"STK", "CASH", "FUT", "IND"}
        if sec_type not in allowed:
            raise ValueError(f"sec_type must be one of {sorted(allowed)}")
        if sec_type == "FUT" and (not expiry or len(expiry) not in {6, 8} or not expiry.isdigit()):
            raise ValueError("Futures contracts require expiry in YYYYMM or YYYYMMDD format")
        if sec_type != "FUT" and expiry:
            raise ValueError("expiry is only used with FUT contracts")
        try:
            from ibapi.contract import Contract
        except ImportError as exc:
            raise IBKRUnavailable("Official IBKR TWS API Python client is not installed") from exc

        contract = Contract()
        if sec_type == "CASH":
            parts = symbol.split(".")
            if len(parts) != 2:
                raise ValueError("For CASH, use a pair such as EUR.USD")
            contract.symbol = parts[0].upper()
            contract.currency = parts[1].upper()
            contract.secType = "CASH"
            contract.exchange = "IDEALPRO" if exchange == "SMART" else exchange
        else:
            contract.symbol = symbol.upper()
            contract.secType = sec_type
            contract.exchange = exchange
            contract.currency = currency.upper()
            if sec_type == "FUT":
                contract.lastTradeDateOrContractMonth = expiry
        return contract

    def market_snapshot(
        self, symbol: str, sec_type: str = "STK", exchange: str = "SMART",
        currency: str = "USD", expiry: str | None = None,
    ) -> dict[str, Any]:
        if self._app is None or not self.connected:
            raise IBKRUnavailable("Connect to an IBKR paper TWS/IB Gateway session first")
        contract = self._contract(symbol, sec_type, exchange, currency, expiry)
        req_id, event = self._new_request()
        with self._lock:
            self._quotes[req_id] = {}
        try:
            self._app.reqMktData(req_id, contract, "", True, False, [])
            if not event.wait(self.config.timeout_seconds):
                raise IBKRUnavailable("Timed out waiting for IBKR market-data snapshot")
            error = self._request_errors.get(req_id)
            if error:
                raise IBKRUnavailable(error)
            with self._lock:
                quote = dict(self._quotes.get(req_id, {}))
                data_type = self._market_data_type.get(req_id)
            bid, ask, last, close = quote.get("bid"), quote.get("ask"), quote.get("last"), quote.get("close")
            if last:
                price, source = last, "last"
            elif bid and ask:
                price, source = (bid + ask) / 2, "bid_ask_midpoint"
            elif close:
                price, source = close, "previous_close"
            else:
                raise IBKRUnavailable("No usable IBKR price. Check contract details and market-data permissions.")
            return {
                "symbol": symbol.upper(), "sec_type": sec_type.upper(),
                "exchange": "IDEALPRO" if sec_type.upper() == "CASH" and exchange == "SMART" else exchange,
                "currency": currency.upper(), "price": price, "price_source": source,
                "bid": bid, "ask": ask, "last": last, "market_data_type": data_type,
                "market_data_label": {1: "live", 2: "frozen", 3: "delayed", 4: "delayed_frozen"}.get(data_type, "unknown"),
                "received_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "source": "Interactive Brokers TWS API",
            }
        finally:
            try:
                self._app.cancelMktData(req_id)
            except Exception:
                pass
            with self._lock:
                self._request_events.pop(req_id, None)
                self._request_errors.pop(req_id, None)
                self._quotes.pop(req_id, None)

    def historical_bars(
        self, symbol: str, sec_type: str = "STK", exchange: str = "SMART",
        currency: str = "USD", duration: str = "1 D", bar_size: str = "5 mins",
        what_to_show: str = "TRADES", use_rth: bool = True, expiry: str | None = None,
    ) -> list[dict[str, Any]]:
        if self._app is None or not self.connected:
            raise IBKRUnavailable("Connect to an IBKR paper TWS/IB Gateway session first")
        if duration not in {"1 D", "2 D", "5 D", "1 W", "1 M", "3 M", "6 M", "1 Y"}:
            raise ValueError("Unsupported duration")
        if bar_size not in {"1 min", "5 mins", "15 mins", "30 mins", "1 hour", "1 day"}:
            raise ValueError("Unsupported bar_size")
        if sec_type.upper() == "CASH" and what_to_show == "TRADES":
            what_to_show = "MIDPOINT"
        if what_to_show not in {"TRADES", "MIDPOINT", "BID", "ASK"}:
            raise ValueError("Unsupported what_to_show")
        contract = self._contract(symbol, sec_type, exchange, currency, expiry)
        req_id, event = self._new_request()
        with self._lock:
            self._history[req_id] = []
        try:
            self._app.reqHistoricalData(
                req_id, contract, "", duration, bar_size, what_to_show,
                1 if use_rth else 0, 2, False, [],
            )
            if not event.wait(self.config.timeout_seconds):
                raise IBKRUnavailable("Timed out waiting for IBKR historical bars")
            error = self._request_errors.get(req_id)
            if error:
                raise IBKRUnavailable(error)
            with self._lock:
                return list(self._history.get(req_id, []))
        finally:
            with self._lock:
                self._request_events.pop(req_id, None)
                self._request_errors.pop(req_id, None)
                self._history.pop(req_id, None)
