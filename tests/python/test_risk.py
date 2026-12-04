import math

import numpy as np
import pytest

from quantlens_data.risk import calc_risk_truth


def test_hand_answer_sample_standard_deviation():
    result = calc_risk_truth([100, 110, 99, 99, 108.9])
    std = math.sqrt(11 / 1200)
    assert result["total_return"] == pytest.approx(0.089, abs=1e-12)
    assert result["max_drawdown"] == pytest.approx(0.1, abs=1e-12)
    assert result["volatility"] == pytest.approx(std, abs=1e-12)
    assert result["sharpe"] == pytest.approx(0.025 / std * math.sqrt(252), abs=1e-12)
    assert result["sharpe_hourly_annualized"] == pytest.approx(0.025 / std * math.sqrt(8760), abs=1e-12)


@pytest.mark.parametrize("values", [[100], [100, 100], [100, 100, 100], [100, 110]])
def test_short_and_zero_variance(values):
    result = calc_risk_truth(values)
    assert result["volatility"] == 0
    assert result["sharpe"] == 0
    assert all(math.isfinite(value) for value in result.values())


def test_known_peak_and_valley():
    result = calc_risk_truth([100, 150, 75, 120])
    assert result["max_drawdown"] == 0.5
    assert result["total_return"] == 0.2
    assert calc_risk_truth([100, 110, 130])["max_drawdown"] == 0


@pytest.mark.parametrize("values", [[], [[100]], [0], [-1], [float("nan")], [float("inf")]])
def test_invalid_risk_input(values):
    with pytest.raises(ValueError):
        calc_risk_truth(values)
