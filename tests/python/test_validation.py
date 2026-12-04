from copy import deepcopy

import pytest

from fixtures.eth_cases import block, receipt
from quantlens_data.config import Config
from quantlens_data.io_utils import csv_bytes
from quantlens_data.onchain import canonical_transfer
from quantlens_data.validation import BTC_HEADER, ETH_HEADER, ValidationFailure, read_strict_csv, validate_csv


@pytest.mark.parametrize("data", [b"", b"\xef\xbb\xbfx,y\n1,2\n", b"x,y\n1,\xff\n", b"x,y\r\n1,2\r\n", b"x,y\n1,2", b"y,x\n1,2\n", b"x\n1\n", b"index,x,y\n0,1,2\n", b"x,y\n\n", b"x,y\n1,\n", b"x,y\n1, 2\n", b"x,y\n1,NaN\n", b"x,y\n1,Infinity\n", b"x,y\n1,null\n", b"x,y\n1,None\n", b"x,y\n1,2,3\n"])
def test_strict_file_and_schema_rejection(tmp_path, data):
    path = tmp_path / "bad.csv"
    path.write_bytes(data)
    with pytest.raises(ValidationFailure) as error:
        read_strict_csv(path, ["x", "y"])
    assert error.value.issues
    assert all({"line", "field", "actual", "expected"} <= set(issue) for issue in error.value.issues)


def small_config(data, root):
    for section in ("market", "onchain"):
        data[section]["end_utc"] = "2025-11-29T03:00:00Z"
    data["market"]["expected_rows"] = 3
    return Config(data, root=root)


def btc_rows():
    return [[1764377999999 + i * 3600000, 100, 110, 90, 101, 2] for i in range(3)]


@pytest.mark.parametrize("mutation", ["unordered", "gap", "duplicate", "open_time", "seconds", "bad_high", "bad_low", "negative_price", "negative_volume", "nan", "inf", "underscore"])
def test_btc_value_time_rejection(config_data, tmp_path, mutation):
    config = small_config(config_data, tmp_path)
    rows = btc_rows()
    if mutation == "unordered":
        rows.reverse()
    elif mutation == "gap":
        rows[1][0] += 3600000
    elif mutation == "duplicate":
        rows[1] = rows[0][:]
    elif mutation == "open_time":
        rows[0][0] -= 3599999
    elif mutation == "seconds":
        rows[0][0] //= 1000
    elif mutation == "bad_high":
        rows[1][2] = 100
    elif mutation == "bad_low":
        rows[1][3] = 102
    elif mutation == "negative_price":
        rows[1][1] = -1
    elif mutation == "negative_volume":
        rows[1][5] = -1
    else:
        rows[1][1] = {"nan": "NaN", "inf": "1e9999", "underscore": "1_00"}[mutation]
    path = tmp_path / "invalid.csv"
    path.write_bytes(csv_bytes(BTC_HEADER, rows))
    with pytest.raises(ValidationFailure):
        validate_csv(path, "btc", config)


def eth_rows():
    b = block(count=2000)
    return [[r[key] for key in ETH_HEADER] for r in sorted((canonical_transfer(b, tx, receipt(tx), {}) for tx in b["transactions"]), key=lambda r: r["tx_hash"])]


def test_eth_same_block_timestamps_accepted(config, tmp_path):
    path = tmp_path / "valid.csv"
    path.write_bytes(csv_bytes(ETH_HEADER, eth_rows()))
    frame, report = validate_csv(path, "eth", config)
    assert len(frame) == 2000
    assert frame["t_event_ms"].nunique() == 1
    assert report["status"] == "PASS"


@pytest.mark.parametrize("field,value", [("tx_hash", "0xBAD"), ("from_addr", "0x" + "A" * 40), ("to_addr", "0x1"), ("block_num", -1), ("t_event_ms", 1764374400), ("t_avail_ms", 1795910388001), ("value_eth", "9.999999999999999999"), ("value_eth", "1e999"), ("value_eth", "nan"), ("label", "guessed_exchange")])
def test_eth_contract_rejection(config, tmp_path, field, value):
    rows = eth_rows()
    rows[0][ETH_HEADER.index(field)] = value
    path = tmp_path / "bad.csv"
    path.write_bytes(csv_bytes(ETH_HEADER, rows))
    with pytest.raises(ValidationFailure):
        validate_csv(path, "eth", config)


def test_eth_duplicate_and_missing_rows(config, tmp_path):
    path = tmp_path / "bad.csv"
    rows = eth_rows()
    rows[1] = rows[0][:]
    path.write_bytes(csv_bytes(ETH_HEADER, rows))
    with pytest.raises(ValidationFailure):
        validate_csv(path, "eth", config)
    path.write_bytes(csv_bytes(ETH_HEADER, rows[:1999]))
    with pytest.raises(ValidationFailure):
        validate_csv(path, "eth", config)
