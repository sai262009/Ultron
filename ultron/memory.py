import json
import re
import sqlite3
import time
from contextlib import closing

from ultron import config

DB = config.DATA_DIR / "memory.db"
SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS facts USING fts5(text, created UNINDEXED);
CREATE TABLE IF NOT EXISTS actions(id INTEGER PRIMARY KEY, ts REAL, tool TEXT, args TEXT, ok INTEGER, ms INTEGER);
CREATE TABLE IF NOT EXISTS todos(id INTEGER PRIMARY KEY, text TEXT, done INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS turns(id INTEGER PRIMARY KEY, ts REAL, kind TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, ts REAL, task TEXT, hint TEXT, tier INTEGER, ok INTEGER, reason TEXT, steps INTEGER, secs REAL, tokens INTEGER, result TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS task_index USING fts5(task, task_id UNINDEXED);
CREATE TABLE IF NOT EXISTS steps(id INTEGER PRIMARY KEY, task_id INTEGER, ts REAL, tier INTEGER, tool TEXT, args TEXT, ok INTEGER, ms INTEGER, result TEXT);
CREATE INDEX IF NOT EXISTS steps_task ON steps(task_id);
CREATE TABLE IF NOT EXISTS aliases(k TEXT PRIMARY KEY, kind TEXT, v TEXT, ts REAL, uses INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS summaries(id INTEGER PRIMARY KEY, ts REAL, text TEXT);
CREATE TABLE IF NOT EXISTS research(q TEXT PRIMARY KEY, ts REAL, depth TEXT, answer TEXT);
"""


def query(sql, args=()):
    with closing(sqlite3.connect(DB, timeout=5)) as db, db:
        return db.execute(sql, args).fetchall()


with closing(sqlite3.connect(DB)) as _db:
    _db.executescript(SCHEMA)


def remember(text):
    text = str(text).strip()
    mine = words(text)
    for rowid, old in query("SELECT rowid, text FROM facts ORDER BY rowid DESC LIMIT 200"):
        theirs = words(old)
        if old == text or (mine and theirs and len(mine & theirs) / len(mine | theirs) >= 0.7):
            query("DELETE FROM facts WHERE rowid = ?", (rowid,))
    query("INSERT INTO facts(text, created) VALUES(?, ?)", (text, time.time()))


def forget(text):
    mine = words(text)
    gone = 0
    for rowid, old in query("SELECT rowid, text FROM facts"):
        theirs = words(old)
        if text.lower() in old.lower() or (mine and theirs and len(mine & theirs) / len(mine | theirs) >= 0.5):
            query("DELETE FROM facts WHERE rowid = ?", (rowid,))
            gone += 1
    return gone


def recall(text, limit=5):
    words = " OR ".join(f'"{w}"' for w in text.replace('"', " ").split())
    if not words:
        return []
    return [r[0] for r in query("SELECT text FROM facts WHERE facts MATCH ? ORDER BY rank LIMIT ?", (words, limit))]


def log_action(tool, args, ok, ms):
    safe = {k: v for k, v in args.items() if k not in ("content", "text", "body")}
    query("INSERT INTO actions(ts, tool, args, ok, ms) VALUES(?,?,?,?,?)", (time.time(), tool, json.dumps(safe), ok, ms))


def get(key):
    rows = query("SELECT v FROM kv WHERE k = ?", (key,))
    return rows[0][0] if rows else None


def put(key, value):
    query("INSERT OR REPLACE INTO kv VALUES(?, ?)", (key, value))


def log_turn(kind, text):
    text = str(text).strip()
    if not text:
        return
    query("INSERT INTO turns(ts, kind, text) VALUES(?,?,?)", (time.time(), kind, text[:500]))
    query("DELETE FROM turns WHERE id <= (SELECT MAX(id) FROM turns) - 500")


def recent_turns(kinds, limit, max_age):
    marks = ",".join("?" * len(kinds))
    rows = query(f"SELECT kind, text FROM turns WHERE kind IN ({marks}) AND ts > ? ORDER BY id DESC LIMIT ?",
                 (*kinds, time.time() - max_age, limit))
    return rows[::-1]


def latest_facts(limit=10):
    return [r[0] for r in query("SELECT text FROM facts ORDER BY rowid DESC LIMIT ?", (limit,))]


STOP = {"the", "and", "for", "with", "then", "that", "this", "please", "can", "you", "open", "from", "into", "now", "just", "again"}
FAIL_REASONS = ("gave_up", "max_steps", "timeout")
SECRET_KEYS = ("content", "text", "body", "password", "token")
KEEP_DAYS = getattr(config, "MEMORY_KEEP_DAYS", 90)
active_task = 0


def words(text):
    return {w for w in re.findall(r"[a-z0-9]+", str(text).lower()) if len(w) > 2 and w not in STOP}


def task_begin(task, hint=None):
    global active_task
    now = time.time()
    query("DELETE FROM steps WHERE ts < ?", (now - KEEP_DAYS * 86400,))
    with closing(sqlite3.connect(DB, timeout=5)) as db, db:
        cur = db.execute("INSERT INTO tasks(ts, task, hint) VALUES(?,?,?)", (now, task[:500], hint))
        db.execute("INSERT INTO task_index(task, task_id) VALUES(?,?)", (task[:500], cur.lastrowid))
    active_task = cur.lastrowid
    return active_task


def task_end(task_id, ok, reason, steps=0, secs=0.0, tokens=0, result="", tier=0):
    global active_task
    query("UPDATE tasks SET tier=?, ok=?, reason=?, steps=?, secs=?, tokens=?, result=? WHERE id=?",
          (tier, int(bool(ok)), reason, steps, round(secs, 1), tokens, str(result)[:300], task_id))
    if active_task == task_id:
        active_task = 0


def task_record(task, tier, ok, reason, result=""):
    task_id = task_begin(task)
    task_end(task_id, ok, reason, 1, 0.0, 0, result, tier)
    return task_id


def clean_args(args):
    out = {}
    for k, v in (args or {}).items():
        out[k] = f"<{len(str(v))} chars>" if k in SECRET_KEYS else (v if isinstance(v, (int, float, bool)) else str(v)[:80])
    return out


def log_step(task_id, tier, tool, args, ok, ms, result=""):
    task_id = task_id or active_task
    query("INSERT INTO steps(task_id, ts, tier, tool, args, ok, ms, result) VALUES(?,?,?,?,?,?,?,?)",
          (task_id, time.time(), tier, tool, json.dumps(clean_args(args)), int(bool(ok)), int(ms), str(result)[:200]))


def similar_tasks(task, limit=5, min_sim=0.5, max_age=60 * 86400):
    ws = words(task)
    if not ws:
        return []
    match = " OR ".join(f'"{w}"' for w in sorted(ws))
    ids = [r[0] for r in query("SELECT task_id FROM task_index WHERE task_index MATCH ? ORDER BY rank LIMIT 40", (match,))]
    if not ids:
        return []
    marks = ",".join("?" * len(ids))
    rows = query(f"SELECT id, task, tier, ok, reason, steps, result, ts FROM tasks "
                 f"WHERE id IN ({marks}) AND ok IS NOT NULL AND (tier >= 1 OR reason != 'tier0') AND ts > ?", (*ids, time.time() - max_age))
    out = []
    for r in rows:
        rw = words(r[1])
        sim = len(ws & rw) / len(ws | rw)
        if sim >= min_sim:
            out.append({"id": r[0], "task": r[1], "tier": r[2], "ok": r[3], "reason": r[4], "steps": r[5],
                        "result": r[6] or "", "ts": r[7], "sim": sim})
    out.sort(key=lambda d: (-d["sim"], -d["ts"]))
    return out[:limit]


def history_for(task):
    rows = similar_tasks(task)
    won = [r["tier"] for r in rows if r["ok"]]
    lost = [r["tier"] for r in rows if not r["ok"] and r["reason"] in FAIL_REASONS]
    return {"won": min(won) if won else None, "lost": max(lost) if lost else None}


def tier3_usage(since):
    row = query("SELECT COUNT(*), MAX(ts) FROM tasks WHERE tier = 3 AND ts > ?", (since,))[0]
    return row[0], row[1]


def fmt_step(tool, args):
    try:
        data = json.loads(args)
    except Exception:
        data = {}
    for key in ("name", "app", "title", "url", "keys", "direction"):
        if key in data:
            return f"{tool}({str(data[key])[:30]})"
    first = str(next(iter(data.values()), ""))
    return f"{tool}({first[:30]})" if first and not first.startswith("<") else tool


def step_summary(task_id, limit=8):
    rows = query("SELECT tool, args FROM steps WHERE task_id = ? AND ok = 1 AND tool NOT IN ('read_screen', 'finish') "
                 "ORDER BY id LIMIT ?", (task_id, limit))
    return " > ".join(fmt_step(t, a) for t, a in rows)


def lessons(task):
    rows = similar_tasks(task, limit=4)
    lines = []
    won = next((r for r in rows if r["ok"]), None)
    if won:
        seq = step_summary(won["id"])
        lines.append(f"A similar task ('{won['task'][:80]}') worked at tier {won['tier']} in {won['steps']} steps"
                     + (f": {seq}" if seq else "") + ".")
    for r in [r for r in rows if not r["ok"] and r["reason"] in FAIL_REASONS][:2]:
        lines.append(f"A similar task ('{r['task'][:80]}') failed ({r['reason']}): {r['result'][:100]}. Try another way.")
    if not lines:
        return ""
    return "LESSONS FROM EARLIER RUNS:\n" + "\n".join(f"- {line}" for line in lines) + "\n\n"


def brief(task, max_age=None):
    max_age = max_age or getattr(config, "CONTEXT_MAX_AGE", 6 * 3600)
    out = ""
    facts = latest_facts(8)
    if facts:
        out += "KNOWN FACTS ABOUT THE USER:\n" + "\n".join(f"- {f}" for f in facts) + "\n\n"
    rows = recent_turns(("task",), 6, max_age)
    if rows:
        out += ("EARLIER TASKS (oldest first; use them for references like 'it', 'that', 'again'; do not redo them):\n"
                + "\n".join(f"- {t}" for _, t in rows) + "\n\n")
    return out + lessons(task)


import hashlib
import threading

_recent = {}
_recent_lock = threading.Lock()


def sig(tool, args):
    return tool + ":" + hashlib.sha1(json.dumps(args, sort_keys=True, default=str).encode()).hexdigest()[:16]


def claim(key, window):
    now = time.time()
    with _recent_lock:
        for k in [k for k, v in _recent.items() if now - v["ts"] > 120]:
            del _recent[k]
        prior = _recent.get(key)
        if prior and now - prior["ts"] < window:
            return {"age": round(now - prior["ts"], 1), "out": prior["out"], "pending": prior["pending"]}
        _recent[key] = {"ts": now, "out": "", "pending": True}
    return None


def settle(key, ok, out=""):
    with _recent_lock:
        if not ok:
            _recent.pop(key, None)
        elif key in _recent:
            _recent[key].update(ts=time.time(), out=str(out)[:150], pending=False)


def norm(text):
    return words(re.sub(r"\b(please|ultron|hey|can you|could you)\b", " ", str(text).lower()))


def similar(a, b, floor=0.8):
    x, y = norm(a), norm(b)
    return bool(x and y) and len(x & y) / len(x | y) >= floor


def alias_get(key):
    rows = query("SELECT v FROM aliases WHERE k = ?", (str(key).lower().strip(),))
    if rows:
        query("UPDATE aliases SET uses = uses + 1 WHERE k = ?", (str(key).lower().strip(),))
    return rows[0][0] if rows else None


def alias_put(key, value, kind="path"):
    query("INSERT OR REPLACE INTO aliases(k, kind, v, ts, uses) VALUES(?,?,?,?,0)",
          (str(key).lower().strip(), kind, str(value), time.time()))


def add_summary(text):
    text = str(text).strip()
    if not text:
        return
    query("INSERT INTO summaries(ts, text) VALUES(?,?)", (time.time(), text[:700]))
    query("DELETE FROM summaries WHERE id <= (SELECT MAX(id) FROM summaries) - ?", (getattr(config, "SUMMARY_KEEP", 40),))


def recent_summaries(limit=3, max_age=14 * 86400):
    rows = query("SELECT ts, text FROM summaries WHERE ts > ? ORDER BY id DESC LIMIT ?", (time.time() - max_age, limit))
    return rows[::-1]


def research_get(question, max_age):
    rows = query("SELECT ts, answer FROM research WHERE q = ?", (str(question).lower().strip(),))
    return rows[0][1] if rows and time.time() - rows[0][0] < max_age else None


def research_put(question, depth, answer):
    query("INSERT OR REPLACE INTO research VALUES(?,?,?,?)", (str(question).lower().strip(), time.time(), depth, answer[:6000]))


def search_all(text, limit=5):
    out = []
    out += [f"fact: {f}" for f in recall(text, limit)]
    like = f"%{text.strip()}%"
    out += [f"earlier ({time.strftime('%d %b', time.localtime(ts))}): {t[:160]}" for ts, t in
            query("SELECT ts, text FROM summaries WHERE text LIKE ? ORDER BY id DESC LIMIT ?", (like, limit))]
    out += [f"you asked: {t[:140]}" for (t,) in
            query("SELECT text FROM turns WHERE kind = 'user' AND text LIKE ? ORDER BY id DESC LIMIT ?", (like, limit))]
    out += [f"task: {t['task'][:100]} -> {t['result'][:80]}" for t in similar_tasks(text, limit=limit, min_sim=0.2)]
    return out[:limit * 3]
