import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
ROOT = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parents[1]

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    pass

MODEL = "gemini-3.5-flash-lite"
API_KEY = os.getenv("GEMINI_API_KEY", "")

INPUT_MODE = "background"
PHYSICAL_FALLBACK = False

MAX_STEPS = 60
STEP_DELAY = 0.2
ABORT_VK = 0x7B
RETRY_DELAYS = (15, 30, 60)

OVERLAY_ENABLED = True
OVERLAY_CURSOR_COLOR = "#000000"
OVERLAY_CURSOR_RIM = "#ffffff"
OVERLAY_SIZE = 32
CURSOR_SPEED = 6000

MAX_DEPTH = 60
MAX_NODES_PER_WINDOW = 4000
WINDOW_TIME_BUDGET = 20
NAME_MAX_CHARS = 200
VALUE_MAX_CHARS = 300
PER_WINDOW_CHARS = 30000
MAX_TOTAL_CHARS = 60000
INCLUDE_MINIMIZED_NAMES = True

INTERACTIVE_TYPES = {
    "Button", "SplitButton", "MenuItem", "TabItem", "Edit", "CheckBox",
    "RadioButton", "ComboBox", "Hyperlink", "ListItem", "TreeItem",
    "DataItem", "Slider", "Spinner", "ScrollBar", "Thumb", "Image",
    "Document", "Header", "HeaderItem",
}

LIVE_MODEL = os.getenv("LIVE_MODEL", "gemini-4-live")
LIVE_THINKING = "MINIMAL"
DATA_DIR = Path(os.getenv("ULTRON_DATA") or Path.home() / ".ultron")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DUMP_FILE = str(DATA_DIR / "last_screen_dump.txt")
FILE_ROOTS = [Path(p).expanduser().resolve() for p in (os.getenv("FILE_ROOTS") or str(Path.home())).split(os.pathsep) if p]
ULTRON_OVERLAY = True
VOICE_IDLE_SECONDS = 10
VOICE_FIRST_TURN_SECONDS = 12
VOICE_MUTE_WHILE_SPEAKING = os.getenv("VOICE_MUTE_WHILE_SPEAKING", "1") == "1"
VOICE_FALLBACK = os.getenv("VOICE_FALLBACK", "0") == "1"
MIC_GATE = float(os.getenv("MIC_GATE", "0.015"))
MIC_GATE_HOLD = 0.6
MIC_ECHO_TAIL = 0.6
CONTEXT_MAX_AGE = 6 * 3600
WAKE_WORDS = tuple(w.strip().lower() for w in (os.getenv("WAKE_WORDS") or "ultron").split(",") if w.strip())
VOSK_MODEL_PATH = os.getenv("VOSK_MODEL_PATH", "")

TIERS_ENABLED = True
USAGE_TIER = (os.getenv("GEMINI_USAGE_TIER") or "free").lower()
LIMIT_MARGIN = 0.8
RATE_LIMITS = {}
TIER3_ENABLED = True
TIER3_MODEL = os.getenv("TIER3_MODEL") or "gemini-4-hydrogen"
TIER3_MODELS = tuple(dict.fromkeys((TIER3_MODEL, "gemini-4-hydrogen", "gemini-helium")))
TIER3_THINKING = "MEDIUM"
TIER3_MAX_OUTPUT_TOKENS = 1500
TIER3_DAILY_CAP = 30
TIER3_MIN_GAP_SECONDS = 10
TIER3_MIN_SCORE = 3
UIA_ONLY = os.getenv("ULTRON_UIA_ONLY", "0") == "1"
UIA_TOOLS = {"open_app", "focus_window", "window_action", "show_desktop", "click", "scroll", "type_text",
             "press_keys", "refresh_tab", "select_tab", "go_to"}
TOOLS_ENABLED = UIA_TOOLS if UIA_ONLY else None
BROWSER_PROCS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "vivaldi.exe", "opera.exe"}
BROWSER = os.getenv("ULTRON_BROWSER", "vivaldi")
BROWSER_DEFAULTS = (BROWSER, "chrome", "msedge")
USE_DEVTOOLS = os.getenv("ULTRON_DEVTOOLS", "0") == "1"
SCREEN_AFTER_CHARS = 6000
FRAME_WIDTH = 1024
FRAME_QUALITY = 60
FRAME_TOKENS_EST = 700
FRAME_SETTLE = 0.4
SCREEN_CHARS = 30000
MEMORY_KEEP_DAYS = 90

WORKSPACE = DATA_DIR / "workspace"
WORKSPACE.mkdir(parents=True, exist_ok=True)
RESEARCH_MODEL = os.getenv("RESEARCH_MODEL") or MODEL
VISION_MODEL = os.getenv("VISION_MODEL") or MODEL
CODE_MODEL = os.getenv("CODE_MODEL") or TIER3_MODEL
CODE_FALLBACK_MODEL = MODEL
CODE_TIMEOUT = 30
CODE_FIX_ROUNDS = 2
CODE_OUTPUT_CHARS = 4000
CDP_PORT = int(os.getenv("CDP_PORT") or 9222)
CDP_PROFILE = DATA_DIR / f"{BROWSER}-profile"
SCROLL_DEFAULT = 3
SCROLL_NOTCH_PIXELS = 110
SCROLL_MAX_SECONDS = 9
SEE_WIDTH = 2000
SEE_DUMP_CHARS = 40000
FULL_SCAN_TOTAL_CHARS = 90000
FULL_SCAN_WINDOW_CHARS = 40000
FULL_SCAN_SECONDS = 25
FULL_SCAN_NODES = 8000
RAG_ENABLED = os.getenv("ULTRON_RAG", "1") != "0"
RAG_AUTO_SAVE_TASKS = os.getenv("ULTRON_RAG_AUTOSAVE", "1") != "0"
EMBED_MODEL = os.getenv("EMBED_MODEL") or "gemini-embedding-001"
EMBED_DIM = int(os.getenv("EMBED_DIM") or 768)
RAG_CHUNK_CHARS = 900
RAG_OVERLAP = 120
RAG_MIN_SIM = float(os.getenv("RAG_MIN_SIM") or 0.6)
RAG_MAX_FILE_BYTES = 2_000_000
RAG_MAX_FILES = 300
RAG_TASK_MIN_CHARS = 80
RAG_EMBED_COOLDOWN = 60
CHAT_MODEL = os.getenv("CHAT_MODEL") or MODEL
CHAT_THINKING = os.getenv("CHAT_THINKING", "")
CHAT_MAX_ROUNDS = 8
CHAT_HISTORY = 60
TEXT_AGENT_MODEL = os.getenv("TEXT_AGENT_MODEL") or MODEL
TEXT_AGENT_THINKING = os.getenv("TEXT_AGENT_THINKING", "")
TEXT_AGENT_STEPS = 25
TEXT_AGENT_SECONDS = 150
TIER3_AGENT_STEPS = 8
TIER3_AGENT_SECONDS = 150
DEDUPE_SECONDS = 20
AMAZON_DOMAIN = os.getenv("AMAZON_DOMAIN") or "amazon.com"
RESEARCH_CACHE_SECONDS = 3600
FETCH_CHARS = 6000
SUMMARY_KEEP = 40