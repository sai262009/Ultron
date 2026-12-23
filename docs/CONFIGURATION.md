# Configuration

Set variables in `.env` (project root, or next to `Ultron.exe`). Anything not listed here is a constant in `ultron/config.py`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `GEMINI_API_KEY` | none | Required. |
| `LIVE_MODEL` | `gemini-4-live` | Live voice and worker model. |
| `CHAT_MODEL` | `MODEL` in config | Text-mode chat model. |
| `CHAT_THINKING` | empty | Optional thinking level for chat. |
| `TIER3_MODEL` | `gemini-4-hydrogen` | Deep reasoning, planning and coding model. |
| `RESEARCH_MODEL`, `CODE_MODEL`, `TEXT_AGENT_MODEL` | see config | Per-feature model overrides. |
| `GEMINI_USAGE_TIER` | `free` | `free`, `tier1`, `tier2` or `tier3`. Sets the rate-limit budget. |
| `WAKE_WORDS` | `ultron` | Comma-separated wake words. |
| `VOSK_MODEL_PATH` | empty | Folder containing a Vosk model. |
| `ULTRON_DATA` | `~/.ultron` | Memory, knowledge base, checkpoints, workspace. |
| `FILE_ROOTS` | home folder | Extra folders searched when resolving place names. No longer a restriction. |
| `CDP_PORT` | `9222` | Browser DevTools port. |
| `ULTRON_BROWSER` | `vivaldi` | `vivaldi`, `chrome`, `msedge`, `brave` or `opera`. |
| `AMAZON_DOMAIN` | `amazon.com` | Domain used by Amazon searches. |
| `ULTRON_LIVE_WORKER` | `1` | `0` skips the Live worker and uses the text agent. |
| `ULTRON_UIA_ONLY` | `0` | `1` limits tools to UI Automation and keyboard. |
| `ULTRON_RAG` | `1` | `0` disables the knowledge base. |
| `ULTRON_RAG_AUTOSAVE` | `1` | `0` saves only what you ask it to. |
| `EMBED_MODEL`, `EMBED_DIM` | `gemini-embedding-001`, `768` | Embedding model and vector size. |
| `RAG_MIN_SIM` | `0.6` | Similarity cutoff for automatic retrieval. |
| `ULTRON_VERBOSE` | `0` | `1` prints internal scan and debug lines and full tracebacks. |
| `NO_COLOR` | unset | Set to disable terminal colors. |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | empty | Optional tracing: tier 0 calls plus one trace per task with success, latency, steps, tokens and tier scores. Off without both keys. |

## Constants in `ultron/config.py`

- Tiers: `TIER3_ENABLED`, `TIER3_DAILY_CAP`, `TIER3_MIN_GAP_SECONDS`, `TIER3_MIN_SCORE`, `LIMIT_MARGIN`, `RATE_LIMITS` (per-model overrides such as `{"gemini-4-hydrogen": {"rpm": 10}}`), `TIERS_ENABLED`
- Voice: `VOICE_IDLE_SECONDS`, `VOICE_FIRST_TURN_SECONDS`, `VOICE_MUTE_WHILE_SPEAKING`
- Overlay: `OVERLAY_ENABLED`, `ULTRON_OVERLAY`, `OVERLAY_SIZE`, `OVERLAY_CURSOR_COLOR`
- Animation timing: `OPEN_SECONDS`, `CLOSE_SECONDS`, `BOOT_SECONDS`, `HIDE_AFTER` in `ultron/ui/pill.py`
- Abort key: `ABORT_VK` (F12)
