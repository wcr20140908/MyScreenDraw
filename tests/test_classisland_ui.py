# SPDX-License-Identifier: GPL-3.0-or-later
from datetime import datetime, timedelta
import json

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QDialog, QLineEdit, QMessageBox, QWidget

from classisland_schedule import (
    Phase, GuardConfig, hash_password, parse_profile, schedule_at, verify_password,
)
from classisland_ui import (
    ClassIslandSettingsWidget, PasswordDialog, PreflightResultDialog, PreflightScheduler,
)

DAY = datetime(2026, 11, 16)


def at(h, m, s=0):
    return DAY.replace(hour=h, minute=m, second=s)


def synthetic():
    return {"Subjects": {"s": {"Name": "subject-hidden", "TeacherName": "PRIVATE_SENTINEL"}},
        "TimeLayouts": {"l": {"Layouts": [
            {"StartTime": "08:00:00", "EndTime": "08:40:00", "TimeType": 0},
            {"StartTime": "08:40:00", "EndTime": "08:50:00", "TimeType": 1},
            {"StartTime": "08:50:00", "EndTime": "09:30:00", "TimeType": 0}]}},
        "ClassPlans": {"p": {"TimeLayoutId": "l", "AssociatedGroup": "g",
            "TimeRule": {"WeekDay": 1}, "Classes": [{"SubjectId": "s"}, {"SubjectId": "s"}]}},
        "ClassPlanGroups": {"g": {"IsGlobal": False}}, "SelectedClassPlanGroupId": "g"}


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def profile():
    return parse_profile(json.dumps(synthetic()))


def test_preflight_prepare35_show30_close_at_class_without_reopening(profile):
    clock, monotonic = [at(8, 49, 24)], [0.0]
    controller = PreflightScheduler(clock=lambda: clock[0], monotonic_clock=lambda: monotonic[0])
    def tick(t, m):
        clock[0], monotonic[0] = t, m
        return controller.tick(schedule_at(profile, t))
    assert not tick(at(8, 49, 24), 0).prepare
    decision = tick(at(8, 49, 25), 1)
    assert decision.prepare and not decision.show
    assert not tick(at(8, 49, 26), 2).prepare
    decision = tick(at(8, 49, 30), 6)
    assert decision.show and decision.deadline == at(8, 50) and decision.seconds_remaining == 30
    assert not tick(at(8, 49, 31), 7).show
    assert tick(at(8, 50), 36).close
    assert not tick(at(8, 49, 40), 37).show  # Wall-clock rollback, already consumed.


def test_preflight_late_tick_can_prepare_and_show_but_dismiss_never_repeats(profile):
    clock = [at(8, 49, 40)]
    controller = PreflightScheduler(clock=lambda: clock[0], monotonic_clock=lambda: 0)
    state = schedule_at(profile, clock[0])
    first = controller.tick(state)
    assert first.prepare and first.show and first.seconds_remaining == 20
    controller.dismiss(first.lesson_key)
    assert not controller.tick(state).show


def test_preflight_disabled_unknown_clock_change_and_monotonic_expiry(profile):
    clock, mono = [at(8, 49, 30)], [1.0]
    controller = PreflightScheduler(clock=lambda: clock[0], monotonic_clock=lambda: mono[0])
    state = schedule_at(profile, clock[0])
    assert not controller.tick(state, enabled=False).show
    assert controller.tick(state).show
    mono[0] = 31.0  # Wall-clock stall must not keep a dialog alive.
    assert controller.tick(state).close
    assert not controller.tick(state).show
    clock[0] = at(8, 51)
    assert not controller.tick(schedule_at(None, clock[0])).show


def test_preflight_closes_on_profile_loss_and_does_not_show_during_class(profile):
    clock = [at(8, 49, 30)]
    scheduler = PreflightScheduler(clock=lambda: clock[0])
    assert scheduler.tick(schedule_at(profile, clock[0])).show
    assert scheduler.tick(schedule_at(None, clock[0])).close
    assert not scheduler.tick(schedule_at(profile, clock[0])).show
    clock[0] = at(8, 49, 25)
    assert not scheduler.tick(schedule_at(profile, at(8, 10))).show


def test_preflight_result_is_plain_text_manually_closable_and_counts_down(app):
    clock, mono = [at(8, 49, 40)], [100.0]
    dialog = PreflightResultDialog(at(8, 50), [("<b>synthetic check</b>", True)],
        clock=lambda: clock[0], monotonic_clock=lambda: mono[0])
    dialog.show()
    assert dialog.countdown_label.text() == "20 秒后上课"
    assert dialog.result_labels[0].textFormat() == Qt.TextFormat.PlainText
    dialog.close_button.click()
    assert not dialog.isVisible()
    assert not dialog.timer.isActive()


def test_preflight_result_never_drags_into_class_or_lasts_over30(app):
    clock, mono = [at(8, 49, 0)], [0.0]
    dialog = PreflightResultDialog(at(8, 50), [], clock=lambda: clock[0], monotonic_clock=lambda: mono[0])
    dialog.show()
    assert dialog.countdown_label.text().startswith("30 ")
    mono[0] = 30
    dialog.tick()
    assert not dialog.isVisible()
    clock[0], mono[0] = at(8, 49, 50), 40
    dialog = PreflightResultDialog(at(8, 50), [], clock=lambda: clock[0], monotonic_clock=lambda: mono[0])
    dialog.show()
    clock[0] = at(8, 50)
    dialog.tick()
    assert not dialog.isVisible()


def test_password_set_no_echo_confirmation_and_only_hash_result(app):
    dialog = PasswordDialog(mode="set")
    assert dialog.password_edit.echoMode() == QLineEdit.EchoMode.Password
    assert dialog.confirm_edit.echoMode() == QLineEdit.EchoMode.Password
    dialog.password_edit.setText("synthetic")
    dialog.confirm_edit.setText("mismatch")
    dialog.submit()
    assert dialog.result_hash is None
    dialog.password_edit.setText("synthetic")
    dialog.confirm_edit.setText("synthetic")
    dialog.submit()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert verify_password("synthetic", dialog.result_hash)
    assert not dialog.password_edit.text() and not dialog.confirm_edit.text()


def test_password_verification_bounded_wrong_attempts(app, profile):
    clock = [at(8, 45)]
    encoded = hash_password("synthetic")
    dialog = PasswordDialog(mode="verify", password_hash=encoded,
        state_provider=lambda: schedule_at(profile, clock[0]), clock=lambda: clock[0], max_attempts=999)
    dialog.show()
    for _ in range(3):
        dialog.password_edit.setText("wrong")
        dialog.submit()
    assert not dialog.verified and not dialog.isVisible()
    dialog.password_edit.setText("synthetic")
    dialog.submit()
    assert not dialog.verified
    assert not dialog.timer.isActive()


def test_password_correct_in_break_and_rejected_at_preclass(app, profile):
    clock = [at(8, 45)]
    encoded = hash_password("synthetic")
    def make():
        return PasswordDialog(mode="verify", password_hash=encoded,
            state_provider=lambda: schedule_at(profile, clock[0]), clock=lambda: clock[0])
    dialog = make()
    dialog.password_edit.setText("synthetic")
    dialog.submit()
    assert dialog.verified
    dialog = make()
    dialog.show()
    clock[0] = at(8, 49, 30)
    dialog.check_boundary()
    assert not dialog.isVisible() and not dialog.verified
    dialog.password_edit.setText("synthetic")
    dialog.submit()
    assert not dialog.verified


def test_password_expiry_rechecked_after_slow_hash(app, profile, monkeypatch):
    import classisland_ui as ui
    clock = [at(8, 49, 29)]
    dialog = PasswordDialog(mode="verify", password_hash=hash_password("synthetic"),
        state_provider=lambda: schedule_at(profile, clock[0]), clock=lambda: clock[0])
    def slow_verify(*args):
        clock[0] = at(8, 49, 30)
        return True
    monkeypatch.setattr(ui, "verify_password", slow_verify)
    dialog.password_edit.setText("synthetic")
    dialog.submit()
    assert not dialog.verified and dialog.result() == QDialog.DialogCode.Rejected


def test_password_missing_source_stale_snapshot_or_source_error_never_blocks(app, profile):
    encoded = hash_password("synthetic")
    stale = schedule_at(profile, at(8, 45))
    for provider in [None, lambda: stale, lambda: (_ for _ in ()).throw(RuntimeError("PRIVATE_SENTINEL"))]:
        dialog = PasswordDialog(mode="verify", password_hash=encoded,
            state_provider=provider, clock=lambda: at(8, 50))
        dialog.show()
        app.processEvents()
        assert not dialog.isVisible() and not dialog.verified
        assert "PRIVATE_SENTINEL" not in dialog.error_label.text()


def test_widget_defaults_signal_sync_and_two_protection_options(app):
    widget = ClassIslandSettingsWidget()
    assert isinstance(widget, QWidget)
    assert widget.preflight_checkbox.isChecked()
    assert not widget.annotation_checkbox.isChecked() and not widget.settings_checkbox.isChecked()
    changes = []
    widget.changed.connect(changes.append)
    widget.preflight_checkbox.click()
    assert len(changes) == 1 and changes[0]["preflight"] is False
    widget.set_value(GuardConfig(True, True, True, hash_password("synthetic")))
    assert len(changes) == 1  # Programmatic sync is silent.
    assert widget.annotation_checkbox.isChecked() and widget.settings_checkbox.isChecked()
    assert widget.clear_password_button.isEnabled()


def test_widget_import_is_explicit_safe_and_does_not_write_source(app, tmp_path):
    source = tmp_path / "source.json"
    text = json.dumps(synthetic())
    source.write_text(text, encoding="utf-8")
    widget = ClassIslandSettingsWidget()
    imports, changes = [], []
    widget.profile_imported.connect(imports.append)
    widget.changed.connect(changes.append)
    assert widget.import_file(source)
    assert len(imports) == 1 and imports[0]["kind"].endswith("manual")
    assert "PRIVATE_SENTINEL" not in json.dumps(imports[0])
    assert "subject-hidden" not in widget.summary_label.text()
    assert source.read_text(encoding="utf-8") == text
    assert not changes and not widget.annotation_checkbox.isChecked()
    before = widget.profile
    source.write_text("PRIVATE_SENTINEL-not-json", encoding="utf-8")
    assert not widget.import_file(source)
    assert widget.profile is before and len(imports) == 1
    assert "PRIVATE_SENTINEL" not in widget.error_label.text()


def test_widget_password_button_returns_hash_and_clear_defaults_no(app, monkeypatch):
    import classisland_ui as ui
    encoded = hash_password("synthetic")
    class Accepted(QDialog):
        result_hash = encoded
        def __init__(self, **kwargs):
            super().__init__(kwargs["parent"])
            assert kwargs["mode"] == "set"
        def exec(self):
            return QDialog.DialogCode.Accepted
    monkeypatch.setattr(ui, "PasswordDialog", Accepted)
    widget = ClassIslandSettingsWidget()
    changes = []
    widget.changed.connect(changes.append)
    widget.set_password_button.click()
    assert widget.value()["password_hash"] == encoded and len(changes) == 1
    questions = []
    def no(dialog):
        questions.append(dialog.standardButton(dialog.defaultButton()))
        return QMessageBox.StandardButton.No
    monkeypatch.setattr(QMessageBox, "exec", no)
    widget.clear_password_button.click()
    assert widget.value()["password_hash"] == encoded
    assert questions[0] == QMessageBox.StandardButton.No
    monkeypatch.setattr(QMessageBox, "exec", lambda *a, **kw: QMessageBox.StandardButton.Yes)
    widget.annotation_checkbox.setChecked(True)
    widget.settings_checkbox.setChecked(True)
    widget.clear_password_button.click()
    assert widget.value()["password_hash"] is None
    assert not widget.annotation_checkbox.isChecked() and not widget.settings_checkbox.isChecked()


def test_preflight_result_closed_dialog_cannot_be_reused_to_outlive_timer(app):
    clock = [at(8, 49, 40)]
    dialog = PreflightResultDialog(at(8, 50), [], clock=lambda: clock[0], monotonic_clock=lambda: 0)
    dialog.show()
    dialog.reject()
    dialog.show()
    app.processEvents()
    assert not dialog.isVisible()


def test_preflight_result_clock_dependency_failure_is_closed_not_thrown(app):
    def fail():
        raise RuntimeError("PRIVATE_SENTINEL")
    dialog = PreflightResultDialog(at(8, 50), [], clock=lambda: at(8, 49, 40), monotonic_clock=fail)
    dialog.show()
    app.processEvents()
    assert not dialog.isVisible()


def test_preflight_no_replay_after_bounded_history_eviction():
    from classisland_schedule import ScheduleState
    clock, mono = [at(8, 49, 30)], [0]
    scheduler = PreflightScheduler(clock=lambda: clock[0], monotonic_clock=lambda: mono[0])
    def step(index):
        start = at(8, 50) + timedelta(days=index)
        clock[0] = start - timedelta(seconds=30)
        mono[0] += 31
        decision = scheduler.tick(ScheduleState(Phase.PRECLASS, clock[0], start, f"lesson-{index}"))
        scheduler.dismiss(decision.lesson_key)
        return decision
    assert all(step(i).show for i in range(520))
    assert not step(0).show


def test_password_dialog_missing_source_exec_returns_immediately(app):
    import time
    from PyQt6.QtCore import QTimer
    dialog = PasswordDialog(mode="verify", password_hash=hash_password("synthetic"))
    watchdog = QTimer(dialog)
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(dialog.reject)
    watchdog.start(500)
    started = time.monotonic()
    assert dialog.exec() == QDialog.DialogCode.Rejected
    assert time.monotonic() - started < 0.3


def test_preflight_first_class_prepare_default_on_and_profile_changes_close(profile):
    clock = [at(7, 59, 25)]
    scheduler = PreflightScheduler(clock=lambda: clock[0])
    decision = scheduler.tick(schedule_at(profile, clock[0]))
    assert decision.prepare and not decision.show
    clock[0] = at(7, 59, 30)
    assert scheduler.tick(schedule_at(profile, clock[0])).show
    modified = synthetic()
    modified["TimeLayouts"]["l"]["Layouts"][0]["EndTime"] = "08:39:00"
    modified_profile = parse_profile(json.dumps(modified))
    decision = scheduler.tick(schedule_at(modified_profile, clock[0]))
    assert decision.close and not decision.show  # Same next class, changed archive.


def test_password_modal_boundary_timer_actually_rejects(app, profile):
    import time
    from PyQt6.QtCore import QTimer
    clock = [at(8, 49, 29)]
    dialog = PasswordDialog(mode="verify", password_hash=hash_password("synthetic"),
        state_provider=lambda: schedule_at(profile, clock[0]), clock=lambda: clock[0])
    boundary = QTimer(dialog)
    boundary.setSingleShot(True)
    boundary.timeout.connect(lambda: clock.__setitem__(0, at(8, 50)))
    boundary.start(10)
    watchdog = QTimer(dialog)
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(dialog.reject)
    watchdog.start(1000)
    started = time.monotonic()
    assert dialog.exec() == QDialog.DialogCode.Rejected
    assert not dialog.verified and time.monotonic() - started < 0.5


def test_preflight_invalid_modal_result_returns_without_entering_event_loop(app):
    import time
    from PyQt6.QtCore import QTimer
    dialog = PreflightResultDialog(at(8, 50), [], clock=lambda: at(8, 50))
    watchdog = QTimer(dialog)
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(dialog.reject)
    watchdog.start(500)
    started = time.monotonic()
    assert dialog.exec() == QDialog.DialogCode.Rejected
    assert time.monotonic() - started < 0.3


def test_preflight_prepares_at35_even_during_previous_class_without_covering_it():
    raw = synthetic()
    points = raw["TimeLayouts"]["l"]["Layouts"]
    points[1]["EndTime"] = points[2]["StartTime"] = "08:40:20"
    profile = parse_profile(json.dumps(raw))
    clock = [at(8, 39, 45)]
    scheduler = PreflightScheduler(clock=lambda: clock[0])
    state = schedule_at(profile, clock[0])
    assert state.phase == Phase.CLASS
    decision = scheduler.tick(state)
    assert decision.prepare and not decision.show
    clock[0] = at(8, 39, 50)
    decision = scheduler.tick(schedule_at(profile, clock[0]))
    assert not decision.prepare and not decision.show
    clock[0] = at(8, 40)
    decision = scheduler.tick(schedule_at(profile, clock[0]))
    assert not decision.prepare and decision.show and decision.seconds_remaining == 20



def test_rotation_controls_are_explicit_unknown_by_default_and_never_iso(app):
    raw = synthetic()
    raw["ClassPlans"]["p"]["TimeRule"]["WeekCountDiv"] = 1
    p = parse_profile(json.dumps(raw))
    widget = ClassIslandSettingsWidget(profile=p)
    assert set(widget.cycle_controls) == {2}
    assert widget.cycle_positions() == {}
    emitted = []
    widget.rotation_changed.connect(emitted.append)
    widget.cycle_controls[2].setCurrentIndex(2)
    assert widget.cycle_positions() == {2: 2} and emitted == [{2: 2}]
    widget.set_cycle_positions({2: 1})
    assert widget.cycle_positions() == {2: 1} and len(emitted) == 1
    widget.set_profile(parse_profile(json.dumps(synthetic())))
    assert not widget.cycle_controls and widget.cycle_positions() == {}


def test_preflight_results_unknown_is_not_fabricated_failure_or_pass(app):
    dialog = PreflightResultDialog(at(8, 50), [("固定检查项", None)], clock=lambda: at(8, 49, 40))
    assert dialog.result_labels[0].text() == "未完成：固定检查项"
    from PyQt6.QtCore import Qt
    assert dialog.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    dialog.reject()
