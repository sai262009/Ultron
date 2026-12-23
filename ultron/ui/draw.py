"""Transparent click-through layer Ultron can draw on: lines, arrows, shapes, scribbles, text."""
import ctypes
import math
import re
import time
import tkinter as tk

KEY = "#010101"
DEFAULT = "#ff4d6d"
MAX_ITEMS = 250


THEMES = {
    "dark": {"bg": "#0c0c0f", "fg": "#ffffff", "border": "#2b2b33"},
    "light": {"bg": "#ffffff", "fg": "#0c0c0f", "border": "#d9d9df"},
}


def round_corners(win):
    """Windows 11 rounds the window itself (ignored on older Windows)."""
    try:
        from ultron.desktop.win32_utils import top_level_hwnd
        hwnd = top_level_hwnd(win.winfo_id())
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4)
    except Exception:
        pass


class Bubble:
    """A clean floating text card: fades and slides in, types itself out word by word, fades out."""
    FADE_IN, FADE_OUT, MAX_ALPHA = 0.38, 0.45, 0.95

    def __init__(self, root, sw, sh, click_through, cmd, cx, cy):
        theme = THEMES.get(str(cmd.get("style", "dark")).lower(), THEMES["dark"])
        fg = cmd.get("color") or theme["fg"]
        size = max(10, int(float(cmd.get("size", 22))))
        self.text = str(cmd.get("text", "")).strip()
        self.key = cmd.get("id")
        self.expire = None
        self.closing = False
        self.t_close = 0.0
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.configure(bg=theme["border"])
        self.win.attributes("-topmost", True, "-alpha", 0.0)
        frame = tk.Frame(self.win, bg=theme["bg"])
        frame.pack(fill="both", expand=True, padx=1, pady=1)
        self.lbl = tk.Label(frame, text=self.text, font=("Segoe UI Semibold", size), fg=fg, bg=theme["bg"],
                            wraplength=int(sw * float(cmd.get("width", 42)) / 100), justify="left", anchor="w",
                            padx=int(size * 1.2), pady=int(size * 0.75))
        self.lbl.pack(fill="both", expand=True)
        self.win.update_idletasks()
        w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        self.x = int(min(max(cx - w / 2, 12), sw - w - 12))
        self.y = int(min(max(cy - h / 2, 12), sh - h - 12))
        self.win.geometry(f"{w}x{h}+{self.x}+{self.y + 14}")
        self.lbl.config(text="")
        click_through(self.win)
        round_corners(self.win)
        self.words = re.findall(r"\S+\s*", self.text)
        self.shown = -1
        self.last = (None, None)
        self.t0 = time.time()

    def close(self):
        if not self.closing:
            self.closing, self.t_close = True, time.time()

    def tick(self, now):
        """Returns True when finished and destroyed."""
        if self.closing:
            k = min((now - self.t_close) / self.FADE_OUT, 1.0)
            alpha, off = self.MAX_ALPHA * (1 - k), int(-10 * k)
            if k >= 1.0:
                try:
                    self.win.destroy()
                except Exception:
                    pass
                return True
        else:
            k = min((now - self.t0) / self.FADE_IN, 1.0)
            e = 1 - (1 - k) ** 3
            alpha, off = self.MAX_ALPHA * e, int((1 - e) * 14)
            if self.expire and now > self.expire:
                self.close()
        total = min(1.5, 0.07 * len(self.words))
        n = len(self.words) if total <= 0 else int(len(self.words) * min(max((now - self.t0 - 0.15) / total, 0.0), 1.0))
        if n != self.shown and not self.closing:
            self.shown = n
            self.lbl.config(text="".join(self.words[:n]))
        state = (round(alpha, 3), off)
        if state != self.last:
            self.last = state
            self.win.attributes("-alpha", max(alpha, 0.0))
            self.win.geometry(f"+{self.x}+{self.y + off}")
        return False


class Scribble:
    def __init__(self, root, sw, sh, click_through):
        self.sw, self.sh = sw, sh
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.configure(bg=KEY)
        self.win.geometry(f"{sw}x{sh}+0+0")
        self.win.attributes("-topmost", True, "-transparentcolor", KEY)
        self.c = tk.Canvas(self.win, width=sw, height=sh, bg=KEY, highlightthickness=0)
        self.c.pack()
        click_through(self.win)
        self.items = []   # {"ids": [...], "expire": t|None, "key": id|None}
        self.anims = []   # growing lines
        self.root, self.click_through = root, click_through
        self.bubbles = []

    # coordinates are percent of the screen (0-100) unless the command says "px": true
    def X(self, v, px):
        return float(v) if px else float(v) / 100.0 * self.sw

    def Y(self, v, px):
        return float(v) if px else float(v) / 100.0 * self.sh

    def colour(self, value, fallback=DEFAULT):
        try:
            value = str(value or fallback)
            self.win.winfo_rgb(value)
            return fallback if value.lower() == KEY else value
        except Exception:
            return fallback

    def add(self, ids, cmd):
        secs = cmd.get("seconds", 20)
        try:
            secs = float(secs)
        except Exception:
            secs = 20.0
        self.items.append({"ids": ids, "expire": time.time() + secs if secs > 0 else None, "key": cmd.get("id")})
        while len(self.items) > MAX_ITEMS:
            self.drop(self.items[0])

    def drop(self, item):
        for i in item["ids"]:
            self.c.delete(i)
        if item in self.items:
            self.items.remove(item)
        self.anims = [a for a in self.anims if a["id"] not in item["ids"]]

    def clear(self, key=None):
        for b in self.bubbles:
            if key is None or b.key == key:
                b.close()
        for item in list(self.items):
            if key is None or item["key"] == key:
                self.drop(item)

    def handle(self, cmd):
        kind = str(cmd.get("type", "")).lower()
        px = bool(cmd.get("px"))
        col = self.colour(cmd.get("color"))
        width = max(1, int(float(cmd.get("width", 4)))) if kind != "text" else 4
        X, Y = (lambda v: self.X(v, px)), (lambda v: self.Y(v, px))
        if kind == "clear":
            return self.clear()
        if kind == "remove":
            return self.clear(cmd.get("id"))
        if kind in ("line", "arrow"):
            x1, y1, x2, y2 = X(cmd["x1"]), Y(cmd["y1"]), X(cmd["x2"]), Y(cmd["y2"])
            opts = dict(fill=col, width=width, capstyle="round")
            if kind == "arrow":
                opts.update(arrow=tk.LAST, arrowshape=(16 + width, 20 + width, 7 + width // 2))
            i = self.c.create_line(x1, y1, x1, y1, **opts)
            self.anims.append({"id": i, "t0": time.time(), "dur": 0.25, "p": (x1, y1, x2, y2)})
            return self.add([i], cmd)
        if kind in ("polyline", "scribble", "freehand"):
            pts = [(X(p[0]), Y(p[1])) for p in cmd["points"]]
            if len(pts) < 2:
                return
            i = self.c.create_line(*[v for p in pts for v in p], fill=col, width=width, smooth=True,
                                   capstyle="round", joinstyle="round")
            return self.add([i], cmd)
        if kind in ("rect", "rectangle", "box"):
            fill = cmd.get("fill")
            i = self.c.create_rectangle(X(cmd["x1"]), Y(cmd["y1"]), X(cmd["x2"]), Y(cmd["y2"]), outline=col,
                                        width=width, fill=self.colour(fill, "") if fill else "")
            return self.add([i], cmd)
        if kind in ("circle", "ellipse", "oval"):
            cx, cy = X(cmd["x"]), Y(cmd["y"])
            rx, ry = float(cmd.get("rx", cmd.get("r", 5))), float(cmd.get("ry", cmd.get("r", 5)))
            if not px:
                rx, ry = rx / 100 * self.sw, ry / 100 * self.sw
            fill = cmd.get("fill")
            i = self.c.create_oval(cx - rx, cy - ry, cx + rx, cy + ry, outline=col, width=width,
                                   fill=self.colour(fill, "") if fill else "")
            return self.add([i], cmd)
        if kind == "text" and str(cmd.get("style", "dark")).lower() != "label":
            if cmd.get("id"):
                self.clear(cmd["id"])
            try:
                secs = float(cmd.get("seconds", 20))
            except Exception:
                secs = 20.0
            b = Bubble(self.root, self.sw, self.sh, self.click_through, cmd,
                       self.X(cmd.get("x", 50), px), self.Y(cmd.get("y", 18), px))
            b.expire = time.time() + secs if secs > 0 else None
            self.bubbles.append(b)
            for old in self.bubbles[:-6]:
                old.close()
            return
        if kind == "text":
            size = int(float(cmd.get("size", 24)))
            wrap = int(self.sw * float(cmd.get("width", 40)) / 100)
            x, y = X(cmd.get("x", 50)), Y(cmd.get("y", 50))
            anchor = cmd.get("anchor", "center")
            t = self.c.create_text(x, y, text=str(cmd.get("text", "")), fill=col, anchor=anchor,
                                   font=("Segoe UI", size, "bold"), width=wrap, justify="center")
            bx = self.c.bbox(t)
            ids = [t]
            if bx and cmd.get("box", True):
                r = self.c.create_rectangle(bx[0] - 14, bx[1] - 8, bx[2] + 14, bx[3] + 8, fill="#14141c", outline=col, width=2)
                self.c.tag_lower(r, t)
                ids.insert(0, r)
            return self.add(ids, cmd)

    def tick(self):
        now = time.time()
        for b in list(self.bubbles):
            if b.tick(now):
                self.bubbles.remove(b)
        for a in list(self.anims):
            k = min((now - a["t0"]) / a["dur"], 1.0)
            k = 1 - (1 - k) ** 3
            x1, y1, x2, y2 = a["p"]
            try:
                self.c.coords(a["id"], x1, y1, x1 + (x2 - x1) * k, y1 + (y2 - y1) * k)
            except Exception:
                pass
            if now - a["t0"] >= a["dur"]:
                self.anims.remove(a)
        for item in list(self.items):
            if item["expire"] and now > item["expire"]:
                self.drop(item)


def star(cx, cy, r, aspect):
    pts = []
    for k in range(11):
        rad = r if k % 2 == 0 else r * 0.4
        a = -math.pi / 2 + k * math.pi / 5
        pts.append([cx + math.cos(a) * rad * aspect, cy + math.sin(a) * rad])
    return pts
