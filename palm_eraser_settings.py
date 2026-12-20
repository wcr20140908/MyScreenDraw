# SPDX-License-Identifier: GPL-3.0-or-later
"""Palm preferences and a disposable trial surface, independent of user documents."""
import math
import time

from PyQt6.QtCore import QEvent, QLineF, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QInputDevice, QPainter, QPen
from PyQt6.QtWidgets import QComboBox, QGridLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from i18n import tr
from ink_stroke import event_time
from palm_eraser import PalmEraser, config_from_preferences, normalize_preferences
from palm_eraser_qt import touch_contacts
from wrapping_controls import WrappingButton, WrappingCheckBox


class PalmEraserPreview(QWidget):
    """Only generated sample segments live here; no main-canvas reference is kept."""

    status_changed = pyqtSignal(str)
    trial_started = pyqtSignal()
    trial_finished = pyqtSignal(str)  # 'palm', 'simulation', or '' if nothing was erased or the gesture was cancelled
    samples_restored = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, True)
        self.setAccessibleName(tr("palm_preview"))
        self.setAccessibleDescription(tr("palm_preview_hint"))
        self.setMinimumSize(120, 176)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(176)
        self.controller = PalmEraser()
        self._preferences = normalize_preferences(None)
        self.status_key = "palm_disabled"
        self._last_point = None
        self._cursor = None
        self._mouse_active = False
        self._touch_active = False
        self._contacts = ()
        self._pen_active = False
        self._trial = None
        self._theme = {}
        self.segments = []
        self.reset_samples()

    def _set_status(self, key):
        self.status_key = key
        self.status_changed.emit(tr(key))

    def set_preferences(self, value):
        value = normalize_preferences(value)
        if value == self._preferences:
            return
        self._preferences = value
        self.controller.configure(config_from_preferences(value))
        self._contacts = ()
        self._last_point = self._cursor = None
        self._mouse_active = False
        self._finish_trial(completed=False)
        self._set_status("palm_ready" if self.controller.config.enabled else "palm_disabled")
        self.update()

    def _start_trial(self, source):
        self._finish_trial(completed=False)
        self._trial = (source, len(self.segments))
        self.trial_started.emit()

    def _finish_trial(self, *, completed):
        trial, self._trial = self._trial, None
        if trial is not None:
            source, before = trial
            self.trial_finished.emit(source if completed and len(self.segments) < before else "")

    def reset_samples(self):
        self._cancel()
        # Normalized geometry survives resizing without touching the trial result.
        self.segments = []
        for group, rows in enumerate((3, 5, 9)):
            left, right = group / 3 + .035, (group + 1) / 3 - .035
            for row in range(rows):
                y = .26 + .64 * (row + .5) / rows
                previous = None
                for step in range(21):
                    x = left + (right - left) * step / 20
                    point = QPointF(x, y + .018 * math.sin(step * .9 + row))
                    if previous is not None:
                        self.segments.append(QLineF(previous, point))
                    previous = point
        self._set_status("palm_ready" if self.controller.config.enabled else "palm_disabled")
        self.update()

    def restore_samples(self):
        before = len(self.segments)
        self.reset_samples()
        if len(self.segments) > before:
            self.samples_restored.emit()

    def apply_theme(self, theme):
        self._theme = dict(theme)
        self.update()

    def _cancel(self, *, sequence_ended=False):
        self.controller.cancel(sequence_ended=sequence_ended)
        self._contacts = ()
        self._last_point = self._cursor = None
        self._mouse_active = False
        if sequence_ended:
            self._touch_active = False
        self._finish_trial(completed=False)
        self.update()

    def event(self, event):
        kind = event.type()
        if kind in (QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd):
            self._handle_touch(event)
            event.accept()
            return True
        if kind == QEvent.Type.TouchCancel:
            self._cancel(sequence_ended=True)
            self._set_status("palm_finished" if self.controller.config.enabled else "palm_disabled")
            event.accept()
            return True
        return super().event(event)

    def _handle_touch(self, event):
        contacts = touch_contacts(event)
        ending = event.type() == QEvent.Type.TouchEnd
        if contacts is not None and contacts and all(p.phase == "released" for p in contacts):
            ending = True
        self._contacts = (() if ending or not self.controller.config.enabled else
                          tuple(p for p in contacts or () if p.phase != 'released'))
        if event.type() == QEvent.Type.TouchBegin and not self._touch_active:
            self.controller.cancel(sequence_ended=True)
            self._touch_active = True
            self._mouse_active = False
            self._last_point = None
            self._finish_trial(completed=False)
        decision = self.controller.update(contacts, timestamp=event_time(event) or time.perf_counter(),
            drawing_allowed=True, roaming=False, pen_active=self._pen_active,
            writing_active=self._mouse_active, zoom=1.0)
        if decision.action == "candidate" and self._trial is None:
            self._start_trial("palm")
        if decision.action in ("begin", "move"):
            point = QPointF(*decision.position)
            if decision.action == "begin":
                self._last_point = None
                for sample in decision.lead_in:
                    self._erase_path(QPointF(*sample), decision.radius_document)
            self._erase_path(point, decision.radius_document)
        if decision.action == "end" or ending:
            self._last_point = self._cursor = None
        if not self.controller.config.enabled:
            self._set_status("palm_disabled")
        elif not ending:
            if decision.action == "candidate":
                self._set_status("palm_wait")
            elif decision.action in ("begin", "move") or (decision.consume_touch and self._cursor is not None):
                self._set_status("palm_erasing")
            elif self._pen_active or (contacts is not None and len(contacts) > 1):
                self._set_status("palm_conflict")
            elif contacts is None or any(p.ellipse_diameters is None or
                    min(p.ellipse_diameters) <= 0 for p in contacts):
                self._set_status("palm_missing_area")
            else:
                self._set_status("palm_small_contact")
        elif self.status_key in ("palm_erasing", "palm_wait"):
            self._set_status("palm_finished")
        if ending:
            self._touch_active = False
            # Even an untrusted end must drain the rejected sequence.
            self.controller.cancel(sequence_ended=True)
        self.update()
        if ending or decision.action == "end":
            self._finish_trial(completed=ending and decision.action == "end" and contacts is not None)

    @staticmethod
    def _real_mouse(event):
        # A touch-synthesized mouse must never bypass missing-area rejection.
        try:
            # Qt 6 exposes the originating pointingDevice; PyQt6 has no source().
            return event.pointingDevice().type() == QInputDevice.DeviceType.Mouse
        except (AttributeError, RuntimeError):
            return False

    def mousePressEvent(self, event):
        if (event.button() != Qt.MouseButton.LeftButton or not self._real_mouse(event)
                or self._touch_active or self._pen_active):
            event.accept()
            return
        if not self.controller.config.enabled:
            self._set_status("palm_disabled")
            event.accept()
            return
        self.controller.cancel()
        self._last_point = None
        self._mouse_active = True
        self._start_trial("simulation")
        self._erase_path(event.position(), self.controller.config.min_long_axis / 2)
        self._set_status("palm_simulation")
        event.accept()

    def mouseMoveEvent(self, event):
        if (self._mouse_active and self._real_mouse(event)
                and event.buttons() & Qt.MouseButton.LeftButton):
            self._erase_path(event.position(), self.controller.config.min_long_axis / 2)
        event.accept()

    def mouseReleaseEvent(self, event):
        completed = self._mouse_active and event.button() == Qt.MouseButton.LeftButton
        if self._real_mouse(event) and completed:
            self._mouse_active = False
            self._last_point = self._cursor = None
            self.update()
            self._finish_trial(completed=True)
        event.accept()

    def tabletEvent(self, event):
        if event.type() == QEvent.Type.TabletPress:
            self._pen_active = True
            self._cancel()
            self._set_status("palm_conflict" if self.controller.config.enabled else "palm_disabled")
        elif event.type() == QEvent.Type.TabletRelease:
            self._pen_active = False
        event.accept()

    def hideEvent(self, event):
        self._cancel(sequence_ended=True)
        self._pen_active = False
        super().hideEvent(event)

    def resizeEvent(self, event):
        self._cancel()
        super().resizeEvent(event)

    @staticmethod
    def _distance(point, line):
        dx, dy = line.dx(), line.dy()
        length = dx * dx + dy * dy
        ratio = 0.0 if length == 0 else max(0.0, min(1.0,
            ((point.x() - line.x1()) * dx + (point.y() - line.y1()) * dy) / length))
        return math.hypot(point.x() - line.x1() - ratio * dx,
                          point.y() - line.y1() - ratio * dy)

    def _scaled_line(self, line):
        return QLineF(line.x1() * self.width(), line.y1() * self.height(),
                      line.x2() * self.width(), line.y2() * self.height())

    def _erase_path(self, point, radius):
        start = self._last_point if self._last_point is not None else point
        distance = math.hypot(point.x() - start.x(), point.y() - start.y())
        steps = max(1, math.ceil(distance / max(2.0, radius * .5)))
        for step in range(1, steps + 1):
            sample = start + (point - start) * (step / steps)
            self.segments = [line for line in self.segments
                             if self._distance(sample, self._scaled_line(line)) > radius + 1]
        self._last_point = QPointF(point)
        self._cursor = (QPointF(point), radius)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        background = QColor(self._theme.get("input_bg", self._theme.get("panel", self._theme.get("panel_bg", "#f6f8fc"))))
        text = QColor(self._theme.get("text", "#24364d"))
        accent = QColor(self._theme.get("accent", "#307ac6"))
        painter.setBrush(background)
        painter.setPen(QPen(QColor(self._theme.get("border", "#bdc9d8")), 1))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 8, 8)
        painter.setPen(text)
        for index, key in enumerate(("palm_sparse", "palm_medium", "palm_dense")):
            painter.drawText(QRectF(index * self.width() / 3, 6, self.width() / 3, 28),
                             Qt.AlignmentFlag.AlignCenter, tr(key))
        painter.setPen(QPen(accent, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for line in self.segments:
            painter.drawLine(self._scaled_line(line))
        # The trial shows the raw sensor patches separately from the circular
        # eraser. A cross marks a point with no reported area, not a guessed size.
        painter.setPen(QPen(text, 1.3, Qt.PenStyle.DashLine))
        for contact in self._contacts:
            x, y = contact.position
            if not math.isfinite(x) or not math.isfinite(y):
                continue
            w, h = contact.ellipse_diameters or (0., 0.)
            if 0 < w <= self.controller.config.max_contact_axis and 0 < h <= self.controller.config.max_contact_axis:
                painter.drawEllipse(QPointF(x, y), w/2, h/2)
            else:
                painter.drawLine(QLineF(x-5, y, x+5, y))
                painter.drawLine(QLineF(x, y-5, x, y+5))
        if self._cursor is not None:
            point, radius = self._cursor
            fill = QColor(accent)
            fill.setAlpha(24)
            painter.setBrush(fill)
            painter.setPen(QPen(accent, 1.5))
            painter.drawEllipse(point, radius, radius)


class PalmEraserSettings(QWidget):
    changed = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.enabled_checkbox = WrappingCheckBox(tr("palm_enabled"))
        self.enabled_checkbox.setAccessibleName(tr("palm_enabled"))
        layout.addWidget(self.enabled_checkbox)
        layout.addWidget(self._hint("palm_hint"))
        choices = QGridLayout()
        choices.setContentsMargins(0, 0, 0, 0)
        choices.setHorizontalSpacing(10)
        self.area_combo = QComboBox()
        self.sensitivity_combo = QComboBox()
        for column, name, combo, values in (
                (0, "palm_area", self.area_combo, ("small", "medium", "large")),
                (1, "palm_sensitivity", self.sensitivity_combo, ("low", "medium", "high"))):
            label = QLabel(tr(name))
            label.setWordWrap(True)
            label.setBuddy(combo)
            combo.setAccessibleName(tr(name))
            combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            combo.setMinimumContentsLength(1)
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            for value in values:
                combo.addItem(tr(name + "_" + value), value)
            # Stacked fields keep long translated labels within narrow drawers.
            choices.addWidget(label, column * 2, 0)
            choices.addWidget(combo, column * 2 + 1, 0)
        choices.setColumnStretch(0, 1)
        layout.addLayout(choices)
        layout.addWidget(self._hint("palm_area_hint"))
        layout.addWidget(self._hint("palm_sensitivity_hint"))
        preview_label = QLabel(tr("palm_preview"))
        preview_label.setWordWrap(True)
        layout.addWidget(preview_label)
        layout.addWidget(self._hint("palm_preview_hint"))
        self.preview = PalmEraserPreview(self)
        layout.addWidget(self.preview)
        self.status_label = self._hint("palm_disabled")
        self.status_label.setAccessibleName(tr("palm_preview"))
        layout.addWidget(self.status_label)
        self.preview.status_changed.connect(self.status_label.setText)
        self.restore_button = WrappingButton(tr("palm_restore"))
        self.restore_button.setAccessibleName(tr("palm_restore"))
        self.restore_button.clicked.connect(self.preview.restore_samples)
        layout.addWidget(self.restore_button)
        self.set_preferences(None)
        self.enabled_checkbox.toggled.connect(self._changed)
        self.area_combo.currentIndexChanged.connect(self._changed)
        self.sensitivity_combo.currentIndexChanged.connect(self._changed)

    @staticmethod
    def _hint(key):
        label = QLabel(tr(key))
        label.setObjectName("SettingsHint")
        label.setWordWrap(True)
        label.setMinimumWidth(0)
        return label

    def preferences(self):
        return normalize_preferences({"enabled": self.enabled_checkbox.isChecked(),
            "area": self.area_combo.currentData(), "sensitivity": self.sensitivity_combo.currentData()})

    def set_preferences(self, value):
        value = normalize_preferences(value)
        controls = (self.enabled_checkbox, self.area_combo, self.sensitivity_combo)
        previous = [control.blockSignals(True) for control in controls]
        try:
            self.enabled_checkbox.setChecked(value["enabled"])
            self.area_combo.setCurrentIndex(self.area_combo.findData(value["area"]))
            self.sensitivity_combo.setCurrentIndex(self.sensitivity_combo.findData(value["sensitivity"]))
            self.preview.set_preferences(value)
        finally:
            for control, blocked in zip(controls, previous):
                control.blockSignals(blocked)

    def _changed(self, *_):
        value = self.preferences()
        self.preview.set_preferences(value)
        self.changed.emit(value)

    def apply_theme(self, theme):
        self.preview.apply_theme(theme)
