# SPDX-License-Identifier: GPL-3.0-or-later
"""Real canvas erasure/undo through touch dispatch; no native input injection."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from PyQt6.QtCore import QEvent, QLineF, QPointF, QSizeF, Qt
from PyQt6.QtGui import QColor, QEventPoint, QInputDevice, QMouseEvent, QPen, QPointingDevice, QPixmap

import main
from test_multitouch import FakePoint, FakeTouchEvent


class AreaPoint(FakePoint):
    def __init__(self, phase, x=100, y=100, *, area=(90, 110), contact_id=1):
        super().__init__(contact_id, getattr(QEventPoint.State, phase), x, y)
        self.area = area

    def ellipseDiameters(self):
        return QSizeF(*self.area) if self.area is not None else QSizeF()


class Touch(FakeTouchEvent):
    def __init__(self, *points, device=QInputDevice.DeviceType.TouchScreen, area=True):
        super().__init__(list(points))
        self.device_type, self.has_area = device, area

    def pointingDevice(self):
        return SimpleNamespace(type=lambda: self.device_type,
            capabilities=lambda: QInputDevice.Capability.Area if self.has_area else QInputDevice.Capability.Position)


def stroke(name, x, y=100):
    return {"id": name, "pen": QPen(QColor("red"), 3), "line": QLineF(x, y, x+10, y)}


@pytest.fixture
def canvas(monkeypatch):
    result = main.DrawingCanvas(None)
    result.is_drawing_mode = True
    result.draw_state = "PEN"
    result.smart_shapes_enabled = False
    result.all_segments = [stroke("left", 100), stroke("middle", 200), stroke("right", 300), stroke("far", 900)]
    result._touch_owns_input = False
    result._touch_sequence_since = None
    result.palm_eraser.configure({"enabled": True})
    result.palm_eraser.clock = lambda: result.test_time
    result.test_time = 10.0
    return result


def send(canvas, phase, x=100, **kwargs):
    canvas.test_time += 0.1
    return canvas._handle_touch(Touch(AreaPoint(phase, x, **kwargs)))


def start(canvas):
    assert send(canvas, "Pressed")
    assert send(canvas, "Updated")


def test_palm_erases_real_ink_and_commits_one_undo_without_switching_tools(canvas):
    before = main.page_signature(canvas.capture_page())
    original = canvas.draw_state, canvas.eraser_type, canvas.eraser_size
    assert send(canvas, "Pressed")
    assert len(canvas.all_segments) == 4 and not canvas.undo_stack
    with patch.object(canvas, "capture_page", wraps=canvas.capture_page) as capture:
        assert send(canvas, "Updated")
        assert send(canvas, "Updated", 300)
        assert send(canvas, "Released", 300, area=None)
        assert capture.call_count == 0
    assert [s["id"] for s in canvas.all_segments] == ["far"]
    assert (canvas.draw_state, canvas.eraser_type, canvas.eraser_size) == original
    assert len(canvas.undo_stack) == 1 and canvas.pending_undo is None
    after = main.page_signature(canvas.capture_page())
    assert canvas.undo() and main.page_signature(canvas.capture_page()) == before
    assert canvas.redo() and main.page_signature(canvas.capture_page()) == after


@pytest.mark.parametrize("boundary", ["undo", "finish", "page", "view", "settings", "cancel", "hide"])
def test_interruptions_commit_once_and_drain_the_old_contact(canvas, boundary):
    start(canvas)
    if boundary == "undo":
        assert canvas.undo()
    elif boundary == "finish":
        canvas.finish_active_ink()
        canvas.draw_state = "MARKER"
    elif boundary == "page":
        canvas.load_page({"segments": [stroke("new", 300)]})
    elif boundary == "view":
        canvas.board_view.zoom = 2
        canvas.view_changed()
    elif boundary == "settings":
        canvas.palm_eraser.configure({"enabled": False})
    elif boundary == "cancel":
        assert canvas.event(QEvent(QEvent.Type.TouchCancel))
    else:
        canvas.event(QEvent(QEvent.Type.Hide))
    before = main.page_signature(canvas.capture_page())
    # A delayed update/release must never erase in a new context or add ink.
    send(canvas, "Updated", 300)
    send(canvas, "Released", 300, area=None)
    assert main.page_signature(canvas.capture_page()) == before
    assert canvas.pending_undo is None
    assert canvas.palm_eraser.cursor is None
    if boundary == "undo":
        assert not canvas.undo_stack and len(canvas.redo_stack) == 1


@pytest.mark.parametrize("area", [None, (0, 0), (10, 20), (float("nan"), 90)])
def test_small_unknown_or_invalid_area_uses_normal_native_drawing(canvas, area):
    before = {segment["id"] for segment in canvas.all_segments}
    assert send(canvas, "Pressed", area=area)
    assert send(canvas, "Updated", area=area)
    assert send(canvas, "Released", area=None)
    assert not canvas.palm_eraser.active
    assert before <= {segment["id"] for segment in canvas.all_segments}
    assert not canvas._pointer_slots and len(canvas.undo_stack) == 1


def test_native_touch_recovers_after_small_contact_and_does_not_wait_for_mouse_synthesis(canvas):
    assert send(canvas, "Pressed", area=(5, 10))
    assert send(canvas, "Updated", area=(5, 10))
    assert send(canvas, "Released", area=(5, 10))
    start(canvas)
    send(canvas, "Released")
    assert not canvas.palm_eraser.active
    assert not canvas._pointer_slots and len(canvas.undo_stack) == 2


@pytest.mark.parametrize("kind", [QInputDevice.DeviceType.TouchPad, QInputDevice.DeviceType.Stylus, QInputDevice.DeviceType.Mouse])
def test_only_touchscreen_area_can_trigger_palm(canvas, kind):
    assert not canvas._handle_touch(Touch(AreaPoint("Pressed"), device=kind))
    canvas.test_time += .2
    assert not canvas._handle_touch(Touch(AreaPoint("Updated"), device=kind))
    assert len(canvas.all_segments) == 4


def test_second_contact_ends_palm_without_drawing_or_erasing(canvas):
    start(canvas)
    expected = main.page_signature(canvas.capture_page())
    assert canvas._handle_touch(Touch(AreaPoint("Stationary"), AreaPoint("Pressed", 300, contact_id=2)))
    assert canvas._handle_touch(Touch(AreaPoint("Updated", 300), AreaPoint("Updated", 200, contact_id=2)))
    assert canvas._handle_touch(Touch(AreaPoint("Released", 300), AreaPoint("Released", 200, contact_id=2)))
    assert main.page_signature(canvas.capture_page()) == expected
    assert not canvas._pointer_slots and len(canvas.undo_stack) == 1


def test_palm_remains_available_with_multitouch_writing_disabled(canvas):
    canvas.smart_multitouch_enabled = False
    start(canvas)
    send(canvas, "Released")
    assert len(canvas.all_segments) == 3


def test_document_coordinates_and_radius_follow_zoom(canvas):
    canvas.whiteboard_mode = True
    canvas.board_view.zoom, canvas.board_view.x, canvas.board_view.y = 2.0, 50.0, 60.0
    canvas.all_segments = [stroke("hit", 100), stroke("outside", 150)]
    send(canvas, "Pressed", 250, y=260)
    send(canvas, "Updated", 250, y=260)
    send(canvas, "Released", 250, y=260)
    assert [s["id"] for s in canvas.all_segments] == ["outside"]


def test_empty_palm_preserves_redo_and_does_not_create_undo(canvas):
    canvas.all_segments = []
    canvas.redo_stack = [{"unrelated": True}]
    start(canvas)
    send(canvas, "Released")
    assert canvas.redo_stack == [{"unrelated": True}] and not canvas.undo_stack


def test_inflight_mouse_stroke_is_never_mistaken_for_palm(canvas):
    event = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(100, 100), QPointF(100, 100),
        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    canvas.mousePressEvent(event)
    mouse_stroke = canvas.current_stroke_id
    assert mouse_stroke is not None
    send(canvas, "Pressed")
    send(canvas, "Updated")
    assert mouse_stroke in {segment["id"] for segment in canvas.all_segments}
    assert not canvas.palm_eraser.active
    assert canvas._pointer_slots


def test_preferences_validate_independently_and_default_to_disabled():
    from palm_eraser import normalize_preferences, config_from_preferences
    assert normalize_preferences(None) == {"enabled": False, "area": "medium", "sensitivity": "medium"}
    assert normalize_preferences({"enabled": "yes", "area": {}, "sensitivity": "high"}) == {
        "enabled": False, "area": "medium", "sensitivity": "high"}
    small = config_from_preferences({"enabled": True, "area": "small", "sensitivity": "high"})
    large = config_from_preferences({"enabled": True, "area": "large", "sensitivity": "low"})
    assert small.min_short_axis < large.min_short_axis
    assert small.confirm_seconds < large.confirm_seconds


def touch_mouse(kind, x=100):
    device = QPointingDevice("test digitizer", 123, QInputDevice.DeviceType.TouchScreen,
        QPointingDevice.PointerType.Finger,
        QInputDevice.Capability.Position | QInputDevice.Capability.Area, 10, 0)
    move, release = kind == QEvent.Type.MouseMove, kind == QEvent.Type.MouseButtonRelease
    event = QMouseEvent(kind, QPointF(x, 100), QPointF(x, 100),
        Qt.MouseButton.NoButton if move else Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton if release else Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier, device)
    return event, device  # Retain the device through the event dispatch.


def test_real_qt_touch_mouse_is_blocked_during_palm_and_after_release(canvas):
    start(canvas)
    before = main.page_signature(canvas.capture_page())
    for kind, callback in ((QEvent.Type.MouseButtonPress, canvas.mousePressEvent),
                            (QEvent.Type.MouseMove, canvas.mouseMoveEvent),
                            (QEvent.Type.MouseButtonRelease, canvas.mouseReleaseEvent)):
        event, device = touch_mouse(kind, 300)
        assert canvas._touch_synthesized(event)
        callback(event)
    assert main.page_signature(canvas.capture_page()) == before
    send(canvas, "Released")
    event, device = touch_mouse(QEvent.Type.MouseButtonRelease)
    assert canvas._touch_synthesized(event)
    assert len(canvas.undo_stack) == 1


def test_actual_touch_mouse_lead_stroke_is_discarded_but_real_ink_survives(canvas):
    # A Windows synthetic mouse press can precede the first Qt touch frame.
    canvas.palm_eraser.clock = main.time.perf_counter
    event, device = touch_mouse(QEvent.Type.MouseButtonPress)
    canvas.mousePressEvent(event)
    event, device = touch_mouse(QEvent.Type.MouseMove, 105)
    canvas.mouseMoveEvent(event)
    assert canvas.current_stroke_id is not None
    assert canvas._handle_touch(Touch(AreaPoint("Pressed", 105)))
    assert {s["id"] for s in canvas.all_segments} == {"left", "middle", "right", "far"}
    assert canvas.current_stroke_id is None and canvas.last_point is None
    assert not canvas.palm_eraser.active


def test_missing_area_capability_never_uses_a_reported_ellipse(canvas):
    for phase in ("Pressed", "Updated", "Released"):
        canvas.test_time += .2
        assert canvas._handle_touch(Touch(AreaPoint(phase), area=False))
    assert not canvas.palm_eraser.active
    assert not canvas._pointer_slots and len(canvas.undo_stack) == 1
    assert len(canvas.all_segments) >= 4


def test_pen_press_cancels_a_palm_and_preserves_its_undo(canvas):
    start(canvas)
    canvas.palm_eraser.pen_event(QEvent.Type.TabletPress)
    before = main.page_signature(canvas.capture_page())
    send(canvas, "Updated", 300)
    send(canvas, "Released", 300)
    assert main.page_signature(canvas.capture_page()) == before
    assert len(canvas.undo_stack) == 1
    assert send(canvas, "Pressed", 300)
    assert send(canvas, "Updated", 300)
    send(canvas, "Released", 300)
    assert not canvas.palm_eraser.active
    canvas.palm_eraser.pen_event(QEvent.Type.TabletRelease)
    assert send(canvas, "Pressed", 300)
    assert send(canvas, "Updated", 300)
    assert "right" not in [s["id"] for s in canvas.all_segments]


def test_touch_cancel_allows_a_new_gesture_without_old_finger_release(canvas):
    start(canvas)
    canvas.event(QEvent(QEvent.Type.TouchCancel))
    assert send(canvas, "Pressed", 300)
    assert send(canvas, "Updated", 300)
    send(canvas, "Released", 300)
    assert len(canvas.undo_stack) == 2


def test_palm_does_not_erase_original_image(canvas):
    image = QPixmap(60, 60)
    image.fill(QColor("blue"))
    canvas.image_items = [{"id": "image", "pos": QPointF(100, 100), "size": QSizeF(60, 60),
                           "rotation": 0., "pixmap": image}]
    start(canvas)
    send(canvas, "Released")
    assert len(canvas.image_items) == 1 and len(canvas.all_segments) == 3


def test_normal_eraser_setting_does_not_expand_palm_to_whole_stroke(canvas):
    canvas.eraser_type = "STROKE"
    canvas.all_segments = [stroke("shared", 100), stroke("shared", 900)]
    start(canvas)
    send(canvas, "Released")
    assert len(canvas.all_segments) == 1 and canvas.all_segments[0]["line"].x1() == 900
    assert canvas.eraser_type == "STROKE"


def test_disabling_mid_gesture_preserves_visible_edit_and_blocks_until_release(canvas):
    start(canvas)
    canvas.palm_eraser.configure({"enabled": False})
    canvas.palm_eraser.configure({"enabled": True})
    send(canvas, "Updated", 300)
    send(canvas, "Released", 300)
    assert len(canvas.all_segments) == 3 and len(canvas.undo_stack) == 1
    send(canvas, "Pressed", 300)
    send(canvas, "Updated", 300)
    send(canvas, "Released", 300)
    assert len(canvas.all_segments) == 2 and len(canvas.undo_stack) == 2


def test_palm_change_during_new_page_never_changes_old_or_new_page_on_late_update(canvas):
    canvas.enter_whiteboard()
    start(canvas)
    canvas.new_page()
    canvas.all_segments = [stroke("new-page", 300)]
    canvas.mark_content_changed()
    send(canvas, "Updated", 300)
    send(canvas, "Released", 300)
    assert [s["id"] for s in canvas.all_segments] == ["new-page"]
    assert not canvas.undo_stack
    canvas.switch_page(-1)
    assert [s["id"] for s in canvas.all_segments] == ["middle", "right", "far"]


def test_palm_reuses_local_erase_cache_without_scanning_large_distant_ink(canvas):
    from test_large_canvas_performance import NoFullScan, workload
    canvas.all_segments = NoFullScan(workload(60000))
    canvas.all_segments.append(stroke("local", 100))
    cache = canvas._stroke_geometry_cache
    cache.sync(canvas.all_segments, main.GROUPED_STYLES, canvas.segment_ink_radius)
    built = cache.parts_processed
    with patch.object(canvas, "capture_page", side_effect=AssertionError("Whole-page copy")):
        start(canvas)
        send(canvas, "Released")
    assert len(canvas.all_segments) == 60000 and cache.parts_processed == built
    assert len(canvas.undo_stack) == 1


def test_save_boundary_keeps_erasure_in_the_page_and_no_late_edit(canvas):
    canvas.enter_whiteboard()
    start(canvas)
    canvas.save_current_page()
    assert len(canvas.undo_stack) == 1
    assert [s["id"] for s in canvas.pages[canvas.current_page]["segments"]] == ["middle", "right", "far"]
    send(canvas, "Updated", 300)
    send(canvas, "Released", 300)
    assert len(canvas.all_segments) == 3 and len(canvas.undo_stack) == 1


def test_enabled_palm_keeps_two_finger_roaming_priority(canvas):
    canvas.enter_whiteboard()
    canvas.is_drawing_mode = False
    before = main.page_signature(canvas.capture_page())
    first = Touch(AreaPoint("Pressed", 100), AreaPoint("Pressed", 300, contact_id=2))
    assert canvas._handle_touch(first)
    shifted = Touch(AreaPoint("Updated", 120), AreaPoint("Updated", 320, contact_id=2))
    assert canvas._handle_touch(shifted)
    assert canvas.board_view.x == 20
    assert len(canvas.all_segments) == 4 and not canvas.undo_stack
