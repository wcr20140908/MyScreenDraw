# SPDX-License-Identifier: GPL-3.0-or-later
"""Palm-erasing decisions, with no Qt, UI, ink or undo side effects.

Feed complete touchscreen frames (including stationary/released contacts) only.
The adapter must provide genuine QEventPoint.ellipseDiameters() in logical pixels;
use None when area is unsupported or unavailable. Do not derive area from pressure,
mouse events, or assume Windows PALM flags. These conservative software defaults
are NOT real-device calibration or acceptance evidence.

The caller owns tool selection, touch/mouse arbitration and the erase transaction:
* drawing_allowed is True only in the permitted drawing tools (PEN/MARKER).
* pen_active/writing_active must be reliably False; unknown states fail closed.
* watch leaves a brief opportunity for a finger-sized first sample to expand.
* candidate consumes touch but does not erase. Suppress its synthetic mouse too.
* begin/move carry a VIEW position and a DOCUMENT radius. Convert the position
  through the board transform; do not apply DPR again or reconnect interrupted paths.
* begin opens a temporary circular-erase session, not a permanent tool change.
  Commit exactly one undo entry on end only if that session actually changed ink.
* end never carries geometry. Release/cancel preserves already-visible edits and
  their undoability. Cancel before page/tool changes; do not overwrite a newer tool.
* cancel() drains the current sequence. For Qt TouchCancel, call
  cancel(sequence_ended=True), since Qt may not send a subsequent TouchEnd.

All snapshots and decisions are immutable; inputs are never changed. The controller
is an ordinary per-canvas object to be used serially by its owner's input dispatcher.
"""
from dataclasses import dataclass
import math
from numbers import Real


__all__ = ["PalmEraserConfig", "TouchContact", "PalmDecision", "PalmEraser",
           "normalize_preferences", "config_from_preferences"]


def normalize_preferences(value):
    """Persist independent, conservative preferences; malformed fields fail closed."""
    value = value if isinstance(value, dict) else {}
    return {
        "enabled": value.get("enabled") is True,
        "area": value.get("area") if value.get("area") in ("small", "medium", "large") else "medium",
        "sensitivity": value.get("sensitivity") if value.get("sensitivity") in ("low", "medium", "high") else "medium",
    }


def config_from_preferences(value):
    preferences = normalize_preferences(value)
    short, long = {"small": (40, 55), "medium": (60, 80), "large": (80, 110)}[preferences["area"]]
    sensitivity = preferences['sensitivity']
    scale = {'small': .82, 'medium': 1., 'large': 1.32}[preferences['area']]
    scale *= {'low': 1.16, 'medium': 1., 'high': .82}[sensitivity]
    return PalmEraserConfig(enabled=preferences['enabled'], min_short_axis=short,
        min_long_axis=long, confirm_seconds={'low': .16, 'medium': .08, 'high': .04}[sensitivity],
        edge_scale=scale)


def _number(value):
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    try:
        number = float(value)
    except (ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _pair(value):
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        return None
    x, y = (_number(part) for part in value)
    return None if x is None or y is None else (x, y)


@dataclass(frozen=True)
class PalmEraserConfig:
    """Logical-pixel thresholds; explicit opt-in, not hardware-verified values."""

    enabled: bool = False
    min_short_axis: float = 60.0
    min_long_axis: float = 80.0
    confirm_seconds: float = 0.08
    max_contact_axis: float = 512.0
    max_eraser_diameter: float = 160.0
    # None keeps the exact rectangular single-contact contract for callers
    # specifying their own thresholds. Product preferences enable edge tracking.
    edge_scale: float | None = None

    def __post_init__(self):
        if not isinstance(self.enabled, bool):
            raise ValueError("enabled must be a boolean")
        for name in ("min_short_axis", "min_long_axis", "confirm_seconds",
                     "max_contact_axis", "max_eraser_diameter"):
            number = _number(getattr(self, name))
            if number is None or number <= 0:
                raise ValueError(name + " must be positive and finite")
            object.__setattr__(self, name, number)
        if not self.min_short_axis <= self.min_long_axis <= self.max_contact_axis:
            raise ValueError("contact thresholds must be ordered within the area limit")
        if self.max_eraser_diameter > self.max_contact_axis:
            raise ValueError("eraser diameter must not exceed the contact limit")
        if self.edge_scale is not None and not .5 <= (_number(self.edge_scale) or 0.) <= 2.:
            raise ValueError('invalid edge scale')


@dataclass(frozen=True)
class TouchContact:
    """One Qt touchscreen sample; phases: pressed/updated/stationary/released.

    position and ellipse_diameters are two-number tuples in view logical pixels.
    Missing size supports cluster motion only, never single-point erasure.
    """

    id: int
    phase: str
    position: tuple[float, float]
    ellipse_diameters: tuple[float, float] | None = None


@dataclass(frozen=True)
class PalmDecision:
    """Only begin/move carry geometry; lead_in is confirmed travel in view pixels."""

    action: str = "none"
    consume_touch: bool = False
    contact_id: int | None = None
    position: tuple[float, float] | None = None
    radius_document: float | None = None
    lead_in: tuple[tuple[float, float], ...] = ()


@dataclass(frozen=True)
class _Footprint:
    center: tuple[float, float]
    diameter: float
    # A split edge must translate as a group. A small round patch must move
    # too; pressing a fingertip harder in place is not an erase gesture.
    needs_motion: bool


def _footprint(points, config, active):
    """Combine parts of one palm, never the bounding box of arbitrary fingers."""
    axes = []
    for point in points:
        pair = _pair(point.ellipse_diameters)
        if pair is None or pair == (0., 0.):
            if point.ellipse_diameters is not None and pair is None:
                return None
            axes.append((0., 0.))
        elif min(pair) <= 0 or max(pair) > config.max_contact_axis:
            return None
        else:
            axes.append(tuple(sorted(pair)))
    scale = config.edge_scale
    if len(points) == 1:
        short, long = axes[0]
        if short >= config.min_short_axis and long >= config.min_long_axis:
            return _Footprint(points[0].position, long, False)
        if scale is None:
            return None
        # The outer edge of a hand can be long and quite thin. Keep an
        # absolute floor so a highly sensitive setting still rejects a pen.
        threshold = scale * (.73 if active else 1.)
        elongated = (short >= max(9., 12.*threshold) and long >= 44.*threshold
                      and 1.55 <= long/short <= 6.)
        broad = short >= max(23., 31.*threshold) and long >= max(26., 36.*threshold)
        if elongated or broad:
            return _Footprint(points[0].position, max(46., long), short < 40. or long < 55.)
        return None

    if scale is None or len(points) > 12:
        return None
    xy = [p.position for p in points]
    distances = [math.dist(a, b) for i, a in enumerate(xy) for b in xy[:i]]
    span = max(distances)
    if min(distances) < 2. or span > 128.:
        return None
    # Require a connected cluster. In particular a remote independent contact
    # must not pull the eraser across the gap between two writers.
    pending = set(range(1, len(xy)))
    frontier = [0]
    while frontier:
        pos = xy[frontier.pop()]
        adjacent = {i for i in pending if math.dist(pos, xy[i]) <= 52.}
        pending -= adjacent
        frontier.extend(adjacent)
    if pending:
        return None
    largest = max(long for _, long in axes)
    if len(points) == 2:
        # Two normal fingertips, even parallel ones, are not enough evidence.
        if not any(s >= max(11., 13.*scale) and l >= max(24., 28.*scale)
                   and (l >= 1.4*s or s >= 23.) for s, l in axes):
            return None
        if span < 9. or min(s for s, _ in axes) < 7.:
            return None
    elif span < max(18., 27.*scale) or (largest == 0 and span > 93.):
        return None
    x, y = zip(*xy)
    center = ((min(x)+max(x))*.5, (min(y)+max(y))*.5)
    extent = max(2.*math.dist(center, pt) + axis[1] for pt, axis in zip(xy, axes))
    return _Footprint(center, max(48., extent, span + 10.), True)


def _translation(origin, current):
    """Centroid travel and worst residual after removing that translation."""
    common = origin.keys() & current.keys()
    moves = [(current[k][0]-origin[k][0], current[k][1]-origin[k][1]) for k in common]
    dx = sum(x for x, _ in moves)/len(moves)
    dy = sum(y for _, y in moves)/len(moves)
    return math.hypot(dx, dy), max(math.hypot(x-dx, y-dy) for x, y in moves)


class PalmEraser:
    """Track one patch until lift. Never take over an established stroke.

    idle -> watch (brief, non-exclusive) -> candidate -> active. Conflicts
    block re-entry until all contacts are up, including after cancellation.
    """

    def __init__(self, config: PalmEraserConfig | None = None):
        if config is None:
            config = PalmEraserConfig()
        self._check_config(config)
        self._config = config
        self._reset()

    @property
    def config(self):
        return self._config

    @staticmethod
    def _check_config(config):
        if not isinstance(config, PalmEraserConfig):
            raise TypeError("config must be PalmEraserConfig")

    def _reset(self):
        self._mode = "idle"
        self._sequence_open = False
        self._blocked = False
        self._owns_sequence = False
        self._contact_id = None
        self._candidate_since = None
        self._origin = {}
        self._previous = {}
        self._trail = []
        self._diameter = 0.
        self._gap = False
        self._last_timestamp = None
        self._zoom = None

    def _stop(self):
        was_active = self._mode == "active"
        result = PalmDecision("end" if was_active else "none", self._owns_sequence,
                              self._contact_id if was_active else None)
        self._mode = "idle"
        self._contact_id = None
        self._candidate_since = None
        self._trail.clear()
        self._zoom = None
        self._blocked = self._sequence_open
        return result

    def cancel(self, *, sequence_ended: bool = False) -> PalmDecision:
        """End once, with no new erase geometry; optionally end a Qt-cancelled sequence."""
        if not isinstance(sequence_ended, bool):
            raise TypeError("sequence_ended must be a boolean")
        result = self._stop()
        if sequence_ended:
            self._reset()
        return result

    def configure(self, config: PalmEraserConfig) -> PalmDecision:
        """Apply settings safely, ending any session; do not rearm a down contact."""
        self._check_config(config)
        result = self._stop()
        self._config = config
        return result

    @staticmethod
    def _valid_frame(contacts):
        if not isinstance(contacts, (tuple, list)):
            return False
        ids = set()
        for point in contacts:
            if not isinstance(point, TouchContact):
                return False
            if isinstance(point.id, bool) or not isinstance(point.id, int) or point.id < 0:
                return False
            if point.id in ids or point.phase not in ("pressed", "updated", "stationary", "released"):
                return False
            ids.add(point.id)
        return True

    def _candidate(self):
        return PalmDecision("candidate", True, self._contact_id)

    def update(self, contacts, *, timestamp: float, drawing_allowed: bool = False,
               roaming: bool | None = None, pen_active: bool | None = None,
               writing_active: bool | None = None, zoom: float = 1.0) -> PalmDecision:
        """Decide before dispatching touch or its synthetic mouse; never change ink."""
        if not self._valid_frame(contacts):
            self._sequence_open = True
            return self._stop()
        # Release has no geometry and must work even without area, valid time or zoom.
        if not contacts or all(point.phase == "released" for point in contacts):
            result = self._stop()
            self._reset()
            return result
        self._sequence_open = True
        if self._blocked:
            return PalmDecision(consume_touch=self._owns_sequence)
        if (not self.config.enabled or drawing_allowed is not True or roaming is not False
                or pen_active is not False or writing_active is not False):
            return self._stop()
        now = _number(timestamp)
        scale = _number(zoom)
        points = [p for p in contacts if p.phase != 'released']
        positions = {p.id: _pair(p.position) for p in points}
        if (now is None or now < 0 or scale is None or scale <= 0 or None in positions.values()
                or len(points) > 12 or (self.config.edge_scale is None and len(contacts) != 1)):
            return self._stop()
        if self._mode == 'idle':
            if any(p.phase != 'pressed' for p in contacts):
                return self._stop()
            self._zoom = scale
            self._candidate_since = now
            self._origin = positions
        elif (scale != self._zoom or now < self._last_timestamp
              or not positions.keys() & self._previous.keys()
              or any(p.phase == 'pressed' and p.id in self._previous for p in points)):
            return self._stop()
        if self._mode == 'watch':
            # Only the first few millimetres can be reclassified. Once writing
            # starts even a large sensor spike cannot take ownership.
            if (now - self._candidate_since > .065 or len(points) < len(contacts)
                    or any(math.dist(pos, self._origin[k]) > 16. for k, pos in positions.items()
                           if k in self._origin)):
                return self._stop()
        active = self._mode == 'active'
        patch = _footprint(points, self.config, active)
        if self._gap and now - self._last_timestamp > .045:
            return self._stop()
        if patch is None:
            # A split palm often coalesces to a single weak return for one
            # frame. Keep ownership, but emit no geometry from that sample.
            if (active and self.config.edge_scale is not None and len(self._previous) >= 2
                    and positions.keys() <= self._previous.keys() and now - self._last_timestamp <= .045
                    and all(math.dist(pos, self._trail[-1]) <= self._diameter for pos in positions.values())):
                self._gap = True
                return PalmDecision(consume_touch=True)
            if (self.config.edge_scale is not None and self._mode in ('idle', 'watch')
                    and len(points) <= 2 and (len(points) == 1 or math.dist(*positions.values()) <= 55.)):
                self._mode = 'watch'
                self._previous = positions
                self._last_timestamp = now
                return PalmDecision('watch')
            return self._stop()
        position = tuple(patch.center)
        diameter = min(patch.diameter, self.config.max_eraser_diameter)
        if active:
            diameter = .7 * self._diameter + .3 * diameter
        radius = diameter / 2. / scale
        if not math.isfinite(radius) or radius <= 0:
            return self._stop()
        if self._mode in ('idle', 'watch'):
            self._mode = 'candidate'
            self._owns_sequence = True
            self._contact_id = min(positions)
            self._origin = self._previous = positions
            self._trail = [position]
            self._candidate_since = self._last_timestamp = now
            self._diameter = diameter
            return self._candidate()

        if now == self._last_timestamp:
            return PalmDecision(consume_touch=True) if active else self._candidate()
        self._gap = False
        if self.config.edge_scale is not None:
            # Do not connect an ID reused on the other side of the board.
            dt = now - self._last_timestamp
            # A broad, already confirmed palm may have a coalesced last
            # sample at the shared-board divider. Thin edges get less leeway.
            broad = active and not patch.needs_motion and diameter >= 75.
            limit = min(680., diameter + 5600.*dt) if broad else min(300., 55. + 4800.*dt)
            if math.dist(position, self._trail[-1]) > limit:
                return self._stop()
            travel, residual = _translation(self._previous, positions)
            if residual > 7. + min(7., travel*.3):
                return self._stop()
        self._last_timestamp = now
        self._previous = positions
        self._diameter = diameter
        if active:
            if all(p.phase == 'stationary' for p in points):
                return PalmDecision(consume_touch=True)
            self._trail = [position]
            return PalmDecision('move', True, self._contact_id, position, radius)

        # Newly split or merged contacts must demonstrate a shared movement
        # before a cluster can erase. A change of centroid alone isn't motion.
        if self._origin.keys() != positions.keys():
            self._origin = positions
            self._candidate_since = now
            self._trail = [position]
            return self._candidate()
        travel, residual = _translation(self._origin, positions)
        delay = self.config.confirm_seconds
        if self.config.edge_scale is not None:
            if residual > 5. + min(5., travel*.25):
                return self._stop()
            if travel >= 6. * self.config.edge_scale:
                if residual > .65 * travel:
                    return self._candidate()
                # A full-width sweep is already strong evidence even at 60 Hz.
                delay *= .14 if travel >= 22. else .23
            elif patch.needs_motion:
                return self._candidate()
            elif diameter >= self.config.min_long_axis:
                delay *= .48
        if now - self._candidate_since + 1e-9 < delay:
            if len(self._trail) < 16 and math.dist(position, self._trail[-1]) >= 2.:
                self._trail.append(position)
            return self._candidate()
        self._mode = 'active'
        lead = tuple(self._trail) if self.config.edge_scale is not None and self._trail != [position] else ()
        self._trail = [position]
        return PalmDecision('begin', True, self._contact_id, position, radius, lead)
