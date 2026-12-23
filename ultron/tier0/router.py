import re

from ultron.tier0 import places
from ultron.tier0 import tools

APP = r"(?: (?:in|on|using|with) (?:the |my )?(?:google |microsoft )?(chrome|edge|firefox|brave|opera|vivaldi|browser))?"
SITE = r"((?:https?://)?[\w-]+(?:\.[\w-]+)*\.(?:com|org|net|in|io|ai|dev|co|edu|gov)(?:/\S*)?)"
VERBS = r"(?:search|look up|lookup|find|google|watch|play|show me|check)"
SITE_PREP = r"(?: (?:on|in|at|from|using|inside) (?:the )?(" + places.SITES_RE + r")(?: (?:website|site|app))?)"
FOLDER_VERBS = r"(?:see|show me|show|list|look (?:in|at|inside|into)|what(?:'s| is) in|what(?:'s| is) inside|check|browse|view|peek in(?:to)?|explore)"
COMPOUND = re.compile(r"\b(?:and|then|after that|afterwards)\b (?:open|click|play|watch|download|select|go|tell|read|summari[sz]e|add|save|"
                      r"send|compare|buy|fill|log ?in|sign ?in|write|copy)\b", re.I)
APP_LIKE = {"spotify", "netflix", "twitch", "gmail", "x", "linkedin"}
WORDS = {"a bit": 2, "a little": 2, "a little bit": 2, "slightly": 2, "a lot": 8, "far": 8}
TAIL = r"(?: icon| button| app| window)?(?: on (?:my |the )?(?:screen|taskbar|desktop))?"
RULES = [
    (r"(?:draw|put|make|show)(?: me)? (?:a |an |the )?(?:(?:big|small|red|green|blue|yellow|bright) )*(arrow|circle|ring|box)(?: (?:around|at|on|to|towards?|over|pointing (?:at|to)))+ (?:the )?(.+?)" + TAIL, "point_at", {"shape": 1, "target": 2}),
    (r"point (?:at|to|towards?) (?:the )?(.+?)" + TAIL, "point_at", {"target": 1, "shape": "arrow"}),
    (r"(?:highlight|circle) (?:the )?(.+?)" + TAIL, "point_at", {"target": 1, "shape": "both"}),
    (r"where(?:'s| is) (?:the )?(.+?)" + TAIL, "point_at", {"target": 1, "shape": "both"}),
    (r"(?:show|go to|switch to|focus(?: on)?) (?:the )?desktop", "show_desktop", {}),
    (r"(?:what(?:'s| is)(?: on)?|what do you see on|(?:can you )?(?:see|look at|read|scan|describe|show me)) (?:my |the |this )?(?:entire |whole |full |all )?(?:of )?(?:my )?screens?(?: for me)?", "see_screen", {}),
    (r"what (?:do you|can you) see", "see_screen", {}),
    (r"(?:refresh|reload)(?: (?:the |this )?(?:current )?(?:page|tab|window))?" + APP, "refresh_tab", {"app": 1}),
    (r"(?:refresh|reload) (?:the )?(.+?) (?:tab|page|window)" + APP, "refresh_tab", {"target": 1, "app": 2}),
    (r"(?:switch to|go to|focus(?: on)?|select) (?:the )?(.+?) tab" + APP, "select_tab", {"target": 1, "app": 2}),
    (r"(?:open|go to|visit) (?:this |that |the )?(?:link|url)", "open_url", {}),
    (r"(?:open|go to|visit) " + SITE + APP, "open_site", {"text": 1, "app": 2}),
    (VERBS + r"(?: for)? (.+?)" + SITE_PREP + APP, "site_find", {"query": 1, "site": 2, "app": 3}),
    (r"(?:search|look up|find|check) (" + places.SITES_RE + r")(?: for)? (.+?)" + APP, "site_find", {"site": 1, "query": 2, "app": 3}),
    (r"(?:open|go to|visit|launch) (?:the )?(" + places.SITES_RE + r")(?: website| site)?" + APP, "site_home", {"site": 1, "app": 2}),
    (r"(?:search|google)(?: for)? (.+?)" + r" (?:in|on|using) (?:the |my )?(?:google |microsoft )?(chrome|edge|firefox|brave|opera|vivaldi|browser)", "web_find", {"query": 1, "app": 2}),
    (r"(?:search|google)(?: (?:in|on|using) (?:the |my )?(?:google |microsoft )?(chrome|edge|firefox|brave|opera|vivaldi|browser))? for (.+)", "web_find", {"app": 1, "query": 2}),
    (r"(?:search|google)(?: for)? (.+)", "web_find", {"query": 1}),
    (r"open (?:the |my )?(?:folder|file) (.+)", "open_path", {"path": 1}),
    (r"open (?:the |my )?(.+?) (?:folder|directory|drive)", "open_path", {"path": 1}),
    (FOLDER_VERBS + r" (?:the |my |what(?:'s| is) in )?(.+?) (?:folder|directory|drive)", "look_in", {"place_name": 1}),
    (FOLDER_VERBS + r" (?:in |inside |into )?(?:the |my )?(" + places.FOLDER_RE + r")", "look_in", {"place_name": 1}),
    (r"(?:open|launch|start) (?:the |my )?(" + places.FOLDER_RE + r")", "open_path", {"path": 1}),
    (r"(?:open|launch|start) (?:the )?(.+?)(?: browser| app| application)?", "open_app", {"name": 1}),
    (r"(?:switch to|focus(?: on)?) (.+)", "focus_window", {"title": 1}),
    (r"(minimize|maximize|restore|close)(?: (?:the |this )?window)?", "window_action", {"action": 1}),
    (r"double[ -]click (?:on )?(.+)", "click", {"name": 1, "double": True}),
    (r"click (?:on )?(.+)", "click", {"name": 1}),
    (r"scroll (up|down)(?: (?:by )?(a bit|a little bit|a little|slightly|a lot|far|\d+))?(?: times)?", "scroll", {"direction": 1, "amount": 2}),
    (r"type (.+)", "type_text", {"text": 1}),
    (r"press (.+)", "press_keys", {"keys": 1}),
    (r"(?:set|turn|put|change)(?: the)?(?: system)? volume(?: to)? (\d+)%?", "set_volume", {"level": 1}),
    (r"volume (up|down)", "media", {"action": "volume_{1}"}),
    (r"(?:un)?mute", "media", {"action": "mute"}),
    (r"(?:play|pause|resume)(?: music| video)?", "media", {"action": "play_pause"}),
    (r"(next|previous) (?:track|song)", "media", {"action": 1}),
    (r"(?:take a )?screenshot", "screenshot", {}),
    (r"what(?:'s| is)?(?: the)? time(?: is it)?", "get_time", {}),
    (r"add (?:a )?(?:todo|to-do|task) (.+)", "add_todo", {"text": 1}),
    (r"(?:list|show)(?: my)? (?:todos|to-dos|tasks)", "list_todos", {}),
    (r"(?:complete|finish) (?:todo|task) (\d+)", "complete_todo", {"number": 1}),
    (r"(?:set a )?timer (?:for )?(\d+) min(?:ute)?s?", "set_timer", {"minutes": 1}),
    (r"remember (?:that )?(.+)", "remember", {"fact": 1}),
    (r"forget (?:that )?(.+)", "forget", {"fact": 1}),
    (r"what do you (?:remember|know) about (.+)", "search_memory", {"query": 1}),
    (r"list (?:the )?files(?: in (.+))?", "list_dir", {"path": 1}),
    (r"find (?:the )?file (.+)", "find_files", {"name": 1}),
    (r"(?:create|make) (?:a )?folder (.+)", "make_folder", {"path": 1}),
    (r"delete (?:the )?(?:file |folder )?(.+)", "delete_path", {"path": 1}),
]
NUMBERS = {"amount", "number", "minutes", "level"}
LOWER = ("direction", "action", "app", "shape")
KEYS = {"enter": "{Enter}", "escape": "{Esc}", "tab": "{Tab}", "control": "{Ctrl}", "ctrl": "{Ctrl}",
        "alt": "{Alt}", "shift": "{Shift}", "delete": "{Del}", "backspace": "{Back}"}
FILLER = re.compile(r"^(?:(?:hey |ok )?ultron[, ]+)?(?:(?:can|could) you )?(?:please )?|(?: please)?[.!?]*$", re.I)


def adapt(name, args):
    app = args.get("app", "")
    extra = {"app": app} if app else {}
    if name == "open_site":
        url = args["text"]
        if tools.enabled("open_url"):
            return ["open_url", {"url": url, **extra}]
        return ["go_to", {"text": url, **extra}]
    if name == "site_home":
        url = places.site_url(args["site"])
        return ["open_url", {"url": url, **extra}] if tools.enabled("open_url") else ["go_to", {"text": url, **extra}]
    if name == "site_find":
        if tools.enabled("search_site"):
            return ["search_site", {"site": args["site"], "query": args["query"], **extra}]
        return ["go_to", {"text": places.site_url(args["site"], args["query"]), **extra}]
    if name == "web_find":
        if tools.enabled("web_search"):
            return ["web_search", {"query": args["query"], **extra}]
        return ["go_to", {"text": args["query"], **extra}]
    return [name, args]


def one(text):
    for pattern, name, spec in RULES:
        if not tools.enabled(name) and name not in ("open_site", "site_home", "site_find", "web_find"):
            continue
        m = re.fullmatch(pattern, text, re.I)
        if not m:
            continue
        args = {}
        for key, value in spec.items():
            if value is True:
                args[key] = True
            elif isinstance(value, str):
                args[key] = value.format(None, *(g.lower() for g in m.groups()))
            elif m.group(value) is not None:
                raw = m.group(value)
                if key == "amount":
                    raw = str(WORDS.get(raw.lower(), raw))
                args[key] = int(raw) if key in NUMBERS else raw.lower() if key in LOWER else raw
        if name == "press_keys":
            args["keys"] = "".join(KEYS.get(w, w) for w in re.split(r"[ +]+", args["keys"].lower()))
        if name in ("site_find", "site_home") and not places.site_key(args.get("site", "")):
            continue
        if name == "site_home" and places.site_key(args["site"]) in APP_LIKE and not re.search(r"\b(?:website|site)\b", text, re.I):
            continue
        if name in ("site_find", "web_find") and COMPOUND.search(args.get("query", "")):
            return None
        out = adapt(name, args)
        return out if tools.enabled(out[0]) else None
    return None


SPLIT = re.compile(r",? (?:and )?then |,? and (?=(?:open|launch|start|go to|switch to|focus|click|press|search|scroll|close|minimize|maximize|refresh|reload)\b)", re.I)


VAGUE = re.compile(r"\b(first|second|third|top|best|latest|next|result|results|link|video|one|it|that|this)\b", re.I)


def route(text):
    cleaned = FILLER.sub("", text.strip())
    if re.match(r"(?:type|remember|forget) ", cleaned, re.I):
        parts = [cleaned]
    else:
        parts = [FILLER.sub("", p.strip()) for p in SPLIT.split(text.strip())]
    calls = [one(p) for p in parts]
    if not calls or not all(calls):
        return []
    for name, args in calls[1:]:
        if name in ("open_app", "focus_window") and VAGUE.search(str(args.get("name") or args.get("title") or "")):
            return []
    return calls
