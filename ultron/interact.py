"""Two-way channel between the user and a running task.

- ask(question): the agent asks the user something and waits for the answer.
- add_note(text): the user says something mid-task; the agent sees it on its next step.
Voice, text and the agents all go through here.
"""
import threading
import time

from ultron import console

_lock = threading.Lock()
_notes = []
_pending = {"q": None, "ev": None, "ans": None}
_active = {"n": 0}
listeners = []   # callables(question) told when the agent asks something (voice speaks it, text prints it)


def begin():
    with _lock:
        if _active["n"] == 0:
            _notes.clear()
        _active["n"] += 1


def end():
    with _lock:
        _active["n"] = max(0, _active["n"] - 1)


def task_active():
    return _active["n"] > 0


def pending_question():
    return _pending["q"]


def add_note(text):
    text = str(text).strip()
    if text:
        with _lock:
            _notes.append((time.time(), text))
    return bool(text)


def drain():
    with _lock:
        out = [t for _, t in _notes]
        _notes.clear()
    return out


def drain_text():
    notes = drain()
    if not notes:
        return ""
    return ("USER UPDATE (the user spoke or typed this WHILE you were working; it overrides earlier "
            "instructions where they conflict, follow it now): " + " | ".join(notes))


def _stopped():
    try:
        from ultron.agent import core
        return core.stop_event.is_set()
    except Exception:
        return False


def _screen(question, seconds):
    try:
        from ultron.ui import overlay
        overlay.subtitle("ultron", question)
        overlay.draw({"type": "remove", "id": "question"})
        overlay.draw({"type": "text", "id": "question", "text": question, "x": 50, "y": 14,
                      "size": 22, "seconds": seconds})
    except Exception:
        pass


def _clear_screen():
    try:
        from ultron.ui import overlay
        overlay.draw({"type": "remove", "id": "question"})
    except Exception:
        pass


def ask(question, timeout=180):
    question = str(question).strip()
    if not question:
        return "no question given"
    ev = threading.Event()
    with _lock:
        _pending.update(q=question, ev=ev, ans=None)
    console.info("Ultron asks", question)
    _screen(question, timeout)
    for fn in list(listeners):
        try:
            fn(question)
        except Exception as e:
            console.warn("question listener failed", str(e))
    end_at = time.time() + timeout
    got = False
    while time.time() < end_at:
        if ev.wait(0.5):
            got = True
            break
        if _stopped():
            break
    with _lock:
        ans = _pending["ans"]
        _pending.update(q=None, ev=None, ans=None)
    _clear_screen()
    if got and ans:
        return f"The user answered: {ans}"
    return "No answer from the user (timed out or stopped). Make your best assumption and say so."


def answer(text):
    """Deliver an answer to a pending question. Returns False if nothing was asked."""
    with _lock:
        ev = _pending["ev"]
        if ev is None:
            return False
        _pending["ans"] = str(text).strip()
    ev.set()
    return True


def route(text):
    """Route text/speech typed while Ultron is busy. Returns 'answer', 'note' or None."""
    if answer(text):
        return "answer"
    if task_active():
        return "note" if add_note(text) else None
    return None
