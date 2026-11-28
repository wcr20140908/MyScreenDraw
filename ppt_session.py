# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit-target PPT session; the host owns its canvas, lifecycle and windows."""
from __future__ import annotations

import copy
import re
import uuid
from dataclasses import dataclass

from ppt_document import (DocumentRegistry,
                          InkRecord, InkStore, SourceIdentity, _viewport, slide_id)


@dataclass(frozen=True)
class ShowTarget:
    application_key: str
    instance_key: str
    process_id: int
    show_hwnd: int

    def __post_init__(self):
        if (not isinstance(self.application_key, str) or not self.application_key
                or not isinstance(self.instance_key, str) or not self.instance_key
                or type(self.process_id) is not int or self.process_id <= 4
                or type(self.show_hwnd) is not int or self.show_hwnd <= 0):
            raise ValueError("explicit_ppt_target_required")


@dataclass(frozen=True)
class PresentationInfo:
    instance_key: str
    application_key: str
    process_id: int
    slide_ids: tuple[int, ...]
    source: SourceIdentity | None = None
    current_slide_id: int | None = None
    show_hwnd: int | None = None
    slide_size: tuple[int, int] = (1920, 1080)
    click_index: int | None = None
    click_count: int | None = None

    def __post_init__(self):
        if (not isinstance(self.instance_key, str) or not self.instance_key
                or not isinstance(self.application_key, str) or not self.application_key
                or type(self.process_id) is not int or self.process_id <= 4):
            raise ValueError("presentation_instance_required")
        ids = tuple(slide_id(value) for value in self.slide_ids)
        if len(ids) > 10000 or len(ids) != len(set(ids)):
            raise ValueError("unique_slide_ids_required")
        object.__setattr__(self, "slide_ids", ids)
        object.__setattr__(self, "slide_size", _viewport(self.slide_size))
        if self.source is not None and not isinstance(self.source, SourceIdentity):
            raise ValueError("typed_source_identity_required")
        if self.show_hwnd is None:
            if self.current_slide_id is not None:
                raise ValueError("slide_show_window_required")
        elif (type(self.show_hwnd) is not int or self.show_hwnd <= 0
                or self.current_slide_id not in ids or type(self.current_slide_id) is not int):
            raise ValueError("current_slide_identity_required")
        if self.click_index is not None or self.click_count is not None:
            if (self.show_hwnd is None or type(self.click_index) is not int
                    or type(self.click_count) is not int or self.click_count < 0
                    or not -2 <= self.click_index <= self.click_count):
                raise ValueError("valid_slide_click_progress_required")

    @property
    def animation_progress(self):
        """Native click-sequence position, not elapsed animation/media time."""
        if self.click_index is None:
            return None
        if self.click_index == -1:  # msoClickStateBeforeAutomaticAnimations
            return 0.
        if self.click_index == -2 or self.click_count == 0:
            return 1.  # msoClickStateAfterAllAnimations / no remaining builds
        return self.click_index / self.click_count

    @property
    def target(self):
        return ShowTarget(self.application_key, self.instance_key, self.process_id, self.show_hwnd)


@dataclass(frozen=True)
class PptCommand:
    request_id: str
    operation: str
    target: ShowTarget
    expected_slide_id: int
    destination_slide_id: int | None = None

    def __post_init__(self):
        if not isinstance(self.request_id, str) or not re.fullmatch(r"[a-f0-9]{32}", self.request_id):
            raise ValueError("command_request_id_required")
        if self.operation not in ("next", "previous", "jump", "end"):
            raise ValueError("unsupported_ppt_command")
        if not isinstance(self.target, ShowTarget):
            raise ValueError("typed_ppt_target_required")
        slide_id(self.expected_slide_id)
        if self.operation == "jump":
            slide_id(self.destination_slide_id)
        elif self.destination_slide_id is not None:
            raise ValueError("unexpected_jump_destination")


@dataclass(frozen=True)
class PptCommandResult:
    request_id: str
    status: str
    error_code: str = ""

    def __post_init__(self):
        if self.status not in ("accepted", "stale", "cancelled", "busy", "unavailable", "failed"):
            raise ValueError("invalid_ppt_result")
        if self.error_code and not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", self.error_code):
            raise ValueError("fixed_ppt_error_code_required")


@dataclass(frozen=True)
class ActivePptPage:
    instance_key: str
    document_id: str
    slide_id: int
    target: ShowTarget


class PptSession:
    """All callbacks run on the host thread; only pure data crosses the COM port.

    settle_input must finish/cancel the host's in-progress stroke/gesture before
    capture. load_page must use the existing serializer/renderer and reset its
    page transform for the stored viewport. No existing page/toolbar is mutated
    unless the host explicitly plugs these callbacks in.
    """
    def __init__(self, registry, store, *, capture_page, load_page, settle_input,
                 reset_history, submit_command, guard=None, active_changed=None, restore_page=None,
                 page_revision=None):
        if not isinstance(registry, DocumentRegistry) or not isinstance(store, InkStore):
            raise ValueError("ppt_registry_and_store_required")
        if not all(callable(fn) for fn in (capture_page, load_page, settle_input,
                                         reset_history, submit_command)):
            raise ValueError("ppt_host_ports_required")
        self.registry, self.store = registry, store
        self.capture_page, self.load_page = capture_page, load_page
        self.settle_input, self.reset_history = settle_input, reset_history
        self.submit_command, self.guard = submit_command, guard
        if restore_page is not None and not callable(restore_page):
            raise ValueError("ppt_restore_port_required")
        self.restore_page = restore_page or load_page
        if page_revision is not None and not callable(page_revision):
            raise ValueError("ppt_page_revision_port_required")
        self.page_revision = page_revision
        self._saved_revision = None
        self.active_changed = active_changed
        self.current = None
        self.pending_command = None
        self.last_error = ""
        self._presentations = {}
        self._identities = {}
        self._blocked = set()
        self._normal_page = None
        self._recovery = {}

    @property
    def presentations(self):
        return tuple(self._presentations.values())

    @property
    def recovery_pages(self):
        return copy.deepcopy(self._recovery)

    @property
    def needs_recovery(self):
        return bool(self._recovery or self._blocked or
                    self.last_error in ("ink_save_failed", "ink_capture_failed"))

    def preview_record(self, slide):
        """Read saved/recoverable ink without switching or altering the live page."""
        if self.current is None:
            raise ValueError("ppt_target_required")
        info = self._presentations[self.current.instance_key]
        if slide not in info.slide_ids:
            raise ValueError("ppt_slide_unavailable")
        key = (self.current.document_id, slide)
        if key in self._recovery:
            return copy.deepcopy(self._recovery[key])
        return self.store.load(key[0], slide, viewport=info.slide_size)

    def _notify(self):
        if self.active_changed is not None:
            self.active_changed(self.current)

    def observe(self, presentations, *, initial=False):
        infos = tuple(presentations)
        if (any(not isinstance(info, PresentationInfo) for info in infos)
                or len({info.instance_key for info in infos}) != len(infos)):
            raise ValueError("unique_ppt_presentations_required")
        incoming = {info.instance_key: info for info in infos}
        if self.guard is not None:
            try:
                self.guard.observe({info.instance_key: info.process_id for info in infos}, initial=initial)
            except Exception:
                self.last_error = "guard_open_observation_failed"
        for key in self._presentations.keys() - incoming.keys():
            self.registry.closed(key)
            self._identities.pop(key, None)
            self._blocked.discard(key)
        self._presentations = incoming
        for info in infos:
            self._bind_presentation(info)
        if self.current is None:
            return
        info = incoming.get(self.current.instance_key)
        if (info is None or info.show_hwnd is None or info.target != self.current.target
                or info.instance_key in self._blocked):
            self._detach()
            return
        identity = self._identities.get(info.instance_key)
        if (identity.document_id != self.current.document_id
                or info.current_slide_id != self.current.slide_id):
            # A changed identity has already flushed the old page before its
            # ink was cloned. Avoid a second write after publishing the alias.
            if identity.document_id == self.current.document_id and not self.save_current():
                self._blocked.add(info.instance_key)
                self._detach(save=False)
                return
            self.pending_command = None
            self._load(info, identity.document_id)

    def _prepare_fork(self, source, destination):
        if self.current is not None and self.current.document_id == source:
            if not self.save_current():
                raise OSError("ink_save_failed")
        self._flush_recovery(document_id=source)
        self.store.clone_document(source, destination)

    def _bind_presentation(self, info):
        try:
            self._identities[info.instance_key] = self.registry.opened(
                info.instance_key, info.source, prepare_fork=self._prepare_fork)
        except (OSError, ValueError, TypeError):
            self._blocked.add(info.instance_key)
            if self.current is not None and self.current.instance_key == info.instance_key:
                self._detach()
            self.last_error = "ppt_document_binding_failed"
            return False
        return True

    def select_target(self, instance_key, show_hwnd):
        info = self._presentations.get(instance_key)
        if (info is None or info.show_hwnd is None or info.show_hwnd != show_hwnd
                or instance_key in self._blocked or instance_key not in self._identities):
            self.last_error = "ppt_target_unavailable"
            return False
        identity = self._identities[instance_key]
        if (self.current is not None and self.current.target == info.target
                and self.current.document_id == identity.document_id
                and self.current.slide_id == info.current_slide_id):
            return True
        if self.current is not None and not self.save_current():
            return False
        if self._normal_page is None:
            self.settle_input()
            data, viewport = self.capture_page()
            self._normal_page = (copy.deepcopy(data), tuple(viewport))
        self.pending_command = None
        return self._load(info, identity.document_id)

    def _load(self, info, document_id):
        self._saved_revision = None
        try:
            record = self._recovery.get((document_id, info.current_slide_id))
            if record is None:
                record = self.store.load(document_id, info.current_slide_id, viewport=info.slide_size)
            self.settle_input()
            self.load_page(record.page, record.viewport)
            self.reset_history()
        except (OSError, ValueError, TypeError):
            self.last_error = "ppt_ink_load_failed"
            self._blocked.add(info.instance_key)
            self._detach(save=False)
            return False
        self.current = ActivePptPage(info.instance_key, document_id, info.current_slide_id, info.target)
        if self.page_revision is not None and (document_id, info.current_slide_id) not in self._recovery:
            self._saved_revision = (document_id, info.current_slide_id, self.page_revision())
        self.last_error = ""
        self._notify()
        return True

    def save_current(self, *, settle=True):
        if self.current is None:
            return True
        current = self.current
        key = (current.document_id, current.slide_id)
        try:
            if settle:
                self.settle_input()
            revision = ((current.document_id, current.slide_id, self.page_revision())
                        if self.page_revision is not None else None)
            if revision is not None and revision == self._saved_revision and key not in self._recovery:
                if self.last_error in ("ink_save_failed", "ink_capture_failed"):
                    self.last_error = ""
                return True
            data, viewport = self.capture_page()
            record = InkRecord(current.slide_id, copy.deepcopy(data), tuple(viewport))
        except Exception:
            self.last_error = "ink_capture_failed"
            return False
        try:
            self.store.save(current.document_id, current.slide_id, record.page, record.viewport)
        except (OSError, ValueError, TypeError):
            self._recovery[key] = record
            self.last_error = "ink_save_failed"
            return False
        self._recovery.pop(key, None)
        self._saved_revision = revision
        if self.last_error in ("ink_save_failed", "ink_capture_failed"):
            self.last_error = ""
        return True

    def _flush_recovery(self, *, document_id=None):
        for key, record in tuple(self._recovery.items()):
            if document_id is not None and key[0] != document_id:
                continue
            self.store.save(key[0], key[1], record.page, record.viewport)
            self._recovery.pop(key)

    def retry_recovery(self, *, rebind=True):
        # Live edits may be newer than the cached failed-save snapshot. Capture
        # them first, without ending an active text edit or drawing gesture.
        if not self.save_current(settle=False):
            return False
        try:
            self._flush_recovery()
        except (OSError, ValueError, TypeError):
            self.last_error = "ink_save_failed"
            return False
        if not rebind:
            # Teardown only needs all captured ink persisted under its existing
            # identity. A conflicting target or corrupt load must not trap exit.
            # Leave blocked targets intact; this does not authorize selecting them.
            return True
        for key in tuple(self._blocked):
            info = self._presentations.get(key)
            if info is not None:
                if not self._bind_presentation(info):
                    return False
                if info.current_slide_id is not None:
                    try:
                        self.store.load(self._identities[key].document_id, info.current_slide_id,
                                        viewport=info.slide_size)
                    except (OSError, ValueError, TypeError):
                        self.last_error = "ppt_ink_load_failed"
                        return False
            self._blocked.discard(key)
        self.last_error = ""
        return True

    def _detach(self, *, save=True):
        if self.current is None and self._normal_page is None:
            # Idle polling failures must not repeatedly notify the host that
            # it should restore its ordinary UI (and close an opening menu).
            self.pending_command = None
            return
        if self.current is not None and save:
            self.save_current()
        self.current, self.pending_command = None, None
        self._saved_revision = None
        if self._normal_page is not None:
            data, viewport = self._normal_page
            self._normal_page = None
            self.settle_input()
            self.restore_page(copy.deepcopy(data), viewport)
            self.reset_history()
        self._notify()

    def disconnect(self):
        self._detach()
        if not self.last_error:
            self.last_error = "ppt_connection_lost"

    def navigate(self, operation, destination_slide_id=None):
        if self.current is None or self.pending_command is not None:
            return None
        info = self._presentations.get(self.current.instance_key)
        if info is None or info.show_hwnd is None or info.target != self.current.target:
            self.last_error = "ppt_target_stale"
            return None
        if operation not in ("next", "previous", "jump", "end"):
            raise ValueError("unsupported_ppt_command")
        if operation == "jump" and destination_slide_id not in info.slide_ids:
            self.last_error = "ppt_slide_unavailable"
            return None
        if not self.save_current():
            return None
        command = PptCommand(uuid.uuid4().hex, operation, self.current.target,
                             self.current.slide_id, destination_slide_id)
        self.pending_command = command
        self.last_error = ""
        try:
            self.submit_command(command)
        except Exception:
            self.pending_command = None
            self.last_error = "ppt_command_dispatch_failed"
            return None
        return command

    def end_show(self):
        # The COM adapter translates only to the bound SlideShowWindow.View.Exit.
        # An accepted command is not proof of show end; observe confirms that.
        return self.navigate("end")

    def command_result(self, result):
        if not isinstance(result, PptCommandResult):
            raise ValueError("typed_ppt_result_required")
        if self.pending_command is None or result.request_id != self.pending_command.request_id:
            return
        self.pending_command = None
        if result.status != "accepted":
            self.last_error = result.error_code or "ppt_command_failed"
