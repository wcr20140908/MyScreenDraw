# SPDX-License-Identifier: GPL-3.0-or-later
"""Route editing gestures to the one Windows keyboard session for this app."""
import weakref

from PyQt6 import sip
from PyQt6.QtCore import QEvent, QObject, QPoint, QRect, QTimer, Qt
from PyQt6.QtGui import QInputDevice
from PyQt6.QtWidgets import (QAbstractScrollArea, QAbstractSpinBox, QApplication, QColorDialog, QFileDialog, QComboBox,
    QLineEdit, QPlainTextEdit, QTextEdit, QWidget)

import touch_keyboard


def editable(widget):
    """Resolve scroll viewports and composite controls to their real editor."""
    while isinstance(widget, QWidget) and not sip.isdeleted(widget):
        if isinstance(widget, QComboBox):
            return editable(widget.lineEdit()) if widget.isEditable() else None
        if isinstance(widget, QAbstractSpinBox):
            return editable(widget.lineEdit()) if not widget.isReadOnly() else None
        if isinstance(widget, (QLineEdit, QTextEdit, QPlainTextEdit)):
            return widget if widget.isEnabled() and not widget.isReadOnly() else None
        if widget.isWindow():
            break
        widget = widget.parentWidget()
    return None


def logical_keyboard_rect(screen):
    """Windows native pixels to Qt's coordinates on the editor's screen."""
    native = touch_keyboard.keyboard_rect()
    if native is None or screen is None:
        return QRect()
    x, y, width, height = native
    origin = screen.geometry().topLeft()
    scale = screen.devicePixelRatio() or 1.0
    # Windows keeps monitor origins in native pixels; Qt scales sizes/offsets.
    return QRect(round(origin.x() + (x - origin.x()) / scale),
                 round(origin.y() + (y - origin.y()) / scale),
                 round(width / scale), round(height / scale))


def _input_rect(editor):
    rect = editor.cursorRect() if isinstance(editor, (QTextEdit, QPlainTextEdit)) else editor.rect()
    owner = editor.viewport() if isinstance(editor, (QTextEdit, QPlainTextEdit)) else editor
    return QRect(owner.mapToGlobal(rect.topLeft()), rect.size())


class SystemInputApplication(QApplication):
    def notify(self, receiver, event):
        # QApplication handles this event before ordinary object/app filters.
        # Route it once here without intercepting composition or committed text.
        if event.type() == QEvent.Type.RequestSoftwareInputPanel:
            router = getattr(self, '_system_input_router', None)
            if router is not None and not sip.isdeleted(router) and router.route_software_input(receiver):
                event.accept()
                return True
        return super().notify(receiver, event)


class SystemInputRouter(QObject):
    def __init__(self, app):
        super().__init__(app)
        self.panels = weakref.WeakSet()
        self.owner = None
        self.pending = 0
        self._scheduled_editor = None
        self.touch_seen = False
        self._activating = False
        app.installEventFilter(self)
        app.focusChanged.connect(self._focus_changed)
        app.aboutToQuit.connect(self._end_session)
        if touch_keyboard.has_touch():
            # Native shell pickers have no QWidget editor for our focus router.
            # Keep the standard Qt pickers on touch PCs so filename/colour entry
            # has the same Windows keyboard support as the rest of the app.
            app.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)

    def _end_session(self):
        panel = self.owner() if self.owner is not None else None
        if panel is not None and not sip.isdeleted(panel):
            panel._dismiss_keyboard_session()
        self._cancel_scheduled()

    def _cancel_scheduled(self):
        self.pending += 1
        self._scheduled_editor = None

    def panel_for(self, editor):
        window = editor.window()
        candidates = [p for p in self.panels if not sip.isdeleted(p)]
        # Embedded boards belong to the root lifecycle too: match direct owners first.
        node = editor
        while node is not None:
            if node in candidates:
                return node
            explicit = getattr(node, '_geometry_owner', None)
            if explicit in candidates:
                return explicit
            node = node.parentWidget()
        for panel in candidates:
            if any(value is window for value in vars(panel).values()):
                return panel
        for panel in candidates:
            lifecycle = getattr(panel, 'lifecycle', None)
            if lifecycle is not None and lifecycle._owns_window(window):
                return panel
        return None

    def claim(self, panel):
        previous = self.owner() if self.owner is not None else None
        self.owner = weakref.ref(panel)
        if previous is None or previous is panel or sip.isdeleted(previous):
            return
        # One owner for the native request, even when the two boards trade focus.
        previous._keyboard_hint('')
        live = previous._keyboard_watch.isActive()
        for name in ('_keyboard_tried', '_keyboard_was_seen', '_keyboard_keeper',
                     '_keyboard_launch_until', '_keyboard_initial_backend'):
            if live:
                setattr(panel, name, getattr(previous, name))
        previous._keyboard_initial_backend = None
        previous._keyboard_tried = ()
        for name in ('_keyboard_watch', '_keyboard_confirm_timer'):
            old = getattr(previous, name)
            if live and old.isActive():
                delay = panel.KEYBOARD_WATCH_MS if name == '_keyboard_watch' else max(1, old.remainingTime())
                getattr(panel, name).start(delay)
            old.stop()
        previous._keyboard_dismiss_timer.stop()
        previous._keyboard_dismiss_backends = ()
        previous._keyboard_target = None

    def is_owner(self, panel):
        owner = self.owner() if self.owner is not None else None
        return owner is None or sip.isdeleted(owner) or owner is panel

    def avoid_keyboard(self, panel):
        editor = getattr(panel, '_keyboard_target', None)
        if (editor is None or sip.isdeleted(editor) or not editor.isVisible()
                or editor is getattr(panel, 'text_input', None)):
            return
        window = editor.window()
        screen = window.screen()
        if screen is None:
            return
        blocked = logical_keyboard_rect(screen)
        if blocked.isEmpty():
            return
        blocked.adjust(-8, -8, 8, 8)
        bounds = screen.availableGeometry()
        if not blocked.intersects(bounds) or not blocked.intersects(_input_rect(editor)):
            return
        frame = window.frameGeometry()
        if not window.isMaximized() and not window.isFullScreen():
            # Prefer exposing the complete dialog (including its buttons). When
            # that does not fit, expose the editor without losing the title bar.
            for region in (frame, _input_rect(editor)):
                offsets = (QPoint(0, blocked.top() - region.bottom() - 1),
                           QPoint(0, blocked.bottom() - region.top() + 1),
                           QPoint(blocked.left() - region.right() - 1, 0),
                           QPoint(blocked.right() - region.left() + 1, 0))
                valid = [delta for delta in offsets if bounds.contains(frame.translated(delta))]
                if valid:
                    window.move(window.pos() + min(valid, key=lambda p: p.manhattanLength()))
                    return
        # A tall settings window may have no room to move. Scroll the real
        # containing page; do not shift a full-screen board or steal focus.
        parent = editor.parentWidget()
        while parent is not None and parent is not window:
            if isinstance(parent, QAbstractScrollArea):
                rect = _input_rect(editor)
                if rect.intersects(blocked):
                    bar = parent.verticalScrollBar()
                    bar.setValue(bar.value() + rect.bottom() - blocked.top() + 1)
            parent = parent.parentWidget()

    def _focus_changed(self, old, new):
        # Tab-navigation between inputs continues an existing touch session, but
        # programmatic initial focus alone must never summon the system keyboard.
        if self._activating or (new is not None and new is self._scheduled_editor):
            return
        if new is not None:
            # Ignore transient loss of focus while activating a tool window, but
            # never execute an old gesture after a different widget was focused.
            self._cancel_scheduled()
        panel = self.owner() if self.owner is not None else None
        editor = editable(new)
        if panel is not None and not sip.isdeleted(panel) and editor is not None:
            if (editor is not getattr(panel, '_keyboard_target', None)
                    and panel._keyboard_panel_open() and panel._keyboard_watch.isActive()):
                self._schedule(editor, activate=False, show=False)

    def _schedule(self, editor, *, activate=True, show=True):
        self.pending += 1
        ticket = self.pending
        self._scheduled_editor = editor

        def finish():
            if ticket == self.pending:
                self._scheduled_editor = None

        # Qt-owned editors may have only a temporary Python wrapper during the
        # input event. Retain it until delivery; sip still detects C++ deletion.
        def target_and_panel():
            target = editor
            if ticket != self.pending or sip.isdeleted(target):
                finish()
                return None, None
            if editable(target) is not target or not target.isVisible():
                finish()
                return None, None
            panel = self.panel_for(target)
            if panel is None or not panel.runtime_context.ui_active:
                finish()
                return None, None
            return target, panel

        def deliver(attempt=0):
            target, panel = target_and_panel()
            if target is None:
                return
            if not target.hasFocus():
                # Activation is asynchronous on Windows; never issue InputPane
                # against the old foreground window or steal focus in a timer.
                if attempt < 4:
                    QTimer.singleShot(25, lambda: deliver(attempt+1))
                else:
                    finish()
                return
            finish()
            if show:
                panel._request_keyboard_for(target)
            else:
                # Focus returning after the user closes Windows' keyboard must
                # not reopen it. Only a fresh editing gesture requests a show.
                self.claim(panel)
                panel._keyboard_target = target
                touch_keyboard.set_target_window(int(target.window().winId()))

        def request():
            target, panel = target_and_panel()
            if target is None:
                return
            if activate:
                self._activating = True
                try:
                    target.window().setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
                    if not target.window().isActiveWindow():
                        target.window().activateWindow()
                    target.setFocus(Qt.FocusReason.MouseFocusReason)
                finally:
                    self._activating = False
            if target.hasFocus():
                deliver()
            else:
                QTimer.singleShot(0, deliver)
        QTimer.singleShot(0, request)

    def route_software_input(self, receiver):
        editor = editable(receiver)
        if editor is None or self.panel_for(editor) is None:
            return False
        if editor.hasFocus() and (self.touch_seen or touch_keyboard.has_touch()):
            self._schedule(editor, activate=False)
        return True

    def eventFilter(self, watched, event):
        if not isinstance(watched, QWidget):
            return False
        kind = event.type()
        if kind == QEvent.Type.Polish and isinstance(watched, (QFileDialog, QColorDialog)):
            if self.touch_seen or touch_keyboard.has_touch():
                options = QFileDialog.Option if isinstance(watched, QFileDialog) else QColorDialog.ColorDialogOption
                watched.setOption(options.DontUseNativeDialog, True)
        touch = False
        if kind in (QEvent.Type.TouchBegin, QEvent.Type.TouchEnd):
            touch = event.pointingDevice().type() == QInputDevice.DeviceType.TouchScreen
        elif kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            touch = event.pointingDevice().type() == QInputDevice.DeviceType.TouchScreen
        self.touch_seen |= touch
        if kind in (QEvent.Type.MouseButtonRelease, QEvent.Type.TouchEnd):
            if touch or (kind == QEvent.Type.MouseButtonRelease
                    and event.button() == Qt.MouseButton.LeftButton and touch_keyboard.has_touch()):
                editor = editable(watched)
                if editor is not None:
                    if isinstance(watched, (QAbstractSpinBox, QComboBox)):
                        if kind == QEvent.Type.TouchEnd and not event.points():
                            return False
                        pos = event.points()[0].position() if kind == QEvent.Type.TouchEnd else event.position()
                        if not editor.geometry().contains(pos.toPoint()):
                            return False
                    self._schedule(editor)
        elif kind == QEvent.Type.Hide:
            scheduled = self._scheduled_editor
            if (scheduled is not None and not sip.isdeleted(scheduled)
                    and (watched is scheduled or watched.isAncestorOf(scheduled))):
                self._cancel_scheduled()
            panel = self.owner() if self.owner is not None else None
            if panel is not None and not sip.isdeleted(panel):
                target = getattr(panel, '_keyboard_target', None)
                if target is not None and not sip.isdeleted(target):
                    if watched is target or watched.isAncestorOf(target):
                        panel._dismiss_keyboard_session()
        return False


def install(panel):
    app = QApplication.instance()
    router = getattr(app, '_system_input_router', None)
    if router is None:
        router = app._system_input_router = SystemInputRouter(app)
    router.panels.add(panel)
    return router
