import asyncio
import os
import sqlite3
import tempfile
from contextlib import closing
from types import SimpleNamespace

tmp = tempfile.mkdtemp()
os.environ.setdefault("ULTRON_DATA", tmp)
os.environ.setdefault("FILE_ROOTS", tmp)

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from ultron import config
from ultron import memory
from ultron.tier0 import graph
from ultron.tier0 import tools
from ultron.tiers import agent, dispatch, planner, policy
from ultron.tiers.limits import Limiter, RateLimited, is_rate_limit, retry_after

HEAVY_TASK = "research three laptops, compare their prices, then summarize everything in a spreadsheet and organize the notes"


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    monkeypatch.setattr(memory, "DB", tmp_path / "m.db")
    with closing(sqlite3.connect(memory.DB)) as db:
        db.executescript(memory.SCHEMA)
    memory.active_task = 0
    monkeypatch.setattr(config, "TIER3_ENABLED", True)
    monkeypatch.setattr(config, "TIER3_DAILY_CAP", 3)
    monkeypatch.setattr(config, "TIER3_MIN_GAP_SECONDS", 900)


def limiter(tier="tier3", **kw):
    return Limiter(tier=tier, overrides={}, margin=1.0, **kw)


class Boom(Exception):
    code = 429


def test_rpm_window():
    clock = Clock()
    lim = limiter("free", clock=clock)
    for _ in range(5):
        lim.record("gemini-4-hydrogen")
    assert 55 < lim.wait_time("gemini-4-hydrogen") <= 60
    clock.advance(61)
    assert lim.wait_time("gemini-4-hydrogen") == 0


def test_tpm_window_and_margin():
    clock = Clock()
    lim = Limiter(tier="free", overrides={}, margin=0.8, clock=clock)
    assert lim.limits("gemini-4-live") == {"tpm": 52_000}
    lim.record("gemini-4-live", 50_000)
    assert lim.wait_time("gemini-4-live", 5_000) > 0
    clock.advance(61)
    assert lim.wait_time("gemini-4-live", 5_000) == 0


def test_daily_cap_persists_and_resets():
    now = [1_800_000_000.0]
    lim = limiter("free", wall=lambda: now[0])
    memory.put(lim.day_key("gemini-4-hydrogen"), "20")
    assert lim.wait_time("gemini-4-hydrogen") >= 1
    now[0] += 86400
    assert lim.wait_time("gemini-4-hydrogen") == 0
    lim.record("gemini-4-hydrogen")
    assert lim.used_today("gemini-4-hydrogen") == 1


def test_acquire_gives_up_when_wait_too_long():
    clock = Clock()
    lim = limiter("free", clock=clock)
    for _ in range(5):
        lim.record("gemini-4-hydrogen")
    with pytest.raises(RateLimited):
        lim.acquire("gemini-4-hydrogen", max_wait=5)


def test_call_retries_after_429():
    clock = Clock()
    lim = limiter(clock=clock)
    calls = []

    def fn():
        calls.append(1)
        if len(calls) == 1:
            raise Boom("429 RESOURCE_EXHAUSTED retryDelay: 3s")
        return "ok"

    assert lim.call("gemini-4-hydrogen", fn, sleep=lambda s: clock.advance(s)) == "ok"
    assert len(calls) == 2 and clock.now >= 1003


def test_retry_parsing():
    assert retry_after(Exception("Please retry in 36.4s")) == 36.4
    assert retry_after(Exception("{'retryDelay': '12s'}")) == 12
    assert retry_after(Exception("retryDelay 500ms")) == 0.5
    assert is_rate_limit(Boom("x")) and not is_rate_limit(ValueError("x"))


def test_score_and_hint_tiers():
    lim = limiter()
    assert policy.score("open settings") == 0
    assert policy.score(HEAVY_TASK) >= 8
    assert policy.choose("open settings", "simple", lim)[0] == 0
    assert policy.choose("open settings and change the theme", "complex", lim)[0] == 0
    assert policy.choose("open settings", None, lim)[0] == 0


def test_tier3_needs_extensive_and_a_high_score():
    lim = limiter()
    assert policy.choose("open settings", "extensive", lim)[0] == 0
    assert policy.choose(HEAVY_TASK, "complex", lim)[0] == 3
    assert policy.choose(HEAVY_TASK, "simple", lim)[0] == 0
    assert policy.choose(HEAVY_TASK, "extensive", lim)[0] == 3
    assert policy.choose(HEAVY_TASK, None, lim)[0] == 3


def test_tier3_is_rare():
    lim = limiter()
    first = memory.task_begin(HEAVY_TASK, "extensive")
    memory.task_end(first, True, "done", 5, 30, 0, "ok", 3)
    tier, why = policy.choose(HEAVY_TASK + " again", "extensive", lim)
    assert tier == 0 and "used recently" in why
    config.TIER3_MIN_GAP_SECONDS = 0
    for _ in range(2):
        t = memory.task_begin("another heavy job", "extensive")
        memory.task_end(t, True, "done", 5, 30, 0, "ok", 3)
    assert policy.choose("research and compare many things, then summarize and organize all of it", "extensive", lim)[0] == 0


def test_tier3_blocked_when_hydrogen_is_rate_limited():
    lim = limiter("free")
    for _ in range(5):
        lim.record("gemini-4-hydrogen")
    assert policy.choose(HEAVY_TASK, "extensive", lim)[0] == 3  # helium is still free
    for _ in range(5):
        lim.record("gemini-helium")
    tier, why = policy.choose(HEAVY_TASK, "extensive", lim)
    assert tier == 0 and "rate limited" in why


def test_escalation_chain():
    lim = limiter()
    assert policy.escalate(0, "open settings", "simple", lim) is None
    assert policy.escalate(0, HEAVY_TASK, "extensive", lim) == 3
    assert policy.escalate(3, HEAVY_TASK, "extensive", lim) is None


def test_memory_masks_text_and_summarizes_steps():
    task = memory.task_begin("open store and search spotify")
    memory.log_step(None, 0, "open_app", {"name": "Microsoft Store"}, True, 200)
    memory.log_step(None, 0, "type_text", {"text": "my secret"}, True, 20)
    memory.log_step(None, 0, "click", {"name": "Search"}, False, 20)
    stored = memory.query("SELECT args FROM steps WHERE tool = 'type_text'")[0][0]
    assert "secret" not in stored
    assert memory.step_summary(task) == "open_app(Microsoft Store) > type_text"
    memory.task_end(task, True, "done", 3, 2, 0, "ok", 0)
    assert "worked at tier 0" in memory.lessons("search spotify in store open")
    assert memory.active_task == 0


def scripted_agent(results, seen=None):
    def fake(client, task, **kw):
        if seen is not None:
            seen.append(kw)
        key = kw["tier"] if kw["tier"] in results else 0
        out = results[key]
        if isinstance(out, Exception):
            raise out
        return out
    return fake


def go(task, hint, results, seen=None, legacy="legacy answer", **kw):
    plans = []
    text = dispatch.run(None, task, hint, kw.pop("stop", lambda: False), lambda: legacy,
                        limiter=limiter(), agent_fn=scripted_agent(results, seen),
                        plan_fn=lambda client, task, **k: plans.append(1) or "1. do it")
    row = memory.query("SELECT tier, ok, reason FROM tasks ORDER BY id DESC LIMIT 1")[0]
    return text, row, plans


def test_dispatch_tier0_success():
    seen = []
    text, row, plans = go("open settings", "simple", {0: agent.Outcome(True, "Opened.", "done", 2, 10)}, seen)
    assert text == "Opened." and row == (0, 1, "done") and not plans
    assert seen[0]["model"] == config.TEXT_AGENT_MODEL


def test_dispatch_tier3_plans_with_hydrogen_then_executes_with_lite():
    seen = []
    text, row, plans = go(HEAVY_TASK, "extensive", {0: agent.Outcome(True, "Report ready.", "done", 12)}, seen)
    assert text == "Report ready." and row[0] == 3 and plans == [1]
    assert seen[0]["plan"] == "1. do it"
    assert seen[0]["tier"] == 0
    assert seen[0]["model"] == config.TEXT_AGENT_MODEL


def test_dispatch_coding_runs_tier3_hydrogen_and_falls_back_to_lite():
    seen = []
    text, row, _ = go("write python code to sort numbers", "extensive", {
        3: agent.Outcome(False, "429", "rate_limited", 0),
        0: agent.Outcome(True, "Sorted.", "done", 2),
    }, seen)
    assert text == "Sorted." and row == (3, 1, "done")
    assert [s["model"] for s in seen] == [*config.TIER3_MODELS, config.TEXT_AGENT_MODEL]


def test_dispatch_never_uses_tier3_for_ordinary_tasks():
    text, row, plans = go("open settings and change the theme", "complex", {
        0: agent.Outcome(False, "stuck", "gave_up", 9)})
    assert text == "Failed: stuck" and row == (0, 0, "gave_up") and not plans


def test_dispatch_starts_heavy_tasks_at_tier3_without_a_hint():
    seen = []
    text, row, plans = go(HEAVY_TASK, None, {0: agent.Outcome(True, "Done.", "done", 5)}, seen)
    assert text == "Done." and row[0] == 3 and plans == [1]
    assert [s["plan"] for s in seen] == ["1. do it"]


def test_dispatch_falls_back_to_the_legacy_loop_on_errors():
    text, row, _ = go("open settings", "simple", {0: RuntimeError("no connection")})
    assert text == "legacy answer" and row[2] == "legacy"
    text, row, _ = go("open settings again", "simple", {0: RateLimited("gemini-3.5-flash-lite", 90)})
    assert text == "legacy answer" and row[2] == "legacy"


def test_dispatch_reports_stop():
    text, row, _ = go("open settings", "simple", {0: agent.Outcome(False, "Stopped by the user.", "stopped")})
    assert text == "Stopped by the user." and row[2] == "stopped"


def test_dispatch_with_tiers_disabled(monkeypatch):
    monkeypatch.setattr(config, "TIERS_ENABLED", False)
    text, row, _ = go("open settings", "simple", {})
    assert text == "legacy answer" and row == (0, 1, "legacy")


class FakeModels:
    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.config = reply, error, None

    def generate_content(self, model, contents, config):
        self.config = config
        if self.error:
            raise self.error
        return SimpleNamespace(text=self.reply)


def test_planner_asks_for_a_short_plan():
    models = FakeModels('{"steps": ["Open Chrome", "Search laptops", "Compare prices"], "check": "A table exists"}')
    text = planner.plan(SimpleNamespace(models=models), "compare laptops", limiter=limiter())
    assert text == "1. Open Chrome\n2. Search laptops\n3. Compare prices\nCHECK: A table exists"
    cfg = models.config
    assert cfg.max_output_tokens == config.TIER3_MAX_OUTPUT_TOKENS
    assert str(cfg.thinking_config.thinking_level).upper().endswith(config.TIER3_THINKING)
    assert "at most 8 steps" in cfg.system_instruction


def test_planner_failure_is_not_fatal():
    models = FakeModels(error=RuntimeError("down"))
    assert planner.plan(SimpleNamespace(models=models), "x", limiter=limiter()) == ""
    assert planner.plan(SimpleNamespace(models=FakeModels("not json")), "x", limiter=limiter()) == ""


def test_worker_tools_bypass_the_busy_lock(monkeypatch):
    monkeypatch.setattr(graph, "busy", lambda: True)
    monkeypatch.setitem(tools.TOOLS["scroll"], "fn", lambda **kw: "scrolled")
    monkeypatch.setitem(tools.TOOLS["scroll"], "ui", True)

    async def go_():
        app = graph.build(InMemorySaver())
        cfg = graph.config_for("busy-test", "test")
        base = {"text": "", "calls": [["scroll", {"direction": "down", "amount": 1}]], "results": []}
        blocked = await app.ainvoke(dict(base), cfg)
        allowed = await app.ainvoke(dict(base, bypass=True), graph.config_for("busy-test-2", "test"))
        return blocked, allowed

    blocked, allowed = asyncio.run(go_())
    assert blocked["results"][0]["output"].startswith("busy")
    assert allowed["results"][0]["output"] == "scrolled"


def test_backup_model_takes_over_when_primary_is_limited():
    lim = limiter("free")
    for _ in range(5):
        lim.record("gemini-4-hydrogen")
    assert lim.first_available(("gemini-4-hydrogen", "gemini-helium"), lambda m: m) == "gemini-helium"


def test_backup_model_takes_over_on_server_429():
    lim = limiter()

    def fn(model):
        if model == "gemini-4-hydrogen":
            raise Boom("429")
        return model

    assert lim.first_available(("gemini-4-hydrogen", "gemini-helium"), fn) == "gemini-helium"


def test_free_tier_limits_cover_lite_and_embeddings():
    lim = Limiter(tier="free", overrides={}, margin=0.8)
    assert lim.limits("gemini-3.5-flash-lite") == {"rpm": 12, "tpm": 200_000, "rpd": 400}
    assert lim.limits("gemini-embedding-001")["tpm"] == 24_000


def test_actual_token_usage_replaces_estimate():
    lim = limiter("free")
    reply = SimpleNamespace(usage_metadata=SimpleNamespace(prompt_token_count=9000))
    lim.call("gemini-3.5-flash-lite", lambda: reply, tokens=10)
    assert lim.events["gemini-3.5-flash-lite"][-1][1] == 9000
