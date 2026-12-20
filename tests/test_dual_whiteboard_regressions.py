# SPDX-License-Identifier: GPL-3.0-or-later
"""Native Qt event regressions, restricted to the isolated offscreen runtime."""
import pytest
from PyQt6.QtCore import QEvent, QObject, QPointF, Qt
from PyQt6.QtGui import QEventPoint, QInputDevice, QMouseEvent, QPointingDevice, QTabletEvent, QTouchEvent
from PyQt6.QtWidgets import QApplication

from ink_stroke import event_time
from test_dual_whiteboard import dual
from test_upgrade_settings import app, rig


def device(kind):
    touch = kind == "touch"
    return QPointingDevice("offscreen dual input", 810 if touch else 811,
        QInputDevice.DeviceType.TouchScreen if touch else QInputDevice.DeviceType.Stylus,
        QPointingDevice.PointerType.Finger if touch else QPointingDevice.PointerType.Pen,
        QInputDevice.Capability.Position | QInputDevice.Capability.Pressure, 10 if touch else 1, 1)


def send_pointer(canvas, source, native, phase, position, timestamp, pressure=.65):
    global_position = canvas.mapToGlobal(position)
    if source in ("touch", "multitouch"):
        state = {"press": QEventPoint.State.Pressed, "move": QEventPoint.State.Updated,
                 "release": QEventPoint.State.Released}[phase]
        values = [QEventPoint(1, state, position, global_position)]
        if source == "multitouch":
            second = position + QPointF(0, 100)
            values.append(QEventPoint(2, state, second, canvas.mapToGlobal(second)))
        event = QTouchEvent({"press": QEvent.Type.TouchBegin, "move": QEvent.Type.TouchUpdate,
                            "release": QEvent.Type.TouchEnd}[phase], native,
                           Qt.KeyboardModifier.NoModifier, values)
    else:
        button = Qt.MouseButton.NoButton if phase == "move" else Qt.MouseButton.LeftButton
        buttons = Qt.MouseButton.NoButton if phase == "release" else Qt.MouseButton.LeftButton
        if source == "tablet":
            event = QTabletEvent({"press": QEvent.Type.TabletPress, "move": QEvent.Type.TabletMove,
                                  "release": QEvent.Type.TabletRelease}[phase], native,
                position, global_position, 0. if phase == "release" else pressure,
                0, 0, 0, 0, 0, Qt.KeyboardModifier.NoModifier, button, buttons)
        else:
            event = QMouseEvent({"press": QEvent.Type.MouseButtonPress, "move": QEvent.Type.MouseMove,
                                "release": QEvent.Type.MouseButtonRelease}[phase],
                position, global_position, button, buttons, Qt.KeyboardModifier.NoModifier)
    # PyQt does not expose QInputEvent::setTimestamp; override only the clock.
    event.timestamp = lambda: timestamp
    QApplication.sendEvent(canvas, event)


@pytest.mark.parametrize("return_keys", [("whiteboard", "close"), ("close",), ()])
def test_students_have_one_return_action_after_sync_restore_and_reopen(dual, return_keys):
    owner, _, window = dual
    board = window.workspace
    for panel in board.panels.values():
        keys = panel.toolbar_button_layout["expanded"]
        panel.toolbar_button_layout["expanded"] = [key for key in keys if key not in ("whiteboard", "close")] + list(return_keys)
    saved = board.document()
    for step in (lambda: None, lambda: board.load_document(saved),
                 lambda: (window.hide(), owner.open_dual_board())):
        step()
        for panel in board.panels.values():
            panel.heartbeat_refresh()
            returns = [key for key in ("whiteboard", "close") if panel.icon_buttons[key].isVisible()]
            assert returns == ["whiteboard"], "Each student needs one return, including with custom layouts"
            assert panel.toolbar_button_layout == saved["sides"][panel.side]["settings"]["toolbar_layout"]
            assert not panel.rail_dual.isVisible()
            assert panel.page_rail.isVisible()
            assert panel.icon_buttons["board_style"].isVisible()
            assert {key for key, button in panel.icon_buttons.items() if button.isVisible()} == {
                "mode", "pen", "eraser", "board_style", "whiteboard"}
        assert not owner.toolbar_window.isVisible() and not owner.page_rail.isVisible()


def test_host_whiteboard_refresh_cannot_resurrect_ordinary_page_rail_over_dual(dual):
    owner, _, window = dual
    assert window.isVisible() and not owner.page_rail.isVisible()
    for refresh in (owner.update_whiteboard_ui, owner.heartbeat_refresh):
        refresh()
        assert not owner.page_rail.isVisible(), "The ordinary rail overlays a third set of page controls"
        assert not owner.toolbar_window.isVisible()
        assert all(panel.page_rail.isVisible() for panel in window.workspace.panels.values())
    window.hide()
    owner.update_whiteboard_ui()
    assert owner.page_rail.isVisible(), "Returning must restore the ordinary whiteboard rail"
    owner.open_dual_board()
    owner.update_whiteboard_ui()
    assert not owner.page_rail.isVisible()


@pytest.mark.parametrize("side", ["left", "right"])
@pytest.mark.parametrize("source", ["mouse", "tablet", "touch", "multitouch"])
def test_native_samples_keep_subpixel_coordinates_through_the_realtime_filter(dual, side, source):
    _, _, window = dual
    board = window.workspace
    canvas = board.canvases[side]
    native = device("touch" if source in ("touch", "multitouch") else "tablet")
    canvas.pen_style = "fountain"
    canvas.smart_multitouch_enabled = source == "multitouch"
    canvas.board_view.zoom, canvas.board_view.x, canvas.board_view.y = 1.37, 25.25, -10.125
    # Start exactly on a logical pixel, then move less than half a pixel.
    # Integer mapping collapses this real movement into a stationary sample.
    for phase, position, stamp in (("press", QPointF(200., 300.), 2000),
                                   ("move", QPointF(200.3, 300.), 2016)):
        send_pointer(canvas, source, native, phase, position, stamp)
        live = (canvas._pointer_slots[1]["_live_ink"] if source == "multitouch" else canvas._live_ink)
        expected = canvas.to_document(position)
        assert live.raw == pytest.approx((expected.x(), expected.y()), abs=1e-9)
        assert live.timestamp == pytest.approx(stamp / 1000.)
        if source == "tablet":
            assert canvas.current_pressure == pytest.approx(.65)
    send_pointer(canvas, source, native, "release", QPointF(200.3, 300.), 2032)
    assert not board.contacts
    assert len(canvas.undo_stack) == (2 if source == "multitouch" else 1)
    assert not board.canvases["right" if side == "left" else "left"].all_segments


@pytest.mark.parametrize("side", ["left", "right"])
def test_native_boundary_lift_preserves_pressure_device_and_sample_time(dual, monkeypatch, side):
    _, _, window = dual
    board = window.workspace
    canvas = board.canvases[side]
    native = device("tablet")
    release = board.core.DrawingCanvas.mouseReleaseEvent
    received = []
    def capture(target, event):
        received.append((event_time(event), target.event_pressure(event), event.pointingDevice()))
        return release(target, event)
    monkeypatch.setattr(board.core.DrawingCanvas, "mouseReleaseEvent", capture)
    send_pointer(canvas, "tablet", native, "press", QPointF(200.12, 300.34), 2000, .25)
    send_pointer(canvas, "tablet", native, "move", QPointF(-20.5, 300.34), 2016, .82)
    assert canvas.all_segments and len(canvas.undo_stack) == 1
    assert received and received[-1][:2] == pytest.approx((2.016, .82))
    assert received[-1][2] is native
    assert canvas._ink_timestamp == pytest.approx(2.016)
    send_pointer(canvas, "tablet", native, "release", QPointF(-20.5, 300.34), 2032)
    assert not board.contacts and not canvas.palm_eraser.pen_active


def test_native_pen_legacy_mouse_is_ignored_without_blocking_other_students_real_mouse(dual):
    _, _, window = dual
    board = window.workspace
    left, right = board.canvases["left"], board.canvases["right"]
    native = device("tablet")
    def legacy(phase, position):
        event = QMouseEvent({"press": QEvent.Type.MouseButtonPress, "move": QEvent.Type.MouseMove,
                             "release": QEvent.Type.MouseButtonRelease}[phase],
            position, right.mapToGlobal(position),
            Qt.MouseButton.NoButton if phase == "move" else Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton if phase == "release" else Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier, native)
        QApplication.sendEvent(right, event)
    legacy("press", QPointF(200., 400.))
    assert not board.contacts, "Native pen legacy messages must not start a second mouse contact"
    send_pointer(right, "tablet", native, "press", QPointF(200., 400.), 2000)
    send_pointer(left, "mouse", None, "press", QPointF(200., 300.), 2001)
    assert len(board.contacts) == 2
    legacy("move", QPointF(300., 400.))
    send_pointer(right, "tablet", native, "move", QPointF(300., 400.), 2016)
    send_pointer(left, "mouse", None, "move", QPointF(300., 300.), 2017)
    assert right.current_pressure == pytest.approx(.65)
    send_pointer(right, "tablet", native, "release", QPointF(350., 400.), 2032)
    legacy("release", QPointF(350., 400.))
    assert set(board.contacts) == {"mouse"}, "One student's release must not stop the other's real mouse"
    send_pointer(left, "mouse", None, "release", QPointF(350., 300.), 2033)
    assert not board.contacts
    assert all(len(state.strokes) == 1 for state in board.sides.values())
    assert all(len(canvas.undo_stack) == 1 for canvas in board.canvases.values())


class PaintCount(QObject):
    def __init__(self, canvas):
        super().__init__(canvas)
        self.count = 0
        canvas.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Paint:
            self.count += 1
        return False


def test_grouped_touch_and_legacy_mouse_render_once_on_each_student_canvas(dual):
    _, _, window = dual
    board = window.workspace
    native = device("touch")
    paints = {side: PaintCount(canvas) for side, canvas in board.canvases.items()}
    board.set_side_color("left", "#ff0000")
    board.set_side_color("right", "#0000ff")
    for phase, x, stamp in (("press", 200., 2000), ("move", 300., 2016), ("release", 350., 2032)):
        state = {"press": QEventPoint.State.Pressed, "move": QEventPoint.State.Updated,
                 "release": QEventPoint.State.Released}[phase]
        values = [QEventPoint(i, state, QPointF(x, 400.), canvas.mapToGlobal(QPointF(x, 400.)))
                  for i, canvas in enumerate(board.canvases.values(), 1)]
        frame = QTouchEvent({"press": QEvent.Type.TouchBegin, "move": QEvent.Type.TouchUpdate,
                            "release": QEvent.Type.TouchEnd}[phase], native,
                           Qt.KeyboardModifier.NoModifier, values)
        frame.timestamp = lambda t=stamp: t
        # Windows may deliver its primary contact's legacy stream before the
        # corresponding touch frame, so ownership alone is not a duplicate guard.
        button = Qt.MouseButton.NoButton if phase == "move" else Qt.MouseButton.LeftButton
        legacy = QMouseEvent({"press": QEvent.Type.MouseButtonPress, "move": QEvent.Type.MouseMove,
                              "release": QEvent.Type.MouseButtonRelease}[phase], QPointF(x, 400.),
            board.canvases["left"].mapToGlobal(QPointF(x, 400.)), button,
            Qt.MouseButton.NoButton if phase == "release" else Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier, native)
        legacy.timestamp = lambda t=stamp: t
        QApplication.sendEvent(board.canvases["left"], legacy)
        assert "mouse" not in board.contacts
        QApplication.sendEvent(board.canvases["left"], frame)
        QApplication.processEvents()
        if phase != "press":
            for side, canvas in board.canvases.items():
                image = canvas.grab().toImage()
                assert paints[side].count > 0, "No actual paint happened"
                color = image.pixelColor(round(250 * canvas.devicePixelRatioF()),
                                         round(400 * canvas.devicePixelRatioF()))
                if side == "left":
                    assert color.red() > 180 and color.blue() < 80
                else:
                    assert color.blue() > 180 and color.red() < 80
    assert not board.contacts
    assert all(len(state.strokes) == 1 for state in board.sides.values())
    assert all(len(canvas.undo_stack) == 1 for canvas in board.canvases.values())
