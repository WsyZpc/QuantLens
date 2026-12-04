from pathlib import Path
import shutil

import pytest

from quantlens_data.config import Config
from quantlens_data.errors import MissingInput
from quantlens_data.http_client import HttpClient
from quantlens_data.io_utils import sha256_file
from quantlens_data.market import fetch_btc
from quantlens_data.reporting import verify_reference


def test_reference_csv_json_reproducibility_without_raw(config, config_data, tmp_path, monkeypatch):
    # A fresh checkout contains formal data but intentionally no ignored raw snapshots.
    cfg = Config(config_data, root=tmp_path)
    cfg.output("btc_csv").parent.mkdir(parents=True, exist_ok=True)
    cfg.path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(config.output("btc_csv"), cfg.output("btc_csv"))
    shutil.copyfile(config.path, cfg.path)

    def network_forbidden(*args, **kwargs):
        raise AssertionError("network access during reference calculation")

    monkeypatch.setattr("requests.sessions.Session.request", network_forbidden)
    verify_reference(cfg, quiet=True)
    keys = ("truth_json", "ema_csv", "trades_csv", "equity_csv")
    first = {key: sha256_file(cfg.output(key)) for key in keys}
    verify_reference(cfg, quiet=True)
    assert {key: sha256_file(cfg.output(key)) for key in keys} == first
    assert str(tmp_path).encode() not in cfg.output("truth_json").read_bytes()
    with pytest.raises(MissingInput):
        fetch_btc(cfg, HttpClient(cfg["http"], offline=True))


def test_chain_only_config_change_preserves_accepted_truth(config, config_data, tmp_path):
    cfg = Config(config_data, root=tmp_path)
    cfg.output("btc_csv").parent.mkdir(parents=True, exist_ok=True)
    cfg.path.parent.mkdir(parents=True, exist_ok=True)
    cfg.output("truth_json").parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(config.output("btc_csv"), cfg.output("btc_csv"))
    shutil.copyfile(config.output("truth_json"), cfg.output("truth_json"))
    cfg.path.write_text(config.path.read_text(encoding="utf-8").replace("max_scan_blocks = 10000", "max_scan_blocks = 9999"), encoding="utf-8", newline="\n")
    before = cfg.output("truth_json").read_bytes()
    verify_reference(cfg, quiet=True)
    assert cfg.output("truth_json").read_bytes() == before
