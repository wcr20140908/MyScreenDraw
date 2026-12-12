# SPDX-License-Identifier: GPL-3.0-or-later
"""Import notices must stay reachable above the canvas and release their modal loop."""
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox

from test_upgrade_settings import app, rig


@pytest.mark.parametrize('whiteboard', [True, False])
@pytest.mark.parametrize('source', ['png', 'jpeg', 'invalid', 'missing'])
def test_import_notice_is_in_canvas_stack_and_dismissal_restores_input(rig, monkeypatch, tmp_path, source, whiteboard):
    valid_image = source in ('png', 'jpeg')
    panel, canvas = rig.fresh()
    panel.runtime_context.activate()
    canvas.resize(900, 600)
    canvas.whiteboard_mode = whiteboard
    canvas.show()
    panel.show()
    panel.set_drawing_mode(True)
    path = tmp_path / ('synthetic-import.jpg' if source == 'jpeg' else 'synthetic-import.png')
    if valid_image:
        size = (4200, 3000) if source == 'jpeg' else (320, 200)
        image = QImage(*size, QImage.Format.Format_RGB32)
        image.fill(QColor('#2188cc'))
        assert image.save(str(path))
    elif source == 'invalid':
        path.write_bytes(b'not an image')
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *args, **kwargs: (str(path), ''))
    order = Mock(return_value=(False, None, set()))
    monkeypatch.setattr(rig.main, 'enforce_topmost_order', order)
    monkeypatch.setattr(rig.main, 'set_window_owner', Mock())
    monkeypatch.setattr(rig.main, 'mark_tool_window', Mock())
    monkeypatch.setattr(rig.main, 'disable_touch_gestures', Mock())
    seen, errors = [], []
    pulses = []
    pulse = QTimer(panel)
    pulse.setInterval(10)
    pulse.timeout.connect(lambda: pulses.append(True))
    pulse.start()
    watcher = QTimer(panel)
    watcher.setInterval(20)

    def inspect_and_dismiss():
        box = QApplication.activeModalWidget()
        if not isinstance(box, QMessageBox):
            return
        seen.append(box)
        watcher.stop()
        try:
            assert box.isVisible()
            assert box.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
            assert box.textFormat() == Qt.TextFormat.PlainText
            assert box in panel.lifecycle.teaching_windows(), 'Import notice is absent from the managed canvas layer'
            stack = panel.floating_stack()
            assert box in stack, 'Modal import notice can be covered by the canvas'
            for _ in range(3):
                panel._bound_key = None
                panel.bind_topmost_stack()
                chain = order.call_args.args[0]
                assert chain.index(int(box.winId())) < chain.index(int(canvas.winId()))
            assert box.button(QMessageBox.StandardButton.Ok).isEnabled()
            from PyQt6.QtCore import QPoint
            from PyQt6.QtGui import QPalette
            from PyQt6.QtWidgets import QLabel
            from test_theme_contrast import contrast_ratio
            label = box.findChild(QLabel, 'qt_msgbox_label')
            assert label.isVisible() and label.text()
            image = box.grab().toImage()
            sample = label.mapTo(box, QPoint(-3, label.height() // 2))
            foreground = label.palette().color(QPalette.ColorRole.WindowText)
            background = image.pixelColor(sample)
            assert contrast_ratio(foreground.getRgb()[:3], background.getRgb()[:3]) >= 4.5, (
                foreground.name(), background.name())
        except Exception as exc:
            errors.append(str(exc))
        finally:
            if whiteboard:
                QTest.mouseClick(box.button(QMessageBox.StandardButton.Ok), Qt.MouseButton.LeftButton)
            else:
                QTest.keyClick(box, Qt.Key.Key_Escape)
            if box.isVisible():
                errors.append('Import notice did not dismiss from normal input')
                box.reject()

    watcher.timeout.connect(inspect_and_dismiss)
    watcher.start()
    try:
        result = panel.import_media()
    finally:
        watcher.stop()
        pulse.stop()
    assert result is valid_image
    assert len(seen) == 1
    assert not errors, errors
    assert pulses, 'The Qt event loop stopped during import'
    assert QApplication.activeModalWidget() is None
    assert panel.timer.isActive()
    assert seen[0] not in panel.lifecycle.teaching_windows()
    assert len(canvas.image_items) == int(valid_image)
    if valid_image:
        imported = canvas.image_items[0]['pixmap']
        assert max(imported.width(), imported.height()) <= panel.MAX_IMPORT_PIXELS
        assert imported.toImage().pixelColor(0, 0).blue() > 180
        assert canvas.undo()
        assert not canvas.image_items
        assert canvas.redo()
        assert len(canvas.image_items) == 1


@pytest.mark.parametrize('level', ['information', 'warning', 'critical'])
def test_notice_is_registered_before_exec_and_cleans_up_on_exception(rig, monkeypatch, level):
    panel, _ = rig.fresh()
    panel.runtime_context.activate()
    seen = []

    def execute(box):
        seen.append(box)
        assert box in panel.lifecycle.teaching_windows()
        assert box.text() == '<synthetic>.png'
        assert box.textFormat() == Qt.TextFormat.PlainText
        raise RuntimeError('synthetic dialog failure')

    def unmanaged(*args, **kwargs):
        pytest.fail('Static message boxes bypass managed dialog lifetime')

    monkeypatch.setattr(QMessageBox, 'exec', execute)
    for method in ('information', 'warning', 'critical'):
        monkeypatch.setattr(QMessageBox, method, unmanaged)
    with pytest.raises(RuntimeError, match='synthetic dialog failure'):
        rig.main.notify_user(panel, 'Import result', '<synthetic>.png', level=level)
    assert len(seen) == 1
    assert seen[0] not in panel.lifecycle.teaching_windows()
    assert seen[0] not in panel.lifecycle.dialog_presentation._windows
