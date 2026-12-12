# SPDX-License-Identifier: GPL-3.0-or-later
"""Production canvas integration with synthetic Office snapshots, no desktop input."""
import importlib
import importlib.util
import uuid

import pytest
from PyQt6.QtCore import QLineF, QObject, QRect, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QPen
from PyQt6.QtWidgets import QApplication
import main
from ppt_document import SourceIdentity
from ppt_session import PresentationInfo, PptCommandResult


class Worker(QObject):
    snapshot_ready = pyqtSignal(object)
    command_finished = pyqtSignal(object)
    preview_ready = pyqtSignal(object)
    connection_error = pyqtSignal(str)
    def __init__(self):
        super().__init__()
        self.commands, self.previews, self.started, self.stopped = [], [], 0, 0
    def submit(self, value):
        self.commands.append(value)
    def request_preview(self, value):
        self.previews.append(value)
    def start(self):
        self.started += 1
    def stop(self, *, timeout=1):
        self.stopped += 1
        return True


def info(key="one", slide=301, hwnd=5001):
    return PresentationInfo(key, "app", 500, (301, 901),
        SourceIdentity("D:/synthetic/" + key + ".pptx", ("a" if key == "one" else "b") * 64),
        slide if hwnd else None, hwnd, (960, 540))


def add_ink(canvas, identifier, line=None):
    canvas.all_segments.append({"id": identifier, "pen": QPen(QColor("red"), 8),
                                "line": line or QLineF(400, 270, 560, 270)})
    canvas.mark_content_changed()


@pytest.fixture
def host(tmp_path):
    assert importlib.util.find_spec("ppt_integration"), "PPT canvas integration is not implemented"
    panel = main.ControlPanel()
    canvas = main.DrawingCanvas(panel)
    panel.canvas = canvas
    canvas.setGeometry(QRect(0, 0, 960, 540))
    add_ink(canvas, "normal")
    canvas.save_current_page()
    panel.project_dirty = False
    worker = Worker()
    host = importlib.import_module("ppt_integration").PptIntegration(panel,
                                storage_root=tmp_path / "ppt", worker=worker,
                                activate_show=lambda target: None,
                                screen_rect=lambda target: QRect(0, 0, 960, 540))
    panel.ppt = host
    yield host, panel, canvas, worker
    host.shutdown()


def test_construction_never_starts_office_or_changes_the_normal_document(host):
    controller, panel, canvas, worker = host
    assert not controller.active and not worker.started and not worker.commands
    assert [segment["id"] for segment in canvas.all_segments] == ["normal"]
    assert not any(window.isVisible() for window in controller.ui.windows)


def test_unique_show_attaches_and_disconnecting_restores_normal_ink_and_history(host):
    controller, panel, canvas, worker = host
    undo, redo = [{"marker": "normal undo"}], [{"marker": "normal redo"}]
    canvas.undo_stack, canvas.redo_stack = undo, redo
    original = canvas.document_signature()
    worker.snapshot_ready.emit((info(),))
    assert controller.active and not canvas.all_segments
    assert canvas.document_signature() == original
    assert not canvas.undo_stack and not canvas.redo_stack
    worker.snapshot_ready.emit(())
    assert not controller.active
    assert [segment["id"] for segment in canvas.all_segments] == ["normal"]
    assert canvas.undo_stack == undo and canvas.redo_stack == redo
    assert canvas.document_signature() == original
    assert not panel.project_dirty


def test_ppt_edits_and_autosave_never_overwrite_the_normal_whiteboard(host):
    controller, panel, canvas, worker = host
    original = canvas.serialized_document_pages()
    worker.snapshot_ready.emit((info(),))
    add_ink(canvas, "ppt-first")
    assert not panel.project_dirty
    canvas.save_current_page()
    assert canvas.serialized_document_pages() == original
    record = controller.session.store.load(controller.session.current.document_id, 301)
    assert record.page["segments"][0]["id"] == "ppt-first"


def test_next_waits_for_actual_slide_observation_and_restores_per_slide_ink(host):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    add_ink(canvas, "slide-one")
    controller.action("next", controller.ui.navigation[1].next_button)
    assert len(worker.commands) == 1 and controller.session.current.slide_id == 301
    assert worker.commands[0].target == info().target
    worker.command_finished.emit(PptCommandResult(worker.commands[0].request_id, "accepted"))
    assert controller.session.current.slide_id == 301
    worker.snapshot_ready.emit((info(slide=901),))
    assert not canvas.all_segments and controller.session.current.slide_id == 901
    add_ink(canvas, "slide-two")
    worker.snapshot_ready.emit((info(),))
    assert [segment["id"] for segment in canvas.all_segments] == ["slide-one"]


def test_multiple_shows_never_guess_a_target_and_explicit_switch_cannot_mix_documents(host):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(), info("two", hwnd=6001)))
    assert not controller.active
    assert controller.select_target("one", 5001)
    add_ink(canvas, "one")
    assert controller.select_target("two", 6001)
    assert not canvas.all_segments
    add_ink(canvas, "two")
    assert controller.select_target("one", 5001)
    assert [segment["id"] for segment in canvas.all_segments] == ["one"]


def test_either_toolbar_changes_one_real_canvas_and_keeps_both_highlights_in_sync(host):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    controller.ui.toolbars[1].buttons["eraser"].click()
    assert canvas.draw_state == "ERASER" and canvas.is_drawing_mode
    assert all(toolbar.buttons["eraser"].isChecked() for toolbar in controller.ui.toolbars)
    controller.ui.toolbars[0].buttons["pen"].click()
    assert canvas.draw_state in ("PEN", "MARKER", "LASER")
    assert all(toolbar.buttons["pen"].isChecked() for toolbar in controller.ui.toolbars)
    controller.ui.toolbars[1].buttons["mouse"].click()
    assert not canvas.is_drawing_mode
    assert all(toolbar.buttons["mouse"].isChecked() for toolbar in controller.ui.toolbars)


def test_ppt_end_button_only_submits_bound_end_and_does_not_close_product_windows(host):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    controller.ui.toolbars[0].buttons["end"].click()
    assert worker.commands[-1].operation == "end"
    assert controller.active and panel.lifecycle.state != main.LifecycleState.QUITTING
    worker.command_finished.emit(PptCommandResult(worker.commands[-1].request_id, "accepted"))
    worker.snapshot_ready.emit((info(hwnd=None),))
    assert not controller.active
    assert canvas.all_segments[0]["id"] == "normal"


def test_more_contains_each_existing_non_primary_entry_and_no_app_close(host):
    controller, panel, canvas, worker = host
    keys = [action.data() for action in controller.ui.more_menu.actions()]
    expected = {key for key, *_ in panel.ICON_ACTIONS + panel.ICON_WB_ACTIONS}
    expected -= {"mode", "pen", "eraser", "close"}
    assert expected.issubset(keys) and len(keys) == len(set(keys))
    assert "close" not in keys


def test_ppt_submenus_anchor_to_the_right_or_left_toolbar_not_the_hidden_normal_bar(host):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    right = controller.ui.toolbars[1].buttons["pen"]
    controller.action("pen", right)
    assert panel._menu_anchor is right
    assert panel.menu_panel.geometry().right() < controller.ui.toolbars[1].x()
    assert not panel.toolbar_window.isVisible() and not panel.logo_window.isVisible()
    left = controller.ui.toolbars[0].buttons["eraser"]
    controller.action("eraser", left)  # first press selects the eraser
    controller.action("eraser", left)  # second press opens its existing settings
    assert panel._menu_anchor is left
    assert panel.menu_panel.x() >= controller.ui.toolbars[0].geometry().right()


def test_preview_uses_the_same_canvas_draw_content_at_screen_coordinates(host, monkeypatch):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    canvas.resize(960, 540)
    add_ink(canvas, "preview", QLineF(400, 270, 560, 270))
    calls = []
    draw = canvas.draw_content
    def record(painter, segments, *args):
        calls.append([segment["id"] for segment in segments])
        return draw(painter, segments, *args)
    monkeypatch.setattr(canvas, "draw_content", record)
    background = QImage(260, 146, QImage.Format.Format_ARGB32)
    background.fill(QColor("white"))
    image = controller.render_preview(background)
    assert calls == [["preview"]]
    center = image.pixelColor(image.width() // 2, image.height() // 2)
    assert center.red() > 180 and center.green() < 100
    assert image.pixelColor(10, 10) == QColor("white")


def test_hidden_lifecycle_never_resurrects_ppt_controls_from_late_snapshots(host):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    panel.lifecycle.state = main.LifecycleState.HIDDEN
    controller.ui.hide()
    worker.snapshot_ready.emit((info(slide=901),))
    assert not any(window.isVisible() for window in controller.ui.windows)
    assert controller.shutdown()


def test_shutdown_flushes_slide_ink_stops_worker_and_restores_normal_page(host):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    current = controller.session.current
    add_ink(canvas, "last-ink")
    assert controller.shutdown() and worker.stopped == 1
    assert controller.session.store.load(current.document_id, current.slide_id).page["segments"][0]["id"] == "last-ink"
    assert canvas.all_segments[0]["id"] == "normal"


def test_optional_shutdown_hook_waits_for_ppt_worker_without_starting_another(host, monkeypatch):
    controller, panel, canvas, worker = host
    monkeypatch.setattr(controller, "shutdown", lambda: False)
    assert panel.prepare_optional_workers_shutdown() is False
    assert not worker.started


def test_ppt_viewport_fits_the_slide_without_mutating_geometry_or_becoming_roaming(host):
    from PyQt6.QtCore import QPointF
    controller, panel, canvas, worker = host
    controller._screen_rect = lambda target: QRect(0, 0, 1920, 1080)
    worker.snapshot_ready.emit((info(),))
    assert canvas.to_document(QPointF(960, 540)) == QPointF(480, 270)
    assert not canvas.is_roaming and canvas._mouse_passthrough
    add_ink(canvas, "slide-space", QLineF(400, 270, 560, 270))
    assert controller.save_current_page()
    record = controller.session.store.load(controller.session.current.document_id, 301)
    assert record.viewport == (960, 540)
    assert record.page["segments"][0]["p1"] == [400.0, 270.0]
    worker.snapshot_ready.emit(())
    assert canvas.geometry() == QRect(0, 0, 960, 540)
    assert not canvas.whiteboard_mode


def test_com_failure_restores_normal_document_and_fresh_snapshot_can_reconnect(host):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    current = controller.session.current
    add_ink(canvas, "before-com-failure")
    worker.connection_error.emit("ppt_poll_unavailable")
    assert not controller.active
    assert [segment["id"] for segment in canvas.all_segments] == ["normal"]
    assert not any(window.isVisible() for window in controller.ui.windows)
    assert controller.session.store.load(current.document_id, 301).page["segments"][0]["id"] == "before-com-failure"
    worker.snapshot_ready.emit((info(),))
    assert controller.active
    assert [segment["id"] for segment in canvas.all_segments] == ["before-com-failure"]


def test_preview_preserves_screen_and_slide_aspect_when_monitor_is_not_widescreen(host):
    controller, panel, canvas, worker = host
    controller._screen_rect = lambda target: QRect(0, 0, 1000, 1000)
    worker.snapshot_ready.emit((info(),))
    add_ink(canvas, "left-quarter", QLineF(240, 265, 240, 275))
    background = QImage(960, 540, QImage.Format.Format_ARGB32)
    background.fill(QColor("white"))
    image = controller.render_preview(background)
    # A square screen fits into the central 146x146 region (x=57..203).
    # Slide x=240 maps to screen x=250 and thus preview x=93.5.
    assert image.pixelColor(93, 73).red() > 180
    assert image.pixelColor(93, 73).green() < 100
    assert image.pixelColor(65, 73) == QColor("white")
    assert image.pixelColor(10, 73) == QColor("black")


def test_tools_menu_can_choose_an_explicit_target_when_multiple_shows_are_open(host):
    from PyQt6.QtWidgets import QPushButton
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(), info("two", hwnd=6001)))
    panel.show_only_sub(panel.tools_sub)
    button = next((button for button in panel.tools_sub.findChildren(QPushButton)
                   if button.text() == main.tr("ppt_choose_target")), None)
    assert button is not None, "Ambiguous presentations need a reachable selection entry"
    button.click()
    assert controller._target_menu.isVisible()
    assert controller._target_menu in panel.lifecycle.teaching_windows()
    controller._target_menu.actions()[1].trigger()
    assert controller.session.current.instance_key == "two"
    assert not controller._target_menu.isVisible()


def test_successful_guard_action_keeps_the_ppt_canvas_out_of_normal_whiteboard_mode(host):
    from software_guard import Outcome, OutcomeStatus, TARGET_BY_ID
    from software_guard_integration import restore_after_guard
    controller, panel, canvas, worker = host
    original = canvas.serialized_document_pages()
    worker.snapshot_ready.emit((info(),))
    add_ink(canvas, "ppt-survives-guard")
    assert restore_after_guard(panel, TARGET_BY_ID["seewo_whiteboard5"],
                               Outcome(OutcomeStatus.SUCCESS), "whiteboard")
    assert controller.active and not canvas.whiteboard_mode
    assert canvas.serialized_document_pages() == original


def test_disconnect_hides_submenus_and_slide_switch_clears_stale_preview(host):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    image = QImage(260, 146, QImage.Format.Format_ARGB32)
    image.fill(QColor("blue"))
    controller.ui.set_image(image)
    worker.snapshot_ready.emit((info(slide=901),))
    assert all(preview.page_list.item(1).icon().isNull() for preview in controller.ui.previews)
    controller.action("pen", controller.ui.toolbars[0].buttons["pen"])
    assert panel.menu_panel.isVisible()
    worker.snapshot_ready.emit(())
    assert not panel.menu_panel.isVisible()


def test_periodic_save_preserves_text_editing_until_actual_slide_change(host):
    from PyQt6.QtCore import QPointF
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    panel.set_tool("TEXT", panel.btn_text)
    item = canvas.create_text_item(QPointF(100, 100), text="Synthetic typing")
    canvas.begin_text_edit(item)
    assert canvas.editing_text_id == item["id"]
    assert panel.text_panel.isVisible()
    controller._save_timer.timeout.emit()
    assert canvas.editing_text_id == item["id"]
    assert panel.text_panel.isVisible()
    saved = controller.session.store.load(controller.session.current.document_id, 301)
    assert saved.page["texts"][0]["text"] == "Synthetic typing"
    worker.snapshot_ready.emit((info(slide=901),))
    assert canvas.editing_text_id is None
    assert not panel.text_panel.isVisible()


@pytest.mark.parametrize("already_whiteboard", [False, True])
def test_secondary_whiteboard_entry_restores_normal_page_before_mutating_it(host, already_whiteboard):
    controller, panel, canvas, worker = host
    if already_whiteboard:
        canvas.enter_whiteboard()
    worker.snapshot_ready.emit((info(),))
    current = controller.session.current
    add_ink(canvas, "ppt-only")
    canvas.enter_whiteboard()
    assert not controller.active
    assert canvas.whiteboard_mode
    assert [segment["id"] for segment in canvas.all_segments] == ["normal"]
    assert [segment["id"] for segment in canvas.pages[canvas.current_page]["segments"]] == ["normal"]
    record = controller.session.store.load(current.document_id, current.slide_id)
    assert [segment["id"] for segment in record.page["segments"]] == ["ppt-only"]


@pytest.mark.parametrize("closed", [False, True])
def test_failed_external_change_has_reachable_retry_even_after_show_closes(host, monkeypatch, closed):
    controller, panel, canvas, worker = host
    original = canvas.serialized_document_pages()
    worker.snapshot_ready.emit((info(),))
    current = controller.session.current
    add_ink(canvas, "recover-after-change")
    with monkeypatch.context() as patch:
        patch.setattr(controller.session.store, "save", lambda *a, **k: (_ for _ in ()).throw(OSError()))
        worker.snapshot_ready.emit((info(slide=901),))
    assert not controller.active and controller.session.recovery_pages
    if closed:
        worker.snapshot_ready.emit(())
    controller.choose_target()
    retry = next((action for action in controller._target_menu.actions()
                  if action.data() == "ppt_retry_save"), None)
    assert retry is not None and retry.isEnabled()
    retry.trigger()
    assert not controller.session.recovery_pages and not controller.active
    assert controller.session.store.load(current.document_id, 301).page["segments"][0]["id"] == "recover-after-change"
    assert canvas.serialized_document_pages() == original
    assert [segment["id"] for segment in canvas.all_segments] == ["normal"]
    if not closed:
        assert controller.select_target("one", 5001)
        assert controller.session.current.slide_id == 901
        worker.snapshot_ready.emit((info(),))
        assert [segment["id"] for segment in canvas.all_segments] == ["recover-after-change"]
    assert not worker.commands


def test_more_retry_saves_live_text_and_clears_failure_hint(host, monkeypatch):
    from PyQt6.QtCore import QPointF
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    panel.set_tool("TEXT", panel.btn_text)
    item = canvas.create_text_item(QPointF(100, 100), text="before failure")
    canvas.begin_text_edit(item)
    with monkeypatch.context() as patch:
        patch.setattr(controller.session.store, "save", lambda *a, **k: (_ for _ in ()).throw(OSError()))
        assert not controller.save_current_page()
    item["text"] = "latest typing"
    retry = next((action for action in controller.ui.more_menu.actions()
                  if action.data() == "ppt_retry_save"), None)
    assert retry is not None and retry.isEnabled()
    retry.trigger()
    assert canvas.editing_text_id == item["id"] and panel.text_panel.isVisible()
    assert not controller.session.recovery_pages
    assert all(nav.page_button.toolTip() == main.tr("page_list") for nav in controller.ui.navigation)
    saved = controller.session.store.load(controller.session.current.document_id, 301)
    assert saved.page["texts"][0]["text"] == "latest typing"


def test_autosave_success_clears_previous_failure_hint(host, monkeypatch):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    add_ink(canvas, "recovered-on-autosave")
    with monkeypatch.context() as patch:
        patch.setattr(controller.session.store, "save", lambda *a, **k: (_ for _ in ()).throw(OSError()))
        assert not controller.save_current_page()
    assert all(main.tr("ppt_ink_retry_needed") in nav.page_button.toolTip() for nav in controller.ui.navigation)
    assert controller.save_current_page()
    assert all(nav.page_button.toolTip() == main.tr("page_list") for nav in controller.ui.navigation)
    assert not controller.session.last_error


def test_retry_failure_keeps_action_and_recovery_available(host, monkeypatch):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    add_ink(canvas, "still-unsaved")
    with monkeypatch.context() as patch:
        patch.setattr(controller.session.store, "save", lambda *a, **k: (_ for _ in ()).throw(OSError()))
        worker.snapshot_ready.emit((info(slide=901),))
        controller.choose_target()
        retry = next(action for action in controller._target_menu.actions() if action.data() == "ppt_retry_save")
        retry.trigger()
        assert retry.isEnabled() and controller.session.recovery_pages
        assert not controller.active and controller.last_error == "ink_save_failed"
    retry.trigger()
    assert not retry.isEnabled() and not controller.session.recovery_pages
    assert not controller.last_error and not controller.active


def test_retry_is_inert_while_backgrounded(host, monkeypatch):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    add_ink(canvas, "pending-in-background")
    with monkeypatch.context() as patch:
        patch.setattr(controller.session.store, "save", lambda *a, **k: (_ for _ in ()).throw(OSError()))
        assert not controller.save_current_page()
    recovery = controller.session.recovery_pages
    panel.lifecycle.state = main.LifecycleState.HIDDEN
    assert not controller.retry_save()
    assert controller.session.recovery_pages == recovery
    assert not worker.commands


def test_shutdown_flushes_ink_without_requiring_resolution_of_identity_conflicts(host):
    from dataclasses import replace
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    old = controller.session.current.document_id
    add_ink(canvas, "preserved-original")
    other = info("two", hwnd=6001)
    worker.snapshot_ready.emit((info(), other))
    worker.snapshot_ready.emit((replace(info(), source=other.source), other))
    assert not controller.active
    assert not controller.session.retry_recovery()
    assert controller.shutdown(), "Safely saved ink must not trap application exit on an unrelated identity conflict"
    assert worker.stopped == 1
    assert controller.session.store.load(old, 301).page["segments"][0]["id"] == "preserved-original"
    assert canvas.all_segments[0]["id"] == "normal"


def test_shutdown_still_refuses_to_discard_unsaved_recovery(host, monkeypatch):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    old = controller.session.current.document_id
    add_ink(canvas, "must-not-be-discarded")
    with monkeypatch.context() as patch:
        patch.setattr(controller.session.store, "save", lambda *a, **k: (_ for _ in ()).throw(OSError()))
        worker.snapshot_ready.emit((info(slide=901),))
        assert not controller.shutdown()
        assert not worker.stopped and controller.session.recovery_pages
    assert controller.shutdown() and worker.stopped == 1
    assert controller.session.store.load(old, 301).page["segments"][0]["id"] == "must-not-be-discarded"


def test_idle_ppt_connection_errors_do_not_close_an_ordinary_submenu(host, monkeypatch):
    from PyQt6.QtTest import QTest
    controller, panel, canvas, worker = host
    monkeypatch.setattr(main, "client_area_animations_enabled", lambda: True)
    panel.set_submenu_animations_enabled(True, persist=False)
    panel.handle_annotate_click()
    assert panel.menu_panel.isVisible() and panel.annotate_sub.isVisible()
    assert panel._menu_open_animation is not None
    QTest.qWait(50)  # Reproduce the connection error during the opening animation.
    original = canvas.serialized_document_pages()
    for _ in range(3):
        worker.connection_error.emit("ppt_poll_unavailable")
        assert panel.menu_panel.isVisible() and panel.annotate_sub.isVisible()
    QTest.qWait(180)
    assert panel._menu_open_animation is None
    assert panel.menu_panel.isVisible() and panel.annotate_sub.isVisible()
    assert canvas.serialized_document_pages() == original
    assert not controller.active


def test_repeated_connection_errors_leave_restored_normal_submenus_open(host):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    add_ink(canvas, "before-disconnect")
    worker.connection_error.emit("ppt_poll_unavailable")
    assert not controller.active
    panel.handle_annotate_click()
    assert panel.menu_panel.isVisible() and panel.annotate_sub.isVisible()
    worker.connection_error.emit("ppt_poll_unavailable")
    assert panel.menu_panel.isVisible() and panel.annotate_sub.isVisible()
    assert [segment["id"] for segment in canvas.all_segments] == ["normal"]


@pytest.mark.parametrize("screen_height,scrolls", [(480, False), (540, False), (720, False), (360, True)])
def test_more_expands_one_column_in_the_shared_menu_and_closes_on_tool_selection(host, monkeypatch,
                                                                               screen_height, scrolls):
    from PyQt6.QtWidgets import QMenu, QScrollArea, QToolButton
    controller, panel, canvas, worker = host
    screen = QRect(0, 0, 960, screen_height)
    monkeypatch.setattr(controller, "_screen_rect", lambda target: screen)
    panel.apply_theme()
    worker.snapshot_ready.emit((info(),))
    panel.set_submenu_animations_enabled(False, persist=False)
    right = controller.ui.toolbars[1].buttons["more"]
    controller.action("more", right)
    QApplication.processEvents()
    more = controller.ui.more_menu
    assert not isinstance(more, QMenu)
    buttons = [more.column.itemAt(i).widget() for i in range(more.column.count())]
    assert len({button.x() for button in buttons}) == 1
    assert len({button.y() for button in buttons}) == len(buttons)
    assert more.findChild(QScrollArea) is not None
    assert more.width() <= 54 if scrolls else more.width() <= 42
    assert all(button.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
               and 26 <= button.width() <= 32 and 26 <= button.height() <= 32 and button.toolTip()
               for button in buttons)
    assert more.parentWidget() is panel.menu_panel
    viewport = more.scroll.viewport()
    assert viewport.width() >= buttons[0].width()
    assert (more.scroll.verticalScrollBar().maximum() > 0) == scrolls
    if scrolls:
        more.scroll.ensureWidgetVisible(buttons[-1], 0, 0)
    assert viewport.rect().contains(QRect(buttons[-1].mapTo(viewport, buttons[-1].rect().topLeft()),
                                         buttons[-1].size()))
    more.scroll.verticalScrollBar().setValue(0)
    assert screen.contains(panel.menu_panel.geometry())
    assert not any(panel.menu_panel.geometry().intersects(nav.geometry()) for nav in controller.ui.navigation)
    assert panel._menu_anchor is right and more.isVisible()
    assert panel.menu_panel.geometry().right() < controller.ui.toolbars[1].x()
    button = next(b for b in buttons if b.defaultAction().data() == "shape")
    button.click()
    assert not more.isVisible()
    assert canvas.draw_state == "SHAPE"
    controller.action("more", right)
    controller.action("more", right)
    assert not panel.menu_panel.isVisible()


def test_ppt_background_alpha_preserves_opaque_controls_and_restores_normal_mode(host):
    controller, panel, canvas, worker = host
    panel.set_ui_opacity(100, persist=False)
    worker.snapshot_ready.emit((info(),))
    controller.action("pen", controller.ui.toolbars[0].buttons["pen"])
    panel.apply_window_opacity()
    assert 0.7 < panel.menu_panel.windowOpacity() < 0.95
    assert all(w.windowOpacity() == 1.0 and abs(w.material_layer.alpha-.86)<.01
               for w in (*controller.ui.toolbars, *controller.ui.previews))
    assert all(nav.windowOpacity()==1.0 and nav.material_layer.alpha==.6 for nav in controller.ui.navigation)
    panel.set_ui_opacity(65, persist=False)
    assert abs(panel.menu_panel.windowOpacity() - .65) < .01
    assert all(nav.windowOpacity()==1.0 and nav.material_layer.alpha==.6 for nav in controller.ui.navigation)
    panel.set_ui_opacity(50, persist=False)
    assert all(nav.windowOpacity()==1.0 and nav.material_layer.alpha==.5 for nav in controller.ui.navigation)
    worker.snapshot_ready.emit(())
    panel.set_ui_opacity(100, persist=False)
    assert panel.menu_panel.windowOpacity() == 1.0
    assert canvas.windowOpacity() == 1.0


def test_overview_requests_each_visible_slide_and_preserves_live_ink(host):
    from PyQt6.QtCore import QBuffer, QIODevice
    from ppt_com import PptPreviewResult
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    add_ink(canvas, "only-current")
    controller.ui.navigation[0].page_button.click()
    QApplication.processEvents()
    background = QImage(260, 146, QImage.Format.Format_ARGB32)
    background.fill(QColor("white"))
    buffer = QBuffer(); buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    background.save(buffer, "PNG")
    for _ in range(3):
        request = controller._preview_request
        if request is not None:
            worker.preview_ready.emit(PptPreviewResult(request.request_id, request.target,
                request.slide_id, bytes(buffer.data())))
    assert {request.slide_id for request in worker.previews} == {301, 901}
    assert canvas.all_segments[0]["id"] == "only-current"
    assert controller.session.current.slide_id == 301 and not worker.commands
    for preview in controller.ui.previews:
        assert all(not preview.page_list.item(i).icon().isNull() for i in range(2))


def test_other_slide_preview_renders_its_saved_ink_without_borrowing_live_ink(host):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    add_ink(canvas, "live-red")
    page = main.serialize_page(canvas.capture_page())
    page["segments"][0].update(id="saved-blue", color="#0000ff", p1=[200., 135.], p2=[280., 135.])
    controller.session.store.save(controller.session.current.document_id, 901, page, (480, 270))
    background = QImage(260, 146, QImage.Format.Format_ARGB32)
    background.fill(QColor("white"))
    preview = controller.render_preview(background, 901)
    center = preview.pixelColor(130, 73)
    assert center.blue() > 200 and center.red() < 80
    assert canvas.all_segments[0]["id"] == "live-red"
    assert canvas.all_segments[0]["pen"].color() == QColor("red")
    assert not worker.commands and controller.session.current.slide_id == 301


@pytest.mark.parametrize("side", [0, 1])
def test_more_uses_normal_open_animation_from_either_side(host, monkeypatch, side):
    from PyQt6.QtCore import QElapsedTimer
    from PyQt6.QtTest import QTest
    controller, panel, canvas, worker = host
    monkeypatch.setattr(main, "client_area_animations_enabled", lambda: True)
    worker.snapshot_ready.emit((info(),))
    panel.set_submenu_animations_enabled(True, persist=False)
    controller.action("more", controller.ui.toolbars[side].buttons["more"])
    assert panel._menu_open_animation is not None
    timer = QElapsedTimer(); timer.start()
    while panel._menu_open_animation is not None and timer.elapsed() < 3000:
        QTest.qWait(10)
    assert panel._menu_open_animation is None and controller.ui.more_menu.isVisible()
    assert not panel.logo_window.isVisible() and not panel.toolbar_window.isVisible()
    assert QRect(0, 0, 960, 540).contains(panel.menu_panel.geometry())
    assert all(not panel.menu_panel.geometry().intersects(nav.geometry())
               for nav in controller.ui.navigation)


def test_preview_order_change_repopulates_cached_thumbnails_without_reexport(host):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    controller.ui.navigation[0].page_button.click()
    image = QImage(260, 146, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    controller._preview_backgrounds.update({301: image, 901: image})
    controller._refresh_preview()
    before = len(worker.previews)
    original = info()
    reordered = PresentationInfo(original.instance_key, original.application_key, original.process_id,
        (901, 301), original.source, 301, original.show_hwnd, original.slide_size)
    worker.snapshot_ready.emit((reordered,))
    for preview in controller.ui.previews:
        assert preview.page_list.item(0).data(Qt.ItemDataRole.UserRole) == 901
        assert all(not preview.page_list.item(i).icon().isNull() for i in range(2))
    assert len(worker.previews) == before


def named_whiteboard(canvas):
    canvas.enter_whiteboard()
    canvas.rename_page(0, "Board A")
    for name in ("Board B", "Board C"):
        canvas.new_page()
        add_ink(canvas, name)
        canvas.rename_page(canvas.current_page, name)
    canvas.save_current_page()


def preview_result(request, color):
    from PyQt6.QtCore import QBuffer, QIODevice
    from ppt_com import PptPreviewResult
    image = QImage(260, 146, QImage.Format.Format_ARGB32)
    image.fill(QColor(color))
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    assert image.save(buffer, "PNG")
    return PptPreviewResult(request.request_id, request.target,
                            request.slide_id, bytes(buffer.data()))


@pytest.mark.parametrize("started_in_whiteboard", [False, True])
@pytest.mark.parametrize("action", ["whiteboard", "ppt_return"])
def test_ppt_board_entries_always_open_the_normal_board_preview(host, started_in_whiteboard, action):
    controller, panel, canvas, worker = host
    named_whiteboard(canvas)
    if not started_in_whiteboard:
        canvas.exit_whiteboard()
    worker.snapshot_ready.emit((info(),))
    add_ink(canvas, "ppt-only")
    controller.ui.navigation[0].page_button.click()
    pending = controller._preview_request
    assert pending is not None

    controller.action(action)
    assert not controller.active and canvas.whiteboard_mode
    assert canvas.current_page == 2
    assert [segment["id"] for segment in canvas.all_segments] == ["Board C"]
    assert not controller._preview_timer.isActive()
    assert all(not window.isVisible() and window.page_list.count() == 0
               for window in controller.ui.previews)
    panel.toggle_thumbnail_panel()
    assert panel.thumbnail_panel.isVisible()
    assert [panel.thumbnail_list.item(i).text() for i in range(3)] == ["Board A", "Board B", "Board C"]
    worker.preview_ready.emit(preview_result(pending, "magenta"))
    worker.snapshot_ready.emit((info(),))  # The native show keeps running while using the board.
    assert not controller.active and panel.thumbnail_panel.isVisible()
    assert not controller._preview_backgrounds and not worker.commands


def test_board_and_ppt_overviews_keep_page_ids_ink_and_navigation_separate(host):
    controller, panel, canvas, worker = host
    named_whiteboard(canvas)
    original = canvas.serialized_document_pages()
    board_ids = [page["page_id"] for page in canvas.pages]
    panel.toggle_thumbnail_panel()
    assert panel.thumbnail_panel.isVisible() and panel._thumbnail_live_timer.isActive()
    board_icons = [panel.thumbnail_list.item(i).icon().cacheKey() for i in range(3)]

    worker.snapshot_ready.emit((info(),))
    assert not panel.thumbnail_panel.isVisible() and not panel._thumbnail_live_timer.isActive()
    add_ink(canvas, "ppt-first")
    panel.thumbnail_list.setCurrentRow(0)  # A stale board selection must not replace PPT ink.
    assert canvas.current_page == 2 and canvas.all_segments[0]["id"] == "ppt-first"
    controller.ui.navigation[0].page_button.click()
    worker.preview_ready.emit(preview_result(controller._preview_request, "blue"))
    for window in controller.ui.previews:
        assert window.page_list is not panel.thumbnail_list
        assert [window.page_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(2)] == [301, 901]
        assert window.page_list.item(0).icon().pixmap(260, 146).toImage().pixelColor(10, 10) == QColor("blue")
    assert [panel.thumbnail_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(3)] == board_ids
    assert [panel.thumbnail_list.item(i).icon().cacheKey() for i in range(3)] == board_icons
    controller.ui.previews[0].page_list.setCurrentRow(1)
    assert len(worker.commands) == 1
    command = worker.commands[0]
    assert command.operation == "jump" and command.destination_slide_id == 901
    assert command.target == info().target
    worker.snapshot_ready.emit((info(slide=901),))
    add_ink(canvas, "ppt-second")
    late = controller._preview_request
    assert late is not None
    assert canvas.serialized_document_pages() == original

    controller.action("whiteboard")
    panel.toggle_thumbnail_panel()
    panel.thumbnail_list.setCurrentRow(0)
    assert canvas.current_page == 0 and canvas.all_segments[0]["id"] == "normal"
    worker.preview_ready.emit(preview_result(late, "magenta"))
    assert len(worker.commands) == 1 and not controller._preview_backgrounds
    add_ink(canvas, "board-after-ppt")
    board_after = canvas.serialized_document_pages()
    assert controller.select_target("one", 5001)
    assert not panel.thumbnail_panel.isVisible() and not panel._thumbnail_live_timer.isActive()
    assert canvas.all_segments[0]["id"] == "ppt-second"
    assert canvas.serialized_document_pages() == board_after
    controller.ui.navigation[1].page_button.click()
    pending = controller._preview_request
    worker.preview_ready.emit(preview_result(late, "magenta"))
    assert controller._preview_request is pending and not controller._preview_backgrounds
    worker.preview_ready.emit(preview_result(pending, "green"))
    assert controller._preview_backgrounds[901].pixelColor(10, 10) == QColor("green")
    controller.detach()
    assert [segment["id"] for segment in canvas.all_segments] == ["normal", "board-after-ppt"]


def test_hidden_board_preview_refresh_cannot_borrow_ppt_live_page_metadata(host):
    controller, panel, canvas, worker = host
    named_whiteboard(canvas)
    panel.toggle_thumbnail_panel()
    labels = [panel.thumbnail_list.item(i).text() for i in range(3)]
    signature = panel._thumbnail_signature
    worker.snapshot_ready.emit((info(),))
    canvas._page_name = "PPT only"
    add_ink(canvas, "ppt-only")
    panel.refresh_page_thumbnails(force=True)
    assert [panel.thumbnail_list.item(i).text() for i in range(3)] == labels
    assert panel._thumbnail_signature == signature


def test_ppt_documents_with_identical_slide_ids_do_not_share_preview_images(host):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(), info("two", hwnd=6001)))
    assert controller.select_target("one", 5001)
    controller.ui.navigation[0].page_button.click()
    worker.preview_ready.emit(preview_result(controller._preview_request, "blue"))
    stale = controller._preview_request
    assert stale is not None
    assert controller.select_target("two", 6001)
    pending = controller._preview_request
    assert pending is not None and pending.target == info("two", hwnd=6001).target
    assert not controller._preview_backgrounds
    assert all(window.page_list.item(0).icon().isNull() for window in controller.ui.previews)
    worker.preview_ready.emit(preview_result(stale, "magenta"))
    assert controller._preview_request is pending and not controller._preview_backgrounds
    worker.preview_ready.emit(preview_result(pending, "green"))
    assert controller._preview_backgrounds[301].pixelColor(10, 10) == QColor("green")
    assert all(window.page_list.item(0).icon().pixmap(260, 146).toImage().pixelColor(10, 10) == QColor("green")
               for window in controller.ui.previews)
    assert not worker.commands


def test_animation_snapshots_update_both_rails_without_reloading_ink_or_changing_page(host):
    from dataclasses import replace
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((replace(info(), click_index=0, click_count=4),))
    add_ink(canvas, "during-animation")
    worker.snapshot_ready.emit((replace(info(), click_index=2, click_count=4),))
    for nav in controller.ui.navigation:
        nav.progress_animation.setCurrentTime(nav.progress_animation.duration())
        assert nav.progress == .5 and nav.page_button.text() == "1/2"
    assert controller.session.current.slide_id == 301
    assert canvas.all_segments[0]["id"] == "during-animation" and not worker.commands
    worker.snapshot_ready.emit((replace(info(slide=901), click_index=0, click_count=2),))
    assert all(nav.progress == 0 and nav.page_button.text() == "2/2" for nav in controller.ui.navigation)
    worker.snapshot_ready.emit(())
    assert all(nav.progress is None for nav in controller.ui.navigation)


@pytest.mark.parametrize("scheme,theme", [("classic", "dark"), ("graphite_teal", "light")])
@pytest.mark.parametrize("tool,glyph,color_attr", [("fountain", "fountain", "pen_color"),
    ("marker", "highlighter", "marker_color"), ("laser", "laser", "laser_color")])
def test_ppt_pen_buttons_follow_style_color_and_theme_without_resizing(host, scheme, theme,
                                                                    tool, glyph, color_attr):
    from PyQt6.QtGui import QIcon
    controller, panel, canvas, worker = host
    panel.color_scheme, panel.theme_name = scheme, theme
    panel.theme = panel.theme_for(theme, scheme)
    panel.apply_theme()
    panel.set_submenu_animations_enabled(False, persist=False)
    worker.snapshot_ready.emit((info(),))
    if tool == "fountain":
        panel.choose_pen_style(tool)
    elif tool == "marker":
        panel.choose_marker_tool()
    else:
        panel.choose_laser_tool()
    buttons = [toolbar.buttons["pen"] for toolbar in controller.ui.toolbars]
    size = buttons[0].size()
    def assert_badges(color):
        images = [button.icon().pixmap(40, 40, QIcon.Mode.Normal, QIcon.State.On).toImage()
                  for button in buttons]
        assert images[0] == images[1]
        for button, image in zip(buttons, images):
            assert button.property("icon_name") == glyph
            assert button.size() == size and button.isChecked()
            assert any(image.pixelColor(x, y).name() == color for x in range(image.width())
                       for y in range(image.height()))
    setattr(canvas, color_attr, QColor("#13579b"))
    panel.refresh_annotate_badge()
    assert_badges("#13579b")
    keys = [button.icon().cacheKey() for button in buttons]
    controller.sync_ui()
    assert [button.icon().cacheKey() for button in buttons] == keys
    panel.apply_theme()
    assert_badges("#13579b")
    setattr(canvas, color_attr, QColor("#d42743"))
    panel.refresh_annotate_badge()
    assert_badges("#d42743")
    assert not worker.commands


def test_more_uses_registered_symbols_and_save_does_not_look_like_settings(host):
    from ui_icons import _DRAWERS
    controller, panel, canvas, worker = host
    more = controller.ui.more_menu
    buttons = [more.column.itemAt(i).widget() for i in range(more.column.count())]
    assert all(button.property("icon_name") in _DRAWERS for button in buttons)
    actions = {action.data(): action for action in more.actions()}
    assert list(actions).count("settings") == 1
    assert actions["ppt_retry_save"].icon().pixmap(40, 40).toImage() != actions["settings"].icon().pixmap(40, 40).toImage()


def test_ppt_entry_stops_previous_laser_and_exit_resumes_the_restored_tool(host):
    from PyQt6.QtCore import QPointF
    controller, panel, canvas, worker = host
    panel.set_tool("LASER", panel.btn_pen)
    canvas.laser_trail = [(QPointF(25, 25), 1.0)]
    assert panel._laser_fade.isActive()
    worker.snapshot_ready.emit((info(),))
    assert not panel._laser_fade.isActive() and not canvas.laser_trail
    assert canvas._mouse_passthrough
    assert all(toolbar.buttons["mouse"].isChecked() for toolbar in controller.ui.toolbars)
    controller.ui.toolbars[0].buttons["eraser"].click()
    worker.snapshot_ready.emit(())
    assert canvas.draw_state == "LASER" and canvas.is_drawing_mode
    assert panel._laser_fade.isActive() and not canvas._mouse_passthrough
    assert panel.icon_buttons["pen"].property("icon_name") == "laser"
    assert panel.icon_buttons["pen"].objectName() == "IconBtnActive"


@pytest.mark.parametrize("leaving", [False, True])
def test_ppt_transition_removes_previous_modes_closing_menu_icons(host, monkeypatch, leaving):
    from PyQt6.QtGui import QPixmap
    from PyQt6.QtCore import QPoint
    controller, panel, canvas, worker = host
    monkeypatch.setattr(main, "client_area_animations_enabled", lambda: True)
    if leaving:
        worker.snapshot_ready.emit((info(),))
    # Synthetic menu afterimage: no desktop or window capture is needed.
    snapshot = QPixmap(100, 100)
    snapshot.fill(QColor("blue"))
    panel._start_menu_close_animation(snapshot, QPoint(10, 10), QPoint(-10, 0))
    assert panel._menu_close_overlay.isVisible()
    if leaving:
        controller.detach()
    else:
        worker.snapshot_ready.emit((info(),))
    assert not panel._menu_close_overlay.isVisible()
    assert panel._menu_close_animation is None


def test_ppt_exit_restores_normal_remembered_pen_icon_and_click_behavior(host):
    controller, panel, canvas, worker = host
    panel.choose_marker_tool()
    panel.handle_eraser_click()
    assert panel.last_annotate_tool == "MARKER"
    worker.snapshot_ready.emit((info(),))
    panel.choose_laser_tool()
    worker.snapshot_ready.emit(())
    assert canvas.draw_state == "ERASER"
    assert panel.last_annotate_tool == "MARKER"
    assert panel.icon_buttons["pen"].property("icon_name") == "highlighter"
    assert panel.icon_buttons["eraser"].objectName() == "IconBtnActive"
    panel.handle_annotate_click()
    assert canvas.draw_state == "MARKER"
    assert not panel._laser_fade.isActive()


def test_ppt_exit_does_not_restore_a_magnifier_with_another_modes_frame(host):
    from PyQt6.QtGui import QPixmap
    controller, panel, canvas, worker = host
    panel.set_tool("MAGNIFIER", panel.btn_tools)
    original = QPixmap(40, 40)
    original.fill(QColor("blue"))
    canvas.magnifier_pixmap = original
    worker.snapshot_ready.emit((info(),))
    controller.ui.toolbars[0].buttons["eraser"].click()
    replacement = QPixmap(40, 40)
    replacement.fill(QColor("red"))
    canvas.magnifier_pixmap = replacement
    worker.snapshot_ready.emit(())
    assert canvas.draw_state == "MAGNIFIER"
    assert canvas.magnifier_pixmap.toImage() == original.toImage()
    assert panel.icon_buttons["tools"].objectName() == "IconBtnActive"


@pytest.mark.parametrize("tool", ["LASER", "MAGNIFIER"])
def test_failed_ppt_entry_keeps_the_restored_normal_tool_state(host, monkeypatch, tool):
    from PyQt6.QtGui import QPixmap
    controller, panel, canvas, worker = host
    panel.set_tool(tool, panel.btn_pen if tool == "LASER" else panel.btn_tools)
    frame = QPixmap(40, 40)
    frame.fill(QColor("blue"))
    if tool == "MAGNIFIER":
        canvas.magnifier_pixmap = frame
    with monkeypatch.context() as patch:
        def fail(*args, **kwargs):
            raise ValueError("synthetic corrupt ink")
        patch.setattr(controller.session.store, "load", fail)
        controller.handle_snapshot((info(),))
    assert not controller.active and canvas.draw_state == tool
    assert canvas.all_segments[0]["id"] == "normal"
    assert not canvas._mouse_passthrough
    if tool == "LASER":
        assert panel._laser_fade.isActive()
    else:
        assert canvas.magnifier_pixmap is not None
        assert canvas.magnifier_pixmap.toImage() == frame.toImage()


def test_ppt_entry_uses_native_normal_snapshot_without_serializing_its_images(host, monkeypatch):
    controller, panel, canvas, worker = host
    serialize = main.serialize_page
    def no_normal_serialization(page):
        assert not any(segment["id"] == "normal" for segment in page["segments"])
        return serialize(page)
    monkeypatch.setattr(main, "serialize_page", no_normal_serialization)
    assert not controller.select_target("missing", 1)
    controller.handle_snapshot((info(),))
    assert controller.active
    controller.detach()
    assert canvas.all_segments[0]["id"] == "normal"


def test_ppt_exit_after_autosave_does_not_rewrite_unchanged_ink(host, monkeypatch):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    add_ink(canvas, "saved")
    assert controller.save_current_page()
    saved = controller.session.current
    def unexpected_write(*args, **kwargs):
        pytest.fail("Unchanged ink was written again while leaving PPT")
    monkeypatch.setattr(controller.session.store, "save", unexpected_write)
    controller.detach()
    assert not controller.active and canvas.all_segments[0]["id"] == "normal"
    assert controller.session.store.load(saved.document_id, saved.slide_id).page["segments"][0]["id"] == "saved"
    assert controller.select_target("one", 5001)
    controller.detach()  # Loading an already saved page is not an edit either.


def test_ppt_exit_saves_edits_since_autosave_and_preserves_failed_capture(host, monkeypatch):
    controller, panel, canvas, worker = host
    worker.snapshot_ready.emit((info(),))
    add_ink(canvas, "saved")
    assert controller.save_current_page()
    add_ink(canvas, "newer")
    saved = controller.session.current
    write = controller.session.store.save
    def fail(*args, **kwargs):
        raise OSError("synthetic save failure")
    monkeypatch.setattr(controller.session.store, "save", fail)
    controller.detach()
    assert controller.session.needs_recovery and canvas.all_segments[0]["id"] == "normal"
    recovery = controller.session.recovery_pages[(saved.document_id, saved.slide_id)]
    assert [segment["id"] for segment in recovery.page["segments"]] == ["saved", "newer"]
    monkeypatch.setattr(controller.session.store, "save", write)
    assert controller.retry_save()
    assert [segment["id"] for segment in controller.session.store.load(saved.document_id, saved.slide_id).page["segments"]] == ["saved", "newer"]


def test_ppt_reloaded_recovery_is_still_dirty_and_is_saved_before_navigation(host, monkeypatch):
    controller, panel, canvas, worker = host
    controller.handle_snapshot((info(),))
    add_ink(canvas, "recover-me")
    saved = controller.session.current
    write = controller.session.store.save
    def fail(*args, **kwargs):
        raise OSError("synthetic save failure")
    monkeypatch.setattr(controller.session.store, "save", fail)
    controller.detach()
    assert controller.select_target("one", 5001)
    assert [segment["id"] for segment in canvas.all_segments] == ["recover-me"]
    assert controller.session.needs_recovery
    monkeypatch.setattr(controller.session.store, "save", write)
    assert controller._navigate("next") is not None
    assert not controller.session.needs_recovery
    assert controller.session.store.load(saved.document_id, saved.slide_id).page["segments"][0]["id"] == "recover-me"


def test_ppt_revision_save_tracks_in_place_edits_undo_and_redo(host):
    controller, panel, canvas, worker = host
    controller.handle_snapshot((info(),))
    add_ink(canvas, "edited")
    assert controller.save_current_page()
    before = canvas.capture_page()
    canvas.undo_stack.append(before)
    canvas.all_segments[0]["pen"].setColor(QColor("blue"))
    canvas.mark_content_changed()
    saved = controller.session.current
    def persisted_color():
        data = controller.session.store.load(saved.document_id, saved.slide_id).page
        return main.deserialize_page(data)["segments"][0]["pen"].color()
    assert controller.save_current_page() and persisted_color() == QColor("blue")
    assert canvas.undo()
    assert controller.save_current_page() and persisted_color() == QColor("red")
    assert canvas.redo()
    assert controller.save_current_page() and persisted_color() == QColor("blue")


@pytest.mark.parametrize("count", [0, 5000, 20000])
def test_ppt_transition_timing_preserves_large_normal_and_ppt_pages(host, count, record_property):
    from statistics import median
    from time import perf_counter
    controller, panel, canvas, worker = host
    canvas.all_segments = [{"id": "normal-" + str(i), "pen": QPen(QColor("red"), 3),
                            "line": QLineF(i % 900, i % 500, i % 900 + 5, i % 500 + 5)}
                           for i in range(count)]
    canvas.mark_content_changed()
    canvas.save_current_page()
    worker.snapshot_ready.emit((info(), info("two", hwnd=6001)))
    elapsed = {"enter_ms": [], "exit_ms": []}
    for iteration in range(3):
        start = perf_counter()
        assert controller.select_target("one", 5001)
        elapsed["enter_ms"].append((perf_counter() - start) * 1000)
        if iteration == 0:
            canvas.all_segments = [{"id": "ppt-" + str(i), "pen": QPen(QColor("blue"), 3),
                                    "line": QLineF(i % 900, i % 500, i % 900 + 5, i % 500 + 5)}
                                   for i in range(count)]
            canvas.mark_content_changed()
        assert len(canvas.all_segments) == count
        assert not count or canvas.all_segments[0]["id"] == "ppt-0"
        start = perf_counter()
        controller.detach()
        elapsed["exit_ms"].append((perf_counter() - start) * 1000)
        assert len(canvas.all_segments) == count
        assert not count or canvas.all_segments[0]["id"] == "normal-0"
        assert not worker.previews and not worker.commands
    for key, values in elapsed.items():
        record_property(key, round(median(values), 2))
        record_property(key + "_samples", ",".join(f"{v:.2f}" for v in values))
