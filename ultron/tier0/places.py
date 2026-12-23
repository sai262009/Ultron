import os
import re
import urllib.parse
from pathlib import Path

from ultron import config
from ultron import memory

SITE_SEARCH = {
    "youtube": "https://www.youtube.com/results?search_query={q}",
    "google": "https://www.google.com/search?q={q}",
    "bing": "https://www.bing.com/search?q={q}",
    "duckduckgo": "https://duckduckgo.com/?q={q}",
    "images": "https://www.google.com/search?tbm=isch&q={q}",
    "maps": "https://www.google.com/maps/search/{q}",
    "amazon": "https://www.{amazon}/s?k={q}",
    "flipkart": "https://www.flipkart.com/search?q={q}",
    "ebay": "https://www.ebay.com/sch/i.html?_nkw={q}",
    "wikipedia": "https://en.wikipedia.org/w/index.php?search={q}",
    "github": "https://github.com/search?q={q}",
    "stackoverflow": "https://stackoverflow.com/search?q={q}",
    "reddit": "https://www.reddit.com/search/?q={q}",
    "x": "https://x.com/search?q={q}",
    "linkedin": "https://www.linkedin.com/search/results/all/?keywords={q}",
    "spotify": "https://open.spotify.com/search/{q}",
    "imdb": "https://www.imdb.com/find/?q={q}",
    "netflix": "https://www.netflix.com/search?q={q}",
    "pinterest": "https://www.pinterest.com/search/pins/?q={q}",
    "playstore": "https://play.google.com/store/search?q={q}&c=apps",
    "gmail": "https://mail.google.com/mail/u/0/#search/{q}",
    "drive": "https://drive.google.com/drive/search?q={q}",
    "twitch": "https://www.twitch.tv/search?term={q}",
    "translate": "https://translate.google.com/?sl=auto&text={q}&op=translate",
    "news": "https://news.google.com/search?q={q}",
    "scholar": "https://scholar.google.com/scholar?q={q}",
}
SITE_HOME = {"youtube": "https://www.youtube.com", "gmail": "https://mail.google.com", "github": "https://github.com",
             "google": "https://www.google.com", "maps": "https://www.google.com/maps", "drive": "https://drive.google.com",
             "reddit": "https://www.reddit.com", "x": "https://x.com", "netflix": "https://www.netflix.com",
             "spotify": "https://open.spotify.com", "amazon": "https://www.{amazon}", "wikipedia": "https://www.wikipedia.org",
             "linkedin": "https://www.linkedin.com", "flipkart": "https://www.flipkart.com", "twitch": "https://www.twitch.tv"}
SITE_ALIASES = {"yt": "youtube", "you tube": "youtube", "google maps": "maps", "gmaps": "maps", "stack overflow": "stackoverflow",
                "twitter": "x", "play store": "playstore", "google play": "playstore", "wiki": "wikipedia", "google images": "images",
                "google drive": "drive", "google translate": "translate", "google news": "news", "google scholar": "scholar",
                "prime": "amazon", "amazon prime": "amazon", "gmail": "gmail", "email": "gmail", "mail": "gmail"}
SITE_NAMES = sorted(set(SITE_SEARCH) | set(SITE_ALIASES), key=len, reverse=True)
SITES_RE = "|".join(re.escape(n) for n in SITE_NAMES)

FOLDER_WORDS = {"movies": "videos", "movie": "videos", "videos": "videos", "video": "videos", "films": "videos",
                "downloads": "downloads", "download": "downloads", "documents": "documents", "docs": "documents",
                "pictures": "pictures", "photos": "pictures", "images": "pictures", "music": "music", "songs": "music",
                "desktop": "desktop", "home": "home"}
AMBIGUOUS = {"photos", "images", "songs", "home", "docs", "film", "films"}
FOLDER_RE = "|".join(sorted((w for w in FOLDER_WORDS if w not in AMBIGUOUS), key=len, reverse=True))
KNOWN_IDS = {
    "videos": "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}", "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
    "documents": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}", "pictures": "{33E28130-4E1E-4676-835A-98395C3BC3BB}",
    "music": "{4BD8D571-6D19-48D3-BE97-422220080E43}", "desktop": "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}",
}
STRIP = re.compile(r"\b(the|my|our|folder|directory|dir|drive|called|named|in|on|of|please)\b", re.I)


def site_key(name):
    key = re.sub(r"\s+(website|site|app)$", "", str(name).lower().strip())
    key = SITE_ALIASES.get(key, key)
    return key if key in SITE_SEARCH else None


def site_url(site, query=""):
    key = site_key(site)
    if not key:
        return None
    if not str(query).strip():
        return (SITE_HOME.get(key) or SITE_SEARCH[key].split("?")[0].split("{")[0]).replace("{amazon}", amazon())
    return SITE_SEARCH[key].replace("{amazon}", amazon()).replace("{q}", urllib.parse.quote_plus(str(query).strip()))


def amazon():
    return config.AMAZON_DOMAIN


def known_folder(key):
    home = Path.home()
    if key == "home":
        return home
    if os.name == "nt" and key in KNOWN_IDS:
        try:
            import ctypes
            import uuid
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

            u = uuid.UUID(KNOWN_IDS[key])
            guid = GUID(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))
            out = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)) == 0:
                path = Path(out.value)
                ctypes.windll.ole32.CoTaskMemFree(out)
                if path.exists():
                    return path
        except Exception:
            pass
    fallback = home / key.capitalize()
    return fallback if fallback.exists() else None


def known_folders():
    found = {k: known_folder(k) for k in list(KNOWN_IDS) + ["home"]}
    return {k: v for k, v in found.items() if v}


def allowed_roots():
    roots = list(config.FILE_ROOTS) + list(known_folders().values()) + [config.WORKSPACE.resolve()]
    out = []
    for r in roots:
        r = Path(r).resolve()
        if r not in out:
            out.append(r)
    return out


def inside(path):
    return True


def child_named(base, name, depth=2):
    want = name.lower()
    try:
        level = [base]
        for _ in range(depth):
            nxt = []
            for d in level:
                for c in d.iterdir():
                    if c.is_dir() and not c.name.startswith("."):
                        if c.name.lower() == want:
                            return c
                        nxt.append(c)
            level = nxt[:200]
    except OSError:
        return None
    return None


def drives():
    if os.name != "nt":
        return []
    return [Path(f"{c}:\\") for c in "CDEFGHIJKLMNOPQRSTUVWXYZ" if Path(f"{c}:\\").exists()]


def resolve_place(name):
    raw = str(name).strip().strip('"')
    if not raw:
        return None
    learned = memory.alias_get(raw)
    if learned and Path(learned).exists():
        return Path(learned)
    p = Path(raw).expanduser()
    if p.is_absolute():
        return p if p.exists() else None
    drive = re.fullmatch(r"(?:drive )?([a-z])(?: drive|:\\?)?", raw.lower())
    if drive and os.name == "nt" and Path(f"{drive.group(1).upper()}:\\").exists():
        return Path(f"{drive.group(1).upper()}:\\")
    word = STRIP.sub(" ", raw).strip().lower()
    word = re.sub(r"\s+", " ", word)
    if not word:
        return None
    roots = [Path.home()] + [r for r in config.FILE_ROOTS if r != Path.home()]
    for base in roots:
        hit = (base / raw)
        if hit.exists():
            return hit
        hit = child_named(base, word, 1)
        if hit:
            return hit
    mapped = FOLDER_WORDS.get(word)
    if mapped:
        folder = known_folder(mapped)
        if folder:
            memory.alias_put(word, folder)
            return folder
    for base in roots:
        hit = child_named(base, word, 2)
        if hit:
            memory.alias_put(word, hit)
            return hit
    for d in drives():
        hit = child_named(d, word, 1)
        if hit:
            return hit
    return None
