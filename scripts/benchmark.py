"""Run a random sample of safe tasks through Ultron, measure them, write benchmarks/results/<time>.json, build the report.

    python scripts/benchmark.py                 # 12 random tasks, balanced across tiers 0-3
    python scripts/benchmark.py --n 20 --seed 7 # whole suite, reproducible order
    python scripts/benchmark.py --category draw # only one category

Needs Windows, GEMINI_API_KEY, and (optionally) LANGFUSE_* keys so every task also shows up as a Langfuse trace.
Do not touch the mouse or keyboard while it runs. Task text and replies are redacted of your user name and paths before saving.
"""
import argparse
import json
import os
import shutil
import platform
import random
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FAIL_PREFIXES = ("Failed", "Stopped", "Needs", "Gave up")


def redact(text):
    text = " ".join(str(text or "").split())
    home = str(Path.home())
    for v in {home, home.replace("\\", "/"), Path.home().name}:
        if v:
            text = re.sub(re.escape(v), "~" if v == home or "/" in v or "\\" in v else "<user>", text, flags=re.I)
    return text[:160]


def commit():
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except Exception:
        return ""


def verify(check, result):
    if not check:
        return None
    try:
        if "result_regex" in check:
            return bool(re.search(check["result_regex"], str(result), re.I | re.S))
        if "window" in check:
            from ultron.desktop import windows
            want = check["window"].lower()
            return any(want in (w.get("title", "") + " " + w.get("proc", "")).lower() for w in windows.list_windows())
    except Exception:
        return None
    return None


def cleanup(task, overlay, tier0):
    for proc in task.get("cleanup") or []:
        subprocess.run(["taskkill", "/IM", proc, "/F"], capture_output=True, creationflags=0x08000000)
    overlay.draw({"type": "clear"})
    try:
        tier0.run_call("show_desktop", {})
    except Exception:
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=12, help="how many random tasks")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--category", default=None)
    ap.add_argument("--tier", type=int, choices=[0, 1, 2, 3], default=None, help="only tasks expected at this tier")
    ap.add_argument("--kind", choices=["single", "multi"], default=None, help="only single-step or multi-step tasks")
    ap.add_argument("--random", action="store_true", help="plain random sample instead of balanced across tiers")
    ap.add_argument("--keep-memory", action="store_true", help="use your real Ultron memory (past wins push tasks to cheaper tiers)")
    ap.add_argument("--timeout", type=int, default=180, help="seconds per task before it is stopped")
    ap.add_argument("--pause", type=float, default=2.0, help="seconds to settle between tasks")
    ap.add_argument("--suite", default=str(ROOT / "benchmarks" / "tasks.json"))
    ap.add_argument("--no-report", action="store_true")
    args = ap.parse_args()

    if not args.keep_memory:   # fresh memory so earlier runs cannot change which tier a task gets
        data = ROOT / "benchmarks" / ".data"
        shutil.rmtree(data, ignore_errors=True)
        data.mkdir(parents=True)
        os.environ["ULTRON_DATA"] = str(data)
    from google import genai
    from ultron import config, memory, tier0, telemetry
    from ultron.agent import core
    from ultron.ui import overlay
    if not config.API_KEY:
        raise SystemExit("GEMINI_API_KEY is not set (see .env.example)")

    suite = json.load(open(args.suite, encoding="utf-8"))["tasks"]
    for key, val in (("category", args.category), ("expect_tier", args.tier), ("kind", args.kind)):
        if val is not None:
            suite = [t for t in suite if t.get(key) == val]
    seed = args.seed if args.seed is not None else random.randrange(10_000)
    rng = random.Random(seed)
    if args.random or args.tier is not None:
        picks = rng.sample(suite, min(args.n, len(suite)))
    else:   # balanced: take turns across tiers 0,1,2,3 so every run exercises all of them
        pools = {k: rng.sample([t for t in suite if t.get("expect_tier") == k], len([t for t in suite if t.get("expect_tier") == k]))
                 for k in (0, 1, 2, 3)}
        picks = []
        while len(picks) < min(args.n, len(suite)) and any(pools.values()):
            for k in (0, 1, 2, 3):
                if pools[k] and len(picks) < args.n:
                    picks.append(pools[k].pop())
        rng.shuffle(picks)
    print(f"running {len(picks)} tasks (seed {seed}), langfuse {'ON' if telemetry.ENABLED else 'off'}. Hands off the PC.")

    client = genai.Client(api_key=config.API_KEY)
    overlay.start()
    tier0.start()
    time.sleep(2)
    started = datetime.now()
    out = []
    last3 = 0.0
    for i, t in enumerate(picks, 1):
        if t.get("expect_tier") == 3 and time.time() - last3 < config.TIER3_MIN_GAP_SECONDS:   # honour the tier 3 cooldown
            wait = config.TIER3_MIN_GAP_SECONDS - (time.time() - last3) + 2
            print(f"      waiting {wait:.0f}s for the tier 3 cooldown")
            time.sleep(wait)
        before = (memory.query("SELECT COALESCE(MAX(id),0) FROM tasks") or [(0,)])[0][0]
        box = {}

        def work():
            try:
                box["result"] = core.run(client, t["task"], core.stop_event, t.get("hint"))
            except Exception as e:
                box["result"] = f"Failed: {type(e).__name__}: {e}"

        with telemetry.span("benchmark.task", input=t["task"], metadata={"category": t["category"], "bench_id": t["id"], "seed": seed}) as sp:
            core.stop_event.clear()
            th = threading.Thread(target=work, daemon=True)
            t0 = time.perf_counter()
            th.start()
            th.join(args.timeout)
            timed_out = th.is_alive()
            if timed_out:
                core.stop_event.set()
                th.join(20)
            latency = round(time.perf_counter() - t0, 2)
            result = box.get("result", "")
            ok = bool(result) and not timed_out and not str(result).startswith(FAIL_PREFIXES)
            verified = verify(t.get("check"), result) if ok else None
            sp.update(output=str(result)[:300], metadata={"category": t["category"], "ok": ok, "verified": verified})
            sp.score("bench_success", int(ok))
            sp.score("bench_latency_s", latency)
        row = memory.query("SELECT tier, reason, steps, tokens FROM tasks WHERE id>? ORDER BY id DESC LIMIT 1", (before,))
        tier, reason, steps, tokens = row[0] if row else (0, "tier0", 1, 0)
        if (tier or 0) == 3:
            last3 = time.time()
        out.append({"id": t["id"], "category": t["category"], "task": t["task"], "kind": t.get("kind", "?"),
                    "hint": t.get("hint"), "expect_tier": t.get("expect_tier"), "ok": ok, "verified": verified,
                    "latency_s": latency, "tier": tier or 0, "steps": steps or 0, "tokens": tokens or 0,
                    "reason": "timeout" if timed_out else (reason or ""), "result": redact(result)})
        flag = "TIMEOUT" if timed_out else ("ok" if ok else "FAIL")
        print(f"[{i}/{len(picks)}] {flag:7} {latency:6.1f}s  {t['task'][:60]}")
        cleanup(t, overlay, tier0)
        time.sleep(args.pause)

    meta = {"started": started.isoformat(timespec="seconds"), "seed": seed, "n": len(out), "commit": commit(),
            "os": platform.platform(), "python": platform.python_version(), "cpus": __import__("os").cpu_count(),
            "models": {"chat": config.MODEL, "live": config.LIVE_MODEL, "tier3": config.TIER3_MODEL, "usage_tier": config.USAGE_TIER},
            "langfuse": telemetry.ENABLED, "synthetic": False, "fresh_memory": not args.keep_memory}
    dest = ROOT / "benchmarks" / "results" / (started.strftime("%Y%m%d-%H%M%S") + ".json")
    dest.parent.mkdir(parents=True, exist_ok=True)
    json.dump({"meta": meta, "tasks": out}, open(dest, "w", encoding="utf-8"), indent=1)
    print("saved", dest)
    if not args.no_report:
        subprocess.run([sys.executable, str(ROOT / "scripts" / "make_report.py")], cwd=ROOT)
    core.stop_event.set()
    tier0.stop()


if __name__ == "__main__":
    main()
