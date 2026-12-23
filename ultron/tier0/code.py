import os
import re
import shutil
import subprocess
import sys
import time

from ultron import config
from ultron import gemini
from ultron.tier0 import tools

EXT = {"python": ".py", "javascript": ".js"}
FENCE = re.compile(r"^```[\w+-]*\n|\n?```\s*$")
CODER = ("You are an expert programmer. Write complete, correct, runnable {language} code for the request. Print results to "
         "stdout. Use only the standard library unless told otherwise. Reply with the code only, no explanation, no markdown fences.")


def lang(language):
    key = str(language or "python").lower().strip()
    key = {"py": "python", "python3": "python", "js": "javascript", "node": "javascript", "nodejs": "javascript"}.get(key, key)
    if key not in EXT:
        raise ValueError("languages supported: python, javascript")
    return key


def clean_env():
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def runner(language):
    if language == "python":
        if getattr(sys, "frozen", False):
            found = shutil.which("python") or shutil.which("python3") or shutil.which("py")
            if not found:
                raise ValueError("Python is not installed on this PC, so Ultron cannot run Python code")
            return [found]
        return [sys.executable]
    node = shutil.which("node")
    if not node:
        raise ValueError("node is not installed")
    return [node]


def clip(text):
    text = text or ""
    limit = config.CODE_OUTPUT_CHARS
    return text if len(text) <= limit else text[:limit // 2] + "\n...[cut]...\n" + text[-limit // 2:]


def execute(code, language, timeout, path=None):
    language = lang(language)
    path = path or config.WORKSPACE / f"run-{time.strftime('%H%M%S')}{EXT[language]}"
    path.write_text(code, encoding="utf-8")
    flags = 0x08000000 if os.name == "nt" else 0
    try:
        done = subprocess.run(runner(language) + [str(path)], cwd=str(config.WORKSPACE), env=clean_env(), capture_output=True,
                              text=True, timeout=max(1, min(int(timeout or config.CODE_TIMEOUT), 120)), creationflags=flags)
    except subprocess.TimeoutExpired:
        return {"ok": False, "code": -1, "stdout": "", "stderr": "timed out", "file": str(path)}
    return {"ok": done.returncode == 0, "code": done.returncode, "stdout": clip(done.stdout), "stderr": clip(done.stderr), "file": str(path)}


def show(r):
    text = f"exit {r['code']} ({r['file']})"
    if r["stdout"].strip():
        text += "\nOUTPUT:\n" + r["stdout"].strip()
    if r["stderr"].strip():
        text += "\nERRORS:\n" + r["stderr"].strip()
    return text


@tools.tool("Run Python or JavaScript code on this PC and return its output. Use for calculations, data work, file processing, automation. Runs in Ultron's workspace folder", model=True)
def run_code(code: str, language: str = "python", timeout: int = 30):
    r = execute(code, language, timeout)
    if not r["ok"]:
        raise RuntimeError(show(r))
    return show(r)


def strip_fences(text):
    return FENCE.sub("", text.strip()).strip()


def ask_coder(prompt, language):
    system = CODER.replace("{language}", language)
    think = config.TIER3_THINKING if config.CODE_MODEL == config.TIER3_MODEL else None
    try:
        return strip_fences(gemini.text(config.CODE_MODEL, prompt, system, thinking=think))
    except Exception as e:
        if config.CODE_FALLBACK_MODEL == config.CODE_MODEL:
            raise
        return strip_fences(gemini.text(config.CODE_FALLBACK_MODEL, prompt, system))


@tools.tool("Have Gemini 4 Hydrogen write a program for a described goal, save it in the workspace, and with run=true run it and fix errors automatically. Returns the file path and output")
def write_code(spec: str, language: str = "python", filename: str = "", run: bool = False):
    language = lang(language)
    code = ask_coder(spec, language)
    name = re.sub(r"[^\w.-]", "_", filename.strip()) or f"program-{time.strftime('%H%M%S')}"
    path = config.WORKSPACE / (name if name.endswith(EXT[language]) else name + EXT[language])
    if not run:
        path.write_text(code, encoding="utf-8")
        return f"wrote {path}\n{code[:1500]}"
    r = execute(code, language, config.CODE_TIMEOUT, path)
    for _ in range(config.CODE_FIX_ROUNDS):
        if r["ok"]:
            break
        code = ask_coder(f"Request: {spec}\n\nThis code:\n{code}\n\nfailed with:\n{r['stderr'] or r['stdout']}\n\nReturn the corrected full program.", language)
        r = execute(code, language, config.CODE_TIMEOUT, path)
    if not r["ok"]:
        raise RuntimeError("still failing after fixes\n" + show(r))
    return show(r)


@tools.tool("Ask Gemini 4 Hydrogen, the deepest reasoning model, a hard question: analysis, planning, maths, design, debugging. Returns its answer as text")
def think_hard(question: str):
    think = config.TIER3_THINKING
    try:
        return gemini.text(config.TIER3_MODEL, question, "Answer precisely and concisely.", thinking=think)[:4000]
    except Exception as e:
        return gemini.text(config.CODE_FALLBACK_MODEL, question, "Answer precisely and concisely.")[:4000]


@tools.tool("List the files in Ultron's code workspace")
def list_workspace():
    return [p.name for p in sorted(config.WORKSPACE.iterdir())[-40:]] or "empty"
