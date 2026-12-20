# SPDX-License-Identifier: GPL-3.0-or-later
"""Causal ink dynamics. Stroke travel drives the nib; event time drives speed.

Only the live tip is mutable. The saved line and two widths are sufficient to
render a stroke at any scale without re-running the dynamics on release or load.
"""
from collections import deque
import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QPainterPath


# Stored with new brush/fountain segments. The unversioned and v2 outlines
# remain reproducible from their original widths, without replaying dynamics.
NIB_VERSION = 3


def event_time(event):
    """Qt timestamps are milliseconds; synthetic/legacy events may report zero."""
    try:
        value = float(event.timestamp())
        return value / 1000.0 if math.isfinite(value) and value > 0 else None
    except (AttributeError, TypeError, ValueError):
        return None


def _smooth(t):
    t = min(1., max(0., t))
    return t * t * (3. - 2. * t)


class RealtimeStroke:
    def __init__(self, point, width, style, options, speed_enabled, pressure, timestamp, px_per_mm, max_lag=.5):
        self.raw = self.point = (point.x(), point.y())
        self.base = float(width)
        self.style, self.options = style, options
        self.speed_enabled = speed_enabled
        self.timestamp = timestamp
        self.px_per_mm = max(0.1, px_per_mm)
        self.max_lag = max_lag
        self.speed = None
        self.length = 0.0
        self.tail = deque()
        self.heading = None
        self.strength = options.get('pressure', 100) / 100.
        self.pressure = min(1., max(0., pressure))
        self.lift = 0.
        # This is the maximum mutable distance, not the current length of the nib.
        scale = options.get('taper', 100) / 100. if style != 'pen' else float(speed_enabled)
        # Distances in nib widths, plus the fraction already loaded at touchdown.
        tail, entry, self.start = {'brush': (2.9, 1.8, .60),
                                   'fountain': (1.35, .78, .44),
                                   'pen': (1.25, 1.55, .78)}[style]
        self.taper = min(36., max(5., width * tail)) * scale
        self.attack = min(30., max(3., width * entry)) * scale
        # With no heading yet, land on the narrow side of the steel nib.
        self.body = self._target(1., 0., self.pressure, 0.)
        self.width = self._loaded_width()

    def _target(self, ux, uy, pressure, bend):
        # The tuft widens a little while folding into a turn, then recovers.
        # Compress the pressure range in the belly, not at the pointed end.
        load = (1. - pressure) * self.strength
        if self.style == 'brush':
            factor = 1.19 * (1. - .36 * load) * (1. + .105 * bend)
        elif self.style == 'fountain':
            # Project an elliptical nib canted 20 degrees. Both directions of
            # the same stroke have equal width; uprights are heavier than bars.
            cross = .93969262 * uy - .34202014 * ux
            edge = math.sqrt(.76**2 + (1.12**2 - .76**2) * cross**2)
            factor = edge * (1. - (.32 + .23 * _smooth((.5-pressure)/.30)) * load)
        else:
            factor = 1. - .28 * load
        if self.speed_enabled and self.speed is not None:
            factor *= 1. - .16 * self.speed / (self.speed + 200.)
        return max(.6, self.base * factor)

    def _loaded_width(self):
        if not self.attack or self.length >= self.attack:
            return self.body
        # Load quickly, then settle flush with the body (zero shoulder slope).
        return self.body * (1. - (1. - self.start) * (1. - self.length / self.attack)**2)

    def _update_lift(self, pressure):
        # A pressure release can draw a fine hook even at low speed. Without
        # hardware pressure a flick lifts the tip; a slow stop retains weight.
        flick = _smooth((self.speed - 18.) / 275.) if self.speed_enabled else .22
        lift = _smooth((.64 - pressure) / .48) * self.strength
        self.lift = flick + (1. - flick) * lift

    def add(self, point, pressure, timestamp):
        raw = (point.x(), point.y())
        dx, dy = raw[0] - self.raw[0], raw[1] - self.raw[1]
        distance = math.hypot(dx, dy)
        if not math.isfinite(distance) or distance <= min(.15, self.max_lag * .3):
            return []  # A stationary sample cannot grow a blob or rewrite the tip.
        elapsed = timestamp - self.timestamp if timestamp is not None and self.timestamp is not None else 1 / 120
        if not math.isfinite(elapsed) or elapsed <= 0:
            elapsed = 1 / 120
        elapsed = max(.001, min(1., elapsed))
        speed = distance / elapsed
        speed_mm = speed / self.px_per_mm
        alpha = -math.expm1(-elapsed / .025)
        self.speed = speed_mm if self.speed is None else self.speed + alpha * (speed_mm - self.speed)
        # Smooth across the direction of travel more than along it. The
        # spatial bound prevents the centreline lagging on a fast sweep.
        ux, uy = dx / distance, dy / distance
        hx, hy = self.heading or (ux, uy)
        rx, ry = self.point[0] - raw[0], self.point[1] - raw[1]
        across = (ry*hx - rx*hy) / max(.01, hx*hx + hy*hy)
        response_along = 1. / (1. + (145. + .3*speed) * elapsed)
        slip = across * (1. / (1. + (67. + .08*speed) * elapsed) - response_along)
        px, py = raw[0] + rx*response_along - slip*hy, raw[1] + ry*response_along + slip*hx
        lag = math.hypot(raw[0] - px, raw[1] - py)
        if lag > self.max_lag:
            px, py = raw[0] + (px - raw[0]) * self.max_lag / lag, raw[1] + (py - raw[1]) * self.max_lag / lag
        sx, sy = self.point
        length = math.hypot(px - sx, py - sy)
        # Resample sparse device reports in space. A long first or last frame
        # must have enough cross-sections to carry both ends of a short stroke.
        steps = max(1, math.ceil(length / max(2., min(6., self.base * .42))))
        travel = length / steps
        flex = -math.expm1(-travel / max(2., self.base * .75))
        # Relax in time and space so sparse, fast events cannot leave a long
        # thin trail while the pressure filter catches up.
        response = -math.expm1(-elapsed / steps / .021 - travel / max(4., self.base * 1.25))
        if self.style == 'fountain':
            # A rigid nib rotates into its new projection within a short bend.
            response = -math.expm1(-elapsed / steps / .012 - travel / max(1., self.base * .34))
        pressure = min(1., max(0., pressure))
        self._update_lift(pressure)
        result = []
        previous = self.point
        for index in range(1, steps + 1):
            t = index / steps
            current = (sx + (px - sx) * t, sy + (py - sy) * t)
            start_length = self.length
            self.length += travel
            bend = min(1., max(0., 1. - hx*ux - hy*uy))
            hx += flex * (ux - hx)
            hy += flex * (uy - hy)
            p = self.pressure + (pressure - self.pressure) * t
            target = self._target(ux, uy, p, bend)
            # Unload faster than the tuft opens, especially after a heavy tap.
            delta = target - self.body
            damping = response if delta >= 0 else response * (2. - response)
            self.body += max(-.32*travel, min(.20*travel, damping * delta))
            width = self._loaded_width()
            result.append((*previous, *current, self.width, width, start_length, self.length))
            previous, self.width = current, width
        self.heading = hx, hy
        self.pressure = pressure
        self.raw, self.point, self.timestamp = raw, (px, py), timestamp
        return result

    def tip_width(self, width, length):
        if not self.taper or length <= 0.:
            return round(width, 3)
        reach = min(self.length * .56, self.taper * (.50 + .50 * self.lift))
        back = self.length - length
        if back >= reach or not reach:
            return round(width, 3)
        # Do not pinch dots into needles. A long stroke has finite slope at
        # the point, unlike a symmetric smoothstep with a rounded, flat end.
        amount = _smooth(self.length / max(4., self.base * 1.5))
        t = back / reach
        if self.style == 'brush':
            # A resting tuft stays loaded. During a flick the fibres trail
            # behind it, leaving a longer, slightly concave point.
            tip = .40 - .37*self.lift
            slope = 1.45 - .87*self.lift
        elif self.style == 'fountain':
            tip = .21 - .15*self.lift
            slope = 1.72
        else:
            tip = .76 - .47*self.lift
            slope = 1.05
        # Cubic with profile(0)=0, profile(1)=1 and a level shoulder.
        profile = t * (slope + t * (3. - 2.*slope + (slope - 2.)*t))
        return round(max(.16, width * (1. - amount*(1. - tip)*(1. - profile))), 3)


def _soft_rail(path, rail):
    """Round the polygon locally; don't fit a spline across the whole character."""
    for i in range(1, len(rail) - 1):
        x, y = rail[i]
        u, v = rail[i+1]
        path.quadTo(x, y, (x+u)*.5, (y+v)*.5)
    path.lineTo(*rail[-1])


def _steel_rail(path, rail):
    """Keep the flats of a rigid edge, softening only the corner itself."""
    for i in range(1, len(rail) - 1):
        ax, ay = rail[i-1]
        x, y = rail[i]
        bx, by = rail[i+1]
        path.lineTo(x + .18*(ax-x), y + .18*(ay-y))
        path.quadTo(x, y, x + .18*(bx-x), y + .18*(by-y))
    path.lineTo(*rail[-1])


def _soft_outline(path, nodes, normals, nib=None):
    """Sweep a flexing nib. Split folds into overlapping same-winding lobes.

    The two sides settle at different rates on loading/lift. The bias is in
    local stroke coordinates, so moving or rotating saved ink preserves it.
    """
    left, right = [], []
    for i, (x, y, r) in enumerate(nodes):
        nx, ny = normals[min(i, len(normals) - 1)]
        if 0 < i < len(nodes) - 1:
            ax, ay = normals[i-1]
            if ax*nx + ay*ny < -.32:
                # A near reversal has no stable bisector. Finish the incoming
                # sweep before starting the outgoing one in the same fill.
                left.append((x+ax*r, y+ay*r))
                right.append((x-ax*r, y-ay*r))
                _close_sweep(path, left, right, nodes[i], normals[i-1], nib, fold=True)
                left, right = [], []
            else:
                nx, ny = nx + ax, ny + ay
                size = math.hypot(nx, ny)
                nx, ny = nx / size, ny / size
                r *= min(1.16, 2. / size)
        prev = nodes[max(0, i-1)]
        nxt = nodes[min(i+1, len(nodes)-1)]
        slope = (nxt[2] - prev[2]) / max(.01, math.hypot(nxt[0]-prev[0], nxt[1]-prev[1]))
        bias = 0. if not left or i == len(nodes)-1 or nib == 'fountain' else max(-.15, min(.15, slope * .50))
        left.append((x + nx*r*(1.+bias), y + ny*r*(1.+bias)))
        right.append((x - nx*r*(1.-bias), y - ny*r*(1.-bias)))
    _close_sweep(path, left, right, nodes[-1], normals[-1], nib)


def _close_sweep(path, left, right, end, normal, nib, fold=False):
    rail = _steel_rail if nib == 'fountain' else _soft_rail
    path.moveTo(*left[0])
    rail(path, left)
    x, y, r = end
    nx, ny = normal
    if nib == 'fountain' and not fold:
        # Short oblique cut, defined in stroke coordinates so rotations and
        # scaled copies keep the original edge. Folds still need a full join.
        dx, dy = ny*r, -nx*r
        path.cubicTo(x+nx*r+.16*dx, y+ny*r+.16*dy,
                     x-nx*r+.82*dx, y-ny*r+.82*dy, *right[-1])
    else:
        path.arcTo(QRectF(x-r, y-r, r*2, r*2), math.degrees(math.atan2(-ny, nx)), 180)
    rail(path, right[::-1])
    # Slightly slanted entry: the toe lands first, followed by the heel.
    ax, ay = right[0]
    bx, by = left[0]
    dx, dy = (ay-by)*.5, (bx-ax)*.5
    toe, heel = ((.96, .12) if nib == 'fountain' else
                 (1.46, 1.08) if nib == 'brush' else (1.38, .62))
    path.cubicTo(ax+dx*toe, ay+dy*toe, bx+dx*heel, by+dy*heel, bx, by)
    path.closeSubpath()


def ink_outline(segments):
    """One continuous silhouette per connected run, without overlapping caps."""
    path = QPainterPath()
    path.setFillRule(Qt.FillRule.WindingFill)
    runs, nodes = [], []
    end = None
    for segment in segments:
        if end is None:
            version = segment.get('options', {}).get('ink_version')
            nib = segment.get('style') if version == NIB_VERSION else None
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
        if version == 2 or nib in ('brush', 'fountain'):
            _soft_outline(path, nodes, normals, nib)
            continue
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
