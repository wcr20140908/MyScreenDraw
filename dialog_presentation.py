# SPDX-License-Identifier: GPL-3.0-or-later
"""Application-owned dialog chrome and stable placement, without changing focus."""
import weakref

from PyQt6 import sip
from PyQt6.QtCore import QEvent, QObject, QTimer, Qt
from PyQt6.QtWidgets import (QAbstractButton, QAbstractItemView, QAbstractSlider,
    QAbstractSpinBox, QApplication, QColorDialog, QComboBox, QDialog, QFileDialog,
    QLineEdit, QPlainTextEdit, QTabBar, QTextEdit, QWidget)

from popup_placement import centered_geometry


class DialogPresentation(QObject):
    _DRAG_STRIP_HEIGHT = 48
    _INTERACTIVE_TYPES = (QAbstractButton, QAbstractItemView, QAbstractSlider,
                          QAbstractSpinBox, QComboBox, QLineEdit, QPlainTextEdit,
                          QTabBar, QTextEdit)

    def __init__(self, panel):
        super().__init__(panel)
        self._panel = weakref.ref(panel)
        self._windows = weakref.WeakSet()
        self._drag_handles = weakref.WeakKeyDictionary()
        self._manual_windows = weakref.WeakSet()
        self._placing = False
        self._drag_window = None
        self._drag_start = None
        self._drag_origin = None
        self._timer = QTimer(self)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self.refresh)
        QApplication.instance().installEventFilter(self)

    def prepare(self, window):
        if isinstance(window, (QFileDialog, QColorDialog)):
            # File/colour pickers are OS interfaces, not application notices.
            return
        if not (isinstance(window, QDialog) or window.__class__.__name__ == 'ContextTeachingHint'):
            return
        window.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self._windows.add(window)

    def register_drag_handle(self, window, handle):
        """Use a real title widget for tool windows, including its child labels."""
        self._drag_handles[window] = weakref.ref(handle)
        handle.setCursor(Qt.CursorShape.SizeAllCursor)

    def is_dragging(self, window):
        return self._drag_window is not None and self._drag_window() is window

    def _end_drag(self):
        window = self._drag_window() if self._drag_window is not None else None
        self._drag_window = self._drag_start = self._drag_origin = None
        if window is not None and not sip.isdeleted(window) and QWidget.mouseGrabber() is window:
            window.releaseMouse()

    def forget(self, window):
        self._windows.discard(window)
        self._drag_handles.pop(window, None)
        self._manual_windows.discard(window)
        if self.is_dragging(window):
            self._end_drag()
        if not self._visible_windows():
            self._timer.stop()

    def eventFilter(self, window, event):
        panel = self._panel()
        if panel is None or sip.isdeleted(panel) or self._placing:
            return False
        if (event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.WindowActivate)
                and isinstance(window, QWidget) and not sip.isdeleted(window)):
            promote = getattr(panel, 'activate_floating_tool', None)
            if promote is not None:
                promote(window.window())
        if event.type() == QEvent.Type.Polish and isinstance(window, QDialog):
            if panel.lifecycle._owns_window(window):
                self.prepare(window)
        if window in self._windows:
            if event.type() == QEvent.Type.Show:
                if getattr(panel, '_teaching_suspended', False):
                    return False
                self._manual_windows.discard(window)
                self.place(window, keep=False)
                self._timer.start()
        if (event.type() in (QEvent.Type.Hide, QEvent.Type.Close, QEvent.Type.UngrabMouse)
                and self.is_dragging(window)):
            self._end_drag()
        if self._handle_drag(window, event):
            return True
        return False

    def _handle_drag(self, receiver, event):
        kind = event.type()
        dragging = self._drag_window() if self._drag_window is not None else None
        if dragging is not None and (sip.isdeleted(dragging) or not dragging.isVisible()):
            self._end_drag()
            dragging = None
        if kind == QEvent.Type.MouseMove and dragging is not None:
            if event.buttons() & Qt.MouseButton.LeftButton:
                self._manual_windows.add(dragging)
                dragging.move(self._drag_origin +
                              (event.globalPosition().toPoint() - self._drag_start))
                event.accept()
                return True
            self._end_drag()
            return False
        if kind == QEvent.Type.MouseButtonRelease and dragging is not None:
            if event.button() == Qt.MouseButton.LeftButton:
                self._end_drag()
                event.accept()
                return True
            return False
        if (kind != QEvent.Type.MouseButtonPress
                or event.button() != Qt.MouseButton.LeftButton
                or not isinstance(receiver, QWidget) or sip.isdeleted(receiver)):
            return False
        window = receiver.window()
        if window not in self._windows and window not in self._drag_handles:
            return False
        local = receiver.mapTo(window, event.position().toPoint())
        handle_ref = self._drag_handles.get(window)
        if handle_ref is not None:
            handle = handle_ref()
            if (handle is None or sip.isdeleted(handle)
                    or not handle.rect().contains(handle.mapFrom(window, local))):
                return False
        elif local.y() < 0 or local.y() >= min(self._DRAG_STRIP_HEIGHT, window.height()):
            return False
        # Some controls leave an ignored press to bubble up to the dialog. Use
        # hit-testing as well as the current receiver so that propagation cannot
        # turn a list/tab/input press into a window drag.
        current = window.childAt(local) or receiver
        while current is not None and current is not window:
            if (isinstance(current, self._INTERACTIVE_TYPES)
                    or current.focusPolicy() != Qt.FocusPolicy.NoFocus):
                return False
            current = current.parentWidget()
        self._drag_window = weakref.ref(window)
        self._drag_start = event.globalPosition().toPoint()
        self._drag_origin = window.pos()
        # Child labels receive the press. Explicit capture keeps delivery alive
        # when the pointer leaves the title/window during a native Windows drag.
        window.grabMouse()
        event.accept()
        return True

    def place(self, window, *, keep=True):
        panel = self._panel()
        if panel is None or sip.isdeleted(panel) or self._placing or self.is_dragging(window):
            return
        self._placing = True
        try:
            logo = getattr(panel, 'logo_window', None)
            screen = ((window.screen() if window in self._manual_windows else None)
                      or (logo.screen() if logo is not None else None) or panel.screen())
            if screen is None:
                return
            area = screen.availableGeometry().adjusted(8, 8, -8, -8)
            if keep and window in self._manual_windows:
                # Automatic collision avoidance must not undo a deliberate drag.
                # Still recover the window if a display/work area becomes smaller.
                geometry = window.geometry()
                geometry.setSize(geometry.size().boundedTo(area.size()))
                geometry.moveLeft(max(area.left(), min(geometry.left(), area.right() - geometry.width() + 1)))
                geometry.moveTop(max(area.top(), min(geometry.top(), area.bottom() - geometry.height() + 1)))
                if window.geometry() != geometry:
                    window.setGeometry(geometry)
                return
            obstacles = []
            for other in QApplication.topLevelWidgets():
                if (other is window or other is getattr(panel, 'canvas', None)
                        or other is panel or not other.isVisible()
                        or other.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                        or not panel.lifecycle._owns_window(other)):
                    continue
                obstacles.append(other.frameGeometry())
            wanted = window.size().expandedTo(window.minimumSizeHint())
            geometry = centered_geometry(wanted, area, obstacles,
                previous=window.geometry() if keep else None,
                minimum=window.minimumSizeHint().expandedTo(window.minimumSize()))
            if window.geometry() != geometry:
                window.setGeometry(geometry)
        finally:
            self._placing = False

    def refresh(self):
        visible = self._visible_windows()
        for window in visible:
            self.place(window)
        if not visible:
            self._timer.stop()

    def _visible_windows(self):
        return [window for window in self._windows
                if not sip.isdeleted(window) and window.isVisible()]
