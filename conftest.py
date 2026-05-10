from __future__ import annotations

import os
import tempfile
import uuid
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parent
PYTEST_TEMP = ROOT / ".tmp" / "pytest"
PYTEST_TEMP.mkdir(parents=True, exist_ok=True)

os.environ["TMP"] = str(PYTEST_TEMP)
os.environ["TEMP"] = str(PYTEST_TEMP)
tempfile.tempdir = str(PYTEST_TEMP)


@pytest.fixture
def tmp_path() -> Path:
    path = ROOT / ".tmp" / "test-runs" / uuid.uuid4().hex
    path.mkdir(parents=True, exist_ok=True)
    return path
