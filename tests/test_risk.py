from decimal import Decimal

import pytest

from bot24.trading.models import Direction, TradeIntent
from bot24.trading.risk import RiskManager, RiskSnapshot


def make_intent(direction: Direction = Direction.LONG, quantity: str = "10") -> TradeIntent:
    if direction is Direction.LONG:
        stop, target = "99", "105"
    else:
        stop, target = "101", "95"
    return TradeIntent(
        instrument="TEST",
        direction=direction,
        quantity=Decimal(quantity),
        entry_price=Decimal("100"),
        stop_price=Decimal(stop),
        target_price=Decimal(target),
    )


def snapshot(**overrides) -> RiskSnapshot:
    values = {
        "equity": Decimal("10000"),
        "day_start_equity": Decimal("10000"),
        "high_water_equity": Decimal("10000"),
    }
    values.update(overrides)
    return RiskSnapshot(**values)


def test_small_long_is_approved_for_simulation() -> None:
    result = RiskManager().evaluate(make_intent(), snapshot())
    assert result.approved is True
    assert result.reasons == ()
    assert result.trade_risk_fraction == Decimal("0.001")


def test_short_risk_uses_stop_distance() -> None:
    result = RiskManager().evaluate(make_intent(Direction.SHORT), snapshot())
    assert result.approved is True
    assert result.trade_risk_fraction == Decimal("0.001")


def test_oversized_trade_is_rejected() -> None:
    result = RiskManager().evaluate(make_intent(quantity="100"), snapshot())
    assert result.approved is False
    assert "per-trade risk limit exceeded" in result.reasons


def test_daily_loss_lockout_is_applied() -> None:
    result = RiskManager().evaluate(
        make_intent(),
        snapshot(equity=Decimal("9900")),
    )
    assert result.approved is False
    assert "daily loss lockout active" in result.reasons


def test_invalid_long_stop_target_geometry_is_rejected() -> None:
    with pytest.raises(ValueError):
        TradeIntent(
            instrument="TEST",
            direction=Direction.LONG,
            quantity=Decimal("1"),
            entry_price=Decimal("100"),
            stop_price=Decimal("101"),
            target_price=Decimal("105"),
        )
