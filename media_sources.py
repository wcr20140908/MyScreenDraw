# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit video-only camera capture with a bounded latest-frame mailbox."""
from threading import Lock
from time import monotonic

from PyQt6.QtCore import QObject, QSize, Qt, QTimer, pyqtSignal


MAX_PIXELS = 8_000_000


def bounded_size(size, side=8192, pixels=MAX_PIXELS):
    if not size.isValid() or size.isEmpty():
        raise ValueError('invalid_image')
    factor = min(1., side / max(size.width(), size.height()), (pixels / (size.width() * size.height())) ** .5)
    return QSize(max(1, int(size.width() * factor)), max(1, int(size.height() * factor)))


class CameraSource(QObject):
    frame_ready = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.camera = self.session = self.sink = None
        self.lock = Lock()
        self.pending = None
        self.generation = 0
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self._display_latest)

    STALL_SECONDS = 8

    def devices(self):
        try:
            from PyQt6.QtMultimedia import QMediaDevices
            return [(bytes(d.id()), d.description()) for d in QMediaDevices.videoInputs()]
        except (ImportError, RuntimeError, OSError):
            return []

    def start(self, device_id):
        self.stop()
        ticket = self.generation
        try:
            from PyQt6.QtMultimedia import QCamera, QMediaCaptureSession, QMediaDevices, QVideoFrame, QVideoSink
            device = next((d for d in QMediaDevices.videoInputs() if bytes(d.id()) == device_id), None)
            if device is None:
                raise ValueError('device_disconnected')
            self.camera = QCamera(device, self)
            self.session = QMediaCaptureSession(self)
            self.sink = QVideoSink(self)
            self.session.setCamera(self.camera)
            self.session.setVideoSink(self.sink)
            # The backend may send frames from another thread. Never queue all
            # of them to Qt's GUI event loop or accept one from a retired sink.
            def receive(frame):
                with self.lock:
                    if ticket == self.generation:
                        self.pending = QVideoFrame(frame)
            self.sink.videoFrameChanged.connect(receive, Qt.ConnectionType.DirectConnection)
            self.camera.errorOccurred.connect(lambda *_: self._error(ticket))
            self.last_frame_at = monotonic()
            self.camera.start()
        except (ImportError, OSError, RuntimeError, ValueError):
            self._error(ticket)
            return False
        if ticket != self.generation:
            return False
        self.timer.start()
        return True

    def _display_latest(self):
        if self.camera is None:
            return
        ticket = self.generation
        with self.lock:
            frame, self.pending = self.pending, None
        try:
            image = frame.toImage() if frame is not None and frame.isValid() else None
            if image is not None and not image.isNull():
                size = bounded_size(image.size())
                if size != image.size():
                    image = image.scaled(size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                if not image.isNull():
                    self.last_frame_at = monotonic()
                    self.frame_ready.emit(image)
                    return
            if monotonic() - self.last_frame_at >= self.STALL_SECONDS:
                self._error(ticket, 'camera_stalled')
        except (ValueError, RuntimeError, OverflowError):
            self._error(ticket)

    def _error(self, ticket, key='camera_unavailable'):
        if ticket == self.generation:
            self.stop()
            self.failed.emit(key)

    def stop(self):
        with self.lock:
            self.generation += 1
            self.pending = None
        self.timer.stop()
        camera, sink, session = self.camera, self.sink, self.session
        self.camera = self.session = self.sink = None
        if camera is not None:
            camera.stop()
        if session is not None:
            session.setCamera(None)
            session.setVideoSink(None)
        for obj in (camera, sink, session):
            if obj is not None:
                obj.deleteLater()
