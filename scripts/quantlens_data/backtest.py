"""Deterministic long-only EMA state strategy; signals fill at next bar open."""

from dataclasses import dataclass
import math

import numpy as np

from .errors import NumericError
from .indicators import calc_ema_exact, positive_series

TRADE_HEADER = ["trade_id", "signal_t_event_ms", "signal_available_ms", "execution_time_ms", "side", "open_price", "fill_price", "quantity", "notional", "fee", "cash_before", "cash_after", "position_before", "position_after"]
EQUITY_HEADER = ["t_event_ms", "close", "cash", "position", "equity", "cumulative_fee", "signal"]


@dataclass
class BacktestResult:
    fast: np.ndarray
    slow: np.ndarray
    trades: list
    accounts: list
    pending: dict

    @property
    def equity(self):
        return np.array([r["equity"] for r in self.accounts], dtype=np.float64)


def check_account(cash, position, equity, epsilon):
    if not all(math.isfinite(x) for x in (cash, position, equity)) or cash < -epsilon or position < 0 or equity <= 0:
        raise NumericError(f"Invalid account state: cash={cash}, position={position}, equity={equity}")


def run_backtest(bars, params, *, atol=1e-6, rtol=1e-10):
    close = positive_series(bars["close"], "close")
    opens = positive_series(bars["open"], "open")
    times = np.asarray(bars["t_event_ms"], dtype=np.int64)
    if len(opens) != len(close) or times.shape != close.shape or np.any(np.diff(times) != 3600000):
        raise ValueError("Backtest requires aligned, consecutive hourly bars")
    cash, position, fees = float(params["initial_capital"]), 0.0, 0.0
    fee_rate, slippage = params["fee_rate"], params["slippage_rate"]
    if not math.isfinite(cash) or cash <= 0 or not math.isfinite(fee_rate) or not 0 <= fee_rate < 1 or not math.isfinite(slippage) or not 0 <= slippage < 1:
        raise ValueError("Invalid initial capital, fee or slippage")
    if params.get("execution_mode", "next_bar_open") != "next_bar_open" or params.get("force_close_at_end", False):
        raise ValueError("Only next_bar_open without forced liquidation is supported")
    fast = calc_ema_exact(close, params["fast_period"])
    slow = calc_ema_exact(close, params["slow_period"])
    epsilon = max(1e-8, 1e-12 * cash)
    pending, trades, accounts = None, [], []

    def equal(left, right, name):
        if not math.isclose(left, right, abs_tol=atol, rel_tol=rtol):
            raise NumericError(f"Accounting mismatch {name}: {left} vs {right}")

    for i in range(len(close)):
        # Phase 1: the only place a next open is read for an existing order.
        if pending is not None:
            before_cash, before_position = cash, position
            price = float(opens[i])
            side = pending["side"]
            fill = price * (1.0 + slippage if side == "BUY" else 1.0 - slippage)
            quantity = cash / (fill * (1.0 + fee_rate)) if side == "BUY" else position
            notional = quantity * fill
            fee = notional * fee_rate
            if side == "BUY":
                cash = cash - notional - fee
                position += quantity
                equal(before_cash - cash, notional + fee, "buy cash")
                equal(position - before_position, quantity, "buy position")
            else:
                cash = cash + notional - fee
                position = 0.0
                equal(cash - before_cash, notional - fee, "sell cash")
                equal(before_position - position, quantity, "sell position")
            if abs(cash) <= epsilon:
                cash = 0.0
            execution_time = int(times[i]) - 3599999
            if execution_time < pending["signal_available_ms"] or quantity <= 0:
                raise NumericError("Invalid fill timing or quantity")
            fees += fee
            trades.append(dict(zip(TRADE_HEADER, (len(trades) + 1, pending["signal_t_event_ms"], pending["signal_available_ms"], execution_time, side, price, fill, quantity, notional, fee, before_cash, cash, before_position, position))))
            pending = None
        # Phase 2: close valuation precedes the state signal; equality holds position.
        equity = cash + position * float(close[i])
        check_account(cash, position, equity, epsilon)
        signal = "BUY" if position == 0 and fast[i] > slow[i] else "SELL" if position > 0 and fast[i] < slow[i] else "HOLD"
        accounts.append(dict(zip(EQUITY_HEADER, (int(times[i]), float(close[i]), cash, position, equity, fees, signal))))
        if signal != "HOLD":
            pending = {"side": signal, "signal_t_event_ms": int(times[i]), "signal_available_ms": int(times[i]) + 1}
    return BacktestResult(fast, slow, trades, accounts, pending if pending is not None else {"side": "NONE"})
