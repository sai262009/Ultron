# ULTRON — Autonomous AI Desktop Assistant

A conversational AI that doesn't just answer. It acts.

An intelligent Windows desktop assistant powered by Google Gemini and LangGraph, capable of understanding your screen, controlling applications, managing files, researching the web, writing code, and remembering information.

---

## Overview

Ultron is an AI-powered desktop assistant designed to bridge the gap between conversational AI and real-world computer interaction.

Instead of simply telling you how to perform a task, Ultron can execute it.

From opening applications and manipulating files to researching websites, writing code, and interacting with your desktop, Ultron acts as an intelligent interface between natural language and your operating system.

**Built around three core principles:**

- **Understand** — Interpret natural language, screen content, and user intent.
- **Reason** — Plan tasks, select tools, and handle multi-step operations.
- **Execute** — Interact with applications, files, browsers, and the operating system.

---

## Key Features

| Category                  | Capabilities                                                                    |
| ------------------------- | ------------------------------------------------------------------------------- |
| 🖥️ Desktop Vision        | Multi-monitor screenshots, screen understanding, visual pointers and highlights |
| 🖱️ Computer Control      | Mouse movement, clicking, typing, scrolling, keyboard shortcuts                 |
| 🪟 Application Management | Launch and switch applications, control windows                                 |
| 🌐 Web Intelligence       | Search websites, browse pages, research topics with sources                     |
| 📁 File Management        | Find, read, write, move, copy, and delete files                                 |
| 💻 Code Execution         | Generate and execute Python and JavaScript                                      |
| 🧠 Long-term Memory       | Store facts, conversations, notes, and searchable knowledge                     |
| 🎙️ Voice Interaction     | Wake-word activation and conversational voice sessions                          |
| ⚡ Task Management         | Concurrent tasks, timers, to-dos, clipboard operations                          |
| 📧 Productivity           | Email and calendar drafting                                                     |

---

## System Architecture

Ultron routes requests through three execution tiers, from deterministic local commands to model-driven reasoning and advanced planning.

### High-level architecture

```mermaid
flowchart TD
    A["Text or Voice Input"] --> B["Intent Processing"]
    B --> C{"Local regex match?"}
    C -->|Yes| D["Tier 1: Local Router + Direct Tools"]
    C -->|No| E{"Complexity / Task Type"}
    E -->|General task| F["Tier 2: Gemini Flash Lite"]
    E -->|Advanced planning or coding| G["Tier 3: Hydrogen / Helium"]
    G -->|Fallback when unavailable| F
    D --> H["Tool Execution"]
    F --> H
    G --> H
    H --> I["Desktop, Browser, Files, Code, Memory"]
    I --> J["Verified Result"]
    J --> K["Response to User"]
```

### Three-tier execution

| Tier | Engine | Responsibility |
| --- | --- | --- |
| **1 — Local** | Regex router and direct tools | Handles deterministic, recognized commands locally without an LLM call. |
| **2 — General AI** | Gemini Flash Lite | Handles natural-language tasks and tool use that need model interpretation or reasoning. |
| **3 — Advanced AI** | Gemini Hydrogen, with Helium as an alternative | Handles coding and higher-complexity planning, subject to tier-3 limits and model availability. |

### How a request is processed

1. **Input:** The user provides an instruction through text or voice.
2. **Local routing:** The regex router checks whether the request matches a supported deterministic command. Matching commands execute directly through Tier 1 tools.
3. **Model routing:** Requests that do not match the local router are evaluated by the task policy. General tasks use Gemini Flash Lite (Tier 2); coding and sufficiently complex tasks can use Tier 3.
4. **Tool execution:** The selected agent calls desktop, browser, file, code, or knowledge tools and verifies results.
5. **Fallback:** If an advanced model is unavailable or rate-limited, the applicable task path can fall back to Flash Lite or the legacy execution loop.

**Implementation note:** The current source still contains legacy `tier0` package names and records the Flash Lite worker using internal tier value `0`. The public architecture is three tiers (1–3), but the internal routing labels have not yet been normalized to that numbering.

---

## Execution & Task Management

Ultron is designed to handle more than one operation at a time.

It supports concurrent tasks and allows users to submit new instructions while existing work is running.

```mermaid
flowchart TD
    A["New User Instruction"] --> B["Task Creation"]
    B --> C["Task Processing"]

    C --> D["Tool Execution"]
    D --> E{"Completed?"}

    E -->|"No"| F["Continue Processing"]
    F --> D

    E -->|"Yes"| G["Return Result"]

    H["New Instruction"] --> B
    I["F12 / Stop Command"] --> J["Abort Task"]
```

The user can monitor task status and interrupt execution when necessary.

---

## Computer Interaction

Ultron connects natural language instructions to actual operating-system operations.

| User Instruction            | Expected Action             |
| --------------------------- | --------------------------- |
| `Open Notepad`              | Launches Notepad            |
| `What's on my screen?`      | Analyzes the current screen |
| `Point at the Start button` | Draws a visual pointer      |
| `Set volume to 40`          | Adjusts system volume       |
| `Open Chrome`               | Launches the browser        |
| `Search lofi on YouTube`    | Searches within the website |

## Web Intelligence

Ultron can perform web research and interact with websites through browser automation.

Capabilities include:

- Searching within websites.
- Reading and extracting webpage content.
- Researching topics and returning sourced answers.
- Controlling browser interactions through DevTools.

## File System Operations

Ultron can interact with the local file system.

| Operation | Description                   |
| --------- | ----------------------------- |
| Find      | Locate files and folders      |
| Read      | Retrieve file contents        |
| Write     | Create or modify files        |
| Move      | Move files between locations  |
| Copy      | Duplicate files               |
| Delete    | Send files to the Recycle Bin |

## AI-Powered Coding

Ultron can generate and execute Python and JavaScript code based on user instructions.

Example:

```text
Write a Python script that renames
all my photos according to their creation date.
```

Ultron processes the request and uses its coding and execution capabilities to perform the task.

---

## Memory & Knowledge Base

Ultron includes persistent memory and a searchable knowledge base.

It can store information for future interactions instead of treating every conversation as an entirely new session.

### Memory workflow

```mermaid
flowchart TD
    A["Information Provided"] --> B["Memory Processing"]
    B --> C["Persistent Storage"]
    C --> D["Knowledge Base"]

    E["Future User Query"] --> F["Memory Retrieval"]
    D --> F
    F --> G["Relevant Context"]
    G --> H["AI Response"]
```

### Memory capabilities

- Save personal preferences and useful facts.
- Store notes and information from files.
- Ingest files and folders.
- Search previously stored information.
- Delete stored knowledge.
- Rebuild knowledge-base search vectors.

Memory and knowledge-base data are stored locally under:

```text
%USERPROFILE%\.ultron
```

---

## Voice Interface

Ultron supports voice interaction through a wake-word-based workflow.

1. Start Ultron in voice mode.
2. Say **"Ultron"** to activate it.
3. Speak your instruction.
4. Ultron processes the request.
5. The session ends after a short silence.
6. Say the wake word again to start another interaction.

Voice mode uses Vosk for wake-word recognition and requires a microphone and speakers.

---

## Getting Started

### Requirements

| Requirement      | Version                 |
| ---------------- | ----------------------- |
| Operating System | Windows 10 / 11         |
| Python           | 3.10+                   |
| Gemini API       | API key required        |
| Microphone       | Required for voice mode |
| Speakers         | Required for voice mode |

### 1. Clone the repository

```powershell
git clone https://github.com/sai262009/Ultron.git
cd Ultron
```

### 2. Create a virtual environment

```powershell
python -m venv .venv
.venv\Scripts\activate
```

### 3. Install dependencies

```powershell
pip install -r requirements.txt
```

### 4. Configure Gemini API

Get an API key from [Google AI Studio](https://aistudio.google.com/).

Create your environment file:

```powershell
copy .env.example .env
notepad .env
```

Configure:

```env
GEMINI_API_KEY=your_api_key_here
GEMINI_USAGE_TIER=your_usage_tier
```

Never commit your `.env` file or expose API keys publicly.

### 5. Configure voice mode (optional)

Download the Vosk English model:

[Download Vosk Model](https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip)

Extract it into:

```text
models/
└── vosk-model-small-en-us-0.15/
```

Alternatively, configure `VOSK_MODEL_PATH` in your environment file.

### 6. Launch Ultron

```powershell
python -m ultron
```

Choose your preferred interaction mode:

- `1` — Text mode
- `2` — Voice mode

---

## Example Commands

| Command                                                | Description                |
| ------------------------------------------------------ | -------------------------- |
| `open notepad`                                         | Open an application        |
| `search lofi on youtube`                               | Search a website           |
| `what's on my screen`                                  | Analyze your screen        |
| `point at the start button`                            | Highlight a screen element |
| `set volume to 40`                                     | Adjust system volume       |
| `what's in my downloads folder`                        | Inspect a directory        |
| `set a timer for 10 minutes`                           | Create a timer             |
| `add todo submit the report`                           | Save a to-do               |
| `remember that I prefer dark mode`                     | Store a memory             |
| `research the best budget mechanical keyboards`        | Perform web research       |
| `write a python script that renames my photos by date` | Generate code              |

## Terminal Commands

| Command                | Function                   |
| ---------------------- | -------------------------- |
| `/help`                | Display available commands |
| `/status`              | Show active task status    |
| `/stop`                | Cancel a running task      |
| `/reset`               | Start a fresh conversation |
| `/clear`               | Clear the terminal         |
| `/erase`               | Remove screen drawings     |
| `/quiet`               | Toggle technical logs      |
| `/learn <text>`        | Save a note                |
| `/see [note]`          | Save screen information    |
| `/ingest <path>`       | Ingest a file or folder    |
| `/recall <query>`      | Search stored information  |
| `/forget <text or id>` | Delete stored items        |
| `/kb`                  | Inspect the knowledge base |
| `/kb reindex`          | Rebuild search vectors     |
| `exit`                 | Exit Ultron                |

---

## Privacy & Security

Ultron has access to powerful system-level capabilities. Responsible usage is important.

- Ultron can control the mouse, keyboard, applications, and files.
- Generated code can be executed on the local machine.
- Requests, screen content, and active voice-session audio are sent to Google's Gemini API.
- Optional Langfuse tracing can send task data to Langfuse.
- Persistent memory and knowledge-base data are stored locally in `%USERPROFILE%\.ultron`.

Only run Ultron on a machine where you trust its execution permissions.

Never upload API keys, `.env` files, private credentials, or other sensitive information to GitHub.

---

## Project Documentation

| Document                                   | Description                             |
| ------------------------------------------ | --------------------------------------- |
| [Setup](docs/SETUP.md)                     | Detailed installation instructions      |
| [Configuration](docs/CONFIGURATION.md)     | Environment variables and configuration |
| [Architecture](docs/ARCHITECTURE.md)       | Internal system architecture            |
| [Tools](docs/TOOLS.md)                     | Available tools and capabilities        |
| [Troubleshooting](docs/TROUBLESHOOTING.md) | Common problems and solutions           |
| [Building](docs/BUILDING.md)               | Building an executable                  |
| [Benchmarks](benchmarks/README.md)         | Performance benchmarks                  |

---

## Development

Install development dependencies:

```powershell
pip install -r requirements-dev.txt
```

Run the test suite:

```powershell
python -m pytest -q
```

---

## License

This project is licensed under the [MIT License](LICENSE).

---

\<p align="center">   \<strong>ULTRON\</strong>   \<br>   An AI assistant built to turn instructions into actions. \</p>
