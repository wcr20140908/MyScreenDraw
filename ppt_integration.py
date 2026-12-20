# SPDX-License-Identifier: GPL-3.0-or-later
"""PowerPoint's live ink borrows the canvas, never its normal document storage."""
from __future__ import annotations

import os
import uuid
from pathlib import Path

from PyQt6.QtCore import QObject, QPoint, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import QGuiApplication, QImage, QPainter
from PyQt6.QtWidgets import QMenu
from ppt_com import PptComWorker, PptPreviewRequest
from ppt_document import DocumentRegistry, InkStore
from ppt_session import PptSession
from ppt_ui import PptControls
from teaching.feature_actions import ppt_action


def activate_ppt_show(target):
    if os.name != "nt":
        return False
    from ppt_com import _window_pid
    if _window_pid(target.show_hwnd) != target.process_id:
        return False
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
    user32.SetForegroundWindow.restype = wintypes.BOOL
    return bool(user32.SetForegroundWindow(target.show_hwnd))


def show_screen_rect(target, canvas):
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        class MonitorInfo(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT),
                        ("work", wintypes.RECT), ("flags", wintypes.DWORD),
                        ("device", wintypes.WCHAR * 32)]
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.MonitorFromWindow.argtypes = (wintypes.HWND, wintypes.DWORD)
        user32.MonitorFromWindow.restype = wintypes.HANDLE
        user32.GetMonitorInfoW.argtypes = (wintypes.HANDLE, ctypes.POINTER(MonitorInfo))
        user32.GetMonitorInfoW.restype = wintypes.BOOL
        monitor = user32.MonitorFromWindow(target.show_hwnd, 0)
        info = MonitorInfo(); info.size = ctypes.sizeof(info)
        if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            for screen in QGuiApplication.screens():
                if screen.name().casefold() == info.device.casefold():
                    return screen.geometry()
    screen = canvas.screen() or QGuiApplication.primaryScreen()
    return screen.geometry() if screen is not None else canvas.geometry()


class PptIntegration(QObject):
    def __init__(self, panel, *, storage_root=None, worker=None,
                 activate_show=activate_ppt_show, screen_rect=None, guard=None):
        super().__init__(panel)
        import main
        self.panel, self.canvas = panel, panel.canvas
        if self.canvas is None:
            raise ValueError("ppt_canvas_required")
        root = Path(storage_root) if storage_root is not None else Path(main.DATA_DIR) / "ppt-ink"
        self.ui = PptControls(translate=main.tr, parent=self)
        panel._ppt_more_sub = self.ui.more_menu
        panel.menu_layout.addWidget(self.ui.more_menu)
        self.worker = worker if worker is not None else PptComWorker(parent=self)
        self._activate_show = activate_show
        self._screen_rect = screen_rect or (lambda target: show_screen_rect(target, self.canvas))
        self.owns_live_page = False
        self._normal = None
        self._ink_viewport = None
        self._anchor = None
        self._started, self._closing, self._closed, self._initial = False, False, False, True
        self._seen_shows, self._ignored = set(), set()
        self._preview_request, self._background, self._preview_signature = None, None, None
        self._preview_backgrounds, self._preview_rendered, self._preview_failed = {}, {}, set()
        self._preview_document = None
        self._pages_signature, self._connection_failed = None, False
        self.last_error = ""
        self.session = PptSession(DocumentRegistry(root), InkStore(root / "pages"),
            capture_page=self._capture, load_page=self._load, settle_input=self._settle,
            reset_history=self._reset_history, submit_command=self.worker.submit,
            guard=guard, active_changed=self._active_changed, restore_page=self._restore_normal,
            page_revision=lambda: (self.canvas.page_cache_key(self.canvas.live_page()), self._ink_viewport))
        self.canvas._ppt_annotation = self
        self.ui.action_requested.connect(self.action)
        self.ui.jump_requested.connect(lambda value: self._navigate("jump", value))
        self.worker.snapshot_ready.connect(self.handle_snapshot)
        self.worker.command_finished.connect(self._command_result)
        self.worker.preview_ready.connect(self._preview_result)
        self.worker.connection_error.connect(self._connection_error)
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True); self._save_timer.setInterval(500)
        self._save_timer.timeout.connect(self.save_current_page)
        self._preview_timer = QTimer(self)
        self._preview_timer.setInterval(160)
        self._preview_timer.timeout.connect(self._refresh_preview)
        self._target_menu = None
        for window in self.ui.windows:
            panel.lifecycle.register_tool_window(window)
        self._more_actions()
        self.ui.apply_theme(panel.theme)

    @property
    def active(self):
        return self.session.current is not None

    @property
    def layer_windows(self):
        target_menu = getattr(self, "_target_menu", None)
        menus = ((target_menu,) if target_menu is not None else ())
        return (*menus, *self.ui.previews, *self.ui.toolbars, *self.ui.navigation)

    @property
    def anchor(self):
        return self._anchor

    @property
    def normal_tool(self):
        return self._normal["tool"] if self._normal is not None else self.canvas.draw_state

    @property
    def normal_drawing_mode(self):
        return self._normal["drawing"] if self._normal is not None else self.canvas.is_drawing_mode

    @property
    def normal_board_style(self):
        return self._normal["board_style"] if self._normal is not None else self.canvas.board_style

    def _allowed(self):
        lifecycle = self.panel.lifecycle
        return (self.panel.runtime_context.ui_active and not self.panel._teaching_suspended
                and not lifecycle.is_background() and not lifecycle.is_exiting()
                and not self._closing)

    def start(self):
        if self._started or self._closing or not self._allowed():
            return
        self._started = True
        self.worker.start()

    def _settle(self):
        self.canvas.finish_active_ink()
        if self.canvas.editing_text_id is not None:
            self.canvas.end_text_edit()
        self.canvas._cancel_teaching_roam()
        self.canvas._board_gesture.clear()
        self.canvas.cancel_pending_points()
        self.panel.close_text_input()

    def _capture(self):
        from main import serialize_page
        if self._normal is not None and not self._normal["entered"]:
            # The host already owns a native snapshot, including implicitly
            # shared QPixmaps. _restore_normal uses it; do not encode it again.
            geometry = self._normal["geometry"]
            return {}, (geometry.width(), geometry.height())
        # Serialization creates detached pure data synchronously on the GUI
        # thread; a second clone of all Qt drawing objects is unnecessary.
        data = serialize_page(self.canvas.live_page())
        data.pop("view", None)
        return data, self._ink_viewport or (self.canvas.width(), self.canvas.height())

    def _load(self, data, viewport):
        from main import deserialize_page
        self.canvas.load_page(deserialize_page(data))
        self._ink_viewport = tuple(viewport)
        self._fit_viewport()
        self._preview_signature = None

    def _fit_viewport(self):
        if self._ink_viewport is None:
            return
        from board_view import BoardView
        width, height = self.canvas.width(), self.canvas.height()
        iw, ih = self._ink_viewport
        zoom = min(width / iw, height / ih)
        self.canvas.board_view = BoardView((width - iw * zoom) / 2, (height - ih * zoom) / 2, zoom)
        self.canvas.update()

    def _restore_normal(self, data, viewport):
        from main import deserialize_page
        self._ink_viewport = None
        if self._normal is not None:
            self.canvas.setGeometry(self._normal["geometry"])
            self.canvas.load_page(self._normal["page"])
        else:
            self.canvas.load_page(deserialize_page(data))

    def _reset_history(self):
        self.canvas.undo_stack = []; self.canvas.redo_stack = []
        self.canvas.pending_undo = None; self.canvas.last_undo_key = None
        self.panel.update_history_ui()

    def select_target(self, key, hwnd):
        if not self._allowed() or self._connection_failed:
            return False
        if self._target_menu is not None:
            self._target_menu.hide()
        info = next((info for info in self.session.presentations
                     if info.instance_key == key and info.show_hwnd == hwnd), None)
        if info is None or info.show_hwnd is None:
            return False
        if self._normal is None:
            # Restore the document before capturing the page PPT will borrow.
            # A live camera frame is transient and must not become _normal.
            media = getattr(self.panel, "image_annotation", None)
            if media is not None and media.live:
                controls = getattr(self.panel, "media_window", None)
                if controls is not None:
                    controls.stop_live()
                else:
                    media.stop_live()
            self._settle()
            self.canvas.save_current_page()
            self._normal = dict(page=self.canvas.capture_page(), tool=self.canvas.draw_state, drawing=self.canvas.is_drawing_mode,
                annotate_tool=self.panel.last_annotate_tool, magnifier=self.canvas.magnifier_pixmap,
                whiteboard=self.canvas.whiteboard_mode, board_style=self.canvas.board_style,
                geometry=QRect(self.canvas.geometry()), undo=self.canvas.undo_stack,
                redo=self.canvas.redo_stack, dirty=self.panel.project_dirty, entered=False,
                visible=[window for window in (self.panel.logo_window, self.panel.toolbar_window,
                          self.panel.page_rail) if window.isVisible()])
            self.owns_live_page = True
            self.canvas.whiteboard_mode = False
            self._clear_tool_transients()
            self.panel.show_only_sub(None)
            self.panel._stop_submenu_animations(hide_overlay=True, snap_open=False)
            self.panel.close_thumbnail_panel()
            snapshot_timer = getattr(self.canvas, "_page_snapshot_timer", None)
            if snapshot_timer is not None:
                snapshot_timer.stop()
            self.canvas.setGeometry(self._screen_rect(info.target))
        selected = self.session.select_target(key, hwnd)
        if not selected and self.session.current is None and self._normal is not None:
            # A failed load may already have detached and restored the host.
            # Running the cleanup twice would clear the restored tool again.
            self._active_changed(None)
        self.sync_ui()
        return selected

    def handle_snapshot(self, infos):
        if self._closing:
            return
        self._connection_failed = False
        targets = {info.target for info in infos if info.show_hwnd is not None}
        added = targets - self._seen_shows
        self._ignored.intersection_update(targets)
        self._seen_shows = targets
        self.session.observe(infos, initial=self._initial)
        self._initial = False
        if not self.active and self._allowed():
            candidates = [info for info in infos if info.show_hwnd is not None
                          and info.target in added and info.target not in self._ignored]
            if len(targets) == 1 and len(candidates) == 1:
                self.select_target(candidates[0].instance_key, candidates[0].show_hwnd)
        self.sync_ui()

    def _active_changed(self, current):
        if current is None:
            self._save_timer.stop(); self._preview_timer.stop()
            self._clear_tool_transients()
            self.owns_live_page = False
            self.ui.hide(); self.ui.set_pages((), None)
            if self._target_menu is not None:
                self._target_menu.hide()
            self.panel.show_only_sub(None)
            self.panel._stop_submenu_animations(hide_overlay=True, snap_open=False)
            self._pages_signature = None
            self._background = self._preview_request = self._preview_signature = None
            self._preview_backgrounds.clear(); self._preview_rendered.clear(); self._preview_failed.clear()
            self._preview_document = None
            normal, self._normal = self._normal, None
            if normal is not None:
                self.canvas.whiteboard_mode = normal["whiteboard"]
                self.canvas.board_style = normal["board_style"]
                self.canvas.draw_state = normal["tool"]
                self.canvas.is_drawing_mode = normal["drawing"]
                self.panel.last_annotate_tool = normal["annotate_tool"]
                self.canvas.magnifier_pixmap = normal["magnifier"]
                if normal["drawing"] and normal["tool"] == "LASER":
                    self.panel._laser_fade.start()
                self.canvas.setGeometry(normal["geometry"])
                self.canvas.undo_stack, self.canvas.redo_stack = normal["undo"], normal["redo"]
                self.panel.project_dirty = normal["dirty"]
                self.panel.sync_canvas_input_mode()
                if self._allowed():
                    for window in normal["visible"]:
                        window.show()
                    self.panel.update_whiteboard_ui()
                    self.panel._dock_main_controls()
                self.panel.update_history_ui(); self.panel.refresh_ui()
            self._anchor = None
            self.panel.apply_window_opacity()
            return
        self.owns_live_page = True
        dual = getattr(self.panel, "dual_board_window", None)
        if dual is not None:
            dual.hide()
        if self._normal is not None and not self._normal["entered"]:
            self._normal["entered"] = True
            self.canvas.is_drawing_mode = False
            self.panel.sync_canvas_input_mode()
        self._background = self._preview_request = self._preview_signature = None
        document = (current.target, current.document_id)
        if document != self._preview_document:
            self._preview_backgrounds.clear(); self._preview_rendered.clear(); self._preview_failed.clear()
            self.ui.clear_images()
            self._preview_document = document
        else:
            self._preview_rendered.clear()
        self.panel.apply_window_opacity()
        self.sync_ui()

    def _clear_tool_transients(self):
        """Discard transient overlays and cursors when the canvas changes owner."""
        self.canvas._discard_teaching_laser_operations()
        self.canvas.laser_trail = []
        self.panel._laser_fade.stop()
        self.canvas.magnifier_pixmap = None
        self.canvas._spotlight_overlay = None
        self.canvas.last_erase_point = None
        self.canvas.mouse_pos = QPoint(-100, -100)

    def canvas_changed(self):
        if self.active and not self._closing:
            self._save_timer.start()
            self._preview_signature = None

    def save_current_page(self):
        self._save_timer.stop()
        if not self.active:
            return True
        saved = self.session.save_current(settle=False)
        self.last_error = "" if saved else self.session.last_error
        self._update_recovery_ui()
        return saved

    def retry_save(self):
        if not self._allowed():
            return False
        saved = self.session.retry_recovery()
        self.last_error = "" if saved else self.session.last_error
        self._update_recovery_ui()
        return saved

    def _update_recovery_ui(self):
        from main import tr
        needed = self.session.needs_recovery
        hint = tr("ppt_ink_retry_needed") if needed else ""
        for nav in self.ui.navigation:
            nav.page_button.setToolTip(tr("page_list") + ("\n" + hint if hint else ""))
        menus = (self.ui.more_menu, self._target_menu)
        for menu in menus:
            if menu is not None:
                for action in menu.actions():
                    if action.data() == "ppt_retry_save":
                        action.setEnabled(needed)
                        action.setToolTip(hint or tr("ppt_retry_save"))
                    elif action.data() == "ppt_recovery_status":
                        action.setVisible(needed)

    def sync_ui(self):
        self._update_recovery_ui()
        if not self.active:
            return
        current = self.session.current
        info = next((info for info in self.session.presentations if info.instance_key == current.instance_key), None)
        if info is None:
            return
        signature = (info.slide_ids, current.slide_id)
        if signature != self._pages_signature:
            self.ui.set_pages(*signature)
            self._preview_rendered.clear()
            self._pages_signature = signature
        for nav in self.ui.navigation:
            nav.set_progress((current.target, current.slide_id), info.animation_progress)
        self.ui.set_tool("mouse" if not self.canvas.is_drawing_mode else
                         "eraser" if self.canvas.draw_state == "ERASER" else
                         "pen" if self.canvas.draw_state in ("PEN", "MARKER", "LASER") else "more")
        self.ui.set_busy(self.session.pending_command is not None or self._connection_failed)
        self.panel.refresh_annotate_badge()
        if not self._allowed():
            self.ui.hide(); self._preview_timer.stop()
            return
        self.panel.logo_window.hide(); self.panel.toolbar_window.hide(); self.panel.page_rail.hide()
        geometry = self._screen_rect(current.target)
        if self.canvas.geometry() != geometry:
            self.canvas.setGeometry(geometry)
            self._fit_viewport()
        self.ui.place(geometry)
        self.ui.show()
        self._refresh_preview()

    def _navigate(self, operation, destination=None):
        if not self.active or not self._allowed() or self._connection_failed:
            return None
        command = self.session.navigate(operation, destination)
        self.sync_ui()
        return command

    def _command_result(self, result):
        if self._closing:
            return
        self.session.command_result(result)
        self.sync_ui()

    def _connection_error(self, error):
        if self._closing:
            return
        self.session.disconnect()
        self._seen_shows.clear()
        self.last_error, self._connection_failed = error, True
        self.sync_ui()

    @ppt_action
    def action(self, key, anchor=None):
        if not self.active or not self._allowed():
            return
        if anchor is not None:
            self._anchor = anchor
        if key not in ("more", "preview") and self.ui.more_menu.isVisible():
            self.panel.show_only_sub(None)
        if key == "mouse":
            self.panel.show_only_sub(None)
            for preview in self.ui.previews:
                preview.hide()
            self.panel.set_drawing_mode(False)
            try:
                self._activate_show(self.session.current.target)
            except (OSError, RuntimeError):
                self.last_error = "ppt_focus_unavailable"
        elif key == "pen":
            self.panel.handle_annotate_click()
        elif key == "eraser":
            self.panel.handle_eraser_click()
        elif key in ("next", "previous", "end"):
            self._navigate(key)
        elif key == "more":
            for action in self.ui.more_menu.actions():
                original = self.panel.icon_buttons.get(action.data())
                if original is not None:
                    action.setEnabled(original.isEnabled())
            self.ui._more_anchor = anchor
            screen = self._screen_rect(self.session.current.target)
            self.ui.more_menu.set_available_height(min(nav.y() for nav in self.ui.navigation) - screen.top() - 24)
            self.panel.show_only_sub(None if self.ui.more_menu.isVisible() else self.ui.more_menu)
        elif key == "preview":
            self.panel.show_only_sub(None)
            preview = self.ui.toggle_preview(anchor)
            if preview.isVisible():
                self._preview_failed.clear()
                self._preview_timer.start()
                self._refresh_preview()
                self.panel.raise_floating(preview)
        elif key == "ppt_target":
            self.choose_target(anchor)
        elif key in ("whiteboard", "ppt_return"):
            self.detach()
            # Detaching restores the pre-show mode. Both entries promise a
            # board, so toggle only if restoration left it in desktop mode.
            if not self.canvas.whiteboard_mode:
                self.panel.toggle_whiteboard()
        elif key == "ppt_retry_save":
            self.retry_save()
        else:
            if key in ("board_style", "folder"):
                self.detach()
            original = self.panel.icon_buttons.get(key)
            if original is not None and original.isEnabled():
                original.click()
        self.sync_ui()
        if self.active:
            self.panel.bind_topmost_stack()

    def _more_actions(self):
        from main import tr
        entries = [(key, tr(label), icon) for key, icon, label, handler, mirror in
                   self.panel.ICON_ACTIONS + self.panel.ICON_WB_ACTIONS
                   if key not in ("mode", "pen", "eraser", "close")]
        entries += [("ppt_retry_save", tr("ppt_retry_save"), "save"),
                    ("ppt_target", tr("ppt_choose_target"), "folder"),
                    ("ppt_return", tr("ppt_return_board"), "whiteboard")]
        self.ui.set_more_actions(entries)
        self._update_recovery_ui()

    def floating_anchor(self, width, height, gap=6, anchor=None):
        anchor = anchor or self._anchor or self.ui.toolbars[0].buttons["more"]
        toolbar = anchor.window()
        if toolbar not in self.ui.toolbars:
            toolbar = self.ui.toolbars[0]
        screen = self._screen_rect(self.session.current.target)
        gap = max(gap, self.panel.SUBMENU_ANIMATION_OFFSET + 6)
        point = anchor.mapToGlobal(QPoint(0, 0))
        x = toolbar.geometry().right() + 1 + gap if toolbar.side == "left" else toolbar.x() - width - gap
        bottom = min(screen.bottom() - 8, *(nav.y() - 8 for nav in self.ui.navigation))
        y = max(screen.top() + 8, min(point.y(), bottom - height))
        x = max(screen.left() + 4, min(x, screen.right() - width - 4))
        return int(x), int(y)

    def _request_preview(self, slide=None):
        if not self.active or self._preview_request is not None:
            return
        current = self.session.current
        info = next(info for info in self.session.presentations if info.instance_key == current.instance_key)
        ratio = info.slide_size[1] / info.slide_size[0]
        width = min(260, max(16, round(146 / ratio)))
        height = max(16, min(2048, round(width * ratio)))
        request = PptPreviewRequest(uuid.uuid4().hex, current.target,
                                    current.slide_id if slide is None else slide, (width, height))
        self._preview_request = request
        if self.worker.request_preview(request) is False:
            self._preview_request = None

    def _preview_result(self, result):
        request = self._preview_request
        if request is None or request.request_id != result.request_id:
            return
        self._preview_request = None
        if (not self.active or self._closing or result.target != self.session.current.target
                or result.slide_id not in self.ui._pages):
            return
        image = QImage.fromData(result.png, "PNG") if not result.error_code else QImage()
        if image.isNull() or image.width() > 2048 or image.height() > 2048:
            self.last_error = "ppt_preview_unavailable"
            self._preview_failed.add(result.slide_id)
            return
        self._preview_backgrounds[result.slide_id] = image
        if result.slide_id == self.session.current.slide_id:
            self._background = image
        self._preview_signature = None
        self._refresh_preview()

    def render_preview(self, background, slide=None):
        from main import deserialize_page
        from board_view import BoardView
        if slide is None or slide == self.session.current.slide_id:
            page = self.canvas.live_page()
            transform = self.canvas.board_view.transform() if self.canvas.board_view_active else None
        else:
            record = self.session.preview_record(slide)
            page = deserialize_page(record.page)
            iw, ih = record.viewport
            width, height = self.canvas.width(), self.canvas.height()
            zoom = min(width / iw, height / ih)
            transform = BoardView((width - iw * zoom) / 2, (height - ih * zoom) / 2, zoom).transform()
        image = QImage(260, 146, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.black)
        painter = QPainter(image)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            width, height = max(1, self.canvas.width()), max(1, self.canvas.height())
            screen_scale = min(image.width() / width, image.height() / height)
            painter.translate((image.width() - width * screen_scale) / 2,
                              (image.height() - height * screen_scale) / 2)
            painter.scale(screen_scale, screen_scale)
            scale = min(width / max(1, background.width()), height / max(1, background.height()))
            bw, bh = background.width() * scale, background.height() * scale
            painter.drawImage(QRectF((width - bw) / 2, (height - bh) / 2, bw, bh), background)
            if transform is not None:
                painter.setTransform(transform, True)
            self.canvas.draw_content(painter, page["segments"], page["shapes"], page["texts"], page["images"])
        finally:
            painter.end()
        return image

    def _refresh_preview(self):
        if not self.active or not any(window.isVisible() for window in self.ui.previews):
            self._preview_timer.stop()
            return
        current = self.session.current.slide_id
        visible = {slide for preview in self.ui.previews for slide in preview.visible_slide_ids()}
        needed = [current] + [slide for slide in self.ui._pages if slide in visible and slide != current]
        for slide in needed:
            background = self._preview_backgrounds.get(slide)
            if background is None:
                if slide not in self._preview_failed:
                    self._request_preview(slide)
                continue
            signature = (self.canvas.content_revision if slide == current else None,
                         self.canvas.width(), self.canvas.height())
            if self._preview_rendered.get(slide) != signature:
                try:
                    self.ui.set_image(self.render_preview(background, slide), slide)
                    self._preview_rendered[slide] = signature
                except (OSError, ValueError, TypeError):
                    self.last_error = "ppt_preview_unavailable"
        # Keep export/pixmap memory bounded when browsing a large presentation.
        for slide in tuple(self._preview_backgrounds):
            if len(self._preview_backgrounds) <= 64:
                break
            if slide not in needed:
                self._preview_backgrounds.pop(slide, None)
                self._preview_rendered.pop(slide, None)
                self.ui.set_image(QImage(), slide)

    def detach(self):
        if self.active:
            self._ignored.add(self.session.current.target)
        self.session.disconnect()

    def choose_target(self, anchor=None):
        from main import tr
        if not self._allowed():
            return
        if self._target_menu is not None:
            self._target_menu.hide(); self._target_menu.deleteLater()
        self._target_menu = QMenu()
        self._target_menu.setWindowFlags(self._target_menu.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self._target_menu.setStyleSheet(self.panel.styleSheet())
        self.panel.lifecycle.register_teaching_window(self._target_menu)
        menu = self._target_menu
        menu.aboutToHide.connect(lambda: self.panel.lifecycle.unregister_tool_window(menu))
        shows = [info for info in self.session.presentations if info.show_hwnd is not None]
        for index, info in enumerate(shows, 1):
            action = self._target_menu.addAction(tr("ppt_slide") + f" {index} ({len(info.slide_ids)})")
            action.triggered.connect(lambda checked=False, key=info.instance_key, hwnd=info.show_hwnd:
                                     self.select_target(key, hwnd))
        if not shows:
            self._target_menu.addAction(tr("ppt_unavailable")).setEnabled(False)
        if self.session.needs_recovery:
            self._target_menu.addSeparator()
            status = self._target_menu.addAction(tr("ppt_ink_retry_needed"))
            status.setData("ppt_recovery_status")
            status.setEnabled(False)
            retry = self._target_menu.addAction(tr("ppt_retry_save"))
            retry.setData("ppt_retry_save")
            retry.triggered.connect(self.retry_save)
        point = anchor.mapToGlobal(QPoint(0, anchor.height())) if anchor is not None else self.panel.logo_window.pos()
        self._target_menu.popup(point)
        self.panel.apply_window_opacity()
        self.panel.raise_floating(self._target_menu, bind_owner=False)

    def apply_theme(self):
        self.ui.apply_theme(self.panel.theme)
        self.ui.retranslate(); self._more_actions()
        self.panel.refresh_annotate_badge(force=True)

    def shutdown(self):
        if self._closed:
            return True
        if not self._closing:
            if self.active:
                self._settle()
            if not self.save_current_page() or not self.session.retry_recovery(rebind=False):
                return False
            self._closing = True
            self._save_timer.stop(); self._preview_timer.stop()
            self.session.disconnect()
            self.ui.hide()
            if self._target_menu is not None:
                self._target_menu.hide()
        self._closed = self.worker.stop(timeout=0.1)
        return self._closed
