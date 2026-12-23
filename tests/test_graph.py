import asyncio

import pytest

from ultron import tier0
from ultron.tier0 import tools


@pytest.fixture(scope="module", autouse=True)
def graph():
    tier0.start()
    yield
    tier0.stop()


def patch(monkeypatch, name, record):
    monkeypatch.setitem(tools.TOOLS[name], "fn", lambda **kw: record.append((name, kw)) or f"{name} ok")


def test_search_on_youtube_reaches_search_site_not_a_literal_google(monkeypatch):
    seen = []
    patch(monkeypatch, "search_site", seen)
    assert tier0.try_run("search for sidemen in youtube") == "search_site ok"
    assert seen == [("search_site", {"site": "youtube", "query": "sidemen"})]


def test_identical_call_twice_runs_once(monkeypatch):
    seen = []
    patch(monkeypatch, "open_url", seen)
    asyncio.run(tier0.call("open_url", {"url": "dedupe-test.example.com"}))
    again = asyncio.run(tier0.call("open_url", {"url": "dedupe-test.example.com"}))
    assert len(seen) == 1 and "skipped duplicate" in again["output"]


def test_refresh_yahoo_tab_is_a_tier0_task(monkeypatch):
    seen = []
    patch(monkeypatch, "refresh_tab", seen)
    assert tier0.try_run("Refresh the Yahoo tab in the browser.") == "refresh_tab ok"
    assert seen == [("refresh_tab", {"target": "Yahoo", "app": "browser"})]


def test_failed_macro_is_reported_not_hidden(monkeypatch):
    monkeypatch.setitem(tools.TOOLS["refresh_tab"], "fn", lambda **kw: (_ for _ in ()).throw(ValueError("no open browser tab matching Yahoo")))
    out = tier0.try_run("Refresh Yahoo tab")
    assert out.startswith("Failed: ") and "no open browser tab" in out


def test_disabled_tool_called_by_model_is_refused(uia):
    r = asyncio.run(tier0.call("web_search", {"query": "x"}))
    assert r == {"ok": False, "output": "tool not available", "hint": "use run_task"}


def test_model_never_sees_browser_or_macro_tools(uia):
    names = {d["name"] for d in tier0.declarations()}
    assert names == {"open_app", "focus_window", "window_action", "show_desktop", "click", "scroll", "type_text", "press_keys"}


def test_default_model_sees_all_tools_but_not_macros():
    names = {d["name"] for d in tier0.declarations()}
    assert {"web_search", "open_url", "set_timer", "read_file", "click"} <= names
    assert not names & {"go_to", "refresh_tab", "select_tab"}


def test_default_routes_chrome_search_through_web_search(monkeypatch):
    seen = []
    patch(monkeypatch, "web_search", seen)
    assert tier0.try_run("Search for Yahoo in Chrome") == "web_search ok"
    assert seen == [("web_search", {"query": "Yahoo", "app": "chrome"})]
