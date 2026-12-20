# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure mock touch protocol/runner regressions; never load a native DLL or Qt."""
import ctypes
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from contextlib import ExitStack

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def load_source(filename, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'tests' / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeNative:
    """Model accepted Windows frames, independently of the helper's journal."""
    def __init__(self):
        self.touch = None
        self.attempts = []
        self.frames = []
        self.active = {}
        self.fail_attempts = {}
        self.hit = 101
        self.owners = {101: os.getpid(), 102: os.getpid(), 201: os.getpid() + 1}
        self.cursor = (37, 51)
        self.InitializeTouchInjection = Mock(return_value=1)
        self.InjectTouchInput = Mock(side_effect=self.send)
        self.WindowFromPoint = Mock(side_effect=lambda point: self.hit)
        self.GetAncestor = Mock(side_effect=lambda handle, kind: handle)
        self.GetWindowThreadProcessId = Mock(side_effect=self.owner)
        self.GetCursorPos = Mock(side_effect=self.get_cursor)
        self.SetCursorPos = Mock(side_effect=self.set_cursor)

    def error(self, code, message='native failure'):
        error = self.touch.TouchInjectionUnavailable(message)
        error.winerror = code
        return error

    def send(self, count, contacts):
        rows = [(int(c.pointerInfo.pointerId), int(c.pointerInfo.pointerFlags),
                 (int(c.pointerInfo.ptPixelLocation.x), int(c.pointerInfo.ptPixelLocation.y)),
                 int(c.pressure)) for c in contacts]
        self.attempts.append(rows)
        failure = self.fail_attempts.get(len(self.attempts))
        if failure is not None:
            raise failure
        if count != len(rows) or len({row[0] for row in rows}) != count:
            raise self.error(87, 'invalid contact count/ids')
        if not set(self.active).issubset({row[0] for row in rows}):
            raise self.error(87, 'active contact omitted')
        next_active = dict(self.active)
        for identifier, flags, point, pressure in rows:
            if not 0 <= pressure <= 1024:
                raise self.error(87, 'invalid pressure')
            if flags & self.touch.POINTER_FLAG_DOWN:
                if identifier in self.active:
                    raise self.error(87, 'duplicate DOWN')
                next_active[identifier] = (flags, point)
            elif flags & self.touch.POINTER_FLAG_UP:
                previous = self.active.get(identifier)
                if previous is None or not previous[0] & self.touch.POINTER_FLAG_UPDATE or previous[1] != point:
                    raise self.error(87, 'UP must match the last UPDATE')
                del next_active[identifier]
            elif flags & self.touch.POINTER_FLAG_UPDATE:
                if identifier not in self.active:
                    raise self.error(87, 'UPDATE without DOWN')
                next_active[identifier] = (flags, point)
            else:
                raise self.error(87, 'missing contact phase')
        self.active = next_active
        self.frames.append(rows)
        return 1

    def owner(self, handle, pointer):
        pointer._obj.value = self.owners.get(handle, 0)
        return 1

    def get_cursor(self, pointer):
        pointer._obj.x, pointer._obj.y = self.cursor
        return 1

    def set_cursor(self, x, y):
        self.cursor = (x, y)
        return 1


class MockTouchCase(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.dict(os.environ, {'QT_QPA_PLATFORM': 'offscreen', 'MYSCREENDRAW_NO_KEYBOARD': '1', 'MYSCREENDRAW_NATIVE_TOUCH': '0', 'PYNPUT_BACKEND': 'dummy'}))
        self.native = FakeNative()
        self.stack.enter_context(patch.object(ctypes, 'windll', SimpleNamespace(user32=self.native), create=True))
        self.stack.enter_context(patch.object(ctypes, 'WinDLL', side_effect=AssertionError('real DLL load forbidden'), create=True))
        self.touch = load_source('touch_inject.py', 'mock_touch_protocol')
        self.touch.user32 = self.native
        self.native.touch = self.touch
        self.stack.enter_context(patch.object(self.touch.time, 'sleep'))
        # conftest may already own a real offscreen QApplication. This source
        # copy models a fresh, pure-mock process only during initialization;
        # restore the real module immediately, including its ordering guard.
        widgets = SimpleNamespace(QApplication=SimpleNamespace(instance=lambda: None))
        with patch.dict(sys.modules, {'PyQt6.QtWidgets': widgets}):
            self.touch.init_injection()
        self.runner = load_source('run_touch_isolated_610.py', 'mock_touch_runner')

    def valid_pressure_for_legacy_gesture(self):
        original = self.touch.make_contact
        def make(*args, **kwargs):
            kwargs['pressure'] = 512
            return original(*args, **kwargs)
        self.stack.enter_context(patch.object(self.touch, 'make_contact', make))


class ContactProtocolTests(MockTouchCase):
    def test_default_and_boundary_pressures(self):
        self.assertEqual(self.touch.make_contact(0, 10, 20, self.touch.DOWN).pressure, 512)
        for value in (0, 1024):
            with self.subTest(value=value):
                self.assertEqual(self.touch.make_contact(0, 10, 20, self.touch.DOWN, pressure=value).pressure, value)
        for value in (-1, 1025, 32000, True, 1.5):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.touch.make_contact(0, 10, 20, self.touch.DOWN, pressure=value)
        self.native.InjectTouchInput.assert_not_called()

    def test_successful_one_and_two_finger_gestures(self):
        self.valid_pressure_for_legacy_gesture()
        self.touch.drag_one_finger((10, 20), (50, 60), steps=2)
        self.assertFalse(self.native.active)
        self.assertEqual(self.native.frames[-1][0][2], (50, 60))
        self.touch.drag_two_fingers((10, 20), (80, 20), (30, 40), (60, 40), steps=2)
        self.assertFalse(self.native.active)
        self.assertEqual([row[0] for row in self.native.frames[-1]], [0, 1])
        self.assertTrue(all(row[1] & self.touch.POINTER_FLAG_UP for row in self.native.frames[-1]))

    def test_down_pump_failure_still_lifts_at_the_start(self):
        self.valid_pressure_for_legacy_gesture()
        pump = Mock(side_effect=[RuntimeError('pump failed'), None])
        with self.assertRaisesRegex(RuntimeError, 'pump failed'):
            self.touch.drag_one_finger((10, 20), (80, 90), pump=pump)
        self.assertFalse(self.native.active)
        self.assertEqual(self.native.frames[-2][0][2], (10, 20))
        self.assertEqual(self.native.frames[-1][0][2], (10, 20))

    def test_midgesture_pump_failure_lifts_both_last_successful_positions(self):
        self.valid_pressure_for_legacy_gesture()
        pump = Mock(side_effect=[None, RuntimeError('pump failed'), None])
        with self.assertRaisesRegex(RuntimeError, 'pump failed'):
            self.touch.drag_two_fingers((0, 0), (100, 0), (20, 20), (80, 20), steps=2, pump=pump)
        self.assertFalse(self.native.active)
        self.assertEqual([row[2] for row in self.native.frames[-1]], [(10, 10), (90, 10)])

    def test_failed_move_does_not_replace_the_last_successful_position(self):
        self.valid_pressure_for_legacy_gesture()
        self.native.fail_attempts[3] = self.native.error(5, 'MOVE denied')
        with self.assertRaisesRegex(self.touch.TouchInjectionUnavailable, 'MOVE denied'):
            self.touch.drag_one_finger((0, 0), (40, 40), steps=4)
        self.assertFalse(self.native.active)
        self.assertEqual(self.native.frames[-1][0][2], (10, 10))

    def test_failed_down_does_not_send_untracked_up(self):
        self.valid_pressure_for_legacy_gesture()
        self.native.fail_attempts[1] = self.native.error(5, 'DOWN denied')
        with self.assertRaisesRegex(self.touch.TouchInjectionUnavailable, 'DOWN denied'):
            self.touch.drag_one_finger((0, 0), (20, 20))
        self.assertEqual(len(self.native.attempts), 1)
        self.assertFalse(self.native.active)

    def test_only_transient_errors_retry_the_identical_frame(self):
        self.valid_pressure_for_legacy_gesture()
        self.native.fail_attempts[1] = self.native.error(21, 'not ready')
        self.touch.inject([self.touch.make_contact(0, 10, 20, self.touch.DOWN)])
        self.assertEqual(self.native.attempts[0], self.native.attempts[1])
        self.assertEqual(len(self.native.attempts), 2)

    def test_invalid_parameter_is_not_retried(self):
        self.valid_pressure_for_legacy_gesture()
        self.native.fail_attempts[1] = self.native.error(87, 'bad packet')
        with self.assertRaisesRegex(self.touch.TouchInjectionUnavailable, 'bad packet'):
            self.touch.inject([self.touch.make_contact(0, 10, 20, self.touch.DOWN)])
        self.assertEqual(len(self.native.attempts), 1)

    def test_keyboard_interrupt_after_down_still_cleans_up(self):
        self.valid_pressure_for_legacy_gesture()
        pump = Mock(side_effect=[KeyboardInterrupt(), None])
        with self.assertRaises(KeyboardInterrupt):
            self.touch.drag_one_finger((0, 0), (20, 20), pump=pump)
        self.assertFalse(self.native.active)


    def test_failed_up_remains_tracked_until_release_succeeds(self):
        self.native.fail_attempts[3] = self.native.error(5, 'UP denied')
        with self.assertRaisesRegex(self.touch.TouchInjectionUnavailable, 'UP denied'):
            self.touch.drag_one_finger((0, 0), (20, 20), steps=1)
        self.assertEqual(len(self.touch.active_contacts()), 1)
        self.assertEqual(len(self.native.attempts), 3)
        self.touch.release_active_contacts(cancel=True)
        self.assertFalse(self.native.active)
        self.assertFalse(self.touch.active_contacts())

    def test_primary_and_cleanup_errors_are_both_preserved(self):
        primary = RuntimeError('pump failed')
        cleanup = self.native.error(5, 'cleanup denied')
        self.native.fail_attempts[2] = cleanup
        with self.assertRaises(ExceptionGroup) as caught:
            self.touch.drag_one_finger((0, 0), (20, 20), pump=Mock(side_effect=primary))
        self.assertEqual(caught.exception.exceptions, (primary, cleanup))
        self.assertEqual(len(self.touch.active_contacts()), 1)
        self.assertEqual(len(self.native.attempts), 2)

    def test_pump_error_after_up_does_not_reintroduce_contacts(self):
        pump = Mock(side_effect=[None, None, RuntimeError('after UP')])
        with self.assertRaisesRegex(RuntimeError, 'after UP'):
            self.touch.drag_one_finger((0, 0), (20, 20), steps=1, pump=pump)
        self.assertFalse(self.native.active)
        self.assertFalse(self.touch.active_contacts())

    def test_empty_cleanup_sends_no_input(self):
        self.touch.release_active_contacts(cancel=True)
        self.native.InjectTouchInput.assert_not_called()

    def test_contact_snapshots_cannot_change_cleanup_coordinates(self):
        self.touch.inject([self.touch.make_contact(0, 10, 20, self.touch.DOWN)])
        self.touch.active_contacts()[0].pointerInfo.ptPixelLocation.x = 900
        self.touch.release_active_contacts(cancel=True)
        self.assertEqual(self.native.frames[-1][0][2], (10, 20))
        self.assertFalse(self.native.active)

    def test_complete_frame_is_required_before_any_native_call(self):
        self.touch.inject([self.touch.make_contact(0, 10, 20, self.touch.DOWN),
                           self.touch.make_contact(1, 30, 40, self.touch.DOWN)])
        with self.assertRaises(ValueError):
            self.touch.inject([self.touch.make_contact(0, 12, 22, self.touch.MOVE)])
        self.assertEqual(len(self.native.attempts), 1)
        self.touch.release_active_contacts(cancel=True)
        self.assertFalse(self.native.active)

    def test_untracked_or_duplicate_contacts_are_refused_before_input(self):
        for flags in (self.touch.MOVE, self.touch.UP):
            with self.subTest(flags=flags):
                with self.assertRaises(ValueError):
                    self.touch.inject([self.touch.make_contact(0, 10, 20, flags)])
        with self.assertRaises(ValueError):
            self.touch.inject([self.touch.make_contact(0, 10, 20, self.touch.DOWN),
                               self.touch.make_contact(0, 30, 40, self.touch.DOWN)])
        self.native.InjectTouchInput.assert_not_called()

    def test_invalid_steps_send_no_input(self):
        for steps in (0, -1, True, 1.5):
            with self.subTest(steps=steps):
                with self.assertRaises(ValueError):
                    self.touch.drag_one_finger((0, 0), (20, 20), steps=steps)
        self.native.InjectTouchInput.assert_not_called()

    def test_initialization_is_idempotent_and_cannot_expand_capacity(self):
        self.touch.init_injection()
        self.touch.init_injection(4)
        self.native.InitializeTouchInjection.assert_called_once()
        with self.assertRaises(self.touch.TouchInjectionUnavailable):
            self.touch.init_injection(20)
        self.native.InitializeTouchInjection.assert_called_once()

    def test_first_initialization_refuses_a_preexisting_qt_application(self):
        self.touch._initialized_contacts = 0
        self.native.InitializeTouchInjection.reset_mock()
        widgets = SimpleNamespace(QApplication=SimpleNamespace(instance=lambda: object()))
        with patch.dict(sys.modules, {'PyQt6.QtWidgets': widgets}):
            with self.assertRaises(self.touch.TouchInjectionUnavailable):
                self.touch.init_injection()
        self.native.InitializeTouchInjection.assert_not_called()

    def test_false_native_return_keeps_error_code_and_does_not_advance_state(self):
        failure = OSError('access denied')
        failure.winerror = 5
        self.native.InjectTouchInput.side_effect = None
        self.native.InjectTouchInput.return_value = 0
        with patch.object(ctypes, 'get_last_error', return_value=5, create=True):
            with patch.object(ctypes, 'WinError', return_value=failure, create=True):
                with self.assertRaises(self.touch.TouchInjectionUnavailable) as caught:
                    self.touch.inject([self.touch.make_contact(0, 10, 20, self.touch.DOWN)])
        self.assertEqual(caught.exception.winerror, 5)
        self.assertEqual(self.touch.injected_frames(), 0)
        self.assertFalse(self.touch.active_contacts())
        self.native.InjectTouchInput.assert_called_once()

    def test_retry_is_bounded_and_can_be_disabled(self):
        self.native.fail_attempts[1] = self.native.error(1460)
        self.native.fail_attempts[2] = self.native.error(1460)
        with self.assertRaises(self.touch.TouchInjectionUnavailable):
            self.touch.inject([self.touch.make_contact(0, 10, 20, self.touch.DOWN)])
        self.assertEqual(len(self.native.attempts), 2)
        self.native.fail_attempts[3] = self.native.error(21)
        with self.assertRaises(self.touch.TouchInjectionUnavailable):
            self.touch.inject([self.touch.make_contact(0, 10, 20, self.touch.DOWN)], retry=False)
        self.assertEqual(len(self.native.attempts), 3)

    def test_import_and_native_signatures_use_only_the_fake_dll(self):
        with patch.object(ctypes, 'WinDLL', side_effect=AssertionError('import loaded a DLL'), create=True) as loader:
            module = load_source('touch_inject.py', 'mock_inert_touch_import')
        loader.assert_not_called()
        self.assertIsNone(module.user32)
        with patch.object(ctypes, 'WinDLL', return_value=self.native, create=True):
            with patch.object(sys, 'platform', 'win32'):
                self.assertIs(module._api(), self.native)
        self.assertEqual(self.native.WindowFromPoint.restype, ctypes.wintypes.HWND)
        self.assertEqual(self.native.InjectTouchInput.argtypes,
                         [ctypes.wintypes.UINT, ctypes.POINTER(module.POINTER_TOUCH_INFO)])


class RunnerOutcomeTests(MockTouchCase):
    def execute_fake_suite(self, cases, backend='windows'):
        main = SimpleNamespace(APP_VERSION='v-mock', ensure_directories=Mock())
        aliases = ('DATA_DIR', 'CONFIG_FILE', 'ROSTER_FILE', 'AUTOSAVE_DIR',
                   'EXPORT_DIR', 'TELEMETRY_FILE', 'LOG_FILE')
        for alias in aliases:
            setattr(main, alias, 'original-' + alias)
        from runtime_paths import RuntimeContext, RuntimePaths
        original_runtime = RuntimeContext(RuntimePaths.for_normal(ROOT))
        main.RUNTIME_CONTEXT = original_runtime
        app = SimpleNamespace(instance=Mock(return_value=None))
        qt = SimpleNamespace(QApplication=app)
        dispose = Mock()
        modules = {'main': main, 'tests.touch_inject': self.touch,
                   'PyQt6.QtWidgets': qt, 'conftest': SimpleNamespace(_dispose_offscreen_widgets=dispose)}
        temporary = Mock()
        temporary.__enter__ = Mock(return_value=str(Path(tempfile.gettempdir()) / 'msd-touch-mock'))
        temporary.__exit__ = Mock(return_value=False)
        loader = Mock(side_effect=[unittest.TestSuite(cases), unittest.TestSuite()])
        output = io.StringIO()
        with patch.dict(sys.modules, modules), patch.dict(os.environ, {'QT_QPA_PLATFORM': backend}):
            with patch.object(unittest.defaultTestLoader, 'loadTestsFromName', loader):
                with patch.object(self.runner.tempfile, 'TemporaryDirectory', return_value=temporary):
                    with patch.object(Path, 'mkdir'), patch.object(Path, 'write_text') as written:
                        with patch('sys.stdout', output), patch('sys.stderr', io.StringIO()):
                            code = self.runner.execute(str(ROOT / 'tests' / '_mock_touch_result'))
        payload = json.loads(written.call_args.args[0])
        self.assertIs(main.RUNTIME_CONTEXT, original_runtime)
        for alias in aliases:
            self.assertEqual(getattr(main, alias), 'original-' + alias)
        return code, payload

    def test_all_skipped_is_not_success(self):
        class Skipped(unittest.TestCase):
            @unittest.skip('no native device')
            def runTest(self):
                pass
        code, summary = self.execute_fake_suite([Skipped()])
        self.assertNotEqual(code, 0)
        self.assertFalse(summary['successful'])
        self.assertFalse(summary['native_windows_injection'])

    def test_zero_tests_is_not_success(self):
        code, summary = self.execute_fake_suite([])
        self.assertNotEqual(code, 0)
        self.assertFalse(summary['successful'])

    def test_passing_tests_without_native_frames_are_not_success(self):
        class Empty(unittest.TestCase):
            def runTest(self):
                pass
        code, summary = self.execute_fake_suite([Empty()])
        self.assertNotEqual(code, 0)
        self.assertFalse(summary['successful'])
        self.assertFalse(summary['native_windows_injection'])

    def test_offscreen_entry_refuses_before_any_native_call(self):
        self.native.GetCursorPos.reset_mock()
        with self.assertRaises(RuntimeError):
            self.execute_fake_suite([], backend='offscreen')
        self.native.GetCursorPos.assert_not_called()

    def test_native_test_collection_never_initializes_even_with_opt_in(self):
        with patch.dict(sys.modules, {'tests.touch_inject': self.touch}):
            for platform, enabled in (('offscreen', '0'), ('offscreen', '1'), ('windows', '0'), ('windows', '1')):
                with self.subTest(platform=platform, enabled=enabled):
                    with patch.dict(os.environ, {'QT_QPA_PLATFORM': platform, 'MYSCREENDRAW_NATIVE_TOUCH': enabled}):
                        with patch.object(self.touch, 'init_injection', side_effect=AssertionError('initialization forbidden')) as initialize:
                            for filename in ('test_touch_injection.py', 'test_multitouch_injection.py'):
                                module = load_source(filename, 'mock_collection_' + filename[:-3])
                                if platform == 'offscreen' or enabled == '0':
                                    self.assertTrue(module._INIT_ERROR)
                            initialize.assert_not_called()


class GuardAndCleanupTests(MockTouchCase):
    def suite(self, action):
        class Action(unittest.TestCase):
            def runTest(self):
                action()
        return unittest.TestSuite([Action()])

    def run_mock_suite(self, suite, dispose=None, restore=None):
        return self.runner.run_suite(lambda: suite, self.touch,
            dispose=dispose or Mock(), restore_cursor=restore or Mock(), stream=io.StringIO())

    def test_success_requires_completed_tests_frames_and_clean_teardown(self):
        summary = self.run_mock_suite(self.suite(lambda: self.touch.drag_one_finger((0, 0), (20, 20), steps=1)))
        self.assertTrue(summary['successful'])
        self.assertTrue(summary['native_windows_injection'])
        self.assertTrue(summary['cleanup']['confirmed'])
        self.assertEqual(summary['tests'], summary['expected_tests'])

    def test_passing_suite_with_residual_contact_is_cleaned_but_not_accepted(self):
        summary = self.run_mock_suite(self.suite(lambda: self.touch.inject([
            self.touch.make_contact(0, 10, 20, self.touch.DOWN)])))
        self.assertFalse(summary['successful'])
        self.assertEqual(summary['cleanup']['residual_before'], [0])
        self.assertTrue(summary['cleanup']['confirmed'])
        self.assertFalse(self.native.active)

    def test_mixed_skip_is_not_accepted_even_with_native_frames(self):
        action = self.suite(lambda: self.touch.drag_one_finger((0, 0), (20, 20), steps=1))
        class Skipped(unittest.TestCase):
            @unittest.skip('obstructed')
            def runTest(self):
                pass
        action.addTest(Skipped())
        summary = self.run_mock_suite(action)
        self.assertTrue(summary['native_windows_injection'])
        self.assertFalse(summary['successful'])
        self.assertEqual(len(summary['skipped']), 1)

    def test_cleanup_failure_does_not_skip_widget_and_cursor_cleanup(self):
        events = []
        self.native.fail_attempts[3] = self.native.error(5, 'UP cleanup denied')
        summary = self.run_mock_suite(self.suite(lambda: self.touch.inject([
            self.touch.make_contact(0, 10, 20, self.touch.DOWN)])),
            dispose=lambda: events.append('widgets'), restore=lambda: events.append('cursor'))
        self.assertEqual(events, ['widgets', 'cursor'])
        self.assertFalse(summary['successful'])
        self.assertFalse(summary['cleanup']['confirmed'])
        self.assertEqual(summary['cleanup']['residual_after'], [0])
        self.assertEqual(summary['cleanup']['errors'][0]['stage'], 'contacts')

    def test_contacts_are_released_before_widgets_are_disposed(self):
        def dispose():
            self.assertFalse(self.native.active)
        summary = self.run_mock_suite(self.suite(lambda: self.touch.inject([
            self.touch.make_contact(0, 10, 20, self.touch.DOWN)])), dispose=dispose)
        self.assertTrue(summary['cleanup']['confirmed'])

    def test_dispose_and_cursor_errors_both_make_the_run_fail(self):
        dispose = Mock(side_effect=RuntimeError('dispose failed'))
        restore = Mock(side_effect=RuntimeError('restore failed'))
        summary = self.run_mock_suite(self.suite(lambda: self.touch.drag_one_finger((0, 0), (20, 20), steps=1)),
                                      dispose=dispose, restore=restore)
        self.assertFalse(summary['successful'])
        self.assertEqual([error['stage'] for error in summary['cleanup']['errors']], ['widgets', 'cursor'])
        dispose.assert_called_once()
        restore.assert_called_once()

    def test_loader_exception_still_runs_all_cleanup_and_cannot_pass(self):
        dispose, restore = Mock(), Mock()
        summary = self.runner.run_suite(Mock(side_effect=RuntimeError('loader failed')), self.touch,
            dispose=dispose, restore_cursor=restore, stream=io.StringIO())
        self.assertFalse(summary['successful'])
        self.assertIn('loader failed', summary['runner_error'])
        dispose.assert_called_once()
        restore.assert_called_once()
        self.native.InjectTouchInput.assert_not_called()

    def test_class_setup_skip_cannot_pass(self):
        class Skipped(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                raise unittest.SkipTest('no device')
            def runTest(self):
                pass
        summary = self.run_mock_suite(unittest.TestSuite([Skipped()]))
        self.assertEqual(summary['tests'], 0)
        self.assertFalse(summary['successful'])
        self.assertTrue(summary['skipped'])

    def test_incomplete_test_execution_cannot_pass(self):
        result = unittest.TestResult()
        with patch.object(unittest.TextTestRunner, 'run', return_value=result):
            summary = self.run_mock_suite(self.suite(lambda: None))
        self.assertEqual(summary['expected_tests'], 1)
        self.assertEqual(summary['tests'], 0)
        self.assertFalse(summary['successful'])

    def test_foreign_down_is_refused_before_native_input(self):
        guard = self.runner.OwnedTouchGuard(self.touch, self.native)
        self.native.hit = 201
        with patch.object(self.touch, 'inject', guard):
            with self.assertRaises(self.touch.TouchInjectionUnavailable):
                self.touch.inject([self.touch.make_contact(0, 10, 20, self.touch.DOWN)])
        self.native.InjectTouchInput.assert_not_called()
        self.assertFalse(guard.roots)

    def test_foreign_or_changed_owned_root_cannot_receive_move_or_up(self):
        guard = self.runner.OwnedTouchGuard(self.touch, self.native)
        with patch.object(self.touch, 'inject', guard):
            self.touch.inject([self.touch.make_contact(0, 10, 20, self.touch.DOWN)])
            for handle in (201, 102):
                with self.subTest(handle=handle):
                    self.native.hit = handle
                    with self.assertRaises(self.touch.TouchInjectionUnavailable):
                        self.touch.release_active_contacts(cancel=True)
                    self.assertEqual(len(self.native.attempts), 1)
                    self.assertTrue(self.touch.active_contacts())
            self.native.hit = 101
            self.touch.release_active_contacts(cancel=True)
        self.assertFalse(self.native.active)
        self.assertFalse(guard.roots)


if __name__ == '__main__':
    unittest.main(verbosity=2)
