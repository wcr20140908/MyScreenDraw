# SPDX-License-Identifier: GPL-3.0-or-later
"""One opening-triggered round, sharing the existing guard's safety leases.

No adapter/controller is constructed here. The host must supply its GuardEngine
and a background dispatch function. Import/construction never touches processes.
"""
from __future__ import annotations

import ntpath
from dataclasses import dataclass
from itertools import islice

from software_guard import (GuardEngine, GuardEvent, GuardPolicy, ProcessNamePolicy, NativeProcessError,
                            TARGET_BY_ID)


@dataclass(frozen=True)
class PptGuardRequest:
    instance_key: str
    generation: int
    enabled_ids: frozenset[str]
    protected_pids: frozenset[int]

    def __post_init__(self):
        if not isinstance(self.instance_key, str) or not self.instance_key:
            raise ValueError("presentation_instance_required")
        if type(self.generation) is not int or self.generation < 0:
            raise ValueError("guard_generation_required")
        if not self.enabled_ids or not self.enabled_ids.issubset(TARGET_BY_ID):
            raise ValueError("enabled_guard_targets_required")
        if any(type(pid) is not int or pid <= 4 for pid in self.protected_pids):
            raise ValueError("invalid_protected_pid")


@dataclass(frozen=True)
class PptGuardResult:
    status: str
    events: tuple[GuardEvent, ...] = ()
    scanned: int = 0
    refused: int = 0
    error_code: str = ""


class PptGuardRunner:
    """Use the host's matching policy, handle checks, caps and authorization.

    A PPT opening authorizes scanning all ENABLED main executables, not only the
    foreground process. Helpers are not mass-scanned; identity mode continues
    to require its pins and process-name mode uses only the checked entries.
    """
    def __init__(self, engine):
        if not isinstance(engine, GuardEngine):
            raise ValueError("existing_guard_engine_required")
        self.engine = engine

    def make_request(self, instance_key, *, protected_pids=()):
        engine = self.engine
        with engine._lock:
            if not engine.accepts(engine.generation):
                return None
            enabled = set(engine.settings.enabled)
            if engine.settings.continuous_seewo5:
                enabled.add("seewo_whiteboard5")
            return PptGuardRequest(instance_key, engine.generation, frozenset(enabled),
                                   frozenset(protected_pids))

    def run(self, request):
        if not isinstance(request, PptGuardRequest):
            raise ValueError("typed_ppt_guard_request_required")
        engine = self.engine
        if not engine._poll_lock.acquire(blocking=False):
            return PptGuardResult("busy", error_code="guard_worker_busy")
        try:
            if not engine.accepts(request.generation):
                return PptGuardResult("cancelled", error_code="guard_request_cancelled")
            return self._run(request)
        except (OSError, NativeProcessError):
            return PptGuardResult("failed", error_code="guard_scan_failed")
        finally:
            engine._poll_lock.release()

    def _run(self, request):
        engine = self.engine
        with engine._lock:
            enabled = set(engine.settings.enabled)
            if engine.settings.continuous_seewo5:
                enabled.add("seewo_whiteboard5")
            active = enabled.intersection(request.enabled_ids)
            identities = engine.trusted_identities
        principal = engine.adapter.current_principal()
        policy = (ProcessNamePolicy(principal, active) if engine.match_process_names
                  else GuardPolicy(principal, identities))
        executables = {exe for target in active for exe in TARGET_BY_ID[target].executables}
        # Keeping all pins in the policy preserves ambiguous-identity refusal;
        # filtering pins by settings could incorrectly disambiguate a product.
        if not executables or not any(policy.supports(target) for target in active):
            return PptGuardResult("complete")
        candidates = list(dict.fromkeys(islice(engine.adapter.candidate_pids(executables),
                                               engine.max_scan_pids)))
        events, scanned, refused = [], 0, 0
        for pid in candidates:
            if not engine.accepts(request.generation):
                break
            now = engine.clock()
            if (type(pid) is not int or pid <= 4 or pid == policy.principal.pid
                    or pid in request.protected_pids or engine._query_retry.get(pid, 0) > now):
                refused += 1
                continue
            scanned += 1
            try:
                item = engine.adapter.read_process(pid)
                names = (ntpath.basename(item.image_path).casefold(),
                         ntpath.basename(item.product.original_filename).casefold())
                if "powerpnt.exe" in names:
                    refused += 1
                    continue
                decision = policy.decide(item)
                # Only main executables were requested: don't widen the scan to
                # helper trees or change the guard's foreground-helper contract.
                if (not decision.eligible or decision.target.id not in active
                        or names[0] not in decision.target.executables):
                    refused += 1
                    continue
            except (NativeProcessError, OSError, ValueError):
                engine._query_retry[pid] = now + engine.failure_cooldown
                refused += 1
                continue
            target_id, key = decision.target.id, (item.pid, item.created_at)
            attempts, next_time, done = engine._instances.get(key, (0, 0, False))
            product_attempts, product_time = engine._products.get(target_id, (0, 0))
            if (done or attempts >= engine.max_instance_attempts or now < next_time
                    or (not engine.match_process_names and product_attempts >= engine.max_restarts)
                    or now < product_time):
                continue
            outcome = engine.adapter.terminate_verified(item, policy, related=(),
                require_foreground=False,
                authorization=lambda: engine._authorization(request.generation))
            engine._instances[key] = (attempts + 1, now + engine.failure_cooldown, outcome.exited)
            engine._products[target_id] = (product_attempts + 1, now + (
                engine.restart_cooldown if outcome.exited else engine.failure_cooldown))
            events.append(GuardEvent(decision.target, outcome,
                                    engine.settings.mode_for(target_id), request.generation))
        status = "complete" if engine.accepts(request.generation) else "cancelled"
        return PptGuardResult(status, tuple(events), scanned, refused)


class PptOpenGuard:
    """Deduplicate open events/polling; the dispatch callback must enqueue work."""
    def __init__(self, runner, dispatch):
        if not isinstance(runner, PptGuardRunner) or not callable(dispatch):
            raise ValueError("guard_runner_and_background_dispatch_required")
        self.runner, self.dispatch = runner, dispatch
        self._seen = set()
        self.last_error = ""

    def observe(self, instances, *, initial=False):
        keys = set(instances)
        added = keys - self._seen
        self._seen = keys
        if initial:
            return ()
        protected = frozenset(instances.values())
        requests = []
        for key in sorted(added):
            request = self.runner.make_request(key, protected_pids=protected)
            if request is None:
                continue
            requests.append(request)
            try:
                self.dispatch(request)
            except Exception:
                # Do not turn every poll into a new termination authorization.
                self.last_error = "guard_round_dispatch_failed"
        return tuple(requests)
