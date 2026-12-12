# SPDX-License-Identifier: GPL-3.0-or-later
"""Only offscreen Qt events and private workspaces are used by these lessons."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyQt6 import sip
from PyQt6.QtCore import QEvent, QPoint, Qt
from PyQt6.QtGui import QEventPoint, QInputDevice, QPointingDevice
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from test_palm_eraser_settings import Device, touch
from test_teaching_application_isolation import drain
from test_teaching_features import (BOARD_CHAPTERS, application_host, base_request, drive_board_step,
                                    draw_in_widget, practice_request, qt_errors, send_mouse, start_chapter)
from test_teaching_application import parent_coordinator


def assert_step(host, step):
    drain(QApplication.instance())
    engine = host.presenter.engine
    assert engine.phase == 'running' and engine.current_step_id == step, (engine.phase, engine.current_step_id)
    assert not engine._issued


def act(host, step):
    assert_step(host, step)
    drive_board_step(host, host.registry.resolve(host.presenter.active_target_id))


def click(widget):
    QTest.mouseClick(widget, Qt.MouseButton.LeftButton)


def test_palm_lesson_requires_applied_enable_and_a_completed_eraser_gesture(application_host, monkeypatch):
    host, _ = application_host
    panel = host.panel
    start_chapter(host, 'palm_eraser')
    assert_step(host, 'enable')
    assert panel.settings_navigation.current_page == 'palm_eraser'
    settings = panel.palm_eraser_settings
    assert not settings.enabled_checkbox.isChecked()
    original = panel.canvas.serialized_document_pages()
    with monkeypatch.context() as patch:
        # The checkbox alone must not progress if the canvas did not apply it.
        patch.setattr(panel.canvas.palm_eraser, 'configure', lambda value: None)
        settings.enabled_checkbox.click()
        assert_step(host, 'enable')
    assert not settings.enabled_checkbox.isChecked()
    act(host, 'enable')
    assert json.loads(host.request.paths.config_file.read_text('utf-8'))['palm_eraser']['enabled'] is True
    preview = settings.preview
    samples = tuple(preview.segments)
    draw_in_widget(preview, QPoint(2, 2), QPoint(7, 2))
    assert tuple(preview.segments) == samples
    assert_step(host, 'try')

    when = [10.0]
    monkeypatch.setattr('palm_eraser_settings.time', SimpleNamespace(perf_counter=lambda: when[0]))
    x, y = preview.width() // 3, preview.height() // 2
    for phase in (QEventPoint.State.Pressed, QEventPoint.State.Updated, QEventPoint.State.Released):
        touch(preview, when, phase, x=x, y=y, device=Device(area=False))
    assert tuple(preview.segments) == samples
    assert preview.status_key == 'palm_missing_area'
    assert_step(host, 'try')

    touch(preview, when, QEventPoint.State.Pressed, x=x, y=y)
    touch(preview, when, QEventPoint.State.Updated, x=x, y=y)
    assert len(preview.segments) < len(samples) and host.presenter.engine.current_step_id == 'try'
    QApplication.sendEvent(preview, QEvent(QEvent.Type.TouchCancel))
    touch(preview, when, QEventPoint.State.Released, x=x, y=y)
    assert_step(host, 'try')

    # A result from a gesture begun before a pause cannot finish a fresh epoch.
    position = QPoint(2 * preview.width() // 3, y)
    send_mouse(preview, QEvent.Type.MouseButtonPress, position)
    assert host.presenter.engine._issued
    host.pause(hidden=True)
    assert not preview.isVisible()
    host.resume()
    send_mouse(preview, QEvent.Type.MouseButtonRelease, position)
    assert_step(host, 'try')

    # Real recognizer decisions from synthetic Qt-area frames, not a desktop injection.
    bus = host.presenter.events
    emit = Mock(wraps=bus.emit_result)
    monkeypatch.setattr(bus, 'emit_result', emit)
    for phase in (QEventPoint.State.Pressed, QEventPoint.State.Updated, QEventPoint.State.Released):
        touch(preview, when, phase, x=preview.width() // 2, y=y)
    assert_step(host, 'restore')
    assert emit.call_args_list[-1].args[1:] == ('palm.preview_erased', 'success', {'source': 'palm'})
    assert len(preview.segments) < len(samples)
    act(host, 'restore')
    assert_step(host, 'done')
    assert tuple(preview.segments) == samples and panel.canvas.serialized_document_pages() == original
    assert not panel.settings_panel.isVisible()


def test_palm_lesson_previous_replays_and_restoring_clean_samples_does_not_count(application_host, monkeypatch):
    host, _ = application_host
    start_chapter(host, 'palm_eraser')
    ctrl = host.presenter.controller
    preview = host.panel.palm_eraser_settings.preview
    act(host, 'enable')
    emit = Mock(wraps=host.presenter.events.emit_result)
    monkeypatch.setattr(host.presenter.events, 'emit_result', emit)
    act(host, 'try')
    assert emit.call_args_list[-1].args[1:] == ('palm.preview_erased', 'success', {'source': 'simulation'})
    preview.reset_samples()
    act(host, 'restore')
    assert_step(host, 'restore')
    click(ctrl.previous_button)
    act(host, 'try')
    act(host, 'restore')
    assert_step(host, 'done')
    click(ctrl.previous_button)
    act(host, 'restore')
    assert_step(host, 'done')


def test_dual_lesson_rejects_wrong_side_empty_results_and_cross_side_changes(application_host):
    host, _ = application_host
    start_chapter(host, 'dual_whiteboard')
    act(host, 'open')
    panel = host.panel
    board = panel.dual_board_window
    controller = host.presenter.controller
    workspace = board.workspace
    left, right = workspace.canvases['left'], workspace.canvases['right']
    assert panel.floating_stack().index(controller) < panel.floating_stack().index(board)
    assert workspace.panels['left'].undo() is None and not left.undo_stack
    assert_step(host, 'left_ink')
    draw_in_widget(right)
    assert not right.all_segments  # QApplication barrier must route only the active half.
    assert_step(host, 'left_ink')

    # Simulate a business regression during a real left-side stroke. A correct
    # button or stroke event does not count if it also changes the other board.
    start = QPoint(left.width() // 3, left.height() // 2)
    stop = QPoint(2 * left.width() // 3, left.height() // 2)
    send_mouse(left, QEvent.Type.MouseButtonPress, start)
    assert host.presenter.engine._issued
    right.new_page()
    send_mouse(left, QEvent.Type.MouseMove, stop)
    send_mouse(left, QEvent.Type.MouseButtonRelease, stop)
    assert left.all_segments and right.current_page == 1
    assert_step(host, 'left_ink')
    click(controller.previous_button)
    assert not board.isVisible()
    act(host, 'open')
    assert not left.all_segments and not right.all_segments and right.current_page == 0
    act(host, 'left_ink')
    act(host, 'right_ink')
    right_page = workspace.document()['sides']['right']['document']
    left_page = workspace.document()['sides']['left']['document']
    act(host, 'undo')
    assert not left.all_segments
    act(host, 'redo')
    assert workspace.document()['sides']['left']['document'] == left_page
    act(host, 'add')
    assert left.current_page == 1
    assert workspace.document()['sides']['right']['document'] == right_page


def test_grouped_touch_only_writes_on_the_highlighted_half(application_host):
    from test_dual_whiteboard import point, touch_event

    host, _ = application_host
    start_chapter(host, 'dual_whiteboard')
    act(host, 'open')
    workspace = host.panel.dual_board_window.workspace
    left, right = workspace.canvases['left'], workspace.canvases['right']
    device = QPointingDevice('lesson test', 700, QInputDevice.DeviceType.TouchScreen,
        QPointingDevice.PointerType.Finger, QInputDevice.Capability.Position, 10, 0)
    for kind, state, x in ((QEvent.Type.TouchBegin, QEventPoint.State.Pressed, 100),
                           (QEvent.Type.TouchUpdate, QEventPoint.State.Updated, 600),
                           (QEvent.Type.TouchEnd, QEventPoint.State.Released, 650)):
        event = touch_event(workspace, device, kind, [(1, state, point(workspace, 'left', x, 300)),
                                                       (2, state, point(workspace, 'right', x, 400))])
        QApplication.sendEvent(left, event)
        if kind == QEvent.Type.TouchBegin:
            assert {entry['side'] for entry in workspace.contacts.values()} == {'left'}
            assert not host.request_center()
    assert left.all_segments and not right.all_segments and not workspace.contacts
    assert_step(host, 'right_ink')


def test_dual_lesson_resume_replays_page_and_requires_saved_answers(application_host, monkeypatch):
    host, progress = application_host
    start_chapter(host, 'dual_whiteboard')
    panel = host.panel
    normal = panel.canvas.serialized_document_pages()
    act(host, 'open')
    board = panel.dual_board_window
    lesson = panel._dual_practice
    students = board.workspace.panels
    host.pause(hidden=True)
    assert not board.isVisible()
    assert not any(p.toolbar_window.isVisible() or p.timer.isActive() for p in students.values())
    host.resume()
    assert_step(host, 'left_ink')
    assert board.isVisible() and all(p.toolbar_window.isVisible() for p in students.values())
    for step in ('left_ink', 'right_ink', 'undo', 'redo', 'add'):
        act(host, step)
    click(host.presenter.controller.previous_button)
    assert students['left'].canvas.current_page == 0
    act(host, 'add')
    expected = lesson.answers()
    board.save_timer.stop()
    with monkeypatch.context() as patch:
        patch.setattr(board, 'save_state', lambda: False)
        act(host, 'leave')
        assert_step(host, 'leave')
        assert board.isVisible()
    act(host, 'leave')
    assert_step(host, 'reopen')
    assert not board.isVisible() and panel.toolbar_window.isVisible() and panel.rail_dual.isVisible()
    assert panel.canvas.serialized_document_pages() == normal
    assert lesson.path.is_relative_to(host.request.paths.data_dir)
    saved = json.loads(lesson.path.read_text('utf-8'))
    assert {side: row['document'] for side, row in saved['sides'].items()} == expected
    act(host, 'reopen')
    assert lesson.answers() == expected
    act(host, 'previous')
    assert students['left'].canvas.current_page == students['right'].canvas.current_page == 0
    assert students['left'].canvas.all_segments and students['right'].canvas.all_segments
    click(host.presenter.controller.next_button)
    assert host.presenter.engine.phase == 'completed'
    assert progress[-1] == ('c14.dual_whiteboard', 'completed', 1)
    assert host.presenter.controller.exit_button.isVisible()


def test_dual_lesson_switch_and_replay_retire_both_boards(application_host):
    host, _ = application_host
    start_chapter(host, 'dual_whiteboard')
    act(host, 'open')
    act(host, 'left_ink')
    old = host.panel.dual_board_window
    old_path = old.path
    old.save_state()
    old_answers = old_path.read_bytes()

    def switch(name):
        assert host.request_center()
        host.prepare_chapter_change()
        host.prepare_chapter('c14', 'c14.' + name)
        host.commit_chapter()
        assert_step(host, 'intro')

    switch('palm_eraser')
    assert sip.isdeleted(old) and host.panel.dual_board_window is None
    assert host.panel.toolbar_window.isVisible()
    switch('dual_whiteboard')
    click(host.presenter.controller.next_button)
    act(host, 'open')
    latest = host.panel.dual_board_window
    assert latest.path != old_path and old_path.read_bytes() == old_answers
    assert all(not canvas.all_segments and len(canvas.pages) == 1 for canvas in latest.workspace.canvases.values())
    click(host.presenter.controller.skip_button)
    assert host.presenter.engine.phase == 'stopped'
    assert host.presenter.controller.exit_button.isVisible()
    host.exit_requested.connect(host.close)
    click(host.presenter.controller.exit_button)
    drain(QApplication.instance())
    assert host._closed and sip.isdeleted(latest)


def test_dual_and_palm_fixtures_are_part_of_the_frozen_teaching_resource_inventory():
    from teaching.packaging import collect_teaching_datas
    files = {(Path(source).name, directory) for source, directory in collect_teaching_datas()}
    assert all((f'features.{chapter}.msd', 'assets/tutorials/fixtures') in files for chapter in BOARD_CHAPTERS)
    assert ('c14.json', 'assets/tutorials/courses') in files


def test_lessons_from_center_in_private_process_return_to_unchanged_user_work(parent_coordinator, tmp_path, monkeypatch):
    import main
    from test_teaching_complete_process import BRIDGE, CHAPTERS
    from test_teaching_export_process import run_course_process

    panel, coordinator = parent_coordinator
    panel.save_settings()
    assert Path(main.CONFIG_FILE).is_file()
    (Path(main.DATA_DIR) / 'dual-whiteboard.json').write_bytes(b'{"existing_normal_answers":true}')
    assert coordinator.state_store.record_chapter('c14.profiles', 'completed', compat_revision=1)
    marker = 'board-lessons-exit.ready'
    bridge = BRIDGE.replace('chapters = ' + repr(CHAPTERS), 'chapters = ' + repr(BOARD_CHAPTERS))
    bridge = bridge.replace('    activate_original(self)', '''    assert os.environ['QT_QPA_PLATFORM'] == 'offscreen'
    activate_original(self)''', 1)
    bridge = bridge.replace("        record(self, 'all_complete')", f'''        record(self, 'all_complete')
        def exit_when_verified():
            if (self.request.paths.data_dir / {marker!r}).is_file():
                assert self.presenter.controller.exit_button.isVisible()
                from PyQt6.QtTest import QTest
                QTest.mouseClick(self.presenter.controller.exit_button, Qt.MouseButton.LeftButton)
            else:
                assert time.monotonic() < deadline
                QTimer.singleShot(25, lambda: guard(self, exit_when_verified))
        QTimer.singleShot(25, lambda: guard(self, exit_when_verified))''')
    proof = run_course_process(parent_coordinator, tmp_path, monkeypatch, chapters=BOARD_CHAPTERS,
        bridge_source=bridge, expected_steps=16, via_center=True, child_exit_marker=marker)
    assert proof['centers'] == 1 and proof['parent_restored'] and proof['private_root_removed']
    assert coordinator.state_store.chapter_status('c14.profiles') == 'completed'
