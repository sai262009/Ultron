import contextvars
import re
import threading
import time
from dataclasses import dataclass, field

_lock = threading.Lock()
_next_id = 1
_active: list["TaskInfo"] = []
_recent: list["TaskInfo"] = []
current_task: contextvars.ContextVar["TaskInfo | None"] = contextvars.ContextVar("ultron_current_task", default=None)

_BACKGROUND_RE = re.compile(
    r"\b(research|look ?up|find out|read ?url|fetch|summari[sz]e|run ?code|write ?code|python|javascript|node|"
    r"script|program|calculate|compute|timer|reminder|to-?do|remember|recall|forget|search ?memory|"
    r"save ?note|search ?knowledge|knowledge|find ?file|list ?dir|list ?files|copy ?file|move ?file|delete ?file|"
    r"organi[sz]e ?files|clipboard|in (?:the )?background|silently)\b",
    re.I,
)
_SCREEN_RE = re.compile(
    r"\b(youtube|netflix|twitch|spotify|video|watch|play|gmail|email|compose|draft|"
    r"open chrome|open edge|open firefox|open brave|open browser|open notepad|open excel|open word|"
    r"open calculator|open calc|open settings|open paint|open app|browse|go to|visit|navigate|"
    r"show me|show on screen|display|click|scroll|type|fill|draw|point at|split ?screen|side by side|"
    r"see(?: my)? screen|window)\b",
    re.I,
)


@dataclass
class TaskInfo:
    id: int
    task: str
    hint: str | None = None
    needs_screen: bool = False
    stop: threading.Event = field(default_factory=threading.Event)
    status: str = "running"
    step: int = 0
    thought: str = "starting"
    result: str = ""
    last: str = ""
    hwnd: int | None = None
    slot: int | None = None
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None

    def label(self, total_screen: int = 0) -> str:
        if not self.needs_screen:
            return "background"
        if total_screen == 2:
            return "screen · left" if self.slot == 0 else "screen · right"
        if total_screen > 2 and self.slot is not None:
            return f"screen · slot {self.slot + 1}"
        return "screen"


def detect_needs_screen(task: str) -> bool:
    """Infer whether a task needs visible on-screen activity the user should see."""
    text = str(task or "")
    has_screen = bool(_SCREEN_RE.search(text))
    has_bg = bool(_BACKGROUND_RE.search(text))
    if re.search(r"\bin (?:the )?background\b|\bsilently\b", text, re.I):
        return False
    if has_screen and not (has_bg and not re.search(r"\b(youtube|gmail|video|watch|play|compose|show|open |split ?screen|side by side)\b", text, re.I)):
        return True
    if has_bg:
        return False
    return False


def resolve_needs_screen(task: str, needs_screen=None) -> bool:
    if isinstance(needs_screen, bool):
        return needs_screen
    if isinstance(needs_screen, str):
        low = needs_screen.strip().lower()
        if low in ("true", "1", "yes", "screen", "visible"):
            return True
        if low in ("false", "0", "no", "background", "bg"):
            return False
    return detect_needs_screen(task)


def _recompute_slots_locked():
    slot = 0
    for t in _active:
        if t.needs_screen:
            t.slot = slot
            slot += 1
        else:
            t.slot = None


def register(task: str, hint: str | None = None, needs_screen=None, stop: threading.Event | None = None) -> TaskInfo:
    global _next_id
    vis = resolve_needs_screen(task, needs_screen)
    with _lock:
        info = TaskInfo(
            id=_next_id,
            task=task.strip(),
            hint=hint,
            needs_screen=vis,
            stop=stop or threading.Event(),
        )
        _next_id += 1
        _active.append(info)
        _recompute_slots_locked()
    return info


def finish(info: TaskInfo, status: str = "done", result: str = ""):
    with _lock:
        info.status = status
        info.result = str(result)[:300]
        info.finished_at = time.time()
        if info in _active:
            _active.remove(info)
        _recent.append(info)
        if len(_recent) > 10:
            del _recent[:-10]
        _recompute_slots_locked()


def active(needs_screen: bool | None = None) -> list[TaskInfo]:
    with _lock:
        if needs_screen is None:
            return list(_active)
        return [t for t in _active if t.needs_screen == needs_screen]


def screen_tasks() -> list[TaskInfo]:
    return active(needs_screen=True)


def needs_split_screen() -> bool:
    return len(screen_tasks()) >= 2


def owned_hwnds(exclude: TaskInfo | None = None) -> set[int]:
    me = exclude or current_task.get()
    with _lock:
        return {t.hwnd for t in _active if t.hwnd and t is not me}


def count() -> int:
    with _lock:
        return len(_active)


def get(task_id: int | None) -> TaskInfo | None:
    if task_id is None:
        return None
    with _lock:
        return next((t for t in _active if t.id == task_id), None)


def update_progress(step: int, thought: str, task: str = "", info: TaskInfo | None = None):
    target = info or current_task.get()
    if target is not None:
        target.step = step
        target.thought = str(thought)[:200]
        if task:
            target.task = task


def note(text: str):
    target = current_task.get()
    if target is not None:
        target.last = str(text)[:200]


def bind_window(hwnd: int | None, info: TaskInfo | None = None, auto_tile: bool = True) -> bool:
    if not hwnd:
        return False
    target = info or current_task.get()
    if target is None or not target.needs_screen:
        return False
    target.hwnd = int(hwnd)
    if auto_tile and needs_split_screen():
        return bool(retile())
    return False


def retile() -> list:
    """Tile all active visible tasks side-by-side when 2+ require the screen."""
    with _lock:
        vis = [t for t in _active if t.needs_screen and t.hwnd]
        vis.sort(key=lambda t: (t.slot if t.slot is not None else 99, t.id))
        hwnds = []
        for t in vis:
            if t.hwnd not in hwnds:
                hwnds.append(t.hwnd)
    if len(hwnds) < 2:
        return []
    try:
        from ultron.desktop import windows
        return windows.tile_windows(hwnds)
    except Exception:
        return []


def layout_hint(info: TaskInfo | None = None) -> str:
    target = info or current_task.get()
    vis = screen_tasks()
    if target is None:
        return ""
    if not target.needs_screen:
        return ("MODE: background task. Do not bring windows to the front or take over the screen unless unavoidable; "
                "prefer headless tools (research, read_url, run_code, write_code, file/memory tools).")
    if len(vis) >= 2:
        pos = target.label(len(vis))
        others = ", ".join(f"#{t.id} '{t.task[:40]}'" for t in vis if t is not target)
        return (f"SPLIT SCREEN ACTIVE ({len(vis)} visible tasks running simultaneously). "
                f"Your window owns [{pos}]. Other active visible task(s): {others}. "
                "Open websites as tabs in the current window unless the user asked for a new window.")
    return ""


def is_duplicate(task: str, window_secs: float = 25.0) -> bool:
    from ultron import memory
    now = time.time()
    with _lock:
        for t in _active:
            if t.task == task or memory.similar(t.task, task):
                return True
        for t in _recent:
            if t.finished_at and now - t.finished_at < window_secs and memory.similar(t.task, task, 0.85):
                return True
    return False


def stop(task_id: int | None = None) -> list[int]:
    stopped_ids = []
    with _lock:
        targets = list(_active) if task_id is None else [t for t in _active if t.id == task_id]
        for t in targets:
            t.stop.set()
            stopped_ids.append(t.id)
    return stopped_ids


def find(query: str) -> TaskInfo | None:
    q = str(query or "").strip()
    if not q:
        return None
    with _lock:
        if q.isdigit():
            tid = int(q)
            return next((t for t in _active if t.id == tid), None)
        low = q.lower()
        return next((t for t in _active if low in t.task.lower()), None)


def status_text() -> str:
    with _lock:
        act = list(_active)
        rec = _recent[-1] if _recent else None
    if act:
        total_screen = sum(1 for t in act if t.needs_screen)
        lines = []
        for t in act:
            detail = f"step {t.step}: {t.thought}" if t.step else (t.thought or "starting")
            lines.append(f"#{t.id} [{t.label(total_screen)}] '{t.task[:60]}' ({detail}; last result: {t.last or 'none yet'})")
        prefix = f"{len(act)} tasks running simultaneously" if len(act) > 1 else "1 task running"
        if total_screen >= 2:
            prefix += " (split screen active)"
        return prefix + ":\n" + "\n".join(lines)
    if rec:
        return f"No task is running. Last task (#{rec.id} '{rec.task[:60]}'): {rec.result}"
    return "No task is running."


def reset_for_tests():
    global _next_id
    with _lock:
        _next_id = 1
        _active.clear()
        _recent.clear()