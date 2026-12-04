import numpy as np
import pytest

from quantlens_data.indicators import calc_ema_exact


def test_five_point_hand_answer():
    actual = calc_ema_exact([100, 110, 90, 90, 100], 3)
    np.testing.assert_allclose(actual, [100, 105, 97.5, 93.75, 96.875], atol=1e-12, rtol=0)
    assert actual.dtype == np.float64


@pytest.mark.parametrize("prices,period,expected", [([7, 7, 7], 12, [7, 7, 7]), ([9], 26, [9]), ([1, 2, 4], 1, [1, 2, 4])])
def test_ema_edge_cases(prices, period, expected):
    np.testing.assert_array_equal(calc_ema_exact(prices, period), expected)


@pytest.mark.parametrize("prices,period", [([], 3), ([[1, 2]], 3), ([0, 1], 3), ([-1, 2], 3), ([1, np.nan], 3), ([np.inf], 3), ([1], 0), ([1], -1), ([1], True), ([1], 1.5)])
def test_invalid_ema_inputs(prices, period):
    with pytest.raises(ValueError):
        calc_ema_exact(prices, period)


def test_ema_is_deterministic_and_prefix_causal():
    prices = np.array([100, 110, 90, 90, 100, 150, 70], dtype=np.float64)
    full = calc_ema_exact(prices, 3)
    np.testing.assert_array_equal(full, calc_ema_exact(prices, 3))
    for stop in (1, 3, 5):
        np.testing.assert_array_equal(full[:stop], calc_ema_exact(prices[:stop], 3))
