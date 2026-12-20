# SPDX-License-Identifier: GPL-3.0-or-later
"""Regressions found while navigating the actual Windows settings dialog."""
import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QScrollBar, QStyleFactory, QWidget


@pytest.mark.parametrize('theme', ['dark', 'light'])
@pytest.mark.parametrize('style', ['Fusion', 'Windows', 'windowsvista'])
def test_settings_scrollbar_track_does_not_use_native_checker_pattern(theme, style):
    import main

    native = QStyleFactory.create(style)
    if native is None:
        pytest.skip('Platform style is not installed')
    panel = main.ControlPanel()
    panel.theme_name = theme
    panel.theme = panel.theme_for(theme)
    panel.apply_theme()
    host = QWidget()
    # Never replace the global QStyle beneath an unrelated widget tree. Qt
    # does not propagate a widget-local style or take ownership of it.
    host.setStyle(native)
    bar = QScrollBar(Qt.Orientation.Vertical, host)
    # Qt destroys children in insertion order; the bar must go first.
    native.setParent(host)
    bar.setStyle(native)
    host.setStyleSheet(panel.styleSheet())
    host.setPalette(panel.palette())
    host.setAutoFillBackground(True)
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
    assert len(colors) == 1, 'Scrollbar track inherited a native checker pattern'


def test_native_style_outlives_the_widgets_using_it(monkeypatch):
    from PyQt6 import sip
    from PyQt6.QtCore import QCoreApplication, QEvent
    import sys

    module = sys.modules[__name__]
    original_create = QStyleFactory.create
    original_bar = QScrollBar
    objects, events = {}, []

    def create(style):
        native = original_create(style)
        objects['native'] = native
        native.destroyed.connect(lambda: events.append(('style', sip.isdeleted(objects['bar']))))
        return native

    def scrollbar(*args):
        bar = original_bar(*args)
        objects['bar'] = bar
        bar.destroyed.connect(lambda: events.append(('bar', True)))
        return bar

    monkeypatch.setattr(QStyleFactory, 'create', create)
    monkeypatch.setattr(module, 'QScrollBar', scrollbar)
    test_settings_scrollbar_track_does_not_use_native_checker_pattern('light', 'Fusion')
    bar = objects['bar']
    if not sip.isdeleted(bar):
        bar.window().deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert events == [('bar', True), ('style', True)], events
