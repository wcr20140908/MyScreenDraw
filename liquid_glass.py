# SPDX-License-Identifier: GPL-3.0-only
"""Rounded backdrop lens; no widgets or foreground pixels enter this renderer.

The distance/normal and Snell-shaped profile are adapted from LensMap.cs in
LYN-luyuan-code/ClassIsland-LiquidGlass, commit
ad386702ee945463d1da08feb9209c21bf133473 (GPL-3.0). MyScreenDraw uses a cached
Qt sampling mesh instead of that project's per-pixel C# renderer. See
THIRD_PARTY_LICENSES.txt. Source acquired and adaptation made 2026-11-29.
"""
from dataclasses import dataclass
from functools import lru_cache
import math

from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtGui import (QColor, QImage, QLinearGradient, QPainter, QPainterPath,
                        QPen, QPolygonF, QRadialGradient, QTransform)


@dataclass(frozen=True)
class GlassPose:
    pressure: float = 0.
    light_x: float = .25
    light_y: float = .15


REST_POSE = GlassPose()
_MAX_BEND = math.tan(math.asin(.95)-math.asin(.95/1.5))


class GlassMotion:
    """A finite, time-based response; capture cadence never drives animation."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.pose = REST_POSE
        self.target = REST_POSE
        self.down = False
        self.last_time = None
        self.hold_until = 0.

    def point(self, x, y, now, *, down=None):
        if down is not None:
            self.down = down
        if down is False:
            self.target = REST_POSE
            self.hold_until = 0.
        else:
            self.target = GlassPose(float(self.down), max(0., min(1., x)), max(0., min(1., y)))
            self.hold_until = now + .12
        if self.last_time is None:
            self.last_time = now

    def move(self, dx, dy, now):
        self.point(.25 + max(-.25, min(.6, dx / 40)),
                   .15 + max(-.15, min(.7, dy / 40)), now)

    def step(self, now):
        if not self.down and now >= self.hold_until:
            self.target = REST_POSE
        elapsed = max(0., now - (self.last_time if self.last_time is not None else now))
        self.last_time = now
        amount = 1 - math.exp(-elapsed / .065)
        values = [a + (b-a)*amount for a, b in zip(
            (self.pose.pressure, self.pose.light_x, self.pose.light_y),
            (self.target.pressure, self.target.light_x, self.target.light_y))]
        target = (self.target.pressure, self.target.light_x, self.target.light_y)
        settled = max(abs(a-b) for a, b in zip(values, target)) < .001
        self.pose = self.target if settled else GlassPose(*values)
        active = not settled or (not self.down and self.target != REST_POSE)
        if not active:
            self.last_time = None
        return active


def lens_sample(x, y, width, height, radius, pressure=0.):
    """Map a surface coordinate to the background through a smooth convex rim.

    Identity in the centre. Shared mesh vertices use this same function, so
    neighboring patches meet without the old concentric magnification steps.
    """
    radius = max(0., min(float(radius), width/2, height/2))
    if radius == 0:
        return x, y
    qx = abs(x-width/2) - (width/2-radius)
    qy = abs(y-height/2) - (height/2-radius)
    px, py = max(qx, 0.), max(qy, 0.)
    length = math.hypot(px, py)
    distance = min(max(qx, qy), 0.) + length - radius
    # Beyond a rounded corner's radius the SDF normal has a medial-axis kink.
    # Finish the lens shoulder before that axis, including small UI radii.
    band = max(.01, min(12., min(width, height)*.24, radius))
    t = max(0., min(1., 1 + min(0., distance)/band))
    if t == 0:
        return x, y
    t = t*t*t*(t*(6*t-15)+10)
    nx, ny = ((px/length, py/length) if length > 1e-9 else
              ((1., 0.) if qx >= qy else (0., 1.)))
    nx *= -1 if x < width/2 else 1
    ny *= -1 if y < height/2 else 1
    profile = math.tan(math.asin(.95*t)-math.asin(.95*t/1.5)) / _MAX_BEND
    strength = min(5.5, band*.46) * (1 - .22*max(0., min(1., pressure)))
    return x-nx*profile*strength, y-ny*profile*strength


def _axis(length, radius):
    shoulder = min(length//2, math.ceil(max(radius, min(12., length*.24))))
    step = max(1 if radius < 12 else 2, math.ceil(shoulder/24))
    knots = list(range(0, shoulder, step)) + [shoulder]
    return sorted(set(knots + [length-p for p in knots]))


@lru_cache(maxsize=8)
def _lens_patches(width, height, radius):
    """Reuse distance/normal calculations for every pressure and source frame."""
    if width < 1 or height < 1:
        return ()
    radius = max(0., min(radius, width/2, height/2))
    xs, ys = _axis(width, radius), _axis(height, radius)
    vertices = {(x, y): lens_sample(x, y, width, height, radius) for x in xs for y in ys}
    patches = []
    for top, bottom in zip(ys, ys[1:]):
        for left, right in zip(xs, xs[1:]):
            points = ((left, top), (right, top), (right, bottom), (left, bottom))
            samples = [vertices[point] for point in points]
            if all(abs(x-a)+abs(y-b) < 1e-8 for (x, y), (a, b) in zip(points, samples)):
                continue
            offsets = tuple((a-x, b-y) for (x, y), (a, b) in zip(points, samples))
            patches.append((QRectF(left, top, right-left, bottom-top), points, offsets))
    return tuple(patches)


@lru_cache(maxsize=24)
def lens_mesh(width, height, radius, pressure_step):
    """Bounded mesh, dense at curved edges and a single calm centre patch."""
    factor = 1 - .22*max(0., min(1., pressure_step/8))
    result = []
    for rect, points, offsets in _lens_patches(width, height, radius):
        samples = [(x+dx*factor, y+dy*factor) for (x, y), (dx, dy) in zip(points, offsets)]
        # Most of a long toolbar is a straight edge. Its affine mapping avoids
        # projective setup and preserves Qt's fast scanline path.
        a, b, c, d = samples
        if a[0] == d[0] and b[0] == c[0] and a[1] == b[1] and c[1] == d[1]:
            sw, sh = b[0]-a[0], d[1]-a[1]
            if abs(sw) < 1e-8 or abs(sh) < 1e-8:
                continue
            sx, sy = rect.width()/sw, rect.height()/sh
            transform = QTransform(sx, 0., 0., sy, rect.left()-a[0]*sx, rect.top()-a[1]*sy)
        else:
            transform = QTransform()
            if not QTransform.quadToQuad(QPolygonF([QPointF(*p) for p in samples]),
                                        QPolygonF([QPointF(*p) for p in points]), transform):
                continue
        result.append((rect, transform))
    return tuple(result)


def refract_backdrop(source, radius, pressure=0.):
    """Native Qt raster sampling; geometry is cached across background frames."""
    if source.isNull():
        return QImage()
    output = source.copy()
    p = QPainter(output)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    identity = QTransform()
    for clip, transform in lens_mesh(source.width(), source.height(), radius,
                                     round(max(0., min(1., pressure))*8)):
        p.setWorldTransform(identity)
        p.setClipRect(clip)
        p.setWorldTransform(transform)
        p.drawImage(0, 0, source)
    p.end()
    return output


def paint_glints(painter, rect, radius, pose=REST_POSE):
    """Directional outer reflection and inner caustic, confined to the rim."""
    radius = min(radius, rect.width()/2, rect.height()/2)
    # Keep an ambient reflection across the entire contour. A radial highlight
    # follows input without a linear gradient flipping when it crosses centre.
    light = QLinearGradient(rect.topLeft(), rect.bottomRight())
    light.setColorAt(0., QColor(255, 255, 255, round(180+35*pose.pressure)))
    light.setColorAt(.3, QColor(255, 255, 255, 65))
    light.setColorAt(.55, QColor(255, 255, 255, 12))
    light.setColorAt(.78, QColor(255, 255, 255, 35))
    light.setColorAt(1., QColor(255, 255, 255, 135))
    painter.save()
    # A thin bright rim with an adjacent dark shoulder gives thickness on both
    # light slides and dark slides, without drawing a broad translucent frame.
    for inset, width, brush in ((3.4, 2.8, QColor(0, 0, 0, 16)),
                                (2.1, .8, QColor(255, 255, 255, 30)),
                                (.8, 1.25, light)):
        if rect.width() <= 2*inset or rect.height() <= 2*inset:
            continue
        path = QPainterPath()
        path.addRoundedRect(rect.adjusted(inset, inset, -inset, -inset),
                            max(0., radius-inset), max(0., radius-inset))
        painter.strokePath(path, QPen(brush, width))
    strength = min(1., abs(pose.light_x-.25)+abs(pose.light_y-.15)+pose.pressure*.4)
    if strength > 0 and rect.width() > 1.6 and rect.height() > 1.6:
        spot = QRadialGradient(
            QPointF(rect.left()+rect.width()*pose.light_x, rect.top()+rect.height()*pose.light_y),
            max(20., min(rect.width(), rect.height())*1.6))
        spot.setColorAt(0, QColor(255, 255, 255, round(115*strength)))
        spot.setColorAt(.65, QColor(255, 255, 255, round(45*strength)))
        spot.setColorAt(1, QColor(255, 255, 255, 0))
        painter.strokePath(path, QPen(spot, 2.2))
    painter.restore()
