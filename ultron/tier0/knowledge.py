import hashlib
import time

from ultron import config
from ultron import rag
from ultron.tier0 import tools, vision


def register(description, ui=False):
    if config.RAG_ENABLED:
        return tools.tool(description, ui=ui)
    return lambda fn: fn


def describe(result):
    if result["skipped"] and result["doc_id"] is None:
        return "nothing to save"
    if result["skipped"]:
        return "already saved, no change"
    mode = "searchable by meaning and keywords" if result["embedded"] else "searchable by keywords (semantic indexing is unavailable right now and will catch up later)"
    return f"saved {result['chunks']} passage(s), {mode}"


@register("Save a note, fact, decision, plan, requirement or any long text to the long-term knowledge base so it can be retrieved on command later, "
          "even in future sessions. Use it to keep progress and decisions on long-running work. Optional short title and comma-separated tags")
def save_note(text: str, title: str = "", tags: str = ""):
    digest = hashlib.sha1(text.strip().encode("utf-8", "ignore")).hexdigest()[:12]
    label = title.strip() or " ".join(text.split()[:8])
    return describe(rag.default().add(text, source=f"note:{digest}", title=label, kind="note", tags=tags))


@register("Look at the screen right now (every monitor) and store what is visible in the long-term knowledge base. "
          "Only when the user asks to save, capture or remember what is on screen. Optional note says why it matters", ui=True)
def save_screen(note: str = ""):
    seen = vision.see_screen(note)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    body = (f"Note: {note}\n\n" if note.strip() else "") + seen
    title = f"Screen {stamp}" + (f" - {note.strip()[:50]}" if note.strip() else "")
    return describe(rag.default().add(body, source=f"screen:{stamp}", title=title, kind="screen", tags=note.strip()))


@register("Add a file or a whole folder (text, markdown, code, csv, json, pdf) to the long-term knowledge base. Re-adding updates changed files")
def save_file(path: str):
    target = tools.place(path)
    result = rag.default().add_path(target)
    extra = " (stopped at the file limit)" if result["truncated"] else ""
    return (f"read {result['files']} file(s): {result['added']} added or updated, {result['unchanged']} unchanged, "
            f"{result['failed']} unreadable{extra}")


@register("Search the long-term knowledge base (saved notes, files, screens and past tasks) and return the most relevant passages with sources. "
          "Use it whenever the user asks what was saved or decided earlier, or a request may depend on stored material. Optional kind: note, file, screen or task")
def search_knowledge(query: str, limit: int = 5, kind: str = ""):
    return rag.format_hits(rag.default().search(query, k=max(1, min(int(limit), 10)), kind=kind or None))


@register("Delete stored knowledge whose source, title or tags contain the given text, or whose id matches the number")
def forget_knowledge(what: str):
    return f"removed {rag.default().forget(what)} stored item(s)"


@register("Show what the long-term knowledge base holds: counts by kind and whether semantic search is active")
def knowledge_stats():
    s = rag.default().stats()
    kinds = ", ".join(f"{n} {k}" for k, n in s["by_kind"].items()) or "empty"
    line = f"{s['documents']} item(s) in {s['chunks']} passage(s) ({kinds}); search mode: {s['mode']}"
    return line + (f"; last embedding error: {s['last_embed_error']}" if s["last_embed_error"] else "")
