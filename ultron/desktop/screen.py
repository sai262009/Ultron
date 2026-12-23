import os
import time

import uiautomation as auto

from ultron import console
from ultron import config
from ultron.desktop.win32_utils import get_monitors, is_cloaked, process_name, user32


class Registry:
    def __init__(self):
        self.items = {}
        self.counter = 0

    def reset(self):
        self.items = {}
        self.counter = 0

    def add(self, ctrl):
        self.counter += 1
        self.items[self.counter] = ctrl
        return self.counter

    def get(self, element_id):
        try:
            return self.items.get(int(element_id))
        except (TypeError, ValueError):
            return None


registry = Registry()


class ScanState:
    def __init__(self, budget=None, max_nodes=None):
        self.nodes = 0
        budget = config.WINDOW_TIME_BUDGET if budget is None else budget
        self.deadline = (time.time() + budget) if budget else None
        self.max_nodes = config.MAX_NODES_PER_WINDOW if max_nodes is None else max_nodes
        self.stopped = False

    def should_stop(self):
        if self.max_nodes and self.nodes >= self.max_nodes:
            self.stopped = True
        elif self.deadline and time.time() > self.deadline:
            self.stopped = True
        return self.stopped


def clean(text, limit):
    text = (text or "").replace("\r", " ").replace("\n", " ").strip()
    if limit and len(text) > limit:
        text = text[:limit] + "..."
    return text


def describe(ctrl):
    try:
        ctype = ctrl.ControlTypeName.replace("Control", "")
        name = clean(ctrl.Name, config.NAME_MAX_CHARS)

        value = ""
        if ctype in ("Edit", "Document", "ComboBox"):
            try:
                pattern = ctrl.GetValuePattern()
                if pattern:
                    value = clean(pattern.Value, config.VALUE_MAX_CHARS)
            except Exception:
                pass

        if not name and not value and ctype not in config.INTERACTIVE_TYPES:
            return None

        line = ctype
        if name:
            line += f' "{name}"'
        if value:
            line += f' value="{value}"'

        r = ctrl.BoundingRectangle
        if r and r.width() > 0 and r.height() > 0:
            line += f" @({r.xcenter()},{r.ycenter()}) [{r.left},{r.top},{r.right},{r.bottom}]"

        try:
            if not ctrl.IsEnabled:
                line += " (disabled)"
        except Exception:
            pass
        try:
            if ctrl.HasKeyboardFocus:
                line += " (focused)"
        except Exception:
            pass
        return line
    except Exception:
        return None


def walk(ctrl, depth, indent, out, state):
    if depth > config.MAX_DEPTH or state.should_stop():
        return
    try:
        if ctrl.IsOffscreen:
            return
    except Exception:
        pass

    line = describe(ctrl)
    next_indent = indent
    if line:
        element_id = registry.add(ctrl)
        out.append("  " * indent + f"#{element_id} " + line)
        state.nodes += 1
        next_indent = indent + 1

    try:
        children = ctrl.GetChildren()
    except Exception:
        return
    for child in children:
        if state.should_stop():
            return
        walk(child, depth + 1, next_indent, out, state)


def scan_window(win, budget=None, max_nodes=None):
    out = []
    state = ScanState(budget, max_nodes)
    walk(win, 0, 0, out, state)
    if state.stopped:
        out.append("...[scan stopped: node/time limit reached for this window]")
    return "\n".join(out), state.nodes


def collect_taskbar_buttons(win):
    found = {}

    def rec(c, depth):
        if depth > config.MAX_DEPTH:
            return
        try:
            if c.ControlTypeName == "ButtonControl" and c.Name:
                r = c.BoundingRectangle
                if r and r.width() > 0 and r.height() > 0:
                    key = (clean(c.Name, config.NAME_MAX_CHARS), r.left, r.top)
                    found[key] = (r, c)
            kids = c.GetChildren()
        except Exception:
            return
        for k in kids:
            rec(k, depth + 1)

    rec(win, 0)
    items = sorted(found.items(), key=lambda kv: (kv[0][2], kv[0][1]))
    return [(k[0], v[0], v[1]) for k, v in items]


def capture_screen(scope="all", agent_cursor=None, full=False):
    started = time.time()
    registry.reset()
    per_window = config.FULL_SCAN_WINDOW_CHARS if full else config.PER_WINDOW_CHARS
    max_total = config.FULL_SCAN_TOTAL_CHARS if full else config.MAX_TOTAL_CHARS
    budget = config.FULL_SCAN_SECONDS if full else None
    node_cap = config.FULL_SCAN_NODES if full else None
    root = auto.GetRootControl()
    own_pid = os.getpid()

    fg_hwnd = user32.GetForegroundWindow()

    monitors = get_monitors()
    header = [f"SCREEN DUMP captured {time.strftime('%Y-%m-%d %H:%M:%S')} (scope={scope})"]
    for i, m in enumerate(monitors, 1):
        header.append(f"Monitor {i}: [{m[0]},{m[1]},{m[2]},{m[3]}]  ({m[2]-m[0]}x{m[3]-m[1]})")
    try:
        x, y = auto.GetCursorPos()
        header.append(f"User's real mouse cursor: ({x},{y})")
    except Exception:
        pass
    if agent_cursor:
        header.append(f"Your virtual cursor: ({agent_cursor[0]},{agent_cursor[1]})")
    header.append('Format: #id Type "name" @(click_x,click_y) [left,top,right,bottom]')

    sections = []
    minimized = []
    taskbar_buttons = []
    total_nodes = 0

    try:
        top_windows = root.GetChildren()
    except Exception as e:
        return f"[UIA error: could not list windows: {e}]"

    for z, win in enumerate(top_windows):
        try:
            if win.ProcessId == own_pid:
                continue

            hwnd = win.NativeWindowHandle
            cls = win.ClassName or ""
            title = clean(win.Name, config.NAME_MAX_CHARS)

            if hwnd and not user32.IsWindowVisible(hwnd):
                continue
            if hwnd and is_cloaked(hwnd):
                continue
            if hwnd and user32.IsIconic(hwnd):
                if title:
                    minimized.append(f'"{title}" ({process_name(win.ProcessId)})')
                continue

            r = win.BoundingRectangle
            if not r or r.width() <= 0 or r.height() <= 0:
                continue

            if cls in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
                kind, priority = "TASKBAR", 1
            elif cls in ("Progman", "WorkerW"):
                kind, priority = "DESKTOP", 99
            else:
                kind, priority = "WINDOW", 2

            is_active = bool(hwnd) and hwnd == fg_hwnd
            if is_active:
                priority = 0

            if scope == "active" and not is_active and kind != "TASKBAR":
                continue

            console.debug(f"scanning {kind} {title or cls!r}")
            body, nodes = ("", 0) if kind == "TASKBAR" else scan_window(win, budget, node_cap)
            if kind == "TASKBAR":
                taskbar_buttons.extend(collect_taskbar_buttons(win))
            total_nodes += nodes
            if cls in ("Progman", "WorkerW") and nodes == 0:
                continue

            state = "maximized" if hwnd and user32.IsZoomed(hwnd) else "normal"
            head = (
                f'=== {kind} z={z}{" ACTIVE" if is_active else ""} "{title}" '
                f"app={process_name(win.ProcessId)} class={cls} state={state} "
                f"[{r.left},{r.top},{r.right},{r.bottom}] ==="
            )
            sections.append((priority, z, title or cls, head + "\n" + body))
        except Exception:
            continue

    sections.sort(key=lambda s: (s[0], s[1]))

    parts = ["\n".join(header)]
    used = len(parts[0])
    omitted = []
    for _, _, title, text in sections:
        if per_window and len(text) > per_window:
            text = text[:per_window] + "\n...[window text truncated]"
        if max_total and used + len(text) > max_total:
            remaining = max_total - used
            if remaining > 800:
                parts.append(text[:remaining] + "\n...[truncated: size limit]")
                used = max_total
            else:
                omitted.append(title)
            continue
        parts.append(text)
        used += len(text)

    if taskbar_buttons:
        tb_lines = ["=== TASKBAR APP LIST (left to right: pinned + running) ==="]
        for name, r, ctrl in taskbar_buttons:
            element_id = registry.add(ctrl)
            tb_lines.append(
                f'- #{element_id} "{name}" @({r.xcenter()},{r.ycenter()}) [{r.left},{r.top},{r.right},{r.bottom}]'
            )
        parts.insert(1, "\n".join(tb_lines))
        console.debug(f"taskbar buttons found: {len(taskbar_buttons)}")
    else:
        parts.insert(1, "=== TASKBAR APP LIST ===\n[No taskbar buttons were found by UI Automation]")
        console.debug("no taskbar buttons found by UI Automation")

    if omitted:
        parts.append("[Windows omitted because of the size limit: " + ", ".join(omitted) + "]")
    if config.INCLUDE_MINIMIZED_NAMES and minimized:
        parts.append("Minimized windows (not scanned): " + ", ".join(minimized))

    dump = "\n\n".join(parts)
    console.debug(f"captured {len(sections)} windows, {total_nodes} elements, {len(dump)} chars in {time.time() - started:.1f}s")

    try:
        with open(config.DUMP_FILE, "w", encoding="utf-8") as handle:
            handle.write(dump)
    except Exception:
        pass

    return dump
