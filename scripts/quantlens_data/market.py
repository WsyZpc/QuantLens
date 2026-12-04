"""Binance official archives first; explicit timestamp units and frozen snapshots."""

import calendar
import csv
from datetime import datetime, timedelta, timezone
import io
import logging
from pathlib import Path
import re
import zipfile

import numpy as np

from .config import utc_ms
from .errors import ContractError, IntegrityError, MissingInput, SourceError
from .http_client import HttpError
from .io_utils import atomic_write, check_files, csv_bytes, file_record, read_json, sha256_bytes, write_json
from .validation import BTC_HEADER, validate_csv

LOG = logging.getLogger(__name__)
UNIT_SOURCE = "https://github.com/binance/binance-public-data#spot"


def timestamp_ms(raw, unit):
    if isinstance(raw, bool) or re.fullmatch(r"[0-9]+", str(raw)) is None:
        raise ContractError(f"Invalid integer timestamp: {raw!r}")
    value = int(raw)
    if unit == "seconds":
        return value * 1000
    if unit == "milliseconds":
        return value
    if unit == "microseconds":
        return value // 1000
    raise ContractError(f"Explicit source timestamp unit required: {unit}")


def normalize_klines(raw_rows, unit, start_ms, end_ms, now_ms):
    records = []
    for row in raw_rows:
        if len(row) != 12:
            raise ContractError("Binance source kline must have 12 fields")
        opened, closed = timestamp_ms(row[0], unit), timestamp_ms(row[6], unit)
        if opened % 3600000 or closed != opened + 3599999:
            raise ContractError("Binance open/close timestamp relationship invalid")
        if start_ms <= opened < end_ms and closed + 1 <= now_ms:
            try:
                values = tuple(float(row[k]) for k in range(1, 6))
            except (ValueError, TypeError) as exc:
                raise ContractError("Invalid source OHLCV") from exc
            if not np.isfinite(values).all():
                raise ContractError("Non-finite source OHLCV")
            records.append((closed, *values))
    return records


def deduplicate(records):
    unique, duplicates = {}, 0
    for row in records:
        timestamp = row[0]
        if timestamp in unique:
            if unique[timestamp] != row:
                raise ContractError(f"Conflicting source records at {timestamp}")
            duplicates += 1
        unique[timestamp] = row
    return [unique[key] for key in sorted(unique)], duplicates


def archive_plan(start_ms, end_ms):
    current = datetime.fromtimestamp(start_ms // 1000, timezone.utc)
    end = datetime.fromtimestamp(end_ms // 1000, timezone.utc)
    while current < end:
        following = (current.replace(day=28) + timedelta(days=4)).replace(day=1)
        if current.day == 1 and following <= end:
            yield "monthly", current.strftime("%Y-%m"), int(current.timestamp() * 1000)
            current = following
        else:
            yield "daily", current.strftime("%Y-%m-%d"), int(current.timestamp() * 1000)
            current += timedelta(days=1)


def verify_zip(payload, checksum, filename):
    try:
        parts = checksum.decode("ascii").strip().split()
    except UnicodeDecodeError as exc:
        raise IntegrityError("Invalid Binance CHECKSUM text") from exc
    if len(parts) != 2 or parts[1].lstrip("*") != filename or parts[0].lower() != sha256_bytes(payload):
        raise IntegrityError(f"Official Binance ZIP SHA-256 mismatch: {filename}")
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            names = archive.namelist()
            if names != [filename.removesuffix(".zip") + ".csv"] or archive.testzip() is not None:
                raise IntegrityError(f"Unexpected or damaged archive members: {filename}")
            return list(csv.reader(io.StringIO(archive.read(names[0]).decode("utf-8"))))
    except (zipfile.BadZipFile, UnicodeError, OSError) as exc:
        raise IntegrityError(f"Invalid Binance ZIP: {filename}") from exc


def rest_backfill(client, url, market, save_page):
    start, end = [utc_ms(market[k]) for k in ("start_utc", "end_utc")]
    cursor, records = end - 1, []
    for page in range(12):
        params = {"symbol": market["symbol"], "interval": market["interval"], "limit": 1000, "endTime": cursor}
        raw = client.get_json(url.rstrip("/") + "/api/v3/klines", params)
        if not isinstance(raw, list) or not raw:
            raise SourceError("REST returned empty/invalid data before reaching start boundary")
        try:
            minimum = min(timestamp_ms(row[0], "milliseconds") for row in raw)
            maximum = max(timestamp_ms(row[0], "milliseconds") for row in raw)
        except (IndexError, TypeError) as exc:
            raise ContractError("Invalid REST kline response") from exc
        if minimum > cursor or maximum > cursor or minimum - 1 >= cursor:
            raise ContractError("REST pagination boundary did not advance")
        save_page(page, params, raw)
        records.extend(normalize_klines(raw, "milliseconds", start, end, end))
        if minimum <= start:
            return records
        cursor = minimum - 1
    raise SourceError("REST exceeded 12 pages without covering range")


def fetch_btc(config, client):
    directory = config.resolve("data/raw/btc")
    index_path = directory / "snapshot.json"
    market = config["market"]
    start, end = [utc_ms(market[k]) for k in ("start_utc", "end_utc")]
    signature = {"start_ms": start, "end_ms": end, "symbol": market["symbol"], "interval": market["interval"], "timestamp_field": "close_time"}
    records, sources = [], []
    if index_path.exists():
        index = read_json(index_path)
        if index["signature"] != signature:
            raise IntegrityError("Frozen BTC snapshot configuration mismatch")
        check_files(config.root, index["files"])
        sources = index["sources"]
        for source in sources:
            if source["kind"] == "archive":
                raw = verify_zip(config.resolve(source["path"]).read_bytes(), config.resolve(source["checksum_path"]).read_bytes(), Path(source["path"]).name)
            else:
                raw = read_json(config.resolve(source["path"]))["response"]
            records.extend(normalize_klines(raw, source["timestamp_unit"], start, end, end))
    else:
        if client.offline:
            raise MissingInput("Offline BTC rebuild requires data/raw/btc/snapshot.json")
        now = int(datetime.now(timezone.utc).timestamp() * 1000)
        if end > now:
            raise ContractError("Requested market range includes unclosed candles")
        files = []

        def acquire(kind, period, period_ms):
            filename = f"BTCUSDT-1h-{period}.zip"
            url = market["sources"]["archive_base_url"].rstrip("/") + f"/data/spot/{kind}/klines/BTCUSDT/1h/{filename}"
            try:
                zip_path, checksum_path = directory / filename, directory / (filename + ".CHECKSUM")
                if zip_path.exists() and checksum_path.exists():
                    payload, checksum = zip_path.read_bytes(), checksum_path.read_bytes()
                else:
                    checksum = client.get_bytes(url + ".CHECKSUM")
                    payload = client.get_bytes(url)
                raw = verify_zip(payload, checksum, filename)
                atomic_write(zip_path, payload, immutable=True)
                atomic_write(checksum_path, checksum, immutable=True)
                unit = "microseconds" if period_ms >= utc_ms("2025-01-01T00:00:00Z") else "milliseconds"
                records.extend(normalize_klines(raw, unit, start, end, now))
                files.extend([file_record(config.root, zip_path), file_record(config.root, checksum_path)])
                sources.append({"kind": "archive", "url": url, "path": zip_path.relative_to(config.root).as_posix(), "checksum_path": checksum_path.relative_to(config.root).as_posix(), "timestamp_unit": unit, "timestamp_unit_source": UNIT_SOURCE})
                LOG.info("BTC %s verified", filename)
            except HttpError as exc:
                if exc.status != 404:
                    raise
                if kind == "monthly":
                    date = datetime.fromtimestamp(period_ms // 1000, timezone.utc)
                    for day in range(calendar.monthrange(date.year, date.month)[1]):
                        current = date + timedelta(days=day)
                        acquire("daily", current.strftime("%Y-%m-%d"), int(current.timestamp() * 1000))
                else:
                    LOG.warning("Missing official daily archive: %s; REST required", period)

        for kind, period, period_ms in archive_plan(start, end):
            acquire(kind, period, period_ms)
        unique, _ = deduplicate(records)
        if len(unique) != market["expected_rows"]:
            for source_number, base in enumerate((market["sources"]["rest_primary"], market["sources"]["rest_secondary"])):
                rest_sources, rest_files = [], []

                def save_page(page, params, raw):
                    path = directory / f"rest_{source_number}_{page:02}.json"
                    write_json(path, {"url": base + "/api/v3/klines", "params": params, "response": raw}, immutable=True)
                    rest_files.append(file_record(config.root, path))
                    rest_sources.append({"kind": "rest", "url": base + "/api/v3/klines", "path": path.relative_to(config.root).as_posix(), "timestamp_unit": "milliseconds", "request": params})

                try:
                    extra = rest_backfill(client, base, market, save_page)
                    records.extend(extra)
                    sources.extend(rest_sources)
                    files.extend(rest_files)
                    break
                except HttpError:
                    if source_number == 1:
                        raise
        unique, duplicates = deduplicate(records)
        payload = csv_bytes(BTC_HEADER, unique)
        # Validate before freezing a snapshot index or publishing a formal file.
        atomic_write(directory / "candidate.csv", payload, lambda p: validate_csv(p, "btc", config))
        index = {"signature": signature, "sources": sources, "files": files, "identical_duplicates": duplicates}
        write_json(index_path, index, immutable=True)
    unique, duplicates = deduplicate(records)
    atomic_write(config.output("btc_csv"), csv_bytes(BTC_HEADER, unique), lambda p: validate_csv(p, "btc", config))
    _, report = validate_csv(config.output("btc_csv"), "btc", config)
    report.update({"identical_source_duplicates": duplicates, "missing_hours": 0, "duplicate_timestamps": 0, "source": "Binance Spot public data", "snapshot": file_record(config.root, index_path)})
    return report
