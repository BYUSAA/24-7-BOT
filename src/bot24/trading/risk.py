"""Deterministic pre-trade risk checks. No order execution is performed here."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from bot24.trading.models import TradeIntent

ZERO = Decimal("0")
ONE = Decimal("1")


@dataclass(frozen=True, slots=True)
class RiskLimits:
    # Conservative defaults for simulation only; review per market and venue.
    max_risk_per_trade_fraction: Decimal = Decimal("0.0025")
    max_total_open_risk_fraction: Decimal = Decimal("0.01")
    max_daily_loss_fraction: Decimal = Decimal("0.01")
    max_drawdown_fraction: Decimal = Decimal("0.05")
    max_gross_leverage: Decimal = Decimal("1.0")
    max_open_positions: int = 3
    max_consecutive_losses: int = 4

    def __post_init__(self) -> None:
        fractions = (
            self.max_risk_per_trade_fraction,
            self.max_total_open_risk_fraction,
            self.max_daily_loss_fraction,
            self.max_drawdown_fraction,
            self.max_gross_leverage,
        )
        if any(not value.is_finite() or value <= ZERO for value in fractions):
            raise ValueError("risk limits must be finite and greater than zero")
        if self.max_risk_per_trade_fraction > ONE:
            raise ValueError("per-trade risk fraction cannot exceed 1")
        if self.max_total_open_risk_fraction > ONE:
            raise ValueError("total open risk fraction cannot exceed 1")
        if self.max_open_positions < 1 or self.max_consecutive_losses < 1:
            raise ValueError("position and loss-streak limits must be positive")


@dataclass(frozen=True, slots=True)
class RiskSnapshot:
    equity: Decimal
    day_start_equity: Decimal
    high_water_equity: Decimal
    gross_open_notional: Decimal = ZERO
    current_open_risk_fraction: Decimal = ZERO
    open_position_count: int = 0
    consecutive_losses: int = 0


@dataclass(frozen=True, slots=True)
class RiskDecision:
    approved: bool
    reasons: tuple[str, ...]
    trade_risk_fraction: Decimal
    projected_gross_leverage: Decimal


class RiskManager:
    def __init__(self, limits: RiskLimits | None = None) -> None:
        self.limits = limits or RiskLimits()

    def evaluate(self, intent: TradeIntent, snapshot: RiskSnapshot) -> RiskDecision:
        reasons: list[str] = []
        positive_values = (
            snapshot.equity,
            snapshot.day_start_equity,
            snapshot.high_water_equity,
        )
        if any(not value.is_finite() or value <= ZERO for value in positive_values):
            raise ValueError("equity reference values must be finite and positive")
        if snapshot.gross_open_notional < ZERO or snapshot.current_open_risk_fraction < ZERO:
            raise ValueError("open exposure values cannot be negative")
        if snapshot.open_position_count < 0 or snapshot.consecutive_losses < 0:
            raise ValueError("position and loss counts cannot be negative")

        trade_risk_fraction = intent.risk_amount / snapshot.equity
        projected_leverage = (
            snapshot.gross_open_notional + intent.notional_value
        ) / snapshot.equity

        daily_loss_fraction = max(
            ZERO,
            (snapshot.day_start_equity - snapshot.equity) / snapshot.day_start_equity,
        )
        drawdown_fraction = max(
            ZERO,
            (snapshot.high_water_equity - snapshot.equity) / snapshot.high_water_equity,
        )

        limits = self.limits
        if trade_risk_fraction > limits.max_risk_per_trade_fraction:
            reasons.append("per-trade risk limit exceeded")
        if snapshot.current_open_risk_fraction + trade_risk_fraction > limits.max_total_open_risk_fraction:
            reasons.append("aggregate open-risk limit exceeded")
        if daily_loss_fraction >= limits.max_daily_loss_fraction:
            reasons.append("daily loss lockout active")
        if drawdown_fraction >= limits.max_drawdown_fraction:
            reasons.append("portfolio drawdown lockout active")
        if snapshot.open_position_count >= limits.max_open_positions:
            reasons.append("maximum open positions reached")
        if snapshot.consecutive_losses >= limits.max_consecutive_losses:
            reasons.append("consecutive-loss lockout active")
        if projected_leverage > limits.max_gross_leverage:
            reasons.append("gross leverage limit exceeded")

        return RiskDecision(
            approved=not reasons,
            reasons=tuple(reasons),
            trade_risk_fraction=trade_risk_fraction,
            projected_gross_leverage=projected_leverage,
        )
