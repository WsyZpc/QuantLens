"""Independent acceptance checks on the actual deliverables (no network)."""

import csv
import io
import json
import re

import numpy as np
import pandas as pd
import pytest


@pytest.mark.parametrize("key,header", [("btc_csv", "t_event_ms,open,high,low,close,volume"), ("eth_csv", "tx_hash,block_num,t_event_ms,t_avail_ms,from_addr,to_addr,value_eth,label")])
def test_formal_bytes_and_header(config, key, header):
    raw = config.output(key).read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in raw and raw.endswith(b"\n")
    lines = raw.decode("utf-8").splitlines()
    assert lines[0] == header
    assert all(line for line in lines)
    for row in csv.reader(io.StringIO(raw.decode("utf-8"))):
        assert all(cell and cell == cell.strip() for cell in row)


def test_actual_btc_year(config):
    frame = pd.read_csv(config.output("btc_csv"))
    assert frame.shape == (8760, 6)
    assert frame["t_event_ms"].dtype == np.int64
    assert np.isfinite(frame.to_numpy()).all()
    assert frame["t_event_ms"].is_unique
    assert np.all(np.diff(frame["t_event_ms"]) == 3600000)
    assert frame["t_event_ms"].iloc[0] == 1764377999999
    assert frame["t_event_ms"].iloc[-1] == 1795910399999
    assert ((frame["t_event_ms"] + 1) % 3600000 == 0).all()
    assert (frame["high"] >= frame[["open", "close"]].max(axis=1)).all()
    assert (frame["low"] <= frame[["open", "close"]].min(axis=1)).all()
    assert (frame["low"] > 0).all() and (frame["volume"] >= 0).all()


def test_actual_eth_transfers_and_audit(config):
    frame = pd.read_csv(config.output("eth_csv"))
    assert 2000 <= len(frame) <= 5000 and frame.shape[1] == 8
    assert not frame.isna().any().any()
    assert frame["tx_hash"].is_unique and frame["t_event_ms"].is_monotonic_increasing
    for field in ("from_addr", "to_addr"):
        assert frame[field].str.fullmatch(r"0x[0-9a-f]{40}").all()
    assert frame["tx_hash"].str.fullmatch(r"0x[0-9a-f]{64}").all()
    assert (frame["t_avail_ms"] - frame["t_event_ms"] == 12000).all()
    assert (frame["value_eth"] >= 10).all()
    assert (frame["block_num"] > 0).all()
    assert frame["label"].isin(["binance_hot", "coinbase_hot", "okx_hot", "kraken_hot", "bybit_hot", "bitfinex_hot", "unknown"]).all()
    known = frame["label"] != "unknown"
    assert known.mean() >= 0.05
    assert frame.loc[known, "label"].nunique() >= 2
    assert frame["t_event_ms"].iloc[-1] - frame["t_event_ms"].iloc[0] >= 300 * 86400000
    assert frame["t_event_ms"].between(1764377999999, 1795910399999).all()
    metadata = json.loads(config.output("eth_metadata").read_text(encoding="utf-8"))
    assert metadata["chain_id"] == 1
    assert metadata["audit"]["status"] == "PASS"
    assert metadata["audit"]["sample_size"] == len(metadata["audit"]["checks"]) == 20
    assert all(check["status"] == "PASS" for check in metadata["audit"]["checks"])
    assert metadata["window_count"] == len(metadata["windows"]) == 12
    assert sum(w["selected_rows"] for w in metadata["windows"]) == len(frame)


def test_exported_accounting_and_trade_timing(config):
    equity = pd.read_csv(config.output("equity_csv"))
    trades = pd.read_csv(config.output("trades_csv"))
    truth = json.loads(config.output("truth_json").read_text(encoding="utf-8"))
    np.testing.assert_allclose(equity["equity"], equity["cash"] + equity["position"] * equity["close"], rtol=1e-10, atol=1e-6)
    assert len(trades) == truth["account"]["trade_count"]
    assert (trades["execution_time_ms"] >= trades["signal_available_ms"]).all()
    assert (trades["signal_available_ms"] == trades["signal_t_event_ms"] + 1).all()
    assert (trades["execution_time_ms"] == trades["signal_t_event_ms"] + 1).all()
    assert (equity["cash"] >= 0).all() and (equity["position"] >= 0).all()
