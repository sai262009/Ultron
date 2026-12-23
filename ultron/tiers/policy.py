import re
import time

from ultron import config
from ultron import memory
from ultron.tiers.limits import limiter as default_limiter

HEAVY = re.compile(r"\b(research|compare|analy[sz]e|summari[sz]e|report|organi[sz]e|clean ?up|audit|every|each|"
                   r"all of|all the|multiple|several|spreadsheet|inventory|migrate|set ?up|configure|collect|"
                   r"gather|fill (?:out|in))\b", re.I)
SEQUENCE = re.compile(r"\b(then|after that|afterwards|next|finally|once|and also|followed by|before)\b|;", re.I)
ACTIONS = re.compile(r"\b(open|go to|navigate|search|find|click|type|write|send|play|download|install|read|"
                     r"summari[sz]e|check|compare|copy|paste|save|delete|rename|move|create|fill|log ?in|sign ?in|"
                     r"scroll|select|close|watch|look up|explain|translate)\b", re.I)
READING = re.compile(r"\b(read|summari[sz]e|explain|tell me|find out|look up|compare|translate)\b", re.I)
CODING = re.compile(r"\b(?:write|create|generate|build|make|code|debug|fix|refactor|implement|run|execute)\b.{0,60}\b(?:code|script|program|"
                    r"function|class|python|javascript|node|algorithm|scraper|automation|regex|sql|api|cli|bot)\b|"
                    r"\b(?:in|using|with) (?:python|javascript|node)\b|\bcalculate\b.{0,40}\b(?:with|using) (?:code|python)\b", re.I)
HINTS = {"simple": 0, "complex": 3, "extensive": 3}


def is_coding(task):
    return bool(CODING.search(task))


def score(task):
    words = len(task.split())
    total = (words > 12) + (words > 30) * 2 + (words > 60) * 3
    total += min(len(SEQUENCE.findall(task)), 4)
    total += min(len(HEAVY.findall(task)) * 2, 6)
    actions = {m.lower() for m in ACTIONS.findall(task)}
    total += max(0, len(actions) - 1) * 2
    total += 2 if READING.search(task) else 0
    return total


def tier3_gate(task, hint=None, limiter=default_limiter, now=None):
    if not config.TIER3_ENABLED:
        return False, "tier 3 is disabled"
    coding = is_coding(task)
    if hint == "simple" and not coding:
        return False, f"the task was judged {hint}"
    need = 0 if coding else config.TIER3_MIN_SCORE + (0 if hint in ("complex", "extensive") else 2)
    if score(task) < need:
        return False, f"score {score(task)} is below {need}"
    now = now or time.time()
    midnight = now - (now - 8 * 3600) % 86400
    count, last = memory.tier3_usage(midnight)
    if count >= config.TIER3_DAILY_CAP:
        return False, "daily tier 3 cap reached"
    if last and now - last < config.TIER3_MIN_GAP_SECONDS:
        return False, "tier 3 was used recently"
    if all(limiter.wait_time(m) > 5 for m in config.TIER3_MODELS):
        return False, "every tier 3 model is rate limited"
    return True, "extensive task"


def choose(task, hint=None, limiter=default_limiter, now=None):
    hint = hint if hint in HINTS else None
    points = score(task)
    base = HINTS[hint] if hint else (3 if points >= config.TIER3_MIN_SCORE + 2 else 0)
    notes = [f"hint={hint}" if hint else "no hint", f"score={points}"]
    past = memory.history_for(task)
    if past["won"] is not None and past["won"] < base:
        base = past["won"]
        notes.append(f"a similar task worked at tier {base}")
    if past["lost"] is not None and base <= past["lost"] and points >= config.TIER3_MIN_SCORE:
        base = 3
        notes.append(f"a similar task failed at tier {past['lost']}")
    if is_coding(task):
        base = 3
        notes.append("coding task")
    base = 3 if base >= 3 else 0
    if base == 3:
        allowed, why = tier3_gate(task, hint, limiter, now)
        if not allowed:
            base = 0
            notes.append(f"tier 3 blocked: {why}")
    return base, "; ".join(notes)


def escalate(tier, task, hint=None, limiter=default_limiter, now=None):
    if tier == 0:
        allowed, _ = tier3_gate(task, hint, limiter, now)
        return 3 if allowed else None
    return None
