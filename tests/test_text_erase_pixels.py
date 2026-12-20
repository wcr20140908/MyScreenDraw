# SPDX-License-Identifier: GPL-3.0-or-later
"""Erasing overflowing text must repaint every pixel, including transformed text."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from pathlib import Path
from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtGui import QColor, QFontDatabase, QImage, QPainter, QTransform
from runtime_paths import RuntimeContext
import main


@pytest.fixture(scope="module", autouse=True)
def real_text_font(isolated_offscreen_runtime):
    font_dir = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    font_ids = [QFontDatabase.addApplicationFont(str(font_dir / name))
                for name in ("msyh.ttc", "msyhbd.ttc")]
    assert "Microsoft YaHei" in [family for font_id in font_ids if font_id >= 0
                                for family in QFontDatabase.applicationFontFamilies(font_id)]
    main._FONT_METRICS_CACHE.clear()
    main._CHAR_ADVANCE_CACHE.clear()
    try:
        yield
    finally:
        main._FONT_METRICS_CACHE.clear()
        main._CHAR_ADVANCE_CACHE.clear()
        for font_id in font_ids:
            if font_id >= 0:
                QFontDatabase.removeApplicationFont(font_id)


@pytest.fixture
def canvas():
    return main.DrawingCanvas(None, runtime=RuntimeContext(main.RUNTIME_CONTEXT.paths, embedded=True))


def repaint(canvas, image=None, dirty=None, transform=None):
    transform = transform or QTransform()
    if image is None:
        image = QImage(640, 480, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(QColor("white"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    try:
        if dirty is not None:
            painter.setClipRect(transform.mapRect(QRectF(dirty)).toAlignedRect())
        painter.fillRect(image.rect(), QColor("white"))
        painter.setWorldTransform(transform)
        for item in canvas.text_items:
            canvas.draw_text_item(painter, item)
    finally:
        painter.end()
    return image


@pytest.mark.parametrize("text,size,width", [
    ("board 39", 11, 1),
    ("first\nsecond\nthird", 24, 1),
    ("\u4e2d\u6587\u81ea\u52a8\u6362\u884c\u6d4b\u8bd5", 24, 20),
])
@pytest.mark.parametrize("rotation,scale,zoom", [(0, 1, 1), (27, 1.3, 1.25)])
def test_erasing_text_beyond_saved_box_matches_full_repaint(canvas, text, size, width, rotation, scale, zoom):
    item = dict(id="text", pos=QPointF(200, 80), text=text, box=[60., 30.],
                size=size, width=width, color="#224488", rotation=rotation, scale=scale)
    canvas.text_items = [item]
    transform = QTransform().scale(zoom, zoom)
    image = repaint(canvas, transform=transform)
    empty = QImage(image.size(), image.format())
    empty.fill(QColor("white"))
    assert image != empty, "The fixture must render real text"
    hit_bounds = canvas.text_bounds(item)
    updates = []
    canvas.update = lambda dirty: updates.append(dirty)
    canvas.execute_erase(hit_bounds.center())
    assert not canvas.text_items and len(updates) == 1
    assert updates[0].width() < 600 and updates[0].height() < 600, "Text repaint must remain local"
    assert repaint(canvas, image, updates[0], transform) == repaint(canvas, transform=transform)
    assert canvas.text_bounds(item) == hit_bounds, "Erasure repaint must preserve text hit geometry"


@pytest.mark.parametrize("rotation,scale", [(0, 1), (31, 1.4)])
@pytest.mark.parametrize("tree", [
    [{"k": "frac", "num": [{"k": "sqrt", "arg": [{"k": "t", "v": "abcdef"}]}],
      "den": [{"k": "t", "v": "123456"}]}],
    [{"k": "int", "lo": [{"k": "t", "v": "0"}], "hi": [{"k": "t", "v": "99"}],
      "arg": [{"k": "t", "v": "x dx"}]}],
    [{"k": "sum", "lo": [{"k": "t", "v": "n=1"}], "hi": [{"k": "t", "v": "99"}],
      "arg": [{"k": "t", "v": "abc"}]}],
])
def test_erasing_formula_beyond_saved_box_matches_full_repaint(canvas, rotation, scale, tree):
    item = dict(id="formula", pos=QPointF(200, 80), text="", formula=tree,
                box=[60., 36.], size=40, width=20, color="#224488", rotation=rotation, scale=scale)
    canvas.text_items = [item]
    image = repaint(canvas)
    updates = []
    canvas.update = lambda dirty: updates.append(dirty)
    canvas.execute_erase(canvas.text_bounds(item).center())
    assert not canvas.text_items and len(updates) == 1
    assert updates[0].width() < 600 and updates[0].height() < 600, "Text repaint must remain local"
    assert repaint(canvas, image, updates[0]) == repaint(canvas)
