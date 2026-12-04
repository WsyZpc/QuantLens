"""Deterministic serialization, immutable snapshots and atomic publication."""

import csv
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile

from .errors import IntegrityError, MissingInput


def native_path(path):
    """Use Windows extended paths without changing OS settings or output metadata."""
    value = str(Path(path).resolve())
    if os.name == "nt" and not value.startswith("\\\\?\\"):
        value = "\\\\?\\UNC\\" + value[2:] if value.startswith("\\\\") else "\\\\?\\" + value
    return Path(value)


def sha256_bytes(value):
    return hashlib.sha256(value).hexdigest()


def sha256_file(path):
    try:
        with native_path(path).open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()
    except FileNotFoundError as exc:
        raise MissingInput(f"Missing input: {path}") from exc


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")


def csv_bytes(header, rows):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def atomic_write(path, payload, validator=None, immutable=False):
    path = native_path(path)
    expected_hash = sha256_bytes(payload)
    if path.exists() and sha256_file(path) == expected_hash:
        if validator is not None:
            validator(path)
        return expected_hash
    if path.exists() and immutable:
        if sha256_file(path) != expected_hash:
            raise IntegrityError(f"Refusing to overwrite immutable snapshot: {path}")
        return expected_hash
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".w1-", suffix=".tmp", delete=False) as stream:
            temp = Path(stream.name)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        if validator is not None:
            validator(temp)
        if sha256_file(temp) != expected_hash:
            raise IntegrityError(f"Temporary file checksum mismatch: {path}")
        os.replace(temp, path)
        return expected_hash
    finally:
        if temp is not None and temp.exists():
            temp.unlink()


def write_json(path, value, immutable=False):
    return atomic_write(path, json_bytes(value), immutable=immutable)


def read_json(path):
    try:
        return json.loads(native_path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise MissingInput(f"Missing snapshot: {path}") from exc
    except (UnicodeError, ValueError) as exc:
        raise IntegrityError(f"Invalid JSON snapshot: {path}") from exc


def check_files(root, files):
    for item in files:
        path = (Path(root) / item["path"]).resolve()
        if not path.is_relative_to(Path(root).resolve()) or sha256_file(path) != item["sha256"]:
            raise IntegrityError(f"Snapshot checksum mismatch: {item['path']}")


def file_record(root, path):
    path = native_path(path)
    return {"path": path.relative_to(native_path(root)).as_posix(), "sha256": sha256_file(path), "bytes": path.stat().st_size}
