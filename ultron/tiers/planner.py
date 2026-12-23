import json

from google.genai import types

from ultron import console
from ultron import config
from ultron.tiers.limits import limiter as default_limiter

SYSTEM = (
    "You plan tasks for an agent that controls a Windows PC. Reply with JSON only: "
    '{"steps": ["..."], "check": "..."}. Use as few tokens as possible while staying exact and clear: '
    "at most 8 steps, each at most 12 words, imperative, naming the app, button or shortcut. "
    "No explanations, no markdown. check is one short sentence saying how to verify success."
)


def plan(client, task, notes="", windows="", limiter=default_limiter):
    prompt = f"TASK: {task}\n" + (f"NOTES: {notes}\n" if notes else "") + (f"OPEN WINDOWS: {windows}\n" if windows else "")
    cfg = types.GenerateContentConfig(
        system_instruction=SYSTEM,
        response_mime_type="application/json",
        max_output_tokens=config.TIER3_MAX_OUTPUT_TOKENS,
        thinking_config=types.ThinkingConfig(thinking_level=config.TIER3_THINKING),
    )
    estimate = (len(prompt) + len(SYSTEM)) // 4 + 100
    try:
        reply = limiter.first_available(config.TIER3_MODELS, lambda model: client.models.generate_content(
            model=model, contents=prompt, config=cfg), tokens=estimate)
        data = json.loads(reply.text)
        steps = [str(s).strip()[:120] for s in data.get("steps", []) if str(s).strip()][:8]
        check = str(data.get("check", "")).strip()[:120]
    except Exception as e:
        console.warn("planner unavailable", str(e))
        return ""
    if not steps:
        return ""
    text = "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1))
    return text + (f"\nCHECK: {check}" if check else "")
