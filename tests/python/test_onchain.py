from copy import deepcopy
from unittest.mock import Mock

import pytest

from fixtures.eth_cases import RECIPIENT, SENDER, block, receipt, transaction
from quantlens_data.config import Config, utc_ms
from quantlens_data.errors import ContractError, IntegrityError, MissingInput, SourceError
from quantlens_data.http_client import HttpClient
from quantlens_data.io_utils import atomic_write, read_json, write_json
from quantlens_data.onchain import RpcError, RpcSource, WEI, assign_label, audit_transfers, candidate, canonical_transfer, fetch_eth, locate_anchor, match_batch, probe_rpc, sampling_windows, select_transfers, wei_to_eth


def test_wei_exact_and_threshold():
    assert wei_to_eth(10 * WEI + 1) == "10.000000000000000001"
    assert wei_to_eth(2**256 - 1).endswith(".584007913129639935")
    b = block()
    assert candidate(b, transaction(value=10 * WEI))
    assert not candidate(b, transaction(value=10 * WEI - 1))
    tx = transaction()
    tx["to"] = None
    assert not candidate(b, tx)


def test_wrong_chain_rejected():
    rpc = Mock()
    rpc.batch.return_value = ["0x5", block()]
    with pytest.raises(ContractError):
        probe_rpc(rpc)


def test_failed_success_and_missing_receipt():
    b, tx = block(), transaction()
    assert canonical_transfer(b, tx, receipt(tx, 0), {}) is None
    result = canonical_transfer(b, tx, receipt(tx), {})
    assert result["value_eth"] == "10"
    assert result["t_avail_ms"] - result["t_event_ms"] == 12000
    with pytest.raises(SourceError):
        canonical_transfer(b, tx, None, {})


@pytest.mark.parametrize("field,value", [("blockHash", "0x" + "f" * 64), ("transactionIndex", "0x2"), ("blockNumber", "0x1"), ("transactionHash", "0x" + "e" * 64)])
def test_receipt_identity_conflict(field, value):
    b, tx = block(), transaction()
    rec = receipt(tx)
    rec[field] = value
    with pytest.raises(ContractError):
        canonical_transfer(b, tx, rec, {})


@pytest.mark.parametrize("field,value", [("from", "INVALID"), ("to", "0x12"), ("hash", "0xabc")])
def test_invalid_addresses_or_hash(field, value):
    tx = transaction()
    tx[field] = value
    with pytest.raises(ContractError):
        candidate(block(), tx)


def test_label_precedence():
    labels = {SENDER: {"label": "binance_hot"}, RECIPIENT: {"label": "coinbase_hot"}}
    assert assign_label(SENDER, RECIPIENT, labels) == "coinbase_hot"
    assert assign_label(SENDER, "other", labels) == "binance_hot"
    assert assign_label("other", "other", labels) == "unknown"


def test_batch_maps_by_id_and_rejects_bad_ids():
    request = [{"id": 1}, {"id": 2}]
    response = [{"jsonrpc": "2.0", "id": 2, "result": "second"}, {"jsonrpc": "2.0", "id": 1, "result": "first"}]
    assert match_batch(request, response) == ["first", "second"]
    for bad in ([response[0]], [response[0], response[0]], [{"jsonrpc": "2.0", "id": 3, "result": 1}], {"result": 1}):
        with pytest.raises(RpcError):
            match_batch(request, bad)


@pytest.mark.parametrize("code,attempts", [(-32005, 2), (-32602, 1)])
def test_rpc_errors_classified(config_data, tmp_path, code, attempts):
    cfg = Config(config_data, root=tmp_path)
    client = Mock(offline=False)
    client.post_json.side_effect = [[{"jsonrpc": "2.0", "id": 1, "error": {"code": code, "message": "test error"}}], [{"jsonrpc": "2.0", "id": 1, "result": "0x1"}]]
    rpc = RpcSource(cfg, client, "https://example.test")
    if attempts == 1:
        with pytest.raises(RpcError):
            rpc.call("eth_chainId", [])
        assert not list(tmp_path.rglob("*.json"))
    else:
        assert rpc.call("eth_chainId", []) == "0x1"
    assert client.post_json.call_count == attempts


def test_null_rpc_receipt_retried_but_never_frozen(config_data, tmp_path):
    cfg = Config(config_data, root=tmp_path)
    client = Mock(offline=False)
    client.post_json.return_value = [{"jsonrpc": "2.0", "id": 1, "result": None}]
    with pytest.raises(RpcError):
        RpcSource(cfg, client, "https://example.test").call("eth_getTransactionReceipt", [transaction()["hash"]])
    assert client.post_json.call_count == 4
    assert not list(tmp_path.rglob("*.json"))


def test_rpc_snapshot_integrity_and_offline(config_data, tmp_path):
    cfg = Config(config_data, root=tmp_path)
    client = Mock(offline=False)
    client.post_json.return_value = [{"jsonrpc": "2.0", "id": 1, "result": "0x1"}]
    rpc = RpcSource(cfg, client, "https://example.test")
    assert rpc.call("eth_chainId", []) == "0x1"
    offline = RpcSource(cfg, HttpClient(cfg["http"], offline=True), "https://example.test")
    assert offline.call("eth_chainId", []) == "0x1"
    with pytest.raises(MissingInput):
        offline.call("eth_getTransactionReceipt", ["missing"])
    path = next(tmp_path.rglob("calls/*.json"))
    atomic_write(path, b"{}")
    with pytest.raises(IntegrityError):
        offline.call("eth_chainId", [])


def records(count):
    b = block(count=count)
    return [canonical_transfer(b, tx, receipt(tx), {}) for tx in b["transactions"]]


def test_deterministic_sample_same_timestamp_and_bounds():
    rows = records(5002)
    selected = select_transfers(rows)
    assert len(selected) == 5000
    assert selected == select_transfers(list(reversed(rows)))
    assert min(r["transaction_index"] for r in selected) == 2
    assert len({r["t_event_ms"] for r in selected}) == 1
    with pytest.raises(ContractError):
        select_transfers(rows[:1999])
    with pytest.raises(ContractError):
        select_transfers(rows[:2000] + [rows[0]])


def test_audit_mismatch_blocks_publication():
    selected = records(2000)
    rpc = Mock()
    tx = transaction()
    tx["value"] = hex(11 * WEI)
    rpc.batch.return_value = [tx, receipt(tx), block()]
    with pytest.raises(IntegrityError):
        audit_transfers(rpc, selected, {})


def test_scan_interruption_preserves_formal_data(config_data, tmp_path, monkeypatch):
    cfg = Config(config_data, root=tmp_path)
    write_json(cfg.resolve("scripts/config/exchange_labels.json"), {"schema_version": "1.0", "addresses": {}})
    cfg.output("eth_csv").parent.mkdir(parents=True, exist_ok=True)
    cfg.output("eth_csv").write_bytes(b"previous good dataset\n")

    class BrokenRpc:
        def __init__(self, config, client, url):
            self.url, self.files = url, {}

        def batch(self, calls):
            if calls[0][0] == "eth_chainId":
                return ["0x1", block()]
            raise SourceError("interrupted scan")

    monkeypatch.setattr("quantlens_data.onchain.RpcSource", BrokenRpc)
    monkeypatch.setattr("quantlens_data.onchain.locate_anchor", lambda *a: {"number": 1000, "hash": block()["hash"], "timestamp": 1795910388})
    with pytest.raises(SourceError):
        fetch_eth(cfg, Mock(offline=False))
    assert cfg.output("eth_csv").read_bytes() == b"previous good dataset\n"
    assert not cfg.resolve("data/raw/eth/snapshot.json").exists()


def test_anchor_is_last_finalized_block_before_end():
    rpc = Mock()

    def get_block(method, params):
        height = int(params[0], 16)
        b = block(height)
        b["timestamp"] = hex(1764374400 + height * 12)
        return b

    rpc.call.side_effect = get_block
    result = locate_anchor(rpc, (1764374400 + 1004 * 12) * 1000, {"finalized_number": 2000})
    assert result["number"] == 1003
    assert result["timestamp"] == 1764374400 + 1003 * 12


@pytest.mark.parametrize("break_audit", [False, True])
def test_complete_scan_publishes_only_after_full_audit(config_data, tmp_path, monkeypatch, break_audit):
    config_data["onchain"]["max_scan_blocks"] = 40
    config_data["onchain"]["target_rows"] = 2400
    cfg = Config(config_data, root=tmp_path)
    labels = {address: {"address": address, "label": label, "source_url": "https://example.test/fixture", "observed_at_utc": "2026-12-04T00:00:00Z", "valid_from_utc": "2026-12-04T00:00:00Z"} for address, label in ((SENDER, "binance_hot"), (RECIPIENT, "coinbase_hot"))}
    write_json(cfg.resolve("scripts/config/exchange_labels.json"), {"schema_version": "1.0", "addresses": labels})
    txs = {}
    starts = [utc_ms("2025-11-29T01:00:00Z"), utc_ms("2026-10-29T01:00:00Z")]

    def fixture_block(height, full=False):
        group = int(height >= 2000)
        result = block(height, count=101 if full else 0)
        result["timestamp"] = hex(starts[group] // 1000 + (height - (1001 + 1000 * group)) * 12)
        for index, tx in enumerate(result["transactions"]):
            if index % 2:
                tx["to"] = "0x" + "3" * 40
        return result

    class FixtureRpc:
        def __init__(self, config, client, url):
            self.url, self.files = url, {}

        def batch(self, calls):
            results = []
            for method, params in calls:
                if method == "eth_chainId":
                    result = "0x1"
                elif method == "eth_getBlockByNumber":
                    height = 1000 if params[0] == "finalized" else int(params[0], 16)
                    result = fixture_block(height, params[1])
                    txs.update((tx["hash"], tx) for tx in result["transactions"])
                elif method == "eth_getTransactionReceipt":
                    result = receipt(txs[params[0]])
                else:
                    result = dict(txs[params[0]])
                    if break_audit:
                        result["value"] = hex(11 * WEI)
                results.append(result)
            return results

        def many(self, calls):
            return self.batch(calls)

    monkeypatch.setattr("quantlens_data.onchain.RpcSource", FixtureRpc)
    monkeypatch.setattr("quantlens_data.onchain.sampling_windows", lambda settings: [{"start_ms": stamp, "end_ms": stamp + 86400000} for stamp in starts])
    monkeypatch.setattr("quantlens_data.onchain.locate_anchor", lambda rpc, stamp, probe: {"number": 1000 if stamp == starts[0] else 2000, "hash": block(1000 if stamp == starts[0] else 2000)["hash"], "timestamp": (stamp - 12000) // 1000})
    if break_audit:
        with pytest.raises(IntegrityError):
            fetch_eth(cfg, Mock(offline=False))
        assert not cfg.output("eth_csv").exists()
        assert not cfg.resolve("data/raw/eth/stratified_snapshot.json").exists()
    else:
        result = fetch_eth(cfg, Mock(offline=False))
        assert result["scanned_blocks"] == 40
        assert result["exported_rows"] == 2400
        assert result["span_days"] >= 300
        assert result["labels"]["coverage"] >= 0.05
        assert len(result["label_counts"]) == 2
        assert result["audit"]["status"] == "PASS" and result["audit"]["sample_size"] == 20
        assert result["audit"]["mode"] == "independent_provider"
        assert cfg.output("eth_csv").exists()


def test_monthly_windows_cover_year_within_btc_closes(config):
    windows = sampling_windows(config["onchain"])
    assert len(windows) == 12
    assert windows[0]["start_ms"] == 1764377999999
    assert windows[-1]["end_ms"] == 1795910400000
    assert windows[-1]["start_ms"] - windows[0]["start_ms"] > 300 * 86400000
    assert all(left["end_ms"] == right["start_ms"] for left, right in zip(windows, windows[1:]))


def test_stratified_selection_prioritizes_verified_labels():
    rows = records(100)
    for i, row in enumerate(rows):
        row["label"] = "binance_hot" if i < 10 else "coinbase_hot" if i < 20 else "unknown"
    selected = select_transfers(rows, target=50, minimum=1, prefer_known=True)
    assert sum(r["label"] != "unknown" for r in selected) == 20
    assert {r["label"] for r in selected} == {"binance_hot", "coinbase_hot", "unknown"}
