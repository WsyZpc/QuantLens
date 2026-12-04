"""EMA recursion frozen for independent C++ comparison."""

import numpy as np


def positive_series(values, name):
    try:
        values = np.asarray(values, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a non-empty 1D finite positive array") from exc
    if values.ndim != 1 or len(values) == 0 or not np.isfinite(values).all() or np.any(values <= 0):
        raise ValueError(f"{name} must be a non-empty 1D finite positive array")
    return values


def calc_ema_exact(prices, period):
    prices = positive_series(prices, "prices")
    if isinstance(period, bool) or not isinstance(period, (int, np.integer)) or period <= 0:
        raise ValueError("period must be a positive integer")
    alpha = 2.0 / (period + 1.0)
    ema = np.empty_like(prices, dtype=np.float64)
    ema[0] = prices[0]
    for i in range(1, len(prices)):
        ema[i] = alpha * prices[i] + (1.0 - alpha) * ema[i - 1]
    if not np.isfinite(ema).all():
        raise ValueError("EMA produced non-finite values")
    return ema
