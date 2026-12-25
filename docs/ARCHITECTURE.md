# Architecture

## Three-tier execution

Ultron has three logical execution tiers, ordered from local deterministic actions to advanced model-driven work.

| Tier | Engine | Purpose |
| --- | --- | --- |
| **1 — Local** | Regex router and direct tools | Recognized commands execute locally without an LLM call. |
| **2 — General AI** | Gemini Flash Lite (`MODEL` / `TEXT_AGENT_MODEL` defaults) | General natural-language tasks, tool selection and everyday reasoning. |
| **3 — Advanced AI** | Gemini Hydrogen, with Helium as an alternative (`TIER3_MODELS`) | Coding and higher-complexity planning and execution. Controlled by the tier-3 enable flag, complexity score, daily cap, minimum gap and model rate-limit headroom. |

### Request flow

1. Text or voice input reaches the task interface.
2. The local regex router checks for a supported deterministic command. A match is executed directly through Tier 1 tools.
3. Unmatched tasks are passed to the task policy. General tasks use Gemini Flash Lite (Tier 2); coding and sufficiently complex tasks may be routed to Tier 3.
4. The selected agent uses registered tools, observes the result and verifies completion.
5. If an advanced model is unavailable or rate-limited, the task can fall back to Flash Lite or the legacy execution loop.

`ultron/tiers/policy.py` scores tasks and checks the Tier 3 gate. `ultron/tiers/dispatch.py` runs the selected path, invokes the Tier 3 planner when applicable, records outcomes and falls back to the legacy agent after model errors.

**Internal naming caveat:** The current implementation has not yet been fully normalized to the public 1–3 numbering. The deterministic router package is still named `ultron/tier0/`, and the Flash Lite worker is passed and recorded internally as tier value `0`. The public architecture has no Tier 0; these are legacy implementation labels that should be refactored separately so logs, memory history, tests and package names consistently use tiers 1–3.

## Rate limits

Gemini calls routed through `ultron/tiers/limits.py` are tracked per model. The limiter accounts for requests and tokens per minute, requests per day where configured, a configurable usage-tier budget, a safety margin, server retry delays and persisted daily usage.

## Memory and knowledge

`ultron/memory.py` stores facts, turns, actions, tasks and to-dos in SQLite. `ultron/rag.py` provides the long-term knowledge base: chunking, FTS5 keyword search fused with embedding similarity, and keyword-only fallback when embeddings are unavailable.

## Overlay

`ultron/ui/pill.py` runs in a separate process (the same executable with `--overlay` when frozen) and receives JSON events over stdin. It renders the status pill, subtitles and tag line with PySide6. `ultron/ui/overlay.py` adds the agent cursor and log.

## Console

`ultron/console.py` centralizes terminal output formatting so messages remain consistent.

## Layout

```
ultron/
  cli.py          entry point and startup status
  console.py      structured terminal output
  chat.py         text-mode conversation
  voice.py        wake word and Gemini Live session
  config.py       settings and model configuration
  memory.py       SQLite memory
  rag.py          long-term knowledge base
  commands.py     slash commands
  capabilities.py capability text from the tool registry
  agent/          legacy screen-dump agent
  tiers/          policy, workers, dispatcher, planner and limiter
  tier0/          local regex router, direct tools and LangGraph execution (legacy name)
  desktop/        UI Automation and Win32 helpers
  ui/             overlay and status pill
scripts/          checks, live probes, build and tool-doc generation
packaging/        PyInstaller spec and launcher
tests/            pytest suite
```
