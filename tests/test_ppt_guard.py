# SPDX-License-Identifier: GPL-3.0-or-later
"""PPT opening rounds use only synthetic adapters: no native process actions."""
import importlib
import importlib.util
from contextlib import nullcontext

import pytest
from software_guard import (GuardEngine, GuardSettings, Outcome, OutcomeStatus,
                            Principal, ProcessIdentity, ProductIdentity, TrustedProductIdentity)


def ppt():
    assert importlib.util.find_spec("ppt_guard"), "PPT opening guard round is not implemented"
    return importlib.import_module("ppt_guard")


def rule(target="seewo_camera", exe="easicamera.exe", name="Synthetic Camera"):
    return TrustedProductIdentity(target, exe, "D:/synthetic/product", name,
                                  "Synthetic Vendor", ("1.0",), ("a" * 64,))


def item(pid, *, exe="easicamera.exe", name="Synthetic Camera", digest="a", created=1000):
    return ProcessIdentity(pid, created, "D:/synthetic/product/" + exe, "S-1-5-21-123", 1,
        ProductIdentity(name, "Synthetic Vendor", "1.0", exe, digest * 64))


class Adapter:
    def __init__(self, items):
        self.items = {p.pid: p for p in items}
        self.scans = []
        self.actions = []
        self.outcome = Outcome(OutcomeStatus.SUCCESS, "exit_verified")
        self.before_action = None

    def current_principal(self):
        return Principal(101, "S-1-5-21-123", 1)

    def candidate_pids(self, executables):
        self.scans.append(frozenset(executables))
        return list(self.items)

    def read_process(self, pid):
        return self.items[pid]

    def foreground_pid(self):
        raise AssertionError("A PPT opening round must not require changing foreground focus")

    def terminate_verified(self, expected, policy, *, related=(), require_foreground=True, authorization=None):
        assert require_foreground is False
        assert authorization is not None
        if self.before_action:
            self.before_action()
        with authorization() as allowed:
            if not allowed:
                return Outcome(OutcomeStatus.REFUSED, "cancelled")
            assert policy.decide(expected, related=related).eligible
            self.actions.append(expected.pid)
            return self.outcome


def engine(items, enabled=("seewo_camera",), rules=None, **kwargs):
    adapter = Adapter(items)
    result = GuardEngine(adapter, (rule(),) if rules is None else rules, **kwargs)
    result.set_settings(GuardSettings(frozenset(enabled)))
    return result, adapter


def request(runner, name="synthetic:one", protected=(500,)):
    return runner.make_request(name, protected_pids=protected)


def test_open_round_scans_all_and_only_enabled_target_classes():
    e, adapter = engine([item(200), item(201, exe="hiteannotation.exe", name="Synthetic Annotation")],
        enabled=("seewo_camera", "hite_annotation"),
        rules=(rule(), rule("hite_annotation", "hiteannotation.exe", "Synthetic Annotation")))
    runner = ppt().PptGuardRunner(e)
    result = runner.run(request(runner))
    assert result.status == "complete"
    assert adapter.scans == [frozenset(("easicamera.exe", "hiteannotation.exe"))]
    assert adapter.actions == [200, 201]


def test_disabled_items_never_get_an_action_even_if_adapter_returns_them():
    e, adapter = engine([item(200), item(201, exe="hiteannotation.exe", name="Synthetic Annotation")],
        rules=(rule(), rule("hite_annotation", "hiteannotation.exe", "Synthetic Annotation")))
    runner = ppt().PptGuardRunner(e)
    runner.run(request(runner))
    assert adapter.actions == [200]


def test_current_process_and_bound_powerpoint_pids_are_protected():
    e, adapter = engine([item(101), item(500), item(200)])
    runner = ppt().PptGuardRunner(e)
    runner.run(request(runner))
    assert adapter.actions == [200]


def test_permanent_hite_camera_exclusion_and_powerpoint_names_stay_protected():
    e, adapter = engine([item(200, exe="HiCamera.exe", name="HiCamera"),
                         item(201, exe="POWERPNT.EXE", name="Microsoft PowerPoint")])
    runner = ppt().PptGuardRunner(e)
    runner.run(request(runner))
    assert not adapter.actions


def test_identity_mode_still_requires_the_hosts_trusted_identity():
    e, adapter = engine([item(200, digest="b")], match_process_names=False)
    runner = ppt().PptGuardRunner(e)
    runner.run(request(runner))
    assert not adapter.actions


def test_no_trusted_identity_fails_closed():
    e, adapter = engine([item(200)], rules=())
    runner = ppt().PptGuardRunner(e)
    assert runner.run(request(runner)).status == "complete"
    assert not adapter.actions


def test_disabling_after_request_cancels_before_scan():
    e, adapter = engine([item(200)])
    runner = ppt().PptGuardRunner(e)
    pending = request(runner)
    e.set_settings(GuardSettings())
    assert runner.run(pending).status == "cancelled"
    assert not adapter.scans and not adapter.actions


def test_authorization_rechecks_at_verified_action():
    e, adapter = engine([item(200)])
    runner = ppt().PptGuardRunner(e)
    adapter.before_action = lambda: e.set_blocked("synthetic_cancel", True)
    result = runner.run(request(runner))
    assert not adapter.actions
    assert result.events[0].outcome.status == OutcomeStatus.REFUSED


def test_timeout_return_is_not_reported_as_a_verified_exit():
    e, adapter = engine([item(200)])
    adapter.outcome = Outcome(OutcomeStatus.TIMEOUT, "exit_not_verified")
    runner = ppt().PptGuardRunner(e)
    result = runner.run(request(runner))
    assert result.events and not result.events[0].outcome.exited


def test_existing_guard_lifetime_caps_are_shared_not_reset_per_ppt():
    e, adapter = engine([item(200)], max_instance_attempts=1)
    runner = ppt().PptGuardRunner(e)
    runner.run(request(runner, "one"))
    runner.run(request(runner, "two"))
    assert adapter.actions == [200]
    assert e._instances[(200, 1000)][2] is True


def test_round_is_serialized_with_existing_guard_worker():
    e, adapter = engine([item(200)])
    runner = ppt().PptGuardRunner(e)
    e._poll_lock.acquire()
    try:
        assert runner.run(request(runner)).status == "busy"
    finally:
        e._poll_lock.release()
    assert not adapter.scans


def test_new_document_events_are_deduplicated_and_do_not_retroactively_run():
    e, adapter = engine([item(200)])
    requests = []
    tracker = ppt().PptOpenGuard(ppt().PptGuardRunner(e), requests.append)
    tracker.observe({"one": 500}, initial=True)
    tracker.observe({"one": 500, "two": 501})
    tracker.observe({"one": 500, "two": 501})
    assert [r.instance_key for r in requests] == ["two"]
    assert requests[0].protected_pids == frozenset((500, 501))
    tracker.observe({"one": 500})
    tracker.observe({"one": 500, "two": 501})
    assert [r.instance_key for r in requests] == ["two", "two"]
    assert not adapter.actions


def test_disabled_guard_does_not_schedule_a_round():
    e, adapter = engine([item(200)], enabled=())
    requests = []
    tracker = ppt().PptOpenGuard(ppt().PptGuardRunner(e), requests.append)
    tracker.observe({})
    tracker.observe({"new": 500})
    assert not requests


def test_dispatch_failure_is_fixed_code_and_not_retried_on_poll():
    e, adapter = engine([item(200)])
    calls = []
    def fail(req):
        calls.append(req)
        raise RuntimeError("synthetic private details")
    tracker = ppt().PptOpenGuard(ppt().PptGuardRunner(e), fail)
    tracker.observe({"new": 500})
    tracker.observe({"new": 500})
    assert len(calls) == 1
    assert tracker.last_error == "guard_round_dispatch_failed"


def test_open_round_uses_host_process_name_policy_without_obsolete_identity_pins():
    e, adapter = engine([item(200), item(201, exe="hiteannotation.exe", name="Synthetic Annotation")],
                        enabled=("seewo_camera", "hite_annotation"), rules=(), match_process_names=True)
    runner = ppt().PptGuardRunner(e)
    result = runner.run(request(runner))
    assert result.status == "complete"
    assert adapter.scans == [frozenset(("easicamera.exe", "hiteannotation.exe"))]
    assert adapter.actions == [200, 201]


def test_process_name_open_round_still_protects_office_scope_and_permanent_exclusions():
    e, adapter = engine([item(101), item(500), item(200), item(201, exe="HiCamera.exe"),
                        item(202, exe="powerpnt.exe")], rules=(), match_process_names=True)
    runner = ppt().PptGuardRunner(e)
    runner.run(request(runner))
    assert adapter.actions == [200]


def test_open_round_reaches_the_existing_background_worker_from_the_host():
    import threading
    import main
    from software_guard import GuardController
    from ppt_session import PresentationInfo

    panel = main.ControlPanel()
    panel.canvas = main.DrawingCanvas(panel)
    e, adapter = engine([item(200)])
    controller = GuardController(panel, engine=e, interval=0.02)
    panel.software_guard.controller = controller
    host = panel._ensure_ppt()
    acted = threading.Event()
    action_threads = []
    def before_action():
        action_threads.append(threading.get_ident())
        acted.set()
    adapter.before_action = before_action
    host.handle_snapshot(())
    host.handle_snapshot((PresentationInfo("new", "office", 500, (301,)),))
    assert not adapter.actions  # enqueueing must not query native processes on Qt
    controller.start()
    try:
        assert acted.wait(2), "PPT opening did not reach the existing guard worker"
    finally:
        controller.shutdown()
        assert controller.worker.join(2)
        host.shutdown()
    assert adapter.actions == [200]
    assert action_threads and all(t != threading.get_ident() for t in action_threads)


def test_queued_open_round_is_cancelled_when_settings_change_before_execution():
    import threading
    from software_guard import GuardWorker
    e, adapter = engine([item(200)])
    runner = ppt().PptGuardRunner(e)
    pending = request(runner)
    worker = GuardWorker(e, lambda event: None, interval=0.02)
    finished = threading.Event()
    def scan():
        result = runner.run(pending)
        finished.set()
        return result.events
    worker.submit_scan(scan)
    e.set_settings(GuardSettings())
    worker.start()
    try:
        assert finished.wait(2)
    finally:
        worker.stop()
        assert worker.join(2)
    assert not adapter.actions
