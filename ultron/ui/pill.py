import json
import math
import os
import queue
import random
import re
import subprocess
import sys
import threading
import time

MODES = {"listen": "LISTENING", "speak": "SPEAKING", "work": "THINKING"}
PRESET = {
    "IDLE": dict(w=150, h=40, glow=0.12, core=6, rim=(74, 74, 84), tag="STANDBY"),
    "LISTENING": dict(w=300, h=56, glow=0.45, core=9, rim=(150, 30, 36), tag="LISTENING"),
    "THINKING": dict(w=360, h=56, glow=0.62, core=10, rim=(220, 38, 38), tag="PROCESSING"),
    "SPEAKING": dict(w=440, h=76, glow=0.88, core=13, rim=(236, 52, 52), tag="VOCALIZING"),
    "ALERT": dict(w=280, h=62, glow=1.0, core=12, rim=(255, 62, 62), tag="ALERT"),
    "BOOT": dict(w=300, h=58, glow=0.8, core=10, rim=(214, 220, 232), tag="ONLINE"),
}
SILVER = (214, 220, 232)
OPEN_SECONDS = 0.8
CLOSE_SECONDS = 0.7
BOOT_SECONDS = 1.5
CRIMSON = (220, 38, 38)
proc = None
on = False
stamp = [0.0, 0.0]
HIDE_AFTER = 2.0
SUBTITLE_FONTS = ["Bahnschrift SemiBold", "Bahnschrift", "Segoe UI Semibold"]
lock = threading.Lock()


def start():
    global proc
    if proc is None:
        if getattr(sys, "frozen", False):
            cmd, env = [sys.executable, "--overlay"], dict(os.environ)
        else:
            root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            env = {**os.environ, "PYTHONPATH": root + os.pathsep + os.environ.get("PYTHONPATH", "")}
            cmd = [sys.executable, "-m", "ultron.ui.pill", "--serve"]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, text=True, bufsize=1, env=env)
        boot()


def send(*event):
    if proc is None or proc.poll() is not None:
        return
    try:
        with lock:
            proc.stdin.write(json.dumps(event) + "\n")
            proc.stdin.flush()
    except OSError:
        pass


def state(name):
    send("state", name)


def level(v):
    v, now = max(0.0, min(float(v), 1.0)), time.time()
    if abs(v - stamp[1]) > 0.03 or now - stamp[0] > 0.04:
        stamp[:] = [now, v]
        send("level", v)


def say(text, timings=None):
    send("say", text, timings, time.time())


def heard(text):
    send("heard", text, time.time())


def clear():
    send("clear")


def boot():
    send("boot")


def log(text):
    send("log", str(text)[:44])


def glow(flag):
    global on
    on = bool(flag)
    state("LISTENING" if on else "IDLE")


def mode(name):
    if on:
        state(MODES.get(name, "LISTENING"))


def subtitle(who, text):
    if who == "clear":
        clear()
    elif who == "you":
        heard(text)
    else:
        say(text)


def serve():
    feed = queue.Queue()

    def read():
        for line in sys.stdin:
            feed.put(tuple(json.loads(line)))
        feed.put(("quit",))

    threading.Thread(target=read, daemon=True).start()
    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    win = make_overlay_class()(feed)
    app.exec()


def pace(words):
    t, out = 0.0, []
    for w in words:
        d = 0.05 * len(w) + 0.07
        out.append((t, t + d))
        t += d
    return out


def make_overlay_class():
    from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
    from PySide6.QtGui import (QColor, QFont, QFontMetrics, QImage, QLinearGradient, QPainter,
                               QPainterPath, QPen, QRadialGradient)
    from PySide6.QtWidgets import QApplication, QWidget

    class Spring:
        def __init__(self, x):
            self.x, self.v = float(x), 0.0

        def step(self, target, dt, k=260.0, z=0.82):
            self.v += (k * (target - self.x) - 2 * z * math.sqrt(k) * self.v) * dt
            self.x += self.v * dt

    class Overlay(QWidget):
        SW, SH = 700, 70

        def __init__(self, feed):
            super().__init__()
            self.feed = feed
            self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                                | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput
                                | Qt.WindowType.WindowDoesNotAcceptFocus)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.resize(780, 290)
            geo = self.screen().geometry()
            self.move(geo.x() + (geo.width() - self.width()) // 2, geo.y() + geo.height() - self.height() - 50)
            self.t0 = self.last = time.time()
            self.state, self.alert_at = "IDLE", 0.0
            self.ignite_at = self.tag_at = -9.0
            self.active_at, self.dim, self.ghost = -1e9, 0.0, None
            self.open_at = self.close_at = self.boot_at = -9.0
            self.closing = False
            p = PRESET["IDLE"]
            self.sw, self.sh, self.core = Spring(p["w"]), Spring(p["h"]), Spring(p["core"])
            self.glow = Spring(p["glow"])
            self.rim = list(p["rim"])
            self.lv = self.target = 0.0
            self.words, self.timings, self.say_t0, self.say_text = [], [], 0.0, ""
            self.heard, self.heard_at, self.logline = "", 0.0, ""
            self.sub_op, self.cache = 0.0, (None, None)
            self.font = QFont()
            self.font.setFamilies(SUBTITLE_FONTS)
            self.font.setPointSize(16)
            self.font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
            self.mono = QFont("Consolas", 8)
            self.mono.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.6)
            self.timer = QTimer(self)
            self.timer.setTimerType(Qt.TimerType.PreciseTimer)
            self.timer.timeout.connect(self.tick)
            self.timer.start(16)

        def showEvent(self, event):
            super().showEvent(event)
            self.click_through()

        def click_through(self):
            if os.name != "nt":
                return
            try:
                from ultron.desktop.win32_utils import user32
            except Exception:
                import ctypes
                user32 = ctypes.windll.user32
            hwnd = int(self.winId())
            user32.SetWindowLongW(hwnd, -20, user32.GetWindowLongW(hwnd, -20) | 0x80000 | 0x20 | 0x80 | 0x08000000)

        def drain(self, now):
            while True:
                try:
                    kind, *a = self.feed.get_nowait()
                except queue.Empty:
                    return
                if kind == "state" and a[0] in PRESET:
                    if a[0] != self.state:
                        self.ignite_at = self.tag_at = now
                    if a[0] == "ALERT" and self.state != "ALERT":
                        self.alert_at = now
                    self.state = a[0]
                elif kind == "level":
                    self.target = max(self.target, a[0])
                elif kind == "say":
                    text, timings, t0 = a
                    words = re.findall(r"\S+", text)
                    if timings is None and not (self.say_text and text.startswith(self.say_text)):
                        self.say_t0 = t0
                    elif timings is not None:
                        self.say_t0 = t0
                    self.say_text, self.words = text, words
                    self.timings = timings or pace(words)
                    self.heard = ""
                elif kind == "heard":
                    self.heard, self.heard_at = a[0], a[1]
                    self.words, self.say_text = [], ""
                elif kind == "boot":
                    self.state, self.boot_at = "BOOT", now
                    self.ignite_at = self.tag_at = now
                elif kind == "clear":
                    self.words, self.say_text, self.heard = [], "", ""
                elif kind == "log":
                    self.logline = a[0]
                elif kind == "quit":
                    QApplication.quit()

        def tick(self):
            now = time.time()
            dt = min(now - self.last, 1 / 30)
            self.last = now
            self.drain(now)
            if self.state == "BOOT" and now - self.boot_at > BOOT_SECONDS:
                self.state, self.active_at = "IDLE", now - HIDE_AFTER + 0.5
            p = PRESET[self.state]
            if self.state != "IDLE" or self.sub_op > 0.05:
                self.active_at = now
            want = now - self.active_at < HIDE_AFTER
            if want and (not self.isVisible() or self.closing):
                self.closing = False
                self.open_at = now
                self.dim = 1.0
                if not self.isVisible():
                    self.show()
            elif not want and self.isVisible() and not self.closing:
                self.closing, self.close_at = True, now
            if self.closing and now - self.close_at >= CLOSE_SECONDS:
                self.closing, self.dim = False, 0.0
                self.hide()
            if want and not self.closing and self.isVisible():
                self.dim = 1.0
            self.sw.step(p["w"] + (4 * math.sin(now * 1.6) if self.state == "IDLE" else 0), dt)
            self.sh.step(p["h"], dt)
            self.core.step(p["core"], dt)
            self.glow.step(p["glow"], dt)
            for i in range(3):
                self.rim[i] += (p["rim"][i] - self.rim[i]) * min(1.0, dt * 9)
            self.lv += (self.target - self.lv) * (1 - math.exp(-dt * (38 if self.target > self.lv else 9)))
            self.target *= math.exp(-dt * 3.5)
            shown = bool(self.words) and now - self.say_t0 < self.total() + 3 or \
                bool(self.heard) and now - self.heard_at < 4
            self.sub_op += ((1.0 if shown else 0.0) - self.sub_op) * (1 - math.exp(-dt * 10))
            if self.isVisible():
                self.update()

        def total(self):
            return self.timings[-1][1] if self.timings else 0.0

        def active(self, now):
            if not self.words:
                return -1
            rel, idx = now - self.say_t0, -1
            for i, (s, _) in enumerate(self.timings[:len(self.words)]):
                if s <= rel:
                    idx = i
            return len(self.words) if rel > self.total() + 0.6 else max(idx, 0)

        def glitch_state(self, now):
            if self.closing:
                k = (now - self.close_at) / CLOSE_SECONDS
                return min(1.0, 0.35 + 0.65 * k), "close", min(max(k, 0.0), 1.0)
            k = (now - self.open_at) / OPEN_SECONDS
            if 0.0 <= k < 1.0:
                return (1.0 - k) ** 1.15, "open", k
            return 0.0, "", 1.0

        def paintEvent(self, _):
            now = time.time()
            t = now - self.t0
            g, phase, k = self.glitch_state(now)
            if g <= 0.0:
                p = QPainter(self)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                self.paint_scene(p, now, t)
                p.end()
                return
            dpr = self.devicePixelRatioF()
            img = QImage(int(self.width() * dpr), int(self.height() * dpr), QImage.Format.Format_ARGB32_Premultiplied)
            img.setDevicePixelRatio(dpr)
            img.fill(0)
            q = QPainter(img)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            self.paint_scene(q, now, t)
            q.end()
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            self.paint_glitch(p, img, g, phase, k, now, dpr)
            p.end()

        def tinted(self, img, colour):
            out = QImage(img)
            q = QPainter(out)
            q.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
            q.fillRect(QRectF(0, 0, self.width(), self.height()), colour)
            q.end()
            return out

        def paint_glitch(self, p, img, g, phase, k, now, dpr):
            W, H = float(self.width()), float(self.height())
            rng = random.Random(int(now * 24) * 7919 + (1 if phase == "close" else 0))
            pill_h = self.sh.x
            cx, cy = W / 2, H - 40 - pill_h / 2
            if phase == "open":
                grow = min(1.0, k / 0.5)
                sy = 0.03 + 0.97 * (1 - (1 - grow) ** 3)
                sx = 1.0
                alpha = 1.0 if rng.random() > g * 0.6 else rng.uniform(0.0, 0.35)
            else:
                squash = max(0.0, (k - 0.3) / 0.7)
                sy = max(0.02, 1.0 - squash ** 1.4)
                sx = 1.0 - max(0.0, (k - 0.82) / 0.18) * 0.96
                alpha = max(0.0, 1.0 - k ** 2.4) * (1.0 if rng.random() > g * 0.5 else rng.uniform(0.1, 0.5))
            p.save()
            p.translate(cx, cy)
            p.scale(sx, sy)
            p.translate(-cx, -cy)
            red = self.tinted(img, QColor(210, 22, 34))
            silver = self.tinted(img, QColor(*SILVER))
            split = g * 16 * (0.4 + rng.random())
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            p.setOpacity(min(1.0, 0.65 * alpha))
            p.drawImage(QPointF(-split, 0), red)
            p.setOpacity(min(1.0, 0.4 * alpha))
            p.drawImage(QPointF(split * 0.7, 0), silver)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            p.setOpacity(alpha)
            y = 0.0
            while y < H:
                band = float(rng.randint(3, 26))
                shift = rng.uniform(-1.0, 1.0) * g * 80 if rng.random() < 0.2 + 0.55 * g else 0.0
                src = QRectF(0, y * dpr, W * dpr, min(band, H - y) * dpr)
                p.drawImage(QRectF(shift, y, W, min(band, H - y)), img, src)
                y += band
            p.restore()
            span = self.sw.x * 0.5 + 30
            p.setPen(Qt.PenStyle.NoPen)
            for _ in range(rng.randint(2, 3 + int(5 * g))):
                if rng.random() > 0.35 + 0.6 * g:
                    continue
                bw, bh = rng.uniform(14, 130), rng.uniform(1.5, 7)
                bx = cx + rng.uniform(-span, span - bw)
                by = cy + rng.uniform(-pill_h * 0.7, pill_h * 0.7)
                if rng.random() < 0.55:
                    p.setBrush(QColor(*SILVER, rng.randint(70, 210)))
                else:
                    p.setBrush(QColor(200, 18, 30, rng.randint(110, 230)))
                p.drawRect(QRectF(bx, by, bw, bh))
            for _ in range(int(4 * g)):
                ly = cy + rng.uniform(-pill_h * 0.8, pill_h * 0.8)
                p.setPen(QPen(QColor(*SILVER, rng.randint(40, 120)), 1.0))
                p.drawLine(QPointF(cx - span, ly), QPointF(cx + span, ly))
            p.setPen(Qt.PenStyle.NoPen)
            if phase == "open" and k < 0.45:
                level = 1.0 - k / 0.45
                half = span * (0.35 + 0.65 * (1 - level))
                p.setBrush(QColor(*SILVER, int(235 * level)))
                p.drawRect(QRectF(cx - half, cy - 1, half * 2, 2))
                p.setBrush(QColor(220, 30, 40, int(120 * level)))
                p.drawRect(QRectF(cx - half, cy - 4, half * 2, 8))
            if phase == "close" and k > 0.62:
                level = min(1.0, (k - 0.62) / 0.2)
                half = span * max(0.0, 1.0 - max(0.0, (k - 0.82) / 0.18))
                fade = 1.0 - max(0.0, (k - 0.9) / 0.1)
                p.setBrush(QColor(220, 30, 40, int(140 * level * fade)))
                p.drawRect(QRectF(cx - half, cy - 5, half * 2, 10))
                p.setBrush(QColor(*SILVER, int(245 * level * fade)))
                p.drawRect(QRectF(cx - half, cy - 1.2, half * 2, 2.4))

        def paint_scene(self, p, now, t):
            p.setOpacity(self.dim)
            w, h = self.sw.x, self.sh.x
            pill = QRectF(self.width() / 2 - w / 2, self.height() - 40 - h, w, h)
            self.paint_floor(p, pill)
            self.paint_bloom(p, pill, t)
            self.paint_body(p, pill)
            self.paint_core(p, pill, t)
            self.paint_filament(p, pill, t)
            self.paint_ignite(p, pill, now)
            if self.state == "ALERT":
                self.paint_brackets(p, pill, now)
            self.paint_tag(p, pill, now)
            self.paint_subs(p, pill, now)

        def paint_floor(self, p, pill):
            r = pill.width() * 0.62
            grad = QRadialGradient(0, 0, r)
            grad.setColorAt(0, QColor(CRIMSON[0], CRIMSON[1], CRIMSON[2], int(80 * self.glow.x)))
            grad.setColorAt(1, QColor(CRIMSON[0], CRIMSON[1], CRIMSON[2], 0))
            p.save()
            p.translate(pill.center().x(), pill.bottom() + 12)
            p.scale(1, 0.12)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad)
            p.drawEllipse(QPointF(0, 0), r, r)
            p.restore()

        def paint_ignite(self, p, pill, now):
            k = (now - self.ignite_at) / 0.55
            if not 0 <= k < 1:
                return
            x, y = self.core_pos(pill)
            clip = QPainterPath()
            clip.addRoundedRect(pill, pill.height() / 2, pill.height() / 2)
            p.save()
            p.setClipPath(clip)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(255, 96, 96, int(210 * (1 - k))), 1.2))
            r = 6 + pill.width() * 0.9 * (1 - (1 - k) ** 3)
            p.drawEllipse(QPointF(x, y), r, r)
            p.restore()

        def paint_bloom(self, p, pill, t):
            g = (self.glow.x + self.lv * 0.3) * (0.75 + 0.25 * math.sin(t * 14) if self.state == "ALERT" else 1.0)
            p.setPen(Qt.PenStyle.NoPen)
            for i in range(1, 8):
                grow = i * 4.5
                p.setBrush(QColor(CRIMSON[0], CRIMSON[1], CRIMSON[2], max(0, int(30 * g / i ** 0.85))))
                r = pill.adjusted(-grow, -grow, grow, grow)
                p.drawRoundedRect(r, r.height() / 2, r.height() / 2)

        def paint_body(self, p, pill):
            path = QPainterPath()
            path.addRoundedRect(pill, pill.height() / 2, pill.height() / 2)
            body = QLinearGradient(0, pill.top(), 0, pill.bottom())
            body.setColorAt(0, QColor(12, 4, 6, 242))
            body.setColorAt(1, QColor(6, 2, 3, 248))
            p.setPen(Qt.PenStyle.NoPen)
            p.fillPath(path, body)
            r, g, b = (int(c) for c in self.rim)
            p.setPen(QPen(QColor(r, g, b, 120), 1.0))
            p.drawPath(path)
            spec = QLinearGradient(pill.left(), 0, pill.right(), 0)
            spec.setColorAt(0, QColor(255, 210, 210, 0))
            spec.setColorAt(0.5, QColor(255, 210, 210, 150))
            spec.setColorAt(1, QColor(255, 210, 210, 0))
            p.setPen(QPen(spec, 1.0))
            y = pill.top() + 0.5
            p.drawLine(QPointF(pill.left() + pill.height() / 2, y), QPointF(pill.right() - pill.height() / 2, y))

        def core_pos(self, pill):
            return pill.left() + pill.height() * 0.55, pill.center().y()

        def paint_core(self, p, pill, t):
            x, y = self.core_pos(pill)
            beat = {"IDLE": 1.2 * math.sin(t * 1.6), "THINKING": 1.6 * math.sin(t * 9),
                    "ALERT": 2.0 * math.sin(t * 16)}.get(self.state, 0.0)
            r = max(3.0, self.core.x + self.lv * 8 + beat)
            a = min(1.0, 0.35 + self.glow.x)
            grad = QRadialGradient(x, y, r * 2.4)
            grad.setColorAt(0.0, QColor(255, 214, 214, int(255 * a)))
            grad.setColorAt(0.16, QColor(255, 92, 92, int(255 * a)))
            grad.setColorAt(0.4, QColor(220, 38, 38, int(210 * a)))
            grad.setColorAt(0.75, QColor(150, 18, 26, int(60 * a)))
            grad.setColorAt(1.0, QColor(150, 18, 26, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad)
            p.drawEllipse(QPointF(x, y), r * 2.4, r * 2.4)
            streak = QLinearGradient(x - r * 2.8, 0, x + r * 2.8, 0)
            streak.setColorAt(0, QColor(255, 150, 150, 0))
            streak.setColorAt(0.5, QColor(255, 190, 190, int(170 * a)))
            streak.setColorAt(1, QColor(255, 150, 150, 0))
            p.setPen(QPen(streak, 1.0))
            p.drawLine(QPointF(x - r * 2.8, y), QPointF(x + r * 2.8, y))
            ring = r * 1.75
            p.setBrush(Qt.BrushStyle.NoBrush)
            if self.state == "THINKING":
                p.setPen(QPen(QColor(255, 96, 96, 210), 1.3))
                for off in (0, 180):
                    p.drawArc(QRectF(x - ring, y - ring, ring * 2, ring * 2), -int((t * 260 + off) * 16), 70 * 16)
            elif self.state in ("LISTENING", "SPEAKING"):
                p.setPen(QPen(QColor(255, 96, 96, 60 + int(120 * self.lv)), 1.0))
                p.drawEllipse(QPointF(x, y), ring + self.lv * 5, ring + self.lv * 5)

        def paint_filament(self, p, pill, t):
            cx, cy = self.core_pos(pill)
            x0, x1 = cx + self.core.x * 2.2 + 4, pill.right() - pill.height() * 0.5
            if x1 - x0 < 12:
                return
            n, st, lv, h = 72, self.state, self.lv, pill.height()
            scan = {"THINKING": (t * 1.7) % 1.35 - 0.15, "LISTENING": (t * 0.35) % 1.3 - 0.15,
                    "SPEAKING": (t * 2.2) % 1.2 - 0.1, "ALERT": (t * 3.0) % 1.2 - 0.1}.get(st)
            base = 70 + 150 * min(1.0, self.glow.x + 0.2)
            pts = []
            for i in range(n):
                u = i / (n - 1)
                env = math.sin(math.pi * u) ** 0.8
                wave = math.sin(u * 13 - t * 8) * (0.6 + 0.4 * math.sin(u * 29 + t * 13))
                if st == "IDLE":
                    amp = 0.8
                elif st == "LISTENING":
                    amp = 2 + lv * h * 0.38
                elif st == "THINKING":
                    amp = 3 + 2 * math.sin(t * 5)
                elif st == "SPEAKING":
                    amp = 3 + lv * h * 0.42 * (0.55 + 0.45 * math.sin(t * 21 + u * 9))
                else:
                    amp = 4 + 5 * abs(math.sin(t * 14))
                pts.append((x0 + (x1 - x0) * u, cy + amp * env * wave, u))
            ys = [q[1] for q in pts]
            if self.ghost is None or len(self.ghost) != n:
                self.ghost = ys[:]
            self.ghost = [g + (y - g) * 0.16 for g, y in zip(self.ghost, ys)]
            trail = QPainterPath(QPointF(pts[0][0], self.ghost[0]))
            for q, gy in zip(pts[1:], self.ghost[1:]):
                trail.lineTo(q[0], gy)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(255, 50, 50, 46), 4.5))
            p.drawPath(trail)
            for (xa, ya, u), (xb, yb, _) in zip(pts, pts[1:]):
                gl = math.exp(-((u - scan) / 0.07) ** 2) if scan is not None else 0.0
                c = QColor(255, int(70 + 150 * gl), int(70 + 150 * gl), int(min(255, base * (0.55 + 0.45 * math.sin(math.pi * u)) + 160 * gl)))
                p.setPen(QPen(c, 1.5 + 0.8 * gl))
                p.drawLine(QPointF(xa, ya), QPointF(xb, yb))
            if scan is not None and 0 <= scan <= 1 and st in ("THINKING", "ALERT"):
                xs = x0 + (x1 - x0) * scan
                bar = QLinearGradient(0, cy - h * 0.34, 0, cy + h * 0.34)
                bar.setColorAt(0, QColor(255, 120, 120, 0))
                bar.setColorAt(0.5, QColor(255, 150, 150, 210))
                bar.setColorAt(1, QColor(255, 120, 120, 0))
                p.setPen(QPen(bar, 1.0))
                p.drawLine(QPointF(xs, cy - h * 0.34), QPointF(xs, cy + h * 0.34))
            if st != "IDLE":
                xs = x0 + (x1 - x0) * scan if scan is not None else -999
                x = x0 + ((t * 38) % 9 if st == "THINKING" else 0)
                while x < x1:
                    p.setPen(QPen(QColor(220, 38, 38, 38 + int(90 * math.exp(-((x - xs) / 34) ** 2))), 1))
                    p.drawLine(QPointF(x, pill.bottom() - 9), QPointF(x, pill.bottom() - 6))
                    x += 9

        def paint_brackets(self, p, pill, now):
            g = 3 + 26 * math.exp(-(now - self.alert_at) * 9)
            r, n = pill.adjusted(-g, -g, g, g), 10
            p.setPen(QPen(QColor(255, 70, 70, 235), 1.5))
            for cx, cy, dx, dy in ((r.left(), r.top(), 1, 1), (r.right(), r.top(), -1, 1),
                                   (r.left(), r.bottom(), 1, -1), (r.right(), r.bottom(), -1, -1)):
                p.drawLine(QPointF(cx, cy), QPointF(cx + dx * n, cy))
                p.drawLine(QPointF(cx, cy), QPointF(cx, cy + dy * n))

        def paint_tag(self, p, pill, now):
            idle = self.state == "IDLE"
            dot = "●" if self.state != "ALERT" or int(now * 6) % 2 else "○"
            label = PRESET[self.state]["tag"]
            k = (now - self.tag_at) / 0.32
            if k < 1:
                keep = int(len(label) * k)
                label = label[:keep] + "".join(random.choice("01#/<>=+") for _ in label[keep:])
            text = f"{dot} {label}"
            if self.logline and self.state in ("THINKING", "SPEAKING"):
                text += f"  ·  {self.logline}"
            p.setFont(self.mono)
            p.setPen(QColor(120, 120, 132, 190) if idle else QColor(255, 96, 96, 230))
            p.drawText(QRectF(0, pill.top() - 24, self.width(), 14), Qt.AlignmentFlag.AlignCenter, text)

        def layout(self, words, fm):
            lines, cur, width = [], [], 0
            for i, word in enumerate(words):
                adv = fm.horizontalAdvance(word + " ")
                if cur and width + adv > self.SW - 90:
                    lines.append(cur)
                    cur, width = [], 0
                cur.append((i, word, adv))
                width += adv
            return lines + ([cur] if cur else [])

        def render_subs(self, words, active, dim, dpr):
            img = QImage(int(self.SW * dpr), int(self.SH * dpr), QImage.Format.Format_ARGB32_Premultiplied)
            img.setDevicePixelRatio(dpr)
            img.fill(0)
            q = QPainter(img)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            q.setFont(self.font)
            fm = QFontMetrics(self.font)
            lines = self.layout(words, fm)
            at = next((k for k, ln in enumerate(lines) if any(i == min(active, len(words) - 1) for i, _, _ in ln)), len(lines) - 1)
            first = max(0, min(at - 1, len(lines) - 2))
            shown = lines[first:first + 2]
            for row, ln in enumerate(shown):
                x = (self.SW - sum(a for _, _, a in ln)) / 2
                base = 26 + row * 34 + (0 if len(shown) == 2 else 17)
                for i, word, adv in ln:
                    if dim or i < active:
                        q.setPen(QColor(215, 185, 185, 150))
                    elif i == active:
                        q.setPen(Qt.PenStyle.NoPen)
                        q.setBrush(QColor(220, 38, 38, 46))
                        q.drawRoundedRect(QRectF(x - 5, base - 21, adv - fm.horizontalAdvance(" ") + 10, 30), 7, 7)
                        q.setBrush(Qt.BrushStyle.NoBrush)
                        q.setPen(QColor(255, 255, 255))
                        q.fillRect(QRectF(x, base + 5, adv - fm.horizontalAdvance(" "), 1.4), QColor(*CRIMSON))
                    else:
                        q.setPen(QColor(190, 150, 150, 70))
                    q.drawText(QPointF(x, base), word)
                    x += adv
            q.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
            side = QLinearGradient(0, 0, self.SW, 0)
            for pos, a in ((0, 0), (0.1, 255), (0.9, 255), (1, 0)):
                side.setColorAt(pos, QColor(0, 0, 0, a))
            q.fillRect(QRectF(0, 0, self.SW, self.SH), side)
            if len(shown) == 2:
                top = QLinearGradient(0, 0, 0, self.SH)
                for pos, a in ((0, 110), (0.5, 255), (1, 255)):
                    top.setColorAt(pos, QColor(0, 0, 0, a))
                q.fillRect(QRectF(0, 0, self.SW, self.SH), top)
            q.end()
            return img

        def paint_subs(self, p, pill, now):
            if self.sub_op < 0.02:
                return
            words = self.words or (re.findall(r"\S+", f"“{self.heard}”") if self.heard else [])
            if not words:
                return
            active = self.active(now) if self.words else -1
            key = (tuple(words), active, not self.words)
            if self.cache[0] != key:
                self.cache = (key, self.render_subs(words, active, not self.words, self.devicePixelRatioF()))
            p.setOpacity(self.sub_op * self.dim)
            p.drawImage(QPointF((self.width() - self.SW) / 2, pill.top() - 28 - self.SH), self.cache[1])
            p.setOpacity(self.dim)

    return Overlay


def demo():
    feed = queue.Queue()
    sentence = "Opening Chrome now. I found three tabs and moved your focus to the newest one."

    def script():
        t0 = time.time()
        seq = [("IDLE", 2.0), ("LISTENING", 3.5), ("THINKING", 3.0), ("SPEAKING", 6.5), ("ALERT", 2.5)]
        while True:
            for name, secs in seq:
                feed.put(("state", name))
                if name == "LISTENING":
                    feed.put(("heard", "hey ultron, open chrome and find my tabs", time.time()))
                if name == "THINKING":
                    feed.put(("log", "step 2 · scanning windows"))
                if name == "SPEAKING":
                    feed.put(("say", sentence, None, time.time()))
                end = time.time() + secs
                while time.time() < end:
                    t = time.time() - t0
                    if name == "LISTENING":
                        feed.put(("level", abs(math.sin(t * 5)) * (0.4 + 0.5 * abs(math.sin(t * 1.3)))))
                    elif name == "SPEAKING":
                        feed.put(("level", abs(math.sin(t * 7.5)) ** 1.5 * (0.55 + 0.4 * math.sin(t * 2.1))))
                    time.sleep(0.03)

    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    win = make_overlay_class()(feed)
    threading.Thread(target=script, daemon=True).start()
    app.exec()


if __name__ == "__main__":
    serve() if "--serve" in sys.argv else demo()
