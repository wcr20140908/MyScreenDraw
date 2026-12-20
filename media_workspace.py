# SPDX-License-Identifier: GPL-3.0-or-later
"""Camera controls only. Video and snapshots use the existing annotation canvas."""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QPushButton, QLabel

from i18n import tr
from media_sources import CameraSource


class DocumentCameraControls(QWidget):
    def __init__(self, owner, *, camera_factory=CameraSource):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.owner = owner
        self.camera = camera_factory(self)
        self.camera.frame_ready.connect(self._frame)
        self.camera.failed.connect(self._failed)
        self.setWindowTitle(tr('camera_entry'))
        self.setStyleSheet(owner.styleSheet())
        self.setPalette(owner.palette())
        layout = QVBoxLayout(self)
        self.devices = QComboBox()
        layout.addWidget(self.devices)
        row = QHBoxLayout()
        self.buttons = {}
        for key, callback in (('media_refresh', self.refresh_devices), ('media_live', self.toggle_live),
                              ('media_freeze', self.freeze)):
            button = QPushButton(tr(key))
            button.setMinimumHeight(36)
            button.clicked.connect(callback)
            self.buttons[key] = button
            row.addWidget(button)
        layout.addLayout(row)
        self.status = QLabel(tr('media_camera_hint'))
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.resize(460, 145)
        self._sync()

    @property
    def document(self):
        return self.owner._ensure_image_annotation()

    def _sync(self):
        live = self.document.live
        self.devices.setEnabled(not live)
        self.buttons['media_refresh'].setEnabled(not live)
        self.buttons['media_live'].setEnabled(live or self.devices.currentData() is not None)
        self.buttons['media_live'].setText(tr('media_stop' if live else 'media_live'))
        self.buttons['media_freeze'].setEnabled(live and self.document.frame is not None)

    def refresh_devices(self):
        if self.document.live:
            return
        self.devices.clear()
        for device, label in self.camera.devices():
            self.devices.addItem(label, device)
        if not self.devices.count():
            self.status.setText(tr('media_camera_unavailable'))
        self._sync()

    def toggle_live(self):
        if self.document.live:
            self.stop_live()
            return
        if not self.isVisible() or self.devices.currentData() is None:
            return
        if self.document.start_live() is False:
            self.status.setText(tr('ppt_ink_retry_needed'))
            self._sync()
            return
        self.status.setText(tr('media_camera_hint'))
        if not self.camera.start(self.devices.currentData()):
            self.stop_live()
        self._sync()

    def _frame(self, image):
        if self.document.live:
            self.document.show_frame(image)
            self._sync()

    def _failed(self, key):
        if not self.document.live:
            return
        self.stop_live()
        self.status.setText(tr('media_' + key))

    def stop_live(self):
        self.camera.stop()
        self.document.stop_live()
        self._sync()

    def freeze(self):
        if not self.document.live or self.document.frame is None:
            return False
        image = self.document.frame.copy()
        self.stop_live()
        return self.document.adopt(QPixmap.fromImage(image)) is not None

    def hideEvent(self, event):
        self.stop_live()
        super().hideEvent(event)

    def closeEvent(self, event):
        self.stop_live()
        super().closeEvent(event)
