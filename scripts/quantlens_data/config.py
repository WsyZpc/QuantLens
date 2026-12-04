"""Repository-relative configuration with explicit type and semantic checks."""

from copy import deepcopy
from datetime import datetime
from pathlib import Path
import math
import tomllib

from .errors import ConfigError

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = "scripts/config/w1.toml"


def utc_ms(value):
    try:
        if not isinstance(value, str) or not value.endswith("Z"):
            raise ValueError("UTC strings must end with Z")
        date = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return int(date.timestamp() * 1000)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ConfigError(f"Invalid UTC boundary: {value!r}") from exc


class Config:
    def __init__(self, data, root=ROOT, path=DEFAULT_CONFIG):
        self.data = deepcopy(data)
        self.root = Path(root).resolve()
        self.path = self.resolve(path)
        self.validate()

    def __getitem__(self, name):
        return self.data[name]

    def resolve(self, value):
        path = (self.root / value).resolve()
        if not path.is_relative_to(self.root):
            raise ConfigError(f"Path outside repository: {value}")
        return path

    def output(self, name):
        return self.resolve(self["paths"][name])

    def validate(self):
        def field(section, key, kind):
            try:
                value = self.data[section][key]
            except (KeyError, TypeError) as exc:
                raise ConfigError(f"Missing {section}.{key}") from exc
            if isinstance(value, bool) and kind is not bool:
                raise ConfigError(f"Invalid type for {section}.{key}")
            if not isinstance(value, kind):
                raise ConfigError(f"Invalid type for {section}.{key}: {value!r}")
            if isinstance(value, (int, float)) and not math.isfinite(value):
                raise ConfigError(f"Non-finite {section}.{key}")
            return value

        types = {
            "project": {k: str for k in ("name", "phase", "schema_version", "dataset_version", "timezone")},
            "market": {**{k: str for k in ("exchange", "market_type", "symbol", "interval", "start_utc", "end_utc", "timestamp_field")}, "expected_rows": int, "interval_ms": int, "sources": dict},
            "onchain": {**{k: str for k in ("network", "asset", "min_value_eth", "start_utc", "end_utc", "label_policy", "sample_type", "availability_mode")}, **{k: int for k in ("chain_id", "target_rows", "minimum_rows", "maximum_rows", "confirmation_delay_ms", "max_scan_blocks")}, "sources": dict},
            "http": {"max_attempts": int, **{k: (int, float) for k in ("connect_timeout_seconds", "read_timeout_seconds", "retry_base_seconds", "minimum_request_interval_seconds", "maximum_retry_after_seconds")}},
            "backtest": {**{k: int for k in ("fast_period", "slow_period", "warmup_bars")}, **{k: (int, float) for k in ("initial_capital", "fee_rate", "slippage_rate")}, **{k: str for k in ("execution_mode", "position_mode", "signal_mode", "numeric_type", "fee_currency")}, "force_close_at_end": bool},
            "risk": {"ddof": int, **{k: (int, float) for k in ("sharpe_annualization_factor", "hourly_annualization_factor", "risk_free_rate", "minimum_volatility")}},
            "validation": {"onchain_audit_sample_size": int, **{k: (int, float) for k in ("ema_atol", "ema_rtol", "equity_atol", "equity_rtol", "risk_atol", "risk_rtol")}},
            "paths": {k: str for k in ("btc_csv", "eth_csv", "truth_json", "ema_csv", "trades_csv", "equity_csv", "quality_report", "manifest", "eth_metadata")},
        }
        for section, fields in types.items():
            for key, kind in fields.items():
                field(section, key, kind)
        exact = {
            "project": {"timezone": "UTC"},
            "market": {"exchange": "binance", "market_type": "spot", "symbol": "BTCUSDT", "interval": "1h", "interval_ms": 3600000, "timestamp_field": "close_time"},
            "onchain": {"chain_id": 1, "network": "ethereum_mainnet", "asset": "ETH", "min_value_eth": "10.0", "confirmation_delay_ms": 12000, "label_policy": "recipient_first", "sample_type": "stratified_temporal", "availability_mode": "simulated", "minimum_rows": 2000, "maximum_rows": 5000},
            "backtest": {"execution_mode": "next_bar_open", "position_mode": "long_only_full_allocation", "signal_mode": "ema_state", "warmup_bars": 0, "force_close_at_end": False, "numeric_type": "float64", "fee_currency": "USDT"},
            "risk": {"ddof": 1, "sharpe_annualization_factor": 252, "hourly_annualization_factor": 8760, "risk_free_rate": 0.0, "minimum_volatility": 1e-12},
            "validation": {"onchain_audit_sample_size": 20},
        }
        for section, fields in exact.items():
            for key, expected in fields.items():
                if self[section][key] != expected:
                    raise ConfigError(f"{section}.{key} must be {expected!r}")
        for section in ("market", "onchain"):
            start, end = [utc_ms(self[section][key]) for key in ("start_utc", "end_utc")]
            if start >= end or start % 3600000 or end % 3600000:
                raise ConfigError(f"Invalid {section} time range")
        if any(self["market"][k] != self["onchain"][k] for k in ("start_utc", "end_utc")):
            raise ConfigError("BTC and ETH boundaries must match")
        market = self["market"]
        if (utc_ms(market["end_utc"]) - utc_ms(market["start_utc"])) != market["expected_rows"] * 3600000:
            raise ConfigError("expected_rows does not match hourly range")
        bt = self["backtest"]
        if not 0 < bt["fast_period"] < bt["slow_period"] or bt["initial_capital"] <= 0:
            raise ConfigError("Require 0 < fast < slow and positive capital")
        if not 0 <= bt["fee_rate"] < 1 or not 0 <= bt["slippage_rate"] < 1:
            raise ConfigError("Fee/slippage must be in [0, 1)")
        if not 2000 <= self["onchain"]["target_rows"] <= 5000 or not 0 < self["onchain"]["max_scan_blocks"] <= 10000:
            raise ConfigError("Invalid onchain scan limits")
        if type(self["onchain"].get("sampling_windows")) is not int or self["onchain"]["sampling_windows"] not in (12, 24):
            raise ConfigError("onchain.sampling_windows must be 12 or 24")
        for section in ("http", "validation"):
            if any(value < 0 for value in self[section].values()):
                raise ConfigError(f"Negative {section} setting")
        if not 1 <= self["http"]["max_attempts"] <= 4 or self["http"]["minimum_request_interval_seconds"] < 0.2:
            raise ConfigError("Invalid HTTP limits")
        if any(self["http"][key] <= 0 for key in ("connect_timeout_seconds", "read_timeout_seconds", "retry_base_seconds")) or not 0 < self["http"]["maximum_retry_after_seconds"] <= 60:
            raise ConfigError("HTTP timeouts/backoff must be positive; maximum Retry-After <= 60")
        if self["market"]["expected_rows"] <= 0:
            raise ConfigError("Market dataset cannot be empty")
        for section, urls, ints in (("market", ("archive_base_url", "rest_primary", "rest_secondary"), ("rest_limit",)), ("onchain", ("rpc_primary", "rpc_secondary"), ("rpc_batch_size",))):
            source = self[section]["sources"]
            if any(not isinstance(source.get(k), str) or not source[k].startswith("https://") for k in urls):
                raise ConfigError(f"{section} sources must be HTTPS URLs")
            if any(type(source.get(k)) is not int or source[k] <= 0 for k in ints):
                raise ConfigError(f"Invalid {section} batch setting")
        if self["market"]["sources"]["rest_limit"] != 1000 or self["onchain"]["sources"]["rpc_batch_size"] > 20:
            raise ConfigError("Invalid REST/RPC batch limit")
        paths = [self.resolve(value) for value in self["paths"].values()]
        if len(set(paths)) != len(paths):
            raise ConfigError("Output paths must be distinct")


def load_config(path=DEFAULT_CONFIG, root=ROOT):
    try:
        config_path = (Path(root) / path).resolve()
        with config_path.open("rb") as stream:
            return Config(tomllib.load(stream), root, config_path)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"Cannot load config {path}: {exc}") from exc
