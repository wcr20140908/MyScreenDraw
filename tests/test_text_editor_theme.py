# SPDX-License-Identifier: GPL-3.0-or-later
"""Standalone text editors must remain readable under native palette changes."""
import pytest
from PyQt6.QtGui import QColor, QPalette

from test_upgrade_settings import app, rig


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_text_editor_uses_application_colors_after_show(rig, app, theme):
    panel, _ = rig.fresh()
    if panel.theme_name != theme:
        panel.toggle_theme()
    panel.apply_theme()
    panel._build_text_panel()
    panel.text_panel.show()
    panel.text_input.setPlainText("中文 α 123")
    # Native Windows polishing may reapply the system's palette to a tool window.
    panel.text_panel.setPalette(QPalette())
    app.processEvents()
    palette = panel.text_input.palette()
    assert palette.color(QPalette.ColorRole.Base) == QColor(panel.theme["panel"])
    assert palette.color(QPalette.ColorRole.Text) == QColor(panel.theme["text"])
    assert panel.text_input.toPlainText() == "中文 α 123"
