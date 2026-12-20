# SPDX-License-Identifier: GPL-3.0-or-later
"""Dragging must not synchronously capture on every mouse move."""
import time
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QPoint
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from toolbar_materials import attach_material
from toolbar_windows import LogoWindow, ToolbarWindow


@pytest.mark.parametrize('kind', ['frost', 'liquid'])
@pytest.mark.parametrize('factory', [LogoWindow, ToolbarWindow])
def test_drag_move_burst_does_not_wait_for_capture_and_samples_final_position(kind, factory):
    window = factory()
    window.resize(68, 220)
    layer = attach_material(window)
    frame = QImage(68, 220, QImage.Format.Format_RGB32)
    frame.fill(QColor('blue'))
    positions = []
    def capture():
        positions.append(QPoint(window.pos()))
        time.sleep(.002)  # A slow source makes per-move synchronous work observable.
        return frame
    source = Mock(side_effect=capture)
    layer.provider = source
    layer.configure(kind=kind, context='annotation')
    window.show()
    QApplication.processEvents()
    layer.refresh()
    source.reset_mock()
    positions.clear()
    start = time.perf_counter()
    for offset in range(60):
        window.move(100 + offset, 120 + offset)
    move_ms = (time.perf_counter() - start)*1000
    assert source.call_count == 0, f'{source.call_count} blocking captures in drag dispatch ({move_ms:.1f}ms)'
    QTest.qWait(170)
    assert 1 <= source.call_count <= 5
    assert positions[-1] == window.pos()
    window.hide()
    calls = source.call_count
    QTest.qWait(160)
    assert source.call_count == calls



def test_liquid_move_queues_latest_capture_and_uses_completion_without_timer_polling(monkeypatch):
    from concurrent.futures import Future
    from threading import Thread
    from PyQt6.QtCore import QEvent, QSignalBlocker
    import native_material_capture as worker

    window = ToolbarWindow()
    layer = attach_material(window)
    layer.configure(kind='liquid', context='annotation')
    monkeypatch.setattr(layer.native, 'enable', lambda: True)
    jobs = []

    def submit(*args):
        future = Future()
        future.set_running_or_notify_cancel()
        jobs.append((QPoint(window.pos()), future))
        return future

    def finish_from_worker(future, frame):
        thread = Thread(target=future.set_result, args=(frame,))
        thread.start()
        thread.join()
        with QSignalBlocker(layer.timer):
            QApplication.sendPostedEvents(layer, QEvent.Type.MetaCall.value)

    monkeypatch.setattr(worker, 'submit_capture', submit)
    blue = QImage(12, 12, QImage.Format.Format_RGB32)
    blue.fill(QColor('blue'))
    red = blue.copy()
    red.fill(QColor('red'))
    window.show()
    layer.timer.start(10_000)
    for x in range(100, 120):
        window.move(x, 160)
    assert not jobs
    QApplication.processEvents()
    assert len(jobs) == 1 and jobs[0][0] == window.pos()
    finish_from_worker(jobs[0][1], blue)
    assert layer.live and layer.backdrop == blue

    window.move(120, 160)
    QApplication.processEvents()
    assert len(jobs) == 2
    for x in range(121, 140):
        window.move(x, 160)
    QApplication.processEvents()
    assert len(jobs) == 2
    finish_from_worker(jobs[1][1], blue)
    QApplication.processEvents()
    assert len(jobs) == 3 and jobs[2][0] == QPoint(139, 160)
    finish_from_worker(jobs[2][1], red)
    assert layer.backdrop == red

    window.move(140, 160)
    QApplication.processEvents()
    assert len(jobs) == 4
    window.hide()
    finish_from_worker(jobs[3][1], blue)
    assert layer.backdrop.isNull() and not layer.timer.isActive()


def test_pending_native_job_does_not_block_or_report_unavailable(monkeypatch):
    from concurrent.futures import Future
    from toolbar_materials import NativeBackdrop
    import native_material_capture
    window = ToolbarWindow()
    window.show()
    native = NativeBackdrop(window)
    monkeypatch.setattr(native, 'enable', lambda: True)
    native.handle = 123
    future = Future()
    submit = Mock(return_value=future)
    monkeypatch.setattr(native_material_capture, 'submit_capture', submit)
    assert native.capture() is None
    for _ in range(50):
        assert native.capture() is None
    assert submit.call_count == 1, 'Only one bounded capture may be outstanding per surface'
    frame = QImage(20, 20, QImage.Format.Format_RGB32)
    frame.fill(QColor('blue'))
    future.set_result(frame)
    assert native.capture() == frame
    native.release()
    assert native._capture_future is None
    window.hide()


def test_release_cancels_pending_capture_without_reusing_previous_mode(monkeypatch):
    from concurrent.futures import Future
    from toolbar_materials import NativeBackdrop
    import native_material_capture
    window = ToolbarWindow()
    window.show()
    native = NativeBackdrop(window)
    monkeypatch.setattr(native, 'enable', lambda: True)
    future = Future()
    monkeypatch.setattr(native_material_capture, 'submit_capture', lambda *args: future)
    assert native.capture() is None
    native.release()
    assert future.cancelled() and native._capture_future is None
    window.hide()


def test_running_capture_is_discarded_after_release_and_new_size(monkeypatch):
    from concurrent.futures import Future
    from toolbar_materials import NativeBackdrop
    import native_material_capture
    window = ToolbarWindow()
    window.show()
    native = NativeBackdrop(window)
    monkeypatch.setattr(native, 'enable', lambda: True)
    old, new = Future(), Future()
    old.set_running_or_notify_cancel()
    jobs = iter((old, new))
    monkeypatch.setattr(native_material_capture, 'submit_capture', lambda *args: next(jobs))
    assert native.capture() is None
    cancelled = native._capture_cancelled
    native.release()
    assert cancelled.is_set() and not old.cancelled()
    old.set_result(QImage(4, 4, QImage.Format.Format_RGB32))
    assert native.capture() is None, 'Released frame must never cross a mode boundary'
    window.resize(120, 100)
    new.set_result(QImage(4, 4, QImage.Format.Format_RGB32))
    replacement = Future()
    monkeypatch.setattr(native_material_capture, 'submit_capture', lambda *args: replacement)
    assert native.capture() is None, 'A resized window must wait for a matching frame'
    assert native._capture_future is replacement
    native.release()
    window.hide()


def test_native_capture_stops_polling_after_deadline(monkeypatch):
    from concurrent.futures import Future
    import toolbar_materials as material
    import native_material_capture as worker
    window = ToolbarWindow()
    window.show()
    native = material.NativeBackdrop(window)
    monkeypatch.setattr(native, 'enable', lambda: True)
    now = [10.]
    monkeypatch.setattr(material, 'monotonic', lambda: now[0], raising=False)
    future = Future()
    future.set_running_or_notify_cancel()
    monkeypatch.setattr(worker, 'submit_capture', lambda *args: future)
    assert native.capture() is None
    cancellation = native._capture_cancelled
    now[0] += 10
    result = native.capture()
    assert result is not None and result.isNull(), 'A hung capture must become unavailable, not poll forever'
    assert cancellation.is_set() and native._capture_future is None
    assert native.failure_reason == 'capture-timeout'
    native.release()
    window.hide()


def test_capture_drops_old_dpi_frame_but_allows_movement_and_catches_up(monkeypatch):
    from concurrent.futures import Future
    from toolbar_materials import NativeBackdrop
    import native_material_capture as worker
    window = ToolbarWindow()
    window.show()
    native = NativeBackdrop(window)
    monkeypatch.setattr(native, 'enable', lambda: True)
    dpr = [1.]
    monkeypatch.setattr(window, 'devicePixelRatioF', lambda: dpr[0])
    pending, replacement, final = Future(), Future(), Future()
    jobs = iter((pending, replacement, final))
    positions = []
    def submit(*args):
        positions.append(QPoint(window.pos()))
        return next(jobs)
    monkeypatch.setattr(worker, 'submit_capture', submit)
    frame = QImage(8, 8, QImage.Format.Format_RGB32)
    frame.fill(QColor('blue'))
    native.capture()
    dpr[0] = 2.
    pending.set_result(frame)
    assert native.capture() is None, 'Old monitor DPI pixels must not cross into the new scale'
    window.move(150, 170)
    replacement.set_result(frame)
    assert native.capture() == frame, 'Motion alone must not starve the live material forever'
    native.capture()
    assert positions[-1] == window.pos(), 'After release the next job must sample the final position'
    native.release()
    window.hide()


@pytest.mark.parametrize('change', ['resize', 'dpi', 'monitor', 'winid'])
def test_layer_never_paints_previous_surface_frame_while_replacement_is_pending(monkeypatch, change):
    from concurrent.futures import Future
    from types import SimpleNamespace
    from PyQt6.QtCore import QEvent, QRect, QRectF
    from PyQt6.QtGui import QPainter
    import native_material_capture as worker

    window = ToolbarWindow()
    window.resize(100, 80)
    layer = attach_material(window)
    layer.configure(kind='liquid', context='annotation')
    window.show()
    QApplication.processEvents()
    scale, monitor, handle = [1.], [0], [123]
    monkeypatch.setattr(window, 'devicePixelRatioF', lambda: scale[0])
    monkeypatch.setattr(window, 'screen', lambda: SimpleNamespace(
        name=lambda: f'monitor-{monitor[0]}', geometry=lambda: QRect(monitor[0]*1000, 0, 1000, 900)))
    def enable():
        layer.native.handle = handle[0]
        return True
    monkeypatch.setattr(layer.native, 'enable', enable)
    jobs = []
    def submit(*args):
        future = Future()
        jobs.append(future)
        return future
    monkeypatch.setattr(worker, 'submit_capture', submit)
    frame = QImage(100, 80, QImage.Format.Format_RGB32)
    frame.fill(QColor('blue'))
    layer.refresh()
    jobs[-1].set_result(frame)
    layer.refresh()
    assert layer.live and layer.backdrop == frame
    layer.refresh()
    assert not jobs[-1].done()
    if change == 'resize':
        window.resize(120, 90)
    elif change == 'dpi':
        scale[0] = 2.
    elif change == 'monitor':
        monitor[0] = 1
    else:
        handle[0] = 456
        QApplication.sendEvent(window, QEvent(QEvent.Type.WinIdChange))

    # A repaint may precede capture completion after a surface change.
    output = QImage(window.size(), QImage.Format.Format_RGB32)
    painter = QPainter(output)
    layer.paint(painter, QRectF(window.rect()))
    painter.end()
    assert layer.backdrop.isNull() and not layer.live, 'Old monitor/size pixels are still painted'
    assert layer._blurred.isNull()
    center = output.pixelColor(output.width() // 2, output.height() // 2)
    assert center.blue() - center.red() < 50, 'The repaint still contains the discarded blue frame'
    layer.refresh()
    assert layer.backdrop.isNull() and not layer._failed
    replacement = QImage(window.size(), QImage.Format.Format_RGB32)
    replacement.fill(QColor('red'))
    jobs[-1].set_result(replacement)
    layer.refresh()
    assert layer.live and layer.backdrop == replacement
    window.hide()


def test_layer_keeps_the_previous_frame_during_same_monitor_motion(monkeypatch):
    from concurrent.futures import Future
    from PyQt6.QtCore import QRectF
    from PyQt6.QtGui import QPainter
    import native_material_capture as worker
    window = ToolbarWindow()
    layer = attach_material(window)
    layer.configure(kind='liquid', context='annotation')
    window.show()
    QApplication.processEvents()
    monkeypatch.setattr(layer.native, 'enable', lambda: True)
    jobs = []
    def submit(*args):
        future = Future()
        jobs.append(future)
        return future
    monkeypatch.setattr(worker, 'submit_capture', submit)
    frame = QImage(30, 30, QImage.Format.Format_RGB32)
    frame.fill(QColor('blue'))
    layer.refresh()
    jobs[-1].set_result(frame)
    layer.refresh()
    layer.refresh()
    window.move(window.pos() + QPoint(40, 30))
    output = QImage(window.size(), QImage.Format.Format_RGB32)
    painter = QPainter(output)
    layer.paint(painter, QRectF(window.rect()))
    painter.end()
    assert layer.live and layer.backdrop == frame, 'Ordinary dragging must not flash an empty background'
    center = output.pixelColor(output.width() // 2, output.height() // 2)
    assert center.blue() - center.red() > 50
    window.hide()


class _NativeCall:
    def __init__(self, callback):
        self.callback = callback
    def __call__(self, *args):
        return self.callback(*args)


def _fake_native(monkeypatch, *, dpi_succeeds=True, affinity_succeeds=True,
                 visible=True, excluded=True, fail_at=None, cancel_at=None, cancelled=None):
    import ctypes
    from ctypes import wintypes as w
    from types import SimpleNamespace
    calls = []
    def affinity(hwnd, output):
        ctypes.cast(output, ctypes.POINTER(w.DWORD)).contents.value = 0x11 if excluded else 0
        return 1
    def rectangle(hwnd, output):
        calls.append('rect')
        rect = ctypes.cast(output, ctypes.POINTER(w.RECT)).contents
        rect.left, rect.top, rect.right, rect.bottom = 10, 20, 110, 100
        return 1
    user = SimpleNamespace(GetWindowDisplayAffinity=_NativeCall(affinity),
        SetWindowDisplayAffinity=_NativeCall(lambda *args: calls.append('affinity') or int(affinity_succeeds)),
        IsWindowVisible=_NativeCall(lambda *args: int(visible)),
        SetThreadDpiAwarenessContext=_NativeCall(lambda *args: calls.append('dpi') or (1 if dpi_succeeds else None)),
        GetWindowRect=_NativeCall(rectangle), GetDC=_NativeCall(lambda *args: calls.append('GetDC') or 1),
        ReleaseDC=_NativeCall(lambda *args: calls.append('ReleaseDC') or 1))
    def native_call(name, *args):
        calls.append(name)
        if name == cancel_at:
            cancelled.set()
        return 0 if name == fail_at else args[3] if name == 'GetDIBits' else 1
    gdi = SimpleNamespace(**{name: _NativeCall(lambda *args, name=name: native_call(name, *args)) for name in
        ('CreateCompatibleDC', 'CreateCompatibleBitmap', 'SelectObject', 'BitBlt', 'DeleteDC', 'DeleteObject')})
    gdi.GetDIBits = _NativeCall(lambda *args: native_call('GetDIBits', *args))
    monkeypatch.setattr(ctypes, 'WinDLL', lambda name, **kwargs: user if name == 'user32' else gdi, raising=False)
    return calls


def test_capture_does_not_read_screen_if_dpi_switch_fails(monkeypatch):
    import native_material_capture as worker
    calls = _fake_native(monkeypatch, dpi_succeeds=False)
    assert worker.capture_window_region(123, 100, 80).isNull()
    assert 'rect' not in calls


@pytest.mark.parametrize('reason', ['hidden', 'not-excluded'])
def test_worker_rechecks_visibility_and_capture_exclusion(monkeypatch, reason):
    import native_material_capture as worker
    calls = _fake_native(monkeypatch, visible=reason != 'hidden', excluded=reason != 'not-excluded')
    assert worker.capture_window_region(123, 100, 80).isNull()
    assert 'dpi' not in calls and 'GetDC' not in calls


@pytest.mark.parametrize('stage', ['CreateCompatibleDC', 'CreateCompatibleBitmap', 'SelectObject', 'BitBlt', 'GetDIBits'])
def test_native_failure_releases_gdi_objects_and_restores_thread_dpi(monkeypatch, stage):
    import native_material_capture as worker
    calls = _fake_native(monkeypatch, fail_at=stage)
    assert worker.capture_window_region(123, 100, 80).isNull()
    assert calls.count('dpi') == 2 and calls[-1] == 'dpi'
    assert calls.count('ReleaseDC') == 1
    assert calls.count('DeleteDC') == int(stage != 'CreateCompatibleDC')
    assert calls.count('DeleteObject') == int(stage not in ('CreateCompatibleDC', 'CreateCompatibleBitmap'))


@pytest.mark.parametrize('stage', ['BitBlt', 'GetDIBits'])
def test_cancellation_during_native_call_discards_frame_and_cleans_up(monkeypatch, stage):
    import native_material_capture as worker
    from threading import Event
    cancelled = Event()
    calls = _fake_native(monkeypatch, cancel_at=stage, cancelled=cancelled)
    assert worker.capture_window_region(123, 100, 80, cancelled).isNull()
    assert cancelled.is_set()
    assert calls.count('DeleteObject') == calls.count('DeleteDC') == calls.count('ReleaseDC') == 1
    assert calls.count('dpi') == 2


def test_capture_affinity_failure_can_retry_on_same_handle(monkeypatch):
    import toolbar_materials as material
    from types import SimpleNamespace
    calls = _fake_native(monkeypatch, affinity_succeeds=False)
    monkeypatch.setattr(material, 'QApplication', SimpleNamespace(platformName=lambda: 'windows'))
    monkeypatch.setattr(material.sys, 'platform', 'win32')
    monkeypatch.setattr(material.sys, 'getwindowsversion', lambda: SimpleNamespace(build=19045), raising=False)
    native = material.NativeBackdrop(SimpleNamespace(winId=lambda: 123))
    assert not native.enable()
    assert not native.enable()
    assert calls.count('affinity') == 2, 'A transient affinity failure must not be cached forever'


def test_capture_queue_is_bounded_coalesces_handles_and_shutdown_cancels():
    import native_material_capture as native
    from threading import Event
    entered, resume = Event(), Event()
    def blocked(*args):
        entered.set()
        resume.wait(5)
        return QImage()
    worker = native._CaptureWorker(blocked, max_pending=2)
    try:
        active_cancel = Event()
        active = worker.submit(1, 20, 20, active_cancel)
        assert entered.wait(2)
        stale_cancel = Event()
        stale = worker.submit(2, 20, 20, stale_cancel)
        latest_cancel = Event()
        latest = worker.submit(2, 40, 40, latest_cancel)
        assert stale.cancelled() and stale_cancel.is_set()
        other = worker.submit(3, 20, 20, Event())
        overflow = worker.submit(4, 20, 20, Event())
        assert overflow.cancelled() and len(worker._pending) == 2
        assert worker._thread.daemon and worker._thread.is_alive()
        worker.shutdown()
        assert active_cancel.is_set() and latest_cancel.is_set()
        assert latest.cancelled() and other.cancelled()
        assert worker.submit(5, 20, 20, Event()).cancelled()
        resume.set()
        active.result(timeout=2)
    finally:
        resume.set()
        worker.shutdown()
        worker._thread.join(2)


def test_blocked_native_capture_never_holds_interpreter_exit():
    import os
    from pathlib import Path
    import subprocess
    import sys
    script = '''
from threading import Event
from PyQt6.QtWidgets import QApplication
import native_material_capture as native
app = QApplication([])
entered = Event()
def blocked(*args):
    entered.set()
    Event().wait(30)
native.capture_window_region = blocked
native.submit_capture(1, 20, 20, Event())
assert entered.wait(2)
native.shutdown()
assert native.submit_capture(2, 20, 20, Event()).cancelled()
print('shutdown completed without restarting worker', flush=True)
'''
    try:
        result = subprocess.run([sys.executable, '-c', script], cwd=Path(__file__).resolve().parents[1],
            env=dict(os.environ, QT_QPA_PLATFORM='offscreen'), text=True, capture_output=True,
            timeout=4, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except subprocess.TimeoutExpired:
        pytest.fail('A blocked native worker held the interpreter open after shutdown')
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'without restarting worker' in result.stdout
