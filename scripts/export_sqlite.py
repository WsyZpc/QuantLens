"""Optional CSV -> SQLite handoff; standard library only, unchanged CSV inputs."""

import csv
import os
from pathlib import Path
import sqlite3


def export_sqlite(root=Path(__file__).resolve().parents[1]):
    root = Path(root)
    target = root / "data/quantlens_w1.sqlite"
    temporary = target.with_suffix(".sqlite.tmp")
    schemas = [
        ("BTC-USDT_1H.csv", "market_klines_1h",
         "t_event_ms,open,high,low,close,volume", (int, float, float, float, float, float),
         "t_event_ms INTEGER PRIMARY KEY,open REAL NOT NULL,high REAL NOT NULL,"
         "low REAL NOT NULL,close REAL NOT NULL,volume REAL NOT NULL"),
        ("eth_transfers_sample.csv", "eth_transfers",
         "tx_hash,block_num,t_event_ms,t_avail_ms,from_addr,to_addr,value_eth,label",
         (str, int, int, int, str, str, float, str),
         "tx_hash TEXT PRIMARY KEY,block_num INTEGER NOT NULL,t_event_ms INTEGER NOT NULL,"
         "t_avail_ms INTEGER NOT NULL,from_addr TEXT NOT NULL,to_addr TEXT NOT NULL,"
         "value_eth REAL NOT NULL,label TEXT NOT NULL,CHECK(t_avail_ms=t_event_ms+12000)")]
    counts = {}
    connection = None
    try:
        temporary.unlink(missing_ok=True)
        connection = sqlite3.connect(temporary)
        with connection:
            for filename, table, columns, converters, schema in schemas:
                connection.execute(f"CREATE TABLE {table} ({schema})")
                with (root / "data" / filename).open(encoding="utf-8", newline="") as stream:
                    reader = csv.reader(stream)
                    if next(reader, []) != columns.split(","):
                        raise ValueError(f"Invalid CSV header: {filename}")
                    def converted_rows():
                        for row in reader:
                            if len(row) != len(converters) or any(not cell for cell in row):
                                raise ValueError(f"Invalid CSV row: {filename}")
                            yield tuple(convert(cell) for convert, cell in zip(converters, row))
                    placeholders = ",".join("?" for _ in converters)
                    connection.executemany(f"INSERT INTO {table} VALUES ({placeholders})", converted_rows())
                connection.execute(f"CREATE INDEX idx_{table}_event ON {table}(t_event_ms)")
                counts[table] = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        if connection.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("SQLite integrity check failed")
        connection.close()
        connection = None
        os.replace(temporary, target)
        return counts
    finally:
        if connection is not None:
            connection.close()
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    print(export_sqlite())
