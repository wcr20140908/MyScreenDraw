# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded Windows background capture on one worker, without touching Qt widgets."""
from collections import OrderedDict
from concurrent.futures import Future
from threading import Condition, Event, Lock, Thread

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QImage

_worker = None
_worker_gate = Lock()
_closed = False


class _CaptureWorker:
    """One daemon handles bounded work; a stalled driver never spawns replacements."""

    def __init__(self, capture, max_pending=16):
        self._capture = capture
        self._max_pending = max_pending
        self._condition = Condition()
        self._pending = OrderedDict()
        self._active = None
        self._closed = False
        self._thread = Thread(target=self._run, name='toolbar-backdrop', daemon=True)
        self._thread.start()

    def submit(self, hwnd, width, height, cancelled=None):
        future = Future()
        cancelled = cancelled if cancelled is not None else Event()
        with self._condition:
            if self._closed or cancelled.is_set():
                cancelled.set()
                future.cancel()
                return future
            # Release/hide can cancel a queued job before the worker gets to it.
            for handle, job in tuple(self._pending.items()):
                if handle == hwnd or job[0].cancelled() or job[2].is_set():
                    job[2].set()
                    job[0].cancel()
                    del self._pending[handle]
            if len(self._pending) >= self._max_pending:
                cancelled.set()
                future.cancel()
                return future
            self._pending[hwnd] = (future, (hwnd, width, height), cancelled)
            self._condition.notify()
        return future

    def shutdown(self):
        with self._condition:
            self._closed = True
            if self._active is not None:
                self._active[2].set()
            for future, _, cancelled in self._pending.values():
                cancelled.set()
                future.cancel()
            self._pending.clear()
            self._condition.notify()

    def _run(self):
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._closed or self._pending)
                if self._closed:
                    return
                _, job = self._pending.popitem(last=False)
                future, args, cancelled = job
                if cancelled.is_set():
                    future.cancel()
                if not future.set_running_or_notify_cancel():
                    continue
                self._active = job
            try:
                image = self._capture(*args, cancelled)
                future.set_result(QImage() if cancelled.is_set() else image)
            except Exception as error:
                future.set_exception(error)
            finally:
                with self._condition:
                    self._active = None


def submit_capture(hwnd, width, height, cancelled=None):
    global _worker
    with _worker_gate:
        if _closed:
            future = Future()
            future.cancel()
            if cancelled is not None:
                cancelled.set()
            return future
        if _worker is None:
            from PyQt6.QtWidgets import QApplication
            _worker = _CaptureWorker(capture_window_region)
            QApplication.instance().aboutToQuit.connect(shutdown)
        return _worker.submit(hwnd, width, height, cancelled)


def shutdown():
    global _closed
    with _worker_gate:
        _closed = True
        if _worker is not None:
            _worker.shutdown()


def capture_window_region(hwnd, width, height, cancelled=None):
    """Caller must confirm WDA_EXCLUDEFROMCAPTURE on the GUI thread first."""
    import ctypes
    from ctypes import wintypes as w
    user = ctypes.WinDLL('user32', use_last_error=True)
    gdi = ctypes.WinDLL('gdi32', use_last_error=True)
    user.IsWindowVisible.argtypes, user.IsWindowVisible.restype = [w.HWND], w.BOOL
    user.GetWindowDisplayAffinity.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    user.GetWindowDisplayAffinity.restype = w.BOOL
    user.SetThreadDpiAwarenessContext.argtypes = [w.HANDLE]
    user.SetThreadDpiAwarenessContext.restype = w.HANDLE
    user.GetWindowRect.argtypes, user.GetWindowRect.restype = [w.HWND, ctypes.POINTER(w.RECT)], w.BOOL
    user.GetDC.argtypes, user.GetDC.restype = [w.HWND], w.HDC
    user.ReleaseDC.argtypes, user.ReleaseDC.restype = [w.HWND, w.HDC], ctypes.c_int
    gdi.CreateCompatibleDC.argtypes, gdi.CreateCompatibleDC.restype = [w.HDC], w.HDC
    gdi.CreateCompatibleBitmap.argtypes, gdi.CreateCompatibleBitmap.restype = [w.HDC, ctypes.c_int, ctypes.c_int], w.HBITMAP
    gdi.SelectObject.argtypes, gdi.SelectObject.restype = [w.HDC, w.HGDIOBJ], w.HGDIOBJ
    gdi.BitBlt.argtypes = [w.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HDC, ctypes.c_int, ctypes.c_int, w.DWORD]
    gdi.BitBlt.restype = w.BOOL
    gdi.DeleteDC.argtypes, gdi.DeleteDC.restype = [w.HDC], w.BOOL
    gdi.DeleteObject.argtypes, gdi.DeleteObject.restype = [w.HGDIOBJ], w.BOOL
    class Header(ctypes.Structure):
        _fields_ = [('size',w.DWORD),('width',w.LONG),('height',w.LONG),('planes',w.WORD),
                    ('bits',w.WORD),('compression',w.DWORD),('image_size',w.DWORD),
                    ('xppm',w.LONG),('yppm',w.LONG),('used',w.DWORD),('important',w.DWORD)]
    gdi.GetDIBits.argtypes = [w.HDC,w.HBITMAP,w.UINT,w.UINT,w.LPVOID,ctypes.POINTER(Header),w.UINT]
    gdi.GetDIBits.restype = ctypes.c_int
    if width <= 0 or height <= 0 or cancelled is not None and cancelled.is_set():
        return QImage()
    affinity = w.DWORD()
    if (not user.IsWindowVisible(hwnd)
            or not user.GetWindowDisplayAffinity(hwnd, ctypes.byref(affinity))
            or affinity.value != 0x11):
        return QImage()
    # GetWindowRect otherwise virtualizes coordinates on mixed-DPI displays.
    # Keep this scoped to our worker; never alter the GUI thread's awareness.
    old_dpi = user.SetThreadDpiAwarenessContext(w.HANDLE(-4))
    if not old_dpi:
        return QImage()
    screen = memory = bitmap = previous = None
    try:
        rect = w.RECT()
        if not user.GetWindowRect(hwnd, ctypes.byref(rect)):
            return QImage()
        pw, ph = rect.right-rect.left, rect.bottom-rect.top
        if not (0 < pw <= 8192 and 0 < ph <= 8192 and pw*ph <= 8_000_000):
            return QImage()
        if cancelled is not None and cancelled.is_set():
            return QImage()
        screen = user.GetDC(None)
        memory = gdi.CreateCompatibleDC(screen) if screen else None
        bitmap = gdi.CreateCompatibleBitmap(screen, pw, ph) if memory else None
        if not bitmap:
            return QImage()
        previous = gdi.SelectObject(memory, bitmap)
        if not previous or previous == ctypes.c_void_p(-1).value:
            previous = None
            return QImage()
        if not gdi.BitBlt(memory,0,0,pw,ph,screen,rect.left,rect.top,0x40CC0020):  # SRCCOPY | CAPTUREBLT
            return QImage()
        if cancelled is not None and cancelled.is_set():
            return QImage()
        gdi.SelectObject(memory, previous)
        previous = None
        header = Header(ctypes.sizeof(Header),pw,-ph,1,32,0,0,0,0,0,0)
        data = ctypes.create_string_buffer(pw*ph*4)
        if gdi.GetDIBits(memory,bitmap,0,ph,data,ctypes.byref(header),0) != ph:
            return QImage()
        if cancelled is not None and cancelled.is_set():
            return QImage()
        image = QImage(data.raw,pw,ph,pw*4,QImage.Format.Format_RGB32).copy()
        size = QSize(width,height)
        if max(width,height)>640:
            size.scale(QSize(640,640),Qt.AspectRatioMode.KeepAspectRatio)
        return image.scaled(size,Qt.AspectRatioMode.IgnoreAspectRatio,Qt.TransformationMode.SmoothTransformation)
    finally:
        if previous: gdi.SelectObject(memory,previous)
        if bitmap: gdi.DeleteObject(bitmap)
        if memory: gdi.DeleteDC(memory)
        if screen: user.ReleaseDC(None,screen)
        if old_dpi: user.SetThreadDpiAwarenessContext(old_dpi)
