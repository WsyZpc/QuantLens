"""W1 compatibility metrics and separately named hourly research metrics."""

import numpy as np

from .indicators import positive_series


def calc_risk_truth(equity):
    equity = positive_series(equity, "equity")
    returns = np.diff(equity) / equity[:-1]
    volatility = float(np.std(returns, ddof=1)) if len(returns) > 1 else 0.0
    mean = float(np.mean(returns)) if len(returns) else 0.0
    result = {
        "total_return": float((equity[-1] - equity[0]) / equity[0]),
        "max_drawdown": float(np.max((np.maximum.accumulate(equity) - equity) / np.maximum.accumulate(equity))),
        "volatility": volatility,
        "sharpe": float(mean / volatility * np.sqrt(252)) if volatility > 1e-12 else 0.0,
        "sharpe_hourly_annualized": float(mean / volatility * np.sqrt(8760)) if volatility > 1e-12 else 0.0,
        "volatility_hourly_annualized": float(volatility * np.sqrt(8760)),
    }
    if not np.isfinite(list(result.values())).all():
        raise ValueError("Risk calculation produced non-finite values")
    return result
