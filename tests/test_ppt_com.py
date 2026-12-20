# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic COM contracts and STA-worker unit tests, NOT Office acceptance."""
import importlib
import importlib.util
import threading
import uuid
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import Qt
from ppt_document import SourceIdentity
from ppt_session import PptCommand, PptCommandResult


def ppt():
    assert importlib.util.find_spec("ppt_com"), "PPT COM adapter is not implemented"
    return importlib.import_module("ppt_com")


class Collection:
    def __init__(self, items):
        self.items = items
    @property
    def Count(self):
        return len(self.items)
    def Item(self, ordinal):
        return self.items[ordinal - 1]


class Slide:
    def __init__(self, document, value):
        self.document, self.SlideID = document, value
    @property
    def SlideIndex(self):
        return self.document.ids.index(self.SlideID) + 1
    def Export(self, path, kind, width, height):
        assert kind == "PNG"
        from pathlib import Path
        self.document.exports.append((self.SlideID, width, height))
        Path(path).write_bytes(b"synthetic-png")


class Slides:
    def __init__(self, document):
        self.document = document
    @property
    def Count(self):
        return len(self.document.ids)
    def Item(self, ordinal):
        return Slide(self.document, self.document.ids[ordinal - 1])
    def FindBySlideID(self, value):
        if value not in self.document.ids:
            raise ValueError("synthetic deleted slide")
        return Slide(self.document, value)


class View:
    def __init__(self, document):
        self.document = document
    @property
    def Slide(self):
        return Slide(self.document, self.document.current)
    def GetClickIndex(self):
        return self.document.click_index
    def GetClickCount(self):
        return self.document.click_count
    def Next(self):
        self.document.calls.append("next")
        if not self.document.animation_only:
            index = min(len(self.document.ids) - 1, self.document.ids.index(self.document.current) + 1)
            self.document.current = self.document.ids[index]
    def Previous(self):
        self.document.calls.append("previous")
        index = max(0, self.document.ids.index(self.document.current) - 1)
        self.document.current = self.document.ids[index]
    def GotoSlide(self, ordinal, reset):
        self.document.calls.append(("jump", ordinal, reset))
        self.document.current = self.document.ids[ordinal - 1]
    def Exit(self):
        self.document.calls.append("end")
        self.document.show = None


class Document:
    def __init__(self, key="one", hwnd=5001):
        self._ppt_test_identity = "document:" + key
        self.ids, self.current = [301, 901], 301
        self.Slides = Slides(self)
        self.calls, self.exports = [], []
        self.animation_only = False
        self.click_index, self.click_count = 0, 0
        self.FullName, self.Path = "D:/synthetic/" + key + ".pptx", "D:/synthetic"
        self.PageSetup = SimpleNamespace(SlideWidth=960, SlideHeight=540)
        self.show = SimpleNamespace(HWND=hwnd, Presentation=self, View=View(self))
    def Close(self):
        raise AssertionError("Never close a presentation")


class Application:
    Name = "Microsoft PowerPoint"
    def __init__(self, documents, *, key="app", hwnd=1001):
        self._ppt_test_identity = key
        self.HWND = hwnd
        self.documents = documents
    @property
    def Presentations(self):
        return Collection(self.documents)
    @property
    def SlideShowWindows(self):
        return Collection([doc.show for doc in self.documents if doc.show is not None])
    def Quit(self):
        raise AssertionError("Never quit Office")


def backend(applications=None, **kwargs):
    document = Document()
    apps = [Application([document])] if applications is None else applications
    instance = ppt().PowerPointComBackend(lambda: apps,
        window_pid=lambda hwnd: 501 if hwnd in (2001, 6001) else 500,
        object_identity=lambda obj: obj._ppt_test_identity,
        source_identity=lambda path: SourceIdentity(path, "a" * 64), **kwargs)
    return instance, document, apps


def command(info, operation="next", destination=None):
    return PptCommand(uuid.uuid4().hex, operation, info.target, info.current_slide_id, destination)


@pytest.mark.parametrize("index,count,expected", [(0, 4, 0.), (1, 4, .25), (4, 4, 1.),
    (-1, 4, 0.), (-2, 4, 1.), (0, 0, 1.), (-1, 0, 0.), (-2, 0, 1.)])
def test_poll_reads_native_animation_steps_without_navigating(index, count, expected):
    adapter, document, _ = backend()
    document.click_index, document.click_count = index, count
    first = adapter.poll()[0]
    assert (first.click_index, first.click_count) == (index, count)
    assert first.animation_progress == expected
    document.click_index = 0
    second = adapter.poll()[0]
    assert second.current_slide_id == first.current_slide_id
    assert second.click_index == 0 and not document.calls


@pytest.mark.parametrize("failure", ["missing", "busy", "invalid", "slide_changed"])
def test_optional_progress_failure_does_not_disconnect_the_show(failure):
    adapter, document, _ = backend()
    view = document.show.View
    def broken():
        raise RuntimeError("synthetic COM busy")
    if failure == "missing":
        view.GetClickIndex = None
    elif failure == "busy":
        view.GetClickCount = broken
    elif failure == "invalid":
        document.click_index, document.click_count = 7, 3
    else:
        def changed():
            document.current = 901
            return 3
        view.GetClickCount = changed
    snapshot = adapter.poll()[0]
    assert snapshot.show_hwnd == 5001
    assert snapshot.click_index is None and snapshot.click_count is None
    assert snapshot.animation_progress is None and not document.calls


def test_identity_uses_native_pyiunknown_address_without_starting_office():
    import os
    from types import SimpleNamespace
    if os.name != "nt":
        pytest.skip("Native pywin32 interface identity is Windows-only")
    import pythoncom
    import ppt_com
    pythoncom.CoInitialize()
    try:
        # A local binding context implements IUnknown and uses the same native
        # wrapper as Office. Creating it opens no application or document.
        context = pythoncom.CreateBindCtx(0)
        wrapper = SimpleNamespace(_oleobj_=context)
        identity = ppt_com._com_identity(wrapper)
        assert identity.startswith("0x") and int(identity, 16) > 0
        assert identity == ppt_com._com_identity(wrapper)
        other = pythoncom.CreateBindCtx(0)
        assert identity != ppt_com._com_identity(SimpleNamespace(_oleobj_=other))
        del wrapper, context, other
    finally:
        pythoncom.CoUninitialize()


@pytest.mark.parametrize("native_repr,expected", [
    ("<PyIUnknown at 0x1111 with obj at 0x2233>", "0x2233"),
    ("<PyIUnknown at 0x9999 with interface at 0x2233>", "0x2233"),
    ("<PyIUnknown at 0x1111>", None),
])
def test_com_identity_never_uses_the_python_wrapper_address(monkeypatch, native_repr, expected):
    class Unknown:
        def __repr__(self):
            return native_repr
    module = ppt()
    monkeypatch.setattr(module.importlib, "import_module", lambda name: SimpleNamespace(IID_IUnknown="unknown"))
    wrapper = SimpleNamespace(_oleobj_=SimpleNamespace(QueryInterface=lambda iid: Unknown()))
    if expected is None:
        with pytest.raises(RuntimeError, match="ppt_com_identity_unavailable"):
            module._com_identity(wrapper)
    else:
        assert module._com_identity(wrapper) == expected


def restricted_window(handle, *, status=0, invalid=None):
    """A local native COM getter with PowerPoint's restricted HWND signature.

    No Office instance or OS window is created. The local vtable keeps the
    production ctypes call under test instead of mocking away the ABI boundary.
    """
    import ctypes
    import os
    if os.name != "nt":
        pytest.skip("Windows COM ABI")
    calls = []
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_long))
    def get_handle(this, output):
        calls.append(this)
        output[0] = ctypes.c_long(handle).value
        return status
    callback = callback_type(get_handle)
    pointer_size = ctypes.sizeof(ctypes.c_void_p)
    vtable = (ctypes.c_void_p * 8)()
    vtable[7] = ctypes.cast(callback, ctypes.c_void_p).value
    class Interface(ctypes.Structure):
        _fields_ = [("vtable", ctypes.POINTER(ctypes.c_void_p))]
    native = Interface(vtable)
    address = ctypes.addressof(native)
    class Unknown:
        def __repr__(self):
            return f"<PyIUnknown at 0x1234 with obj at {address:#x}>"
    getter = SimpleNamespace(memid=2031, funckind=1, invkind=2, callconv=4,
        oVft=7 * pointer_size, rettype=(25, 0, None), args=(((26, 3), 10, None),))
    if invalid == "signature":
        getter.args = ()
    elif invalid == "offset":
        getter.oVft = 1000 * pointer_size
    attr = SimpleNamespace(typekind=3, cFuncs=1, cbSizeVft=8 * pointer_size,
                           iid="synthetic-interface", wTypeFlags=0)
    native_type = SimpleNamespace(GetTypeAttr=lambda: attr, GetFuncDesc=lambda index: getter,
                                GetNames=lambda member: ("HWND",))
    dispatch_type = SimpleNamespace(GetTypeAttr=lambda: SimpleNamespace(typekind=4, wTypeFlags=64),
        GetRefTypeOfImplType=lambda index: 0, GetRefTypeInfo=lambda ref: native_type)
    ole = SimpleNamespace(GetTypeInfo=lambda: dispatch_type, QueryInterface=lambda *args: Unknown())
    return SimpleNamespace(HWND=lambda: (_ for _ in ()).throw(AssertionError("restricted dispatch getter")),
        _oleobj_=ole, calls=calls, keepalive=(callback, vtable, native))


def test_poll_reads_restricted_application_and_show_hwnd_via_native_contract():
    app_window, show_window = restricted_window(1001), restricted_window(5001)
    document = Document()
    application = Application([document])
    application.HWND, application._oleobj_ = app_window.HWND, app_window._oleobj_
    document.show.HWND, document.show._oleobj_ = show_window.HWND, show_window._oleobj_
    com, _, _ = backend([application])
    observed = com.poll()
    assert len(observed) == 1 and observed[0].show_hwnd == 5001
    assert observed[0].process_id == 500 and observed[0].current_slide_id == 301
    assert len(app_window.calls) == len(show_window.calls) == 1


@pytest.mark.parametrize("invalid", ["signature", "offset"])
def test_restricted_hwnd_rejects_unexpected_native_contract_before_call(invalid):
    obj = restricted_window(5001, invalid=invalid)
    with pytest.raises(RuntimeError, match="ppt_window_interface_unavailable"):
        ppt()._window_handle(obj)
    assert not obj.calls


def test_restricted_hwnd_preserves_unsigned_window_bits_and_checks_hresult():
    obj = restricted_window(0x80000001)
    assert ppt()._window_handle(obj) == 0x80000001
    failed = restricted_window(5001, status=-2147467259)
    with pytest.raises(RuntimeError, match="ppt_window_unavailable"):
        ppt()._window_handle(failed)


def test_poll_retains_application_interface_until_close_or_disappearance():
    import weakref
    document = Document()
    live, created = [], []
    def applications():
        app = live[-1]() if live else None
        if app is None:
            app = Application([document], key=f"proxy:{len(created)}")
            live.append(weakref.ref(app))
            created.append(True)
        return [app]
    com = ppt().PowerPointComBackend(applications, window_pid=lambda hwnd: 500,
        object_identity=lambda obj: obj._ppt_test_identity, source_identity=lambda path: None)
    first = com.poll()
    assert first == com.poll() == com.poll()
    assert len(created) == 1
    com.close()
    assert live[-1]() is None, "COM references must be released on their worker thread"


def test_show_presentation_reference_survives_until_document_matching():
    import weakref
    original = Document()
    live, created = [], []
    class Proxy:
        pass
    def presentation():
        document = live[-1]() if live else None
        if document is None:
            document = Proxy()
            document.__dict__.update(original.__dict__)
            document._ppt_test_identity = f"proxy:{len(created)}"
            live.append(weakref.ref(document))
            created.append(True)
        return document
    class Show:
        HWND = 5001
        View = original.show.View
        @property
        def Presentation(self):
            return presentation()
    app = SimpleNamespace(_ppt_test_identity="app", HWND=1001,
        SlideShowWindows=Collection([Show()]),
        Presentations=SimpleNamespace(Count=1, Item=lambda index: presentation()))
    com, _, _ = backend([app])
    assert com.poll()[0].show_hwnd == 5001
    assert com.poll()[0].show_hwnd == 5001


def test_backend_constructor_does_not_activate_or_enumerate_office():
    calls = []
    ppt().PowerPointComBackend(lambda: calls.append("unexpected"))
    assert not calls


def test_poll_returns_pure_slide_ids_and_stable_instance_tokens():
    com, document, apps = backend()
    first, second = com.poll()[0], com.poll()[0]
    assert first == second and first.slide_ids == (301, 901)
    assert first.process_id == 500 and first.current_slide_id == 301
    assert first.source.sha256 == "a" * 64
    assert not document.calls


def test_multiple_applications_and_documents_do_not_collapse_into_active_presentation():
    a, b = Document(), Document("two", hwnd=6001)
    com, _, apps = backend([Application([a]), Application([b], key="other", hwnd=2001)])
    infos = com.poll()
    assert len(infos) == 2 and infos[0].instance_key != infos[1].instance_key
    assert com.execute(command(infos[1])).status == "accepted"
    assert a.calls == [] and b.calls == ["next"]


def test_close_and_reopen_of_same_com_identity_gets_a_new_open_token():
    com, document, apps = backend()
    first = com.poll()[0]
    apps[0].documents.clear()
    assert com.poll() == ()
    apps[0].documents.append(document)
    second = com.poll()[0]
    assert first.instance_key != second.instance_key


@pytest.mark.parametrize("operation", ["next", "previous"])
def test_paused_inactive_show_resumes_before_one_navigation(operation):
    com, document, _ = backend()
    show = document.show
    show.Active, show.View.State = 0, 2
    show.Activate = lambda: document.calls.append("activate")
    assert com.execute(command(com.poll()[0], operation)).status == "accepted"
    assert document.calls == ["activate", operation]


def test_activation_that_advances_slide_does_not_skip_another():
    com, document, _ = backend()
    show = document.show
    show.Active, show.View.State = 0, 2
    show.Activate = lambda: setattr(document, "current", 901)
    assert com.execute(command(com.poll()[0])).status == "stale"
    assert not document.calls


def test_next_animation_does_not_invent_a_new_slide_id():
    com, document, apps = backend()
    document.animation_only = True
    assert com.execute(command(com.poll()[0])).status == "accepted"
    assert com.poll()[0].current_slide_id == 301


def test_jump_resolves_slide_id_to_current_ordinal_after_reorder():
    com, document, apps = backend()
    document.ids = [901, 301]
    assert com.execute(command(com.poll()[0], "jump", 901)).status == "accepted"
    assert document.calls == [("jump", 1, False)]


def test_end_is_only_bound_view_exit_without_close_or_quit():
    com, document, apps = backend()
    assert com.execute(command(com.poll()[0], "end")).status == "accepted"
    assert document.calls == ["end"]
    assert com.poll()[0].show_hwnd is None
    assert apps[0].documents == [document]


def test_stale_slide_or_show_is_rejected_before_action():
    com, document, apps = backend()
    pending = command(com.poll()[0])
    document.current = 901
    assert com.execute(pending).status == "stale" and not document.calls
    document.current = 301
    document.show.HWND = 5002
    assert com.execute(pending).status == "stale" and not document.calls


def test_removed_target_never_falls_back_to_other_document():
    com, document, apps = backend()
    pending = command(com.poll()[0])
    other = Document("two", hwnd=6001)
    apps[0].documents[:] = [other]
    assert com.execute(pending).status == "stale"
    assert not document.calls and not other.calls


def test_com_objects_cannot_cross_threads():
    com, document, apps = backend()
    failures = []
    def wrong_thread():
        try:
            com.poll()
        except RuntimeError as error:
            failures.append(str(error))
    thread = threading.Thread(target=wrong_thread)
    thread.start(); thread.join(1)
    assert failures == ["ppt_com_wrong_thread"]


def test_preview_export_uses_bound_slide_and_its_own_temporary_file():
    com, document, apps = backend()
    info = com.poll()[0]
    req = ppt().PptPreviewRequest(uuid.uuid4().hex, info.target, 901, (260, 170))
    result = com.export_preview(req)
    assert result.png == b"synthetic-png" and result.error_code == ""
    assert result.slide_id == 901 and document.exports == [(901, 260, 170)]
    assert not document.calls


def test_preview_rejects_stale_binding_without_exporting():
    com, document, apps = backend()
    info = com.poll()[0]
    req = ppt().PptPreviewRequest(uuid.uuid4().hex, info.target, 901)
    document.show.HWND = 5002
    result = com.export_preview(req)
    assert result.error_code == "ppt_target_stale" and not result.png
    assert not document.exports


def test_event_subscription_failure_keeps_polling_fallback():
    calls = []
    def unavailable(app, handler):
        calls.append(app)
        raise RuntimeError("synthetic event unsupported")
    com, document, apps = backend(event_connector=unavailable)
    assert len(com.poll()) == 1
    assert not com.events_supported and calls == apps
    assert len(com.poll()) == 1 and calls == apps


class Apartment:
    COINIT_APARTMENTTHREADED = 2
    def __init__(self):
        self.calls = []
    def CoInitializeEx(self, value):
        self.calls.append(("initialize", threading.get_ident(), value))
    def PumpWaitingMessages(self):
        self.calls.append(("pump", threading.get_ident()))
    def CoUninitialize(self):
        self.calls.append(("uninitialize", threading.get_ident()))


class WorkerBackend:
    def __init__(self, calls, *, entered=None, release=None):
        self.calls, self.entered, self.release = calls, entered, release
    def poll(self):
        self.calls.append(("poll", threading.get_ident()))
        if self.entered:
            self.entered.set()
        if self.release:
            self.release.wait(2)
        return ()
    def execute(self, cmd):
        self.calls.append(("execute", threading.get_ident()))
        return PptCommandResult(cmd.request_id, "accepted")
    def close(self):
        self.calls.append(("close", threading.get_ident()))


def test_worker_initializes_pumps_and_releases_com_on_one_non_gui_thread():
    apartment, calls, ready = Apartment(), [], threading.Event()
    worker = ppt().PptComWorker(lambda: WorkerBackend(calls, entered=ready),
                              apartment_loader=lambda: apartment, poll_interval=0.02)
    assert not calls and not apartment.calls
    worker.start()
    assert ready.wait(1)
    assert worker.stop(timeout=1)
    identifiers = {call[1] for call in apartment.calls + calls}
    assert len(identifiers) == 1 and threading.get_ident() not in identifiers
    assert [c[0] for c in apartment.calls][0] == "initialize"
    assert [c[0] for c in apartment.calls][-1] == "uninitialize"
    assert any(c[0] == "pump" for c in apartment.calls)
    assert calls[-1][0] == "close"


def test_stop_timeout_does_not_claim_a_hung_com_thread_was_stopped():
    entered, release, calls, apartment = threading.Event(), threading.Event(), [], Apartment()
    worker = ppt().PptComWorker(lambda: WorkerBackend(calls, entered=entered, release=release),
                              apartment_loader=lambda: apartment)
    worker.start()
    assert entered.wait(1)
    assert worker.stop(timeout=0.01) is False
    release.set()
    assert worker.stop(timeout=1) is True


def test_worker_rejects_commands_when_not_started_without_touching_backend():
    calls, results = [], []
    worker = ppt().PptComWorker(lambda: calls.append("unexpected"))
    worker.command_finished.connect(results.append, type=Qt.ConnectionType.DirectConnection)
    com, document, apps = backend()
    pending = command(com.poll()[0])
    worker.submit(pending)
    assert not calls
    assert results[0].status == "cancelled" and results[0].request_id == pending.request_id


def test_poll_recovery_emits_an_unchanged_snapshot_after_a_connection_error():
    recovered, snapshots = threading.Event(), []
    class RecoveringBackend(WorkerBackend):
        def poll(self):
            self.calls.append(("poll", threading.get_ident()))
            if len(self.calls) == 2:
                raise RuntimeError("synthetic COM interruption")
            return ()
    worker = ppt().PptComWorker(lambda: RecoveringBackend([]),
                              apartment_loader=Apartment, poll_interval=0.02)
    def received(snapshot):
        snapshots.append(snapshot)
        if len(snapshots) == 2:
            recovered.set()
    worker.snapshot_ready.connect(received, type=Qt.ConnectionType.DirectConnection)
    worker.start()
    try:
        assert recovered.wait(1), "An identical snapshot was suppressed after COM recovery"
    finally:
        assert worker.stop(timeout=1)
    assert snapshots == [(), ()]


def test_worker_announces_native_animation_changes_even_when_slide_did_not_change():
    received, ready = [], threading.Event()
    def create_backend():
        adapter, document, _ = backend()
        original = adapter.poll
        def poll():
            document.click_count = 3
            document.click_index = min(len(received), 1)
            return original()
        adapter.poll = poll
        return adapter
    worker = ppt().PptComWorker(create_backend, apartment_loader=Apartment, poll_interval=.02)
    def on_snapshot(snapshot):
        received.append(snapshot[0])
        if len(received) >= 2:
            ready.set()
    worker.snapshot_ready.connect(on_snapshot, type=Qt.ConnectionType.DirectConnection)
    worker.start()
    try:
        assert ready.wait(1)
    finally:
        assert worker.stop(timeout=1)
    assert [value.click_index for value in received[:2]] == [0, 1]
    assert {value.current_slide_id for value in received} == {301}
