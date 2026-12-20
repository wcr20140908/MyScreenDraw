# SPDX-License-Identifier: GPL-3.0-or-later
"""Non-teaching UI localization on isolated offscreen panels, without devices."""
from unittest.mock import Mock

import pytest

import i18n
from test_upgrade_settings import app, rig


@pytest.mark.parametrize("language", ("zh", "zh_TW", "en"))
def test_tools_menu_uses_active_catalog_without_opening_tools(app, rig, monkeypatch, language):
    # Language preferences are pending until restart. A fresh panel represents
    # startup with this active catalog; no real keyboard, camera or services run.
    monkeypatch.setattr(i18n, "CURRENT", language)
    panel, _ = rig.fresh()
    strings = i18n.TEXT[language]
    expected = {
        "open_document_camera": "camera_entry",
        "open_geometry_lab": "geometry_title",
        "open_calculator": "calculator",
        "open_roster_panel": "roster",
        "open_aid_menu": "aids",
        "open_ppt_presentations": "ppt_choose_target",
        "handle_timer_click": "timer",
        "handle_magnifier_click": "magnifier",
        "handle_spotlight_click": "spotlight",
        "open_background_picker": "background_add",
    }
    assert set(panel.tool_menu_buttons) == set(expected)
    for handler, key in expected.items():
        assert panel.tool_menu_buttons[handler].text() == strings[key], (language, handler)
        assert panel.tool_menu_buttons[handler].text() != key

    # Rebuilding the menu must retain translations and not invoke any tool.
    callbacks = {handler: Mock(__name__=handler) for handler in expected}
    for handler, callback in callbacks.items():
        monkeypatch.setattr(panel, handler, callback)
    panel.setup_tools_sub()
    for handler, key in expected.items():
        assert panel.tool_menu_buttons[handler].text() == strings[key], (language, handler)
        callbacks[handler].assert_not_called()


@pytest.mark.parametrize("language", ("zh", "zh_TW", "en"))
def test_background_dialog_buttons_match_catalog(app, monkeypatch, language):
    from PyQt6.QtWidgets import QDialogButtonBox
    from board_backgrounds_ui import BackgroundPickerDialog

    monkeypatch.setattr(i18n, "CURRENT", language)
    dialog = BackgroundPickerDialog()
    try:
        assert dialog.buttons.button(QDialogButtonBox.StandardButton.Ok).text() == i18n.tr("ok")
        assert dialog.buttons.button(QDialogButtonBox.StandardButton.Cancel).text() == i18n.tr("cancel")
    finally:
        dialog.deleteLater()


@pytest.mark.parametrize("language", ("zh", "zh_TW", "en"))
def test_background_template_grid_fits_wrapped_labels(app, monkeypatch, language):
    from PyQt6.QtCore import QRect, Qt
    from board_backgrounds_ui import BackgroundPickerDialog

    monkeypatch.setattr(i18n, "CURRENT", language)
    dialog = BackgroundPickerDialog()
    try:
        view = dialog.background_list
        assert view.wordWrap()
        assert view.textElideMode() == Qt.TextElideMode.ElideNone
        if language == "en":
            # Native Qt still elides the longer wording despite wrapped-height
            # measurements; keep the concise label verified on the real desktop.
            assert i18n.tr("background_four_line") == "Four-line grid"
        for index in range(view.count()):
            text = view.item(index).text()
            wrapped = view.fontMetrics().boundingRect(
                QRect(0, 0, view.gridSize().width() - 16, 1000), Qt.TextFlag.TextWordWrap, text)
            assert view.gridSize().height() >= view.iconSize().height() + wrapped.height() + 20, (language, text)
    finally:
        dialog.deleteLater()


@pytest.mark.parametrize("language", ("zh", "zh_TW", "en"))
def test_profile_preview_localizes_fields_and_values(app, rig, monkeypatch, language):
    from classroom_profiles_ui import ClassProfilesDialog

    monkeypatch.setattr(i18n, "CURRENT", language)
    panel, _ = rig.fresh()
    before = {"theme": "light", "pen_style": "pen", "smart_shapes": True,
              "pen_width": 3, "pen_color": "#112233", "ui_opacity": 90,
              "palm_eraser": {"enabled": False, "area": "small", "sensitivity": "low"},
              "pen_profiles": {"pen": {"color": "#112233", "width": 3, "speed_width": True}},
              "toolbar_layout": {"expanded": ["mode", "pen", "settings"], "mouse": ["mode"]}}
    after = {"theme": "dark", "pen_style": "fountain", "smart_shapes": False,
             "pen_width": 7, "pen_color": "#445566", "ui_opacity": 70,
             "palm_eraser": {"enabled": True, "area": "large", "sensitivity": "high"},
             "pen_profiles": {"pen": {"color": "#445566", "width": 7, "speed_width": False}},
             "toolbar_layout": {"expanded": ["mode", "pen", "settings", "tools"],
                                "mouse": ["mode", "settings"]}}
    monkeypatch.setattr(panel, "collect_settings", lambda: before)
    panel._classroom_profiles = {"version": 1, "profiles": [{"name": "My class", "settings": after}]}
    dialog = ClassProfilesDialog(panel, i18n.tr, i18n.trf)
    try:
        preview = dialog.preview.text()
        for key in ("pen_style", "smart_shapes", "pen_width", "pen_color", "ui_opacity",
                    "palm_eraser", "pen_profiles", "toolbar_layout", "speed_width"):
            assert key not in preview, (language, key, preview)
        for key in ("light_theme", "dark_theme", "pen_defaults_tool", "pen_fountain",
                    "smart_shapes_on", "smart_shapes_off", "palm_area_large", "palm_sensitivity_high",
                    "toolbar_expanded", "tools", "settings"):
            assert i18n.tr(key) in preview, (language, key, preview)
        assert "true" not in preview and "false" not in preview
        assert "#112233" in preview and "#445566" in preview
        assert "3" in preview and "7" in preview
        assert dialog.list.item(0).text() == "My class"
    finally:
        dialog.deleteLater()
