# SPDX-License-Identifier: GPL-3.0-or-later
"""Manual, offline ClassIsland profile import and fail-open classroom policy.

No IPC, actions, scripts, settings reads, writes, or upstream synchronization.
Main must explicitly import/save ``profile_to_document(profile)`` in its own data
folder, save GuardConfig preferences, and supply freshly evaluated states.
Rotation positions come from explicitly supplied ClassIsland settings, NEVER ISO
week parity. Only explicit breaks between adjacent enabled lessons can lock.
Unknown fields/rules, active overlays, cross-midnight and inconsistent layouts fail open.
Next-class information is same-day only. All diagnostics are static codes/counts;
subject/teacher names and original identifiers are omitted from normalized data.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
import hashlib
import hmac
import json
import math
from pathlib import Path
import re
import secrets
from typing import Callable, Mapping

MAX_PROFILE_BYTES = 4 * 1024 * 1024
PROFILE_KIND = "myscreendraw-classisland-manual"
PROFILE_VERSION = 1
PRECLASS_SECONDS = 30
_GLOBAL = "00000000-0000-0000-0000-000000000000"
_DEFAULT = "acaf4ef0-e261-4262-b941-34ea93cb4369"
_TIME = re.compile(r"(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,7}))?\Z")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}(?:\.\d{1,7})?)?\Z")
_HASH = re.compile(r"scrypt\$1\$32768\$8\$1\$([0-9a-f]{32})\$([0-9a-f]{64})\Z")


class ProfileValidationError(ValueError):
    """Static diagnostics only; never include raw values or filesystem paths."""


class Phase(str, Enum):
    CLASS = "CLASS"
    BREAK = "BREAK"
    PRECLASS = "PRECLASS"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class TimePoint:
    start: float
    end: float
    kind: int


@dataclass(frozen=True)
class TimeLayout:
    points: tuple[TimePoint, ...]
    supported: bool


@dataclass(frozen=True)
class ClassPlan:
    layout: int | None
    group: int | None
    weekday: int
    cycle_week: int
    cycle_total: int
    enabled: bool
    overlay: bool
    classes: tuple[bool, ...]
    supported: bool


@dataclass(frozen=True, repr=False)
class ScheduleProfile:
    layouts: tuple[TimeLayout, ...]
    plans: tuple[ClassPlan, ...]
    groups: tuple[bool, ...]
    selected_group: int | None
    ordered: tuple[tuple[str, int | None], ...]
    temporary_plan: int | None
    temporary_plan_until: str | None
    temporary_group: int | None
    temporary_group_until: str | None
    temporary_group_enabled: bool
    temporary_group_mode: int
    supported: bool
    fingerprint: str = field(repr=False)

    def __repr__(self):
        return f"ScheduleProfile(layouts={len(self.layouts)}, plans={len(self.plans)}, supported={self.supported})"


@dataclass(frozen=True)
class ScheduleState:
    phase: Phase = Phase.UNKNOWN
    observed_at: datetime | None = None
    next_class_start: datetime | None = None
    next_class_key: str | None = None
    current_class_start: datetime | None = None
    current_class_end: datetime | None = None
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    reason: str = "unknown"

    @property
    def can_lock(self) -> bool:
        return self.is_break_at(self.observed_at)

    def is_break_at(self, now: datetime | None) -> bool:
        """Recheck interval before a UI authorization; stale states cannot extend it."""
        if self.phase != Phase.BREAK or not isinstance(now, datetime) or now.fold:
            return False
        try:
            return (self.observed_at is not None and now.utcoffset() == self.observed_at.utcoffset()
                    and self.valid_from is not None and self.valid_until is not None
                    and self.next_class_start is not None
                    and self.valid_from <= now < self.valid_until
                    and now < self.next_class_start - timedelta(seconds=PRECLASS_SECONDS))
        except Exception:
            return False


def _tree_bounds(root):
    stack = [(root, 0)]
    nodes = 0
    while stack:
        value, depth = stack.pop()
        nodes += 1
        if nodes > 100000 or depth > 48:
            raise ProfileValidationError("profile_structure_limit")
        if isinstance(value, dict):
            if any(not isinstance(k, str) or len(k) > 256 for k in value):
                raise ProfileValidationError("invalid_object_key")
            stack.extend((v, depth + 1) for v in value.values())
        elif isinstance(value, list):
            stack.extend((v, depth + 1) for v in value)
        elif isinstance(value, str):
            if len(value) > MAX_PROFILE_BYTES:
                raise ProfileValidationError("profile_string_limit")
        elif value is not None and type(value) not in (int, float, bool):
            raise ProfileValidationError("invalid_json_type")
        elif type(value) is float and not math.isfinite(value):
            raise ProfileValidationError("invalid_number")


def _collection(value, limit):
    if not isinstance(value, dict) or len(value) > limit:
        raise ProfileValidationError("invalid_collection")
    keys = [k.casefold() for k in value]
    if any(not k or len(k) > 128 for k in keys) or len(set(keys)) != len(keys):
        raise ProfileValidationError("invalid_identifier")
    if any(not isinstance(v, dict) for v in value.values()):
        raise ProfileValidationError("invalid_collection_item")
    return {k.casefold(): v for k, v in value.items()}


def _ref(value, mapping):
    return mapping.get(value.casefold()) if isinstance(value, str) else None


def _flag(row, key, default=False):
    value = row.get(key, default)
    return value if type(value) is bool else default


def _known(row, keys, bools=()):
    return (set(row).issubset(set(keys) | {"Name", "IsActive", "AttachedObjects", "ActionSet"})
            and all(k not in row or type(row[k]) is bool for k in bools))


def _seconds(value):
    match = _TIME.fullmatch(value) if isinstance(value, str) else None
    if not match:
        return None
    h, m, s = map(int, match.group(1, 2, 3))
    if h > 23 or m > 59 or s > 59:
        return None
    fraction = match.group(4) or "0"
    # Python datetime has microsecond precision: sub-microsecond TimeSpans unknown.
    if len(fraction) == 7 and fraction[-1] != "0":
        return None
    return h * 3600 + m * 60 + s + int(fraction) / 10 ** len(fraction)


def _date(value):
    if not isinstance(value, str) or not _DATE.fullmatch(value):
        return None
    try:
        return datetime.fromisoformat(value).date().isoformat()
    except ValueError:
        return None


def _valid_points(points):
    previous_end = -1
    for p in points:
        if p.kind not in (0, 1, 2) or p.start < previous_end:
            return False
        if (p.kind == 2 and p.start != p.end) or (p.kind != 2 and p.end <= p.start):
            return False
        previous_end = p.end
    return bool(points)


def normalize_profile(raw: dict) -> dict:
    """Whitelist an upstream JSON object into an independent, name-free document.

    Unsupported scheduling semantics are preserved only as ``supported=False``.
    A malformed root/oversized structure raises a static ProfileValidationError.
    Does not mutate input, save files, or evaluate ActionSet/AttachedObjects.
    """
    _tree_bounds(raw)
    if not isinstance(raw, dict):
        raise ProfileValidationError("invalid_profile_root")
    layouts_raw = _collection(raw.get("TimeLayouts"), 512)
    plans_raw = _collection(raw.get("ClassPlans"), 2048)
    subjects = _collection(raw.get("Subjects", {}), 4096)
    groups_raw = _collection(raw.get("ClassPlanGroups", {}), 128)
    layout_ids = {k: i for i, k in enumerate(layouts_raw)}
    plan_ids = {k: i for i, k in enumerate(plans_raw)}
    group_ids = {k: i for i, k in enumerate(groups_raw)}
    root_keys = {"Name", "Id", "IsActive", "TimeLayouts", "ClassPlans", "Subjects",
        "IsOverlayClassPlanEnabled", "OverlayClassPlanId", "TempClassPlanId",
        "TempClassPlanSetupTime", "ClassPlanGroups", "SelectedClassPlanGroupId",
        "TempClassPlanGroupId", "TempClassPlanGroupExpireTime", "IsTempClassPlanGroupEnabled",
        "TempClassPlanGroupType", "OrderedSchedules", "AttachedObjects"}
    supported = (set(raw).issubset(root_keys)
        and all(k not in raw or type(raw[k]) is bool for k in ("IsOverlayClassPlanEnabled", "IsTempClassPlanGroupEnabled"))
        # The enabled flag alone is not an overlay; the upstream cache may be null.
        and raw.get("OverlayClassPlanId") in (None, "", _GLOBAL))
    layouts = []
    defaults = []
    for row in layouts_raw.values():
        ok = (_known(row, {"Layouts", "IsOverlay", "OverlaySourceId"}, ("IsOverlay",))
              and not _flag(row, "IsOverlay") and not row.get("OverlaySourceId"))
        raw_points = row.get("Layouts")
        if not isinstance(raw_points, list) or len(raw_points) > 512:
            raise ProfileValidationError("invalid_time_points")
        points, fallback = [], []
        for point in raw_points:
            if not isinstance(point, dict):
                raise ProfileValidationError("invalid_time_point")
            ok &= _known(point, {"StartTime", "EndTime", "StartSecond", "EndSecond", "TimeType", "IsHideDefault", "DefaultClassId", "BreakName"}, ("IsHideDefault",))
            start, end = _seconds(point.get("StartTime")), _seconds(point.get("EndTime"))
            kind = point.get("TimeType")
            # Official 2.1.0.1 TimeLayoutItem.cs:70 and ClassPlan.cs:59-61:
            # zero-duration action points do not participate in lesson timing.
            # Drop the entire object (including ActionSet), never invoke it.
            if type(kind) is int and kind == 3 and start is not None and start == end:
                continue
            if start is None or end is None or type(kind) is not int or kind not in (0, 1, 2):
                ok = False
                # Retain class-slot alignment but never claim this layout is supported.
                start, end, kind = 0, 0, (0 if kind == 0 else 2)
            points.append(TimePoint(start, end, kind))
            if kind == 0:
                fallback.append(point.get("DefaultClassId"))
        ok &= _valid_points(points)
        layouts.append({"points": [vars(p) for p in points], "supported": bool(ok)})
        defaults.append(fallback)
    groups = []
    for key, row in groups_raw.items():
        global_group = key == _GLOBAL
        if not _known(row, {"IsGlobal"}, ("IsGlobal",)) or _flag(row, "IsGlobal") != global_group:
            supported = False
        groups.append(global_group)
    plans = []
    for row in plans_raw.values():
        ok = _known(row, {"TimeLayoutId", "TimeRule", "Classes", "IsOverlay", "OverlaySourceId", "OverlaySetupTime", "IsEnabled", "AssociatedGroup"}, ("IsOverlay", "IsEnabled"))
        layout = _ref(row.get("TimeLayoutId"), layout_ids)
        group = _ref(row.get("AssociatedGroup", _DEFAULT), group_ids)
        rule = row.get("TimeRule")
        if not isinstance(rule, dict):
            rule, ok = {}, False
        ok &= _known(rule, {"WeekDay", "WeekCountDiv", "WeekCountDivTotal"})
        weekday = rule.get("WeekDay")
        week, total = rule.get("WeekCountDiv", 0), rule.get("WeekCountDivTotal", 2)
        if type(weekday) is not int or not 0 <= weekday <= 6:
            weekday, ok = 0, False
        if type(total) is not int or not 2 <= total <= 32:
            total, ok = 2, False
        if type(week) is not int or not 0 <= week <= total:
            week, ok = 0, False
        rows = row.get("Classes")
        if not isinstance(rows, list) or len(rows) > 512:
            raise ProfileValidationError("invalid_classes")
        classes = []
        for i, item in enumerate(rows):
            if not isinstance(item, dict):
                raise ProfileValidationError("invalid_class")
            ok &= _known(item, {"SubjectId", "IsChangedClass", "IsEnabled"}, ("IsEnabled", "IsChangedClass"))
            subject = item.get("SubjectId")
            if subject in (None, "", _GLOBAL) and layout is not None and i < len(defaults[layout]):
                subject = defaults[layout][i]
            classes.append(_flag(item, "IsEnabled", True) and isinstance(subject, str) and subject.casefold() in subjects and subject.casefold() != _GLOBAL)
        if layout is None or len(classes) != len(defaults[layout]):
            ok = False
        plans.append({"layout": layout, "group": group, "weekday": weekday, "cycle_week": week,
            "cycle_total": total, "enabled": _flag(row, "IsEnabled", True),
            "overlay": _flag(row, "IsOverlay") or bool(row.get("OverlaySourceId")),
            "classes": classes, "supported": bool(ok)})
    ordered_raw = raw.get("OrderedSchedules", {})
    if not isinstance(ordered_raw, dict) or len(ordered_raw) > 4096:
        raise ProfileValidationError("invalid_ordered_schedules")
    ordered = {}
    for when, row in ordered_raw.items():
        day = _date(when)
        if day is None or day in ordered or not isinstance(row, dict) or not _known(row, {"ClassPlanId"}):
            supported = False
            continue
        # DateTime dictionary keys must denote midnight, not silently lose a time.
        if "T" in when and datetime.fromisoformat(when).time().isoformat() != "00:00:00":
            supported = False
        ordered[day] = _ref(row.get("ClassPlanId"), plan_ids)
    temp_ref = raw.get("TempClassPlanId")
    temp = _ref(temp_ref, plan_ids)
    temp_until = _date(raw.get("TempClassPlanSetupTime")) if temp_ref else None
    if temp_ref and (temp is None or temp_until is None):
        supported = False
    temp_group_enabled = _flag(raw, "IsTempClassPlanGroupEnabled")
    temp_group = _ref(raw.get("TempClassPlanGroupId"), group_ids)
    temp_group_until = _date(raw.get("TempClassPlanGroupExpireTime")) if temp_group_enabled else None
    mode = raw.get("TempClassPlanGroupType", 1)
    if type(mode) is not int or mode not in (0, 1):
        mode, supported = 1, False
    if temp_group_enabled and (temp_group is None or temp_group_until is None):
        supported = False
    return {"kind": PROFILE_KIND, "version": PROFILE_VERSION, "layouts": layouts,
        "plans": plans, "groups": groups,
        "selected_group": _ref(raw.get("SelectedClassPlanGroupId", _DEFAULT), group_ids),
        "ordered": ordered, "temporary_plan": temp, "temporary_plan_until": temp_until,
        "temporary_group": temp_group, "temporary_group_until": temp_group_until,
        "temporary_group_enabled": temp_group_enabled, "temporary_group_mode": mode,
        "supported": bool(supported)}


def _exact(row, keys):
    if not isinstance(row, dict) or set(row) != set(keys):
        raise ProfileValidationError("invalid_normalized_fields")


def _list(value, maximum):
    if not isinstance(value, list) or len(value) > maximum:
        raise ProfileValidationError("invalid_normalized_list")
    return value


def _bool(value):
    if type(value) is not bool:
        raise ProfileValidationError("invalid_normalized_boolean")
    return value


def _int(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ProfileValidationError("invalid_normalized_integer")
    return value


def _index(value, length):
    return None if value is None else _int(value, 0, length - 1)


def _day(value):
    if value is not None and (not isinstance(value, str) or len(value) != 10 or _date(value) != value):
        raise ProfileValidationError("invalid_normalized_date")
    return value


def validate_profile(document: dict) -> ScheduleProfile:
    """Strictly validate the normalized v1 format and freeze all caller-owned data."""
    _tree_bounds(document)
    _exact(document, {"kind", "version", "layouts", "plans", "groups", "selected_group", "ordered",
        "temporary_plan", "temporary_plan_until", "temporary_group", "temporary_group_until",
        "temporary_group_enabled", "temporary_group_mode", "supported"})
    if document["kind"] != PROFILE_KIND or type(document["version"]) is not int or document["version"] != PROFILE_VERSION:
        raise ProfileValidationError("unsupported_normalized_version")
    layouts = []
    for row in _list(document["layouts"], 512):
        _exact(row, {"points", "supported"})
        points = []
        for p in _list(row["points"], 512):
            _exact(p, {"start", "end", "kind"})
            for key in ("start", "end"):
                if (type(p[key]) not in (int, float) or not math.isfinite(p[key]) or not 0 <= p[key] < 86400
                        or abs(p[key] * 1_000_000 - round(p[key] * 1_000_000)) > 0.0001):
                    raise ProfileValidationError("invalid_normalized_time")
            points.append(TimePoint(p["start"], p["end"], _int(p["kind"], 0, 2)))
        ok = _bool(row["supported"])
        if ok and not _valid_points(points):
            raise ProfileValidationError("inconsistent_normalized_layout")
        layouts.append(TimeLayout(tuple(points), ok))
    groups = tuple(_bool(v) for v in _list(document["groups"], 128))
    if sum(groups) > 1:
        raise ProfileValidationError("ambiguous_global_group")
    plans = []
    for row in _list(document["plans"], 2048):
        _exact(row, {"layout", "group", "weekday", "cycle_week", "cycle_total", "enabled", "overlay", "classes", "supported"})
        total = _int(row["cycle_total"], 2, 32)
        plan = ClassPlan(_index(row["layout"], len(layouts)), _index(row["group"], len(groups)),
            _int(row["weekday"], 0, 6), _int(row["cycle_week"], 0, total), total,
            _bool(row["enabled"]), _bool(row["overlay"]),
            tuple(_bool(v) for v in _list(row["classes"], 512)), _bool(row["supported"]))
        if plan.supported and (plan.layout is None or len(plan.classes) != sum(p.kind == 0 for p in layouts[plan.layout].points)):
            raise ProfileValidationError("inconsistent_normalized_plan")
        plans.append(plan)
    ordered = document["ordered"]
    if not isinstance(ordered, dict) or len(ordered) > 4096:
        raise ProfileValidationError("invalid_normalized_ordered")
    ordered = tuple(sorted((_day(k), _index(v, len(plans))) for k, v in ordered.items()))
    digest = hashlib.sha256(json.dumps(document, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    return ScheduleProfile(tuple(layouts), tuple(plans), groups,
        _index(document["selected_group"], len(groups)), ordered,
        _index(document["temporary_plan"], len(plans)), _day(document["temporary_plan_until"]),
        _index(document["temporary_group"], len(groups)), _day(document["temporary_group_until"]),
        _bool(document["temporary_group_enabled"]), _int(document["temporary_group_mode"], 0, 1),
        _bool(document["supported"]), digest)


def profile_to_document(profile: ScheduleProfile) -> dict:
    """Return fresh JSON data; main owns atomic persistence and import consent."""
    return {"kind": PROFILE_KIND, "version": PROFILE_VERSION,
        "layouts": [{"points": [vars(p).copy() for p in layout.points], "supported": layout.supported} for layout in profile.layouts],
        "plans": [{**vars(p), "classes": list(p.classes)} for p in profile.plans],
        "groups": list(profile.groups), "selected_group": profile.selected_group,
        "ordered": dict(profile.ordered), "temporary_plan": profile.temporary_plan,
        "temporary_plan_until": profile.temporary_plan_until,
        "temporary_group": profile.temporary_group, "temporary_group_until": profile.temporary_group_until,
        "temporary_group_enabled": profile.temporary_group_enabled,
        "temporary_group_mode": profile.temporary_group_mode, "supported": profile.supported}


def _object_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ProfileValidationError("duplicate_json_key")
        result[key] = value
    return result


def parse_profile(payload: str | bytes) -> ScheduleProfile:
    """Bounded JSON parsing of either upstream data or a normalized manual file."""
    if not isinstance(payload, (str, bytes)):
        raise ProfileValidationError("invalid_payload")
    try:
        encoded = payload.encode("utf-8") if isinstance(payload, str) else payload
        if len(encoded) > MAX_PROFILE_BYTES:
            raise ProfileValidationError("profile_size_limit")
        raw = json.loads(encoded.decode("utf-8-sig"), object_pairs_hook=_object_pairs)
        if not isinstance(raw, dict):
            raise ProfileValidationError("invalid_profile_root")
        return validate_profile(raw if "kind" in raw else normalize_profile(raw))
    except ProfileValidationError:
        raise
    except (ValueError, TypeError, RecursionError, UnicodeError, OverflowError):
        raise ProfileValidationError("invalid_profile_json") from None


def load_profile(path: str | Path) -> ScheduleProfile:
    """Read only this explicitly selected file; never watch or alter upstream data."""
    try:
        with open(path, "rb") as handle:
            payload = handle.read(MAX_PROFILE_BYTES + 1)
    except (OSError, ValueError, TypeError):
        raise ProfileValidationError("profile_read_failed") from None
    return parse_profile(payload)


def profile_summary(profile: ScheduleProfile) -> str:
    limited = (not profile.supported or any(not p.supported or p.overlay or p.cycle_week for p in profile.plans)
               or any(not layout.supported for layout in profile.layouts))
    from i18n import tr, trf
    summary = trf("ci_profile_summary", layouts=len(profile.layouts), plans=len(profile.plans))
    return summary + "\n" + tr("ci_profile_limited" if limited else "ci_profile_manual")


def _select_plan(profile, now, cycle_positions):
    day = now.date().isoformat()
    ordered = dict(profile.ordered)
    if day in ordered:
        return ordered[day], "ordered_reference_missing" if ordered[day] is None else "ordered"
    if profile.temporary_plan is not None:
        if profile.temporary_plan_until is None:
            return None, "temporary_date_unknown"
        if day <= profile.temporary_plan_until:
            return profile.temporary_plan, "temporary"
    ranks = {i: 1 for i, global_group in enumerate(profile.groups) if global_group}
    if profile.selected_group is None:
        return None, "selected_group_unknown"
    ranks[profile.selected_group] = 2
    if profile.temporary_group_enabled:
        if profile.temporary_group_until is None or profile.temporary_group is None:
            return None, "temporary_group_unknown"
        if day <= profile.temporary_group_until:
            if profile.temporary_group_mode == 0:
                ranks = {i: 1 for i, global_group in enumerate(profile.groups) if global_group}
            ranks[profile.temporary_group] = 3
    candidates, uncertain = [], []
    for i, p in enumerate(profile.plans):
        rank = ranks.get(p.group, 0)
        if not rank or not p.enabled or p.overlay:
            continue
        if not p.supported:
            uncertain.append(rank)
            continue
        if p.weekday != (now.weekday() + 1) % 7:
            continue
        if p.cycle_week:
            position = cycle_positions.get(p.cycle_total) if isinstance(cycle_positions, Mapping) else None
            if type(position) is not int or not 1 <= position <= p.cycle_total:
                uncertain.append(rank)
                continue
            if p.cycle_week != position:
                continue
        candidates.append((rank, i))
    top = max((r for r, _ in candidates), default=0)
    if any(r >= top for r in uncertain):
        return None, "plan_rule_unknown"
    winners = [i for r, i in candidates if r == top]
    return (winners[0], "weekly") if len(winners) == 1 else (None, "ambiguous_or_no_plan")


def schedule_at(profile: ScheduleProfile | None, now: datetime, *, cycle_positions: Mapping[int, int] | None = None) -> ScheduleState:
    """Evaluate local wall time, without I/O. UNKNOWN is always unlocked.

    Intervals are [start,end); PRECLASS starts exactly T-30. BREAK requires an
    explicit continuous break covering the *whole* gap between adjacent valid
    class slots. A disabled/unresolved slot cannot bridge two distant lessons.
    """
    unknown = lambda reason: ScheduleState(observed_at=now if isinstance(now, datetime) else None, reason=reason)
    if not isinstance(profile, ScheduleProfile) or not isinstance(now, datetime):
        return unknown("missing_profile_or_time")
    if not profile.supported or now.fold:
        return unknown("unsupported_profile_or_clock")
    try:
        # DST transition dates are deliberately not inferred as normal local days.
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if now.utcoffset() != midnight.utcoffset() or now.utcoffset() != midnight.replace(hour=23, minute=59).utcoffset():
            return unknown("timezone_transition")
        index, reason = _select_plan(profile, now, cycle_positions)
        if index is None:
            return unknown(reason)
        plan = profile.plans[index]
        if not plan.supported or not plan.enabled or plan.overlay or plan.layout is None:
            return unknown("unsupported_selected_plan")
        layout = profile.layouts[plan.layout]
        if not layout.supported:
            return unknown("unsupported_selected_layout")
        slots = [p for p in layout.points if p.kind == 0]
        intervals = [(midnight + timedelta(seconds=p.start), midnight + timedelta(seconds=p.end)) for p in slots]
        upcoming = next((i for i, (start, _) in enumerate(intervals) if start > now and plan.classes[i]), None)
        next_start = intervals[upcoming][0] if upcoming is not None else None
        next_key = f"{profile.fingerprint}:{now.date().isoformat()}:{index}:{upcoming}" if upcoming is not None else None
        base = dict(observed_at=now, next_class_start=next_start, next_class_key=next_key)
        for i, (start, end) in enumerate(intervals):
            if start <= now < end:
                if not plan.classes[i]:
                    return ScheduleState(**base, reason="disabled_or_unresolved_class")
                return ScheduleState(Phase.CLASS, **base, current_class_start=start, current_class_end=end, valid_from=start, valid_until=end, reason="class")
        if next_start is not None and next_start - timedelta(seconds=PRECLASS_SECONDS) <= now < next_start:
            return ScheduleState(Phase.PRECLASS, **base, valid_from=next_start - timedelta(seconds=PRECLASS_SECONDS), valid_until=next_start, reason="preclass")
        if upcoming is not None and upcoming > 0 and plan.classes[upcoming - 1]:
            previous_end = intervals[upcoming - 1][1]
            if previous_end <= now:
                start_seconds, end_seconds = slots[upcoming - 1].end, slots[upcoming].start
                cursor = start_seconds
                for p in layout.points:
                    if p.kind == 1 and start_seconds <= p.start < end_seconds:
                        if p.start != cursor or p.end > end_seconds:
                            break
                        cursor = p.end
                if cursor == end_seconds and cursor > start_seconds:
                    cutoff = next_start - timedelta(seconds=PRECLASS_SECONDS)
                    return ScheduleState(Phase.BREAK, **base, valid_from=previous_end, valid_until=cutoff, reason="explicit_adjacent_break")
        return ScheduleState(**base, reason="outside_confirmed_break")
    except Exception:
        return unknown("schedule_evaluation_failed")


class ProfileScheduler:
    """Small clock-injectable adapter. Main owns lifetime and polling cadence."""
    def __init__(self, profile=None, *, clock: Callable[[], datetime] = datetime.now, cycle_positions=None):
        self.profile, self.clock, self.cycle_positions = profile, clock, cycle_positions

    def evaluate(self, now=None) -> ScheduleState:
        try:
            instant = self.clock() if now is None else now
            positions = self.cycle_positions() if callable(self.cycle_positions) else self.cycle_positions
            return schedule_at(self.profile, instant, cycle_positions=positions)
        except Exception:
            # Injected dependencies can fail; never expose their error text/values.
            return ScheduleState(reason="clock_or_cycle_source_failed")


def _password_bytes(password):
    if not isinstance(password, str) or not 1 <= len(password) <= 128:
        raise ValueError("invalid_password_length")
    try:
        return password.encode("utf-8", errors="strict")
    except UnicodeError:
        raise ValueError("invalid_password_encoding") from None


def is_password_hash(encoded) -> bool:
    return isinstance(encoded, str) and len(encoded) < 160 and _HASH.fullmatch(encoded) is not None


def hash_password(password: str) -> str:
    """Fixed, bounded scrypt parameters; random 128-bit salt; no plaintext storage."""
    value = _password_bytes(password)
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(value, salt=salt, n=32768, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024)
    return f"scrypt$1$32768$8$1${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    """Reject untrusted hash parameters before allocation, compare constant-time."""
    if not is_password_hash(encoded):
        return False
    match = _HASH.fullmatch(encoded)
    try:
        digest = hashlib.scrypt(_password_bytes(password), salt=bytes.fromhex(match[1]), n=32768,
            r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024)
        return hmac.compare_digest(digest, bytes.fromhex(match[2]))
    except (ValueError, TypeError, MemoryError):
        return False


@dataclass(frozen=True)
class GuardConfig:
    preflight: bool = True
    require_annotation: bool = False
    require_settings: bool = False
    password_hash: str | None = field(default=None, repr=False)

    def to_dict(self):
        return {"preflight": self.preflight, "require_annotation": self.require_annotation,
            "require_settings": self.require_settings, "password_hash": self.password_hash}


def normalize_guard_config(value=None) -> GuardConfig:
    if isinstance(value, GuardConfig):
        value = value.to_dict()
    value = value if isinstance(value, dict) else {}
    return GuardConfig(value.get("preflight", True) is True, value.get("require_annotation") is True,
        value.get("require_settings") is True, value.get("password_hash") if is_password_hash(value.get("password_hash")) else None)


def requires_password(config: GuardConfig, action: str, state: ScheduleState) -> bool:
    """Only annotations/settings in confirmed BREAK, never exit/save/system input."""
    config = normalize_guard_config(config)
    return (isinstance(state, ScheduleState) and state.can_lock and is_password_hash(config.password_hash)
            and ((action == "annotation" and config.require_annotation) or
                 (action == "settings" and config.require_settings)))
