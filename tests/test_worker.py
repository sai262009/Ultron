import asyncio
from types import SimpleNamespace

from ultron import voice
from ultron.agent import core
from ultron.tiers import agent
from ultron.tiers.limits import Limiter


def test_live_api_is_conversation_only():
    names = {d["name"] for d in voice.TOOLS[0]["function_declarations"]}
    assert names == {"run_task", "task_status", "stop_task", "end_session", "tell_agent", "answer_agent"}
    assert not names & {"click", "scroll", "open_app", "type_text", "press_keys"}


def test_announce_is_optional_and_never_forces_tts(monkeypatch):
    sent = []

    class FakeSession:
        async def send_client_content(self, turns, turn_complete=True):
            sent.append(turns.parts[0].text)

    monkeypatch.setattr(voice, "say_local", lambda *a: (_ for _ in ()).throw(AssertionError("must not force say_local")))
    monkeypatch.setattr(voice, "speak_via_live", lambda *a: (_ for _ in ()).throw(AssertionError("must not force second live")))
    state = {"out": 0.0, "last": 0.0, "tts": False}
    asyncio.run(voice.announce(FakeSession(), state, "Opened Notepad."))
    assert len(sent) == 1
    assert "[TASK RESULT] Opened Notepad." in sent[0]
    assert "optional" in sent[0].lower()


def test_task_status_reports_flash_lite_progress():
    from ultron import tasks
    tasks.reset_for_tests()
    sent = []

    class FakeSession:
        async def send_tool_response(self, function_responses):
            sent.extend(function_responses)

    state = {"last": 0.0, "running": 1, "task": "open notepad", "last_task": "open notepad",
             "last_result": "", "turn_routes": []}
    info = tasks.register("open notepad", "simple", True)
    tasks.update_progress(3, "click {'name': 'Save'} -> ok", "open notepad", info=info)
    fc = SimpleNamespace(id="1", name="task_status", args={})
    asyncio.run(voice.handle_call(FakeSession(), fc, state, None))
    msg = sent[0].response["result"]
    assert "step 3" in msg and "open notepad" in msg and "screen" in msg

    tasks.finish(info, status="done", result="Saved file.")
    asyncio.run(voice.handle_call(FakeSession(), fc, state, None))
    assert "Saved file." in sent[1].response["result"]
    tasks.reset_for_tests()


def test_lite_agent_updates_core_progress():
    replies = [
        SimpleNamespace(
            candidates=[SimpleNamespace(content=SimpleNamespace(parts=[
                SimpleNamespace(function_call=SimpleNamespace(name="click", args={"name": "OK"}))
            ]))],
            usage_metadata=None,
        ),
        SimpleNamespace(
            candidates=[SimpleNamespace(content=SimpleNamespace(parts=[
                SimpleNamespace(function_call=SimpleNamespace(name="finish", args={"success": True, "summary": "Clicked OK."}))
            ]))],
            usage_metadata=None,
        ),
    ]
    out = agent.run_agent(
        None, "click OK", tier=0, model="gemini-3.5-flash-lite", max_steps=5, seconds=10,
        should_stop=lambda: False, limiter=Limiter(),
        call=lambda n, a: {"ok": True, "output": "clicked"},
        windows=lambda: "ACTIVE: Dialog",
        generate=lambda: replies.pop(0),
    )
    assert out.ok and out.summary == "Clicked OK."
    assert core.progress["step"] == 1
    assert "click" in core.progress["thought"]
