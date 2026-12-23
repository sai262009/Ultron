import importlib.util
from pathlib import Path

from ultron.tier0 import tools

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_tools.py"


def load():
    spec = importlib.util.spec_from_file_location("check_tools", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_registered_tool_has_a_check_case(tmp_path):
    module = load()
    cases = module.build_cases({"dir": tmp_path, "todo": lambda: 1})
    assert set(tools.TOOLS) <= {c.tool for c in cases}


def test_case_levels_are_known(tmp_path):
    module = load()
    for case in module.build_cases({"dir": tmp_path, "todo": lambda: 1}):
        assert case.level in module.LEVELS
