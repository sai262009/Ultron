import os
import sys
import tempfile
from pathlib import Path

os.environ["ULTRON_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest


@pytest.fixture
def uia(monkeypatch):
    from ultron import config
    monkeypatch.setattr(config, "UIA_ONLY", True)
    monkeypatch.setattr(config, "TOOLS_ENABLED", config.UIA_TOOLS)
