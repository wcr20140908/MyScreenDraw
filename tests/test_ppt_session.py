# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit PPT targets and pure-data canvas transitions, without desktop input."""
import copy
import importlib
import importlib.util

import pytest
from ppt_document import DocumentRegistry, InkStore, SourceIdentity


def ppt():
    assert importlib.util.find_spec("ppt_session"), "PPT target-bound session is not implemented"
    return importlib.import_module("ppt_session")


def page(label):
    return {"segments": [{"id": label}], "texts": [], "shapes": [], "images": []}


class Canvas:
    def __init__(self):
        self.page = page("ordinary-canvas")
        self.viewport = (960, 540)
        self.loads = []
        self.settled = 0
        self.resets = 0

    def capture(self):
        return copy.deepcopy(self.page), self.viewport

    def load(self, data, viewport):
        self.page, self.viewport = copy.deepcopy(data), viewport
        self.loads.append(copy.deepcopy(data))

    def settle(self):
        self.settled += 1

    def reset(self):
        self.resets += 1


def info(name="one", slide=301, *, source=None, hwnd=5001, slides=(301, 901), pid=500):
    return ppt().PresentationInfo(name, "app:" + name, pid, slides, source,
                                 slide if hwnd else None, hwnd, (960, 540))


def build(tmp_path, *, guard=None):
    canvas, commands = Canvas(), []
    session = ppt().PptSession(DocumentRegistry(tmp_path / "index"), InkStore(tmp_path / "ink"),
        capture_page=canvas.capture, load_page=canvas.load, settle_input=canvas.settle,
        reset_history=canvas.reset, submit_command=commands.append, guard=guard)
    return session, canvas, commands


def test_revision_cache_retry_clears_a_resolved_input_capture_error(tmp_path, monkeypatch):
    session, canvas, commands = build(tmp_path)
    session.page_revision = lambda: repr(canvas.page)
    session.observe((info(),))
    assert session.select_target("one", 5001)
    with monkeypatch.context() as patch:
        def fail():
            raise ValueError("synthetic settle failure")
        patch.setattr(session, "settle_input", fail)
        assert not session.save_current()
    assert session.last_error == "ink_capture_failed"
    assert session.save_current()
    assert not session.last_error and not session.needs_recovery


def test_revision_cache_does_not_flush_an_older_recovery_over_reverted_content(tmp_path, monkeypatch):
    session, canvas, commands = build(tmp_path)
    session.page_revision = lambda: repr(canvas.page)
    session.observe((info(),))
    assert session.select_target("one", 5001)
    canvas.page = page("saved")
    assert session.save_current()
    canvas.page = page("discarded-edit")
    with monkeypatch.context() as patch:
        def fail(*args, **kwargs):
            raise OSError("synthetic save failure")
        patch.setattr(session.store, "save", fail)
        assert not session.save_current()
    canvas.page = page("saved")
    assert session.retry_recovery()
    current = session.current
    assert session.store.load(current.document_id, current.slide_id).page == page("saved")
    assert not session.needs_recovery


def test_observing_does_not_implicitly_take_over_a_show(tmp_path):
    session, canvas, commands = build(tmp_path)
    session.observe((info(),), initial=True)
    assert session.current is None and not commands
    assert canvas.page == page("ordinary-canvas")


def test_navigation_is_bound_to_current_document_show_and_slide_id(tmp_path):
    session, canvas, commands = build(tmp_path)
    session.observe((info(),), initial=True)
    assert session.select_target("one", 5001)
    canvas.page = page("ppt301")
    command = session.navigate("next")
    assert command == commands[0]
    assert command.target.instance_key == "one"
    assert command.target.application_key == "app:one"
    assert command.target.process_id == 500 and command.target.show_hwnd == 5001
    assert command.expected_slide_id == 301
    assert session.store.load(session.current.document_id, 301).page == page("ppt301")
    assert session.current.slide_id == 301  # No optimistic ordinal-based switch.


def test_animation_step_on_same_slide_does_not_clear_ink(tmp_path):
    session, canvas, commands = build(tmp_path)
    session.observe((info(),))
    session.select_target("one", 5001)
    canvas.page = page("ink")
    loads = len(canvas.loads)
    session.observe((info(),))
    assert len(canvas.loads) == loads and canvas.page == page("ink")


def test_external_page_change_saves_old_slide_and_revisit_restores_it(tmp_path):
    session, canvas, commands = build(tmp_path)
    session.observe((info(),))
    session.select_target("one", 5001)
    canvas.page = page("301")
    session.observe((info(slide=901),))
    assert session.current.slide_id == 901
    canvas.page = page("901")
    session.observe((info(slide=301, slides=(901, 301)),))
    assert canvas.page == page("301")
    assert canvas.settled >= 3 and canvas.resets >= 3


def test_two_documents_with_same_slide_id_never_share_live_ink(tmp_path):
    session, canvas, commands = build(tmp_path)
    one, two = info(), info("two", hwnd=6001, pid=501)
    session.observe((one, two))
    session.select_target("one", 5001)
    canvas.page = page("one")
    session.select_target("two", 6001)
    assert not canvas.page["segments"]
    canvas.page = page("two")
    session.select_target("one", 5001)
    assert canvas.page == page("one")


def test_new_background_document_does_not_rebind_current_target(tmp_path):
    session, canvas, commands = build(tmp_path)
    session.observe((info(),))
    session.select_target("one", 5001)
    canvas.page = page("one")
    session.observe((info(), info("two", hwnd=6001, pid=501)))
    assert session.current.instance_key == "one" and canvas.page == page("one")


def test_changed_show_window_requires_explicit_rebinding(tmp_path):
    session, canvas, commands = build(tmp_path)
    session.observe((info(),))
    session.select_target("one", 5001)
    session.observe((info(hwnd=5002),))
    assert session.current is None
    assert session.navigate("next") is None and not commands


def test_end_show_only_sends_exit_view_and_restores_after_observed_end(tmp_path):
    session, canvas, commands = build(tmp_path)
    session.observe((info(),))
    session.select_target("one", 5001)
    canvas.page = page("last")
    command = session.end_show()
    assert command.operation == "end" and session.current is not None
    session.observe((info(hwnd=None),))
    assert session.current is None
    assert canvas.page == page("ordinary-canvas")


def test_failed_save_blocks_navigation_and_keeps_recoverable_ink(tmp_path, monkeypatch):
    session, canvas, commands = build(tmp_path)
    session.observe((info(),))
    session.select_target("one", 5001)
    canvas.page = page("unsaved")
    def fail(*args, **kwargs):
        raise OSError("synthetic failure")
    monkeypatch.setattr(session.store, "save", fail)
    assert session.navigate("next") is None
    assert not commands and session.current.slide_id == 301
    assert session.last_error == "ink_save_failed" and session.recovery_pages


def test_external_change_with_failed_save_suspends_instead_of_overlaying_wrong_slide(tmp_path, monkeypatch):
    session, canvas, commands = build(tmp_path)
    session.observe((info(),))
    session.select_target("one", 5001)
    canvas.page = page("recover-me")
    monkeypatch.setattr(session.store, "save", lambda *a, **k: (_ for _ in ()).throw(OSError()))
    session.observe((info(slide=901),))
    assert session.current is None and session.recovery_pages
    assert canvas.page == page("ordinary-canvas")


def test_reconnecting_after_failed_disconnect_save_keeps_the_latest_recovery_ink(tmp_path, monkeypatch):
    session, canvas, commands = build(tmp_path)
    session.observe((info(),))
    session.select_target("one", 5001)
    canvas.page = page("persisted-before")
    assert session.save_current()
    canvas.page = page("latest-unsaved")
    save = session.store.save
    monkeypatch.setattr(session.store, "save", lambda *a, **k: (_ for _ in ()).throw(OSError()))
    session.disconnect()
    assert session.recovery_pages
    monkeypatch.setattr(session.store, "save", save)
    assert session.select_target("one", 5001)
    assert canvas.page == page("latest-unsaved")
    assert session.save_current()
    assert not session.recovery_pages


def test_first_save_and_reopen_preserve_each_slide(tmp_path):
    session, canvas, commands = build(tmp_path)
    session.observe((info(),))
    session.select_target("one", 5001)
    document = session.current.document_id
    canvas.page = page("saved")
    saved_source = SourceIdentity("D:/synthetic/lesson.pptx", "a" * 64)
    session.observe((info(source=saved_source),))
    assert session.current.document_id == document
    session.observe(())
    session.observe((info("reopen", source=saved_source, hwnd=7001),))
    session.select_target("reopen", 7001)
    assert canvas.page == page("saved")


def test_saved_save_as_copies_ink_without_aliasing_documents(tmp_path):
    session, canvas, commands = build(tmp_path)
    source = SourceIdentity("D:/synthetic/original.pptx", "a" * 64)
    copy_source = SourceIdentity("D:/synthetic/copy.pptx", "a" * 64)
    session.observe((info(source=source),))
    session.select_target("one", 5001)
    old = session.current.document_id
    canvas.page = page("before-copy")
    session.observe((info(source=copy_source),))
    new = session.current.document_id
    assert old != new and canvas.page == page("before-copy")
    canvas.page = page("copy-only")
    session.save_current()
    assert session.store.load(old, 301).page == page("before-copy")
    assert session.store.load(new, 301).page == page("copy-only")


def test_jump_uses_slide_id_and_rejects_missing_destination(tmp_path):
    session, canvas, commands = build(tmp_path)
    session.observe((info(),))
    session.select_target("one", 5001)
    assert session.navigate("jump", 999) is None
    command = session.navigate("jump", 901)
    assert command.destination_slide_id == 901 and command.expected_slide_id == 301


def test_stale_results_do_not_clear_new_targets_pending_command(tmp_path):
    session, canvas, commands = build(tmp_path)
    session.observe((info(), info("two", hwnd=6001, pid=501)))
    session.select_target("one", 5001)
    old = session.navigate("next")
    session.select_target("two", 6001)
    new = session.navigate("next")
    session.command_result(ppt().PptCommandResult(old.request_id, "accepted"))
    assert session.pending_command == new
    session.command_result(ppt().PptCommandResult(new.request_id, "stale", "ppt_target_stale"))
    assert session.pending_command is None and session.last_error == "ppt_target_stale"


def test_open_notifications_reach_guard_without_selecting_a_show(tmp_path):
    class Guard:
        def __init__(self):
            self.calls = []
        def observe(self, instances, *, initial=False):
            self.calls.append((dict(instances), initial))
    guard = Guard()
    session, canvas, commands = build(tmp_path, guard=guard)
    session.observe((info(hwnd=None),), initial=True)
    session.observe((info(hwnd=None), info("two", hwnd=None, pid=501)))
    assert guard.calls == [({"one": 500}, True), ({"one": 500, "two": 501}, False)]
    assert session.current is None and not commands


@pytest.mark.parametrize("slides,current,hwnd", [((301, 301), 301, 5001), ((301,), 901, 5001), ((True,), True, 5001)])
def test_snapshot_rejects_ambiguous_or_invalid_slide_ids(slides, current, hwnd):
    with pytest.raises(ValueError):
        ppt().PresentationInfo("one", "app:one", 500, slides, None, current, hwnd)


@pytest.mark.parametrize("failure", ["copy", "index"])
def test_save_as_failure_preserves_binding_and_retry_copies_all_ink(tmp_path, monkeypatch, failure):
    import ppt_document
    session, canvas, commands = build(tmp_path)
    original = SourceIdentity("D:/synthetic/original.pptx", "a" * 64)
    copied = SourceIdentity("D:/synthetic/copied.pptx", "a" * 64)
    session.observe((info(source=original),))
    assert session.select_target("one", 5001)
    old = session.current.document_id
    canvas.page = page("slide301")
    session.observe((info(source=original, slide=901),))
    canvas.page = page("slide901")
    write = ppt_document.atomic_write_json
    def fail_write(target, record, *args, **kwargs):
        if failure == "copy" and record.get("document_id") not in (None, old) and record.get("slide_id") == 901:
            raise OSError("synthetic clone failure")
        if failure == "index" and copied.key in record.get("aliases", {}):
            raise OSError("synthetic index failure")
        return write(target, record, *args, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(ppt_document, "atomic_write_json", fail_write)
        session.observe((info(source=copied, slide=901),))
        assert session.registry.get("one").document_id == old
        reopened = DocumentRegistry(tmp_path / "index")
        assert copied.key not in reopened._aliases
        assert reopened.opened("original", original).document_id == old
        assert session.current is None
        assert not session.retry_recovery()
    assert session.retry_recovery()
    assert session.select_target("one", 5001)
    new = session.current.document_id
    assert old != new and canvas.page == page("slide901")
    for slide in (301, 901):
        assert session.store.load(new, slide).page == page(f"slide{slide}")
        assert session.store.load(old, slide).page == page(f"slide{slide}")
    canvas.page = page("copy-only")
    assert session.save_current()
    assert session.store.load(old, 901).page == page("slide901")
    assert not commands


def test_retry_captures_latest_active_ink_without_settling_input(tmp_path, monkeypatch):
    session, canvas, commands = build(tmp_path)
    session.observe((info(),))
    assert session.select_target("one", 5001)
    current = session.current
    canvas.page = page("older-recovery")
    with monkeypatch.context() as patch:
        patch.setattr(session.store, "save", lambda *a, **k: (_ for _ in ()).throw(OSError()))
        assert not session.save_current(settle=False)
    canvas.page = page("latest-live")
    settled = canvas.settled
    assert session.retry_recovery()
    assert session.store.load(current.document_id, current.slide_id).page == page("latest-live")
    assert canvas.settled == settled and not session.recovery_pages


def test_retry_cannot_unblock_a_conflicting_document_identity(tmp_path):
    session, canvas, commands = build(tmp_path)
    first = SourceIdentity("D:/synthetic/first.pptx", "a" * 64)
    second = SourceIdentity("D:/synthetic/second.pptx", "b" * 64)
    session.observe((info(source=first), info("two", source=second, hwnd=6001)))
    session.observe((info(source=second), info("two", source=second, hwnd=6001)))
    assert not session.retry_recovery()
    assert session.last_error == "ppt_document_binding_failed"
    assert not session.select_target("one", 5001)
    assert canvas.page == page("ordinary-canvas") and not commands


def test_save_as_flushes_recovered_pages_before_copying_a_detached_document(tmp_path, monkeypatch):
    session, canvas, commands = build(tmp_path)
    original = SourceIdentity("D:/synthetic/original.pptx", "a" * 64)
    copied = SourceIdentity("D:/synthetic/copied.pptx", "a" * 64)
    session.observe((info(source=original),))
    assert session.select_target("one", 5001)
    old = session.current.document_id
    canvas.page = page("latest-before-disconnect")
    with monkeypatch.context() as patch:
        patch.setattr(session.store, "save", lambda *a, **k: (_ for _ in ()).throw(OSError()))
        session.disconnect()
    assert session.recovery_pages
    session.observe((info(source=copied),))
    assert session.select_target("one", 5001)
    assert canvas.page == page("latest-before-disconnect")
    assert session.current.document_id != old and not session.recovery_pages
    assert session.store.load(old, 301).page == page("latest-before-disconnect")


def test_retry_does_not_unblock_an_unreadable_ink_page(tmp_path):
    session, canvas, commands = build(tmp_path)
    session.observe((info(),))
    document = session.registry.get("one").document_id
    session.store.save(document, 301, page("valid"), (960, 540))
    target = tmp_path / "ink" / document / "301.json"
    target.write_text("not JSON", encoding="utf-8")
    assert not session.select_target("one", 5001)
    assert not session.retry_recovery()
    assert session.last_error == "ppt_ink_load_failed"
    assert not session.select_target("one", 5001)
    assert target.read_text(encoding="utf-8") == "not JSON"
    assert canvas.page == page("ordinary-canvas")
