# SPDX-License-Identifier: GPL-3.0-or-later
"""Large-world interactions must not scan unrelated stroke commands."""
from time import perf_counter
import pytest
from PyQt6.QtCore import QLineF, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPen
import main
from stroke_cache import StrokeGeometryCache
from test_document_safety_610 import document


def workload(count=10000):
    pen = QPen(QColor("black"), 3)
    return [{"id": str(i), "pen": pen,
             "line": QLineF(100000 + (i % 200) * 300, 100000 + (i // 200) * 300,
                             100020 + (i % 200) * 300, 100010 + (i // 200) * 300)}
            for i in range(count)]


@pytest.mark.parametrize("origin", [0, -200000])
def test_large_zoomed_out_view_queries_only_occupied_local_cells(origin):
    parts = workload()
    parts.append({"id": "local", "pen": QPen(QColor("red"), 3),
                  "line": QLineF(origin + 10, origin + 10, origin + 30, origin + 20)})
    cache = StrokeGeometryCache()
    cache.sync(parts, main.GROUPED_STYLES, main.DrawingCanvas.segment_ink_radius)
    clip = QRectF(origin, origin, 20000, 12000)
    found = list(cache.visible_commands(clip))
    assert [command.segment["id"] for command in found] == ["local"]
    assert cache.query_candidates == 1, "Zooming out must not fall back to a whole-world scan"
    assert list(cache.visible_commands(QRectF(origin - 25000, origin, 20000, 12000))) == []
    assert cache.query_candidates == 0


class NoFullScan(list):
    def __iter__(self):
        raise AssertionError("Local erase scanned the whole canvas")


@pytest.mark.parametrize("eraser_type", ["CIRCLE", "STROKE"])
def test_local_erase_never_iterates_whole_source_or_command_list(document, eraser_type):
    _, canvas = document
    canvas.all_segments = NoFullScan(workload())
    local = {"id": "local", "pen": QPen(QColor("red"), 3),
             "line": QLineF(10, 10, 30, 10)}
    canvas.all_segments.append(local)
    cache = canvas._stroke_geometry_cache
    cache.sync(canvas.all_segments, main.GROUPED_STYLES, canvas.segment_ink_radius)
    cache.commands = NoFullScan(cache.commands)
    source = canvas.all_segments
    built = cache.parts_processed
    canvas.eraser_type = eraser_type
    canvas.execute_erase(QPointF(20, 10))
    assert canvas.all_segments is source
    assert len(source) == 10000
    assert cache.parts_processed == built
    assert cache.bounds_for("local").isEmpty()
    appended = dict(local, id="new")
    source.append(appended)
    cache.sync(source, main.GROUPED_STYLES, canvas.segment_ink_radius)
    assert cache.parts_processed == built + 1
    assert cache.segments_in_rect(QRectF(0, 0, 50, 50)) == [appended]


def test_large_canvas_benchmark(document):
    _, canvas = document
    parts = workload(60000)
    parts.extend({"id": "local" + str(i), "pen": QPen(QColor("red"), 3),
                  "line": QLineF(10 + i * 5, 10, 12 + i * 5, 12)} for i in range(20))
    canvas.all_segments = parts
    canvas.whiteboard_mode = True
    canvas.panel.infinite_whiteboard = True
    canvas.board_view.zoom = 0.1
    cache = canvas._stroke_geometry_cache
    cache.sync(parts, main.GROUPED_STYLES, canvas.segment_ink_radius)
    clip = QRectF(0, 0, 20000, 12000)
    image = QImage(1000, 600, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.white)
    start = perf_counter()
    for _ in range(30):
        painter = QPainter(image)
        painter.scale(0.1, 0.1)
        canvas.draw_segments(painter, parts, clip=clip)
        painter.end()
    paint_ms = (perf_counter() - start) * 1000 / 30
    start = perf_counter()
    for i in range(20):
        canvas.eraser_size = 3
        canvas.execute_erase(QPointF(11 + i * 5, 11))
    erase_ms = (perf_counter() - start) * 1000 / 20
    print(f"\nLARGE_CANVAS_BENCHMARK paint_ms={paint_ms:.3f} erase_ms={erase_ms:.3f}")


@pytest.mark.parametrize("style", ["fountain", "brush"])
def test_tapered_pen_finish_does_not_rebuild_distant_ink(document, style):
    from test_stroke_cache_610 import render
    _, canvas = document
    canvas.all_segments = workload()
    cache = canvas._stroke_geometry_cache
    cache.sync(canvas.all_segments, main.GROUPED_STYLES, canvas.segment_ink_radius)
    built = cache.parts_processed
    canvas.pen_style = style
    canvas._begin_stroke(QPointF(10, 10))
    stroke_id = canvas.current_stroke_id
    parts = [{"id": stroke_id, "pen": QPen(QColor("red"), 5), "style": style,
              "options": {}, "line": QLineF(10 + i * 4, 10, 14 + i * 4, 12)} for i in range(8)]
    canvas.all_segments.extend(parts)
    canvas.current_stroke_segments = parts
    cache.sync(canvas.all_segments, main.GROUPED_STYLES, canvas.segment_ink_radius)
    assert canvas._finish_pointer_stroke()
    image = render(canvas)
    assert cache.parts_processed - built < 30, "Pen taper must refresh only the finished stroke"
    assert image == render(canvas, cached=False)
    assert canvas.undo()
    assert len(canvas.all_segments) == 10000
    assert canvas.redo()
    assert render(canvas) == image


def test_sparse_index_matches_full_query_after_repeated_erases_and_appends():
    import random
    rng = random.Random(19)
    pen = QPen(QColor("red"), 5)
    parts = [{"id": str(i // 3), "pen": pen, "marker": i % 3 == 0,
              "line": QLineF(rng.randrange(-50000, 50000), rng.randrange(-50000, 50000),
                              rng.randrange(-50000, 50000), rng.randrange(-50000, 50000))}
             for i in range(120)]
    cache = StrokeGeometryCache()
    cache.sync(parts, main.GROUPED_STYLES, main.DrawingCanvas.segment_ink_radius)
    for _ in range(12):
        removed = [parts[0], parts[len(parts) // 2], parts[-1]]
        expected = [s for s in parts if id(s) not in {id(p) for p in removed}]
        cache.remove_segments(parts, removed, main.GROUPED_STYLES, main.DrawingCanvas.segment_ink_radius)
        assert parts == expected
        parts.append({"id": "new" + str(_), "pen": pen, "line": QLineF(-20, -20, 10, 10)})
        cache.sync(parts, main.GROUPED_STYLES, main.DrawingCanvas.segment_ink_radius)
        for clip in [QRectF(-25000, -25000, 50000, 50000), QRectF(-30, -30, 60, 60)]:
            expected_commands = [c for c in cache.visible_commands(None) if c.clip_bounds.intersects(clip)]
            assert list(cache.visible_commands(clip)) == expected_commands
        indexed = {(x, y) for y in cache._cell_ys for x in cache._cell_rows[y]}
        assert indexed == set(cache._cells)


def test_eraser_release_keeps_warm_paths_and_preserves_undo(document):
    from PyQt6.QtCore import QEvent
    from PyQt6.QtGui import QMouseEvent
    _, canvas = document
    canvas.draw_state = "ERASER"
    canvas.all_segments = workload()
    canvas.all_segments.append({"id": "local", "pen": QPen(QColor("red"), 3),
                                "line": QLineF(10, 10, 30, 10)})
    canvas.pending_undo = canvas.capture_page()
    cache = canvas._stroke_geometry_cache
    cache.sync(canvas.all_segments, main.GROUPED_STYLES, canvas.segment_ink_radius)
    built = cache.parts_processed
    canvas.execute_erase(QPointF(20, 10))
    event = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(20, 10), QPointF(20, 10),
                        Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier)
    canvas.mouseReleaseEvent(event)
    cache.sync(canvas.all_segments, main.GROUPED_STYLES, canvas.segment_ink_radius)
    assert cache.parts_processed == built, "Releasing the eraser must not discard warm paths"
    assert canvas.undo() and len(canvas.all_segments) == 10001
    assert canvas.redo() and len(canvas.all_segments) == 10000
