from unittest.mock import Mock

import pytest

from quantlens_data.cli import execute
from quantlens_data.config import Config
from quantlens_data.errors import ConfigError, ContractError, IntegrityError, MissingInput, NumericError, SourceError, TestError as PipelineTestError
from quantlens_data.io_utils import read_json
from quantlens_data.reporting import validate_datasets


@pytest.mark.parametrize("error,code", [(ConfigError, 2), (SourceError, 3), (ContractError, 4), (NumericError, 5), (PipelineTestError, 6), (MissingInput, 7), (IntegrityError, 8)])
def test_stable_error_exit_codes(error, code):
    assert execute(Mock(side_effect=error("expected test failure"))) == code


def test_missing_dataset_never_reports_pass(config, config_data, tmp_path):
    cfg = Config(config_data, root=tmp_path)
    cfg.path.parent.mkdir(parents=True, exist_ok=True)
    cfg.path.write_bytes(config.path.read_bytes())
    with pytest.raises(MissingInput):
        validate_datasets(cfg)
    report = read_json(cfg.output("quality_report"))
    assert report["status"] == "FAIL"
    assert report["datasets"]["btc"]["status"] == "FAIL"
    assert report["datasets"]["eth"]["status"] == "FAIL"
    assert report["datasets"]["btc"]["file"] == "data/BTC-USDT_1H.csv"
