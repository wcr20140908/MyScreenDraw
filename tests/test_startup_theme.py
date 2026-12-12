# SPDX-License-Identifier: GPL-3.0-or-later
"""Startup should not repolish unchanged window trees or lose saved appearance."""
import pytest
from PyQt6.QtCore import QEvent, QObject

import main


class StyleChanges(QObject):
    def __init__(self, windows):
        super().__init__()
        self.changes = []
        for window in windows:
            window.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.StyleChange:
            self.changes.append(obj)
        return False


@pytest.fixture
def panel():
    panel = main.ControlPanel()
    panel.canvas = main.DrawingCanvas(panel)
    panel.apply_theme()
    return panel


def test_reapplying_same_theme_does_not_repolish_host_and_menu_trees(panel):
    # The toolbar still reapplies its QSS dimensions during layout; removing
    # that pass clips long translations under native Qt scaling.
    watcher = StyleChanges((panel, panel.menu_panel, panel.logo_window))
    panel.apply_theme(relayout=False)
    assert watcher.changes == []


def test_loading_same_radius_does_not_reapply_theme(panel):
    watcher = StyleChanges((panel, panel.menu_panel))
    panel.set_ui_radius(panel.ui_radius, persist=False)
    assert watcher.changes == []


@pytest.mark.parametrize("mode", ["dark", "light"])
def test_startup_applies_saved_appearance_before_revealing_windows(panel, mode):
    panel.begin_startup_ui()
    settings = panel.collect_settings()
    settings.update(theme=mode, ui_radius=21, ui_opacity=73, draw_state="MARKER",
                    update_check_enabled=False)
    assert panel.load_settings(values=settings)
    assert panel.logo_window.isHidden() and panel.toolbar_window.isHidden()
    assert panel.theme_name == mode and panel.ui_radius == 21
    assert "border-radius: 21px" in panel.styleSheet()
    assert panel.menu_panel.styleSheet() == panel.styleSheet()
    assert panel.toolbar_window.material_layer.color.name() == panel.theme["frame"]
    assert not panel.icon_buttons["pen"].icon().isNull()
    assert panel.canvas.draw_state == "MARKER"
    panel.complete_startup_ui()
    assert panel.logo_window.isVisible() and panel.toolbar_window.isVisible()
    assert panel.toolbar_window.windowOpacity() == 1.
    assert panel.toolbar_window.material_layer.alpha == pytest.approx(.73)
