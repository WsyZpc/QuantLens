import pytest

from quantlens_data.errors import IntegrityError
from quantlens_data.io_utils import atomic_write, csv_bytes, json_bytes, sha256_file


def test_atomic_failure_preserves_existing_file(tmp_path):
    path = tmp_path / "valid.csv"
    atomic_write(path, b"valid\n")

    def reject(_):
        raise ValueError("rejected")

    with pytest.raises(ValueError):
        atomic_write(path, b"bad\n", reject)
    assert path.read_bytes() == b"valid\n"
    assert list(tmp_path.iterdir()) == [path]


def test_immutable_snapshot(tmp_path):
    path = tmp_path / "frozen.json"
    expected = atomic_write(path, b"one\n", immutable=True)
    assert atomic_write(path, b"one\n", immutable=True) == expected == sha256_file(path)
    with pytest.raises(IntegrityError):
        atomic_write(path, b"two\n", immutable=True)
    assert path.read_bytes() == b"one\n"


def test_serialization_is_deterministic_and_finite():
    assert json_bytes({"b": 2, "a": 1}) == json_bytes({"a": 1, "b": 2})
    with pytest.raises(ValueError):
        json_bytes({"value": float("nan")})
    assert csv_bytes(["x", "y"], [(1.1234567890123457, "eth")]) == b"x,y\n1.1234567890123457,eth\n"
