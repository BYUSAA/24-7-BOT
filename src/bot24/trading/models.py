"""Validated trading-domain models used by research and paper trading."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum


class Direction(str, Enum):
    LONG = "long"
    SHORT = "short"


@dataclass(frozen=True, slots=True)
class TradeIntent:
    instrument: str
    direction: Direction
    quantity: Decimal
    entry_price: Decimal
    stop_price: Decimal
    target_price: Decimal

    def __post_init__(self) -> None:
        if not self.instrument.strip():
            raise ValueError("instrument must not be empty")
        for name in ("quantity", "entry_price", "stop_price", "target_price"):
            value = getattr(self, name)
            if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
                raise ValueError(f"{name} must be a finite positive Decimal")

        if self.direction is Direction.LONG:
            valid_geometry = self.stop_price < self.entry_price < self.target_price
        else:
            valid_geometry = self.target_price < self.entry_price < self.stop_price
        if not valid_geometry:
            raise ValueError("stop/target prices do not match trade direction")

    @property
    def risk_amount(self) -> Decimal:
        return abs(self.entry_price - self.stop_price) * self.quantity

    @property
    def notional_value(self) -> Decimal:
        return self.entry_price * self.quantity
