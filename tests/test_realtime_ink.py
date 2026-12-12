"""Visible ink must be stable on release and independent of GUI message backlog."""
import json
import math
from unittest.mock import patch

import pytest
from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QMouseEvent, QPainter

import main


@pytest.fixture
def canvas():
    c = main.DrawingCanvas(None)
    c.resize(800, 300)
    c.is_drawing_mode = True
    c.draw_state = "PEN"
    for style in ("pen", "fountain", "brush"):
        c.pen_style = style
        c.pen_width = 12
        c.pen_color = QColor("black")
    c.pen_style = "pen"
    c.smart_shapes_enabled = False
    c._speed_px_per_mm = 4.0
    return c


@pytest.mark.parametrize('reverse', [False, True])
def test_realtime_outline_caps_extend_outwards(reverse):
    from PyQt6.QtCore import QLineF
    from ink_stroke import ink_outline

    start, end = (80, 20) if reverse else (20, 80)
    outline = ink_outline([{'line': QLineF(start, 40, end, 40), 'ink': (12, 12)}])
    assert outline.contains(QPointF(16, 40))
    assert outline.contains(QPointF(84, 40))
    assert not outline.contains(QPointF(13, 40))
    assert not outline.contains(QPointF(87, 40))


def mouse(canvas, kind, x, y, timestamp):
    button = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton
    buttons = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton
    event = QMouseEvent(kind, QPointF(x, y), QPointF(x, y), button, buttons, Qt.KeyboardModifier.NoModifier)
    # PyQt exposes timestamp() but not Qt's C++ setTimestamp().
    event.timestamp = lambda: timestamp
    {QEvent.Type.MouseButtonPress: canvas.mousePressEvent,
     QEvent.Type.MouseMove: canvas.mouseMoveEvent,
     QEvent.Type.MouseButtonRelease: canvas.mouseReleaseEvent}[kind](event)


def render(canvas):
    image = QImage(800, 300, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.white)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    canvas.draw_segments(painter, canvas.all_segments)
    painter.end()
    return image


@pytest.mark.parametrize("style", ["fountain", "brush"])
def test_release_keeps_exactly_the_ink_already_displayed(canvas, style):
    canvas.pen_style = style
    mouse(canvas, QEvent.Type.MouseButtonPress, 40, 140, 1000)
    for i in range(1, 61):
        mouse(canvas, QEvent.Type.MouseMove, 40 + i * 7, 140 + 20 * math.sin(i / 10), 1000 + i * 12)
    before = render(canvas)
    mouse(canvas, QEvent.Type.MouseButtonRelease, 460, 140 + 20 * math.sin(6), 1730)
    assert render(canvas) == before, "抬笔改变了已显示的笔形"


@pytest.mark.parametrize("style", ["pen", "fountain", "brush"])
def test_event_timestamps_make_ink_independent_of_processing_delay(canvas, style):
    canvas.pen_style = style
    images = []
    for delay in (.002, .020):
        canvas.all_segments = []
        with patch.object(main.time, "perf_counter", return_value=100):
            mouse(canvas, QEvent.Type.MouseButtonPress, 40, 140, 1000)
        for i in range(1, 61):
            with patch.object(main.time, "perf_counter", return_value=100 + i * delay):
                mouse(canvas, QEvent.Type.MouseMove, 40 + i * 7, 140 + 20 * math.sin(i / 10), 1000 + i * 12)
        images.append(render(canvas))
        canvas.finish_active_ink()
    assert images[0] == images[1], "同一输入轨迹因消息处理快慢改变了笔迹"


@pytest.mark.parametrize("style", ["fountain", "brush"])
def test_pen_down_is_visible_without_waiting_for_a_second_event(canvas, style):
    canvas.pen_style = style
    blank = render(canvas)
    with patch.object(canvas, "update") as repaint:
        mouse(canvas, QEvent.Type.MouseButtonPress, 40, 140, 1000)
    assert repaint.called, "落笔必须主动安排刷新，不能等别的窗口事件"
    assert render(canvas) != blank, "落笔后必须立即有墨，不能等移动才显示"


def draw(canvas, style="fountain", y=140):
    canvas.pen_style = style
    mouse(canvas, QEvent.Type.MouseButtonPress, 40, y, 1000)
    for i in range(1, 61):
        mouse(canvas, QEvent.Type.MouseMove, 40 + i * 7, y + 20 * math.sin(i / 10), 1000 + i * 12)


def test_only_short_tip_changes_as_writing_continues(canvas):
    draw(canvas, "brush")
    stable = [main.clone_segment(s) for s in canvas.all_segments if s["line"].x2() < 400]
    mouse(canvas, QEvent.Type.MouseMove, 490, 150, 1740)
    assert canvas.all_segments[:len(stable)] == stable
    widths = canvas.all_segments[-1]["ink"]
    assert widths[1] < max(s["pen"].widthF() for s in stable) * .4


def test_roundtrip_undo_redo_and_cached_export_keep_same_image(canvas, tmp_path):
    from persistence import atomic_write_json, make_project_data, normalize_project_data
    draw(canvas)
    canvas._finish_pointer_stroke()
    before = render(canvas)
    saved = main.serialize_page(canvas.capture_page())
    path = tmp_path / "ink.msdraw"
    atomic_write_json(path, make_project_data(pages=[saved], current_page=0, whiteboard_mode=True,
                                            board_style="WHITE", app_version="6.5.0-beta.1"))
    project = normalize_project_data(json.loads(path.read_text(encoding="utf-8")))
    canvas.all_segments = main.deserialize_page(project["pages"][0])["segments"]
    assert render(canvas) == before
    image = QImage(800, 300, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.white)
    p = QPainter(image); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    canvas.draw_segments(p, [main.clone_segment(s) for s in canvas.all_segments]); p.end()
    assert image == before
    canvas.undo()
    assert not canvas.all_segments
    canvas.redo()
    assert render(canvas) == before


def test_clipped_paint_matches_full_paint_near_turns(canvas):
    draw(canvas)
    before = render(canvas)
    for rect in [QRectF(180, 120, 25, 45), QRectF(450, 120, 30, 40), QRectF(40, 135, 20, 30)]:
        image = QImage(800, 300, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.white)
        p = QPainter(image); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setClipRect(rect)
        canvas.draw_segments(p, canvas.all_segments, rect); p.end()
        assert image.copy(rect.toRect()) == before.copy(rect.toRect())


def test_native_tablet_preserves_pressure_and_does_not_duplicate_mouse_ink(canvas):
    from PyQt6.QtGui import QInputDevice, QPointingDevice, QTabletEvent
    device = QPointingDevice("test pen", 42, QInputDevice.DeviceType.Stylus,
        QPointingDevice.PointerType.Pen, QInputDevice.Capability.Position | QInputDevice.Capability.Pressure, 1, 3)
    canvas.pen_style = "fountain"
    def send(kind, x, pressure, stamp):
        event = QTabletEvent(kind, device, QPointF(x, 130), QPointF(x, 130), pressure, 0, 0, 0., 0., 0.,
            Qt.KeyboardModifier.NoModifier, Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton if kind == QEvent.Type.TabletRelease else Qt.MouseButton.LeftButton)
        event.timestamp = lambda: stamp
        canvas.tabletEvent(event)
    send(QEvent.Type.TabletPress, 40, .25, 1000)
    assert canvas.current_pressure == pytest.approx(.25)
    send(QEvent.Type.TabletMove, 150, .8, 1100)
    assert canvas.current_pressure == pytest.approx(.8)
    before = render(canvas)
    send(QEvent.Type.TabletRelease, 150, 0., 1120)
    assert render(canvas) == before
    assert len(canvas.undo_stack) == 1


def test_two_contacts_do_not_share_filter_or_tail(canvas):
    canvas.pen_style = "brush"
    for key, y in [(1, 70), (2, 210)]:
        canvas._pointer_press(key, QPointF(40, y), 1., 1.)
    for i in range(1, 31):
        canvas._pointer_move(1, QPointF(40+i*10, 70), .3, 1+i*.01)
        canvas._pointer_move(2, QPointF(40+i*10, 210), 1., 1+i*.02)
    slots = canvas._pointer_slots
    assert slots[1]["_live_ink"] is not slots[2]["_live_ink"]
    ids = [slots[k]["current_stroke_id"] for k in (1, 2)]
    widths = [max(s["pen"].widthF() for s in canvas.all_segments if s["id"] == sid) for sid in ids]
    assert widths[1] > widths[0] * 1.2
    before = render(canvas)
    canvas._pointer_release(1, QPointF(340, 70), 1.4)
    canvas._pointer_release(2, QPointF(340, 210), 1.7)
    assert render(canvas) == before


def test_eraser_does_not_reconnect_cut_outline(canvas):
    draw(canvas)
    canvas._finish_pointer_stroke()
    before = render(canvas)
    canvas.draw_state = "ERASER"
    canvas.eraser_type = "CIRCLE"
    canvas.eraser_size = 28
    canvas.execute_erase(QPointF(250, 140 + 20 * math.sin(3)))
    cut = render(canvas)
    assert cut != before
    assert cut.pixelColor(250, round(140 + 20 * math.sin(3))).lightness() > 245


def test_eps_exports_the_same_variable_width_outline(canvas):
    from eps_export import _eps_lines
    from ink_stroke import ink_outline
    draw(canvas)
    saved = main.serialize_page(canvas.capture_page())
    output = _eps_lines(saved, 800, 300, "WHITE", {})
    assert any(line.endswith("curveto") for line in output)
    assert "fill" in output
    path = ink_outline(canvas.all_segments)
    assert path.boundingRect().width() > 400


def test_float_widths_and_speed_off_keep_pressure_for_fountain(canvas):
    canvas.pen_style = "fountain"
    canvas.speed_width_enabled = False
    widths = []
    for pressure in (.2, 1.):
        canvas.all_segments = []
        canvas.pen_style = "fountain"
        canvas.current_pressure = pressure
        canvas._ink_timestamp = 1.
        canvas._begin_stroke(QPointF(40, 140))
        for i in range(1, 40):
            canvas._ink_timestamp = 1. + i*.01
            canvas.add_smooth_segments(QPointF(40+i*7, 140))
        widths.append(max(s["pen"].widthF() for s in canvas.all_segments))
        canvas._finish_pointer_stroke()
    assert widths[1] > widths[0] * 1.7
    assert any(w != round(w) for s in canvas.all_segments for w in s["ink"])


@pytest.mark.parametrize("path", [((60, 80), (300, 80), (60, 80)),
    ((60, 80), (300, 80), (65, 85)), ((60, 80), (180, 170), (300, 80), (180, 170), (60, 80))])
def test_retracing_a_stroke_does_not_cut_holes_in_the_ink(canvas, path):
    canvas.pen_style = "brush"
    canvas.pen_width = 24
    mouse(canvas, QEvent.Type.MouseButtonPress, *path[0], 1000)
    mouse(canvas, QEvent.Type.MouseMove, *path[1], 1120)
    before = render(canvas)
    for i, p in enumerate(path[2:]):
        mouse(canvas, QEvent.Type.MouseMove, *p, 1240+i*120)
    after = render(canvas)
    # Leave the short live tip out; retracing must not punch transparent holes
    # into the stable body already drawn on the way out.
    for y in range(60, 180):
        for x in range(75, 140):
            if before.pixelColor(x, y).lightness() < 30:
                assert after.pixelColor(x, y).lightness() < 100


@pytest.mark.parametrize("width", [4, 40, 100])
def test_partial_repaints_of_wide_turns_match_whole_canvas(canvas, width):
    canvas.pen_style = "brush"
    canvas.pen_width = width
    draw(canvas, "brush")
    full = render(canvas)
    for x, y in [(75, 135), (160, 152), (241, 133), (315, 145), (423, 130)]:
        rect = QRectF(x, y, 15, 15)
        image = QImage(800, 300, QImage.Format.Format_ARGB32_Premultiplied); image.fill(Qt.GlobalColor.white)
        p = QPainter(image); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setClipRect(rect)
        canvas.draw_segments(p, canvas.all_segments, rect); p.end()
        assert image.copy(rect.toRect()) == full.copy(rect.toRect())


def test_self_crossing_stroke_is_filled_at_the_crossing(canvas):
    canvas.pen_style = "brush"
    canvas.pen_width = 24
    points = [(80, 70), (240, 200), (80, 200), (240, 70)]
    mouse(canvas, QEvent.Type.MouseButtonPress, *points[0], 1000)
    for i, point in enumerate(points[1:]):
        mouse(canvas, QEvent.Type.MouseMove, *point, 1120+i*120)
    image = render(canvas)
    assert image.pixelColor(160, 135).lightness() < 50, "交叉处不应镂空"


def test_semitransparent_stroke_keeps_one_opacity_at_self_crossing(canvas):
    canvas.pen_style = "brush"
    canvas.pen_width = 24
    canvas.pen_color = QColor(0, 0, 0, 128)
    points = [(80, 70), (240, 200), (80, 200), (240, 70)]
    mouse(canvas, QEvent.Type.MouseButtonPress, *points[0], 1000)
    for i, point in enumerate(points[1:]):
        mouse(canvas, QEvent.Type.MouseMove, *point, 1120+i*120)
    image = render(canvas)
    assert 120 <= image.pixelColor(160, 135).lightness() <= 135


def test_interleaved_contacts_render_like_separate_strokes(canvas):
    canvas.pen_style = "brush"
    canvas.pen_color = QColor(0, 0, 0, 128)
    for key, y in [(1, 70), (2, 210)]:
        canvas._pointer_press(key, QPointF(40, y), 1., 1.)
    for i in range(1, 61):
        for key, y in [(1, 70), (2, 210)]:
            canvas._pointer_move(key, QPointF(40+i*5, y+10*math.sin(i/10)), 1., 1+i*.01)
    ids = [canvas._pointer_slots[k]["current_stroke_id"] for k in (1, 2)]
    interleaved = render(canvas)
    ordered = [s for sid in ids for s in canvas.all_segments if s["id"] == sid]
    canvas.all_segments = ordered
    assert render(canvas) == interleaved, "交错到达的触控点不能把笔身拆出一串接缝"


def test_selection_transforms_preserve_the_ink_profile(canvas):
    draw(canvas)
    canvas._finish_pointer_stroke()
    before = render(canvas)
    canvas.selected_ids = {canvas.all_segments[0]["id"]}
    original = canvas.capture_selection_state()
    widths = [s["ink"] for s in canvas.all_segments]
    canvas.move_selection(QPointF(25, 15))
    canvas.rotate_selection(20)
    assert [s["ink"] for s in canvas.all_segments] == widths
    canvas.scale_selection(1.4)
    for old, segment in zip(widths, canvas.all_segments):
        assert segment["ink"] == pytest.approx([w*1.4 for w in old])
    canvas.restore_selection_state(original)
    assert render(canvas) == before


def test_selection_width_preserves_taper_and_continuity(canvas):
    draw(canvas)
    canvas._finish_pointer_stroke()
    canvas.selected_ids = {canvas.all_segments[0]["id"]}
    widths = [s["ink"] for s in canvas.all_segments]
    maximum = max(max(w) for w in widths)
    canvas.apply_selection_width(18)
    for old, segment in zip(widths, canvas.all_segments):
        assert segment["ink"] == pytest.approx([w*18/maximum for w in old]), "调粗应等比保留整笔笔锋"
    for a, b in zip(canvas.all_segments, canvas.all_segments[1:]):
        assert a["ink"][1] == pytest.approx(b["ink"][0])


def test_page_replacement_clears_live_filter_and_restarts_contact(canvas):
    draw(canvas)
    canvas.load_page({"segments": [], "texts": [], "shapes": []})
    assert canvas._live_ink is None
    assert canvas.current_stroke_id is None
    mouse(canvas, QEvent.Type.MouseMove, 500, 140, 1800)
    assert all(s["line"].x1() >= 499 for s in canvas.all_segments)


def test_same_timed_curve_at_different_input_rates_has_similar_width(canvas):
    from ink_stroke import RealtimeStroke
    from statistics import median
    medians = []
    for rate in (60, 120, 240):
        stroke = RealtimeStroke(QPointF(0, 0), 10, "pen", {}, True, 1., 1., 4.)
        widths = []
        for i in range(1, rate+1):
            t = i/rate
            position = QPointF(300*t, 20*math.sin(4*t))
            samples = stroke.add(position, 1., 1.+t)
            assert math.hypot(stroke.point[0]-position.x(), stroke.point[1]-position.y()) <= .501
            widths.extend(s[5] for s in samples if t > .2)
        medians.append(median(widths))
    assert max(medians)-min(medians) < .12


def test_stationary_samples_and_bad_timestamps_do_not_grow_ink():
    from ink_stroke import RealtimeStroke
    stroke = RealtimeStroke(QPointF(40, 80), 10, "brush", {}, True, 1., 1., 4.)
    for i in range(1000):
        assert not stroke.add(QPointF(40+.03*math.sin(i), 80), 1., 1+i*.001)
    for i, timestamp in enumerate((1., .9, 3., 3., None)):
        samples = stroke.add(QPointF(50+i*20, 80), 1., timestamp)
        assert samples and all(math.isfinite(v) for s in samples for v in s)
        assert all(0 < s[4] < 20 and 0 < s[5] < 20 for s in samples)


def test_fine_movements_at_high_zoom_still_follow_the_pen():
    from ink_stroke import RealtimeStroke
    stroke = RealtimeStroke(QPointF(0, 0), 10, "pen", {}, True, 1., 1., 4., max_lag=.025)
    assert stroke.add(QPointF(.1, 0), 1., 1.01)
    assert abs(stroke.point[0]-.1) <= .0251


def test_resuming_after_a_pause_does_not_invent_a_fast_movement():
    from ink_stroke import RealtimeStroke
    stroke = RealtimeStroke(QPointF(0, 0), 10, "pen", {}, True, 1., 1., 4.)
    stroke.add(QPointF(100, 0), 1., 1.1)
    stroke.add(QPointF(101, 0), 1., 3.1)
    assert stroke.speed < 1.


def test_pen_mouse_fallback_works_before_any_native_tablet_event(canvas):
    from PyQt6.QtGui import QInputDevice, QPointingDevice
    device = QPointingDevice("mouse-only pen", 47, QInputDevice.DeviceType.Stylus,
        QPointingDevice.PointerType.Pen, QInputDevice.Capability.Position, 1, 1)
    event = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(40, 130), QPointF(40, 130),
        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, device)
    canvas.mousePressEvent(event)
    assert canvas.all_segments, "只提供鼠标事件的笔驱动也必须能写"


def test_native_pen_side_button_does_not_split_a_stroke(canvas):
    from PyQt6.QtGui import QInputDevice, QPointingDevice, QTabletEvent
    device = QPointingDevice("barrel pen", 43, QInputDevice.DeviceType.Stylus,
        QPointingDevice.PointerType.Pen, QInputDevice.Capability.Position | QInputDevice.Capability.Pressure, 1, 3)
    canvas.pen_style = "fountain"
    def send(kind, x, button, buttons):
        event = QTabletEvent(kind, device, QPointF(x, 130), QPointF(x, 130), .6, 0, 0, 0., 0., 0.,
            Qt.KeyboardModifier.NoModifier, button, buttons)
        canvas.tabletEvent(event)
    left, right, none = Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton, Qt.MouseButton.NoButton
    send(QEvent.Type.TabletPress, 40, left, left)
    sid = canvas.current_stroke_id
    send(QEvent.Type.TabletMove, 100, none, left)
    send(QEvent.Type.TabletPress, 100, right, left | right)
    send(QEvent.Type.TabletRelease, 100, right, left)
    assert canvas.current_stroke_id == sid and not canvas.undo_stack
    send(QEvent.Type.TabletMove, 180, none, left)
    send(QEvent.Type.TabletRelease, 180, left, none)
    assert len(canvas.undo_stack) == 1
    count = len(canvas.all_segments)
    synthetic = QMouseEvent(QEvent.Type.MouseMove, QPointF(240, 130), QPointF(240, 130), none, left,
                            Qt.KeyboardModifier.NoModifier, device)
    canvas.mouseMoveEvent(synthetic)
    assert len(canvas.all_segments) == count


@pytest.mark.parametrize("width", [3, 24, 90])
def test_live_dirty_repaints_match_full_render_at_each_turn(canvas, width):
    canvas.pen_style = "brush"
    canvas.pen_width = width
    canvas.pen_color = QColor(0, 0, 0, 128)
    accumulated = render(canvas)
    for i in range(50):
        x, y = 80+i*9, 140+50*math.sin(i*.3)
        kind = QEvent.Type.MouseButtonPress if i == 0 else QEvent.Type.MouseMove
        with patch.object(canvas, "update") as repaint:
            mouse(canvas, kind, x, y, 1000+i*12)
        dirty = QRectF()
        for call in repaint.call_args_list:
            dirty = dirty.united(QRectF(call.args[0]) if call.args else QRectF(0, 0, 800, 300))
        painter = QPainter(accumulated)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setClipRect(dirty)
        painter.fillRect(dirty, Qt.GlobalColor.white)
        canvas.draw_segments(painter, canvas.all_segments, dirty)
        painter.end()
        assert accumulated == render(canvas), f"第 {i} 个输入点留下残影或接缝"


def test_clipping_overlapping_interleaved_strokes_keeps_their_layer_order(canvas):
    canvas.pen_style = "brush"
    canvas.pen_width = 32
    canvas.pen_color = QColor("#cc2255")
    canvas._pointer_press(1, QPointF(40, 70), 1., 1.)
    canvas.pen_color = QColor("#2244cc")
    canvas._pointer_press(2, QPointF(220, 110), 1., 1.)
    for i in range(1, 31):
        canvas.pen_color = QColor("#cc2255")
        canvas._pointer_move(1, QPointF(40+i*8, 70+i*2), 1., 1+i*.01)
        canvas.pen_color = QColor("#2244cc")
        canvas._pointer_move(2, QPointF(220+i*2, 110+i), 1., 1+i*.01)
    full = render(canvas)
    rect = QRectF(218, 108, 42, 35)
    image = QImage(800, 300, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.white)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setClipRect(rect)
    canvas.draw_segments(p, canvas.all_segments, rect)
    p.end()
    assert image.copy(rect.toRect()) == full.copy(rect.toRect())


@pytest.mark.parametrize("widths", [[True, 2], [float("nan"), 2], [1, float("inf")],
    [0, 2], [-1, 2], [10**500, 2], [1], "invalid", None])
def test_malformed_ink_metadata_falls_back_to_legacy_geometry(widths):
    page = main.deserialize_page({"segments": [{"p1": [20, 20], "p2": [80, 30],
        "width": 4, "color": "#000000", "style": "fountain", "ink": widths}]})
    assert "ink" not in page["segments"][0]
    assert page["segments"][0]["pen"].widthF() == 4


@pytest.mark.parametrize("zoom", [.35, 1.25, 4.0])
def test_fractional_zoom_clips_match_full_ink(canvas, zoom):
    from PyQt6.QtGui import QTransform
    draw(canvas, "brush")
    transform = QTransform().translate(20, 120-140*zoom).scale(zoom, zoom)
    inverse, _ = transform.inverted()
    def paint(rect=None):
        image = QImage(800, 300, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.white)
        p = QPainter(image)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if rect is not None:
            p.setClipRect(rect)
        p.setWorldTransform(transform)
        canvas.draw_segments(p, canvas.all_segments, None if rect is None else inverse.mapRect(rect))
        p.end()
        return image
    full = paint()
    for rect in (QRectF(150, 105, 35, 30), QRectF(180, 100, 45, 45)):
        assert paint(rect).copy(rect.toRect()) == full.copy(rect.toRect())
