# SPDX-License-Identifier: GPL-3.0-or-later
"""Two ordinary whiteboards with independent documents, controls and input."""
from __future__ import annotations

from contextlib import nullcontext
import copy
import json
import math
import shutil
import sys
import uuid
from pathlib import Path

from PyQt6 import sip
from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QEventPoint, QImage, QInputDevice, QMouseEvent, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QWidget

from i18n import tr, trf
from persistence import atomic_write_json, make_project_data, normalize_project_data
from runtime_paths import RuntimeContext
from ink_stroke import event_time

SIDES = ("left", "right")
_TYPES = {}


class _LocalTouchPoint:
    """Translate a native point without losing its reported area or pressure."""
    def __init__(self, point, position, state=None, *, sample_before_release=False):
        self.native, self.local, self.phase = point, QPointF(position), state
        self.sample_before_release = sample_before_release

    def position(self):
        return self.local

    def state(self):
        return self.phase if self.phase is not None else self.native.state()

    def __getattr__(self, name):
        return getattr(self.native, name)


class _LocalTouchFrame:
    def __init__(self, event, kind, points):
        self.native, self.kind, self.local_points = event, kind, points

    def type(self):
        return self.kind

    def points(self):
        return self.local_points

    def __getattr__(self, name):
        return getattr(self.native, name)


def _normal_types(core):
    """Use the running application's classes, including python main.py launches."""
    if core in _TYPES:
        return _TYPES[core]

    class BoardPanel(core.ControlPanel):
        def __init__(self, workspace, side, runtime):
            self.workspace, self.side = workspace, side
            self._board_ready = False
            super().__init__(runtime=runtime)
            self.begin_startup_ui()
            self.exit_requested.disconnect()
            self.exit_requested.connect(workspace.host.exit_requested.emit)
            self.setParent(workspace.host, self.windowFlags())
            self.file_sub_layout.addWidget(QLabel(tr("dual_title")))
            actions = QGridLayout()
            self.dual_file_buttons = {}
            for index, (key, callback) in enumerate((("dual_save", workspace.host.save_as),
                    ("dual_open", workspace.host.open_file), ("dual_export", workspace.host.export))):
                button = QPushButton(tr(key))
                button.clicked.connect(callback)
                actions.addWidget(button, index//2, index%2)
                self.dual_file_buttons[key] = button
            self.file_sub_layout.addLayout(actions)

        def workspace_geometry(self):
            return self.workspace.global_side_rect(self.side)

        def screen_geometry(self, *widgets):
            return self.workspace_geometry()

        def _adopt_windows(self):
            for window in tuple(vars(self).values()):
                if (isinstance(window, QWidget) and window is not self.canvas
                        and window is not self.workspace and window.isWindow()
                        and window.parentWidget() is None):
                    visible = window.isVisible()
                    window.setParent(self, window.windowFlags())
                    window._geometry_owner = self
                    if visible and self.runtime_context.ui_active:
                        window.show()

        def save_settings(self):
            if self._board_ready:
                self.workspace.changed.emit()

        def auto_save(self):
            if self._board_ready:
                self.workspace.host.save_state()

        def load_roster(self):
            self.roster, self.roster_drawn = [], set()

        def save_roster(self):
            self.save_settings()

        def toggle_whiteboard(self):
            self.workspace.host.exit_requested.emit()

        def close_to_background(self):
            self.workspace.host.exit_requested.emit()

        def open_dual_board(self):
            self.workspace.host.exit_requested.emit()

        def open_settings_panel(self):
            owner = self.workspace.host.owner
            if owner is not None:
                self.show_only_sub(None)
                return owner.open_settings_panel()
            return super().open_settings_panel()

        def open_text_input(self, item):
            self.workspace.claim_keyboard(self)
            return super().open_text_input(item)

        def _request_keyboard(self):
            self.workspace.claim_keyboard(self)
            return super()._request_keyboard()

        def close_text_input(self):
            # This tracks the side editing canvas text, not the current native
            # keyboard target (which can be a calculator or another control).
            super().close_text_input()
            if self.workspace.keyboard_owner is self:
                self.workspace.keyboard_owner = None

        def maybe_show_teaching_context_hint(self, context_id):
            return False

        def open_teaching_center(self):
            owner = self.workspace.host.owner
            return owner.open_teaching_center() if owner is not None else False

        def sync_canvas_input_mode(self):
            if self.canvas is not None:
                # Child HWNDs must not receive desktop passthrough styles.
                self.canvas.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
                self.canvas._mouse_passthrough = False
                self.canvas.setCursor(Qt.CursorShape.OpenHandCursor if self.canvas.is_roaming
                                      else Qt.CursorShape.ArrowCursor)

        def set_tool(self, state, button):
            self.workspace.finish_side(self.side)
            result = super().set_tool(state, button)
            self.save_settings()
            return result

        def set_drawing_mode(self, enabled):
            self.workspace.finish_side(self.side)
            return super().set_drawing_mode(enabled)

        def undo(self):
            self.workspace.finish_side(self.side)
            return super().undo()

        def redo(self):
            self.workspace.finish_side(self.side)
            return super().redo()

        def clear(self):
            self.workspace.finish_side(self.side)
            return super().clear()

        def bind_topmost_stack(self, *args, **kwargs):
            owner = self.workspace.host.owner
            if owner is not None and self.workspace.host.isVisible():
                return owner.bind_topmost_stack(*args, **kwargs)

        def raise_floating(self, widget, bind_owner=True):
            self._adopt_windows()
            if widget is None or not widget.isVisible():
                return
            from toolbar_windows import clamp_point_into
            widget.move(*clamp_point_into(widget.x(), widget.y(), widget.width(), widget.height(),
                                         self.workspace_geometry()))
            owner = self.workspace.host.owner
            if owner is not None:
                owner.raise_floating(widget, bind_owner=bind_owner)
            else:
                widget.raise_()

        def _ensure_above_canvas(self, widget):
            self.raise_floating(widget)

        def heartbeat_refresh(self):
            if not self._board_ready or not self.runtime_context.ui_active:
                return
            self.workspace.sync_shared_preferences()
            self._adopt_windows()
            self.sync_icon_buttons()
            self._sync_split_geometry()
            self.apply_window_opacity()
            # Never refocus one editor while the other student is typing.

        def sync_icon_buttons(self):
            # The ordinary whiteboard toggle and close button both return to
            # the host here. Keep the whiteboard return used by guided lessons,
            # without changing saved layouts or resurrecting a second exit.
            layouts = self.toolbar_button_layout
            tools = ["mode", "pen", "eraser", "board_style", "whiteboard"]
            # The guided board asks the student to click both history controls.
            if getattr(self, "_practice_history_controls", False):
                tools[3:3] = ["undo", "redo"]
            self.toolbar_button_layout = {profile: list(tools) for profile in layouts}
            try:
                return super().sync_icon_buttons()
            finally:
                self.toolbar_button_layout = layouts

        def update_whiteboard_ui(self):
            if self.canvas is not None:
                self.canvas.whiteboard_mode = True
            super().update_whiteboard_ui()
            self.btn_exit.hide()
            self.btn_exit.setText(tr("dual_exit"))
            self.btn_whiteboard.setText(tr("dual_exit"))
            for key in ("close", "whiteboard"):
                button = self.icon_buttons.get(key)
                if button is not None:
                    button.setText(tr("dual_exit"))
                    button.setToolTip(tr("dual_exit"))
                    button.setAccessibleName(tr("dual_exit"))
            if self._board_ready:
                self.workspace.changed.emit()

    class BoardCanvas(core.DrawingCanvas):
        def __init__(self, panel, workspace, side):
            self.workspace, self.side = workspace, side
            super().__init__(panel)
            self.setWindowState(Qt.WindowState.WindowNoState)
            self.setParent(workspace, Qt.WindowType.Widget)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        @staticmethod
        def event_pressure(event):
            value = getattr(event, "_board_pressure", None)
            return max(.05, float(value)) if value is not None else core.DrawingCanvas.event_pressure(event)

        def mark_content_changed(self, *args, **kwargs):
            super().mark_content_changed(*args, **kwargs)
            if getattr(self.panel, "_board_ready", False):
                self.workspace.changed.emit()

        def load_page(self, page):
            # A held contact from the previous page must be lifted before it
            # can write on this one, just as when switching tools.
            if self.side in self.workspace.canvases:
                self.workspace.finish_side(self.side)
            return super().load_page(page)

        def event(self, event):
            if event.type() in (QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate,
                                 QEvent.Type.TouchEnd, QEvent.Type.TouchCancel):
                return self.workspace.route_touch(event, self)
            return super().event(event)

        def mousePressEvent(self, event):
            if event.button() != Qt.MouseButton.LeftButton:
                return super().mousePressEvent(event)
            self.workspace.route_mouse(event, self)

        def mouseMoveEvent(self, event):
            if "mouse" not in self.workspace.contacts and not event.buttons():
                return super().mouseMoveEvent(event)
            self.workspace.route_mouse(event, self)

        def mouseReleaseEvent(self, event):
            if event.button() != Qt.MouseButton.LeftButton:
                return super().mouseReleaseEvent(event)
            self.workspace.route_mouse(event, self)

        def tabletEvent(self, event):
            self.workspace.route_tablet(event, self)

    _TYPES[core] = (BoardPanel, BoardCanvas)
    return BoardPanel, BoardCanvas


class SideState:
    """Automation reads the ordinary canvas; there is no second drawing model."""
    def __init__(self, panel):
        self.panel = panel

    @property
    def canvas(self):
        return self.panel.canvas

    @property
    def tool(self):
        return self.canvas.draw_state.lower()

    @property
    def color(self):
        return self.canvas.pen_color.name()

    @property
    def width(self):
        return self.canvas.pen_width

    @property
    def eraser_size(self):
        return self.canvas.eraser_size

    @property
    def eraser_type(self):
        return self.canvas.eraser_type.lower()

    @property
    def strokes(self):
        result = {}
        for segment in self.canvas.all_segments:
            line = segment["line"]
            item = result.setdefault(segment["id"], {"color": segment["pen"].color().name(),
                "width": segment["pen"].widthF(), "points": [(line.x1(), line.y1())]})
            item["points"].append((line.x2(), line.y2()))
        return result

    @property
    def undo(self):
        return self.canvas.undo_stack

    @property
    def redo(self):
        return self.canvas.redo_stack


class DualBoardCanvas(QWidget):
    changed = pyqtSignal()

    def __init__(self, host, *, core, preferences):
        super().__init__(host)
        self.host, self.core = host, core
        self.panels, self.canvases, self.sides = {}, {}, {}
        self.contacts, self.rejected = {}, set()
        self.keyboard_owner = None
        self._mouse_down, self.focus_side = False, "left"
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.resize(1200, 800)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        Panel, Canvas = _normal_types(core)
        source = host.owner.runtime_context if host.owner is not None else core.application_runtime()
        for side in SIDES:
            panel = Panel(self, side, RuntimeContext(source.paths, embedded=True))
            canvas = Canvas(panel, self, side)
            panel.canvas = canvas
            self.panels[side], self.canvases[side] = panel, canvas
            self.sides[side] = SideState(panel)
            layout.addWidget(canvas, 1)
            values = copy.deepcopy(preferences or panel.collect_settings())
            values["auto_dock_edge"] = side
            values.update(drawing_mode=True, draw_state="PEN", automation={"enabled": False})
            panel.load_settings(values=values)
            canvas.enter_whiteboard()
            canvas.show()
            panel._adopt_windows()
            panel.update_whiteboard_ui()
            if host.owner is not None:
                panel.classisland.shutdown()
                panel._local_classroom_guard = panel.classisland
                panel.classisland = host.owner.classisland
            panel._board_ready = True
            panel.pause_callbacks()
        layout.activate()

    def claim_keyboard(self, panel):
        if self.keyboard_owner is panel:
            return
        # Transfer the one live request before hiding the previous editor.
        panel.system_input.claim(panel)
        previous = self.keyboard_owner
        self.keyboard_owner = panel
        if previous is not None:
            if previous.canvas.editing_text_id is not None:
                previous.canvas.end_text_edit()
            else:
                previous.close_text_input()

    def sync_shared_preferences(self):
        owner = self.host.owner
        if owner is None or sip.isdeleted(owner):
            return
        keys = ("theme_name", "color_scheme", "custom_color_schemes", "ui_mode", "ui_radius",
                "ui_opacity", "toolbar_material", "submenu_animations_enabled")
        value = {key: copy.deepcopy(getattr(owner, key)) for key in keys}
        value["palm_eraser"] = dict(owner.canvas.palm_eraser.preferences)
        previous = getattr(self, "_shared_preferences", None)
        if value == previous:
            return
        self._shared_preferences = copy.deepcopy(value)
        for panel in self.panels.values():
            for key in keys:
                if previous is None or value[key] != previous[key]:
                    setattr(panel, key, copy.deepcopy(value[key]))
            panel.theme = dict(owner.theme)
            panel.apply_theme(relayout=False)
            if previous is None or value["palm_eraser"] != previous["palm_eraser"]:
                panel.canvas.palm_eraser.configure(value["palm_eraser"])
            panel.apply_window_opacity()

    def side_rect(self, side):
        canvas = self.canvases.get(side)
        if canvas is not None:
            return QRectF(canvas.geometry())
        half = self.width()//2
        return QRectF(0 if side == "left" else half, 0, half, self.height())

    def global_side_rect(self, side):
        rect = self.side_rect(side).toRect()
        rect.moveTopLeft(self.mapToGlobal(rect.topLeft()))
        return rect

    def to_model(self, side, point):
        rect = self.side_rect(side)
        return (point.x()-rect.x(), point.y()-rect.y()) if rect.contains(point) else None

    def _send(self, side, kind, position, modifiers=Qt.KeyboardModifier.NoModifier, *, pressure=1., device=None, timestamp=None):
        canvas = self.canvases[side]
        button = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton
        args = (kind, position, canvas.mapToGlobal(position), button,
            Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton, modifiers)
        event = QMouseEvent(*args, device) if device is not None else QMouseEvent(*args)
        event._board_pressure = pressure
        if timestamp is not None:
            event.timestamp = lambda: timestamp * 1000.0
        method = {QEvent.Type.MouseButtonPress: "mousePressEvent", QEvent.Type.MouseMove: "mouseMoveEvent",
                  QEvent.Type.MouseButtonRelease: "mouseReleaseEvent"}[kind]
        getattr(self.core.DrawingCanvas, method)(canvas, event)

    def _contact_side(self, point):
        side = next((s for s in SIDES if self.side_rect(s).contains(point)), None)
        practice = getattr(self.host.owner, '_dual_practice', None)
        return side if side is not None and (practice is None or practice.allows_contact(side)) else None

    def begin_contact(self, contact, point, *, pressure=1., modifiers=Qt.KeyboardModifier.NoModifier, timestamp=None, device=None):
        if contact in self.contacts or contact in self.rejected:
            return False
        side = self._contact_side(point)
        if side is None:
            return False
        if any(entry["side"] == side for entry in self.contacts.values()):
            self.rejected.add(contact)
            return False
        self.focus_side = side
        canvas = self.canvases[side]
        local = QPointF(*self.to_model(side, point))
        self.contacts[contact] = {"side": side, "last": local, "paused": False,
                                  "tool": canvas.draw_state, "modifiers": modifiers, "pressure": pressure,
                                  "timestamp": timestamp, "device": device}
        canvas.current_pressure = pressure
        canvas.setFocus(Qt.FocusReason.OtherFocusReason)
        self._send(side, QEvent.Type.MouseButtonPress, local, modifiers, pressure=pressure, device=device, timestamp=timestamp)
        return True

    def move_contact(self, contact, point, *, pressure=1., timestamp=None):
        entry = self.contacts.get(contact)
        if entry is None:
            return False
        entry["timestamp"], entry["pressure"] = timestamp, pressure
        side = entry["side"]
        local = self.to_model(side, point)
        if local is None:
            if not entry["paused"]:
                if entry["tool"] in ("PEN", "MARKER", "ERASER", "LASER"):
                    # Windows may coalesce a fast drag into one move outside
                    # the side. Preserve its in-bounds portion before lifting.
                    boundary = self._boundary_point(side, entry["last"], point)
                    self._send(side, QEvent.Type.MouseMove, boundary, entry["modifiers"],
                               pressure=pressure, device=entry.get("device"), timestamp=timestamp)
                    entry["last"] = boundary
                self._send(side, QEvent.Type.MouseButtonRelease, entry["last"], entry["modifiers"],
                           pressure=pressure, device=entry.get("device"), timestamp=timestamp)
                entry["paused"] = True
            return True
        local = QPointF(*local)
        if entry["paused"]:
            if entry["tool"] not in ("PEN", "MARKER", "ERASER", "LASER"):
                return True
            self._send(side, QEvent.Type.MouseButtonPress, local, entry["modifiers"],
                       pressure=pressure, device=entry.get("device"), timestamp=timestamp)
            entry["paused"] = False
        else:
            self._send(side, QEvent.Type.MouseMove, local, entry["modifiers"],
                       pressure=pressure, device=entry.get("device"), timestamp=timestamp)
        entry["last"] = local
        return True

    def _boundary_point(self, side, start, point):
        area = self.side_rect(side)
        end = point - area.topLeft()
        dx, dy = end.x()-start.x(), end.y()-start.y()
        limits = [1.]
        for origin, delta, maximum in ((start.x(), dx, area.width()-.01),
                                       (start.y(), dy, area.height()-.01)):
            if delta > 0:
                limits.append((maximum-origin)/delta)
            elif delta < 0:
                limits.append(-origin/delta)
        fraction = max(0., min(limits))
        return QPointF(start.x()+dx*fraction, start.y()+dy*fraction)

    def end_contact(self, contact):
        self.rejected.discard(contact)
        entry = self.contacts.pop(contact, None)
        if entry is not None:
            if not entry["paused"] and (not entry.get("touch") or entry.get("mouse")):
                self._send(entry["side"], QEvent.Type.MouseButtonRelease, entry["last"], entry["modifiers"],
                           pressure=entry.get("pressure", 1.), device=entry.get("device"), timestamp=entry.get("timestamp"))
            self.changed.emit()

    def finish_side(self, side):
        for contact, entry in list(self.contacts.items()):
            if entry["side"] == side:
                self.end_contact(contact)
                self.rejected.add(contact)
        canvas = self.canvases.get(side)
        if canvas is not None:
            canvas.finish_active_ink()
            canvas._cancel_all_pointers()
            canvas.palm_eraser.cancel(sequence_ended=True)
            canvas.palm_eraser.pen_active = False
            canvas._cancel_teaching_roam()
            canvas._board_gesture.clear()
            canvas._pan_point = None

    def finish_all(self):
        for side in SIDES:
            self.finish_side(side)
            canvas = self.canvases[side]
            canvas.cancel_pending_points()
            canvas._cancel_smart_recognition(drop_pending=True)
            if canvas.editing_text_id is not None:
                canvas.end_text_edit()
            self.panels[side].close_text_input()
        self._mouse_down = False

    def _position(self, source, point):
        # Qt 6 has floating-point mapping overloads. Integer mapping quantizes
        # high-resolution pen/touch samples before the realtime ink filter.
        return source.mapTo(self, QPointF(point)) if source is not self else QPointF(point)

    @staticmethod
    def _synthetic_mouse(event):
        return event.pointingDevice().type() in (QInputDevice.DeviceType.TouchScreen,
            QInputDevice.DeviceType.Stylus, QInputDevice.DeviceType.Airbrush)

    def route_mouse(self, event, source):
        if not self._synthetic_mouse(event):
            pos = self._position(source, event.position())
            if event.type() == QEvent.Type.MouseButtonPress:
                self.rejected.discard("mouse")
                self._mouse_down = self.begin_contact("mouse", pos, modifiers=event.modifiers(),
                                                     timestamp=event_time(event), device=event.pointingDevice())
            elif event.type() == QEvent.Type.MouseMove:
                self.move_contact("mouse", pos, timestamp=event_time(event))
            elif event.type() == QEvent.Type.MouseButtonRelease:
                self.move_contact("mouse", pos, timestamp=event_time(event))
                self.end_contact("mouse")
                self._mouse_down = False
        event.accept()

    def route_tablet(self, event, source):
        device = event.pointingDevice()
        contact = ("pen", device.systemId(), device.uniqueId().numericId())
        pos = self._position(source, event.position())
        if event.type() == QEvent.Type.TabletPress:
            self.rejected.discard(contact)
            if self.begin_contact(contact, pos, pressure=event.pressure(), modifiers=event.modifiers(),
                                  timestamp=event_time(event), device=device):
                self.canvases[self.contacts[contact]["side"]].palm_eraser.pen_event(event.type())
        elif event.type() == QEvent.Type.TabletMove:
            self.move_contact(contact, pos, pressure=event.pressure(), timestamp=event_time(event))
        elif event.type() == QEvent.Type.TabletRelease:
            entry = self.contacts.get(contact)
            self.move_contact(contact, pos, pressure=entry.get("pressure", 1.) if entry else 1., timestamp=event_time(event))
            self.end_contact(contact)
            if entry is not None:
                self.canvases[entry["side"]].palm_eraser.pen_event(event.type())
        event.accept()

    def route_touch(self, event, source):
        device = event.pointingDevice().systemId()
        prefix = ("touch", device)
        was_active = {side: any(e["side"] == side and not e["paused"] and e.get("touch")
                               for e in self.contacts.values()) for side in SIDES}
        frames = {side: [] for side in SIDES}
        for point in event.points():
            contact = ("touch", device, point.id())
            # Qt can group both students' points into the first child's event.
            pos = self.mapFromGlobal(point.globalPosition())
            state = point.state()
            if point.state() == QEventPoint.State.Pressed:
                self.rejected.discard(contact)
                side = self._contact_side(pos)
                if side is None or any(e["side"] == side and
                        (not e.get("touch") or key[:2] != prefix) for key, e in self.contacts.items()):
                    self.rejected.add(contact)
                    continue
                self.contacts[contact] = {"side": side, "paused": False, "touch": True, "mouse": False,
                    "last": QPointF(*self.to_model(side, pos)), "tool": self.canvases[side].draw_state,
                    "device": event.pointingDevice(), "modifiers": event.modifiers()}
                self.focus_side = side
            entry = self.contacts.get(contact)
            if entry is None or not entry.get("touch"):
                continue
            side = entry["side"]
            previous = QPointF(entry["last"])
            local = self.to_model(side, pos)
            continuous = entry["tool"] in ("PEN", "MARKER", "ERASER", "LASER") and not self.canvases[side].is_roaming
            if local is None:
                if entry["paused"]:
                    continue
                local = self._boundary_point(side, previous, pos) if continuous else previous
                state, entry["paused"] = QEventPoint.State.Released, True
                entry["last"] = local
            else:
                local = QPointF(*local)
                if entry["paused"]:
                    if state == QEventPoint.State.Released or (entry["tool"] not in
                            ("PEN", "MARKER", "ERASER", "LASER") and not self.canvases[side].is_roaming):
                        continue
                    state, entry["paused"] = QEventPoint.State.Pressed, False
                entry["last"] = local
            frames[side].append((entry, _LocalTouchPoint(point, local, state,
                sample_before_release=continuous and state == QEventPoint.State.Released and local != previous)))
        for side, items in frames.items():
            if not items:
                continue
            active = any(p.state() != QEventPoint.State.Released for _, p in items)
            kind = QEvent.Type.TouchUpdate if was_active[side] else QEvent.Type.TouchBegin
            if not active:
                kind = QEvent.Type.TouchEnd
            if any(point.sample_before_release for _, point in items):
                # A coalesced final touch position still belongs to this side.
                # Deliver its clipped movement through the normal touch owner
                # before release, including palm erasure and fallback mouse ink.
                updates = [(entry, _LocalTouchPoint(point.native, point.position(),
                    QEventPoint.State.Updated if point.sample_before_release else QEventPoint.State.Stationary))
                    for entry, point in items if point.state() != QEventPoint.State.Pressed]
                self._deliver_touch_frame(event, side, QEvent.Type.TouchUpdate, updates)
            self._deliver_touch_frame(event, side, kind, items)
        for point in event.points():
            if point.state() == QEventPoint.State.Released:
                contact = (*prefix, point.id())
                self.contacts.pop(contact, None)
                self.rejected.discard(contact)
                self.changed.emit()
        if event.type() in (QEvent.Type.TouchEnd, QEvent.Type.TouchCancel):
            sides = set()
            for contact in list(self.contacts):
                if isinstance(contact, tuple) and contact[:2] == prefix:
                    sides.add(self.contacts[contact]["side"])
                    self.end_contact(contact)
            for side in sides:
                self.core.DrawingCanvas.event(self.canvases[side], QEvent(QEvent.Type.TouchCancel))
            self.rejected = {c for c in self.rejected if not isinstance(c, tuple) or c[:2] != prefix}
        event.accept()
        return True

    def _deliver_touch_frame(self, event, side, kind, items):
        canvas = self.canvases[side]
        if (canvas.smart_multitouch_enabled and canvas.draw_state in canvas.TOUCH_TOOLS
                and any(point.state() == QEventPoint.State.Pressed for _, point in items)):
            # A new finger can arrive in the same frame that the primary one
            # exits. Commit its already sampled mouse-path ink before normal
            # multi-pointer takeover would discard that synthetic mouse path.
            for entry, point in items:
                if entry.get("mouse") and point.state() == QEventPoint.State.Released:
                    self._send(side, QEvent.Type.MouseButtonRelease, point.position(), event.modifiers(),
                               pressure=point.pressure(), device=event.pointingDevice(), timestamp=event_time(event))
                    entry["mouse"] = False
        frame = _LocalTouchFrame(event, kind, [point for _, point in items])
        if canvas._handle_touch(frame) or canvas.palm_eraser.follow_primary(frame):
            for entry, _ in items:
                entry["mouse"] = False
            return
        for entry, point in items:
            state = point.state()
            if state == QEventPoint.State.Pressed:
                if any(e["side"] == side and e.get("mouse") for e in self.contacts.values()):
                    continue
                entry["mouse"] = True
                mouse_kind = QEvent.Type.MouseButtonPress
            elif entry.get("mouse") and state in (QEventPoint.State.Updated, QEventPoint.State.Released):
                mouse_kind = QEvent.Type.MouseMove if state == QEventPoint.State.Updated else QEvent.Type.MouseButtonRelease
            else:
                continue
            self._send(side, mouse_kind, point.position(), event.modifiers(),
                       pressure=point.pressure(), device=event.pointingDevice(), timestamp=event_time(event))
            if state == QEventPoint.State.Released:
                entry["mouse"] = False

    def event(self, event):
        if event.type() in (QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd, QEvent.Type.TouchCancel):
            return self.route_touch(event, self)
        return super().event(event)

    def mousePressEvent(self, event):
        self.route_mouse(event, self)

    def mouseMoveEvent(self, event):
        self.route_mouse(event, self)

    def mouseReleaseEvent(self, event):
        self.route_mouse(event, self)

    def tabletEvent(self, event):
        self.route_tablet(event, self)

    def keyPressEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier and event.key() in (Qt.Key.Key_Z, Qt.Key.Key_Y):
            (self.undo_side if event.key() == Qt.Key.Key_Z else self.redo_side)(self.focus_side)
            event.accept()
        else:
            super().keyPressEvent(event)

    def _panel(self, side):
        if side not in SIDES:
            raise ValueError("Invalid board side")
        return self.panels[side]

    def set_side_tool(self, side, tool):
        panel = self._panel(side)
        state = str(tool).upper()
        buttons = {"PEN": panel.btn_pen, "MARKER": panel.btn_pen, "LASER": panel.btn_pen,
                   "ERASER": panel.btn_eraser, "SHAPE": panel.btn_shape,
                   "TEXT": panel.btn_text, "SELECT": panel.btn_select}
        if state not in buttons:
            raise ValueError("Invalid board tool")
        panel.set_tool(state, buttons[state])

    def set_side_color(self, side, color):
        if not isinstance(color, str) or not QColor(color).isValid():
            raise ValueError("Invalid color")
        panel = self._panel(side)
        self.finish_side(side)
        panel.canvas.pen_color = QColor(color)
        panel.sync_settings_ui()
        panel.refresh_annotate_badge()
        self.changed.emit()

    def set_side_width(self, side, width):
        if type(width) not in (int, float) or not math.isfinite(width) or not 1 <= width <= 40:
            raise ValueError("Invalid width")
        panel = self._panel(side)
        self.finish_side(side)
        panel.canvas.pen_width = int(width)
        panel.pen_slider.setValue(int(width))
        self.changed.emit()

    def set_side_eraser(self, side, *, kind=None, size=None):
        panel = self._panel(side)
        if kind is not None and kind not in ("circle", "stroke"):
            raise ValueError("Invalid eraser")
        if size is not None and (type(size) not in (int, float) or not math.isfinite(size) or not 1 <= size <= 200):
            raise ValueError("Invalid eraser size")
        self.finish_side(side)
        if kind is not None:
            panel.set_eraser_type(kind.upper())
        if size is not None:
            panel.e_slider.setValue(int(size))
        self.changed.emit()

    def undo_side(self, side):
        self.finish_side(side)
        self._panel(side).undo()

    def redo_side(self, side):
        self.finish_side(side)
        self._panel(side).redo()

    def clear_side(self, side):
        self.finish_side(side)
        self._panel(side).clear()

    def state_summary(self):
        return {side: {"tool": state.tool, "color": state.color, "width": state.width,
                       "strokes": len(state.strokes)} for side, state in self.sides.items()}

    def document(self):
        sides = {}
        for side, panel in self.panels.items():
            canvas = panel.canvas
            # save_current_page finishes erasing: never use it for autosaving
            # while the other student still has a contact down.
            pages = list(canvas.pages) or [canvas.live_page()]
            pages[canvas.current_page] = canvas.live_page()
            document = make_project_data(pages=[self.core.serialize_page(p) for p in pages],
                current_page=canvas.current_page, whiteboard_mode=True,
                board_style=canvas.board_style, app_version=self.core.APP_VERSION)
            document.pop("saved_at", None)
            sides[side] = {"document": document, "settings": panel.collect_settings()}
        return {"format": "myscreendraw-dual-board", "version": 2, "sides": sides}

    def _migrate_legacy(self, payload):
        if payload.get("format") != "myscreendraw-dual-board" or set(payload.get("sides", {})) != set(SIDES):
            raise ValueError("Invalid legacy board")
        def number(value, low, high):
            if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
                raise ValueError("Invalid legacy number")
            return float(value)
        result, count = {}, 0
        for side in SIDES:
            value = payload["sides"][side]
            if (not isinstance(value, dict) or value.get("tool") not in ("pen", "eraser")
                    or value.get("eraser_type") not in ("circle", "stroke")
                    or not isinstance(value.get("color"), str) or not QColor(value["color"]).isValid()
                    or not isinstance(value.get("strokes"), dict) or len(value["strokes"]) > 20000):
                raise ValueError("Invalid legacy state")
            width = number(value.get("width"), 1, 40)
            size = number(value.get("eraser_size"), 8, 120)
            segments = []
            for key, stroke in value["strokes"].items():
                if (not isinstance(key, str) or not key or len(key) > 100 or not isinstance(stroke, dict)
                        or not isinstance(stroke.get("color"), str) or not QColor(stroke["color"]).isValid()
                        or not isinstance(stroke.get("points"), list) or not stroke["points"]):
                    raise ValueError("Invalid legacy stroke")
                ink_width = number(stroke.get("width"), 1, 40)
                points = []
                count += len(stroke["points"])
                if count > 300000:
                    raise ValueError("Legacy board too large")
                for point in stroke["points"]:
                    if not isinstance(point, (list, tuple)) or len(point) != 2:
                        raise ValueError("Invalid legacy point")
                    points.append([number(point[0], 0, 900), number(point[1], 0, 800)])
                for start, end in zip(points, points[1:] or points):
                    segments.append({"id": key, "p1": start, "p2": end,
                        "color": QColor(stroke["color"]).name(), "width": ink_width})
            canvas = self.canvases[side]
            page = {"segments": segments, "texts": [], "shapes": [], "images": [],
                    "view": {"x": 0., "y": 0., "zoom": max(.1, min(canvas.width()/900, canvas.height()/800, 1.))}}
            document = make_project_data(pages=[page], current_page=0, whiteboard_mode=True,
                                         board_style="WHITE", app_version=self.core.APP_VERSION)
            settings = {"pen_style": "pen", "pen_profiles": {"pen": {"color": value["color"], "width": width}},
                "eraser_type": value["eraser_type"].upper(), "eraser_size": size, "draw_state": value["tool"].upper()}
            result[side] = {"document": document, "settings": settings}
        return {"version": 2, "sides": result}

    def load_document(self, payload):
        if isinstance(payload, dict) and payload.get("version") == 1:
            payload = self._migrate_legacy(payload)
        if not isinstance(payload, dict) or payload.get("version") != 2 or not isinstance(payload.get("sides"), dict):
            raise ValueError("Unsupported dual whiteboard document")
        pending = {}
        for side in SIDES:
            value = payload["sides"].get(side)
            if not isinstance(value, dict) or not isinstance(value.get("settings", {}), dict):
                raise ValueError("Invalid board data")
            doc = normalize_project_data(value.get("document"))
            pages = [self.core.deserialize_page(p) for p in doc["pages"]]
            pending[side] = (doc, pages, copy.deepcopy(value.get("settings", {})))
        # Both documents must validate before either live canvas is replaced.
        self.finish_all()
        for side, (doc, pages, settings) in pending.items():
            panel = self.panels[side]
            canvas = panel.canvas
            panel._board_ready = False
            settings = {**panel.collect_settings(), **settings}
            settings.update(automation={"enabled": False}, classisland={})
            shared = panel.classisland
            panel.classisland = getattr(panel, "_local_classroom_guard", shared)
            try:
                panel.load_settings(values=settings)
            finally:
                panel.classisland = shared
            canvas.pages, canvas.current_page = pages, doc["current_page"]
            canvas.whiteboard_mode, canvas.board_style = True, doc["board_style"]
            canvas.load_page(pages[canvas.current_page])
            canvas.reset_history()
            panel.project_path = None
            panel.update_whiteboard_ui()
            panel._board_ready = True
        self.changed.emit()

    def export_image(self, path):
        image = QImage(self.size(), QImage.Format.Format_RGB32)
        image.fill(QColor("#ffffff"))
        painter = QPainter(image)
        for canvas in self.canvases.values():
            painter.drawPixmap(canvas.pos(), canvas.render_page_pixmap(canvas.live_page(), canvas.size()))
        painter.setPen(QPen(QColor("#aeb8c3"), 2))
        painter.drawLine(self.width()//2, 0, self.width()//2, self.height())
        painter.end()
        if not image.save(str(path), "PNG"):
            raise OSError("Image save failed")


class DualBoardWindow(QWidget):
    exit_requested = pyqtSignal()

    def __init__(self, path=None, parent=None, *, owner=None, validate_path=None):
        super().__init__(parent)
        self.owner = owner
        self._validate_path = validate_path or (lambda path, **kwargs: path)
        self.setWindowTitle(tr("dual_title"))
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.resize(1200, 800)
        self.setMinimumSize(800, 460)
        self.path = Path(path) if path else None
        self._saving = self._restoring = self._restore_failed = self._dirty = False
        self._recovery_copy = None
        self._root_windows = []
        self._shown_once = False
        self.status = QLabel(self)
        self.status.setWordWrap(True)
        self.status.hide()
        core = sys.modules[type(owner).__module__] if owner is not None else __import__("main")
        self.workspace = DualBoardCanvas(self, core=core, preferences=owner.collect_settings() if owner is not None else None)
        self.toolbars = {side: p.toolbar_window for side, p in self.workspace.panels.items()}
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(400)
        self.save_timer.timeout.connect(self.save_state)
        self.workspace.changed.connect(self._changed)
        self.exit_requested.connect(self._return_to_whiteboard)
        if self.path and self.path.is_file():
            try:
                self._restoring = True
                self._load(self.path)
            except (OSError, ValueError, TypeError, RecursionError):
                self._restore_failed = True
                self._status(tr("dual_file_error"))
            finally:
                self._restoring = False

    def _status(self, text):
        self.status.setText(text)
        self.status.setStyleSheet("background: #fff0d1; color: #352100; padding: 8px;")
        self.status.adjustSize()
        self.status.move(max(0, (self.width()-self.status.width())//2), 4)
        self.status.show()
        self.status.raise_()

    def floating_windows(self):
        return [window for panel in self.workspace.panels.values() for window in panel.floating_stack()]

    def owns_widget(self, widget):
        # QWidget.isAncestorOf stops at top-level Tool window boundaries.
        while isinstance(widget, QWidget):
            if widget is self:
                return True
            widget = widget.parentWidget()
        return False

    def resizeEvent(self, event):
        if self.workspace.contacts:
            self.workspace.finish_all()
        self.workspace.setGeometry(self.rect())
        self.workspace.layout().activate()
        for panel in self.workspace.panels.values():
            if panel.auto_dock_controls:
                panel._dock_main_controls()
            else:
                panel._sync_split_geometry()
            panel._position_page_rail()
        super().resizeEvent(event)

    def showEvent(self, event):
        self._restoring = True
        if self.owner is not None:
            side_windows = set(self.floating_windows())
            teaching = set(self.owner.lifecycle.teaching_windows())
            roots = [w for w in self.owner.floating_stack()
                     if w is not self and w not in side_windows and w not in teaching]
            # A teaching suspension hides the ordinary controls already. Keep
            # the pre-dual list so returning after resume can still show them.
            if not (getattr(self.owner, '_dual_practice', None) is not None
                    and self.owner._teaching_suspended):
                self._root_windows = roots
            for window in roots:
                window.hide()
        self.workspace.setGeometry(self.rect())
        self.workspace.layout().activate()
        self.workspace.sync_shared_preferences()
        for side, panel in self.workspace.panels.items():
            panel.runtime_context.activate()
            panel.lifecycle.state = self.workspace.core.LifecycleState.SHOWING
            if not self._shown_once:
                area = panel.workspace_geometry()
                panel.logo_window.move(area.left()+12, area.top()+12)
                panel._split_position_restored = True
            panel.complete_startup_ui()
            panel.update_whiteboard_ui()
            panel.timer.start(panel.HEARTBEAT_MS)
        self._shown_once = True
        self._restoring = False
        super().showEvent(event)

    def hideEvent(self, event):
        self.workspace.finish_all()
        self.save_timer.stop()
        self.save_state()
        for panel in self.workspace.panels.values():
            panel.pause_callbacks()
            panel._stop_submenu_animations(hide_overlay=True, snap_open=False)
            for window in panel.floating_stack():
                window.hide()
            panel.runtime_context.ui_active = False
        owner = self.owner
        if (owner is not None and not sip.isdeleted(owner)
                and owner.canvas is not None and not sip.isdeleted(owner.canvas)
                and not QApplication.closingDown() and owner.runtime_context.ui_active
                and owner.lifecycle.state == self.workspace.core.LifecycleState.SHOWING
                and not (owner.ppt is not None and owner.ppt.active)):
            for window in self._root_windows:
                window.show()
            owner._bound_key = None
            owner.update_whiteboard_ui()
            owner._dock_main_controls()
        if not (owner is not None and not sip.isdeleted(owner)
                and getattr(owner, '_dual_practice', None) is not None
                and owner._teaching_suspended):
            self._root_windows = []
        super().hideEvent(event)

    def _return_to_whiteboard(self):
        practice = getattr(self.owner, '_dual_practice', None)
        with practice.returning() if practice is not None else nullcontext():
            self.hide()

    def closeEvent(self, event):
        event.ignore()
        self.exit_requested.emit()

    def _changed(self):
        if not self._saving and not self._restoring:
            self._dirty = True
            self.save_timer.start()

    def save_state(self):
        if self.path and not self._saving:
            if self._restore_failed and not self._dirty:
                return True
            self._saving = True
            try:
                if self._restore_failed and self._recovery_copy is None:
                    backup = self.path.with_name(self.path.stem+".unreadable-"+uuid.uuid4().hex+self.path.suffix)
                    shutil.copy2(self._validate_path(self.path), self._validate_path(backup, write=True))
                    self._recovery_copy = backup
                atomic_write_json(str(self._validate_path(self.path, write=True)), self.workspace.document())
                if self._restore_failed:
                    self._status(trf("dual_recovery_saved", path=str(self._recovery_copy)))
                self._restore_failed, self._dirty = False, False
            except (OSError, ValueError):
                self._status(tr("dual_save_error"))
                return False
            finally:
                self._saving = False
        return True

    def _load(self, path):
        with open(self._validate_path(path), "rb") as stream:
            raw = stream.read(64*1024*1024+1)
        if len(raw) > 64*1024*1024:
            raise ValueError("Dual board file too large")
        self.workspace.load_document(json.loads(raw.decode("utf-8-sig")))

    def save_as(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("dual_save"), "answers.msddouble", "MyScreenDraw (*.msddouble)")
        if path:
            try:
                atomic_write_json(self._validate_path(path, write=True), self.workspace.document())
            except (OSError, ValueError):
                self._status(tr("dual_save_error"))

    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("dual_open"), "", "MyScreenDraw (*.msddouble)")
        if path and self.save_state():
            try:
                self._load(path)
            except (OSError, ValueError, TypeError, RecursionError):
                self._status(tr("dual_file_error"))

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("dual_export"), "answers.png", "PNG (*.png)")
        if path:
            try:
                self.workspace.export_image(self._validate_path(path, write=True))
            except (OSError, ValueError):
                self._status(tr("dual_save_error"))
