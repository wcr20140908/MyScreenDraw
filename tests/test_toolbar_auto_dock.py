# SPDX-License-Identifier: GPL-3.0-or-later
"""Automatic docking uses real entry points, never desktop input."""
import json
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QPoint, QRect

from test_upgrade_settings import app, rig


@pytest.fixture
def controls(rig, monkeypatch):
    panel, canvas = rig.fresh()
    full = QRect(-1200, -80, 1200, 900)
    work = full.adjusted(0, 0, 0, -48)
    monkeypatch.setattr(rig.main.toolbar_windows, "_available_rect",
                        lambda *args, **kwargs: QRect(full if canvas.whiteboard_mode else work))
    monkeypatch.setattr(panel, "heartbeat_refresh", Mock())
    panel.begin_startup_ui()
    panel.set_toolbar_layout({"mouse": ["mode", "settings", "close"],
                              "expanded": ["mode", "pen", "settings", "close"]}, persist=False)
    return panel, canvas, full, work


def group(panel):
    result = panel.logo_window.geometry()
    if not panel._toolbar_collapsed:
        result = result.united(panel.toolbar_window.geometry())
        assert not panel.logo_window.geometry().intersects(panel.toolbar_window.geometry())
    return result


def assert_docked(panel, area, edge, orientation="portrait"):
    rect = group(panel)
    assert area.contains(rect), (area, rect)
    assert edge in ("left", "right")
    if orientation == "landscape":
        assert rect.bottom() == area.bottom()
        assert getattr(rect, edge)() == getattr(area, edge)()
    else:
        assert getattr(rect, edge)() == getattr(area, edge)()
        assert abs((rect.top() + rect.bottom()) - (area.top() + area.bottom())) <= 1


@pytest.mark.parametrize("orientation,edge", [("portrait", "left"), ("portrait", "right"),
                                              ("landscape", "left"), ("landscape", "right")])
def test_first_show_docks_whole_group(controls, orientation, edge):
    panel, _, _, work = controls
    panel.auto_dock_edge = edge
    panel.set_orientation(orientation)
    panel.logo_window.move(-800, 47)
    panel.complete_startup_ui()
    assert panel.auto_dock_controls is True
    assert panel.logo_window.isVisible() and panel.toolbar_window.isVisible()
    assert_docked(panel, work, edge, orientation)


@pytest.mark.parametrize("collapsed", [False, True])
def test_tray_restore_docks_without_expanding_collapsed_toolbar(controls, collapsed):
    panel, _, _, work = controls
    panel.complete_startup_ui()
    if collapsed:
        panel.toggle_toolbar_collapsed()
    panel.lifecycle.hide_to_background()
    panel.logo_window.move(-900, 27)
    panel.lifecycle.restore_from_background()
    assert panel._toolbar_collapsed == collapsed
    assert panel.toolbar_window.isVisible() is (not collapsed)
    assert_docked(panel, work, "left")


@pytest.mark.parametrize("edge", ["left", "right"])
def test_whiteboard_roundtrip_reaches_screen_bottom_then_taskbar_top(controls, edge):
    panel, canvas, full, work = controls
    panel.auto_dock_edge = edge
    panel.set_orientation("landscape")
    panel.complete_startup_ui()
    assert_docked(panel, work, edge, "landscape")
    for _ in range(2):
        panel.toggle_whiteboard()
        assert canvas.whiteboard_mode
        assert_docked(panel, full, edge, "landscape")
        panel.toggle_whiteboard()
        assert not canvas.whiteboard_mode
        assert_docked(panel, work, edge, "landscape")


@pytest.mark.parametrize("orientation", ["portrait", "landscape"])
def test_drag_remembers_side_but_does_not_snap_until_next_show(controls, rig, orientation):
    panel, _, _, work = controls
    panel.set_orientation(orientation)
    panel.complete_startup_ui()
    requested = QPoint(work.right() - 150, work.top() + 30)
    panel.logo_window.move(requested)
    panel._on_logo_dragged(requested)
    assert panel.auto_dock_edge == "right"
    assert panel.logo_window.y() == requested.y()
    panel.lifecycle.hide_to_background()
    panel.lifecycle.restore_from_background()
    assert_docked(panel, work, "right", orientation)
    panel.logo_window.move(requested)
    panel.save_settings()
    again, _ = rig.load()
    assert again.auto_dock_edge == "right"
    assert_docked(again, work, "right", orientation)


def test_disabled_setting_preserves_manual_position_on_reveal_and_restart(controls, rig):
    panel, _, _, _ = controls
    panel.set_auto_dock_controls(False, persist=False)
    panel.complete_startup_ui()
    panel.logo_window.move(-950, 15)
    panel._sync_split_geometry()
    expected = panel.logo_window.pos()
    panel.lifecycle.hide_to_background()
    panel.lifecycle.restore_from_background()
    assert panel.logo_window.pos() == expected
    panel.save_settings()
    payload = json.loads(rig.path.read_text(encoding="utf-8"))
    assert payload["auto_dock_controls"] is False
    again, _ = rig.load()
    assert again.logo_window.pos() == expected
    assert again.auto_dock_controls is False
    assert again.auto_dock_edge == payload["auto_dock_edge"]


@pytest.mark.parametrize("orientation,edge", [("portrait", "right"), ("landscape", "right")])
def test_profile_resize_keeps_dock_but_respects_manual_drag(controls, orientation, edge):
    panel, canvas, _, work = controls
    panel.auto_dock_edge = "right"
    panel.set_orientation(orientation)
    panel.complete_startup_ui()
    original = group(panel)
    panel.set_drawing_mode(not canvas.is_drawing_mode)
    type(panel).heartbeat_refresh(panel)
    assert group(panel).size() != original.size()
    assert_docked(panel, work, edge, orientation)
    panel.set_toolbar_layout({"expanded": ["mode", "pen", "text", "settings", "close"],
                              "mouse": ["mode", "pen"]}, persist=False)
    assert_docked(panel, work, edge, orientation)
    manual = QPoint(-970, 24)
    panel.logo_window.move(manual)
    panel._on_logo_dragged(manual)
    panel.set_drawing_mode(not canvas.is_drawing_mode)
    type(panel).heartbeat_refresh(panel)
    assert panel.logo_window.pos() == manual
    panel.toggle_toolbar_collapsed()
    panel.toggle_toolbar_collapsed()
    assert_docked(panel, work, "left", orientation)


def test_settings_checkbox_persists_and_old_configs_default_to_enabled(controls, rig):
    panel, _, _, _ = controls
    panel.complete_startup_ui()
    panel.open_settings_panel()
    assert panel.auto_dock_checkbox.isChecked()
    panel.auto_dock_checkbox.setChecked(False)
    assert panel.collect_settings()["auto_dock_controls"] is False
    assert json.loads(rig.path.read_text(encoding="utf-8"))["auto_dock_controls"] is False
    panel.load_settings(values={"auto_dock_controls": "invalid", "auto_dock_edge": {}})
    assert panel.auto_dock_controls is True
    assert panel.auto_dock_edge == "left"
    assert panel.auto_dock_checkbox.isChecked()
    assert panel.auto_dock_edge_combo.currentData() == "left"


def test_landscape_side_setting_selection_persists_and_reloads(controls, rig):
    panel, _, _, work = controls
    panel.set_orientation("landscape")
    panel.complete_startup_ui()
    panel.open_settings_panel()
    panel.auto_dock_edge_combo.setCurrentIndex(panel.auto_dock_edge_combo.findData("right"))
    assert panel.auto_dock_edge == "right"
    assert panel.collect_settings()["auto_dock_edge"] == "right"
    assert json.loads(rig.path.read_text(encoding="utf-8"))["auto_dock_edge"] == "right"
    assert_docked(panel, work, "right", "landscape")

    again, _ = rig.load()
    assert again.auto_dock_edge == "right"
    again.set_orientation("landscape")
    again.complete_startup_ui()
    assert_docked(again, work, "right", "landscape")
