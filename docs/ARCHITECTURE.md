# Architecture

## Tiers

Requests go through tiers, cheapest first.

| Tier | Engine | Purpose |
| --- | --- | --- |
| 0 | Regex router and direct tools on a LangGraph | Instant, free actions such as opening apps, searching sites, folders. Anything uncertain falls through. |
| 1 | `LIVE_MODEL`, thinking LOW | Live worker that watches the desktop and calls tools. A text function-calling agent takes over if it is silent, errors or is rate limited. |
| 2 | `LIVE_MODEL`, thinking HIGH | Same with a larger step and time budget. |
| 3 | `TIER3_MODEL` | Coding and heavy planning, with Helium as backup (`TIER3_MODELS`). Gated by daily cap, minimum gap, complexity score and rate-limit headroom. |

`ultron/tiers/policy.py` picks the starting tier from the complexity label, a score, and what worked for similar past tasks. A worker that gives up escalates one tier. If everything fails, the original screen-dump loop in `ultron/agent/core.py` runs.

## Rate limits

All Gemini calls pass through `ultron/tiers/limits.py`. It tracks requests and tokens per minute and requests per day per model, keeps 20 percent headroom, honours server retry delays and persists the daily count.

## Memory and knowledge

`ultron/memory.py` stores facts, turns, actions, tasks and to-dos in SQLite. `ultron/rag.py` is the long-term knowledge base: chunking, FTS5 keyword search fused with embedding similarity, falling back to keywords offline.

## Overlay

`ultron/ui/pill.py` runs in a separate process (the same executable with `--overlay` when frozen) fed JSON events over stdin. It paints the status pill, subtitles and tag line with PySide6. Opening and closing render the scene to an image and recomposite it with sliced row offsets, red and silver channel splits, noise bars and a scan line. `ultron/ui/overlay.py` adds the agent cursor and log.

## Console

`ultron/console.py` is the only module that formats terminal output. All other code calls it, so output stays consistent and blank messages are never printed.

## Layout

```
ultron/
  cli.py          entry point and startup status
  console.py      structured terminal output
  chat.py         text-mode conversation
  voice.py        wake word and Gemini Live session
  config.py       settings
  memory.py       SQLite memory
  rag.py          knowledge base
  commands.py     slash commands
  capabilities.py capability text built from the tool registry
  agent/          original screen-dump loop
  tiers/          policy, workers, dispatcher, limiter
  tier0/          router, tools, LangGraph path
  desktop/        UI Automation and Win32 helpers
  ui/             overlay and status pill
scripts/          check_tools, check, live_probe, build_exe, gen_tool_docs
packaging/        PyInstaller spec and launcher
tests/            pytest suite
```
