# SPDX-License-Identifier: GPL-3.0-or-later
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QRectF, QSignalBlocker
from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtWidgets import QApplication, QWidget

from toolbar_materials import MaterialLayer, MaterialSettings, effective_material, normalize_material, paint_material


@pytest.mark.parametrize("value",[None,"bad",{},1,True])
def test_invalid_preference_is_frost(value):
    assert normalize_material(value)=="frost"


@pytest.mark.parametrize("context",["whiteboard","mouse","unknown"])
def test_liquid_is_not_used_outside_annotation(context):
    assert effective_material("liquid",context)=="frost"


def test_background_alpha_does_not_leak_to_foreground_painting():
    image=QImage(120,80,QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("transparent"))
    painter=QPainter(image)
    paint_material(painter,QRectF(0,0,120,80),kind="frost",color=QColor("#333333"),accent=QColor("blue"),alpha=.35,radius=12)
    assert painter.opacity()==1
    painter.fillRect(40,30,30,20,QColor("red"))
    painter.end()
    assert image.pixelColor(50,40)==QColor("red")
    assert image.pixelColor(30,40).alpha() == 255


def test_live_provider_only_runs_when_visible_in_allowed_context():
    window=QWidget()
    image=QImage(80,50,QImage.Format.Format_RGB32)
    image.fill(QColor("blue"))
    provider=Mock(return_value=image)
    layer=MaterialLayer(window,provider=provider)
    layer.configure(kind="liquid",context="ppt",alpha=.5)
    layer.refresh()
    provider.assert_not_called()
    window.show()
    # Explicit refreshes own the call count, even if Qt delivers a timer tick.
    with QSignalBlocker(layer.timer):
        QApplication.processEvents()
    layer.refresh()
    assert provider.call_count==1 and layer.live
    first=layer.motion.pose
    image.fill(QColor("red"))
    layer.refresh()
    assert layer.backdrop.pixelColor(10,10)==QColor("red") and layer.motion.pose==first
    layer.configure(kind="liquid",context="whiteboard")
    layer.refresh()
    assert layer.effective_kind=="frost" and not layer.live and not layer.timer.isActive()
    assert provider.call_count==2
    assert window.windowOpacity()==1


def test_failed_capture_is_unavailable_and_does_not_spin_or_keep_old_frame():
    window=QWidget()
    provider=Mock(return_value=QImage())
    layer=MaterialLayer(window,provider=provider)
    layer.configure(kind="liquid",context="annotation")
    window.show()
    QApplication.processEvents()
    layer.refresh()
    assert layer.effective_kind=="unavailable" and layer.backdrop.isNull() and not layer.timer.isActive()
    window.hide()
    layer.refresh()
    assert provider.call_count==1


def test_capture_can_recover_once_after_hide_and_show_without_polling_failures():
    window=QWidget()
    frame=QImage(40,40,QImage.Format.Format_RGB32)
    frame.fill(QColor("red"))
    provider=Mock(side_effect=[QImage(),frame])
    layer=MaterialLayer(window,provider=provider)
    layer.configure(kind="liquid",context="ppt")
    window.show()
    QApplication.processEvents()
    layer.refresh()
    assert layer._failed and not layer.timer.isActive()
    layer.refresh()
    assert provider.call_count==1
    window.hide()
    window.show()
    # The timer must restart, while the explicit refresh owns the capture.
    with QSignalBlocker(layer.timer):
        QApplication.processEvents()
    assert layer.timer.isActive()
    layer.refresh()
    assert layer.live and layer.effective_kind=="liquid"
    assert provider.call_count==2
    window.hide()


def test_settings_switches_actual_preview_material_and_keeps_opacity_opaque():
    settings=MaterialSettings()
    observed=[]
    settings.changed.connect(observed.append)
    settings.sync("mica",{"text":"#ffffff"},.4)
    assert settings.preview.layer.kind=="mica"
    assert settings.preview.layer.alpha==.4
    assert settings.preview.windowOpacity()==1
    settings.combo.setCurrentIndex(settings.combo.findData("liquid"))
    assert observed==["liquid"]


def test_real_main_surfaces_keep_icons_opaque_and_save_material(monkeypatch):
    import main
    from PyQt6.QtCore import QTimer
    panel=main.ControlPanel()
    panel.canvas=main.DrawingCanvas(panel)
    for timer in panel.findChildren(QTimer): timer.stop()
    panel.set_toolbar_material("liquid",persist=False)
    panel.set_ui_opacity(40,persist=False)
    assert panel.collect_settings()["toolbar_material"]=="liquid"
    for window in (panel,panel.toolbar_window,panel.logo_window):
        assert window.windowOpacity()==1
        assert window.material_layer.alpha==.4
    panel.canvas.whiteboard_mode=True
    panel.apply_window_opacity()
    assert panel.toolbar_window.material_layer.effective_kind=="frost"


def test_whiteboard_surfaces_do_not_retrigger_each_others_grabs(monkeypatch):
    """A pair of idle tool windows must settle, but real edits must remain live."""
    from PyQt6.QtCore import QRect
    canvas = QWidget()
    canvas.content_revision, canvas.board_style = 0, 'WHITE'
    canvas.setGeometry(0, 0, 500, 350)
    canvas.setStyleSheet('background: blue')
    canvas.show()
    windows = [QWidget(), QWidget()]
    layers = []
    for index, window in enumerate(windows):
        window.setGeometry(30 + index * 150, 32, 100, 50)
        layer = MaterialLayer(window)
        layer.set_canvas_source(canvas)
        layer.configure(context='whiteboard')
        window.show()
        layers.append(layer)
    QApplication.processEvents()
    grab = Mock(wraps=canvas.grab)
    monkeypatch.setattr(canvas, 'grab', grab)
    for layer in layers:
        layer.timer.stop()
        layer.refresh()
        assert layer.backdrop.pixelColor(15, 15) == QColor('blue')
    grab.reset_mock()
    for _ in range(5):
        for layer in layers:
            layer.refresh()
    assert grab.call_count == 0
    canvas.repaint(QRect(40, 40, 30, 20))
    for layer in layers:
        layer.refresh()
    assert grab.call_count == 1
    canvas.setStyleSheet('background: red')
    canvas.repaint()
    for layer in layers:
        layer.refresh()
        assert layer.backdrop.pixelColor(15, 15) == QColor('red')
