# SPDX-License-Identifier: GPL-3.0-or-later
"""Optics and input behavior using synthetic backgrounds, never desktop capture."""
import pytest
from PyQt6.QtCore import QPoint, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtWidgets import QApplication, QPushButton, QWidget

from toolbar_materials import MaterialLayer, paint_material


def scene(width=196, height=56):
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor('#efc374'))
    p = QPainter(image)
    for x in range(0, width, 14):
        p.fillRect(x, 0, 5, height, QColor('#3979ce'))
    p.end()
    return image


def test_liquid_softens_fine_detail_without_washing_out_background_colors():
    source = QImage(160, 80, QImage.Format.Format_RGB32)
    p = QPainter(source)
    for x in range(160):
        p.fillRect(x, 0, 1, 80, QColor('white' if x % 2 else 'black'))
    p.end()
    image = QImage(source.size(), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    paint_material(p, QRectF(image.rect()), kind='liquid', color=QColor('#353b48'),
                   accent=QColor('cyan'), alpha=.35, radius=12, backdrop=source)
    p.end()
    values = [image.pixelColor(x, 40).lightness() for x in range(30, 130)]
    assert max(values) - min(values) < 30
    assert image.pixelColor(80, 40).alpha() == 255


def make_layer(kind='liquid'):
    window = QWidget()
    window.resize(196, 56)
    button = QPushButton('Pen', window)
    button.setGeometry(60, 8, 60, 40)
    layer = MaterialLayer(window, provider=scene)
    layer.configure(kind=kind, context='annotation')
    window.show()
    QApplication.processEvents()
    layer.refresh()
    return window, button, layer


def test_unchanged_capture_has_no_autonomous_breathing_or_repaint():
    window, _, layer = make_layer()
    before = layer.grab().toImage()
    key = layer._render_key
    layer.refresh()
    assert layer.grab().toImage() == before
    assert layer._render_key == key
    window.hide()


def test_button_press_changes_only_material_and_release_returns_to_rest():
    from PyQt6.QtTest import QTest
    window, button, layer = make_layer()
    clicks = []
    button.clicked.connect(lambda: clicks.append(True))
    before = layer.grab().toImage()
    geometry = button.geometry()
    QTest.mousePress(button, Qt.MouseButton.LeftButton)
    QTest.qWait(130)
    assert layer.grab().toImage() != before
    assert button.geometry() == geometry and window.windowOpacity() == 1.
    QTest.mouseRelease(button, Qt.MouseButton.LeftButton)
    QTest.qWait(850)
    assert clicks == [True]
    assert not layer.motion_timer.isActive()
    assert layer.grab().toImage() == before
    window.hide()


@pytest.mark.parametrize('kind', ['frost', 'mica'])
def test_non_liquid_has_no_input_animation(kind):
    from PyQt6.QtTest import QTest
    window, button, layer = make_layer(kind)
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert not layer.motion_timer.isActive()
    window.hide()


@pytest.mark.parametrize('width,height,radius', [(196, 56, 12), (64, 600, 16), (600, 64, 12),
                                               (80, 80, 40), (120, 80, 0), (8, 8, 12)]
                                              + [(196, 56, r) for r in range(1, 12)])
def test_lens_is_bounded_and_has_no_displacement_jump(width, height, radius):
    from liquid_glass import lens_sample
    previous = None
    # Scan across both curved corners and the clear centre at subpixel steps.
    for y in (height/2, .5, min(radius, height/2)):
        for index in range(width*20+1):
            x = index/20
            sx, sy = lens_sample(x, y, width, height, radius)
            assert -.01 <= sx <= width+.01 and -.01 <= sy <= height+.01
            if previous is not None:
                assert abs(sx-previous[0]) < .5 and abs(sy-previous[1]) < .5
            previous = sx, sy
        previous = None
    assert lens_sample(width/2, height/2, width, height, radius) == (width/2, height/2)


@pytest.mark.parametrize('size', [(196, 56), (64, 600), (600, 64), (80, 80), (8, 8)])
def test_uniform_source_has_no_patch_seams_or_missing_pixels(size):
    from liquid_glass import refract_backdrop
    source = QImage(*size, QImage.Format.Format_RGB32)
    source.fill(QColor('#728cbb'))
    for pressure in (0., .5, 1.):
        rendered = refract_backdrop(source, 20, pressure)
        assert rendered == source


def test_lens_bends_edges_but_keeps_the_flat_center_in_place():
    from liquid_glass import refract_backdrop
    source = scene(196, 100)
    output = refract_backdrop(source, 20)
    assert output.copy(24, 24, 148, 52) == source.copy(24, 24, 148, 52)
    assert output.copy(0, 24, 10, 52) != source.copy(0, 24, 10, 52)


def test_geometry_cache_has_a_size_bound_and_reuses_background_independent_map():
    from liquid_glass import lens_mesh
    lens_mesh.cache_clear()
    first = lens_mesh(196, 56, 12, 0)
    assert lens_mesh(196, 56, 12, 0) is first
    for width in range(120, 160):
        assert len(lens_mesh(width, 64, 12, 0)) < 2500
    assert lens_mesh.cache_info().currsize <= 24


@pytest.mark.parametrize('action', ['hide', 'mode', 'failure', 'deactivate', 'resize'])
def test_interaction_stops_when_surface_is_no_longer_valid(action):
    from PyQt6.QtCore import QEvent
    from PyQt6.QtTest import QTest
    from liquid_glass import REST_POSE
    window, button, layer = make_layer()
    QTest.mousePress(button, Qt.MouseButton.LeftButton)
    QTest.qWait(100)
    assert layer.motion.pose != REST_POSE
    if action == 'hide':
        window.hide()
    elif action == 'mode':
        layer.configure(kind='frost', context='whiteboard')
    elif action == 'failure':
        layer.provider = QImage
        layer.refresh()
    elif action == 'resize':
        window.resize(210, 60)
    else:
        QApplication.sendEvent(window, QEvent(QEvent.Type.WindowDeactivate))
    assert not layer.motion_timer.isActive()
    assert layer.motion.pose == REST_POSE
    window.hide()


def test_light_motion_reuses_optical_pixels_and_does_not_capture(monkeypatch):
    from unittest.mock import Mock
    import toolbar_materials as materials
    from liquid_glass import GlassPose
    window, _, layer = make_layer()
    layer.grab()
    refraction = Mock(wraps=materials.refract_backdrop)
    source = Mock(wraps=layer.provider)
    monkeypatch.setattr(materials, 'refract_backdrop', refraction)
    layer.provider = source
    for n in range(12):
        layer.motion.pose = GlassPose(0., n/12, .3)
        layer.grab()
    assert refraction.call_count == source.call_count == 0
    window.hide()


def test_motion_is_time_based_and_settles_after_a_drag():
    from liquid_glass import GlassMotion, REST_POSE
    results = []
    for step in (.01, .02, .04):
        motion = GlassMotion()
        motion.point(.8, .7, 0., down=True)
        for n in range(1, round(.2/step)+1):
            motion.step(n*step)
        results.append(motion.pose.pressure)
        motion.point(.8, .7, .2, down=False)
        for n in range(1, round(1./step)+1):
            active = motion.step(.2+n*step)
        assert not active and motion.pose == REST_POSE
    assert max(results)-min(results) < 1e-8


def test_new_child_button_is_observed_but_an_unrelated_window_is_not():
    from PyQt6.QtTest import QTest
    window, _, layer = make_layer()
    other = QWidget()
    other.show()
    QTest.mousePress(other, Qt.MouseButton.LeftButton)
    assert not layer.motion.down
    button = QPushButton('New', window)
    button.show()
    QTest.mousePress(button, Qt.MouseButton.LeftButton)
    assert layer.motion.down
    QTest.mouseRelease(button, Qt.MouseButton.LeftButton)
    window.hide()
    other.hide()


@pytest.mark.parametrize('radius', [0, 2, 4, 8, 12, 16, 24])
def test_mesh_sampling_matches_the_continuous_lens_on_a_color_ramp(radius):
    from liquid_glass import lens_sample, refract_backdrop
    width, height = 100, 80
    source = QImage(width, height, QImage.Format.Format_RGB32)
    for y in range(height):
        for x in range(width):
            source.setPixelColor(x, y, QColor(round(x*255/(width-1)), round(y*255/(height-1)), 80))
    output = refract_backdrop(source, radius)
    for y in range(3, height-3):
        for x in range(3, width-3):
            sx, sy = lens_sample(x+.5, y+.5, width, height, radius)
            pixel = output.pixelColor(x, y)
            assert abs(pixel.red()-(sx-.5)*255/(width-1)) < 3
            assert abs(pixel.green()-(sy-.5)*255/(height-1)) < 3


@pytest.mark.parametrize('dpr', [1.25, 1.5, 2., 3.])
def test_source_dpr_does_not_leave_blank_strips_or_change_optical_scale(dpr):
    from toolbar_materials import blur_backdrop
    source = scene()
    expected = blur_backdrop(source, source.size(), 4.)
    source.setDevicePixelRatio(dpr)
    assert blur_backdrop(source, source.size(), 4.) == expected


def test_drag_animation_uses_only_its_own_material_state():
    from PyQt6.QtTest import QTest
    from liquid_glass import REST_POSE
    first, _, left = make_layer()
    second, _, right = make_layer()
    first.move(first.pos()+QPoint(40, 25))
    QTest.qWait(60)
    assert left.motion.pose != REST_POSE
    assert right.motion.pose == REST_POSE and not right.motion_timer.isActive()
    QTest.qWait(800)
    assert left.motion.pose == REST_POSE and not left.motion_timer.isActive()
    first.hide()
    second.hide()


def test_mutating_provider_image_is_seen_on_the_next_refresh():
    window, _, layer = make_layer()
    source = scene()
    layer.provider = lambda: source
    layer.refresh()
    before = layer.grab().toImage()
    source.fill(QColor('#804030'))
    layer.refresh()
    assert layer.grab().toImage() != before
    window.hide()


def test_rapid_moves_do_not_restart_the_animation_deadline(monkeypatch):
    from unittest.mock import Mock
    window, _, layer = make_layer()
    start = Mock(wraps=layer.motion_timer.start)
    monkeypatch.setattr(layer.motion_timer, 'start', start)
    for offset in range(60):
        window.move(100+offset, 120+offset)
    assert start.call_count == 1
    window.hide()


def test_release_in_one_panel_does_not_cancel_a_press_in_the_other():
    from PyQt6.QtTest import QTest
    left_window, left_button, left = make_layer()
    right_window, right_button, right = make_layer()
    QTest.mousePress(left_button, Qt.MouseButton.LeftButton)
    QTest.mousePress(right_button, Qt.MouseButton.LeftButton)
    assert left.motion.down and right.motion.down
    QTest.mouseRelease(right_button, Qt.MouseButton.LeftButton)
    assert left.motion.down and not right.motion.down
    # Qt's grab delivers release to the pressed widget even outside its rect.
    QTest.mouseRelease(left_button, Qt.MouseButton.LeftButton, pos=QPoint(-20, -20))
    assert not left.motion.down
    left_window.hide()
    right_window.hide()


def test_losing_mouse_grab_releases_feedback_but_unrelated_button_release_does_not():
    from PyQt6.QtCore import QEvent
    from PyQt6.QtTest import QTest
    from liquid_glass import REST_POSE
    window, button, layer = make_layer()
    QTest.mousePress(button, Qt.MouseButton.LeftButton)
    QTest.qWait(80)
    QTest.mouseRelease(button, Qt.MouseButton.RightButton)
    assert layer.motion.down
    QApplication.sendEvent(button, QEvent(QEvent.Type.UngrabMouse))
    assert not layer.motion.down
    QTest.qWait(850)
    assert layer.motion.pose == REST_POSE and not layer.motion_timer.isActive()
    window.hide()


@pytest.mark.parametrize('dpr', [1.25, 1.5, 2., 3.])
def test_high_dpi_keeps_foreground_sharp_and_background_at_logical_resolution(dpr):
    window, _, layer = make_layer()
    output = QImage(round(window.width()*dpr), round(window.height()*dpr),
                    QImage.Format.Format_ARGB32_Premultiplied)
    output.setDevicePixelRatio(dpr)
    output.fill(Qt.GlobalColor.transparent)
    painter = QPainter(output)
    layer.paint(painter, QRectF(window.rect()))
    painter.fillRect(30, 20, 20, 10, QColor('#ff2468'))
    painter.end()
    assert layer._blurred.size() == window.size()
    assert layer._refracted.size() == window.size()
    assert layer._rendered.size() == output.size()
    assert layer._rendered.devicePixelRatio() == dpr
    assert output.pixelColor(round(40*dpr), round(25*dpr)) == QColor('#ff2468')
    assert output.pixelColor(round(100*dpr), round(25*dpr)).alpha() == 255
    window.hide()


def test_owned_dialog_in_another_window_does_not_animate_its_parent_material():
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QDialog
    window, _, layer = make_layer()
    dialog = QDialog(window)
    button = QPushButton('Dialog', dialog)
    dialog.show()
    QTest.mousePress(button, Qt.MouseButton.LeftButton)
    assert not layer.motion.down
    QTest.mouseRelease(button, Qt.MouseButton.LeftButton)
    window.hide()
