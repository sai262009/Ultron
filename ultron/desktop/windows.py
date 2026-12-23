import ctypes
import os
from ctypes import wintypes

try:
    from ultron.desktop.win32_utils import bring_to_front, is_cloaked, process_name, user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowW.restype = wintypes.HWND
except Exception:
    user32 = None

ALIASES = {"msedge": "microsoft edge", "code": "visual studio code",
           "explorer": "file explorer", "windowsterminal": "terminal",
           "applicationframehost": "", "calculatorapp": "calculator"}
SKIP_TITLES = {"Program Manager", "Windows Input Experience", "Microsoft Text Input Application"}


def list_windows():
    wins, own, fg = [], os.getpid(), user32.GetForegroundWindow()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        try:
            if not user32.IsWindowVisible(hwnd) or is_cloaked(hwnd):
                return True
            n = user32.GetWindowTextLengthW(hwnd)
            if n == 0:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if buf.value in SKIP_TITLES:
                return True
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == own:
                return True
            wins.append({"hwnd": hwnd, "title": buf.value, "proc": process_name(pid.value).lower(),
                         "minimized": bool(user32.IsIconic(hwnd)), "active": hwnd == fg})
        except Exception:
            pass
        return True

    user32.EnumWindows(visit, 0)
    return wins


def stem(proc):
    return proc.rsplit(".", 1)[0]


def find_window(query, wins):
    q = query.lower().strip()
    if not q:
        return None
    for w in wins:
        if q in w["title"].lower() or q in stem(w["proc"]) or q in ALIASES.get(stem(w["proc"]), "\0"):
            return w
    return None


def match_button(name, wins):
    n = name.lower().split(" - ")[0].strip()
    compact = n.replace(" ", "")
    if not n:
        return None
    for w in wins:
        s = stem(w["proc"])
        if (s and (s in compact or compact in s)) or ALIASES.get(s) == n or n in w["title"].lower():
            return w
    return None


def describe(wins):
    active = next((w for w in wins if w["active"]), None)
    lines = ["ACTIVE WINDOW: " + (f'"{active["title"]}" ({active["proc"]})' if active else "none")]
    others = [f'"{w["title"][:60]}" ({w["proc"]}){" [minimized]" if w["minimized"] else ""}'
              for w in wins if not w["active"]]
    lines.append("OTHER OPEN WINDOWS: " + (", ".join(others) if others else "none"))
    return "\n".join(lines)


def focus(w):
    bring_to_front(w["hwnd"])


def in_taskbar(x, y):
    for cls in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        h = user32.FindWindowW(cls, None)
        if h:
            r = wintypes.RECT()
            user32.GetWindowRect(h, ctypes.byref(r))
            if r.left <= x <= r.right and r.top <= y <= r.bottom:
                return True
    return False


def work_area():
    """Return usable primary monitor rect (left, top, right, bottom) excluding taskbar."""
    if user32 is not None:
        rect = wintypes.RECT()
        try:
            if user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
                if rect.right > rect.left and rect.bottom > rect.top:
                    return rect.left, rect.top, rect.right, rect.bottom
        except Exception:
            pass
    return 0, 0, 1920, 1080


def tile_rects(count, area=None):
    """Compute split-screen rectangles (left, top, right, bottom) for `count` windows."""
    left, top, right, bottom = area or work_area()
    if count <= 0:
        return []
    if count == 1:
        return [(left, top, right, bottom)]
    mid_x = left + (right - left) // 2
    mid_y = top + (bottom - top) // 2
    if count == 2:
        return [
            (left, top, mid_x, bottom),
            (mid_x, top, right, bottom),
        ]
    if count == 3:
        return [
            (left, top, mid_x, bottom),
            (mid_x, top, right, mid_y),
            (mid_x, mid_y, right, bottom),
        ]
    grid = [
        (left, top, mid_x, mid_y),
        (mid_x, top, right, mid_y),
        (left, mid_y, mid_x, bottom),
        (mid_x, mid_y, right, bottom),
    ]
    return [grid[i % 4] for i in range(count)]


def move_window(hwnd, rect):
    """Restore and move/resize a window into rect=(left, top, right, bottom) without stealing focus."""
    if user32 is None or not hwnd:
        return False
    left, top, right, bottom = rect
    w, h = right - left, bottom - top
    if w <= 0 or h <= 0:
        return False
    try:
        if user32.IsIconic(hwnd) or user32.IsZoomed(hwnd):
            user32.ShowWindow(hwnd, 9)
        return bool(user32.SetWindowPos(hwnd, 0, left, top, w, h, 0x0004 | 0x0010))
    except Exception:
        return False


def tile_windows(hwnds, area=None):
    """Tile 2+ window handles into split-screen slots. Returns list of (hwnd, rect)."""
    unique = []
    for h in hwnds:
        if h and h not in unique:
            unique.append(h)
    if len(unique) < 2:
        return []
    rects = tile_rects(len(unique), area)
    placed = []
    for h, rect in zip(unique, rects):
        move_window(h, rect)
        placed.append((h, rect))
    return placed
