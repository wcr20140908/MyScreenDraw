# SPDX-License-Identifier: GPL-3.0-or-later
"""Regressions found while navigating the actual Windows settings dialog."""
import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QScrollBar, QStyleFactory, QWidget


@pytest.mark.parametrize('theme', ['dark', 'light'])
@pytest.mark.parametrize('style', ['Fusion', 'Windows', 'windowsvista'])
def test_settings_scrollbar_track_does_not_use_native_checker_pattern(theme, style):
    import main

    app = QApplication.instance()
    native = QStyleFactory.create(style)
    if native is None:
        pytest.skip('Platform style is not installed')
    previous = app.style().objectName()
    app.setStyle(native)
    panel = main.ControlPanel()
    panel.theme_name = theme
    panel.theme = panel.theme_for(theme)
    panel.apply_theme()
    host = QWidget()
    host.setStyleSheet(panel.styleSheet())
    host.setPalette(panel.palette())
    host.setAutoFillBackground(True)
    bar = QScrollBar(Qt.Orientation.Vertical, host)
    bar.setRange(0, 100)
    bar.setPageStep(20)
    bar.setGeometry(0, 0, 10, 200)
    host.resize(10, 200)
    host.show()
    QApplication.processEvents()
    frame = host.grab().toImage()
    # At minimum the lower track has no thumb or edge; its fill must be flat.
    colors = {frame.pixelColor(x, y).rgba() for y in range(100, 140) for x in range(3, 7)}
    host.hide()
    panel.hide()
    app.setStyle(previous)
    assert len(colors) == 1, 'Scrollbar track inherited a native checker pattern'
