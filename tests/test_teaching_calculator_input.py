# SPDX-License-Identifier: GPL-3.0-or-later
"""Scientific practice must work through mouse/key events and its input barrier."""
import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from test_teaching_application_isolation import drain
from test_teaching_toolbox_interface import qt_slot_failures
from test_teaching_writing_courses import writing_host, assert_step


def click(widget):
    assert widget.isVisible() and widget.isEnabled()
    QTest.mouseClick(widget, Qt.MouseButton.LeftButton, pos=widget.rect().center())
    drain(QApplication.instance())


def open_scientific(host):
    click(host.presenter.controller.next_button)
    click(host.panel.tool_menu_buttons['open_calculator'])
    widget = host.panel.calculator_widget
    click(widget.mode_buttons['scientific'])
    click(widget.scientific_buttons['angle'])
    assert_step(host, 'expression')
    return widget


@pytest.mark.parametrize('writing_host', ['c12.scientific_calculator'], indirect=True)
def test_scientific_lesson_accepts_keypad_expression_ans_and_history(writing_host):
    host, progress = writing_host
    widget = open_scientific(host)
    keys = widget.scientific_buttons
    # These sibling controls must remain gated while composing an expression.
    click(widget.mode_buttons['basic'])
    click(widget.history_toggle)
    click(keys['angle'])
    click(keys['equals'])
    assert widget.mode == 'scientific' and widget.engine.angle_mode == 'deg'
    assert not widget.history_toggle.isChecked() and not widget.history.entries

    click(keys['trig1'])
    assert widget.expression_edit.text() == 'sin('
    click(keys['clear'])
    assert widget.expression_edit.text() == '0'
    click(keys['key_9'])
    click(keys['key_B'])
    assert widget.expression_edit.text() == '0'
    for key in ('trig1', 'key_3', 'key_0', 'right_paren', 'key_+', 'sqrt', 'key_1', 'key_6'):
        click(keys[key])
    assert widget.expression_edit.text() == 'sin(30)+√16'
    assert widget.preview_label.text() == '4.5'
    assert_step(host, 'calculate')
    click(keys['key_7'])  # Composing is over; only the commit target is active.
    assert widget.expression_edit.text() == 'sin(30)+√16'
    click(keys['equals'])
    assert_step(host, 'ans_expression')
    for key in ('ans', 'key_*', 'key_2'):
        click(keys[key])
    assert widget.preview_label.text() == '9'
    assert_step(host, 'ans_calculate')
    click(keys['equals'])
    assert widget.expression_edit.text() == '9'
    assert_step(host, 'history_open')
    click(widget.history_toggle)
    assert_step(host, 'history_restore')
    history = widget.history_list
    entry = next(entry for entry in widget.history.entries if entry.input == 'sin(30)+√16')
    item = next(history.item(i) for i in range(history.count())
                if history.item(i).data(Qt.ItemDataRole.UserRole) == entry.id)
    history.scrollToItem(item)
    QTest.mouseClick(history.viewport(), Qt.MouseButton.LeftButton,
                     pos=history.visualItemRect(item).center())
    drain(QApplication.instance())
    assert widget.expression_edit.text() == 'sin(30)+√16'
    assert_step(host, 'done')
    click(host.presenter.controller.next_button)
    assert progress[-1] == ('c12.scientific_calculator', 'completed', 1)


@pytest.mark.parametrize('writing_host', ['c12.scientific_calculator'], indirect=True)
def test_scientific_typed_expression_uses_current_preview(writing_host):
    host, _ = writing_host
    widget = open_scientific(host)
    edit = widget.expression_edit
    edit.setText('sin(30)+√16')
    drain(QApplication.instance())
    assert_step(host, 'expression')  # Setup alone cannot complete user input.
    click(edit)
    QTest.keyClick(edit, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(edit, 'sin(30)+')
    click(widget.scientific_buttons['sqrt'])
    QTest.keyClicks(edit, '16')
    drain(QApplication.instance())
    assert widget.preview_label.text() == '4.5'
    assert_step(host, 'calculate')
    click(widget.scientific_buttons['equals'])
    assert_step(host, 'ans_expression')
    click(edit)
    QTest.keyClick(edit, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(edit, 'Ans*2')
    drain(QApplication.instance())
    assert widget.preview_label.text() == '9'
    assert_step(host, 'ans_calculate')
