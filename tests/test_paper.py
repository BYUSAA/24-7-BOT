from decimal import Decimal

from bot24.trading.models import Direction
from bot24.trading.paper import PaperBroker


def make_broker(tmp_path):
    broker = PaperBroker(
        tmp_path / "portfolio.db",
        starting_cash=Decimal("100.00"),
        slippage_bps=Decimal("5"),
        commission_bps=Decimal("1"),
    )
    broker.initialize()
    return broker


def open_long(broker, symbol="TEST", expiry=None):
    return broker.open_position(
        symbol=symbol,
        sec_type="STK",
        exchange="SMART",
        currency="USD",
        direction=Direction.LONG,
        quantity=Decimal("1"),
        reference_price=Decimal("10"),
        stop_price=Decimal("9.90"),
        target_price=Decimal("10.20"),
        expiry=expiry,
    )


def test_account_starts_with_configured_one_hundred_dollars(tmp_path):
    broker = make_broker(tmp_path)
    account = broker.account_state()

    assert account["starting_cash"] == "100.00"
    assert account["cash"] == "100.00"
    assert account["equity"] == "100.00"
    assert account["open_positions"] == 0
    assert account["live_trading"] is False
    assert account["broker_orders_enabled"] is False


def test_long_entry_and_close_are_recorded_locally(tmp_path):
    broker = make_broker(tmp_path)
    opened = open_long(broker)

    assert opened["status"] == "FILLED"
    assert Decimal(opened["fill_price"]) > Decimal("10")
    assert "no broker order" in opened["reason"].lower()
    assert len(broker.positions()) == 1

    closed = broker.close_position(symbol="TEST", reference_price=Decimal("11"))
    assert closed["status"] == "CLOSED"
    assert Decimal(closed["realized_pnl"]) > 0
    assert broker.positions() == []
    assert len(broker.orders()) == 2
    assert Decimal(broker.account_state()["cash"]) > Decimal("100")


def test_short_entry_is_simulated_and_has_signed_quantity(tmp_path):
    broker = make_broker(tmp_path)
    result = broker.open_position(
        symbol="TEST",
        sec_type="STK",
        exchange="SMART",
        currency="USD",
        direction=Direction.SHORT,
        quantity=Decimal("1"),
        reference_price=Decimal("10"),
        stop_price=Decimal("10.10"),
        target_price=Decimal("9.80"),
    )

    assert result["status"] == "FILLED"
    assert broker.positions()[0]["direction"] == "short"
    assert Decimal(broker.positions()[0]["signed_quantity"]) < 0


def test_risk_guard_rejects_oversized_trade(tmp_path):
    broker = make_broker(tmp_path)
    result = broker.open_position(
        symbol="TEST",
        sec_type="STK",
        exchange="SMART",
        currency="USD",
        direction=Direction.LONG,
        quantity=Decimal("5"),
        reference_price=Decimal("10"),
        stop_price=Decimal("9.90"),
        target_price=Decimal("10.20"),
    )

    assert result["status"] == "REJECTED"
    assert "per-trade risk limit exceeded" in result["reason"]
    assert broker.positions() == []


def test_additional_entry_for_same_symbol_is_blocked(tmp_path):
    broker = make_broker(tmp_path)
    open_long(broker)

    try:
        open_long(broker)
    except ValueError as exc:
        assert "already open" in str(exc)
    else:
        raise AssertionError("duplicate position was not rejected")


def test_invalid_directional_stop_geometry_is_rejected(tmp_path):
    broker = make_broker(tmp_path)
    try:
        broker.open_position(
            symbol="TEST",
            sec_type="STK",
            exchange="SMART",
            currency="USD",
            direction=Direction.LONG,
            quantity=Decimal("1"),
            reference_price=Decimal("10"),
            stop_price=Decimal("10.10"),
            target_price=Decimal("10.20"),
        )
    except ValueError as exc:
        assert "stop/target" in str(exc)
    else:
        raise AssertionError("invalid stop geometry was not rejected")


def test_fetched_mark_triggers_local_stop_loss(tmp_path):
    broker = make_broker(tmp_path)
    open_long(broker)

    exit_result = broker.update_mark("TEST", Decimal("9.80"))

    assert exit_result is not None
    assert exit_result["trigger"] == "stop_loss"
    assert exit_result["status"] == "CLOSED"
    assert broker.positions() == []


def test_fetched_mark_triggers_local_take_profit(tmp_path):
    broker = make_broker(tmp_path)
    open_long(broker)

    exit_result = broker.update_mark("TEST", Decimal("10.30"))

    assert exit_result is not None
    assert exit_result["trigger"] == "take_profit"
    assert exit_result["status"] == "CLOSED"
    assert broker.positions() == []


def test_non_stock_asset_classes_are_blocked_from_local_paper_execution(tmp_path):
    broker = make_broker(tmp_path)
    for sec_type, symbol, currency in (
        ("CASH", "EUR.USD", "USD"),
        ("FUT", "ES", "USD"),
        ("IND", "SPX", "USD"),
    ):
        try:
            broker.open_position(
                symbol=symbol,
                sec_type=sec_type,
                exchange="SMART",
                currency=currency,
                direction=Direction.LONG,
                quantity=Decimal("1"),
                reference_price=Decimal("10"),
                stop_price=Decimal("9"),
                target_price=Decimal("11"),
            )
        except ValueError as exc:
            assert "supports USD stocks only" in str(exc)
        else:
            raise AssertionError(f"{sec_type} paper execution was not blocked")


def test_non_usd_stock_is_blocked_from_local_paper_execution(tmp_path):
    broker = make_broker(tmp_path)
    try:
        broker.open_position(
            symbol="VOD",
            sec_type="STK",
            exchange="LSE",
            currency="GBP",
            direction=Direction.LONG,
            quantity=Decimal("1"),
            reference_price=Decimal("10"),
            stop_price=Decimal("9"),
            target_price=Decimal("11"),
        )
    except ValueError as exc:
        assert "USD-denominated" in str(exc)
    else:
        raise AssertionError("Non-USD stock paper execution was not blocked")
