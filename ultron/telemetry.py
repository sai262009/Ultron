"""Optional Langfuse tracing for whole tasks. Does nothing unless LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set.

Each task becomes one trace with its input, outcome, and scores: success (0/1), latency_s, steps, tokens, tier.
The same numbers always land in the local SQLite `tasks` table, which scripts/benchmark.py and make_report.py use.
"""
import atexit
import contextlib
import os
import time

ENABLED = bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))
_registered = False


def _flush():
    try:
        from langfuse import get_client
        get_client().flush()
    except Exception:
        pass


class Span:
    def __init__(self, raw):
        self.raw, self.t0 = raw, time.perf_counter()

    def update(self, **kw):
        if self.raw is not None:
            try:
                self.raw.update(**kw)
            except Exception:
                pass

    def score(self, name, value, comment=None):
        if self.raw is not None:
            try:
                self.raw.score_trace(name=name, value=float(value), data_type="NUMERIC", comment=comment)
            except Exception:
                pass

    def finish_task(self, text):
        """Attach the outcome of the task that just ended (read from the local tasks table)."""
        if self.raw is None:
            return
        try:
            from ultron import memory
            rows = memory.query("SELECT tier, ok, reason, steps, secs, tokens FROM tasks ORDER BY id DESC LIMIT 1")
            tier, ok, reason, steps, secs, tokens = rows[0] if rows else (0, 0, "", 0, 0, 0)
        except Exception:
            tier, ok, reason, steps, tokens = 0, 0, "", 0, 0
        latency = round(time.perf_counter() - self.t0, 2)
        failed = str(text).startswith(("Failed", "Stopped", "Needs", "Gave up"))
        self.update(output=str(text)[:500], level="ERROR" if failed else "DEFAULT",
                    metadata={"tier": tier, "steps": steps, "tokens": tokens, "reason": reason, "latency_s": latency})
        self.score("success", 0 if failed else 1)
        self.score("latency_s", latency)
        self.score("steps", steps or 0)
        self.score("tokens", tokens or 0)
        self.score("tier", tier or 0)


@contextlib.contextmanager
def span(name, input=None, metadata=None):
    global _registered
    cm = raw = None
    if ENABLED:
        try:
            from langfuse import get_client
            cm = get_client().start_as_current_observation(name=name, as_type="span", input=str(input)[:500] if input else None,
                                                           metadata=metadata or {})
            raw = cm.__enter__()
            if not _registered:
                atexit.register(_flush)
                _registered = True
        except Exception:
            cm = raw = None
    try:
        yield Span(raw)
    finally:
        if cm is not None:
            try:
                cm.__exit__(None, None, None)
            except Exception:
                pass
