# SPDX-License-Identifier: GPL-3.0-or-later
"""Offscreen synthetic-classroom tests; no real passwords, profiles or UI input."""
from datetime import timedelta
import json
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QDialog

import classisland_integration as integration
from classisland_schedule import GuardConfig, hash_password, profile_to_document
from test_classisland_schedule import at, profile


@pytest.fixture
def rig(tmp_path, monkeypatch):
    import main
    from conftest import _dispose_offscreen_widgets
    monkeypatch.setattr(main, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(main, "CONFIG_FILE", str(tmp_path / "config.json"))
    app = QApplication.instance() or QApplication([])
    panel = main.ControlPanel()
    canvas = main.DrawingCanvas(panel)
    panel.canvas = canvas
    panel.pause_callbacks()
    guard = panel.classisland
    guard.timer.stop()
    clock, mono = [at(8, 45)], [100.0]
    guard.clock = guard.scheduler.clock = guard.preflight.clock = lambda: clock[0]
    guard.monotonic_clock = guard.preflight.monotonic_clock = lambda: mono[0]
    guard.scheduler.profile = profile()
    guard._last_observation = None
    guard._clock_uncertain_week = None
    guard.config = GuardConfig(True, True, True, hash_password("synthetic-only"))
    def move(instant):
        mono[0] += (instant - clock[0]).total_seconds()
        clock[0] = instant
        # Timers normally observe intermediate ticks. Tests skip directly to edges.
        guard._last_observation = None
    yield SimpleNamespace(panel=panel, canvas=canvas, guard=guard, clock=clock, mono=mono, move=move)
    _dispose_offscreen_widgets(app, [panel, canvas])


def fake_password(monkeypatch, *, verified=False, during=None):
    calls = []
    class FakeDialog(QDialog):
        def __init__(self, **kwargs):
            super().__init__(kwargs["parent"])
            self.verified = verified
            calls.append(kwargs["mode"])
        def exec(self):
            if during:
                during()
            return QDialog.DialogCode.Accepted if verified else QDialog.DialogCode.Rejected
    monkeypatch.setattr(integration, "PasswordDialog", FakeDialog)
    return calls


def test_two_actions_are_separate_and_verified_grant_expires_with_break(rig, monkeypatch):
    calls = fake_password(monkeypatch, verified=True)
    assert rig.guard.authorize("annotation")
    assert rig.guard.authorize("annotation")
    assert calls == ["verify"]
    assert rig.guard.authorize("settings")
    assert calls == ["verify", "verify"]
    rig.move(at(8, 50))
    assert rig.guard.authorize("annotation")
    assert not rig.guard.annotation_locked()
    assert calls == ["verify", "verify"]


@pytest.mark.parametrize("instant", [at(8, 49, 30), at(8, 50), at(9, 30)])
def test_dialog_boundary_never_denies_class_preclass_or_unknown(rig, monkeypatch, instant):
    calls = fake_password(monkeypatch, during=lambda: rig.move(instant))
    assert rig.guard.authorize("annotation")
    assert calls == ["verify"]
    assert rig.guard.authorize("settings")
    assert calls == ["verify"]


def test_cancelled_break_dialog_blocks_tool_and_settings_entry(rig, monkeypatch):
    fake_password(monkeypatch)
    previous = rig.canvas.draw_state
    rig.panel.set_tool("ERASER", rig.panel.btn_eraser)
    assert rig.canvas.draw_state == previous
    rig.panel.open_settings_panel()
    assert rig.panel.settings_panel is None
    assert not rig.guard.authorize("settings")


def test_open_settings_are_closed_when_new_protected_break_starts(rig):
    rig.move(at(8, 39))
    rig.panel.open_settings_panel()
    assert rig.panel.settings_panel.isVisible()
    rig.move(at(8, 40))
    rig.guard.tick()
    assert not rig.panel.settings_panel.isVisible()
    assert rig.guard.annotation_locked()
    rig.move(at(8, 49, 30))
    assert not rig.guard.annotation_locked()


def test_preflight_prepared_before_t30_shows_once_and_expires_at_class(rig):
    rig.move(at(8, 49, 25))
    rig.guard.tick()
    assert len(rig.guard._results) == 5
    assert rig.guard.dialog is None
    rig.move(at(8, 49, 30))
    rig.guard.tick()
    dialog = rig.guard.dialog
    assert dialog is not None and dialog.isVisible()
    dialog.reject()
    rig.guard.tick()
    assert rig.guard.dialog is None
    rig.move(at(8, 50))
    rig.guard.tick()
    assert rig.guard.dialog is None and not rig.guard.annotation_locked()


def test_private_storage_roundtrip_public_preferences_have_no_secrets(rig):
    assert rig.guard._persist(profile=profile_to_document(profile()))
    payload = rig.guard.store.load()
    assert payload["config"]["password_hash"] == rig.guard.config.password_hash
    assert "password_hash" not in rig.panel.collect_settings()["classisland"]
    public = json.dumps(rig.panel.collect_settings(), ensure_ascii=False)
    assert "synthetic-only" not in public and "scrypt$" not in public
    assert "PRIVATE_SENTINEL" not in json.dumps(payload)
    if integration.os.name == "nt":
        assert b"scrypt$" not in rig.guard.store.path.read_bytes()
    restored = integration.ClassIslandIntegration(rig.panel, path=rig.guard.store.path)
    restored.timer.stop()
    assert restored.config == rig.guard.config and restored.scheduler.profile == rig.guard.scheduler.profile
    restored.shutdown()


def test_unreadable_store_fails_open_and_save_failure_keeps_existing_state(rig, monkeypatch):
    rig.guard.store.path.write_text("corrupt", encoding="utf-8")
    restored = integration.ClassIslandIntegration(rig.panel, path=rig.guard.store.path)
    restored.timer.stop()
    assert restored.authorize("annotation") and restored.authorize("settings")
    assert not restored.storage_ok
    restored.shutdown()
    previous = rig.guard.config
    monkeypatch.setattr(rig.guard.store, "save", lambda _: (_ for _ in ()).throw(OSError("synthetic")))
    assert not rig.guard._persist(config=GuardConfig())
    assert rig.guard.config == previous


def test_clock_jump_and_stale_week_cannot_enable_protection(rig):
    assert rig.guard.annotation_locked()
    rig.clock[0] -= timedelta(hours=1)
    assert not rig.guard.annotation_locked()
    rig.clock[0] += timedelta(hours=1)
    assert not rig.guard.annotation_locked()
    rig.guard._rotation = {"2": 1}
    rig.guard._rotation_week = "2026-11-09"
    assert rig.guard.cycle_positions() == {}
    rig.guard._rotation_week = "2026-11-16"
    assert rig.guard.cycle_positions() == {2: 1}


def test_practice_integration_never_reads_or_writes_classroom_sidecar(rig, tmp_path, monkeypatch):
    def forbidden(*args):
        pytest.fail("practice must not access classroom sidecar")
    monkeypatch.setattr(integration.PrivateClassroomStore, "load", forbidden)
    monkeypatch.setattr(integration.PrivateClassroomStore, "save", forbidden)
    guard = integration.ClassIslandIntegration(rig.panel, path=tmp_path / "absent.json", enabled=False)
    assert not guard.timer.isActive()
    assert guard.authorize("annotation") and guard.authorize("settings")
    assert not guard._persist(config=rig.guard.config)
    assert not guard.create_widget().isEnabled()
    guard.shutdown()


def test_release_gate_rejects_private_classroom_sidecar_even_outside_data():
    from release_artifact import _check_private_member
    for name in ("classisland-private.json", "_internal/classisland-private.json", "CLASSISLAND-PRIVATE.JSON"):
        with pytest.raises(ValueError, match="private"):
            _check_private_member(name, set())
