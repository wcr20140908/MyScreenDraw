# SPDX-License-Identifier: GPL-3.0-or-later
from unittest.mock import Mock

import main
import touch_keyboard
from test_document_safety_610 import document


def prepare(panel, monkeypatch):
    from PyQt6.QtWidgets import QApplication
    panel._build_text_panel()
    panel.text_panel.show()
    panel.text_panel.activateWindow()
    panel.text_input.setFocus()
    QApplication.processEvents()
    assert panel.text_input.hasFocus()
    monkeypatch.setattr(panel.system_input, 'touch_seen', False)
    monkeypatch.setattr(touch_keyboard, 'available', lambda: True)
    monkeypatch.setattr(touch_keyboard, 'preferred_backend', lambda: 'tabtip')
    monkeypatch.setattr(touch_keyboard, 'backend', lambda: None)
    monkeypatch.setattr(touch_keyboard, 'is_visible', lambda: False)
    monkeypatch.setattr(touch_keyboard, 'pump', Mock())
    monkeypatch.setattr(touch_keyboard, 'enforce_single', Mock(return_value=[]))
    show = Mock(side_effect=lambda prefer: prefer)
    monkeypatch.setattr(touch_keyboard, 'request', show)
    return show


def test_repeated_request_during_startup_does_not_toggle_again(document, monkeypatch):
    panel, _ = document
    show = prepare(panel, monkeypatch)
    panel._request_keyboard()
    panel._request_keyboard()
    assert show.call_count == 1


def test_closing_editor_cancels_watch_and_confirmation(document, monkeypatch):
    panel, _ = document
    prepare(panel, monkeypatch)
    panel._request_keyboard()
    assert panel._keyboard_watch.isActive()
    panel.close_text_input()
    assert not panel._keyboard_watch.isActive()
    assert not panel._keyboard_confirm_timer.isActive()


def test_late_system_touch_pane_retires_only_our_classic_keyboard(document, monkeypatch):
    panel, _ = document
    show = prepare(panel, monkeypatch)
    monkeypatch.setattr(touch_keyboard, 'preferred_backend', lambda: 'osk')
    retire = Mock()
    monkeypatch.setattr(touch_keyboard, 'hide_owned_osk', retire)
    panel._request_keyboard()
    monkeypatch.setattr(touch_keyboard, 'backend', lambda: 'osk')
    panel._keyboard_watch_tick()
    monkeypatch.setattr(touch_keyboard, 'backend', lambda: 'tabtip')
    panel._keyboard_watch_tick()
    show.assert_called_once_with(prefer='osk')
    retire.assert_called_once_with()
    assert panel._keyboard_keeper == 'tabtip'


def test_already_visible_keyboard_is_adopted_before_show(document, monkeypatch):
    panel, _ = document
    show = prepare(panel, monkeypatch)
    monkeypatch.setattr(touch_keyboard, 'backend', lambda: 'osk')
    panel._request_keyboard()
    assert panel._keyboard_was_seen
    assert panel._keyboard_keeper == 'osk'
    show.assert_not_called()


def test_existing_keyboard_request_does_not_also_call_qt_input_method(document, monkeypatch):
    from PyQt6.QtWidgets import QApplication
    panel, _ = document
    show = prepare(panel, monkeypatch)
    method = Mock()
    monkeypatch.setattr(QApplication, 'inputMethod', lambda: method)
    monkeypatch.setattr(touch_keyboard, 'launch_allowed', lambda: True)
    monkeypatch.setattr(panel.text_input, 'hasFocus', lambda: True)
    panel._request_keyboard_for(panel.text_input)
    panel._request_keyboard_for(panel.text_input)
    show.assert_called_once_with(prefer='tabtip')
    method.show.assert_not_called()


def test_confirmation_expires_without_launching_another_keyboard(document, monkeypatch):
    panel, _ = document
    show = prepare(panel, monkeypatch)
    panel._request_keyboard()
    panel._keyboard_confirm()
    panel._keyboard_watch_tick()
    show.assert_called_once_with(prefer='tabtip')
    assert panel._keyboard_tried == ('tabtip',)
    assert panel.text_hint_label.text() == main.tr('text_keyboard_missing')


def test_timeout_keeps_observing_for_late_keyboard_windows(document, monkeypatch):
    panel, _ = document
    prepare(panel, monkeypatch)
    panel._request_keyboard()
    panel._keyboard_confirm()
    # Launching is asynchronous: slow Windows input services can arrive after
    # the hint deadline. They must still be adopted and mutually excluded.
    assert panel._keyboard_watch.isActive()


def test_timeout_allows_a_new_explicit_keyboard_request(document, monkeypatch):
    panel, _ = document
    show = prepare(panel, monkeypatch)
    panel._request_keyboard()
    panel._keyboard_confirm()
    panel._request_keyboard()
    assert show.call_count == 2


def test_request_after_user_closes_keeper_adopts_new_visible_backend(document, monkeypatch):
    panel, _ = document
    prepare(panel, monkeypatch)
    panel._keyboard_keeper = 'osk'
    panel._keyboard_was_seen = True
    monkeypatch.setattr(touch_keyboard, 'backend', lambda: 'tabtip')
    panel._request_keyboard()
    assert panel._keyboard_keeper == 'tabtip'


def test_late_cleanup_never_closes_a_shared_touch_keyboard(document, monkeypatch):
    from test_keyboard_windows import fake_windows, core

    panel, _ = document
    prepare(panel, monkeypatch)
    panel._request_keyboard()
    panel.close_text_input()
    assert panel._keyboard_dismiss_timer.isActive()
    records = {11: core(True)}
    posted = fake_windows(monkeypatch, records)
    panel._keyboard_dismiss_tick()
    assert posted == [] and records[11]['visible']


def test_reopening_editor_cancels_pending_launch_cleanup(document, monkeypatch):
    from test_keyboard_windows import fake_windows, core

    panel, _ = document
    prepare(panel, monkeypatch)
    panel._request_keyboard()
    panel.close_text_input()
    panel.text_panel.show()
    panel._request_keyboard()
    records = {11: core(True)}
    fake_windows(monkeypatch, records)
    panel._keyboard_dismiss_tick()
    assert records[11]['visible']


def test_pending_launch_cleanup_expires_without_touching_other_apps(document, monkeypatch):
    from test_keyboard_windows import fake_windows, core

    panel, _ = document
    prepare(panel, monkeypatch)
    panel._request_keyboard()
    panel.close_text_input()
    panel._keyboard_dismiss_until = 0.0
    records = {11: core(True)}
    fake_windows(monkeypatch, records)
    panel._keyboard_dismiss_tick()
    assert records[11]['visible']
    assert not panel._keyboard_dismiss_timer.isActive()


def test_toolbar_tool_changes_work_without_any_keyboard_session(document, monkeypatch):
    import sys
    errors = []
    monkeypatch.setattr(sys, 'excepthook', lambda kind, exc, trace: errors.append(str(exc)))
    panel, canvas = document
    canvas.is_drawing_mode = True
    canvas.draw_state = 'PEN'
    assert panel._keyboard_target is None
    panel.icon_buttons['eraser'].click()
    assert not errors, errors
    assert canvas.draw_state == 'ERASER'
    panel.icon_buttons['select'].click()
    assert canvas.draw_state == 'SELECT'
    panel.icon_buttons['pen'].click()
    assert canvas.draw_state == 'PEN'
    assert not panel._keyboard_watch.isActive()


def test_title_close_finishes_edit_without_dismissing_a_borrowed_keyboard(document, monkeypatch):
    from PyQt6.QtCore import QRectF
    from PyQt6.QtWidgets import QPushButton
    from test_keyboard_windows import fake_windows, osk

    panel, canvas = document
    prepare(panel, monkeypatch)
    canvas.draw_state = 'TEXT'
    item = canvas.finish_text_box(QRectF(100, 100, 260, 120))
    canvas.text_insert('saved text')
    records = {20: osk(True)}
    fake_windows(monkeypatch, records)
    title = panel.text_panel.findChild(main.QWidget, 'ToolWindowTitleBar')
    close = title.findChild(QPushButton, 'SquareBtn')
    close.click()
    assert not panel.text_panel.isVisible()
    assert canvas.editing_text_id is None
    assert item['text'] == 'saved text'
    assert records[20]['visible']
    assert not panel._keyboard_watch.isActive()
