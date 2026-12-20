# SPDX-License-Identifier: GPL-3.0-or-later
"""Offscreen regressions for native-driver dispatch; no Win32 input is sent."""
import importlib.util
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QPoint, QTimer
from PyQt6.QtWidgets import QApplication, QDialog, QFileDialog, QMenu

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def driver_module():
    spec = importlib.util.spec_from_file_location(
        'teaching_native_dialog_driver', ROOT / 'tests/real_teaching_620.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def offscreen_only():
    assert QApplication.instance().platformName() == 'offscreen'


def make_driver(module, timeout=0.2):
    driver = module.ChapterDriver.__new__(module.ChapterDriver)
    driver.dialog_handler = None
    driver.dialog_busy = False
    driver.dialog_error = None
    driver.closed = False
    driver.rows, driver.inputs, driver.state = [], [], {}
    driver.timeout = timeout
    driver.current = lambda: ('waiting', 0, 'running')
    driver.host = SimpleNamespace(presenter=SimpleNamespace(_missing=[]))
    def require(label, condition, *details):
        assert condition, (label, details)
    driver.h = SimpleNamespace(
        app=QApplication.instance(), require=require,
        capture=lambda *_args: None,
        mouse=SimpleNamespace(release_all=lambda: None))
    driver.pump = lambda _ms=0: QApplication.instance().processEvents()
    return driver


@pytest.mark.parametrize('button_name,forced_qt', [
    ('btn_save_project', True), ('btn_save_project_as', True), ('btn_open_project', True),
    ('btn_import_media', True), ('btn_import_media', False)])
@pytest.mark.parametrize('use_default', [False, True])
def test_application_qt_file_policy_uses_native_keyboard_in_visible_qt_picker(
        driver_module, monkeypatch, tmp_path, button_name, forced_qt, use_default):
    driver = make_driver(driver_module)
    monkeypatch.setattr(QApplication, 'testAttribute', lambda _attribute: forced_qt)
    runtime = tmp_path / 'private'
    path = runtime / '??.msd'
    driver.host.request = SimpleNamespace(paths=SimpleNamespace(runtime_root=runtime))
    driver.panel = SimpleNamespace(**{name: object() for name in (
        'btn_save_project', 'btn_save_project_as', 'btn_open_project', 'btn_import_media')})
    button = getattr(driver.panel, button_name)
    calls = []
    box = object()
    driver.answer_qt_file_chooser = lambda dialog, destination, **kwargs: calls.append(
        ('answer_qt_picker', dialog, destination, kwargs))
    def forbidden_native_picker(*_args, **_kwargs):
        pytest.fail('The application forces a QWidget picker, not #32770')
    driver.h.mouse = SimpleNamespace(click=lambda widget: calls.append(('click', widget)),
                                     file_chooser=forbidden_native_picker)
    @contextmanager
    def qt_picker(kind, responder, **_kwargs):
        assert kind is QFileDialog
        calls.append(('qt_picker',))
        yield
        responder(box)
    driver.dialog = qt_picker
    driver.file_action(button, path, use_default=use_default)
    assert calls == [('qt_picker',), ('click', button),
                     ('answer_qt_picker', box, path.resolve(), {'use_default': use_default})]


def test_genuine_native_file_policy_keeps_common_dialog_worker(
        driver_module, monkeypatch, tmp_path):
    driver = make_driver(driver_module)
    monkeypatch.setattr(QApplication, 'testAttribute', lambda _attribute: False)
    path = tmp_path / 'sample.msd'
    driver.host.request = SimpleNamespace(paths=SimpleNamespace(runtime_root=tmp_path))
    button = object()
    driver.panel = SimpleNamespace(btn_import_media=object())
    calls = []
    @contextmanager
    def native_picker(destination, **kwargs):
        calls.append(('native_picker', destination, kwargs))
        yield
    driver.h.mouse = SimpleNamespace(file_chooser=native_picker,
        click=lambda widget: calls.append(('click', widget)))
    driver.file_action(button, path, use_default=True)
    assert calls == [('native_picker', path, {'use_default': True}), ('click', button)]


def test_private_file_path_is_checked_before_any_input(driver_module, tmp_path):
    driver = make_driver(driver_module)
    driver.host.request = SimpleNamespace(paths=SimpleNamespace(runtime_root=tmp_path / 'private'))
    with pytest.raises(ValueError, match='outside this private chapter'):
        driver.file_action(object(), tmp_path / 'ordinary-user-data.msd')


def start_service(driver):
    timer = QTimer()
    timer.timeout.connect(driver.service_dialogs)
    timer.start(5)
    return timer


def test_qmenu_responder_failure_closes_popup_and_preserves_guard_error(driver_module):
    driver = make_driver(driver_module)
    menu = QMenu()
    action = menu.addAction('??')
    triggered, timed_out = [], []
    action.triggered.connect(lambda: triggered.append(True))
    original = RuntimeError('native target changed/occluded after Qt hit test')
    def refuse(_menu):
        raise original
    timer = start_service(driver)
    watchdog = QTimer()
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(lambda: (timed_out.append(True), menu.close()))
    watchdog.start(300)
    try:
        with pytest.raises(RuntimeError, match='native target changed/occluded'):
            with driver.dialog(QMenu, refuse):
                menu.exec(QPoint(0, 0))
        assert not timed_out, 'A failed popup responder must unwind QMenu.exec immediately'
        assert driver.dialog_error is original
        driver.record_error(TimeoutError('chapter deadline'))
        assert driver.dialog_error is original
        assert not triggered
        assert driver.dialog_handler is None
    finally:
        timer.stop()
        watchdog.stop()
        menu.close()
        menu.deleteLater()


def test_qmenu_readiness_timeout_never_presses_or_waits_for_chapter_watchdog(driver_module):
    driver = make_driver(driver_module, timeout=0.05)
    menu = QMenu()
    menu.addAction('??')
    clicks, timed_out = [], []
    timer = start_service(driver)
    watchdog = QTimer()
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(lambda: (timed_out.append(True), menu.close()))
    watchdog.start(300)
    try:
        with pytest.raises(TimeoutError, match='QMenu'):
            with driver.dialog(QMenu, clicks.append, ready=lambda _menu: False):
                menu.exec(QPoint(0, 0))
        assert not timed_out and not clicks
    finally:
        timer.stop()
        watchdog.stop()
        menu.close()
        menu.deleteLater()


def test_nested_dialog_responders_allow_qt_picker_after_save_question(driver_module):
    class SaveQuestion(QDialog):
        pass
    driver = make_driver(driver_module)
    question, picker = SaveQuestion(), QFileDialog()
    calls, timed_out = [], []
    def respond_question(_question):
        assert not driver.dialog_busy
        calls.append('question')
        picker.exec()
        question.close()
    def respond_picker(_picker):
        assert not driver.dialog_busy
        calls.append('picker')
        picker.close()
    timer = start_service(driver)
    watchdog = QTimer()
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(lambda: (timed_out.append(True), picker.close(), question.close()))
    watchdog.start(400)
    try:
        with driver.dialog(SaveQuestion, respond_question):
            with driver.dialog(QFileDialog, respond_picker):
                question.exec()
        assert calls == ['question', 'picker'] and not timed_out
        assert driver.dialog_error is None
        assert driver.dialog_handler is None
    finally:
        timer.stop()
        watchdog.stop()
        picker.close()
        question.close()
        picker.deleteLater()
        question.deleteLater()


@pytest.mark.parametrize('operation,label', [('midpoint', '??'), ('perp_bisector', '?????')])
def test_geometry_menu_waits_for_unobstructed_popup_before_native_press(
        driver_module, monkeypatch, operation, label):
    driver = make_driver(driver_module)
    shape = object()
    driver.canvas = SimpleNamespace(single_flat_shape=lambda: shape,
        shape_op_list=lambda _shape: [(operation, label)])
    menu = QMenu()
    action = menu.addAction(label)
    menu.addAction(label + '??????')
    calls = []
    attempts = []
    def hit(widget, point):
        assert widget is menu
        attempts.append(point)
        if len(attempts) == 1:
            raise RuntimeError('Qt target occluded while popup is appearing')
    driver.h.mouse = SimpleNamespace(hit=hit,
        click_point=lambda point: calls.append(('native_click', point)))
    driver.click_target = lambda: calls.append(('open_more',))
    monkeypatch.setattr(QApplication, 'activePopupWidget', lambda: menu)
    @contextmanager
    def popup(kind, responder, *, ready=None, **_kwargs):
        assert kind is QMenu and ready is not None
        assert not ready(menu)
        assert ready(menu)
        assert not calls
        yield
        responder(menu)
    driver.dialog = popup
    try:
        driver.execute_geometry('c06.recognition_snap', operation)
        point = menu.mapToGlobal(menu.actionGeometry(action).center())
        assert calls == [('open_more',), ('native_click', point)]
        assert attempts == [point, point, point]
    finally:
        menu.deleteLater()


@pytest.mark.parametrize('foreign,actual_root', [(True, 90), (False, 91)])
def test_native_press_target_still_rejects_foreign_or_wrong_root(foreign, actual_root):
    spec = importlib.util.spec_from_file_location(
        'teaching_native_input_guard', ROOT / 'tests/native_input_620.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    mouse = module.NativeInput.__new__(module.NativeInput)
    mouse._expected_hwnd = 10
    mouse.point_hwnd = lambda: 11
    mouse.owner = lambda _hwnd: not foreign
    mouse.user32 = SimpleNamespace(GetAncestor=lambda hwnd, _kind: 90 if hwnd == 10 else actual_root)
    mouse.physical = lambda: pytest.fail('A refused press must not acquire a native press point')
    with pytest.raises(RuntimeError, match='foreign HWND|changed/occluded'):
        mouse.verify_press_target()


def test_queued_dialog_callback_cannot_send_input_after_scope_exit(driver_module):
    driver = make_driver(driver_module)
    menu = QMenu()
    menu.addAction('??')
    responses = []
    try:
        with driver.dialog(QMenu, responses.append, required=False) as seen:
            menu.popup(QPoint(0, 0))
            driver.service_dialogs()
            assert not responses
        QApplication.instance().processEvents()
        assert not responses and not seen
        assert driver.dialog_handler is None
    finally:
        menu.close()
        menu.deleteLater()


def test_qt_picker_propagates_filename_guard_failure_without_fallback(
        driver_module, monkeypatch, tmp_path):
    driver = make_driver(driver_module)
    monkeypatch.setattr(QApplication, 'testAttribute', lambda _attribute: True)
    driver.host.request = SimpleNamespace(paths=SimpleNamespace(runtime_root=tmp_path))
    driver.panel = SimpleNamespace(btn_import_media=object())
    calls = []
    original = AssertionError('native filename entered: unchanged.msd')
    def refuse(*_args, **_kwargs):
        raise original
    driver.answer_qt_file_chooser = refuse
    driver.h.mouse = SimpleNamespace(click=lambda widget: calls.append(('click', widget)))
    @contextmanager
    def picker(_kind, responder):
        yield
        responder(object())
    driver.dialog = picker
    button = object()
    with pytest.raises(AssertionError, match='native filename entered') as failure:
        driver.file_action(button, tmp_path / 'expected.msd')
    assert failure.value is original
    assert calls == [('click', button)]
