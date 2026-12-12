# SPDX-License-Identifier: GPL-3.0-or-later
"""Preferences and PPT isolation with real application widgets, offscreen only."""
import json

import pytest
from PyQt6.QtCore import QEvent, QLineF, QRect, Qt
from PyQt6.QtTest import QTest

import main
from test_upgrade_settings import app, rig
from test_ppt_integration import host, info, add_ink
from test_palm_eraser_integration import send, stroke


def test_settings_controls_immediately_apply_save_and_restore(rig, app):
    panel, canvas = rig.fresh()
    panel.open_settings_panel()
    panel.settings_navigation.select_page("palm_eraser")
    widget = panel.palm_eraser_settings
    widget.enabled_checkbox.setChecked(True)
    widget.area_combo.setCurrentIndex(widget.area_combo.findData("large"))
    widget.sensitivity_combo.setCurrentIndex(widget.sensitivity_combo.findData("high"))
    expected = {"enabled": True, "area": "large", "sensitivity": "high"}
    assert widget.preferences() == expected == canvas.palm_eraser.preferences
    assert json.loads(rig.path.read_text(encoding="utf-8"))["palm_eraser"] == expected
    before = canvas.document_signature()
    widget.restore_button.click()
    assert canvas.document_signature() == before
    reloaded_panel, reloaded_canvas = rig.load()
    assert reloaded_panel.collect_settings()["palm_eraser"] == expected
    assert reloaded_canvas.palm_eraser.preferences == expected


@pytest.mark.parametrize("bad", [None, "true", [], {"enabled": "true", "area": {}, "sensitivity": []}])
def test_bad_preferences_fail_closed_without_losing_other_settings(rig, bad):
    panel, canvas = rig.load({"palm_eraser": bad, "timer_alarm_volume": 27, "pen_width": 9})
    assert canvas.palm_eraser.preferences == {"enabled": False, "area": "medium", "sensitivity": "medium"}
    assert panel.timer_alarm_volume == 27 and canvas.pen_width == 9


def test_loading_older_config_does_not_leave_previously_enabled_palm_active(rig):
    panel, canvas = rig.fresh()
    canvas.palm_eraser.configure({"enabled": True})
    main.atomic_write_json(str(rig.path), {"timer_alarm_volume": 27})
    panel.load_settings()
    assert not canvas.palm_eraser.preferences["enabled"]


def test_classroom_profile_carries_only_valid_palm_preferences():
    from classroom_profiles import normalize_settings
    assert normalize_settings({"palm_eraser": {"enabled": True, "area": "small",
        "sensitivity": "high", "private_document": "discard"}})["palm_eraser"] == {
            "enabled": True, "area": "small", "sensitivity": "high"}


def test_ppt_slide_switch_commits_palm_without_leaking_into_whiteboard(host):
    controller, panel, canvas, worker = host
    normal = canvas.document_signature()
    worker.snapshot_ready.emit((info(),))
    panel.set_tool("PEN", panel.btn_pen)
    canvas.palm_eraser.configure({"enabled": True})
    canvas.test_time = 10.
    canvas.palm_eraser.clock = lambda: canvas.test_time
    add_ink(canvas, "erase-slide-one", QLineF(100, 100, 110, 100))
    add_ink(canvas, "keep-slide-one", QLineF(900, 100, 910, 100))
    assert send(canvas, "Pressed")
    assert send(canvas, "Updated")
    assert [s["id"] for s in canvas.all_segments] == ["keep-slide-one"]
    worker.snapshot_ready.emit((info(slide=901),))
    add_ink(canvas, "slide-two", QLineF(300, 100, 310, 100))
    send(canvas, "Updated", 300)
    send(canvas, "Released", 300)
    assert [s["id"] for s in canvas.all_segments] == ["slide-two"]
    worker.snapshot_ready.emit((info(),))
    assert [s["id"] for s in canvas.all_segments] == ["keep-slide-one"]
    worker.snapshot_ready.emit(())
    assert canvas.document_signature() == normal
    assert [s["id"] for s in canvas.all_segments] == ["normal"]


@pytest.mark.parametrize("width", [800, 1920])
def test_palm_settings_navigation_and_keyboard_remain_reachable(rig, app, monkeypatch, width):
    panel, canvas = rig.fresh()
    monkeypatch.setattr(panel, "screen_geometry", lambda *_: QRect(0, 0, width, 700))
    panel.open_settings_panel()
    panel.settings_navigation.select_page("palm_eraser")
    app.processEvents()
    widget = panel.palm_eraser_settings
    assert widget.isVisible()
    assert panel.settings_scroll.horizontalScrollBar().maximum() == 0
    widget.enabled_checkbox.setFocus()
    QTest.keyClick(widget.enabled_checkbox, Qt.Key.Key_Space)
    assert canvas.palm_eraser.preferences["enabled"]
