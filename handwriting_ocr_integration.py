# SPDX-License-Identifier: GPL-3.0-or-later
"""Host adapter for offline OCR; no main.py imports or document mutations.

Construct on the GUI thread and retain one adapter on the host::

    adapter = HandwritingOCRAdapter(
        window, bundle_dir=local_models,
        is_selection_current=lambda page, revision: host_still_matches(page, revision),
        insert_text=lambda text, page, revision: host_insert_plain_text(text, page, revision))
    adapter.start(selected_ink_qimage, page_id=page_token, revision=selection_revision)

The host supplies ONLY selected ink (never a screen/background image). Page and
revision tokens must be stable immutable values; advance revision on selection,
ink, page, document or insertion-target changes, including undo/redo. The guard
is mandatory and called before work, before review, and immediately before the
insertion callback. The callback runs synchronously on the GUI thread and must
check its tokens again if it queues insertion. It owns plain-text insertion,
undo and persistence, and MUST NOT remove the original ink. Returning False
means the host declined insertion; exceptions are suppressed with a fixed safe
status and never retried. No text or image is logged, persisted or telemetered.

Call cancel() on host context changes. shutdown(timeout_ms) returns False while
a cooperative native call is still running: defer application exit and retry
after busy_changed(False); never QThread.terminate(). This adapter does not
persist settings or launch external interpreters. Configure models with the
standalone settings dialog, not a widened main settings page. The runtime is
only the current trusted Python process; dependencies are never auto-installed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from PyQt6.QtCore import QObject, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QDialog, QWidget

from handwriting_ocr import OCRCode, OCRResult, _prepare_image, recognize
from handwriting_ocr_ui import (
    HandwritingCorrectionDialog, HandwritingOCRController,
    HandwritingOCRProgressDialog, HandwritingOCRSettingsDialog,
)

STALE_MESSAGE = "页面或选中笔迹已变化，未插入识别文字；原笔迹保留。"
INSERT_FAILED_MESSAGE = "文档未接受文字插入；原笔迹保留，请手动输入。"


@dataclass(frozen=True)
class _SelectionContext:
    page_id: object = field(repr=False)
    revision: object = field(repr=False)


class HandwritingOCRAdapter(QObject):
    """Explicit human review plus latest-page/revision-only host insertion."""
    status_changed = pyqtSignal(str)  # Fixed safe messages only, never recognized text.
    busy_changed = pyqtSignal(bool)
    inserted = pyqtSignal()  # Notification with no content.
    review_closed = pyqtSignal(bool)
    automatic_finished = pyqtSignal(bool)
    settings_changed = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None, *, bundle_dir="",
                 is_selection_current: Callable[[object, object], bool],
                 insert_text: Callable[[str, object, object], object],
                 recognizer=recognize, manage_window=None, unmanage_window=None):
        if not callable(is_selection_current) or not callable(insert_text):
            raise TypeError("需要页面/修订检查与文字插入 callback。")
        super().__init__(parent)
        self.bundle_dir = bundle_dir
        self._guard = is_selection_current
        self._insert_callback = insert_text
        self._manage_window = manage_window
        self._unmanage_window = unmanage_window
        self._context = None
        self._request_id = None
        self._selected_ink = None
        self._correction = None
        self._progress = None
        self._settings = None
        self._automatic = False
        self._output_mode = "add"
        self._insertion_succeeded = False
        self._review_generation = 0
        self._review_result = None
        self._review_timer = QTimer(self)
        self._review_timer.setSingleShot(True)
        self._review_timer.timeout.connect(self._emit_review_closed)
        self.controller = HandwritingOCRController(self, recognizer=recognizer)
        self.controller.result_ready.connect(self._on_result)
        self.controller.text_confirmed.connect(self._insert)
        # Signal-to-signal connection is disconnected by Qt when the adapter dies.
        self.controller.busy_changed.connect(self.busy_changed)

    def _prepare_dialog(self, dialog):
        # Join the host's canvas owner/heartbeat chain BEFORE the first Show.
        # Plain Qt parenting alone does not put a dialog above a topmost canvas.
        if self._manage_window is not None:
            self._manage_window(dialog)
            dialog.finished.connect(self._unmanage_dialog)

    @pyqtSlot(int)
    def _unmanage_dialog(self, _code):
        if self._unmanage_window is not None:
            self._unmanage_window(self.sender())

    @property
    def busy(self) -> bool:
        return self.controller.busy

    @property
    def correction_dialog(self) -> HandwritingCorrectionDialog | None:
        return self._correction

    @property
    def progress_dialog(self) -> HandwritingOCRProgressDialog | None:
        return self._progress

    def _context_is_current(self, context) -> bool:
        if context is None:
            return False
        try:
            return bool(self._guard(context.page_id, context.revision))
        except Exception:
            return False

    def is_request_current(self, request_id: int) -> bool:
        return (request_id == self._request_id and self.controller.is_current(request_id)
                and self._context_is_current(self._context))

    def start(self, selected_ink: QImage, *, page_id, revision, automatic=False, output_mode="add") -> int | None:
        """Snapshot selected ink; open cancellable progress UI, then human review."""
        self._review_generation += 1
        self._review_timer.stop()
        self._review_result = None
        self.cancel(_notify_review=False)
        context = _SelectionContext(page_id, revision)
        if not self._context_is_current(context):
            self.status_changed.emit(STALE_MESSAGE)
            return None
        try:
            prepared = _prepare_image(selected_ink)
        except (TypeError, ValueError):
            self.status_changed.emit(OCRResult(OCRCode.INVALID_IMAGE).message)
            return None
        self._context, self._selected_ink = context, prepared
        self._automatic = bool(automatic)
        self._insertion_succeeded = False
        self._output_mode = output_mode if output_mode in ("add", "replace") else "add"
        self._request_id = self.controller.start(prepared, self.bundle_dir)
        if not self._automatic:
            self._progress = HandwritingOCRProgressDialog(self.parent())
            self._progress.rejected.connect(self.cancel)
            self._prepare_dialog(self._progress)
            self._progress.show()
        self.status_changed.emit("正在本地校验与识别选中笔迹；原笔迹保留。")
        return self._request_id

    def _close_progress(self) -> None:
        dialog, self._progress = self._progress, None
        if dialog is not None:
            dialog.accept()  # Internal closure is not the user's cancellation.
            dialog.deleteLater()

    @pyqtSlot(int, object)
    def _on_result(self, request_id: int, result: OCRResult) -> None:
        if not self.is_request_current(request_id):
            self.cancel()
            self.status_changed.emit(STALE_MESSAGE)
            return
        self._close_progress()
        if self._automatic:
            if (result.ok and not result.low_confidence and result.ink_coverage is not None
                    and result.ink_coverage >= .9):
                self._insertion_succeeded = False
                self.controller.confirm_text(request_id, result.text)
                self.automatic_finished.emit(self._insertion_succeeded)
            else:
                self.cancel()
                self.status_changed.emit("自动识别结果不确定；原笔迹保留，可框选后点“识”校对。")
                self.automatic_finished.emit(False)
            return
        self.status_changed.emit(result.message)
        dialog = HandwritingCorrectionDialog(result, self.parent(), request_id=request_id,
            is_request_current=self.is_request_current, selected_ink=self._selected_ink)
        self._selected_ink = None
        self._correction = dialog
        dialog._review_generation = self._review_generation
        dialog.set_output_mode(self._output_mode)
        dialog.text_confirmed.connect(self.controller.confirm_text)
        dialog.finished.connect(self._review_finished)
        self._prepare_dialog(dialog)
        dialog.open()

    @pyqtSlot(int)
    def _review_finished(self, code: int) -> None:
        dialog = self.sender()
        if self._correction is dialog:
            self._correction = None
            if code != QDialog.DialogCode.Accepted:
                self.controller.cancel()
                self._context, self._request_id, self._selected_ink = None, None, None
        dialog.deleteLater()
        # QDialog.finished precedes text_confirmed in the correction dialog.
        # Wait until its accepted text has reached the canvas before reporting.
        if dialog._review_generation == self._review_generation:
            self._review_result = (self._review_generation, code == QDialog.DialogCode.Accepted)
            self._review_timer.start(0)

    def _emit_review_closed(self):
        result, self._review_result = self._review_result, None
        if result is not None and result[0] == self._review_generation:
            self.review_closed.emit(result[1] and self._insertion_succeeded)

    @pyqtSlot(int, str)
    def _insert(self, request_id: int, text: str) -> None:
        # Controller consumes its id BEFORE emitting; check the host context
        # independently here. Consume ours too, even if the callback fails.
        context = self._context
        current = request_id == self._request_id and self._context_is_current(context)
        self._context, self._request_id, self._selected_ink = None, None, None
        if not current:
            self.status_changed.emit(STALE_MESSAGE)
            return
        try:
            accepted = self._insert_callback(text, context.page_id, context.revision)
        except Exception:
            self.status_changed.emit(INSERT_FAILED_MESSAGE)
            return
        if accepted is False:
            self.status_changed.emit(INSERT_FAILED_MESSAGE)
            return
        self._insertion_succeeded = True
        self.status_changed.emit("已替换所选笔迹为文本，可撤销。" if self._output_mode == "replace" else "已插入识别文本；原笔迹保留。")
        self.inserted.emit()

    @pyqtSlot()
    def cancel(self, *, _notify_review=True) -> None:
        pending_manual = self._context is not None and not self._automatic
        self.controller.cancel()
        self._context, self._request_id, self._selected_ink = None, None, None
        self._close_progress()
        dialog, self._correction = self._correction, None
        if dialog is not None:
            dialog.invalidate_request()
        elif pending_manual and _notify_review:
            self._review_result = (self._review_generation, False)
            self._review_timer.start(0)
        self.status_changed.emit(OCRResult(OCRCode.CANCELLED).message)

    def show_settings(self) -> HandwritingOCRSettingsDialog:
        """Standalone dialog; accepted directory is configuration, not readiness."""
        if self._settings is not None:
            self._settings.show()
            self._settings.raise_()
            return self._settings
        dialog = HandwritingOCRSettingsDialog(str(self.bundle_dir), self.parent(),
                                             prepare_dialog=self._prepare_dialog)
        self._settings = dialog
        dialog.finished.connect(self._settings_finished)
        self._prepare_dialog(dialog)
        dialog.open()
        return dialog

    @pyqtSlot(int)
    def _settings_finished(self, code: int) -> None:
        dialog = self.sender()
        if code == QDialog.DialogCode.Accepted:
            self.cancel()
            self.bundle_dir = dialog.selected_bundle_dir
            self.settings_changed.emit(str(self.bundle_dir))
            self.status_changed.emit("已配置模型目录；模型与实际推理尚未验证。")
        self._settings = None
        dialog.deleteLater()

    def shutdown(self, timeout_ms: int = 0) -> bool:
        self.cancel()
        if self._settings is not None:
            self._settings.reject()
        return self.controller.shutdown(timeout_ms)
