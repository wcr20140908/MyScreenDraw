# SPDX-License-Identifier: GPL-3.0-or-later
"""LOGO radius must remain drawable at the maximum UI radius."""
import pytest
from PyQt6.QtWidgets import QApplication
from toolbar_windows import LogoWindow

THEME = {"button": "#34495e", "button_hover": "#46637f", "accent": "#4da3ff"}

@pytest.mark.parametrize("radius", [12, 24])
def test_logo_rounding_has_transparent_corners_at_every_supported_radius(radius):
    app = QApplication.instance() or QApplication([])
    logo = LogoWindow()
    try:
        logo.apply_theme(THEME, radius, 100)
        logo.show()
        app.processEvents()
        image = logo.grab().toImage()
        assert image.pixelColor(0, 0).alpha() == 0
        assert image.pixelColor(image.width() // 2, image.height() // 2).alpha() == 255
    finally:
        logo.hide()
        logo.deleteLater()
        app.processEvents()


@pytest.mark.parametrize("size", [24, 25, 32, 40])
@pytest.mark.parametrize("already_visible", [False, True])
def test_logo_reclamps_rounding_after_size_change_and_respects_square_setting(size, already_visible):
    app = QApplication.instance() or QApplication([])
    logo = LogoWindow()
    try:
        logo.apply_theme(THEME, 24, 100)
        if already_visible:
            logo.show()
            app.processEvents()
        logo.set_size(size, size)
        logo.show()
        app.processEvents()
        assert logo.grab().toImage().pixelColor(0, 0).alpha() == 0
        logo.apply_theme(THEME, 0, 100)
        app.processEvents()
        assert logo.grab().toImage().pixelColor(0, 0).alpha() == 255
    finally:
        logo.hide()
        logo.deleteLater()
        app.processEvents()


@pytest.mark.parametrize("orientation", ["portrait", "landscape"])
@pytest.mark.parametrize("radius", [0, 12, 24])
def test_real_panel_logo_keeps_original_alignment_and_drawable_rounding(orientation, radius):
    import os
    import main
    from PyQt6.QtCore import QPoint
    from PyQt6.QtGui import QColor, QImage, QPainter
    from conftest import _dispose_offscreen_widgets
    app = QApplication.instance() or QApplication([])
    previous = set(app.topLevelWidgets())
    try:
        panel = main.ControlPanel()
        canvas = main.DrawingCanvas(panel)
        panel.canvas = canvas
        canvas.is_drawing_mode = False
        panel.logo_window.show()
        panel.toolbar_window.show()
        panel.set_orientation(orientation)
        panel.ui_radius = radius
        panel.apply_theme()
        panel._sync_split_geometry()
        app.processEvents()
        logo, toolbar = panel.logo_window, panel.toolbar_window
        if orientation == "portrait":
            assert logo.width() == toolbar.width() and logo.height() == 40
        else:
            assert logo.width() == 40 and logo.height() == toolbar.height()
        image = logo.grab().toImage()
        assert image.pixelColor(0, 0).alpha() == (0 if radius else 255)
        output = os.environ.get("MYSCREENDRAW_VERIFY_LOGO_IMAGE")
        if output and orientation == "portrait" and radius == 24:
            group = logo.geometry().united(toolbar.geometry())
            rendered = QImage(group.width() + 16, group.height() + 16,
                              QImage.Format.Format_ARGB32_Premultiplied)
            rendered.fill(QColor("#f7f7f3"))
            painter = QPainter(rendered)
            for widget in (logo, toolbar):
                offset = widget.pos() - group.topLeft() + QPoint(8, 8)
                painter.drawPixmap(offset, widget.grab())
            painter.end()
            assert rendered.save(output)
    finally:
        _dispose_offscreen_widgets(app, set(app.topLevelWidgets()) - previous)
