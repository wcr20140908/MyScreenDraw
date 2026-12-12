# SPDX-License-Identifier: GPL-3.0-or-later
"""Custom process handling uses synthetic identities and adapters only."""
from ctypes import wintypes
from types import SimpleNamespace

import pytest
from PyQt6.QtWidgets import QMessageBox, QPushButton

from software_guard import (GuardEngine, GuardSettings, Outcome, OutcomeStatus,
    ProcessNamePolicy, _CtypesWin32, custom_target, normalize_custom_process_name)
from test_software_guard_process_names import Adapter, OWNER, process
from test_software_guard_ui import app


@pytest.mark.parametrize("name", [
    "", ".exe", "board", "board.exe --quit", "*.exe", "board?.exe",
    "C:/Teaching/board.exe", r"C:\Teaching\board.exe", "../board.exe",
    "board:stream.exe", "board|helper.exe", "board\nhelper.exe", "\u202eboard.exe",
    "board .exe", ".board.exe", "board..exe", 42,
])
def test_rejects_paths_commands_patterns_and_ambiguous_names(name):
    with pytest.raises(ValueError, match="invalid_process_name"):
        normalize_custom_process_name(name)


@pytest.mark.parametrize("name", ["csrss.exe", "LSASS.exe", "svchost.exe", "explorer.exe",
    "MyScreenDraw.exe", "python.exe", "pythonw.exe", "POWERPNT.EXE", "HiteCamera.exe"])
def test_protected_names_cannot_be_authorized_through_persisted_settings(name):
    with pytest.raises(ValueError, match="protected_process_name"):
        GuardSettings.from_value({"custom_processes": {name: True}})


def test_custom_settings_normalize_and_roundtrip_without_implicitly_enabling():
    settings = GuardSettings.from_value({"custom_processes": {" ClassroomBoard.EXE ": False}})
    assert dict(settings.custom_processes) == {"classroomboard.exe": False}
    assert not settings.active and not settings.enabled_target_ids
    assert GuardSettings.from_value(settings.to_value()) == settings
    assert GuardSettings.from_value({}).custom_processes == {}
    assert normalize_custom_process_name("教学演示.exe") == "教学演示.exe"


@pytest.mark.parametrize("entries", [{"board.exe": "true"},
    {"BOARD.exe": True, "board.exe": False}, {"easinote.exe": True},
    {f"board{n}.exe": False for n in range(33)}, []])
def test_custom_settings_reject_invalid_or_duplicate_values(entries):
    with pytest.raises(ValueError):
        GuardSettings(custom_processes=entries)


def test_custom_policy_requires_exact_name_and_current_user_session_instance():
    target = custom_target("classroomboard.exe")
    policy = ProcessNamePolicy(OWNER, {target.id})
    assert policy.decide(process(name="ClassroomBoard.EXE")).target == target
    for item in (process(name="classroomboard-helper.exe"), process(name="other.exe"),
                 process(name="classroomboard.exe", pid=OWNER.pid),
                 process(name="classroomboard.exe", session_id=0),
                 process(name="classroomboard.exe", user_sid="S-1-5-18")):
        assert not policy.decide(item).eligible


def test_only_enabled_custom_names_enter_scanning_and_verified_termination():
    adapter = Adapter(process(name="classroomboard.exe"))
    engine = GuardEngine(adapter=adapter, match_process_names=True)
    engine.set_settings(GuardSettings(custom_processes={"classroomboard.exe": True, "other.exe": False}))
    events = engine.poll_once()
    assert adapter.queries == [{"classroomboard.exe"}]
    assert adapter.terminated == [(120, 10)]
    assert len(events) == 1 and events[0].target == custom_target("classroomboard.exe")
    assert events[0].mode == "whiteboard"


@pytest.mark.parametrize("change", ["disable", "remove"])
def test_disabling_or_removing_custom_name_cancels_pending_action(change):
    adapter = Adapter(process(name="classroomboard.exe"))
    engine = GuardEngine(adapter=adapter, match_process_names=True)
    engine.set_settings(GuardSettings(custom_processes={"classroomboard.exe": True}))
    adapter.on_read = lambda: engine.set_settings(GuardSettings(
        custom_processes={"classroomboard.exe": False} if change == "disable" else {}))
    engine.poll_once()
    assert not adapter.terminated


def test_native_name_query_accepts_custom_image_without_enrollment_or_hashing():
    native = _CtypesWin32.__new__(_CtypesWin32)
    native.w = wintypes
    def image(_handle, _flags, buffer, _size):
        buffer.value = r"C:\Teaching\ClassroomBoard.exe"
        return 1
    native._image = image
    native._check = lambda value: value
    native.instance_key = lambda handle: (120, 10)
    native._scope = lambda handle: (OWNER.user_sid, OWNER.session_id)
    item = native.identity_by_name(SimpleNamespace(value=123))
    assert item.image_path == r"C:\Teaching\ClassroomBoard.exe"
    assert ProcessNamePolicy(OWNER, {custom_target("classroomboard.exe").id}).decide(item).eligible


def test_ppt_opening_supports_custom_only_settings_and_protected_pid():
    from ppt_guard import PptGuardRunner
    adapter = Adapter(process(name="classroomboard.exe"))
    engine = GuardEngine(adapter=adapter, match_process_names=True)
    engine.set_settings(GuardSettings(custom_processes={"classroomboard.exe": True}))
    runner = PptGuardRunner(engine)
    request = runner.make_request("synthetic-ppt", protected_pids=(120,))
    assert runner.run(request).events == ()
    assert not adapter.terminated
    assert runner.run(runner.make_request("synthetic-ppt-2")).events[0].outcome.exited
    assert adapter.terminated == [(120, 10)]


def test_custom_success_uses_existing_restore_workflow():
    from software_guard_integration import restore_after_guard
    from test_software_guard_integration import host
    panel, calls = host()
    assert restore_after_guard(panel, custom_target("classroomboard.exe"),
                               Outcome(OutcomeStatus.SUCCESS), "whiteboard")
    assert calls == ["restore", "expand", "board", "ui", "heartbeat"]


def test_host_persists_custom_only_settings_and_starts_worker_without_enrollment(app, monkeypatch):
    from test_software_guard_review import make_integration
    obj, panel = make_integration(app)
    calls = []
    monkeypatch.setattr(obj.controller, "start", lambda: calls.append("start"))
    panel.save_settings = lambda: calls.append("save")
    try:
        obj.load({"software_guard": {"custom_processes": {"classroomboard.exe": False}}})
        assert not obj._started
        obj.changed({"custom_processes": {"classroomboard.exe": True}})
        assert calls == ["start", "save"]
        assert obj.value["custom_processes"] == {"classroomboard.exe": True}
        assert obj.controller.engine.settings.active
        assert obj.controller.engine.adapter._native is None
        obj.changed({"custom_processes": {}})
        assert not obj.controller.engine.settings.active
    finally:
        obj.shutdown()
        panel.deleteLater()


def test_ui_adds_disabled_and_requires_warning_on_each_enable(app, monkeypatch):
    from software_guard_ui import SoftwareGuardWidget
    panel = SoftwareGuardWidget(confirm_enable=lambda target: True)
    changes, warnings = [], []
    panel.changed.connect(changes.append)
    panel.custom_name_edit.setText("ClassroomBoard.exe")
    panel.custom_add_button.click()
    card = panel.custom_cards["classroomboard.exe"]
    assert not card.value()
    assert panel.value()["custom_processes"] == {"classroomboard.exe": False}
    assert "未保存" in panel.custom_warning.text()
    def cancel(box):
        warnings.append(box.text())
        assert "classroomboard.exe" in box.text() and "永久丢失" in box.text()
        assert box.defaultButton() is box.button(QMessageBox.StandardButton.Cancel)
        return QMessageBox.StandardButton.Cancel
    monkeypatch.setattr(QMessageBox, "exec", cancel)
    card.checkbox.click()
    assert not card.value() and len(changes) == 1
    monkeypatch.setattr(QMessageBox, "exec", lambda box: QMessageBox.StandardButton.Yes)
    card.checkbox.click()
    assert card.value() and len(changes) == 2
    card.checkbox.click()
    assert not card.value()
    monkeypatch.setattr(QMessageBox, "exec", cancel)
    card.checkbox.click()
    assert not card.value() and len(warnings) == 2
    card.findChild(QPushButton).click()
    assert panel.value()["custom_processes"] == {}


def test_ui_persistence_is_silent_and_invalid_input_does_not_change_settings(app, monkeypatch):
    from software_guard_ui import SoftwareGuardWidget
    monkeypatch.setattr(QMessageBox, "exec", lambda box: pytest.fail("Loading must not prompt"))
    panel = SoftwareGuardWidget(value={"custom_processes": {"classroomboard.exe": True}})
    changes = []
    panel.changed.connect(changes.append)
    saved = panel.value()
    panel.set_value(saved)
    assert panel.custom_cards["classroomboard.exe"].value()
    for name in ("CLASSROOMBOARD.exe", "*.exe", "csrss.exe", "easinote.exe"):
        panel.custom_name_edit.setText(name)
        panel.custom_add_button.click()
        assert panel.custom_feedback.text()
        assert panel.value() == saved
    assert changes == []


def test_custom_controls_fit_narrow_settings_and_dark_theme(app):
    from software_guard_ui import SoftwareGuardWidget
    panel = SoftwareGuardWidget(theme="dark", value={"custom_processes": {"board.exe": False}})
    panel.resize(340, 520)
    panel.show()
    app.processEvents()
    assert panel.scroll.horizontalScrollBar().maximum() == 0
    assert panel.custom_name_edit.width() > 120
    panel.apply_theme("light")
    assert "#1f2933" in panel.custom_cards["board.exe"].styleSheet()
    panel.close()
