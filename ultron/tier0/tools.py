import ctypes
import inspect
import math
import os
import random
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import webbrowser
from datetime import datetime
from pathlib import Path

from ultron import console
from ultron import memory
from ultron import config
from ultron.tier0 import places

TOOLS = {}


class Unhandled(ValueError):
    pass

ALIASES = {"chrome": "chrome", "edge": "msedge", "notepad": "notepad", "calculator": "calc", "excel": "excel",
           "word": "winword", "powerpoint": "powerpnt", "explorer": "explorer", "file explorer": "explorer", "paint": "mspaint"}
WAIT = 0.02
FRONT = {"open_app", "focus_window", "window_action", "show_desktop", "click", "scroll", "type_text", "press_keys",
         "media", "open_url", "search_site", "web_search", "research", "read_url", "see_screen", "look_in", "open_path",
         "save_place", "find_files", "add_todo", "list_todos", "complete_todo", "remember", "recall", "forget",
         "search_memory", "set_timer", "get_time", "clipboard_read", "clipboard_write", "draft_email", "calendar_event",
         "screenshot", "what_can_you_do", "save_note", "save_screen", "save_file", "search_knowledge", "forget_knowledge",
         "knowledge_stats"}
DEDUPE = {"open_app": 6, "focus_window": 4, "window_action": 2, "show_desktop": 3, "open_url": 20, "search_site": 20,
          "web_search": 20, "go_to": 20, "open_path": 20, "look_in": 3, "set_timer": 15, "add_todo": 20, "remember": 20,
          "draft_email": 30, "calendar_event": 30, "screenshot": 3, "see_screen": 3, "scroll": 1.5, "make_folder": 10,
          "devtools_open": 8, "devtools_launch": 15, "devtools_click": 3, "research": 30, "write_code": 60,
          "save_place": 10, "save_screen": 5, "save_file": 10, "move_path": 10, "copy_path": 10, "write_file": 5, "run_code": 5}
BROWSER_KEYS = {"chrome": "chrome.exe", "edge": "msedge.exe", "msedge": "msedge.exe", "firefox": "firefox.exe",
                "brave": "brave.exe", "opera": "opera.exe", "vivaldi": "vivaldi.exe"}


PRIVATE_ASKED = re.compile(r"incognito|in ?private|private (window|tab|mode|browsing)", re.I)
PRIVATE_KEYS = re.compile(r"(\{ctrl\}\{shift\}|\{shift\}\{ctrl\})\{?[np]\b", re.I)


NEW_WINDOW_ASKED = re.compile(r"new window|separate window|split ?screen|side by side", re.I)


def window_asked():
    from ultron import tasks
    info = tasks.current_task.get()
    return bool(info and NEW_WINDOW_ASKED.search(info.task))


def in_browser():
    _, windows = ui()
    return any(w["active"] and w["proc"].lower() in config.BROWSER_PROCS for w in windows.list_windows())


def guard_private(name, args):
    from ultron import tasks
    info = tasks.current_task.get()
    if info and PRIVATE_ASKED.search(info.task):
        return
    value = str(args.get("keys") or args.get("name") or args.get("target") or "")
    opens = name in ("click", "devtools_click") and PRIVATE_ASKED.search(value)
    if opens or (name in ("press_keys", "key") and PRIVATE_KEYS.search(value) and in_browser()):
        raise ValueError("incognito and private windows are blocked unless the user asks for one")


def tool(description, ui=False, model=True):
    def wrap(fn):
        TOOLS[fn.__name__] = {"fn": fn, "description": description, "ui": ui, "model": model}
        return fn
    return wrap


def is_front(name):
    return name in FRONT


def dedupe_for(name):
    return DEDUPE.get(name, 0)


def enabled(name):
    return name in TOOLS and (config.TOOLS_ENABLED is None or name in config.TOOLS_ENABLED)


def keys_safe(text):
    return "".join("{{}" if c == "{" else "{}}" if c == "}" else c for c in text.replace("\n", " "))


def wait_for(check, seconds, step=0.1):
    end = time.time() + seconds
    while True:
        value = check()
        if value:
            return value
        if time.time() > end:
            return None
        time.sleep(step)


def schema(name):
    types = {str: "STRING", int: "INTEGER", bool: "BOOLEAN", float: "NUMBER"}
    params = list(inspect.signature(TOOLS[name]["fn"]).parameters.values())
    if not params:
        return None
    return {"type": "OBJECT", "properties": {p.name: {"type": types[p.annotation]} for p in params},
            "required": [p.name for p in params if p.default is p.empty]}


def resolve(path):
    text = str(path).strip().strip('"')
    p = Path(text).expanduser()
    if not p.is_absolute():
        p = Path.home() / p
    return p.resolve()


def place(name):
    text = str(name or ".").strip().strip('"')
    if text in (".", ""):
        return resolve(Path.home())
    direct = Path(text).expanduser()
    if direct.is_absolute():
        return resolve(direct)
    found = places.resolve_place(text)
    if found:
        return resolve(found)
    raise Unhandled(f"I could not find a folder called {name}")


def destination(src, dst):
    s, d = resolve(src), resolve(dst)
    return s, d / s.name if d.is_dir() else d


def ui():
    import uiautomation as auto
    from ultron.desktop import windows
    return auto, windows


_apps = None


def start_menu():
    global _apps
    if _apps is None:
        _apps = {}
        for base in (os.getenv("PROGRAMDATA"), os.getenv("APPDATA")):
            if base:
                for link in Path(base, "Microsoft/Windows/Start Menu/Programs").rglob("*.lnk"):
                    _apps[link.stem.lower()] = str(link)
    return _apps


def _bind_task_window(hwnd):
    if not hwnd:
        return
    try:
        from ultron import tasks
        tasks.bind_window(hwnd)
    except Exception:
        pass


def _ensure_task_window():
    try:
        from ultron import tasks
        info = tasks.current_task.get()
        if not info or not info.needs_screen or not info.hwnd or not tasks.needs_split_screen():
            return
        _, windows = ui()
        fg = next((w for w in windows.list_windows() if w["active"]), None)
        if fg and fg["hwnd"] == info.hwnd:
            return
        target = next((w for w in windows.list_windows() if w["hwnd"] == info.hwnd), None)
        if target:
            windows.focus(target)
    except Exception:
        pass


@tool("Launch or focus a DESKTOP APPLICATION by its name (Chrome, Notepad, Spotify). Not for websites, folders or searches.", ui=True)
def open_app(name: str):
    key = re.sub(r"^(?:the|a|an)\s+|\s+(?:browser|app|application)$", "", name.lower().strip()).strip()
    key = key.replace("google chrome", "chrome").replace("microsoft edge", "edge")
    if re.search(r"\b(folder|directory|drive)\b", key) or key in places.FOLDER_WORDS:
        return open_path(re.sub(r"\b(folder|directory)\b", "", key).strip())
    _, windows = ui()
    target = ALIASES.get(key)
    found = windows.find_window(target or key, windows.list_windows())
    if found:
        windows.focus(found)
        _bind_task_window(found["hwnd"])
        return f"focused {name}"
    if not target:
        apps = start_menu()
        match = apps.get(key) or next((v for k, v in apps.items() if key in k), None)
        if not match:
            site = places.site_key(key)
            if site:
                return open_url(places.site_url(site))
            raise Unhandled(f"no app called {name}")
        target = match
    os.startfile(target)
    ready = wait_for(lambda: windows.find_window(ALIASES.get(key) or key, windows.list_windows()), 6, 0.3)
    if ready:
        _bind_task_window(ready["hwnd"])
    return f"opened {name}" if ready else f"opening {name}"


@tool("Bring an open window to the front", ui=True)
def focus_window(title: str):
    _, windows = ui()
    found = windows.find_window(title, windows.list_windows())
    if not found:
        raise Unhandled("no matching window")
    windows.focus(found)
    _bind_task_window(found["hwnd"])
    return f"focused {found['title'][:60]}"


@tool("minimize, maximize, restore or close the active window", ui=True)
def window_action(action: str):
    from ultron.desktop.win32_utils import user32
    hwnd = user32.GetForegroundWindow()
    if action == "close":
            user32.PostMessageW(hwnd, 0x0010, 0, 0)
    else:
        user32.ShowWindow(hwnd, {"minimize": 6, "maximize": 3, "restore": 9}[action])
    return action


def foreground():
    _, windows = ui()
    return next((w for w in windows.list_windows() if w["active"]), None)


def browser_key(app):
    key = (app or "").lower().replace("google ", "").replace("microsoft ", "").strip()
    if key in ("", "browser", "the browser", "web browser"):
        return ""
    return ALIASES.get(key, key)


def browser_windows(key=""):
    _, windows = ui()
    wins = [w for w in windows.list_windows() if w["proc"] in config.BROWSER_PROCS]
    return [w for w in wins if key in windows.stem(w["proc"])] if key else wins


def front(w):
    _, windows = ui()
    for _ in range(2):
        windows.focus(w)
        if wait_for(lambda: (foreground() or {}).get("hwnd") == w["hwnd"], 1.5):
            return foreground()
    raise RuntimeError(f"could not bring {w['title'][:40]} to the front")


def raise_browser(app=""):
    key = browser_key(app)
    wins = browser_windows(key)
    if not wins:
        for name in ([key] if key else list(config.BROWSER_DEFAULTS)):
            try:
                os.startfile(name)
                break
            except OSError:
                continue
        else:
            raise ValueError(f"could not start {key or 'a browser'}")
        wins = wait_for(lambda: browser_windows(key), 10, 0.25)
        if not wins:
            raise RuntimeError("the browser did not open a window")
    return front(next((w for w in wins if w["active"]), wins[0]))


def find_tab(target, app=""):
    auto, windows = ui()
    want = target.lower().strip()
    wins = sorted(browser_windows(browser_key(app)), key=lambda w: not w["active"])
    for w in wins:
        if want in w["title"].lower():
            return w, None
    for w in wins:
        if w["minimized"]:
            windows.focus(w)
        deadline = time.time() + 2
        for ctrl, _depth in auto.WalkControl(auto.ControlFromHandle(w["hwnd"]), maxDepth=10):
            if time.time() > deadline:
                break
            if ctrl.ControlTypeName == "TabItemControl" and want in (ctrl.Name or "").lower():
                return w, ctrl
    return None, None


def select_item(ctrl):
    try:
        ctrl.GetSelectionItemPattern().Select()
    except Exception:
        ctrl.Click(waitTime=WAIT)


def focus_tab(target, app=""):
    w, tab = find_tab(target, app)
    if not w:
        raise ValueError(f"no open browser tab matching {target}")
    front(w)
    if tab is not None:
        select_item(tab)
    want = target.lower().strip()
    title = wait_for(lambda: next((f["title"] for f in [foreground()] if f and want in f["title"].lower()), None), 2)
    if not title:
        raise RuntimeError(f"could not switch to the {target} tab")
    return title


@tool("Minimize every window to show the desktop", ui=True)
def show_desktop():
    _, windows = ui()
    from ultron.desktop.win32_utils import user32
    shown = [w for w in windows.list_windows() if not w["minimized"]]
    for w in shown:
        user32.ShowWindow(w["hwnd"], 6)
    wait_for(lambda: all(w["minimized"] for w in windows.list_windows()), 2)
    left = [w["title"][:30] for w in windows.list_windows() if not w["minimized"]]
    return f"minimized {len(shown) - len(left)} windows" + (f"; still open: {', '.join(left)}" if left else "")


@tool("Open text or a web address in a new browser tab through the address bar", ui=True, model=False)
def go_to(text: str, app: str = ""):
    auto, _ = ui()
    text = text.strip()
    if not text:
        raise ValueError("empty text")
    before = raise_browser(app)["title"]
    auto.SendKeys("{Ctrl}t", waitTime=0.5)
    auto.SendKeys("{Ctrl}l", waitTime=0.2)
    auto.SendKeys(keys_safe(text), interval=0.002, waitTime=WAIT)
    auto.SendKeys("{Del}{Enter}", waitTime=WAIT)

    def loaded():
        f = foreground()
        if f and f["proc"] in config.BROWSER_PROCS and f["title"] != before and "new tab" not in f["title"].lower():
            return f["title"]

    title = wait_for(loaded, 8, 0.2)
    if not title:
        raise RuntimeError(f"the browser did not load {text}")
    return f"opened {title[:60]}"


@tool("Switch to an open browser tab by part of its title", ui=True, model=False)
def select_tab(target: str, app: str = ""):
    return f"switched to {focus_tab(target, app)[:60]}"


@tool("Reload a browser tab, optionally the one whose title contains the target", ui=True, model=False)
def refresh_tab(target: str = "", app: str = ""):
    auto, _ = ui()
    if target.strip():
        title = focus_tab(target, app)
    else:
        wins = browser_windows(browser_key(app))
        if not wins:
            raise ValueError("no browser window is open")
        title = front(next((w for w in wins if w["active"]), wins[0]))["title"]
    auto.SendKeys("{F5}", waitTime=WAIT)
    return f"refreshed {title[:60]}"


def browser_exe(app=""):
    if os.name != "nt":
        return None
    key = browser_key(app)
    candidates = [key] if key else list(config.BROWSER_DEFAULTS)
    for cand in candidates:
        exe = BROWSER_KEYS.get(cand, cand if cand.endswith(".exe") else cand + ".exe")
        try:
            import winreg
            for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    with winreg.OpenKey(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                        val = winreg.QueryValue(k, None)
                        if val:
                            return val
                except OSError:
                    continue
        except ImportError:
            pass
        found = shutil.which(exe)
        if not found and cand == "vivaldi":
            local = Path(os.getenv("LOCALAPPDATA", ""), "Vivaldi/Application/vivaldi.exe")
            found = str(local) if local.is_file() else None
        if found:
            return found
    return None


def tab_names():
    auto, _ = ui()
    out = []
    for w in browser_windows():
        names, deadline = [], time.time() + 1.5
        try:
            for ctrl, _depth in auto.WalkControl(auto.ControlFromHandle(w["hwnd"]), maxDepth=10):
                if time.time() > deadline:
                    break
                if ctrl.ControlTypeName == "TabItemControl" and ctrl.Name:
                    names.append(ctrl.Name[:70])
        except Exception:
            pass
        out.append(f"{w['proc']} window '{w['title'][:60]}' tabs: {' | '.join(names) or 'not readable'}")
    return "\n".join(out) or "no browser window is open"


@tool("List every open browser window and its tabs. Check this before opening anything", ui=True)
def list_tabs():
    return tab_names()


def reuse_tab(url, app, info):
    parts = urllib.parse.urlparse(url)
    wanted = info.opened.get(url) if info else None
    if not wanted and parts.path in ("", "/") and not parts.query:
        host = parts.netloc.lower().removeprefix("www.")
        wanted = "gmail" if host == "mail.google.com" else host.split(".")[0]
    if not wanted:
        return None
    try:
        return focus_tab(wanted, app)
    except Exception:
        return None


def browse(url, app="", new_window=False):
    from ultron import tasks
    info = tasks.current_task.get()
    if not window_asked():
        title = reuse_tab(url, app, info)
        if title:
            return title
    track = info is not None and info.needs_screen
    before = set()
    if track:
        try:
            before = {w["hwnd"] for w in browser_windows(browser_key(app))}
        except Exception:
            before = set()
    owned = tasks.owned_hwnds(info) if track else set()
    separate = window_asked()
    if not separate:
        try:
            wins = browser_windows(browser_key(app) or config.BROWSER)
            if wins and not any(w["active"] for w in wins):
                front(wins[0])
        except Exception:
            pass
    exe = browser_exe(app) or (browser_exe(config.BROWSER) if separate else None)
    if exe:
        flag = "-new-window" if "firefox" in exe.lower() else "--new-window"
        cmd = [exe, flag, url] if separate else [exe, url]
        subprocess.Popen(cmd)
    else:
        webbrowser.open(url, new=1 if separate else 0)
    if track:
        try:
            def find_win():
                wins = browser_windows(browser_key(app))
                fresh = [w for w in wins if w["hwnd"] not in before]
                if fresh:
                    return fresh[0]["hwnd"]
                if not separate and wins:
                    unowned = [w for w in wins if w["hwnd"] not in owned]
                    if unowned:
                        return next((w["hwnd"] for w in unowned if w["active"]), unowned[0]["hwnd"])
                return None

            hwnd = wait_for(find_win, 4.0 if separate or not before else 1.0, 0.2)
            if hwnd:
                tasks.bind_window(hwnd, info)
        except Exception:
            pass
    if info:
        try:
            title = wait_for(lambda: next((w["title"] for w in [foreground()] if w and w["proc"] in config.BROWSER_PROCS
                                           and "new tab" not in w["title"].lower()), None), 3)
            if title:
                info.opened[url] = title.rsplit(" - ", 1)[0][:60].lower()
        except Exception:
            pass


@tool("Open a web address (URL) in the browser. Use for websites, not for desktop apps. Opens a tab in the current window; a new window only if the user asked for one.")
def open_url(url: str = "", app: str = "", new_window: bool = False):
    url = (url or clipboard_read()).strip()
    site = places.site_key(url)
    if site:
        url = places.site_url(site)
    if "://" not in url:
        url = "https://" + url
    parts = urllib.parse.urlparse(url)
    if parts.scheme not in ("http", "https") or "." not in parts.netloc or " " in url:
        raise ValueError("not a web link")
    if browse(url, app, new_window=new_window):
        return f"switched to the already open {parts.netloc} tab; continue there"
    return f"opened {parts.netloc}"


@tool("Search INSIDE a specific website (youtube, amazon, github, maps, wikipedia, reddit, spotify, imdb, flipkart, x, stackoverflow, ...) and show its results page")
def search_site(site: str, query: str, app: str = ""):
    url = places.site_url(site, query)
    if not url:
        url = "https://www.google.com/search?q=" + urllib.parse.quote_plus(f"{query} {site}")
        browse(url, app)
        return f"{site} is not a known site, so I googled '{query} {site}'"
    browse(url, app)
    return f"searching {places.site_key(site)} for {query}"


@tool("Show a Google results page in the browser. Only when the user wants to SEE results; to learn an answer use research")
def web_search(query: str, app: str = ""):
    browse("https://www.google.com/search?q=" + urllib.parse.quote_plus(query), app)
    return f"searching {query}"


@tool("Click a visible button, link or item by its on-screen name", ui=True)
def click(name: str, double: bool = False):
    _ensure_task_window()
    auto, _ = ui()
    want, partial, deadline = name.lower().strip(), None, time.time() + 0.8
    if not want:
        raise ValueError("empty name")
    for ctrl, _depth in auto.WalkControl(auto.GetForegroundControl(), maxDepth=40):
        if time.time() > deadline:
            break
        label = (ctrl.Name or "").lower().strip()
        if want in label and not ctrl.IsOffscreen:
            if label == want:
                partial = ctrl
                break
            partial = partial or ctrl
    if partial is None:
        raise Unhandled(f"cannot see {name}")
    r = partial.BoundingRectangle
    for _ in range(2 if double else 1):
        auto.Click(r.xcenter(), r.ycenter(), waitTime=WAIT)
    return f"clicked {partial.Name[:60]}"


def foreground_class():
    buf = ctypes.create_unicode_buffer(64)
    ctypes.windll.user32.GetClassNameW(ctypes.windll.user32.GetForegroundWindow(), buf, 64)
    return buf.value


@tool("Attach files to the open email or upload form. paths: full file paths separated by |", ui=True)
def attach_files(paths: str):
    files = [resolve(p) for p in paths.split("|") if p.strip()]
    missing = [str(f) for f in files if not f.is_file()]
    if not files or missing:
        raise ValueError(f"file not found: {', '.join(missing) or paths}")
    click("Attach files")
    auto, _ = ui()
    if not wait_for(lambda: foreground_class() == "#32770", 6):
        raise ValueError("the file picker did not open")
    auto.SendKeys("{Alt}n", waitTime=0.2)
    auto.SendKeys(keys_safe(" ".join(f'"{f}"' for f in files)), interval=0.005)
    auto.SendKeys("{Enter}", waitTime=1.5)
    return f"picked {len(files)} file(s); check the screen to confirm they are attached"


def scroll_plan(amount, rng=random):
    count = max(1, min(int(amount), 30))
    plan = []
    for i in range(count):
        t = i / max(1, count - 1)
        base = 0.22 - 0.15 * math.sin(math.pi * t)
        delay = max(0.05, base * rng.uniform(0.8, 1.35))
        if i and i % rng.randint(4, 6) == 0:
            delay += rng.uniform(0.2, 0.5)
        plan.append(round(delay, 3))
    total = sum(plan)
    if total > config.SCROLL_MAX_SECONDS:
        plan = [round(d * config.SCROLL_MAX_SECONDS / total, 3) for d in plan]
    return plan


def aim_cursor(auto):
    try:
        rect = auto.GetForegroundControl().BoundingRectangle
        x, y = auto.GetCursorPos()
        if not (rect.left <= x <= rect.right and rect.top <= y <= rect.bottom):
            auto.MoveTo(rect.xcenter(), rect.ycenter(), moveSpeed=4, waitTime=0.05)
    except Exception:
        pass


@tool("Scroll up or down slowly like a person. amount is in small steps: 2 is a bit, 3 is normal, 8 is a lot", ui=True)
def scroll(direction: str, amount: int = 0):
    _ensure_task_window()
    auto, _ = ui()
    steps = int(amount) if amount else config.SCROLL_DEFAULT
    wheel = auto.WheelUp if direction == "up" else auto.WheelDown
    aim_cursor(auto)
    for delay in scroll_plan(steps):
        wheel(wheelTimes=1, waitTime=0)
        time.sleep(delay)
    return f"scrolled {direction} {steps} steps"


@tool("Type text into the focused field", ui=True)
def type_text(text: str, enter: bool = False):
    _ensure_task_window()
    auto, _ = ui()
    auto.SendKeys(keys_safe(text) + ("{Enter}" if enter else ""), interval=0.002, waitTime=WAIT)
    return "typed"


@tool("Press keys in uiautomation syntax such as {Ctrl}t or {Enter}", ui=True)
def press_keys(keys: str):
    _ensure_task_window()
    auto, _ = ui()
    auto.SendKeys(keys, waitTime=WAIT)
    return f"pressed {keys}"


@tool("play_pause, next, previous, volume_up, volume_down or mute")
def media(action: str):
    from ultron.desktop.win32_utils import user32
    vk = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1, "volume_up": 0xAF, "volume_down": 0xAE, "mute": 0xAD}[action]
    for _ in range(5 if action.startswith("volume") else 1):
        user32.keybd_event(vk, 0, 0, 0)
        user32.keybd_event(vk, 0, 2, 0)
    return action


@tool("Set the system volume to a percentage from 0 to 100")
def set_volume(level: int):
    from ultron.desktop.win32_utils import user32
    pct = max(0, min(100, int(level)))
    for _ in range(50):
        user32.keybd_event(0xAE, 0, 0, 0)
        user32.keybd_event(0xAE, 0, 2, 0)
    for _ in range(round(pct / 2)):
        user32.keybd_event(0xAF, 0, 0, 0)
        user32.keybd_event(0xAF, 0, 2, 0)
    return f"volume set to {pct}%"


@tool("Save a screenshot")
def screenshot():
    from PIL import ImageGrab
    path = config.DATA_DIR / f"shot-{datetime.now():%Y%m%d-%H%M%S}.png"
    ImageGrab.grab(all_screens=True).save(path)
    return str(path)


def human_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024


def listing(p, limit=80):
    if p.is_file():
        return f"{p} is a file, {human_size(p.stat().st_size)}"
    items = sorted(p.iterdir(), key=lambda c: (not c.is_dir(), c.name.lower()))
    folders = [c for c in items if c.is_dir()]
    lines = []
    for c in items[:limit]:
        try:
            lines.append(c.name + "/" if c.is_dir() else f"{c.name} ({human_size(c.stat().st_size)})")
        except OSError:
            lines.append(c.name)
    more = f" (showing {limit})" if len(items) > limit else ""
    return f"{p}: {len(folders)} folders, {len(items) - len(folders)} files{more}\n" + "\n".join(lines)


@tool("List what is inside a folder given a path or a plain name like movies, downloads, documents")
def list_dir(path: str = "."):
    return listing(place(path))


@tool("Look inside a folder by name (movies, downloads, documents, pictures, music, desktop, D drive, or a path) and report what is in it; open_window also opens it in File Explorer")
def look_in(place_name: str, open_window: bool = False):
    p = place(place_name)
    memory.alias_put(place_name, p)
    if open_window:
        os.startfile(p)
    return listing(p)


@tool("Remember where a named place is, for example save_place(movies, D:\\Films)")
def save_place(name: str, path: str):
    p = Path(path).expanduser()
    if not p.exists():
        raise ValueError(f"{path} does not exist")
    memory.alias_put(name, p)
    return f"{name} is now {p}"


@tool("Find files by part of the name")
def find_files(name: str, path: str = "."):
    found, deadline = [], time.time() + 3
    for root, dirs, files in os.walk(place(path)):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("AppData", "node_modules")]
        found += [os.path.join(root, f) for f in files if name.lower() in f.lower()]
        if len(found) >= 20 or time.time() > deadline:
            break
    return found[:20]


@tool("Create a folder")
def make_folder(path: str):
    resolve(path).mkdir(parents=True, exist_ok=True)
    return f"created {path}"


@tool("Read a text file")
def read_file(path: str):
    with resolve(path).open(encoding="utf-8", errors="replace") as f:
        return f.read(4000)


@tool("Write a text file")
def write_file(path: str, content: str):
    p = resolve(path)
    p.write_text(content, encoding="utf-8")
    return f"wrote {p.name}"


@tool("Move or rename a file or folder")
def move_path(source: str, target: str):
    s, d = destination(source, target)
    if d.is_dir():
        raise ValueError(f"{d} already exists as a folder")
    shutil.move(s, d)
    return f"moved to {d}"


@tool("Copy a file or folder")
def copy_path(source: str, target: str):
    s, d = destination(source, target)
    shutil.copytree(s, d) if s.is_dir() else shutil.copy2(s, d)
    return f"copied to {d}"


@tool("Send a file or folder to the Recycle Bin")
def delete_path(path: str):
    from send2trash import send2trash
    p = resolve(path)
    send2trash(str(p))
    return f"recycled {p.name}"


@tool("Open a file or folder in File Explorer by path or plain name like movies or downloads")
def open_path(path: str):
    p = place(path)
    os.startfile(p)
    return f"opened {p.name}"


@tool("Add a to-do")
def add_todo(text: str):
    memory.query("INSERT INTO todos(text) VALUES(?)", (text,))
    return f"added {text}"


@tool("List open to-dos")
def list_todos():
    return [f"{i}. {t}" for i, t in memory.query("SELECT id, text FROM todos WHERE done = 0")]


@tool("Mark a to-do done by its number")
def complete_todo(number: int):
    memory.query("UPDATE todos SET done = 1 WHERE id = ?", (number,))
    return f"completed {number}"


@tool("Store a fact the user asked to remember")
def remember(fact: str):
    memory.remember(fact)
    return "remembered"


@tool("Search remembered facts")
def recall(query: str):
    return memory.recall(query)


@tool("Forget a remembered fact")
def forget(fact: str):
    return f"forgot {memory.forget(fact)} facts"


@tool("Search everything Ultron remembers: facts, earlier conversations, past tasks")
def search_memory(query: str):
    return memory.search_all(query) or "nothing found"


@tool("Start a timer")
def set_timer(minutes: int, label: str = "timer"):
    def ring():
        console.warn(f"timer finished: {label}")
        if os.name == "nt":
            import winsound
            winsound.MessageBeep()
    timer = threading.Timer(minutes * 60, ring)
    timer.daemon = True
    timer.start()
    return f"timer set for {minutes} minutes"


@tool("Current date and time")
def get_time():
    return f"{datetime.now():%A %d %B, %I:%M %p}"


@tool("Read the clipboard")
def clipboard_read():
    import pyperclip
    return pyperclip.paste()[:4000]


@tool("Copy text to the clipboard")
def clipboard_write(text: str):
    import pyperclip
    pyperclip.copy(text)
    return "copied"


@tool("Open an email draft without sending it")
def draft_email(to: str, subject: str, body: str):
    q = urllib.parse.urlencode({"subject": subject, "body": body}, quote_via=urllib.parse.quote)
    webbrowser.open(f"mailto:{urllib.parse.quote(to, safe='@,.')}?{q}")
    return "draft opened"


@tool("Open a calendar event draft; times as YYYYMMDDTHHMMSS")
def calendar_event(title: str, start: str, end: str):
    q = urllib.parse.urlencode({"action": "TEMPLATE", "text": title, "dates": f"{start}/{end}"})
    webbrowser.open("https://calendar.google.com/calendar/render?" + q)
    return "event draft opened"