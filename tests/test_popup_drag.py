# SPDX-License-Identifier: GPL-3.0-or-later
"""Window drag must survive child event delivery and automatic placement."""
from PyQt6.QtCore import QEvent, QPoint, Qt
from PyQt6.QtWidgets import QApplication, QDialog, QLabel, QWidget

from test_centered_popups import _send_mouse
from test_upgrade_settings import app, rig


def drag_from(widget, delta, during=None):
    local = widget.rect().center()
    start = widget.mapToGlobal(local)
    _send_mouse(widget, QEvent.Type.MouseButtonPress, local, start,
                Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
    _send_mouse(widget, QEvent.Type.MouseMove, local, start + delta,
                Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton)
    if during:
        during()
    _send_mouse(widget, QEvent.Type.MouseButtonRelease, local, start + delta,
                Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)


def test_tool_title_label_delivers_drag(rig):
    panel, _ = rig.fresh()
    tool, _ = panel._make_tool_window('Drag me')
    tool.resize(360, 220)
    tool.move(80, 80)
    tool.show()
    QApplication.processEvents()
    title = next(label for label in tool.findChildren(QLabel) if label.text() == 'Drag me')
    before = tool.pos()
    drag_from(title, QPoint(60, 50))
    assert tool.pos() == before + QPoint(60, 50)


def test_dialog_manual_drag_survives_placement_tick_over_other_window(rig):
    panel, _ = rig.fresh()
    other = QWidget()
    panel.lifecycle.register_tool_window(other)
    other.setGeometry(70, 70, 140, 140)
    other.show()
    dialog = QDialog(panel)
    dialog.resize(220, 160)
    title = QLabel('Drag me', dialog)
    title.setGeometry(10, 10, 160, 25)
    panel.lifecycle.register_tool_window(dialog)
    dialog.show()
    QApplication.processEvents()
    dialog.move(350, 70)
    presentation = panel.lifecycle.dialog_presentation
    target = QPoint(80, 80)
    drag_from(title, target - dialog.pos(), presentation.refresh)
    assert dialog.pos() == target
    presentation.refresh()
    assert dialog.pos() == target


def test_tool_content_does_not_drag_window(rig):
    panel, _ = rig.fresh()
    tool, layout = panel._make_tool_window('Drag me')
    content = QLabel('Body text')
    layout.addWidget(content)
    tool.resize(360, 240)
    tool.show()
    QApplication.processEvents()
    before = tool.pos()
    drag_from(content, QPoint(60, 50))
    assert tool.pos() == before
