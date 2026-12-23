import io

from ultron import config
from ultron import gemini
from ultron.tier0 import tools

PROMPT = (
    "This is a screenshot of the user's ENTIRE desktop (every monitor side by side). Report everything visible, "
    "exhaustively but compactly: 1) each monitor and which windows are on it, 2) for each window: app, title, and ALL "
    "readable text, tabs, menus, buttons, fields and their values, 3) the desktop, taskbar, tray and notifications, "
    "4) images, video, charts or games and what they show. Transcribe text exactly. Do not guess hidden content."
)


def grab_full():
    from PIL import ImageGrab
    image = ImageGrab.grab(all_screens=True).convert("RGB")
    if image.width > config.SEE_WIDTH:
        image = image.resize((config.SEE_WIDTH, round(image.height * config.SEE_WIDTH / image.width)))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=75)
    return buffer.getvalue()


def vision_read(jpeg, question=""):
    from google.genai import types
    prompt = PROMPT + (f"\nThe user specifically wants to know: {question}" if question else "")
    contents = [types.Part.from_bytes(data=jpeg, mime_type="image/jpeg"), prompt]
    return gemini.text(config.VISION_MODEL, contents, tokens=len(jpeg) // 400 + 1500)


def window_report():
    from ultron.desktop import windows
    return windows.describe(windows.list_windows())


def element_dump():
    from ultron.desktop.screen import capture_screen
    return capture_screen(scope="all", full=True)[:config.SEE_DUMP_CHARS]


@tools.tool("SEE THE ENTIRE SCREEN on every monitor: all open windows, every readable text, tabs, buttons, fields, images. Use whenever the user says see, look at, read or what is on my screen. Optional question to focus on", ui=True)
def see_screen(question: str = ""):
    parts = []
    try:
        parts.append("WINDOWS:\n" + window_report())
    except Exception as e:
        parts.append(f"WINDOWS: unavailable ({e})")
    try:
        parts.append("WHAT IS VISIBLE (vision):\n" + vision_read(grab_full(), question))
    except Exception as e:
        parts.append(f"VISION unavailable ({type(e).__name__}: {e})")
    try:
        parts.append("UI ELEMENTS (UI Automation, all windows):\n" + element_dump())
    except Exception as e:
        parts.append(f"UI ELEMENTS unavailable ({type(e).__name__}: {e})")
    return "\n\n".join(parts)
