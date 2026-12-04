import csv
import sqlite3

import pytest

from export_sqlite import export_sqlite


def input_files(root):
    folder = root / "data"
    folder.mkdir()
    (folder / "BTC-USDT_1H.csv").write_text("t_event_ms,open,high,low,close,volume\n1764377999999,100,110,90,101,2\n", encoding="utf-8", newline="\n")
    (folder / "eth_transfers_sample.csv").write_text("tx_hash,block_num,t_event_ms,t_avail_ms,from_addr,to_addr,value_eth,label\n" + f"0x{'1'*64},1,1764378000000,1764378012000,0x{'1'*40},0x{'2'*40},10,coinbase_hot\n", encoding="utf-8", newline="\n")


def test_sqlite_types_counts_indexes_and_unchanged_csv(tmp_path):
    input_files(tmp_path)
    originals = {p.name: p.read_bytes() for p in (tmp_path / "data").glob("*.csv")}
    assert export_sqlite(tmp_path) == {"market_klines_1h": 1, "eth_transfers": 1}
    with sqlite3.connect(tmp_path / "data/quantlens_w1.sqlite") as db:
        assert db.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        assert db.execute("SELECT typeof(t_event_ms),typeof(close),close FROM market_klines_1h").fetchone() == ("integer", "real", 101)
        assert db.execute("SELECT label,t_avail_ms-t_event_ms FROM eth_transfers").fetchone() == ("coinbase_hot", 12000)
        for table in ("market_klines_1h", "eth_transfers"):
            assert f"idx_{table}_event" in {r[1] for r in db.execute(f"PRAGMA index_list({table})")}
    assert originals == {p.name: p.read_bytes() for p in (tmp_path / "data").glob("*.csv")}


def test_sqlite_failed_import_keeps_previous_database(tmp_path):
    input_files(tmp_path)
    export_sqlite(tmp_path)
    target = tmp_path / "data/quantlens_w1.sqlite"
    original = target.read_bytes()
    path = tmp_path / "data/eth_transfers_sample.csv"
    path.write_text("wrong,header\n", encoding="utf-8", newline="\n")
    with pytest.raises(ValueError):
        export_sqlite(tmp_path)
    assert target.read_bytes() == original
    assert not list(target.parent.glob("*.tmp*"))
