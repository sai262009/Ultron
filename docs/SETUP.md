# Setup

## Requirements

- Windows 10 or 11
- Python 3.10 or newer (3.12 recommended), added to PATH
- A Gemini API key from [Google AI Studio](https://aistudio.google.com/)
- A microphone and speakers for voice mode
- Vivaldi, Chrome, Edge, Brave or Opera for browser tools (optional)
- Node.js for running JavaScript code (optional)

## Install from source

```powershell
git clone https://github.com/<you>/ultron-assistant.git
cd ultron-assistant
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Configure

```powershell
copy .env.example .env
notepad .env
```

Set `GEMINI_API_KEY`. Set `GEMINI_USAGE_TIER` to your API tier (`free`, `tier1`, `tier2`, `tier3`) so rate limiting matches your quota. Every other variable is optional; see [CONFIGURATION.md](CONFIGURATION.md).

## Wake-word model (voice mode)

Download [vosk-model-small-en-us-0.15](https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip) and unzip it so the folder `vosk-model-small-en-us-0.15` sits inside `models/` next to `README.md`. Alternatively set `VOSK_MODEL_PATH`. Without a local model Ultron tries to download one on first voice start.

Say "Hey Ultron". The small model sometimes mishears "ultron", so add alternatives in `WAKE_WORDS`, for example `WAKE_WORDS=ultron,hey ultron,mood`.

## First run

```powershell
python -m ultron
```

Ultron prints a status table (key, models, wake word, overlay, data folder), then asks for text or voice mode. Quit with Ctrl+C.

## Verify

```powershell
python scripts/check_tools.py
python scripts/check.py
```

## Browser tools

`devtools_*` tools use `ULTRON_BROWSER` (default Vivaldi) with a separate profile at `ULTRON_DATA\<browser>-profile` and a debug port (`CDP_PORT`, default 9222). Sign in to your sites there once; the session persists.

## Data location

Memory, knowledge base, checkpoints and the code workspace live in `%USERPROFILE%\.ultron` unless `ULTRON_DATA` is set.
