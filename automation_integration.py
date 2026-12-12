# SPDX-License-Identifier: GPL-3.0-or-later
"""Qt-thread automation adapter, explicit capability handlers and pairing controls."""
from concurrent.futures import Future
import json
import math
from pathlib import Path
import secrets
import time

from PyQt6.QtCore import QObject, QThread, QTimer, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from automation_bridge import AutomationServer
from automation_catalog import ACTION_BY_ID, SIDE_ACTIONS, STATE_BY_ID, catalog, validate_arguments
from classisland_integration import PrivateClassroomStore
from wrapping_controls import WrappingButton, WrappingCheckBox


PROFILE_FIELDS = {
    "canvas.board_style": "board_style", "pen.style": "pen_style", "pen.color": "pen_color",
    "pen.width": "pen_width", "pen.speed_width": "speed_width", "pen.calligraphy_angle": "calligraphy_angle",
    "marker.color": "marker_color", "marker.width": "marker_width", "marker.opacity": "marker_alpha_pct",
    "laser.color": "laser_color", "laser.width": "laser_width", "ui.theme": "theme",
}
SETTERS = {
    "canvas.infinite": "set_infinite_whiteboard", "input.smart_shapes": "set_smart_shapes",
    "eraser.type": "set_eraser_type", "eraser.size": "on_eraser_slider_changed",
    "timer.mode": "set_timer_mode", "timer.target": "set_timer_preset", "timer.volume": "set_timer_alarm_volume",
    "ui.color_scheme": "set_color_scheme", "ui.orientation": "set_orientation", "ui.opacity": "set_ui_opacity",
    "ui.radius": "set_ui_radius", "ui.scale": "set_ui_scale", "ui.animations": "set_submenu_animations_enabled",
    "ui.material": "set_toolbar_material", "document.autosave": "set_autosave_interval",
    "document.preserve_images": "set_preserve_original_images", "document.auto_pen": "set_whiteboard_auto_pen",
    "document.copy_placement": "set_page_copy_placement", "dual.enabled": "set_dual_board_enabled",
}
SETTINGS_STATES = {
    **PROFILE_FIELDS, "canvas.infinite": "infinite_whiteboard", "input.smart_shapes": "smart_shapes",
    "input.multitouch": "smart_multitouch", "eraser.type": "eraser_type", "eraser.size": "eraser_size",
    "timer.mode": "timer_mode", "timer.target": "timer_target", "timer.volume": "timer_alarm_volume",
    "ui.color_scheme": "color_scheme", "ui.orientation": "orientation", "ui.opacity": "ui_opacity",
    "ui.radius": "ui_radius", "ui.scale": "ui_scale_percent", "ui.animations": "submenu_animations_enabled",
    "ui.material": "toolbar_material", "document.autosave": "autosave_interval_seconds",
    "document.preserve_images": "preserve_original_images", "document.auto_pen": "whiteboard_auto_pen",
    "document.copy_placement": "page_copy_placement",
}


class AutomationUnavailable(ValueError):
    pass


class AutomationAdapter:
    """All handlers are defined here; request names never become attribute paths."""
    def __init__(self, panel):
        self.panel = panel

    def _assert_ui(self):
        app = QApplication.instance()
        if app is not None and QThread.currentThread() != app.thread():
            raise RuntimeError("ui_thread_required")

    def _locked(self):
        guard = getattr(self.panel, "classisland", None)
        if guard is None:
            return False
        # Do not raise password dialogs from a background rule or action.
        return bool(guard.annotation_locked() or guard._required("settings", guard.state()))

    def _isolated(self):
        runtime = getattr(self.panel, "runtime_context", None)
        coordinator = getattr(self.panel, "teaching_coordinator", None)
        return bool((runtime is not None and (runtime.paths.practice or getattr(runtime, "embedded", False)))
                    or (coordinator is not None and coordinator.active))

    def _busy(self):
        c = getattr(self.panel, "canvas", None)
        dual = getattr(self.panel, "dual_board_window", None)
        geometry = getattr(self.panel, "geometry_lab", None)
        if (QApplication.activeModalWidget() is not None
                or (dual is not None and bool(dual.workspace.contacts))
                or (geometry is not None and geometry.isVisible() and
                    (geometry.viewport._last is not None or bool(geometry.viewport._touch)
                     or geometry.section_slider.isSliderDown()))):
            return True
        canvases = [c]
        if dual is not None and dual.isVisible():
            canvases.extend(dual.workspace.canvases.values())
        return any(self._canvas_busy(canvas) for canvas in canvases)

    @staticmethod
    def _canvas_busy(c):
        return c is None or bool(c.last_point is not None or c._pointer_slots or c.pending_undo is not None
            or c.shape_start is not None or c.text_drag_start is not None or c.drag_action is not None
            or c.selection_start is not None or c.aid_drag is not None or c._pan_point is not None
            or c.editing_text_id is not None or bool(c.pending_points)
            or getattr(getattr(c, "palm_eraser", None), "active", False))

    def available(self, key):
        p, c = self.panel, getattr(self.panel, "canvas", None)
        if key not in ACTION_BY_ID or c is None:
            return False
        if key in PROFILE_FIELDS:
            return callable(getattr(p, "apply_classroom_profile", None))
        if key in SETTERS:
            return callable(getattr(p, SETTERS[key], None))
        if key.startswith(("geometry.", "cubes.")):
            return callable(getattr(p, "open_geometry_lab", None))
        if key.startswith("dual."):
            return callable(getattr(p, "set_dual_board_enabled", None))
        return True

    def snapshot(self):
        self._assert_ui()
        p, c = self.panel, getattr(self.panel, "canvas", None)
        if c is None:
            return {"app.connected": True, "app.busy": True}
        settings = p.collect_settings()
        state = {key: settings.get(field) for key, field in SETTINGS_STATES.items()}
        state.update({"app.connected": True, "app.visible": not p.lifecycle.is_background(),
            "app.collapsed": bool(getattr(p, "_toolbar_collapsed", False)), "app.busy": self._busy(),
            "classroom.locked": self._locked(), "canvas.drawing": bool(c.is_drawing_mode),
            "canvas.whiteboard": bool(c.whiteboard_mode), "canvas.background": c.background_template,
            "tool.current": c.draw_state, "document.dirty": bool(getattr(p, "project_dirty", False)),
            "page.current": c.current_page + 1 if c.whiteboard_mode else None,
            "page.count": len(c.pages) if c.whiteboard_mode else 0,
            "history.can_undo": bool(c.undo_stack), "history.can_redo": bool(c.redo_stack),
            "ink.segments": len(c.all_segments), "ink.shapes": len(c.shape_items),
            "ink.texts": len(c.text_items), "ink.images": len(c.image_items), "selection.count": len(c.selected_ids),
            "timer.running": bool(p.timer_running), "timer.seconds": int(max(0, p.timer_left)),
            "timer.alerting": bool(p.timer_alerting), "ocr.enabled": bool(p.ocr_enabled),
            "ocr.automatic": bool(p.ocr_auto), "ocr.output": p.ocr_output_mode, "ocr.delay": p.ocr_pause_ms,
            "ocr.ready": bool(getattr(getattr(p, "handwriting_components", None), "ready", False)),
            "ui.material": getattr(p, "toolbar_material", None),
        })
        for key, value in c.palm_eraser.preferences.items():
            state["palm." + key] = value
        ppt = getattr(p, "ppt", None)
        state["ppt.active"] = bool(ppt is not None and ppt.active)
        state.update({"ppt.page": None, "ppt.pages": None, "ppt.click": None, "ppt.clicks": None})
        if state["ppt.active"]:
            info = next((item for item in ppt.session.presentations
                         if item.instance_key == ppt.session.current.instance_key), None)
            if info is not None:
                state.update({"ppt.page": info.slide_ids.index(info.current_slide_id) + 1,
                    "ppt.pages": len(info.slide_ids), "ppt.click": info.click_index, "ppt.clicks": info.click_count})
        dual = getattr(p, "dual_board_window", None)
        state["dual.enabled"] = bool(dual is not None and dual.isVisible())
        if dual is not None:
            summary = dual.workspace.state_summary()
            for side in ("left", "right"):
                for key in ("tool", "color", "width", "strokes"):
                    value = summary.get(side, {}).get(key)
                    if type(value) in (str, int, float, bool) or value is None:
                        state["dual." + side + "." + key] = value
                side_panel = dual.workspace.panels[side]
                side_canvas = side_panel.canvas
                side_settings = side_panel.collect_settings()
                prefix = "dual." + side + "."
                for key in SIDE_ACTIONS:
                    if key in SETTINGS_STATES:
                        state[prefix + key] = side_settings.get(SETTINGS_STATES[key])
                state.update({prefix + "canvas.background": side_canvas.background_template,
                    prefix + "page.current": side_canvas.current_page + 1, prefix + "page.count": len(side_canvas.pages),
                    prefix + "history.can_undo": bool(side_canvas.undo_stack), prefix + "history.can_redo": bool(side_canvas.redo_stack),
                    prefix + "ink.segments": len(side_canvas.all_segments), prefix + "ink.shapes": len(side_canvas.shape_items),
                    prefix + "ink.texts": len(side_canvas.text_items), prefix + "ink.images": len(side_canvas.image_items),
                    prefix + "selection.count": len(side_canvas.selected_ids), prefix + "document.dirty": bool(side_panel.project_dirty),
                    prefix + "app.busy": self._canvas_busy(side_canvas)})
        geometry = getattr(p, "geometry_lab", None)
        state["geometry.visible"] = bool(geometry is not None and geometry.isVisible())
        if geometry is not None:
            summary = geometry.summary()
            for key in ("solid", "highlight", "section", "cubes"):
                value = summary.get(key)
                if type(value) in (str, int, float, bool) or value is None:
                    state["geometry." + key] = value
            camera = geometry.viewport.camera
            on_solid = geometry.tabs.currentIndex() == 0
            state.update({"geometry.tab": "solid" if on_solid else "cubes",
                "geometry.sides": geometry.sides_spin.value(),
                "geometry.section_position": geometry.section_slider.value() / 10 if geometry.section_combo.currentData() != "none" else None,
                "geometry.section_movable": bool(on_solid and geometry.section_slider.isEnabled()),
                "geometry.zoom": round(camera.scale * 100), "geometry.drag_mode": geometry.viewport.drag_mode,
                "geometry.yaw": camera.yaw, "geometry.elevation": camera.elevation,
                "geometry.pan_x": camera.pan_x, "geometry.pan_y": camera.pan_y,
                "cubes.layer": geometry.layer_spin.value(), "cubes.show_views": geometry.show_views.isChecked(),
                "cubes.show_count": geometry.show_count.isChecked(),
                "cubes.can_undo": bool(geometry._cube_history), "cubes.can_redo": bool(geometry._cube_redo)})
            for dimension, control in geometry.dimensions.items():
                state["geometry." + dimension] = control.value()
            for component in ("edges", "vertices", "faces"):
                state["geometry." + component] = geometry.viewport.solid.counts[component] if on_solid else None
            for view in ("front", "side", "top"):
                state["cubes." + view + "_cells"] = len(geometry.cubes.projection(view))
        # Deliberately never return paths, document text, names or arbitrary settings.
        return {key: value for key, value in state.items() if key in STATE_BY_ID
                and (value is None or type(value) in (str, int, float, bool))
                and not (isinstance(value, float) and not math.isfinite(value))}

    def execute(self, key, arguments):
        self._assert_ui()
        args = validate_arguments(key, arguments)
        if self._isolated():
            raise AutomationUnavailable("teaching_isolated")
        if self._locked():
            raise AutomationUnavailable("classroom_locked")
        if self._busy():
            raise AutomationUnavailable("input_busy")
        if not self.available(key):
            raise AutomationUnavailable("feature_unavailable")
        p, c, value = self.panel, self.panel.canvas, args.get("value")
        ppt = getattr(p, "ppt", None)
        if key.startswith("page.") or key == "canvas.background":
            if not c.whiteboard_mode or (ppt is not None and ppt.active):
                raise AutomationUnavailable("whiteboard_required")
        if key in PROFILE_FIELDS:
            result = p.apply_classroom_profile({PROFILE_FIELDS[key]: value})
        elif key in SETTERS:
            result = getattr(p, SETTERS[key])(value)
            # This setter returns the new boolean setting, not a success flag.
            if key == "document.preserve_images":
                result = None
        elif key == "app.visible":
            result = p.lifecycle.restore_from_background() if value else p.lifecycle.hide_to_background()
        elif key == "app.collapsed":
            if p.lifecycle.is_background():
                raise AutomationUnavailable("app_hidden")
            result = p.toggle_toolbar_collapsed() if bool(p._toolbar_collapsed) != value else None
        elif key == "canvas.drawing":
            result = p.set_drawing_mode(value)
        elif key == "canvas.whiteboard":
            if ppt is not None and ppt.active:
                raise AutomationUnavailable("ppt_active")
            result = p.toggle_whiteboard() if c.whiteboard_mode != value else None
        elif key == "canvas.background":
            result = c.set_board_background(value) if c.background_template != value else None
        elif key == "tool.select":
            buttons = {"PEN": "btn_pen", "MARKER": "btn_pen", "ERASER": "btn_eraser",
                       "SELECT": "btn_select", "TEXT": "btn_text", "SHAPE": "btn_shape", "LASER": "btn_pen"}
            result = p.set_tool(value, getattr(p, buttons[value]))
        elif key.startswith("palm."):
            preferences = dict(c.palm_eraser.preferences)
            preferences[key.split(".")[1]] = value
            result = p.set_palm_eraser_preferences(preferences)
        elif key == "input.multitouch":
            result = p.toggle_multitouch() if c.smart_multitouch_enabled != value else None
        elif key == "history.undo":
            result = c.undo()
        elif key == "history.redo":
            result = c.redo()
        elif key == "page.new":
            result = self._page_action(p, key, value)
        elif key == "page.copy":
            result = self._page_action(p, key, value)
        elif key in ("page.previous", "page.next", "page.go"):
            result = self._page_action(p, key, value)
        elif key.startswith("ppt."):
            if ppt is None or not ppt.active or ppt._connection_failed:
                raise AutomationUnavailable("ppt_unavailable")
            command = ppt._navigate(key.split(".")[1])
            if command is None:
                raise AutomationUnavailable("ppt_command_rejected")
            return {"status": "queued", "message": "已交给当前 PPT 放映，请以放映状态变化为准。"}
        elif key == "timer.running":
            result = p.toggle_timer_running() if p.timer_running != value else None
        elif key == "timer.reset":
            result = p.reset_timer()
        elif key == "classroom.apply":
            profiles = p.classroom_profiles()["profiles"]
            if value > len(profiles):
                raise AutomationUnavailable("profile_not_found")
            result = p.apply_classroom_profile(profiles[value - 1]["settings"])
        elif key == "classroom.undo":
            result = p.undo_classroom_profile()
        elif key.startswith("ocr."):
            fields = {"ocr.enabled": "enabled", "ocr.automatic": "automatic", "ocr.output": "output_mode", "ocr.delay": "delay_ms"}
            result = p.set_handwriting_preferences(**{fields[key]: value})
        elif key.startswith("dual."):
            window = getattr(p, "dual_board_window", None)
            if window is None or not window.isVisible():
                raise AutomationUnavailable("dual_board_required")
            result = self._side_action(window.workspace, key, args)
        elif key == "geometry.visible" and not value:
            window = getattr(p, "geometry_window", None)
            result = window.hide() if window is not None else None
        elif key.startswith(("geometry.", "cubes.")):
            if p.open_geometry_lab() is False:
                raise AutomationUnavailable("action_rejected")
            lab = getattr(p, "geometry_lab", None)
            if lab is None:
                raise AutomationUnavailable("feature_unavailable")
            if key == "geometry.solid":
                result = lab.set_solid(value, sides=args["sides"])
            elif key == "geometry.highlight":
                result = lab.set_highlight(value)
            elif key == "geometry.section":
                try:
                    result = lab.set_section(value)
                except ValueError as error:
                    raise AutomationUnavailable("section_shape_unavailable") from error
            elif key == "geometry.reset":
                result = lab.reset_view()
            else:
                result = self._geometry_action(lab, key, args)
        else:
            raise AutomationUnavailable("unsupported_action")
        if result is False:
            raise AutomationUnavailable("action_rejected")
        return {"status": "completed", "message": "已完成"}

    @staticmethod
    def _page_action(panel, key, value):
        canvas = panel.canvas
        if key in ("page.new", "page.copy"):
            if len(canvas.pages) >= 10000:
                raise AutomationUnavailable("page_limit")
            return panel.new_whiteboard_page() if key == "page.new" else panel.copy_whiteboard_page()
        destination = value - 1 if key == "page.go" else canvas.current_page + (-1 if key == "page.previous" else 1)
        if not 0 <= destination < len(canvas.pages):
            raise AutomationUnavailable("page_out_of_range")
        return panel.switch_whiteboard_page(destination - canvas.current_page)

    def _side_action(self, workspace, key, args):
        side, value = args["side"], args.get("value")
        panel = workspace.panels[side]
        canvas = panel.canvas
        methods = {"dual.tool": workspace.set_side_tool, "dual.color": workspace.set_side_color,
                   "dual.width": workspace.set_side_width, "dual.undo": workspace.undo_side, "dual.redo": workspace.redo_side}
        if key in methods:
            return methods[key](side, value) if "value" in args else methods[key](side)
        operation = key.removeprefix("dual.")
        if operation.startswith("page."):
            return self._page_action(panel, operation, value)
        if operation not in SIDE_ACTIONS:
            raise AutomationUnavailable("unsupported_action")
        if operation in PROFILE_FIELDS:
            return panel.apply_classroom_profile({PROFILE_FIELDS[operation]: value})
        if operation in SETTERS:
            return getattr(panel, SETTERS[operation])(value)
        if operation == "canvas.background":
            return canvas.set_board_background(value) if canvas.background_template != value else None
        if operation == "input.multitouch":
            return panel.toggle_multitouch() if canvas.smart_multitouch_enabled != value else None
        raise AutomationUnavailable("unsupported_action")

    @staticmethod
    def _geometry_action(lab, key, args):
        value = args.get("value")
        if key in ("geometry.open", "geometry.visible"):
            return None
        if key == "geometry.tab":
            lab.tabs.setCurrentIndex(0 if value == "solid" else 1)
        elif key == "geometry.dimensions":
            # One model rebuild, with all dimensions validated before mutation.
            lab._loading = True
            try:
                for dimension in ("width", "depth", "height"):
                    lab.dimensions[dimension].setValue(args[dimension])
                lab.tabs.setCurrentIndex(0)
            finally:
                lab._loading = False
            lab._refresh()
        elif key == "geometry.section_position":
            if lab.section_combo.currentData() == "none" or not lab.section_slider.isEnabled():
                raise AutomationUnavailable("section_position_unavailable")
            lab.tabs.setCurrentIndex(0)
            requested = round(value * 10)
            lab.section_slider.setValue(requested)
            if lab.section_slider.value() != requested:
                raise AutomationUnavailable("section_position_unavailable")
        elif key == "geometry.view":
            lab.viewport.set_view(value)
        elif key == "geometry.zoom":
            # This command is absolute. Camera.zoom limits a relative gesture
            # to 10x, which cannot move directly from 25% to 400% (16x).
            lab.viewport.camera.scale = value / 100
            lab.viewport.update()
            lab.changed.emit()
        elif key == "geometry.rotation":
            lab.viewport.camera.yaw, lab.viewport.camera.elevation = args["yaw"], args["elevation"]
            lab.viewport.update()
            lab.changed.emit()
        elif key == "geometry.pan":
            lab.viewport.camera.pan_x, lab.viewport.camera.pan_y = args["x"], args["y"]
            lab.viewport.update()
            lab.changed.emit()
        elif key == "geometry.drag_mode":
            lab.move_mode.setCurrentIndex(lab.move_mode.findData(value))
        elif key.startswith("cubes."):
            if key == "cubes.cell":
                cell = (args["x"] - 1, args["y"] - 1, args["z"] - 1)
                occupied = cell in lab.cubes.cells
                if occupied != args["occupied"]:
                    from geometry3d import CubeArrangement
                    candidate = CubeArrangement(lab.cubes.cells)
                    if not candidate.toggle(*cell):
                        raise AutomationUnavailable("cube_support_required")
                lab.tabs.setCurrentIndex(1)
                lab.layer_spin.setValue(args["z"])
                if occupied != args["occupied"]:
                    lab.toggle_cube(cell[0], cell[1])
                return None
            lab.tabs.setCurrentIndex(1)
            if key == "cubes.generate":
                lab.cube_count.setValue(value)
                lab.generate_cubes()
            elif key == "cubes.layer":
                lab.layer_spin.setValue(value)
            elif key == "cubes.show_views":
                lab.show_views.setChecked(value)
            elif key == "cubes.show_count":
                lab.show_count.setChecked(value)
            elif key == "cubes.undo":
                lab.undo_cubes()
            elif key == "cubes.redo":
                lab.redo_cubes()
            else:
                raise AutomationUnavailable("unsupported_action")
        else:
            raise AutomationUnavailable("unsupported_action")


class AutomationIntegration(QObject):
    requested = pyqtSignal(object)
    status_changed = pyqtSignal()

    def __init__(self, panel, *, path=None):
        super().__init__(panel)
        self.panel, self.adapter = panel, AutomationAdapter(panel)
        self.path = Path(path) if path is not None else None
        self.server = None
        self.preferences = {"enabled": False}
        self.last_result = ""
        self._generation = 0
        self._closed = False
        self.requested.connect(self._run, Qt.ConnectionType.QueuedConnection)
        QApplication.instance().aboutToQuit.connect(self.shutdown)
        # The application and offscreen tests can destroy the parent without quitting Qt.
        # Use a plain callback: a slot on the QObject being destroyed may already be disconnected.
        self.destroyed.connect(lambda *_: self.shutdown())

    def load_preferences(self, value):
        enabled = isinstance(value, dict) and value.get("enabled") is True
        self.set_enabled(enabled, persist=False)

    def set_enabled(self, enabled, *, persist=True):
        enabled = enabled is True and not self._closed and not self.adapter._isolated()
        if enabled == self.preferences["enabled"] and (not enabled or self.server is not None):
            return
        self._generation += 1
        if self.server is not None:
            self.server.close()
            self.server = None
        self.preferences = {"enabled": False}
        if enabled:
            try:
                store = PrivateClassroomStore(self.path) if self.path is not None else None
                saved = store.load() if store else {}
                token = saved.get("token")
                if not isinstance(token, str) or len(token) != 43:
                    token = secrets.token_urlsafe(32)
                port = saved.get("port", 0)
                if type(port) is not int or not 1024 <= port <= 65535:
                    port = 0
                try:
                    server = AutomationServer(self._dispatch, token=token, port=port)
                except OSError:
                    server = AutomationServer(self._dispatch, token=token)
                if store:
                    try:
                        store.save({"token": token, "port": server.server.server_port})
                    except Exception:
                        server.close()
                        raise
                self.server = server
                self.preferences = {"enabled": True}
                self.last_result = ""
            except (OSError, ValueError):
                self.last_result = _text("连接未开启，请检查本机端口及配置目录。", "Connection could not start; check the local port and settings folder.")
        if persist:
            self.panel.save_settings()
        self.status_changed.emit()

    def _dispatch(self, kind, payload, deadline):
        future = Future()
        self.requested.emit((future, self._generation, kind, payload, deadline))
        return future

    @pyqtSlot(object)
    def _run(self, job):
        future, generation, kind, payload, deadline = job
        if not future.set_running_or_notify_cancel():
            return
        if time.monotonic() > deadline:
            future.set_result({"ok": False, "error": "expired"})
            return
        if generation != self._generation or not self.preferences["enabled"]:
            future.set_result({"ok": False, "error": "disabled"})
            return
        try:
            if self.adapter._isolated():
                raise AutomationUnavailable("teaching_isolated")
            if kind == "state":
                reply = {"ok": True, "state": self.adapter.snapshot()}
            elif kind == "catalog":
                data = catalog()
                for item in data["actions"]:
                    item["available"] = self.adapter.available(item["id"])
                reply = {"ok": True, "catalog": data}
            elif kind == "action":
                result = self.adapter.execute(payload["action"], payload["arguments"])
                reply = {"ok": True, "id": payload["id"], **result, "state": self.adapter.snapshot()}
                self.last_result = ACTION_BY_ID[payload["action"]]["label"] + "：" + result["message"]
            else:
                raise AutomationUnavailable("unsupported_request")
        except (ValueError, RuntimeError) as error:
            reason = str(error)
            safe = {"teaching_isolated", "classroom_locked", "input_busy", "feature_unavailable", "unsupported_action",
                    "invalid_arguments", "action_rejected", "whiteboard_required", "page_out_of_range", "page_limit",
                    "ppt_active", "ppt_unavailable", "ppt_command_rejected", "profile_not_found", "dual_board_required", "app_hidden",
                    "section_shape_unavailable", "section_position_unavailable", "cube_support_required"}
            reply = {"ok": False, "error": reason if reason in safe else "action_failed", "id": payload.get("id")}
        except Exception:
            reply = {"ok": False, "error": "action_failed", "id": payload.get("id")}
        future.set_result(reply)
        self.status_changed.emit()

    def pairing_info(self):
        if self.server is None:
            return None
        return {"protocol": 1, "endpoint": self.server.endpoint, "key": self.server.token}

    def settings_widget(self, parent=None):
        return AutomationSettings(self, parent)

    def shutdown(self):
        self._generation += 1
        self._closed = True
        if self.server is not None:
            self.server.close()
            self.server = None


def _text(zh, en):
    import i18n
    return zh if i18n.CURRENT == "zh" else en


class AutomationSettings(QWidget):
    def __init__(self, integration, parent=None):
        super().__init__(parent)
        self.integration = integration
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.enabled = WrappingCheckBox(_text("允许 ClassIsland 自动化联动", "Allow ClassIsland automation"))
        self.enabled.setAccessibleName(self.enabled.text())
        layout.addWidget(self.enabled)
        for zh, en in [
            ("在 ClassIsland 中按上课、下课、时间或软件状态安排操作。关闭后立即停止接收指令。", "Use ClassIsland schedules and conditions to control drawing tools. Turning this off stops accepting commands."),
            ("先安装 MyScreenDraw 联动插件，再复制配对信息，到 ClassIsland 插件设置中粘贴并连接。配对信息只给你信任的本机插件。", "Install the MyScreenDraw plugin, copy pairing information, then paste it in its ClassIsland settings. Share pairing information only with trusted local plugins."),
        ]:
            label = QLabel(_text(zh, en))
            label.setWordWrap(True)
            label.setObjectName("SettingsHint")
            layout.addWidget(label)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        from classisland_plugin_ui import PluginInstallWidget
        self.plugin_installer = PluginInstallWidget(integration.panel, self)
        layout.addWidget(self.plugin_installer)
        self.copy_button = WrappingButton(_text("复制配对信息", "Copy pairing information"))
        self.copy_button.clicked.connect(self.copy_pairing)
        layout.addWidget(self.copy_button)
        self.result = QLabel()
        self.result.setWordWrap(True)
        layout.addWidget(self.result)
        self.enabled.toggled.connect(integration.set_enabled)
        integration.status_changed.connect(self.refresh)
        self.timer = QTimer(self)
        self.timer.setInterval(1500)
        self.timer.timeout.connect(self.refresh)
        self.refresh()

    def showEvent(self, event):
        self.timer.start()
        self.refresh()
        super().showEvent(event)

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def refresh(self):
        owner = self.integration
        self.enabled.blockSignals(True)
        self.enabled.setChecked(owner.preferences["enabled"])
        self.enabled.blockSignals(False)
        server = owner.server
        self.copy_button.setEnabled(server is not None)
        if server is None:
            self.status.setText(_text("联动已关闭", "Automation is off"))
        else:
            active = server.last_client_at is not None and time.monotonic() - server.last_client_at < 5
            self.status.setText(_text("插件已连接" if active else "已开启，等待插件连接", "Plugin connected" if active else "Enabled; waiting for plugin"))
        self.result.setText(owner.last_result)

    def copy_pairing(self):
        value = self.integration.pairing_info()
        if value is not None:
            QApplication.clipboard().setText(json.dumps(value, separators=(",", ":")))
            self.result.setText(_text("已复制。请到 ClassIsland 的 MyScreenDraw 插件设置中粘贴。", "Copied. Paste in the MyScreenDraw plugin settings in ClassIsland."))
