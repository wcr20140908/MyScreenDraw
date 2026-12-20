# SPDX-License-Identifier: GPL-3.0-or-later
"""Normal toolbar + full-screen image. Offscreen Qt; no real capture or injection."""
from types import SimpleNamespace
import json

import pytest
from PyQt6.QtCore import QObject, QPoint, QPointF, QEvent, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QPixmap, QMouseEvent, QWheelEvent, QEventPoint
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest
from test_upgrade_settings import app, rig
from test_ppt_integration import host
from media_workspace import DocumentCameraControls


class FakeCamera(QObject):
    frame_ready = pyqtSignal(object)
    failed = pyqtSignal(str)
    def __init__(self, parent=None):
        super().__init__(parent)
        self.starts, self.stops = [], 0
    def devices(self): return [(b'synthetic', 'Synthetic camera')]
    def start(self, device): self.starts.append(device); return True
    def stop(self): self.stops += 1


def image(width=600, height=400, color='#ffffff'):
    result = QImage(width, height, QImage.Format.Format_RGB32)
    result.fill(QColor(color))
    return result


@pytest.fixture(autouse=True)
def qt_slot_failures(monkeypatch):
    import sys
    import traceback
    failures=[]
    monkeypatch.setattr(sys,'excepthook',lambda *args:failures.append(''.join(traceback.format_exception(*args))))
    yield
    assert not failures, '\n'.join(failures)


@pytest.fixture
def media(rig, tmp_path):
    panel, cv = rig.fresh()
    panel.runtime_context.activate()
    panel.begin_startup_ui()
    cv.resize(900, 600)
    source = tmp_path / 'sample.png'
    assert image().save(str(source))
    before = set(QApplication.topLevelWidgets())
    item = panel.import_image_file(str(source))
    assert item and panel.canvas is cv
    assert set(QApplication.topLevelWidgets()) == before
    assert cv.isVisible() and cv.image_annotation_mode and not cv.whiteboard_mode
    yield panel, cv


def mouse(cv, kind, point):
    kind = {'press': QEvent.Type.MouseButtonPress, 'move': QEvent.Type.MouseMove,
            'release': QEvent.Type.MouseButtonRelease}[kind]
    button = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton
    buttons = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton
    event = QMouseEvent(kind, point, QPointF(cv.mapToGlobal(point.toPoint())), button, buttons,
                        Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(cv, event)


def write_line(panel, cv):
    panel.set_tool('PEN', panel.btn_pen)
    cv.pen_color = QColor('#d73a49')
    for kind, point in [('press', QPointF(180,180)), ('move', QPointF(240,180)), ('release', QPointF(290,180))]:
        mouse(cv, kind, cv.to_view(point))
    assert cv.all_segments


def test_normal_toolbar_image_pan_zoom_input_and_pixels(media):
    panel, cv = media
    assert not panel.page_rail.isVisible()
    assert 'open_image_workspace' not in panel.tool_menu_buttons
    assert not hasattr(panel, 'btn_image_workspace')
    write_line(panel, cv)
    before = [(s['line'].p1(), s['line'].p2()) for s in cv.all_segments]
    history = len(cv.undo_stack)
    assert not cv.is_roaming and not cv._mouse_passthrough
    anchor = QPointF(260,230)
    world = cv.to_document(anchor)
    wheel = QWheelEvent(anchor, anchor, QPoint(), QPoint(0,120), Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.ScrollUpdate, False)
    QApplication.sendEvent(cv,wheel)
    assert (cv.to_document(anchor)-world).manhattanLength() < 1e-6
    assert [(s['line'].p1(),s['line'].p2()) for s in cv.all_segments] == before
    assert len(cv.undo_stack) == history
    marker = cv.all_segments[-1]['line'].pointAt(.5)
    QApplication.processEvents()
    rendered = cv.grab().toImage()
    color = rendered.pixelColor(cv.to_view(marker).toPoint())
    assert color.red() > color.blue()+40, color.name()


def test_image_mouse_mode_passes_through_without_panning_then_board_still_roams(media,rig,monkeypatch):
    panel,cv=media
    native=[]
    monkeypatch.setattr(rig.main,'set_canvas_passthrough',lambda hwnd,enabled:native.append(enabled))
    write_line(panel,cv)
    view=cv.board_view.to_data()
    history=len(cv.undo_stack)
    panel.icon_buttons['mode'].click()
    assert not cv.is_drawing_mode and not cv.is_roaming
    assert cv._mouse_passthrough and native[-1] is True
    assert cv.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    assert panel.btn_mode.text()==rig.main.tr('mouse')
    assert panel.icon_buttons['mode'].text()==rig.main.tr('mouse')
    panel.update_whiteboard_ui();panel.sync_icon_buttons()
    assert panel.icon_buttons['mode'].text()==rig.main.tr('mouse')
    mouse(cv,'press',QPointF(200,200));mouse(cv,'move',QPointF(260,230));mouse(cv,'release',QPointF(260,230))
    wheel=QWheelEvent(QPointF(260,230),QPointF(260,230),QPoint(),QPoint(0,120),
                     Qt.MouseButton.NoButton,Qt.KeyboardModifier.NoModifier,Qt.ScrollPhase.ScrollUpdate,False)
    QApplication.sendEvent(cv,wheel)
    points=[SimpleNamespace(id=lambda i=i:i,position=lambda x=x:QPointF(x,200),
                            state=lambda:QEventPoint.State.Pressed,pressure=lambda:1.) for i,x in [(1,100),(2,200)]]
    assert not cv._handle_touch(SimpleNamespace(type=lambda:QEvent.Type.TouchBegin,points=lambda:points))
    assert cv.board_view.to_data()==view and len(cv.undo_stack)==history
    assert cv._mouse_passthrough and not cv._image_touch_navigation
    panel.set_tool('PEN',panel.btn_pen)
    assert cv.is_drawing_mode and not cv._mouse_passthrough and native[-1] is False
    panel.toggle_whiteboard();panel.set_drawing_mode(False)
    assert cv.whiteboard_mode and cv.is_roaming and not cv._mouse_passthrough
    assert panel.btn_mode.text()==rig.main.tr('canvas_roam')
    panel.toggle_whiteboard()
    assert cv.image_annotation_mode and not cv.is_roaming and cv._mouse_passthrough
    assert panel.icon_buttons['mode'].text()==rig.main.tr('mouse')


@pytest.mark.parametrize('icon', [False, True])
def test_hold_removes_only_picture_short_click_only_ink_and_each_has_undo_redo(media, icon):
    panel, cv = media
    write_line(panel,cv)
    before = [(s['line'].p1(),s['line'].p2()) for s in cv.all_segments]
    view = cv.board_view.to_data()
    button = panel.icon_buttons['clear'] if icon else panel.btn_clear
    gesture = panel._icon_clear_gesture if icon else panel._clear_gesture
    button.show(); QApplication.processEvents()
    gesture.timer.setInterval(5)
    QTest.mousePress(button, Qt.MouseButton.LeftButton)
    assert button.isDown() and gesture.timer.isActive()
    from PyQt6.QtCore import QElapsedTimer
    elapsed = QElapsedTimer()
    elapsed.start()
    while not gesture.held and gesture.timer.isActive() and elapsed.elapsed() < 1000:
        QTest.qWait(10)
    assert gesture.held, {'cancelled': gesture.cancelled, 'down': button.isDown(),
                          'same_page': gesture._same_page(), 'elapsed_ms': elapsed.elapsed()}
    QTest.mouseRelease(button, Qt.MouseButton.LeftButton)
    assert not cv.image_items and [(s['line'].p1(),s['line'].p2()) for s in cv.all_segments] == before
    assert cv.board_view.to_data() == view
    QTest.mouseClick(button,Qt.MouseButton.LeftButton)
    assert not cv.all_segments and not cv.image_items
    assert cv.undo() and cv.all_segments and not cv.image_items
    assert cv.undo() and cv.all_segments and cv.image_items
    assert cv.redo() and cv.all_segments and not cv.image_items
    assert cv.redo() and not cv.all_segments and not cv.image_items


def test_click_clear_keeps_picture_even_when_preserve_preference_disabled(media):
    panel,cv=media
    panel.preserve_original_images=False
    write_line(panel,cv)
    panel.icon_buttons['clear'].click()
    assert cv.image_items and not cv.all_segments
    assert cv.undo() and cv.all_segments


def test_board_separate_from_picture_and_return_restores_ink_view_and_history(media):
    panel,cv=media
    write_line(panel,cv)
    picture=panel.image_annotation
    snapshot=panel.image_annotation.canvas.capture_page()
    undo=len(cv.undo_stack)
    panel.icon_buttons['whiteboard'].click()
    assert cv.whiteboard_mode and not cv.image_items and not cv.all_segments
    write_line(panel,cv)
    cv.new_page(); write_line(panel,cv)
    cv.save_current_page()
    board=[panel_canvas for panel_canvas in cv.pages]
    panel.icon_buttons['whiteboard'].click()
    assert not cv.whiteboard_mode and cv.image_items
    assert cv._page_id == snapshot['page_id'] and len(cv.undo_stack)==undo
    assert cv.board_view.to_data()==snapshot['view'] and len(cv.pages)==2
    assert cv.undo() and not cv.all_segments and cv.image_items
    assert cv.redo() and cv.all_segments
    panel.icon_buttons['whiteboard'].click()
    assert cv.whiteboard_mode and cv.current_page==1 and cv.all_segments and not cv.image_items
    assert cv.pages==board
    panel.icon_buttons['whiteboard'].click()
    assert cv.image_items and cv.all_segments


@pytest.mark.parametrize('on_board', [False, True])
def test_project_and_autosave_keep_both_board_and_normal_picture(media,tmp_path,on_board):
    panel,cv=media
    write_line(panel,cv)
    panel.toggle_whiteboard(); write_line(panel,cv)
    if not on_board: panel.toggle_whiteboard()
    target=tmp_path/'both.msd'
    assert panel.save_project(str(target))
    data=json.loads(target.read_text('utf-8'))
    assert len(data['pages'])==2 and data['pages'][-1]['image_annotation'] is True
    assert data['pages'][0]['segments'] and not data['pages'][0]['images']
    assert data['pages'][1]['segments'] and data['pages'][1]['images']
    assert data['current_page']==int(not on_board)
    panel.project_dirty=False
    assert panel.open_project_from_path(str(target))
    assert cv.whiteboard_mode is on_board
    if on_board: panel.toggle_whiteboard()
    assert cv.image_items and cv.all_segments and not cv.whiteboard_mode
    assert panel.apply_autosave_data(data)
    assert cv.whiteboard_mode is on_board
    if on_board: panel.toggle_whiteboard()
    assert cv.image_items and cv.all_segments


@pytest.mark.parametrize('existing_ink', [False, True])
@pytest.mark.parametrize('palm_enabled', [False, True])
def test_pinching_has_no_stray_dot_and_returns_to_single_finger_ink(media, existing_ink, palm_enabled):
    panel,cv=media
    if existing_ink:
        write_line(panel, cv)
    cv.palm_eraser.configure({'enabled': palm_enabled})
    before = list(cv.all_segments)
    P,U,R=QEventPoint.State.Pressed,QEventPoint.State.Updated,QEventPoint.State.Released
    def send(kind,*rows):
        points=[SimpleNamespace(id=lambda i=i:i, position=lambda x=x:QPointF(x,200),
                                state=lambda s=s:s, pressure=lambda:1.) for i,s,x in rows]
        from PyQt6.QtGui import QInputDevice
        device = SimpleNamespace(type=lambda: QInputDevice.DeviceType.TouchScreen,
                                 capabilities=lambda: QInputDevice.Capability.Position)
        assert cv._handle_touch(SimpleNamespace(type=lambda:kind,points=lambda:points,
                                               pointingDevice=lambda: device))
    initial=len(cv.undo_stack)
    send(QEvent.Type.TouchBegin,(1,P,100))
    send(QEvent.Type.TouchUpdate,(1,U,120))
    assert len(cv.all_segments) > len(before) and len(cv.undo_stack) == initial
    send(QEvent.Type.TouchUpdate,(1,U,120),(2,P,220))
    zoom=cv.board_view.zoom
    send(QEvent.Type.TouchUpdate,(1,U,100),(2,U,260))
    assert cv.board_view.zoom==pytest.approx(zoom*1.6)
    send(QEvent.Type.TouchEnd,(1,R,100),(2,R,260))
    assert cv.all_segments == before and len(cv.undo_stack)==initial and not cv._image_touch_navigation
    send(QEvent.Type.TouchBegin,(1,P,150))
    send(QEvent.Type.TouchUpdate,(1,U,180))
    send(QEvent.Type.TouchEnd,(1,R,210))
    assert len(cv.all_segments) > len(before) and len(cv.undo_stack)==initial+1


def test_split_palm_and_two_finger_pinch_keep_separate_ownership(media):
    from test_palm_edge import frame, patch, AreaPoint
    panel, cv = media
    write_line(panel, cv)
    cv.palm_eraser.configure({'enabled': True})
    view = cv.board_view.to_data()
    anchor = cv.to_view(QPointF(220, 180))
    original = len(cv.all_segments)
    for t, phase in ((0, 'Pressed'), (25, 'Updated'), (48, 'Released')):
        points = patch(phase, anchor.x() + t)
        for pt in points:
            pt._pos = (pt.position().x(), pt.position().y() + anchor.y() - 100)
        assert frame(cv, t, *points)
    assert cv.board_view.to_data() == view and not cv._image_touch_navigation
    assert len(cv.all_segments) < original and len(cv.image_items) == 1
    assert cv.undo() and len(cv.all_segments) == original
    zoom = cv.board_view.zoom
    for t, phase in ((0, 'Pressed'), (25, 'Updated'), (48, 'Released')):
        assert frame(cv, t, AreaPoint(phase, 120-t, area=(15, 15)),
                     AreaPoint(phase, 150+t, area=(14, 14), contact_id=2))
    assert cv.board_view.zoom > zoom
    assert not cv._image_touch_navigation and len(cv.all_segments) == original


def test_camera_controls_use_original_canvas_freeze_and_hide_without_loss(media):
    panel,cv=media
    write_line(panel,cv)
    original=panel.image_annotation.canvas.capture_page()
    controls=DocumentCameraControls(panel,camera_factory=FakeCamera)
    panel.media_window=controls
    panel.lifecycle.register_tool_window(controls)
    controls.show(); controls.refresh_devices()
    assert not controls.camera.starts
    controls.toggle_live(); assert panel.image_annotation.live
    for i in range(15): controls.camera.frame_ready.emit(image(color='#99bbff'))
    assert cv is panel.canvas and not cv.all_segments and not cv.undo_stack
    assert controls.freeze() and not panel.image_annotation.live
    assert cv.image_items and cv.image_items[0]['pixmap'].toImage().pixelColor(0,0)==QColor('#99bbff')
    assert cv.undo() and cv.all_segments and cv.image_items[0]['pixmap'].toImage().pixelColor(0,0)==QColor('white')
    assert cv._page_id==original['page_id']
    controls.toggle_live(); controls.hide()
    assert not panel.image_annotation.live and cv.all_segments
    controls.show(); assert not panel.image_annotation.live
    controls.close()


def test_real_source_mailbox_stall_disconnect_and_old_driver_callbacks(app, monkeypatch):
    import media_sources as sources
    from PyQt6 import QtMultimedia as mm
    class Driver(QObject):
        errorOccurred=pyqtSignal()
        def __init__(self,device,parent):super().__init__(parent)
        def start(self):pass
        def stop(self):pass
    class Sink(QObject):videoFrameChanged=pyqtSignal(object)
    class Session(QObject):
        def setCamera(self,obj):self.camera=obj
        def setVideoSink(self,obj):self.sink=obj
    devices=[SimpleNamespace(id=lambda:b'test',description=lambda:'Test')]
    monkeypatch.setattr(mm,'QMediaDevices',SimpleNamespace(videoInputs=lambda:devices))
    monkeypatch.setattr(mm,'QCamera',Driver);monkeypatch.setattr(mm,'QMediaCaptureSession',Session);monkeypatch.setattr(mm,'QVideoSink',Sink)
    now=[42.];monkeypatch.setattr(sources,'monotonic',lambda:now[0])
    source=sources.CameraSource();frames=[];errors=[]
    source.frame_ready.connect(frames.append);source.failed.connect(errors.append)
    assert source.devices()==[(b'test','Test')] and source.camera is None
    assert source.start(b'test');old_sink,old_camera=source.sink,source.camera
    for color in ('red','green','blue'):old_sink.videoFrameChanged.emit(mm.QVideoFrame(image(10,5,color)))
    source._display_latest();source._display_latest()
    assert len(frames)==1 and frames[0].pixelColor(0,0)==QColor('blue')
    now[0]+=9;source._display_latest()
    assert errors==['camera_stalled'] and source.camera is None and not source.timer.isActive()
    assert source.start(b'test')
    old_camera.errorOccurred.emit();old_sink.videoFrameChanged.emit(mm.QVideoFrame(image()))
    source._display_latest()
    assert source.camera is not None and len(frames)==1 and len(errors)==1
    source.camera.errorOccurred.emit()
    assert source.camera is None and errors[-1]=='camera_unavailable'
    devices.clear();assert not source.start(b'test') and source.pending is None


def test_import_while_on_board_returns_to_normal_image_without_copying_board(rig,tmp_path):
    panel,cv=rig.fresh()
    panel.runtime_context.activate()
    cv.resize(900,600)
    panel.toggle_whiteboard();write_line(panel,cv)
    cv.save_current_page()
    board=cv.capture_page(); history=len(cv.undo_stack)
    path=tmp_path/'from-board.png'; assert image().save(str(path))
    assert panel.import_image_file(str(path))
    assert not cv.whiteboard_mode and cv.image_items and not cv.all_segments
    panel.toggle_whiteboard()
    assert cv.whiteboard_mode and cv.all_segments and not cv.image_items
    assert cv._page_id==board['page_id'] and len(cv.undo_stack)==history
    panel.toggle_whiteboard()
    assert cv.image_items and not cv.all_segments


def test_replacing_picture_and_failed_import_preserve_ink_and_undo(media,tmp_path):
    panel,cv=media
    write_line(panel,cv)
    ink=[(s['line'].p1(),s['line'].p2()) for s in cv.all_segments]
    file=tmp_path/'second.png'; assert image(color='#99bbff').save(str(file))
    assert panel.import_image_file(str(file))
    assert len(cv.image_items)==1 and cv.image_items[0]['pixmap'].toImage().pixelColor(0,0)==QColor('#99bbff')
    assert [(s['line'].p1(),s['line'].p2()) for s in cv.all_segments]==ink
    assert cv.undo() and cv.image_items[0]['pixmap'].toImage().pixelColor(0,0)==QColor('white')
    assert cv.redo() and cv.image_items[0]['pixmap'].toImage().pixelColor(0,0)==QColor('#99bbff')
    invalid=tmp_path/'invalid.png';invalid.write_bytes(b'not an image')
    before=panel.image_annotation.canvas.capture_page()
    assert panel.import_image_file(str(invalid)) is None
    assert cv.capture_page()==before


@pytest.mark.parametrize('fmt', ['PNG', 'PDF'])
def test_image_export_never_calls_desktop_capture(media, monkeypatch, fmt):
    panel, cv = media
    write_line(panel, cv)
    monkeypatch.setattr(panel, 'grab_screen', lambda: pytest.fail('Image export must not capture desktop'))
    monkeypatch.setattr(panel, '_show_export_result', lambda *args: None)
    result = panel.export_pages(fmt)
    assert result.success and result.total == 1 and result.exported_indices == (1,)
    path, = result.exported_paths
    if fmt == 'PNG':
        colors = QImage(path)
    else:
        from PyQt6.QtPdf import QPdfDocument
        document = QPdfDocument(None)
        try:
            assert document.load(path) == QPdfDocument.Error.None_
            assert document.pageCount() == 1
            colors = document.render(0, cv.size())
        finally:
            document.close()
    assert not colors.isNull()
    colors = colors.convertToFormat(QImage.Format.Format_RGBA8888)
    pixels = colors.constBits().asstring(colors.sizeInBytes())
    assert any(red > blue + 40 and alpha for red, blue, alpha in
               zip(pixels[0::4], pixels[2::4], pixels[3::4]))


def test_camera_live_from_board_restores_board_and_freeze_creates_normal_image(rig):
    panel,cv=rig.fresh();panel.runtime_context.activate()
    panel.toggle_whiteboard();write_line(panel,cv)
    original=cv.capture_page()
    controls=DocumentCameraControls(panel,camera_factory=FakeCamera)
    panel.media_window=controls;panel.lifecycle.register_tool_window(controls)
    controls.show();controls.refresh_devices();controls.toggle_live()
    assert not cv.whiteboard_mode and not cv.all_segments
    controls.camera.frame_ready.emit(image())
    controls.stop_live()
    assert cv.whiteboard_mode and cv.capture_page()==original
    controls.toggle_live();controls.camera.frame_ready.emit(image(color='#99bbff'))
    assert controls.freeze() and not cv.whiteboard_mode and cv.image_items and not cv.all_segments
    panel.toggle_whiteboard()
    assert cv.whiteboard_mode and cv._page_id==original['page_id'] and cv.all_segments
    controls.close()


def test_cancelled_hold_and_hold_after_board_switch_do_not_remove_image(media):
    panel,cv=media
    button=panel.icon_buttons['clear']; gesture=panel._icon_clear_gesture
    button.show();gesture.timer.setInterval(10000)
    QTest.mousePress(button,Qt.MouseButton.LeftButton)
    panel.toggle_whiteboard()
    gesture._hold()
    QTest.mouseRelease(button,Qt.MouseButton.LeftButton)
    panel.toggle_whiteboard()
    assert cv.image_items
    QTest.mousePress(button,Qt.MouseButton.LeftButton)
    QApplication.sendEvent(button,QEvent(QEvent.Type.Hide))
    assert not gesture.timer.isActive()
    button.setDown(False)


def test_camera_controls_follow_reopened_document_and_live_does_not_autosave(media,tmp_path):
    panel,cv=media
    write_line(panel,cv)
    controls=DocumentCameraControls(panel,camera_factory=FakeCamera)
    panel.media_window=controls;panel.lifecycle.register_tool_window(controls)
    controls.show();controls.refresh_devices();controls.toggle_live()
    controls.camera.frame_ready.emit(image())
    panel.auto_save()
    assert panel._autosave_future is None
    dest=tmp_path/'live-save.msd'; assert panel.save_project(str(dest))
    assert not panel.image_annotation.live
    old=panel.image_annotation
    normal={'segments':[],'texts':[],'shapes':[],'images':[]}
    cv.restore_document_pages([normal],0,False)
    assert panel.image_annotation is None
    assert controls.document is not old and controls.document.canvas is cv
    controls.toggle_live();controls.camera.frame_ready.emit(image())
    assert controls.freeze() and cv.image_items and not cv.whiteboard_mode
    controls.close()


def test_eraser_touch_after_pinch_returns_mouse_input(media):
    panel,cv=media
    cv._touch_owns_input=True
    panel.set_tool('ERASER',panel.btn_eraser)
    point=SimpleNamespace(id=lambda:1,position=lambda:QPointF(100,100),
                          state=lambda:QEventPoint.State.Pressed,pressure=lambda:1.)
    assert not cv._handle_touch(SimpleNamespace(type=lambda:QEvent.Type.TouchBegin,points=lambda:[point]))
    assert not cv._touch_owns_input


def test_import_while_camera_is_live_releases_device_before_adopting_picture(media,tmp_path):
    panel,cv=media
    controls=DocumentCameraControls(panel,camera_factory=FakeCamera)
    panel.media_window=controls;panel.lifecycle.register_tool_window(controls)
    controls.show();controls.refresh_devices();controls.toggle_live()
    before=controls.camera.stops
    source=tmp_path/'replace-camera.png';assert image().save(str(source))
    assert panel.import_image_file(str(source))
    assert not panel.image_annotation.live and controls.camera.stops>before and cv.image_items
    controls.close()


def test_ppt_borrows_canvas_without_changing_image_document(host,tmp_path):
    from test_ppt_integration import info,add_ink
    controller,panel,cv,worker=host
    path=tmp_path/'ppt-base.png';assert image().save(str(path))
    assert panel.import_image_file(str(path))
    write_line(panel,cv)
    before=cv.document_signature()
    pages=cv.serialized_document_pages()
    history=list(cv.undo_stack)
    worker.snapshot_ready.emit((info(),))
    assert controller.active and not cv.image_annotation_mode
    add_ink(cv,'ppt-only')
    assert cv.document_signature()==before and cv.serialized_document_pages()==pages
    worker.snapshot_ready.emit(())
    assert not controller.active and cv.image_annotation_mode and cv.image_items
    assert cv.undo_stack==history and cv.document_signature()==before


def test_autosave_written_from_picture_contains_separate_whiteboard(media,rig,tmp_path,monkeypatch):
    from persistence import read_json_maybe_gz
    panel,cv=media
    root=tmp_path/'autosave-output';root.mkdir()
    monkeypatch.setattr(rig.main,'AUTOSAVE_DIR',str(root))
    write_line(panel,cv)
    panel.toggle_whiteboard();write_line(panel,cv);panel.toggle_whiteboard()
    panel.auto_save()
    assert panel.wait_for_autosave(10)
    saved=list(root.glob('*.json.gz'))
    assert len(saved)==1
    data=read_json_maybe_gz(str(saved[0]))
    assert len(data['pages'])==2 and data['current_page']==1
    assert data['pages'][0]['segments'] and not data['pages'][0]['images']
    assert data['pages'][1]['image_annotation'] and data['pages'][1]['images']
    panel.shutdown_autosave()


def test_first_image_import_preserves_identity_through_older_desktop_undo(rig, tmp_path):
    panel, cv = rig.fresh()
    panel.runtime_context.activate()
    cv.resize(900, 600)
    write_line(panel, cv)
    panel.clear()
    source = tmp_path / 'history.png'
    assert image().save(str(source))
    assert panel.import_image_file(str(source))
    assert cv.undo() and not cv.image_items
    assert cv.undo() and cv.all_segments
    assert cv.image_annotation_mode
    restored = cv.capture_page()
    assert cv.serialized_document_pages()[-1]['segments']
    target = tmp_path / 'history.msd'
    assert panel.save_project(str(target))
    saved = json.loads(target.read_text(encoding='utf-8'))
    assert saved['pages'][-1]['image_annotation'] and saved['pages'][-1]['segments']
    panel.toggle_whiteboard()
    panel.toggle_whiteboard()
    assert cv.image_annotation_mode and not cv.image_items
    assert cv.all_segments == restored['segments']


@pytest.mark.parametrize('icon', [False, True])
def test_clear_press_cannot_clear_another_page_after_switch(media, icon):
    panel, cv = media
    panel.toggle_whiteboard()
    write_line(panel, cv)
    board = cv.capture_page()
    panel.toggle_whiteboard()
    button = panel.icon_buttons['clear'] if icon else panel.btn_clear
    button.show()
    QTest.mousePress(button, Qt.MouseButton.LeftButton)
    panel.toggle_whiteboard()
    gesture = panel._icon_clear_gesture if icon else panel._clear_gesture
    gesture._hold()
    QTest.mouseRelease(button, Qt.MouseButton.LeftButton)
    assert cv.whiteboard_mode and cv.all_segments == board['segments']
    assert cv._page_id == board['page_id']


def test_live_from_desktop_commits_active_ink_before_borrowing_canvas(rig):
    panel, cv = rig.fresh()
    panel.runtime_context.activate()
    panel.set_tool('PEN', panel.btn_pen)
    mouse(cv, 'press', QPointF(100, 100))
    mouse(cv, 'move', QPointF(160, 100))
    assert cv.all_segments and not cv.undo_stack
    document = panel._ensure_image_annotation()
    document.start_live()
    document.show_frame(image())
    document.stop_live()
    assert cv.all_segments and len(cv.undo_stack) == 1
    assert cv.undo() and not cv.all_segments


@pytest.mark.parametrize('action', ['new', 'duplicate', 'pdf'])
def test_complete_document_limit_reserves_the_image_page(media, monkeypatch, tmp_path, action):
    import main
    import persistence
    panel, cv = media
    monkeypatch.setattr(main, 'MAX_PAGES', 2)
    monkeypatch.setattr(persistence, 'MAX_PAGES', 2)
    monkeypatch.setattr(main, 'notify_user', lambda *args, **kwargs: None)
    panel.toggle_whiteboard()
    before = cv.serialized_document_pages()
    if action == 'new':
        assert cv.new_page() is False
    elif action == 'duplicate':
        assert cv.duplicate_page() is False
    else:
        from export_pipeline import export_document
        target = tmp_path / 'one.pdf'
        assert export_document('PDF', str(target), [None],
                               lambda *args: QPixmap.fromImage(image(20, 20))).success
        with pytest.raises(ValueError):
            panel.import_pdf(str(target))
    assert cv.serialized_document_pages() == before
    assert len(cv.document_pages()) == 2


def test_first_image_import_refuses_to_exceed_document_limit(rig, monkeypatch, tmp_path):
    import main
    import persistence
    panel, cv = rig.fresh()
    panel.runtime_context.activate()
    monkeypatch.setattr(main, 'MAX_PAGES', 2)
    monkeypatch.setattr(persistence, 'MAX_PAGES', 2)
    cv.whiteboard_mode = True
    cv.pages = [{'page_id': f'{index:08d}-0000-0000-0000-000000000000',
                 'segments': [], 'texts': [], 'shapes': [], 'images': []}
                for index in range(2)]
    cv.load_page(cv.pages[0])
    before = cv.serialized_document_pages()
    source = tmp_path / 'full.png'
    assert image().save(str(source))
    with pytest.raises(ValueError):
        panel.import_image_file(str(source))
    assert cv.whiteboard_mode and not cv.image_annotation_mode
    assert cv.serialized_document_pages() == before


@pytest.mark.parametrize('entry', ['validate', 'open', 'autosave'])
def test_duplicate_image_pages_are_rejected_before_mutating_the_document(rig, tmp_path, monkeypatch, entry):
    import main
    import persistence
    panel, cv = rig.fresh()
    monkeypatch.setattr(main, 'notify_user', lambda *args, **kwargs: None)
    cv.board_style = 'WHITE'
    before = main.page_signature(cv.capture_page())
    data = {'pages': [{'page_id': f'{index:08d}-0000-0000-0000-000000000000', 'image_annotation': True,
                      'segments': [], 'texts': [], 'shapes': [], 'images': []}
                     for index in range(2)], 'board_style': 'BLACK', 'whiteboard_mode': False}
    if entry == 'validate':
        with pytest.raises(ValueError):
            persistence.normalize_project_data(data)
    elif entry == 'open':
        target = tmp_path / 'duplicate-images.msd'
        target.write_text(json.dumps(data), encoding='utf-8')
        monkeypatch.setattr(panel, 'confirm_unsaved_changes', lambda *args: True)
        assert not panel.open_project_from_path(str(target))
    else:
        with pytest.raises(ValueError):
            panel.apply_autosave_data(data)
    assert cv.board_style == 'WHITE'
    assert main.page_signature(cv.capture_page()) == before


def test_switching_from_temporary_live_view_keeps_desktop_ink(rig):
    panel, cv = rig.fresh()
    panel.runtime_context.activate()
    write_line(panel, cv)
    before = list(cv.all_segments)
    controls = DocumentCameraControls(panel, camera_factory=FakeCamera)
    panel.media_window = controls
    panel.lifecycle.register_tool_window(controls)
    controls.show()
    controls.refresh_devices()
    controls.toggle_live()
    controls.camera.frame_ready.emit(image())
    panel.toggle_whiteboard()
    assert not controls.document.live and cv.whiteboard_mode
    assert cv.all_segments == before
    panel.toggle_whiteboard()
    assert cv.all_segments == before and not cv.whiteboard_mode
    controls.close()


def test_camera_live_detaches_ppt_before_using_the_canvas(host):
    from test_ppt_integration import info
    controller, panel, cv, worker = host
    worker.snapshot_ready.emit((info(),))
    assert controller.active
    document = panel._ensure_image_annotation()
    assert document.start_live()
    assert not controller.active and cv.image_annotation_mode
    document.show_frame(image())
    assert cv.image_items
    document.stop_live()
    assert not document.live and not controller.active


def test_camera_does_not_start_when_ppt_cannot_release_the_canvas(media, monkeypatch):
    panel, cv = media
    monkeypatch.setattr(panel, 'ppt', SimpleNamespace(active=True, detach=lambda: None))
    controls = DocumentCameraControls(panel, camera_factory=FakeCamera)
    panel.media_window = controls
    panel.lifecycle.register_tool_window(controls)
    controls.show()
    controls.refresh_devices()
    before = cv.capture_page()
    controls.toggle_live()
    assert not controls.document.live and not controls.camera.starts
    assert cv.capture_page() == before
    controls.close()


def test_media_copy_covers_all_languages():
    import i18n
    from media_copy import MEDIA_COPY
    for key,values in MEDIA_COPY.items():
        assert len(values) == len(i18n._LANGS) and all(values)
        assert all(i18n.TEXT[lang][key] for lang in ("zh", "zh_TW", "en"))
        for language,text in zip(i18n._LANGS,values):assert i18n.TEXT[language][key]==text
