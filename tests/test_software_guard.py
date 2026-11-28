# SPDX-License-Identifier: GPL-3.0-or-later
"""Only synthetic identities and mock handles: never query or kill live processes."""
import dataclasses
import threading
from contextlib import contextmanager

import pytest


def guard():
    import software_guard
    return software_guard


def sample(**changes):
    g = guard()
    item = g.ProcessIdentity(
        pid=120, created_at=123456, image_path=r"C:\Teaching\EasiNote.exe",
        user_sid="S-1-5-21-111-222-333-1001", session_id=2,
        product=g.ProductIdentity("Fixture Note", "Fixture Vendor", "5.1.0",
                                  "EasiNote.exe", "a" * 64, "5.1.0"),
        parent_pid=100,
    )
    return dataclasses.replace(item, **changes)


def policy(target_id="seewo_whiteboard5", exe="EasiNote.exe", version="5.1.0", **kwargs):
    g = guard()
    principal = g.Principal(999, "S-1-5-21-111-222-333-1001", 2)
    rule = g.TrustedProductIdentity(target_id, exe, r"C:\Teaching",
                                    "Fixture Note", "Fixture Vendor", (version,), ("a" * 64,))
    return g.GuardPolicy(principal, (rule,), **kwargs)


class FakeNative:
    def __init__(self, identity=None):
        self.item = identity
        self.foreground = 120
        self.calls = []
        self.open_error = None
        self.identity_error = None
        self.exited = False
        self.wait_result = True
        self.on_identity = None
        self.parents = {}

    def current_principal(self):
        return guard().Principal(999, "S-1-5-21-111-222-333-1001", 2)

    def foreground_pid(self):
        self.calls.append("foreground")
        return self.foreground

    def iter_pids(self):
        self.calls.append("enumerate")
        return [120, 120]

    def open_process(self, pid, terminate=False):
        self.calls.append(("open", pid, terminate))
        if self.open_error:
            raise self.open_error
        return pid

    def close(self, handle):
        self.calls.append(("close", handle))

    def identity(self, handle):
        if self.identity_error:
            raise self.identity_error
        if self.on_identity:
            self.on_identity()
        return self.parents.get(handle, self.item)

    def instance_key(self, handle):
        item = self.parents.get(handle, self.item)
        return (item.pid, item.created_at)

    def process_exited(self, handle):
        return self.is_exited(handle)

    def is_exited(self, handle):
        return self.exited

    def terminate(self, handle):
        self.calls.append(("terminate", handle))

    def wait(self, handle, timeout_ms):
        return self.wait_result


def test_target_catalog_is_unique_and_all_actions_default_off():
    g = guard()
    ids = [t.id for t in g.TARGETS]
    assert len(ids) == len(set(ids))
    assert not g.GuardSettings().active
    assert "hite_camera" not in ids
    assert not any("msedgewebview2.exe" in t.executables for t in g.TARGETS)
    assert g.TARGET_BY_ID["zhongyuan_legacy"].executables == ()


def test_name_only_is_unsupported_without_identity_samples():
    g = guard()
    p = g.GuardPolicy(policy().principal)
    assert p.decide(sample()).status == g.OutcomeStatus.UNSUPPORTED


def test_exact_brand_version_hash_and_directory_required():
    g = guard()
    p = policy()
    assert p.decide(sample()).eligible
    for field, value in [("product_name", "Other"), ("company_name", "Other"),
                         ("product_version", "5.2.0"), ("sha256", "b" * 64),
                         ("original_filename", "NotEasiNote.exe")]:
        changed = dataclasses.replace(sample().product, **{field: value})
        assert not p.decide(sample(product=changed)).eligible, field
    for path in [r"C:\Teaching2\EasiNote.exe", r"C:\Teaching\child\EasiNote.exe",
                 r"C:\Teaching\EasiNoteExtra.exe", "EasiNote.exe", r"C:\Teaching\..\EasiNote.exe"]:
        assert not p.decide(sample(image_path=path)).eligible


@pytest.mark.parametrize("changes", [
    {"pid": 0}, {"pid": 4}, {"pid": 999}, {"created_at": 0},
    {"user_sid": ""}, {"user_sid": "S-1-5-18"},
    {"user_sid": "S-1-5-21-111-222-333-1002"}, {"session_id": 3},
])
def test_wrong_scope_system_self_and_unknown_rejected(changes):
    assert not policy().decide(sample(**changes)).eligible


@pytest.mark.parametrize("exe", ["cmd.exe", "*.exe", "msedgewebview2.exe", "HiteCamera.exe"])
def test_trusted_mapping_cannot_accept_arbitrary_executable(exe):
    with pytest.raises(ValueError):
        policy(exe=exe)


def test_trusted_mapping_requires_crypto_pin_and_known_target():
    g = guard()
    rule = policy().trusted_identities[0]
    for changes in [{"sha256s": ()}, {"target_id": "unknown"},
                    {"versions": ()}, {"install_directory": "C:\\"},
                    {"sha256s": ("not-a-hash",)}, {"company_name": ""}]:
        with pytest.raises(ValueError):
            dataclasses.replace(rule, **changes)


def test_duplicate_install_directory_identity_is_deduplicated():
    g = guard()
    p = policy()
    rule = dataclasses.replace(p.trusted_identities[0], install_directory=r"c:\TEACHING\.")
    assert len(g.GuardPolicy(p.principal, (p.trusted_identities[0], rule)).trusted_identities) == 1


def test_whiteboard_variants_do_not_cross_match():
    assert not policy(target_id="seewo_whiteboard3").decide(sample()).eligible
    assert policy(target_id="seewo_whiteboard3", version="3.2.0").decide(
        sample(product=dataclasses.replace(sample().product, product_version="3.2.0"))).eligible


@pytest.mark.parametrize("field,value", [
    ("original_filename", "HiteCamera.exe"), ("product_name", "HiteCamera"),
    ("product_name", "鸿合视频展台"),
])
def test_hite_camera_hard_excluded_even_with_alias_and_hash(field, value):
    g = guard()
    item = sample(product=dataclasses.replace(sample().product, **{field: value}))
    rule = policy().trusted_identities[0]
    if field == "product_name":
        rule = dataclasses.replace(rule, product_name=value)
    p = g.GuardPolicy(policy().principal, (rule,))
    assert p.decide(item).status == g.OutcomeStatus.REFUSED


def test_generic_whiteboard_requires_specific_pinned_product():
    g = guard()
    product = dataclasses.replace(sample().product, original_filename="WhiteBoard.exe")
    item = sample(image_path=r"C:\Teaching\WhiteBoard.exe", product=product)
    assert g.GuardPolicy(policy().principal).decide(item).status == g.OutcomeStatus.UNSUPPORTED
    assert policy(target_id="maxhub_whiteboard", exe="WhiteBoard.exe").decide(item).eligible


def test_ambiguous_product_mapping_refuses_instead_of_double_kill():
    g = guard()
    p = policy()
    duplicate = dataclasses.replace(p.trusted_identities[0], target_id="seewo_light_whiteboard")
    assert not g.GuardPolicy(p.principal, (*p.trusted_identities, duplicate)).decide(sample()).eligible


def test_helper_requires_same_path_verified_parent_and_creation_order():
    g = guard()
    root = sample(product=dataclasses.replace(sample().product, original_filename="VcomTeach.exe"),
                  image_path=r"C:\Teaching\VcomTeach.exe")
    helper = sample(pid=121, parent_pid=120, created_at=123457,
                    image_path=r"C:\Teaching\VcomDaemon.exe",
                    product=dataclasses.replace(sample().product, original_filename="VcomDaemon.exe"))
    base = policy(target_id="vcom_teach", exe="VcomTeach.exe").trusted_identities[0]
    rule = dataclasses.replace(base, executable="VcomDaemon.exe")
    p = g.GuardPolicy(policy().principal, (base, rule))
    assert not p.decide(helper).eligible
    assert p.decide(helper, related=(root,)).eligible
    assert not p.decide(helper, related=(dataclasses.replace(root, created_at=123458),)).eligible
    assert not p.decide(helper, related=(dataclasses.replace(root, user_sid="other"),)).eligible


def test_adapter_is_read_only_by_default():
    g = guard()
    native = FakeNative(sample())
    result = g.WindowsProcessAdapter(native=native).terminate_verified(sample(), policy())
    assert result.status == g.OutcomeStatus.REFUSED
    assert native.calls == []


@pytest.mark.parametrize("scenario,status", [
    ("success", "SUCCESS"), ("already", "ALREADY_EXITED"),
    ("denied", "PERMISSION_ERROR"), ("gone", "REFUSED"),
    ("changed", "IDENTITY_CHANGED"), ("hash_changed", "IDENTITY_CHANGED"),
    ("timeout", "TIMEOUT"), ("not_foreground", "REFUSED"),
])
def test_adapter_revalidates_open_handle_and_reports_true_outcome(scenario, status):
    g = guard()
    native = FakeNative(sample())
    if scenario == "already":
        native.exited = True
    elif scenario in ("denied", "gone"):
        native.open_error = g.NativeProcessError(5 if scenario == "denied" else 87)
    elif scenario == "changed":
        native.item = sample(created_at=123459)
    elif scenario == "hash_changed":
        native.item = sample(product=dataclasses.replace(sample().product, sha256="b" * 64))
    elif scenario == "timeout":
        native.wait_result = False
    elif scenario == "not_foreground":
        native.foreground = 888
    result = g.WindowsProcessAdapter(native=native, allow_termination=True).terminate_verified(sample(), policy())
    assert result.status == getattr(g.OutcomeStatus, status)
    terminated = ("terminate", 120) in native.calls
    assert terminated == (scenario in ("success", "timeout"))
    if scenario not in ("denied", "gone"):
        assert ("close", 120) in native.calls


def test_cancellation_after_query_prevents_termination():
    g = guard()
    native = FakeNative(sample())
    @contextmanager
    def gate():
        yield False
    outcome = g.WindowsProcessAdapter(native=native, allow_termination=True).terminate_verified(
        sample(), policy(), authorization=gate)
    assert outcome.status == g.OutcomeStatus.REFUSED
    assert ("terminate", 120) not in native.calls


def engine(native=None, clock=lambda: 0):
    g = guard()
    native = native or FakeNative(sample())
    adapter = g.WindowsProcessAdapter(native=native, allow_termination=True)
    return g.GuardEngine(adapter, policy().trusted_identities, clock=clock), native


def test_disabled_and_lifecycle_blocked_have_zero_scans():
    g = guard()
    e, native = engine()
    assert e.poll_once() == ()
    assert native.calls == []
    e.set_settings(g.GuardSettings(enabled={"seewo_whiteboard5"}))
    for reason in ("pause", "teaching", "saving", "update", "exit"):
        e.set_blocked(reason, True)
        assert e.poll_once() == ()
        assert native.calls == []
        e.set_blocked(reason, False)


def test_front_only_does_not_enumerate_and_same_pid_only_once():
    g = guard()
    e, native = engine()
    e.set_settings(g.GuardSettings(enabled={"seewo_whiteboard5"}))
    first = e.poll_once()
    assert first[0].outcome.status == g.OutcomeStatus.SUCCESS
    assert first[0].mode == "whiteboard"
    assert e.poll_once() == ()
    assert "enumerate" not in native.calls
    assert native.calls.count(("terminate", 120)) == 1


def test_continuous_seewo5_has_dedupe_and_restart_limit():
    g = guard()
    now = [0]
    e, native = engine(clock=lambda: now[0])
    e.set_settings(g.GuardSettings(continuous_seewo5=True))
    native.foreground = 888
    assert len(e.poll_once()) == 1
    assert native.calls.count(("terminate", 120)) == 1
    for i in range(1, 7):
        native.item = sample(created_at=123456+i)
        now[0] += 100
        e.poll_once()
    assert native.calls.count(("terminate", 120)) == e.max_restarts


def test_failure_cooldown_and_never_false_success():
    g = guard()
    now = [0]
    e, native = engine(clock=lambda: now[0])
    e.set_settings(g.GuardSettings(enabled={"seewo_whiteboard5"}))
    native.wait_result = False
    assert e.poll_once()[0].outcome.status == g.OutcomeStatus.TIMEOUT
    assert e.poll_once() == ()
    now[0] += e.failure_cooldown + 1
    assert e.poll_once()[0].outcome.status == g.OutcomeStatus.TIMEOUT


def test_disable_during_query_cancels_current_action():
    g = guard()
    e, native = engine()
    e.set_settings(g.GuardSettings(enabled={"seewo_whiteboard5"}))
    native.on_identity = lambda: e.set_settings(g.GuardSettings())
    e.poll_once()
    assert ("terminate", 120) not in native.calls


def test_optional_hite_annotation_mode_is_exclusive():
    g = guard()
    rule = policy(target_id="hite_annotation", exe="HiteAnnotation.exe").trusted_identities[0]
    native = FakeNative(sample(image_path=r"C:\Teaching\HiteAnnotation.exe",
                             product=dataclasses.replace(sample().product, original_filename="HiteAnnotation.exe")))
    e = g.GuardEngine(g.WindowsProcessAdapter(native=native, allow_termination=True), (rule,))
    e.set_settings(g.GuardSettings(enabled={"hite_annotation"}, post_actions={"hite_annotation": "annotation"}))
    assert e.poll_once()[0].mode == "annotation"


def test_settings_values_do_not_treat_strings_as_enable_authorization():
    g = guard()
    with pytest.raises(ValueError):
        g.GuardSettings.from_value({"continuous_seewo5": "false"})
    with pytest.raises(ValueError):
        g.GuardSettings.from_value({"enabled": {"seewo_whiteboard5": "true"}})


def test_worker_is_background_and_disabled_worker_does_not_query():
    import time
    g = guard()
    e, native = engine()
    worker = g.GuardWorker(e, lambda result: None, interval=0.02)
    worker.start()
    time.sleep(0.05)
    worker.stop()
    assert worker.join(1)
    assert native.calls == []


def test_reused_pid_that_already_exited_is_identity_changed_not_success():
    g = guard()
    native = FakeNative(sample(created_at=123459))
    native.exited = True
    result = g.WindowsProcessAdapter(native=native, allow_termination=True).terminate_verified(sample(), policy())
    assert result.status == g.OutcomeStatus.IDENTITY_CHANGED
    assert not result.exited
    assert ("terminate", 120) not in native.calls


def test_exited_during_identity_query_reports_already_only_for_bound_instance():
    g = guard()
    native = FakeNative(sample())
    def fail_identity():
        native.exited = True
        raise g.NativeProcessError(1168)
    native.on_identity = fail_identity
    result = g.WindowsProcessAdapter(native=native, allow_termination=True).terminate_verified(sample(), policy())
    assert result.status == g.OutcomeStatus.ALREADY_EXITED
    assert ("terminate", 120) not in native.calls


def helper_family():
    g = guard()
    root = sample(image_path=r"C:\Teaching\VcomTeach.exe",
                  product=dataclasses.replace(sample().product, original_filename="VcomTeach.exe"))
    helper = sample(pid=121, parent_pid=120, created_at=123457,
                    image_path=r"C:\Teaching\VcomDaemon.exe",
                    product=dataclasses.replace(sample().product, original_filename="VcomDaemon.exe"))
    base = policy(target_id="vcom_teach", exe="VcomTeach.exe").trusted_identities[0]
    return root, helper, g.GuardPolicy(policy().principal, (base, dataclasses.replace(base, executable="VcomDaemon.exe")))


def test_hite_camera_cannot_be_verified_parent_even_through_alias():
    g = guard()
    root, helper, p = helper_family()
    renamed = dataclasses.replace(root, product=dataclasses.replace(root.product, product_name="HiteCamera"))
    rules = [dataclasses.replace(r, product_name="HiteCamera") if r.executable == "vcomteach.exe" else r for r in p.trusted_identities]
    p = g.GuardPolicy(p.principal, rules)
    assert p.decide(renamed).status == g.OutcomeStatus.REFUSED
    assert not p.decide(helper, related=(renamed,)).eligible


def test_helper_rechecks_parent_handle_and_never_terminates_parent():
    g = guard()
    root, helper, p = helper_family()
    native = FakeNative(helper)
    native.foreground = 121
    native.parents[120] = root
    result = g.WindowsProcessAdapter(native=native, allow_termination=True).terminate_verified(helper, p, related=(root,))
    assert result.status == g.OutcomeStatus.SUCCESS
    assert ("open", 120, False) in native.calls
    assert ("terminate", 120) not in native.calls
    assert ("terminate", 121) in native.calls
    native = FakeNative(helper)
    native.foreground = 121
    native.parents[120] = dataclasses.replace(root, created_at=123455)
    result = g.WindowsProcessAdapter(native=native, allow_termination=True).terminate_verified(helper, p, related=(root,))
    assert result.status == g.OutcomeStatus.IDENTITY_CHANGED
    assert ("terminate", 121) not in native.calls


def test_global_query_failure_is_cooled_down_before_rescan():
    g = guard()
    now = [0]
    e, native = engine(clock=lambda: now[0])
    e.set_settings(g.GuardSettings(enabled={"seewo_whiteboard5"}))
    calls = []
    def denied():
        calls.append(1)
        raise g.NativeProcessError(5)
    native.current_principal = denied
    with pytest.raises(g.NativeProcessError):
        e.poll_once()
    assert e.poll_once() == ()
    assert len(calls) == 1
    now[0] += e.failure_cooldown + 1
    with pytest.raises(g.NativeProcessError):
        e.poll_once()
    assert len(calls) == 2


def test_disabling_during_owner_query_stops_further_queries():
    g = guard()
    e, native = engine()
    e.set_settings(g.GuardSettings(enabled={"seewo_whiteboard5"}))
    def owner():
        e.set_settings(g.GuardSettings())
        return policy().principal
    native.current_principal = owner
    assert e.poll_once() == ()
    assert native.calls == []


def test_no_trusted_identity_means_no_queries_even_when_enabled():
    g = guard()
    native = FakeNative(sample())
    e = g.GuardEngine(g.WindowsProcessAdapter(native=native))
    e.set_settings(g.GuardSettings(enabled={"maxhub_whiteboard", "microsoft_whiteboard", "zhongyuan_legacy"}, continuous_seewo5=True))
    assert e.poll_once() == ()
    assert not native.calls


def test_changed_session_or_image_on_terminate_handle_refuses():
    g = guard()
    for item in (sample(session_id=3), sample(image_path=r"C:\Other\EasiNote.exe"), sample(user_sid="other")):
        native = FakeNative(item)
        result = g.WindowsProcessAdapter(native=native, allow_termination=True).terminate_verified(sample(), policy())
        assert result.status == g.OutcomeStatus.IDENTITY_CHANGED
        assert ("terminate", 120) not in native.calls


def test_shutdown_during_query_cancels_native_action():
    g = guard()
    e, native = engine()
    e.set_settings(g.GuardSettings(enabled={"seewo_whiteboard5"}))
    native.on_identity = e.shutdown
    e.poll_once()
    assert ("terminate", 120) not in native.calls


def test_native_handle_access_is_minimal_and_mocked():
    import ctypes
    from ctypes import wintypes as w
    g = guard()
    # bypass DLL construction; injected function never invokes the OS
    backend = g._CtypesWin32.__new__(g._CtypesWin32)
    access = []
    backend._open = lambda rights, inherit, pid: access.append((rights, inherit, pid)) or 123
    backend.open_process(120, terminate=False)
    backend.open_process(120, terminate=True)
    assert access == [(0x1000, False, 120), (0x101001, False, 120)]


def test_native_alias_path_is_rejected_with_readonly_file_lock_mock():
    import ctypes
    from ctypes import wintypes as w
    g = guard()
    backend = g._CtypesWin32.__new__(g._CtypesWin32)
    backend.w = w
    def image(handle, flags, buffer, size):
        buffer.value = r"C:\Teaching\EasiNote.exe"
        return 1
    def final(handle, buffer, length, flags):
        buffer.value = r"\\?\C:\Other\EasiNote.exe"
        return len(buffer.value)
    opened = []
    backend._image = image
    backend._final_path = final
    backend._file = lambda *args: opened.append(args) or 456
    backend._open_image_part = lambda path, directory=False: backend._file(path, 0x80 if directory else 0x80000000, 1)
    with pytest.raises(g.NativeProcessError):
        backend._bind_image(g._ProcessHandle(123))
    assert opened[-1][1:3] == (0x80000000, 0x0001)


def test_helper_cannot_act_if_verified_parent_has_exited():
    g = guard()
    parent, helper, p = helper_family()
    native = FakeNative(helper)
    native.foreground = 121
    native.parents[120] = parent
    native.process_exited = lambda handle: handle == 120
    result = g.WindowsProcessAdapter(native=native, allow_termination=True).terminate_verified(helper, p, related=(parent,))
    assert result.status == g.OutcomeStatus.IDENTITY_CHANGED
    assert ("terminate", 121) not in native.calls
