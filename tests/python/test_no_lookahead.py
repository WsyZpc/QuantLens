import numpy as np
import pytest

from quantlens_data.backtest import run_backtest
from quantlens_data.onchain import label_visible
from quantlens_data.validation import is_event_visible, validate_csv


def test_visibility_boundaries():
    assert not is_event_visible(12000, 11999)
    assert is_event_visible(12000, 12000)
    assert is_event_visible(12000, 12001)


def test_unverified_current_labels_never_become_historical_factors():
    item = {"observed_at_utc": "2026-12-04T00:00:00Z", "valid_from_utc": "2026-12-04T00:00:00Z"}
    assert not label_visible(item, 1764374400000)
    assert not label_visible(item, 1893456000000)
    assert not label_visible(item, 1764374400000, historical_availability_verified=True)


@pytest.mark.parametrize("fraction", [0.25, 0.5, 0.75])
def test_future_price_perturbation_and_prefix(config, fraction):
    frame, _ = validate_csv(config.output("btc_csv"), "btc", config)
    stop = int(len(frame) * fraction)
    baseline = run_backtest(frame, config["backtest"])
    future = frame.copy()
    for field in ("open", "high", "low", "close", "volume"):
        future.loc[stop:, field] *= 3.25
    changed = run_backtest(future, config["backtest"])
    prefix = run_backtest(frame.iloc[:stop], config["backtest"])
    for other in (changed, prefix):
        np.testing.assert_array_equal(baseline.fast[:stop], other.fast[:stop])
        np.testing.assert_array_equal(baseline.slow[:stop], other.slow[:stop])
        assert baseline.accounts[:stop] == other.accounts[:stop]
        # A fill at bar[stop] lies outside the preserved historical prefix.
        boundary_open = int(frame.iloc[stop]["t_event_ms"]) - 3599999
        expected = [t for t in baseline.trades if t["execution_time_ms"] < boundary_open]
        actual = [t for t in other.trades if t["execution_time_ms"] < boundary_open]
        assert expected == actual
