# SPDX-License-Identifier: GPL-3.0-or-later
"""Toolbar profile state must not replace the legacy Qt layout object."""

import pytest
from PyQt6.QtCore import QEvent, QObject, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QToolButton, QVBoxLayout

import main
from toolbar_layout import KEYS, ToolbarLayoutEditor, normalize_layout
from toolbar_windows import ToolbarWindow


THEME = {
    "panel": "#17202a",
    "frame": "#22303c",
    "text": "#f7f9f9",
    "button": "#34495e",
    "button_hover": "#46637f",
    "accent": "#4da3ff",
    "active_text": "#081018",
}


def _editor(value=None):
    actions = [(key, "settings", key) for key in KEYS]
    return ToolbarLayoutEditor(value, actions, THEME, lambda key: key)


class _ParentlessToolButtonShowWatcher(QObject):
    def __init__(self):
        super().__init__()
        self.shown = []

    def eventFilter(self, obj, event):
        if (event.type() == QEvent.Type.Show and isinstance(obj, QToolButton)
                and obj.parentWidget() is None):
            self.shown.append(obj)
        return False


def test_toolbar_profiles_are_separate_from_qt_layout():
    app = QApplication.instance() or QApplication([])
    previous_windows = set(app.topLevelWidgets())
    try:
        try:
            panel = main.ControlPanel()
        except TypeError as error:
            pytest.fail(f"toolbar profile state collided with the Qt layout: {error}")

        assert isinstance(panel.toolbar_layout, QVBoxLayout)
        assert panel.toolbar_button_layout == normalize_layout(None)
    finally:
        from conftest import _dispose_offscreen_widgets
        _dispose_offscreen_widgets(app, set(app.topLevelWidgets()) - previous_windows)


def test_control_panel_never_shows_parentless_toolbar_buttons_during_construction():
    app = QApplication.instance() or QApplication([])
    previous_windows = set(app.topLevelWidgets())
    watcher = _ParentlessToolButtonShowWatcher()
    app.installEventFilter(watcher)
    try:
        panel = main.ControlPanel()
        app.processEvents()
        assert watcher.shown == [], "parentless QToolButton windows cause startup flashes"
        assert all(button.parentWidget() is not None for button in panel.icon_buttons.values())
    finally:
        app.removeEventFilter(watcher)
        from conftest import _dispose_offscreen_widgets
        _dispose_offscreen_widgets(app, set(app.topLevelWidgets()) - previous_windows)


def test_mouse_profile_is_independent_and_has_its_own_default():
    normalized = normalize_layout({"expanded": ["eraser"], "collapsed": ["close"]})

    assert "collapsed" not in normalized
    assert normalized["mouse"] == ["mode", "pen", "settings", "close"]

    customized = normalize_layout({"mouse": ["undo", "redo"]})
    assert customized["mouse"] == ["undo", "redo"]
    assert set(customized) == {"expanded", "mouse"}


def test_editor_has_expanded_and_mouse_profiles_with_explicit_high_contrast_theme():
    app = QApplication.instance() or QApplication([])
    dialog = _editor()
    try:
        assert dialog.tabs.count() == 2
        assert dialog.tabs.tabText(1) == "toolbar_mouse"
        style = dialog.styleSheet().lower()
        assert THEME["panel"] in style
        assert THEME["text"] in style
        assert "qlistwidget::item:checked" in style
    finally:
        dialog.close()
        dialog.deleteLater()
        app.processEvents()


def test_clicking_card_body_toggles_checkbox_state():
    app = QApplication.instance() or QApplication([])
    dialog = _editor({"expanded": list(KEYS), "mouse": []})
    try:
        choices = dialog.lists["mouse"]
        dialog.show()
        dialog.tabs.setCurrentIndex(1)
        app.processEvents()
        item = choices.item(0)
        assert item.checkState() == Qt.CheckState.Unchecked

        rect = choices.visualItemRect(item)
        QTest.mouseClick(choices.viewport(), Qt.MouseButton.LeftButton,
                         pos=rect.center())
        app.processEvents()

        assert item.checkState() == Qt.CheckState.Checked
        assert item.data(Qt.ItemDataRole.UserRole) in dialog.value()["mouse"]
    finally:
        dialog.close()
        dialog.deleteLater()
        app.processEvents()


def test_logo_keeps_orientation_matched_geometry_when_toolbar_rotates():
    app = QApplication.instance() or QApplication([])
    toolbar = ToolbarWindow()
    try:
        toolbar.resize(180, 500)
        toolbar.orientation = "portrait"
        assert toolbar.logo_size_for() == (180, 40)

        toolbar.resize(700, 96)
        toolbar.orientation = "landscape"
        assert toolbar.logo_size_for() == (40, 96)
    finally:
        toolbar.close()
        toolbar.deleteLater()
        app.processEvents()


def test_logo_geometry_follows_orientation_and_is_unchanged_by_collapse():
    app = QApplication.instance() or QApplication([])
    previous_windows = set(app.topLevelWidgets())
    panel = main.ControlPanel()
    try:
        panel.logo_window.show()
        panel.toolbar_window.show()
        panel.set_orientation("portrait")
        panel._sync_split_geometry()
        app.processEvents()
        portrait_size = panel.logo_window.size()
        assert portrait_size.width() == panel.toolbar_window.width()
        assert portrait_size.height() == 40

        panel.set_orientation("landscape")
        app.processEvents()
        landscape_size = panel.logo_window.size()
        assert landscape_size.width() == 40
        assert landscape_size.height() == panel.toolbar_window.height()

        panel.toggle_toolbar_collapsed()
        app.processEvents()
        assert panel.toolbar_window.isHidden()
        assert panel.logo_window.isVisible()
        assert panel.logo_window.size() == landscape_size
    finally:
        from conftest import _dispose_offscreen_widgets
        _dispose_offscreen_widgets(app, set(app.topLevelWidgets()) - previous_windows)


def test_startup_defers_split_windows_and_never_shows_empty_host_panel():
    app = QApplication.instance() or QApplication([])
    previous_windows = set(app.topLevelWidgets())
    panel = main.ControlPanel()
    try:
        panel.begin_startup_ui()
        panel.set_ui_mode("icon", persist=False)
        app.processEvents()

        assert panel.isHidden()
        assert panel.logo_window.isHidden()
        assert panel.toolbar_window.isHidden()

        panel.complete_startup_ui()
        app.processEvents()

        assert panel.isHidden(), "the legacy empty host window causes the startup flash"
        assert panel.logo_window.isVisible()
        assert panel.toolbar_window.isVisible()
    finally:
        from conftest import _dispose_offscreen_widgets
        _dispose_offscreen_widgets(app, set(app.topLevelWidgets()) - previous_windows)


def test_faulty_legacy_default_does_not_leave_whiteboard_below_close():
    old = ["mode", "pen", "eraser", "select", "text", "shape", "tools", "folder",
           "undo", "redo", "clear", "settings", "close", "board_style", "whiteboard"]
    new = normalize_layout({"expanded": old})["expanded"]
    assert new.index("whiteboard") < new.index("settings") < new.index("close")
    # Do not reset an unrelated intentionally customized profile.
    custom = ["mode", "whiteboard", "pen", "settings", "close"]
    assert normalize_layout({"expanded": custom})["expanded"] == custom
