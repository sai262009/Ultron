# Ultron

A conversational assistant for Windows that talks, remembers and drives your PC, built on Gemini and LangGraph.

## What it can do

| Area | Capabilities |
| --- | --- |
| Screen | Reads all monitors, takes screenshots, points at, highlights and draws on things |
| Apps and windows | Opens and switches apps, clicks, types, scrolls, presses keys, controls media and volume |
| Web | Searches inside sites, reads pages, researches with sources, controls the browser through DevTools |
| Files | Finds, reads, writes, moves, copies and deletes (to the Recycle Bin) |
| Code | Writes and runs Python or JavaScript |
| Memory | Remembers facts and past conversations, keeps a searchable knowledge base |
| Daily tasks | To-dos, timers, clipboard, email and calendar drafts |

It also runs several tasks at once and accepts new instructions while working. All tools are listed in [docs/TOOLS.md](docs/TOOLS.md).

## Install

Requires Windows 10 or 11 and Python 3.10+. Voice mode also needs a microphone and speakers.

### 1. Get the code

```powershell
git clone https://github.com/sai262009/ultron-assistant.git
cd ultron-assistant
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Get a Gemini API key (required)

1. Sign in to [Google AI Studio](https://aistudio.google.com/) and create an API key.
2. Run `copy .env.example .env`, then `notepad .env`.
3. Set `GEMINI_API_KEY` to your key and `GEMINI_USAGE_TIER` to match your quota.

Never commit `.env`.

### 3. Download the Vosk model (voice mode only)

The wake-word model is not included in this repository.

1. Download [vosk-model-small-en-us-0.15.zip](https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip).
2. Unzip it into a `models` folder in the project, so you have `models\vosk-model-small-en-us-0.15\`.

To keep it elsewhere, set `VOSK_MODEL_PATH` in `.env`.

### 4. Run

```powershell
python -m ultron
```

## How to use

At startup choose `1` for text or `2` for voice.

- **Text:** type what you want in plain language.
- **Voice:** say "Ultron", then speak. The session ends after a short silence; say the wake word again. Say "stop" or "cancel" to end a task.
- **Abort:** press F12.

### Things to try

| Say or type | Result |
| --- | --- |
| `open notepad` | Launches the app |
| `search lofi on youtube` | Searches inside the site |
| `what's on my screen` | Describes the screen |
| `point at the start button` | Draws an arrow to it |
| `set volume to 40` | Changes system volume |
| `what's in my downloads folder` | Lists the folder |
| `set a timer for 10 minutes` | Starts a timer |
| `add todo submit the report` | Saves a to-do |
| `remember that I prefer dark mode` | Stores a fact |
| `research the best budget mechanical keyboards` | Returns a sourced answer |
| `write a python script that renames my photos by date` | Writes code |

### Text mode commands

| Command | Action |
| --- | --- |
| `/help` | List commands |
| `/status` | Show what Ultron is doing |
| `/stop` | Cancel the running task |
| `/reset` | Start a fresh conversation |
| `/clear` | Clear the terminal |
| `/erase` | Remove drawings from the screen |
| `/quiet` | Show or hide technical logs |
| `/learn <text>` | Save a note |
| `/see [note]` | Save what is on screen |
| `/ingest <path>` | Save a file or folder |
| `/recall <query>` | Search saved material |
| `/forget <text or id>` | Delete saved items |
| `/kb` | Show what is stored (`/kb reindex` rebuilds search vectors) |
| `exit` | Quit |

## How it works

Simple commands run instantly on your PC without a model. Other requests go to a Gemini worker, and hard coding or planning goes to a larger model. See [Architecture](docs/ARCHITECTURE.md).

## Privacy and safety

- Ultron can control your mouse, keyboard and files and run code. Run it only on a machine where you accept that.
- Requests, screen content and audio from active voice sessions are sent to Google's Gemini API. Optional Langfuse tracing sends task data to Langfuse.
- Memory and the knowledge base are stored in `%USERPROFILE%\.ultron`.

## Documentation

- [Setup](docs/SETUP.md)
- [Configuration](docs/CONFIGURATION.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Building the executable](docs/BUILDING.md)
- [Benchmarks](benchmarks/README.md)

## Development

```powershell
pip install -r requirements-dev.txt
python -m pytest -q
```

## License

[MIT](LICENSE)
