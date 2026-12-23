import platform

from ultron import config
from ultron import console

VERSION = "1.0.0"


def feature_rows():
    from ultron.voice import find_local_model
    key = "set" if config.API_KEY else "missing"
    try:
        model = find_local_model() or "will download on first voice start"
    except Exception:
        model = "not found"
    return [
        ("Version", VERSION),
        ("Python", f"{platform.python_version()} on {platform.system()} {platform.release()}"),
        ("Gemini API key", key),
        ("Chat model", config.CHAT_MODEL),
        ("Live model", config.LIVE_MODEL),
        ("Tier 3 model", config.TIER3_MODEL if config.TIER3_ENABLED else "disabled"),
        ("Usage tier", config.USAGE_TIER),
        ("Wake words", ", ".join(config.WAKE_WORDS)),
        ("Wake word model", model),
        ("Overlay", "enabled" if config.OVERLAY_ENABLED else "disabled"),
        ("Knowledge base", "enabled" if config.RAG_ENABLED else "disabled"),
        ("Data folder", str(config.DATA_DIR)),
        ("Abort key", "F12"),
    ]


def choose_mode():
    console.menu("Choose a mode", [
        ("1", "Text", "chat and give Ultron tasks by typing"),
        ("2", "Voice", "say the wake word and talk"),
    ])
    while True:
        try:
            answer = input("  > ").strip()
        except EOFError:
            return "1"
        if answer in ("1", "2"):
            return answer
        console.warn("enter 1 or 2")


def main():
    console.setup()
    console.banner(f"v{VERSION}", "screen-aware assistant for Windows")
    if not config.API_KEY:
        console.fail("GEMINI_API_KEY is not set", "copy .env.example to .env and add your key")
        raise SystemExit(1)

    from google import genai
    from ultron.agent import core  # noqa: F401  (loads Windows DPI setup early)
    from ultron.ui import overlay
    from ultron import tier0

    console.kv(feature_rows(), "System")
    console.blank()
    mode = choose_mode()
    console.rule("starting")
    client = genai.Client(api_key=config.API_KEY)
    overlay.start()
    tier0.start()
    console.ok("tier 0 router online", f"{len(tier0.TOOLS)} tools")
    try:
        if mode == "2":
            from ultron import voice
            voice.run(client)
        else:
            from ultron import chat
            chat.repl(client)
    except KeyboardInterrupt:
        console.blank()
        console.info("shutting down")
    finally:
        tier0.stop()
        console.ok("goodbye")


if __name__ == "__main__":
    main()
