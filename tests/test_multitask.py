import asyncio
import threading
import time
from types import SimpleNamespace

import pytest

from ultron import tasks
from ultron import voice
from ultron.agent import core
from ultron.desktop import windows


@pytest.fixture(autouse=True)
def clean_tasks():
    tasks.reset_for_tests()
    yield
    tasks.reset_for_tests()


def test_detect_needs_screen():
    assert tasks.detect_needs_screen("open chrome, go to youtube and play a video") is True
    assert tasks.detect_needs_screen("go to gmail and write an email to Alex about the meeting") is True
    assert tasks.detect_needs_screen("open notepad and show my notes") is True
    assert tasks.detect_needs_screen("research the tallest mountain in the world") is False
    assert tasks.detect_needs_screen("write python code to sort a list and run it") is False
    assert tasks.detect_needs_screen("set a timer for 10 minutes") is False
    assert tasks.detect_needs_screen("check gmail in the background") is False


def test_split_screen_only_when_two_or_more_screen_tasks():
    yt = tasks.register("open chrome, go to youtube and play a video", "simple", True)
    assert tasks.needs_split_screen() is False
    assert yt.label(len(tasks.screen_tasks())) == "screen"

    bg = tasks.register("research python vs rust", "simple", False)
    assert tasks.needs_split_screen() is False
    assert bg.slot is None
    assert bg.label(len(tasks.screen_tasks())) == "background"

    gm = tasks.register("go to gmail and write an email to Sam", "complex", True)
    assert tasks.needs_split_screen() is True
    vis = len(tasks.screen_tasks())
    assert vis == 2
    assert yt.label(vis) == "screen · left"
    assert gm.label(vis) == "screen · right"
    assert "SPLIT SCREEN ACTIVE" in tasks.layout_hint(gm)
    assert "unless the user asked for a new window" in tasks.layout_hint(gm)
    assert "MODE: background task" in tasks.layout_hint(bg)


def test_tile_rects_split_screen_and_grid():
    area = (0, 0, 1920, 1040)
    assert windows.tile_rects(1, area) == [area]
    assert windows.tile_rects(2, area) == [
        (0, 0, 960, 1040),
        (960, 0, 1920, 1040),
    ]
    assert windows.tile_rects(3, area) == [
        (0, 0, 960, 1040),
        (960, 0, 1920, 520),
        (960, 520, 1920, 1040),
    ]


def test_bind_window_triggers_auto_tile_for_two_screen_tasks(monkeypatch):
    tiled = []
    monkeypatch.setattr(windows, "tile_windows", lambda hwnds, area=None: tiled.append(list(hwnds)) or [(h, (0, 0, 100, 100)) for h in hwnds])

    t1 = tasks.register("play youtube video", needs_screen=True)
    t2 = tasks.register("write email in gmail", needs_screen=True)
    assert tasks.bind_window(101, t1) is False
    assert tiled == []
    assert tasks.bind_window(202, t2) is True
    assert tiled == [[101, 202]]


def test_bind_window_does_not_tile_with_background_task(monkeypatch):
    tiled = []
    monkeypatch.setattr(windows, "tile_windows", lambda hwnds, area=None: tiled.append(list(hwnds)) or [])

    t1 = tasks.register("play youtube video", needs_screen=True)
    t2 = tasks.register("research quantum computing", needs_screen=False)
    tasks.bind_window(101, t1)
    tasks.bind_window(202, t2)
    assert tiled == []
    assert t2.hwnd is None


def test_voice_runs_youtube_and_gmail_simultaneously_without_cancelling(monkeypatch):
    started = []
    release = threading.Event()

    def fake_core_run(client, task, stop, hint=None, needs_screen=None, info=None):
        started.append((info.id, task, needs_screen))
        release.wait(timeout=2)
        return f"Done: {task}"

    monkeypatch.setattr(core, "run", fake_core_run)
    monkeypatch.setattr(voice, "announce", lambda *a, **k: asyncio.sleep(0))

    async def scenario():
        state = {"last": time.time(), "running": 0, "end_at": None, "stop": None, "gen": 0,
                 "task": "", "heard": "", "tool_turn": False, "started": False, "out": 0.0, "tts": False,
                 "turn_routes": [], "last_task": "", "last_task_at": 0.0, "last_result": "", "began": time.time()}
        responses = []

        class FakeSession:
            async def send_tool_response(self, function_responses):
                responses.extend(function_responses)

        s = FakeSession()
        fc1 = SimpleNamespace(id="1", name="run_task", args={
            "task": "open chrome, go to youtube and play a video", "complexity": "simple", "needs_screen": True})
        fc2 = SimpleNamespace(id="2", name="run_task", args={
            "task": "go to gmail and write an email to Sam about lunch", "complexity": "complex", "needs_screen": True})
        await voice.handle_call(s, fc1, state, None)
        await voice.handle_call(s, fc2, state, None)
        await asyncio.sleep(0.1)

        assert len(started) == 2
        assert len(tasks.active()) == 2
        assert tasks.needs_split_screen() is True
        assert not tasks.active()[0].stop.is_set()
        assert "split screen" in responses[1].response["result"]

        fc_status = SimpleNamespace(id="3", name="task_status", args={})
        await voice.handle_call(s, fc_status, state, None)
        status_msg = responses[2].response["result"]
        assert "2 tasks running simultaneously (split screen active)" in status_msg
        assert "screen · left" in status_msg
        assert "screen · right" in status_msg

        fc_stop1 = SimpleNamespace(id="4", name="stop_task", args={"task_id": started[0][0]})
        await voice.handle_call(s, fc_stop1, state, None)
        assert tasks.active()[0].stop.is_set()
        assert not tasks.active()[1].stop.is_set()

        release.set()
        await asyncio.sleep(0.1)

    asyncio.run(scenario())


def test_core_run_executes_concurrently_without_run_lock(monkeypatch):
    barrier = threading.Barrier(2, timeout=2.0)
    monkeypatch.setattr("ultron.tier0.try_run", lambda task: None)
    monkeypatch.setattr("ultron.tiers.dispatch.run", lambda client, task, hint, should_stop, legacy: (barrier.wait(), f"ok:{task}")[1])
    monkeypatch.setattr(core, "rag", SimpleNamespace(remember_task=lambda *a: None))

    out = []
    t1 = threading.Thread(target=lambda: out.append(core.run(None, "task A", needs_screen=True)))
    t2 = threading.Thread(target=lambda: out.append(core.run(None, "task B", needs_screen=True)))
    t1.start()
    t2.start()
    t1.join(timeout=3)
    t2.join(timeout=3)
    assert sorted(out) == ["ok:task A", "ok:task B"]


def test_tier0_try_run_serializes_task_id_and_routes_chrome_and_volume(monkeypatch):
    from ultron import config, tier0
    from ultron.tier0 import router, tools

    called = []
    monkeypatch.setitem(tools.TOOLS["open_app"], "fn", lambda name: called.append(("open_app", name)) or f"opened {name}")
    monkeypatch.setitem(tools.TOOLS["set_volume"], "fn", lambda level: called.append(("set_volume", level)) or f"volume set to {level}%")

    info = tasks.register("Open the Chrome browser.", needs_screen=True)
    tok = tasks.current_task.set(info)
    try:
        res1 = tier0.try_run("Open the Chrome browser.")
        res2 = tier0.try_run("Set the system volume to 50%.")
    finally:
        tasks.current_task.reset(tok)
        tier0.stop()

    assert res1 == "opened Chrome"
    assert res2 == "volume set to 50%"
    assert called == [("open_app", "Chrome"), ("set_volume", 50)]
    assert router.route("Set the system volume to 50%.") == [["set_volume", {"level": 50}]]
    assert config.VOICE_MUTE_WHILE_SPEAKING is True