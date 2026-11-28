# SPDX-License-Identifier: GPL-3.0-or-later
"""PyQt6 worker and human correction UI; no document/canvas mutations.

Integration: start an ink-only QImage on HandwritingOCRController. Connect
result_ready(request_id, OCRResult) to a HandwritingCorrectionDialog, passing
is_request_current=controller.is_current. Connect dialog.text_confirmed to
controller.confirm_text, and ONLY controller.text_confirmed to the host's
insertion operation. Host owns selection revision checks, ink preservation,
undo and persistence. Call cancel() when selection/document changes, and
shutdown(timeout_ms) before destroying the application. Never terminate a
native inference thread. Settings dialog returns a path, never installs runtime.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
import threading
from typing import Callable

from PyQt6.QtCore import QObject, QThread, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)

from handwriting_ocr import (
    MAX_TEXT_CHARS, OCRCode, OCRResult, _prepare_image, probe_runtime, recognize, valid_insertion_text,
)

# Parentless running threads must outlive a closing controller/widget. Completion
# releases them on the GUI thread. The host should still wait at final shutdown.
_LIVE_WORKERS: set[OCRWorker] = set()


class OCRWorker(QThread):
    result_ready = pyqtSignal(int, object)

    def __init__(self, request_id: int, image: QImage, bundle_dir, *, recognizer=recognize):
        super().__init__()
        self.request_id = request_id
        self.cancel_event = threading.Event()
        self._image = image.copy() if isinstance(image, QImage) else image
        self._bundle_dir = bundle_dir
        self._recognizer = recognizer

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        try:
            result = self._recognizer(self._image, self._bundle_dir, self.cancel_event)
            if not isinstance(result, OCRResult):
                result = OCRResult(OCRCode.INFERENCE_FAILED)
        except Exception:
            result = OCRResult(OCRCode.INFERENCE_FAILED)
        finally:
            self._image = None
        if not self.cancel_event.is_set() and not result.cancelled:
            self.result_ready.emit(self.request_id, result)


def _release_worker(worker: OCRWorker) -> None:
    _LIVE_WORKERS.discard(worker)
    worker.deleteLater()


class HandwritingOCRController(QObject):
    """Latest-request-only queue with at most one running worker per controller."""
    result_ready = pyqtSignal(int, object)
    text_confirmed = pyqtSignal(int, str)
    busy_changed = pyqtSignal(bool)

    def __init__(self, parent: QObject | None = None, *, recognizer=recognize):
        super().__init__(parent)
        self._recognizer = recognizer
        self._sequence = 0
        self._current_id = None
        self._result_id = None
        self._worker = None
        self._pending = None
        self._busy = False
        self._closed = False
        # This callback holds no widget/controller reference and needs no GUI slot.
        self._cancel_events = set()
        self.destroyed.connect(lambda _object=None, events=self._cancel_events: [event.set() for event in events])

    @property
    def busy(self) -> bool:
        return self._busy

    @property
    def current_request_id(self) -> int | None:
        return self._current_id

    def is_current(self, request_id: int) -> bool:
        return not self._closed and request_id == self._current_id

    def _set_busy(self, value: bool) -> None:
        if self._busy != value:
            self._busy = value
            self.busy_changed.emit(value)

    def start(self, image: QImage, bundle_dir) -> int:
        if self._closed:
            raise RuntimeError("离线识别控制器已关闭。")
        self._sequence += 1
        request_id = self._sequence
        self._current_id, self._result_id = request_id, None
        self._pending = (request_id, image.copy() if isinstance(image, QImage) else image, bundle_dir)
        if self._worker is not None:
            self._worker.cancel()
        else:
            self._start_pending()
        return request_id

    def _start_pending(self) -> None:
        if self._pending is None or self._closed:
            self._set_busy(False)
            return
        request_id, image, bundle_dir = self._pending
        self._pending = None
        worker = OCRWorker(request_id, image, bundle_dir, recognizer=self._recognizer)
        self._worker = worker
        _LIVE_WORKERS.add(worker)
        worker.result_ready.connect(self._receive_result, Qt.ConnectionType.QueuedConnection)
        worker.finished.connect(self._worker_finished, Qt.ConnectionType.QueuedConnection)
        worker.finished.connect(lambda worker=worker: _release_worker(worker))
        self._cancel_events.add(worker.cancel_event)
        worker.finished.connect(lambda events=self._cancel_events, event=worker.cancel_event: events.discard(event))
        self._set_busy(True)
        worker.start()

    @pyqtSlot(int, object)
    def _receive_result(self, request_id: int, result: OCRResult) -> None:
        if not self.is_current(request_id) or result.cancelled:
            return
        self._result_id = request_id if result.ok else None
        self.result_ready.emit(request_id, result)

    @pyqtSlot()
    def _worker_finished(self) -> None:
        self._worker = None
        if self._pending is not None and not self._closed:
            self._start_pending()
        else:
            self._set_busy(False)

    def cancel(self) -> None:
        self._current_id, self._result_id, self._pending = None, None, None
        if self._worker is not None:
            self._worker.cancel()

    @pyqtSlot(int, str, result=bool)
    def confirm_text(self, request_id: int, text: str) -> bool:
        if not self.is_current(request_id) or request_id != self._result_id or not valid_insertion_text(text):
            return False
        self._current_id, self._result_id = None, None
        self.text_confirmed.emit(request_id, text)
        return True

    def shutdown(self, timeout_ms: int = 0) -> bool:
        """Cancel and bounded wait; False means a native inference is still alive.

        Do not destroy the Qt application on False; allow completion or wait again.
        UI callers should normally cancel without waiting and use busy_changed.
        """
        self._closed = True
        self.cancel()
        worker = self._worker
        if worker is None:
            return True
        if timeout_ms < 0:
            raise ValueError("timeout_ms must be non-negative")
        return worker.wait(timeout_ms)


class HandwritingCorrectionDialog(QDialog):
    text_confirmed = pyqtSignal(int, str)

    def __init__(self, result: OCRResult, parent: QWidget | None = None, *,
                 request_id: int = 0, is_request_current: Callable[[int], bool] | None = None,
                 selected_ink: QImage | None = None):
        super().__init__(parent)
        self.setWindowTitle("手写识别 · 人工校正")
        self.resize(560, 390)
        self._ocr_result = result
        self.request_id = request_id
        self._is_request_current = is_request_current
        self._active = True
        self._confirmed_text = ""
        self._emitted = False
        layout = QVBoxLayout(self)
        self.ink_preview = QLabel(self)
        self.ink_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ink_preview.setAccessibleName("所选原笔迹（白底预览）")
        if selected_ink is not None:
            try:
                preview = _prepare_image(selected_ink)
                pixmap = QPixmap.fromImage(preview)
                if pixmap.width() > 500 or pixmap.height() > 120:
                    pixmap = pixmap.scaled(500, 120, Qt.AspectRatioMode.KeepAspectRatio,
                                           Qt.TransformationMode.SmoothTransformation)
                self.ink_preview.setPixmap(pixmap)
                layout.addWidget(self.ink_preview)
            except (TypeError, ValueError):
                self.ink_preview.hide()
        else:
            self.ink_preview.hide()
        self.confidence_label = QLabel(self)
        self.confidence_label.setTextFormat(Qt.TextFormat.PlainText)
        self.confidence_label.setWordWrap(True)
        if result.ok:
            value = "未提供" if result.confidence is None else f"{result.confidence:.0%}"
            warning = "低置信度：请逐字核对。" if result.low_confidence else "请人工核对。"
            self.confidence_label.setText(f"模型平均置信度：{value}（不代表正确率）。{warning}")
        else:
            self.confidence_label.setText(result.message)
        layout.addWidget(self.confidence_label)
        self.editor = QPlainTextEdit(self)
        self.editor.setPlaceholderText("请核对中文、英文、数字和标点；可编辑多行文字")
        self.editor.setPlainText(result.text if result.ok else "")
        self.editor.setEnabled(result.ok)
        layout.addWidget(self.editor, 1)
        self.validation_label = QLabel(self)
        self.validation_label.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.validation_label)
        self.preservation_label = QLabel("确认后仅插入文字，原笔迹保留；取消不会修改文档。", self)
        self.preservation_label.setWordWrap(True)
        layout.addWidget(self.preservation_label)
        buttons = QDialogButtonBox(self)
        self.insert_button = buttons.addButton("确认插入", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("取消", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.editor.textChanged.connect(self._update_validation)
        self._update_validation()

    @property
    def confirmed_text(self) -> str:
        return self._confirmed_text if self.result() == QDialog.DialogCode.Accepted else ""

    def _update_validation(self) -> None:
        text = self.editor.toPlainText()
        valid = self._active and self._ocr_result.ok and valid_insertion_text(text) and not self._emitted
        self.insert_button.setEnabled(valid)
        self.validation_label.setText(f"文字最多 {MAX_TEXT_CHARS} 字符。" if len(text) > MAX_TEXT_CHARS else "")

    def set_output_mode(self, mode):
        replacing = mode == "replace"
        self.preservation_label.setText("确认后将所选原笔迹替换为文本；取消不修改文档，替换可撤销。" if replacing
                                       else "确认后仅插入文字，原笔迹保留；取消不会修改文档。")
        self.insert_button.setText("确认替换" if replacing else "确认插入")

    def invalidate_request(self) -> None:
        self._active = False
        self._confirmed_text = ""
        self._update_validation()
        self.reject()

    def accept(self) -> None:
        if not self._active or self._emitted or not self._ocr_result.ok:
            return
        try:
            current = self._is_request_current is None or self._is_request_current(self.request_id)
        except Exception:
            current = False  # A closing page/host callback must fail closed, never escape a Qt slot.
        if not current:
            self.invalidate_request()
            return
        text = self.editor.toPlainText()
        if not valid_insertion_text(text):
            self._update_validation()
            return
        self._confirmed_text = text
        self._emitted = True
        super().accept()
        self.text_confirmed.emit(self.request_id, text)

    def reject(self) -> None:
        self._active = False
        self._confirmed_text = ""
        super().reject()


class HandwritingOCRSettingsDialog(QDialog):
    """Configuration only; installed distributions are NOT model acceptance."""
    def __init__(self, bundle_dir: str = "", parent: QWidget | None = None, *, prepare_dialog=None):
        super().__init__(parent)
        self._prepare_dialog = prepare_dialog
        self._directory_picker = None
        self.finished.connect(self._close_directory_picker)
        self.setWindowTitle("离线手写识别 · 运行环境与模型")
        self.resize(600, 300)
        layout = QVBoxLayout(self)
        self.runtime_label = QLabel(self)
        self.runtime_label.setTextFormat(Qt.TextFormat.PlainText)
        self.runtime_label.setWordWrap(True)
        layout.addWidget(self.runtime_label)
        self.refresh_runtime()
        self.runtime_path_label = QLabel(f"当前进程的受信 Python runtime 目录：{sys.prefix}\n"
                                        "不切换解释器、不执行自定义脚本；独立 runtime 须由管理员用受信 Python 启动程序。", self)
        self.runtime_path_label.setTextFormat(Qt.TextFormat.PlainText)
        self.runtime_path_label.setWordWrap(True)
        layout.addWidget(self.runtime_path_label)
        explanation = QLabel("可选运行依赖：numpy + rapidocr==3.10.0 + onnxruntime。\n请由管理员在程序使用的 Python 环境中准备依赖；本程序不会安装或下载。", self)
        explanation.setWordWrap(True)
        layout.addWidget(explanation)
        layout.addWidget(QLabel("已验收的本地 PP-OCRv5 模型包目录（含 manifest.json）：", self))
        row = QHBoxLayout()
        self.bundle_edit = QLineEdit(str(bundle_dir), self)
        self.bundle_edit.setPlaceholderText("选择本地模型包目录")
        row.addWidget(self.bundle_edit, 1)
        browse = QPushButton("浏览…", self)
        browse.clicked.connect(self._browse)
        row.addWidget(browse)
        layout.addLayout(row)
        self.model_label = QLabel("模型未验证；目录配置不是验收，识别前将校验所有 SHA256。", self)
        self.model_label.setWordWrap(True)
        layout.addWidget(self.model_label)
        layout.addWidget(QLabel("仅处理选中的笔迹图像，不抓桌面/背景；原笔迹保留。", self))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, parent=self)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("使用此目录")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.bundle_edit.textChanged.connect(lambda: self.model_label.setText("模型未验证；识别前将校验所有 SHA256。"))

    @property
    def selected_bundle_dir(self) -> str:
        return self.bundle_edit.text().strip()

    def refresh_runtime(self) -> None:
        status = probe_runtime()
        if status.available:
            self.runtime_label.setText(f"rapidocr {status.rapidocr_version} / onnxruntime {status.onnxruntime_version}\n{status.message}")
        else:
            self.runtime_label.setText(status.message)

    def _browse(self) -> None:
        if self._directory_picker is not None:
            self._directory_picker.show()
            self._directory_picker.raise_()
            return
        # A native static picker has no QWidget in the host's stacking chain.
        # Keep this explicit directory dialog managed above the model settings.
        picker = QFileDialog(self, "选择离线 PP-OCRv5 模型包", self.selected_bundle_dir)
        picker.setOption(QFileDialog.Option.DontUseNativeDialog, True)
        picker.setOption(QFileDialog.Option.ShowDirsOnly, True)
        picker.setFileMode(QFileDialog.FileMode.Directory)
        self._directory_picker = picker
        picker.finished.connect(self._directory_finished)
        if self._prepare_dialog is not None:
            self._prepare_dialog(picker)
        picker.open()

    @pyqtSlot(int)
    def _directory_finished(self, code):
        picker = self.sender()
        if code == QDialog.DialogCode.Accepted and picker.selectedFiles():
            self.bundle_edit.setText(picker.selectedFiles()[0])
        if self._directory_picker is picker:
            self._directory_picker = None
        picker.deleteLater()

    @pyqtSlot(int)
    def _close_directory_picker(self, _code):
        if self._directory_picker is not None:
            self._directory_picker.reject()

    def accept(self) -> None:
        raw = self.selected_bundle_dir
        if not raw or raw.startswith(("\\\\", "//")) or "://" in raw:
            self.model_label.setText("请选择本地目录；不接受 URL 或网络共享。模型未验证。")
            return
        try:
            path = Path(raw).expanduser().resolve(strict=True)
            if not path.is_dir() or not (path / "manifest.json").is_file():
                raise ValueError()
        except (OSError, ValueError):
            self.model_label.setText("目录或 manifest.json 不存在。模型未验证，识别未就绪。")
            return
        self.bundle_edit.setText(os.fspath(path))
        super().accept()


class HandwritingOCRProgressDialog(QDialog):
    """Modeless progress/cancel UI; never forcibly terminates native inference."""
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("离线手写识别")
        layout = QVBoxLayout(self)
        message = QLabel("正在校验本地模型并识别选中笔迹，不联网。\n"
                         "取消后不会插入迟到结果；原笔迹保留。\n"
                         "底层 CPU 推理可能需要完成当前调用才能退出。", self)
        message.setWordWrap(True)
        layout.addWidget(message)
        self.cancel_button = QPushButton("取消识别", self)
        self.cancel_button.clicked.connect(self.reject)
        layout.addWidget(self.cancel_button)
