import os
import queue

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from ultron.ui import pill


@pytest.fixture(scope="module")
def overlay():
    app = QApplication.instance() or QApplication([])
    widget = pill.make_overlay_class()(queue.Queue())
    widget.timer.stop()
    widget.show()
    yield widget
    widget.close()
    app.processEvents()


def test_glitch_levels_follow_the_animation(overlay):
    import time
    now = time.time()
    overlay.closing, overlay.open_at = False, now - 0.05
    level, phase, _ = overlay.glitch_state(now)
    assert phase == "open" and level > 0.8
    overlay.open_at = now - 5
    assert overlay.glitch_state(now)[0] == 0.0
    overlay.closing, overlay.close_at = True, now - 0.3
    level, phase, _ = overlay.glitch_state(now)
    assert phase == "close" and 0.35 <= level <= 1.0


def test_frames_render_during_open_and_close(overlay):
    import time
    overlay.dim = 1.0
    for closing in (False, True):
        overlay.closing = closing
        overlay.open_at = overlay.close_at = time.time() - 0.2
        assert not overlay.grab().isNull()
    overlay.closing = False
    overlay.open_at = -9.0


def test_boot_state_returns_to_idle(overlay):
    import time
    overlay.state, overlay.boot_at = "BOOT", time.time() - pill.BOOT_SECONDS - 0.1
    overlay.tick()
    assert overlay.state == "IDLE"
