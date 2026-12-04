from copy import deepcopy
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from quantlens_data.config import load_config


@pytest.fixture
def config():
    return load_config()


@pytest.fixture
def config_data(config):
    return deepcopy(config.data)
