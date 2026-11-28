import dataclasses
import gc
import threading
import weakref

import pytest
from PyQt6.QtCore import QCoreApplication, QEvent, Qt
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox, QProgressDialog, QWidget

import software_guard as guard
import software_guard_integration as integration
from test_software_guard import FakeNative, policy, sample
from test_software_guard_integration import sample as pin_sample


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def make_integration(app):
    from types import SimpleNamespace
    panel = QWidget()
    panel.settings_panel = panel
    panel.theme_name = 'light'
    panel.save_settings = lambda: None
    panel.lifecycle = SimpleNamespace(is_exiting=lambda: False, _quit_dialog_showing=False,
        register_teaching_window=lambda dialog: None, unregister_tool_window=lambda dialog: None)
    return integration.SoftwareGuardIntegration(panel), panel


@pytest.mark.parametrize('target,name,exe', [
    ('seewo_light_whiteboard', 'EasiNote', 'EasiNote.exe'),
    ('hite_annotation', '鸿合其他软件', 'HiteAnnotation.exe'),
    ('amdox_booth', 'AMDox Whiteboard', 'AMDox.Booth.exe'),
    ('seewo_ppt', 'seewo unrelated', 'PPTService.exe'),
])
def test_product_substrings_never_enroll_wrong_product(target, name, exe):
    product = guard.ProductIdentity(name, 'Vendor', '5.2.1', exe, 'a' * 64)
    with pytest.raises(ValueError):
        integration.identity_from_selected_file(target, 'C:\\Teaching\\' + exe, product)


def test_persisted_ambiguous_light_pin_is_rejected():
    rule = pin_sample(target_id='seewo_light_whiteboard')
    assert integration.decode_identities(integration.encode_identities((rule,))) == ()


@pytest.mark.parametrize('name', ['HiteCamera Video Presenter', '鸿合视频展台 V2', 'Hite Camera 3'])
def test_hitecamera_permanent_exclusion_applies_to_direct_policy(name):
    rule = dataclasses.replace(policy().trusted_identities[0], product_name=name)
    item = sample(product=dataclasses.replace(sample().product, product_name=name))
    assert guard.GuardPolicy(policy().principal, (rule,)).decide(item).reason == 'excluded_hite_camera'


def test_unopened_missing_pid_is_not_verified_exit():
    native = FakeNative(sample())
    native.open_error = guard.NativeProcessError(87)
    result = guard.WindowsProcessAdapter(native=native, allow_termination=True).terminate_verified(sample(), policy())
    assert not result.exited
    assert not any(call[0] == 'terminate' for call in native.calls if isinstance(call, tuple))


def test_replacing_trust_invalidates_inflight_authorization():
    from test_software_guard import engine
    e, native = engine()
    e.set_settings(guard.GuardSettings(enabled={'seewo_whiteboard5'}))
    native.on_identity = lambda: e.set_trusted_identities(())
    e.poll_once()
    assert ('terminate', 120) not in native.calls


def test_direct_enable_does_not_inspect_an_executable_or_show_a_dialog(app, monkeypatch):
    obj, panel = make_integration(app)
    def unexpected(*args, **kwargs):
        pytest.fail("Process switches must not enroll an executable")
    monkeypatch.setattr(integration, "inspect_selected_executable", unexpected)
    monkeypatch.setattr(QDialog, "exec", unexpected)
    try:
        assert obj.confirm_enable(guard.TARGET_BY_ID["seewo_whiteboard5"])
        assert obj.identities == ()
        assert obj.controller.engine.match_process_names
        assert obj.controller.engine.adapter.match_process_names
    finally:
        obj.shutdown()
        panel.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_controller_has_no_worker_qobject_reference_cycle(app):
    obj = guard.GuardController()
    worker = obj.worker
    ref = weakref.ref(obj)
    del obj
    gc.collect()
    assert ref() is None
    assert worker._stop.is_set()


def test_lifecycle_block_immediately_invalidates_guard(app):
    obj, panel = make_integration(app)
    obj.controller.set_settings(guard.GuardSettings(enabled={'seewo_whiteboard5'}))
    generation = obj.controller.engine.generation
    try:
        obj.set_blocked('saving', True)
        assert not obj.controller.engine.accepts(generation)
        obj._sync_blocked()  # periodic host sync must not erase explicit reasons
        assert not obj.controller.engine.accepts(obj.controller.engine.generation)
        obj.set_blocked('saving', False)
        assert obj.controller.engine.accepts(obj.controller.engine.generation)
    finally:
        panel.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_existing_enabled_settings_do_not_require_a_file_pin(app, monkeypatch):
    obj, panel = make_integration(app)
    monkeypatch.setattr(obj.controller, "start", lambda: None)
    try:
        obj.load({"software_guard": {"enabled": {"seewo_camera": True}}})
        assert obj._started
        assert obj.controller.engine.settings.enabled == {"seewo_camera"}
        assert obj.controller.engine.trusted_identities == ()
    finally:
        obj.shutdown()
        panel.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_legacy_installation_pin_is_discarded_without_changing_enabled_processes(app, monkeypatch):
    obj, panel = make_integration(app)
    monkeypatch.setattr(obj.controller, "start", lambda: None)
    try:
        obj.load({"software_guard": {"enabled": {"seewo_whiteboard5": True}},
                  "software_guard_identities": integration.encode_identities((pin_sample(),))})
        assert obj.identities == ()
        assert obj.controller.engine.trusted_identities == ()
        assert obj.value["enabled"]["seewo_whiteboard5"]
        assert obj.export_identities()["identities"] == []
    finally:
        obj.shutdown()
        panel.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_process_controls_use_host_surface_and_button_colors(app):
    obj, panel = make_integration(app)
    panel.theme = {"frame": "#202c30", "panel": "#aabbcc", "button": "#38454a",
                   "text": "#ffffff", "hint": "#bbc5cb", "button_hover": "#526069", "accent": "#42ced0"}
    try:
        theme = obj._widget_theme()
        assert theme["panel"] == panel.theme["frame"]
        assert theme["card"] == panel.theme["button"]
        assert theme["accent"] == panel.theme["accent"]
    finally:
        obj.shutdown()
        panel.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_password_gate_denial_prevents_all_restoration():
    from test_software_guard_integration import host
    panel, calls = host()
    assert not integration.restore_after_guard(panel, guard.TARGET_BY_ID['seewo_whiteboard5'],
        guard.Outcome(guard.OutcomeStatus.SUCCESS), 'whiteboard', authorize_mode=lambda *a: False)
    assert calls == []


def test_gate_reentrancy_rechecks_host_state():
    from test_software_guard_integration import host
    panel, calls = host()
    def gate(*a):
        panel._teaching_suspended = True
        return True
    assert not integration.restore_after_guard(panel, guard.TARGET_BY_ID['seewo_whiteboard5'],
        guard.Outcome(guard.OutcomeStatus.SUCCESS), 'whiteboard', authorize_mode=gate)
    assert calls == []


def test_repeated_parent_destruction_with_inflight_mock_worker():
    # Isolate native access violations so a failed lifecycle regression is reported,
    # not mistaken for an interrupted entire test run. Only FakeNative is used.
    import os
    import subprocess
    import sys
    from pathlib import Path
    script = r"""
import gc,sys,threading,weakref
sys.path.insert(0, 'tests')
from PyQt6.QtCore import QCoreApplication, QEvent
from PyQt6.QtWidgets import QApplication
from test_software_guard_review import make_integration
from test_software_guard import FakeNative, sample, policy
from software_guard import GuardSettings, WindowsProcessAdapter
app=QApplication([])
for i in range(40):
    obj,panel=make_integration(app)
    worker=obj.controller.worker
    engine=worker.engine
    native=FakeNative(sample())
    entered,released=threading.Event(),threading.Event()
    def query():
        entered.set()
        assert released.wait(2)
    native.on_identity=query
    native.identity_by_name=native.identity
    native.iter_candidate_pids=lambda names:(120,)
    engine.adapter=WindowsProcessAdapter(native=native, allow_termination=True, match_process_names=True)
    engine.set_trusted_identities(policy().trusted_identities)
    engine.set_settings(GuardSettings(enabled={'seewo_whiteboard5'}))
    obj.value=GuardSettings(enabled={'seewo_whiteboard5'}).to_value()
    obj._start_if_needed()
    assert entered.wait(1)
    refs=[weakref.ref(obj),weakref.ref(obj.controller),weakref.ref(panel)]
    panel.deleteLater()
    QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
    released.set()
    assert worker.join(1)
    assert ('terminate',120) not in native.calls
    del obj,panel
    app.processEvents()
    gc.collect()
    assert all(ref() is None for ref in refs), (i,[ref() for ref in refs])
print('40 teardown cycles passed')
"""
    result = subprocess.run([sys.executable, '-X', 'faulthandler', '-c', script],
        cwd=str(Path(__file__).resolve().parents[1]),
        env={**os.environ, 'QT_QPA_PLATFORM': 'offscreen'}, text=True, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert '40 teardown cycles passed' in result.stdout
