# SPDX-License-Identifier: GPL-3.0-or-later
"""Fail-closed palm-erasing decisions, with no Qt, UI, ink or undo side effects.

Feed complete touchscreen frames (including stationary/released contacts) only.
The adapter must provide genuine QEventPoint.ellipseDiameters() in logical pixels;
use None when area is unsupported or unavailable. Do not derive area from pressure,
mouse events, or assume Windows PALM flags. These conservative software defaults
are NOT real-device calibration or acceptance evidence.

The caller owns tool selection, touch/mouse arbitration and the erase transaction:
* drawing_allowed is True only in the permitted drawing tools (PEN/MARKER).
* pen_active/writing_active must be reliably False; unknown states fail closed.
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
    return PalmEraserConfig(enabled=preferences["enabled"], min_short_axis=short,
        min_long_axis=long, confirm_seconds={"low": .16, "medium": .08, "high": .04}[preferences["sensitivity"]])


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


@dataclass(frozen=True)
class TouchContact:
    """One Qt touchscreen sample; phases: pressed/updated/stationary/released.

    position and ellipse_diameters are two-number tuples in view logical pixels.
    Missing or malformed measurements are rejected by update(), not guessed.
    """

    id: int
    phase: str
    position: tuple[float, float]
    ellipse_diameters: tuple[float, float] | None = None


@dataclass(frozen=True)
class PalmDecision:
    """action: none/candidate/begin/move/end. Only begin/move carry geometry."""

    action: str = "none"
    consume_touch: bool = False
    contact_id: int | None = None
    position: tuple[float, float] | None = None
    radius_document: float | None = None


class PalmEraser:
    """One palm session at a time, with no mid-stroke finger-to-palm escalation.

    update() accepts a complete list/tuple of TouchContact and a monotonic timestamp
    in seconds. Empty/all-released frames end the sequence. Ordinary, uncertain or
    conflicting contacts are blocked until that boundary; only owned candidate/palm
    sequences are consumed. A second contact ends an active erase, even if the second
    contact is released in this frame. Roaming must retain dispatch priority.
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
        self._frames = 0
        self._last_timestamp = None
        self._zoom = None

    def _stop(self):
        was_active = self._mode == "active"
        result = PalmDecision("end" if was_active else "none", self._owns_sequence,
                              self._contact_id if was_active else None)
        self._mode = "idle"
        self._contact_id = None
        self._candidate_since = None
        self._frames = 0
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
                or pen_active is not False or writing_active is not False or len(contacts) != 1):
            return self._stop()

        point = contacts[0]
        now = _number(timestamp)
        scale = _number(zoom)
        position = _pair(point.position)
        diameters = _pair(point.ellipse_diameters)
        if now is None or now < 0 or scale is None or scale <= 0 or position is None or diameters is None:
            return self._stop()
        short, long = sorted(diameters)
        if (short < self.config.min_short_axis or long < self.config.min_long_axis
                or long > self.config.max_contact_axis):
            return self._stop()
        radius = min(long, self.config.max_eraser_diameter) / 2.0 / scale
        if not math.isfinite(radius) or radius <= 0:
            return self._stop()

        if self._mode == "idle":
            if point.phase != "pressed":
                return self._stop()
            self._mode = "candidate"
            self._owns_sequence = True
            self._contact_id = point.id
            self._candidate_since = self._last_timestamp = now
            self._frames = 1
            self._zoom = scale
            return self._candidate()

        if (point.id != self._contact_id or point.phase == "pressed"
                or scale != self._zoom or now < self._last_timestamp):
            return self._stop()
        if now == self._last_timestamp:
            return self._candidate() if self._mode == "candidate" else PalmDecision(consume_touch=True)
        self._last_timestamp = now
        self._frames += 1
        if self._mode == "candidate":
            # Nanosecond epsilon handles decimal-second roundoff, not extra debounce time.
            if self._frames < 2 or now - self._candidate_since + 1e-9 < self.config.confirm_seconds:
                return self._candidate()
            self._mode = "active"
            action = "begin"
        elif point.phase == "stationary":
            return PalmDecision(consume_touch=True)
        else:
            action = "move"
        return PalmDecision(action, True, self._contact_id, position, radius)
