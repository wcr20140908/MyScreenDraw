"""Offscreen CPU benchmark, not hardware input-to-display latency."""
import argparse
import importlib.util
import json
import math
import os
from pathlib import Path
import statistics
import sys
import tempfile
import time
from types import SimpleNamespace

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PYNPUT_BACKEND"] = "dummy"
os.environ["MYSCREENDRAW_NO_KEYBOARD"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PyQt6.QtCore import QPointF, QLineF, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPen
from PyQt6.QtWidgets import QApplication
from runtime_paths import RuntimeContext, RuntimePaths


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("output")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--baseline-dir", type=Path, help="Load before-main.py and before-stroke_cache.py without changing the checkout")
    args = parser.parse_args()
    if args.baseline_dir:
        for name in ("stroke_cache", "main"):
            spec = importlib.util.spec_from_file_location(name, args.baseline_dir / f"before-{name}.py")
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
    import main
    # Both renderers receive the same timed trajectory. The legacy speed filter
    # reads a processing clock, so give that clock the same deterministic time.
    # Benchmark timing continues to use the unmodified time module.
    main.time = SimpleNamespace(**vars(time))
    input_time = 1.
    main.time.perf_counter = lambda: input_time
    app = QApplication.instance() or QApplication([])
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    result = {"environment": "offscreen CPU, deterministic 120 Hz input; not physical screen latency",
              "source": "before" if args.baseline_dir else "current", "runs": []}
    with tempfile.TemporaryDirectory(prefix="msd-ink-bench-") as directory:
        context = RuntimeContext(RuntimePaths.for_normal(Path(directory), ROOT), embedded=True)
        for background in (0, 20000):
            c = main.DrawingCanvas(None, runtime=context)
            c.pen_style = "fountain"
            c.pen_width = 8
            c.pen_color = QColor("black")
            c.smart_shapes_enabled = False
            pen = QPen(QColor("#304050"), 3)
            c.all_segments = [{"id": f"old-{i // 100}", "line": QLineF(i % 100 * 5, i // 100 * 8,
                              i % 100 * 5 + 5, i // 100 * 8), "pen": pen, "marker": False}
                              for i in range(background)]
            image = QImage(1400, 1800, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(Qt.GlobalColor.white)
            def paint(clip):
                p = QPainter(image)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                p.setClipRect(clip)
                p.fillRect(clip, Qt.GlobalColor.white)
                c.draw_segments(p, c.all_segments, clip)
                p.end()
            paint(QRectF(0, 0, 1400, 1800))
            input_time = 1.
            c._ink_timestamp = input_time
            c._begin_stroke(QPointF(650, 200))
            samples, paints, totals = [], [], []
            for i in range(1, 401):
                pos = QPointF(650 + i * 1.5, 200 + 30 * math.sin(i / 12))
                input_time = 1. + i/120
                c._ink_timestamp = input_time
                start = time.perf_counter()
                c.add_smooth_segments(pos)
                after = time.perf_counter()
                paint(QRectF(pos.x() - 90, pos.y() - 65, 120, 130))
                stop = time.perf_counter()
                samples.append((after-start)*1000); paints.append((stop-after)*1000); totals.append((stop-start)*1000)
            paint(QRectF(550, 100, 800, 300))
            before = image.copy()
            before.save(str(out.with_name(f'{out.stem}-{background}-moving.png')))
            start = time.perf_counter(); c._finish_pointer_stroke(); finish = (time.perf_counter()-start)*1000
            paint(QRectF(550, 100, 800, 300))
            image.save(str(out.with_name(f'{out.stem}-{background}-finished.png')))
            def stats(values):
                ordered = sorted(values)
                return {"median_ms": round(statistics.median(values), 4), "p95_ms": round(ordered[int(.95*len(ordered))], 4)}
            result["runs"].append({"background_segments": background, "new_segments":len(c.all_segments)-background,
                                  "sample":stats(samples), "paint":stats(paints), "sample_and_paint":stats(totals),
                                  "release_ms": round(finish,4), "release_preserves_pixels": before == image})
            c.hide(); c.deleteLater()
        from PyQt6.QtCore import QCoreApplication, QEvent
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    if not args.quiet:
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    run()
