# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings use a single readable text style across embedded preference panels."""
import re

import pytest
from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QLabel, QCheckBox
from PyQt6.QtTest import QTest

from test_upgrade_settings import app, rig


def settings_text_pixels(panel):
    # The production stylesheet is the single settings text standard. Keep
    # strict control-to-standard assertions without a stale duplicate size.
    rule = re.search(r'QWidget#SettingsWindow QLabel\s*\{[^}]*font-size:\s*(\d+)px', panel.styleSheet())
    assert rule is not None, 'Shared settings label font rule is required'
    return int(rule.group(1))


@pytest.mark.parametrize('theme_name', ['dark', 'light'])
@pytest.mark.parametrize('scheme', ['classic', 'warm_indigo'])
def test_settings_labels_hints_and_fields_share_font_and_text_color(rig, theme_name, scheme):
    panel, _ = rig.fresh()
    panel.theme_name = theme_name
    panel.color_scheme = scheme
    panel.theme = panel.theme_for(theme_name, scheme, panel.custom_color_schemes)
    panel.apply_theme()
    panel.open_settings_panel()
    QTest.qWait(5)
    content = panel.settings_scroll.widget()
    combo = panel.document_preferences.interval_combo
    assert combo.font().pixelSize() == settings_text_pixels(panel)
    for label in panel.settings_panel.findChildren(QLabel):
        if label.objectName().startswith('releaseNotice'):
            continue
        expected_size = 16 if label.objectName() == 'SettingsPageTitle' else combo.font().pixelSize()
        assert label.font().pixelSize() == expected_size, (label.text(), label.font().pixelSize())
        assert label.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.WindowText) == QColor(panel.theme['text']), label.text()
    for checkbox in content.findChildren(QCheckBox):
        assert checkbox.font().pixelSize() == combo.font().pixelSize()
        assert checkbox.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.WindowText) == QColor(panel.theme['text'])
    for label in content.findChildren(QLabel):
        if label.objectName() == 'SettingsSection':
            assert label.font().bold()


def test_document_help_is_brief_and_uses_shared_hint_role(rig):
    panel, _ = rig.fresh()
    panel.open_settings_panel()
    preferences = panel.document_preferences
    for label in (preferences.preserve_images_hint, preferences.interval_hint, preferences.volume_hint):
        assert label.objectName() == 'SettingsHint'
        assert label.wordWrap()
        assert len(label.text()) < 45


def test_software_cards_follow_theme_changes_without_editing_switches(rig):
    panel, _ = rig.fresh()
    panel.open_settings_panel()
    widget = panel.software_guard.widget
    widget.set_value({"enabled": {"seewo_whiteboard5": True}, "continuous_seewo5": True})
    expected = widget.value()
    edits = []
    widget.changed.connect(edits.append)
    for scheme, theme_name in (("classic", "light"), ("warm_indigo", "dark"),
                               ("warm_indigo", "light"), ("classic", "dark")):
        panel.theme_name = theme_name
        panel.color_scheme = scheme
        panel.theme = panel.theme_for(theme_name, scheme, panel.custom_color_schemes)
        panel.apply_theme()
        QTest.qWait(5)
        for label in widget.findChildren(QLabel):
            assert label.palette().color(QPalette.ColorRole.WindowText) == QColor(panel.theme["text"])
            assert label.font().pixelSize() == settings_text_pixels(panel)
        assert widget.value() == expected
        assert edits == []
