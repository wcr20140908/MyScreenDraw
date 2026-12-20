# SPDX-License-Identifier: GPL-3.0-or-later
"""Background-only toolbar materials with bounded, context-specific sources.

The layer never changes a parent's opacity or paints its children. Desktop
sampling reads only the toolbar region after Windows confirms capture exclusion.
Whiteboard sampling renders the app's own canvas. No desktop images are saved,
sent, or taken in offscreen tests.
"""
from __future__ import annotations

import logging
import math
import os
import sys
from threading import Event
from time import monotonic
from weakref import ref

from PyQt6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRegion
from PyQt6.QtWidgets import (QApplication, QComboBox, QGraphicsBlurEffect, QGraphicsPixmapItem,
                            QGraphicsScene, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget)

from i18n import tr
from ui_icons import make_ui_icon
from liquid_glass import GlassMotion, REST_POSE, paint_glints, refract_backdrop

MATERIALS = ("frost", "mica", "liquid")
LOGGER = logging.getLogger(__name__)


def prepare_material_window(window):
    """Use DWM redirection, not UpdateLayeredWindow, for capture exclusion.

    On Windows 10 19045, WDA_EXCLUDEFROMCAPTURE fails with error 8 for Qt's
    per-pixel layered windows. Set this BEFORE creating the native handle.
    Background transparency is composed from the captured pixels, never by
    reducing the entire native window opacity.
    """
    window.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground,
                        not (sys.platform == "win32" and QApplication.platformName() == "windows"))
    window.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
    window.setAutoFillBackground(False)


def blur_backdrop(image, size, radius=14.):
    """Blur actual pixels with Qt's blur kernel; resizing alone aliases thin lines."""
    scaled = image.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    scaled.setDevicePixelRatio(1.)
    padding = math.ceil(radius*2)
    padded = QImage(size.width()+padding*2, size.height()+padding*2, QImage.Format.Format_ARGB32_Premultiplied)
    padded.fill(Qt.GlobalColor.transparent)
    p = QPainter(padded)
    p.drawImage(padding, padding, scaled)
    # Extend edge pixels so the blur kernel doesn't darken the edges.
    p.drawImage(QRectF(0, padding, padding, size.height()), scaled, QRectF(0, 0, 1, size.height()))
    p.drawImage(QRectF(padding+size.width(), padding, padding, size.height()), scaled,
                QRectF(size.width()-1, 0, 1, size.height()))
    p.drawImage(QRectF(padding, 0, size.width(), padding), scaled, QRectF(0, 0, size.width(), 1))
    p.drawImage(QRectF(padding, padding+size.height(), size.width(), padding), scaled,
                QRectF(0, size.height()-1, size.width(), 1))
    for x, sx in ((0,0),(padding+size.width(),size.width()-1)):
        for y, sy in ((0,0),(padding+size.height(),size.height()-1)):
            p.fillRect(x,y,padding,padding,scaled.pixelColor(sx,sy))
    p.end()
    scene = QGraphicsScene()
    item = QGraphicsPixmapItem(QPixmap.fromImage(padded))
    effect = QGraphicsBlurEffect()
    effect.setBlurRadius(radius)
    effect.setBlurHints(QGraphicsBlurEffect.BlurHint.QualityHint)
    item.setGraphicsEffect(effect)
    scene.addItem(item)
    output = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
    output.fill(Qt.GlobalColor.transparent)
    p = QPainter(output)
    scene.render(p, QRectF(output.rect()), QRectF(padding,padding,size.width(),size.height()))
    p.end()
    # Qt's recursive blur can leave alpha at 252 even on extended opaque pixels.
    # These are replacement background pixels; no sharp source may leak through.
    return output.convertToFormat(QImage.Format.Format_RGB32)


def normalize_material(value):
    return value if isinstance(value, str) and value in MATERIALS else "frost"


def effective_material(value, context):
    value = normalize_material(value)
    return "frost" if value == "liquid" and context not in ("ppt", "annotation") else value


class NativeBackdrop:
    """Windows capture exclusion must succeed before a screen read is allowed."""

    CAPTURE_TIMEOUT = 1.5

    def __init__(self, window):
        self.window = window
        self.handle = None
        self.previous_affinity = 0
        self.allowed = False
        self.changed_affinity = False
        self.failure_reason = ""
        self._wallpaper_key = None
        self._wallpaper = QImage()
        self._capture_future = None
        self._capture_size = None
        self._capture_cancelled = None
        self._capture_signature = None
        self._capture_started = None

    def enable(self):
        if sys.platform != "win32" or QApplication.platformName() != "windows":
            self.failure_reason = "native-platform-unavailable"
            return False
        import ctypes
        from ctypes import wintypes
        hwnd = int(self.window.winId())
        if self.handle == hwnd and self.allowed:
            return True
        self.release()
        if sys.getwindowsversion().build < 19041:
            self.failure_reason = "capture-exclusion-unsupported"
            return False
        api = ctypes.WinDLL("user32", use_last_error=True)
        api.GetWindowDisplayAffinity.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        api.GetWindowDisplayAffinity.restype = wintypes.BOOL
        api.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
        api.SetWindowDisplayAffinity.restype = wintypes.BOOL
        old = wintypes.DWORD()
        if not api.GetWindowDisplayAffinity(hwnd, ctypes.byref(old)):
            self.failure_reason = f"get-affinity:{ctypes.get_last_error()}"
            return False
        self.handle, self.previous_affinity = hwnd, old.value
        if not api.SetWindowDisplayAffinity(hwnd, 0x11):  # WDA_EXCLUDEFROMCAPTURE
            self.allowed = False
            self.failure_reason = f"set-affinity:{ctypes.get_last_error()}"
            return False
        self.changed_affinity = True
        value = wintypes.DWORD()
        self.allowed = bool(api.GetWindowDisplayAffinity(hwnd, ctypes.byref(value)) and value.value == 0x11)
        self.failure_reason = "" if self.allowed else "capture-exclusion-unconfirmed"
        return self.allowed

    def _cancel_capture(self):
        if self._capture_cancelled is not None:
            self._capture_cancelled.set()
            self._capture_cancelled = None
        if self._capture_future is not None:
            self._capture_future.cancel()
            self._capture_future = None
        self._capture_size = None
        self._capture_signature = None
        self._capture_started = None

    def release(self):
        self._cancel_capture()
        if self.handle is not None and self.changed_affinity:
            import ctypes
            from ctypes import wintypes
            api = ctypes.WinDLL("user32", use_last_error=True)
            api.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
            api.SetWindowDisplayAffinity.restype = wintypes.BOOL
            api.SetWindowDisplayAffinity(self.handle, self.previous_affinity)
        self.handle, self.allowed, self.changed_affinity = None, False, False

    def capture(self, on_ready=None):
        if not self.enable():
            return QImage()
        window = self.window
        signature = self.surface_signature()
        if signature is None or not window.isVisible():
            return QImage()
        size = (window.width(), window.height())
        # Position alone is allowed to lag a frame during a continuous drag.
        # Size, monitor and DPI changes invalidate old pixels immediately.
        if self._capture_future is not None and signature != self._capture_signature:
            self._cancel_capture()
        if self._capture_future is not None:
            if monotonic() - self._capture_started >= self.CAPTURE_TIMEOUT:
                self._cancel_capture()
                self.failure_reason = 'capture-timeout'
                return QImage()
            if not self._capture_future.done():
                return None
            future, self._capture_future = self._capture_future, None
            try:
                image = future.result()
            except Exception:
                self.failure_reason = "capture-worker-failed"
                return QImage()
            if size == self._capture_size:
                self.failure_reason = "empty-frame" if image.isNull() else ""
                return image
        from native_material_capture import submit_capture
        self._capture_size = size
        self._capture_signature = signature
        self._capture_started = monotonic()
        self._capture_cancelled = Event()
        self._capture_future = submit_capture(self.handle, *size, self._capture_cancelled)
        if on_ready is not None:
            self._capture_future.add_done_callback(on_ready)
        return None

    def surface_signature(self):
        """Identify the native surface without sampling pixels or creating a handle."""
        window = self.window
        screen = window.screen()
        if screen is None:
            return None
        geometry = screen.geometry()
        return (self.handle, window.width(), window.height(), window.devicePixelRatioF(), screen.name(),
                geometry.x(), geometry.y(), geometry.width(), geometry.height())

    def wallpaper(self):
        """Mica borrows broad wallpaper colours, without capturing other apps."""
        if sys.platform != "win32" or QApplication.platformName() != "windows":
            return QImage()
        import ctypes
        from ctypes import wintypes
        api = ctypes.WinDLL("user32", use_last_error=True)
        api.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, wintypes.LPVOID, wintypes.UINT]
        api.SystemParametersInfoW.restype = wintypes.BOOL
        path = ctypes.create_unicode_buffer(32768)
        if not api.SystemParametersInfoW(0x0073, len(path), path, 0):  # SPI_GETDESKWALLPAPER
            return QImage()
        try:
            key = (path.value, os.stat(path.value).st_mtime_ns)
        except OSError:
            return QImage()
        if key != self._wallpaper_key:
            self._wallpaper_key = key
            self._wallpaper = QImage(path.value).scaled(64, 64, Qt.AspectRatioMode.IgnoreAspectRatio,
                                                       Qt.TransformationMode.SmoothTransformation)
        return self._wallpaper


_LINEAR_CHANNELS = tuple(v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
                         for v in (n / 255 for n in range(256)))


def _luminance(rgb):
    return sum(weight * _LINEAR_CHANNELS[channel] for weight, channel in
               zip((.2126, .7152, .0722), rgb))


def _contrast_tint_alpha(image, text, tint):
    ink = _luminance(text.getRgb()[:3])
    fill = tint.getRgb()[:3]
    darker = _luminance(fill) < ink
    # Preserve the 7:1 text target after rounding, up to the theme's own contrast.
    background = _luminance(fill)
    available = (max(ink, background) + .05) / (min(ink, background) + .05)
    ratio = min(7.3, available)
    limit = (ink + .05) / ratio - .05 if darker else (ink + .05) * ratio - .05
    readable = (lambda value: value <= limit) if darker else (lambda value: value >= limit)

    # Only sample opaque material pixels; the rounded corners are not controls.
    sample = image.scaled(min(16, image.width()), min(64, image.height()))
    pixels = [sample.pixel(x, y) for y in range(sample.height()) for x in range(sample.width())]
    pixels = [value for value in pixels if value >> 24 == 255]
    if not pixels:
        return 0
    extreme = max if darker else min
    worst = tuple(extreme((value >> shift) & 255 for value in pixels) for shift in (16, 8, 0))
    if readable(_luminance(worst)):
        return 0
    low, high = 1, 255
    while low < high:
        alpha = (low + high) // 2
        blended = tuple(round((a * (255 - alpha) + b * alpha) / 255)
                        for a, b in zip(worst, fill))
        if readable(_luminance(blended)):
            high = alpha
        else:
            low = alpha + 1
    return low


def paint_material(painter, rect, *, kind, color, accent, alpha, radius, backdrop=None,
                   blurred_backdrop=None, refracted_backdrop=None, pose=REST_POSE, text_color=None):
    """Opacity controls tint density, never leaks sharp pixels through the blur."""
    if rect.isEmpty():
        return
    dpr = painter.device().devicePixelRatioF()
    size = rect.size().toSize()
    image = QImage(QSize(math.ceil(size.width()*dpr), math.ceil(size.height()*dpr)),
                   QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(dpr)
    image.fill(Qt.GlobalColor.transparent)
    surface = QPainter(image)
    surface.setRenderHint(QPainter.RenderHint.Antialiasing)
    surface.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    local = QRectF(0, 0, size.width(), size.height())
    path = QPainterPath()
    path.addRoundedRect(local.adjusted(.5, .5, -.5, -.5), radius, radius)
    surface.setClipPath(path)
    has_image = backdrop is not None and not backdrop.isNull()
    base = QColor(color)
    if has_image:
        if kind == "liquid":
            lens = refracted_backdrop
            if lens is None:
                softened = (blurred_backdrop if blurred_backdrop is not None else
                            blur_backdrop(backdrop, size, 4.))
                lens = refract_backdrop(softened, radius, pose.pressure)
            surface.drawImage(local, lens)
        else:
            blurred = (blurred_backdrop if blurred_backdrop is not None else
                       blur_backdrop(backdrop, size, 32. if kind == "mica" else 14.))
            surface.drawImage(local, blurred)
        base.setAlpha(round({"liquid": 38, "frost": 130, "mica": 188}[kind] * alpha))
    else:
        # No valid backdrop means the material is unavailable, not a pretend blur.
        base.setAlpha(255)
    surface.fillPath(path, base)
    gradient = QLinearGradient(local.topLeft(), local.bottomRight())
    if kind == "frost" and text_color is not None and text_color.lightness() > 127:
        # A white highlight washes out dark boards once bright backgrounds
        # are capped for text contrast. Shade the dark theme instead.
        gradient.setColorAt(0, QColor(0, 0, 0, 24))
    else:
        gradient.setColorAt(0, QColor(255, 255, 255, 12 if kind == "liquid" else 68 if kind == "mica" else 38))
    gradient.setColorAt(.45, QColor(accent.red(), accent.green(), accent.blue(), 35 if kind == "mica" else 4 if kind == "liquid" else 8))
    gradient.setColorAt(1, QColor(0, 0, 0, 8 if kind == "liquid" else 24))
    surface.fillPath(path, gradient)
    if kind in ("frost", "mica"):
        # Deterministic fine grain, with a strict cost bound on a tall toolbar.
        surface.setPen(QPen(QColor(0, 0, 0, 9), 1.))
        for y in range(3, min(int(local.height()), 1600), 5):
            for x in range(3+(y*7)%5, min(int(local.width()), 1600), 7):
                surface.drawPoint(QPoint(x, y))
    if kind == "liquid":
        paint_glints(surface, local, radius, pose)
    # Draw exactly one rounded outline in the material layer. The transparent
    # host frame must not add a second rasterized border on top of it.
    outline = QColor(255, 255, 255, 55)
    surface.setPen(QPen(outline, 1.))
    surface.setBrush(Qt.BrushStyle.NoBrush)
    surface.drawPath(path)
    surface.end()
    if has_image and text_color is not None and text_color.isValid():
        protection = _contrast_tint_alpha(image, text_color, color)
        if protection:
            surface.begin(image)
            surface.setRenderHint(QPainter.RenderHint.Antialiasing)
            tint = QColor(color)
            tint.setAlpha(protection)
            surface.fillPath(path, tint)
            surface.end()
    painter.save()
    painter.drawImage(rect.topLeft(), image)
    painter.restore()


class _MaterialInput(QObject):
    """Observe child controls without consuming input or changing their hitboxes."""

    def __init__(self, layer):
        super().__init__(layer)
        self.layer, self.enabled = layer, False

    def enable(self, enabled):
        if self.enabled == enabled:
            return
        self.enabled = enabled
        app = QApplication.instance()
        if enabled:
            app.installEventFilter(self)
        else:
            app.removeEventFilter(self)

    def eventFilter(self, watched, event):
        kind = event.type()
        presses = (QEvent.Type.MouseButtonPress, QEvent.Type.TabletPress, QEvent.Type.TouchBegin)
        moves = (QEvent.Type.MouseMove, QEvent.Type.TabletMove, QEvent.Type.TouchUpdate)
        releases = (QEvent.Type.MouseButtonRelease, QEvent.Type.TabletRelease,
                    QEvent.Type.TouchEnd, QEvent.Type.TouchCancel)
        if kind not in (*presses, *moves, *releases, QEvent.Type.WindowDeactivate, QEvent.Type.UngrabMouse):
            return False
        layer = self.layer
        parent = layer.parentWidget()
        owns = (isinstance(watched, QWidget) and watched.window() is parent.window()
                and (watched is parent or parent.isAncestorOf(watched)))
        if kind == QEvent.Type.WindowDeactivate:
            if watched is parent.window():
                layer._stop_motion()
                layer._request_update()
        elif kind == QEvent.Type.UngrabMouse:
            if owns and layer.motion.down:
                layer.motion.point(.25, .15, monotonic(), down=False)
                layer._wake_motion()
        elif kind in releases:
            # Qt routes a gesture's release back to its pressed widget (mouse
            # grab / touch ownership), including a release outside its bounds.
            # A release delivered to the other PPT bar must not cancel this one.
            left_release = kind != QEvent.Type.MouseButtonRelease or event.button() == Qt.MouseButton.LeftButton
            if owns and left_release and layer.motion.down:
                layer.motion.point(.25, .15, monotonic(), down=False)
                layer._wake_motion()
        elif owns and layer.live:
            if kind == QEvent.Type.MouseButtonPress and event.button() != Qt.MouseButton.LeftButton:
                return False
            points = event.points() if kind in (QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate) else None
            if points is not None and not points:
                return False
            position = points[0].position() if points is not None else event.position()
            point = watched.mapTo(parent, position.toPoint())
            layer.motion.point(point.x()/max(1, parent.width()), point.y()/max(1, parent.height()),
                               monotonic(), down=True if kind in presses else None)
            layer._wake_motion()
        return False


class MaterialLayer(QWidget):
    """Child behind controls; whiteboard samples only its own canvas."""

    status_changed = pyqtSignal()
    _native_frame_ready = pyqtSignal(object)

    def __init__(self, parent, *, provider=None):
        super().__init__(parent)
        self.setObjectName("ToolbarMaterialLayer")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.kind, self.context, self.alpha, self.radius = "frost", "whiteboard", 1., 12
        self.color, self.accent = QColor("#353b48"), QColor("#60a5fa")
        self.text_color = QColor()
        self.backdrop = QImage()
        self._backdrop_signature = None
        self.draw_on_parent = False
        self.live, self._failed = False, False
        self.native = NativeBackdrop(parent.window())
        self.destroyed.connect(self.native.release)
        self._capture_moved = False
        self._native_frame_ready.connect(self._receive_native_frame, Qt.ConnectionType.QueuedConnection)
        layer_ref = ref(self)

        def notify_native_frame(future):
            layer = layer_ref()
            if layer is not None:
                try:
                    layer._native_frame_ready.emit(future)
                except RuntimeError:
                    pass  # The native QWidget may have been destroyed while capture was running.

        self._notify_native_frame = notify_native_frame
        self.provider = provider
        self.canvas_source = None
        self._canvas_dirty = True
        self._canvas_key = None
        self._canvas_frame = QImage()
        self._mask_key = None
        self._blur_key = None
        self._blurred = QImage()
        self._lens_key, self._refracted = None, QImage()
        self._render_key = None
        self._rendered = QImage()
        self.motion = GlassMotion()
        self.motion_timer = QTimer(self)
        self.motion_timer.setInterval(16)
        self.motion_timer.timeout.connect(self._animate)
        self._input = _MaterialInput(self)
        self.status = "idle"
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(80)  # 12.5 FPS, only the toolbar region
        self.timer.timeout.connect(self.refresh)
        parent.installEventFilter(self)
        self.setGeometry(parent.rect())
        self.lower()

    @property
    def effective_kind(self):
        value = effective_material(self.kind, self.context)
        return "unavailable" if self._failed else value

    def _clear_backdrop(self):
        self._stop_motion()
        self.backdrop, self.live = QImage(), False
        self._backdrop_signature = None
        self._capture_moved = False
        self._blur_key, self._blurred = None, QImage()
        self._lens_key, self._refracted = None, QImage()
        self._render_key, self._rendered = None, QImage()

    def _request_update(self):
        self.update()
        if self.draw_on_parent:
            self.parentWidget().update()

    def _stop_motion(self):
        self.motion_timer.stop()
        self.motion.reset()

    def _wake_motion(self):
        # Restarting the timer for each high-frequency pointer event would keep
        # postponing the first frame until the user stopped dragging.
        if not self.motion_timer.isActive():
            self.motion_timer.start()

    def _animate(self):
        if not self.isVisible() or self.effective_kind != 'liquid' or not self.live:
            self._stop_motion()
            return
        before = self.motion.pose
        if not self.motion.step(monotonic()):
            self.motion_timer.stop()
        if self.motion.pose != before:
            self._request_update()

    def _discard_stale_backdrop(self):
        if (self._backdrop_signature is not None
                and self._backdrop_signature != self.native.surface_signature()):
            self._clear_backdrop()

    def configure(self, *, kind="frost", context="whiteboard", alpha=1., radius=12, theme=None):
        fingerprint = (kind, context, alpha, radius, tuple(sorted((theme or {}).items())))
        if fingerprint == getattr(self, "_fingerprint", None):
            return
        self._fingerprint = fingerprint
        key = (normalize_material(kind), context)
        if key != (self.kind, self.context):
            self._failed = False
            self._clear_backdrop()
            self.native.release()
            self._set_status("idle")
        self.kind, self.context = key
        self.alpha = max(.0, min(1., float(alpha)))
        self.radius = max(0, int(radius))
        theme = theme or {}
        self.color = QColor(theme.get("frame", "#353b48"))
        self.accent = QColor(theme.get("accent", "#60a5fa"))
        self.text_color = QColor(theme.get("text", ""))
        self._sync_timer()
        self._update_window_mask()
        self.update()
        if self.draw_on_parent:
            self.parentWidget().update()

    def _sync_timer(self):
        local_board = self.context == "whiteboard" and self.canvas_source is not None
        wanted = (self.isVisible() and not self._failed and
                  (self.kind == "mica" or local_board or self.context in ("annotation", "ppt", "mouse")))
        kind = self.effective_kind
        if kind == "liquid" and self.native._capture_future is not None:
            elapsed = monotonic() - self.native._capture_started
            interval = max(1, math.ceil((self.native.CAPTURE_TIMEOUT - elapsed)*1000))
        else:
            interval = 2000 if kind == "mica" else 40 if kind == "liquid" else 120
        if self.timer.interval() != interval:
            self.timer.setInterval(interval)
        if wanted and not self.timer.isActive():
            # No sampling until the next event-loop tick, after the window exists.
            self.timer.start()
        elif not wanted:
            self.timer.stop()
            self._clear_backdrop()
            self.native.release()
        interactive = wanted and self.effective_kind == 'liquid'
        self._input.enable(interactive)
        if not interactive:
            self._stop_motion()

    def _update_window_mask(self):
        window = self.parentWidget()
        if (not window.isWindow() or sys.platform != "win32" or QApplication.platformName() != "windows"
                or window.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)):
            return
        key = (window.width(), window.height(), self.radius)
        if key == self._mask_key:
            return
        self._mask_key = key
        path = QPainterPath()
        path.addRoundedRect(QRectF(window.rect()), self.radius, self.radius)
        window.setMask(QRegion(path.toFillPolygon().toPolygon()))

    def set_canvas_source(self, canvas):
        if self.canvas_source is canvas:
            return
        if self.canvas_source is not None:
            self.canvas_source.removeEventFilter(self)
        self.canvas_source = canvas
        if canvas is not None:
            canvas.installEventFilter(self)
        self._canvas_dirty = True
        self._canvas_key, self._canvas_frame = None, QImage()
        self._failed = False
        self._sync_timer()

    def _set_status(self, status):
        if self.status != status:
            self.status = status
            self.status_changed.emit()

    def _source_image(self):
        if self.provider is not None:
            return self.provider()
        if self.kind == "mica":
            return self.native.wallpaper()
        if self.context == "whiteboard":
            canvas = self.canvas_source
            if canvas is None or not canvas.isVisible():
                return QImage()
            position = canvas.mapFromGlobal(self.parentWidget().mapToGlobal(QPoint()))
            key = (position.x(), position.y(), self.width(), self.height(), canvas.devicePixelRatioF(),
                   canvas.content_revision, canvas.board_style)
            if key == self._canvas_key and not self._canvas_dirty:
                return self._canvas_frame
            # QWidget.grab synchronously emits Paint on the source. Other
            # layers sharing this canvas must not mistake a read for an edit.
            canvas._sampling_material = True
            try:
                image = canvas.grab(QRect(position, self.size())).toImage()
            finally:
                canvas._sampling_material = False
            image.setDevicePixelRatio(1.)
            self._canvas_key, self._canvas_dirty = key, False
            self._canvas_frame = image.scaled(self.size(), Qt.AspectRatioMode.IgnoreAspectRatio,
                                             Qt.TransformationMode.SmoothTransformation)
            return self._canvas_frame
        if self.effective_kind == "liquid":
            pending = self.native._capture_future
            image = self.native.capture(self._notify_native_frame)
            if image is None and self.native._capture_future is not pending:
                self._capture_moved = False
            return image
        return self.native.capture()

    @pyqtSlot(object)
    def _receive_native_frame(self, future):
        # A queued completion can arrive after release or after a newer capture has started.
        if future is self.native._capture_future:
            self.refresh()

    def refresh(self):
        if (not self.isVisible() or self._failed or
                (self.context == "whiteboard" and self.canvas_source is None and self.kind != "mica")):
            self._sync_timer()
            return
        if (self.provider is None and self.context == "whiteboard" and self.kind != "mica"
                and self.canvas_source is not None and not self.canvas_source.isVisible()):
            self._clear_backdrop()
            self._set_status("idle")
            self.update()
            return
        self._discard_stale_backdrop()
        image = self._source_image()
        if (image is None and self.provider is None and self.kind != "mica"
                and self.context != "whiteboard"):
            if self.effective_kind == "liquid":
                # The worker posts completion. Keep the timer armed for a stalled capture.
                self._sync_timer()
            else:
                self.timer.start(16)
            return
        if image is None or image.isNull():
            self._failed, self.live = True, False
            self._set_status("unavailable")
            if self.provider is None and self.context != "whiteboard" and self.kind != "mica":
                LOGGER.warning("Toolbar material unavailable (%s)", self.native.failure_reason)
            self._sync_timer()
        else:
            self._sync_timer()
            if self._capture_moved:
                # A move during capture may be newer than the returned pixels.
                # Even an unchanged frame must trigger the follow-up capture.
                self._capture_moved = False
                self.timer.start(0)
            if self.live and image == self.backdrop:
                return
            # Own an implicitly shared value, not the provider's mutable wrapper.
            self.backdrop, self.live = QImage(image), True
            self._backdrop_signature = (self.native.surface_signature()
                if self.provider is None and self.kind != "mica" and self.context != "whiteboard" else None)
            self._set_status("wallpaper" if self.kind == "mica" else "live")
        self.update()
        if self.draw_on_parent:
            self.parentWidget().update()

    def eventFilter(self, watched, event):
        # SIP may still dispatch the native window's teardown events after
        # cyclic GC has cleared this Python wrapper's instance attributes.
        if not hasattr(self, 'canvas_source'):
            return False
        if watched is self.canvas_source:
            if event.type() == QEvent.Type.Paint:
                if not self._canvas_dirty and not getattr(watched, '_sampling_material', False):
                    position = watched.mapFromGlobal(self.parentWidget().mapToGlobal(QPoint()))
                    self._canvas_dirty = event.region().intersects(QRect(position, self.size()))
            elif event.type() in (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.Show):
                self._canvas_dirty = True
            return False
        if event.type() == QEvent.Type.Resize:
            self._stop_motion()
            self.setGeometry(watched.rect())
            self._update_window_mask()
        elif event.type() == QEvent.Type.Show:
            self._failed = False
            self.show()
            self.lower()
            self._sync_timer()
        elif event.type() in (QEvent.Type.Hide, QEvent.Type.Close):
            self.timer.stop()
            self._input.enable(False)
            self._stop_motion()
            self._clear_backdrop()
            self._canvas_key, self._canvas_frame = None, QImage()
            self.native.release()
            self._set_status("idle")
        elif event.type() == QEvent.Type.Move and self.isVisible() and self.timer.isActive():
            if self.effective_kind == "liquid":
                # Queue one refresh after the move burst. The worker can then
                # sample the latest bounds without blocking QWidget.move().
                if self.native._capture_future is not None:
                    self._capture_moved = True
                elif self.timer.interval() != 0:
                    self.timer.start(0)
                if self.live:
                    delta = event.pos() - event.oldPos()
                    self.motion.move(delta.x(), delta.y(), monotonic())
                    self._wake_motion()
            elif self.kind != "mica" and self.timer.remainingTime() > 40:
                self.timer.start(40)
        elif event.type() == QEvent.Type.WinIdChange:
            self._failed = False
            self._clear_backdrop()
            self.native.release()
            self._sync_timer()
        elif event.type() == QEvent.Type.WindowActivate and self._failed:
            # Retry once after returning from a locked/disconnected desktop;
            # failed capture never polls in a tight loop while still unavailable.
            self._failed = False
            self._sync_timer()
        return False

    def paint(self, painter, rect):
        # Repainting can precede the next async poll after a monitor/size change.
        # Keep a previous frame only while its native surface is still compatible.
        self._discard_stale_backdrop()
        kind = self.effective_kind
        size = rect.size().toSize()
        dpr = painter.device().devicePixelRatioF()
        foreground_key = self.text_color.rgba() if self.text_color.isValid() else None
        render_key = (self.backdrop.cacheKey(), size.width(), size.height(), dpr, kind,
                      self.color.rgba(), self.accent.rgba(), foreground_key, self.alpha, self.radius,
                      self.motion.pose if kind == "liquid" else None)
        if render_key == self._render_key:
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(rect.topLeft(), self._rendered)
            painter.restore()
            return
        blurred = None
        if kind in ("frost", "mica", "liquid") and not self.backdrop.isNull():
            key = (self.backdrop.cacheKey(), size.width(), size.height(), kind)
            if key != self._blur_key:
                self._blurred = blur_backdrop(self.backdrop, size, 32. if kind == "mica" else 4. if kind == "liquid" else 14.)
                self._blur_key = key
            blurred = self._blurred
        else:
            self._blur_key, self._blurred = None, QImage()
        lens = None
        if kind == 'liquid' and blurred is not None:
            key = (self._blur_key, self.radius, round(self.motion.pose.pressure*8))
            if key != self._lens_key:
                self._refracted = refract_backdrop(blurred, self.radius, self.motion.pose.pressure)
                self._lens_key = key
            lens = self._refracted
        else:
            self._lens_key, self._refracted = None, QImage()
        # Keep blur and refraction at logical size, but rasterize the outline
        # at screen resolution so fractional scaling does not magnify steps.
        rendered = QImage(math.ceil(size.width()*dpr), math.ceil(size.height()*dpr),
                          QImage.Format.Format_ARGB32_Premultiplied)
        rendered.setDevicePixelRatio(dpr)
        rendered.fill(Qt.GlobalColor.transparent)
        canvas = QPainter(rendered)
        paint_material(canvas, QRectF(0, 0, size.width(), size.height()), kind=kind, color=self.color,
                       accent=self.accent, alpha=self.alpha, radius=self.radius,
                       backdrop=self.backdrop, pose=self.motion.pose, blurred_backdrop=blurred,
                       refracted_backdrop=lens, text_color=self.text_color)
        canvas.end()
        self._render_key, self._rendered = render_key, rendered
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(rect.topLeft(), rendered)
        painter.restore()

    def paintEvent(self, event):
        if self.draw_on_parent:
            return
        painter = QPainter(self)
        self.paint(painter, QRectF(self.rect()))
        painter.end()


def attach_material(window):
    layer = getattr(window, "material_layer", None)
    if layer is None:
        layer = MaterialLayer(window)
        window.material_layer = layer
        layer.show()
    return layer


class ToolbarMaterialPreview(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(96)
        self.surface = QWidget(self)
        self.surface.setObjectName("MaterialPreviewSurface")
        layout = QHBoxLayout(self.surface)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)
        self.layer = MaterialLayer(self.surface, provider=self.sample)
        for icon, label in (("pen", "annotate"), ("eraser", "eraser"), ("undo", "undo"), ("more", "tools")):
            button = QToolButton(self.surface)
            button.setAccessibleName(tr(label))
            button.setToolTip(tr(label))
            button.setFixedSize(40, 40)
            button.setIcon(make_ui_icon(icon, "#ffffff", 24, self.devicePixelRatioF()))
            button.setStyleSheet("QToolButton {background: transparent; border: none;}")
            layout.addWidget(button)
        self.surface.resize(196, 56)
        self.layer.show()

    def resizeEvent(self, event):
        self.surface.move(max(0, (self.width()-self.surface.width())//2), 18)

    def sample(self):
        image = QImage(self.surface.size(), QImage.Format.Format_ARGB32_Premultiplied)
        painter = QPainter(image)
        painter.translate(-self.surface.pos())
        self.paint_sample(painter, self.rect())
        painter.end()
        return image

    def paint_sample(self, painter, rect):
        painter.fillRect(rect, QColor("#f1d7a0"))
        painter.setPen(QPen(QColor("#658ed9"), 14))
        for x in range(-120, rect.width()+120, 50):
            painter.drawLine(x, 0, x+90, rect.height())

    def paintEvent(self, event):
        painter = QPainter(self)
        self.paint_sample(painter, self.rect())
        painter.end()

    def configure(self, kind, theme, alpha):
        self.layer.configure(kind=kind, context="annotation", alpha=alpha, theme=theme)
        self.layer.refresh()
        for button in self.surface.findChildren(QToolButton):
            # Preserve recognisable full-opacity sample icons after theme changes.
            name = ("pen", "eraser", "undo", "more")[self.surface.findChildren(QToolButton).index(button)]
            button.setIcon(make_ui_icon(name, theme.get("text", "#ffffff"), 24, self.devicePixelRatioF()))


class MaterialSettings(QWidget):
    changed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.combo = QComboBox(self)
        self.combo.setAccessibleName(tr("material_title"))
        for kind in MATERIALS:
            self.combo.addItem(tr("material_"+kind), kind)
        layout.addWidget(self.combo)
        self.preview = ToolbarMaterialPreview(self)
        layout.addWidget(self.preview)
        self.hint = QLabel(tr("material_hint"), self)
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.status_label = QLabel(self)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self.combo.currentIndexChanged.connect(lambda: self.changed.emit(self.combo.currentData()))

    def sync(self, kind, theme, alpha):
        self.combo.blockSignals(True)
        self.combo.setCurrentIndex(self.combo.findData(normalize_material(kind)))
        self.combo.blockSignals(False)
        self.preview.configure(kind, theme, alpha)

    def set_status(self, status):
        self.status_label.setText(tr("material_status_" + status) if status else "")
