# SPDX-License-Identifier: GPL-3.0-or-later
"""In-memory persistence results and a non-modal, non-focus-stealing warning."""
from PyQt6.QtCore import QObject, pyqtSignal, Qt, QTimer
from PyQt6.QtWidgets import QLabel
from diagnostic_privacy import error_metadata
from app_lifecycle import LifecycleState


class PersistenceHealth(QObject):
    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.failures = {}

    @property
    def healthy(self):
        return not self.failures

    def failure(self, component, exc):
        error = error_metadata(exc)
        if self.failures.get(component) != error:
            self.failures[component] = error
            self.changed.emit()

    def success(self, component):
        if component in self.failures:
            del self.failures[component]
            self.changed.emit()


class HealthBanner(QLabel):
    def __init__(self, panel, health, translate, translate_format):
        super().__init__(panel, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.panel, self.health = panel, health
        self.tr, self.trf = translate, translate_format
        self.setObjectName("PersistenceHealthBanner")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setWordWrap(True)
        self.setMaximumWidth(460)
        self._recovered = QTimer(self)
        self._recovered.setSingleShot(True)
        self._recovered.timeout.connect(self.hide)
        health.changed.connect(self.refresh)

    def summary(self):
        if self.health.healthy:
            return self.tr("data_health_ok")
        components = " / ".join(self.tr("health_"+key) for key in self.health.failures)
        return self.trf("data_health_failed", components=components)

    def refresh(self):
        self._recovered.stop()
        self.setText(self.summary())
        color = "#216b3d" if self.health.healthy else "#8c2e18"
        self.setStyleSheet(f"background:{color}; color:white; border:2px solid white; padding:10px; font-size:14px;")
        status = getattr(self.panel, "data_health_label", None)
        if status is not None:
            status.setText(self.summary())
            status.setAccessibleName(self.summary())
        lifecycle = getattr(self.panel, "lifecycle", None)
        if lifecycle is not None and lifecycle.state in (LifecycleState.HIDDEN, LifecycleState.QUITTING):
            self.hide()
            return
        anchor = getattr(self.panel, "logo_window", None) or self.panel
        self.adjustSize()
        area = anchor.screen().availableGeometry()
        self.move(max(area.left(), min(anchor.x(), area.right()-self.width()+1)),
                  max(area.top(), min(anchor.y()+anchor.height()+8, area.bottom()-self.height()+1)))
        self.show()  # WA_ShowWithoutActivating; never a modal dialog or activateWindow.
        if lifecycle is not None:
            self.panel.raise_floating(self)
        if self.health.healthy:
            self._recovered.start(4000)
