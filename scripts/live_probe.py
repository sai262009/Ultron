import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from google import genai
from google.genai import types

from ultron import config
from ultron import console
from ultron.tiers import worker

PING = {"name": "ping", "description": "Replies with pong. Call it when asked.",
        "parameters": {"type": "OBJECT", "properties": {"word": {"type": "STRING"}}, "required": ["word"]}}
PROMPT = "Call the ping tool now with word=hello."
FULL_PROMPT = "TASK: take a look at the screen. Call read_screen, then call finish."
LIMIT = 25


def cfg(modality="AUDIO", tools=None, thinking="LOW", nonblocking=False, system="You are a tool-calling agent."):
    decls = [dict(d, **({"behavior": "NON_BLOCKING"} if nonblocking else {})) for d in (tools or [])]
    c = {"response_modalities": [modality], "system_instruction": system}
    if decls:
        c["tools"] = [{"function_declarations": decls}]
    if thinking:
        c["thinking_config"] = {"thinking_level": thinking}
    if modality == "AUDIO":
        c["output_audio_transcription"] = {}
    return c


def full(modality="AUDIO", thinking="LOW"):
    c = worker.build_config(thinking, worker.system_text("", ""))
    c["response_modalities"] = [modality]
    if modality == "AUDIO":
        c["output_audio_transcription"] = {}
    else:
        c.pop("output_audio_transcription", None)
    if not thinking:
        c.pop("thinking_config", None)
    return c


async def one(client, name, conf, prompt, how="content"):
    said, calls, err = "", [], ""
    try:
        async with client.aio.live.connect(model=config.LIVE_MODEL, config=conf) as s:
            if how == "content":
                await s.send_client_content(turns=types.Content(role="user", parts=[types.Part(text=prompt)]), turn_complete=True)
            else:
                await s.send_realtime_input(text=prompt)

            async def read():
                async for m in s.receive():
                    if getattr(m, "tool_call", None):
                        calls.extend(f.name for f in m.tool_call.function_calls)
                        return
                    sc = getattr(m, "server_content", None)
                    if sc:
                        ot = getattr(sc, "output_transcription", None)
                        if ot and ot.text:
                            nonlocal_said.append(ot.text)
                        for p in (getattr(getattr(sc, "model_turn", None), "parts", None) or []):
                            if getattr(p, "text", None):
                                nonlocal_said.append(p.text)
                        if getattr(sc, "turn_complete", False):
                            return
            nonlocal_said = []
            await asyncio.wait_for(read(), LIMIT)
            said = "".join(nonlocal_said).strip()
    except asyncio.TimeoutError:
        err = f"timeout after {LIMIT}s"
    except Exception as e:
        err = f"{type(e).__name__}: {str(e)[:120]}"
    verdict = "TOOL CALL" if calls else ("ERROR" if err or "error" in said.lower() else "talked only")
    (console.ok if calls else console.warn)(name, f"{verdict}  calls={calls}  said={said[:60]!r} {err}")


async def main():
    client = genai.Client(api_key=config.API_KEY, http_options={"api_version": "v1beta"})
    console.info("probing the Live model", config.LIVE_MODEL)
    runs = [
        ("A  no tools, plain chat",                       cfg(), "Say hello in five words.", "content"),
        ("B  1 tool, blocking, thinking LOW",             cfg(tools=[PING]), PROMPT, "content"),
        ("C  1 tool, NON_BLOCKING, thinking LOW",         cfg(tools=[PING], nonblocking=True), PROMPT, "content"),
        ("D  1 tool, no thinking_config",                 cfg(tools=[PING], thinking=None), PROMPT, "content"),
        ("E  1 tool, thinking HIGH",                      cfg(tools=[PING], thinking="HIGH"), PROMPT, "content"),
        ("F  1 tool, TEXT output",                        cfg("TEXT", [PING]), PROMPT, "content"),
        ("G  1 tool, realtime text input",                cfg(tools=[PING]), PROMPT, "realtime"),
        ("H  full worker config, client_content",         full(), FULL_PROMPT, "content"),
        ("I  full worker config, realtime text",          full(), FULL_PROMPT, "realtime"),
        ("J  full worker config, TEXT output",            full("TEXT"), FULL_PROMPT, "content"),
        ("K  full worker config, no thinking_config",     full(thinking=None), FULL_PROMPT, "content"),
    ]
    for name, conf, prompt, how in runs:
        await one(client, name, conf, prompt, how)
        await asyncio.sleep(2)



if __name__ == "__main__":
    console.setup()
    asyncio.run(main())
