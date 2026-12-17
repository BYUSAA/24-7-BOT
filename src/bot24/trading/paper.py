"""Local $100 paper portfolio using IBKR quotes; never submits broker orders."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from bot24.trading.models import Direction, TradeIntent
from bot24.trading.risk import RiskManager, RiskSnapshot

ZERO = Decimal("0")
ONE = Decimal("1")
BPS = Decimal("10000")


def _d(value: Any) -> Decimal:
    return Decimal(str(value))


def _s(value: Decimal) -> str:
    return format(value, "f")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _today() -> str:
    return datetime.now(UTC).date().isoformat()


class PaperTradingError(ValueError):
    """An order cannot be accepted by the local paper portfolio."""


class PaperBroker:
    """SQLite-backed local simulator; IBKR is used as a read-only quote source."""

    def __init__(
        self,
        database_path: Path,
        starting_cash: Decimal = Decimal("100.00"),
        slippage_bps: Decimal = Decimal("5"),
        commission_bps: Decimal = Decimal("1"),
        risk_manager: RiskManager | None = None,
    ) -> None:
        self.path = database_path
        self.starting_cash = starting_cash
        self.slippage_bps = slippage_bps
        self.commission_bps = commission_bps
        self.risk_manager = risk_manager or RiskManager()
        self._lock = threading.RLock()
        for name, value in (
            ("starting_cash", starting_cash),
            ("slippage_bps", slippage_bps),
            ("commission_bps", commission_bps),
        ):
            if not value.is_finite() or value <= ZERO:
                raise ValueError(f"{name} must be finite and greater than zero")
        if slippage_bps >= BPS or commission_bps >= BPS:
            raise ValueError("slippage and commission must each be below 10000 bps")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        try:
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        with self._lock, self._connect() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.execute("""
                CREATE TABLE IF NOT EXISTS paper_account (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    starting_cash TEXT NOT NULL,
                    cash_balance TEXT NOT NULL,
                    realized_pnl TEXT NOT NULL DEFAULT '0',
                    day_start_equity TEXT NOT NULL,
                    day_start_date TEXT NOT NULL,
                    high_water_equity TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS paper_positions (
                    symbol TEXT PRIMARY KEY, sec_type TEXT NOT NULL,
                    exchange_name TEXT NOT NULL, currency TEXT NOT NULL,
                    expiry TEXT, quantity TEXT NOT NULL, average_price TEXT NOT NULL,
                    mark_price TEXT NOT NULL, stop_price TEXT NOT NULL,
                    target_price TEXT NOT NULL, opened_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            # Safe migration for databases created by an earlier development build.
            columns = {row["name"] for row in db.execute("PRAGMA table_info(paper_positions)")}
            if "expiry" not in columns:
                db.execute("ALTER TABLE paper_positions ADD COLUMN expiry TEXT")
            db.execute("""
                CREATE TABLE IF NOT EXISTS paper_orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL, action TEXT NOT NULL, quantity TEXT NOT NULL,
                    reference_price TEXT NOT NULL, fill_price TEXT,
                    commission TEXT NOT NULL DEFAULT '0',
                    realized_pnl TEXT NOT NULL DEFAULT '0',
                    status TEXT NOT NULL, reason TEXT, created_at TEXT NOT NULL
                )
            """)
            now = _now()
            db.execute("""
                INSERT OR IGNORE INTO paper_account
                    (id, starting_cash, cash_balance, realized_pnl, day_start_equity,
                     day_start_date, high_water_equity, created_at, updated_at)
                VALUES (1, ?, ?, '0', ?, ?, ?, ?, ?)
            """, (
                _s(self.starting_cash), _s(self.starting_cash), _s(self.starting_cash),
                _today(), _s(self.starting_cash), now, now,
            ))

    @staticmethod
    def _portfolio_values(cash: Decimal, positions: list[sqlite3.Row]):
        equity, unrealized, gross, open_risk = cash, ZERO, ZERO, ZERO
        for row in positions:
            qty, average = _d(row["quantity"]), _d(row["average_price"])
            mark, stop = _d(row["mark_price"]), _d(row["stop_price"])
            equity += qty * mark
            unrealized += (mark - average) * qty
            gross += abs(qty) * mark
            open_risk += abs(qty) * abs(average - stop)
        return equity, unrealized, gross, open_risk

    @staticmethod
    def _load(db: sqlite3.Connection):
        account = db.execute("SELECT * FROM paper_account WHERE id = 1").fetchone()
        if account is None:
            raise RuntimeError("Paper account has not been initialized")
        positions = db.execute("SELECT * FROM paper_positions ORDER BY symbol").fetchall()
        return account, positions

    def _refresh_account_metrics(self, db: sqlite3.Connection):
        account, positions = self._load(db)
        cash = _d(account["cash_balance"])
        equity, unrealized, gross, open_risk = self._portfolio_values(cash, positions)
        today = _today()
        day_start = _d(account["day_start_equity"])
        high_water = _d(account["high_water_equity"])
        updates = []
        if account["day_start_date"] != today:
            day_start = equity
            updates.extend(["day_start_equity = ?", "day_start_date = ?"])
        if equity > high_water:
            high_water = equity
            updates.append("high_water_equity = ?")
        if updates:
            values: list[Any] = []
            if "day_start_equity = ?" in updates:
                values.extend([_s(day_start), today])
            if "high_water_equity = ?" in updates:
                values.append(_s(high_water))
            values.append(_now())
            db.execute(
                "UPDATE paper_account SET " + ", ".join(updates) +
                ", updated_at = ? WHERE id = 1",
                values,
            )
        return account, positions, equity, unrealized, gross, open_risk, day_start, high_water

    def account_state(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            account, positions, equity, unrealized, gross, open_risk, day_start, high_water = self._refresh_account_metrics(db)
            cash = _d(account["cash_balance"])
            starting = _d(account["starting_cash"])
            realized = _d(account["realized_pnl"])
            return {
                "mode": "local-paper-only", "currency": "USD",
                "starting_cash": _s(starting), "cash": _s(cash),
                "equity": _s(equity), "realized_pnl": _s(realized),
                "unrealized_pnl": _s(unrealized), "total_pnl": _s(equity - starting),
                "gross_open_notional": _s(gross), "open_risk_amount": _s(open_risk),
                "open_risk_fraction": _s(open_risk / equity if equity > ZERO else ZERO),
                "day_start_equity": _s(day_start), "high_water_equity": _s(high_water),
                "open_positions": len(positions), "live_trading": False,
                "broker_orders_enabled": False,
            }

    def positions(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as db:
            rows = db.execute("SELECT * FROM paper_positions ORDER BY symbol").fetchall()
            result = []
            for row in rows:
                qty, average, mark = _d(row["quantity"]), _d(row["average_price"]), _d(row["mark_price"])
                result.append({
                    "symbol": row["symbol"], "sec_type": row["sec_type"],
                    "exchange": row["exchange_name"], "currency": row["currency"],
                    "expiry": row["expiry"], "direction": "long" if qty > ZERO else "short",
                    "quantity": _s(abs(qty)), "signed_quantity": _s(qty),
                    "average_price": _s(average), "mark_price": _s(mark),
                    "stop_price": row["stop_price"], "target_price": row["target_price"],
                    "unrealized_pnl": _s((mark - average) * qty),
                    "opened_at": row["opened_at"], "updated_at": row["updated_at"],
                })
            return result

    def orders(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock, self._connect() as db:
            rows = db.execute(
                "SELECT * FROM paper_orders ORDER BY id DESC LIMIT ?",
                (max(1, min(limit, 200)),),
            ).fetchall()
            return [dict(row) for row in rows]

    def update_mark(self, symbol: str, price: Decimal) -> dict[str, Any] | None:
        if not price.is_finite() or price <= ZERO:
            raise PaperTradingError("Mark price must be positive")
        trigger: str | None = None
        symbol = symbol.upper()
        with self._lock, self._connect() as db:
            row = db.execute("SELECT * FROM paper_positions WHERE symbol = ?", (symbol,)).fetchone()
            if row is None:
                return None
            db.execute(
                "UPDATE paper_positions SET mark_price = ?, updated_at = ? WHERE symbol = ?",
                (_s(price), _now(), symbol),
            )
            quantity = _d(row["quantity"])
            stop, target = _d(row["stop_price"]), _d(row["target_price"])
            if quantity > ZERO:
                if price <= stop:
                    trigger = "stop_loss"
                elif price >= target:
                    trigger = "take_profit"
            else:
                if price >= stop:
                    trigger = "stop_loss"
                elif price <= target:
                    trigger = "take_profit"
            self._refresh_account_metrics(db)

        if trigger:
            result = self.close_position(symbol=symbol, reference_price=price)
            result["trigger"] = trigger
            result["reason"] = f"Automatically closed by local simulated {trigger.replace('_', ' ')}; no broker order was submitted."
            return result
        return None

    def _reject(self, db, symbol, action, quantity, reference_price, reasons):
        reason = "; ".join(reasons)
        now = _now()
        cur = db.execute("""
            INSERT INTO paper_orders
                (symbol, action, quantity, reference_price, status, reason, created_at)
            VALUES (?, ?, ?, ?, 'REJECTED', ?, ?)
        """, (symbol, action, _s(quantity), _s(reference_price), reason, now))
        return {
            "id": cur.lastrowid, "symbol": symbol, "action": action,
            "quantity": _s(quantity), "reference_price": _s(reference_price),
            "fill_price": None, "status": "REJECTED", "reason": reason, "created_at": now,
        }

    @staticmethod
    def _consecutive_losses(db) -> int:
        rows = db.execute(
            "SELECT realized_pnl FROM paper_orders WHERE status = 'CLOSED' ORDER BY id DESC LIMIT 20"
        ).fetchall()
        count = 0
        for row in rows:
            if _d(row["realized_pnl"]) < ZERO:
                count += 1
            else:
                break
        return count

    def open_position(
        self, *, symbol: str, sec_type: str, exchange: str, currency: str,
        direction: Direction, quantity: Decimal, reference_price: Decimal,
        stop_price: Decimal, target_price: Decimal, expiry: str | None = None,
    ) -> dict[str, Any]:
        symbol = symbol.strip().upper()
        if not symbol or len(symbol) > 24:
            raise PaperTradingError("Invalid symbol")
        # A USD cash-equity model cannot safely price FX, futures multipliers,
        # or index products. Those may be researched from IBKR data, but not
        # paper-executed until instrument metadata and currency conversion exist.
        if sec_type.upper() != "STK":
            raise PaperTradingError(
                "The current local paper ledger supports USD stocks only. "
                "FX, futures, indices, and crypto require dedicated sizing, "
                "contract-multiplier, margin, and currency-conversion models."
            )
        if currency.upper() != "USD":
            raise PaperTradingError(
                "The current local paper ledger supports USD-denominated stocks only."
            )
        if any(not x.is_finite() or x <= ZERO for x in (quantity, reference_price, stop_price, target_price)):
            raise PaperTradingError("Quantity and prices must be finite and greater than zero")

        slip = self.slippage_bps / BPS
        fill = reference_price * (ONE + slip if direction is Direction.LONG else ONE - slip)
        intent = TradeIntent(
            instrument=symbol, direction=direction, quantity=quantity,
            entry_price=fill, stop_price=stop_price, target_price=target_price,
        )
        action = direction.value.upper()

        with self._lock, self._connect() as db:
            account, positions, equity, _unrealized, gross, open_risk, day_start, high_water = self._refresh_account_metrics(db)
            if any(row["symbol"] == symbol for row in positions):
                raise PaperTradingError("A position for this symbol is already open; close it before re-entering")
            if equity <= ZERO:
                raise PaperTradingError("Paper account equity is zero or negative")

            decision = self.risk_manager.evaluate(intent, RiskSnapshot(
                equity=equity,
                day_start_equity=day_start,
                high_water_equity=high_water,
                gross_open_notional=gross,
                current_open_risk_fraction=open_risk / equity,
                open_position_count=len(positions),
                consecutive_losses=self._consecutive_losses(db),
            ))
            if not decision.approved:
                return self._reject(db, symbol, action, quantity, reference_price, decision.reasons)

            signed_qty = quantity if direction is Direction.LONG else -quantity
            commission = quantity * fill * (self.commission_bps / BPS)
            cash = _d(account["cash_balance"]) - signed_qty * fill - commission
            if cash < ZERO:
                return self._reject(db, symbol, action, quantity, reference_price,
                                    ("insufficient paper cash; leverage is disabled",))

            now = _now()
            db.execute("""
                INSERT INTO paper_positions
                    (symbol, sec_type, exchange_name, currency, expiry, quantity,
                     average_price, mark_price, stop_price, target_price, opened_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                symbol, sec_type.upper(), exchange, currency.upper(), expiry, _s(signed_qty),
                _s(fill), _s(reference_price), _s(stop_price), _s(target_price), now, now,
            ))
            db.execute("UPDATE paper_account SET cash_balance = ?, updated_at = ? WHERE id = 1", (_s(cash), now))
            cur = db.execute("""
                INSERT INTO paper_orders
                    (symbol, action, quantity, reference_price, fill_price, commission,
                     realized_pnl, status, reason, created_at)
                VALUES (?, ?, ?, ?, ?, ?, '0', 'FILLED', ?, ?)
            """, (
                symbol, action, _s(quantity), _s(reference_price), _s(fill),
                _s(commission), "LOCAL SIMULATION — NOT SENT TO IBKR", now,
            ))
            return {
                "id": cur.lastrowid, "symbol": symbol, "action": action,
                "quantity": _s(quantity), "reference_price": _s(reference_price),
                "fill_price": _s(fill), "commission": _s(commission),
                "status": "FILLED", "reason": "Local paper fill; no broker order was submitted.",
                "created_at": now, "risk_fraction": _s(decision.trade_risk_fraction),
            }

    def close_position(
        self, *, symbol: str, reference_price: Decimal, quantity: Decimal | None = None
    ) -> dict[str, Any]:
        symbol = symbol.strip().upper()
        if not reference_price.is_finite() or reference_price <= ZERO:
            raise PaperTradingError("Reference price must be positive")
        with self._lock, self._connect() as db:
            account, _positions, *_ = self._refresh_account_metrics(db)
            position = db.execute("SELECT * FROM paper_positions WHERE symbol = ?", (symbol,)).fetchone()
            if position is None:
                raise PaperTradingError("No open paper position exists for this symbol")
            old_qty = _d(position["quantity"])
            close_qty = abs(old_qty) if quantity is None else quantity
            if not close_qty.is_finite() or close_qty <= ZERO or close_qty > abs(old_qty):
                raise PaperTradingError("Close quantity must be positive and no greater than the open quantity")

            was_long = old_qty > ZERO
            slip = self.slippage_bps / BPS
            fill = reference_price * (ONE - slip if was_long else ONE + slip)
            signed_order_qty = -close_qty if was_long else close_qty
            average = _d(position["average_price"])
            realized = (fill - average) * close_qty * (ONE if was_long else -ONE)
            commission = close_qty * fill * (self.commission_bps / BPS)
            cash = _d(account["cash_balance"]) - signed_order_qty * fill - commission
            remaining = old_qty + signed_order_qty
            now = _now()

            if remaining == ZERO:
                db.execute("DELETE FROM paper_positions WHERE symbol = ?", (symbol,))
            else:
                db.execute(
                    "UPDATE paper_positions SET quantity = ?, mark_price = ?, updated_at = ? WHERE symbol = ?",
                    (_s(remaining), _s(reference_price), now, symbol),
                )
            db.execute("""
                UPDATE paper_account SET cash_balance = ?, realized_pnl = ?, updated_at = ? WHERE id = 1
            """, (_s(cash), _s(_d(account["realized_pnl"]) + realized), now))
            action = "SELL" if was_long else "BUY"
            cur = db.execute("""
                INSERT INTO paper_orders
                    (symbol, action, quantity, reference_price, fill_price, commission,
                     realized_pnl, status, reason, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'CLOSED', ?, ?)
            """, (
                symbol, action, _s(close_qty), _s(reference_price), _s(fill),
                _s(commission), _s(realized), "Local paper close; no broker order was submitted.", now,
            ))
            return {
                "id": cur.lastrowid, "symbol": symbol, "action": action,
                "quantity": _s(close_qty), "reference_price": _s(reference_price),
                "fill_price": _s(fill), "commission": _s(commission),
                "realized_pnl": _s(realized), "status": "CLOSED",
                "reason": "Local paper close; no broker order was submitted.", "created_at": now,
            }
