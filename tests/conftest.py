import os
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))


def need(path):
    """Real-data tests: CI prepares the data first, so a missing file there is a failure, locally a skip."""
    if not path.exists():
        message = f"{path.relative_to(ROOT)} missing: run `dvc update data/raw/datasets-v2.tgz.dvc && python src/prepare.py`"
        if os.environ.get("CI"):
            pytest.fail(message)
        pytest.skip(message)
    return path


@pytest.fixture(scope="session")
def train_set():
    return pd.read_csv(need(ROOT / "data/processed/train.csv"))


@pytest.fixture(scope="session")
def test_set():
    return pd.read_csv(need(ROOT / "data/processed/test.csv"))
