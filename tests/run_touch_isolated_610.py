# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit native touch tier; isolated runtime, owned frames, strict acceptance."""
import ctypes
from ctypes import wintypes
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


class OwnedTouchGuard:
    """Every frame must remain over the original process-owned native root."""
    def __init__(self, touch, api):
        self.touch, self.api = touch, api
        self.send = touch.inject
        self.pid = os.getpid()
        self.roots = {}

    def __call__(self, contacts, retry=True):
        contacts = tuple(contacts)
        roots = {}
        for contact in contacts:
            info = contact.pointerInfo
            handle = self.api.WindowFromPoint(info.ptPixelLocation)
            pid = wintypes.DWORD()
            self.api.GetWindowThreadProcessId(handle, ctypes.byref(pid))
            if not handle or pid.value != self.pid:
                raise self.touch.TouchInjectionUnavailable('Refusing touch frame on an unrelated process')
            root = self.api.GetAncestor(handle, 2)
            self.api.GetWindowThreadProcessId(root, ctypes.byref(pid))
            if not root or pid.value != self.pid:
                raise self.touch.TouchInjectionUnavailable('Touch target has no owned native root')
            if not info.pointerFlags & self.touch.POINTER_FLAG_DOWN:
                if self.roots.get(info.pointerId) != root:
                    raise self.touch.TouchInjectionUnavailable('Touch target changed or contact is untracked')
            roots[info.pointerId] = root
        self.send(contacts, retry=retry)
        for contact in contacts:
            info = contact.pointerInfo
            if info.pointerFlags & self.touch.POINTER_FLAG_UP:
                self.roots.pop(info.pointerId, None)
            else:
                self.roots[info.pointerId] = roots[info.pointerId]


def run_suite(load_suite, touch, *, dispose, restore_cursor, stream=None):
    """Keep input cleanup before widget disposal, and attempt all teardown stages."""
    result = None
    expected = 0
    runner_error = None
    cleanup_errors = []
    first_frame = touch.injected_frames()
    try:
        suite = load_suite()
        expected = suite.countTestCases()
        result = unittest.TextTestRunner(verbosity=2, stream=stream).run(suite)
    except BaseException as error:
        runner_error = repr(error)
    finally:
        test_frames = touch.injected_frames() - first_frame
        residual_before = [contact.pointerInfo.pointerId for contact in touch.active_contacts()]
        for name, cleanup in (
                ('contacts', lambda: touch.release_active_contacts(cancel=True)),
                ('widgets', dispose), ('cursor', restore_cursor)):
            try:
                cleanup()
            except BaseException as error:
                cleanup_errors.append({'stage': name, 'error': repr(error)})
    residual_after = [contact.pointerInfo.pointerId for contact in touch.active_contacts()]
    skips = [(str(test), reason) for test, reason in result.skipped] if result is not None else []
    cleanup_confirmed = not cleanup_errors and not residual_after
    successful = (result is not None and expected > 0 and result.testsRun == expected
                  and result.wasSuccessful() and not skips and test_frames > 0
                  and not residual_before and cleanup_confirmed and runner_error is None)
    return {
        'native_windows_injection': test_frames > 0,
        'physical_touchscreen': False,
        'expected_tests': expected,
        'tests': result.testsRun if result is not None else 0,
        'failures': len(result.failures) if result is not None else 0,
        'errors': len(result.errors) if result is not None else 0,
        'skipped': skips,
        'runner_error': runner_error,
        'test_frames': test_frames,
        'native_frames': touch.injected_frames() - first_frame,
        'cleanup': {'confirmed': cleanup_confirmed, 'residual_before': residual_before,
                    'residual_after': residual_after, 'errors': cleanup_errors},
        'successful': bool(successful),
    }


def _configure_guard_api(api):
    api.WindowFromPoint.argtypes = [wintypes.POINT]
    api.WindowFromPoint.restype = wintypes.HWND
    api.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    api.GetWindowThreadProcessId.restype = wintypes.DWORD
    api.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    api.GetAncestor.restype = wintypes.HWND
    api.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    api.GetCursorPos.restype = wintypes.BOOL
    api.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
    api.SetCursorPos.restype = wintypes.BOOL


def execute(output):
    if sys.platform != 'win32':
        raise RuntimeError('Native touch acceptance requires Windows')
    platform = os.environ.get('QT_QPA_PLATFORM', '').split(':', 1)[0].lower()
    if platform not in ('', 'windows'):
        raise RuntimeError('Native touch acceptance refuses offscreen/non-Windows QPA')
    root = Path(__file__).resolve().parents[1]
    for entry in (str(root), str(root / 'tests')):
        if entry not in sys.path:
            sys.path.insert(0, entry)
    destination = Path(output).resolve()
    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, {
            'QT_QPA_PLATFORM': 'windows', 'MYSCREENDRAW_NO_KEYBOARD': '1',
            'MYSCREENDRAW_NATIVE_TOUCH': '1', 'PYNPUT_BACKEND': 'dummy'}))
        import main
        from PyQt6.QtWidgets import QApplication
        if QApplication.instance() is not None:
            raise RuntimeError('Run native touch in a fresh process before QApplication exists')
        from runtime_paths import RuntimeContext, RuntimePaths
        temporary = stack.enter_context(tempfile.TemporaryDirectory(prefix='msd610-native-touch-'))
        runtime = RuntimeContext(RuntimePaths.for_normal(Path(temporary), root), embedded=True)
        runtime.activate()
        stack.enter_context(patch.object(main, 'RUNTIME_CONTEXT', runtime))
        for key, value in runtime.paths.module_aliases().items():
            stack.enter_context(patch.object(main, key, value))
        main.ensure_directories()
        destination.mkdir(parents=True, exist_ok=False)
        from tests import touch_inject as touch
        api = touch._api()
        _configure_guard_api(api)
        starting_cursor = wintypes.POINT()
        if not api.GetCursorPos(ctypes.byref(starting_cursor)):
            raise RuntimeError('Could not save the original cursor position')
        guard = OwnedTouchGuard(touch, api)
        stack.enter_context(patch.object(touch, 'inject', guard))

        def load_suite():
            return unittest.TestSuite([
                unittest.defaultTestLoader.loadTestsFromName('tests.test_touch_injection'),
                unittest.defaultTestLoader.loadTestsFromName('tests.test_multitouch_injection'),
            ])

        def dispose():
            from conftest import _dispose_offscreen_widgets
            app = QApplication.instance()
            if app is not None:
                _dispose_offscreen_widgets(app)

        def restore_cursor():
            if not api.SetCursorPos(starting_cursor.x, starting_cursor.y):
                raise RuntimeError('Failed to restore cursor position')
            actual = wintypes.POINT()
            if (not api.GetCursorPos(ctypes.byref(actual)) or
                    (actual.x, actual.y) != (starting_cursor.x, starting_cursor.y)):
                raise RuntimeError('Cursor restore readback failed')

        summary = run_suite(load_suite, touch, dispose=dispose, restore_cursor=restore_cursor)
        summary['version'] = main.APP_VERSION
        (destination / 'touch-results.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
        print(json.dumps(summary, indent=2))
        return 0 if summary['successful'] else 1


if __name__ == '__main__':
    raise SystemExit(execute(sys.argv[1]))
