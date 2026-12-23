"""Turn benchmarks/results/*.json into docs/PERFORMANCE.md, SVG charts and README badges. No dependencies.

    python scripts/make_report.py                # newest run + history -> docs/PERFORMANCE.md
    python scripts/make_report.py --html         # also write a self-contained PERFORMANCE.html (needs `pip install markdown`)
"""
import argparse
import json
import re
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
GREEN, RED, BLUE, AMBER, GREY = "#2da44e", "#cf222e", "#0969da", "#bf8700", "#8c959f"
TIERS = {0: "Tier 0 · Flash Lite / instant router", 3: "Tier 3 · Hydrogen planner / coder"}
CATS = {"instant": "Instant commands", "ui": "App control", "draw": "On-screen drawing", "research": "Research",
        "code": "Write and run code", "agent": "Multi-step agent"}


def pct(values, p):
    s = sorted(values)
    if not s:
        return 0.0
    k = (len(s) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(s) - 1)
    return s[f] + (s[c] - s[f]) * (k - f)


def sec(x):
    return f"{x:.1f}s"


def status(t):
    if t["reason"] == "timeout":
        return "⏱ timeout"
    if not t["ok"]:
        return "❌ failed"
    if t["verified"] is True:
        return "✅ verified"
    if t["verified"] is False:
        return "⚠️ said done, check failed"
    return "✅ reported done"


def md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(str(c).replace("|", "\\|") for c in r) + " |" for r in rows]
    return "\n".join(out)


def hbar(title, rows, fmt=sec, marks=None, maxv=None, width=760):
    left, right, top, rh = 250, 80, 46, 26
    h = top + rh * len(rows) + 14
    top_val = max([v for _, v, _ in rows] + [m for m in (marks or []) if m] + [0.0001])
    maxv = maxv or top_val
    scale = (width - left - right) / maxv
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{h}" viewBox="0 0 {width} {h}" font-family="Segoe UI,Helvetica,Arial,sans-serif">',
         f'<rect width="{width}" height="{h}" rx="10" fill="#ffffff" stroke="#d0d7de"/>',
         f'<text x="20" y="29" font-size="15" font-weight="600" fill="#24292f">{escape(title)}</text>']
    for i, (label, v, color) in enumerate(rows):
        y = top + i * rh
        lab = label if len(label) <= 36 else label[:35] + "…"
        p.append(f'<text x="{left - 10}" y="{y + 17}" font-size="12" fill="#57606a" text-anchor="end">{escape(lab)}</text>')
        w = max(2.0, v * scale)
        p.append(f'<rect x="{left}" y="{y + 4}" width="{w:.1f}" height="{rh - 10}" rx="4" fill="{color}"/>')
        tip = left + max(w, (marks[i] * scale if marks and marks[i] else 0)) + 8
        p.append(f'<text x="{tip:.1f}" y="{y + 17}" font-size="12" fill="#24292f">{escape(fmt(v))}</text>')
        if marks and marks[i]:
            x = left + marks[i] * scale
            p.append(f'<line x1="{x:.1f}" y1="{y + 2}" x2="{x:.1f}" y2="{y + rh - 4}" stroke="#24292f" stroke-width="2"/>')
    p.append("</svg>")
    return "\n".join(p)


def load(results_dir):
    runs = []
    for f in sorted(Path(results_dir).glob("*.json")):
        try:
            d = json.load(open(f, encoding="utf-8"))
            if d.get("tasks"):
                runs.append((f.name, d))
        except Exception:
            pass
    return runs


def summarize(tasks):
    lat = [t["latency_s"] for t in tasks]
    ver = [t for t in tasks if t["verified"] is not None]
    return {"n": len(tasks), "ok": sum(t["ok"] for t in tasks), "p50": pct(lat, 50), "p95": pct(lat, 95), "mean": sum(lat) / max(len(lat), 1),
            "steps": sum(t["steps"] for t in tasks) / max(len(tasks), 1), "tokens": sum(t["tokens"] for t in tasks),
            "ver_n": len(ver), "ver_ok": sum(1 for t in ver if t["verified"]), "timeouts": sum(1 for t in tasks if t["reason"] == "timeout")}


def build(runs, out_dir, badge_dir, rel_img="img"):
    name, data = runs[-1]
    meta, tasks = data["meta"], data["tasks"]
    s = summarize(tasks)
    img = Path(out_dir) / rel_img
    img.mkdir(parents=True, exist_ok=True)
    Path(badge_dir).mkdir(parents=True, exist_ok=True)

    rows = [(f"{t['task'][:34]}", t["latency_s"], GREEN if t["ok"] and t["verified"] is not False else RED)
            for t in sorted(tasks, key=lambda t: -t["latency_s"])]
    (img / "latency-by-task.svg").write_text(hbar("Time per task (green = done, red = failed or check failed)", rows), encoding="utf-8")

    cats, tiers, kinds = {}, {}, {}
    for t in tasks:
        cats.setdefault(t["category"], []).append(t)
        tiers.setdefault(t["tier"], []).append(t)
        kinds.setdefault(t.get("kind", "?"), []).append(t)
    crow = [(CATS.get(c, c), pct([t["latency_s"] for t in v], 50), BLUE) for c, v in cats.items()]
    cmark = [pct([t["latency_s"] for t in v], 95) for v in cats.values()]
    (img / "latency-by-category.svg").write_text(hbar("Median time by category (black tick = slowest 5%, p95)", crow, marks=cmark), encoding="utf-8")
    srow = [(CATS.get(c, c), 100 * sum(t["ok"] for t in v) / len(v), GREEN) for c, v in cats.items()]
    (img / "success-by-category.svg").write_text(hbar("Tasks reported done, by category", srow, fmt=lambda v: f"{v:.0f}%", maxv=100), encoding="utf-8")
    trow = [(TIERS.get(k, f"Tier {k}"), len(v), AMBER) for k, v in sorted(tiers.items())]
    lrow = [(TIERS.get(k, f"Tier {k}"), pct([t["latency_s"] for t in v], 50), BLUE) for k, v in sorted(tiers.items())]
    lmark = [pct([t["latency_s"] for t in v], 95) for k, v in sorted(tiers.items())]
    (img / "latency-by-tier.svg").write_text(hbar("Median time by tier (black tick = p95)", lrow, marks=lmark), encoding="utf-8")
    (img / "tier-mix.svg").write_text(hbar("Which tier handled each task", trow, fmt=lambda v: f"{int(v)} tasks"), encoding="utf-8")

    rate = 100 * s["ok"] / max(s["n"], 1)
    vrate = f"{100 * s['ver_ok'] / s['ver_n']:.0f}% ({s['ver_ok']}/{s['ver_n']})" if s["ver_n"] else "n/a"
    langfuse = "on" if meta.get("langfuse") else "off"
    md = ["# Performance", ""]
    if meta.get("synthetic"):
        md += ["> **⚠️ SYNTHETIC DEMO DATA.** These numbers were generated to preview the report layout. They are NOT measurements of Ultron.", ""]
    lead = "Layout preview only. A real run measures" if meta.get("synthetic") else "Measured on a real Windows PC by running"
    md += [f"{lead} a random sample of **{s['n']} safe tasks** through Ultron end to end "
           f"(`python scripts/benchmark.py`). Last run: **{meta['started'].replace('T', ' ')}**, commit `{meta.get('commit') or 'n/a'}`, seed `{meta['seed']}`.", "",
           "## Headline", "",
           md_table(["Metric", "Value"], [
               ["Tasks reported done", f"**{rate:.0f}%** ({s['ok']}/{s['n']})"],
               ["Verified by an independent check", vrate],
               ["Median time to finish (p50)", f"**{sec(s['p50'])}**"],
               ["Slow tail (p95)", sec(s["p95"])],
               ["Average time", sec(s["mean"])],
               ["Average steps per task", f"{s['steps']:.1f}"],
               ["Total model tokens", f"{s['tokens']:,}"],
               ["Timeouts", s["timeouts"]]]), "",
           "![time per task](img/latency-by-task.svg)", "",
           "![median by category](img/latency-by-category.svg)", "",
           "![success by category](img/success-by-category.svg)", "",
           "![median by tier](img/latency-by-tier.svg)", "",
           "![tier mix](img/tier-mix.svg)", "",
           "## Single-step vs multi-step", "",
           md_table(["Kind", "Tasks", "Done", "Median", "p95", "Avg steps", "Avg tokens"],
                    [[{"single": "Single-step (one action)", "multi": "Multi-step (several actions)"}.get(k, k), len(v),
                      f"{100 * sum(t['ok'] for t in v) / len(v):.0f}%", sec(pct([t['latency_s'] for t in v], 50)), sec(pct([t['latency_s'] for t in v], 95)),
                      f"{sum(t['steps'] for t in v) / len(v):.1f}", f"{sum(t['tokens'] for t in v) // len(v):,}"] for k, v in sorted(kinds.items())]), "",
           "## Intended tier vs the tier that actually ran", "",
           "Rows are the tier we expected a task to need; columns are where it really ran. Ultron can escalate a failing task upward, "
           "and tier 3 drops to tier 0 when its daily cap or cooldown blocks it, so off-diagonal cells are real behaviour, not errors.", "",
           md_table(["Expected \\ Ran at"] + [f"Tier {k}" for k in (0, 3)],
                    [[f"Tier {e}"] + [sum(1 for t in tasks if t.get("expect_tier") == e and t["tier"] == a) for a in (0, 3)]
                     for e in (0, 3)]), "",
           "## By category", "",
           md_table(["Category", "Tasks", "Done", "Median", "p95", "Avg steps"],
                    [[CATS.get(c, c), len(v), f"{100 * sum(t['ok'] for t in v) / len(v):.0f}%", sec(pct([t['latency_s'] for t in v], 50)),
                      sec(pct([t['latency_s'] for t in v], 95)), f"{sum(t['steps'] for t in v) / len(v):.1f}"] for c, v in cats.items()]), "",
           "## By tier", "",
           md_table(["Tier", "Tasks", "Done", "Median", "Avg tokens"],
                    [[TIERS.get(k, k), len(v), f"{100 * sum(t['ok'] for t in v) / len(v):.0f}%", sec(pct([t['latency_s'] for t in v], 50)),
                      f"{sum(t['tokens'] for t in v) // len(v):,}"] for k, v in sorted(tiers.items())]), "",
           "## Every task in this run", "",
           md_table(["Task", "Category", "Outcome", "Time", "Tier", "Steps", "Tokens"],
                    [[f"`{t['task'][:70]}`", CATS.get(t["category"], t["category"]), status(t), sec(t["latency_s"]), t["tier"], t["steps"], f"{t['tokens']:,}"]
                     for t in sorted(tasks, key=lambda t: t["id"])]), ""]
    bad = [t for t in tasks if not t["ok"] or t["verified"] is False]
    if bad:
        md += ["## What went wrong", "", md_table(["Task", "Outcome", "Why / what Ultron said"],
                                                  [[f"`{t['task'][:60]}`", status(t), (t["reason"] + " · " if t["reason"] else "") + t["result"][:110]] for t in bad]), ""]
    if len(runs) > 1:
        hist = []
        for fn, d in reversed(runs[-10:]):
            hs = summarize(d["tasks"])
            hist.append([d["meta"]["started"][:16].replace("T", " "), hs["n"], f"{100 * hs['ok'] / max(hs['n'], 1):.0f}%", sec(hs["p50"]), sec(hs["p95"]), d["meta"].get("commit") or ""])
        md += ["## History (latest 10 runs)", "", md_table(["Run", "Tasks", "Done", "p50", "p95", "Commit"], hist), ""]
    models = meta.get("models", {})
    md += ["## How this was measured", "",
           f"- **Machine:** {meta.get('os')}, {meta.get('cpus')} CPUs, Python {meta.get('python')}.",
           f"- **Models:** chat `{models.get('chat')}`, live `{models.get('live')}`, heavy `{models.get('tier3')}`, usage tier `{models.get('usage_tier')}`.",
           "- **Time** is wall-clock from sending the task to Ultron's final answer, including model calls, screen reads and typing. It depends on your internet and API load.",
           "- **Reported done** means Ultron said it finished. **Verified** means an independent check also passed (the window really exists, or the answer matches the expected text). Not every task can be verified.",
           "- **Timeouts** are stopped after the per-task limit and counted as failures.",
           "- The sample is small and random, so treat the numbers as a snapshot, not a guarantee. Re-run with another `--seed` for a different mix.",
           f"- **Langfuse tracing during this run:** {langfuse}. With keys set, every task is also a trace with latency, steps, tokens, tier and success scores.",
           "- Task text and replies are redacted of user name and paths before they are saved.", "",
           "## Reproduce", "", "```", "pip install -r requirements.txt", "python scripts/benchmark.py --n 12", "```", ""]
    (Path(out_dir) / "PERFORMANCE.md").write_text("\n".join(md), encoding="utf-8")

    def badge(fname, label, message, color):
        json.dump({"schemaVersion": 1, "label": label, "message": message, "color": color}, open(Path(badge_dir) / fname, "w"))
    badge("success.json", "tasks done", f"{rate:.0f}%", "brightgreen" if rate >= 85 else "yellow" if rate >= 60 else "red")
    badge("latency.json", "median task time", sec(s["p50"]), "blue")
    badge("p95.json", "p95 task time", sec(s["p95"]), "lightgrey")
    return s


def to_html(out_dir, rel_img="img"):
    import markdown
    base = Path(out_dir)
    text = (base / "PERFORMANCE.md").read_text(encoding="utf-8")
    text = re.sub(r"!\[[^\]]*\]\((img/[^)]+\.svg)\)", lambda m: (base / m.group(1)).read_text(encoding="utf-8"), text)
    body = markdown.markdown(text, extensions=["tables", "fenced_code"])
    css = ("body{font:15px/1.55 Segoe UI,Helvetica,Arial,sans-serif;max-width:860px;margin:40px auto;padding:0 20px;color:#24292f}"
           "table{border-collapse:collapse;margin:12px 0;width:100%}td,th{border:1px solid #d0d7de;padding:6px 10px;text-align:left;font-size:14px}"
           "th{background:#f6f8fa}code{background:#eff1f3;padding:1px 5px;border-radius:4px}blockquote{border-left:4px solid #bf8700;background:#fff8c5;margin:0;padding:8px 16px}"
           "svg{max-width:100%;height:auto;margin:8px 0}")
    (base / "PERFORMANCE.html").write_text(f"<!doctype html><meta charset=utf-8><title>Ultron performance</title><style>{css}</style>{body}", encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=str(ROOT / "benchmarks" / "results"))
    ap.add_argument("--out", default=str(ROOT / "docs"))
    ap.add_argument("--badges", default=str(ROOT / "benchmarks" / "badges"))
    ap.add_argument("--html", action="store_true")
    a = ap.parse_args()
    runs = load(a.results)
    if not runs:
        raise SystemExit(f"no results in {a.results}. Run: python scripts/benchmark.py")
    stats = build(runs, a.out, a.badges)
    if a.html:
        to_html(a.out)
    print(f"report written to {a.out}/PERFORMANCE.md  ({stats['ok']}/{stats['n']} done, p50 {sec(stats['p50'])}, p95 {sec(stats['p95'])})")
