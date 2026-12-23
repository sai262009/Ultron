import math
import queue
import threading
import time
import tkinter as tk

from ultron import console
from ultron import config
from ultron.ui import pill as proc
from ultron.desktop.win32_utils import top_level_hwnd, user32

events = queue.Queue()
_level = 0.0
KEY = "#010101"


def log(text):
    events.put(("log", str(text)[:160]))
    if config.ULTRON_OVERLAY:
        proc.log(text)


def move(x, y):
    if not config.OVERLAY_ENABLED:
        return
    done = threading.Event()
    events.put(("move", (x, y, done)))
    done.wait(3)


def draw(cmd):
    """Draw on the screen. cmd is a dict, coordinates are percent (0-100) of the screen."""
    if config.OVERLAY_ENABLED and isinstance(cmd, dict):
        events.put(("draw", cmd))


def glow(on):
    events.put(("glow", bool(on)))
    if config.ULTRON_OVERLAY:
        proc.glow(on)


def mode(m):
    events.put(("mode", m))
    if config.ULTRON_OVERLAY:
        proc.mode(m)


def level(v):
    global _level
    _level = max(_level, min(float(v), 1.0))
    if config.ULTRON_OVERLAY:
        proc.level(v)


def subtitle(who, text):
    if who != "clear":
        (console.you if who == "you" else console.ultron)(text[-160:])
    if config.ULTRON_OVERLAY:
        proc.subtitle(who, text)
    else:
        events.put(("sub", (who, text)))


def click_through(win):
    win.update_idletasks()
    hwnd = top_level_hwnd(win.winfo_id())
    style = user32.GetWindowLongW(hwnd, -20) | 0x80000 | 0x20 | 0x80 | 0x08000000
    user32.SetWindowLongW(hwnd, -20, style)
    return hwnd


def lerp_colour(a, b, k):
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


class Pill:
    W, H, BARS = 250, 62, 17
    LIFT = 110
    BG, RIM = "#14141c", "#3a3a52"
    PALETTE = [(150, 90, 255), (70, 150, 255), (70, 225, 255), (255, 95, 205)]

    def __init__(self, root, sw, sh):
        self.y = sh - self.H - self.LIFT
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.configure(bg=KEY)
        self.win.geometry(f"{self.W}x{self.H}+{(sw - self.W) // 2}+{self.y}")
        self.win.attributes("-topmost", True, "-transparentcolor", KEY)
        c = self.canvas = tk.Canvas(self.win, width=self.W, height=self.H, bg=KEY, highlightthickness=0)
        c.pack()
        H, W = self.H, self.W
        c.create_oval(1, 1, H - 1, H - 1, fill=self.RIM, outline=self.RIM)
        c.create_oval(W - H, 1, W - 1, H - 1, fill=self.RIM, outline=self.RIM)
        c.create_rectangle(H // 2, 1, W - H // 2, H - 1, fill=self.RIM, outline=self.RIM)
        c.create_rectangle(H // 2 - 1, 2, W - H // 2 + 1, H - 2, fill=self.BG, outline=self.BG)
        c.create_oval(2, 2, H - 2, H - 2, fill=self.BG, outline=self.BG)
        c.create_oval(W - H + 1, 2, W - 2, H - 2, fill=self.BG, outline=self.BG)

        self.bars = []
        left, right = H * 0.62, W - H * 0.62
        self.gap = (right - left) / self.BARS
        self.cx = [left + self.gap * (i + 0.5) for i in range(self.BARS)]
        for i in range(self.BARS):
            k = i / (self.BARS - 1) * (len(self.PALETTE) - 1)
            a = self.PALETTE[int(k)]
            b = self.PALETTE[min(int(k) + 1, len(self.PALETTE) - 1)]
            colour = lerp_colour(a, b, k - int(k))
            self.bars.append(c.create_line(0, 0, 0, 0, width=max(3, int(self.gap * 0.5)),
                                           capstyle="round", fill=colour))
        self.hwnd = click_through(self.win)
        self.win.update()
        self.hwnd = click_through(self.win)
        self.shown = None
        self.show(False)

    def show(self, on):
        if on != self.shown:
            user32.ShowWindow(top_level_hwnd(self.win.winfo_id()), 4 if on else 0)
            self.shown = on

    def draw(self, t, lvl, mode, fade):
        try:
            self.win.attributes("-alpha", max(0.05, min(fade, 1.0)))
        except Exception:
            pass
        n, mid = self.BARS, (self.BARS - 1) / 2
        sweep = mid + mid * math.sin(t * 3.0)
        for i, bar in enumerate(self.bars):
            env = math.sin(math.pi * (i + 0.5) / n)
            if mode == "speak":
                h = 5 + (4 + 28 * lvl) * env * (0.55 + 0.45 * math.sin(t * 9 + i * 0.9))
            elif mode == "work":
                h = 5 + 20 * math.exp(-((i - sweep) ** 2) / 3.5) + 3 * env
            else:
                h = 5 + (3 + 5 * math.sin(t * 2 + i * 0.5) ** 2 + 26 * lvl) * env
            h = min(h, self.H - 18)
            x, cy = self.cx[i], self.H / 2
            self.canvas.coords(bar, x, cy - h / 2, x, cy + h / 2)
        self.show(True)


def ui():
    global _level
    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True, "-alpha", 0.88)
    root.geometry("420x190+20+20")
    label = tk.Label(root, bg="#111111", fg="white", font=("Consolas", 9),
                     justify="left", anchor="nw", wraplength=400, padx=10, pady=8)
    label.pack(fill="both", expand=True)
    sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)

    scribble = None
    try:
        from ultron.ui.draw import Scribble
        scribble = Scribble(root, sw, sh, click_through)
    except Exception:
        console.exception("drawing layer could not start")

    size = config.OVERLAY_SIZE
    colour = getattr(config, "OVERLAY_CURSOR_COLOR", "#000000")
    rim = getattr(config, "OVERLAY_CURSOR_RIM", "#ffffff")
    pad = 4
    unit = size * 0.55
    shape = [(0, 0), (0, 1), (.25, .78), (.42, 1.15), (.58, 1.07), (.42, .72), (.74, .72)]
    points = [c for x, y in shape for c in (pad + x * unit, pad + y * unit)]
    cursor = tk.Toplevel(root)
    cursor.overrideredirect(True)
    cursor.attributes("-topmost", True, "-transparentcolor", KEY)
    canvas = tk.Canvas(cursor, width=size, height=size, bg=KEY, highlightthickness=0)
    canvas.pack()
    canvas.create_polygon(points, fill=rim, outline=rim, width=5, joinstyle="round")
    canvas.create_polygon(points, fill=colour, outline=colour, width=2, joinstyle="round")
    pos = [200, 300]
    cursor.geometry(f"{size}x{size}+{pos[0] - pad}+{pos[1] - pad}")

    sub = tk.Toplevel(root)
    sub.overrideredirect(True)
    sub.attributes("-topmost", True, "-alpha", 0.0)
    you_lbl = tk.Label(sub, bg="#14141c", fg="#a9afc4", font=("Segoe UI", 15, "italic"),
                       wraplength=1000, justify="center", padx=24, pady=6)
    ultron_lbl = tk.Label(sub, bg="#14141c", fg="white", font=("Segoe UI", 19, "bold"),
                        wraplength=1000, justify="center", padx=24, pady=8)
    sub_text = {"you": "", "ultron": ""}
    sub_time = [0.0]

    click_through(root)
    click_through(cursor)
    click_through(sub)

    pill = None
    try:
        pill = None if config.ULTRON_OVERLAY else Pill(root, sw, sh)
    except Exception:
        console.exception("overlay animation could not start")

    lines = []
    state = {"target": None, "on": False, "mode": "listen", "fade": 0.0, "lvl": 0.0, "last": 0.0, "seen": 0.0, "vis": None}
    sub_bottom = sh - Pill.H - Pill.LIFT - 16

    def show_subs():
        you_lbl.pack_forget()
        ultron_lbl.pack_forget()
        if sub_text["you"]:
            you_lbl.config(text="“" + sub_text["you"] + "”")
            you_lbl.pack()
        if sub_text["ultron"]:
            ultron_lbl.config(text=sub_text["ultron"])
            ultron_lbl.pack()
        if not (sub_text["you"] or sub_text["ultron"]):
            sub.attributes("-alpha", 0.0)
            return
        sub.update_idletasks()
        w, h = min(sub.winfo_reqwidth(), sw - 40), sub.winfo_reqheight()
        sub.geometry(f"{w}x{h}+{(sw - w) // 2}+{sub_bottom - h}")
        sub.attributes("-alpha", 0.9)

    def tick():
        try:
            tick_inner()
        except Exception:
            console.exception("overlay tick failed")
        root.after(15, tick)

    def tick_inner():
        global _level
        while not events.empty():
            kind, data = events.get()
            if kind in ("log", "move", "glow"):
                state["seen"] = time.time()
            if kind == "log":
                lines.append(data)
                del lines[:-5]
                label.config(text="\n".join(lines))
            elif kind == "move":
                x, y, done = data
                dist = ((x - pos[0]) ** 2 + (y - pos[1]) ** 2) ** .5
                state["target"] = (pos[0], pos[1], x, y, time.time(),
                                   max(dist / config.CURSOR_SPEED, .08), done)
            elif kind == "draw":
                if scribble:
                    try:
                        scribble.handle(data)
                    except Exception as e:
                        console.warn("draw command failed", f"{e} {str(data)[:80]}")
            elif kind == "glow":
                state["on"] = data
            elif kind == "mode":
                state["mode"] = data
            elif kind == "sub":
                who, text = data
                if who == "clear":
                    sub_text["you"] = sub_text["ultron"] = ""
                else:
                    sub_text[who] = text
                sub_time[0] = time.time()
                show_subs()
        if scribble:
            scribble.tick()
        if (sub_text["you"] or sub_text["ultron"]) and time.time() - sub_time[0] > 8:
            sub_text["you"] = sub_text["ultron"] = ""
            show_subs()
        vis = state["on"] or time.time() - state["seen"] < 4
        if vis != state["vis"]:
            state["vis"] = vis
            root.attributes("-alpha", 0.88 if vis else 0.0)
            cursor.attributes("-alpha", 1.0 if vis else 0.0)
        if state["target"]:
            sx, sy, x, y, start, duration, done = state["target"]
            t = min((time.time() - start) / duration, 1)
            pos[0], pos[1] = int(sx + (x - sx) * t), int(sy + (y - sy) * t)
            cursor.geometry(f"+{pos[0] - pad}+{pos[1] - pad}")
            if t == 1:
                done.set()
                state["target"] = None
        now = time.time()
        if pill and now - state["last"] > 0.033:
            state["last"] = now
            state["fade"] = min(max(state["fade"] + (0.12 if state["on"] else -0.12), 0.0), 1.0)
            state["lvl"] += (_level - state["lvl"]) * 0.4
            _level *= 0.8
            if state["fade"] > 0:
                pill.draw(now, state["lvl"], state["mode"], state["fade"])
            else:
                pill.show(False)

    tick()
    root.mainloop()


def start():
    if not config.OVERLAY_ENABLED:
        return
    if config.ULTRON_OVERLAY:
        proc.start()
    threading.Thread(target=ui, daemon=True).start()
    console.ok("overlay online")   
