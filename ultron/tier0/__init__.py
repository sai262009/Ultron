import asyncio
import threading
import uuid

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from ultron import console
from ultron import config
from ultron.tier0 import graph
from ultron.tier0 import router
from ultron.tier0 import tools
from ultron.tier0 import code, devtools, knowledge, research, vision, talk
from ultron import capabilities

TOOLS = tools.TOOLS
loop = None
thread = None
app = None
ready = threading.Event()
closing = None


def start():
    global loop, thread
    if loop:
        return
    ready.clear()
    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=lambda: loop.run_until_complete(serve()), daemon=True)
    thread.start()
    if not ready.wait(20):
        raise RuntimeError("tier0 failed to start")


async def serve():
    global app, closing
    closing = asyncio.Event()
    async with AsyncSqliteSaver.from_conn_string(str(config.DATA_DIR / "checkpoints.db")) as saver:
        app = graph.build(saver)
        ready.set()
        await closing.wait()


def stop():
    global loop, thread, app, closing
    if loop and closing:
        loop.call_soon_threadsafe(closing.set)
        if thread:
            thread.join(10)
    loop = thread = app = closing = None
    ready.clear()
    graph.flush()


def submit(coro):
    start()
    return asyncio.run_coroutine_threadsafe(coro, loop).result()


async def bridge(coro):
    start()
    return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(coro, loop))


async def prune(cfg):
    try:
        await app.checkpointer.adelete_thread(cfg["configurable"]["thread_id"])
    except Exception:
        pass


def summarize(results):
    return "; ".join(("" if r["ok"] else "Failed: ") + str(r["output"])[:200] for r in results)


def try_run(text):
    calls = router.route(text)
    if not calls:
        return None
    from ultron import tasks
    info = tasks.current_task.get()
    start()
    cfg = graph.config_for(f"run:{uuid.uuid4().hex}", "text")
    state = submit(app.ainvoke({"text": text, "calls": calls, "results": [], "task_id": info.id if info else None}, cfg))
    submit(prune(cfg))
    first = state["results"][0]
    if first.get("fallthrough") and not first["ok"]:
        return None
    summary = summarize(state["results"])
    console.tool(summary)
    return summary


def run_call(name, args):
    from ultron import tasks
    info = tasks.current_task.get()
    start()
    cfg = graph.config_for(f"worker:{uuid.uuid4().hex}", "text")
    state = submit(app.ainvoke({"text": "", "calls": [[name, args]], "results": [], "bypass": True,
                                "task_id": info.id if info else None}, cfg))
    submit(prune(cfg))
    first = state["results"][0]
    out = first["output"]
    if name != "check_user_updates":
        from ultron import interact
        extra = interact.drain_text()
        if extra:
            out = f"{out}\n\n{extra}"
    return {"ok": first["ok"], "output": out}


def declarations(front=False):
    out = []
    for name, spec in TOOLS.items():
        if not spec["model"] or not tools.enabled(name) or (front and not tools.is_front(name)):
            continue
        d = {"name": name, "description": spec["description"], "behavior": "NON_BLOCKING"}
        if tools.schema(name):
            d["parameters"] = tools.schema(name)
        out.append(d)
    return out


async def call(name, args):
    if not tools.enabled(name):
        return {"ok": False, "output": "tool not available", "hint": "use run_task"}
    cfg = graph.config_for(f"voice:{uuid.uuid4().hex}", "voice")
    state = await bridge(app.ainvoke({"text": "", "calls": [[name, args]], "results": []}, cfg))
    await bridge(prune(cfg))
    r = state["results"][0]
    out = {"ok": r["ok"], "output": r["output"]}
    if r.get("fallthrough"):
        out["hint"] = "use run_task"
    return out
