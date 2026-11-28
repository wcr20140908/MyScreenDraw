# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed-name controls require no file enrollment and remain instance-bound."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from software_guard import (GuardEngine, GuardSettings, NativeProcessError, Outcome,
    OutcomeStatus, Principal, ProcessIdentity, ProcessNamePolicy, ProductIdentity,
    WindowsProcessAdapter, _CtypesWin32)

OWNER = Principal(90, "S-1-5-21-123-1001", 2)


def process(pid=120, name="EasiNote.exe", created_at=10, **changes):
    item = ProcessIdentity(pid, created_at, "C:/Teaching/" + name,
        OWNER.user_sid, OWNER.session_id, ProductIdentity("", "", "", name, ""))
    return replace(item, **changes)


@pytest.mark.parametrize("target, executable", [
    ("seewo_whiteboard5", "EasiNote.exe"), ("seewo_whiteboard3", "EasiNote.exe"),
    ("seewo_light_whiteboard", "EasiNote.exe"), ("seewo_camera", "EasiCamera.exe"),
    ("hite_touch_pro", "HiteTouchPro.exe"), ("amdox_booth", "AMDox.Booth.exe"),
    ("microsoft_whiteboard", "MicrosoftWhiteboard.exe"),
])
def test_selected_name_matches_without_product_version_hash_or_installation_pin(target, executable):
    policy = ProcessNamePolicy(OWNER, {target})
    decision = policy.decide(process(name=executable))
    assert decision.eligible and decision.target.id == target
    assert not policy.decide(process(name="UnselectedApplication.exe")).eligible


@pytest.mark.parametrize("changes", [
    {"pid": OWNER.pid}, {"pid": 4}, {"created_at": 0},
    {"user_sid": "S-1-5-21-123-9999"}, {"user_sid": "S-1-5-18"},
    {"session_id": 1}, {"session_id": 0},
])
def test_named_process_outside_current_user_instance_and_session_is_refused(changes):
    assert not ProcessNamePolicy(OWNER, {"seewo_whiteboard5"}).decide(process(**changes)).eligible


def test_process_controls_do_not_include_helpers_or_excluded_camera():
    policy = ProcessNamePolicy(OWNER, {"seewo_ppt", "hite_annotation"})
    assert not policy.decide(process(name="Sia.Guard.exe")).eligible
    assert not policy.decide(process(name="HiteCamera.exe")).eligible
    assert not policy.decide(process(name="HiteAnnotation.exe", product=ProductIdentity(
        "鸿合视频展台", "", "", "HiteAnnotation.exe", ""))).eligible


class Adapter:
    def __init__(self, item):
        self.item = item
        self.queries = []
        self.terminated = []
        self.on_read = lambda: None

    def current_principal(self):
        return OWNER

    def candidate_pids(self, names):
        self.queries.append(set(names))
        return (self.item.pid,)

    def foreground_pid(self):
        pytest.fail("Named process controls must also handle background instances")

    def read_process(self, pid):
        self.on_read()
        assert pid == self.item.pid
        return self.item

    def terminate_verified(self, item, policy, *, require_foreground, authorization, **kwargs):
        assert not require_foreground and policy.decide(item).eligible
        with authorization() as allowed:
            if not allowed:
                return Outcome(OutcomeStatus.REFUSED, "cancelled")
            self.terminated.append((item.pid, item.created_at))
            return Outcome(OutcomeStatus.SUCCESS, "exit_verified")


def named_engine(item, clock=lambda: 0):
    adapter = Adapter(item)
    engine = GuardEngine(adapter=adapter, match_process_names=True, clock=clock)
    engine.set_settings(GuardSettings(enabled={"seewo_camera"}))
    return engine, adapter


def test_checked_background_process_is_filtered_and_terminated_without_a_pin():
    engine, adapter = named_engine(process(name="EasiCamera.exe"))
    events = engine.poll_once()
    assert adapter.queries == [{"easicamera.exe"}]
    assert adapter.terminated == [(120, 10)]
    assert len(events) == 1 and events[0].outcome.exited
    engine.poll_once()
    assert len(adapter.terminated) == 1


def test_switching_off_during_query_invalidates_pending_termination():
    engine, adapter = named_engine(process(name="EasiCamera.exe"))
    adapter.on_read = lambda: engine.set_settings(GuardSettings())
    engine.poll_once()
    assert adapter.terminated == []
    engine.poll_once()
    assert adapter.queries == [{"easicamera.exe"}]


def test_checked_process_is_still_handled_after_four_restarts():
    clock = [0]
    engine, adapter = named_engine(process(name="EasiCamera.exe"), clock=lambda: clock[0])
    for index in range(5):
        adapter.item = process(pid=120+index, name="EasiCamera.exe", created_at=10+index)
        clock[0] = index * 20
        assert engine.poll_once()[0].outcome.exited
    assert len(adapter.terminated) == 5


def test_native_name_snapshot_does_not_open_or_hash_the_image_file():
    native = _CtypesWin32.__new__(_CtypesWin32)
    native.instance_key = lambda handle: (120, 10)
    native._scope = lambda handle: (OWNER.user_sid, OWNER.session_id)
    native._query_image_path = lambda handle: "C:/Teaching/EasiCamera.exe"
    def unexpected(*args):
        pytest.fail("Name matching must not require file enrollment or hashing")
    native._metadata = unexpected
    native._hash = unexpected
    item = native.identity_by_name(object())
    assert item.pid == 120 and item.product.sha256 == ""
    assert ProcessNamePolicy(OWNER, {"seewo_camera"}).decide(item).eligible


def test_adapter_uses_lightweight_name_query_and_always_closes_the_handle():
    item, calls = process(name="EasiCamera.exe"), []
    native = SimpleNamespace(open_process=lambda pid, **kwargs: pid,
        identity_by_name=lambda handle: item, close=lambda handle: calls.append(handle))
    adapter = WindowsProcessAdapter(native=native, match_process_names=True)
    assert adapter.read_process(120) == item
    assert calls == [120]



def test_bundled_icons_are_original_reference_resource_bytes():
    import hashlib, json
    from software_guard_icons import icon_directory, ICON_FILES
    from software_guard import TARGETS
    directory = icon_directory()
    rows = json.loads((directory / "sources.json").read_text(encoding="utf-8"))
    assert {target.id for target in TARGETS if target.executables} <= ICON_FILES.keys()
    recorded = {row["file"]: row for row in rows}
    assert set(ICON_FILES.values()) <= recorded.keys()
    for name in set(ICON_FILES.values()):
        row = recorded[name]
        assert row["source_software"] == "InkCanvasForClass CE 1.7.18.10"
        assert row["resource"].startswith("InkCanvasForClass.g.resources!resources/icons-png/")
        assert hashlib.sha256((directory / name).read_bytes()).hexdigest() == row["sha256"]



def test_release_source_snapshot_includes_bundled_icon_bytes_and_notices():
    import hashlib
    from pathlib import Path
    from release_artifact import source_snapshot
    from software_guard_icons import icon_directory
    root = Path(__file__).resolve().parents[1]
    snapshot = source_snapshot(root)["files"]
    for path in icon_directory().iterdir():
        if path.is_file():
            assert snapshot[path.relative_to(root).as_posix()] == hashlib.sha256(path.read_bytes()).hexdigest()
