# SPDX-License-Identifier: GPL-3.0-or-later
"""Private practice adapters for the existing palm settings and dual board."""
from contextlib import contextmanager, suppress
import json
from uuid import uuid4

from PyQt6.QtCore import QCoreApplication, QEvent


PALM_TARGETS = {'palm.enable': 'enabled_checkbox', 'palm.preview': 'preview', 'palm.restore': 'restore_button'}
SIDE_TARGETS = {'dual.left.canvas', 'dual.right.canvas', 'dual.left.undo', 'dual.left.redo',
                'dual.left.add', 'dual.left.leave', 'dual.left.previous'}
BOARD_TARGETS = frozenset(PALM_TARGETS) | SIDE_TARGETS | {'dual.entry'}
SIDE_EVENTS = {name: 'dual.' + name.replace('.', '_') for name in
               ('ink.committed', 'history.undone', 'history.redone', 'page.created', 'page.changed')}
BOARD_EVENTS = frozenset(SIDE_EVENTS.values()) | {'palm.enabled', 'palm.preview_erased',
    'palm.preview_restored', 'dual.opened', 'dual.closed'}


def board_bindings(panel):
    def palm(attribute):
        return getattr(getattr(panel, 'palm_eraser_settings', None), attribute, None)

    def dual(target):
        window = panel.dual_board_window
        if window is None:
            return None
        _, side, control = target.split('.')
        student = window.workspace.panels[side]
        if control in ('undo', 'redo', 'leave'):
            return student.icon_buttons['whiteboard' if control == 'leave' else control]
        return getattr(student, {'canvas': 'canvas', 'add': 'rail_new', 'previous': 'rail_prev'}[control])

    return {'dual.entry': lambda: panel.rail_dual,
            **{name: lambda attribute=attribute: palm(attribute) for name, attribute in PALM_TARGETS.items()},
            **{name: lambda name=name: dual(name) for name in SIDE_TARGETS}}


def reveal_board_target(panel, target):
    if target not in PALM_TARGETS:
        return
    if panel.settings_panel is None or not panel.settings_panel.isVisible():
        panel.open_settings_panel()
    if panel.settings_panel is None or not panel.settings_panel.isVisible():
        return
    panel.settings_navigation.select_page('palm_eraser')
    practice = getattr(panel, '_palm_practice', None)
    if practice is not None:
        practice.bind(panel.palm_eraser_settings)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
    panel.settings_scroll.ensureWidgetVisible(board_bindings(panel)[target](), 8, 8)


def _publish(bus, name, details):
    operation = bus.begin_operation(name)
    try:
        bus.emit_result(operation, name, 'success', details)
    finally:
        bus.discard_operation(operation)


class PalmPractice:
    def __init__(self, panel):
        self.panel = panel
        self.bus = panel.teaching_events
        self.widget = self.operation = self.erased = None
        self.original = dict(panel.canvas.palm_eraser.preferences)
        self.enabled = False
        panel.canvas.palm_eraser.configure(None)
        if panel.settings_panel is not None:
            panel.sync_settings_panel()
            panel.palm_eraser_settings.preview.reset_samples()

    def bind(self, widget):
        if self.widget is widget:
            return
        self.widget = widget
        preview = widget.preview
        self.connections = ((widget.changed, self._changed), (preview.trial_started, self._start),
                            (preview.trial_finished, self._finish), (preview.samples_restored, self._restored))
        for signal, slot in self.connections:
            signal.connect(slot)

    def _changed(self, preferences):
        enabled = self.panel.canvas.palm_eraser.preferences['enabled']
        before, self.enabled = self.enabled, enabled
        if enabled and not before and preferences['enabled']:
            _publish(self.bus, 'palm.enabled', {})

    def _start(self):
        self.bus.discard_operation(self.operation)
        self.operation = self.bus.begin_operation('palm.preview_erased')

    def _finish(self, source):
        operation, self.operation = self.operation, None
        try:
            if source and operation is not None:
                self.erased = tuple(self.widget.preview.segments)
                self.bus.emit_result(operation, 'palm.preview_erased', 'success', {'source': source})
            elif operation is not None and not self.widget.preview.segments:
                # A cancelled full wipe must leave something to try again.
                self.widget.preview.reset_samples()
        finally:
            self.bus.discard_operation(operation)

    def _restored(self):
        _publish(self.bus, 'palm.preview_restored', {})

    def prepare_step(self, step):
        if step in ('intro', 'enable'):
            self.enabled = False
            self.panel.canvas.palm_eraser.configure(None)
            if self.widget is not None:
                self.widget.set_preferences(None)
        elif step == 'try' and self.widget is not None:
            self.widget.preview.reset_samples()
        elif step == 'restore' and self.erased is not None:
            # Previous from the final card restores the erased example only.
            self.widget.preview.segments = list(self.erased)
            self.widget.preview.update()
        elif step == 'done' and self.panel.settings_panel is not None:
            self.panel.settings_panel.hide()

    def close(self):
        self.bus.discard_operation(self.operation)
        if self.widget is not None:
            for signal, slot in self.connections:
                with suppress(TypeError, RuntimeError):
                    signal.disconnect(slot)
            self.widget.preview.reset_samples()
        self.panel.canvas.palm_eraser.configure(self.original)
        if self.panel.settings_panel is not None:
            self.panel.sync_settings_panel()


class _SideEvents:
    """Translate real core results; tag the side before the engine sees them."""

    def __init__(self, practice, side):
        self.practice, self.side = practice, side
        self.bus = practice.bus
        self.other = 'right' if side == 'left' else 'left'
        self._before = {}

    def begin_operation(self, name):
        if name not in SIDE_EVENTS or not self.practice.board.isVisible():
            return None
        operation = self.bus.begin_operation(SIDE_EVENTS[name])
        if operation is not None:
            self._before[operation] = self.practice.answers()
        return operation

    def emit_result(self, operation, name, outcome, details):
        before = self._before.pop(operation, None)
        if before is None:
            return False
        try:
            after = self.practice.answers()
            if after[self.side] != before[self.side] and after[self.other] == before[self.other]:
                canvas = self.practice.board.workspace.canvases[self.side]
                return self.bus.emit_result(operation, SIDE_EVENTS[name], outcome,
                    {**details, 'side': self.side, 'has_ink': bool(canvas.all_segments)})
            return False
        finally:
            self.bus.discard_operation(operation)

    def discard_operation(self, operation):
        self._before.pop(operation, None)
        return self.bus.discard_operation(operation)

    def suppress(self):
        return self.bus.suppress()

    def close(self):
        for operation in self._before:
            self.bus.discard_operation(operation)
        self._before.clear()


class DualPractice:
    def __init__(self, panel):
        self.panel, self.bus = panel, panel.teaching_events
        paths = self.paths = panel.runtime_context.paths
        folder = paths.require_directory_path(paths.data_dir / ('dual-practice-' + uuid4().hex))
        folder.mkdir()
        self.path = paths.require_write_path(folder / 'dual-whiteboard.json')
        self.board = self._ordinary = self._closed_answers = self._initial = None
        self._checkpoints = {}

    def attach(self, board):
        self.board = board
        for side, student in board.workspace.panels.items():
            student.teaching_events = _SideEvents(self, side)
            if side == 'left':
                student._practice_history_controls = True
                student.sync_icon_buttons()
        self._initial = self._snapshot()

    def allows_contact(self, side):
        # A single Qt touch event can contain points from both halves, even
        # when the presenter lets the event reach only the highlighted canvas.
        presenter = self.panel.teaching_presenter
        step = presenter.engine.current_step
        return (presenter.engine.phase != 'running' or step is None or step.kind == 'information'
                or presenter.active_target_id == f'dual.{side}.canvas')

    @staticmethod
    def _documents(payload):
        return {side: entry['document'] for side, entry in payload['sides'].items()}

    def answers(self):
        return self._documents(self.board.workspace.document())

    def _ordinary_state(self):
        canvas = self.panel.canvas
        return canvas.current_page, canvas.whiteboard_mode, canvas.serialized_document_pages()

    @contextmanager
    def opening(self):
        operation = self.bus.begin_operation('dual.opened')
        was_visible = self.board is not None and self.board.isVisible()
        ordinary = self._ordinary_state() if operation is not None else None
        try:
            yield
            if operation is not None and not was_visible and self.board is not None and self.board.isVisible():
                if self._ordinary is None:
                    self._ordinary = ordinary
                retained = self._closed_answers is not None and self.answers() == self._closed_answers
                self.bus.emit_result(operation, 'dual.opened', 'success', {'retained': retained})
        finally:
            self.bus.discard_operation(operation)

    @contextmanager
    def returning(self):
        operation = self.bus.begin_operation('dual.closed') if self.board.isVisible() else None
        try:
            yield
            if operation is not None and not self.board.isVisible() and self._ordinary_state() == self._ordinary:
                current = self.answers()
                if self._read_saved_answers() == current:
                    self._closed_answers = current
                    self.bus.emit_result(operation, 'dual.closed', 'success', {})
                else:
                    # A failed save is not a successful return. Keep the same
                    # private board available so the save can be retried.
                    self.board.show()
                    self.panel.raise_floating(self.board)
        finally:
            self.bus.discard_operation(operation)

    def _read_saved_answers(self):
        try:
            source = self.paths.require_read_path(self.path)
            return self._documents(json.loads(source.read_text(encoding='utf-8')))
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            return None

    def _snapshot(self):
        if self.board is None:
            return None
        workspace = self.board.workspace
        # A chapter has few checkpoints, each with private lesson ink only.
        # History entries are retained so Previous also restores undo/redo.
        history = {side: (tuple(canvas.undo_stack), tuple(canvas.redo_stack))
                   for side, canvas in workspace.canvases.items()}
        return self.board.isVisible(), workspace.document(), history, self._closed_answers

    def prepare_step(self, step):
        if step not in self._checkpoints:
            if step != 'done':
                self._checkpoints[step] = self._snapshot()
            return
        # Previous rewinds only the practice workspace. No event issued by
        # setup can complete the step being revisited.
        while next(reversed(self._checkpoints)) != step:
            self._checkpoints.popitem()
        if self.board is None:
            return
        snapshot = self._checkpoints[step]
        visible, payload, history, self._closed_answers = self._initial if snapshot is None else snapshot
        self.board.workspace.load_document(payload)
        for side, student in self.board.workspace.panels.items():
            student.canvas.undo_stack[:], student.canvas.redo_stack[:] = history[side]
            student.update_history_ui()
        if visible and not self.board.isVisible():
            self.board.show()
            self.panel.raise_floating(self.board)
        elif not visible and self.board.isVisible():
            self.board.hide()

    def close(self):
        if self.board is not None:
            board, self.board = self.board, None
            for student in board.workspace.panels.values():
                student.teaching_events.close()
                student.teaching_events = None
            lifecycle = self.panel.lifecycle
            lifecycle.retire_practice_chapter_objects((board,), uncovered_windows=board._root_windows)
            board.hide()
            board.save_timer.stop()
            lifecycle.unregister_tool_window(board)
            self.panel.dual_board_window = None
            board.deleteLater()
        self._checkpoints.clear()
