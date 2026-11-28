# SPDX-License-Identifier: GPL-3.0-or-later
"""Offscreen host behavior, using fake recognizers and synthetic ink."""
import time
import uuid
from pathlib import Path

import pytest
from PyQt6 import sip
from PyQt6.QtCore import QCoreApplication, QEvent, QLineF, QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QPen
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMessageBox

from handwriting_ocr import OCRCode, OCRResult
from handwriting_ocr_host import CanvasHandwritingOCR


@pytest.fixture
def rig():
    import main
    from conftest import _dispose_offscreen_widgets
    app = QApplication.instance() or QApplication([])
    panel = main.ControlPanel()
    canvas = main.DrawingCanvas(panel)
    panel.canvas = canvas
    panel.pause_callbacks()
    canvas.enter_whiteboard()
    ink_id = uuid.uuid4()
    canvas.all_segments = [{"id": ink_id, "line": QLineF(10, 20, 110, 80), "pen": QPen(QColor("white"), 5), "marker": False}]
    canvas.selected_ids = {ink_id}
    canvas.mark_content_changed()
    panel.sync_selection_controls()
    obj = CanvasHandwritingOCR(panel, recognizer=lambda *_: OCRResult(OCRCode.OK, "synthetic", .9))
    panel.handwriting_ocr = obj
    yield panel, canvas, obj
    obj.cancel()
    obj.adapter.shutdown(2000)
    _dispose_offscreen_widgets(app, [panel, canvas])


def wait_review(obj):
    deadline = time.monotonic() + 3
    while obj.adapter.correction_dialog is None and time.monotonic() < deadline:
        QApplication.processEvents()
        time.sleep(.005)
    assert obj.adapter.correction_dialog is not None
    return obj.adapter.correction_dialog


def test_only_selected_ink_rendered_no_background_image_shapes_or_printed_text(rig):
    panel, cv, obj = rig
    plain, _ = obj.selected_ink()
    cv.set_board_background("pinyin")
    cv.create_text_item(QPointF(10, 20), text="DO NOT OCR BACKGROUND")
    cv.selected_ids = {cv.all_segments[0]["id"], cv.text_items[0]["id"]}
    result, _ = obj.selected_ink()
    assert result == plain
    assert any(result.pixelColor(x, y).value() < 200
               for x in range(0, result.width(), 5) for y in range(0, result.height(), 5))
    assert result.pixelColor(0, 0) == QColor("white")


def test_corrected_text_insert_keeps_ink_and_undo_only_removes_text(rig):
    panel, cv, obj = rig
    original = cv.clone_segments()
    assert obj.start()
    dialog = wait_review(obj)
    assert not cv.text_items
    dialog.editor.setPlainText("人工校正\n<b>纯文字</b>")
    dialog.accept()
    assert len(cv.text_items) == 1
    assert cv.text_items[0]["text"] == "人工校正\n<b>纯文字</b>"
    assert cv.all_segments == original
    cv.undo()
    assert not cv.text_items and cv.all_segments == original
    cv.redo()
    assert len(cv.text_items) == 1 and cv.all_segments == original


@pytest.mark.parametrize("change", ["page", "content", "selection", "document"])
def test_stale_review_cannot_insert_into_new_context(rig, change):
    panel, cv, obj = rig
    assert obj.start()
    dialog = wait_review(obj)
    if change == "page":
        cv.new_page()
    elif change == "content":
        cv.mark_content_changed()
    elif change == "selection":
        selected = set(cv.selected_ids)
        cv.selected_ids.clear()
        panel.sync_selection_controls()
        cv.selected_ids = selected
        panel.sync_selection_controls()
    else:
        panel._document_generation += 1
    dialog.accept()
    assert not cv.text_items


def test_password_gate_is_rechecked_before_ocr_insertion(rig, monkeypatch):
    panel, cv, obj = rig
    assert obj.start()
    dialog = wait_review(obj)
    monkeypatch.setattr(panel.classisland, "annotation_locked", lambda: True)
    dialog.accept()
    assert not cv.text_items


def test_no_selection_never_captures_desktop(rig):
    _, cv, obj = rig
    cv.selected_ids.clear()
    with pytest.raises(ValueError, match="框选"):
        obj.selected_ink()


@pytest.mark.parametrize("whiteboard", [True, False])
def test_selection_notice_does_not_enter_modal_loop_and_stays_above_canvas(rig, monkeypatch, whiteboard):
    from unittest.mock import Mock
    import main
    panel, cv, obj = rig
    panel.runtime_context.activate()
    if not whiteboard:
        panel.toggle_whiteboard()
    panel.set_drawing_mode(True)
    cv.selected_ids.clear()
    original = cv.clone_segments()
    start = Mock(wraps=obj.adapter.start)
    monkeypatch.setattr(obj.adapter, "start", start)
    owner = Mock()
    audit = Mock(return_value=(False, None, set()))
    monkeypatch.setattr(main, "set_window_owner", owner)
    monkeypatch.setattr(main, "enforce_topmost_order", audit)
    monkeypatch.setattr(main, "mark_tool_window", Mock())
    monkeypatch.setattr(main, "disable_touch_gestures", Mock())

    # Rescue the old synchronous message box so a regression fails, not hangs.
    nested_modal = []
    rescue = QTimer()
    rescue.setInterval(0)
    def close_nested_modal():
        dialog = QApplication.activeModalWidget()
        if isinstance(dialog, QMessageBox):
            nested_modal.append((dialog.windowModality(), dialog in panel.floating_stack()))
            dialog.done(int(QMessageBox.StandardButton.Ok))
    rescue.timeout.connect(close_nested_modal)
    rescue.start()
    try:
        assert panel.open_handwriting_ocr() is False
    finally:
        rescue.stop()
    assert not nested_modal, f"Selection hint blocked in a modal loop: {nested_modal}"

    dialog = obj._selection_notice
    assert dialog is not None and dialog.isVisible()
    assert dialog.windowModality() == Qt.WindowModality.NonModal
    assert QApplication.activeModalWidget() is None
    assert dialog in panel.floating_stack()
    assert not dialog.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    for _ in range(3):
        panel._bound_key = None
        panel.bind_topmost_stack()
        chain = audit.call_args.args[0]
        assert chain.index(int(dialog.winId())) < chain.index(int(cv.winId()))
    assert any(call.args == (int(dialog.winId()), int(cv.winId())) for call in owner.call_args_list)
    assert cv.all_segments == original and not cv.text_items
    start.assert_not_called()


@pytest.mark.parametrize("dismiss", ["ok", "escape", "close"])
def test_selection_notice_reuses_window_allows_tool_click_and_can_be_dismissed(rig, dismiss):
    panel, cv, obj = rig
    panel.runtime_context.activate()
    panel.set_drawing_mode(True)
    cv.selected_ids.clear()
    original = cv.document_signature()
    assert panel.open_handwriting_ocr() is False
    dialog = obj._selection_notice
    for _ in range(3):
        assert panel.open_handwriting_ocr() is False
        assert obj._selection_notice is dialog
        assert panel.floating_stack().count(dialog) == 1
    # Qt-only events on offscreen widgets; never inject desktop input.
    QTest.mouseClick(panel.btn_select, Qt.MouseButton.LeftButton)
    assert cv.draw_state == "SELECT" and cv.is_drawing_mode
    assert dialog.isVisible() and QApplication.activeModalWidget() is None
    assert cv.document_signature() == original
    if dismiss == "ok":
        QTest.mouseClick(dialog.button(QMessageBox.StandardButton.Ok), Qt.MouseButton.LeftButton)
    elif dismiss == "escape":
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
    else:
        assert dialog.close()
    assert obj._selection_notice is None and not dialog.isVisible()
    assert dialog not in panel.lifecycle.teaching_windows()
    # Closing a previous notice must not erase the reference to a newly opened one.
    assert panel.open_handwriting_ocr() is False
    replacement = obj._selection_notice
    assert replacement is not dialog and replacement.isVisible()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert sip.isdeleted(dialog)
    assert obj._selection_notice is replacement and replacement in panel.floating_stack()
    assert cv.document_signature() == original


def test_valid_selection_retry_closes_notice_and_still_inserts_reviewed_text(rig):
    panel, cv, obj = rig
    panel.runtime_context.activate()
    selected = set(cv.selected_ids)
    original = cv.clone_segments()
    cv.selected_ids.clear()
    assert panel.open_handwriting_ocr() is False
    notice = obj._selection_notice
    cv.selected_ids = selected
    panel.sync_selection_controls()
    assert panel.open_handwriting_ocr() is True
    assert obj._selection_notice is None and not notice.isVisible()
    assert notice not in panel.lifecycle.teaching_windows()
    assert obj.adapter.progress_dialog in panel.floating_stack()
    review = wait_review(obj)
    assert review in panel.floating_stack()
    review.accept()
    assert len(cv.text_items) == 1 and cv.text_items[0]["text"] == "synthetic"
    assert cv.all_segments == original


@pytest.mark.parametrize("stage", ["progress", "review"])
def test_invalid_selection_cancels_previous_request_before_showing_notice(rig, stage):
    panel, cv, obj = rig
    panel.runtime_context.activate()
    original = cv.clone_segments()
    selected = set(cv.selected_ids)
    assert panel.open_handwriting_ocr() is True
    request_id = obj.adapter.controller.current_request_id
    context = obj._context
    old_dialog = obj.adapter.progress_dialog if stage == "progress" else wait_review(obj)
    cv.selected_ids.clear()
    assert panel.open_handwriting_ocr() is False
    assert not old_dialog.isVisible()
    assert old_dialog not in panel.lifecycle.teaching_windows()
    assert obj._context is None and obj._insertion_point is None
    assert not obj.timer.isActive()
    assert obj.adapter.controller.current_request_id is None
    assert obj.adapter.progress_dialog is None and obj.adapter.correction_dialog is None
    assert obj._selection_notice.isVisible() and QApplication.activeModalWidget() is None
    QApplication.processEvents()
    cv.selected_ids = selected
    assert not obj.adapter.controller.confirm_text(request_id, "stale result")
    assert not obj.insert("stale result", *context)
    assert obj.adapter.correction_dialog is None
    assert cv.all_segments == original and not cv.text_items


def test_invalid_bounds_updates_existing_notice_without_making_it_modal(rig, monkeypatch):
    panel, cv, obj = rig
    panel.runtime_context.activate()
    selected = set(cv.selected_ids)
    cv.selected_ids.clear()
    assert panel.open_handwriting_ocr() is False
    notice = obj._selection_notice
    cv.selected_ids = selected
    monkeypatch.setattr(cv, "object_bounds", lambda _: QRectF(0, 0, float("nan"), 20))
    assert panel.open_handwriting_ocr() is False
    assert obj._selection_notice is notice and notice.isVisible()
    assert notice.text() == "选中笔迹范围无效，请重新选择。"
    assert notice.textFormat() == Qt.TextFormat.PlainText
    assert notice.windowModality() == Qt.WindowModality.NonModal
    assert QApplication.activeModalWidget() is None


@pytest.mark.parametrize("finish", ["cancel", "shutdown"])
def test_selection_notice_cleanup_releases_window_and_pending_raise(rig, monkeypatch, finish):
    from unittest.mock import Mock
    panel, cv, obj = rig
    panel.runtime_context.activate()
    cv.selected_ids.clear()
    assert panel.open_handwriting_ocr() is False
    notice = obj._selection_notice
    raise_window = Mock()
    monkeypatch.setattr(panel, "raise_floating", raise_window)
    getattr(obj, finish)()
    assert obj._selection_notice is None and not notice.isVisible()
    assert notice not in panel.lifecycle.teaching_windows()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()
    assert sip.isdeleted(notice)
    raise_window.assert_not_called()


@pytest.mark.parametrize("pause", ["background", "teaching"])
def test_selection_notice_cannot_reappear_during_background_or_teaching_pause(rig, monkeypatch, pause):
    from unittest.mock import Mock
    panel, cv, obj = rig
    panel.runtime_context.activate()
    cv.selected_ids.clear()
    assert panel.open_handwriting_ocr() is False
    notice = obj._selection_notice
    raise_window = Mock()
    monkeypatch.setattr(panel, "raise_floating", raise_window)
    if pause == "background":
        panel.lifecycle.hide_to_background()
    else:
        panel._teaching_suspended = True
        notice.hide()
    try:
        QApplication.processEvents()
        assert not notice.isVisible()
        assert notice not in panel.floating_stack()
        raise_window.assert_not_called()
    finally:
        panel._teaching_suspended = False


@pytest.mark.parametrize("whiteboard", [True, False])
def test_model_settings_joins_canvas_owner_and_heartbeat_order(rig, monkeypatch, whiteboard):
    from unittest.mock import Mock
    import main
    panel, cv, obj = rig
    panel.runtime_context.activate()
    if not whiteboard:
        panel.toggle_whiteboard()
    panel.set_drawing_mode(True)
    owner = Mock()
    audit = Mock(return_value=(False, None, set()))
    monkeypatch.setattr(main, "set_window_owner", owner)
    monkeypatch.setattr(main, "enforce_topmost_order", audit)
    monkeypatch.setattr(main, "mark_tool_window", Mock())
    monkeypatch.setattr(main, "disable_touch_gestures", Mock())
    widget = panel.open_handwriting_ocr_settings()
    settings = panel.settings_panel
    assert widget is panel.handwriting_settings_widget
    assert obj.adapter._settings is None
    assert settings in panel.floating_stack()
    assert not settings.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    for _ in range(3):
        panel._bound_key = None
        panel.bind_topmost_stack()
        chain = audit.call_args.args[0]
        assert chain.index(int(settings.winId())) < chain.index(int(cv.winId()))
    assert any(call.args == (int(settings.winId()), int(cv.winId())) for call in owner.call_args_list)
    assert panel.open_handwriting_ocr_settings() is widget
    assert panel.floating_stack().count(settings) == 1
    settings.hide()
    assert not settings.isVisible()


def test_progress_and_correction_share_canvas_order_and_unregister_on_close(rig):
    panel, cv, obj = rig
    panel.runtime_context.activate()
    assert obj.start()
    progress = obj.adapter.progress_dialog
    assert progress in panel.floating_stack()
    review = wait_review(obj)
    assert progress not in panel.lifecycle.teaching_windows()
    assert review in panel.floating_stack()
    review.reject()
    assert review not in panel.lifecycle.teaching_windows()


def test_offline_component_picker_is_managed_above_settings(rig, tmp_path, monkeypatch):
    from unittest.mock import Mock
    from PyQt6.QtWidgets import QFileDialog
    panel, cv, obj = rig
    panel.runtime_context.activate()
    widget = obj.show_settings()
    install = Mock(return_value=True)
    monkeypatch.setattr(widget.manager, "install", install)
    widget._import()
    picker = widget._picker
    assert isinstance(picker, QFileDialog)
    assert picker.testOption(QFileDialog.Option.DontUseNativeDialog)
    stack = panel.floating_stack()
    assert stack.index(picker) < stack.index(panel.settings_panel)
    package = tmp_path / "offline.zip"
    package.write_bytes(b"synthetic")
    picker.selectFile(str(package))
    picker.accept()
    install.assert_called_once()
    assert Path(install.call_args.args[0]) == package
    assert picker not in panel.lifecycle.teaching_windows()
    widget._import()
    second = widget._picker
    panel.settings_panel.hide()
    assert not second.isVisible()
    assert second not in panel.lifecycle.teaching_windows()
