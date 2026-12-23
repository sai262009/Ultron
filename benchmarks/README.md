# Benchmarks

- `tasks.json` the safe task suite (23 tasks across tiers 0-3, single-step and multi-step). Add your own; `check` can verify a window or a reply, `cleanup` lists processes to close afterwards.
- `results/` one JSON file per run (local, ignored by git).
- `badges/` generated shields.io endpoint files (local, ignored by git).

```
python scripts/benchmark.py --n 12          # 12 tasks balanced across tiers 0-3, writes results + docs/PERFORMANCE.md
python scripts/benchmark.py --tier 3        # only tasks expected at one tier (0-3)
python scripts/benchmark.py --kind multi    # only multi-step tasks (or: single)
python scripts/benchmark.py --seed 7        # reproducible sample
python scripts/make_report.py --html        # rebuild the report from saved results
```
Hands off mouse and keyboard while it runs. It opens Notepad, Calculator and Chrome, then closes Notepad, Calculator and Settings (it leaves Chrome open).
