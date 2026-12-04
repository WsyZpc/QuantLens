"""Export independently validated EMA, trades, equity and V0.5 risk reference."""

from quantlens_data.cli import execute, parser, setup
from quantlens_data.reporting import verify_reference


def main():
    options = parser(__doc__)
    for key in ("fast-period", "slow-period"):
        options.add_argument("--" + key, type=int)
    for key in ("initial-capital", "fee-rate", "slippage-rate"):
        options.add_argument("--" + key, type=float)
    args = options.parse_args()
    config = setup(args)
    for key in ("fast_period", "slow_period", "initial_capital", "fee_rate", "slippage_rate"):
        value = getattr(args, key)
        if value is not None:
            config["backtest"][key] = value
    config.validate()
    verify_reference(config)


if __name__ == "__main__":
    raise SystemExit(execute(main))
