# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional handwriting entry points and atomic document conversion, offscreen only."""
import time
import uuid

import pytest
from PyQt6.QtCore import QLineF, QPointF
from PyQt6.QtGui import QColor, QPen
from PyQt6.QtWidgets import QApplication, QPushButton

from test_handwriting_ocr_host import rig, wait_review
from test_handwriting_components import signed_package
from handwriting_ocr import OCRCode, OCRResult


def settle(predicate, timeout=3):
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        QApplication.processEvents()
        time.sleep(.005)
    assert predicate()


def test_fourth_selection_button_and_tools_cleanup(rig):
    panel, canvas, obj = rig
    buttons = [panel.btn_dup, panel.btn_del, panel.btn_more, panel.btn_recognize]
    row = panel.select_sub_layout.itemAt(0).layout()
    assert [row.itemAt(i).widget() for i in range(4)] == buttons
    assert panel.btn_recognize.text() == "识"
    assert "open_handwriting_ocr" not in panel.tool_menu_buttons
    assert "open_handwriting_ocr_settings" not in panel.tool_menu_buttons
    assert not any("手写" in button.text() for button in panel.tools_sub.findChildren(QPushButton))
    canvas.selected_ids.clear()
    panel.sync_selection_controls()
    assert not panel.btn_recognize.isEnabled()


def test_replace_removes_only_requested_ink_and_is_one_undo(rig):
    panel, canvas, obj = rig
    original_id = canvas.all_segments[0]["id"]
    other_id = uuid.uuid4()
    canvas.all_segments.append(dict(id=other_id, line=QLineF(400, 400, 430, 420), pen=QPen(QColor("blue"), 4)))
    text = canvas.create_text_item(QPointF(100, 100), text="keep text")
    canvas.selected_ids = {original_id, text["id"]}
    panel.sync_selection_controls()
    original = canvas.clone_segments()
    panel.ocr_output_mode = "replace"
    before_undo = len(canvas.undo_stack)
    assert obj.start()
    dialog = wait_review(obj)
    assert "替换" in dialog.preservation_label.text()
    dialog.accept()
    assert {s["id"] for s in canvas.all_segments} == {other_id}
    assert text in canvas.text_items and len(canvas.text_items) == 2
    assert len(canvas.undo_stack) == before_undo + 1
    canvas.undo()
    assert canvas.all_segments == original and canvas.text_items == [text]
    canvas.redo()
    assert {s["id"] for s in canvas.all_segments} == {other_id}
    assert len(canvas.text_items) == 2


def test_output_mode_change_invalidates_review(rig):
    panel, canvas, obj = rig
    assert obj.start()
    review = wait_review(obj)
    panel.set_handwriting_preferences(output_mode="replace")
    review.accept()
    assert not canvas.text_items and canvas.all_segments


def test_auto_groups_new_strokes_without_selection_or_review(rig):
    panel, canvas, obj = rig
    panel.ocr_enabled = True
    panel.ocr_auto = True
    canvas.draw_state = "PEN"
    canvas.is_drawing_mode = True
    canvas.selected_ids.clear()
    first = canvas.all_segments[0]["id"]
    second = uuid.uuid4()
    canvas.all_segments.append(dict(id=second, line=QLineF(180, 30, 180, 100), pen=QPen(QColor("black"), 4)))
    seen = []
    obj.adapter.controller._recognizer = lambda image, *_: (seen.append(image.size()) or OCRResult(OCRCode.OK, "new ink", .99, ink_coverage=1.0))
    obj.stroke_committed(first)
    obj.stroke_committed(second)
    assert obj.pending_automatic_ids == frozenset({first, second})
    obj.flush_automatic()
    settle(lambda: len(canvas.text_items) == 1)
    assert seen and len(seen) == 1
    assert obj.adapter.correction_dialog is None and obj.adapter.progress_dialog is None
    assert canvas.text_items[0]["text"] == "new ink"
    assert not canvas.selected_ids  # Automatic insertion never hijacks a drawing selection.
    obj.flush_automatic()
    QApplication.processEvents()
    assert len(canvas.text_items) == 1


@pytest.mark.parametrize("code, score", [(OCRCode.NO_TEXT, None), (OCRCode.OK, .3)])
def test_auto_uncertain_result_preserves_ink_without_dialog(rig, code, score):
    panel, canvas, obj = rig
    panel.ocr_enabled = panel.ocr_auto = True
    panel.ocr_output_mode = "replace"
    canvas.draw_state = "PEN"
    canvas.is_drawing_mode = True
    original = canvas.clone_segments()
    obj.adapter.controller._recognizer = lambda *_: OCRResult(code, "uncertain" if code == OCRCode.OK else "", score)
    obj.stroke_committed(canvas.all_segments[0]["id"])
    obj.flush_automatic()
    settle(lambda: not obj.adapter.busy)
    assert canvas.all_segments == original and not canvas.text_items
    assert obj.adapter.correction_dialog is None and obj.adapter.progress_dialog is None


@pytest.mark.parametrize("change", ["page", "undo", "disable", "tool"])
def test_auto_pending_is_cancelled_on_context_change(rig, change):
    panel, canvas, obj = rig
    panel.ocr_enabled = panel.ocr_auto = True
    canvas.draw_state = "PEN"
    canvas.is_drawing_mode = True
    obj.stroke_committed(canvas.all_segments[0]["id"])
    if change == "page":
        canvas.new_page()
    elif change == "undo":
        canvas.mark_content_changed()
    elif change == "disable":
        panel.set_handwriting_preferences(enabled=False)
    else:
        canvas.draw_state = "ERASER"
    obj.flush_automatic()
    QApplication.processEvents()
    assert not canvas.text_items and not obj.pending_automatic_ids


def test_setting_ui_contains_install_enable_and_modes(rig):
    panel, canvas, obj = rig
    panel.open_settings_panel()
    widget = panel.handwriting_settings_widget
    assert widget.parentWidget() is not None
    assert not widget.enable_checkbox.isEnabled()
    assert widget.install_button.text() == "下载并安装"
    assert not widget.enable_checkbox.isChecked()
    assert widget.output_combo.itemData(0) == "add"
    assert widget.output_combo.itemData(1) == "replace"
    assert widget.auto_checkbox.text() == "写完自动识别"
    assert widget.delay_spin.minimum() >= .5
    before = canvas.document_signature()
    widget.output_combo.setCurrentIndex(1)
    widget.auto_checkbox.setChecked(True)
    assert panel.ocr_output_mode == "replace" and panel.ocr_auto
    assert canvas.document_signature() == before


def test_auto_partial_detection_does_not_delete_unrecognized_ink(rig):
    panel, canvas, obj = rig
    panel.ocr_enabled = panel.ocr_auto = True
    panel.ocr_output_mode = "replace"
    canvas.draw_state = "PEN"
    canvas.is_drawing_mode = True
    original = canvas.clone_segments()
    obj.adapter.controller._recognizer = lambda *_: OCRResult(OCRCode.OK, "partial", .99, ink_coverage=.25)
    obj.stroke_committed(canvas.all_segments[0]["id"])
    obj.flush_automatic()
    settle(lambda: not obj.adapter.busy)
    assert canvas.all_segments == original and not canvas.text_items
    assert obj.adapter.correction_dialog is None


def test_failed_text_creation_rolls_back_without_deleting_ink_or_history(rig, monkeypatch):
    panel, canvas, obj = rig
    panel.ocr_output_mode = "replace"
    original = canvas.clone_segments()
    before = list(canvas.undo_stack)
    assert obj.start()
    review = wait_review(obj)
    monkeypatch.setattr(canvas, "create_text_item", lambda *_args, **_kwargs: None)
    review.accept()
    assert canvas.all_segments == original and not canvas.text_items
    assert canvas.undo_stack == before


def test_optional_preferences_roundtrip_and_invalid_values(rig):
    panel, canvas, obj = rig
    panel.set_handwriting_preferences(automatic=True, output_mode="replace", delay_ms=900, download_source="github")
    saved = panel.collect_settings()
    assert saved["handwriting"] == dict(enabled=False, automatic=True, output_mode="replace", delay_ms=900, download_source="github")
    assert panel.load_settings(values=dict(saved, handwriting=dict(enabled="yes", automatic=1, output_mode="bad", delay_ms=True, download_source="bad")))
    assert not panel.ocr_enabled and not panel.ocr_auto and panel.ocr_output_mode == "add"
    assert panel.ocr_pause_ms == 1200 and panel.ocr_download_source == "gitcode"
    assert panel.load_settings(values=saved)
    assert panel.ocr_auto and panel.ocr_output_mode == "replace" and panel.ocr_pause_ms == 900


def test_actual_stroke_commit_notifies_only_new_ink(rig):
    panel, canvas, obj = rig
    panel.ocr_enabled = panel.ocr_auto = True
    canvas.draw_state = "PEN"
    canvas.is_drawing_mode = True
    canvas._begin_stroke(QPointF(250, 250))
    fresh = canvas.current_stroke_id
    segment = dict(id=fresh, line=QLineF(250, 250, 260, 280), pen=QPen(QColor("black"), 4))
    canvas.current_stroke_segments.append(segment)
    canvas.all_segments.append(segment)
    assert canvas._finish_pointer_stroke()
    assert obj.pending_automatic_ids == frozenset({fresh})
    assert obj.auto_timer.isActive()


def test_uncertain_group_can_join_subsequent_strokes_without_retry_loop(rig):
    panel, canvas, obj = rig
    panel.ocr_enabled = panel.ocr_auto = True
    canvas.draw_state = "PEN"
    canvas.is_drawing_mode = True
    first = canvas.all_segments[0]["id"]
    obj.adapter.controller._recognizer = lambda *_: OCRResult(OCRCode.NO_TEXT)
    obj.stroke_committed(first)
    obj.flush_automatic()
    settle(lambda: not obj.adapter.busy)
    assert obj.pending_automatic_ids == frozenset({first})
    assert obj.flush_automatic() is False
    second = uuid.uuid4()
    canvas.all_segments.append(dict(id=second, line=QLineF(180, 30, 180, 100), pen=QPen(QColor("black"), 4)))
    obj.adapter.controller._recognizer = lambda *_: OCRResult(OCRCode.OK, "whole group", .99, ink_coverage=1.0)
    obj.stroke_committed(second)
    assert obj.pending_automatic_ids == frozenset({first, second})
    obj.flush_automatic()
    settle(lambda: len(canvas.text_items) == 1)
    assert not obj.pending_automatic_ids


def test_install_then_explicit_enable_in_settings(rig, signed_package, tmp_path, monkeypatch):
    import handwriting_component_ui as components
    from handwriting_components import ComponentStore
    panel, canvas, obj = rig
    panel.open_settings_panel()
    widget = panel.handwriting_settings_widget
    manager = widget.manager
    manager.store = ComponentStore(tmp_path / "owned-components")
    manager.refresh()
    archive, manifest, envelope = signed_package
    raw = envelope(manifest)
    seen = []
    monkeypatch.setattr(components, "download_component", lambda *_args, **_kwargs: (archive, raw))
    monkeypatch.setattr(components, "self_test_component", lambda *_: seen.append("self-test") or True)
    widget.install_button.click()
    assert manager.busy and not widget.enable_checkbox.isEnabled()
    settle(lambda: not manager.busy)
    assert seen == ["self-test"] and manager.ready
    assert not panel.ocr_enabled and not widget.enable_checkbox.isChecked()
    assert "请点击启用" in widget.status_label.text()
    widget.enable_checkbox.click()
    assert panel.ocr_enabled and widget.enable_checkbox.isChecked()
    widget.enable_checkbox.click()
    assert not panel.ocr_enabled and manager.ready  # Disable keeps installed files.
    widget.uninstall_button.click()
    assert not manager.ready and not manager.store.current()


@pytest.mark.parametrize("source,other", [("github", "gitcode"), ("gitcode", "github")])
@pytest.mark.parametrize("language", ["zh", "en"])
def test_unpublished_download_is_reported_without_ready_state(
        rig, monkeypatch, tmp_path, signed_package, source, other, language):
    import i18n
    from handwriting_components import ComponentStore
    from test_handwriting_download import fake_network
    panel, canvas, obj = rig
    panel.open_settings_panel()
    widget = panel.handwriting_settings_widget
    widget.manager.store = ComponentStore(tmp_path / "absent")
    widget.manager.refresh()
    panel.set_handwriting_preferences(download_source=source)
    monkeypatch.setattr(i18n, "CURRENT", language)
    calls = fake_network(monkeypatch, signed_package, {"github": 404, "gitcode": 404})
    widget.install_button.click()
    settle(lambda: not widget.manager.busy)
    assert calls == [source, other]  # Exercise the downloader, not a mocked final error.
    assert not widget.manager.ready and not panel.ocr_enabled
    message = widget.status_label.text()
    assert message == i18n.tr("ocr_error_unpublished")
    assert message.startswith("本次请求" if language == "zh" else "For this request,")
    assert all(word in message for word in ("GitHub", "GitCode", "404", "JSON"))
    assert ("反复切换线路无法解决" if language == "zh" else "Switching sources cannot fix") in message
    assert not widget.enable_checkbox.isEnabled()
    assert widget.import_button.isEnabled() and widget.install_button.isEnabled()
    assert panel.ocr_download_source == source
    assert not widget.manager.store.root.exists()


@pytest.mark.parametrize("descriptor", ["missing", "unsigned_only"])
@pytest.mark.parametrize("language", ["zh", "en"])
def test_offline_import_requires_the_matching_signed_descriptor(
        rig, signed_package, tmp_path, monkeypatch, descriptor, language):
    import json
    from unittest.mock import Mock
    import i18n
    import handwriting_component_ui as components
    from handwriting_components import ComponentStore
    panel, canvas, obj = rig
    panel.open_settings_panel()
    widget = panel.handwriting_settings_widget
    manager = widget.manager
    manager.store = ComponentStore(tmp_path / "not-installed")
    manager.refresh()
    archive, manifest, envelope = signed_package
    if descriptor == "unsigned_only":
        archive.with_suffix(".unsigned.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(i18n, "CURRENT", language)
    download = Mock(side_effect=AssertionError("Offline import must not download"))
    self_test = Mock(side_effect=AssertionError("An unsigned package must not run"))
    install = Mock(wraps=manager.store.install)
    monkeypatch.setattr(components, "download_component", download)
    monkeypatch.setattr(components, "self_test_component", self_test)
    monkeypatch.setattr(manager.store, "install", install)
    errors = []
    original_completed = manager._completed
    def completed(code):
        errors.append(code)
        original_completed(code)
    monkeypatch.setattr(manager, "_completed", completed)
    assert manager.install(archive)
    settle(lambda: not manager.busy)
    assert errors == ["missing_descriptor"]
    assert widget.status_label.text() == i18n.tr("ocr_error_descriptor_missing")
    assert "JSON" in widget.status_label.text()
    assert not manager.ready and not panel.ocr_enabled and not manager.store.root.exists()
    assert not widget.enable_checkbox.isEnabled() and widget.import_button.isEnabled()
    download.assert_not_called()
    install.assert_not_called()
    self_test.assert_not_called()


def test_uninstalled_recognition_routes_to_settings_without_inference(rig, monkeypatch):
    from unittest.mock import Mock
    from handwriting_ocr_host import CanvasHandwritingOCR
    panel, canvas, old = rig
    old.cancel()
    actual = CanvasHandwritingOCR(panel)
    panel.handwriting_ocr = actual
    inference = Mock()
    monkeypatch.setattr(actual.adapter.controller, "start", inference)
    assert actual.start() is False
    assert panel.settings_panel is not None and panel.settings_panel.isVisible()
    assert panel.handwriting_settings_widget is not None
    assert not panel.handwriting_components.ready and not panel.ocr_enabled
    inference.assert_not_called()
    actual.shutdown()


def test_new_stroke_cancels_late_result_then_recognizes_complete_group(rig):
    import threading
    panel, canvas, obj = rig
    panel.ocr_enabled = panel.ocr_auto = True
    panel.ocr_output_mode = "replace"
    canvas.draw_state = "PEN"
    canvas.is_drawing_mode = True
    first = canvas.all_segments[0]["id"]
    entered, released = threading.Event(), threading.Event()
    calls = []
    def infer(image, bundle, cancel):
        calls.append(image.size())
        if len(calls) == 1:
            entered.set()
            released.wait(5)
            return OCRResult(OCRCode.OK, "late", .99, ink_coverage=1.0)
        return OCRResult(OCRCode.OK, "whole", .99, ink_coverage=1.0)
    obj.adapter.controller._recognizer = infer
    try:
        obj.stroke_committed(first)
        obj.flush_automatic()
        settle(entered.is_set)
        canvas._begin_stroke(QPointF(180, 30))
        second = canvas.current_stroke_id
        segment = dict(id=second, line=QLineF(180, 30, 180, 100), pen=QPen(QColor("black"), 4))
        canvas.current_stroke_segments.append(segment)
        canvas.all_segments.append(segment)
        assert canvas._finish_pointer_stroke()
        assert obj.pending_automatic_ids == frozenset({first, second})
        obj.flush_automatic()
        released.set()
        settle(lambda: len(canvas.text_items) == 1)
        assert canvas.text_items[0]["text"] == "whole" and not canvas.all_segments
        assert len(calls) == 2
    finally:
        released.set()
