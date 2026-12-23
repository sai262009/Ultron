"""Tools for talking back to the user and drawing on their screen."""
import json
import random
import time

from ultron import interact
from ultron.tier0 import tools
from ultron.ui import overlay
from ultron.ui.draw import star

PALETTE = ["#ff4d6d", "#ffd23f", "#4dd2ff", "#7cff6b", "#c77dff", "#ff9f1c", "#ffffff"]

tools.FRONT.update({"point_at", "draw_shapes", "draw_text", "draw_random", "clear_drawings"})


@tools.tool("Ask the user a question out loud/on screen and WAIT for their spoken or typed answer. Use it when a detail is "
            "missing or ambiguous, a choice is theirs to make, or before something risky. One short question at a time. "
            "Do not ask about things you can decide yourself.")
def ask_user(question: str):
    return interact.ask(question)


@tools.tool("Check whether the user gave new instructions or corrections while you were working. Call it every few steps "
            "on long jobs.")
def check_user_updates():
    return interact.drain_text() or "No new instructions from the user."


@tools.tool("Draw on the user's screen (transparent overlay, clicks pass through). shapes is a JSON list; coordinates are percent "
            "of the screen, x 0-100 left to right, y 0-100 top to bottom. Shape types: "
            "{\"type\":\"line\",\"x1\":10,\"y1\":10,\"x2\":50,\"y2\":40} ; arrow (same fields) ; "
            "{\"type\":\"rect\",\"x1\":..,\"y1\":..,\"x2\":..,\"y2\":..} ; {\"type\":\"circle\",\"x\":50,\"y\":50,\"r\":5} (r = percent of width) ; "
            "{\"type\":\"scribble\",\"points\":[[x,y],[x,y],...]} ; {\"type\":\"text\",\"text\":\"hello\",\"x\":50,\"y\":20} (shown as a clean white-on-black card; never set color). "
            "Optional on every shape: color (name or #hex), width, seconds (default 20, 0 = stay until cleared), id. "
            "Use it to point at things, annotate, doodle, or show a question or message on screen.")
def draw_shapes(shapes: str):
    data = json.loads(shapes) if isinstance(shapes, str) else shapes
    if isinstance(data, dict):
        data = data.get("shapes", [data])
    n = 0
    for cmd in data:
        if isinstance(cmd, dict):
            overlay.draw(cmd)
            n += 1
    return f"drew {n} shape(s) on the screen"


@tools.tool("Show text on the user's screen as a clean floating card that fades in and types itself out. Default is white text on a "
            "black card; style='light' gives black on white. Use it for questions, hints and messages. x and y are percent of the "
            "screen (50,50 is the middle). A new draw_text replaces the previous one. seconds=0 keeps it until clear_drawings. "
            "Do not pick colors; the default look is intentional.")
def draw_text(text: str, x: float = 50.0, y: float = 18.0, style: str = "dark", size: int = 22, seconds: int = 20):
    overlay.draw({"type": "text", "id": "text", "text": text, "x": x, "y": y, "style": style, "size": size, "seconds": seconds})
    return "text shown on screen"


@tools.tool("Doodle on the screen for fun or emphasis. kind: scribble, lines, circles, stars or confetti. count = how many.")
def draw_random(kind: str = "scribble", count: int = 6, seconds: int = 12):
    kind, count = str(kind).lower(), max(1, min(int(count), 40))
    r = random.uniform
    for _ in range(count):
        col, cmd = random.choice(PALETTE), {"seconds": seconds}
        cmd["color"] = col
        if kind.startswith("line"):
            cmd.update(type=random.choice(["line", "arrow"]), x1=r(2, 98), y1=r(2, 98), x2=r(2, 98), y2=r(2, 98))
        elif kind.startswith("circ"):
            cmd.update(type="circle", x=r(5, 95), y=r(5, 95), r=r(2, 9))
        elif kind.startswith("star"):
            cmd.update(type="polyline", points=star(r(8, 92), r(10, 90), r(3, 9), 0.56), width=3)
        elif kind.startswith("conf"):
            cmd.update(type="circle", x=r(2, 98), y=r(2, 98), r=r(0.3, 1.0), fill=col)
        else:
            x, y, pts = r(10, 90), r(10, 90), []
            for _k in range(random.randint(8, 16)):
                x, y = min(98, max(2, x + r(-12, 12))), min(98, max(2, y + r(-12, 12)))
                pts.append([x, y])
            cmd.update(type="scribble", points=pts, width=random.randint(3, 6))
        overlay.draw(cmd)
    return f"drew {count} {kind}"


@tools.tool("Erase everything Ultron drew on the screen.")
def clear_drawings():
    overlay.draw({"type": "clear"})
    return "screen cleared"


def _find(name, budget=2.0):
    """Find a visible UI element by name: taskbar first, then the active window, then the whole desktop."""
    import uiautomation as auto
    want = name.lower().strip()
    deadline = time.time() + budget
    roots = []
    for cls in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        try:
            c = auto.PaneControl(searchDepth=1, ClassName=cls)
            if c.Exists(0, 0):
                roots.append(c)
        except Exception:
            pass
    roots += [auto.GetForegroundControl(), auto.GetRootControl()]
    for root in roots:
        best = None
        try:
            for ctrl, _depth in auto.WalkControl(root, maxDepth=14):
                if time.time() > deadline:
                    break
                label = (ctrl.Name or "").lower().strip()
                if not label or want not in label:
                    continue
                try:
                    r = ctrl.BoundingRectangle
                    if ctrl.IsOffscreen or r.width() <= 0 or r.height() <= 0:
                        continue
                except Exception:
                    continue
                if label == want:
                    return ctrl
                if best is None or len(label) < len(best[0]):
                    best = (label, ctrl)
        except Exception:
            continue
        if best:
            return best[1]
        if time.time() > deadline:
            break
    return None


@tools.tool("FASTEST way to point at, highlight, circle or draw an arrow to any visible icon, button, window or text on screen, "
            "found by its name in about a second with no screenshot. Use this instead of see_screen plus draw_shapes. "
            "target = the name you can see (e.g. 'vivaldi', 'recycle bin', 'start'). shape: arrow, circle, box or both (default).", ui=True)
def point_at(target: str, shape: str = "both", color: str = "#ff4d6d", seconds: int = 20):
    from ultron.desktop.win32_utils import user32
    ctrl = _find(target)
    if ctrl is None:
        raise tools.Unhandled(f"cannot see {target}")
    r = ctrl.BoundingRectangle
    l, t, rt, b = r.left, r.top, r.right, r.bottom
    cx, cy = r.xcenter(), r.ycenter()
    sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    shape = str(shape).lower()
    shape = {"ring": "circle", "rect": "box", "rectangle": "box"}.get(shape, shape)
    if shape not in ("arrow", "circle", "box"):
        shape = "both"
    base = {"px": True, "color": color, "seconds": seconds, "id": "point"}
    overlay.draw({"type": "remove", "id": "point"})
    pad = 10
    if shape in ("circle", "both"):
        overlay.draw({**base, "type": "circle", "x": cx, "y": cy, "rx": (rt - l) / 2 + 14, "ry": (b - t) / 2 + 14, "width": 4})
        pad = 26
    if shape == "box":
        overlay.draw({**base, "type": "rect", "x1": l - 8, "y1": t - 8, "x2": rt + 8, "y2": b + 8, "width": 4})
    if shape in ("arrow", "both"):
        run = 140
        if cy > sh * 0.75:
            a = (cx, max(0, t - pad - run), cx, t - pad)
        elif cy < sh * 0.25:
            a = (cx, b + pad + run, cx, b + pad)
        elif cx > 260:
            a = (max(0, l - pad - run), cy, l - pad, cy)
        else:
            a = (rt + pad + run, cy, rt + pad, cy)
        overlay.draw({**base, "type": "arrow", "x1": a[0], "y1": a[1], "x2": a[2], "y2": a[3], "width": 6})
    return f"pointed at {(ctrl.Name or target)[:60]} at ({cx},{cy})"
