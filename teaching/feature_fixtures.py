# SPDX-License-Identifier: GPL-3.0-or-later
"""Private feature fixtures: synthetic examples, real controls and storage."""
import json
import os
from pathlib import Path
from PyQt6.QtCore import QObject, QTimer, QRect, Qt, pyqtSignal, QBuffer, QIODevice
from PyQt6.QtGui import QColor, QImage, QPainter, QFont
from .board_lessons import DualPractice, PalmPractice
from .feature_actions import publish

FEATURE_FIXTURES = frozenset('features.c14.' + key for key in
    ('ppt_ink', 'ppt_pages', 'background', 'ocr', 'classisland', 'profiles', 'palm_eraser', 'dual_whiteboard'))


def slide_image(slide, size=(960, 540)):
    image = QImage(*size, QImage.Format.Format_RGB32)
    image.fill(QColor('#eef4fc' if slide == 301 else '#edf8ef'))
    painter = QPainter(image)
    painter.setPen(QColor('#243552'))
    painter.setFont(QFont('Segoe UI', max(12, size[0] // 25)))
    painter.drawText(image.rect().adjusted(30, 24, -30, -24), Qt.AlignmentFlag.AlignTop,
                     'MyScreenDraw · PPT ' + ('1 / 2' if slide == 301 else '2 / 2'))
    painter.end()
    return image


class PracticePptWorker(QObject):
    snapshot_ready = pyqtSignal(object)
    command_finished = pyqtSignal(object)
    preview_ready = pyqtSignal(object)
    connection_error = pyqtSignal(str)

    def __init__(self, panel, paths):
        super().__init__(panel)
        self.panel, self.paths = panel, paths
        self.slide, self.click, self.stopped = 301, 0, False
        self.pending_activation = True

    def info(self):
        from ppt_session import PresentationInfo
        from ppt_document import SourceIdentity
        return PresentationInfo('practice-show', 'practice', os.getpid(), (301, 901),
            SourceIdentity(str(self.paths.data_dir / 'synthetic-slides.pptx'), 'a' * 64),
            self.slide, 1, (960, 540), self.click, 2 if self.slide == 301 else 0)

    def observe(self):
        if not self.stopped:
            self.snapshot_ready.emit((self.info(),))
            self.panel.canvas._teaching_ppt_background = slide_image(self.slide)
            self.panel.canvas.update()

    def submit(self, command):
        from ppt_session import PptCommandResult
        bus = self.panel.teaching_events
        operation = bus.begin_operation('ppt.practiced')
        def finish():
            try:
                if self.stopped:
                    return
                if command.operation == 'next':
                    if self.slide == 301 and self.click < 2:
                        self.click += 1
                    else:
                        self.slide, self.click = 901, 0
                elif command.operation == 'previous':
                    self.slide, self.click = 301, 2
                elif command.operation == 'jump':
                    self.slide, self.click = command.destination_slide_id, 0
                self.command_finished.emit(PptCommandResult(command.request_id, 'accepted'))
                if command.operation == 'end':
                    self.snapshot_ready.emit(())
                else:
                    self.observe()
                bus.emit_result(operation, 'ppt.practiced', 'success', {
                    'action': command.operation, 'slide': self.slide, 'click': self.click,
                    'has_ink': bool(self.panel.canvas.all_segments)})
            finally:
                bus.discard_operation(operation)
        QTimer.singleShot(0, finish)

    def request_preview(self, request):
        from ppt_com import PptPreviewResult
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        slide_image(request.slide_id, request.size).save(buffer, 'PNG')
        result = PptPreviewResult(request.request_id, request.target, request.slide_id, bytes(buffer.data()))
        QTimer.singleShot(0, lambda: self.preview_ready.emit(result) if not self.stopped else None)

    def start(self):
        self.observe()

    def stop(self, *, timeout=1):
        self.stopped = True
        return True


class PracticeAsyncScope:
    """Keep the original step token through asynchronous review and modal cleanup."""
    def __init__(self, panel, name):
        self.panel, self.name, self.scope, self.batch = panel, name, None, None

    def begin(self):
        self.finish(False)
        from main import teaching_document_action
        self.scope = teaching_document_action(self.panel, (self.name,))
        self.batch = self.scope.__enter__()

    def finish(self, success):
        scope, self.scope = self.scope, None
        if scope is None:
            return
        try:
            if success and self.batch:
                self.batch.emit_result(self.batch.operation(self.name), self.name, 'success', {'applied': True})
        finally:
            self.batch = None
            scope.__exit__(None, None, None)


def prepare_feature_step(panel, step):
    for name in ('_palm_practice', '_dual_practice'):
        practice = getattr(panel, name, None)
        if practice is not None:
            practice.prepare_step(step)


def reset_feature_practice(panel):
    for name in ('_palm_practice', '_dual_practice'):
        practice = getattr(panel, name, None)
        if practice is not None:
            practice.close()
            setattr(panel, name, None)
    fixture = getattr(panel, '_teaching_feature_fixture', None)
    if fixture is None:
        return
    panel._teaching_feature_fixture = None
    for scope in getattr(panel, '_teaching_feature_scopes', ()):
        scope.finish(False)
    panel._teaching_feature_scopes = []
    for signal, slot in getattr(panel, '_teaching_feature_connections', ()):
        try:
            signal.disconnect(slot)
        except (TypeError, RuntimeError):
            pass
    panel._teaching_feature_connections = []
    if fixture.startswith('features.c14.ppt') and panel.ppt:
        ppt = panel.ppt
        panel.lifecycle.retire_practice_chapter_objects(
            (ppt, ppt.worker, ppt.ui.more_menu, *ppt.ui.windows))
        ppt.shutdown()
        for window in ppt.ui.windows:
            panel.lifecycle.unregister_tool_window(window)
            window.hide()
            window.deleteLater()
        panel._ppt_more_sub = None
        panel.canvas._ppt_annotation = None
        panel.ppt = None
        ppt.worker.deleteLater()
        ppt.ui.more_menu.deleteLater()
        ppt.deleteLater()
        panel.canvas._teaching_ppt_background = None
    if fixture == 'features.c14.ocr' and panel.handwriting_ocr:
        panel.lifecycle.retire_practice_chapter_objects(
            (panel.handwriting_ocr, panel.handwriting_ocr.adapter))
        panel.handwriting_ocr.shutdown()
        panel.handwriting_ocr.deleteLater()
        panel.handwriting_ocr = None
        panel._teaching_ocr_scope = None
    if fixture == 'features.c14.classisland':
        panel.classisland.enabled = False
        panel.classisland.timer.stop()
        panel.classisland.scheduler.profile = None
        if panel.classisland.widget:
            panel.classisland.widget.cancel_capture()
            panel.classisland.widget._capture_profiles = None
            panel.classisland.widget.setEnabled(False)


def activate_feature_practice(panel):
    """Attach a prepared practice show after chapter suspension has ended."""
    fixture = getattr(panel, '_teaching_feature_fixture', '') or ''
    ppt = getattr(panel, 'ppt', None)
    if not fixture.startswith('features.c14.ppt') or ppt is None:
        return
    worker = ppt.worker
    if not worker.pending_activation or worker.stopped or not ppt._allowed():
        return
    worker.observe()
    info = worker.info()
    if ppt.active or ppt.select_target(info.instance_key, info.show_hwnd):
        worker.pending_activation = False
        panel.set_drawing_mode(True)
        panel.canvas.draw_state = 'PEN'
        ppt.sync_ui()


def prepare_feature_fixture(panel, fixture, paths):
    if fixture not in FEATURE_FIXTURES:
        return
    if not paths.practice or paths != panel.runtime_context.paths or not panel.runtime_context.ui_active:
        raise ValueError('feature practice requires an active private runtime')
    panel._teaching_feature_fixture = fixture
    panel._teaching_feature_scopes = []
    panel._teaching_feature_connections = []
    def connect(signal, slot):
        signal.connect(slot)
        panel._teaching_feature_connections.append((signal, slot))
    with panel.teaching_events.suppress():
        panel.canvas.finish_active_ink()
        panel.canvas.end_text_edit()
        panel.close_text_input()
        panel.close_thumbnail_panel()
        panel.show_only_sub(None)
        if panel.settings_panel:
            panel.settings_panel.hide()
        panel.pen_defaults_enabled = False
        panel.set_ui_mode('icon', persist=False)
        panel.set_drawing_mode(True)
        panel.set_tool('PEN', panel.btn_pen)
        panel.canvas.whiteboard_mode = True
        panel.canvas.selected_ids.clear()
        panel.set_orientation('portrait')
        panel.ocr_auto = False
        panel.save_settings()
        if fixture.startswith('features.c14.ppt'):
            from ppt_integration import PptIntegration
            worker = PracticePptWorker(panel, paths)
            panel.ppt = PptIntegration(panel, storage_root=paths.data_dir / fixture,
                worker=worker, activate_show=lambda target: True,
                screen_rect=lambda target: QRect(panel.canvas.geometry()))
            activate_feature_practice(panel)
        elif fixture == 'features.c14.ocr':
            from handwriting_ocr import OCRResult, OCRCode
            from handwriting_ocr_host import CanvasHandwritingOCR
            panel.ocr_output_mode = 'add'
            panel.handwriting_ocr = CanvasHandwritingOCR(panel,
                recognizer=lambda image, folder, cancel: OCRResult(OCRCode.OK, '123', .99))
            scope = PracticeAsyncScope(panel, 'ocr.practiced')
            panel._teaching_ocr_scope = scope
            panel._teaching_feature_scopes.append(scope)
            # Success is emitted by the adapter only after the canvas accepts text.
            connect(panel.handwriting_ocr.adapter.review_closed, scope.finish)
        elif fixture == 'features.c14.classisland':
            from classisland_capture import capture_installation
            root = paths.require_directory_path(paths.data_dir / 'classisland-sample')
            (root / 'Profiles').mkdir(parents=True, exist_ok=True)
            source = Path(paths.resource_dir) / 'assets/tutorials/fixtures/classisland-sample.json'
            (root / 'Profiles/example.json').write_bytes(source.read_bytes())
            (root / 'Settings.json').write_text(json.dumps({'SelectedProfile': 'example.json'}), encoding='utf-8')
            panel.open_settings_panel()
            guard = panel.classisland
            guard.enabled = True
            guard.timer.stop()
            guard.widget.setEnabled(True)
            guard.widget._capture_profiles = lambda: (capture_installation(root),)
            scope = PracticeAsyncScope(panel, 'classisland.captured')
            panel._teaching_feature_scopes.append(scope)
            connect(guard.widget.capture_started, scope.begin)
            connect(guard.widget.capture_finished, scope.finish)
        elif fixture == 'features.c14.profiles':
            panel._classroom_profiles = {'version': 1, 'profiles': []}
            panel._undo_classroom_settings = None
            if panel.theme_name != 'light':
                panel.toggle_theme()
        elif fixture == 'features.c14.palm_eraser':
            panel._palm_practice = PalmPractice(panel)
        elif fixture == 'features.c14.dual_whiteboard':
            panel.canvas.smart_shapes_enabled = False
            panel._dual_practice = DualPractice(panel)
        panel.update_whiteboard_ui()
        panel.canvas.update()
