import asyncio
import functools
import json
import os
import queue
import subprocess
import threading
import time
from contextlib import AsyncExitStack

import numpy as np
import sounddevice as sd
from google import genai
from google.genai import types

from ultron import console
from ultron import config
from ultron.agent import core
from ultron.tiers.limits import limiter
from ultron import memory
from ultron import interact
from ultron import tasks
from ultron.ui import overlay

LIVE_MODEL = getattr(config, "LIVE_MODEL", "gemini-4-live")
THINKING = getattr(config, "LIVE_THINKING", "MINIMAL")
SCHEDULING = {"scheduling": "WHEN_IDLE"} if str(THINKING or "MINIMAL").upper() == "MINIMAL" else {}
IDLE_SECONDS = max(10, getattr(config, "VOICE_IDLE_SECONDS", 20))
FIRST_TURN_SECONDS = getattr(config, "VOICE_FIRST_TURN_SECONDS", 12)
MUTE_WHILE_SPEAKING = getattr(config, "VOICE_MUTE_WHILE_SPEAKING", True)
USE_FALLBACK = getattr(config, "VOICE_FALLBACK", False)
WAKE_WORDS = set(getattr(config, "WAKE_WORDS", ("ultron",)))

SYSTEM_VOICE = """You are Ultron, a concise voice conversation assistant on the user's Windows PC.
You are purely for natural voice conversation with the user. You do NOT execute computer or system commands directly—your background computer-control brain (Flash Lite, which also consults Hydrogen for heavy/coding tasks) handles all system actions.
Keep your spoken replies short and natural (1-2 sentences by default; only go longer when the user asks for an explanation). The user can talk to you at any time, even while a task runs.

HOW TO ACT:
- Any computer or system action—opening apps, clicking, scrolling, typing, pressing keys, visiting or searching websites, looking in folders, managing files, reading the screen, timers, to-dos, memory, writing or running code—MUST go through run_task with a clear, self-contained instruction. Never try to do system commands yourself; always hand them to Flash Lite via run_task.
  Set complexity: simple (one app or a few clicks), complex (several steps or apps, careful reading), extensive (research, coding, comparing or organizing many items). Most tasks are simple or complex.
  Set needs_screen: true ONLY when the task requires on-screen activity that the user needs to see (watching YouTube, composing an email in Gmail, opening an app visually, drawing/pointing on screen). Set needs_screen: false for background tasks (research, calculations, running/writing code, finding/organizing files, timers, to-dos, memory).
- MULTIPLE SIMULTANEOUS TASKS: You can run multiple tasks AT THE SAME TIME without queuing or stopping the previous task! If the user asks for a new task while another is already running (e.g. YouTube is playing and they ask to compose an email in Gmail), immediately call run_task for the new task. When 2+ active tasks have needs_screen=true, Ultron automatically puts them in split screen side-by-side. If a task has needs_screen=false, it runs silently in the background without touching the screen layout.
- Never say you are doing something on the computer unless you called run_task in that same turn. run_task only STARTS the task; it runs in the background.
- When you receive [TASK RESULT], that task has finished. Speaking about it is OPTIONAL for small or routine tasks (like opening an app, clicking, scrolling, or simple actions—you may stay quiet). Speak out loud only if the user asked a question, needs the answer/result, or if the task failed or was stopped.
- If the user asks for status or what Ultron/Lite is doing, call task_status and tell them about all running tasks (including split-screen vs background).
- If they say stop or cancel, call stop_task (optionally with task_id to stop just one task, or omit to stop all). If they add a detail, correction or change to a running task, call tell_agent with it (do NOT confuse a brand new task with a correction).
- Messages starting with [AGENT QUESTION] mean Flash Lite needs an answer: ask the user that question out loud, briefly. When they answer, call answer_agent with their answer.
- You cannot see task progress yourself. For any question about progress or counts, call task_status and report only what it says. Never say you are watching, monitoring or will notify.
- If the user says be quiet or chup, reply "Okay" only.
- If the user states a lasting preference or fact, call run_task with "Remember: <fact>", complexity simple, needs_screen false.
- Never use incognito or private windows unless the user asks; if they do, call run_task with the word incognito in the task.
- Say each thing once. After a tool call, reply with a few words at most and do not narrate progress. Ask a question once, then wait silently.
- Chat freely and in depth for anything that needs no computer action; never call a tool for small talk or knowledge questions. When the user says goodbye or that they are done, say a short goodbye and call end_session."""

CLASSIFY_PROMPT = """A user spoke to a voice assistant that controls their Windows PC.
Decide whether the utterance asks for something to be DONE on the computer (open or switch to an app,
go to the desktop, visit or search a website, click, type, scroll, create a file, ...).
Greetings, small talk, questions about the assistant, status questions and stop/cancel commands are NOT tasks.
Reply with JSON only: {"task": "<one clear self-contained instruction>"} or {"task": null}."""

TOOLS = [{"function_declarations": [
    {"name": "run_task", "behavior": "NON_BLOCKING",
     "description": "Start a task on the user's computer simultaneously (does NOT queue or cancel other running tasks). "
                    "Set needs_screen=true only if the user needs to see it on screen; otherwise it runs in the background.",
     "parameters": {"type": "OBJECT", "properties": {
         "task": {"type": "STRING", "description": "Full instruction for the computer agent"},
         "complexity": {"type": "STRING", "enum": ["simple", "complex", "extensive"],
                        "description": "simple: one app or a few clicks. complex: several steps or apps, or careful "
                                       "reading of the screen. extensive: a long multi-part job (research, comparing, "
                                       "organizing many items). Use extensive rarely."},
         "needs_screen": {"type": "BOOLEAN",
                          "description": "true if this task requires visible on-screen activity the user needs to see "
                                         "(e.g. YouTube, Gmail compose, opening apps visually). false for background work "
                                         "(research, code, files, timers, memory)."}},
         "required": ["task", "complexity", "needs_screen"]}},
    {"name": "task_status", "behavior": "NON_BLOCKING",
     "description": "Get the current status of all running Flash Lite tasks (split screen or background)."},
    {"name": "stop_task", "behavior": "NON_BLOCKING",
     "description": "Stop a running computer task (by task_id) or all running tasks if task_id is omitted.",
     "parameters": {"type": "OBJECT", "properties": {
         "task_id": {"type": "INTEGER", "description": "Optional task number from task_status"}}}},
    {"name": "end_session", "behavior": "NON_BLOCKING", "description": "End the conversation."},
    {"name": "tell_agent", "behavior": "NON_BLOCKING",
     "description": "Pass a correction, extra detail or change of plan to the Flash Lite agent that is ALREADY running a task, "
                    "without restarting it. Use for 'actually make it blue', 'also add X', 'skip that', 'use the other folder'.",
     "parameters": {"type": "OBJECT", "properties": {"text": {"type": "STRING", "description": "What the user said, with full detail"}},
                    "required": ["text"]}},
    {"name": "answer_agent", "behavior": "NON_BLOCKING",
     "description": "Give the Flash Lite agent the user's answer to a question it asked (you receive these as [AGENT QUESTION]).",
     "parameters": {"type": "OBJECT", "properties": {"text": {"type": "STRING", "description": "The user's answer"}},
                    "required": ["text"]}},
]}]


def rms(data):
    x = np.frombuffer(data, dtype=np.int16).astype(np.float32)
    return float(np.sqrt(np.mean(x * x)) / 32768) if x.size else 0.0


_bg = set()


def spawn(coro):
    t = asyncio.create_task(coro)
    _bg.add(t)

    def done(task):
        _bg.discard(task)
        if not task.cancelled() and task.exception():
            console.fail("background task error", repr(task.exception()))
    t.add_done_callback(done)
    return t


_model = None


def find_local_model():
    custom = getattr(config, "VOSK_MODEL_PATH", "")
    for base in ([custom] if custom else []) + [str(config.ROOT / "models"), str(config.ROOT)]:
        candidates = [base] + [os.path.join(base, d) for d in sorted(os.listdir(base))] if os.path.isdir(base) else []
        for c in candidates:
            if os.path.isdir(os.path.join(c, "am")) and os.path.isdir(os.path.join(c, "conf")):
                return c
    return None


def load_wake_model(Model):
    path = find_local_model()
    if path:
        console.info("loading wake-word model", path)
        return Model(path)
    console.info("downloading wake-word model", "about 40 MB")
    try:
        return Model(lang="en-us")
    except Exception:
        raise SystemExit(
            "\nThe automatic model download failed. Fix it once, manually:\n"
            "  1. Delete the folder  C:\\Users\\<you>\\.cache\\vosk  (if it exists)\n"
            "  2. Download  https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip\n"
            "  3. Unzip it into the 'models' folder at the project root (or set VOSK_MODEL_PATH)\n"
            "  4. Run Ultron again")


def wait_for_wake():
    global _model
    from vosk import KaldiRecognizer, Model, SetLogLevel
    if _model is None:
        SetLogLevel(-1)
        _model = load_wake_model(Model)
    rec = KaldiRecognizer(_model, 16000)
    overlay.log("Say “Hey Ultron” to start")
    console.voice("listening for the wake word", "Ctrl+C to quit")
    shown, shown_at = "", 0.0
    with sd.RawInputStream(samplerate=16000, channels=1, dtype="int16", blocksize=3200) as mic:
        while True:
            data, _ = mic.read(3200)
            data = bytes(data)
            if rec.AcceptWaveform(data):
                text = json.loads(rec.Result()).get("text", "")
            else:
                text = json.loads(rec.PartialResult()).get("partial", "")
            if text and text != shown:
                shown, shown_at = text, time.time()
                overlay.subtitle("you", text)
            elif shown and time.time() - shown_at > 2.5:
                shown = ""
                overlay.subtitle("clear", "")
            if WAKE_WORDS & set(text.split()):
                overlay.subtitle("clear", "")
                return


class Speaker:
    def __init__(self):
        self.q = queue.Queue()
        self.busy = False
        self.until = 0.0
        self.stream = sd.RawOutputStream(samplerate=24000, channels=1, dtype="int16")
        self.stream.start()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            data = self.q.get()
            if data is None:
                return
            self.busy = True
            overlay.level(min(rms(data) * 5, 1.0))
            try:
                self.stream.write(data)
            except Exception as e:
                console.warn("speaker error", str(e))
            self.until = time.monotonic() + self.stream.latency
            self.busy = not self.q.empty()

    def play(self, data):
        self.q.put(data)

    def clear(self):
        try:
            while True:
                self.q.get_nowait()
        except queue.Empty:
            pass

    def close(self):
        self.clear()
        self.q.put(None)
        try:
            self.stream.stop()
            self.stream.close()
        except Exception:
            pass


def quiet_close(fn):
    @functools.wraps(fn)
    async def wrapper(*args, **kwargs):
        try:
            return await fn(*args, **kwargs)
        except Exception as e:
            if "ConnectionClosed" in type(e).__name__ or "1000" in str(e):
                return
            raise
    return wrapper


async def send_text(session, text):
    try:
        await session.send_client_content(turns=types.Content(role="user", parts=[types.Part(text=text)]),
                                          turn_complete=True)
    except Exception:
        await session.send_realtime_input(text=text)


class NoiseGate:
    def __init__(self, threshold, hold):
        self.threshold, self.hold = threshold, hold
        self.reset()

    def reset(self):
        self.loud, self.open_until, self.held = 0, 0.0, []

    def feed(self, data, now):
        self.loud = self.loud + 1 if rms(data) >= self.threshold else 0
        if now < self.open_until:
            if self.loud:
                self.open_until = now + self.hold
            return [data]
        if self.loud >= 2:
            self.open_until = now + self.hold
            out, self.held = self.held + [data], []
            return out
        self.held = (self.held + [data])[-2:]
        return [bytes(len(data))]


@quiet_close
async def pump_mic(session, q, speaker, state):
    gate = NoiseGate(config.MIC_GATE, config.MIC_GATE_HOLD)
    while True:
        data = await q.get()
        now = time.monotonic()
        if state["tts"] or (MUTE_WHILE_SPEAKING and (speaker.busy or now - speaker.until < config.MIC_ECHO_TAIL)):
            gate.reset()
            chunks = [bytes(len(data))]
        else:
            overlay.level(min(rms(data) * 8, 1.0))
            chunks = gate.feed(data, now)
        for chunk in chunks:
            await session.send_realtime_input(
                audio=types.Blob(data=chunk, mime_type="audio/pcm;rate=16000"))


def say_local(text):
    cmd = ("Add-Type -AssemblyName System.Speech; "
           "(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak($env:ULTRON_SAY)")
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", cmd], timeout=40,
                       env={**os.environ, "ULTRON_SAY": str(text)[:400]}, creationflags=0x08000000)
    except Exception as e:
        console.warn("local speech failed", str(e))


async def speak_via_live(state, text):
    cfg = {"response_modalities": ["AUDIO"],
           "system_instruction": "You read messages aloud. Say the message back to the user in "
                                 "short, natural sentences (at most three). Add nothing else."}
    if THINKING:
        cfg["thinking_config"] = {"thinking_level": THINKING}
    client, speaker = state["live"], state["speaker"]
    try:
        cm = client.aio.live.connect(model=LIVE_MODEL, config=cfg)
        side = await cm.__aenter__()
    except Exception:
        cfg.pop("thinking_config", None)
        cm = client.aio.live.connect(model=LIVE_MODEL, config=cfg)
        side = await cm.__aenter__()
    got = False
    try:
        await send_text(side, f"Message: {text}")
        async for msg in side.receive():
            sc = getattr(msg, "server_content", None)
            if not sc:
                continue
            for part in (sc.model_turn.parts or []) if sc.model_turn else []:
                if part.inline_data and part.inline_data.data:
                    got = True
                    state["out"] = time.time()
                    speaker.play(part.inline_data.data)
            if getattr(sc, "turn_complete", False):
                break
    finally:
        await cm.__aexit__(None, None, None)
    return got


async def announce(session, state, result):
    overlay.subtitle("ultron", str(result)[:200])
    state["last"] = time.time()
    await send_text(
        session,
        f"[TASK RESULT] {result}\n"
        "(Speaking this out loud is optional for small or routine tasks; only speak if the user asked a question, "
        "needs the answer, or the task failed or was stopped.)",
    )


async def run_job(session, state, agent_client, info):
    console.task(f"running #{info.id} ({info.label(len(tasks.screen_tasks()))})", info.task)
    try:
        result = await asyncio.to_thread(core.run, agent_client, info.task, info.stop, info.hint, info.needs_screen, info)
    except Exception as e:
        console.exception("task crashed")
        result = f"The task crashed: {e}"
    status = "stopped" if str(result).startswith("Stopped") else ("failed" if str(result).startswith(("Failed", "Gave up", "Needs")) else "done")
    tasks.finish(info, status=status, result=result)
    state["running"] = tasks.count()
    state["last"] = time.time()
    state["last_task"] = info.task
    state["last_task_at"] = time.time()
    state["last_result"] = str(result)
    console.done(f"task #{info.id} finished", str(result))
    overlay.log(f"Finished #{info.id}: " + str(result)[:100])
    if not (status == "done" and info.hint == "simple" and info.needs_screen):
        await announce(session, state, f"[#{info.id} {info.task[:50]}] {result}")


def start_task(session, state, agent_client, task, hint=None, needs_screen=None):
    task = task.strip()
    if tasks.is_duplicate(task):
        return None
    info = tasks.register(task, hint=hint, needs_screen=needs_screen)
    state["gen"] += 1
    state["stop"] = info.stop
    state["running"] = tasks.count()
    state["task"] = task
    state["last_task"], state["last_task_at"] = task, time.time()
    state["last"] = time.time()
    mode = info.label(len(tasks.screen_tasks()))
    console.task(f"starting #{info.id} ({mode})", task)
    overlay.log(f"Task #{info.id} [{mode}]: " + task[:110])
    spawn(run_job(session, state, agent_client, info))
    return info


async def handle_call(session, fc, state, agent_client):
    name, args = fc.name, dict(fc.args or {})
    state["last"] = time.time()
    try:
        if name == "run_task":
            task = str(args.get("task", "")).strip()
            if not task:
                result = "error: empty task"
            else:
                info = start_task(session, state, agent_client, task, args.get("complexity"), args.get("needs_screen"))
                if info:
                    vis = len(tasks.screen_tasks())
                    mode = "split screen" if info.needs_screen and vis >= 2 else ("on screen" if info.needs_screen else "background")
                    result = (f"Task #{info.id} started on Flash Lite ({mode}; {tasks.count()} active task(s)). "
                              "Other running tasks continue simultaneously. You will get a [TASK RESULT] message when it ends.")
                else:
                    result = "That exact task is already running."
        elif name == "task_status":
            result = tasks.status_text()
        elif name == "stop_task":
            tid = args.get("task_id")
            ids = tasks.stop(int(tid) if tid is not None else None)
            result = f"Stopping task(s): {', '.join(f'#{i}' for i in ids)}." if ids else "No task is running."
        elif name == "tell_agent":
            text = str(args.get("text", "")).strip()
            if tasks.count() and text:
                interact.add_note(text)
                result = "Passed to the running task(s). It will use it on its next step."
            else:
                result = "No task is running; use run_task with the full instruction instead."
        elif name == "answer_agent":
            result = ("Answer delivered." if interact.answer(str(args.get("text", "")))
                      else "The agent is not waiting for an answer right now.")
        elif name == "end_session":
            state["end_at"] = time.time() + 5
            result = "ok"
        else:
            result = "unknown tool"
    except Exception as e:
        console.exception(f"tool {name} crashed")
        result = f"error: {e}"
    await session.send_tool_response(function_responses=[
        types.FunctionResponse(id=fc.id, name=name, response={"result": result}, **SCHEDULING)])


def classify(agent_client, text):
    cfg = types.GenerateContentConfig(system_instruction=CLASSIFY_PROMPT, response_mime_type="application/json")
    reply = limiter.call(config.MODEL, lambda: agent_client.models.generate_content(
        model=config.MODEL, contents=f"Utterance: {text}", config=cfg),
        tokens=(len(CLASSIFY_PROMPT) + len(text)) // 4)
    data = json.loads(reply.text)
    task = data.get("task") if isinstance(data, dict) else None
    return task.strip() if isinstance(task, str) and task.strip() else None


async def fallback(session, state, agent_client, heard):
    gen0 = state["gen"]
    try:
        task = await asyncio.to_thread(classify, agent_client, heard)
    except Exception as e:
        console.warn("fallback classifier error", str(e))
        return
    console.voice("model did not call a tool, falling back", f"heard {heard!r}")
    if task and state["gen"] == gen0 and not state["turn_routes"] and not (
            state["last_task"] and time.time() - state["last_task_at"] < 25 and memory.similar(state["last_task"], task, 0.7)):
        start_task(session, state, agent_client, task)


CONTEXT_AGE = getattr(config, "CONTEXT_MAX_AGE", 6 * 3600)
LABELS = {"user": "User", "ultron": "You", "task": "Task result"}


def context_block():
    try:
        turns = memory.recent_turns(("user", "ultron", "task"), 16, CONTEXT_AGE)
        facts = memory.latest_facts(10)
    except Exception:
        return ""
    parts = []
    if facts:
        parts.append("Things you know about the user (use them naturally, do not recite them):\n" + "\n".join(f"- {f}" for f in facts))
    try:
        summaries = memory.recent_summaries(3)
    except Exception:
        summaries = []
    if summaries:
        parts.append("Summaries of earlier sessions (oldest first):\n" + "\n".join(
            f"- {time.strftime('%d %b', time.localtime(ts))}: {t}" for ts, t in summaries))
    if turns:
        parts.append("Earlier conversation from previous sessions, oldest first. Use it only to understand "
                     "references like 'it', 'that', 'again' or 'the same'; never repeat or redo these "
                     "requests unless asked:\n" + "\n".join(f"{LABELS[k]}: {t}" for k, t in turns))
    return "\n\n".join(parts)


@quiet_close
async def receive(session, speaker, state, agent_client):
    ubuf = abuf = ""
    last_who = None
    logged = ""
    while True:
        async for msg in session.receive():
            sc = getattr(msg, "server_content", None)
            if sc:
                if getattr(sc, "interrupted", False):
                    speaker.clear()
                it = getattr(sc, "input_transcription", None)
                if it and it.text:
                    if last_who == "ultron":
                        ubuf = abuf = ""
                        overlay.subtitle("clear", "")
                    last_who = "you"
                    state["started"] = True
                    ubuf += it.text
                    state["heard"] += it.text
                    overlay.subtitle("you", ubuf.strip())
                    state["last"] = time.time()
                ot = getattr(sc, "output_transcription", None)
                if ot and ot.text:
                    if last_who != "ultron":
                        abuf = ""
                    last_who = "ultron"
                    state["out"] = time.time()
                    abuf += ot.text
                    overlay.subtitle("ultron", abuf.strip())
                    state["last"] = time.time()
                if sc.model_turn:
                    for part in sc.model_turn.parts or []:
                        if part.inline_data and part.inline_data.data:
                            state["started"] = True
                            state["out"] = time.time()
                            speaker.play(part.inline_data.data)
                            state["last"] = time.time()
                if getattr(sc, "turn_complete", False):
                    heard, state["heard"] = state["heard"].strip(), ""
                    called, state["tool_turn"] = state["tool_turn"], False
                    called = called or bool(state["turn_routes"])
                    state["turn_routes"] = []
                    console.voice("turn complete", f"heard {heard!r}  tool {'yes' if called else 'no'}")
                    reply = abuf.strip()
                    try:
                        memory.log_turn("user", heard)
                        if reply and reply != logged:
                            memory.log_turn("ultron", reply)
                            logged = reply
                    except Exception:
                        pass
                    if USE_FALLBACK and heard and not called:
                        spawn(fallback(session, state, agent_client, heard))
            tc = getattr(msg, "tool_call", None)
            if tc:
                state["tool_turn"] = True
                for fc in tc.function_calls:
                    console.tool(f"call {fc.name}", str(dict(fc.args or {})))
                    spawn(handle_call(session, fc, state, agent_client))


def summarize_session(agent_client, began):
    try:
        rows = memory.recent_turns(("user", "ultron", "task"), 30, time.time() - began + 5)
        if sum(1 for k, _ in rows if k == "user") < 2:
            return
        lines = "\n".join(f"{LABELS[k]}: {t[:200]}" for k, t in rows)
        prompt = ("Summarize this voice session in at most 3 short sentences: what the user wanted, what was done, any preferences "
                  "or unfinished business worth remembering.\n" + lines)
        reply = limiter.call(config.MODEL, lambda: agent_client.models.generate_content(
            model=config.MODEL, contents=prompt), tokens=len(prompt) // 4)
        memory.add_summary(reply.text)
    except Exception as e:
        console.debug(f"session summary skipped: {e}")


async def watch(state, speaker):
    shown = None
    while True:
        await asyncio.sleep(0.25)
        want = "speak" if speaker.busy else ("work" if state["running"] else "listen")
        if want != shown:
            shown = want
            overlay.mode(want)
        if state["running"] or speaker.busy or state["tts"]:
            state["last"] = time.time()
        busy = state["running"] or speaker.busy
        if state["end_at"] and time.time() > state["end_at"] and not speaker.busy:
            console.voice("session ended", "goodbye")
            return
        limit = IDLE_SECONDS if state["started"] else max(IDLE_SECONDS, FIRST_TURN_SECONDS)
        if not busy and time.time() - state["last"] > limit:
            console.voice("session ended", f"idle {limit}s")
            return


async def session_main(live_client, agent_client):
    state = {"last": time.time(), "running": 0, "end_at": None, "stop": None, "gen": 0,
             "task": "", "heard": "", "tool_turn": False, "started": False, "out": 0.0, "tts": False,
             "turn_routes": [], "last_task": "", "last_task_at": 0.0, "last_result": "", "began": time.time()}
    speaker = Speaker()
    state["speaker"] = speaker
    state["live"] = live_client
    loop = asyncio.get_running_loop()
    ctx = context_block()
    cfg = {"response_modalities": ["AUDIO"], "system_instruction": SYSTEM_VOICE + ("\n\n" + ctx if ctx else ""),
           "tools": TOOLS,
           "input_audio_transcription": {}, "output_audio_transcription": {},
           "realtime_input_config": {"automatic_activity_detection": {
               "start_of_speech_sensitivity": "START_SENSITIVITY_LOW",
               "prefix_padding_ms": 200, "silence_duration_ms": 600}}}
    if THINKING:
        cfg["thinking_config"] = {"thinking_level": THINKING}
    q = asyncio.Queue()

    def callback(indata, frames, t, status):
        loop.call_soon_threadsafe(q.put_nowait, bytes(indata))

    try:
        async with AsyncExitStack() as stack:
            stack.enter_context(sd.RawInputStream(samplerate=16000, channels=1, dtype="int16",
                                                  blocksize=1600, callback=callback))
            try:
                session = await stack.enter_async_context(
                    live_client.aio.live.connect(model=LIVE_MODEL, config=cfg))
            except Exception as e:
                if "thinking_config" not in cfg:
                    raise
                console.debug(f"retrying without thinking_config: {e}")
                del cfg["thinking_config"]
                session = await stack.enter_async_context(
                    live_client.aio.live.connect(model=LIVE_MODEL, config=cfg))
            state["last"] = time.time()

            def on_question(question):
                msg = (f"[AGENT QUESTION] The computer agent needs the user's answer: {question}\n"
                       "Ask the user this out loud now in one short sentence. When they answer, call answer_agent.")
                asyncio.run_coroutine_threadsafe(send_text(session, msg), loop)
            interact.listeners.append(on_question)
            state["on_question"] = on_question
            jobs = [asyncio.create_task(pump_mic(session, q, speaker, state)),
                    asyncio.create_task(receive(session, speaker, state, agent_client)),
                    asyncio.create_task(watch(state, speaker))]
            done, pending = await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
            for t in pending:
                t.cancel()
            for t in done:
                t.result()
    finally:
        if state.get("on_question") in interact.listeners:
            interact.listeners.remove(state["on_question"])
        if state["stop"]:
            state["stop"].set()
        tasks.stop()
        core.stop_event.set()
        speaker.close()
        await asyncio.to_thread(summarize_session, agent_client, state["began"])


def run(agent_client):
    live_client = genai.Client(api_key=config.API_KEY, http_options={"api_version": "v1beta"})
    while True:
        wait_for_wake()
        try:
            import winsound
            winsound.Beep(880, 90)
        except Exception:
            pass
        overlay.glow(True)
        overlay.log("Listening...")
        console.ok("session open, Ultron is listening")
        try:
            asyncio.run(session_main(live_client, agent_client))
        except KeyboardInterrupt:
            raise
        except Exception as e:
            console.exception("voice session error")
            overlay.log(f"Voice error: {e}")
        overlay.glow(False)
        overlay.mode("listen")
        overlay.subtitle("clear", "")
        time.sleep(0.6)