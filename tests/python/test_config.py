from copy import deepcopy

import pytest

from quantlens_data.config import Config, load_config, utc_ms
from quantlens_data.errors import ConfigError


def test_default_config_and_root_paths(config):
    assert config["market"]["expected_rows"] == 8760
    assert config.output("btc_csv") == config.root / "data/BTC-USDT_1H.csv"
    assert utc_ms("2025-11-29T00:00:00Z") == 1764374400000


@pytest.mark.parametrize("section,key,value", [
    ("backtest", "fast_period", True), ("backtest", "initial_capital", -1),
    ("backtest", "slippage_rate", 1), ("backtest", "fee_rate", float("nan")),
    ("market", "expected_rows", 1), ("market", "timestamp_field", "open_time"),
    ("onchain", "chain_id", 2), ("onchain", "target_rows", 6000),
    ("http", "max_attempts", 0), ("http", "minimum_request_interval_seconds", 0),
    ("http", "read_timeout_seconds", 0), ("http", "maximum_retry_after_seconds", 61),
    ("risk", "ddof", 0), ("paths", "btc_csv", "../outside.csv"),
])
def test_invalid_config(config_data, section, key, value):
    config_data[section][key] = value
    with pytest.raises(ConfigError):
        Config(config_data)


def test_missing_config_field(config_data):
    del config_data["market"]["symbol"]
    with pytest.raises(ConfigError):
        Config(config_data)


@pytest.mark.parametrize("date", ["2025-01-01", "not-a-date", "2025-01-01T00:00:00+08:00"])
def test_utc_boundary_rejects_non_utc(date):
    with pytest.raises(ConfigError):
        utc_ms(date)
