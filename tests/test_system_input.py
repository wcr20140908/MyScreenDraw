# SPDX-License-Identifier: GPL-3.0-or-later
"""Real Qt editing gestures; Windows keyboard endpoints are always faked."""
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import (QApplication, QColorDialog, QFileDialog, QComboBox, QDoubleSpinBox, QLineEdit,
    QPlainTextEdit, QPushButton, QSpinBox, QTextEdit, QVBoxLayout, QWidget)

import touch_keyboard
from test_document_safety_610 import document


@pytest.fixture
def inputs(document, monkeypatch):
    panel, _ = document
    monkeypatch.setattr(touch_keyboard, 'has_touch', lambda: True)
    monkeypatch.setattr(touch_keyboard, 'available', lambda: True)
    monkeypatch.setattr(touch_keyboard, 'backend', lambda: None)
    monkeypatch.setattr(touch_keyboard, 'pump', Mock())
    monkeypatch.setattr(touch_keyboard, 'cancel_pending', Mock())
    monkeypatch.setattr(touch_keyboard, 'hide', Mock())
    monkeypatch.setattr(touch_keyboard, 'enforce_single', Mock(return_value=[]))
    show = Mock(side_effect=lambda prefer: prefer)
    monkeypatch.setattr(touch_keyboard, 'request', show)
    window, layout = panel._make_tool_window('Input test')
    window.resize(450, 500)
    window.show()
    yield panel, window, layout, show


def tap(widget):
    target = widget.viewport() if isinstance(widget, (QTextEdit, QPlainTextEdit)) else widget
    pos = QPointF(target.rect().center())
    for kind, buttons in ((QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton),
                          (QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton)):
        QApplication.sendEvent(target, QMouseEvent(kind, pos, QPointF(target.mapToGlobal(pos.toPoint())),
            Qt.MouseButton.LeftButton, buttons, Qt.KeyboardModifier.NoModifier))
    QApplication.processEvents()
    QApplication.processEvents()


@pytest.mark.parametrize('factory', [QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox])
def test_touching_ordinary_input_requests_system_keyboard_without_text_panel(inputs, factory):
    panel, window, layout, show = inputs
    widget = factory()
    layout.addWidget(widget)
    QApplication.processEvents()
    editor = widget.lineEdit() if isinstance(widget, (QSpinBox, QDoubleSpinBox)) else widget
    tap(editor)
    assert show.call_count == 1
    assert editor.hasFocus()
    assert getattr(panel, 'text_panel', None) is None
    assert panel._keyboard_panel_open()


def test_editable_combo_and_dialog_fields_use_same_session(inputs):
    panel, window, layout, show = inputs
    combo = QComboBox(); combo.setEditable(True)
    other = QLineEdit()
    layout.addWidget(combo); layout.addWidget(other)
    QApplication.processEvents()
    tap(combo.lineEdit()); tap(other); tap(other)
    assert show.call_count == 1
    assert panel._keyboard_panel_open()
    assert other.hasFocus()


@pytest.mark.parametrize('kind', ['filename', 'spinbox'])
def test_native_owned_editor_survives_deferred_mouse_request(inputs, kind):
    import gc
    panel, window, layout, show = inputs
    if kind == 'filename':
        dialog = QFileDialog(window)
        dialog.setOption(QFileDialog.Option.DontUseNativeDialog, True)
        dialog.show()
        editor = dialog.findChild(QLineEdit, 'fileNameEdit')
    else:
        spin = QSpinBox()
        layout.addWidget(spin)
        editor = spin.lineEdit()
    QApplication.processEvents()
    pos = QPointF(editor.rect().center())
    for kind, buttons in ((QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton),
                          (QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton)):
        QApplication.sendEvent(editor, QMouseEvent(kind, pos, QPointF(editor.mapToGlobal(pos.toPoint())),
            Qt.MouseButton.LeftButton, buttons, Qt.KeyboardModifier.NoModifier))
    # C++-created editors have no long-lived Python reference in real UI events.
    del editor
    gc.collect()
    QApplication.processEvents(); QApplication.processEvents()
    assert show.call_count == 1
    assert panel._keyboard_target.hasFocus()


@pytest.mark.parametrize('kind', ['readonly', 'disabled', 'button', 'combo'])
def test_noneditable_controls_do_not_request_keyboard(inputs, kind):
    _, _, layout, show = inputs
    widget = QPushButton('OK') if kind == 'button' else QComboBox() if kind == 'combo' else QLineEdit()
    if kind == 'readonly': widget.setReadOnly(True)
    if kind == 'disabled': widget.setEnabled(False)
    layout.addWidget(widget)
    QApplication.processEvents()
    tap(widget)
    show.assert_not_called()


def test_mouse_on_nontouch_computer_does_not_auto_open_keyboard(inputs, monkeypatch):
    _, _, layout, show = inputs
    monkeypatch.setattr(touch_keyboard, 'has_touch', lambda: False)
    widget = QLineEdit(); layout.addWidget(widget)
    QApplication.processEvents(); tap(widget)
    show.assert_not_called()


def test_native_qt_touch_gesture_requests_keyboard_even_without_mouse_synthesis(inputs, monkeypatch):
    from PyQt6.QtGui import QEventPoint, QInputDevice, QPointingDevice, QTouchEvent
    _, _, layout, show = inputs
    monkeypatch.setattr(touch_keyboard, 'has_touch', lambda: False)
    class TouchEdit(QLineEdit):
        def event(self, event):
            if event.type() in (QEvent.Type.TouchBegin, QEvent.Type.TouchEnd):
                event.accept()
                return True
            return super().event(event)
    editor = TouchEdit()
    editor.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents)
    layout.addWidget(editor); QApplication.processEvents()
    device = QPointingDevice('offscreen touch', 661, QInputDevice.DeviceType.TouchScreen,
        QPointingDevice.PointerType.Finger, QInputDevice.Capability.Position, 1, 0)
    pos = QPointF(editor.rect().center())
    for kind, phase in ((QEvent.Type.TouchBegin, QEventPoint.State.Pressed),
                        (QEvent.Type.TouchEnd, QEventPoint.State.Released)):
        point = QEventPoint(1, phase, pos, QPointF(editor.mapToGlobal(pos.toPoint())))
        QApplication.sendEvent(editor, QTouchEvent(kind, device, Qt.KeyboardModifier.NoModifier, [point]))
    QApplication.processEvents(); QApplication.processEvents()
    show.assert_called_once_with(prefer='tabtip')
    assert editor.hasFocus()


def test_qt_keyboard_request_is_consumed_without_blocking_ime(inputs):
    from PyQt6.QtGui import QInputMethodEvent
    _, _, layout, show = inputs
    input_method = Mock()
    class Edit(QLineEdit):
        def event(self, event):
            if event.type() == QEvent.Type.RequestSoftwareInputPanel:
                input_method.show()
            return super().event(event)
    editor = Edit(); layout.addWidget(editor)
    QApplication.processEvents(); tap(editor)
    QApplication.sendEvent(editor, QEvent(QEvent.Type.RequestSoftwareInputPanel))
    show.assert_called_once()
    input_method.show.assert_not_called()
    event = QInputMethodEvent(); event.setCommitString('课堂')
    QApplication.sendEvent(editor, event)
    assert editor.text() == '课堂'


def test_new_focus_cancels_a_queued_old_editor_activation(inputs):
    panel, window, layout, show = inputs
    first, second = QLineEdit(), QLineEdit()
    layout.addWidget(first); layout.addWidget(second)
    QApplication.processEvents()
    QApplication.setActiveWindow(window)
    first.setFocus()
    assert first.hasFocus()
    panel.system_input._schedule(first)
    second.setFocus()
    QApplication.processEvents(); QApplication.processEvents()
    assert second.hasFocus()
    show.assert_not_called()


def test_focused_touch_editor_routes_standalone_qt_keyboard_request(inputs):
    _, window, layout, show = inputs
    editor = QLineEdit()
    layout.addWidget(editor)
    QApplication.processEvents()
    QApplication.setActiveWindow(window)
    editor.setFocus()
    assert editor.hasFocus()
    show.assert_not_called()
    QApplication.sendEvent(editor, QEvent(QEvent.Type.RequestSoftwareInputPanel))
    QApplication.processEvents(); QApplication.processEvents()
    show.assert_called_once_with(prefer='tabtip')


def test_hiding_input_window_cancels_pending_keyboard(inputs):
    panel, window, layout, show = inputs
    widget = QLineEdit(); layout.addWidget(widget)
    QApplication.processEvents(); tap(widget)
    assert show.call_count == 1
    window.hide()
    QApplication.processEvents()
    assert not panel._keyboard_watch.isActive()
    assert not panel._keyboard_confirm_timer.isActive()
    touch_keyboard.cancel_pending.assert_called()


def test_closing_unrelated_text_panel_does_not_hide_settings_keyboard(inputs):
    panel, _, layout, _ = inputs
    widget = QLineEdit(); layout.addWidget(widget)
    QApplication.processEvents(); tap(widget)
    panel.close_text_input()
    touch_keyboard.hide.assert_not_called()
    assert panel._keyboard_panel_open()


def test_deferred_touch_does_not_open_after_window_hidden(inputs):
    _, window, layout, show = inputs
    widget = QLineEdit(); layout.addWidget(widget)
    QApplication.processEvents()
    pos = QPointF(widget.rect().center())
    QApplication.sendEvent(widget, QMouseEvent(QEvent.Type.MouseButtonRelease, pos,
        Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
    window.hide()
    QApplication.processEvents()
    show.assert_not_called()


def test_ime_commit_stays_in_actual_editor(inputs):
    from PyQt6.QtGui import QInputMethodEvent
    _, _, layout, _ = inputs
    widget = QLineEdit(); layout.addWidget(widget)
    QApplication.processEvents(); tap(widget)
    event = QInputMethodEvent(); event.setCommitString('课堂 123')
    QApplication.sendEvent(widget, event)
    assert widget.text() == '课堂 123'


def test_cross_panel_handoff_preserves_poll_interval(inputs, monkeypatch):
    import main
    first, _, layout, _ = inputs
    widget = QLineEdit(); layout.addWidget(widget)
    QApplication.processEvents(); tap(widget)
    second = main.ControlPanel(); second.pause_callbacks()
    monkeypatch.setattr(first._keyboard_watch, 'remainingTime', lambda: 1)
    first.system_input.claim(second)
    assert second._keyboard_watch.interval() == first.KEYBOARD_WATCH_MS
    assert not first._keyboard_watch.isActive()


def test_old_owner_late_timers_do_not_cancel_new_owner(inputs):
    import main
    first, _, layout, _ = inputs
    widget = QLineEdit(); layout.addWidget(widget)
    QApplication.processEvents(); tap(widget)
    second = main.ControlPanel(); second.pause_callbacks()
    first.system_input.claim(second)
    touch_keyboard.cancel_pending.reset_mock()
    first._keyboard_watch_tick(); first._keyboard_dismiss_tick(); first._keyboard_confirm()
    touch_keyboard.cancel_pending.assert_not_called()


def test_no_auto_keyboard_on_initial_programmatic_focus(inputs):
    _, _, layout, show = inputs
    widget = QLineEdit(); layout.addWidget(widget)
    widget.setFocus()
    QApplication.processEvents(); QApplication.processEvents()
    show.assert_not_called()


def test_keyboard_error_tooltip_is_cleared_when_keyboard_appears(inputs, monkeypatch):
    panel, _, layout, _ = inputs
    widget = QLineEdit(); widget.setToolTip('original help'); layout.addWidget(widget)
    QApplication.processEvents(); tap(widget)
    panel._keyboard_hint('failed')
    assert widget.toolTip() == 'failed'
    monkeypatch.setattr(touch_keyboard, 'backend', lambda: 'tabtip')
    panel._keyboard_watch_tick()
    assert widget.toolTip() == 'original help'


@pytest.mark.parametrize('factory', [QSpinBox, QDoubleSpinBox, QComboBox])
def test_arrow_controls_do_not_request_keyboard(inputs, factory):
    _, _, layout, show = inputs
    widget = factory()
    if isinstance(widget, QComboBox):
        widget.setEditable(True); widget.addItem('value')
    layout.addWidget(widget); QApplication.processEvents()
    pos = QPointF(widget.width()-3, widget.height()/2)
    QApplication.sendEvent(widget, QMouseEvent(QEvent.Type.MouseButtonRelease, pos,
        Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
    QApplication.processEvents(); QApplication.processEvents()
    show.assert_not_called()


@pytest.mark.parametrize('factory', [QFileDialog, QColorDialog])
def test_picker_input_fields_use_the_same_touch_path(inputs, factory):
    panel, _, _, show = inputs
    dialog = factory(panel)
    dialog.ensurePolished()
    options = QFileDialog.Option if factory is QFileDialog else QColorDialog.ColorDialogOption
    assert dialog.testOption(options.DontUseNativeDialog)
    dialog.show(); QApplication.processEvents()
    editor = next(e for e in dialog.findChildren(QLineEdit) if e.isVisible() and not e.isReadOnly())
    tap(editor)
    assert show.call_count == 1
    assert panel._keyboard_target is editor


def test_old_text_panel_cannot_steal_focus_from_settings_input(inputs):
    panel, _, layout, _ = inputs
    panel._build_text_panel(); panel.text_panel.show()
    widget = QLineEdit(); layout.addWidget(widget)
    QApplication.processEvents(); tap(widget)
    panel._refocus_input()
    assert widget.hasFocus()


def test_returning_focus_after_manual_keyboard_close_does_not_reopen_it(inputs):
    panel, window, layout, show = inputs
    widget = QLineEdit(); layout.addWidget(widget)
    QApplication.processEvents(); tap(widget)
    panel._keyboard_was_seen = True
    panel._keyboard_confirm_timer.stop()
    widget.clearFocus(); widget.setFocus()
    QApplication.processEvents(); QApplication.processEvents()
    assert show.call_count == 1
    tap(widget)
    assert show.call_count == 2


def test_reopening_text_editor_from_settings_focuses_before_request(inputs, monkeypatch):
    from PyQt6.QtCore import QRectF
    panel, _, layout, show = inputs
    widget = QLineEdit(); layout.addWidget(widget)
    QApplication.processEvents(); tap(widget)
    panel._keyboard_confirm_timer.stop()
    show.side_effect = lambda prefer: prefer if panel.text_input.hasFocus() else None
    panel.canvas.draw_state = 'TEXT'
    panel.canvas.finish_text_box(QRectF(100, 100, 230, 100))
    assert panel.text_input.hasFocus()
    assert panel._keyboard_target is panel.text_input


@pytest.mark.parametrize('kind', ['calculator', 'geometry', 'process-name', 'password', 'page-name'])
def test_actual_feature_fields_request_windows_keyboard(inputs, kind):
    from PyQt6.QtWidgets import QInputDialog
    panel, _, _, show = inputs
    if kind == 'calculator':
        panel.open_calculator()
        editor = panel.calculator_widget.expression_edit
    elif kind == 'geometry':
        panel.open_geometry_lab()
        editor = panel.geometry_lab.findChild(QDoubleSpinBox).lineEdit()
    elif kind == 'process-name':
        from software_guard_ui import SoftwareGuardWidget
        window, layout = panel._make_tool_window('Process names')
        content = SoftwareGuardWidget()
        layout.addWidget(content); window.show()
        editor = content.custom_name_edit
    elif kind == 'password':
        from classisland_ui import PasswordDialog
        window = PasswordDialog(parent=panel)
        window.show()
        editor = window.findChild(QLineEdit)
        assert editor.echoMode() == QLineEdit.EchoMode.Password
    else:
        window = QInputDialog(panel)
        window.setInputMode(QInputDialog.InputMode.TextInput)
        window.show()
        editor = window.findChild(QLineEdit)
    QApplication.processEvents(); tap(editor)
    assert show.call_count == 1
    assert panel._keyboard_target is editor and editor.hasFocus()


def test_whiteboard_entry_lives_on_page_controls(document):
    panel, canvas = document
    assert 'open_dual_board' not in panel.tool_menu_buttons
    canvas.enter_whiteboard(); panel.update_whiteboard_ui()
    assert panel.rail_dual.isVisible()
    panel.rail_dual.click()
    assert panel.dual_board_window.isVisible()
    assert all(not p.rail_dual.isVisible() for p in panel.dual_board_window.workspace.panels.values())


@pytest.mark.parametrize('already_seen', [False, True])
def test_generic_input_moves_above_keyboard_without_losing_focus(inputs, monkeypatch, already_seen):
    panel, window, _, _ = inputs
    dialog = QFileDialog(window)
    dialog.setOption(QFileDialog.Option.DontUseNativeDialog, True)
    dialog.resize(560, 360)
    dialog.move(100, 220)
    dialog.show()
    QApplication.processEvents()
    editor = dialog.findChild(QLineEdit, 'fileNameEdit')
    tap(editor)
    before = QRect(editor.mapToGlobal(QPoint()), editor.size())
    screen = dialog.screen().availableGeometry()
    keyboard = QRect(screen.left(), before.top() - 10, screen.width(), screen.bottom() - before.top() + 11)
    monkeypatch.setattr(touch_keyboard, 'backend', lambda: 'osk')
    monkeypatch.setattr(touch_keyboard, 'keyboard_rect', lambda: keyboard.getRect())
    panel._keyboard_was_seen = already_seen
    panel._keyboard_watch_tick()
    after = QRect(editor.mapToGlobal(QPoint()), editor.size())
    assert not after.intersects(keyboard)
    assert screen.contains(dialog.frameGeometry())
    assert editor.hasFocus()
    position = dialog.pos()
    panel._keyboard_watch_tick()
    assert dialog.pos() == position


def test_keyboard_on_another_screen_does_not_move_input_window(inputs, monkeypatch):
    panel, window, layout, _ = inputs
    editor = QLineEdit()
    layout.addWidget(editor)
    QApplication.processEvents()
    tap(editor)
    before = window.pos()
    monkeypatch.setattr(touch_keyboard, 'backend', lambda: 'osk')
    monkeypatch.setattr(touch_keyboard, 'keyboard_rect', lambda: (10000, 10000, 500, 250))
    panel._keyboard_watch_tick()
    assert window.pos() == before


def test_keyboard_scrolls_tall_settings_page_to_reveal_editor(inputs, monkeypatch):
    from PyQt6.QtWidgets import QScrollArea
    panel, window, layout, _ = inputs
    area = QScrollArea()
    content = QWidget()
    content.setFixedSize(300, 1600)
    editor = QLineEdit(content)
    editor.setGeometry(20, 650, 220, 40)
    area.setWidget(content)
    layout.addWidget(area)
    window.showMaximized()
    QApplication.processEvents()
    area.ensureWidgetVisible(editor)
    tap(editor)
    before = QRect(editor.mapToGlobal(QPoint()), editor.size())
    screen = window.screen().availableGeometry()
    keyboard = QRect(screen.left(), before.top() - 20, screen.width(), screen.bottom() - before.top() + 21)
    monkeypatch.setattr(touch_keyboard, 'backend', lambda: 'osk')
    monkeypatch.setattr(touch_keyboard, 'keyboard_rect', lambda: keyboard.getRect())
    position = window.pos()
    panel._keyboard_watch_tick()
    assert not QRect(editor.mapToGlobal(QPoint()), editor.size()).intersects(keyboard)
    assert editor.hasFocus() and window.pos() == position


@pytest.mark.parametrize('scale', [1.0, 1.25, 1.5, 2.0])
def test_native_keyboard_coordinates_respect_screen_origin_and_scale(monkeypatch, scale):
    from types import SimpleNamespace
    from system_input import logical_keyboard_rect
    screen = SimpleNamespace(geometry=lambda: QRect(-1920, 0, 1920, 1080), devicePixelRatio=lambda: scale)
    monkeypatch.setattr(touch_keyboard, 'keyboard_rect', lambda: (-1920, 600, 1000, 400))
    assert logical_keyboard_rect(screen) == QRect(-1920, round(600 / scale), round(1000 / scale), round(400 / scale))


@pytest.mark.parametrize('language', ['zh', 'en', 'fr', 'es', 'de', 'ru', 'ko', 'ja'])
def test_page_controls_fit_small_whiteboards_in_all_languages(document, monkeypatch, language):
    import i18n
    import toolbar_windows
    from PyQt6.QtCore import QRect
    panel, canvas = document
    monkeypatch.setattr(i18n, 'CURRENT', language)
    bounds = QRect(0, 0, 600, 600)
    monkeypatch.setattr(toolbar_windows, '_available_rect', lambda *args, **kwargs: bounds)
    canvas.enter_whiteboard()
    panel.rail_dual.setText(i18n.tr('dual_entry'))
    panel.rail_prev.setText(i18n.tr('prev')); panel.rail_next.setText(i18n.tr('next'))
    panel.update_whiteboard_ui(); panel.page_rail.adjustSize()
    assert bounds.contains(panel.page_rail.geometry())
    assert panel.rail_dual.accessibleName()
