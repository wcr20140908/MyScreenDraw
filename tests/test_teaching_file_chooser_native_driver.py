# SPDX-License-Identifier: GPL-3.0-or-later
"""Offscreen focus/delivery checks. Call probes never type or accept a file."""
import ast
import ctypes
import os
import importlib.util
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QInputMethodEvent, QKeyEvent
from PyQt6.QtWidgets import QApplication, QDialog, QFileDialog, QLineEdit
from PyQt6.QtTest import QTest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def driver_module():
    spec = importlib.util.spec_from_file_location(
        'teaching_file_chooser_driver', ROOT / 'tests/real_teaching_620.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def picker(tmp_path):
    app = QApplication.instance()
    assert app is not None and app.platformName() == 'offscreen'
    box = QFileDialog(None, 'Private chooser input probe', str(tmp_path / '1.msd'), '*.msd')
    box.show()
    app.processEvents()
    editor = box.findChild(QLineEdit, 'fileNameEdit')
    assert editor is not None and editor.isVisible()
    assert QApplication.focusWidget() is editor and editor.hasFocus()
    try:
        yield box, editor
    finally:
        box.hide()
        box.deleteLater()


class ReadFunction:
    def __init__(self, function):
        self.function = function
    def __call__(self, *args):
        return self.function(*args)


class NativeGuiReadProbe:
    """Fake read-only Win32 metadata, not a replacement for native input success."""
    def __init__(self, mouse):
        self.mouse = mouse
        self.focus_hwnd = mouse.hwnd
        self.focus_root = mouse.hwnd
        self.gui_ok = True
        self.ex_style = 0
        self.style = 0
        self.GetForegroundWindow = ReadFunction(lambda: mouse.foreground_hwnd)
        self.GetWindowThreadProcessId = ReadFunction(self.thread_pid)
        self.GetGUIThreadInfo = ReadFunction(self.gui_info)
        self.GetAncestor = ReadFunction(lambda hwnd, _kind: self.focus_root if hwnd == self.focus_hwnd else hwnd)
        self.GetClassNameW = ReadFunction(self.class_name)
        self.GetWindowLongPtrW = self.GetWindowLongW = ReadFunction(
            lambda _hwnd, index: self.ex_style if index == -20 else self.style)
        self.GetKeyboardLayout = ReadFunction(lambda _thread: 0x04090409)
    def thread_pid(self, hwnd, pid):
        pid._obj.value = os.getpid() if hwnd in (self.mouse.hwnd, self.focus_hwnd) else 99999
        return 777
    def gui_info(self, thread, pointer):
        assert thread == 777
        assert pointer._obj.cbSize == ctypes.sizeof(pointer._obj)
        if not self.gui_ok:
            return 0
        pointer._obj.hwndFocus = self.focus_hwnd
        pointer._obj.hwndActive = self.mouse.hwnd
        return 1
    def class_name(self, hwnd, buffer, _count):
        buffer.value = 'QFileDialogWindow' if hwnd == self.mouse.hwnd else 'DrawingCanvasWindow'
        return len(buffer.value)


class NativeCallProbe:
    """Read HWND metadata and record commands; no native or Qt input is sent."""
    def __init__(self, box):
        self.hwnd = int(box.winId())
        self.foreground_hwnd = self.hwnd
        self.calls = []
        self.workers = []
        self.user32 = NativeGuiReadProbe(self)
    def click(self, widget):
        self.calls.append(('click', widget))
    def foreground(self, expected=None):
        self.calls.append(('foreground', expected))
        if self.foreground_hwnd != expected:
            raise RuntimeError('refusing key: foreground HWND is not expected owned window')
        return self.foreground_hwnd
    def chord(self, *keys, **kwargs):
        self.calls.append(('chord', keys, kwargs))
    def text(self, value, **kwargs):
        self.calls.append(('text', value, kwargs))
    def pump(self, ms):
        self.calls.append(('pump', ms))
        QApplication.instance().processEvents()
    def release_all(self):
        self.calls.append(('release_all',))


def make_driver(module, box):
    driver = module.ChapterDriver.__new__(module.ChapterDriver)
    mouse = NativeCallProbe(box)
    def require(label, condition, detail=''):
        assert condition, (label, detail)
    driver.inputs = []
    driver.dialog_error = None
    driver.timeout = .15
    driver.closed = False
    driver.h = SimpleNamespace(mouse=mouse, require=require)
    return driver


def test_filename_assertion_waits_for_qt_delivery_after_sendinput():
    tree = ast.parse((ROOT / 'tests/real_teaching_620.py').read_text(encoding='utf-8'))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'ChapterDriver')
    helper = next(node for node in cls.body if isinstance(node, ast.FunctionDef)
                  and node.name == 'answer_qt_file_chooser')
    worker = next(node for node in helper.body if isinstance(node, ast.FunctionDef) and node.name == 'type_filename')
    finish = next(node for node in helper.body if isinstance(node, ast.FunctionDef) and node.name == 'finish')
    assert any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
               and node.func.attr == 'text' for node in ast.walk(worker))
    checks = [node for node in ast.walk(finish) if isinstance(node, ast.Call)]
    check = next(node for node in checks if node.args and isinstance(node.args[0], ast.Constant)
                 and node.args[0].value == 'native filename entered')
    wait = next(node for node in ast.walk(finish) if isinstance(node, ast.If)
                and 'done.is_set()' in ast.unparse(node.test) and 'editor.text()' in ast.unparse(node.test))
    assert wait.lineno < check.lineno
    assert any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
               and node.func.attr == 'singleShot' for node in ast.walk(wait))
    assert any(isinstance(node, ast.Return) for node in wait.body), 'Yield to Qt before checking delivered text'
    assert any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
               and node.func.attr == 'singleShot' for node in helper.body if isinstance(node, ast.Expr)
               for node in ast.walk(node)), 'Schedule condition polling after returning to the event loop'


def test_unobserved_native_text_records_actual_focus_and_never_submits(driver_module, picker, tmp_path):
    box, editor = picker
    driver = make_driver(driver_module, box)
    original = editor.text()
    hwnd = int(box.winId())  # Closing on timeout can retire/recreate the native handle.
    path = tmp_path / 'expected.msd'
    driver.answer_qt_file_chooser(box, path)
    deadline = time.monotonic() + 2
    while driver.dialog_error is None and time.monotonic() < deadline:
        QTest.qWait(10)  # Deliver the real QTimer polling callbacks; never fake text delivery.
    assert isinstance(driver.dialog_error, TimeoutError), driver.dialog_error
    assert 'native filename delivery timed out' in str(driver.dialog_error)
    for worker in driver.h.mouse.workers:
        worker.join(timeout=1)
        assert not worker.is_alive()
    calls = driver.h.mouse.calls
    assert ''.join(call[1] for call in calls if call[0] == 'text') == str(path)
    assert not any(call[0] == 'chord' and call[1] == (0x0D,) for call in calls)
    state = driver.inputs[-1]
    assert state['kind'] == 'file_chooser_state' and state['stage'] == 'typing_timeout'
    assert state['qt_focus_is_editor'] and state['editor_has_focus']
    assert state['foreground_hwnd'] == state['expected_hwnd'] == hwnd
    assert state['editor_text'] == original == editor.text()
    assert not box.isVisible() and not path.exists()  # Failed-run cleanup is not successful input.


def test_lost_qt_editor_focus_refuses_keyboard_without_forcing_focus(driver_module, picker, tmp_path):
    box, editor = picker
    driver = make_driver(driver_module, box)
    blocker = QDialog()
    other_editor = QLineEdit(blocker)
    blocker.show()
    QApplication.instance().processEvents()
    assert QApplication.focusWidget() is not editor and not editor.hasFocus()
    try:
        with pytest.raises(AssertionError, match='native filename editor focus'):
            driver.answer_qt_file_chooser(box, tmp_path / 'expected.msd')
        assert not any(call[0] in ('chord', 'text') for call in driver.h.mouse.calls)
        assert not driver.inputs[-1]['qt_focus_is_editor']
        assert driver.inputs[-1]['editor_has_focus'] is False
    finally:
        blocker.hide()
        blocker.deleteLater()


@pytest.mark.parametrize('foreground', [0, -1])
def test_changed_native_foreground_refuses_keyboard_even_with_qt_focus(
        driver_module, picker, tmp_path, foreground):
    box, editor = picker
    driver = make_driver(driver_module, box)
    driver.h.mouse.foreground_hwnd = foreground
    with pytest.raises(RuntimeError, match='foreground HWND'):
        driver.answer_qt_file_chooser(box, tmp_path / 'expected.msd')
    assert QApplication.focusWidget() is editor and editor.hasFocus()
    assert not any(call[0] in ('chord', 'text') for call in driver.h.mouse.calls)
    assert driver.inputs[-1]['foreground_hwnd'] == foreground


def test_default_picker_still_sends_no_filename_or_folder_injection(driver_module, picker, tmp_path):
    box, editor = picker
    driver = make_driver(driver_module, box)
    original = editor.text()
    path = tmp_path / 'unused.msd'
    driver.answer_qt_file_chooser(box, path, use_default=True)
    assert not any(call[0] == 'text' for call in driver.h.mouse.calls)
    assert [call[1:] for call in driver.h.mouse.calls if call[0] == 'chord'] == [
        ((0x0D,), {'expected': int(box.winId())})]
    assert editor.text() == original and box.isVisible() and not path.exists()


def test_file_focus_diagnostics_are_read_only_and_keep_native_foreground_guard():
    tree = ast.parse((ROOT / 'tests/real_teaching_620.py').read_text(encoding='utf-8'))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'ChapterDriver')
    helper = next(node for node in cls.body if isinstance(node, ast.FunctionDef)
                  and node.name == 'answer_qt_file_chooser')
    attrs = {node.func.attr for node in ast.walk(helper) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute)}
    assert not attrs & {'setText', 'setPlainText', 'setFocus', 'activateWindow', 'focus_window',
                        'setCurrentRow', 'accept', 'reject', 'sendEvent', 'emit'}
    assert {'click', 'chord', 'text', 'singleShot', 'monotonic', 'require_qt_file_focus'} <= attrs
    guard = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == 'require_qt_file_focus')
    assert any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
               and node.func.attr == 'foreground' for node in ast.walk(guard))
    observed = next(node for node in cls.body if isinstance(node, ast.FunctionDef)
                    and node.name == 'observe_qt_file_chooser')
    reads = {node.func.attr for node in ast.walk(observed) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute)}
    assert {'focusWidget', 'hasFocus', 'GetForegroundWindow', 'text', 'winId'} <= reads


@pytest.mark.parametrize('focus_hwnd', [0, 9137])
def test_native_hwnd_focus_must_be_inside_file_picker_before_keyboard(
        driver_module, picker, tmp_path, focus_hwnd):
    box, _editor = picker
    driver = make_driver(driver_module, box)
    driver.h.mouse.user32.focus_hwnd = focus_hwnd
    driver.h.mouse.user32.focus_root = focus_hwnd
    with pytest.raises(AssertionError, match='native filename HWND focus'):
        driver.answer_qt_file_chooser(box, tmp_path / 'expected.msd')
    assert not any(call[0] in ('chord', 'text') for call in driver.h.mouse.calls)
    row = driver.inputs[-1]
    assert row['native_focus_hwnd'] == focus_hwnd
    assert row['native_expected_root'] == int(box.winId())
    assert row['native_focus_root'] != row['native_expected_root']


def test_native_gui_query_failure_is_observed_and_refuses_keyboard(driver_module, picker, tmp_path):
    box, _editor = picker
    driver = make_driver(driver_module, box)
    driver.h.mouse.user32.gui_ok = False
    with pytest.raises(AssertionError, match='native filename HWND focus'):
        driver.answer_qt_file_chooser(box, tmp_path / 'expected.msd')
    assert driver.inputs[-1]['native_gui_ok'] is False
    assert not any(call[0] in ('chord', 'text') for call in driver.h.mouse.calls)


@pytest.mark.parametrize('state', ['readonly', 'disabled', 'noactivate'])
def test_uneditable_or_noactivate_picker_refuses_keyboard(driver_module, picker, tmp_path, state):
    box, editor = picker
    driver = make_driver(driver_module, box)
    if state == 'readonly': editor.setReadOnly(True)  # Actual fixture property, no text injection.
    elif state == 'disabled': editor.setEnabled(False)
    else: driver.h.mouse.user32.ex_style = 0x08000000
    with pytest.raises(AssertionError, match='native filename editor editable|native filename editor focus'):
        driver.answer_qt_file_chooser(box, tmp_path / 'expected.msd')
    assert not any(call[0] in ('chord', 'text') for call in driver.h.mouse.calls)
    row = driver.inputs[-1]
    assert row['editor_read_only'] is (state == 'readonly')
    assert row['editor_enabled'] is (state != 'disabled')
    assert row['native_noactivate'] is (state == 'noactivate')


def test_file_snapshot_includes_native_focus_flags_selection_and_teaching_barrier(driver_module, picker):
    box, editor = picker
    driver = make_driver(driver_module, box)
    driver.host = SimpleNamespace(presenter=SimpleNamespace(
        _dialog_depth=1, barrier=SimpleNamespace(installed=False, _suspensions=1)))
    row = driver.observe_qt_file_chooser(box, editor, 'probe')
    assert row['native_gui_ok'] and row['native_focus_hwnd'] == int(box.winId())
    assert row['native_focus_root'] == row['native_expected_root']
    assert row['native_focus_pid'] == os.getpid()
    assert row['native_keyboard_layout'] == 0x04090409
    assert row['editor_selected_text'] == editor.selectedText()
    assert row['dialog_depth'] == 1 and row['barrier_installed'] is False
    assert row['barrier_suspensions'] == 1
    assert not driver.h.mouse.calls


@pytest.mark.parametrize('event_kind', ['key', 'ime'])
def test_qt_keyboard_delivery_observer_records_without_forwarding_or_editing(
        driver_module, picker, event_kind):
    box, editor = picker
    driver = make_driver(driver_module, box)
    driver.closed = False
    driver.engine = SimpleNamespace(current_step_id='save_restored', sequence_index=0)
    driver.canvas = SimpleNamespace(editing_text_id=None)
    driver.host = SimpleNamespace(presenter=SimpleNamespace(active_target_id='file.save'),
                                  registry=SimpleNamespace(resolve=lambda _target: None))
    original = editor.text()
    observer = driver_module.install_qt_input_observer(driver)
    try:
        if event_kind == 'key':
            event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier, 'a')
        else:
            event = QInputMethodEvent('pending', [])
            event.setCommitString('committed')  # Configure an observation object; never dispatch it.
        assert observer.eventFilter(editor, event) is False
        row = driver.inputs[-1]
        assert row['kind'] == 'qt_keyboard_observed' and row['receiver']['object_name'] == 'fileNameEdit'
        assert row['step'] == 'save_restored' and row['focus']['object_name'] == 'fileNameEdit'
        if event_kind == 'key': assert row['text'] == 'a' and row['key'] == int(Qt.Key.Key_A)
        else: assert row['preedit'] == 'pending' and row['commit'] == 'committed'
        assert editor.text() == original and box.isVisible()
    finally:
        QApplication.instance().removeEventFilter(observer)
        observer.deleteLater()
