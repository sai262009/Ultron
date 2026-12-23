from google import genai
from google.genai import types

from ultron import config
from ultron.tiers.limits import limiter

_client = None


def client():
    global _client
    if _client is None:
        _client = genai.Client(api_key=config.API_KEY)
    return _client


def generate(model, contents, system="", tools=None, thinking=None, json_mode=False, max_tokens=None, tokens=0, use=None):
    cfg = types.GenerateContentConfig(system_instruction=system or None, tools=tools)
    if json_mode:
        cfg.response_mime_type = "application/json"
    if max_tokens:
        cfg.max_output_tokens = max_tokens
    if thinking:
        cfg.thinking_config = types.ThinkingConfig(thinking_level=thinking)
    size = tokens or (len(system) + len(str(contents))) // 4 + 200
    def send(name):
        return (use or client()).models.generate_content(model=name, contents=contents, config=cfg)

    if model == config.TIER3_MODEL:
        return limiter.first_available(config.TIER3_MODELS, send, tokens=size)
    return limiter.call(model, lambda: send(model), tokens=size)


def text(model, prompt, system="", **kw):
    return (generate(model, prompt, system, **kw).text or "").strip()
