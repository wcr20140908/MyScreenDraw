# SPDX-License-Identifier: GPL-3.0-or-later
import pytest
from PyQt6 import sip
from PyQt6.QtCore import QEvent, QPoint, QPointF, QRect, QSize, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import (QApplication, QDialog, QLabel, QLineEdit, QListWidget,
                             QMessageBox, QPushButton, QTabBar, QWidget)

from popup_placement import centered_geometry
from teaching.hint_widget import ContextTeachingHint
from test_document_safety_610 import document


def _send_mouse(widget, kind, local, global_position, button, buttons):
    event = QMouseEvent(kind, QPointF(local), QPointF(global_position),
                        button, buttons, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget, event)


def test_center_is_used_in_empty_work_area():
    area = QRect(-1920, 0, 1920, 1040)
    result = centered_geometry(QSize(420, 300), area)
    assert (result.center() - area.center()).manhattanLength() <= 2


def test_centered_notice_avoids_main_and_subpanel():
    area = QRect(0, 0, 1280, 720)
    obstacles = (QRect(500, 150, 100, 500), QRect(608, 150, 300, 500))
    result = centered_geometry(QSize(420, 300), area, obstacles)
    assert area.contains(result)
    assert not any(result.intersects(rect) for rect in obstacles)


def test_previous_safe_location_survives_target_change():
    area = QRect(0, 0, 1440, 900)
    previous = centered_geometry(QSize(420, 300), area, (QRect(600, 200, 400, 600),))
    result = centered_geometry(QSize(420, 300), area, (QRect(800, 200, 400, 600),), previous=previous)
    assert result == previous


def test_readable_card_can_shrink_into_clear_slot():
    area = QRect(0, 0, 800, 600)
    obstacle = QRect(0, 250, 800, 350)
    result = centered_geometry(QSize(420, 300), area, (obstacle,), minimum=QSize(320, 200))
    assert not result.intersects(obstacle)
    assert result.height() >= 200


def test_message_box_has_no_native_title_and_avoids_settings_when_space_allows(document, monkeypatch):
    from types import SimpleNamespace
    panel, _ = document
    area = QRect(0, 0, 1920, 1080)
    monkeypatch.setattr(panel, 'screen_geometry', lambda *_: QRect(area))
    monkeypatch.setattr(panel.logo_window, 'screen', lambda: SimpleNamespace(availableGeometry=lambda: QRect(area)))
    panel.open_settings_panel()
    box = QMessageBox(QMessageBox.Icon.Information, 'Title', 'Message', parent=panel)
    box.show()
    QApplication.processEvents()
    assert box.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert not box.frameGeometry().intersects(panel.settings_panel.frameGeometry())
    box.close()


def test_message_actions_stay_on_screen_when_settings_occupies_a_small_display(document):
    panel, _ = document
    panel.open_settings_panel()
    box = QMessageBox(QMessageBox.Icon.Information, 'Title', 'Message', parent=panel)
    box.setStandardButtons(QMessageBox.StandardButton.Ok)
    box.show()
    QApplication.processEvents()
    area = QApplication.primaryScreen().availableGeometry()
    assert area.contains(box.frameGeometry())
    button = box.button(QMessageBox.StandardButton.Ok)
    assert button.isVisible() and button.isEnabled()
    assert box.rect().contains(QRect(button.mapTo(box, QPoint()), button.size()))
    box.close()


def test_context_hint_is_centered_and_stays_when_subpanel_moves(document):
    panel, _ = document
    hint = ContextTeachingHint('Title', 'Body', 'Start', 'Later', panel)
    panel.lifecycle.register_teaching_window(hint)
    hint.show()
    QApplication.processEvents()
    assert hint.windowFlags() & Qt.WindowType.FramelessWindowHint
    before = hint.geometry()
    panel.lifecycle.dialog_presentation.refresh()
    assert hint.geometry() == before
    hint.close()


def test_unregister_forgets_dialog_and_stops_placement_timer(document):
    panel, _ = document
    dialog = QDialog(panel)
    dialog.resize(260, 140)
    panel.lifecycle.register_tool_window(dialog)
    dialog.show()
    QApplication.processEvents()
    presentation = panel.lifecycle.dialog_presentation
    assert presentation._timer.isActive()

    panel.lifecycle.unregister_tool_window(dialog)
    assert not presentation._timer.isActive()
    dialog.hide()
    manual = QRect(31, 47, dialog.width(), dialog.height())
    dialog.setGeometry(manual)
    dialog.show()
    QApplication.processEvents()

    assert dialog.geometry() == manual
    dialog.close()


def test_frameless_dialog_drags_from_noninteractive_title_area(document):
    panel, _ = document
    dialog = QDialog(panel)
    dialog.resize(300, 180)
    title = QLabel('Movable title', dialog)
    title.setGeometry(12, 8, 180, 28)
    panel.lifecycle.register_tool_window(dialog)
    dialog.show()
    QApplication.processEvents()
    before = dialog.pos()
    local = QPoint(12, 12)
    start = title.mapToGlobal(local)
    delta = QPoint(37, 29)

    _send_mouse(title, QEvent.Type.MouseButtonPress, local, start,
                Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
    _send_mouse(title, QEvent.Type.MouseMove, local, start + delta,
                Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton)
    _send_mouse(title, QEvent.Type.MouseButtonRelease, local, start + delta,
                Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)

    assert dialog.pos() == before + delta
    dialog.close()


def test_dialog_drag_does_not_capture_interactive_top_controls(document):
    panel, _ = document
    factories = (
        lambda parent: QPushButton('Action', parent),
        lambda parent: QLineEdit('Editable', parent),
        lambda parent: QListWidget(parent),
        lambda parent: QTabBar(parent),
    )
    for factory in factories:
        dialog = QDialog(panel)
        dialog.resize(300, 180)
        control = factory(dialog)
        if isinstance(control, QListWidget):
            control.addItem('Selectable')
        elif isinstance(control, QTabBar):
            control.addTab('Selectable')
        control.setGeometry(12, 8, 180, 30)
        panel.lifecycle.register_tool_window(dialog)
        dialog.show()
        QApplication.processEvents()
        before = dialog.pos()
        local = QPoint(12, 12)
        start = control.mapToGlobal(local)
        delta = QPoint(37, 29)

        _send_mouse(control, QEvent.Type.MouseButtonPress, local, start,
                    Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
        _send_mouse(control, QEvent.Type.MouseMove, local, start + delta,
                    Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton)
        _send_mouse(control, QEvent.Type.MouseButtonRelease, local, start + delta,
                    Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)

        assert dialog.pos() == before, type(control).__name__
        panel.lifecycle.unregister_tool_window(dialog)
        dialog.close()


@pytest.mark.parametrize('finish', ['hide', 'forget', 'delete'])
def test_ending_dialog_lifetime_during_drag_releases_mouse_capture(document, finish):
    panel, _ = document
    dialog = QDialog(panel)
    dialog.resize(300, 180)
    title = QLabel('Movable title', dialog)
    title.setGeometry(12, 8, 180, 28)
    panel.lifecycle.register_tool_window(dialog)
    dialog.show()
    QApplication.processEvents()
    local = QPoint(12, 12)
    _send_mouse(title, QEvent.Type.MouseButtonPress, local, title.mapToGlobal(local),
                Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
    presentation = panel.lifecycle.dialog_presentation
    assert presentation.is_dragging(dialog)
    assert QWidget.mouseGrabber() is dialog
    if finish == 'hide':
        dialog.hide()
    elif finish == 'forget':
        panel.lifecycle.unregister_tool_window(dialog)
    else:
        sip.delete(dialog)
    QApplication.processEvents()
    presentation.refresh()
    assert not presentation.is_dragging(dialog)
    assert QWidget.mouseGrabber() is None
