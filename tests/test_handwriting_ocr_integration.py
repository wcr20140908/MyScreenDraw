# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic ink/fake recognizers test host integration, NOT actual PP-OCRv5 inference."""
import threading
import time

import pytest
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtWidgets import QApplication, QDialog

import handwriting_ocr_integration as integration
from handwriting_ocr import OCRCode, OCRResult


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def ink():
    image = QImage(24, 16, QImage.Format.Format_ARGB32)
    image.fill(QColor("transparent"))
    image.setPixelColor(7, 8, QColor("black"))
    return image


def wait(app, predicate, timeout=3):
    until = time.monotonic() + timeout
    while not predicate() and time.monotonic() < until:
        app.processEvents()
        time.sleep(0.005)
    app.processEvents()
    assert predicate()


def adapter(app, *, recognizer=None, guard=None, insert=None):
    calls, current = [], ["page-a", 4]
    obj = integration.HandwritingOCRAdapter(
        bundle_dir="synthetic-local-bundle",
        is_selection_current=guard or (lambda page, revision: [page, revision] == current),
        insert_text=insert or (lambda text, page, revision: calls.append((text, page, revision))),
        recognizer=recognizer or (lambda *args: OCRResult(OCRCode.OK, "合成候选", 0.9)),
    )
    return obj, calls, current


def cleanup(app, obj):
    assert obj.shutdown(1000)
    app.processEvents()
    obj.deleteLater()
    app.processEvents()


def test_adapter_only_inserts_human_confirmed_text_once_and_keeps_ink(app):
    obj, calls, current = adapter(app)
    original = ink()
    request = obj.start(original, page_id=current[0], revision=current[1])
    assert request is not None and not calls
    wait(app, lambda: obj.correction_dialog is not None)
    dialog = obj.correction_dialog
    assert dialog.ink_preview.pixmap() is not None
    assert original.pixelColor(7, 8) == QColor("black")
    dialog.editor.setPlainText("人工校正\n<b>纯文字</b>")
    dialog.accept()
    assert calls == [("人工校正\n<b>纯文字</b>", "page-a", 4)]
    assert not obj.controller.confirm_text(request, "重复")
    assert original.pixelColor(7, 8) == QColor("black")
    cleanup(app, obj)


def test_review_completion_waits_for_insert_and_does_not_leak_to_new_request(app):
    obj, calls, current = adapter(app)
    completed = []
    obj.review_closed.connect(completed.append)
    obj.start(ink(), page_id=current[0], revision=current[1])
    wait(app, lambda: obj.correction_dialog is not None)
    obj.correction_dialog.accept()
    assert calls and not completed
    obj.start(ink(), page_id=current[0], revision=current[1])
    wait(app, lambda: obj.correction_dialog is not None)
    assert not completed
    obj.correction_dialog.reject()
    wait(app, lambda: completed == [False])
    obj.start(ink(), page_id=current[0], revision=current[1])
    wait(app, lambda: obj.correction_dialog is not None)
    obj.correction_dialog.accept()
    wait(app, lambda: completed == [False, True])
    cleanup(app, obj)


@pytest.mark.parametrize("change", [("page-b", 4), ("page-a", 5)])
def test_adapter_stale_page_or_revision_before_review_drops_result(app, change):
    started, release = threading.Event(), threading.Event()
    def recognize(*args):
        started.set()
        release.wait(2)
        return OCRResult(OCRCode.OK, "过期候选", 0.9)
    obj, calls, current = adapter(app, recognizer=recognize)
    obj.start(ink(), page_id="page-a", revision=4)
    wait(app, started.is_set)
    current[:] = change
    release.set()
    wait(app, lambda: not obj.busy)
    assert not calls and obj.correction_dialog is None
    cleanup(app, obj)


@pytest.mark.parametrize("change", [("page-b", 4), ("page-a", 5)])
def test_adapter_rechecks_selection_at_human_confirmation(app, change):
    obj, calls, current = adapter(app)
    obj.start(ink(), page_id="page-a", revision=4)
    wait(app, lambda: obj.correction_dialog is not None)
    dialog = obj.correction_dialog
    current[:] = change
    dialog.accept()
    assert not calls and not dialog.confirmed_text
    cleanup(app, obj)


def test_adapter_guard_exception_never_escapes_or_starts_worker(app):
    def guard(*args):
        raise RuntimeError("PRIVATE_SELECTION")
    obj, calls, _ = adapter(app, guard=guard)
    statuses = []
    obj.status_changed.connect(statuses.append)
    assert obj.start(ink(), page_id="page-a", revision=4) is None
    assert not obj.busy and not calls
    assert statuses and "PRIVATE" not in "".join(statuses)
    cleanup(app, obj)


def test_adapter_cancel_button_is_cooperative_and_suppresses_late_result(app):
    started, release, cancelled = threading.Event(), threading.Event(), threading.Event()
    def recognize(image, path, cancel):
        started.set()
        release.wait(2)
        if cancel.is_set():
            cancelled.set()
        return OCRResult(OCRCode.OK, "不能插入", 0.9)
    obj, calls, _ = adapter(app, recognizer=recognize)
    completed = []
    obj.review_closed.connect(completed.append)
    obj.start(ink(), page_id="page-a", revision=4)
    wait(app, started.is_set)
    obj.progress_dialog.cancel_button.click()
    assert obj.progress_dialog is None
    assert not obj.shutdown(1)
    release.set()
    wait(app, lambda: not obj.busy)
    assert cancelled.is_set() and not calls and obj.correction_dialog is None
    assert completed == [False]
    cleanup(app, obj)


def test_new_selection_invalidates_old_review_and_reject_closes_request(app):
    obj, calls, current = adapter(app)
    first = obj.start(ink(), page_id="page-a", revision=4)
    wait(app, lambda: obj.correction_dialog is not None)
    old = obj.correction_dialog
    current[1] = 5
    second = obj.start(ink(), page_id="page-a", revision=5)
    assert first != second and old.result() != QDialog.DialogCode.Accepted
    wait(app, lambda: obj.correction_dialog is not None)
    obj.correction_dialog.reject()
    assert not calls and not obj.controller.is_current(second)
    cleanup(app, obj)


@pytest.mark.parametrize("code", [OCRCode.DEPENDENCY_MISSING, OCRCode.INVALID_BUNDLE, OCRCode.NO_TEXT, OCRCode.INFERENCE_FAILED])
def test_failure_is_visible_but_cannot_be_confirmed_as_real_ocr(app, code):
    obj, calls, _ = adapter(app, recognizer=lambda *args: OCRResult(code))
    obj.start(ink(), page_id="page-a", revision=4)
    wait(app, lambda: obj.correction_dialog is not None)
    dialog = obj.correction_dialog
    assert dialog.confidence_label.text() == OCRResult(code).message
    assert not dialog.insert_button.isEnabled()
    dialog.accept()
    assert not calls
    cleanup(app, obj)


def test_callback_exception_never_leaks_text_and_is_not_retried(app, caplog, capsys):
    calls = []
    def insert(text, page, revision):
        calls.append(1)
        raise RuntimeError("PRIVATE_TEXT=" + text)
    obj, _, _ = adapter(app, insert=insert)
    statuses = []
    obj.status_changed.connect(statuses.append)
    obj.start(ink(), page_id="page-a", revision=4)
    wait(app, lambda: obj.correction_dialog is not None)
    obj.correction_dialog.accept()
    assert calls == [1]
    output = capsys.readouterr()
    assert "PRIVATE_TEXT" not in caplog.text + output.out + output.err + "".join(statuses)
    assert "合成候选" not in "".join(statuses)
    cleanup(app, obj)


def test_adapter_missing_runtime_uses_real_default_backend_no_synthetic_fallback(app, tmp_path):
    # Missing model is a real dependency/model gate, not evidence of inference.
    obj = integration.HandwritingOCRAdapter(bundle_dir=str(tmp_path),
        is_selection_current=lambda *args: True,
        insert_text=lambda *args: pytest.fail("Missing model inserted text"))
    obj.start(ink(), page_id="page-a", revision=4)
    wait(app, lambda: obj.correction_dialog is not None)
    assert "模型包缺失或校验失败" in obj.correction_dialog.confidence_label.text()
    cleanup(app, obj)
