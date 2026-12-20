# SPDX-License-Identifier: GPL-3.0-or-later
"""Offscreen dense-ink, whiteboard pan and mixed-erase benchmark.

Uses production ink dynamics and draw_content on QImage. The drag preview case
calls the canvas mouse event handlers and renders the hidden widget to QImage.
Each case has a fresh process and temporary runtime. Timing excludes fixture
creation, hashes and file writes.
"""
import argparse
import cProfile
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import pstats
import statistics
import struct
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
CASES = ("dense_live_ink", "pan_full_view", "erase_ink_only", "erase_mixed",
         "pan_drag_preview")
SOURCES = ("main.py", "ink_stroke.py", "stroke_cache.py", "board_view.py")
WIDTH, HEIGHT = 1280, 720
WARMUP = 4
os.environ.update(QT_QPA_PLATFORM="offscreen", PYNPUT_BACKEND="dummy",
                  MYSCREENDRAW_NO_KEYBOARD="1")


def pan_offset(index, samples):
    angle = index * 2 * math.pi / samples
    return 28 * math.cos(angle), 18 * math.sin(angle)


def source_hashes(source_root=ROOT):
    return {name: hashlib.sha256((source_root / name).read_bytes()).hexdigest() for name in SOURCES}


def stats(values):
    ordered = sorted(values)
    return {"samples": len(values), "median_ms": round(statistics.median(values), 4),
            "p95_ms": round(ordered[math.ceil(.95 * len(ordered)) - 1], 4)}


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def worker(args):
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(args.source_dir.resolve()))
    from PyQt6.QtCore import QEvent, QPointF, QRectF, QSizeF, Qt, QT_VERSION_STR, PYQT_VERSION_STR
    from PyQt6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPixmap
    from PyQt6.QtWidgets import QApplication
    from runtime_paths import RuntimeContext, RuntimePaths

    before_hashes = source_hashes(args.source_dir)
    with tempfile.TemporaryDirectory(prefix="msd-board-perf-") as temporary:
        paths = RuntimePaths(ROOT, ROOT, Path(temporary))
        # Bind the temporary root before main imports can read normal preferences.
        with patch.object(RuntimePaths, "for_normal", return_value=paths):
            import main
        context = RuntimeContext(paths, embedded=True)
        main.RUNTIME_CONTEXT = context
        main.__dict__.update(paths.module_aliases())
        app = QApplication.instance() or QApplication([])
        assert app.platformName() == "offscreen"
        loaded_fonts = []
        if args.worker == "erase_mixed":
            from PyQt6.QtGui import QFontDatabase
            font_dir = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
            for name in ("msyh.ttc", "segoeui.ttf"):
                font_id = QFontDatabase.addApplicationFont(str(font_dir / name))
                if font_id >= 0:
                    loaded_fonts.extend(QFontDatabase.applicationFontFamilies(font_id))
            assert "Microsoft YaHei" in loaded_fonts, "Offscreen mixed text needs its actual font"
        canvas = main.DrawingCanvas(None, runtime=context)
        assert not canvas.isVisible() and not context.desktop_capture
        canvas.resize(WIDTH, HEIGHT)
        canvas.whiteboard_mode = True
        canvas.smart_shapes_enabled = False
        canvas.speed_width_enabled = True
        canvas.update = lambda *unused: None

        # All history comes from RealtimeStroke through the production canvas.
        # Curves cross repeatedly inside the viewport; pressure and widths vary.
        for stroke in range(args.strokes):
            canvas.pen_style = ("brush", "fountain", "pen")[stroke % 3]
            canvas.pen_width = 8 + 2 * (stroke % 3)
            canvas.pen_color = QColor(30 + 25 * (stroke % 4), 70, 125, 190)
            phase = stroke * .17
            def point(index):
                t = phase + index * 2 * math.pi / args.points
                return QPointF(WIDTH / 2 + 420 * math.cos(t),
                               HEIGHT / 2 + 225 * math.sin(2 * t))
            canvas.current_pressure = .75
            canvas._ink_timestamp = 1 + stroke * 2
            canvas._begin_stroke(point(0))
            for index in range(1, args.points + 1):
                canvas.current_pressure = .25 + .7 * (.5 + .5 * math.sin(index * .21 + phase))
                canvas._ink_timestamp = 1 + stroke * 2 + index / 120
                canvas.add_smooth_segments(point(index))
            canvas._finish_pointer_stroke()

        def ink_digest():
            digest = hashlib.sha256()
            for segment in canvas.all_segments:
                line = segment["line"]
                digest.update(struct.pack("!6d", line.x1(), line.y1(), line.x2(), line.y2(),
                                          *segment["ink"]))
            return digest.hexdigest()

        initial_segments = len(canvas.all_segments)
        variable_segments = sum(s["ink"][0] != s["ink"][1] for s in canvas.all_segments)
        assert initial_segments > args.strokes and variable_segments > initial_segments / 2
        initial_digest = ink_digest()
        if args.worker == "erase_mixed":
            for index in range(216):
                x, y = 65 + (index % 18) * 64, 58 + (index // 18) * 48
                canvas.shape_items.append(dict(id=f"shape-{index}", kind="rect", type="rect",
                    rect=QRectF(x, y, 36, 32), rotation=0., color=QColor("#a04030"), width=2))
                canvas.text_items.append(dict(id=f"text-{index}", text=f"board {index}",
                    pos=QPointF(x, y), box=[60., 30.], color=QColor("#203050"), width=1,
                    size=11, scale=1., rotation=0.))
            tile = QImage(32, 24, QImage.Format.Format_ARGB32_Premultiplied)
            tile.fill(QColor("#70b0c0"))
            pixmap = QPixmap.fromImage(tile)
            for index in range(36):
                canvas.image_items.append(dict(id=f"image-{index}", pixmap=pixmap,
                    pos=QPointF(90 + (index % 9) * 128, 190 + (index // 9) * 85),
                    size=QSizeF(42, 32), rotation=0.))
        initial_objects = {name: len(getattr(canvas, name + "_items"))
                           for name in ("shape", "text", "image")}
        image = QImage(WIDTH, HEIGHT, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(canvas.board_background())
        viewport = QRectF(0, 0, WIDTH, HEIGHT)
        dirty = []
        def capture_update(*rects):
            dirty.append(QRectF(rects[0]) if rects else None)
        canvas.update = capture_update

        def paint(area=None):
            view_area = viewport if area is None else canvas.board_view.transform().mapRect(area)
            painter = QPainter(image)
            try:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                painter.setClipRect(view_area)
                painter.fillRect(viewport, canvas.board_background())
                painter.setWorldTransform(canvas.board_view.transform())
                canvas.draw_content(painter, clip=canvas.board_view.document_rect(view_area))
            finally:
                painter.end()

        def dirty_area():
            if not dirty or any(rect is None for rect in dirty):
                return None
            area = QRectF()
            for rect in dirty:
                area = area.united(rect)
            return area

        def image_digest():
            return hashlib.sha256(image.constBits().asstring(image.sizeInBytes())).hexdigest()

        preview = args.worker == "pan_drag_preview"
        # Prime geometry and object/font caches outside the samples.
        if preview:
            canvas.is_drawing_mode = False
            canvas.render(image)
            idle_pixels = image_digest()
        else:
            paint()
        raw = []
        reference_pixels = []
        def sample(index, operation, full=False):
            dirty.clear()
            count = len(canvas.all_segments)
            started = time.perf_counter_ns()
            operation(index)
            after_operation = time.perf_counter_ns()
            area = None if full or preview else dirty_area()
            if preview:
                canvas.render(image)
            else:
                paint(area)
            finished = time.perf_counter_ns()
            if index >= 0:
                raw.append(dict(callback_ms=(after_operation - started) / 1e6,
                    paint_ms=(finished - after_operation) / 1e6,
                    total_ms=(finished - started) / 1e6,
                    last_query_candidates=canvas._stroke_geometry_cache.query_candidates,
                    removed_segments=max(0, count - len(canvas.all_segments)),
                    dirty_view_area=WIDTH * HEIGHT if area is None else
                        canvas.board_view.transform().mapRect(area).width() *
                        canvas.board_view.transform().mapRect(area).height()))
                if full:
                    reference_pixels.append(image_digest())

        if args.worker == "dense_live_ink":
            canvas.pen_style, canvas.pen_width = "brush", 10
            canvas.current_pressure, canvas._ink_timestamp = .75, 100.
            canvas._begin_stroke(QPointF(160, HEIGHT / 2))
            def operation(index):
                step = index + WARMUP + 1
                canvas.current_pressure = .3 + .65 * (.5 + .5 * math.sin(step * .4))
                canvas._ink_timestamp = 100 + step / 120
                canvas.add_smooth_segments(QPointF(160 + step * 21, HEIGHT / 2 + 55 * math.sin(step / 5)))
        elif args.worker == "pan_full_view":
            def operation(index):
                canvas.board_view.x, canvas.board_view.y = pan_offset(index, args.samples)
                canvas.view_changed()
        elif preview:
            origin = QPointF(WIDTH / 2, HEIGHT / 2)
            left, none = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton

            def drag_event(kind, position, button, buttons):
                return QMouseEvent(kind, position, position, button, buttons,
                                   Qt.KeyboardModifier.NoModifier)

            moves = [drag_event(QEvent.Type.MouseMove,
                                origin + QPointF(*pan_offset(index, args.samples)), none, left)
                     for index in range(-WARMUP, args.samples)]
            canvas.mousePressEvent(drag_event(QEvent.Type.MouseButtonPress, origin, left, left))
            assert canvas._pan_point == origin, "Whiteboard drag did not start"

            def operation(index):
                canvas.mouseMoveEvent(moves[index + WARMUP])
        else:
            canvas.draw_state, canvas.eraser_type, canvas.eraser_size = "ERASER", "CIRCLE", 26
            canvas.panel = SimpleNamespace(runtime_context=context, infinite_whiteboard=True,
                preserve_original_images=False, update_history_ui=lambda: None)
            canvas.pending_undo = {canvas.DELTA_MARK: "erase", "samples": []}
            canvas.last_erase_point = QPointF(130, HEIGHT / 2)
            def operation(index):
                step = index + WARMUP + 1
                canvas.execute_erase_path(QPointF(130 + step * 22, HEIGHT / 2))
        full = args.worker == "pan_full_view"
        preview_frame = None
        for index in range(-WARMUP, args.samples):
            sample(index, operation, full)
            if preview:
                if index == -WARMUP:
                    preview_frame = canvas._pan_frame
                    assert preview_frame is not None, (
                        f"Production drag preview did not activate with {initial_segments} ink segments. "
                        "Use a dense fixture with more strokes if below the preview threshold."
                    )
                assert canvas._pan_frame is preview_frame, "Drag did not keep its warmed preview frame"
        if preview:
            end = moves[-1].position()
            assert canvas._pan_point == end
            assert canvas.board_view.x == end.x() - origin.x()
            assert canvas.board_view.y == end.y() - origin.y()
            assert image_digest() != idle_pixels, "Drag did not change the rendered frame"
            canvas.mouseReleaseEvent(drag_event(QEvent.Type.MouseButtonRelease, end, left, none))
            assert canvas._pan_point is None and canvas._pan_frame is None, "Drag did not settle"
            canvas.render(image)

        measured = {name: stats([row[name] for row in raw])
                    for name in ("callback_ms", "paint_ms", "total_ms")}
        result = dict(case=args.worker, platform=app.platformName(), viewport=[WIDTH, HEIGHT],
            benchmark_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            python=sys.version.split()[0], qt=QT_VERSION_STR, pyqt=PYQT_VERSION_STR,
            strokes=args.strokes, points_per_stroke=args.points, input_hz=None if preview else 120,
            initial_segments=initial_segments, variable_width_segments=variable_segments,
            fixture_geometry_sha256=initial_digest, initial_objects=initial_objects,
            loaded_font_families=loaded_fonts,
            final_objects={name: len(getattr(canvas, name + "_items"))
                           for name in ("shape", "text", "image")},
            final_segments=len(canvas.all_segments), final_ink_sha256=ink_digest(),
            warmup=WARMUP, percentile="nearest rank: ceil(q*n)-1", measured=measured,
            raw_samples=raw, scope=(
                "Warmed active drag through mouseMoveEvent and QWidget.render to QImage. "
                "Excludes press, release, preview creation, OS input delivery and compositor."
                if preview else
                "direct production dynamics/draw_content to QImage; excludes input delivery, HUD, compositor and fixture setup"))

        if full:
            # Benchmark-only hypothesis: reuse identical completed-ink outlines.
            # Key by exact part membership; no geometry/style changes occur here.
            original = main.ink_outline
            outlines = {}
            def cached_outline(segments):
                key = tuple(id(segment) for segment in segments)
                if key not in outlines:
                    outlines[key] = original(segments)
                return outlines[key]
            raw = []
            cache_pixels = []
            with patch.object(main, "ink_outline", cached_outline):
                for index in range(-WARMUP, args.samples):
                    dirty.clear()
                    started = time.perf_counter_ns()
                    operation(index)
                    after_operation = time.perf_counter_ns()
                    paint()
                    finished = time.perf_counter_ns()
                    if index >= 0:
                        raw.append(dict(callback_ms=(after_operation - started) / 1e6,
                            paint_ms=(finished - after_operation) / 1e6,
                            total_ms=(finished - started) / 1e6))
                        cache_pixels.append(image_digest())
            assert reference_pixels == cache_pixels, "Cached outlines changed viewport pixels"
            result["completed_outline_cache_experiment"] = dict(
                measured={name: stats([row[name] for row in raw])
                          for name in ("callback_ms", "paint_ms", "total_ms")},
                raw_samples=raw, cached_paths=len(outlines), all_frames_pixel_equal=True,
                scope="temporary monkeypatch in this benchmark worker only")
            profiler = cProfile.Profile()
            profiler.runcall(paint)
            profile_stats = pstats.Stats(profiler)
            entries = sorted(profile_stats.stats.items(), key=lambda item: item[1][3], reverse=True)[:12]
            result["untimed_profile"] = [dict(function=f"{Path(key[0]).name}:{key[1]}:{key[2]}",
                calls=value[1], own_ms=round(value[2] * 1000, 3),
                cumulative_ms=round(value[3] * 1000, 3)) for key, value in entries]

        if args.worker == "erase_mixed":
            assert all(result["final_objects"][name] < initial_objects[name]
                       for name in ("shape", "text", "image")), "Mixed erasing must hit every object kind"
        canvas._finish_erase()
        canvas.finish_active_ink()
        canvas.hide()
        from PyQt6 import sip
        sip.delete(canvas)
        after_hashes = source_hashes(args.source_dir)
        assert before_hashes == after_hashes, "Production sources changed during measurement"
        result["source_sha256"] = before_hashes
        result["source_unchanged"] = True
        write_json(args.output, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ".git/codex-validation/perf-19")
    parser.add_argument("--samples", type=int, default=40)
    parser.add_argument("--strokes", type=int, default=24)
    parser.add_argument("--points", type=int, default=72)
    parser.add_argument("--source-dir", type=Path, default=ROOT, help=argparse.SUPPRESS)
    parser.add_argument("--worker", choices=CASES, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.samples < 10 or args.strokes < 1 or args.points < 8:
        parser.error("samples >= 10, strokes >= 1, points >= 8 are required")
    if args.worker:
        worker(args)
        return
    args.output.mkdir(parents=True, exist_ok=True)
    run_id = time.strftime("%Y%m%d-%H%M%S")
    started = time.perf_counter()
    source_snapshot = args.output / f"{run_id}-source"
    source_snapshot.mkdir()
    for name in SOURCES:
        (source_snapshot / name).write_bytes((ROOT / name).read_bytes())
    assert source_hashes(source_snapshot) == source_hashes(), "Sources changed while taking snapshot"
    results = []
    for case in CASES:
        path = args.output / f"{run_id}-{case}.json"
        command = [sys.executable, "-B", str(Path(__file__).resolve()), "--worker", case,
                   "--output", str(path), "--samples", str(args.samples),
                   "--strokes", str(args.strokes), "--points", str(args.points),
                   "--source-dir", str(source_snapshot.resolve())]
        remaining = 150 - (time.perf_counter() - started)
        if remaining <= 0:
            raise TimeoutError("Benchmark exceeded its 150 second run budget")
        completed = subprocess.run(command, cwd=ROOT, env=dict(os.environ),
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=min(45, remaining))
        (args.output / f"{run_id}-{case}.log").write_text(
            completed.stdout + completed.stderr, encoding="utf-8")
        if completed.returncode:
            raise RuntimeError(f"{case} failed; inspect {run_id}-{case}.log")
        result = json.loads(path.read_text(encoding="utf-8"))
        results.append(result)
        print(case + " " + json.dumps(result["measured"]), flush=True)
    assert all(result["source_sha256"] == source_hashes(source_snapshot) for result in results)
    by_case = {result["case"]: result for result in results}
    ink, mixed = by_case["erase_ink_only"], by_case["erase_mixed"]
    assert ink["fixture_geometry_sha256"] == mixed["fixture_geometry_sha256"]
    assert ink["final_ink_sha256"] == mixed["final_ink_sha256"], "Mixed content changed ink erasing"
    summary = dict(timestamp=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        elapsed_seconds=round(time.perf_counter() - started, 2), host=platform.platform(),
        benchmark_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        isolated_workers=len(results), source_snapshot=str(source_snapshot),
        source_sha256=source_hashes(source_snapshot), erase_control_ink_equal=True, cases=results)
    summary_path = args.output / f"{run_id}-summary.json"
    write_json(summary_path, summary)
    print("Saved " + str(summary_path), flush=True)


if __name__ == "__main__":
    main()
