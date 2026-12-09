"""Transparent baseline market-regime measurements.

This labels observed price behaviour; it does not forecast future prices.
Thresholds must be calibrated by instrument and timeframe using walk-forward tests.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from statistics import pstdev
from typing import Sequence


class TrendRegime(str, Enum):
    UPTREND = "uptrend"
    DOWNTREND = "downtrend"
    RANGE = "range"
    UNKNOWN = "unknown"


class VolatilityRegime(str, Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class RegimeReading:
    trend: TrendRegime
    volatility: VolatilityRegime
    net_change: float | None
    realized_volatility_per_bar: float | None
    observations: int


def classify_regime(
    closes: Sequence[float],
    *,
    trend_threshold: float = 0.03,
    high_volatility_threshold: float = 0.02,
    low_volatility_threshold: float = 0.002,
    minimum_points: int = 20,
) -> RegimeReading:
    """Classify a chronological sequence of close prices.

    Returns UNKNOWN for short histories. A caller must supply one consistent
    timeframe and clean, adjusted data for the instrument being evaluated.
    """
    thresholds = (
        trend_threshold,
        high_volatility_threshold,
        low_volatility_threshold,
    )
    if any(not math.isfinite(value) or value <= 0 for value in thresholds):
        raise ValueError("regime thresholds must be finite and positive")
    if low_volatility_threshold >= high_volatility_threshold:
        raise ValueError("low volatility threshold must be below high threshold")
    if minimum_points < 3:
        raise ValueError("minimum_points must be at least 3")

    values = [float(value) for value in closes]
    if any(not math.isfinite(value) or value <= 0 for value in values):
        raise ValueError("close prices must be finite and positive")
    if len(values) < minimum_points:
        return RegimeReading(
            trend=TrendRegime.UNKNOWN,
            volatility=VolatilityRegime.UNKNOWN,
            net_change=None,
            realized_volatility_per_bar=None,
            observations=len(values),
        )

    returns = [
        (current / previous) - 1.0
        for previous, current in zip(values, values[1:])
    ]
    net_change = (values[-1] / values[0]) - 1.0
    realized_volatility = pstdev(returns)

    if net_change >= trend_threshold:
        trend = TrendRegime.UPTREND
    elif net_change <= -trend_threshold:
        trend = TrendRegime.DOWNTREND
    else:
        trend = TrendRegime.RANGE

    if realized_volatility >= high_volatility_threshold:
        volatility = VolatilityRegime.HIGH
    elif realized_volatility <= low_volatility_threshold:
        volatility = VolatilityRegime.LOW
    else:
        volatility = VolatilityRegime.NORMAL

    return RegimeReading(
        trend=trend,
        volatility=volatility,
        net_change=net_change,
        realized_volatility_per_bar=realized_volatility,
        observations=len(values),
    )
