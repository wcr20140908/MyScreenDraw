# SPDX-License-Identifier: GPL-3.0-or-later
"""Qt contact adapter and temporary canvas erasure. Never selects another tool."""
import time

from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QEventPoint, QInputDevice, QPen

from palm_eraser import PalmEraser, TouchContact, config_from_preferences, normalize_preferences


def touch_contacts(event):
    """Only digitizer-reported area is evidence; pressure/trackpads are not area."""
    try:
        device = event.pointingDevice()
        if device is None or device.type() != QInputDevice.DeviceType.TouchScreen:
            return None
        has_area = bool(device.capabilities() & QInputDevice.Capability.Area)
        phases = {QEventPoint.State.Pressed: "pressed", QEventPoint.State.Updated: "updated",
                  QEventPoint.State.Stationary: "stationary", QEventPoint.State.Released: "released"}
        contacts = []
        for point in event.points():
            position, ellipse = point.position(), None
            if has_area:
                try:
                    size = point.ellipseDiameters()
                    ellipse = (size.width(), size.height())
                except (AttributeError, TypeError, RuntimeError):
                    pass
            contacts.append(TouchContact(point.id(), phases[point.state()],
                                        (position.x(), position.y()), ellipse))
        return contacts
    except (AttributeError, KeyError, TypeError, RuntimeError):
        return None


class PalmCanvasController:
    def __init__(self, canvas):
        self.canvas = canvas
        self.clock = time.perf_counter
        self.preferences = normalize_preferences(None)
        self.core = PalmEraser(config_from_preferences(self.preferences))
        self.active = False
        self.owns_touch = False
        self.cursor = None
        self.pen_active = False
        self._context = None
        self._sequence_cancelled = False
        self._mouse_touch = False

    def configure(self, value):
        preferences = normalize_preferences(value)
        if preferences == self.preferences:
            return
        self.cancel()
        self.preferences = preferences
        self.core.configure(config_from_preferences(preferences))

    def _set_cursor(self, value):
        previous, self.cursor = self.cursor, value
        for cursor in (previous, value):
            if cursor is not None:
                position, radius = cursor
                self.canvas.update(QRectF(position.x()-radius-3, position.y()-radius-3,
                                          radius*2+6, radius*2+6).toAlignedRect())

    def end_before_edit(self):
        """Called by canvas._finish_erase before another operation takes ownership."""
        self.core.cancel()
        self.active = False
        self._context = None
        self._set_cursor(None)

    def cancel(self, *, sequence_ended=False):
        owned = self.owns_touch
        self.canvas._finish_erase()
        self.core.cancel(sequence_ended=sequence_ended)
        if owned and sequence_ended:
            # Consume late updates, but accept a fresh TouchBegin after Qt cancellation.
            self._sequence_cancelled = True
        return owned

    def pen_event(self, kind):
        if kind == QEvent.Type.TabletPress:
            self.pen_active = True
            self.cancel()
        elif kind == QEvent.Type.TabletRelease:
            self.pen_active = False

    def suppresses_mouse(self, event):
        try:
            touch = event.pointingDevice().type() == QInputDevice.DeviceType.TouchScreen
        except (AttributeError, RuntimeError):
            touch = False
        if self.owns_touch and touch:
            return True
        if event.type() == QEvent.Type.MouseButtonPress:
            self._mouse_touch = touch
            if not touch:
                self.cancel()
        return False

    def _context_key(self):
        c = self.canvas
        return (c.draw_state, c.is_drawing_mode, c.whiteboard_mode, c._page_id,
                c.board_view_active, c.board_view.zoom, c.board_view.x, c.board_view.y)

    def handle(self, event):
        c = self.canvas
        if not self.preferences["enabled"] and not self.owns_touch:
            return False
        contacts = touch_contacts(event)
        if contacts is None:
            if self.owns_touch:
                self.cancel()
            return self.owns_touch
        fresh = (event.type() == QEvent.Type.TouchBegin and contacts
                 and all(point.phase == "pressed" for point in contacts))
        if fresh:
            # Qt need not deliver TouchEnd after an ignored ordinary-finger
            # TouchBegin. A genuine new TouchBegin is a new sequence boundary.
            if self.owns_touch:
                self.cancel()
            self.core.cancel(sequence_ended=True)
            self.owns_touch = False
            self._sequence_cancelled = False
        if self._sequence_cancelled:
            if contacts and any(point.phase != "released" for point in contacts):
                return True
        if self._context is not None and self._context != self._context_key():
            self.cancel()
        if fresh:
            c._touch_sequence_since = self.clock()
        # Only a proven touchscreen-generated mouse stroke may be discarded.
        synthetic_ink = self._mouse_touch and c._mouse_stroke_belongs_to_touch(event.points())
        writing = bool(c._pointer_slots or (c.last_point is not None and not synthetic_ink)
                       or (c.pending_undo is not None and not self.active))
        decision = self.core.update(contacts, timestamp=self.clock(),
            drawing_allowed=bool(c.is_drawing_mode and c.draw_state in c.TOUCH_TOOLS),
            roaming=bool(c.is_roaming), pen_active=self.pen_active,
            writing_active=writing, zoom=c.board_view.zoom if c.board_view_active else 1.0)
        claimed = decision.consume_touch or self.owns_touch
        if decision.consume_touch and not self.owns_touch:
            if synthetic_ink:
                c._discard_mouse_path_stroke(event.points())
            self.owns_touch = True
            self._context = self._context_key()
            c._cancel_smart_recognition(drop_pending=True)
            # Clear any previous marker/hold HUD as palm ownership begins.
            c.update()
            if c.panel:
                c.panel.show_only_sub(None)
        if decision.action == "begin":
            c.pending_undo = {c.DELTA_MARK: "erase", "samples": []}
            c.last_erase_point = None
            self.active = True
        if decision.action in ("begin", "move"):
            position = c.to_document(QPointF(*decision.position))
            radius = decision.radius_document
            c.mouse_pos = position
            # Scope the circular eraser parameters to this synchronous sample.
            # User choices and persisted normal-eraser settings never change.
            kind, size = c.eraser_type, c.eraser_size
            try:
                c.eraser_type, c.eraser_size = "CIRCLE", 2 * radius
                c.execute_erase_path(position)
            except Exception:
                self.cancel()
                raise
            finally:
                c.eraser_type, c.eraser_size = kind, size
            self._set_cursor((position, radius))
        elif decision.action == "end":
            c._finish_erase()
        if not contacts or all(point.phase == "released" for point in contacts):
            # Keep the final synthetic release suppressed until the next touch begins.
            self.owns_touch = False
            self._context = None
            self._sequence_cancelled = False
        if claimed:
            c._touch_owns_input = True
        return claimed

    def paint(self, painter):
        if self.cursor is None:
            return
        position, radius = self.cursor
        painter.save()
        pen = QPen(QColor(0, 190, 190, 220), 2)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.setBrush(QColor(0, 190, 190, 25))
        painter.drawEllipse(position, radius, radius)
        painter.restore()
