# SPDX-License-Identifier: GPL-3.0-or-later
"""Vector backgrounds share world geometry across previews, pans and exports."""
import math

import pytest
from PyQt6.QtCore import QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPicture, QPen, QTransform

from board_backgrounds import (
    BACKGROUND_TEMPLATES, create_preview, normalize_background, render_background,
)


KINDS = ('horizontal', 'vertical', 'four_line', 'pinyin', 'basketball', 'football', 'staff')


class RecordingPainter(QPainter):
    """Observe actual vector calls on a QPicture, without allocating a canvas."""
    def __init__(self):
        self.picture = QPicture()
        super().__init__(self.picture)
        self.lines = []
        self.ellipses = []
        self.arcs = []
        self.operations = 0

    def drawLine(self, line):
        self.lines.append(line)
        self.operations += 1
        super().drawLine(line)

    def drawRect(self, rect):
        self.operations += 1
        super().drawRect(rect)

    def drawEllipse(self, *args):
        self.ellipses.append(args)
        self.operations += 1
        super().drawEllipse(*args)

    def drawArc(self, *args):
        self.arcs.append(args)
        self.operations += 1
        super().drawArc(*args)


def image_for(kind, rect, colors=None, options=None):
    image = QImage(int(rect.width()), int(rect.height()), QImage.Format.Format_ARGB32)
    image.fill(QColor('#254237' if colors == 'dark' else '#f7f7f1'))
    painter = QPainter(image)
    try:
        painter.translate(-rect.left(), -rect.top())
        render_background(painter, kind, rect, colors=colors, options=options)
    finally:
        painter.end()
    return image


def recorded(kind, rect, **kwargs):
    painter = RecordingPainter()
    try:
        count = render_background(painter, kind, rect, **kwargs)
        assert count == painter.operations
    finally:
        painter.end()
    return painter


def test_templates_are_finite_and_named_in_chinese():
    assert set(BACKGROUND_TEMPLATES) == {'none', *KINDS}
    assert [BACKGROUND_TEMPLATES[k]['name'] for k in KINDS] == [
        '横线', '竖线', '四线三格', '带拼音的四线三格', '篮球场俯视', '足球场俯视', '五线谱',
    ]


@pytest.mark.parametrize("options", [None, {}, {"spacing": 48}, {"spacing": -1, "line_width": 100},
                                     {"spacing": float("inf"), "line_width": False}])
@pytest.mark.parametrize("kind", KINDS)
def test_background_options_keep_identical_json_after_repeated_normalization(options, kind):
    import json
    from board_backgrounds import normalize_background_options
    once = normalize_background_options(options, kind)
    twice = normalize_background_options(once, kind)
    assert json.dumps(once, sort_keys=True) == json.dumps(twice, sort_keys=True)


@pytest.mark.parametrize('value', [None, '', 'none', 'unknown', 1, [], {},
                                  {'kind': []}, {'kind': 'bogus'}, {'type': 'staff'}])
def test_missing_or_unknown_metadata_means_no_background(value):
    assert normalize_background(value) == 'none'


@pytest.mark.parametrize('kind', KINDS)
def test_metadata_keeps_only_a_whitelisted_id(kind):
    assert normalize_background('  ' + kind.upper() + '  ') == kind
    source = {'kind': kind, 'image': 'untrusted.png', 'spacing': float('inf')}
    assert normalize_background(source) == kind
    assert source['image'] == 'untrusted.png'


@pytest.mark.parametrize('kind', [None, 'none', 'unknown', {'kind': 'unknown'}])
def test_no_background_preserves_all_existing_ink(kind):
    image = QImage(100, 100, QImage.Format.Format_ARGB32)
    image.fill(QColor('#cf3984'))
    before = image.copy()
    painter = QPainter(image)
    try:
        assert render_background(painter, kind, QRectF(-50, -50, 100, 100)) == 0
    finally:
        painter.end()
    assert image == before


@pytest.mark.parametrize('kind', KINDS)
def test_preview_uses_the_same_render_source(kind, monkeypatch):
    import board_backgrounds
    calls = []
    real = render_background

    def observe(painter, value, rect, **kwargs):
        calls.append((value, QRectF(rect), kwargs.copy(), QTransform(painter.transform())))
        return real(painter, value, rect, **kwargs)

    monkeypatch.setattr(board_backgrounds, 'render_background', observe)
    preview = create_preview(kind, QSize(320, 210), colors='dark')
    assert len(calls) == 1
    value, rect, kwargs, transform = calls[0]
    expected = QImage(preview.size(), preview.format())
    expected.fill(QColor('#254237'))
    painter = QPainter(expected)
    try:
        painter.setTransform(transform)
        real(painter, value, rect, **kwargs)
    finally:
        painter.end()
    assert preview == expected
    assert any(preview.pixelColor(x, y) != QColor('#254237')
               for x in range(preview.width()) for y in range(preview.height()))


@pytest.mark.parametrize('kind, period', [
    ('horizontal', 64), ('vertical', 64), ('four_line', 192), ('pinyin', 288), ('staff', 216),
])
def test_periodic_geometry_survives_negative_coordinates_and_pan(kind, period):
    rect = QRectF(0, 0, 216, 216)
    assert image_for(kind, rect) == image_for(kind, rect.translated(-period * 100, -period * 100))


@pytest.mark.parametrize('kind', KINDS)
def test_panning_overlapping_world_region_is_identical(kind):
    first = image_for(kind, QRectF(-120, -90, 260, 200))
    second = image_for(kind, QRectF(-80, -50, 260, 200))
    a, b = first.copy(40, 40, 180, 120), second.copy(0, 0, 180, 120)
    if kind not in ('basketball', 'football'):
        assert a == b
    else:
        # Qt's clipped ellipse rasterizer differs by up to two channel levels.
        assert max(abs(x - y) for x, y in zip(a.constBits().asstring(a.sizeInBytes()),
                                             b.constBits().asstring(b.sizeInBytes()))) <= 3


@pytest.mark.parametrize('kind', KINDS)
def test_renderer_restores_painter_transform_pen_brush_and_clip(kind):
    painter = RecordingPainter()
    try:
        painter.setPen(QPen(QColor('magenta'), 7))
        painter.setBrush(QColor('cyan'))
        painter.translate(17, 9)
        painter.scale(1.5, 1.5)
        painter.setClipRect(QRectF(-30, -40, 260, 180))
        before = (painter.pen(), painter.brush(), painter.transform(), painter.clipRegion(), painter.renderHints())
        render_background(painter, kind, QRectF(-50, -50, 300, 200))
        after = (painter.pen(), painter.brush(), painter.transform(), painter.clipRegion(), painter.renderHints())
        assert before == after
    finally:
        painter.end()


def test_four_line_and_staff_have_correct_line_counts_and_group_gaps():
    four = recorded('four_line', QRectF(0, -1, 150, 70), options={'spacing': 12})
    staff = recorded('staff', QRectF(0, -1, 150, 106), options={'spacing': 12})
    assert [line.y1() for line in four.lines] == [0, 12, 24, 36]
    assert [line.y1() for line in staff.lines] == [0, 12, 24, 36, 48]
    pinyin = recorded('pinyin', QRectF(0, -1, 150, 106), options={'spacing': 12})
    assert {0, 12, 24, 36, 48, 66, 84}.issubset({line.y1() for line in pinyin.lines if line.y1() == line.y2()})
    assert any(line.x1() == line.x2() for line in pinyin.lines)


@pytest.mark.parametrize('kind, bounds, radius, penalty_x', [
    ('basketball', QRectF(-420, -225, 840, 450), 54, 246),
    ('football', QRectF(-525, -340, 1050, 680), 91.5, 415),
])
def test_courts_have_real_ratios_center_circle_and_end_markings(kind, bounds, radius, penalty_x):
    result = recorded(kind, bounds.adjusted(-30, -30, 30, 30))
    assert any(line.x1() == line.x2() == 0 and line.y1() == bounds.top()
               and line.y2() == bounds.bottom() for line in result.lines)
    assert any(args == (QRectF(-radius, -radius, radius * 2, radius * 2),)
               for args in result.ellipses)
    assert any(abs(args[0].center().x()) == pytest.approx(penalty_x) for args in result.ellipses + result.arcs)
    assert len(result.arcs) >= 4
    assert recorded(kind, QRectF(1e9, 1e9, 400, 300)).operations == 0


@pytest.mark.parametrize('kind', KINDS)
def test_work_depends_on_visible_region_not_distance_from_world_origin(kind):
    near = recorded(kind, QRectF(-400, -300, 800, 600))
    far = recorded(kind, QRectF(-1e12, 1e12, 800, 600))
    assert far.operations <= near.operations + 30
    huge_view = recorded(kind, QRectF(-1e12, -1e12, 2e12, 2e12))
    assert huge_view.operations <= 4096


@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('colors', ['light', 'dark'])
def test_light_and_dark_previews_have_legible_not_opaque_grid(kind, colors):
    preview = create_preview(kind, QSize(300, 200), colors=colors)
    background = QColor('#254237' if colors == 'dark' else '#f7f7f1')
    pixels = [preview.pixelColor(x, y) for x in range(preview.width()) for y in range(preview.height())]
    assert all(pixel.alpha() == 255 for pixel in pixels)
    assert sum(pixel != background for pixel in pixels) > 100
    assert max(max(abs(pixel.red() - background.red()), abs(pixel.green() - background.green()),
                   abs(pixel.blue() - background.blue())) for pixel in pixels) > 60


@pytest.mark.parametrize('rect', [QRectF(), QRectF(0, 0, math.inf, 20), QRectF(math.nan, 0, 20, 20)])
def test_invalid_visible_rect_does_no_work(rect):
    assert recorded('horizontal', rect).operations == 0


def test_invalid_preview_dimensions_and_render_options_are_bounded():
    preview = create_preview('pinyin', QSize(10**9, 10**9), options={'spacing': -1, 'line_width': math.nan})
    assert preview.width() <= 1024 and preview.height() <= 1024
    assert not preview.isNull()
    assert recorded('pinyin', QRectF(0, 0, 500, 300), options={'spacing': 0.00001}).operations < 4096
    assert create_preview('none', QSize(0, -1)).size() == QSize(1, 1)

@pytest.mark.parametrize('kind, rect, coordinate', [
    ('horizontal', QRectF(0, 33, 100, 10), 32),
    ('vertical', QRectF(33, 0, 10, 100), 32),
    ('four_line', QRectF(0, 37, 100, 10), 36),
    ('staff', QRectF(0, 49, 100, 10), 48),
    ('pinyin', QRectF(0, 85, 100, 10), 84),
])
def test_guides_whose_stroke_intersects_view_are_not_culled(kind, rect, coordinate):
    result = recorded(kind, rect, options={'line_width': 6, 'spacing': 32 if kind in ('horizontal', 'vertical') else 12})
    assert any((line.x1() if kind == 'vertical' else line.y1()) == coordinate for line in result.lines)


@pytest.mark.parametrize('kind', KINDS)
def test_svg_export_emits_vectors_not_embedded_raster_images(kind):
    from PyQt6.QtCore import QBuffer, QByteArray, QIODevice
    from PyQt6.QtSvg import QSvgGenerator
    import xml.etree.ElementTree as ET

    data = QByteArray()
    buffer = QBuffer(data)
    assert buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    generator = QSvgGenerator()
    generator.setOutputDevice(buffer)
    generator.setSize(QSize(1200, 800))
    generator.setViewBox(QRectF(-600, -400, 1200, 800))
    painter = QPainter(generator)
    try:
        assert render_background(painter, kind, QRectF(-600, -400, 1200, 800)) > 0
    finally:
        painter.end()
        buffer.close()
    root = ET.fromstring(bytes(data))
    tags = {element.tag.rsplit('}', 1)[-1] for element in root.iter()}
    assert 'image' not in tags
    assert tags & {'path', 'polyline', 'rect', 'ellipse'}


def test_none_preview_is_an_opaque_plain_board_and_custom_view_matches_direct_render():
    plain = create_preview(None, QSize(64, 48), colors='dark')
    assert all(plain.pixelColor(x, y) == QColor('#254237') for x in range(64) for y in range(48))
    rect = QRectF(-108, -108, 216, 216)
    assert create_preview('pinyin', QSize(216, 216), visible_world_rect=rect) == image_for('pinyin', rect)


def test_default_guides_leave_handwriting_sized_spaces():
    from board_backgrounds import normalize_background_options
    assert normalize_background_options(None, "horizontal")["spacing"] == 64
    assert normalize_background_options(None, "pinyin")["spacing"] * 3 == 96
    four = recorded("four_line", QRectF(0, -1, 150, 170))
    assert [line.y1() for line in four.lines] == [0, 32, 64, 96]
    staff = recorded("staff", QRectF(0, -1, 150, 200))
    assert [line.y1() for line in staff.lines] == [0, 24, 48, 72, 96]
