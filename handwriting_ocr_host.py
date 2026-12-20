# SPDX-License-Identifier: GPL-3.0-or-later
"""Selected or newly written ink, guarded optional inference and one-step conversion."""
from __future__ import annotations

import math
from PyQt6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, pyqtSlot
from PyQt6.QtGui import QColor, QImage, QPainter, QPen
from PyQt6.QtWidgets import QMessageBox

from i18n import tr
from handwriting_ocr import MAX_IMAGE_SIDE, valid_insertion_text
from handwriting_ocr_integration import HandwritingOCRAdapter


class CanvasHandwritingOCR(QObject):
    def __init__(self, panel, *, recognizer=None):
        super().__init__(panel)
        self.panel = panel
        self._context = None
        self._insertion_point = None
        self._selection_notice = None
        self._target_ids = frozenset()
        self._automatic_mode = False
        self._output_mode = "add"
        self._bounds = QRectF()
        self._applying = False
        self._custom_recognizer = recognizer is not None
        self._auto_ids = set()
        self._auto_base = None
        self._auto_attempted = None
        self._preferences_revision = 0
        backend = recognizer if recognizer is not None else panel._ensure_handwriting_components().recognize
        self.adapter = HandwritingOCRAdapter(panel, bundle_dir=panel.ocr_bundle_dir,
            is_selection_current=self.is_current, insert_text=self.insert, recognizer=backend,
            manage_window=panel.lifecycle.register_teaching_window,
            unmanage_window=panel.lifecycle.unregister_tool_window)
        self.adapter.inserted.connect(self._inserted)
        self.adapter.automatic_finished.connect(self._automatic_finished)
        self.adapter.busy_changed.connect(self._busy_changed)
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self._check_context)
        self.auto_timer = QTimer(self)
        self.auto_timer.setSingleShot(True)
        self.auto_timer.timeout.connect(self.flush_automatic)

    def token(self):
        cv = self.panel.canvas
        return (id(cv), self.panel._document_generation, cv._page_id, cv.content_revision,
                cv.whiteboard_mode, frozenset(cv.selected_ids),
                getattr(self.panel, "_ocr_selection_revision", 0), self._preferences_revision,
                self.panel.ocr_output_mode)

    def _available(self):
        return self._custom_recognizer or (self.panel.ocr_enabled and self.panel._ensure_handwriting_components().ready)

    def _automatic_allowed(self):
        cv = self.panel.canvas
        return (self.panel.ocr_enabled and self.panel.ocr_auto and self._available()
                and cv is not None and cv.draw_state == "PEN" and cv.is_drawing_mode
                and not self.panel.classisland.annotation_locked()
                and not getattr(self.panel, "_teaching_suspended", False)
                and not self.panel.lifecycle.is_background() and not self.panel.lifecycle.is_exiting())

    def _drawing(self):
        cv = self.panel.canvas
        return (cv.current_stroke_id is not None or cv._stroke_uses_delta
                or any(slot.get("current_stroke_id") is not None or slot.get("_stroke_uses_delta")
                       for slot in cv._pointer_slots.values()))

    def is_current(self, page, revision):
        return (self._context == (page, revision) and self.token() == revision and self._available()
                and (not self._automatic_mode or self._automatic_allowed())
                and not self.panel.classisland.annotation_locked()
                and not self.panel.lifecycle.is_background() and not self.panel.lifecycle.is_exiting())

    def _check_context(self):
        if self._context is not None and not self.is_current(*self._context):
            self._cancel_request()
        if self._auto_ids and (not self._automatic_allowed()
                or (not self._drawing() and self._auto_base != self.token())):
            self.cancel_automatic()
        if self._context is None and not self._auto_ids:
            self.timer.stop()

    def _render_ink(self, ids):
        cv = self.panel.canvas
        segments = [segment for segment in cv.all_segments if segment["id"] in ids]
        if not segments:
            raise ValueError(tr("ocr_select_first"))
        bounds = QRectF()
        for object_id in {segment["id"] for segment in segments}:
            rect = cv.object_bounds(object_id)
            bounds = rect if bounds.isNull() else bounds.united(rect)
        bounds = bounds.adjusted(-16, -16, 16, 16)
        if bounds.isEmpty() or not all(math.isfinite(v) for v in (bounds.x(), bounds.y(), bounds.width(), bounds.height())):
            raise ValueError(tr("ocr_selection_invalid"))
        scale = min(2.0, MAX_IMAGE_SIDE / bounds.width(), MAX_IMAGE_SIDE / bounds.height())
        image = QImage(max(1, math.ceil(bounds.width() * scale)), max(1, math.ceil(bounds.height() * scale)), QImage.Format.Format_RGB888)
        if image.isNull():
            raise ValueError(tr("ocr_selection_large"))
        image.fill(QColor("white"))
        ink = []
        for segment in segments:
            copied = dict(segment)
            copied["pen"] = QPen(segment["pen"])
            copied["pen"].setColor(QColor("black"))
            ink.append(copied)
        painter = QPainter(image)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.scale(scale, scale)
            painter.translate(-bounds.x(), -bounds.y())
            cv.draw_segments(painter, ink)
        finally:
            painter.end()
        self._bounds = bounds
        return image, QPointF(bounds.left() + 16, bounds.bottom() + 8)

    def selected_ink(self):
        return self._render_ink(self.panel.canvas.selected_ids)

    def start(self):
        if not self.panel.classisland.authorize("annotation"):
            return False
        if not self._available():
            self.panel.open_handwriting_ocr_settings()
            return False
        self.cancel_automatic()
        cv = self.panel.canvas
        cv.finish_active_ink()
        self.cancel_automatic()
        try:
            image, self._insertion_point = self.selected_ink()
        except ValueError as exc:
            self._cancel_request()
            self._show_selection_notice(str(exc))
            return False
        self._close_selection_notice()
        self._target_ids = frozenset(segment["id"] for segment in cv.all_segments if segment["id"] in cv.selected_ids)
        return self._start(image, automatic=False)

    def _start(self, image, *, automatic):
        cv = self.panel.canvas
        self._automatic_mode = automatic
        self._output_mode = self.panel.ocr_output_mode
        if self._output_mode == "replace":
            self._insertion_point = QPointF(self._bounds.left() + 16, self._bounds.top() + 16)
        self._context = (cv._page_id, self.token())
        request = self.adapter.start(image, page_id=self._context[0], revision=self._context[1],
                                     automatic=automatic, output_mode=self._output_mode)
        if request is None:
            self._context = None
            self._insertion_point = None
            self.timer.stop()
            return False
        self.timer.start()
        return True

    @property
    def pending_automatic_ids(self):
        return frozenset(self._auto_ids)

    def stroke_committed(self, stroke_id):
        if not self._automatic_allowed():
            self.cancel_automatic()
            return
        if stroke_id is None or not any(segment["id"] == stroke_id for segment in self.panel.canvas.all_segments):
            return
        if self._auto_ids and self._auto_base is not None and self._auto_base[:3] != self.token()[:3]:
            self.cancel_automatic()
        if self._context is not None:
            self._cancel_request()
        self._auto_ids.add(stroke_id)
        self._auto_attempted = None
        self._auto_base = self.token()
        self.auto_timer.start(self.panel.ocr_pause_ms)
        self.timer.start()

    def flush_automatic(self):
        self.auto_timer.stop()
        if not self._auto_ids:
            return False
        if not self._automatic_allowed() or self._auto_base != self.token():
            self.cancel_automatic()
            return False
        if self._auto_attempted == self.token():
            return False
        if self._drawing():
            self.auto_timer.start(self.panel.ocr_pause_ms)
            return False
        try:
            self._target_ids = frozenset(self._auto_ids)
            self._auto_attempted = self.token()
            image, self._insertion_point = self._render_ink(self._target_ids)
            return self._start(image, automatic=True)
        except ValueError:
            self.cancel_automatic()
            return False

    def cancel_automatic(self):
        self.auto_timer.stop()
        self._auto_ids.clear()
        self._auto_base = None
        self._auto_attempted = None
        if self._automatic_mode:
            self._cancel_request()

    def canvas_changed(self):
        if self._applying:
            return
        if self._drawing():
            self.auto_timer.stop()
            if self._context is not None:
                self._cancel_request()
        else:
            self.cancel()

    def preferences_changed(self):
        self._preferences_revision += 1
        self.cancel()

    def _show_selection_notice(self, message):
        dialog = self._selection_notice
        if dialog is None:
            dialog = QMessageBox(QMessageBox.Icon.Information, "PP-OCRv5 " + tr("ocr_title"), message,
                                 QMessageBox.StandardButton.Ok, self.panel)
            dialog.setTextFormat(Qt.TextFormat.PlainText)
            dialog.setWindowModality(Qt.WindowModality.NonModal)
            dialog.setEscapeButton(QMessageBox.StandardButton.Ok)
            self._selection_notice = dialog
            dialog.finished.connect(self._selection_notice_finished)
            self.panel.lifecycle.register_teaching_window(dialog)
        else:
            dialog.setText(message)
        # This hint must leave the selection tool usable. open()/exec() would
        # make it modal; a static message box also misses the canvas owner chain.
        dialog.show()
        self.panel.raise_floating(dialog)

    @pyqtSlot(int)
    def _selection_notice_finished(self, _code):
        dialog = self.sender()
        if self._selection_notice is dialog:
            self._selection_notice = None
        self.panel.lifecycle.unregister_tool_window(dialog)
        dialog.deleteLater()

    def _close_selection_notice(self):
        if self._selection_notice is not None:
            self._selection_notice.reject()


    def insert(self, text, page, revision):
        if not self.is_current(page, revision) or not valid_insertion_text(text):
            return False
        cv = self.panel.canvas
        snapshot = cv.capture_page()
        undo, redo, key = list(cv.undo_stack), list(cv.redo_stack), cv.last_undo_key
        selected = set(cv.selected_ids)
        self._applying = True
        try:
            cv.push_undo()
            item = cv.create_text_item(self._insertion_point, text=text)
            if item is None:
                raise ValueError("text insertion failed")
            replacing = self._output_mode == "replace"
            if replacing:
                cv.all_segments = [segment for segment in cv.all_segments if segment["id"] not in self._target_ids]
            if self._automatic_mode:
                cv.selected_ids = selected - (self._target_ids if replacing else frozenset())
                self.panel.sync_selection_controls()
                self.panel.position_selection_panel(cv.selection_bounds())
            cv.mark_content_changed(strokes_changed=replacing)
            if cv.whiteboard_mode:
                cv.save_current_page()
            self.panel.update_history_ui()
            self._auto_ids.difference_update(self._target_ids)
            self._context = None
            self.timer.stop()
            return True
        except Exception:
            cv.load_page(snapshot)
            cv.selected_ids = selected
            cv.undo_stack[:], cv.redo_stack[:], cv.last_undo_key = undo, redo, key
            cv.mark_content_changed()
            self.panel.sync_selection_controls()
            self.panel.update_history_ui()
            self._context = None
            return False
        finally:
            self._applying = False

    def _inserted(self):
        self._context = None
        if not self._auto_ids:
            self.timer.stop()

    def _automatic_finished(self, applied):
        if applied:
            self._auto_ids.difference_update(self._target_ids)
        self._context = None
        if not self._auto_ids:
            self._auto_base = None
            self.timer.stop()

    def _busy_changed(self, _busy):
        widget = self.panel.handwriting_settings_widget
        if widget is not None:
            widget.refresh()

    def show_settings(self):
        return self.panel.open_handwriting_ocr_settings()

    def _cancel_request(self):
        self._context = None
        self._insertion_point = None
        self.adapter.cancel()
        if not self._auto_ids:
            self.timer.stop()

    def cancel(self):
        self.auto_timer.stop()
        self._auto_ids.clear()
        self._auto_base = None
        self._auto_attempted = None
        self._cancel_request()
        self._close_selection_notice()

    def shutdown(self):
        self.cancel()
        return self.adapter.shutdown(0)
