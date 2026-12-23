import pytest

from ultron.tier0 import router

CASES = [
    ("Search for Yahoo in Chrome.", [["web_search", {"query": "Yahoo", "app": "chrome"}]]),
    ("search in chrome for cats", [["web_search", {"app": "chrome", "query": "cats"}]]),
    ("google salt and pepper", [["web_search", {"query": "salt and pepper"}]]),
    ("open yahoo.com in edge", [["open_url", {"url": "yahoo.com", "app": "edge"}]]),
    ("search for sidemen in youtube", [["search_site", {"site": "youtube", "query": "sidemen"}]]),
    ("search for sidemen on youtube in chrome", [["search_site", {"site": "youtube", "query": "sidemen", "app": "chrome"}]]),
    ("search cats in the garden", [["web_search", {"query": "cats in the garden"}]]),
    ("search for cats and open the first result", []),
    ("see movies folder", [["look_in", {"place_name": "movies"}]]),
    ("open the movies folder", [["open_path", {"path": "movies"}]]),
    ("what's on my screen", [["see_screen", {}]]),
    ("scroll down a bit", [["scroll", {"direction": "down", "amount": 2}]]),
    ("Refresh the Yahoo tab in the browser.", [["refresh_tab", {"target": "Yahoo", "app": "browser"}]]),
    ("Refresh Yahoo tab.", [["refresh_tab", {"target": "Yahoo"}]]),
    ("reload this page", [["refresh_tab", {}]]),
    ("Switch to the Yahoo tab", [["select_tab", {"target": "Yahoo"}]]),
    ("Focus on the desktop", [["show_desktop", {}]]),
    ("Focus on desktop.", [["show_desktop", {}]]),
    ("Focus on desktop and open Chrome", [["show_desktop", {}], ["open_app", {"name": "Chrome"}]]),
    ("switch to notepad", [["focus_window", {"title": "notepad"}]]),
    ("open Chrome", [["open_app", {"name": "Chrome"}]]),
    ("type hello and then press enter", [["type_text", {"text": "hello and then press enter"}]]),
]


@pytest.mark.parametrize("text,expected", CASES)
def test_route(text, expected):
    assert router.route(text) == expected


@pytest.mark.parametrize("text", ["set a timer for 5 minutes", "remember that I like tea", "list files",
                                  "what time is it", "volume up", "delete notes.txt"])
def test_non_uia_tools_do_not_route(text, uia):
    assert router.route(text) == []


@pytest.mark.parametrize("text,name", [("set a timer for 5 minutes", "set_timer"), ("remember that I like tea", "remember"),
                                       ("list files", "list_dir"), ("volume up", "media"), ("open the link", "open_url")])
def test_all_tools_route_by_default(text, name):
    assert router.route(text)[0][0] == name


def test_scroll_plan_is_slow_and_bounded():
    from ultron.tier0 import tools
    plan = tools.scroll_plan(8)
    assert len(plan) == 8 and all(d >= 0.05 for d in plan) and sum(plan) <= 9
