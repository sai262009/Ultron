# Troubleshooting

| Problem | Fix |
| --- | --- |
| `GEMINI_API_KEY is not set` | Create `.env` from `.env.example` and add the key. Next to `Ultron.exe` for the executable. |
| Wake word never triggers | Add alternatives to `WAKE_WORDS`, check `python scripts/check.py` for microphone level, make sure a Vosk model is in `models/`. |
| Wake-word model download fails | Delete `%USERPROFILE%\.cache\vosk`, download the model zip manually and unzip into `models/`. |
| No overlay | Check the `overlay` line in the startup status. Run `python scripts/check.py`. Set `ULTRON_VERBOSE=1` for the error. |
| Live worker says "A system error occurred" | Set `ULTRON_LIVE_WORKER=0` to use the text agent, and run `python scripts/live_probe.py`. |
| 429 or quota errors | Set `GEMINI_USAGE_TIER` to your real tier and adjust `RATE_LIMITS` in `ultron/config.py`. |
| Chrome DevTools tools fail | Close Chrome windows using the Ultron profile, or change `CDP_PORT`. |
| Store apps will not open | Apps without Start Menu shortcuts are not found. Ask Ultron to open them by clicking instead. |
| A tool misbehaves | Run `python scripts/check_tools.py --only tool_name --all`. |
| More detail | Set `ULTRON_VERBOSE=1`. |

## Known limitations

- Windows only; most Windows tools and the overlay are verified by hand rather than by automated tests.
- Default limits are for the free tier. Check yours in AI Studio and override them with `RATE_LIMITS`.
- Live sessions with video are limited to about two minutes, so Tier 2 is capped at 110 seconds.
- Timers are lost on restart.
