import os
import re
import shutil
import sys
import textwrap
import threading
import time

_lock = threading.Lock()
_started = time.time()

RESET = "\x1b[0m"
STYLES = {
    "red": "\x1b[38;5;160m",
    "bright": "\x1b[38;5;196m",
    "dark": "\x1b[38;5;88m",
    "silver": "\x1b[38;5;252m",
    "grey": "\x1b[38;5;244m",
    "dim": "\x1b[38;5;240m",
    "green": "\x1b[38;5;78m",
    "amber": "\x1b[38;5;214m",
    "bold": "\x1b[1m",
}

TAGS = {
    "boot": ("BOOT", "silver"),
    "ok": ("OK", "green"),
    "info": ("INFO", "grey"),
    "warn": ("WARN", "amber"),
    "fail": ("FAIL", "bright"),
    "you": ("YOU", "silver"),
    "ultron": ("ULTRON", "red"),
    "task": ("TASK", "bright"),
    "tier": ("TIER", "red"),
    "step": ("STEP", "grey"),
    "tool": ("TOOL", "silver"),
    "voice": ("VOICE", "red"),
    "done": ("DONE", "green"),
    "debug": ("DEBUG", "dim"),
}

_color = None
HIDDEN = set()
QUIET_KINDS = {"step", "tier", "tool", "debug"}


def toggle_quiet():
    """Hide or show the technical log lines (steps, tiers, tools). Returns True when now hidden."""
    if HIDDEN:
        HIDDEN.clear()
        return False
    HIDDEN.update(QUIET_KINDS)
    return True


def _enable_ansi():
    global _color
    if _color is not None:
        return _color
    if os.environ.get("NO_COLOR") or not sys.stdout or not sys.stdout.isatty():
        _color = False
        return _color
    if os.name == "nt":
        try:
            import ctypes
            kernel = ctypes.windll.kernel32
            handle = kernel.GetStdHandle(-11)
            mode = ctypes.c_ulong()
            if not kernel.GetConsoleMode(handle, ctypes.byref(mode)):
                _color = False
                return _color
            _color = bool(kernel.SetConsoleMode(handle, mode.value | 0x0004))
        except Exception:
            _color = False
    else:
        _color = True
    return _color


def setup():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleTitleW("ULTRON")
        except Exception:
            pass
    _enable_ansi()


def paint(text, *styles):
    if not _enable_ansi():
        return str(text)
    return "".join(STYLES[s] for s in styles) + str(text) + RESET


def width():
    return max(60, min(shutil.get_terminal_size((100, 24)).columns, 110))


def clean(text):
    if text is None:
        return ""
    text = " ".join(str(text).split())
    return text


def stamp():
    return time.strftime("%H:%M:%S")


_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def visible(text):
    return _ANSI.sub("", str(text))


def fit(cell, size):
    plain = visible(cell)
    if len(plain) > size and plain == cell:
        cell = plain[: size - 1] + "…"
        plain = cell
    return cell + " " * max(0, size - len(plain))


def clip(text, limit):
    text = clean(text)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def emit(kind, text, detail=None):
    text = clean(text)
    if not text:
        return
    if kind in HIDDEN:
        return
    label, style = TAGS.get(kind, TAGS["info"])
    room = width() - 22
    line = f"{paint(stamp(), 'dim')}  {paint(label.ljust(5), style, 'bold')}  {clip(text, room)}"
    if detail:
        extra = clip(detail, max(0, room - len(clean(text)) - 3))
        if extra:
            line += f" {paint('· ' + extra, 'dim')}"
    with _lock:
        print(line, flush=True)


def info(text, detail=None):
    emit("info", text, detail)


def ok(text, detail=None):
    emit("ok", text, detail)


def warn(text, detail=None):
    emit("warn", text, detail)


def fail(text, detail=None):
    emit("fail", text, detail)


def debug(text):
    if os.environ.get("ULTRON_VERBOSE") == "1":
        emit("debug", text)


def you(text):
    emit("you", text)


def _inline(text):
    text = re.sub(r"\*\*(.+?)\*\*", lambda m: paint(m.group(1), "bold", "silver"), text)
    return re.sub(r"`([^`]+)`", lambda m: paint(m.group(1), "amber"), text)


def _body(text, room):
    out, code = [], False
    for raw in str(text).replace("\r", "").split("\n"):
        line = raw.rstrip()
        if line.strip().startswith("```"):
            code = not code
            continue
        if code:
            out.append(paint("  " + line[: room - 2], "grey"))
            continue
        if not line.strip():
            if out and out[-1] != "":
                out.append("")
            continue
        m = re.match(r"^(\s*)([-*\u2022]|\d+[.)])\s+(.*)$", line)
        if m:
            indent, mark, rest = m.groups()
            prefix = indent + ("\u2022" if mark in "-*\u2022" else mark) + " "
            out.extend(_inline(w) for w in textwrap.wrap(rest, room, initial_indent=prefix,
                                                         subsequent_indent=" " * len(prefix)))
            continue
        h = re.match(r"^#{1,6}\s+(.*)$", line)
        if h:
            out.extend(paint(w, "bold", "silver") for w in textwrap.wrap(h.group(1), room))
            continue
        out.extend(_inline(w) for w in textwrap.wrap(line.strip(), room))
    while out and out[-1] == "":
        out.pop()
    return out


def ultron(text):
    """Ultron speaking: full text, wrapped to the terminal, with light markdown (bold, code, bullets)."""
    if text is None or not str(text).strip():
        return
    label, style = TAGS["ultron"]
    indent = 18
    lines = _body(text, max(30, width() - indent))
    if not lines:
        return
    head = f"{paint(stamp(), 'dim')}  {paint(label.ljust(6), style, 'bold')}  "
    with _lock:
        print(head + lines[0], flush=True)
        for line in lines[1:]:
            print((" " * indent + line) if line else "", flush=True)
        if len(lines) > 1:
            print(flush=True)


def task(text, detail=None):
    emit("task", text, detail)


def tier(text, detail=None):
    emit("tier", text, detail)


def step(text, detail=None):
    emit("step", text, detail)


def tool(text, detail=None):
    emit("tool", text, detail)


def voice(text, detail=None):
    emit("voice", text, detail)


def done(text, detail=None):
    emit("done", text, detail)


def rule(title="", style="dark"):
    w = width()
    if title:
        head = f"── {title} "
        line = head + "─" * max(0, w - len(head))
    else:
        line = "─" * w
    with _lock:
        print(paint(line, style), flush=True)


def blank():
    with _lock:
        print(flush=True)


def banner(version="", subtitle=""):
    w = width()
    art = [
        "██╗   ██╗██╗     ████████╗██████╗  ██████╗ ███╗   ██╗",
        "██║   ██║██║     ╚══██╔══╝██╔══██╗██╔═══██╗████╗  ██║",
        "██║   ██║██║        ██║   ██████╔╝██║   ██║██╔██╗ ██║",
        "██║   ██║██║        ██║   ██╔══██╗██║   ██║██║╚██╗██║",
        "╚██████╔╝███████╗   ██║   ██║  ██║╚██████╔╝██║ ╚████║",
        " ╚═════╝ ╚══════╝   ╚═╝   ╚═╝  ╚═╝ ╚═════╝ ╚═╝  ╚═══╝",
    ]
    shades = ["bright", "bright", "red", "red", "dark", "dark"]
    with _lock:
        print()
        for row, shade in zip(art, shades):
            print(paint(row.center(w).rstrip(), shade, "bold"))
        if subtitle:
            print(paint(subtitle.center(w).rstrip(), "silver"))
        if version:
            print(paint(version.center(w).rstrip(), "dim"))
        print(flush=True)


def table(title, rows, headers=None):
    rows = [[str(c) for c in r] for r in rows]
    headers = [str(h) for h in headers] if headers else None
    cols = len(headers or (rows[0] if rows else []))
    if not cols:
        return
    sizes = [0] * cols
    for r in ([headers] if headers else []) + rows:
        for i, c in enumerate(r[:cols]):
            sizes[i] = max(sizes[i], len(visible(c)))
    budget = width() - 4 - 3 * (cols - 1)
    while sum(sizes) > budget and max(sizes) > 12:
        sizes[sizes.index(max(sizes))] -= 1
    with _lock:
        if title:
            print(paint(f"  {title}", "silver", "bold"))
        if headers:
            print("  " + paint("   ".join(fit(h, sizes[i]) for i, h in enumerate(headers[:cols])), "grey", "bold"))
            print("  " + paint("   ".join("─" * s for s in sizes), "dim"))
        for r in rows:
            print("  " + "   ".join(fit(c, sizes[i]) for i, c in enumerate(r[:cols])).rstrip(), flush=True)


def status_cell(state):
    mapping = {"PASS": "green", "FAIL": "bright", "SKIP": "amber", "WARN": "amber", "ON": "green", "OFF": "dim"}
    return paint(state, mapping.get(state, "grey"), "bold")


def kv(rows, title=""):
    rows = [(clean(k), clean(v)) for k, v in rows if clean(v)]
    if not rows:
        return
    pad = max(len(k) for k, _ in rows)
    with _lock:
        if title:
            print(paint(f"  {title}", "silver", "bold"))
        for k, v in rows:
            print(f"  {paint(k.ljust(pad), 'grey')}  {clip(v, width() - pad - 6)}", flush=True)


def menu(title, options):
    with _lock:
        print(paint(f"  {title}", "silver", "bold"))
        for key, label, hint in options:
            print(f"    {paint(key, 'bright', 'bold')}  {label.ljust(8)} {paint(hint, 'dim')}")
        print(flush=True)


def prompt(label="You"):
    return input(f"{paint(stamp(), 'dim')}  {paint(label.ljust(5), 'silver', 'bold')}  ").strip()


def uptime():
    s = int(time.time() - _started)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def exception(label):
    import traceback
    lines = traceback.format_exc().strip().splitlines()
    emit("fail", label, lines[-1] if lines else "")
    if os.environ.get("ULTRON_VERBOSE") == "1":
        with _lock:
            print(paint("\n".join(lines), "dim"), flush=True)
