# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only discovery and explicitly bound PowerPoint commands on one STA.

Importing this module neither starts Office nor touches a running presentation.
Only immutable snapshots/commands/PNG bytes leave the COM thread.
"""
from __future__ import annotations

import importlib
import os
import queue
import re
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal
from ppt_document import SourceIdentity, slide_id
from ppt_session import PptCommand, PptCommandResult, PresentationInfo, ShowTarget

MAX_PREVIEW_BYTES = 8 * 1024 * 1024


def _window_pid(hwnd):
    if os.name != "nt":
        raise RuntimeError("ppt_platform_unavailable")
    import ctypes
    from ctypes import wintypes
    pid = wintypes.DWORD()
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    if not user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) or pid.value <= 4:
        raise RuntimeError("ppt_window_unavailable")
    return pid.value


def _interface_address(unknown):
    # Native pywin32 prints '<PyIUnknown at WRAPPER with obj at INTERFACE>'.
    # Use the canonical interface address, never the changing wrapper address.
    # Accept the older interface spelling too, failing closed on unknown forms.
    match = re.search(r"\b(?:with obj|interface) at (0x[0-9a-fA-F]+)\b", repr(unknown))
    if not match:
        raise RuntimeError("ppt_com_identity_unavailable")
    return match.group(1)


def _com_identity(obj):
    pythoncom = importlib.import_module("pythoncom")
    return _interface_address(obj._oleobj_.QueryInterface(pythoncom.IID_IUnknown))


def _window_handle(obj):
    """Read PowerPoint's restricted HWND getter on the owning COM apartment.

    Office declares HWND in its dual interface but may reject IDispatch.Invoke
    for this restricted property. Resolve and validate the native getter from
    the object's own type library; never guess a window from its title/focus.
    """
    try:
        value = obj.HWND
    except Exception:
        value = None
    if type(value) is int:
        if not value:
            raise RuntimeError("ppt_window_unavailable")
        return value & 0xFFFFFFFF if value < 0 else value
    if os.name != "nt":
        raise RuntimeError("ppt_platform_unavailable")
    import ctypes
    pythoncom = importlib.import_module("pythoncom")
    type_info = obj._oleobj_.GetTypeInfo()
    if type_info.GetTypeAttr().typekind == 4:  # TKIND_DISPATCH -> native dual interface
        if not type_info.GetTypeAttr().wTypeFlags & 0x40:  # TYPEFLAG_FDUAL
            raise RuntimeError("ppt_window_interface_unavailable")
        type_info = type_info.GetRefTypeInfo(type_info.GetRefTypeOfImplType(-1))
    attr = type_info.GetTypeAttr()
    if attr.typekind != 3 or not 0 < attr.cFuncs <= 1024:  # TKIND_INTERFACE
        raise RuntimeError("ppt_window_interface_unavailable")
    getter = None
    for index in range(attr.cFuncs):
        candidate = type_info.GetFuncDesc(index)
        if candidate.invkind == 2 and type_info.GetNames(candidate.memid)[0] == "HWND":
            getter = candidate
            break
    pointer_size = ctypes.sizeof(ctypes.c_void_p)
    # Only HRESULT __stdcall get_HWND([out, retval] LONG*) is supported.
    # Reject a changed signature or out-of-range slot before dereferencing it.
    if (getter is None or getter.funckind != 1 or getter.callconv != 4
            or getter.rettype[0] != 25 or getter.args != (((26, 3), 10, None),)
            or getter.oVft % pointer_size
            or not 7 * pointer_size <= getter.oVft <= attr.cbSizeVft - pointer_size):
        raise RuntimeError("ppt_window_interface_unavailable")
    interface = obj._oleobj_.QueryInterface(attr.iid, pythoncom.IID_IUnknown)
    address = int(_interface_address(interface), 16)
    vtable = ctypes.cast(address, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    function = vtable[getter.oVft // pointer_size]
    if not function:
        raise RuntimeError("ppt_window_interface_unavailable")
    call = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_long))(function)
    handle = ctypes.c_long()
    status = call(address, ctypes.byref(handle))
    # The QueryInterface reference above keeps the native pointer alive until
    # after the call. The returned LONG carries an unsigned 32-bit HWND value.
    if status < 0 or not handle.value:
        raise RuntimeError("ppt_window_unavailable")
    return handle.value & 0xFFFFFFFF


def running_powerpoint_applications():
    """Bind only existing Office objects; never Dispatch a ProgID/create Office."""
    if os.name != "nt":
        return ()
    pythoncom = importlib.import_module("pythoncom")
    client = importlib.import_module("win32com.client")
    found = {}
    try:
        application = client.GetActiveObject("PowerPoint.Application")
        found[_com_identity(application)] = application
    except pythoncom.com_error:
        pass
    rot = pythoncom.GetRunningObjectTable()
    context = pythoncom.CreateBindCtx(0)
    for index, moniker in enumerate(rot.EnumRunning()):
        if index >= 1024:
            break
        try:
            name = moniker.GetDisplayName(context, None)
            if not re.search(r"\.(ppt[xm]?|pps[xm]?|pot[xm]?)$", name, re.I):
                continue
            document = client.Dispatch(rot.GetObject(moniker))
            application = document.Application
            if str(application.Name) != "Microsoft PowerPoint":
                continue
            found[_com_identity(application)] = application
        except (pythoncom.com_error, AttributeError, RuntimeError):
            continue
    return tuple(found.values())


@dataclass(frozen=True)
class PptPreviewRequest:
    request_id: str
    target: ShowTarget
    slide_id: int
    size: tuple[int, int] = (260, 170)

    def __post_init__(self):
        if not isinstance(self.request_id, str) or not re.fullmatch(r"[a-f0-9]{32}", self.request_id):
            raise ValueError("preview_request_id_required")
        if not isinstance(self.target, ShowTarget):
            raise ValueError("typed_ppt_target_required")
        slide_id(self.slide_id)
        if (not isinstance(self.size, tuple) or len(self.size) != 2
                or any(type(v) is not int or not 16 <= v <= 2048 for v in self.size)):
            raise ValueError("bounded_preview_size_required")


@dataclass(frozen=True)
class PptPreviewResult:
    request_id: str
    target: ShowTarget
    slide_id: int
    png: bytes = b""
    error_code: str = ""


class PowerPointComBackend:
    def __init__(self, applications=running_powerpoint_applications, *, window_pid=_window_pid,
                 source_identity=SourceIdentity.from_file, object_identity=_com_identity,
                 event_connector=None):
        self._applications = applications
        self._window_pid, self._source_identity = window_pid, source_identity
        self._object_identity, self._event_connector = object_identity, event_connector
        self._thread = threading.get_ident()
        self._tokens, self._bindings, self._infos = {}, {}, {}
        self._sources, self._events = {}, {}
        self._live_applications = {}
        self.events_supported = False

    def _check_thread(self):
        if threading.get_ident() != self._thread:
            raise RuntimeError("ppt_com_wrong_thread")

    def _source(self, document):
        if not str(document.Path):
            return None
        path = str(document.FullName)
        try:
            stat = Path(path).stat()
            stamp = (stat.st_size, stat.st_mtime_ns)
        except OSError:
            stamp = None
        cached = self._sources.get(path)
        if cached is not None and cached[0] == stamp:
            return cached[1]
        try:
            identity = self._source_identity(path)
        except (OSError, ValueError):
            return None  # inaccessible/unsaved sources stay strictly per-open
        self._sources[path] = (stamp, identity)
        return identity

    def poll(self):
        self._check_thread()
        tokens, bindings, infos, events, applications = {}, {}, {}, {}, {}
        for application in self._applications():
            app_key = self._object_identity(application)
            # IUnknown addresses identify live COM interfaces. Keep the proxy
            # alive across polls; releasing it permits a new address for the
            # same running Office instance on the next GetActiveObject call.
            applications[app_key] = application
            app_pid = self._window_pid(_window_handle(application))
            if self._event_connector is not None:
                if app_key not in self._events:
                    try:
                        self._events[app_key] = self._event_connector(application, lambda *args: None)
                    except Exception:
                        self._events[app_key] = None
                events[app_key] = self._events[app_key]
            shows = {}
            show_windows = application.SlideShowWindows
            for ordinal in range(1, min(int(show_windows.Count), 100) + 1):
                show = show_windows.Item(ordinal)
                document = show.Presentation
                shows[self._object_identity(document)] = (show, document)
            documents = application.Presentations
            for ordinal in range(1, min(int(documents.Count), 100) + 1):
                document = documents.Item(ordinal)
                identity = self._object_identity(document)
                key = (app_key, identity)
                token = self._tokens.get(key) or uuid.uuid4().hex
                slides = document.Slides
                count = int(slides.Count)
                if count > 10000:
                    continue
                ids = tuple(int(slides.Item(i).SlideID) for i in range(1, count + 1))
                match = shows.get(identity)
                show = match[0] if match is not None else None
                hwnd = _window_handle(show) if show is not None else None
                view = show.View if show is not None else None
                current = int(view.Slide.SlideID) if view is not None else None
                click_index, click_count = self._click_progress(view, current)
                if hwnd is not None and self._window_pid(hwnd) != app_pid:
                    continue
                setup = document.PageSetup
                size = (max(1, round(float(setup.SlideWidth))), max(1, round(float(setup.SlideHeight))))
                info = PresentationInfo(token, app_key, app_pid, ids, self._source(document),
                                        current, hwnd, size, click_index, click_count)
                tokens[key], bindings[token], infos[token] = token, (document, show), info
        self._tokens, self._bindings, self._infos, self._events = tokens, bindings, infos, events
        self._live_applications = applications
        self.events_supported = bool(events) and all(value is not None for value in events.values())
        return tuple(infos.values())

    @staticmethod
    def _click_progress(view, current):
        if view is None:
            return None, None
        try:
            index, count = view.GetClickIndex(), view.GetClickCount()
            # An optional/busy Office member must never detach the annotation
            # session. Reject a mixed-slide sample if a transition raced us.
            if (type(index) is int and type(count) is int and count >= 0
                    and -2 <= index <= count and int(view.Slide.SlideID) == current):
                return index, count
        except Exception:
            pass
        return None, None

    def _bound(self, target):
        self.poll()  # revalidate the actual document/window; no active-document fallback
        info = self._infos.get(target.instance_key)
        if info is None or info.show_hwnd is None or info.target != target:
            return None
        return info, *self._bindings[target.instance_key]

    def execute(self, command):
        self._check_thread()
        if not isinstance(command, PptCommand):
            raise ValueError("typed_ppt_command_required")
        try:
            binding = self._bound(command.target)
            if binding is None or binding[0].current_slide_id != command.expected_slide_id:
                return PptCommandResult(command.request_id, "stale", "ppt_target_stale")
            info, document, show = binding
            view = show.View
            if int(view.Slide.SlideID) != command.expected_slide_id:
                return PptCommandResult(command.request_id, "stale", "ppt_slide_stale")
            if command.operation in ("next", "previous"):
                # A toolbar click can put Office into ppSlideShowPaused (2).
                # Next then advances builds but silently stalls at the page edge.
                try:
                    paused_by_focus = view.State == 2 and show.Active == 0
                except Exception:
                    paused_by_focus = False  # optional on older Office bridges
                if paused_by_focus:
                    show.Activate()
                    if (_window_handle(show) != info.show_hwnd
                            or int(view.Slide.SlideID) != command.expected_slide_id):
                        return PptCommandResult(command.request_id, "stale", "ppt_target_stale")
            if command.operation == "next":
                view.Next()
            elif command.operation == "previous":
                view.Previous()
            elif command.operation == "jump":
                if command.destination_slide_id not in info.slide_ids:
                    return PptCommandResult(command.request_id, "stale", "ppt_slide_unavailable")
                slide = document.Slides.FindBySlideID(command.destination_slide_id)
                view.GotoSlide(int(slide.SlideIndex), False)
            else:
                view.Exit()  # never Presentation.Close or Application.Quit
            return PptCommandResult(command.request_id, "accepted")
        except Exception:
            return PptCommandResult(command.request_id, "unavailable", "ppt_command_unavailable")

    def export_preview(self, request):
        self._check_thread()
        if not isinstance(request, PptPreviewRequest):
            raise ValueError("typed_ppt_preview_required")
        def result(png=b"", error=""):
            return PptPreviewResult(request.request_id, request.target, request.slide_id, png, error)
        try:
            binding = self._bound(request.target)
            if binding is None or request.slide_id not in binding[0].slide_ids:
                return result(error="ppt_target_stale")
            document = binding[1]
            with tempfile.TemporaryDirectory(prefix="myscreendraw-ppt-preview-") as temporary:
                path = Path(temporary) / "slide.png"
                document.Slides.FindBySlideID(request.slide_id).Export(str(path), "PNG", *request.size)
                if path.stat().st_size > MAX_PREVIEW_BYTES:
                    return result(error="ppt_preview_too_large")
                return result(path.read_bytes())
        except Exception:
            return result(error="ppt_preview_unavailable")

    def close(self):
        self._check_thread()
        self._tokens.clear(); self._bindings.clear(); self._infos.clear()
        self._sources.clear(); self._events.clear()
        self._live_applications.clear()


class PptComWorker(QObject):
    snapshot_ready = pyqtSignal(object)
    command_finished = pyqtSignal(object)
    preview_ready = pyqtSignal(object)
    connection_error = pyqtSignal(str)

    def __init__(self, backend_factory=PowerPointComBackend, *, apartment_loader=None,
                 poll_interval=0.25, parent=None):
        super().__init__(parent)
        self._factory = backend_factory
        self._apartment_loader = apartment_loader or (lambda: importlib.import_module("pythoncom"))
        self._interval = max(0.02, float(poll_interval))
        self._queue = queue.Queue(maxsize=64)
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def start(self):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="PowerPoint-STA", daemon=True)
            self._thread.start()

    def _enqueue(self, request):
        with self._lock:
            running = self._thread is not None and self._thread.is_alive() and not self._stop.is_set()
            if running:
                try:
                    self._queue.put_nowait(request)
                    return
                except queue.Full:
                    pass
        if isinstance(request, PptCommand):
            self.command_finished.emit(PptCommandResult(request.request_id,
                                       "busy" if running else "cancelled", "ppt_worker_unavailable"))
        else:
            self.preview_ready.emit(PptPreviewResult(request.request_id, request.target,
                                     request.slide_id, error_code="ppt_worker_unavailable"))

    def submit(self, command):
        if not isinstance(command, PptCommand):
            raise ValueError("typed_ppt_command_required")
        self._enqueue(command)

    def request_preview(self, request):
        if not isinstance(request, PptPreviewRequest):
            raise ValueError("typed_ppt_preview_required")
        self._enqueue(request)

    def _run(self):
        apartment, backend, initialized = None, None, False
        try:
            apartment = self._apartment_loader()
            apartment.CoInitializeEx(apartment.COINIT_APARTMENTTHREADED)
            initialized = True
            backend = self._factory()
            previous, deadline = None, 0.0
            while not self._stop.is_set():
                apartment.PumpWaitingMessages()
                if time.monotonic() >= deadline:
                    try:
                        snapshot = tuple(backend.poll())
                        if snapshot != previous:
                            self.snapshot_ready.emit(snapshot)
                            previous = snapshot
                    except Exception:
                        previous = None  # the host detached; even the same show must be reannounced
                        self.connection_error.emit("ppt_poll_unavailable")
                    deadline = time.monotonic() + self._interval
                try:
                    request = self._queue.get(timeout=min(self._interval, 0.05))
                except queue.Empty:
                    continue
                if request is None:
                    continue
                if self._stop.is_set():
                    if isinstance(request, PptCommand):
                        self.command_finished.emit(PptCommandResult(request.request_id, "cancelled"))
                    continue
                if isinstance(request, PptCommand):
                    self.command_finished.emit(backend.execute(request))
                else:
                    self.preview_ready.emit(backend.export_preview(request))
        except Exception:
            self.connection_error.emit("ppt_worker_unavailable")
        finally:
            if backend is not None:
                backend.close()
            if initialized:
                apartment.CoUninitialize()
            while True:
                try:
                    request = self._queue.get_nowait()
                except queue.Empty:
                    break
                if isinstance(request, PptCommand):
                    self.command_finished.emit(PptCommandResult(request.request_id, "cancelled"))

    def stop(self, *, timeout=1.0):
        self._stop.set()
        try:
            self._queue.put_nowait(None)
        except queue.Full:
            pass
        thread = self._thread
        if thread is None:
            return True
        thread.join(max(0.0, timeout))
        return not thread.is_alive()
