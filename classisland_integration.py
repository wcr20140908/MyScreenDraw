# SPDX-License-Identifier: GPL-3.0-or-later
"""Manual timetable, private persistence and application-only break protection."""
from __future__ import annotations

import base64
import ctypes
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import tempfile
import time
import weakref

from PyQt6.QtCore import QObject, QEvent, QPointF, Qt, QTimer, pyqtSlot
from PyQt6.QtGui import QMouseEvent
from PyQt6 import sip
from PyQt6.QtWidgets import QAbstractButton, QAbstractSlider, QAbstractSpinBox, QApplication

from classisland_schedule import (
    GuardConfig, ProfileScheduler, ScheduleState, normalize_guard_config,
    profile_to_document, requires_password, validate_profile,
)
from classisland_ui import (
    ClassIslandSettingsWidget, PasswordDialog, PreflightResultDialog, PreflightScheduler,
)
from persistence import atomic_write_json


def _crypt(data: bytes, *, decrypt=False) -> bytes:
    """Windows current-user DPAPI; never fall back to unprotected Windows storage."""
    if os.name != "nt":
        return data  # POSIX files below are created with user-only permissions.
    from ctypes import wintypes as w
    class Blob(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    output = Blob()
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    operation = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    operation.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob),
                          ctypes.c_void_p, ctypes.c_void_p, w.DWORD, ctypes.POINTER(Blob)]
    operation.restype = w.BOOL
    kernel.LocalFree.argtypes, kernel.LocalFree.restype = [ctypes.c_void_p], ctypes.c_void_p
    # CRYPTPROTECT_UI_FORBIDDEN; no machine-wide scope or credential prompts.
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
        raise OSError("private_classroom_storage_unavailable")
    try:
        if not 0 < output.size <= 8 * 1024 * 1024:
            raise ValueError("private_classroom_storage_invalid")
        return ctypes.string_at(output.data, output.size)
    finally:
        if output.data:
            ctypes.memset(output.data, 0, output.size)
            kernel.LocalFree(output.data)


class PrivateClassroomStore:
    """Sidecar excluded from preference exports; no subject names or clear passwords."""
    def __init__(self, path):
        self.path = Path(path)

    def _check_path(self):
        for part in (self.path, *self.path.parents):
            if part.exists():
                info = part.lstat()
                if part.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
                    raise ValueError("linked_classroom_storage")

    def load(self):
        self._check_path()
        if not self.path.exists():
            return {}
        if self.path.stat().st_size > 8 * 1024 * 1024:
            raise ValueError("private_classroom_storage_invalid")
        outer = json.loads(self.path.read_text(encoding="utf-8"))
        if set(outer) != {"version", "protection", "payload"} or outer["version"] != 1:
            raise ValueError("private_classroom_storage_invalid")
        if outer["protection"] != ("dpapi-user" if os.name == "nt" else "user-file"):
            raise ValueError("private_classroom_storage_unavailable")
        plain = _crypt(base64.b64decode(outer["payload"], validate=True), decrypt=True)
        value = json.loads(plain.decode("utf-8"))
        if not isinstance(value, dict):
            raise ValueError("private_classroom_storage_invalid")
        return value

    def save(self, value):
        self._check_path()
        plain = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
        protected = _crypt(plain)
        atomic_write_json(str(self.path), {"version": 1,
            "protection": "dpapi-user" if os.name == "nt" else "user-file",
            "payload": base64.b64encode(protected).decode("ascii")})
        if os.name != "nt":
            self.path.chmod(0o600)


class _ClassroomInputFilter(QObject):
    """Application-owned filter never retains a Python/Qt controller cycle."""
    def __init__(self, owner):
        super().__init__(QApplication.instance())
        self._owner = weakref.ref(owner)

    def eventFilter(self, watched, event):
        ref = getattr(self, "_owner", None)
        owner = ref() if ref is not None else None
        if owner is None or sip.isdeleted(owner) or sip.isdeleted(owner.panel):
            return False
        return owner.eventFilter(watched, event)

    @pyqtSlot()
    def detach(self):
        self._owner = None
        QApplication.instance().removeEventFilter(self)
        self.deleteLater()


class ClassIslandIntegration(QObject):
    def __init__(self, panel, *, path, enabled=True, clock=datetime.now, monotonic_clock=time.monotonic):
        super().__init__(panel)
        self.panel, self.clock, self.monotonic_clock = panel, clock, monotonic_clock
        self.enabled = enabled
        self.store = PrivateClassroomStore(path)
        self.config = GuardConfig()
        self.scheduler = ProfileScheduler(clock=clock, cycle_positions=self.cycle_positions)
        self.preflight = PreflightScheduler(clock=clock, monotonic_clock=monotonic_clock)
        self.widget = self.dialog = None
        self._rotation = {}
        self._rotation_week = None
        self._grants = {}
        self._prompting = False
        self._closed = False
        self._results = ()
        self._last_observation = None
        self._annotation_was_locked = self._settings_was_locked = False
        self.storage_ok = True
        try:
            value = self.store.load() if enabled else {}
            self.config = normalize_guard_config(value.get("config"))
            if value.get("profile") is not None:
                self.scheduler.profile = validate_profile(value["profile"])
            self._rotation = value.get("rotation", {})
            self._rotation_week = value.get("rotation_week")
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            self.storage_ok = False
            self.config, self.scheduler.profile = GuardConfig(), None
        self.timer = QTimer(self)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self.tick)
        if enabled:
            self.timer.start()
        self._input_filter = _ClassroomInputFilter(self)
        QApplication.instance().installEventFilter(self._input_filter)
        self.destroyed.connect(self._input_filter.detach)
        QApplication.instance().aboutToQuit.connect(self.shutdown)

    @property
    def preferences(self):
        return {k: v for k, v in self.config.to_dict().items() if k != "password_hash"}

    def load_preferences(self, value):
        if isinstance(value, dict):
            public = normalize_guard_config(value)
            self.config = GuardConfig(public.preflight, public.require_annotation,
                                      public.require_settings, self.config.password_hash)
            self._grants.clear()
            if self.widget is not None:
                self.widget.set_value(self.config)

    def _week(self):
        now = self.clock()
        return (now.date() - timedelta(days=now.weekday())).isoformat()

    def cycle_positions(self):
        if self._rotation_week != self._week() or not isinstance(self._rotation, dict):
            return {}
        return {int(k): v for k, v in self._rotation.items()
                if str(k).isdigit() and 2 <= int(k) <= 32 and type(v) is int and 1 <= v <= int(k)}

    def state(self):
        """Reevaluate for every authorization. Clock jumps grant no new locks."""
        if not self.enabled:
            return ScheduleState(reason="practice_isolated")
        try:
            now, mono = self.clock(), self.monotonic_clock()
            observation, self._last_observation = self._last_observation, (now, mono)
            if observation is not None:
                previous, previous_mono = observation
                elapsed = mono - previous_mono
                if (elapsed < 0 or now.utcoffset() != previous.utcoffset()
                        or abs((now - previous).total_seconds() - elapsed) > 2):
                    self._grants.clear()
                    self._clock_uncertain_week = self._week()
            if getattr(self, "_clock_uncertain_week", None) == self._week():
                return ScheduleState(reason="clock_changed_reimport_required")
            return self.scheduler.evaluate(now)
        except Exception:
            return ScheduleState(reason="clock_unavailable")

    @staticmethod
    def _key(state):
        return (state.next_class_key, state.valid_from, state.valid_until)

    def _required(self, action, state):
        return (requires_password(self.config, action, state)
                and self._grants.get(action) != self._key(state))

    def annotation_locked(self):
        return self._required("annotation", self.state())

    def authorize(self, action):
        state = self.state()
        if not self._required(action, state):
            return True
        if self._prompting:
            return False
        dialog = PasswordDialog(mode="verify", password_hash=self.config.password_hash,
                                state_provider=self.state, clock=self.clock, parent=self.panel)
        self._prompting = True
        self.panel.lifecycle.register_teaching_window(dialog)
        try:
            dialog.exec()
            fresh = self.state()
            # An expired/cancelled dialog must never block the next class.
            if not self._required(action, fresh):
                return True
            if dialog.verified and self._key(state) == self._key(fresh):
                self._grants[action] = self._key(fresh)
                return True
            return False
        finally:
            self._prompting = False
            self.panel.lifecycle.unregister_tool_window(dialog)
            dialog.deleteLater()

    def _persist(self, *, config=None, profile=None, rotation=None):
        if not self.enabled:
            return False
        new_config = self.config if config is None else normalize_guard_config(config)
        new_profile = self.scheduler.profile if profile is None else validate_profile(profile)
        rotations = self._rotation if rotation is None else rotation
        week = self._rotation_week if rotation is None else self._week()
        try:
            self.store.save({"config": new_config.to_dict(),
                "profile": profile_to_document(new_profile) if new_profile else None,
                "rotation": rotations, "rotation_week": week})
        except (OSError, ValueError, TypeError):
            self.storage_ok = False
            if self.widget is not None:
                self.widget.set_value(self.config)
                self.widget.set_profile(self.scheduler.profile)
                from i18n import tr
                self.widget.error_label.setText(tr("ci_save_failed"))
            return False
        self.config, self.scheduler.profile = new_config, new_profile
        self._rotation, self._rotation_week = rotations, week
        self._grants.clear()
        self.storage_ok = True
        if profile is not None:
            self._clock_uncertain_week = None
            self._last_observation = None
        if self.widget is not None:
            self.widget.set_value(self.config)
            self.widget.set_cycle_positions(self.cycle_positions())
            self.widget.error_label.clear()
        self.panel.save_settings()
        self.tick()
        return True

    def create_widget(self, parent=None):
        self.widget = ClassIslandSettingsWidget(parent, value=self.config, profile=self.scheduler.profile,
            manage_window=self.panel.lifecycle.register_teaching_window,
            unmanage_window=self.panel.lifecycle.unregister_tool_window,
            apply_profile=lambda value: self._persist(profile=value, rotation={}))
        self.widget.rotation_changed.connect(lambda value: self._persist(rotation=value))
        self.widget.changed.connect(lambda value: self._persist(config=value))
        self.widget.set_cycle_positions(self.cycle_positions())
        self.widget.setEnabled(self.enabled)
        if not self.storage_ok:
            from i18n import tr
            self.widget.error_label.setText(tr("ci_storage_failed"))
        self._update_preflight_status(self.state())
        return self.widget

    def _update_preflight_status(self, state):
        if self.widget is None:
            return
        from i18n import tr, trf
        if not self.enabled:
            text = tr("ci_preflight_practice")
        elif not self.config.preflight:
            text = tr("ci_preflight_off")
        elif not self.storage_ok:
            text = tr("ci_preflight_storage")
        elif self.scheduler.profile is None:
            text = tr("ci_preflight_no_profile")
        elif state.reason == "clock_changed_reimport_required":
            text = tr("ci_preflight_clock")
        elif state.next_class_start is not None:
            reminder = state.next_class_start - timedelta(seconds=30)
            text = trf("ci_preflight_next", start=state.next_class_start.strftime("%H:%M:%S"),
                       reminder=reminder.strftime("%H:%M:%S"))
        elif state.reason == "plan_rule_unknown":
            text = tr("ci_preflight_cycle")
        elif state.reason in ("outside_confirmed_break", "class"):
            text = tr("ci_preflight_no_next")
        else:
            text = tr("ci_preflight_unknown")
        self.widget.preflight_status.setText(text)

    def _check_health(self):
        writable = False
        try:
            with tempfile.TemporaryFile(dir=self.store.path.parent) as handle:
                handle.write(b"MyScreenDraw preflight")
                handle.flush()
                os.fsync(handle.fileno())
                writable = True
        except OSError:
            pass
        from i18n import tr
        return ((tr("ci_health_profile"), self.scheduler.profile is not None and self.scheduler.profile.supported),
                (tr("ci_health_canvas"), getattr(self.panel, "canvas", None) is not None),
                (tr("ci_health_writable"), writable),
                (tr("ci_health_save"), bool(self.panel.persistence_health.healthy)),
                (tr("ci_health_config"), self.storage_ok))

    def _close_preflight(self):
        dialog, self.dialog = self.dialog, None
        if dialog is not None:
            dialog.reject()

    def _finish_dual_input(self, *, reset_controls=False):
        window = getattr(self.panel, "dual_board_window", None)
        if window is not None and not sip.isdeleted(window):
            window.workspace.finish_all()
            window.workspace._mouse_down = False
            for button in window.findChildren(QAbstractButton):
                button.setDown(False)
            for slider in window.findChildren(QAbstractSlider):
                # The guard consumes the real release. Reset Qt's private
                # pressedControl too, or an unlocking press can resume the drag.
                slider.mouseReleaseEvent(QMouseEvent(QEvent.Type.MouseButtonRelease,
                    QPointF(slider.rect().center()), Qt.MouseButton.LeftButton,
                    Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
                slider.setRepeatAction(QAbstractSlider.SliderAction.SliderNoAction)
                slider.setSliderDown(False)
            if reset_controls:
                # Disabling a spin box cancels Qt's internal held-arrow repeat.
                # Restore availability so the next deliberate press can unlock.
                for spin in window.findChildren(QAbstractSpinBox):
                    if spin.isEnabled():
                        spin.setEnabled(False)
                        spin.setEnabled(True)

    def tick(self):
        if self._closed or not self.enabled:
            return
        state = self.state()
        annotation = self._required("annotation", state)
        settings = self._required("settings", state)
        cv = getattr(self.panel, "canvas", None)
        if annotation and not self._annotation_was_locked:
            if cv is not None:
                cv.finish_active_ink()
                cv._cancel_all_pointers()
                cv.cancel_pending_points()
                cv._cancel_smart_recognition(drop_pending=True)
                if cv.editing_text_id is not None:
                    cv.end_text_edit()
                self.panel.close_text_input()
            self._finish_dual_input(reset_controls=True)
        self._annotation_was_locked, self._settings_was_locked = annotation, settings
        if settings and getattr(self.panel, "settings_panel", None) is not None:
            self.panel.settings_panel.hide()
        guard = getattr(self.panel, "software_guard", None)
        if guard is not None:
            guard.set_blocked("classroom", annotation)
        self._update_preflight_status(state)
        lifecycle = self.panel.lifecycle
        can_present = (not lifecycle.is_exiting() and self.panel.runtime_context.ui_active
                       and not getattr(self.panel, "_teaching_suspended", False))
        decision = self.preflight.tick(state, enabled=self.config.preflight, can_present=can_present)
        if decision.close:
            self._close_preflight()
        if decision.prepare:
            self._results = self._check_health()
        if decision.show:
            self._close_preflight()
            dialog = PreflightResultDialog(decision.deadline, self._results,
                                           clock=self.clock, monotonic_clock=self.monotonic_clock)
            self.dialog = dialog
            dialog.lesson_key = decision.lesson_key
            self.destroyed.connect(dialog.deleteLater)
            lifecycle.register_background_notification(dialog)
            dialog.finished.connect(self._preflight_finished)
            dialog.show()
            lifecycle._raise_teaching_window(dialog)

    @pyqtSlot(int)
    def _preflight_finished(self, _code):
        dialog = self.sender()
        self.preflight.dismiss(dialog.lesson_key)
        if self.dialog is dialog:
            self.dialog = None
        self.panel.lifecycle.unregister_tool_window(dialog)
        dialog.deleteLater()

    def eventFilter(self, watched, event):
        if self._closed or not (self.config.require_annotation or self.config.require_settings):
            return False
        kind = event.type()
        starts = (QEvent.Type.MouseButtonPress, QEvent.Type.TabletPress, QEvent.Type.TouchBegin,
                  QEvent.Type.KeyPress, QEvent.Type.InputMethod)
        ongoing = (QEvent.Type.MouseMove, QEvent.Type.TabletMove, QEvent.Type.TouchUpdate)
        dual = getattr(self.panel, "dual_board_window", None)
        # QShortcut receives its own event as a QObject, not as its parent widget.
        receiver = watched.parent() if kind == QEvent.Type.Shortcut else watched
        in_dual = (dual is not None and not sip.isdeleted(dual)
                   and hasattr(receiver, "parentWidget")
                   and dual.owns_widget(receiver))
        if in_dual:
            starts += (QEvent.Type.MouseButtonDblClick, QEvent.Type.Wheel, QEvent.Type.Shortcut)
            # Controls may activate on release, even if their press predated the
            # break. Also suppress a stale touch/pen sequence until it ends.
            ongoing += (QEvent.Type.MouseButtonRelease, QEvent.Type.TabletRelease,
                        QEvent.Type.TouchEnd, QEvent.Type.TouchCancel, QEvent.Type.KeyRelease)
        if kind not in starts + ongoing:
            return False
        cv = getattr(self.panel, "canvas", None)
        action = None
        if in_dual:
            action = "annotation"
        elif watched is cv and not cv.is_roaming:
            action = "annotation"
        elif hasattr(watched, "parentWidget"):
            for name, candidate in (("settings", "settings_panel"), ("annotation", "text_panel"),
                                    ("annotation", "select_panel")):
                owner = getattr(self.panel, candidate, None)
                if owner is not None and (watched is owner or owner.isAncestorOf(watched)):
                    action = name
                    break
        if action is None or not self._required(action, self.state()):
            return False
        if in_dual:
            self._finish_dual_input(reset_controls=not self._annotation_was_locked)
        if kind in starts:
            self.authorize(action)
        # Consume the unlocking event; never replay a stale stroke/key after a dialog.
        return True

    def shutdown(self):
        self._closed = True
        if self.widget is not None:
            self.widget.cancel_capture()
        self.timer.stop()
        self._close_preflight()
        QApplication.instance().removeEventFilter(self._input_filter)
