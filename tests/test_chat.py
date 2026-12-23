from types import SimpleNamespace as NS

from google.genai import types

from ultron import chat, config
from ultron.tiers.limits import Limiter


def text(t):
    return NS(candidates=[NS(content=types.Content(role="model", parts=[types.Part(text=t)]))], usage_metadata=None)


def call(name, args, say=""):
    parts = ([types.Part(text=say)] if say else []) + [types.Part(function_call=types.FunctionCall(name=name, args=args))]
    return NS(candidates=[NS(content=types.Content(role="model", parts=parts))], usage_metadata=None)


class FakeClient:
    def __init__(self, replies):
        self.replies, self.seen = list(replies), []
        self.models = NS(generate_content=self.generate)

    def generate(self, model, contents, config):
        self.seen.append(list(contents))
        return self.replies.pop(0)


def make(replies, **kw):
    out = []
    c = Chat = chat.Chat(FakeClient(replies), say=out.append, limiter=Limiter(), powers="", decls=[], context=lambda q: "", **kw)
    return c, out


def test_small_talk_never_touches_the_computer():
    c, _ = make([text("Hey! Great to hear from you. What are you up to today?")],
                run_task=lambda *a: (_ for _ in ()).throw(AssertionError("no task for small talk")))
    assert "Great to hear" in c.send("hi")


def test_delegates_to_run_task_and_explains_result():
    ran = []
    c, out = make([call("run_task", {"task": "open notepad", "complexity": "simple"}, say="Opening Notepad for you."),
                   text("Notepad is open and ready. Want me to type something in it?")],
                  run_task=lambda task, hint: ran.append((task, hint)) or "Opened Notepad")
    answer = c.send("could you pull up notepad")
    assert ran == [("open notepad", "simple")]
    assert "ready" in answer
    assert any("Opening Notepad" in line for line in out)
    assert c.history[-2].parts[0].function_response.response["result"]["ok"] is True


def test_failed_task_is_reported_as_failed_to_the_model():
    c, _ = make([call("run_task", {"task": "x", "complexity": "simple"}), text("That didn't work.")],
                run_task=lambda t, h: "Failed: window not found")
    c.send("do x")
    assert c.history[-2].parts[0].function_response.response["result"]["ok"] is False


def test_direct_tool_and_memory_across_turns():
    c, _ = make([call("remember", {"fact": "user is called Sai"}), text("Nice to meet you, Sai!"), text("You're Sai.")],
                run_direct=lambda n, a: {"ok": True, "output": "saved"})
    c.send("my name is Sai")
    assert c.send("what's my name?") == "You're Sai."
    assert len(c.client.seen[-1]) >= 4


def test_rate_limit_becomes_a_friendly_message():
    class Boom(FakeClient):
        def generate(self, *a, **k):
            raise RuntimeError("500 server blew up")
    c = chat.Chat(Boom([]), say=lambda s: None, limiter=Limiter(), powers="", decls=[], context=lambda q: "")
    assert "Sorry" in c.send("hello")


def test_trim_keeps_history_starting_on_a_user_message(monkeypatch):
    monkeypatch.setattr(config, "CHAT_HISTORY", 4)
    c, _ = make([text(f"r{i}") for i in range(6)])
    for i in range(6):
        c.send(f"m{i}")
    assert chat.is_plain_user_turn(c.history[0]) and len(c.history) <= 5
