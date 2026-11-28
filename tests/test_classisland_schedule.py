# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic profiles only: never read a developer's ClassIsland archive."""
from copy import deepcopy
from datetime import datetime, timedelta
import json

import pytest

from classisland_schedule import (
    Phase, ProfileScheduler, ProfileValidationError, hash_password,
    is_password_hash, load_profile, normalize_profile, parse_profile,
    profile_summary, profile_to_document, schedule_at, validate_profile,
    verify_password, GuardConfig, normalize_guard_config, requires_password,
)

DAY = datetime(2026, 11, 16)  # Monday; .NET DayOfWeek == 1.


def synthetic_profile():
    def point(start, end, kind):
        return {"StartTime": start, "EndTime": end, "TimeType": kind,
                "DefaultClassId": "s", "StartSecond": "", "EndSecond": ""}
    return {
        "Name": "Synthetic archive", "Subjects": {"s": {"Name": "Synthetic subject", "TeacherName": "PRIVATE_SENTINEL"}},
        "TimeLayouts": {"l": {"Layouts": [point("08:00:00", "08:40:00", 0),
            point("08:40:00", "08:50:00", 1), point("08:50:00", "09:30:00", 0)]}},
        "ClassPlans": {"p": {"TimeLayoutId": "l", "TimeRule": {"WeekDay": 1,
            "WeekCountDiv": 0, "WeekCountDivTotal": 2}, "Classes": [
            {"SubjectId": "s", "IsEnabled": True}, {"SubjectId": "s", "IsEnabled": True}],
            "IsEnabled": True, "AssociatedGroup": "g", "IsOverlay": False}},
        "ClassPlanGroups": {"g": {"IsGlobal": False}}, "SelectedClassPlanGroupId": "g",
        "OrderedSchedules": {}, "IsOverlayClassPlanEnabled": False,
        "TempClassPlanId": None, "IsTempClassPlanGroupEnabled": False,
    }


def at(h, m, s=0, microsecond=0):
    return DAY.replace(hour=h, minute=m, second=s, microsecond=microsecond)


def profile(raw=None):
    return validate_profile(normalize_profile(raw or synthetic_profile()))


@pytest.mark.parametrize("instant,phase", [
    (at(7, 59, 29), Phase.UNKNOWN), (at(7, 59, 30), Phase.PRECLASS),
    (at(8, 0), Phase.CLASS), (at(8, 39, 59), Phase.CLASS),
    (at(8, 40), Phase.BREAK), (at(8, 49, 29, 999999), Phase.BREAK),
    (at(8, 49, 30), Phase.PRECLASS), (at(8, 50), Phase.CLASS),
    (at(9, 30), Phase.UNKNOWN),
])
def test_half_open_class_break_and_preclass_boundaries(instant, phase):
    state = schedule_at(profile(), instant)
    assert state.phase == phase
    assert state.can_lock is (phase == Phase.BREAK)
    if instant < at(8, 50):
        assert state.next_class_start == (at(8, 0) if instant < at(8, 0) else at(8, 50))


def test_injected_clock_and_fail_open_clock_failure():
    clock = [at(8, 49, 29)]
    scheduler = ProfileScheduler(profile(), clock=lambda: clock[0])
    assert scheduler.evaluate().can_lock
    clock[0] += timedelta(seconds=1)
    assert scheduler.evaluate().phase == Phase.PRECLASS
    scheduler.clock = lambda: (_ for _ in ()).throw(RuntimeError("private clock error"))
    assert scheduler.evaluate().phase == Phase.UNKNOWN


@pytest.mark.parametrize("mutation", [
    lambda r: r["TimeLayouts"]["l"]["Layouts"].pop(1),
    lambda r: r["TimeLayouts"]["l"]["Layouts"][1].update(StartTime="08:41:00"),
    lambda r: r["TimeLayouts"]["l"]["Layouts"][1].update(EndTime="08:49:00"),
    lambda r: r["ClassPlans"]["p"]["Classes"][0].update(IsEnabled=False),
    lambda r: r["ClassPlans"]["p"]["Classes"][1].update(IsEnabled=False),
    lambda r: r["ClassPlans"]["p"]["Classes"][1].update(SubjectId="missing"),
    lambda r: r["ClassPlans"]["p"].update(Classes=[]),
    lambda r: r["ClassPlans"]["p"].update(IsEnabled=False),
    lambda r: r["TimeLayouts"]["l"]["Layouts"][2].update(StartTime="08:39:00"),
    lambda r: r["TimeLayouts"]["l"]["Layouts"][2].update(EndTime="00:30:00"),
    lambda r: r["ClassPlans"]["p"]["TimeRule"].update(HolidayRule=True),
    lambda r: r.update(UnknownScheduleRule=True),
    lambda r: r.update(IsOverlayClassPlanEnabled=True, OverlayClassPlanId="unresolved-overlay"),
    lambda r: r["ClassPlans"]["p"].update(IsOverlay=True),
    lambda r: r["TimeLayouts"]["l"].update(IsOverlay=True),
])
def test_uncertainty_never_locks(mutation):
    raw = synthetic_profile()
    mutation(raw)
    assert schedule_at(profile(raw), at(8, 45)).phase == Phase.UNKNOWN


def test_disabled_slot_cannot_bridge_two_distant_enabled_lessons():
    raw = synthetic_profile()
    raw["TimeLayouts"]["l"]["Layouts"].extend([
        {"StartTime": "09:30:00", "EndTime": "09:40:00", "TimeType": 1},
        {"StartTime": "09:40:00", "EndTime": "10:20:00", "TimeType": 0}])
    raw["ClassPlans"]["p"]["Classes"][1]["IsEnabled"] = False
    raw["ClassPlans"]["p"]["Classes"].append({"SubjectId": "s", "IsEnabled": True})
    p = profile(raw)
    for t in [at(8, 45), at(9, 0), at(9, 35)]:
        assert not schedule_at(p, t).can_lock


def test_consecutive_classes_and_short_break():
    raw = synthetic_profile()
    points = raw["TimeLayouts"]["l"]["Layouts"]
    points[1]["EndTime"] = points[2]["StartTime"] = "08:40:20"
    p = profile(raw)
    assert schedule_at(p, at(8, 40, 0)).phase == Phase.PRECLASS
    points.pop(1)
    points[1]["StartTime"] = "08:40:00"
    assert schedule_at(profile(raw), at(8, 40)).phase == Phase.CLASS


def test_classes_default_subject_fallback_and_ui_isactive_not_enable():
    raw = synthetic_profile()
    raw["ClassPlans"]["p"]["Classes"][1]["SubjectId"] = "00000000-0000-0000-0000-000000000000"
    raw["ClassPlans"]["p"]["IsActive"] = False
    assert schedule_at(profile(raw), at(8, 45)).can_lock


def test_unknown_time_types_and_legacy_only_times_fail_open():
    raw = synthetic_profile()
    raw["TimeLayouts"]["l"]["Layouts"][1]["TimeType"] = 99
    assert not schedule_at(profile(raw), at(8, 45)).can_lock
    raw = synthetic_profile()
    del raw["TimeLayouts"]["l"]["Layouts"][1]["StartTime"]
    assert not schedule_at(profile(raw), at(8, 45)).can_lock


def test_split_explicit_breaks_and_dividers():
    raw = synthetic_profile()
    points = raw["TimeLayouts"]["l"]["Layouts"]
    points[1]["EndTime"] = "08:45:00"
    points[2:2] = [{"StartTime": "08:45:00", "EndTime": "08:45:00", "TimeType": 2},
                   {"StartTime": "08:45:00", "EndTime": "08:50:00", "TimeType": 1}]
    assert schedule_at(profile(raw), at(8, 45)).can_lock


def test_weekday_and_rotation_require_explicit_external_position():
    raw = synthetic_profile()
    raw["ClassPlans"]["p"]["TimeRule"].update(WeekCountDiv=2, WeekCountDivTotal=3)
    p = profile(raw)
    assert schedule_at(p, at(8, 45)).phase == Phase.UNKNOWN
    assert schedule_at(p, at(8, 45), cycle_positions={3: 2}).can_lock
    assert not schedule_at(p, at(8, 45), cycle_positions={3: 1}).can_lock
    assert not schedule_at(p, at(8, 45), cycle_positions={3: True}).can_lock
    assert not schedule_at(p, at(8, 45) + timedelta(days=1), cycle_positions={3: 2}).can_lock


def test_group_priority_ties_and_inactive_other_group():
    raw = synthetic_profile()
    global_id = "00000000-0000-0000-0000-000000000000"
    raw["ClassPlanGroups"][global_id] = {"IsGlobal": True}
    raw["ClassPlans"]["global"] = deepcopy(raw["ClassPlans"]["p"])
    raw["ClassPlans"]["global"].update(AssociatedGroup=global_id, Classes=[])
    assert schedule_at(profile(raw), at(8, 45)).can_lock
    raw["ClassPlans"]["duplicate"] = deepcopy(raw["ClassPlans"]["p"])
    assert schedule_at(profile(raw), at(8, 45)).phase == Phase.UNKNOWN
    raw["ClassPlanGroups"]["other"] = {"IsGlobal": False}
    raw["ClassPlans"]["duplicate"]["AssociatedGroup"] = "other"
    assert schedule_at(profile(raw), at(8, 45)).can_lock


def test_ordered_date_precedes_temporary_and_weekday_and_missing_ref_unknown():
    raw = synthetic_profile()
    raw["ClassPlans"]["ordered"] = deepcopy(raw["ClassPlans"]["p"])
    raw["ClassPlans"]["ordered"]["TimeRule"]["WeekDay"] = 2
    raw["ClassPlans"]["p"]["Classes"] = []
    raw.update(TempClassPlanId="p", TempClassPlanSetupTime="2026-11-16T00:00:00")
    raw["OrderedSchedules"] = {"2026-11-16T00:00:00": {"ClassPlanId": "ordered"}}
    assert schedule_at(profile(raw), at(8, 45)).can_lock
    raw["OrderedSchedules"]["2026-11-16T00:00:00"]["ClassPlanId"] = "absent"
    assert schedule_at(profile(raw), at(8, 45)).phase == Phase.UNKNOWN


def test_temporary_plan_expiry_and_bad_date():
    raw = synthetic_profile()
    raw["ClassPlans"]["p"]["TimeRule"]["WeekDay"] = 2
    raw.update(TempClassPlanId="p", TempClassPlanSetupTime="2026-11-16T12:00:00")
    assert schedule_at(profile(raw), at(8, 45)).can_lock
    raw["TempClassPlanSetupTime"] = "2026-11-15T00:00:00"
    assert not schedule_at(profile(raw), at(8, 45)).can_lock
    raw["TempClassPlanSetupTime"] = "sensitive-invalid-value"
    assert schedule_at(profile(raw), at(8, 45)).phase == Phase.UNKNOWN


@pytest.mark.parametrize("mode,expected", [(0, Phase.UNKNOWN), (1, Phase.BREAK)])
def test_temporary_group_override_or_inherit(mode, expected):
    raw = synthetic_profile()
    raw["ClassPlanGroups"]["temp"] = {"IsGlobal": False}
    raw.update(IsTempClassPlanGroupEnabled=True, TempClassPlanGroupId="temp",
               TempClassPlanGroupExpireTime="2026-11-16T00:00:00", TempClassPlanGroupType=mode)
    assert schedule_at(profile(raw), at(8, 45)).phase == expected


def test_import_is_bounded_duplicate_safe_private_and_roundtrips(tmp_path):
    raw = synthetic_profile()
    raw["TimeLayouts"]["l"]["Layouts"][1].update(
        ActionSet={"Script": "DO_NOT_EXECUTE"}, AttachedObjects={"Script": "DO_NOT_EXECUTE"})
    document = normalize_profile(raw)
    encoded = json.dumps(document)
    assert "PRIVATE_SENTINEL" not in encoded
    assert "Synthetic subject" not in encoded
    assert "ActionSet" not in encoded and "AttachedObjects" not in encoded
    assert "DO_NOT_EXECUTE" not in encoded
    p = validate_profile(document)
    assert schedule_at(p, at(8, 45)).can_lock
    path = tmp_path / "manual-profile.json"
    path.write_text(encoded, encoding="utf-8")  # Main owns this write, loader does not.
    assert profile_to_document(load_profile(path)) == document
    assert profile_to_document(parse_profile(json.dumps(raw).encode())) == document
    assert "PRIVATE_SENTINEL" not in repr(p)
    assert "teacher" not in profile_summary(p).lower()
    with pytest.raises(ProfileValidationError):
        parse_profile('{"ClassPlans":{}, "ClassPlans":{}}')
    with pytest.raises(ProfileValidationError):
        parse_profile(b" " * (4 * 1024 * 1024 + 1))
    path.write_bytes(b" " * (4 * 1024 * 1024 + 1))
    with pytest.raises(ProfileValidationError):
        load_profile(path)


@pytest.mark.parametrize("value", [None, [], {"kind": "wrong"}, {"TimeLayouts": [], "ClassPlans": {}}])
def test_malformed_documents_have_static_errors(value):
    with pytest.raises(ProfileValidationError) as error:
        parse_profile(json.dumps(value))
    assert "PRIVATE" not in str(error.value)


def test_normalized_profile_is_strict_and_not_caller_mutable():
    doc = normalize_profile(synthetic_profile())
    p = validate_profile(doc)
    doc["plans"].clear()
    assert schedule_at(p, at(8, 45)).can_lock
    corrupted = profile_to_document(p)
    corrupted["layouts"][0]["points"][0]["start"] = float("nan")
    with pytest.raises(ProfileValidationError):
        validate_profile(corrupted)
    corrupted = profile_to_document(p)
    corrupted["injected_rule"] = True
    with pytest.raises(ProfileValidationError):
        validate_profile(corrupted)


def test_password_random_salt_strict_parameters_and_no_plaintext():
    first = hash_password("Synthetic password")
    second = hash_password("Synthetic password")
    assert first != second and is_password_hash(first)
    assert "Synthetic password" not in first
    assert verify_password("Synthetic password", first)
    assert not verify_password("wrong", first)
    for bad in [first.replace("32768", "1073741824"), first + "x", first.upper(), "plain", None]:
        assert not is_password_hash(bad)
        assert not verify_password("Synthetic password", bad)
    for bad in ["", "x" * 129, None, "\ud800"]:
        with pytest.raises(ValueError):
            hash_password(bad)
        assert not verify_password(bad, first)


def test_two_guards_default_off_and_require_valid_hash_only_in_break():
    default = normalize_guard_config({})
    assert default.preflight and not default.require_annotation and not default.require_settings
    config = GuardConfig(True, True, True, hash_password("synthetic"))
    for phase_time in [at(8, 0), at(8, 49, 30), at(9, 30)]:
        assert not requires_password(config, "annotation", schedule_at(profile(), phase_time))
    state = schedule_at(profile(), at(8, 45))
    assert requires_password(config, "annotation", state)
    assert requires_password(config, "settings", state)
    assert not requires_password(config, "exit", state)
    assert not requires_password(normalize_guard_config({"require_annotation": True, "password_hash": "plain"}), "annotation", state)
    assert not normalize_guard_config({"require_settings": "yes"}).require_settings


def test_schedule_dependency_error_is_unknown_even_in_pure_api():
    class FailingPositions(dict):
        def get(self, key, default=None):
            raise RuntimeError("PRIVATE_SENTINEL")
    raw = synthetic_profile()
    raw["ClassPlans"]["p"]["TimeRule"]["WeekCountDiv"] = 1
    state = schedule_at(profile(raw), at(8, 45), cycle_positions=FailingPositions())
    assert state.phase == Phase.UNKNOWN and "PRIVATE_SENTINEL" not in state.reason


def test_untrusted_hash_parameters_never_reach_scrypt(monkeypatch):
    import classisland_schedule as module
    calls = []
    monkeypatch.setattr(module.hashlib, "scrypt", lambda *a, **k: calls.append(k))
    assert not verify_password("synthetic", "scrypt$1$999999999999$8$1$" + "a" * 32 + "$" + "b" * 64)
    assert not calls


def test_normalized_submicrosecond_times_are_not_guessed():
    doc = normalize_profile(synthetic_profile())
    doc["layouts"][0]["points"][0]["start"] += 0.0000001
    with pytest.raises(ProfileValidationError):
        validate_profile(doc)


def test_stale_break_interval_expires_at_t30_and_next_day():
    state = schedule_at(profile(), at(8, 45))
    assert state.is_break_at(at(8, 49, 29))
    assert not state.is_break_at(at(8, 49, 30))
    assert not state.is_break_at(at(8, 45) + timedelta(days=1))
    assert not state.is_break_at(at(8, 39))


def test_raw_input_is_unmodified_and_identifier_case_is_insensitive():
    raw = synthetic_profile()
    raw["ClassPlans"]["p"]["TimeLayoutId"] = "L"
    raw["ClassPlans"]["p"]["AssociatedGroup"] = "G"
    raw["ClassPlans"]["p"]["Classes"][0]["SubjectId"] = "S"
    before = deepcopy(raw)
    assert schedule_at(profile(raw), at(8, 45)).can_lock
    assert raw == before


def test_stale_break_snapshot_rejects_fold_or_timezone_change():
    from datetime import timezone
    p = profile()
    state = schedule_at(p, at(8, 45))
    assert not state.is_break_at(at(8, 45).replace(fold=1))
    aware = schedule_at(p, at(8, 45).replace(tzinfo=timezone.utc))
    assert aware.can_lock
    changed_zone = at(9, 45).replace(tzinfo=timezone(timedelta(hours=1)))
    assert not aware.is_break_at(changed_zone)


@pytest.mark.parametrize("overlay_flag", [False, True])
def test_official_empty_overlay_cache_flag_does_not_invalidate_schedule(overlay_flag):
    raw = synthetic_profile()
    raw.update(IsOverlayClassPlanEnabled=overlay_flag, OverlayClassPlanId=None)
    p = profile(raw)
    assert p.supported and schedule_at(p, at(8, 45)).can_lock


@pytest.mark.parametrize("instant,phase", [(at(8, 0), Phase.CLASS), (at(8, 45), Phase.BREAK),
    (at(8, 49, 30), Phase.PRECLASS), (at(8, 50), Phase.CLASS)])
def test_official_zero_duration_actions_are_discarded_without_executing(instant, phase):
    raw = synthetic_profile()
    points = raw["TimeLayouts"]["l"]["Layouts"]
    # Action occurs inside a span: it is NOT a class slot or an ordering boundary.
    points.insert(1, {"StartTime": "08:20:00", "EndTime": "08:20:00", "TimeType": 3,
        "ActionSet": {"script": "PRIVATE_ACTION_NEVER_EXECUTE"}, "AttachedObjects": {}})
    points.insert(3, {"StartTime": "08:45:00", "EndTime": "08:45:00", "TimeType": 3})
    p = profile(raw)
    assert p.supported and p.layouts[0].supported and p.plans[0].supported
    assert len(p.layouts[0].points) == 3
    assert schedule_at(p, instant).phase == phase
    document = json.dumps(profile_to_document(p))
    assert "PRIVATE_ACTION" not in document and "ActionSet" not in document
    assert schedule_at(parse_profile(document), instant).phase == phase


def test_nonzero_duration_or_invalid_action_time_remains_unknown():
    for end in ("08:21:00", "invalid"):
        raw = synthetic_profile()
        raw["TimeLayouts"]["l"]["Layouts"].insert(1,
            {"StartTime": "08:20:00", "EndTime": end, "TimeType": 3})
        assert schedule_at(profile(raw), at(8, 45)).phase == Phase.UNKNOWN
