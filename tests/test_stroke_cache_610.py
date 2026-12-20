# SPDX-License-Identifier: GPL-3.0-or-later
"""Pixel-exact stroke cache verification, active appends, mutation/undo invalidation."""
import os
import math
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from unittest.mock import patch
from PyQt6.QtCore import QLine, QRectF, QPointF, Qt
from PyQt6.QtGui import QImage, QPainter, QPen, QColor, QTransform
import pytest
import main
from test_document_safety_610 import document


def segments(style, marker=False):
    pen = QPen(QColor(50, 110, 220, 100 if marker else 255), 10,
               Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    result = []
    # Interleave two contacts and include an erased gap; first-seen order matters.
    for index in range(15):
        for stroke in range(2):
            x = 15 + index * 8 + (12 if index > 7 else 0)
            item = {"line": QLine(x, 40+stroke*45, x+8, 44+stroke*45),
                    "pen": QPen(pen), "id": str(stroke), "marker": marker}
            if style != "pen": item.update(style=style, options={}, nib=30)
            result.append(item)
    return result


def render(canvas, cached=True, clip=None):
    image = QImage(210, 150, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("white"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if clip is not None: painter.setClipRect(clip)
    try:
        method = canvas.draw_segments if cached else canvas._draw_segments_uncached
        method(painter, canvas.all_segments, clip=clip)
    finally: painter.end()
    return image


@pytest.mark.parametrize("style", list(main.PEN_STYLES) + ["marker"])
@pytest.mark.parametrize("clip", [None, QRectF(40, 15, 45, 80)])
def test_cached_pixels_match_original_renderer(document, style, clip):
    _, canvas = document
    canvas.all_segments = segments("pen" if style == "marker" else style, style == "marker")
    expected = render(canvas, False, clip)
    assert render(canvas, True, clip) == expected
    assert render(canvas, True, clip) == expected


def test_warm_grouped_paths_reused_and_active_path_extends_only_new_parts(document):
    _, canvas = document
    canvas.all_segments = segments("pen", True)
    render(canvas)
    cache = canvas._stroke_geometry_cache
    built = cache.parts_processed
    commands = list(cache.commands)
    render(canvas)
    assert cache.parts_processed == built
    previous_path = commands[0].path
    line = QLine(160, 40, 170, 44)
    canvas.all_segments.append(dict(canvas.all_segments[0], line=line))
    render(canvas)
    assert cache.parts_processed == built + 1
    assert cache.commands[0].path is previous_path
    assert render(canvas) == render(canvas, False)


def test_bounds_match_legacy_and_cache_is_reused(document):
    _, canvas = document
    canvas.all_segments = segments("neon")
    first = canvas.object_bounds("0")
    cache = canvas._stroke_geometry_cache
    built = cache.parts_processed
    assert canvas.object_bounds("0") == first
    assert cache.parts_processed == built
    assert first == canvas._uncached_stroke_bounds("0")


def test_transform_erase_undo_and_page_switch_invalidate(document):
    _, canvas = document
    canvas.enter_whiteboard()
    canvas.all_segments = segments("dashed")
    canvas.mark_content_changed()
    original = render(canvas)
    canvas.push_undo()
    canvas.selected_ids = {"0"}
    canvas.move_selection(QPointF(17, 5))
    assert render(canvas) != original
    assert render(canvas) == render(canvas, False)
    assert canvas.undo()
    assert render(canvas) == original
    # A same-length replacement must not collide with cached identity.
    snapshot = canvas.capture_page()
    snapshot["segments"][0]["line"] = QLine(5, 5, 70, 10)
    canvas.load_page(snapshot)
    assert render(canvas) == render(canvas, False)
    canvas.all_segments = canvas.all_segments[3:]
    assert render(canvas) == render(canvas, False)


def test_same_length_in_place_mutation_with_revision_invalidates(document):
    _, canvas = document
    canvas.all_segments = segments("neon")
    render(canvas)
    canvas.all_segments[4]["line"] = QLine(40, 120, 190, 125)
    canvas.mark_content_changed()
    assert render(canvas) == render(canvas, False)


def test_variable_ink_pan_live_tip_and_partial_erase_preserve_pixels_and_order(document):
    _, canvas = document
    canvas.all_segments = segments('pen')
    for item in canvas.all_segments:
        item['ink'] = (8., 6.)
    cache = canvas._stroke_geometry_cache
    with patch.object(main, 'ink_outline', wraps=main.ink_outline) as build:
        before = render(canvas)
        assert build.call_count == 2
        assert render(canvas, clip=QRectF(1, 1, 200, 140)) == before
        assert build.call_count == 2
        tip = canvas.all_segments[-1]
        tip['ink'] = (12., 17.)
        cache.refresh_ink(canvas.all_segments, [tip], main.GROUPED_STYLES, canvas.segment_ink_radius)
        assert render(canvas) != before
        assert build.call_count == 3
    assert render(canvas) == render(canvas, False)
    built = cache.parts_processed
    canvas.eraser_type, canvas.eraser_size = 'CIRCLE', 12
    canvas.execute_erase(QPointF(18, 42))
    assert len(canvas.all_segments) < 30 and cache.parts_processed == built
    after = render(canvas)
    assert after == render(canvas, False)
    ordered = [command.segment['id'] for command, _ in cache.paint_commands(None)]
    assert ordered == ['1', '0']
    bounds = cache.bounds_for('0')
    cache.invalidate()
    assert render(canvas) == after and cache.bounds_for('0') == bounds


@pytest.fixture
def erase_canvas():
    from PyQt6.QtWidgets import QApplication
    from runtime_paths import RuntimeContext

    app = QApplication.instance()
    assert app is not None and app.platformName() == "offscreen"
    canvas = main.DrawingCanvas(None, runtime=RuntimeContext(main.RUNTIME_CONTEXT.paths, embedded=True))
    canvas.whiteboard_mode = True
    canvas.update = lambda *args: None
    assert not canvas.isVisible() and not canvas.runtime_context.desktop_capture
    return canvas


def variable_erase_segments(style="brush", version=3, case="middle"):
    pen = QPen(QColor(180, 50, 30, 145), 8)
    points = [(10 + 4 * i, round(80 + 28 * math.sin(i * .25))) for i in range(91)]
    ink = [dict(id="ink", line=QLine(*points[i], *points[i + 1]), pen=QPen(pen),
                ink=(4. + i % 5, 4. + (i + 1) % 5), style=style,
                options={} if version is None else {"ink_version": version}) for i in range(90)]
    removed = ink[44:46]
    if case == "tail":
        removed = ink[-2:]
    elif case == "dots":
        dots = [dict(ink[44], line=QLine(*points[44], *points[44]), ink=(12. + i % 7, 18.))
                for i in range(40)]
        ink[44:44] = dots
        removed = dots
    elif case == "bridge":
        ink[43]["line"] = QLine(*points[43], *points[45])
        ink[44]["line"] = QLine(points[45][0] + 20, points[45][1] + 30,
                                points[45][0] + 40, points[45][1] + 40)
        removed = [ink[44]]
    elif case == "fold":
        bend = (points[44][0] + 44, points[44][1] + 28)
        ink[43]["line"] = QLine(*points[43], *bend)
        ink[44]["line"] = QLine(*bend, *points[45])
        removed = [ink[44]]
    other_pen = QPen(QColor(30, 90, 200, 160), 10)
    other = [dict(id="other", line=QLine(10 + 4 * i, 90, 14 + 4 * i, 90),
                  pen=QPen(other_pen), ink=(7., 9.)) for i in range(90)]
    result = []
    for i, segment in enumerate(ink):
        result.append(segment)
        if i < len(other):
            result.append(other[i])
    return result, removed


def repaint_erase_ink(canvas, image=None, dirty=None, transform=None, cached=True):
    transform = QTransform() if transform is None else transform
    if image is None:
        image = QImage(420, 220, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(QColor("white"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    clip = None
    try:
        if dirty is not None:
            view_clip = transform.mapRect(QRectF(dirty.toAlignedRect())).toAlignedRect()
            painter.setClipRect(view_clip)
            clip = transform.inverted()[0].mapRect(QRectF(view_clip))
        painter.fillRect(image.rect(), QColor("white"))
        painter.setWorldTransform(transform)
        draw = canvas.draw_segments if cached else canvas._draw_segments_uncached
        draw(painter, canvas.all_segments, clip=clip)
    finally:
        painter.end()
    return image


def test_internal_erase_dirty_region_stays_local(erase_canvas):
    canvas = erase_canvas
    canvas.all_segments, removed = variable_erase_segments()
    before = repaint_erase_ink(canvas)
    cache = canvas._stroke_geometry_cache
    retained = cache.commands[0]
    processed = cache.parts_processed
    dirty = cache.remove_segments(canvas.all_segments, removed,
                                  main.GROUPED_STYLES, canvas.segment_ink_radius)
    assert dirty.width() < 100 and dirty.height() < 100
    assert cache.commands[0] is retained and cache.parts_processed == processed
    expected = repaint_erase_ink(canvas, cached=False)
    assert repaint_erase_ink(canvas, before, dirty) == expected
    assert repaint_erase_ink(canvas) == expected


@pytest.mark.parametrize("style,version", [("pen", None), ("pen", 3), ("brush", 2),
                                          ("fountain", 2), ("brush", 3), ("fountain", 3)])
@pytest.mark.parametrize("case", ["middle", "tail", "dots", "bridge", "fold"])
@pytest.mark.parametrize("zoom", [.65, 1., 1.6])
def test_erase_dirty_pixels_match_full_render(erase_canvas, style, version, case, zoom):
    canvas = erase_canvas
    canvas.all_segments, removed = variable_erase_segments(style, version, case)
    transform = QTransform()
    transform.translate(-12.5, 6.25)
    transform.scale(zoom, zoom)
    before = repaint_erase_ink(canvas, transform=transform)
    assert before == repaint_erase_ink(canvas, transform=transform, cached=False)
    cache = canvas._stroke_geometry_cache
    dirty = cache.remove_segments(canvas.all_segments, removed,
                                  main.GROUPED_STYLES, canvas.segment_ink_radius)
    expected = repaint_erase_ink(canvas, transform=transform, cached=False)
    assert repaint_erase_ink(canvas, before, dirty, transform) == expected
    assert repaint_erase_ink(canvas, transform=transform) == expected
    bounds = cache.bounds_for("ink")
    cache.invalidate()
    assert repaint_erase_ink(canvas, transform=transform) == expected
    assert cache.bounds_for("ink") == bounds


@pytest.mark.parametrize("first", ["stroke", "colour"])
def test_erase_first_part_keeps_full_dirty_region_for_compositing_order(erase_canvas, first):
    canvas = erase_canvas
    canvas.all_segments, _ = variable_erase_segments()
    ink = [segment for segment in canvas.all_segments if segment["id"] == "ink"]
    if first == "colour":
        for segment in ink[1::2]:
            segment["pen"] = QPen(QColor(40, 160, 50, 135), 8)
    removed = [ink[0 if first == "stroke" else 1]]
    before = repaint_erase_ink(canvas)
    cache = canvas._stroke_geometry_cache
    dirty = cache.remove_segments(canvas.all_segments, removed,
                                  main.GROUPED_STYLES, canvas.segment_ink_radius)
    assert dirty.width() >= 360
    expected = repaint_erase_ink(canvas)
    assert repaint_erase_ink(canvas, before, dirty) == expected
    assert repaint_erase_ink(canvas) == expected


@pytest.mark.parametrize("style", ["dashed", "neon", "marker"])
def test_erase_grouped_style_keeps_conservative_dirty_region(erase_canvas, style):
    canvas = erase_canvas
    canvas.all_segments, removed = variable_erase_segments()
    extra = segments("pen" if style == "marker" else style, style == "marker")
    for segment in extra:
        if segment["id"] == "0":
            segment["id"] = "ink"
    canvas.all_segments.extend(extra)
    before = repaint_erase_ink(canvas)
    cache = canvas._stroke_geometry_cache
    dirty = cache.remove_segments(canvas.all_segments, removed,
                                  main.GROUPED_STYLES, canvas.segment_ink_radius)
    assert dirty.width() >= 360
    expected = repaint_erase_ink(canvas, cached=False)
    assert repaint_erase_ink(canvas, before, dirty) == expected
    assert repaint_erase_ink(canvas) == expected


def test_erase_local_repaint_and_delta_undo_redo_restore_exact_pixels(erase_canvas):
    canvas = erase_canvas
    canvas.all_segments, _ = variable_erase_segments()
    original = repaint_erase_ink(canvas)
    signature = main.page_signature(canvas.capture_page())
    points = [QPointF(segment["line"].p1()) for segment in canvas.all_segments
              if segment["id"] == "ink"]
    dirty = []
    canvas.update = lambda rect: dirty.append(QRectF(rect))
    canvas.eraser_type, canvas.eraser_size = "CIRCLE", 18
    canvas.pending_undo = {canvas.DELTA_MARK: "erase", "samples": []}
    image = original.copy()
    for point in (points[44], points[64]):
        dirty.clear()
        canvas.execute_erase(point)
        assert len(dirty) == 1
        image = repaint_erase_ink(canvas, image, dirty[0])
        assert image == repaint_erase_ink(canvas, cached=False)
    erased = image.copy()
    canvas.update = lambda *args: None
    assert erased != original and canvas._finish_erase()
    assert len(canvas.undo_stack[-1]["samples"]) == 2
    canvas.update = lambda *args: None
    for _ in range(2):
        assert canvas.undo()
        assert main.page_signature(canvas.capture_page()) == signature
        assert repaint_erase_ink(canvas) == original
        cache = canvas._stroke_geometry_cache
        assert cache.indexed_segments(canvas.all_segments) == list(enumerate(canvas.all_segments))
        assert canvas.redo()
        assert repaint_erase_ink(canvas) == erased
        assert repaint_erase_ink(canvas) == repaint_erase_ink(canvas, cached=False)


@pytest.mark.parametrize("mixed", ["colour", "profile"])
def test_erase_mixed_ink_profile_keeps_full_dirty_region(erase_canvas, mixed):
    canvas = erase_canvas
    canvas.all_segments, removed = variable_erase_segments()
    ink = [segment for segment in canvas.all_segments if segment["id"] == "ink"]
    if mixed == "colour":
        for segment in ink[1::2]:
            segment["pen"] = QPen(QColor(40, 160, 50, 135), 8)
    else:
        ink[44]["style"], ink[44]["options"] = "fountain", {"ink_version": 2}
    before = repaint_erase_ink(canvas)
    cache = canvas._stroke_geometry_cache
    dirty = cache.remove_segments(canvas.all_segments, removed,
                                  main.GROUPED_STYLES, canvas.segment_ink_radius)
    assert dirty.width() >= 360
    expected = repaint_erase_ink(canvas)
    assert repaint_erase_ink(canvas, before, dirty) == expected
    cache.invalidate()
    assert repaint_erase_ink(canvas) == expected


def test_dense_real_ink_erase_repaint_matches_full_pixels(erase_canvas):
    canvas = erase_canvas
    canvas.resize(1280, 720)
    canvas.smart_shapes_enabled = False
    canvas.speed_width_enabled = True
    # Same production dynamics and erase trajectory as the independent benchmark;
    # this is pixel validation only, with no clocks or performance thresholds.
    for stroke in range(24):
        canvas.pen_style = ("brush", "fountain", "pen")[stroke % 3]
        canvas.pen_width = 8 + 2 * (stroke % 3)
        canvas.pen_color = QColor(30 + 25 * (stroke % 4), 70, 125, 190)
        phase = stroke * .17

        def point(index):
            t = phase + index * 2 * math.pi / 72
            return QPointF(640 + 420 * math.cos(t), 360 + 225 * math.sin(2 * t))

        canvas.current_pressure, canvas._ink_timestamp = .75, 1 + stroke * 2
        canvas._begin_stroke(point(0))
        for index in range(1, 73):
            canvas.current_pressure = .25 + .7 * (.5 + .5 * math.sin(index * .21 + phase))
            canvas._ink_timestamp = 1 + stroke * 2 + index / 120
            canvas.add_smooth_segments(point(index))
        canvas._finish_pointer_stroke()
    assert len(canvas.all_segments) > 16000

    def surface():
        return QImage(1280, 720, QImage.Format.Format_ARGB32_Premultiplied)

    image = repaint_erase_ink(canvas, surface())
    assert image == repaint_erase_ink(canvas, surface(), cached=False)
    updates = []
    canvas.update = lambda rect: updates.append(QRectF(rect))
    canvas.eraser_type, canvas.eraser_size = "CIRCLE", 26
    canvas.pending_undo = {canvas.DELTA_MARK: "erase", "samples": []}
    canvas.last_erase_point = QPointF(130, 360)
    for step in range(1, 45):
        updates.clear()
        canvas.execute_erase_path(QPointF(130 + step * 22, 360))
        dirty = QRectF()
        for rect in updates:
            dirty = dirty.united(rect)
        image = repaint_erase_ink(canvas, image, dirty)
        assert image == repaint_erase_ink(canvas, surface(), cached=False), step
