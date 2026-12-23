from ultron import config
from ultron import rag
from ultron.tier0 import knowledge

HELP = """Commands (they run instantly, without the model):
  /learn <text>      save a note to the long-term knowledge base
  /see [note]        look at the screen and save what is visible
  /ingest <path>     save a file or a whole folder
  /recall <query>    retrieve the most relevant saved passages
  /forget <text|id>  delete saved items whose source, title or tags match
  /kb                show what is stored
  /kb reindex        build semantic vectors for anything saved while offline
  /help              show this list
Anything else is a normal message."""


def run(line):
    if not line.startswith("/"):
        return None
    name, _, rest = line[1:].partition(" ")
    name, rest = name.lower(), rest.strip()
    if name == "help":
        return HELP
    if not config.RAG_ENABLED and name in ("learn", "see", "ingest", "recall", "forget", "kb"):
        return "The knowledge base is switched off (ULTRON_RAG=0)."
    try:
        if name == "learn":
            return knowledge.save_note(rest) if rest else "Usage: /learn <text>"
        if name == "see":
            return knowledge.save_screen(rest)
        if name == "ingest":
            return knowledge.save_file(rest) if rest else "Usage: /ingest <path>"
        if name in ("recall", "search"):
            return knowledge.search_knowledge(rest) if rest else "Usage: /recall <query>"
        if name == "forget":
            if not rest:
                return "Usage: /forget <text or id>"
            return knowledge.forget_knowledge(rest)
        if name == "kb":
            if rest == "reindex":
                result = rag.default().reindex()
                return f"embedded {result['embedded']} passage(s), {result['pending']} still pending" + (
                    f" ({result['error']})" if result.get("error") else "")
            return knowledge.knowledge_stats()
    except Exception as e:
        return f"That did not work: {type(e).__name__}: {e}"
    return f"Unknown command /{name}. Type /help."
