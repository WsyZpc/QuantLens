from copy import deepcopy

import numpy as np
import pandas as pd
import pytest

from quantlens_data.backtest import check_account, run_backtest
from quantlens_data.errors import NumericError


def bars(opens=(100, 100, 120, 80), close=(100, 110, 90, 90)):
    return pd.DataFrame({"t_event_ms": 1764377999999 + np.arange(len(close)) * 3600000, "open": opens, "close": close})


def test_hand_calculated_next_open_sequence(config):
    params = {**config["backtest"], "initial_capital": 1000, "fee_rate": 0, "slippage_rate": 0}
    result = run_backtest(bars(), params)
    assert [r["signal"] for r in result.accounts] == ["HOLD", "BUY", "SELL", "HOLD"]
    assert [r["side"] for r in result.trades] == ["BUY", "SELL"]
    assert [r["fill_price"] for r in result.trades] == [120, 80]
    assert result.trades[0]["quantity"] == pytest.approx(1000 / 120, abs=1e-12)
    np.testing.assert_allclose(result.equity, [1000, 1000, 750, 1000 * 80 / 120], rtol=0, atol=1e-12)
    assert result.trades[0]["signal_t_event_ms"] == bars().iloc[1]["t_event_ms"]
    assert result.trades[0]["execution_time_ms"] == result.trades[0]["signal_available_ms"]


def test_fees_slippage_and_conservation(config):
    result = run_backtest(bars(), config["backtest"])
    buy, sell = result.trades
    assert buy["fill_price"] == 120 * 1.0001
    assert sell["fill_price"] == 80 * 0.9999
    assert buy["quantity"] == 100000 / (120 * 1.0001 * 1.0004)
    for trade in result.trades:
        assert trade["fee"] == trade["notional"] * 0.0004
        if trade["side"] == "BUY":
            assert trade["cash_before"] - trade["cash_after"] == pytest.approx(trade["notional"] + trade["fee"], abs=1e-8)
            assert trade["position_after"] - trade["position_before"] == trade["quantity"]
        else:
            assert trade["cash_after"] - trade["cash_before"] == pytest.approx(trade["notional"] - trade["fee"], abs=1e-8)
            assert trade["position_before"] - trade["position_after"] == trade["quantity"]
    for account in result.accounts:
        assert account["cash"] >= 0 and account["position"] >= 0
        assert account["equity"] == account["cash"] + account["position"] * account["close"]
    assert result.accounts[-1]["cumulative_fee"] == sum(t["fee"] for t in result.trades)


def test_last_signal_not_filled_and_no_forced_liquidation(config):
    short = bars((100, 100), (100, 110))
    result = run_backtest(short, config["backtest"])
    assert not result.trades
    assert result.pending["side"] == "BUY"
    assert result.accounts[-1]["cash"] == 100000
    result = run_backtest(bars((100, 100, 120, 130), (100, 110, 120, 130)), config["backtest"])
    assert len(result.trades) == 1
    assert result.accounts[-1]["position"] > 0
    assert result.accounts[-1]["equity"] == result.accounts[-1]["position"] * 130


def test_equal_ema_holds_current_state(config):
    result = run_backtest(bars((100, 100, 100), (100, 100, 100)), config["backtest"])
    assert [r["signal"] for r in result.accounts] == ["HOLD"] * 3
    assert not result.trades
    assert all(r["equity"] == 100000 for r in result.accounts)


@pytest.mark.parametrize("cash,position,equity", [(-1, 0, 100), (100, -1, 100), (100, 1, 0), (float("nan"), 0, 100)])
def test_invalid_account_rejected(cash, position, equity):
    with pytest.raises(NumericError):
        check_account(cash, position, equity, 1e-8)


@pytest.mark.parametrize("key,value", [("initial_capital", -1), ("fee_rate", 1), ("slippage_rate", -0.1), ("force_close_at_end", True), ("execution_mode", "same_close")])
def test_invalid_parameters(config, key, value):
    with pytest.raises(ValueError):
        run_backtest(bars(), {**config["backtest"], key: value})
