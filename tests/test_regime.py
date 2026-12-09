import pytest

from bot24.trading.regime import (
    TrendRegime,
    VolatilityRegime,
    classify_regime,
)


def test_detects_uptrend_with_low_volatility() -> None:
    closes = [100.0 + index for index in range(25)]
    result = classify_regime(closes)
    assert result.trend is TrendRegime.UPTREND
    assert result.volatility is VolatilityRegime.LOW


def test_detects_downtrend() -> None:
    closes = [200.0 - (index * 2) for index in range(25)]
    result = classify_regime(closes)
    assert result.trend is TrendRegime.DOWNTREND


def test_short_history_is_unknown() -> None:
    result = classify_regime([100.0, 101.0, 100.5])
    assert result.trend is TrendRegime.UNKNOWN
    assert result.volatility is VolatilityRegime.UNKNOWN


def test_rejects_invalid_prices() -> None:
    with pytest.raises(ValueError):
        classify_regime([100.0, 0.0, 102.0])


def test_rejects_invalid_threshold_order() -> None:
    with pytest.raises(ValueError):
        classify_regime([100.0] * 25, low_volatility_threshold=0.03, high_volatility_threshold=0.02)
