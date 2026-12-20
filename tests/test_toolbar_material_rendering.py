# SPDX-License-Identifier: GPL-3.0-or-later
"""Render production toolbars against controlled backgrounds, never the desktop."""
from PyQt6.QtCore import QPoint, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap
from PyQt6.QtWidgets import QWidget
import pytest

from toolbar_materials import paint_material
from tests.test_upgrade_settings import app, rig


def solid(size, color):
    image = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(color))
    return image


def test_toolbar_and_logo_outlines_have_antialiased_corners(rig, app):
    panel, _ = rig.fresh()
    for window in (panel.toolbar_window, panel.logo_window):
        window.show()
        app.processEvents()
        image = window.grab().toImage()
        alpha_values = {
            image.pixelColor(x, y).alpha()
            for y in range(image.height())
            for x in range(image.width())
        }
        assert any(0 < alpha < 255 for alpha in alpha_values)
        window.hide()


@pytest.mark.parametrize('kind', ['frost', 'mica', 'liquid'])
@pytest.mark.parametrize('alpha', [0., .4])
def test_material_tint_never_exposes_unprocessed_background(kind, alpha):
    from PyQt6.QtCore import QSize
    image = solid(QSize(100, 100), 'transparent')
    painter = QPainter(image)
    paint_material(painter, QRectF(image.rect()), kind=kind, color=QColor('#353b48'),
                   accent=QColor('cyan'), alpha=alpha, radius=12,
                   backdrop=solid(image.size(), 'red'))
    painter.end()
    # The processed pixels replace the original sharp background. Transparency
    # is represented by the captured background, not a second alpha blend.
    assert image.pixelColor(50, 50).alpha() == 255
    assert image.pixelColor(50, 50).red() > image.pixelColor(50, 50).blue()
    assert image.pixelColor(0, 0).alpha() == 0  # Rounded cutout remains outside the surface.


def test_mouse_mode_frost_uses_the_background_of_the_real_toolbar(rig, app):
    panel, canvas = rig.fresh()
    canvas.is_drawing_mode = False
    canvas.whiteboard_mode = False
    panel.set_toolbar_material('frost', persist=False)
    window = panel.toolbar_window
    window.show()
    app.processEvents()
    layer = window.material_layer
    layer.provider = lambda: solid(window.size(), 'red')
    layer.refresh()
    red = window.grab().toImage().pixelColor(10, 10)
    layer.provider = lambda: solid(window.size(), 'blue')
    layer.refresh()
    blue = window.grab().toImage().pixelColor(10, 10)
    assert red.red() - blue.red() > 30
    assert blue.blue() - red.blue() > 30


def test_whiteboard_frost_samples_its_own_canvas_without_screen_capture(rig, app, monkeypatch):
    from toolbar_materials import NativeBackdrop
    def forbidden(*args):
        pytest.fail('Whiteboard must sample its own canvas, not the desktop')
    monkeypatch.setattr(NativeBackdrop, 'capture', forbidden)
    panel, canvas = rig.fresh()
    canvas.whiteboard_mode = True
    canvas.setGeometry(0, 0, 900, 900)
    canvas.board_style = 'WHITE'
    canvas.show()
    window = panel.toolbar_window
    window.move(30, 30)
    window.show()
    panel.set_toolbar_material('frost', persist=False)
    app.processEvents()
    layer = window.material_layer
    layer.refresh()
    white = window.grab().toImage().pixelColor(10, 10)
    canvas.board_style = 'BLACK'
    canvas.update()
    layer.refresh()
    black = window.grab().toImage().pixelColor(10, 10)
    assert white.lightness() - black.lightness() > 25


def test_whiteboard_shown_after_toolbar_does_not_permanently_disable_material(rig, app):
    panel, canvas = rig.fresh()
    canvas.whiteboard_mode = True
    canvas.setGeometry(0, 0, 900, 900)
    canvas.hide()
    window = panel.toolbar_window
    window.show()
    panel.set_toolbar_material('frost', persist=False)
    layer = window.material_layer
    layer.refresh()
    assert not layer.live
    assert not layer._failed, 'A temporarily hidden canvas is not a capture failure'
    canvas.show()
    app.processEvents()
    layer.refresh()
    assert layer.live and not layer.backdrop.isNull()


def test_unavailable_backdrop_is_explicit_and_keeps_controls_readable(rig, app):
    panel, canvas = rig.fresh()
    canvas.is_drawing_mode = True
    panel.set_toolbar_material('liquid', persist=False)
    window = panel.toolbar_window
    window.show()
    app.processEvents()
    layer = window.material_layer
    layer.provider = QImage
    layer.refresh()
    pixel = window.grab().toImage().pixelColor(10, 10)
    assert pixel.alpha() == 255
    assert layer.status == 'unavailable'
    assert layer.effective_kind == 'unavailable'


def test_mica_uses_a_blurred_source_instead_of_the_same_flat_fill(rig, app):
    panel, canvas = rig.fresh()
    panel.set_toolbar_material('mica', persist=False)
    window = panel.toolbar_window
    window.show()
    app.processEvents()
    layer = window.material_layer
    layer.provider = lambda: solid(window.size(), 'red')
    layer.refresh()
    red = window.grab().toImage().pixelColor(10, 10)
    layer.provider = lambda: solid(window.size(), 'blue')
    layer.refresh()
    blue = window.grab().toImage().pixelColor(10, 10)
    assert red.red() > blue.red() + 15
    assert blue.blue() > red.blue() + 15


@pytest.mark.parametrize('surface', ['toolbar', 'logo', 'ppt-left', 'ppt-right'])
@pytest.mark.parametrize('kind', ['frost', 'mica', 'liquid'])
def test_real_surfaces_refresh_backdrop_and_keep_icon_pixels_opaque(rig, app, surface, kind):
    from ppt_ui import PptToolbar
    from i18n import tr
    panel, canvas = rig.fresh()
    canvas.is_drawing_mode = True
    if surface.startswith('ppt'):
        window = PptToolbar(surface[4:], tr)
        window.apply_theme(panel.theme)
        button = window.buttons['eraser']
    else:
        window = panel.toolbar_window if surface == 'toolbar' else panel.logo_window
        button = panel.icon_buttons['eraser'] if surface == 'toolbar' else window.logo_btn
    window.show()
    app.processEvents()
    pixmap = QPixmap(16, 16)
    pixmap.fill(QColor('#ff2468'))
    button.setIcon(QIcon(pixmap))
    button.setEnabled(True)
    layer = window.material_layer
    for alpha in (.4, 1.):
        layer.configure(kind=kind, context='ppt', alpha=alpha, theme=panel.theme)
        images = []
        for color in ('#ffc000', '#0060ff'):
            layer.provider = lambda color=color: solid(window.size(), color)
            layer.refresh()
            image = window.grab().toImage()
            images.append(image)
            origin = button.mapTo(window, QPoint())
            icon_rect = image.copy(origin.x(), origin.y(), button.width(), button.height())
            assert sum(icon_rect.pixelColor(x, y) == QColor('#ff2468')
                       for x in range(icon_rect.width()) for y in range(icon_rect.height())) > 20
        assert images[0] != images[1], 'The actual toolbar must display the new background'
        assert window.windowOpacity() == 1.
    window.hide()


def test_preview_and_toolbar_use_the_same_backdrop_and_material(rig, app):
    from toolbar_materials import ToolbarMaterialPreview
    panel, canvas = rig.fresh()
    window = panel.toolbar_window
    window.show()
    preview = ToolbarMaterialPreview()
    preview.show()
    app.processEvents()
    preview.surface.resize(window.size())
    preview.resize(window.width()+40, window.height()+40)
    for button in preview.surface.findChildren(QWidget):
        if button is not preview.layer:
            button.hide()
    for kind in ('frost', 'mica', 'liquid'):
        preview.configure(kind, panel.theme, .4)
        window.material_layer.configure(kind=kind, context='annotation', alpha=.4, theme=panel.theme)
        window.material_layer.provider = preview.sample
        window.material_layer.refresh()
        # Render the real layers, excluding unrelated border/selection chrome.
        assert window.material_layer.grab().toImage() == preview.layer.grab().toImage()


def test_preview_crops_the_background_directly_under_the_sample_toolbar(app):
    from toolbar_materials import ToolbarMaterialPreview
    preview = ToolbarMaterialPreview()
    preview.resize(420, 100)
    preview.show()
    app.processEvents()
    background = solid(preview.size(), 'transparent')
    painter = QPainter(background)
    preview.paint_sample(painter, background.rect())
    painter.end()
    assert preview.sample() == background.copy(preview.surface.geometry())


def test_failed_actual_capture_is_reported_separately_from_the_preview(rig, app):
    from toolbar_materials import MaterialSettings
    panel, canvas = rig.fresh()
    canvas.is_drawing_mode = True
    panel.material_settings = MaterialSettings()
    window = panel.toolbar_window
    window.show()
    panel.set_toolbar_material('liquid', persist=False)
    layer = window.material_layer
    layer.provider = QImage
    layer.refresh()
    panel.sync_material_status()
    from i18n import tr
    assert panel.material_settings.status_label.text() == tr('material_status_unavailable')
    layer.provider = lambda: solid(window.size(), 'blue')
    window.hide()
    window.show()
    layer.refresh()
    panel.sync_material_status()
    assert panel.material_settings.status_label.text() == tr('material_status_live')


def test_liquid_refraction_changes_the_rim_and_leaves_the_centre_stable():
    from liquid_glass import GlassPose
    from PyQt6.QtCore import QSize
    background = solid(QSize(80, 180), '#eecc88')
    p = QPainter(background)
    for y in range(0, 180, 16):
        p.fillRect(0, y, 80, 5, QColor('#2468ff'))
    p.end()
    images = []
    for pose in (GlassPose(), GlassPose(1., .8, .8)):
        image = solid(background.size(), 'transparent')
        p = QPainter(image)
        paint_material(p, QRectF(image.rect()), kind='liquid', color=QColor('#353b48'),
                       accent=QColor('cyan'), alpha=1., radius=12, backdrop=background, pose=pose)
        p.end()
        images.append(image)
    assert images[0].copy(20, 20, 40, 140) == images[1].copy(20, 20, 40, 140)
    assert images[0].copy(1, 20, 5, 140) != images[1].copy(1, 20, 5, 140)


def test_unchanged_whiteboard_does_not_render_canvas_again(rig, app):
    from PyQt6.QtCore import QEvent, QObject
    class Paints(QObject):
        count = 0
        def eventFilter(self, watched, event):
            if event.type() == QEvent.Type.Paint:
                self.count += 1
            return False
    panel, canvas = rig.fresh()
    canvas.whiteboard_mode = True
    canvas.show()
    panel.toolbar_window.show()
    panel.set_toolbar_material('frost', persist=False)
    app.processEvents()
    layer = panel.toolbar_window.material_layer
    layer.refresh()
    paints = Paints(canvas)
    canvas.installEventFilter(paints)
    layer.refresh()
    layer.refresh()
    assert paints.count == 0
    canvas.mark_content_changed()
    layer.refresh()
    assert paints.count > 0
