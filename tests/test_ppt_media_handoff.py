# SPDX-License-Identifier: GPL-3.0-or-later
"""PPT takes the restored normal page, never a live camera frame; offscreen only."""
import sys
import traceback

import pytest
from PyQt6.QtCore import QObject, QRect, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QPixmap

from test_upgrade_settings import app, rig
from test_ppt_integration import Worker as FakeWorker, add_ink, info
from media_workspace import DocumentCameraControls
from ppt_integration import PptIntegration


class FakeCamera(QObject):
    frame_ready = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.active = False
        self.starts = 0
        self.stops = 0

    def devices(self):
        return [(b'synthetic', 'Synthetic camera')]

    def start(self, device):
        assert device == b'synthetic'
        self.active = True
        self.starts += 1
        return True

    def stop(self):
        self.active = False
        self.stops += 1


def frame(color):
    image = QImage(600, 400, QImage.Format.Format_RGB32)
    image.fill(QColor(color))
    return image


@pytest.fixture
def handoff(rig, tmp_path, monkeypatch):
    failures = []
    monkeypatch.setattr(sys, 'excepthook', lambda *args: failures.append(
        ''.join(traceback.format_exception(*args))))
    panel, canvas = rig.fresh()
    panel.runtime_context.activate()
    panel.begin_startup_ui()
    canvas.setGeometry(QRect(0, 0, 960, 540))
    worker = FakeWorker()
    controller = PptIntegration(panel, storage_root=tmp_path / 'ppt', worker=worker,
                                activate_show=lambda target: None,
                                screen_rect=lambda target: QRect(0, 0, 960, 540))
    panel.ppt = controller
    controls = DocumentCameraControls(panel, camera_factory=FakeCamera)
    panel.media_window = controls
    panel.lifecycle.register_tool_window(controls)
    controls.show()
    controls.refresh_devices()
    yield panel, canvas, controller, worker, controls
    controls.close()
    assert controller.shutdown()
    assert not failures, '\n'.join(failures)


@pytest.mark.parametrize('takeover', ['automatic', 'manual'])
@pytest.mark.parametrize('normal_mode', ['desktop', 'image', 'whiteboard'])
def test_ppt_stops_camera_before_capturing_normal_page(handoff, takeover, normal_mode):
    panel, canvas, controller, worker, controls = handoff
    if normal_mode == 'image':
        assert controls.document.adopt(QPixmap.fromImage(frame('white'))) is not None
    elif normal_mode == 'whiteboard':
        panel.toggle_whiteboard()
    canvas.push_undo()
    add_ink(canvas, 'normal-ink')
    pages = canvas.serialized_document_pages()
    normal_page = panel.canvas.capture_page()
    signature = canvas.document_signature()
    undo, redo = list(canvas.undo_stack), list(canvas.redo_stack)
    whiteboard = canvas.whiteboard_mode
    original_media_page = controls.document.page

    controls.toggle_live()
    assert controls.camera.active and controls.document.live
    controls.camera.frame_ready.emit(frame('blue'))
    assert canvas._page_id != normal_page['page_id'] and canvas.image_items
    stopped_before = controls.camera.stops

    if takeover == 'automatic':
        worker.snapshot_ready.emit((info(),))
    else:
        worker.snapshot_ready.emit((info(), info('two', hwnd=6001)))
        assert not controller.active and controls.document.live
        assert controller.select_target('one', 5001)

    assert controller.active
    assert not controls.document.live, 'PPT must stop live media before borrowing the canvas'
    assert not controls.camera.active and controls.camera.stops == stopped_before + 1
    assert controller._normal['page'] == normal_page
    assert controller._normal['whiteboard'] is whiteboard
    assert controller._normal['undo'] == undo and controller._normal['redo'] == redo
    assert not canvas.image_annotation_mode and not canvas.image_items
    ppt_page = canvas.capture_page()
    controls.camera.frame_ready.emit(frame('green'))  # A retired driver's late signal.
    assert canvas.capture_page() == ppt_page
    assert not controls.freeze()
    assert canvas.document_signature() == signature
    assert canvas.serialized_document_pages() == pages

    worker.snapshot_ready.emit(())
    assert not controller.active and not controls.document.live and not controls.camera.active
    assert controls.camera.starts == 1
    assert canvas.whiteboard_mode is whiteboard
    assert canvas.capture_page() == normal_page
    assert canvas.undo_stack == undo and canvas.redo_stack == redo
    assert canvas.document_signature() == signature
    assert canvas.serialized_document_pages() == pages
    assert (controls.document.page is None) is (original_media_page is None)


def test_ppt_stops_live_document_without_a_camera_control_window(handoff):
    panel, canvas, controller, worker, controls = handoff
    canvas.push_undo()
    add_ink(canvas, 'normal-ink')
    canvas.save_current_page()
    normal_page = canvas.capture_page()
    undo = list(canvas.undo_stack)
    document = controls.document
    assert document.start_live()
    document.show_frame(frame('blue'))
    panel.media_window = None

    worker.snapshot_ready.emit((info(),))
    assert controller.active
    assert not document.live, 'A live document without controls must also be restored before PPT'
    assert controller._normal['page'] == normal_page
    assert controller._normal['undo'] == undo
    worker.snapshot_ready.emit(())
    assert canvas.capture_page() == normal_page and canvas.undo_stack == undo
