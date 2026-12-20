# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import shutil
import sys
import traceback
import pytest
from PyQt6.QtCore import Qt, QTimer, QPoint, QPointF, QEvent, QRect
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QPushButton, QFileDialog, QMessageBox
from teaching.bootstrap import PracticeRequest
from test_teaching_application import application_host, practice_request as base_request
from test_teaching_application_isolation import drain

ROOT = Path(__file__).resolve().parents[1]
BOARD_CHAPTERS = ('c14.palm_eraser', 'c14.dual_whiteboard')


def send_mouse(widget, kind, point):
    button = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton
    buttons = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton
    event = QMouseEvent(kind, QPointF(point), QPointF(widget.mapToGlobal(point)), button, buttons,
                        Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget, event)


def draw_in_widget(widget, start=None, end=None):
    start = start or QPoint(widget.width() // 3, widget.height() // 2)
    end = end or QPoint(2 * widget.width() // 3, widget.height() // 2)
    send_mouse(widget, QEvent.Type.MouseButtonPress, start)
    send_mouse(widget, QEvent.Type.MouseMove, end)
    send_mouse(widget, QEvent.Type.MouseButtonRelease, end)


def drive_board_step(host, target):
    step = host.presenter.engine.current_step
    assert target is not None and target.isVisible() and target.isEnabled(), step.id
    controller = host.presenter.controller
    assert controller.isVisible()
    rect = QRect(target.mapToGlobal(QPoint()), target.size())
    if step.target.startswith('palm.'):
        viewport = host.panel.settings_scroll.viewport()
        assert QRect(viewport.mapToGlobal(QPoint()), viewport.size()).contains(rect), step.id
    if step.target in ('dual.left.canvas', 'dual.right.canvas'):
        # The centre of the corresponding writing half stays available.
        assert not controller.frameGeometry().contains(rect.center()), step.id
    else:
        assert not controller.frameGeometry().intersects(rect), (step.id, controller.frameGeometry(), rect)
    if step.target in ('palm.preview', 'dual.left.canvas', 'dual.right.canvas'):
        draw_in_widget(target)
    else:
        QTest.mouseClick(target, Qt.MouseButton.LeftButton)


@pytest.fixture
def practice_request(base_request):
    shutil.copytree(ROOT / 'assets/tutorials', base_request.paths.resource_dir / 'assets/tutorials', dirs_exist_ok=True)
    return PracticeRequest(base_request.paths, base_request.channel, 'c14', 'c14.background')


@pytest.fixture(autouse=True)
def qt_errors(monkeypatch):
    errors = []
    def capture(*args):
        message = ''.join(traceback.format_exception(*args))
        errors.append(message)
        sys.__stderr__.write(message)
        dialog = QApplication.activeModalWidget()
        if isinstance(dialog, QDialog):
            dialog.reject()
    monkeypatch.setattr(sys, 'excepthook', capture)
    yield
    assert not errors, '\n'.join(errors)


def test_catalog_languages_and_real_waits():
    import i18n, main
    from teaching.application import application_catalog
    from teaching.feature_copy import FEATURE_COPY
    catalog, _ = application_catalog(main, ROOT)
    course = catalog.course_by_id('c14')
    assert len(course.chapters) == 8
    assert course.compat_revision == 1
    assert sum(len(ch.steps) for ch in course.chapters) == 59
    assert tuple(ch.id for ch in course.chapters[-2:]) == BOARD_CHAPTERS
    assert all(any(step.wait for step in ch.steps) for ch in course.chapters)
    for key, row in FEATURE_COPY.items():
        assert len(row) == 2 and all(text.strip() for text in row)
        for lang, value in zip(i18n._LANGS, row):
            assert i18n.TEXT[lang][key] == value


def drive_dialog(panel, name, paths):
    from board_backgrounds_ui import BackgroundPickerDialog
    from classroom_profiles_ui import ClassProfilesDialog
    dialog = QApplication.activeModalWidget()
    if isinstance(dialog, BackgroundPickerDialog):
        for row in range(dialog.background_list.count()):
            if dialog.background_list.item(row).data(Qt.ItemDataRole.UserRole) == 'pinyin':
                dialog.background_list.setCurrentRow(row)
                break
        dialog.spacing_spin.setValue(48)
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok).click()
    elif isinstance(dialog, ClassProfilesDialog):
        if name == 'save':
            dialog.name_edit.setText('Practice')
        key = {'save':'profile_save','apply':'profile_apply','undo':'profile_undo',
               'export':'profile_export','import':'profile_import'}[name]
        import main
        button = next(b for b in dialog.findChildren(QPushButton) if b.accessibleName() == main.tr(key))
        button.click()
        dialog.reject()
    else:
        assert dialog is not None, name
        box = dialog.findChild(QDialogButtonBox)
        box.button(QDialogButtonBox.StandardButton.Apply).click()


def drive_step(host, monkeypatch):
    panel, engine = host.panel, host.presenter.engine
    cv, step = panel.canvas, engine.current_step
    name, chapter = step.id, engine.chapter_id
    if step.kind == 'information':
        host.presenter.controller.next_button.click()
        return
    target = host.registry.resolve(step.target)
    if chapter in BOARD_CHAPTERS:
        drive_board_step(host, target)
        return
    if name in ('choose', 'save', 'apply', 'undo', 'export', 'import') and step.target in ('feature.background','feature.profiles'):
        QTimer.singleShot(0, lambda: drive_dialog(panel, name, host.request.paths))
        target.click()
    elif chapter == 'c14.classisland':
        if not panel.classisland.widget._capture_future:
            panel.classisland.widget.capture_button.click()
        # A timer also fires inside the modal review event loop.
        def confirm():
            if QApplication.activeModalWidget():
                drive_dialog(panel, name, host.request.paths)
            elif panel.classisland.widget._capture_future is not None:
                QTimer.singleShot(10, confirm)
        QTimer.singleShot(10, confirm)
    elif name == 'recognize':
        if not panel.handwriting_ocr.adapter.busy and not panel.handwriting_ocr.adapter.correction_dialog:
            target.click()
        def review():
            dialog = panel.handwriting_ocr.adapter.correction_dialog
            if dialog:
                dialog.editor.setPlainText('123')
                dialog.insert_button.click()
            elif engine.current_step_id == 'recognize':
                QTimer.singleShot(10, review)
        QTimer.singleShot(10, review)
    elif step.target == 'canvas.ink':
        def mouse(kind, x, y):
            event_type = {'press':QEvent.Type.MouseButtonPress, 'move':QEvent.Type.MouseMove,
                          'release':QEvent.Type.MouseButtonRelease}[kind]
            button = Qt.MouseButton.NoButton if kind == 'move' else Qt.MouseButton.LeftButton
            buttons = Qt.MouseButton.NoButton if kind == 'release' else Qt.MouseButton.LeftButton
            event = QMouseEvent(event_type, QPointF(x,y), QPointF(x,y), button, buttons, Qt.KeyboardModifier.NoModifier)
            getattr(cv, 'mouse' + kind.capitalize() + 'Event')(event)
        if name == 'select':
            mouse('press', 90, 110)
            mouse('move', 340, 260)
            mouse('release', 340, 260)
        else:
            mouse('press', 400, 300)
            mouse('move', 470, 300)
            mouse('release', 500, 300)
    else:
        assert target is not None, (chapter, name, step.target)
        target.click()


@pytest.mark.parametrize('chapter', ['ppt_ink', 'ppt_pages', 'background', 'ocr', 'classisland', 'profiles',
                                     'palm_eraser', 'dual_whiteboard'])
def test_complete_feature_chapter(application_host, monkeypatch, chapter):
    host, progress = application_host
    host.request = PracticeRequest(host.request.paths, host.request.channel, 'c14', 'c14.' + chapter)
    panel = host.panel
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **k: QMessageBox.StandardButton.Yes)
    output = host.request.paths.data_dir / 'class-profiles.json'
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *a, **k: (str(output), 'JSON'))
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *a, **k: (str(output), 'JSON'))
    monkeypatch.setattr(panel, 'grab_screen', lambda *a: pytest.fail('desktop capture forbidden'))
    import classisland_capture
    monkeypatch.setattr(classisland_capture, 'running_installations', lambda: pytest.fail('live discovery forbidden in practice'))
    host.context.activate(); host.activate()
    app = QApplication.instance()
    from PyQt6.QtTest import QTest
    import time
    deadline = time.monotonic() + 25
    seen = []
    while host.presenter.engine.phase != 'completed' and time.monotonic() < deadline:
        app.processEvents()
        engine = host.presenter.engine
        if engine.phase == 'running' and engine.current_step_id not in seen:
            seen.append(engine.current_step_id)
            drive_step(host, monkeypatch)
        QTest.qWait(15)
    assert host.presenter.engine.phase == 'completed', (chapter, seen, host.presenter.engine.phase,
        host.presenter.engine.current_step_id, panel.canvas.draw_state, panel.canvas.is_drawing_mode,
        len(panel.canvas.all_segments), str(panel.canvas.all_segments[:1]))
    assert not host.presenter.engine._issued
    if chapter == 'profiles':
        assert panel.theme_name == 'dark' and output.is_file()
    elif chapter == 'background':
        assert cv_background(panel) == ('pinyin', 48)
    elif chapter == 'ocr':
        assert not panel.canvas.text_items and panel.canvas.all_segments
    elif chapter.startswith('ppt'):
        assert not panel.ppt.active and panel.canvas.whiteboard_mode
    elif chapter == 'classisland':
        assert panel.classisland.scheduler.profile.supported
        assert panel.classisland.store.path.is_relative_to(host.request.paths.runtime_root)


def cv_background(panel):
    return panel.canvas.background_template, panel.canvas.background_options['spacing']


def start_chapter(host, chapter):
    host.request = PracticeRequest(host.request.paths, host.request.channel, 'c14', 'c14.' + chapter)
    host.context.activate(); host.activate()
    drain(QApplication.instance())
    host.presenter.controller.next_button.click()


def test_background_cancel_and_wrong_choice_do_not_complete_step(application_host):
    host, _ = application_host
    start_chapter(host, 'background')
    for accept in (False, True):
        def finish():
            dialog = QApplication.activeModalWidget()
            if accept:
                dialog.spacing_spin.setValue(23)
                dialog.accept()
            else:
                dialog.reject()
        QTimer.singleShot(0, finish)
        host.registry.resolve('feature.background').click()
        assert host.presenter.engine.current_step_id == 'choose'
        assert host.presenter._dialog_depth == 0
        assert not host.presenter.engine._issued


def test_capture_cancel_keeps_step_and_releases_async_scope(application_host, monkeypatch):
    host, _ = application_host
    start_chapter(host, 'classisland')
    monkeypatch.setattr(QDialog, 'exec', lambda self: QDialog.DialogCode.Rejected)
    widget = host.panel.classisland.widget
    widget.capture_current()
    from test_teaching_application import until
    until(lambda: widget._capture_future is None)
    assert host.presenter.engine.current_step_id == 'capture'
    assert host.presenter._dialog_depth == 0
    assert not host.presenter.engine._issued
    assert host.panel.classisland.scheduler.profile is None


def test_ocr_cancel_keeps_step_and_releases_async_scope(application_host, monkeypatch):
    host, _ = application_host
    start_chapter(host, 'ocr')
    drive_step(host, monkeypatch)
    drive_step(host, monkeypatch)
    assert host.presenter.engine.current_step_id == 'recognize'
    host.registry.resolve('feature.ocr').click()
    from test_teaching_application import until
    adapter = host.panel.handwriting_ocr.adapter
    until(lambda: adapter.correction_dialog is not None)
    adapter.correction_dialog.reject()
    until(lambda: host.presenter._dialog_depth == 0)
    assert host.presenter.engine.current_step_id == 'recognize'
    assert not host.presenter.engine._issued
    assert not host.panel.canvas.text_items


def test_ppt_chapter_switch_hidden_resume_and_return_do_not_reattach(application_host):
    host, _ = application_host
    start_chapter(host, 'background')
    panel = host.panel
    for chapter in ('ppt_ink', 'ppt_pages', 'background'):
        assert host.request_center()
        host.prepare_chapter_change()
        host.prepare_chapter('c14', 'c14.' + chapter)
        QApplication.processEvents()
        host.commit_chapter()
        assert not panel._teaching_suspended
        if chapter.startswith('ppt'):
            assert panel.ppt.active
            host.pause(hidden=True); host.resume()
            assert panel.ppt.active
            assert host.registry.resolve('ppt.pen').isVisible()
        else:
            assert panel.ppt is None and panel.canvas.whiteboard_mode
    assert host.request_center()
    host.prepare_chapter_change(); host.prepare_chapter('c14', 'c14.ppt_ink'); host.commit_chapter()
    panel.ppt.action('ppt_return')
    assert not panel.ppt.active
    host.pause(hidden=True); host.resume()
    assert not panel.ppt.active
