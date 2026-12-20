# SPDX-License-Identifier: GPL-3.0-or-later
"""Self-check for the touch injection harness itself.

This does not test MyScreenDraw. It pins the harness so that when multitouch
support lands, a failure here means "the test rig broke", not "the feature broke".

Needs a real desktop session -- injection is positional and the offscreen platform
has no window at any screen pixel. The isolated runner opts in and rejects skips.
"""
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.touch_inject import (TouchInjectionUnavailable, drag_two_fingers,
                                init_injection, native_test_unavailable_reason, owns_pixel, native_client_geometry,
                                qt_sees_touchscreen, raise_topmost, release_active_contacts)

# Collection sends no input, even when the caller has enabled native execution.
_INIT_ERROR = native_test_unavailable_reason()


class TouchInjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if _INIT_ERROR:
            raise unittest.SkipTest(f"touch injection unavailable: {_INIT_ERROR}")
        try:
            init_injection()
        except TouchInjectionUnavailable as error:
            raise unittest.SkipTest(f"touch injection unavailable: {error}") from error
        from PyQt6.QtCore import QEvent, Qt
        from PyQt6.QtWidgets import QApplication, QWidget

        cls.app = QApplication.instance() or QApplication(sys.argv[:1])
        if not qt_sees_touchscreen():
            raise unittest.SkipTest(
                "Qt enumerated no touch device -- QApplication was built before "
                "init_injection(), or another test module created it first")

        class Probe(QWidget):
            def __init__(self):
                super().__init__()
                self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, True)
                self.frames = []

            def event(self, ev):
                kinds = {QEvent.Type.TouchBegin: "BEGIN",
                         QEvent.Type.TouchUpdate: "UPDATE",
                         QEvent.Type.TouchEnd: "END"}
                if ev.type() in kinds:
                    self.frames.append((kinds[ev.type()], len(ev.points())))
                    return True
                return super().event(ev)

        cls.Probe = Probe

    def setUp(self):
        from PyQt6.QtCore import Qt

        self.probe = self.Probe()
        self.addCleanup(self.close_probe)
        self.addCleanup(release_active_contacts, cancel=True)
        self.probe.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.probe.setGeometry(200, 200, 600, 400)
        self.probe.show()
        self.app.processEvents()
        raise_topmost(self.probe)
        self.app.processEvents()

    def close_probe(self):
        self.probe.close()
        self.app.processEvents()

    def gesture(self):
        """Pinch apart at the probe's real centre; returns collected frames."""
        x, y, width, height = native_client_geometry(self.probe)
        cx, cy = x + width // 2, y + height // 2
        if not owns_pixel(self.probe, cx, cy):
            self.skipTest("probe is not topmost at its own centre pixel")
        def drain():
            self.app.processEvents()
            time.sleep(0.01)
        drag_two_fingers((cx - 80, cy), (cx + 80, cy),
                         (cx - 140, cy), (cx + 140, cy), pump=drain)
        # Native pointer delivery is asynchronous. Twenty tight processEvents()
        # calls can finish before Windows posts a single frame under load.
        deadline = time.monotonic() + 0.75
        while time.monotonic() < deadline:
            drain()
            if self.probe.frames and self.probe.frames[-1][0] == "END":
                break
        return self.probe.frames

    def test_injected_gesture_arrives_as_touch_not_mouse(self):
        frames = self.gesture()
        self.assertTrue(frames, "no QTouchEvent arrived -- injection was "
                                "downgraded to synthesized mouse input")
        self.assertEqual(frames[0][0], "BEGIN")

    def test_two_contacts_are_simultaneous(self):
        frames = self.gesture()
        self.assertTrue(frames, "no QTouchEvent arrived after native injection")
        self.assertGreaterEqual(max(n for _, n in frames), 2,
                                "only one contact reached Qt; multitouch not usable")

    def test_gesture_terminates_with_touch_end(self):
        frames = self.gesture()
        self.assertTrue(frames, "no QTouchEvent arrived after native injection")
        self.assertEqual(frames[-1][0], "END",
                         "gesture left contacts stuck down")


if __name__ == "__main__":
    unittest.main()
