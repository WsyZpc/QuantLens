from copy import deepcopy
import io
from unittest.mock import Mock
import zipfile

import pytest

from quantlens_data.config import Config, utc_ms
from quantlens_data.errors import ContractError, IntegrityError, MissingInput, SourceError
from quantlens_data.http_client import HttpClient
from quantlens_data.io_utils import csv_bytes, sha256_bytes, sha256_file
from quantlens_data.market import archive_plan, deduplicate, fetch_btc, normalize_klines, rest_backfill, timestamp_ms, verify_zip


def kline(open_time=1764374400000, close_price="100", unit="milliseconds"):
    factor = 1000 if unit == "microseconds" else 1
    return [open_time * factor, "100", "110", "90", close_price, "1", (open_time + 3600000) * factor - 1, "100", "1", "0.5", "50", "0"]


@pytest.mark.parametrize("raw,unit", [(1764374400, "seconds"), (1764374400000, "milliseconds"), (1764374400000000, "microseconds")])
def test_explicit_timestamp_units(raw, unit):
    assert timestamp_ms(raw, unit) == 1764374400000


def test_timestamp_unit_required_and_integer_only():
    with pytest.raises(ContractError):
        timestamp_ms(1764374400000000, "guess")
    with pytest.raises(ContractError):
        timestamp_ms(1764374400.0, "seconds")


def test_close_time_and_unclosed_filter():
    start = 1764374400000
    raw = [kline(start, unit="microseconds"), kline(start + 3600000, unit="microseconds")]
    records = normalize_klines(raw, "microseconds", start, start + 7200000, start + 3600000)
    assert len(records) == 1 and records[0][0] == start + 3599999
    raw[0][6] = raw[0][0]
    with pytest.raises(ContractError):
        normalize_klines(raw, "microseconds", start, start + 7200000, start + 7200000)


def test_duplicate_and_conflict():
    rows = [(2, 1, 2), (1, 1, 2), (2, 1, 2)]
    unique, count = deduplicate(rows)
    assert unique == [(1, 1, 2), (2, 1, 2)] and count == 1
    with pytest.raises(ContractError):
        deduplicate([(1, 1), (1, 2)])


def zip_payload(rows, name="BTCUSDT-1h-2025-11-29.zip"):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(name.removesuffix(".zip") + ".csv", csv_bytes([], rows).lstrip(b"\n"))
    payload = buffer.getvalue()
    return payload, f"{sha256_bytes(payload)}  {name}\n".encode()


def test_zip_checksum_failure():
    payload, checksum = zip_payload([kline()])
    assert len(verify_zip(payload, checksum, "BTCUSDT-1h-2025-11-29.zip")) == 1
    with pytest.raises(IntegrityError):
        verify_zip(payload + b"corrupt", checksum, "BTCUSDT-1h-2025-11-29.zip")


def test_archive_plan_uses_full_months(config):
    plan = list(archive_plan(utc_ms(config["market"]["start_utc"]), utc_ms(config["market"]["end_utc"])))
    assert sum(kind == "monthly" for kind, _, _ in plan) == 11
    assert sum(kind == "daily" for kind, _, _ in plan) == 30


def test_rest_backwards_pagination(config):
    market = deepcopy(config["market"])
    market["start_utc"], market["end_utc"] = "2025-11-29T00:00:00Z", "2025-11-29T03:00:00Z"
    client = Mock()
    start = utc_ms(market["start_utc"])
    client.get_json.side_effect = [[kline(start + 7200000)], [kline(start), kline(start + 3600000)]]
    saved = Mock()
    records = rest_backfill(client, "https://example.test", market, saved)
    assert len(records) == 3
    assert client.get_json.call_args_list[1].args[1]["endTime"] == start + 7200000 - 1


def test_rest_boundary_failure(config):
    client = Mock()
    end = utc_ms(config["market"]["end_utc"])
    client.get_json.return_value = [kline(end)]
    with pytest.raises(ContractError):
        rest_backfill(client, "https://example.test", config["market"], Mock())
    client.get_json.return_value = []
    with pytest.raises(SourceError):
        rest_backfill(client, "https://example.test", config["market"], Mock())


def test_snapshot_rebuild_and_corruption(config_data, tmp_path):
    for section in ("market", "onchain"):
        config_data[section]["end_utc"] = "2025-11-29T03:00:00Z"
    config_data["market"]["expected_rows"] = 3
    config = Config(config_data, root=tmp_path)
    start = utc_ms(config["market"]["start_utc"])
    payload, checksum = zip_payload([kline(start + i * 3600000, unit="microseconds") for i in range(3)])
    client = Mock(offline=False)
    client.get_bytes.side_effect = [checksum, payload]
    fetch_btc(config, client)
    expected = sha256_file(config.output("btc_csv"))
    offline = HttpClient(config["http"], offline=True)
    fetch_btc(config, offline)
    assert sha256_file(config.output("btc_csv")) == expected
    (tmp_path / "data/raw/btc/BTCUSDT-1h-2025-11-29.zip").write_bytes(b"corrupt")
    with pytest.raises(IntegrityError):
        fetch_btc(config, offline)
    assert sha256_file(config.output("btc_csv")) == expected


def test_missing_offline_snapshot(config_data, tmp_path):
    config = Config(config_data, root=tmp_path)
    with pytest.raises(MissingInput):
        fetch_btc(config, HttpClient(config["http"], offline=True))


def test_interrupted_download_preserves_formal_csv(config_data, tmp_path):
    config = Config(config_data, root=tmp_path)
    config.output("btc_csv").parent.mkdir(parents=True, exist_ok=True)
    config.output("btc_csv").write_bytes(b"previous dataset\n")
    client = Mock(offline=False)
    client.get_bytes.side_effect = SourceError("interrupted download")
    with pytest.raises(SourceError):
        fetch_btc(config, client)
    assert config.output("btc_csv").read_bytes() == b"previous dataset\n"
    assert not config.resolve("data/raw/btc/snapshot.json").exists()
