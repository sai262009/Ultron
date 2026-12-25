import argparse
import json
import platform
import shutil
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ultron import console

LEVELS = ("safe", "desktop", "online", "browser")
LEVEL_FLAGS = {"desktop": "--desktop", "online": "--online", "browser": "--browser"}


class Case:
    def __init__(self, tool, level, args, expect=None, soft=False, timeout=30, group="", label=None):
        self.tool = tool
        self.level = level
        self.args = args
        self.expect = expect
        self.soft = soft
        self.timeout = timeout
        self.group = group
        self.label = label or tool


class Result:
    def __init__(self, case, status, ms=0, detail=""):
        self.case = case
        self.status = status
        self.ms = ms
        self.detail = detail

    def as_dict(self):
        return {"tool": self.case.label, "group": self.case.group, "level": self.case.level,
                "status": self.status, "ms": self.ms, "detail": self.detail}


def contains(*needles):
    def check(out):
        text = str(out).lower()
        missing = [n for n in needles if n.lower() not in text]
        return None if not missing else f"output did not contain {missing[0]!r}"
    return check


def anyof(*needles):
    def check(out):
        text = str(out).lower()
        return None if any(n.lower() in text for n in needles) else f"output did not contain any of {list(needles)}"
    return check


def nonempty(out):
    return None if str(out).strip() else "empty output"


def anything(out):
    return None


def build_cases(ctx):
    d = ctx["dir"]
    f = str(d / "note.txt")
    c = []

    def add(*a, **k):
        c.append(Case(*a, **k))

    add("what_can_you_do", "safe", {}, contains("YOU CAN"), group="Meta")
    add("get_time", "safe", {}, contains(":"), group="Meta")
    add("ask_user", "safe", {"question": ""}, contains("no question"), group="Meta")  # empty question returns without waiting
    add("check_user_updates", "safe", {}, contains("no new instructions"), group="Meta")
    add("list_workspace", "safe", {}, anything, group="Code")
    add("run_code", "safe", {"code": "print(6*7)"}, contains("42"), group="Code")
    add("make_folder", "safe", {"path": str(d / "sub")}, contains("created"), group="Files")
    add("write_file", "safe", {"path": f, "content": "ultron check"}, contains("wrote"), group="Files")
    add("read_file", "safe", {"path": f}, contains("ultron check"), group="Files")
    add("list_dir", "safe", {"path": str(d)}, contains("note.txt"), group="Files")
    add("look_in", "safe", {"place_name": str(d)}, contains("note.txt"), group="Files")
    add("find_files", "safe", {"name": "note", "path": str(d)}, contains("note.txt"), group="Files")
    add("copy_path", "safe", {"source": f, "target": str(d / "copy.txt")}, contains("copied"), group="Files")
    add("move_path", "safe", {"source": str(d / "copy.txt"), "target": str(d / "moved.txt")}, contains("moved"), group="Files")
    add("delete_path", "safe", {"path": str(d / "moved.txt")}, contains("recycled"), group="Files")
    add("save_place", "safe", {"name": "ultron check folder", "path": str(d)}, contains("ultron check folder"), group="Files")
    add("remember", "safe", {"fact": "ultron check fact 7391"}, contains("remembered"), group="Memory")
    add("recall", "safe", {"query": "ultron check fact 7391"}, contains("7391"), group="Memory")
    add("search_memory", "safe", {"query": "ultron check fact 7391"}, nonempty, group="Memory")
    add("forget", "safe", {"fact": "ultron check fact 7391"}, contains("forgot"), group="Memory")
    add("add_todo", "safe", {"text": "ultron check todo 5512"}, contains("added"), group="Memory")
    add("list_todos", "safe", {}, contains("5512"), group="Memory")
    add("complete_todo", "safe", {"number": lambda: ctx["todo"]()}, contains("completed"), group="Memory")
    add("set_timer", "safe", {"minutes": 1, "label": "ultron check"}, contains("timer set"), group="Memory")
    add("clipboard_write", "safe", {"text": "ultron clip 4488"}, contains("copied"), group="Clipboard")
    add("clipboard_read", "safe", {}, contains("4488"), group="Clipboard")
    add("save_note", "safe", {"text": "ultron check knowledge note 8821", "title": "ultron check"}, anyof("saved", "already", "nothing"), soft=True, timeout=60, group="Knowledge")
    add("search_knowledge", "safe", {"query": "ultron check knowledge note 8821"}, nonempty, soft=True, timeout=60, group="Knowledge")
    add("knowledge_stats", "safe", {}, contains("item"), soft=True, group="Knowledge")
    add("save_file", "safe", {"path": f}, contains("file"), soft=True, timeout=60, group="Knowledge")
    add("forget_knowledge", "safe", {"what": "ultron check"}, contains("removed"), soft=True, group="Knowledge")

    add("screenshot", "desktop", {}, nonempty, group="Screen")
    add("show_desktop", "desktop", {}, anything, group="Windows")
    add("draw_text", "desktop", {"text": "ultron check", "seconds": 2}, contains("text shown"), group="Screen")
    add("draw_shapes", "desktop", {"shapes": '[{"type": "circle", "x": 50, "y": 50, "r": 3, "seconds": 2}]'}, contains("drew 1"), group="Screen")
    add("draw_random", "desktop", {"kind": "circles", "count": 2, "seconds": 2}, contains("drew 2"), group="Screen")
    add("point_at", "desktop", {"target": "start", "seconds": 2}, nonempty, soft=True, group="Screen")
    add("clear_drawings", "desktop", {}, contains("cleared"), group="Screen")
    add("set_volume", "desktop", {"level": 30}, contains("30%"), soft=True, group="Windows")
    add("open_path", "desktop", {"path": str(d)}, contains("open"), group="Files")
    add("open_app", "desktop", {"name": "notepad"}, contains("notepad"), soft=True, timeout=40, group="Windows")
    add("focus_window", "desktop", {"title": "notepad"}, contains("focused"), soft=True, group="Windows")
    add("type_text", "desktop", {"text": "ultron check typing"}, contains("typed"), soft=True, group="Input")
    add("press_keys", "desktop", {"keys": "{Ctrl}a{Delete}"}, contains("pressed"), soft=True, group="Input")
    add("click", "desktop", {"name": "File"}, contains("clicked"), soft=True, group="Input")
    add("press_keys", "desktop", {"keys": "{Esc}"}, contains("pressed"), soft=True, group="Input", label="press_keys (escape)")
    add("scroll", "desktop", {"direction": "down", "amount": 1}, anything, soft=True, group="Input")
    add("window_action", "desktop", {"action": "minimize"}, contains("minimize"), soft=True, group="Windows")
    add("window_action", "desktop", {"action": "restore"}, contains("restore"), soft=True, group="Windows", label="window_action (restore)")
    add("media", "desktop", {"action": "volume_up"}, anything, soft=True, group="Windows")
    add("media", "desktop", {"action": "volume_down"}, anything, soft=True, group="Windows", label="media (volume down)")
    add("window_action", "desktop", {"action": "close"}, contains("close"), soft=True, group="Windows", label="window_action (close)")
    add("draft_email", "desktop", {"to": "check@example.com", "subject": "Ultron check", "body": "hello"}, contains("draft"), soft=True, group="Life")
    add("calendar_event", "desktop", {"title": "Ultron check", "start": "20300101T100000", "end": "20300101T110000"}, contains("event"), soft=True, group="Life")

    add("research", "online", {"question": "What is the capital of France?"}, contains("paris"), timeout=90, group="Web")
    add("read_url", "online", {"url": "https://example.com"}, contains("example domain"), timeout=60, group="Web")
    add("think_hard", "online", {"question": "What is 2+2? Reply with only the number."}, contains("4"), timeout=90, group="Code")
    add("write_code", "online", {"spec": "print the number 7", "run": True}, contains("7"), timeout=120, group="Code")
    add("see_screen", "online", {"question": "Describe the screen in one sentence."}, contains("windows"), timeout=90, group="Screen")
    add("save_screen", "online", {"note": "ultron check"}, anyof("saved", "already", "nothing"), soft=True, timeout=120, group="Knowledge")

    add("open_url", "browser", {"url": "https://example.com"}, nonempty, soft=True, group="Browser")
    add("search_site", "browser", {"site": "youtube", "query": "ultron check"}, nonempty, soft=True, group="Browser")
    add("web_search", "browser", {"query": "ultron check"}, nonempty, soft=True, group="Browser")
    add("select_tab", "browser", {"target": "example"}, nonempty, soft=True, group="Browser")
    add("refresh_tab", "browser", {}, nonempty, soft=True, group="Browser")
    add("go_to", "browser", {"text": "example.org"}, nonempty, soft=True, group="Browser")
    add("attach_files", "browser", {"paths": f}, contains("picked"), soft=True, group="Browser")  # WARN unless an upload form is open
    add("list_tabs", "browser", {}, nonempty, group="DevTools")
    add("devtools_launch", "browser", {"url": "https://example.com"}, nonempty, timeout=60, group="DevTools")
    add("devtools_tabs", "browser", {}, contains("example"), group="DevTools")
    add("devtools_text", "browser", {}, contains("example domain"), group="DevTools")
    add("devtools_elements", "browser", {"selector": "h1"}, nonempty, group="DevTools")
    add("devtools_eval", "browser", {"js": "document.title"}, contains("example"), group="DevTools")
    add("devtools_scroll", "browser", {"direction": "down", "amount": 100}, anything, group="DevTools")
    add("devtools_console", "browser", {}, anything, group="DevTools")
    add("devtools_network", "browser", {}, anything, group="DevTools")
    add("devtools_screenshot", "browser", {}, nonempty, timeout=40, group="DevTools")
    add("devtools_open", "browser", {"url": "data:text/html,<title>ultron</title><input id=q><a id=l href='#x'>go</a>"}, nonempty, group="DevTools")
    add("devtools_switch", "browser", {"match": "ultron"}, nonempty, group="DevTools")
    add("devtools_type", "browser", {"selector": "#q", "text": "hello"}, nonempty, group="DevTools")
    add("devtools_click", "browser", {"target": "#l"}, nonempty, group="DevTools")
    add("devtools_press", "browser", {"keys": "Tab"}, nonempty, group="DevTools")
    add("devtools_wait", "browser", {"target": "#q"}, nonempty, group="DevTools")
    add("devtools_upload", "browser", {"paths": __file__}, anything, group="DevTools")
    return c


def run_case(case, tools, windows_ok):
    holder = {}

    def target():
        try:
            args = {k: (v() if callable(v) else v) for k, v in case.args.items()}
            spec = tools.TOOLS[case.tool]
            if spec["ui"] and windows_ok:
                import uiautomation as auto
                with auto.UIAutomationInitializerInThread():
                    holder["out"] = spec["fn"](**args)
            else:
                holder["out"] = spec["fn"](**args)
        except BaseException as e:
            holder["err"] = f"{type(e).__name__}: {e}"

    started = time.perf_counter()
    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(case.timeout)
    ms = round((time.perf_counter() - started) * 1000)
    if thread.is_alive():
        return Result(case, "FAIL", ms, f"timed out after {case.timeout}s")
    if "err" in holder:
        quota = "429" in holder["err"] or "RESOURCE_EXHAUSTED" in holder["err"]
        return Result(case, "WARN" if case.soft or quota else "FAIL", ms, ("quota exceeded, retry later: " if quota else "") + holder["err"])
    problem = case.expect(holder.get("out")) if case.expect else None
    if problem:
        return Result(case, "WARN" if case.soft else "FAIL", ms, problem)
    return Result(case, "PASS", ms, " ".join(str(holder.get("out", "")).split())[:120])


def line(index, total, result):
    mark = console.status_cell(result.status)
    name = result.case.label.ljust(26)
    ms = f"{result.ms}ms".rjust(8)
    room = max(10, console.width() - 62)
    detail = console.clip(result.detail, room)
    print(f"  {str(index).rjust(2)}/{total}  {mark}  {name} {console.paint(ms, 'dim')}  {console.paint(detail, 'grey')}", flush=True)


def environment_checks(config):
    rows = []

    def check(name, fn, soft=False):
        try:
            detail = fn()
            rows.append((name, "PASS", detail or ""))
        except Exception as e:
            rows.append((name, "WARN" if soft else "FAIL", f"{type(e).__name__}: {e}"))

    def need(module):
        def run():
            __import__(module)
            return "importable"
        return run

    check("Windows", lambda: platform.platform() if platform.system() == "Windows" else (_ for _ in ()).throw(RuntimeError("Ultron controls Windows; run this on Windows")))
    check("Python 3.10+", lambda: platform.python_version() if sys.version_info >= (3, 10) else (_ for _ in ()).throw(RuntimeError(platform.python_version())))
    for module in ("uiautomation", "google.genai", "langgraph", "PySide6", "sounddevice", "vosk", "numpy", "PIL", "pyperclip", "send2trash", "websocket"):
        check(f"module {module}", need(module))
    check("GEMINI_API_KEY", lambda: "set" if config.API_KEY else (_ for _ in ()).throw(RuntimeError("missing, add it to .env")))
    check("data folder writable", lambda: str(config.DATA_DIR) if config.DATA_DIR.is_dir() else (_ for _ in ()).throw(RuntimeError("missing")))

    def model():
        from ultron.voice import find_local_model
        found = find_local_model()
        if not found:
            raise RuntimeError("no local model, it will be downloaded on first voice start")
        return found
    check("wake-word model", model, soft=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description="Check every Ultron tool and report PASS, WARN, FAIL or SKIP.")
    parser.add_argument("--desktop", action="store_true", help="also run tools that open apps and send input")
    parser.add_argument("--online", action="store_true", help="also run tools that call Gemini or the web")
    parser.add_argument("--browser", action="store_true", help="also run browser and Chrome DevTools tools")
    parser.add_argument("--all", action="store_true", help="run everything")
    parser.add_argument("--only", default="", help="comma separated tool names to run")
    parser.add_argument("--list", action="store_true", help="list tools and their level without running")
    parser.add_argument("--json", default="", help="write results to this JSON file")
    args = parser.parse_args()

    console.setup()
    console.banner("tool check", "verifies every capability Ultron can use")
    from ultron import config

    console.rule("environment")
    env = environment_checks(config)
    console.table("", [(n, console.status_cell(s), d) for n, s, d in env], headers=("Check", "Status", "Detail"))
    env_failed = [n for n, s, _ in env if s == "FAIL"]
    blocking = [n for n in env_failed if n.startswith("module") or n == "Windows"]

    try:
        from ultron import tier0
        from ultron.tier0 import tools
        registry_error = None
    except Exception as e:
        registry_error = f"{type(e).__name__}: {e}"

    console.blank()
    console.rule("tool registry")
    if registry_error:
        console.fail("tool registry could not be loaded", registry_error)
        if blocking:
            console.info("install the missing requirements first", "pip install -r requirements.txt")
        raise SystemExit(2)

    names = sorted(tools.TOOLS)
    problems = []
    for name in names:
        spec = tools.TOOLS[name]
        if not str(spec["description"]).strip():
            problems.append((name, "empty description"))
        try:
            tools.schema(name)
        except Exception as e:
            problems.append((name, f"schema error: {e}"))
    console.kv([("Registered tools", str(len(names))),
                ("Exposed to models", str(sum(1 for n in names if tools.TOOLS[n]["model"]))),
                ("Front-door tools", str(sum(1 for n in names if tools.is_front(n)))),
                ("Registry problems", str(len(problems)) if problems else "none")])
    for name, why in problems:
        console.fail(name, why)

    work = config.WORKSPACE / f"check-{time.strftime('%H%M%S')}"
    work.mkdir(parents=True, exist_ok=True)
    state = {"dir": work, "todo": lambda: 0}

    def todo_number():
        rows = tools.TOOLS["list_todos"]["fn"]()
        for row in rows:
            if "5512" in row:
                return int(str(row).split(".")[0])
        raise RuntimeError("todo not found")
    state["todo"] = todo_number

    cases = build_cases(state)
    covered = {c.tool for c in cases}
    missing = [n for n in names if n not in covered]
    if args.only:
        wanted = {w.strip() for w in args.only.split(",") if w.strip()}
        cases = [c for c in cases if c.tool in wanted]
    if args.list:
        console.table("", [(c.label, c.group, c.level) for c in cases], headers=("Tool", "Group", "Level"))
        for n in missing:
            console.warn(f"{n} has no check case")
        return

    enabled = {"safe"}
    if args.desktop or args.all:
        enabled.add("desktop")
    if args.online or args.all:
        enabled.add("online")
    if args.browser or args.all:
        enabled.add("browser")

    console.blank()
    console.rule("running checks")
    console.kv([("Levels", ", ".join(l for l in LEVELS if l in enabled)),
                ("Scratch folder", str(work)),
                ("Checks", str(len(cases)))])
    console.blank()

    windows_ok = platform.system() == "Windows"
    originals = {}
    try:
        import pyperclip
        originals["clip"] = pyperclip.paste()
    except Exception:
        pass

    results = []
    total = len(cases)
    for i, case in enumerate(cases, 1):
        if case.tool not in tools.TOOLS:
            result = Result(case, "SKIP", 0, "tool is not registered (feature disabled)")
        elif case.level not in enabled:
            result = Result(case, "SKIP", 0, f"needs {LEVEL_FLAGS[case.level]}")
        else:
            result = run_case(case, tools, windows_ok)
        results.append(result)
        line(i, total, result)

    graph_ok = None
    if "safe" in enabled and not args.only:
        try:
            tier0.start()
            out = tier0.run_call("get_time", {})
            graph_ok = bool(out.get("ok"))
            detail = str(out.get("output"))[:80]
        except Exception as e:
            graph_ok, detail = False, f"{type(e).__name__}: {e}"
        results.append(Result(Case("graph pipeline", "safe", {}, group="Meta", label="graph pipeline"),
                              "PASS" if graph_ok else "FAIL", 0, detail))
        line(total + 1, total + 1, results[-1])
        try:
            tier0.stop()
        except Exception:
            pass

    if "clip" in originals:
        try:
            import pyperclip
            pyperclip.copy(originals["clip"])
        except Exception:
            pass
    shutil.rmtree(work, ignore_errors=True)

    counts = {s: sum(1 for r in results if r.status == s) for s in ("PASS", "WARN", "FAIL", "SKIP")}
    groups = {}
    for r in results:
        g = groups.setdefault(r.case.group or "Other", {"PASS": 0, "WARN": 0, "FAIL": 0, "SKIP": 0})
        g[r.status] += 1

    console.blank()
    console.rule("summary")
    console.table("", [(g, str(v["PASS"]), str(v["WARN"]), str(v["FAIL"]), str(v["SKIP"])) for g, v in sorted(groups.items())],
                  headers=("Group", "Pass", "Warn", "Fail", "Skip"))
    console.blank()
    console.kv([("Passed", str(counts["PASS"])), ("Warnings", str(counts["WARN"])),
                ("Failed", str(counts["FAIL"])), ("Skipped", str(counts["SKIP"]))], "Totals")

    for n in missing:
        console.warn(f"{n} is registered but has no check case")

    bad = [r for r in results if r.status in ("FAIL", "WARN")]
    if bad:
        console.blank()
        console.rule("details")
        for r in bad:
            (console.fail if r.status == "FAIL" else console.warn)(r.case.label, r.detail)

    skipped_levels = sorted({r.case.level for r in results if r.status == "SKIP" and r.case.level in LEVEL_FLAGS})
    if skipped_levels:
        console.blank()
        console.info("some checks were skipped", "run with " + " ".join(LEVEL_FLAGS[l] for l in skipped_levels) + " or --all")

    if args.json:
        Path(args.json).write_text(json.dumps({"counts": counts, "results": [r.as_dict() for r in results]}, indent=2), encoding="utf-8")
        console.info("results written", args.json)

    console.blank()
    if counts["FAIL"] or problems or env_failed and blocking:
        console.fail(f"{counts['FAIL']} failed")
        raise SystemExit(1)
    console.ok("all checked tools passed" if not counts["WARN"] else "checks passed with warnings")


if __name__ == "__main__":
    main()