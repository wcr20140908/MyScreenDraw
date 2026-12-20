# SPDX-License-Identifier: GPL-3.0-or-later
"""Fake recognizers verify Qt flow only; no model/accuracy claims."""
import threading
import time

import pytest
from PyQt6.QtCore import QThread, Qt
from i18n import tr, trf
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtWidgets import QApplication, QDialog

from handwriting_ocr import OCRCode, OCRLine, OCRResult, RuntimeStatus
import handwriting_ocr_ui as ui


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def ink():
    img = QImage(10, 10, QImage.Format.Format_ARGB32)
    img.fill(QColor("white"))
    return img


def success(text="合成\n测试", score=0.6):
    return OCRResult(OCRCode.OK, text=text, confidence=score, lines=(OCRLine(text, score),))


def wait(app, predicate, timeout=3):
    until = time.monotonic() + timeout
    while not predicate() and time.monotonic() < until:
        app.processEvents()
        time.sleep(0.005)
    app.processEvents()
    assert predicate(), "Qt worker did not finish within bounded test timeout"


def test_correction_multiline_plain_text_low_confidence_and_explicit_insert(app):
    dialog = ui.HandwritingCorrectionDialog(success(), request_id=7)
    emitted = []
    dialog.text_confirmed.connect(lambda ident, text: emitted.append((ident, text)))
    assert dialog.editor.toPlainText() == "合成\n测试"
    assert "低置信" in dialog.confidence_label.text()
    assert dialog.preservation_label.text() == tr("ocr_keep_ink")
    assert not dialog.confirmed_text
    dialog.editor.setPlainText("人工修正\n<b>只是文字</b>")
    dialog.accept()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert emitted == [(7, "人工修正\n<b>只是文字</b>")]
    assert dialog.confirmed_text == emitted[0][1]
    dialog.deleteLater()


def test_correction_cancel_empty_failed_and_expired_never_insert(app):
    for result in (success(), OCRResult(OCRCode.NO_TEXT)):
        dialog = ui.HandwritingCorrectionDialog(result)
        emitted = []
        dialog.text_confirmed.connect(lambda *args: emitted.append(args))
        dialog.reject()
        assert not emitted and not dialog.confirmed_text
        dialog.deleteLater()
    dialog = ui.HandwritingCorrectionDialog(success())
    dialog.editor.setPlainText(" \n ")
    assert not dialog.insert_button.isEnabled()
    dialog.accept()
    assert not dialog.confirmed_text
    dialog.invalidate_request()
    dialog.editor.setPlainText("编辑也不能恢复过期请求")
    dialog.accept()
    assert not dialog.confirmed_text
    dialog.deleteLater()


def test_correction_checks_request_again_at_confirmation(app):
    current = [9]
    dialog = ui.HandwritingCorrectionDialog(success(), request_id=9, is_request_current=lambda request: request == current[0])
    emitted = []
    dialog.text_confirmed.connect(lambda *args: emitted.append(args))
    current[0] = 10
    dialog.accept()
    assert not emitted and not dialog.confirmed_text
    dialog.deleteLater()


def test_worker_infers_off_gui_thread_and_snapshots_image(app, tmp_path):
    seen = []
    def recognize(img, bundle, cancel):
        seen.append(QThread.currentThread() != app.thread())
        img.fill(QColor("red"))
        return success()
    controller = ui.HandwritingOCRController(recognizer=recognize)
    results, inserted = [], []
    controller.result_ready.connect(lambda ident, result: results.append((ident, result)))
    controller.text_confirmed.connect(lambda ident, text: inserted.append((ident, text)))
    image = ink()
    request = controller.start(image, tmp_path)
    wait(app, lambda: bool(results) and not controller.busy)
    assert seen == [True] and image.pixelColor(0, 0) == QColor("white")
    assert results[0][0] == request
    assert controller.confirm_text(request, "人工修正")
    assert inserted == [(request, "人工修正")]
    assert not controller.confirm_text(request, "重复插入")
    assert controller.shutdown(1000)
    controller.deleteLater()


def test_superseded_and_cancelled_requests_drop_late_results_with_one_worker(app, tmp_path):
    started, release = threading.Event(), threading.Event()
    calls = []
    def recognize(img, bundle, cancel):
        calls.append(1)
        if len(calls) == 1:
            started.set()
            release.wait(2)
        return success(str(len(calls)))
    controller = ui.HandwritingOCRController(recognizer=recognize)
    results = []
    controller.result_ready.connect(lambda ident, result: results.append((ident, result)))
    first = controller.start(ink(), tmp_path)
    wait(app, started.is_set)
    second = controller.start(ink(), tmp_path)
    third = controller.start(ink(), tmp_path)
    assert first != second != third and len(calls) == 1
    release.set()
    wait(app, lambda: not controller.busy)
    assert [(ident, result.text) for ident, result in results] == [(third, "2")]
    assert not controller.confirm_text(first, "过期")
    controller.cancel()
    assert not controller.confirm_text(third, "已取消")
    assert controller.shutdown(1000)
    controller.deleteLater()


def test_cancel_during_native_call_suppresses_completed_text(app, tmp_path):
    started, release = threading.Event(), threading.Event()
    def recognize(*args):
        started.set()
        release.wait(2)
        return success("绝不插入")
    controller = ui.HandwritingOCRController(recognizer=recognize)
    results = []
    controller.result_ready.connect(lambda *args: results.append(args))
    controller.start(ink(), tmp_path)
    wait(app, started.is_set)
    controller.cancel()
    assert not controller.shutdown(1)
    release.set()
    wait(app, lambda: not controller.busy)
    assert not results
    assert controller.shutdown(1000)
    controller.deleteLater()


def test_worker_exception_is_safe_and_failed_result_cannot_confirm(app, tmp_path):
    def broken(*args):
        raise RuntimeError("PRIVATE_SYNTHETIC")
    controller = ui.HandwritingOCRController(recognizer=broken)
    results = []
    controller.result_ready.connect(lambda ident, result: results.append((ident, result)))
    request = controller.start(ink(), tmp_path)
    wait(app, lambda: not controller.busy and bool(results))
    assert results[0][1].code == OCRCode.INFERENCE_FAILED
    assert "PRIVATE" not in results[0][1].message
    assert not controller.confirm_text(request, "fake")
    assert controller.shutdown(1000)
    controller.deleteLater()


def test_settings_reports_missing_runtime_and_never_installs_or_claims_verified(app, tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "probe_runtime", lambda: RuntimeStatus(False, OCRCode.DEPENDENCY_MISSING))
    dialog = ui.HandwritingOCRSettingsDialog(str(tmp_path))
    assert "未就绪" in dialog.runtime_label.text()
    assert "rapidocr==3.10.0" in dialog.runtime_label.text()
    assert "未验证" in dialog.model_label.text()
    assert dialog.selected_bundle_dir == str(tmp_path)
    assert not hasattr(dialog, "install_button")
    dialog.deleteLater()


def test_controller_destruction_cancels_and_keeps_native_worker_alive_until_finish(app, tmp_path):
    from PyQt6 import sip
    from PyQt6.QtCore import QCoreApplication, QEvent
    started, release, cancelled = threading.Event(), threading.Event(), threading.Event()
    def recognize(img, bundle, cancel):
        started.set()
        release.wait(2)
        if cancel.is_set():
            cancelled.set()
        return success("late")
    controller = ui.HandwritingOCRController(recognizer=recognize)
    controller.start(ink(), tmp_path)
    wait(app, started.is_set)
    controller.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert sip.isdeleted(controller)
    release.set()
    wait(app, lambda: cancelled.is_set() and not ui._LIVE_WORKERS)


def test_request_guard_exception_fails_closed_in_qt_confirmation(app):
    def broken_guard(request):
        raise RuntimeError("page already closed")
    dialog = ui.HandwritingCorrectionDialog(success(), is_request_current=broken_guard)
    emitted = []
    dialog.text_confirmed.connect(lambda *args: emitted.append(args))
    dialog.accept()
    assert not emitted and not dialog.confirmed_text
    dialog.deleteLater()


@pytest.mark.parametrize("language", ["zh", "en", "zh_TW"])
def test_settings_invalid_directory_cannot_be_accepted_and_valid_only_configures(
        app, tmp_path, monkeypatch, language):
    import i18n
    monkeypatch.setattr(i18n, "CURRENT", language)
    dialog = ui.HandwritingOCRSettingsDialog("https://example.invalid/models")
    dialog.accept()
    assert dialog.result() != QDialog.DialogCode.Accepted
    assert dialog.model_label.text() == tr("ocr_local_only")
    dialog.bundle_edit.setText(str(tmp_path))
    dialog.accept()
    assert dialog.result() != QDialog.DialogCode.Accepted
    assert dialog.model_label.text() == tr("ocr_folder_missing")
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    changed = []
    dialog.bundle_edit.textChanged.connect(changed.append)
    dialog.accept()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert not changed  # The same path becomes valid without a textChanged signal.
    assert dialog.selected_bundle_dir == str(tmp_path.resolve())
    # Presence configures a folder; it does NOT verify models or inference.
    assert dialog.model_label.text() == tr("ocr_model_configured")
    dialog.deleteLater()


def test_correction_previews_only_supplied_ink_flattened_on_white(app):
    image = QImage(10, 10, QImage.Format.Format_ARGB32)
    image.fill(QColor("transparent"))
    image.setPixelColor(6, 6, QColor("black"))
    dialog = ui.HandwritingCorrectionDialog(success(), selected_ink=image)
    preview = dialog.ink_preview.pixmap().toImage()
    assert preview.pixelColor(0, 0) == QColor("white")
    assert preview.pixelColor(6, 6) == QColor("black")
    assert image.pixelColor(0, 0).alpha() == 0
    dialog.deleteLater()


def test_settings_runtime_location_is_read_only_not_a_python_shell_entry(app):
    import sys
    dialog = ui.HandwritingOCRSettingsDialog()
    assert sys.prefix in dialog.runtime_path_label.text()
    assert dialog.runtime_path_label.text() == trf("ocr_runtime_path", path=sys.prefix)
    assert dialog.runtime_path_label.textFormat() == Qt.TextFormat.PlainText
    assert not hasattr(dialog, "interpreter_edit")
    dialog.deleteLater()
