import time

from ultron import console
from ultron import config
from ultron import memory
from ultron import rag
from ultron import telemetry
from ultron.tiers import agent, planner, policy
from ultron.tiers.limits import RateLimited, is_rate_limit, limiter as default_limiter

FAILED = ("Gave up", "Stopped", "Needs", "Failed")


def build_brief(task):
    return memory.brief(task) + rag.brief(task)


def legacy_ok(text):
    return not str(text).startswith(FAILED)


def run_agent_tier(client, task, tier, brief, task_id, should_stop, limiter, agent_fn=agent.run_agent, plan="",
                   model=None):
    if tier == 3:
        model, thinking = model or config.TIER3_MODEL, config.TIER3_THINKING
        steps, seconds = config.TIER3_AGENT_STEPS, config.TIER3_AGENT_SECONDS
    else:
        model, thinking = config.TEXT_AGENT_MODEL, config.TEXT_AGENT_THINKING
        steps, seconds = config.TEXT_AGENT_STEPS, config.TEXT_AGENT_SECONDS
    return agent_fn(client, task, tier=tier, model=model, thinking=thinking, max_steps=steps, seconds=seconds,
                    should_stop=should_stop, task_id=task_id, plan=plan, brief=brief, limiter=limiter)


def attempt(client, task, tier, hint, brief, task_id, should_stop, limiter, plan_fn=planner.plan, agent_fn=agent.run_agent):
    if tier == 3 and policy.is_coding(task):
        for model in sorted(config.TIER3_MODELS, key=lambda m: limiter.wait_time(m) > 0):
            outcome = run_agent_tier(client, task, 3, brief, task_id, should_stop, limiter, agent_fn, model=model)
            if outcome.reason not in ("rate_limited", "error"):
                return outcome
            console.warn(f"{model} agent unavailable", str(outcome.reason))
            if outcome.steps:
                break
        return run_agent_tier(client, task, 0, brief, task_id, should_stop, limiter, agent_fn)
    plan = ""
    if tier == 3:
        plan = plan_fn(client, task, notes=memory.lessons(task), limiter=limiter)
    return run_agent_tier(client, task, 0, brief, task_id, should_stop, limiter, agent_fn, plan)


def run(client, task, hint, should_stop, legacy, *args, **kwargs):
    with telemetry.span("ultron.task", input=task, metadata={"hint": hint}) as span:
        text = _run(client, task, hint, should_stop, legacy, *args, **kwargs)
        span.finish_task(text)
    return text


def _run(client, task, hint, should_stop, legacy, limiter=default_limiter, plan_fn=planner.plan, agent_fn=agent.run_agent):
    started = time.time()
    task_id = memory.task_begin(task, hint)
    if not config.TIERS_ENABLED:
        text = legacy()
        memory.task_end(task_id, legacy_ok(text), "legacy", 0, time.time() - started, 0, text, 0)
        return text
    tier, why = policy.choose(task, hint, limiter)
    console.tier(f"starting at tier {tier}", why)
    brief = build_brief(task)
    steps = tokens = 0
    outcome, current, final = None, tier, tier
    while current is not None:
        final = current
        try:
            outcome = attempt(client, task, current, hint, brief, task_id, should_stop, limiter,
                              plan_fn, agent_fn=agent_fn)
        except Exception as e:
            reason = "rate_limited" if isinstance(e, RateLimited) or is_rate_limit(e) else "error"
            console.warn(f"tier {current} unavailable", f"{reason}: {e}")
            outcome = agent.Outcome(False, str(e)[:200], reason, 0, 0)
        steps += outcome.steps
        tokens += outcome.tokens
        console.tier(f"tier {current} ended: {outcome.reason}", outcome.summary)
        if outcome.ok or outcome.reason in ("stopped", "error", "rate_limited"):
            break
        current = policy.escalate(current, task, hint, limiter)
    secs = time.time() - started
    if outcome.reason in ("error", "rate_limited"):
        text = legacy()
        memory.task_end(task_id, legacy_ok(text), "legacy", steps, time.time() - started, tokens, text, 0)
        return text
    text = outcome.summary if outcome.ok else ("Stopped by the user." if outcome.reason == "stopped"
                                                else f"Failed: {outcome.summary}")
    memory.task_end(task_id, outcome.ok, outcome.reason, steps, secs, tokens, outcome.summary, final)
    return text
