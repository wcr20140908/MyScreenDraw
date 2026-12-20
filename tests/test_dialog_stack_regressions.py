# SPDX-License-Identifier: GPL-3.0-or-later
"""Ordinary Qt dialogs must not depend on per-caller teaching registration."""
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtWidgets import QApplication, QComboBox, QDialog, QFileDialog, QMenu, QMessageBox

import main
from test_document_safety_610 import document


@pytest.fixture
def stack(document, monkeypatch):
    panel, canvas = document
    owners, chains = {}, []
    def own(child, parent):
        cursor, seen = parent, set()
        while cursor and cursor not in seen:
            assert cursor != child, 'Native owner cycle'
            seen.add(cursor)
            cursor = owners.get(cursor)
        owners[child] = parent
    def audit(chain, **kwargs):
        chains.append(tuple(chain))
        return False, None, set()
    monkeypatch.setattr(main, 'set_window_owner', own)
    monkeypatch.setattr(main, 'enforce_topmost_order', audit)
    monkeypatch.setattr(main, 'mark_tool_window', Mock())
    monkeypatch.setattr(main, 'disable_touch_gestures', Mock())
    panel.open_settings_panel()
    panel.set_drawing_mode(True)
    return panel, canvas, owners, chains


@pytest.mark.parametrize('parent', ['panel', 'settings'])
def test_unregistered_dialog_is_above_settings_and_canvas(stack, parent):
    panel, canvas, owners, chains = stack
    dialog = QMessageBox(panel if parent == 'panel' else panel.settings_panel)
    dialog.setText('An ordinary modal question')
    dialog.setStandardButtons(QMessageBox.StandardButton.Cancel)
    dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
    dialog.show()
    QApplication.processEvents()
    assert dialog in panel.floating_stack()
    for _ in range(3):
        panel.heartbeat_refresh()
        chain = chains[-1]
        assert chain.index(int(dialog.winId())) < chain.index(int(panel.settings_panel.winId()))
        assert chain.index(int(panel.settings_panel.winId())) < chain.index(int(canvas.winId()))
    dialog.reject()
    QApplication.processEvents()
    assert dialog not in panel.floating_stack()


def test_ordinary_nested_modal_keeps_child_above_parent(stack):
    panel, _, _, chains = stack
    parent = QDialog(panel.settings_panel)
    parent.setModal(True)
    parent.show()
    child = QDialog(parent)
    child.setModal(True)
    child.show()
    QApplication.processEvents()
    panel.heartbeat_refresh()
    assert chains[-1].index(int(child.winId())) < chains[-1].index(int(parent.winId()))
    child.reject()
    parent.reject()


def test_reused_registered_modal_takes_priority_over_a_newer_modeless_dialog(stack):
    panel, _, _, chains = stack
    old = QDialog(panel.settings_panel)
    panel.lifecycle.register_teaching_window(old)
    old.setModal(True)
    newer = QDialog(panel.settings_panel)
    panel.lifecycle.register_teaching_window(newer)
    newer.show()
    old.show()
    QApplication.processEvents()
    assert QApplication.activeModalWidget() is old
    panel.heartbeat_refresh()
    assert chains[-1].index(int(old.winId())) < chains[-1].index(int(newer.winId()))
    old.reject()
    newer.reject()


def test_reopening_dialog_rebinds_before_heartbeat(stack):
    panel, _, _, chains = stack
    dialog = QDialog(panel.settings_panel)
    for _ in range(2):
        dialog.show()
        assert int(dialog.winId()) in chains[-1], 'Show must bind before returning, not wait for a timer'
        QApplication.processEvents()
        assert int(dialog.winId()) in chains[-1]
        assert chains[-1].index(int(dialog.winId())) < chains[-1].index(int(panel.settings_panel.winId()))
        dialog.hide()
        QApplication.processEvents()


def test_binding_key_includes_registered_new_tool(stack):
    panel, canvas, owners, _ = stack
    tool, _ = panel._make_tool_window('New tool')
    panel.lifecycle.register_tool_window(tool)
    # A new managed tool must not be omitted simply because main has no field for it.
    panel.lifecycle.register_teaching_window(tool)
    tool.show()
    QApplication.processEvents()
    panel.bind_topmost_stack()
    assert int(tool.winId()) in panel._bound_key
    assert int(canvas.winId()) in panel._bound_key


def test_owner_chain_excludes_the_hidden_control_host(stack):
    panel, canvas, owners, _ = stack
    dialog = QDialog(panel)
    dialog.show()
    QApplication.processEvents()
    panel.bind_topmost_stack()
    assert not panel.isVisible()
    assert int(panel.winId()) not in set(owners.values()), 'Hidden host must not become an owner-chain ancestor'
    assert int(canvas.winId()) in set(owners.values())
    dialog.reject()


@pytest.mark.parametrize('popup_kind', ['menu', 'combo'])
def test_owned_popup_remains_above_settings_through_heartbeat(stack, popup_kind):
    panel, canvas, _, chains = stack
    if popup_kind == 'menu':
        control = QMenu(panel.settings_panel)
        control.addAction('Cancel')
        control.popup(panel.settings_panel.mapToGlobal(panel.settings_panel.rect().center()))
        popup = control
    else:
        control = QComboBox(panel.settings_panel)
        control.addItems(['One', 'Two'])
        control.show()
        control.showPopup()
        popup = control.view().window()
    QApplication.processEvents()
    assert popup.isVisible()
    for _ in range(2):
        panel.heartbeat_refresh()
        chain = chains[-1]
        assert int(popup.winId()) in chain
        assert chain.index(int(popup.winId())) < chain.index(int(panel.settings_panel.winId()))
        assert chain.index(int(panel.settings_panel.winId())) < chain.index(int(canvas.winId()))
    if popup_kind == 'menu':
        control.close()
    else:
        control.hidePopup()
    QApplication.processEvents()
    assert popup not in panel.floating_stack()


@pytest.mark.parametrize('entry', ['open_project', 'save_project_as'])
def test_static_file_chooser_joins_managed_qt_stack(stack, entry):
    panel, canvas, _, chains = stack
    seen, timed_out, errors = [], [], []
    def inspect():
        dialog = QApplication.activeModalWidget()
        if not isinstance(dialog, QFileDialog):
            return
        seen.append(dialog)
        try:
            panel.heartbeat_refresh()
            chain = chains[-1]
            assert int(dialog.winId()) in chain
            assert chain.index(int(dialog.winId())) < chain.index(int(panel.settings_panel.winId()))
            assert chain.index(int(panel.settings_panel.winId())) < chain.index(int(canvas.winId()))
        except Exception as error:
            errors.append(str(error))
        finally:
            dialog.reject()
    timer = QTimer()
    timer.timeout.connect(inspect)
    timer.start(5)
    watchdog = QTimer()
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(lambda: (timed_out.append(True), QApplication.activeModalWidget().reject()
                                     if QApplication.activeModalWidget() else None))
    watchdog.start(1000)
    try:
        assert not getattr(panel, entry)()
    finally:
        timer.stop()
        watchdog.stop()
    assert len(seen) == 1 and not timed_out and not errors, errors
