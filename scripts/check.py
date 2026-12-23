import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import sounddevice as sd

from ultron import config
from ultron import console
from ultron.ui import overlay


def screen():
    overlay.start()
    time.sleep(1.5)
    overlay.glow(True)
    overlay.subtitle("ultron", "Can you see this and the animation?")
    for i in range(100):
        overlay.level(abs(np.sin(i / 8)))
        time.sleep(0.05)
    overlay.glow(False)
    time.sleep(3)
    return "overlay opened, animated and closed"


def speaker():
    name = sd.query_devices(kind="output")["name"]
    t = np.arange(24000) / 24000
    sd.play((np.sin(2 * np.pi * 440 * t) * 9000).astype(np.int16), 24000)
    sd.wait()
    return f"played a one second tone on {name}"


def mic():
    name = sd.query_devices(kind="input")["name"]
    console.info("speak now", "recording 3 seconds")
    data = sd.rec(48000, samplerate=16000, channels=1, dtype="int16")
    sd.wait()
    peak = int(np.abs(data.astype(int)).max())
    if peak < 500:
        raise RuntimeError(f"mic peak {peak} on {name}, it barely hears you")
    return f"mic peak {peak} on {name}"


def live():
    from google import genai
    client = genai.Client(api_key=config.API_KEY, http_options={"api_version": "v1beta"})

    async def go():
        async with client.aio.live.connect(model=config.LIVE_MODEL, config={"response_modalities": ["AUDIO"]}) as s:
            await s.send_realtime_input(text="Say hello.")
            async for msg in s.receive():
                if msg.data:
                    return f"{config.LIVE_MODEL} sent audio"
            raise RuntimeError("connected but no audio came back")

    return asyncio.run(asyncio.wait_for(go(), 20))


def main():
    console.setup()
    console.banner("hardware check", "screen, speaker, microphone and Gemini Live")
    rows = []
    for test in (screen, speaker, mic, live):
        started = time.perf_counter()
        try:
            detail, status = test(), "PASS"
        except Exception as e:
            detail, status = f"{type(e).__name__}: {e}", "FAIL"
        ms = round((time.perf_counter() - started) * 1000)
        rows.append((test.__name__, console.status_cell(status), f"{ms}ms", detail))
        (console.ok if status == "PASS" else console.fail)(test.__name__, detail)
    console.blank()
    console.table("Summary", rows, headers=("Check", "Status", "Time", "Detail"))
    if any("FAIL" in r[1] for r in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
