# SPDX-License-Identifier: GPL-3.0-or-later
"""Sparse, world-anchored vector board templates (no ink or preference state).

Public IDs: none, horizontal, vertical, four_line, pinyin, basketball, football,
staff. normalize_background accepts an ID or legacy/missing {'kind': ID} metadata
and returns only a canonical, JSON-safe ID; all other fields are discarded.

render_background(painter, kind, visible_world_rect, *, colors=None, options=None)
uses the caller's world transform and intersects its clip. It never clears/fills
ink and returns the number of emitted vector primitives. Draw it BEFORE ink.
Colors: 'light'/'dark' or {background, line, accent} QColor/color strings.
Options: spacing (world units, 8..160), line_width (world units, .25..6).
Unknown options are ignored. Courts have fixed, origin-centred world geometry:
FIBA 28x15 m at 30 units/m; football 105x68 m at 10 units/m.

create_preview returns a bounded QImage and calls this exact renderer. Optional
visible_world_rect permits previews of the current view rather than the template.
At extreme zoom-out, periodic groups/cells are skipped on a world-anchored lattice
(maximum 4096 primitives), never iterated from the origin or rasterized offscreen.
"""
from collections.abc import Mapping
import math
from types import MappingProxyType

from PyQt6.QtCore import QLineF, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPen


BACKGROUND_TEMPLATES = MappingProxyType({
    kind: MappingProxyType({'name': name}) for kind, name in (
        ('none', '无背景'), ('horizontal', '横线'), ('vertical', '竖线'),
        ('four_line', '四线三格'), ('pinyin', '带拼音的四线三格'),
        ('basketball', '篮球场俯视'), ('football', '足球场俯视'), ('staff', '五线谱'),
    )
})
_DEFAULT_SPACING = {'horizontal': 64, 'vertical': 64, 'four_line': 32, 'pinyin': 32, 'staff': 24}
_MAX_PRIMITIVES = 4096
_COURTS = {
    'basketball': QRectF(-420, -225, 840, 450),
    'football': QRectF(-525, -340, 1050, 680),
}


def background_bounds(kind):
    """Finite template extent for export framing; periodic backgrounds have no bound."""
    rect = _COURTS.get(normalize_background(kind))
    return QRectF(rect) if rect is not None else None


def normalize_background(value=None):
    """Return one whitelisted string; no background is always 'none'."""
    if isinstance(value, Mapping):
        value = value.get('kind')
    if not isinstance(value, str):
        return 'none'
    value = value.strip().lower()
    return value if value in BACKGROUND_TEMPLATES else 'none'


def _bounded(value, default, low, high):
    default, low, high = float(default), float(low), float(high)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    try:
        value = float(value)
    except OverflowError:
        return default
    return max(low, min(high, value)) if math.isfinite(value) else default


def normalize_background_options(value=None, kind=None):
    """Bounded per-page geometry; no arbitrary image paths or remote resources."""
    kind = normalize_background(kind)
    if kind == 'none':
        return {}
    data = value if isinstance(value, Mapping) else {}
    return {'spacing': _bounded(data.get('spacing'), _DEFAULT_SPACING.get(kind, 32), 8, 160),
            'line_width': _bounded(data.get('line_width'), 3 if kind in _COURTS else 1, .25, 6)}


def _palette(colors):
    data = colors if isinstance(colors, Mapping) else {}
    background = QColor('#254237' if colors == 'dark' else '#f7f7f1')
    candidate = data.get('background')
    if isinstance(candidate, (str, QColor)) and QColor(candidate).isValid():
        background = QColor(candidate)
    dark = background.redF() * .2126 + background.greenF() * .7152 + background.blueF() * .0722 < .5
    palette = {'background': background,
               'line': QColor('#a5c3b4' if dark else '#7a8b99'),
               'accent': QColor('#bdcbb3' if dark else '#8f6a74')}
    for key in ('line', 'accent'):
        candidate = data.get(key)
        if isinstance(candidate, (str, QColor)) and QColor(candidate).isValid():
            palette[key] = QColor(candidate)
    return palette


def _visible_rect(value):
    if not isinstance(value, QRectF):
        # Accept QRect too, but not arbitrary objects with dynamic attributes.
        from PyQt6.QtCore import QRect
        if not isinstance(value, QRect):
            return None
    rect = QRectF(value).normalized()
    if rect.isEmpty() or not all(math.isfinite(v) for v in (
            rect.left(), rect.top(), rect.right(), rect.bottom(), rect.width(), rect.height())):
        return None
    return rect


def _positions(low, high, period, budget):
    """Find visible lattice indices directly, including negative world positions."""
    first, last = math.ceil(low / period), math.floor(high / period)
    stride = max(1, math.ceil((last - first + 1) / budget))
    first = ((first + stride - 1) // stride) * stride
    for index in range(first, last + 1, stride):
        yield index * period


class _Ink:
    """Small vector vocabulary; counters count real painter calls, not estimates."""
    def __init__(self, painter, rect, palette, width):
        self.painter, self.rect = painter, rect
        self.palette, self.width, self.count = palette, width, 0
        margin = width / 2 + 1  # Include stroke coverage and antialias fringe.
        self.bounds = rect.adjusted(-margin, -margin, margin, margin)

    def pen(self, accent=False, dashed=False, offset=0):
        pen = QPen(self.palette['accent' if accent else 'line'], self.width)
        if dashed:
            pen.setDashPattern([3, 3])
            pen.setDashOffset((offset / self.width) % 6)
        self.painter.setPen(pen)

    def line(self, x1, y1, x2, y2, *, accent=False, dashed=False):
        if x1 == x2 and not self.bounds.left() <= x1 <= self.bounds.right():
            return
        if y1 == y2 and not self.bounds.top() <= y1 <= self.bounds.bottom():
            return
        if dashed:
            # Clip before dashing: Qt's device-edge clipping can restart a
            # negative-coordinate dash. Phase stays tied to world coordinates.
            if x1 == x2:
                y1, y2 = max(y1, self.rect.top()), min(y2, self.rect.bottom())
            else:
                x1, x2 = max(x1, self.rect.left()), min(x2, self.rect.right())
        self.pen(accent, dashed, x1 if y1 == y2 else y1)
        self.painter.drawLine(QLineF(x1, y1, x2, y2))
        self.count += 1

    def box(self, rect):
        self.pen()
        self.painter.drawRect(rect)
        self.count += 1

    def circle(self, x, y, radius, *, filled=False):
        self.pen()
        self.painter.setBrush(self.palette['line'] if filled else Qt.BrushStyle.NoBrush)
        self.painter.drawEllipse(QRectF(x - radius, y - radius, radius * 2, radius * 2))
        self.painter.setBrush(Qt.BrushStyle.NoBrush)
        self.count += 1

    def arc(self, x, y, radius, start, sweep, *, dashed=False):
        self.pen(dashed=dashed)
        self.painter.drawArc(QRectF(x - radius, y - radius, radius * 2, radius * 2),
                             round(start * 16), round(sweep * 16))
        self.count += 1


def _ruled(ink, kind, spacing):
    rect = ink.bounds
    if kind == 'horizontal':
        for y in _positions(rect.top(), rect.bottom(), spacing, _MAX_PRIMITIVES):
            ink.line(rect.left(), y, rect.right(), y)
    elif kind == 'vertical':
        for x in _positions(rect.left(), rect.right(), spacing, _MAX_PRIMITIVES):
            ink.line(x, rect.top(), x, rect.bottom())
    else:
        lines = 5 if kind == 'staff' else 4
        period = spacing * (9 if kind == 'staff' else 6)
        for y in _positions(rect.top() - (lines - 1) * spacing, rect.bottom(),
                            period, _MAX_PRIMITIVES // lines):
            for index in range(lines):
                ink.line(rect.left(), y + index * spacing, rect.right(), y + index * spacing,
                         accent=kind == 'four_line' and index in (0, 3))


def _pinyin(ink, spacing):
    """Four pinyin guidelines above square Chinese cells with dashed cross guides."""
    rect, cell, period = ink.bounds, spacing * 3, spacing * 9
    rows = max(1, rect.height() / period + 2)
    columns = max(1, rect.width() / cell + 2)
    row_budget = max(1, min(128, int(math.sqrt((_MAX_PRIMITIVES / 8) * (rows / columns)))))
    column_budget = max(1, (_MAX_PRIMITIVES // row_budget - 7) // 2)
    for y in _positions(rect.top() - spacing * 7, rect.bottom(), period, row_budget):
        for index in range(4):
            ink.line(rect.left(), y + index * spacing, rect.right(), y + index * spacing,
                     accent=index in (0, 3))
        top, bottom = y + spacing * 4, y + spacing * 7
        ink.line(rect.left(), top, rect.right(), top, accent=True)
        ink.line(rect.left(), bottom, rect.right(), bottom, accent=True)
        ink.line(rect.left(), (top + bottom) / 2, rect.right(), (top + bottom) / 2, dashed=True)
        if top <= rect.bottom() and bottom >= rect.top():
            for x in _positions(rect.left() - cell, rect.right(), cell, column_budget):
                ink.line(x, top, x, bottom, accent=True)
                ink.line(x + cell / 2, top, x + cell / 2, bottom, dashed=True)


def _basketball(ink):
    """FIBA court: keys, free throws, 6.75m arcs/corners, boards and rings."""
    ink.box(_COURTS['basketball'])
    ink.line(0, -225, 0, 225)
    ink.circle(0, 0, 54)
    angle = math.degrees(math.asin(198 / 202.5))
    reach = math.sqrt(202.5 ** 2 - 198 ** 2)
    for side in (-1, 1):
        baseline, free, hoop = side * 420, side * 246, side * 372.75
        ink.box(QRectF(min(baseline, free), -73.5, 174, 147))
        ink.arc(free, 0, 54, -90 if side == -1 else 90, 180)
        ink.arc(free, 0, 54, 90 if side == -1 else -90, 180, dashed=True)
        ink.circle(hoop, 0, 6.75)
        ink.line(side * 384, -27, side * 384, 27)
        endpoint = hoop - side * reach
        for y in (-198, 198):
            ink.line(baseline, y, endpoint, y)
        ink.arc(hoop, 0, 202.5, -angle if side == -1 else 180 - angle, angle * 2)


def _football(ink):
    """105x68m pitch: goals, goal/penalty boxes, spots, D arcs and corners."""
    ink.box(_COURTS['football'])
    ink.line(0, -340, 0, 340)
    ink.circle(0, 0, 91.5)
    ink.circle(0, 0, 2, filled=True)
    angle = math.degrees(math.acos(55 / 91.5))
    for side in (-1, 1):
        baseline, penalty = side * 525, side * 415
        ink.box(QRectF(min(baseline, baseline - side * 165), -201.6, 165, 403.2))
        ink.box(QRectF(min(baseline, baseline - side * 55), -91.6, 55, 183.2))
        ink.box(QRectF(min(baseline, baseline + side * 20), -36.6, 20, 73.2))
        ink.circle(penalty, 0, 2, filled=True)
        ink.arc(penalty, 0, 91.5, -angle if side == -1 else 180 - angle, angle * 2)
    for x, y, start in ((-525, -340, -90), (525, -340, 180),
                         (-525, 340, 0), (525, 340, 90)):
        ink.arc(x, y, 10, start, 90)


def render_background(painter, kind, visible_world_rect, *, colors=None, options=None):
    """Emit only visible vector guides, preserving all caller painter state."""
    kind = normalize_background(kind)
    rect = _visible_rect(visible_world_rect)
    if kind == 'none' or rect is None:
        return 0
    data = normalize_background_options(options, kind)
    spacing, width = data['spacing'], data['line_width']
    margin = width / 2 + 1
    if kind in _COURTS and not _COURTS[kind].adjusted(
            -20 - margin, -margin, 20 + margin, margin).intersects(rect):
        return 0
    ink = _Ink(painter, rect, _palette(colors), width)
    painter.save()
    try:
        painter.setClipRect(rect, Qt.ClipOperation.IntersectClip)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if kind == 'basketball':
            _basketball(ink)
        elif kind == 'football':
            _football(ink)
        elif kind == 'pinyin':
            _pinyin(ink, spacing)
        else:
            _ruled(ink, kind, spacing)
    finally:
        painter.restore()
    return ink.count


def create_preview(kind, size=QSize(320, 200), *, colors=None, options=None,
                   visible_world_rect=None):
    """Render the same world geometry to a QImage of at most 1024x1024 pixels."""
    kind = normalize_background(kind)
    width = max(1, min(1024, size.width()))
    height = max(1, min(1024, size.height()))
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(_palette(colors)['background'])
    rect = _visible_rect(visible_world_rect)
    if rect is None:
        rect = (_COURTS[kind].adjusted(-30, -30, 30, 30) if kind in _COURTS
                else QRectF(0, 0, width, height))
    scale = min(width / rect.width(), height / rect.height())
    painter = QPainter(image)
    try:
        painter.translate(width / 2, height / 2)
        painter.scale(scale, scale)
        painter.translate(-rect.center().x(), -rect.center().y())
        render_background(painter, kind, rect, colors=colors, options=options)
    finally:
        painter.end()
    return image
