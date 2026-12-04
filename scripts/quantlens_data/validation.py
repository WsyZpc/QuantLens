"""Independent byte, schema, value and temporal validation of published CSVs."""

import csv
from decimal import Decimal, InvalidOperation
import io
import math
from pathlib import Path
import re

import numpy as np
import pandas as pd

from .config import utc_ms
from .errors import ContractError, MissingInput
from .io_utils import sha256_file

BTC_HEADER = ["t_event_ms", "open", "high", "low", "close", "volume"]
ETH_HEADER = ["tx_hash", "block_num", "t_event_ms", "t_avail_ms", "from_addr", "to_addr", "value_eth", "label"]
ADDRESS = re.compile(r"0x[0-9a-f]{40}\Z")
TX_HASH = re.compile(r"0x[0-9a-f]{64}\Z")
INTEGER = re.compile(r"(?:0|[1-9][0-9]*)\Z")
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")
LABELS = {"binance_hot", "coinbase_hot", "okx_hot", "kraken_hot", "bybit_hot", "bitfinex_hot", "unknown"}


class ValidationFailure(ContractError):
    def __init__(self, path, issues):
        self.issues = issues
        self.path = str(path)
        super().__init__(f"{path}: {len(issues)} validation error(s): " + "; ".join(str(x) for x in issues[:8]))


def read_strict_csv(path, header):
    path = Path(path)
    try:
        data = path.read_bytes()
    except FileNotFoundError as exc:
        raise MissingInput(f"Missing CSV: {path}") from exc
    issues = []

    def issue(line, field, actual, expected):
        issues.append({"line": line, "field": field, "actual": actual, "expected": expected})

    if not data or data.startswith(b"\xef\xbb\xbf") or b"\r" in data or not data.endswith(b"\n"):
        issue(1, "file", "invalid encoding or newline", "non-empty UTF-8 without BOM; LF only, final LF")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        issue(1, "file", str(exc), "valid UTF-8")
        raise ValidationFailure(path, issues) from exc
    try:
        rows = list(csv.reader(io.StringIO(text, newline=""), strict=True))
    except csv.Error as exc:
        issue(1, "file", str(exc), "valid comma-separated CSV")
        raise ValidationFailure(path, issues) from exc
    if not rows or rows[0] != header:
        issue(1, "header", rows[0] if rows else [], header)
    for line, row in enumerate(rows[1:], 2):
        if len(row) != len(header):
            issue(line, "row", row, f"exactly {len(header)} fields")
            continue
        for field, cell in zip(header, row):
            if not cell or cell != cell.strip() or cell.lower() in {"nan", "inf", "+inf", "-inf", "infinity", "null", "none"}:
                issue(line, field, cell, "nonempty finite value without surrounding whitespace")
    if issues:
        raise ValidationFailure(path, issues)
    return rows[1:]


def validate_csv(path, dataset, config):
    header = BTC_HEADER if dataset == "btc" else ETH_HEADER
    rows = read_strict_csv(path, header)
    issues, parsed = [], []
    settings = config["market" if dataset == "btc" else "onchain"]
    start, end = [utc_ms(settings[k]) for k in ("start_utc", "end_utc")]

    def issue(line, field, actual, expected):
        issues.append({"line": line, "field": field, "actual": str(actual), "expected": expected})

    for line, cells in enumerate(rows, 2):
        row = dict(zip(header, cells))
        bad = False
        for field in ("t_event_ms",) if dataset == "btc" else ("block_num", "t_event_ms", "t_avail_ms"):
            raw = row[field]
            if INTEGER.fullmatch(raw) is None or int(raw) > np.iinfo(np.int64).max:
                issue(line, field, raw, "unsigned int64 text")
                bad = True
            else:
                row[field] = int(raw)
        numeric = BTC_HEADER[1:] if dataset == "btc" else ["value_eth"]
        for field in numeric:
            try:
                if NUMBER.fullmatch(str(row[field])) is None:
                    raise ValueError("invalid decimal text")
                value = float(row[field])
                if not math.isfinite(value):
                    raise ValueError("non-finite")
                if dataset == "btc":
                    row[field] = value
                elif not Decimal(row[field]).is_finite() or Decimal(row[field]) < Decimal(settings["min_value_eth"]):
                    raise ValueError("below threshold")
            except (ValueError, InvalidOperation, OverflowError):
                issue(line, field, row[field], "finite float64, ETH >= 10")
                bad = True
        if bad:
            continue
        timestamp = row["t_event_ms"]
        if len(str(timestamp)) != 13 or not start <= timestamp < end:
            issue(line, "t_event_ms", timestamp, "13-digit UTC milliseconds inside configured event range")
        if dataset == "btc":
            o, h, low, c, volume = [row[k] for k in BTC_HEADER[1:]]
            if low <= 0 or h < max(o, c) or low > min(o, c) or h < low:
                issue(line, "OHLC", cells[1:5], "high >= max(open,close) >= min(open,close) >= low > 0")
            if volume < 0:
                issue(line, "volume", volume, ">= 0")
            if (timestamp + 1) % settings["interval_ms"]:
                issue(line, "t_event_ms", timestamp, "hourly close_time, not open_time")
        else:
            for field, regex in (("tx_hash", TX_HASH), ("from_addr", ADDRESS), ("to_addr", ADDRESS)):
                if regex.fullmatch(row[field]) is None:
                    issue(line, field, row[field], regex.pattern)
            if row["block_num"] <= 0:
                issue(line, "block_num", row["block_num"], "> 0")
            if row["t_avail_ms"] != timestamp + settings["confirmation_delay_ms"]:
                issue(line, "t_avail_ms", row["t_avail_ms"], "t_event_ms + 12000")
            if row["label"] not in LABELS:
                issue(line, "label", row["label"], "allowed verified exchange label or unknown")
        parsed.append(row)
    if dataset == "btc":
        if len(rows) != settings["expected_rows"]:
            issue(0, "rows", len(rows), f"exactly {settings['expected_rows']}")
        times = [r["t_event_ms"] for r in parsed]
        if times and (times[0] != start + 3599999 or times[-1] != end - 1):
            issue(0, "boundaries", [times[0], times[-1]], f"{start + 3599999} .. {end - 1}")
        for index, (previous, current) in enumerate(zip(times, times[1:]), 3):
            if current - previous != settings["interval_ms"]:
                issue(index, "t_event_ms", current, f"previous + {settings['interval_ms']} (no gaps/duplicates/reordering)")
    else:
        if not settings["minimum_rows"] <= len(rows) <= settings["maximum_rows"]:
            issue(0, "rows", len(rows), "2000..5000")
        keys = [(r["t_event_ms"], r["block_num"], r["tx_hash"]) for r in parsed]
        if keys != sorted(keys):
            issue(0, "sort", "unordered rows", "(t_event_ms, block_num, tx_hash) ascending")
        seen = set()
        for index, row in enumerate(parsed, 2):
            if row["tx_hash"] in seen:
                issue(index, "tx_hash", row["tx_hash"], "unique transaction hash")
            seen.add(row["tx_hash"])
    if issues:
        raise ValidationFailure(path, issues)
    frame = pd.DataFrame(parsed, columns=header)
    report = {"status": "PASS", "rows": len(rows), "sha256": sha256_file(path), "bytes": Path(path).stat().st_size,
              "first_t_event_ms": parsed[0]["t_event_ms"], "last_t_event_ms": parsed[-1]["t_event_ms"], "errors": [], "error_count": 0}
    if dataset == "btc":
        report.update({"missing_hours": 0, "duplicate_timestamps": 0})
    return frame, report


def is_event_visible(t_avail_ms, decision_time_ms):
    return t_avail_ms <= decision_time_ms
