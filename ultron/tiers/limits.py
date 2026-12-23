import asyncio
import random
import re
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone

from ultron import config
from ultron import memory

DEFAULTS = {
    "gemini-3.5-flash-lite": {
        "free": {"rpm": 15, "tpm": 250_000, "rpd": 500},
    },
    "gemini-embedding-001": {
        "free": {"rpm": 100, "tpm": 30_000, "rpd": 1000},
    },
    "gemini-helium": {
        "free": {"rpm": 5, "tpm": 250_000, "rpd": 20},
    },
    "gemini-4-live": {
        "free": {"tpm": 65_000},
        "tier1": {"tpm": 250_000},
        "tier2": {"tpm": 600_000},
        "tier3": {"tpm": 15_000_000},
    },
    "gemini-4-hydrogen": {
        "free": {"rpm": 5, "tpm": 250_000, "rpd": 20},
        "tier1": {"rpm": 1000, "tpm": 2_000_000, "rpd": 10_000},
        "tier2": {"rpm": 1000, "tpm": 2_000_000, "rpd": 10_000},
        "tier3": {"rpm": 1000, "tpm": 2_000_000, "rpd": 10_000},
    },
}
RETRY = re.compile(r"retry(?:Delay|[ _-]?after|[ _-]?in)\D{0,12}(\d+(?:\.\d+)?)\s*(ms|s)?", re.I)


class RateLimited(Exception):
    def __init__(self, model, wait, why="rate limit"):
        super().__init__(f"{model}: {why}, wait {wait:.0f}s")
        self.model = model
        self.wait = wait


def is_rate_limit(error):
    code = getattr(error, "code", None) or getattr(error, "status_code", None)
    text = str(error)
    return code == 429 or "RESOURCE_EXHAUSTED" in text or " 429" in text


def retry_after(error, attempt=0):
    found = RETRY.search(str(error))
    if found:
        value = float(found.group(1))
        return value / 1000 if found.group(2) == "ms" else value
    return min(60.0, 2.0 * 2 ** attempt) + random.uniform(0, 1)


class Limiter:
    def __init__(self, tier=None, overrides=None, margin=None, clock=time.monotonic, wall=time.time):
        self.tier = tier or config.USAGE_TIER
        self.overrides = config.RATE_LIMITS if overrides is None else overrides
        self.margin = config.LIMIT_MARGIN if margin is None else margin
        self.clock = clock
        self.wall = wall
        self.lock = threading.RLock()
        self.events = {}
        self.blocked = {}

    def limits(self, model):
        base = dict(DEFAULTS.get(model, {}).get(self.tier, {}))
        base.update(self.overrides.get(model, {}))
        return {k: max(1, int(v * self.margin)) for k, v in base.items()}

    def pacific(self):
        return datetime.fromtimestamp(self.wall(), timezone.utc) - timedelta(hours=8)

    def day_key(self, model):
        return f"rpd:{model}:{self.pacific():%Y-%m-%d}"

    def used_today(self, model):
        return int(memory.get(self.day_key(model)) or 0)

    def seconds_to_reset(self):
        now = self.pacific()
        tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return (tomorrow - now).total_seconds()

    def wait_time(self, model, tokens=0):
        lim = self.limits(model)
        now = self.clock()
        with self.lock:
            wait = max(0.0, self.blocked.get(model, 0.0) - now)
            events = self.events.setdefault(model, deque())
            while events and now - events[0][0] >= 60:
                events.popleft()
            if "rpm" in lim and len(events) >= lim["rpm"]:
                wait = max(wait, 60 - (now - events[0][0]))
            if "tpm" in lim and events:
                total = sum(t for _, t in events)
                if total + tokens > lim["tpm"]:
                    need, freed = total + tokens - lim["tpm"], 0
                    release = events[-1][0]
                    for stamp, count in events:
                        freed += count
                        if freed >= need:
                            release = stamp
                            break
                    wait = max(wait, 60 - (now - release))
        if "rpd" in lim and self.used_today(model) >= lim["rpd"]:
            wait = max(wait, self.seconds_to_reset())
        return wait

    def record(self, model, tokens=0):
        event = [self.clock(), tokens]
        with self.lock:
            self.events.setdefault(model, deque()).append(event)
            if "rpd" in self.limits(model):
                memory.put(self.day_key(model), str(self.used_today(model) + 1))
        return event

    def reserve(self, model, tokens=0):
        with self.lock:
            wait = self.wait_time(model, tokens)
            return (wait, None) if wait > 0 else (0.0, self.record(model, tokens))

    def penalize(self, model, seconds):
        with self.lock:
            self.blocked[model] = max(self.blocked.get(model, 0.0), self.clock() + seconds)

    def acquire(self, model, tokens=0, max_wait=20.0, sleep=time.sleep):
        start = self.clock()
        while True:
            wait, event = self.reserve(model, tokens)
            if event:
                return event
            if (self.clock() - start) + wait > max_wait:
                raise RateLimited(model, wait)
            sleep(min(wait, 1.0))

    async def acquire_async(self, model, tokens=0, max_wait=20.0):
        start = self.clock()
        while True:
            wait, event = self.reserve(model, tokens)
            if event:
                return event
            if (self.clock() - start) + wait > max_wait:
                raise RateLimited(model, wait)
            await asyncio.sleep(min(wait, 1.0))

    def call(self, model, fn, tokens=0, retries=3, max_wait=20.0, sleep=time.sleep):
        for attempt in range(retries + 1):
            event = self.acquire(model, tokens, max_wait, sleep)
            try:
                reply = fn()
                used = getattr(getattr(reply, "usage_metadata", None), "prompt_token_count", None)
                if isinstance(used, int) and used > 0:
                    event[1] = used
                return reply
            except Exception as e:
                if not is_rate_limit(e):
                    raise
                delay = retry_after(e, attempt)
                self.penalize(model, delay)
                if attempt == retries:
                    raise
                if delay > max_wait:
                    raise RateLimited(model, delay, "server asked to wait") from e

    def first_available(self, models, fn, tokens=0, max_wait=20.0, sleep=time.sleep):
        ordered = sorted(models, key=lambda m: self.wait_time(m, tokens) > 0)
        for i, model in enumerate(ordered):
            last = i == len(ordered) - 1
            try:
                return self.call(model, lambda: fn(model), tokens, retries=1 if last else 0,
                                 max_wait=max_wait if last else 0.0, sleep=sleep)
            except Exception as e:
                if last or getattr(e, "code", None) in (400, 401, 403):
                    raise


limiter = Limiter()
