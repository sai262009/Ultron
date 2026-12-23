import asyncio
import contextvars
import os
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from ultron import config
from ultron import memory
from ultron.tier0 import router
from ultron.tier0 import tools

SESSION = uuid.uuid4().hex[:12]
SECRET = re.compile(r"AIza[\w-]{20,}|eyJ[\w.-]{20,}|sk-[\w-]{16,}")
PRIVATE = {"content", "text", "body", "fact", "results", "result", "output", "to", "path", "url", "query"}
TRACING = bool(os.getenv("LANGFUSE_PUBLIC_KEY"))
holders = []


def mask(data=None, **_):
    if isinstance(data, dict):
        return {k: "[redacted]" if k in PRIVATE else mask(data=v) for k, v in data.items()}
    if isinstance(data, (list, tuple)):
        return [mask(data=v) for v in data]
    if isinstance(data, str):
        return SECRET.sub("[secret]", data)[:120]
    return data


callbacks = []
if TRACING:
    from langfuse import Langfuse, get_client
    from langfuse.langchain import CallbackHandler
    Langfuse(mask=mask)
    callbacks = [CallbackHandler()]


def init_ui():
    try:
        import uiautomation as auto
        holders.append(auto.UIAutomationInitializerInThread())
    except Exception:
        pass


ui_thread = ThreadPoolExecutor(1, initializer=init_ui)


class State(TypedDict, total=False):
    text: str
    calls: list
    results: list
    bypass: bool
    fresh: bool
    task_id: int | None


def say(text):
    try:
        from ultron.ui import overlay
        overlay.log(text)
    except Exception:
        pass


def busy():
    try:
        from ultron.agent import core
        return core.run_lock.locked()
    except Exception:
        return False


def aborted():
    if os.name != "nt":
        return False
    from ultron.desktop.win32_utils import key_pressed
    return key_pressed(config.ABORT_VK)


def route(state: State):
    return {"calls": state["calls"] or router.route(state["text"])}


async def execute(state: State):
    if not state["calls"]:
        return {"results": [{"ok": False, "output": "not a tier 0 command", "fallthrough": True}]}
    results, loop = [], asyncio.get_running_loop()
    for name, args in state["calls"]:
        if not tools.enabled(name):
            results.append({"ok": False, "output": f"{name} is not available", "fallthrough": True})
            break
        spec = tools.TOOLS[name]
        if aborted():
            results.append({"ok": False, "output": "aborted"})
            break
        if spec["ui"] and busy() and not state.get("bypass"):
            results.append({"ok": False, "output": "busy: a task is running, say stop first"})
            break
        window = tools.dedupe_for(name)
        key = memory.sig(name, args)
        prior = memory.claim(key, window) if window and not state.get("fresh") else None
        if prior:
            note = "is already running" if prior["pending"] else f"already succeeded {prior['age']}s ago"
            results.append({"ok": True, "tool": name, "output": f"skipped duplicate: this exact {name} {note}. Do not repeat it. {prior['out']}".strip(),
                            "ms": 0, "fallthrough": False, "duplicate": True})
            continue
        started, flag = time.perf_counter(), False
        try:
            from ultron import tasks
            info = tasks.get(state.get("task_id"))
            context = contextvars.copy_context()

            def run_fn():
                tok = tasks.current_task.set(info) if info is not None else None
                try:
                    from ultron.tier0 import tools
                    tools.guard_private(name, args)
                    return spec["fn"](**args)
                finally:
                    if tok is not None:
                        tasks.current_task.reset(tok)

            out = await loop.run_in_executor(ui_thread if spec["ui"] else None, lambda: context.run(run_fn))
            ok = True
        except Exception as e:
            out, ok, flag = f"{type(e).__name__}: {e}", False, isinstance(e, tools.Unhandled)
        ms = round((time.perf_counter() - started) * 1000)
        if window and not state.get("fresh"):
            memory.settle(key, ok, out)
        memory.log_action(name, args, ok, ms)
        say(f"{name}: {str(out)[:100]}")
        results.append({"ok": ok, "tool": name, "output": out, "ms": ms, "fallthrough": flag})
        if not ok:
            break
    return {"results": results}


def build(checkpointer):
    g = StateGraph(State)
    g.add_node("route", route)
    g.add_node("execute", execute)
    g.add_edge(START, "route")
    g.add_edge("route", "execute")
    g.add_edge("execute", END)
    return g.compile(checkpointer=checkpointer)


def config_for(thread, mode):
    return {"configurable": {"thread_id": thread}, "callbacks": callbacks, "run_name": "tier0",
            "metadata": {"langfuse_tags": ["tier:0", mode], "langfuse_session_id": SESSION}}


def flush():
    if TRACING:
        get_client().flush()