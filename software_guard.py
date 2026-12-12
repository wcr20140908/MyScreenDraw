# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in termination of selected teaching software and custom process names.

The host owns settings and restores its whiteboard after a confirmed process exit.
Native actions are bound to the current user's process instance and session.
Constructing a controller or adapter never scans or terminates anything.
"""
from __future__ import annotations
import ctypes
import hashlib
import ntpath
import queue
import os
import re
import sys
import threading
import time
import unicodedata
import weakref
from contextlib import ExitStack, contextmanager, nullcontext
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Mapping
from PyQt6.QtCore import QObject, Qt, pyqtSignal, pyqtSlot


@dataclass(frozen=True)
class TargetSpec:
    id: str
    name: str
    executables: tuple[str, ...]
    helper_executables: tuple[str, ...] = ()
    version_major: int | None = None
    note: str = "需核实产品身份后才可自动处理"


TARGETS = (
    TargetSpec("seewo_whiteboard5", "希沃白板 5", ("easinote.exe",), version_major=5),
    TargetSpec("seewo_whiteboard3", "希沃白板 3", ("easinote.exe",), version_major=3),
    TargetSpec("seewo_light_whiteboard", "希沃轻白板", ("easinote.exe",)),
    TargetSpec("seewo_whiteboard5c", "希沃白板 5C", ("easinote5c.exe",)),
    TargetSpec("seewo_camera", "希沃视频展台", ("easicamera.exe",)),
    TargetSpec("seewo_pinco", "希沃品课", ("boardservice.exe", "seewopincoteacher.exe")),
    TargetSpec("hite_touch_pro", "鸿合白板", ("hitetouchpro.exe",)),
    TargetSpec("hite_light_board", "鸿合轻白板", ("hitelightboard.exe",)),
    TargetSpec("wx_board", "WxBoardMain 白板", ("wxboardmain.exe",)),
    TargetSpec("amdox_whiteboard", "安道白板", ("amdox.whiteboard.exe",)),
    TargetSpec("amdox_booth", "安道视频展台", ("amdox.booth.exe",)),
    TargetSpec("qpoint", "QPoint", ("qpoint.exe",)),
    TargetSpec("yiyun_visual_presenter", "易云视频展台", ("yiyunvisualpresenter.exe",)),
    TargetSpec("maxhub_whiteboard", "MAXHUB 白板", ("whiteboard.exe",),
               note="通用进程名不足以识别，需核实 MAXHUB 产品身份"),
    TargetSpec("microsoft_whiteboard", "Microsoft Whiteboard", ("microsoftwhiteboard.exe",),
               note="仅核实独立产品；共享 WebView 引擎不单独处理"),
    TargetSpec("zhongyuan_legacy", "中原旧白板", (),
               note="仅有窗口证据，进程身份未证实；不支持自动处理"),
    TargetSpec("seewo_ppt", "希沃 PPT 工具", ("pptservice.exe", "seewoiwbassistant.exe"), ("sia.guard.exe",)),
    TargetSpec("hite_annotation", "鸿合屏幕书写", ("hiteannotation.exe",)),
    TargetSpec("vcom_teach", "优教通", ("vcomteach.exe",), ("vcomdaemon.exe", "vcomrender.exe")),
    TargetSpec("desktop_annotation", "希沃桌面批注", ("desktopannotation.exe",)),
)
TARGET_BY_ID = MappingProxyType({target.id: target for target in TARGETS})
_SYSTEM_SIDS = frozenset(("S-1-5-18", "S-1-5-19", "S-1-5-20"))
def is_hite_camera(*names):
    """Permanent deny evidence, including renamed/version-suffixed camera products."""
    return any("hitecamera" in re.sub(r"[\s_.-]+", "", name.casefold())
               or "鸿合视频展台" in name for name in names)


_PROTECTED_PROCESS_NAMES = frozenset({
    "system.exe", "registry.exe", "smss.exe", "csrss.exe", "wininit.exe",
    "winlogon.exe", "services.exe", "lsass.exe", "lsaiso.exe", "svchost.exe",
    "fontdrvhost.exe", "dwm.exe", "sihost.exe", "explorer.exe", "taskhostw.exe",
    "runtimebroker.exe", "shellexperiencehost.exe", "startmenuexperiencehost.exe",
    "securityhealthservice.exe", "msmpeng.exe", "myscreendraw.exe",
    "python.exe", "pythonw.exe", "python3.exe", "python3w.exe", "py.exe",
    "powerpnt.exe",
})
_CUSTOM_PREFIX = "custom:"
MAX_CUSTOM_PROCESSES = 32


def normalize_custom_process_name(value):
    """A single literal executable name; never a path, command or pattern."""
    if not isinstance(value, str):
        raise ValueError("invalid_process_name")
    name = value.strip().casefold()
    if (not 5 <= len(name) <= 120 or not name.endswith(".exe")
            or name.startswith((".", " ")) or name[:-4].endswith((".", " "))
            or any(c in '<>:"/\\|?*' or unicodedata.category(c).startswith("C") for c in name)):
        raise ValueError("invalid_process_name")
    if (name in _PROTECTED_PROCESS_NAMES or name == ntpath.basename(sys.executable).casefold()
            or is_hite_camera(name)):
        raise ValueError("protected_process_name")
    if name in {exe for target in TARGETS for exe in target.executables + target.helper_executables}:
        raise ValueError("built_in_process_name")
    return name


def custom_target(name):
    name = normalize_custom_process_name(name)
    return TargetSpec(_CUSTOM_PREFIX + name, name, (name,), note="用户明确启用的自定义进程名")


def target_for_id(target_id):
    target = TARGET_BY_ID.get(target_id)
    if target is not None:
        return target
    if isinstance(target_id, str) and target_id.startswith(_CUSTOM_PREFIX):
        try:
            target = custom_target(target_id[len(_CUSTOM_PREFIX):])
            return target if target.id == target_id else None
        except ValueError:
            pass
    return None



class OutcomeStatus(str, Enum):
    ELIGIBLE = "eligible"
    SUCCESS = "success"
    ALREADY_EXITED = "already_exited"
    REFUSED = "refused"
    PERMISSION_ERROR = "permission_error"
    IDENTITY_CHANGED = "identity_changed"
    UNSUPPORTED = "unsupported"
    ERROR = "error"
    TIMEOUT = "timeout"


@dataclass(frozen=True)
class Outcome:
    status: OutcomeStatus
    reason: str = ""  # fixed machine codes, never paths/SIDs/OS exception text

    @property
    def exited(self):
        return self.status in (OutcomeStatus.SUCCESS, OutcomeStatus.ALREADY_EXITED)


@dataclass(frozen=True)
class Decision:
    status: OutcomeStatus
    target: TargetSpec | None = None
    reason: str = ""

    @property
    def eligible(self):
        return self.status == OutcomeStatus.ELIGIBLE


@dataclass(frozen=True)
class Principal:
    pid: int
    user_sid: str
    session_id: int


@dataclass(frozen=True)
class ProductIdentity:
    product_name: str
    company_name: str
    product_version: str
    original_filename: str
    sha256: str
    file_version: str = ""


@dataclass(frozen=True)
class ProcessIdentity:
    pid: int
    created_at: int  # exact FILETIME ticks, not rounded timestamps
    image_path: str  # native adapter rejects reparse/alias paths
    user_sid: str
    session_id: int
    product: ProductIdentity
    parent_pid: int = 0


def _directory(value):
    if not isinstance(value, str) or any(c in value for c in ("*", "?", "\0")):
        raise ValueError("invalid_install_directory")
    drive, rest = ntpath.splitdrive(value)
    if (len(drive) != 2 or drive[1] != ":" or not drive[0].isalpha()
            or not rest.startswith(("\\", "/")) or ":" in rest):
        raise ValueError("absolute_local_directory_required")
    result = ntpath.normpath(value).casefold()
    if result == drive.casefold() + "\\":
        raise ValueError("drive_root_not_allowed")
    return result


def _path(value):
    if not isinstance(value, str) or ".." in value.replace("/", "\\").split("\\"):
        raise ValueError("invalid_image_path")
    _directory(ntpath.dirname(value))
    if any(c in ntpath.basename(value) for c in ("*", "?", ":", "\0")):
        raise ValueError("invalid_image_path")
    return ntpath.normpath(value).casefold()


@dataclass(frozen=True)
class TrustedProductIdentity:
    target_id: str
    executable: str
    install_directory: str
    product_name: str
    company_name: str
    versions: tuple[str, ...]
    sha256s: tuple[str, ...]

    def __post_init__(self):
        target = TARGET_BY_ID.get(self.target_id)
        exe = self.executable.casefold() if isinstance(self.executable, str) else ""
        if target is None or exe not in target.executables + target.helper_executables:
            raise ValueError("unapproved_product_executable")
        if not isinstance(self.product_name, str) or not isinstance(self.company_name, str) or not self.product_name.strip() or not self.company_name.strip():
            raise ValueError("product_and_company_required")
        if not isinstance(self.versions, (tuple, list)) or not isinstance(self.sha256s, (tuple, list)):
            raise ValueError("explicit_identity_lists_required")
        if not self.versions or any(not isinstance(v, str) or not v.strip() for v in self.versions):
            raise ValueError("explicit_versions_required")
        if not self.sha256s or any(not isinstance(h, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", h) for h in self.sha256s):
            raise ValueError("reviewed_sha256_required")
        object.__setattr__(self, "executable", exe)
        object.__setattr__(self, "install_directory", _directory(self.install_directory))
        object.__setattr__(self, "versions", tuple(sorted(set(self.versions))))
        object.__setattr__(self, "sha256s", tuple(sorted(set(h.casefold() for h in self.sha256s))))

    def matches(self, item):
        try:
            path = _path(item.image_path)
        except ValueError:
            return False
        product = item.product
        target = TARGET_BY_ID[self.target_id]
        if target.version_major is not None and not re.match(rf"^{target.version_major}(?:[.,]|$)", product.product_version):
            return False
        return (ntpath.dirname(path) == self.install_directory
                and ntpath.basename(path) == self.executable
                and product.original_filename.casefold() == self.executable
                and product.product_name == self.product_name
                and product.company_name == self.company_name
                and product.product_version in self.versions
                and product.sha256.casefold() in self.sha256s)


class GuardPolicy:
    """Pure fail-closed matching; no OS/Qt calls."""
    def __init__(self, principal, trusted_identities=()):
        self.principal = principal
        identities = tuple(trusted_identities)
        if any(not isinstance(rule, TrustedProductIdentity) for rule in identities):
            raise ValueError("typed_trusted_identity_required")
        self.trusted_identities = tuple(dict.fromkeys(identities))

    def supports(self, target_id):
        return any(rule.target_id == target_id for rule in self.trusted_identities)

    def _scope(self, item):
        owner = self.principal
        return (type(item.pid) is int and item.pid > 4 and item.pid != owner.pid
                and type(item.created_at) is int and item.created_at > 0
                and type(owner.pid) is int and owner.pid > 4
                and isinstance(item.user_sid, str)
                and bool(re.fullmatch(r"S-1-(?:\d+-)+\d+", item.user_sid))
                and item.user_sid not in _SYSTEM_SIDS and item.user_sid == owner.user_sid
                and type(item.session_id) is int and item.session_id > 0
                and item.session_id == owner.session_id)

    def decide(self, item, *, related=()):
        names = (ntpath.basename(item.image_path).casefold(),
                 ntpath.basename(item.product.original_filename).casefold(),
                 item.product.product_name.strip().casefold())
        if is_hite_camera(*names):
            return Decision(OutcomeStatus.REFUSED, reason="excluded_hite_camera")
        if not self._scope(item):
            return Decision(OutcomeStatus.REFUSED, reason="scope_not_verified")
        try:
            exe = ntpath.basename(_path(item.image_path))
        except ValueError:
            return Decision(OutcomeStatus.REFUSED, reason="image_not_verified")
        if not any(exe in t.executables + t.helper_executables for t in TARGETS):
            return Decision(OutcomeStatus.UNSUPPORTED, reason="unknown_product")
        ids = {rule.target_id for rule in self.trusted_identities if rule.matches(item)}
        if not ids:
            return Decision(OutcomeStatus.UNSUPPORTED, reason="identity_sample_required")
        if len(ids) != 1:
            return Decision(OutcomeStatus.REFUSED, reason="ambiguous_identity")
        target = TARGET_BY_ID[next(iter(ids))]
        if exe in target.helper_executables:
            roots = [p for p in related if p.pid == item.parent_pid and p.created_at < item.created_at
                     and self._scope(p)
                     and ntpath.dirname(ntpath.normcase(p.image_path)) == ntpath.dirname(ntpath.normcase(item.image_path))
                     and ntpath.basename(p.image_path).casefold() in target.executables
                     and self.decide(p).eligible and self.decide(p).target == target]
            if len(roots) != 1:
                return Decision(OutcomeStatus.REFUSED, target, "parent_not_verified")
        return Decision(OutcomeStatus.ELIGIBLE, target)


class ProcessNamePolicy(GuardPolicy):
    """Match checked entries by executable name, without installation enrollment."""
    def __init__(self, principal, enabled):
        super().__init__(principal)
        self.targets = tuple(target for target in TARGETS if target.id in enabled and target.executables)
        self.targets += tuple(target for target_id in sorted(enabled)
                              if target_id not in TARGET_BY_ID
                              and (target := target_for_id(target_id)) is not None)

    def supports(self, target_id):
        return any(target.id == target_id for target in self.targets)

    def decide(self, item, *, related=()):
        if is_hite_camera(ntpath.basename(item.image_path), item.product.original_filename,
                          item.product.product_name):
            return Decision(OutcomeStatus.REFUSED, reason="excluded_hite_camera")
        if not self._scope(item):
            return Decision(OutcomeStatus.REFUSED, reason="scope_not_verified")
        try:
            executable = ntpath.basename(_path(item.image_path))
        except ValueError:
            return Decision(OutcomeStatus.REFUSED, reason="image_not_verified")
        target = next((target for target in self.targets if executable in target.executables), None)
        if target is None:
            return Decision(OutcomeStatus.UNSUPPORTED, reason="process_not_selected")
        return Decision(OutcomeStatus.ELIGIBLE, target)


@dataclass(frozen=True)
class GuardSettings:
    enabled: frozenset[str] = field(default_factory=frozenset)
    continuous_seewo5: bool = False
    post_actions: Mapping[str, str] = field(default_factory=dict)
    custom_processes: Mapping[str, bool] = field(default_factory=dict)

    def __post_init__(self):
        enabled = frozenset(self.enabled)
        if not enabled.issubset(TARGET_BY_ID) or type(self.continuous_seewo5) is not bool:
            raise ValueError("invalid_guard_settings")
        actions = dict(self.post_actions)
        if any(key != "hite_annotation" or mode not in ("whiteboard", "annotation") for key, mode in actions.items()):
            raise ValueError("unapproved_post_action")
        object.__setattr__(self, "enabled", enabled)
        object.__setattr__(self, "post_actions", MappingProxyType(actions))
        if not isinstance(self.custom_processes, Mapping) or len(self.custom_processes) > MAX_CUSTOM_PROCESSES:
            raise ValueError("invalid_custom_processes")
        custom = {}
        for name, active in self.custom_processes.items():
            normalized = normalize_custom_process_name(name)
            if type(active) is not bool or normalized in custom:
                raise ValueError("invalid_custom_processes")
            custom[normalized] = active
        object.__setattr__(self, "custom_processes", MappingProxyType(custom))

    @property
    def active(self):
        return bool(self.enabled or self.continuous_seewo5 or any(self.custom_processes.values()))

    @property
    def enabled_target_ids(self):
        result = set(self.enabled)
        if self.continuous_seewo5:
            result.add("seewo_whiteboard5")
        result.update(custom_target(name).id for name, active in self.custom_processes.items() if active)
        return frozenset(result)

    def mode_for(self, target_id):
        return self.post_actions.get(target_id, "whiteboard")

    def to_value(self):
        return {"enabled": {t.id: t.id in self.enabled for t in TARGETS},
                "continuous_seewo5": self.continuous_seewo5, "post_actions": dict(self.post_actions),
                "custom_processes": dict(self.custom_processes)}

    @classmethod
    def from_value(cls, value=None):
        if value is None:
            return cls()
        if isinstance(value, cls):
            return value
        if not isinstance(value, Mapping):
            raise ValueError("invalid_guard_settings")
        enabled = value.get("enabled", {})
        if not isinstance(enabled, Mapping) or any(key not in TARGET_BY_ID or type(v) is not bool for key, v in enabled.items()):
            raise ValueError("explicit_boolean_required")
        return cls(frozenset(key for key, v in enabled.items() if v),
                   value.get("continuous_seewo5", False), value.get("post_actions", {}),
                   value.get("custom_processes", {}))


class NativeProcessError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__("native_process_query_failed")


def _native_outcome(error, *, opened=False):
    if error.code == 5:
        return Outcome(OutcomeStatus.PERMISSION_ERROR, "access_denied")
    if error.code in (87, 1168) and not opened:
        return Outcome(OutcomeStatus.REFUSED, "instance_not_verified")
    if error.code == 50:
        return Outcome(OutcomeStatus.UNSUPPORTED, "native_adapter_unavailable")
    return Outcome(OutcomeStatus.ERROR, "native_operation_failed")


class WindowsProcessAdapter:
    """Synchronous separated query interface: call from worker, never UI slots.

    Native injection allows tests without opening ANY real process. Even monitoring
    settings do not authorize termination unless allow_termination is explicitly True.
    """
    def __init__(self, *, native=None, allow_termination=False, wait_timeout_ms=500,
                 match_process_names=False):
        if type(allow_termination) is not bool:
            raise ValueError("explicit_termination_authorization_required")
        self._native = native
        self.allow_termination = allow_termination
        self.match_process_names = bool(match_process_names)
        self.wait_timeout_ms = max(0, min(int(wait_timeout_ms), 2000))

    @property
    def native(self):
        if self._native is None:
            self._native = _CtypesWin32()
        return self._native

    def current_principal(self):
        return self.native.current_principal()

    def foreground_pid(self):
        return self.native.foreground_pid()

    def iter_pids(self):
        return self.native.iter_pids()

    def candidate_pids(self, executables):
        return self.native.iter_candidate_pids(executables)

    def _identity(self, handle):
        return (self.native.identity_by_name(handle) if self.match_process_names
                else self.native.identity(handle))

    def read_process(self, pid):
        if type(pid) is not int or pid <= 4 or pid == os.getpid():
            raise NativeProcessError(87)
        handle = self.native.open_process(pid, terminate=False)
        try:
            return self._identity(handle)
        finally:
            self.native.close(handle)

    def terminate_verified(self, expected, policy, *, related=(), require_foreground=True, authorization=None):
        if not self.allow_termination:
            return Outcome(OutcomeStatus.REFUSED, "termination_not_authorized")
        if expected.pid == os.getpid():
            return Outcome(OutcomeStatus.REFUSED, "self_process")
        decision = policy.decide(expected, related=related)
        if not decision.eligible:
            return Outcome(decision.status, decision.reason)
        opened = False
        try:
            native = self.native
            with ExitStack() as cleanup:
                handle = native.open_process(expected.pid, terminate=True)
                opened = True
                cleanup.callback(native.close, handle)
                if native.instance_key(handle) != (expected.pid, expected.created_at):
                    return Outcome(OutcomeStatus.IDENTITY_CHANGED, "instance_changed")
                if native.is_exited(handle):
                    return Outcome(OutcomeStatus.ALREADY_EXITED, "instance_gone")
                try:
                    actual = self._identity(handle)
                except NativeProcessError:
                    if native.is_exited(handle):
                        return Outcome(OutcomeStatus.ALREADY_EXITED, "instance_gone")
                    raise
                if actual != expected:
                    return Outcome(OutcomeStatus.IDENTITY_CHANGED, "instance_changed")
                parents = []
                if ntpath.basename(actual.image_path).casefold() in decision.target.helper_executables:
                    for parent in related:
                        if parent.pid != actual.parent_pid:
                            continue
                        parent_handle = native.open_process(parent.pid, terminate=False)
                        cleanup.callback(native.close, parent_handle)
                        refreshed = native.identity(parent_handle)
                        if refreshed != parent or native.process_exited(parent_handle):
                            return Outcome(OutcomeStatus.IDENTITY_CHANGED, "parent_changed")
                        parents.append(refreshed)
                final = policy.decide(actual, related=parents)
                if not final.eligible or final.target != decision.target:
                    return Outcome(OutcomeStatus.IDENTITY_CHANGED, "identity_not_verified")
                # Hold the authorization lease only for the brief native action,
                # never file hashing or exit waiting. Off/pause uses the same lock.
                with authorization() if authorization else nullcontext(True) as allowed:
                    if not allowed:
                        return Outcome(OutcomeStatus.REFUSED, "cancelled")
                    if require_foreground and native.foreground_pid() != expected.pid:
                        return Outcome(OutcomeStatus.REFUSED, "not_foreground")
                    if native.is_exited(handle):
                        return Outcome(OutcomeStatus.ALREADY_EXITED, "instance_gone")
                    native.terminate(handle)
                if native.wait(handle, self.wait_timeout_ms):
                    return Outcome(OutcomeStatus.SUCCESS, "exit_verified")
                return Outcome(OutcomeStatus.TIMEOUT, "exit_not_verified")
        except NativeProcessError as error:
            return _native_outcome(error, opened=opened)
        except (OSError, ValueError):
            return Outcome(OutcomeStatus.ERROR, "identity_query_failed")


@dataclass(frozen=True)
class GuardEvent:
    target: TargetSpec
    outcome: Outcome
    mode: str
    generation: int


class GuardEngine:
    """Separated polling. Lifetime caps do not reset on each off/on toggle.

    Helpers are never mass-killed by name. A helper can be handled only as the
    foreground instance, with a live verified parent in the same exact directory.
    """
    def __init__(self, adapter=None, trusted_identities=(), *, clock=time.monotonic,
                 failure_cooldown=15.0, restart_cooldown=3.0, max_restarts=3,
                 max_instance_attempts=3, max_scan_pids=4096, match_process_names=False):
        self.adapter = adapter if adapter is not None else WindowsProcessAdapter()
        self.trusted_identities = tuple(trusted_identities)
        self.match_process_names = bool(match_process_names)
        self.settings = GuardSettings()
        self.clock = clock
        self.failure_cooldown = max(0.1, float(failure_cooldown))
        self.restart_cooldown = max(0.1, float(restart_cooldown))
        self.max_restarts = max(1, int(max_restarts))
        self.max_instance_attempts = max(1, int(max_instance_attempts))
        self.max_scan_pids = max(1, min(int(max_scan_pids), 8192))
        self.generation = 0
        self._blocked = set()
        self._stopped = False
        self._lock = threading.RLock()
        self._poll_lock = threading.Lock()
        self._instances, self._products, self._query_retry = {}, {}, {}
        self._next_poll = 0.0

    def set_trusted_identities(self, identities):
        rules = tuple(identities)
        if any(not isinstance(rule, TrustedProductIdentity) for rule in rules):
            raise ValueError("typed_trusted_identity_required")
        with self._lock:
            if rules != self.trusted_identities:
                self.trusted_identities = rules
                self.generation += 1

    def enrollment_current(self, generation):
        # Enrollment itself blocks scanning; active switches are not required yet.
        with self._lock:
            return (generation == self.generation and not self._stopped
                    and not (self._blocked - {"enrollment"}))

    def set_settings(self, value):
        settings = GuardSettings.from_value(value)
        with self._lock:
            if settings != self.settings:
                self.settings = settings
                self.generation += 1

    def set_blocked(self, reason, blocked=True):
        if not isinstance(reason, str) or not reason or type(blocked) is not bool:
            raise ValueError("explicit_block_reason_required")
        with self._lock:
            previous = reason in self._blocked
            if blocked:
                self._blocked.add(reason)
            else:
                self._blocked.discard(reason)
            if previous != blocked:
                self.generation += 1

    def shutdown(self):
        with self._lock:
            self._stopped = True
            self.generation += 1

    def accepts(self, generation):
        with self._lock:
            return (generation == self.generation and self.settings.active
                    and not self._blocked and not self._stopped)

    @contextmanager
    def _authorization(self, generation):
        with self._lock:
            yield self.accepts(generation)

    def poll_once(self):
        if not self._poll_lock.acquire(blocking=False):
            return ()
        try:
            if self.clock() < self._next_poll:
                return ()
            try:
                return self._poll()
            except Exception:
                self._next_poll = self.clock() + self.failure_cooldown
                raise
        finally:
            self._poll_lock.release()

    def _poll(self):
        with self._lock:
            settings, generation, identities = self.settings, self.generation, self.trusted_identities
            if not self.accepts(generation):
                return ()
        active_ids = settings.enabled_target_ids
        if not self.match_process_names and not any(rule.target_id in active_ids for rule in identities):
            return ()
        principal = self.adapter.current_principal()
        policy = (ProcessNamePolicy(principal, active_ids) if self.match_process_names
                  else GuardPolicy(principal, identities))
        if not self.accepts(generation):
            return ()
        front = self.adapter.foreground_pid() if settings.enabled and not self.match_process_names else 0
        if not self.accepts(generation):
            return ()
        continuous = settings.continuous_seewo5 and policy.supports("seewo_whiteboard5")
        pids = [front] if front else []
        if self.match_process_names:
            executables = {name for target in policy.targets for name in target.executables}
            pids.extend(self.adapter.candidate_pids(executables))
        elif continuous:
            pids.extend(self.adapter.iter_pids())
        events, now = [], self.clock()
        for pid in dict.fromkeys(pids[:self.max_scan_pids]):
            if not self.accepts(generation):
                break
            if type(pid) is not int or pid <= 4 or pid == policy.principal.pid or self._query_retry.get(pid, 0) > now:
                continue
            try:
                item = self.adapter.read_process(pid)
                related = ()
                decision = policy.decide(item)
                if decision.reason == "parent_not_verified":
                    related = (self.adapter.read_process(item.parent_pid),)
                    decision = policy.decide(item, related=related)
            except NativeProcessError:
                self._query_retry[pid] = now + self.failure_cooldown
                continue
            if not decision.eligible:
                self._query_retry[pid] = now + self.failure_cooldown
                continue
            target_id = decision.target.id
            run_continuous = continuous and target_id == "seewo_whiteboard5"
            if not self.match_process_names and not run_continuous and (pid != front or target_id not in settings.enabled):
                continue
            key = (item.pid, item.created_at)
            attempts, next_time, done = self._instances.get(key, (0, 0, False))
            product_attempts, product_time = self._products.get(target_id, (0, 0))
            if done or now < next_time or attempts >= self.max_instance_attempts:
                continue
            if (not self.match_process_names and product_attempts >= self.max_restarts) or now < product_time:
                continue
            outcome = self.adapter.terminate_verified(
                item, policy, related=related, require_foreground=not (run_continuous or self.match_process_names),
                authorization=lambda: self._authorization(generation))
            self._instances[key] = (attempts + 1, now + self.failure_cooldown, outcome.exited)
            self._products[target_id] = (product_attempts + 1, now + (self.restart_cooldown if outcome.exited else self.failure_cooldown))
            events.append(GuardEvent(decision.target, outcome, settings.mode_for(target_id), generation))
        if len(self._query_retry) > self.max_scan_pids * 2:
            self._query_retry = {pid: retry for pid, retry in self._query_retry.items() if retry > now}
        return tuple(events)


class GuardWorker:
    def __init__(self, engine, on_result, *, on_error=None, interval=0.5):
        self.engine, self.on_result, self.on_error = engine, on_result, on_error
        self.interval = max(0.02, float(interval))
        self._stop = threading.Event()
        self._thread = None
        self._scans = queue.Queue(maxsize=64)

    def submit_scan(self, scan):
        """Queue an opening round on the same worker and authorization leases."""
        if not callable(scan):
            raise ValueError("guard_scan_required")
        if self._stop.is_set():
            raise RuntimeError("guard_worker_stopped")
        self._scans.put_nowait(scan)

    def start(self):
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="software-conflict-guard", daemon=True)
        self._thread.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                try:
                    scan = self._scans.get_nowait()
                except queue.Empty:
                    scan = None
                if scan is not None:
                    for event in scan():
                        self.on_result(event)
                for event in self.engine.poll_once():
                    self.on_result(event)
            except Exception:
                if self.on_error:
                    self.on_error("query_unavailable")
            self._stop.wait(self.interval)

    def stop(self):
        self.engine.shutdown()
        self._stop.set()

    def join(self, timeout=1):
        if self._thread is None:
            return True
        self._thread.join(timeout)
        return not self._thread.is_alive()


class GuardController(QObject):
    action_requested = pyqtSignal(object, object, str)
    result_ready = pyqtSignal(object, object)
    fault = pyqtSignal(str)
    _received = pyqtSignal(object)
    _error_received = pyqtSignal(str)

    def __init__(self, parent=None, *, engine=None, interval=0.5):
        super().__init__(parent)
        self.engine = engine if engine is not None else GuardEngine()
        # Python worker callbacks must not own this Qt wrapper or a bound signal.
        ref = weakref.ref(self)
        def dispatch(signal_name, value):
            obj = ref()
            if obj is not None:
                try:
                    getattr(obj, signal_name).emit(value)
                except RuntimeError:  # parent destroyed during an in-flight query
                    pass
        self.worker = GuardWorker(self.engine,
            lambda value: dispatch("_received", value),
            on_error=lambda value: dispatch("_error_received", value), interval=interval)
        self.destroyed.connect(self.worker.stop)
        self._received.connect(self._deliver, Qt.ConnectionType.QueuedConnection)
        self._error_received.connect(self.fault, Qt.ConnectionType.QueuedConnection)

    def start(self):
        self.worker.start()

    def set_settings(self, value):
        self.engine.set_settings(value)

    def set_blocked(self, reason, blocked=True):
        self.engine.set_blocked(reason, blocked)

    def pause(self):
        self.set_blocked("pause", True)

    def resume(self):
        self.set_blocked("pause", False)

    def shutdown(self):
        self.worker.stop()  # nonblocking; join outside Qt if host requires it

    def submit_result(self, event):
        self._received.emit(event)

    @pyqtSlot(object)
    def _deliver(self, event):
        if not isinstance(event, GuardEvent) or not self.engine.accepts(event.generation):
            return
        self.result_ready.emit(event.target, event.outcome)
        if event.outcome.exited and self.engine.accepts(event.generation):
            self.action_requested.emit(event.target, event.outcome, event.mode)


@dataclass
class _ProcessHandle:
    value: int
    image_file: int | None = None
    image_path: str = ""
    image_locks: list[int] = field(default_factory=list)


class _CtypesWin32:
    """stdlib Win32 backend. Never instantiated by tests (native is injected).

    The mapped image is opened read-only with no write/delete sharing and retained
    through termination. SHA256 is read from that handle. Canonical-path aliases /
    reparse targets, missing/ambiguous version resources and large files fail closed.
    """
    def __init__(self):
        if os.name != "nt":
            raise NativeProcessError(50)
        from ctypes import wintypes as w
        self.w = w
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.advapi = ctypes.WinDLL("advapi32", use_last_error=True)
        self.version = ctypes.WinDLL("version", use_last_error=True)
        self.psapi = ctypes.WinDLL("psapi", use_last_error=True)
        def bind(lib, name, restype, *args):
            f = getattr(lib, name)
            f.restype, f.argtypes = restype, list(args)
            return f
        H, D, B, P = w.HANDLE, w.DWORD, w.BOOL, ctypes.c_void_p
        PD = ctypes.POINTER(D)
        self._open = bind(self.kernel, "OpenProcess", H, D, B, D)
        self._close = bind(self.kernel, "CloseHandle", B, H)
        self._pid = bind(self.kernel, "GetProcessId", D, H)
        self._times = bind(self.kernel, "GetProcessTimes", B, H, P, P, P, P)
        self._image = bind(self.kernel, "QueryFullProcessImageNameW", B, H, D, w.LPWSTR, PD)
        self._wait = bind(self.kernel, "WaitForSingleObject", D, H, D)
        self._terminate = bind(self.kernel, "TerminateProcess", B, H, w.UINT)
        self._foreground = bind(self.user, "GetForegroundWindow", w.HWND)
        self._window_pid = bind(self.user, "GetWindowThreadProcessId", D, w.HWND, PD)
        self._enum = bind(self.psapi, "EnumProcesses", B, P, D, PD)
        self._token = bind(self.advapi, "OpenProcessToken", B, H, D, ctypes.POINTER(H))
        self._token_info = bind(self.advapi, "GetTokenInformation", B, H, ctypes.c_int, P, D, PD)
        self._sid_string = bind(self.advapi, "ConvertSidToStringSidW", B, P, ctypes.POINTER(w.LPWSTR))
        self._local_free = bind(self.kernel, "LocalFree", H, H)
        self._file = bind(self.kernel, "CreateFileW", H, w.LPCWSTR, D, D, P, D, D, H)
        self._final_path = bind(self.kernel, "GetFinalPathNameByHandleW", D, H, w.LPWSTR, D, D)
        class FileInfo(ctypes.Structure):
            _fields_ = [("dwFileAttributes", D), ("ftCreationTime", w.FILETIME),
                        ("ftLastAccessTime", w.FILETIME), ("ftLastWriteTime", w.FILETIME),
                        ("dwVolumeSerialNumber", D), ("nFileSizeHigh", D),
                        ("nFileSizeLow", D), ("nNumberOfLinks", D),
                        ("nFileIndexHigh", D), ("nFileIndexLow", D)]
        self.FileInfo = FileInfo
        self._file_info = bind(self.kernel, "GetFileInformationByHandle", B, H, ctypes.POINTER(FileInfo))
        self._file_size = bind(self.kernel, "GetFileSizeEx", B, H, ctypes.POINTER(ctypes.c_longlong))
        self._seek = bind(self.kernel, "SetFilePointerEx", B, H, ctypes.c_longlong, P, D)
        self._read = bind(self.kernel, "ReadFile", B, H, P, D, PD, P)
        self._version_size = bind(self.version, "GetFileVersionInfoSizeW", D, w.LPCWSTR, PD)
        self._version_read = bind(self.version, "GetFileVersionInfoW", B, w.LPCWSTR, D, D, P)
        self._version_query = bind(self.version, "VerQueryValueW", B, P, w.LPCWSTR, ctypes.POINTER(P), ctypes.POINTER(w.UINT))
        self._snapshot = bind(self.kernel, "CreateToolhelp32Snapshot", H, D, D)
        class ProcessEntry(ctypes.Structure):
            _fields_ = [("dwSize", D), ("cntUsage", D), ("th32ProcessID", D),
                        ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", D),
                        ("cntThreads", D), ("th32ParentProcessID", D),
                        ("pcPriClassBase", w.LONG), ("dwFlags", D), ("szExeFile", w.WCHAR * 260)]
        self.ProcessEntry = ProcessEntry
        self._first = bind(self.kernel, "Process32FirstW", B, H, ctypes.POINTER(ProcessEntry))
        self._next = bind(self.kernel, "Process32NextW", B, H, ctypes.POINTER(ProcessEntry))

    @staticmethod
    def _error():
        return NativeProcessError(ctypes.get_last_error())

    def _check(self, value):
        if not value:
            raise self._error()
        return value

    def open_process(self, pid, terminate=False):
        access = 0x1000 | ((0x100000 | 0x0001) if terminate else 0)
        return _ProcessHandle(self._check(self._open(access, False, pid)))

    def close(self, handle):
        if handle.image_file is not None:
            self._close(handle.image_file)
            handle.image_file = None
        for directory in reversed(handle.image_locks):
            self._close(directory)
        handle.image_locks.clear()
        if handle.value:
            self._close(handle.value)
            handle.value = 0

    def foreground_pid(self):
        hwnd = self._foreground()
        if not hwnd:
            return 0
        pid = self.w.DWORD()
        if not self._window_pid(hwnd, ctypes.byref(pid)):
            return 0
        return pid.value

    def iter_pids(self):
        array = (self.w.DWORD * 8192)()
        needed = self.w.DWORD()
        self._check(self._enum(array, ctypes.sizeof(array), ctypes.byref(needed)))
        return tuple(array[:min(needed.value // ctypes.sizeof(self.w.DWORD), len(array))])

    def iter_candidate_pids(self, executables):
        names = {name.casefold() for name in executables}
        snapshot = self._snapshot(0x00000002, 0)
        if not snapshot or snapshot == ctypes.c_void_p(-1).value:
            raise self._error()
        try:
            entry = self.ProcessEntry()
            entry.dwSize = ctypes.sizeof(entry)
            result = []
            found = self._first(snapshot, ctypes.byref(entry))
            while found:
                if entry.szExeFile.casefold() in names:
                    result.append(entry.th32ProcessID)
                found = self._next(snapshot, ctypes.byref(entry))
            return tuple(result)
        finally:
            self._close(snapshot)

    def _scope(self, handle):
        token = self.w.HANDLE()
        self._check(self._token(handle.value, 0x0008, ctypes.byref(token)))
        try:
            size = self.w.DWORD()
            self._token_info(token, 1, None, 0, ctypes.byref(size))
            if size.value == 0 or size.value > 65536:
                raise NativeProcessError(13)
            buffer = ctypes.create_string_buffer(size.value)
            self._check(self._token_info(token, 1, buffer, size.value, ctypes.byref(size)))
            sid = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_void_p))[0]
            text = self.w.LPWSTR()
            self._check(self._sid_string(sid, ctypes.byref(text)))
            try:
                user_sid = text.value
            finally:
                self._local_free(ctypes.cast(text, self.w.HANDLE))
            session = self.w.DWORD()
            # Session from the opened process token, not a potentially reused PID.
            self._check(self._token_info(token, 12, ctypes.byref(session), ctypes.sizeof(session), ctypes.byref(size)))
            return user_sid, session.value
        finally:
            self._close(token)

    def current_principal(self):
        pid = os.getpid()
        handle = self.open_process(pid)
        try:
            sid, session = self._scope(handle)
            return Principal(pid, sid, session)
        finally:
            self.close(handle)

    def _canonical_file_path(self, file_handle, expected):
        buffer = ctypes.create_unicode_buffer(32768)
        length = self._final_path(file_handle, buffer, len(buffer), 0)
        if not length or length >= len(buffer):
            raise NativeProcessError(13)
        final = buffer.value
        if final.startswith("\\\\?\\"):
            final = final[4:]
        if _path(final) != _path(expected):
            raise NativeProcessError(13)
        return final

    def _open_image_part(self, path, *, directory=False):
        # No write/delete sharing. OPEN_REPARSE_POINT prevents silently following
        # an EXE symlink; retained ancestor handles prevent path-based metadata TOCTOU.
        access = 0x0080 if directory else 0x80000000
        flags = 0x00200000 | (0x02000000 if directory else 0x80)
        value = self._file(path, access, 0x0001, None, 3, flags, None)
        if not value or value == ctypes.c_void_p(-1).value:
            raise self._error()
        try:
            info = self.FileInfo()
            self._check(self._file_info(value, ctypes.byref(info)))
            if info.dwFileAttributes & 0x400 or bool(info.dwFileAttributes & 0x10) != directory:
                raise NativeProcessError(13)
            return value
        except BaseException:
            self._close(value)
            raise

    def _lock_image(self, handle, path):
        _path(path)
        drive, rest = ntpath.splitdrive(ntpath.dirname(path))
        current = drive + "\\"
        # Lock from the volume root down, before opening/hash/resource reads.
        parts = [current]
        for part in rest.strip("\\/").replace("/", "\\").split("\\"):
            current = ntpath.join(current, part)
            parts.append(current)
        for directory in parts:
            handle.image_locks.append(self._open_image_part(directory, directory=True))
        handle.image_file = self._open_image_part(path)
        handle.image_path = self._canonical_file_path(handle.image_file, path)
        return handle.image_path

    @contextmanager
    def locked_image(self, path):
        handle = _ProcessHandle(0)
        try:
            self._lock_image(handle, path)
            yield handle
        finally:
            self.close(handle)

    def _query_image_path(self, handle):
        buffer = ctypes.create_unicode_buffer(32768)
        size = self.w.DWORD(len(buffer))
        self._check(self._image(handle.value, 0, buffer, ctypes.byref(size)))
        path = buffer.value
        _path(path)
        return path

    def _bind_image(self, handle):
        path = self._query_image_path(handle)
        if ntpath.basename(path).casefold() not in {exe for target in TARGETS for exe in target.executables + target.helper_executables}:
            raise NativeProcessError(87)
        if handle.image_file is not None:
            if _path(path) != _path(handle.image_path):
                raise NativeProcessError(13)
            return handle.image_path
        return self._lock_image(handle, path)

    def _hash(self, file_handle):
        size = ctypes.c_longlong()
        self._check(self._file_size(file_handle, ctypes.byref(size)))
        if not 0 < size.value <= 256 * 1024 * 1024:
            raise NativeProcessError(13)
        self._check(self._seek(file_handle, 0, None, 0))
        digest, total = hashlib.sha256(), 0
        buffer = ctypes.create_string_buffer(1024 * 1024)
        read = self.w.DWORD()
        while total < size.value:
            self._check(self._read(file_handle, buffer, min(len(buffer), size.value - total), ctypes.byref(read), None))
            if not 0 < read.value <= min(len(buffer), size.value - total):
                raise NativeProcessError(13)
            digest.update(buffer.raw[:read.value])
            total += read.value
        return digest.hexdigest()

    @staticmethod
    def _resource_span(buffer, pointer, byte_length):
        start = ctypes.addressof(buffer)
        if (not pointer.value or byte_length <= 0 or pointer.value < start
                or pointer.value + byte_length > start + ctypes.sizeof(buffer)):
            raise NativeProcessError(13)

    def _metadata(self, path, sha256):
        unused = self.w.DWORD()
        size = self._version_size(path, ctypes.byref(unused))
        if not 0 < size <= 4 * 1024 * 1024:
            raise NativeProcessError(13)
        buffer = ctypes.create_string_buffer(size)
        self._check(self._version_read(path, 0, size, buffer))
        pointer, length = ctypes.c_void_p(), self.w.UINT()
        self._check(self._version_query(buffer, r"\VarFileInfo\Translation", ctypes.byref(pointer), ctypes.byref(length)))
        if length.value < 4 or length.value % 4 or length.value > 1024:
            raise NativeProcessError(13)
        self._resource_span(buffer, pointer, length.value)
        words = ctypes.cast(pointer, ctypes.POINTER(ctypes.c_ushort))
        pairs = [(words[i], words[i+1]) for i in range(0, length.value // 2, 2)]
        values = {}
        for name in ("ProductName", "CompanyName", "ProductVersion", "OriginalFilename", "FileVersion"):
            candidates = set()
            for language, codepage in pairs:
                key = f"\\StringFileInfo\\{language:04x}{codepage:04x}\\{name}"
                if self._version_query(buffer, key, ctypes.byref(pointer), ctypes.byref(length)) and pointer.value and length.value:
                    if length.value > 4096:
                        raise NativeProcessError(13)
                    self._resource_span(buffer, pointer, length.value * ctypes.sizeof(ctypes.c_wchar))
                    text = ctypes.wstring_at(pointer, length.value)
                    if not text.endswith("\0") or "\0" in text[:-1]:
                        raise NativeProcessError(13)
                    candidates.add(text[:-1].strip())
            if len(candidates) != 1 or not next(iter(candidates)):
                raise NativeProcessError(13)
            values[name] = next(iter(candidates))
        return ProductIdentity(values["ProductName"], values["CompanyName"], values["ProductVersion"],
                               values["OriginalFilename"], sha256, values["FileVersion"])

    def _parent_pid(self, pid):
        snapshot = self._snapshot(2, 0)
        if snapshot == ctypes.c_void_p(-1).value or not snapshot:
            return 0
        try:
            entry = self.ProcessEntry()
            entry.dwSize = ctypes.sizeof(entry)
            present = self._first(snapshot, ctypes.byref(entry))
            while present:
                if entry.th32ProcessID == pid:
                    return entry.th32ParentProcessID
                present = self._next(snapshot, ctypes.byref(entry))
            return 0
        finally:
            self._close(snapshot)

    def _creation_and_exit(self, handle):
        created, exited, kernel, user = (self.w.FILETIME() for _ in range(4))
        self._check(self._times(handle.value, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(kernel), ctypes.byref(user)))
        return ((created.dwHighDateTime << 32) | created.dwLowDateTime,
                (exited.dwHighDateTime << 32) | exited.dwLowDateTime)

    def instance_key(self, handle):
        return self._check(self._pid(handle.value)), self._creation_and_exit(handle)[0]

    def process_exited(self, handle):
        # Read-only parent handle has QUERY rights, not SYNCHRONIZE.
        return self._creation_and_exit(handle)[1] != 0

    def identity_by_name(self, handle):
        pid, created = self.instance_key(handle)
        sid, session = self._scope(handle)
        path = self._query_image_path(handle)
        product = ProductIdentity("", "", "", ntpath.basename(path), "")
        return ProcessIdentity(pid, created, path, sid, session, product)

    def identity(self, handle):
        pid, created = self.instance_key(handle)
        sid, session = self._scope(handle)
        path = self._bind_image(handle)
        # Filter before hashing: continuous scans never hash unrelated programs.
        if ntpath.basename(path).casefold() not in {exe for target in TARGETS for exe in target.executables + target.helper_executables}:
            raise NativeProcessError(87)
        product = self._metadata(path, self._hash(handle.image_file))
        return ProcessIdentity(pid, created, path, sid, session, product, self._parent_pid(pid))

    def is_exited(self, handle):
        result = self._wait(handle.value, 0)
        if result == 0xffffffff:
            raise self._error()
        return result == 0

    def terminate(self, handle):
        self._check(self._terminate(handle.value, 1))

    def wait(self, handle, timeout_ms):
        result = self._wait(handle.value, timeout_ms)
        if result == 0xffffffff:
            raise self._error()
        return result == 0
