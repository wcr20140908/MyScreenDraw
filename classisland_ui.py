# SPDX-License-Identifier: GPL-3.0-or-later
"""PyQt6 settings, saved-profile capture and ClassIsland preflight UI.

Integration contract (main owns persistence, health checks and presentation):
* ClassIslandSettingsWidget.changed emits a fresh GuardConfig preference dict.
* profile_imported emits a normalized JSON document, never the original archive.
* Call ProfileScheduler.evaluate on each timer tick and PreflightScheduler.tick.
  ``prepare`` requests main's health check; ``show`` presents one result dialog;
  ``close`` rejects it. Connect dialog.finished to controller.dismiss(lesson_key).
* PasswordDialog(mode='verify') needs a fresh state_provider and local clock.
  On any rejection main must reevaluate the guard: if no longer BREAK, proceed
  WITHOUT a password. Read ``verified``, not just QDialog's accepted result.

No windows/global input locking, main imports, source writes, live ClassIsland IPC,
health checks, logging, action evaluation, or automatic enabling of protection.
"""
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import math
import time

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QVBoxLayout, QWidget,
)
from i18n import tr, trf
from wrapping_controls import WrappingCheckBox, WrappingButton

from classisland_schedule import (
    GuardConfig, Phase, ProfileValidationError, ScheduleProfile, ScheduleState,
    hash_password, is_password_hash, load_profile, normalize_guard_config,
    profile_summary, profile_to_document, verify_password,
)


@dataclass(frozen=True)
class PreflightDecision:
    prepare: bool = False
    show: bool = False
    close: bool = False
    lesson_key: str | None = None
    deadline: datetime | None = None
    seconds_remaining: int = 0


class PreflightScheduler:
    """Pure bounded once-per-lesson state machine. T-35 prepare, T-30 show.

    Preparation may run during the preceding class, but showing never does.
    At a late first tick preparation and showing may both be requested. Main
    decides whether health results are ready, never blocks waiting for them.
    Wall-clock jumps, course/profile loss, dismissal and monotonic 30s expiry
    close the window. A consumed lesson never reopens on clock rollback.
    """
    def __init__(self, *, clock=datetime.now, monotonic_clock=time.monotonic):
        self.clock, self.monotonic_clock = clock, monotonic_clock
        self._prepared = deque(maxlen=512)
        self._seen = deque(maxlen=512)
        self._active_key = None
        self._shown_mono = None
        self._last_mono = None
        self._latest_shown_start = None

    def dismiss(self, lesson_key=None):
        key = lesson_key or self._active_key
        if key is not None and key not in self._seen:
            self._seen.append(key)
        if lesson_key is None or key == self._active_key:
            self._active_key, self._shown_mono = None, None

    def tick(self, state: ScheduleState, *, enabled=True, can_present=True) -> PreflightDecision:
        try:
            now, mono = self.clock(), self.monotonic_clock()
            if not isinstance(now, datetime) or type(mono) not in (int, float) or not math.isfinite(mono):
                raise ValueError
            if self._last_mono is not None and mono < self._last_mono:
                raise ValueError
            self._last_mono = mono
            start = state.next_class_start if isinstance(state, ScheduleState) else None
            key = state.next_class_key if isinstance(state, ScheduleState) else None
            eligible = (enabled is True and isinstance(start, datetime) and isinstance(key, str)
                        and start.date() == now.date() and not now.fold)
            left = (start - now).total_seconds() if eligible else 0
            close = False
            if self._active_key is not None:
                close = (not eligible or state.phase == Phase.CLASS or key != self._active_key or not 0 < left <= 30
                         or mono - self._shown_mono >= 30)
                if close:
                    self.dismiss()
            if not eligible or not 0 < left <= 35:
                return PreflightDecision(close=close)
            replay = self._latest_shown_start is not None and start <= self._latest_shown_start
            prepare = not replay and key not in self._prepared and key not in self._seen
            if prepare:
                self._prepared.append(key)
            show = (can_present and not replay and state.phase != Phase.CLASS
                    and left <= 30 and key not in self._seen)
            if show:
                self._seen.append(key)
                self._active_key, self._shown_mono = key, mono
                self._latest_shown_start = start
            budget = 30 - (mono - self._shown_mono) if self._active_key == key else 30
            return PreflightDecision(prepare, show, close, key, start, max(0, math.ceil(min(left, budget, 30))))
        except Exception:
            close = self._active_key is not None
            self.dismiss()
            return PreflightDecision(close=close)


def _plain_label(text="", parent=None):
    label = QLabel(text, parent)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


class PreflightResultDialog(QDialog):
    """Nonmodal countdown result window; expires at class or after 30 real seconds."""
    def __init__(self, next_class_start, results=(), *, parent=None,
                 clock=datetime.now, monotonic_clock=time.monotonic):
        super().__init__(parent)
        self.clock, self.monotonic_clock = clock, monotonic_clock
        self.next_class_start = next_class_start
        self._terminal = False
        try:
            self._started = self.monotonic_clock()
        except Exception:
            self._started = None
        self.setWindowTitle(tr("ci_preflight_title"))
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setModal(False)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus, True)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setWindowFlag(Qt.WindowType.Tool, True)
        layout = QVBoxLayout(self)
        self.countdown_label = _plain_label()
        layout.addWidget(self.countdown_label)
        self.result_labels = []
        for index, result in enumerate(results):
            if index >= 32:
                break
            label, passed = result
            status = tr("ci_check_passed" if passed is True else "ci_check_failed" if passed is False else "ci_check_pending")
            row = _plain_label(trf("ci_check_result", status=status, label=str(label)[:512]))
            self.result_labels.append(row)
            layout.addWidget(row)
        self.close_button = WrappingButton(tr("close"))
        self.close_button.clicked.connect(self.reject)
        layout.addWidget(self.close_button)
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.tick)
        self.finished.connect(self.timer.stop)
        self.timer.start()
        self.tick()

    def tick(self):
        try:
            now, mono = self.clock(), self.monotonic_clock()
            remaining = min((self.next_class_start - now).total_seconds(), 30 - (mono - self._started))
            if now.fold or mono < self._started or not math.isfinite(remaining):
                remaining = 0
        except Exception:
            remaining = 0
        if remaining <= 0:
            self.reject()
        else:
            self.countdown_label.setText(trf("ci_countdown", seconds=math.ceil(remaining)))

    def showEvent(self, event):
        super().showEvent(event)
        if self._terminal:
            QTimer.singleShot(0, self.reject)
        else:
            QTimer.singleShot(0, self.tick)

    def exec(self):
        self.tick()
        if self._terminal:
            return QDialog.DialogCode.Rejected
        return super().exec()

    def done(self, result):
        self._terminal = True
        self.timer.stop()
        super().done(result)


class PasswordDialog(QDialog):
    """Masked bounded password setup/verification, no plaintext result or logs.

    Verification requires a fresh schedule source; reject at T-30, UNKNOWN,
    CLASS, source failure or the attempt limit. Rechecks after slow hashing so a
    successful hash cannot grant an authorization after the course boundary.
    Setup can optionally receive the same boundary provider from main.
    """
    def __init__(self, *, mode="set", password_hash=None, state_provider=None,
                 clock=datetime.now, max_attempts=3, parent=None):
        super().__init__(parent)
        if mode not in ("set", "verify"):
            raise ValueError("invalid_password_dialog_mode")
        self.mode = mode
        self._encoded = password_hash if is_password_hash(password_hash) else None
        self.state_provider, self.clock = state_provider, clock
        self.max_attempts = min(3, max(1, max_attempts)) if type(max_attempts) is int else 3
        self.attempts = 0
        self.verified = False
        self.result_hash = None
        self._terminal = False
        self.setWindowTitle(tr("ci_password_title" if mode == "set" else "ci_password_verify"))
        layout = QVBoxLayout(self)
        layout.addWidget(_plain_label(tr("ci_password_hint")))
        self.password_edit = self._password_box(tr("ci_password"))
        layout.addWidget(self.password_edit)
        self.confirm_edit = self._password_box(tr("ci_password_confirm")) if mode == "set" else None
        if self.confirm_edit is not None:
            layout.addWidget(self.confirm_edit)
        self.error_label = _plain_label()
        layout.addWidget(self.error_label)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.submit)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.check_boundary)
        self.finished.connect(self.timer.stop)
        if mode == "verify" or state_provider is not None:
            self.timer.start()

    @staticmethod
    def _password_box(placeholder):
        edit = QLineEdit()
        edit.setEchoMode(QLineEdit.EchoMode.Password)
        edit.setStyleSheet("QLineEdit { lineedit-password-mask-delay: 0; }")
        edit.setMaxLength(128)
        edit.setPlaceholderText(placeholder)
        edit.setAccessibleName(placeholder)
        edit.setInputMethodHints(Qt.InputMethodHint.ImhHiddenText | Qt.InputMethodHint.ImhNoPredictiveText | Qt.InputMethodHint.ImhNoAutoUppercase)
        return edit

    def _boundary_valid(self):
        if self.mode == "set" and self.state_provider is None:
            return True
        if self.state_provider is None or (self.mode == "verify" and self._encoded is None):
            return False
        try:
            state = self.state_provider()
            return isinstance(state, ScheduleState) and state.is_break_at(self.clock())
        except Exception:
            return False

    def check_boundary(self):
        if not self._terminal and not self._boundary_valid():
            self.reject()

    def _clear_input(self):
        self.password_edit.clear()
        if self.confirm_edit is not None:
            self.confirm_edit.clear()

    def _failed(self, message):
        self.attempts += 1
        self._clear_input()
        self.error_label.setText(message)
        if self.attempts >= self.max_attempts:
            self.reject()

    def submit(self):
        if self._terminal:
            self._clear_input()
            return
        if not self._boundary_valid():
            self.reject()
            return
        password = self.password_edit.text()
        confirmation = self.confirm_edit.text() if self.confirm_edit is not None else None
        self._clear_input()
        if self.mode == "set":
            if not password or password != confirmation:
                self._failed(tr("ci_password_mismatch"))
                return
            try:
                encoded = hash_password(password)
            except (ValueError, MemoryError):
                self._failed(tr("ci_password_failed"))
                return
            if not self._boundary_valid():
                self.reject()
                return
            self.result_hash = encoded
        else:
            matched = verify_password(password, self._encoded)
            if not self._boundary_valid():
                self.reject()
                return
            if not matched:
                self._failed(tr("ci_password_wrong"))
                return
            self.verified = True
        self.accept()

    def showEvent(self, event):
        super().showEvent(event)
        if self._terminal or not self._boundary_valid():
            QTimer.singleShot(0, self.reject)

    def exec(self):
        if self._terminal or not self._boundary_valid():
            self.reject()
            return QDialog.DialogCode.Rejected
        return super().exec()

    def done(self, result):
        self._terminal = True
        self.timer.stop()
        self._clear_input()
        if result != QDialog.DialogCode.Accepted:
            self.verified, self.result_hash = False, None
        super().done(result)


class ClassIslandSettingsWidget(QWidget):
    """Self-contained settings widget. Signals are requests; main persists them."""
    changed = pyqtSignal(dict)
    profile_imported = pyqtSignal(dict)
    rotation_changed = pyqtSignal(dict)
    capture_started = pyqtSignal()
    capture_finished = pyqtSignal(bool)

    def __init__(self, parent=None, *, value=None, profile=None,
                 manage_window=None, unmanage_window=None, apply_profile=None,
                 capture_profiles=None):
        super().__init__(parent)
        self._manage_window = manage_window
        self._unmanage_window = unmanage_window
        self._apply_profile = apply_profile
        self._capture_profiles = capture_profiles
        self._capture_future = None
        self._capture_timer = QTimer(self)
        self._capture_timer.setInterval(50)
        self._capture_timer.timeout.connect(self._capture_finished)
        self._config = normalize_guard_config(value)
        self.profile = profile if isinstance(profile, ScheduleProfile) else None
        layout = QVBoxLayout(self)
        layout.addWidget(_plain_label(tr("ci_title")))
        self.setToolTip(tr("ci_short_hint"))
        self.import_button = WrappingButton(tr("ci_import_profile"))
        self.import_button.clicked.connect(self.choose_import)
        layout.addWidget(self.import_button)
        self._localized_labels = []
        self.capture_button = WrappingButton(tr("ci_capture_current"))
        self.capture_button.clicked.connect(self.capture_current)
        layout.addWidget(self.capture_button)
        self.capture_button.setToolTip(tr("ci_capture_hint"))
        self.summary_label = _plain_label()
        self.error_label = _plain_label()
        layout.addWidget(self.summary_label)
        layout.addWidget(self.error_label)
        self.cycle_controls = {}
        self.rotation_widget = QWidget(self)
        self.rotation_layout = QVBoxLayout(self.rotation_widget)
        self.rotation_layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.rotation_widget)
        self.preflight_checkbox = WrappingCheckBox(tr("ci_preflight"))
        self.preflight_status = _plain_label()
        self.preflight_status.setObjectName('PreflightStatus')
        layout.addWidget(self.preflight_status)
        self.annotation_checkbox = WrappingCheckBox(tr("ci_require_annotation"))
        self.settings_checkbox = WrappingCheckBox(tr("ci_require_settings"))
        for box in (self.preflight_checkbox, self.annotation_checkbox, self.settings_checkbox):
            layout.addWidget(box)
            box.toggled.connect(self._options_changed)
        password_row = QHBoxLayout()
        self.set_password_button = WrappingButton(tr("ci_set_password"))
        self.clear_password_button = WrappingButton(tr("ci_clear_password"))
        self.set_password_button.clicked.connect(self.set_password)
        self.clear_password_button.clicked.connect(self.clear_password)
        password_row.addWidget(self.set_password_button)
        password_row.addWidget(self.clear_password_button)
        layout.addLayout(password_row)
        self.password_status_label = _plain_label()
        layout.addWidget(self.password_status_label)
        self.annotation_checkbox.setToolTip(tr("ci_protection_hint"))
        self.settings_checkbox.setToolTip(tr("ci_protection_hint"))
        self.set_value(self._config)
        self.set_profile(self.profile)

    def value(self) -> dict:
        return self._config.to_dict()

    def set_value(self, value):
        """Silent preference sync; never prompts, imports or auto-enables options."""
        self._config = normalize_guard_config(value)
        for box, checked in ((self.preflight_checkbox, self._config.preflight),
            (self.annotation_checkbox, self._config.require_annotation),
            (self.settings_checkbox, self._config.require_settings)):
            blocked = box.blockSignals(True)
            box.setChecked(checked)
            box.blockSignals(blocked)
        has_password = is_password_hash(self._config.password_hash)
        self.clear_password_button.setEnabled(has_password)
        self.password_status_label.setText(tr("ci_password_set") if has_password else tr("ci_password_unset"))

    def set_profile(self, profile):
        self.profile = profile if isinstance(profile, ScheduleProfile) else None
        self.summary_label.setText(profile_summary(self.profile) if self.profile else tr("ci_profile_none"))
        while self.rotation_layout.count():
            item = self.rotation_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.cycle_controls = {}
        totals = sorted({p.cycle_total for p in self.profile.plans if p.cycle_week and p.enabled}) if self.profile else []
        self.rotation_widget.setVisible(bool(totals))
        if totals:
            self.rotation_layout.addWidget(_plain_label(tr("ci_rotation_hint")))
        for total in totals:
            control = QComboBox(self.rotation_widget)
            control.setAccessibleName(trf("ci_cycle_label", total=total))
            control.addItem(trf("ci_cycle_unknown", total=total), 0)
            for position in range(1, total + 1):
                control.addItem(trf("ci_cycle_week", total=total, position=position), position)
            control.currentIndexChanged.connect(lambda _: self.rotation_changed.emit(self.cycle_positions()))
            self.cycle_controls[total] = control
            self.rotation_layout.addWidget(control)

    def cycle_positions(self):
        return {total: control.currentData() for total, control in self.cycle_controls.items() if control.currentData()}

    def set_cycle_positions(self, positions):
        """Silent sync only; never derives rotation from the system calendar."""
        positions = positions if isinstance(positions, dict) else {}
        for total, control in self.cycle_controls.items():
            position = positions.get(total)
            index = position if type(position) is int and 1 <= position <= total else 0
            blocked = control.blockSignals(True)
            control.setCurrentIndex(index)
            control.blockSignals(blocked)

    def _options_changed(self):
        self.set_value(GuardConfig(self.preflight_checkbox.isChecked(), self.annotation_checkbox.isChecked(),
            self.settings_checkbox.isChecked(), self._config.password_hash))
        self.changed.emit(self.value())

    @contextmanager
    def _managed_dialog(self, dialog):
        # Register before exec/Show so the canvas heartbeat cannot cover a modal
        # child. Keep ownership through result handling, then release on all exits.
        try:
            if self._manage_window is not None:
                self._manage_window(dialog)
            yield dialog
        finally:
            if self._unmanage_window is not None:
                self._unmanage_window(dialog)
            dialog.deleteLater()

    def choose_import(self):
        dialog = QFileDialog(self, tr("ci_import_profile"))
        dialog.setOption(QFileDialog.Option.DontUseNativeDialog, True)
        dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptOpen)
        dialog.setNameFilter(tr("ci_profile_filter"))
        with self._managed_dialog(dialog):
            if dialog.exec() == QDialog.DialogCode.Accepted:
                paths = dialog.selectedFiles()
                if paths:
                    self.import_file(paths[0])

    def import_file(self, path) -> bool:
        """Explicit read-only import. On failure keep the last imported profile."""
        try:
            profile = load_profile(path)
        except ProfileValidationError:
            self.error_label.setText(tr("ci_import_failed"))
            return False
        return self.apply_imported_profile(profile)

    def apply_imported_profile(self, profile):
        document = profile_to_document(profile)
        if self._apply_profile is not None and not self._apply_profile(document):
            return False
        self.set_profile(profile)
        self.error_label.clear()
        self.profile_imported.emit(document)
        return True

    def capture_current(self):
        if self._capture_future is not None:
            return
        from classisland_capture import capture_current_profiles
        self.capture_started.emit()
        self.error_label.clear()
        self.capture_button.setEnabled(False)
        self.capture_button.setText(tr("ci_capture_reading"))
        executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="classisland-read")
        self._capture_future = executor.submit(self._capture_profiles or capture_current_profiles)
        executor.shutdown(wait=False)
        self._capture_timer.start()

    def cancel_capture(self):
        self._capture_timer.stop()
        future, self._capture_future = self._capture_future, None
        if future is not None:
            future.cancel()
        self.capture_button.setEnabled(True)
        self.capture_button.setText(tr("ci_capture_current"))

    def _capture_finished(self):
        future = self._capture_future
        if future is None or not future.done():
            return
        from classisland_capture import CaptureError
        self._capture_timer.stop()
        self._capture_future = None
        self.capture_button.setEnabled(True)
        self.capture_button.setText(tr("ci_capture_current"))
        applied = False
        try:
            if not self.isVisible():
                return
            try:
                captures = future.result()
            except CaptureError as error:
                if str(error) in ("not_running", "source_not_found"):
                    applied = self.choose_capture_directory()
                else:
                    self.error_label.setText(tr("ci_capture_failed"))
                return
            except Exception:
                self.error_label.setText(tr("ci_capture_failed"))
                return
            if captures:
                applied = self.review_capture(captures)
            else:
                self.error_label.setText(tr("ci_capture_failed"))
        finally:
            self.capture_finished.emit(bool(applied))

    def choose_capture_directory(self):
        from classisland_capture import capture_installation, CaptureError, user_management_settings
        dialog = QFileDialog(self, tr("ci_capture_directory"))
        dialog.setOption(QFileDialog.Option.DontUseNativeDialog, True)
        dialog.setFileMode(QFileDialog.FileMode.Directory)
        with self._managed_dialog(dialog):
            if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.selectedFiles():
                return
            location = dialog.selectedFiles()[0]
        try:
            return self.review_capture((capture_installation(location,
                management_settings=user_management_settings()),))
        except CaptureError:
            self.error_label.setText(tr("ci_capture_failed"))

    def review_capture(self, captures):
        from classisland_capture import revalidate_capture, CaptureError
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("ci_capture_current"))
        dialog.resize(480, 280)
        layout = QVBoxLayout(dialog)
        layout.addWidget(_plain_label(tr("ci_capture_review")))
        selector = QComboBox(dialog)
        selector.setAccessibleName(tr("ci_capture_source"))
        selector.setMinimumContentsLength(15)
        selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        for capture in captures:
            selector.addItem(capture.profile_path.name)
        layout.addWidget(selector)
        source = _plain_label()
        layout.addWidget(source)
        def refresh(index):
            capture = captures[index]
            source.setText(str(capture.profile_path) + "\n" + profile_summary(capture.profile))
        selector.currentIndexChanged.connect(refresh)
        refresh(0)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Apply | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        with self._managed_dialog(dialog):
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return False
            selected = captures[selector.currentIndex()]
        try:
            profile = revalidate_capture(selected)
        except CaptureError:
            self.error_label.setText(tr("ci_capture_changed"))
            return False
        if self.apply_imported_profile(profile):
            self.error_label.setText(tr("ci_capture_applied"))
            return True
        return False

    def set_password(self):
        with self._managed_dialog(PasswordDialog(mode="set", parent=self)) as dialog:
            if dialog.exec() == QDialog.DialogCode.Accepted and is_password_hash(dialog.result_hash):
                self.set_value(GuardConfig(self._config.preflight, self._config.require_annotation,
                    self._config.require_settings, dialog.result_hash))
                self.changed.emit(self.value())

    def clear_password(self):
        if not is_password_hash(self._config.password_hash):
            return
        dialog = QMessageBox(QMessageBox.Icon.Question, tr("ci_clear_password_title"),
            tr("ci_clear_password_prompt"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self)
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setDefaultButton(QMessageBox.StandardButton.No)
        with self._managed_dialog(dialog):
            if dialog.exec() == QMessageBox.StandardButton.Yes:
                self.set_value(GuardConfig(preflight=self._config.preflight))
                self.changed.emit(self.value())
