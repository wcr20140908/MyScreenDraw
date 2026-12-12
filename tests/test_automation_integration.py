# SPDX-License-Identifier: GPL-3.0-or-later
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import time
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QEvent, QPointF, QRectF, QThread, Qt
from PyQt6.QtGui import QMouseEvent

from automation_catalog import ACTIONS, STATES, validate_arguments
from automation_integration import AutomationAdapter, AutomationIntegration, AutomationUnavailable
from test_automation_bridge import request
from test_upgrade_settings import app, rig


@pytest.fixture
def integration(rig, tmp_path):
    panel, canvas = rig.fresh()
    owner = AutomationIntegration(panel, path=tmp_path / "automation-private.json")
    yield owner, panel, canvas
    owner.shutdown()


def call(owner, app, **kwargs):
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(request, owner.server, **kwargs)
        deadline = time.monotonic() + 5
        while not future.done() and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.002)
        return future.result(timeout=1)


def test_disabled_by_default_no_key_in_preferences(integration, tmp_path):
    owner, _, _ = integration
    assert owner.server is None and owner.preferences == {"enabled": False}
    assert not owner.path.exists()
    owner.set_enabled(True, persist=False)
    assert owner.server is not None and owner.path.exists()
    info = owner.pairing_info()
    assert info["key"] not in owner.path.read_text(encoding="utf-8")
    assert "key" not in owner.preferences
    old = dict(owner.preferences)
    owner.shutdown()
    assert owner.preferences == old, "Exit must not persist the enabled preference as false"


def test_deleting_parent_closes_server_without_quitting_application(app, tmp_path):
    from PyQt6.QtCore import QCoreApplication, QEvent
    from PyQt6.QtWidgets import QWidget
    parent = QWidget()
    owner = AutomationIntegration(parent, path=tmp_path / "private.json")
    owner.set_enabled(True, persist=False)
    server = owner.server
    assert server is not None and server.thread.is_alive()
    parent.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert server.closed and not server.thread.is_alive()
    assert owner.server is None


def test_authenticated_transport_executes_on_gui_thread_and_deduplicates(integration, app, monkeypatch):
    owner, panel, canvas = integration
    owner.set_enabled(True, persist=False)
    seen = []
    original = panel.set_timer_preset
    def timer(value):
        seen.append(QThread.currentThread())
        return original(value)
    monkeypatch.setattr(panel, "set_timer_preset", timer)
    payload = {"id": "timer_request01", "action": "timer.target", "arguments": {"value": 45}}
    status, body = call(owner, app, method="POST", path="/api/v1/action", payload=payload)
    assert status == 200 and body["ok"] and body["status"] == "completed"
    assert canvas is panel.canvas and panel.timer_target == 45
    assert seen == [app.thread()]
    assert call(owner, app, method="POST", path="/api/v1/action", payload=payload)[1] == body
    assert len(seen) == 1


def test_capability_and_state_catalog_do_not_disclose_document_contents(integration, app):
    owner, panel, _ = integration
    owner.set_enabled(True, persist=False)
    panel.project_path = "C:/private/teacher-secret.msd"
    _, response = call(owner, app)
    assert response["ok"]
    assert "teacher-secret" not in json.dumps(response)
    assert owner.server.token not in json.dumps(response)
    _, response = call(owner, app, path="/api/v1/catalog")
    assert len(response["catalog"]["actions"]) >= 65
    assert len(response["catalog"]["states"]) >= 65
    assert all("available" in action for action in response["catalog"]["actions"])


def test_whiteboard_page_timer_tool_and_palm_use_existing_ui_paths(integration):
    owner, panel, canvas = integration
    adapter = owner.adapter
    adapter.execute("canvas.whiteboard", {"value": True})
    before = len(canvas.pages)
    adapter.execute("page.new", {})
    assert len(canvas.pages) == before + 1
    adapter.execute("page.previous", {})
    assert canvas.current_page == 0
    adapter.execute("tool.select", {"value": "ERASER"})
    assert canvas.draw_state == "ERASER"
    adapter.execute("eraser.size", {"value": 72})
    assert canvas.eraser_size == 72
    adapter.execute("palm.enabled", {"value": True})
    assert canvas.palm_eraser.preferences["enabled"]
    adapter.execute("timer.target", {"value": 90})
    adapter.execute("timer.running", {"value": True})
    assert panel.timer_running and panel.timer_target == 90
    adapter.execute("timer.reset", {})
    assert not panel.timer_running


@pytest.mark.parametrize("key", ["eval", "app.quit", "page.delete", "document.clear", "setattr", "__dict__"])
def test_arbitrary_or_destructive_operations_are_not_exposed(integration, key):
    with pytest.raises(ValueError):
        integration[0].adapter.execute(key, {})


def test_locked_busy_and_teaching_modes_reject_without_prompt(integration, monkeypatch):
    owner, panel, canvas = integration
    monkeypatch.setattr(panel.classisland, "annotation_locked", lambda: True)
    authorize = Mock(side_effect=AssertionError("No dialogs from automation"))
    monkeypatch.setattr(panel.classisland, "authorize", authorize)
    with pytest.raises(AutomationUnavailable, match="classroom_locked"):
        owner.adapter.execute("timer.reset", {})
    assert not authorize.called
    monkeypatch.setattr(panel.classisland, "annotation_locked", lambda: False)
    canvas.last_point = object()
    with pytest.raises(AutomationUnavailable, match="input_busy"):
        owner.adapter.execute("timer.reset", {})
    canvas.last_point = None
    panel.teaching_coordinator = Mock(active=True)
    with pytest.raises(AutomationUnavailable, match="teaching_isolated"):
        owner.adapter.execute("timer.reset", {})
    panel.teaching_coordinator = None


def test_disabled_queued_request_never_executes(integration, app):
    owner, panel, _ = integration
    owner.set_enabled(True, persist=False)
    future = owner._dispatch("action", {"id": "request123", "action": "timer.target", "arguments": {"value": 99}}, time.monotonic() + 2)
    before = panel.timer_target
    owner.set_enabled(False, persist=False)
    app.processEvents()
    assert future.result()["error"] == "disabled"
    assert panel.timer_target == before


@pytest.mark.parametrize("definition", ACTIONS, ids=lambda item: item["id"])
def test_all_advertised_defaults_validate_and_reject_extra_arguments(definition):
    args = {field["name"]: field["default"] for field in definition["fields"]}
    assert validate_arguments(definition["id"], args) == args
    with pytest.raises(ValueError):
        validate_arguments(definition["id"], dict(args, arbitrary_property="ignored"))


@pytest.mark.parametrize("value", [True, False, 0, 41, -1, 1.5, "4", None, float("nan"), {}])
def test_invalid_numeric_input_cannot_be_coerced(value):
    with pytest.raises(ValueError):
        validate_arguments("pen.width", {"value": value})


def test_catalog_ids_unique_and_state_bindings_exist():
    assert len({item["id"] for item in ACTIONS}) == len(ACTIONS)
    assert len({item["id"] for item in STATES}) == len(STATES)
    assert all(item["state"] in {state["id"] for state in STATES} for item in ACTIONS if item["state"])


def test_plugin_embedded_catalog_matches_application_contract():
    from automation_catalog import catalog
    embedded = Path(__file__).resolve().parents[1] / "plugins/ClassIsland.MyScreenDraw/catalog.json"
    assert json.loads(embedded.read_text(encoding="utf-8")) == catalog()


@pytest.mark.parametrize("tool", ["PEN", "MARKER", "LASER", "ERASER", "SELECT", "TEXT", "SHAPE"])
def test_every_tool_changes_real_canvas_and_active_toolbar_button(integration, tool):
    owner, panel, canvas = integration
    assert owner.adapter.execute("tool.select", {"value": tool})["status"] == "completed"
    assert canvas.draw_state == tool and canvas.is_drawing_mode
    assert owner.adapter.snapshot()["tool.current"] == tool


@pytest.mark.parametrize("key,value", [
    ("pen.style", "chalk"), ("pen.color", "#123456"), ("pen.width", 7),
    ("pen.speed_width", False), ("pen.calligraphy_angle", 60),
    ("marker.color", "#112233"), ("marker.width", 30), ("marker.opacity", 55),
    ("laser.color", "#223344"), ("laser.width", 15),
    ("canvas.board_style", "BLACK"), ("eraser.type", "STROKE"),
    ("timer.mode", "UP"), ("timer.volume", 33), ("ui.theme", "dark"),
    ("ui.orientation", "landscape"), ("ui.opacity", 63), ("ui.radius", 18),
    ("ui.scale", 125), ("ui.color_scheme", "slate_blue"), ("ui.animations", False),
    ("ui.material", "liquid"), ("document.autosave", 120),
    ("document.preserve_images", False), ("document.auto_pen", False),
    ("document.copy_placement", "last"), ("ocr.automatic", True),
    ("ocr.output", "replace"), ("ocr.delay", 1800), ("input.multitouch", True),
    ("input.smart_shapes", True), ("palm.area", "large"), ("palm.sensitivity", "high"),
])
def test_automation_setting_actions_reach_real_application_state(integration, key, value):
    owner, _, _ = integration
    owner.adapter.execute(key, {"value": value})
    assert owner.adapter.snapshot()[key] == value


def test_repeating_selected_background_is_successful_noop(integration):
    owner, _, canvas = integration
    owner.adapter.execute("canvas.whiteboard", {"value": True})
    owner.adapter.execute("canvas.background", {"value": "staff"})
    assert canvas.background_template == "staff"
    count = len(canvas.undo_stack)
    assert owner.adapter.execute("canvas.background", {"value": "staff"})["status"] == "completed"
    assert len(canvas.undo_stack) == count


def test_explicit_collapse_and_visibility_follow_lifecycle(integration, monkeypatch):
    owner, panel, _ = integration
    monkeypatch.setattr(panel, "bind_topmost_stack", Mock())
    panel.toolbar_window.show()
    owner.adapter.execute("app.collapsed", {"value": True})
    assert owner.adapter.snapshot()["app.collapsed"]
    owner.adapter.execute("app.collapsed", {"value": True})
    assert panel._toolbar_collapsed
    owner.adapter.execute("app.collapsed", {"value": False})
    assert not owner.adapter.snapshot()["app.collapsed"]
    owner.adapter.execute("app.visible", {"value": False})
    assert not owner.adapter.snapshot()["app.visible"]
    with pytest.raises(AutomationUnavailable, match="app_hidden"):
        owner.adapter.execute("app.collapsed", {"value": True})
    assert panel.lifecycle.is_background()
    owner.adapter.execute("app.visible", {"value": True})
    assert owner.adapter.snapshot()["app.visible"]


def test_dual_and_geometry_actions_change_real_widgets_offscreen(integration, app):
    owner, panel, _ = integration
    owner.adapter.execute("dual.enabled", {"value": True})
    owner.adapter.execute("dual.color", {"side": "right", "value": "#123456"})
    owner.adapter.execute("dual.width", {"side": "left", "value": 8})
    owner.adapter.execute("dual.tool", {"side": "left", "value": "eraser"})
    state = owner.adapter.snapshot()
    assert state["dual.enabled"] and state["dual.right.color"] == "#123456"
    assert state["dual.left.width"] == 8 and state["dual.left.tool"] == "eraser"
    panel.dual_board_window.workspace.contacts["held"] = object()
    with pytest.raises(AutomationUnavailable, match="input_busy"):
        owner.adapter.execute("dual.enabled", {"value": False})
    panel.dual_board_window.workspace.contacts.clear()
    owner.adapter.execute("dual.enabled", {"value": False})
    owner.adapter.execute("geometry.solid", {"value": "pyramid", "sides": 5})
    owner.adapter.execute("geometry.highlight", {"value": "edges"})
    owner.adapter.execute("geometry.section", {"value": "polygon_5"})
    state = owner.adapter.snapshot()
    assert state["geometry.visible"] and state["geometry.solid"] == "pyramid"
    assert state["geometry.highlight"] == "edges" and state["geometry.section"] == "polygon_5"
    with pytest.raises(AutomationUnavailable,match="section_shape_unavailable"):
        owner.adapter.execute("geometry.section", {"value": "circle"})
    assert owner.adapter.snapshot()["geometry.section"]=="polygon_5"


def test_triangle_subtype_automation_uses_exact_target_and_rejects_impossible_cut(integration):
    from geometry3d import section_matches_target
    owner, panel, _ = integration
    owner.adapter.execute("geometry.open", {})
    args = validate_arguments("geometry.section", {"value": "triangle_equilateral"})
    owner.adapter.execute("geometry.section", args)
    assert owner.adapter.snapshot()["geometry.section"] == "triangle_equilateral"
    assert section_matches_target(panel.geometry_lab.viewport.section_choice.result, "triangle_equilateral")
    for target in ("triangle_right", "triangle_isosceles_right", "triangle_obtuse"):
        args = validate_arguments("geometry.section", {"value": target})
        with pytest.raises(AutomationUnavailable, match="section_shape_unavailable"):
            owner.adapter.execute("geometry.section", args)
        assert owner.adapter.snapshot()["geometry.section"] == "triangle_equilateral"


def test_ppt_refusal_and_geometry_open_refusal_are_not_reported_successful(integration, monkeypatch):
    from types import SimpleNamespace
    owner, panel, _ = integration
    monkeypatch.setattr(panel, "ppt", SimpleNamespace(active=True))
    with pytest.raises(AutomationUnavailable, match="action_rejected"):
        owner.adapter.execute("dual.enabled", {"value": True})
    assert panel.dual_board_window is None
    monkeypatch.setattr(panel, "ppt", None)
    monkeypatch.setattr(panel, "open_geometry_lab", lambda: False)
    with pytest.raises(AutomationUnavailable, match="action_rejected"):
        owner.adapter.execute("geometry.open", {})


@pytest.mark.parametrize("kind", ["prism", "pyramid", "cylinder", "cone"])
def test_every_advertised_geometry_solid_reaches_real_viewport(integration, kind):
    owner, panel, _ = integration
    owner.adapter.execute("geometry.solid", {"value": kind, "sides": 4})
    assert panel.geometry_lab.viewport.solid.kind == kind
    assert owner.adapter.snapshot()["geometry.solid"] == kind


def test_geometry_default_and_catalog_match_supported_models(integration):
    from automation_catalog import ACTION_BY_ID, SOLIDS
    from geometry3d import KINDS
    assert [value for value, _ in SOLIDS] == list(KINDS)
    definition = ACTION_BY_ID["geometry.solid"]
    defaults = {field["name"]: field["default"] for field in definition["fields"]}
    assert defaults == {"value": "prism", "sides": 4}
    owner, panel, _ = integration
    owner.adapter.execute("geometry.solid", defaults)
    assert panel.geometry_lab.viewport.solid.kind == "prism"


def editable_canvas(integration, side):
    owner, panel, canvas = integration
    if side == "normal":
        owner.adapter.execute("canvas.whiteboard", {"value": True})
    else:
        owner.adapter.execute("dual.enabled", {"value": True})
        panel = panel.dual_board_window.workspace.panels[side]
        canvas = panel.canvas
    canvas.smart_shapes_enabled = False
    return panel, canvas


@pytest.mark.parametrize("side", ["normal", "left", "right"])
@pytest.mark.parametrize("kind", ["text", "formula"])
def test_automation_rejects_text_and_formula_editing_after_pointer_release(integration, side, kind):
    owner, root, _ = integration
    panel, canvas = editable_canvas(integration, side)
    panel.set_tool("TEXT", panel.btn_text)
    item = canvas.finish_text_box(QRectF(100, 100, 220, 100))
    if kind == "formula":
        canvas.text_insert_structure("frac")
        canvas.text_insert("x")
        assert item["formula"]
    else:
        canvas.text_insert("unfinished answer")
    assert canvas.editing_text_id == item["id"]
    dual = root.dual_board_window
    if dual is not None:
        assert not dual.workspace.contacts
    assert owner.adapter.snapshot()["app.busy"]
    before = canvas.document_signature()
    actions = [("app.visible", {"value": False}), ("history.undo", {})]
    if side == "normal":
        actions.append(("pen.color", {"value": "#123456"}))
    else:
        actions.extend((("dual.enabled", {"value": False}),
                        ("dual.undo", {"side": side}),
                        ("dual.color", {"side": side, "value": "#123456"})))
    for action, arguments in actions:
        with pytest.raises(AutomationUnavailable, match="input_busy"):
            owner.adapter.execute(action, arguments)
        assert canvas.document_signature() == before
        assert canvas.editing_text_id == item["id"]
    canvas.end_text_edit()
    assert not owner.adapter.snapshot()["app.busy"]
    action, arguments = actions[-1]
    assert owner.adapter.execute(action, arguments)["status"] == "completed"
    assert canvas.pen_color.name() == "#123456"


def normal_canvas_mouse(canvas, kind, position):
    """Exercise the reused canvas input path without a workspace contact record."""
    import main
    event = QMouseEvent(kind, QPointF(position), QPointF(position),
        Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier)
    method = {QEvent.Type.MouseButtonPress: "mousePressEvent", QEvent.Type.MouseMove: "mouseMoveEvent",
              QEvent.Type.MouseButtonRelease: "mouseReleaseEvent"}[kind]
    getattr(main.DrawingCanvas, method)(canvas, event)


@pytest.mark.parametrize("side", ["normal", "left", "right"])
@pytest.mark.parametrize("operation", ["mouse_ink", "touch_ink", "selection_move", "erase", "roam", "partial_shape"])
def test_automation_checks_each_normal_canvas_edit_state_and_recovers_after_finish(integration, side, operation):
    owner, root, _ = integration
    panel, canvas = editable_canvas(integration, side)
    start, end = QPointF(160, 150), QPointF(230, 180)
    release = lambda: normal_canvas_mouse(canvas, QEvent.Type.MouseButtonRelease, end)
    if operation == "touch_ink":
        canvas._pointer_press(650, start, .7)
        canvas._pointer_move(650, end, .7)
        assert canvas._pointer_slots and canvas.last_point is None
        release = lambda: canvas._pointer_release(650, end)
    elif operation == "selection_move":
        canvas.create_text_item(QPointF(100, 100), box=(240, 120), text="saved answer")
        panel.set_tool("SELECT", panel.btn_select)
        normal_canvas_mouse(canvas, QEvent.Type.MouseButtonPress, start)
        normal_canvas_mouse(canvas, QEvent.Type.MouseMove, end)
        assert canvas.drag_action == "move"
    elif operation == "erase":
        canvas._pointer_press(650, start, 1.)
        canvas._pointer_move(650, end, 1.)
        canvas._pointer_release(650, end)
        panel.set_tool("ERASER", panel.btn_eraser)
        normal_canvas_mouse(canvas, QEvent.Type.MouseButtonPress, start)
        assert canvas.pending_undo is not None
    elif operation == "roam":
        panel.set_drawing_mode(False)
        normal_canvas_mouse(canvas, QEvent.Type.MouseButtonPress, start)
        normal_canvas_mouse(canvas, QEvent.Type.MouseMove, end)
        assert canvas._pan_point is not None
    elif operation == "partial_shape":
        panel.set_tool("SHAPE", panel.btn_shape)
        normal_canvas_mouse(canvas, QEvent.Type.MouseButtonPress, start)
        normal_canvas_mouse(canvas, QEvent.Type.MouseButtonRelease, start)
        assert canvas.pending_points and canvas.pending_undo is None
        release = canvas.cancel_pending_points
    else:
        normal_canvas_mouse(canvas, QEvent.Type.MouseButtonPress, start)
        normal_canvas_mouse(canvas, QEvent.Type.MouseMove, end)
        assert canvas.last_point is not None
    if root.dual_board_window is not None:
        assert not root.dual_board_window.workspace.contacts
    before, history = canvas.document_signature(), len(canvas.undo_stack)
    assert owner.adapter.snapshot()["app.busy"]
    action = "pen.width" if side == "normal" else "dual.width"
    arguments = {"value": 9, **({} if side == "normal" else {"side": side})}
    with pytest.raises(AutomationUnavailable, match="input_busy"):
        owner.adapter.execute(action, arguments)
    assert canvas.document_signature() == before and len(canvas.undo_stack) == history
    release()
    assert not owner.adapter.snapshot()["app.busy"]
    assert owner.adapter.execute(action, arguments)["status"] == "completed"
    assert canvas.pen_width == 9


def test_both_dual_editors_must_finish_before_automation_can_resume(integration):
    owner, root, _ = integration
    _, left = editable_canvas(integration, "left")
    right = root.dual_board_window.workspace.canvases["right"]
    for canvas in (left, right):
        canvas.finish_text_box(QRectF(100, 100, 220, 100))
        canvas.text_insert("answer")
    left.end_text_edit()
    assert owner.adapter.snapshot()["app.busy"]
    with pytest.raises(AutomationUnavailable, match="input_busy"):
        owner.adapter.execute("dual.enabled", {"value": False})
    right.end_text_edit()
    assert not owner.adapter.snapshot()["app.busy"]
    assert owner.adapter.execute("dual.enabled", {"value": False})["status"] == "completed"


def test_queued_automation_rechecks_dual_editor_when_gui_dispatches(integration, app):
    owner, root, _ = integration
    _, canvas = editable_canvas(integration, "right")
    owner.set_enabled(True, persist=False)
    width = canvas.pen_width
    future = owner._dispatch("action", {"id": "queued_edit_guard", "action": "dual.width",
        "arguments": {"side": "right", "value": 19}}, time.monotonic()+5)
    canvas.finish_text_box(QRectF(100, 100, 220, 100))
    canvas.text_insert("editing before dispatch")
    app.processEvents()
    assert future.result(timeout=1)["error"] == "input_busy"
    assert canvas.pen_width == width and canvas.editing_text_id is not None
    canvas.end_text_edit()
    app.processEvents()
    assert canvas.pen_width == width, "A refused action must not run later when editing finishes"
