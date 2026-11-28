# SPDX-License-Identifier: GPL-3.0-or-later
"""Eraser input records removed content instead of copying a distant whole page."""
from time import perf_counter
from unittest.mock import patch

import pytest
from PyQt6.QtCore import QEvent, QLineF, QPointF, QRectF, QSizeF, Qt
from PyQt6.QtGui import QColor, QMouseEvent, QPen, QPixmap

import main
from test_document_safety_610 import document
from test_large_canvas_performance import workload
from test_eraser_drag import frame


def pointer(canvas, kind, x, y):
    point = QPointF(x, y)
    move = kind == QEvent.Type.MouseMove
    event = QMouseEvent(kind, point, point,
        Qt.MouseButton.NoButton if move else Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier)
    method = {QEvent.Type.MouseButtonPress: canvas.mousePressEvent,
              QEvent.Type.MouseMove: canvas.mouseMoveEvent,
              QEvent.Type.MouseButtonRelease: canvas.mouseReleaseEvent}[kind]
    method(event)


@pytest.mark.parametrize("eraser_type", ["CIRCLE", "STROKE"])
def test_eraser_pointer_transaction_does_not_clone_distant_page(document, eraser_type):
    _, canvas = document
    canvas.enter_whiteboard()
    canvas.draw_state = "ERASER"
    canvas.eraser_type = eraser_type
    canvas.all_segments = workload(60000)
    canvas.all_segments.append({"id": "local", "pen": QPen(QColor("red"), 3),
                                "line": QLineF(10, 10, 30, 10)})
    cache = canvas._stroke_geometry_cache
    cache.sync(canvas.all_segments, main.GROUPED_STYLES, canvas.segment_ink_radius)
    built = cache.parts_processed
    with patch.object(canvas, "capture_page", wraps=canvas.capture_page) as capture:
        start = perf_counter()
        pointer(canvas, QEvent.Type.MouseButtonPress, 20, 10)
        press_ms = (perf_counter() - start) * 1000
        start = perf_counter()
        pointer(canvas, QEvent.Type.MouseButtonRelease, 20, 10)
        release_ms = (perf_counter() - start) * 1000
        print(f"\nERASER_TRANSACTION {eraser_type} press_ms={press_ms:.3f} release_ms={release_ms:.3f} page_copies={capture.call_count}")
        assert capture.call_count == 0, "A local erase must never clone/serialize the whole page"
    assert len(canvas.all_segments) == 60000
    assert len(canvas.undo_stack) == 1
    assert canvas._is_delta(canvas.undo_stack[-1])
    assert canvas._ink_page_pending
    cache.sync(canvas.all_segments, main.GROUPED_STYLES, canvas.segment_ink_radius)
    assert cache.parts_processed == built
    canvas.flush_pending_snapshot()
    assert len(canvas.pages[0]["segments"]) == 60000
    assert canvas.undo() and len(canvas.all_segments) == 60001
    assert canvas.redo() and len(canvas.all_segments) == 60000


def stroke(name, x, y, *, marker=False):
    return {"id": name, "pen": QPen(QColor(20, 70, 150, 110), 6),
            "line": QLineF(x, y, x + 20, y), "marker": marker}


@pytest.mark.parametrize("eraser_type", ["CIRCLE", "STROKE"])
def test_multiple_erase_samples_restore_interleaved_strokes_and_pixels(document, eraser_type):
    _, canvas = document
    canvas.draw_state, canvas.eraser_type, canvas.eraser_size = "ERASER", eraser_type, 12
    canvas.all_segments = [stroke("A", 10, 10, marker=True), stroke("B", 10, 80, marker=True),
        stroke("A", 10, 80, marker=True), stroke("C", 140, 80), stroke("A", 400, 20, marker=True),
        stroke("D", 10, 160), stroke("E", 500, 200)]
    before = main.page_signature(canvas.capture_page())
    before_image = frame(canvas)
    pointer(canvas, QEvent.Type.MouseButtonPress, 20, 10)
    for point in ((150, 80), (20, 160), (20, 160)):
        canvas.execute_erase(QPointF(*point))
    pointer(canvas, QEvent.Type.MouseButtonRelease, 20, 160)
    after = main.page_signature(canvas.capture_page())
    after_image = frame(canvas)
    assert before != after
    assert len(canvas.undo_stack) == 1
    assert len(canvas.undo_stack[-1]["samples"]) == 3, "Empty samples need no undo storage"
    for _ in range(3):
        assert canvas.undo()
        assert main.page_signature(canvas.capture_page()) == before
        assert frame(canvas) == before_image == frame(canvas, cached=False)
        assert canvas.redo()
        assert main.page_signature(canvas.capture_page()) == after
        assert frame(canvas) == after_image == frame(canvas, cached=False)


@pytest.mark.parametrize("preserve_image", [True, False])
def test_erase_history_retains_shapes_text_images_and_snapshot_order(document, preserve_image):
    _, canvas = document
    canvas.enter_whiteboard()
    canvas.draw_state, canvas.eraser_size = "ERASER", 16
    canvas.panel.preserve_original_images = preserve_image
    canvas.background_template, canvas.background_options = "pinyin", {"spacing": 48}
    canvas.all_segments = [stroke("local", 10, 10), stroke("remote", 500, 400)]
    canvas.shape_items = [{"id": "rectangle", "type": "RECT", "kind": "rect",
        "rect": QRectF(20, 10, 50, 40), "color": QColor("red"), "width": 3, "rotation": 0.0}]
    canvas.text_items = [{"id": "text", "pos": QPointF(10, 10), "text": "preserved text",
                          "color": QColor("black"), "size": 24, "width": 1}]
    pixmap = QPixmap(40, 40)
    pixmap.fill(QColor("blue"))
    canvas.image_items = [{"id": "image", "pos": QPointF(20, 10), "size": QSizeF(40, 40),
                           "rotation": 0.0, "pixmap": pixmap}]
    before = main.page_signature(canvas.capture_page())
    pointer(canvas, QEvent.Type.MouseButtonPress, 20, 10)
    pointer(canvas, QEvent.Type.MouseButtonRelease, 20, 10)
    assert not canvas.shape_items and not canvas.text_items
    assert len(canvas.image_items) == int(preserve_image)
    erased = main.page_signature(canvas.capture_page())
    canvas.set_board_background("staff", {"spacing": 30})  # A later whole-page snapshot.
    assert canvas.undo() and main.page_signature(canvas.capture_page()) == erased
    assert canvas.undo() and main.page_signature(canvas.capture_page()) == before
    assert canvas.redo() and main.page_signature(canvas.capture_page()) == erased
    assert canvas.redo() and canvas.background_template == "staff"


def test_blank_erase_does_not_change_history_dirty_flag_or_redo(document):
    panel, canvas = document
    canvas.enter_whiteboard()
    canvas.set_board_background("staff")
    assert canvas.undo()
    panel.project_dirty = False
    redo = list(canvas.redo_stack)
    canvas.draw_state = "ERASER"
    with patch.object(canvas, "capture_page", wraps=canvas.capture_page) as capture:
        pointer(canvas, QEvent.Type.MouseButtonPress, 20, 10)
        pointer(canvas, QEvent.Type.MouseButtonRelease, 20, 10)
        assert capture.call_count == 0
    assert not canvas.undo_stack and canvas.redo_stack == redo
    assert not panel.project_dirty and not canvas._ink_page_pending


@pytest.mark.parametrize("boundary", ["tool", "undo", "save", "page"])
def test_erasure_survives_tool_save_and_page_boundaries(document, tmp_path, boundary):
    panel, canvas = document
    canvas.enter_whiteboard()
    canvas.draw_state = "ERASER"
    canvas.all_segments = [stroke("local", 10, 10), stroke("remote", 500, 400)]
    pointer(canvas, QEvent.Type.MouseButtonPress, 20, 10)
    assert [part["id"] for part in canvas.all_segments] == ["remote"]
    if boundary == "undo":
        assert canvas.undo()  # Undo even if the pointer hasn't released yet.
        assert len(canvas.all_segments) == 2
        pointer(canvas, QEvent.Type.MouseButtonRelease, 20, 10)
        assert not canvas.undo_stack and len(canvas.redo_stack) == 1
        return
    if boundary == "tool":
        panel.set_tool("PEN", panel.btn_pen)
        assert canvas.pending_undo is None
        assert canvas.undo() and len(canvas.all_segments) == 2
        return
    pointer(canvas, QEvent.Type.MouseButtonRelease, 20, 10)
    if boundary == "page":
        canvas.new_page()
        canvas.switch_page(-1)
        assert [part["id"] for part in canvas.all_segments] == ["remote"]
    else:
        path = tmp_path / "erased.msd"
        assert panel.save_project(str(path))
        data = main.read_json_maybe_gz(str(path))
        assert [part["id"] for part in data["pages"][0]["segments"]] == ["remote"]


def test_selected_stroke_erase_does_not_scan_unrelated_ink(document):
    from test_large_canvas_performance import NoFullScan
    _, canvas = document
    canvas.draw_state = "ERASER"
    canvas.all_segments = NoFullScan(workload())
    canvas.all_segments.append(stroke("local", 10, 10))
    canvas.selected_ids = {"local"}
    canvas._stroke_geometry_cache.sync(canvas.all_segments, main.GROUPED_STYLES, canvas.segment_ink_radius)
    pointer(canvas, QEvent.Type.MouseButtonPress, 20, 10)
    pointer(canvas, QEvent.Type.MouseButtonRelease, 20, 10)
    assert not canvas.selected_ids and len(canvas.all_segments) == 10000


def test_erase_redo_after_interleaved_stroke_undo_removes_the_same_parts(document):
    _, canvas = document
    a1, b1, a2, b2 = (stroke("A", 10, 10), stroke("B", 110, 10),
                       stroke("A", 210, 10), stroke("B", 310, 10))
    canvas.all_segments = [a1, b1, a2, b2]
    canvas.commit_stroke_delta("B", [b1, b2])  # The last completed contact.
    before = main.page_signature(canvas.capture_page())
    canvas.draw_state, canvas.eraser_size = "ERASER", 12
    pointer(canvas, QEvent.Type.MouseButtonPress, 220, 10)
    pointer(canvas, QEvent.Type.MouseButtonRelease, 220, 10)
    after = main.page_signature(canvas.capture_page())
    assert canvas.undo() and canvas.undo()
    assert canvas.redo()
    assert main.page_signature(canvas.capture_page()) == before
    assert canvas.redo()
    assert main.page_signature(canvas.capture_page()) == after


def test_shape_recognition_undo_keeps_interleaved_ink_order_for_erase_redo(document):
    _, canvas = document
    a1, b1, a2, b2 = (stroke("A", 10, 10), stroke("B", 110, 10),
                       stroke("A", 210, 10), stroke("B", 310, 10))
    canvas.all_segments = [a1, b1, a2, b2]
    canvas._stroke_uses_delta = True
    canvas.finish_smart_stroke("A", [(10 + 10 * i, 10) for i in range(22)])
    assert len(canvas.shape_items) == 1
    canvas.finish_active_ink()  # End the recognized contact before selecting the eraser.
    before = main.page_signature(canvas.capture_page())
    canvas.draw_state, canvas.eraser_size = "ERASER", 12
    pointer(canvas, QEvent.Type.MouseButtonPress, 320, 10)
    pointer(canvas, QEvent.Type.MouseButtonRelease, 320, 10)
    after = main.page_signature(canvas.capture_page())
    assert canvas.undo() and canvas.undo()
    assert [part["id"] for part in canvas.all_segments] == ["A", "B", "A", "B"]
    assert canvas.redo() and main.page_signature(canvas.capture_page()) == before
    assert canvas.redo() and main.page_signature(canvas.capture_page()) == after
