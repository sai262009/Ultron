from types import SimpleNamespace

import pytest

from ultron import config
from ultron.tier0 import tools


class Chrome:
    def __init__(self, tabs):
        self.hwnd = 100
        self.tabs = list(tabs)
        self.current = 0
        self.active = False
        self.minimized = False
        self.typed = ""
        self.fresh = False
        self.reloads = 0
        self.keys = []
        self.noop = False

    @property
    def title(self):
        return self.tabs[self.current] + " - Google Chrome"

    def row(self):
        return {"hwnd": self.hwnd, "title": self.title, "proc": "chrome.exe", "minimized": self.minimized, "active": self.active}


class Tab:
    ControlTypeName = "TabItemControl"

    def __init__(self, chrome, index):
        self.chrome, self.index, self.Name = chrome, index, chrome.tabs[index]

    def GetSelectionItemPattern(self):
        return SimpleNamespace(Select=lambda: setattr(self.chrome, "current", self.index))

    def Click(self, **_):
        self.chrome.current = self.index


class Auto:
    def __init__(self, chrome):
        self.chrome = chrome

    def SendKeys(self, keys, **_):
        c = self.chrome
        c.keys.append(keys)
        if not c.active or c.noop:
            return
        if keys == "{Ctrl}t":
            c.tabs.append("New Tab")
            c.current, c.fresh, c.typed = len(c.tabs) - 1, True, ""
        elif keys == "{F5}":
            c.reloads += 1
        elif keys == "{Del}{Enter}" and c.fresh:
            c.tabs[c.current], c.fresh = f"{c.typed} - Google Search", False
        elif keys not in ("{Ctrl}l",):
            c.typed += keys

    def ControlFromHandle(self, hwnd):
        return self.chrome

    def WalkControl(self, root, maxDepth=0):
        for i in range(len(root.tabs)):
            yield Tab(root, i), 3


class Windows:
    def __init__(self, chrome):
        self.chrome = chrome

    def list_windows(self):
        return [self.chrome.row()]

    def focus(self, w):
        self.chrome.active, self.chrome.minimized = True, False

    def find_window(self, query, wins):
        return None

    def stem(self, proc):
        return proc.rsplit(".", 1)[0]


@pytest.fixture
def chrome(monkeypatch):
    c = Chrome(["Inbox", "Yahoo | Mail, Weather, Search", "Docs"])
    c.active = True
    monkeypatch.setattr(tools, "ui", lambda: (Auto(c), Windows(c)))
    monkeypatch.setattr(tools.time, "sleep", lambda s: None)
    monkeypatch.setattr(tools.os, "startfile", lambda name: None, raising=False)
    return c


def test_refresh_named_tab_switches_then_reloads(chrome):
    out = tools.refresh_tab("Yahoo", "browser")
    assert chrome.current == 1 and chrome.reloads == 1
    assert out.startswith("refreshed Yahoo")


def test_refresh_unknown_tab_fails_loudly(chrome):
    with pytest.raises(ValueError, match="no open browser tab"):
        tools.refresh_tab("Reddit")
    assert chrome.reloads == 0


def test_refresh_current_page(chrome):
    assert tools.refresh_tab().startswith("refreshed Inbox")
    assert chrome.reloads == 1


def test_select_tab_restores_minimized_window(chrome):
    chrome.active, chrome.minimized = False, True
    tools.select_tab("docs")
    assert chrome.current == 2 and chrome.active and not chrome.minimized


def test_go_to_searches_in_new_tab_and_verifies(chrome):
    out = tools.go_to("Yahoo", "chrome")
    assert chrome.keys[:2] == ["{Ctrl}t", "{Ctrl}l"]
    assert out.startswith("opened Yahoo - Google Search")
    assert len(chrome.tabs) == 4


def test_go_to_reports_failure_when_nothing_loads(chrome):
    chrome.noop = True
    with pytest.raises(RuntimeError, match="did not load"):
        tools.go_to("Yahoo")


def test_go_to_escapes_braces(chrome):
    tools.go_to("a{b}")
    assert "a{{}b{}}" in chrome.keys


def test_open_app_with_a_website_name_opens_the_site(chrome, monkeypatch):
    monkeypatch.setattr(tools, "_apps", {})
    monkeypatch.setattr(tools, "open_url", lambda url, app="": f"went {url}")
    assert tools.open_app("youtube") == "went " + tools.places.site_url("youtube")


def test_show_desktop_minimizes_everything(monkeypatch):
    rows = [{"hwnd": i, "title": f"w{i}", "proc": "x.exe", "minimized": False, "active": i == 1} for i in (1, 2, 3)]

    class W:
        def list_windows(self):
            return rows

    class User32:
        def ShowWindow(self, hwnd, cmd):
            assert cmd == 6
            next(r for r in rows if r["hwnd"] == hwnd)["minimized"] = True

    import types, sys
    stub = types.ModuleType("ultron.desktop.win32_utils")
    stub.user32 = User32()
    monkeypatch.setitem(sys.modules, "ultron.desktop.win32_utils", stub)
    monkeypatch.setattr(tools, "ui", lambda: (None, W()))
    assert tools.show_desktop() == "minimized 3 windows"


def test_uia_only_tool_surface(uia):
    names = {n for n in tools.TOOLS if tools.enabled(n)}
    assert names == config.UIA_TOOLS
    for gone in ("web_search", "open_url", "draft_email", "calendar_event", "screenshot", "clipboard_read",
                 "read_file", "write_file", "delete_path"):
        assert not tools.enabled(gone)


def test_default_enables_every_tool():
    assert all(tools.enabled(n) for n in tools.TOOLS)
    assert {"web_search", "open_url", "read_file", "screenshot", "set_timer"} <= set(tools.TOOLS)
