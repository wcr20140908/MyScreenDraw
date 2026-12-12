# SPDX-License-Identifier: GPL-3.0-or-later
"""Causal ink filtering and variable-width geometry; no delayed final beautification.

Position and width have independent, per-contact filters, following the realtime
design discussed in docs/research/pen-quality-and-live-rendering-2026-12-02.md.
No CE/WPF implementation is copied. Event time, not GUI scheduling, drives speed.
"""
from collections import deque
import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QPainterPath


def event_time(event):
    """Qt timestamps are milliseconds; synthetic/legacy events may report zero."""
    try:
        value = float(event.timestamp())
        return value / 1000.0 if math.isfinite(value) and value > 0 else None
    except (AttributeError, TypeError, ValueError):
        return None


class RealtimeStroke:
    def __init__(self, point, width, style, options, speed_enabled, pressure, timestamp, px_per_mm, max_lag=.5):
        self.raw = self.point = (point.x(), point.y())
        self.width = self.base = float(width)
        self.style, self.options = style, options
        self.speed_enabled = speed_enabled
        self.timestamp = timestamp
        self.px_per_mm = max(0.1, px_per_mm)
        self.max_lag = max_lag
        self.speed = None
        self.length = 0.0
        self.tail = deque()
        self.taper = (min(18.0, max(4.0, width * 1.25)) * options.get("taper", 100) / 100.0
                      if style in ("fountain", "brush") else 0.0)
        self.width = self._target(0, 1, pressure)

    def _target(self, dx, dy, pressure):
        base = self.base
        if self.style == "brush":
            base *= 1.45
        elif self.style == "fountain":
            base *= 0.4 + abs(math.sin(math.atan2(dy, dx) - math.pi / 4))
        # Pressure remains useful even when simulated speed variation is off.
        strength = self.options.get("pressure", 100) / 100.0
        pressure = max(.08, min(1.0, pressure))
        base *= 1.0 - (1.0 - (.25 + .75 * pressure)) * strength
        if self.speed_enabled and self.speed is not None:
            base *= 1.0 - .30 * self.speed / (self.speed + 300.0)
        if self.taper:
            base *= .35 + .65 * min(1.0, self.length / max(6.0, self.base * 2.0))
        return max(.6, base)

    def add(self, point, pressure, timestamp):
        raw = (point.x(), point.y())
        dx, dy = raw[0] - self.raw[0], raw[1] - self.raw[1]
        distance = math.hypot(dx, dy)
        if distance < min(.15, self.max_lag * .3):
            return []  # A stationary sample cannot grow a blob or rewrite the tip.
        elapsed = timestamp - self.timestamp if timestamp is not None and self.timestamp is not None else 1 / 120
        if elapsed <= 0:
            elapsed = 1 / 120
        elapsed = max(.001, min(1., elapsed))
        speed = distance / elapsed
        speed_mm = speed / self.px_per_mm
        alpha = -math.expm1(-elapsed / .025)
        self.speed = speed_mm if self.speed is None else self.speed + alpha * (speed_mm - self.speed)
        # Light adaptive position filtering, with a hard spatial lag limit.
        # Unlike a midpoint chain, this never waits for the next input sample.
        cutoff = 18.0 + .04 * speed
        a = 1.0 / (1.0 + 1.0 / (2 * math.pi * cutoff * elapsed))
        px = self.point[0] + a * (raw[0] - self.point[0])
        py = self.point[1] + a * (raw[1] - self.point[1])
        lag = math.hypot(raw[0] - px, raw[1] - py)
        if lag > self.max_lag:
            px, py = raw[0] + (px - raw[0]) * self.max_lag / lag, raw[1] + (py - raw[1]) * self.max_lag / lag
        sx, sy = self.point
        length = math.hypot(px - sx, py - sy)
        # The envelope already varies continuously along a segment. Extra dots
        # do not make it smoother; only subdivide long input gaps for the filter.
        steps = max(1, math.ceil(length / max(4.0, min(8.0, self.base * .75))))
        result = []
        previous = self.point
        for index in range(1, steps + 1):
            t = index / steps
            current = (sx + (px - sx) * t, sy + (py - sy) * t)
            start_length = self.length
            self.length += length / steps
            target = self._target(dx, dy, pressure)
            wa = -math.expm1(-elapsed / steps / .018)
            width = self.width + wa * (target - self.width)
            # Bound the rate per travelled distance, not per event or subsegment.
            change = max(.015, length / steps * .18)
            width = max(self.width - change, min(self.width + change, width))
            result.append((*previous, *current, self.width, width, start_length, self.length))
            previous, self.width = current, width
        self.raw, self.point, self.timestamp = raw, (px, py), timestamp
        return result

    def tip_width(self, width, length):
        if not self.taper:
            return round(width, 3)
        ratio = min(1.0, max(0.0, (self.length - length) / self.taper))
        # Smooth shoulders prevent a visible kink where the stable body meets the tip.
        ratio = ratio * ratio * (3 - 2 * ratio)
        return round(max(.35, width * (.14 + .86 * ratio)), 3)


def ink_outline(segments):
    """One continuous silhouette per connected run, without overlapping caps."""
    path = QPainterPath()
    path.setFillRule(Qt.FillRule.WindingFill)
    runs, nodes = [], []
    end = None
    for segment in segments:
        line = segment["line"]
        start, finish = (line.x1(), line.y1()), (line.x2(), line.y2())
        w0, w1 = segment["ink"]
        if start != end:
            if nodes:
                runs.append(nodes)
            nodes = [(*start, w0 / 2)]
        elif nodes:
            x, y, radius = nodes[-1]
            nodes[-1] = (x, y, max(radius, w0 / 2))
        if finish == start:
            x, y, radius = nodes[-1]
            nodes[-1] = (x, y, max(radius, w1 / 2))
        else:
            nodes.append((*finish, w1 / 2))
        end = finish
    if nodes:
        runs.append(nodes)
    for nodes in runs:
        if len(nodes) == 1:
            x, y, r = nodes[0]
            path.addEllipse(QPointF(x, y), r, r)
            continue
        normals = []
        for a, b in zip(nodes, nodes[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            distance = max(1e-9, math.hypot(dx, dy))
            normals.append((-dy / distance, dx / distance))
        left, right = [], []
        for i, (x, y, r) in enumerate(nodes):
            nx, ny = normals[min(i, len(normals)-1)]
            if 0 < i < len(nodes)-1:
                ax, ay = normals[i-1]
                bx, by = ax + nx, ay + ny
                magnitude = math.hypot(bx, by)
                if magnitude > .1:
                    nx, ny = bx / magnitude, by / magnitude
                    r *= min(1.35, 1.0 / max(.1, nx * ax + ny * ay))
            left.append((x + nx*r, y + ny*r))
            right.append((x - nx*r, y - ny*r))
        path.moveTo(*left[0])
        for point in left[1:]:
            path.lineTo(*point)
        x, y, r = nodes[-1]
        nx, ny = normals[-1]
        path.arcTo(QRectF(x-r, y-r, r*2, r*2), math.degrees(math.atan2(-ny, nx)), 180)
        for point in reversed(right[:-1]):
            path.lineTo(*point)
        x, y, r = nodes[0]
        nx, ny = normals[0]
        path.arcTo(QRectF(x-r, y-r, r*2, r*2), math.degrees(math.atan2(ny, -nx)), 180)
        path.closeSubpath()
    return path
