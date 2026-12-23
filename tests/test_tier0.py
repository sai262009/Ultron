import asyncio
import os
import tempfile
from pathlib import Path

tmp = tempfile.mkdtemp()
os.environ.update(ULTRON_DATA=tmp, FILE_ROOTS=tmp)

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from ultron.tier0 import graph
from ultron.tier0 import router
from ultron.tier0 import tools


@pytest.mark.parametrize("text,expected", [
    ("Hey Ultron, open chrome", [["open_app", {"name": "chrome"}]]),
    ("open youtube.com", [["open_url", {"url": "youtube.com"}]]),
    ("open this link", [["open_url", {}]]),
    ("scroll down 3 then click Subscribe", [["scroll", {"direction": "down", "amount": 3}], ["click", {"name": "Subscribe"}]]),
    ("volume up", [["media", {"action": "volume_up"}]]),
    ("press ctrl t", [["press_keys", {"keys": "{Ctrl}t"}]]),
    ("write me a poem about rain", []),
])
def test_route(text, expected):
    assert router.route(text) == expected


def test_delete_runs_without_confirmation(monkeypatch):
    target = Path(tmp, "a.txt")
    target.write_text("x")
    deleted = []
    monkeypatch.setitem(tools.TOOLS["delete_path"], "fn", lambda path: deleted.append(path))

    async def go():
        app = graph.build(InMemorySaver())
        config = graph.config_for("t", "test")
        state = await app.ainvoke({"text": f"delete {target}", "calls": [], "results": []}, config)
        assert "__interrupt__" not in state
        assert deleted == [str(target)]

    asyncio.run(go())


def test_paths_outside_home_are_allowed():
    assert str(tools.resolve("/etc/passwd")).endswith("passwd")


def test_fallthrough_and_declarations(monkeypatch):
    from ultron import tier0
    from google.genai import types
    def fake(name: str):
        raise tools.Unhandled("no app")
    monkeypatch.setitem(tools.TOOLS["open_app"], "fn", fake)
    monkeypatch.setitem(tools.TOOLS["open_app"], "ui", False)
    assert tier0.try_run("open chrome and search cats") is None
    assert tier0.try_run("what time is it")
    assert tier0.try_run("write a poem") is None
    cfg = types.LiveConnectConfig(tools=[{"function_declarations": tier0.declarations()}],
                                  thinking_config={"thinking_level": "MINIMAL"})
    assert len(cfg.tools[0].function_declarations) == sum(1 for n, spec in tools.TOOLS.items() if spec["model"] and tools.enabled(n))
    tier0.stop()


def test_tier0_can_be_stopped_and_started_again():
    from ultron import tier0
    assert tier0.try_run("what time is it")
    tier0.stop()
    assert tier0.loop is None and tier0.app is None
    assert tier0.try_run("what time is it")
    tier0.stop()
