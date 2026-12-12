# SPDX-License-Identifier: GPL-3.0-or-later
"""Interactive spatial teaching: solids, sections and unit-cube exercises."""
from __future__ import annotations

import json
import math
from pathlib import Path

from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QEventPoint, QInputDevice, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSlider, QSpinBox,
    QTabWidget, QToolButton, QVBoxLayout, QWidget)

from geometry3d import (Camera, CubeArrangement, HIGHLIGHTS, KINDS, SectionChoice,
    cross, cube_mesh, describe_section, dot, make_solid, section_basis, section_choices,
    section_matches_target, section_position_limits, triangle_properties, sub, unit)
from i18n import tr, trf
from persistence import atomic_write_json
from wrapping_controls import WrappingButton as QPushButton


def _exercise_number(value, minimum, maximum, *, integer=False):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or integer and type(value) is not int or not minimum <= value <= maximum
            or not math.isfinite(value)):
        raise ValueError("Invalid exercise number")
    return value


def _exercise_fields(value, fields):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError("Invalid exercise state")
    return value


def _positioned_section(solid, base, bounds, middle, value):
    if base is None:
        return None
    low, high = bounds
    if value == middle:
        return base
    if high <= low:
        raise ValueError("This section has a fixed position")
    if value < middle:
        offset = low+(base.offset-low)*value/middle
    else:
        offset = base.offset+(high-base.offset)*(value-middle)/(1000-middle)
    result = describe_section(solid, base.normal, offset)
    if not section_matches_target(result, base.target):
        raise ValueError("Position does not preserve the selected section shape")
    return SectionChoice(base.target, base.normal, offset, result)


def _distance(point, a, b):
    dx, dy = b.x()-a.x(), b.y()-a.y()
    length = dx*dx+dy*dy
    t = 0 if not length else max(0., min(1., ((point.x()-a.x())*dx+(point.y()-a.y())*dy)/length))
    return math.hypot(point.x()-a.x()-t*dx, point.y()-a.y()-t*dy)


def _section_markers(result):
    count = len(result.points)
    if result.sides:
        return list(range(count))
    if not count:
        return []
    indices = set()
    if result.straight_edges:
        low,high = min(p[2] for p in result.points),max(p[2] for p in result.points)
        for i,a in enumerate(result.points):
            b = result.points[(i+1)%count]
            if any(abs(a[2]-z)<1e-8 and abs(b[2]-z)<1e-8 for z in (low,high)):
                indices.update((i,(i+1)%count))
    for i in (0,count//2,count//4,3*count//4):
        if len(indices)<4:
            indices.add(i)
    return sorted(indices)


def _paint_section_markers(painter, points, indices):
    painter.setBrush(QColor("#b82049"))
    painter.setPen(QPen(QColor("white"), 1))
    for number,index in enumerate(indices):
        point = points[index]
        painter.drawEllipse(point, 3.5, 3.5)
        painter.setPen(QColor("#8b1537"))
        painter.drawText(QRectF(point.x()+4,point.y()-21,22,20), Qt.AlignmentFlag.AlignCenter, chr(65+number))
        painter.setPen(QPen(QColor("white"), 1))


class TouchToolButton(QToolButton):
    """Direct taps, without also accepting Qt's synthesized mouse click."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents)
        self._tap = None

    def event(self, event):
        if event.type() in (QEvent.Type.TouchBegin,QEvent.Type.TouchUpdate,QEvent.Type.TouchEnd):
            points = event.points()
            if event.type() == QEvent.Type.TouchBegin:
                self._tap = (points[0].id(),QPointF(points[0].position())) if len(points)==1 else None
            if len(points)!=1:
                self._tap = None
            if self._tap is not None:
                identifier, origin = self._tap
                point = points[0]
                if point.id()!=identifier or (point.position()-origin).manhattanLength()>12:
                    self._tap = None
                elif event.type() == QEvent.Type.TouchEnd:
                    self._tap = None
                    if self.isEnabled() and QRectF(self.rect()).contains(point.position()):
                        self.click()
            event.accept()
            return True
        if event.type() in (QEvent.Type.TouchCancel,QEvent.Type.Hide,QEvent.Type.WindowDeactivate):
            self._tap = None
        return super().event(event)

    def mousePressEvent(self,event):
        if event.pointingDevice().type() == QInputDevice.DeviceType.TouchScreen:
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self,event):
        if event.pointingDevice().type() == QInputDevice.DeviceType.TouchScreen:
            event.accept()
            return
        super().mouseReleaseEvent(event)


class FlatSectionView(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.result = describe_section(make_solid(),"none")
        self.setMinimumSize(130,145)
        self.setMaximumWidth(210)
        self.setAccessibleName(tr("geometry_section_true"))

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(),QColor("#fff7f9"))
        if self.result.flat:
            xs,ys = zip(*self.result.flat)
            span_x,span_y = max(xs)-min(xs),max(ys)-min(ys)
            scale = min((self.width()-42)/max(span_x,.001),(self.height()-42)/max(span_y,.001))
            cx,cy = (max(xs)+min(xs))/2,(max(ys)+min(ys))/2
            points = [QPointF(self.width()/2+(x-cx)*scale,self.height()/2-(y-cy)*scale) for x,y in self.result.flat]
            painter.setBrush(QColor("#ffc5d2"))
            painter.setPen(QPen(QColor("#b82049"),2))
            painter.drawPolygon(QPolygonF(points))
            _paint_section_markers(painter,points,_section_markers(self.result))
        painter.end()


class SectionPreview(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0,0,0,0)
        self.flat_view = FlatSectionView(self)
        row.addWidget(self.flat_view,1)
        text = QVBoxLayout()
        self.shape_label,self.features_label = QLabel(),QLabel()
        self.shape_label.setStyleSheet("font-size: 16px; font-weight: 600;")
        self.hint = QLabel(tr("geometry_section_correspondence"))
        for label in (self.shape_label,self.features_label,self.hint):
            label.setWordWrap(True)
            text.addWidget(label)
        row.addLayout(text,2)

    def set_section(self,result, target=None):
        self.flat_view.result = result
        name = (trf("geometry_section_polygon",sides=result.sides) if result.shape=="polygon"
                else tr("geometry_section_shape_"+result.shape))
        if result.shape == "triangle":
            sides, angles = triangle_properties(result)
            specific = ("triangle_equilateral" if sides == "equilateral" else
                        "triangle_isosceles_right" if sides == "isosceles" and angles == "right" else
                        "triangle_isosceles" if sides == "isosceles" else "triangle_"+angles)
            name = tr("geometry_section_shape_"+(target if target and target.startswith("triangle_") else specific))
        self.shape_label.setText(trf("geometry_section_result",shape=name))
        if result.sides:
            detail = trf("geometry_section_side_count",sides=result.sides)
            if result.shape == "triangle":
                detail = trf("geometry_section_triangle_classification",
                             sides=tr("geometry_triangle_sides_"+sides),
                             angles=tr("geometry_triangle_angles_"+angles))
                measures = []
                for index, point in enumerate(result.points):
                    first, second = sub(result.points[index-1], point), sub(result.points[(index+1)%3], point)
                    cosine = dot(first, second)/math.sqrt(dot(first, first)*dot(second, second))
                    measures.append(math.degrees(math.acos(max(-1., min(1., cosine)))))
                detail += "\n"+trf("geometry_section_triangle_measures", a=measures[0], b=measures[1], c=measures[2])
            elif result.shape in ("square","rectangle","trapezoid","parallelogram","rhombus"):
                detail += "\n"+tr("geometry_section_property_"+result.shape)
        elif result.shape == "curved_region":
            detail = trf("geometry_section_clipped",curve=tr("geometry_section_shape_"+result.curve),count=result.straight_edges)
        else:
            detail = tr("geometry_section_property_"+result.shape)
        self.features_label.setText(detail)
        self.flat_view.update()


class GeometryViewport(QWidget):
    changed = pyqtSignal()
    selection_changed = pyqtSignal(str, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(240, 240)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents)
        self.setAccessibleName(tr("geometry_viewport"))
        self.solid = make_solid()
        self.camera = Camera()
        self.highlight, self.section, self.offset = "none", "none", 0.
        self.section_choice = None
        self.selected = None
        self.drag_mode = "rotate"
        self._last, self._origin, self._touch = None, None, {}
        self._touch_tap = None
        self._cube_mode = False
        self._model_center = (0., 0., 0.)
        self._projection_span = 6.

    def set_view(self, view):
        self.camera.set_view(view)
        self.changed.emit()
        self.update()

    def set_model(self, solid):
        self.solid, self.selected = solid, None
        self._cube_mode = solid.kind == "cubes"
        self._model_center = (0., 0., 0.)
        self._projection_span = 6.
        if self._cube_mode and solid.vertices:
            low = tuple(min(v[i] for v in solid.vertices) for i in range(3))
            high = tuple(max(v[i] for v in solid.vertices) for i in range(3))
            self._model_center = tuple((a+b)/2 for a,b in zip(low, high))
            # Use the occupied volume, with enough margin for arbitrary rotation.
            # Camera zoom and pan still apply on top of this initial framing.
            self._projection_span = max(4., math.dist(low, high)+1.5)
        self.update()

    def reset_view(self):
        self.camera = Camera()
        self.changed.emit()
        self.update()

    def _project(self, point):
        x, y, depth = self.camera.project(sub(point, self._model_center))
        scale = min(self.width(), self.height()) / self._projection_span
        return QPointF(self.width()/2+x*scale, self.height()/2-y*scale), depth

    def projected(self):
        return [self._project(v) for v in self.solid.vertices]

    def ordered_faces(self, projected):
        return sorted(range(len(self.solid.faces)), key=lambda i:
                      sum(projected[v][1] for v in self.solid.faces[i])/len(self.solid.faces[i]))

    def pick(self, point):
        projected = self.projected()
        if self.highlight == "vertices":
            candidates = [(math.hypot(point.x()-projected[i][0].x(), point.y()-projected[i][0].y()), i)
                          for i in self.solid.teaching_vertices]
            distance, index = min(candidates, default=(float("inf"), -1))
            return index if distance <= 14 else None
        if self.highlight == "edges":
            candidates = [(_distance(point, projected[a][0], projected[b][0]), i)
                          for i, (a, b) in enumerate(self.solid.edges)]
            # Circular boundaries are selectable, but never counted as straight
            # edges. Their indices follow the real edges in the picking result.
            for i, boundary in enumerate(self.solid.boundaries, len(self.solid.edges)):
                candidates.extend((_distance(point, projected[a][0], projected[b][0]), i)
                                  for a, b in zip(boundary, boundary[1:]+boundary[:1]))
            distance, index = min(candidates, default=(float("inf"), -1))
            return index if distance <= 12 else None
        if self.highlight == "faces":
            for index in reversed(self.ordered_faces(projected)):
                polygon = QPolygonF([projected[i][0] for i in self.solid.faces[index]])
                if polygon.containsPoint(point, Qt.FillRule.OddEvenFill):
                    return self.solid.face_groups[index]
        return None

    def _move(self, delta, pan=False):
        if pan or self.drag_mode == "move":
            scale = min(self.width(), self.height()) / self._projection_span
            self.camera.pan_x = max(-8, min(8, self.camera.pan_x+delta.x()/max(1,scale)))
            self.camera.pan_y = max(-8, min(8, self.camera.pan_y-delta.y()/max(1,scale)))
        else:
            self.camera.rotate(delta.x(), delta.y())
        self.changed.emit()
        self.update()

    def mousePressEvent(self, event):
        if event.pointingDevice().type() == QInputDevice.DeviceType.TouchScreen:
            event.accept()
            return
        if event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton):
            self._last = self._origin = event.position()
            self.setFocus()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.pointingDevice().type() == QInputDevice.DeviceType.TouchScreen:
            event.accept()
            return
        if self._last is not None:
            self._move(event.position()-self._last,
                       bool(event.buttons() & Qt.MouseButton.RightButton or event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            self._last = event.position()
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.pointingDevice().type() == QInputDevice.DeviceType.TouchScreen:
            event.accept()
            return
        if self._origin is not None and (event.position()-self._origin).manhattanLength() < 5:
            self._select_at(event.position())
        self._last = self._origin = None
        event.accept()

    def _select_at(self, point):
        self.selected = self.pick(point)
        self.selection_changed.emit(self.highlight, -1 if self.selected is None else self.selected)
        self.update()

    def wheelEvent(self, event):
        self.camera.zoom(math.exp(max(-480, min(480, event.angleDelta().y()))/900))
        self.changed.emit()
        self.update()
        event.accept()

    def keyPressEvent(self, event):
        moves = {Qt.Key.Key_Left: (-10, 0), Qt.Key.Key_Right: (10, 0),
                 Qt.Key.Key_Up: (0, -10), Qt.Key.Key_Down: (0, 10)}
        if event.key() in moves:
            self._move(QPointF(*moves[event.key()]), bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
        elif event.key() in (Qt.Key.Key_Plus, Qt.Key.Key_Equal, Qt.Key.Key_Minus):
            self.camera.zoom(.9 if event.key() == Qt.Key.Key_Minus else 1.1)
            self.update()
        elif event.key() == Qt.Key.Key_Home:
            self.reset_view()
        else:
            super().keyPressEvent(event)
            return
        event.accept()

    def event(self, event):
        if event.type() in (QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd):
            points = event.points()
            if event.type() == QEvent.Type.TouchBegin:
                self._touch = {}
                self._touch_tap = (points[0].id(), QPointF(points[0].position())) if len(points) == 1 else None
                self.setFocus()
            if len(points) > 1:
                self._touch_tap = None
            if self._touch_tap is not None:
                tap_id, origin = self._touch_tap
                for point in points:
                    if point.id() == tap_id and (point.position()-origin).manhattanLength() >= 5:
                        self._touch_tap = None
            current = {point.id(): point.position() for point in points
                       if point.state() != QEventPoint.State.Released}
            common = sorted(set(self._touch) & set(current))
            if len(common) >= 2:
                a, b = common[:2]
                old = math.hypot((self._touch[a]-self._touch[b]).x(), (self._touch[a]-self._touch[b]).y())
                new = math.hypot((current[a]-current[b]).x(), (current[a]-current[b]).y())
                if old > 5:
                    self.camera.zoom(new/old)
                self._move((current[a]+current[b]-self._touch[a]-self._touch[b])/2, True)
            elif len(common) == 1 and self._touch_tap is None:
                self._move(current[common[0]]-self._touch[common[0]])
            if event.type() == QEvent.Type.TouchEnd:
                if self._touch_tap is not None:
                    tap_id, origin = self._touch_tap
                    released = next((p for p in points if p.id() == tap_id), None)
                    if released is not None:
                        self._select_at(released.position())
                self._touch_tap = None
                current = {}
            self._touch = current
            event.accept()
            return True
        if event.type() in (QEvent.Type.TouchCancel, QEvent.Type.Hide, QEvent.Type.WindowDeactivate):
            self._touch = {}
            self._touch_tap = None
            self._last = self._origin = None
        return super().event(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#eef3f9"))
        painter.setPen(QPen(QColor("#dce4ef"), 1))
        for x in range(0, self.width(), 24):
            painter.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), 24):
            painter.drawLine(0, y, self.width(), y)
        projected = self.projected()
        choice = self.section_choice if not self._cube_mode else None
        section = choice.result if choice else None
        if section is not None and self.section != "none":
            normal = choice.normal
            a,b = section_basis(normal)
            xs,ys = [dot(v,a) for v in self.solid.vertices],[dot(v,b) for v in self.solid.vertices]
            corners = [(min(xs)-.22,min(ys)-.22),(max(xs)+.22,min(ys)-.22),
                       (max(xs)+.22,max(ys)+.22),(min(xs)-.22,max(ys)+.22)]
            plane = [tuple(normal[i]*self.offset+a[i]*x+b[i]*y for i in range(3)) for x,y in corners]
            painter.setPen(QPen(QColor("#b8627c"),1,Qt.PenStyle.DashLine))
            painter.setBrush(QColor(244,63,94,25))
            painter.drawPolygon(QPolygonF([self._project(v)[0] for v in plane]))
        # Opaque cube faces make hidden cubes an actual counting exercise. Solids
        # remain lightly translucent so rear edges and section placement show.
        colors = ("#80b9ed", "#adcdf0", "#5c9bd4", "#b6dbe8", "#8aabd8", "#abc2dc")
        for index in self.ordered_faces(projected):
            face = self.solid.faces[index]
            group = self.solid.face_groups[index]
            color = QColor(colors[group%len(colors)])
            if self.solid.kind in ("cylinder", "cone") and len(face) >= 3:
                normal = unit(cross(sub(self.solid.vertices[face[1]], self.solid.vertices[face[0]]),
                                    sub(self.solid.vertices[face[2]], self.solid.vertices[face[0]])))
                light = .85 + .25 * dot(normal, unit((.3,-.6,1.)))
                color = color.lighter(round(light*100))
            color.setAlpha(255 if self._cube_mode else 150)
            if self.highlight == "faces":
                color = QColor("#ffbc61" if self.selected == group else "#75c5bf")
                color.setAlpha(225 if self.selected == group else 155)
            painter.setBrush(color)
            painter.setPen(Qt.PenStyle.NoPen if self.solid.kind in ("cylinder", "cone") else
                           QPen(QColor("#526782"), 1 if self._cube_mode else .5))
            painter.drawPolygon(QPolygonF([projected[i][0] for i in face]))
        for index, (a, b) in enumerate(self.solid.edges):
            active = self.highlight == "edges"
            painter.setPen(QPen(QColor("#f43f5e" if active else "#344f6f"), 4 if index == self.selected and active else 2 if active else 1.2))
            painter.drawLine(projected[a][0], projected[b][0])
        for index, boundary in enumerate(self.solid.boundaries, len(self.solid.edges)):
            active = self.highlight == "edges"
            painter.setPen(QPen(QColor("#f43f5e" if active else "#344f6f"),
                                4 if active and index == self.selected else 2.5 if active else 1.6))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPolygon(QPolygonF([projected[i][0] for i in boundary]))
        if self.highlight == "vertices":
            for index in self.solid.teaching_vertices:
                painter.setPen(QPen(QColor("white"), 1.5))
                painter.setBrush(QColor("#e11d48" if index == self.selected else "#e97616"))
                painter.drawEllipse(projected[index][0], 7, 7)
        if section is not None and section.points:
            painter.setBrush(QColor(244, 63, 94, 115))
            painter.setPen(QPen(QColor("#b82049"), 3))
            section_points = [self._project(v)[0] for v in section.points]
            painter.drawPolygon(QPolygonF(section_points))
            _paint_section_markers(painter,section_points,_section_markers(section))
        painter.setPen(QColor("#24364b"))
        painter.drawText(QRectF(10, 8, self.width()-20, 42), Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
                         tr("geometry_gesture_hint"))
        if self._cube_mode and self.solid.vertices:
            # Keep the named front consistent with the edit grid and projections
            # even after arbitrary model rotation.
            front, _ = self._project((self._model_center[0],
                                      min(v[1] for v in self.solid.vertices)-.35,
                                      min(v[2] for v in self.solid.vertices)))
            painter.drawText(QRectF(front.x()-65, front.y()-10, 130, 24),
                             Qt.AlignmentFlag.AlignCenter, tr("geometry_front_marker"))
        painter.end()

class CubeProjection(TouchToolButton):
    def __init__(self, view, parent=None):
        super().__init__(parent)
        self.view, self.cells = view, frozenset()
        self.setMinimumSize(110, 140)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(tr("geometry_"+view))
        self.setToolTip(tr("geometry_view_click"))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#f8fafc"))
        painter.setPen(QColor("#24364b"))
        painter.drawText(QRectF(0,0,self.width(),25), Qt.AlignmentFlag.AlignCenter, tr("geometry_"+self.view))
        size = min((self.width()-12)/6, (self.height()-32)/6)
        ox, oy = (self.width()-size*6)/2, 28
        for x in range(6):
            for y in range(6):
                painter.setPen(QPen(QColor("#acbbce"), 1))
                painter.setBrush(QColor("#72ade4") if (x,y) in self.cells else QColor("white"))
                painter.drawRect(QRectF(ox+x*size, oy+(5-y)*size, size, size))
        painter.end()


class GeometryLab(QWidget):
    changed = pyqtSignal()

    def __init__(self, parent=None, *, validate_path=None):
        super().__init__(parent)
        self._validate_path = validate_path or (lambda path, **kwargs: path)
        self.setObjectName("GeometryLab")
        self.cubes = CubeArrangement()
        self.cubes.generate(10)
        self._cube_history, self._cube_redo = [], []
        self._loading = False
        self.setMinimumSize(640, 400)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        top = QGridLayout()
        self.tabs = QTabWidget(self)
        self.tabs.tabBar().setDrawBase(False)
        self.tabs.installEventFilter(self)
        self.viewport = GeometryViewport(self)
        self.viewport.changed.connect(self.changed)
        self.viewport.selection_changed.connect(self._selection)
        self.move_mode = QComboBox(self)
        for key in ("rotate", "move"):
            self.move_mode.addItem(tr("geometry_"+key), key)
        self.move_mode.currentIndexChanged.connect(lambda: setattr(self.viewport, "drag_mode", self.move_mode.currentData()))
        top.addWidget(self.move_mode,0,0)
        for index,(key, handler) in enumerate((("geometry_reset", self.reset_view), ("geometry_zoom_in", lambda: self._zoom(1.2)),
                             ("geometry_zoom_out", lambda: self._zoom(1/1.2)), ("geometry_save", self.save_exercise),
                             ("geometry_open", self.open_exercise))):
            button = QPushButton(tr(key))
            button.clicked.connect(handler)
            top.addWidget(button,0 if index<3 else 1,index+1 if index<3 else (index-3)*2,1,1 if index<3 else 2)
        root.addLayout(top)
        body = QHBoxLayout()
        root.addLayout(body, 1)
        visual = QVBoxLayout()
        visual.addWidget(self.viewport,1)
        self.section_preview = SectionPreview(self)
        visual.addWidget(self.section_preview)
        self.projection_strip = QWidget(self)
        self.projection_layout = QHBoxLayout(self.projection_strip)
        self.projection_layout.setContentsMargins(0,0,0,0)
        visual.addWidget(self.projection_strip)
        body.addLayout(visual, 1)
        scroll = QScrollArea(self)
        scroll.setObjectName('GeometryControlsScroll')
        scroll.viewport().setObjectName('GeometryControlsViewport')
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(300)
        scroll.setMaximumWidth(320)
        scroll.setWidget(self.tabs)
        body.addWidget(scroll)
        self._build_solid_tab()
        self._build_cube_tab()
        self.tabs.currentChanged.connect(self._refresh)
        self.status = QLabel(self)
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self._refresh()

    def eventFilter(self, watched, event):
        if watched is self.tabs and event.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.LayoutRequest):
            # QTabWidget's minimumSizeHint omits wrapped-label height. Give its
            # outer scroll area the real height so fixed grids never overlap text.
            for index in range(self.tabs.count()):
                page = self.tabs.widget(index)
                layout = page.layout()
                if layout is not None:
                    height = layout.totalHeightForWidth(page.width())
                    if height > 0 and page.minimumHeight() != height:
                        page.setMinimumHeight(height)
        return super().eventFilter(watched, event)

    def _build_solid_tab(self):
        page = QWidget()
        page.setObjectName('GeometryControlsPage')
        layout = QVBoxLayout(page)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.solid_combo = QComboBox()
        for kind in KINDS:
            self.solid_combo.addItem(tr("geometry_"+kind), kind)
        form.addRow(tr("geometry_solid"), self.solid_combo)
        self.sides_spin = QSpinBox()
        self.sides_spin.setRange(3,12)
        self.sides_spin.setValue(4)
        form.addRow(tr("geometry_sides"), self.sides_spin)
        self.dimensions = {}
        for name in ("width", "depth", "height"):
            spin = QDoubleSpinBox()
            spin.setRange(.3, 5)
            spin.setSingleStep(.1)
            spin.setValue(2)
            spin.setAccessibleName(tr("geometry_"+name))
            form.addRow(tr("geometry_"+name), spin)
            spin.valueChanged.connect(self._refresh)
            self.dimensions[name] = spin
        self.highlight_combo, self.section_combo = QComboBox(), QComboBox()
        for value in HIGHLIGHTS:
            self.highlight_combo.addItem(tr("geometry_"+value), value)
        self.section_combo.addItem(tr("geometry_section_none"), "none")
        self.section_combo.setAccessibleName(tr("geometry_section"))
        for combo in (self.solid_combo, self.highlight_combo, self.section_combo):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(4)
        form.addRow(tr("geometry_highlight"), self.highlight_combo)
        section_label = QLabel(tr("geometry_section"))
        section_label.setWordWrap(True)
        form.addRow(section_label, self.section_combo)
        layout.addLayout(form)
        self.section_hint = QLabel(tr("geometry_section_choose_hint"))
        self.section_hint.setWordWrap(True)
        layout.addWidget(self.section_hint)
        self.section_position_box = QWidget()
        position_layout = QVBoxLayout(self.section_position_box)
        position_layout.setContentsMargins(0, 0, 0, 0)
        position_label = QLabel(tr("geometry_section_move"))
        position_label.setWordWrap(True)
        position_layout.addWidget(position_label)
        self.section_slider = QSlider(Qt.Orientation.Horizontal)
        self.section_slider.setRange(0, 1000)
        self.section_slider.setPageStep(100)
        self.section_slider.setAccessibleName(tr("geometry_section_move"))
        self.section_slider.setStyleSheet(
            "QSlider::groove:horizontal:disabled {background: #d5dae0;}"
            "QSlider::handle:horizontal:disabled {background: #9aa3ad; border: 1px solid #9aa3ad;}")
        position_label.setBuddy(self.section_slider)
        position_layout.addWidget(self.section_slider)
        self.section_position_hint = QLabel()
        self.section_position_hint.setWordWrap(True)
        position_layout.addWidget(self.section_position_hint)
        layout.addWidget(self.section_position_box)
        self.section_slider.valueChanged.connect(self._move_section)
        self.counts_label = QLabel()
        self.counts_label.setWordWrap(True)
        self.selection_label = QLabel()
        self.selection_label.setWordWrap(True)
        layout.addWidget(self.counts_label)
        layout.addWidget(self.selection_label)
        layout.addStretch()
        self.tabs.addTab(page, tr("geometry_solids"))
        self.solid_combo.currentIndexChanged.connect(self._refresh)
        self.sides_spin.valueChanged.connect(self._refresh)
        self.highlight_combo.currentIndexChanged.connect(self._refresh)
        self.section_combo.currentIndexChanged.connect(self._refresh)

    def _build_cube_tab(self):
        page = QWidget()
        page.setObjectName('GeometryControlsPage')
        layout = QVBoxLayout(page)
        self.cube_count = QSpinBox()
        self.cube_count.setRange(1,216)
        self.cube_count.setValue(10)
        self.cube_count.setAccessibleName(tr("geometry_cube_quantity"))
        row = QHBoxLayout()
        row.addWidget(self.cube_count)
        generate = QPushButton(tr("geometry_generate"))
        generate.clicked.connect(self.generate_cubes)
        row.addWidget(generate)
        quantity_label = QLabel(tr("geometry_cube_quantity"))
        quantity_label.setWordWrap(True)
        layout.addWidget(quantity_label)
        layout.addLayout(row)
        view_row = QVBoxLayout()
        self.view_buttons = {}
        for view in ("front","side","top"):
            button = TouchToolButton()
            button.setText(tr("geometry_"+view))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            button.setMinimumHeight(34)
            button.setToolTip(tr("geometry_view_click"))
            button.clicked.connect(lambda checked=False,view=view: self.viewport.set_view(view))
            view_row.addWidget(button)
            self.view_buttons[view] = button
        layout.addLayout(view_row)
        self.layer_spin = QSpinBox()
        self.layer_spin.setRange(1,6)
        self.layer_spin.valueChanged.connect(self._sync_cube_grid)
        self.layer_spin.setAccessibleName(tr("geometry_layer"))
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.addRow(tr("geometry_layer"), self.layer_spin)
        layout.addLayout(form)
        grid_box = QWidget()
        grid_box.setObjectName('CubePlacementGrid')
        grid_box.setFixedSize(202, 202)
        grid = QGridLayout(grid_box)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(2)
        self.cell_buttons = {}
        for y in range(6):
            for x in range(6):
                button = TouchToolButton()
                button.setCheckable(True)
                button.setFixedSize(32,32)
                button.clicked.connect(lambda checked=False, x=x,y=y: self.toggle_cube(x,y))
                grid.addWidget(button, 5-y, x)
                self.cell_buttons[x,y] = button
        layout.addWidget(grid_box, 0, Qt.AlignmentFlag.AlignHCenter)
        hint = QLabel(tr("geometry_cube_hint"))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        support_hint = QLabel(tr("geometry_cube_shadow_hint"))
        support_hint.setWordWrap(True)
        layout.addWidget(support_hint)
        row = QHBoxLayout()
        for key, handler in (("undo", self.undo_cubes), ("redo", self.redo_cubes), ("geometry_empty", self.empty_cubes)):
            button = QPushButton(tr(key))
            button.clicked.connect(handler)
            row.addWidget(button)
        layout.addLayout(row)
        self.show_views = QCheckBox(tr("geometry_show_views"))
        self.show_count = QCheckBox(tr("geometry_show_count"))
        self.show_views.toggled.connect(self._sync_answers)
        self.show_count.toggled.connect(self._sync_answers)
        layout.addWidget(self.show_views)
        layout.addWidget(self.show_count)
        self.answer = QLabel()
        layout.addWidget(self.answer)
        self.projections = {}
        for view in ("front", "side", "top"):
            projection = CubeProjection(view)
            projection.clicked.connect(lambda checked=False,view=view: self.viewport.set_view(view))
            self.projection_layout.addWidget(projection)
            self.projections[view] = projection
        layout.addStretch()
        self.tabs.addTab(page, tr("geometry_cubes"))

    def _refresh(self, *args):
        if self._loading or not hasattr(self, "status"):
            return
        if self.tabs.currentIndex() == 1:
            self.section_preview.hide()
            self.viewport.set_model(cube_mesh(self.cubes))
            self.viewport.highlight, self.viewport.section = "none", "none"
            self.viewport.section_choice = None
            self._sync_cube_grid()
            self._sync_answers()
        else:
            self.projection_strip.hide()
            kind = self.solid_combo.currentData()
            solid = make_solid(kind, self.sides_spin.value(), **{k:v.value() for k,v in self.dimensions.items()})
            self._update_section_choices(solid)
            self.viewport.set_model(solid)
            self.viewport.highlight, self.viewport.section = self.highlight_combo.currentData(), self.section_combo.currentData()
            self._update_section_position(solid)
            self.sides_spin.setEnabled(kind in ("prism", "pyramid"))
            self.dimensions["depth"].setEnabled(kind in ("prism", "pyramid"))
            self.counts_label.setText(trf("geometry_counts", **solid.counts))
            if kind in ("cylinder", "cone"):
                self.counts_label.setText(self.counts_label.text()+"\n"+trf("geometry_curved_counts", **solid.counts))
            self.selection_label.setText(tr("geometry_select_hint"))
        self.viewport.update()
        self.changed.emit()

    def _update_section_choices(self, solid):
        choices = section_choices(solid)
        if choices == getattr(self,"_section_options",None):
            return
        previous = self.section_combo.currentData()
        self._section_options = choices
        self._section_choices = {choice.target: choice for choice in choices}
        blocked = self.section_combo.blockSignals(True)
        self.section_combo.clear()
        self.section_combo.addItem(tr("geometry_section_none"),"none")
        for choice in choices:
            name = (trf("geometry_section_polygon",sides=choice.result.sides)
                    if choice.result.shape=="polygon" else tr("geometry_section_shape_"+choice.target))
            if choice.target == "triangle":
                name = tr("geometry_section_any_triangle")
            self.section_combo.addItem(name,choice.target)
        index = self.section_combo.findData(previous)
        self.section_combo.setCurrentIndex(max(0,index))
        self.section_combo.blockSignals(blocked)
        self.section_hint.setText(tr("geometry_section_unavailable") if previous not in (None,"none") and index<0
                                  else tr("geometry_section_choose_hint"))

    def _set_section_slider_value(self, value):
        blocked = self.section_slider.blockSignals(True)
        self.section_slider.setValue(value)
        self.section_slider.blockSignals(blocked)

    def _update_section_position(self, solid):
        choice = self._section_choices.get(self.section_combo.currentData())
        key = (solid.kind, solid.sides, solid.vertices, choice)
        if key != getattr(self, "_section_position_key", None):
            self._section_position_key = key
            self._section_base_choice = self._section_position_choice = choice
            self._section_position_bounds = section_position_limits(solid, choice) if choice else (0., 0.)
            low, high = self._section_position_bounds
            self._section_position_default = round(1000*(choice.offset-low)/(high-low)) if high > low else 500
            self._section_position_value = self._section_position_default
        self._set_section_slider_value(self._section_position_value)
        movable = self._section_position_bounds[1] > self._section_position_bounds[0]
        self.section_slider.setEnabled(movable)
        hint = tr("geometry_section_position_hint" if movable else "geometry_section_position_fixed")
        self.section_position_hint.setText(hint)
        self.section_slider.setAccessibleDescription(hint)
        self.section_position_box.setVisible(choice is not None)
        if choice is not None:
            self.section_hint.setText(tr("geometry_section_triangle_hint" if choice.result.shape == "triangle"
                                         else "geometry_section_choose_hint"))
        self._show_section_choice(self._section_position_choice)

    def _show_section_choice(self, choice):
        self.viewport.section_choice = choice
        self.viewport.offset = choice.offset if choice else 0.
        self.section_preview.setVisible(choice is not None)
        if choice:
            self.section_preview.set_section(choice.result, choice.target)
        self.viewport.update()

    def _move_section(self, value):
        if (self._loading or self.tabs.currentIndex() != 0 or
                not self.section_slider.isEnabled() or self._section_base_choice is None):
            self._set_section_slider_value(getattr(self, "_section_position_value", 500))
            return
        # Keep the initial verified cut exactly at its thumb position, even
        # when that offset falls between the slider's integer steps.
        try:
            choice = _positioned_section(self.viewport.solid, self._section_base_choice,
                self._section_position_bounds, self._section_position_default, value)
        except ValueError:
            self._set_section_slider_value(self._section_position_value)
            return
        self._section_position_value = value
        self._section_position_choice = choice
        self._show_section_choice(self._section_position_choice)
        self.changed.emit()

    def _selection(self, kind, index):
        if index >= 0 and kind == "vertices":
            index = self.viewport.solid.teaching_vertices.index(index)
        elif index >= len(self.viewport.solid.edges) and kind == "edges":
            index -= len(self.viewport.solid.edges)
            kind = "circular_boundary"
        self.selection_label.setText(tr("geometry_select_hint") if index < 0 else
                                     trf("geometry_selected", part=tr("geometry_"+kind), number=index+1))

    def _zoom(self, factor):
        self.viewport.camera.zoom(factor)
        self.viewport.update()
        self.changed.emit()

    def reset_view(self):
        self.viewport.reset_view()

    def set_solid(self, kind, sides=4):
        make_solid(kind, sides)  # validate before altering controls
        self.sides_spin.setValue(sides)
        self.solid_combo.setCurrentIndex(self.solid_combo.findData(kind))
        self.tabs.setCurrentIndex(0)
        self._refresh()

    def set_highlight(self, value):
        if value not in HIGHLIGHTS:
            raise ValueError("Unknown highlight")
        self.highlight_combo.setCurrentIndex(self.highlight_combo.findData(value))
        self.tabs.setCurrentIndex(0)

    def set_section(self, value):
        index = self.section_combo.findData(value)
        if index < 0:
            raise ValueError(tr("geometry_section_unavailable"))
        self.section_combo.setCurrentIndex(index)
        self.tabs.setCurrentIndex(0)
        self._refresh()

    def _cube_checkpoint(self):
        self._cube_history.append(self.cubes.to_dict())
        self._cube_history = self._cube_history[-100:]
        self._cube_redo.clear()

    def _edited_cubes(self):
        self.show_views.setChecked(False)
        self.show_count.setChecked(False)
        self._refresh()

    def toggle_cube(self, x, y):
        candidate = CubeArrangement(self.cubes.cells)
        if candidate.toggle(x, y, self.layer_spin.value()-1):
            self._cube_checkpoint()
            self.cubes = candidate
            self.status.setText("")
            self._edited_cubes()
        else:
            self.status.setText(tr("geometry_cube_support"))
            self._sync_cube_grid()

    def generate_cubes(self):
        self._cube_checkpoint()
        self.cubes.generate(self.cube_count.value())
        self._edited_cubes()

    def empty_cubes(self):
        self._cube_checkpoint()
        self.cubes.generate(0)
        self._edited_cubes()

    def undo_cubes(self):
        if self._cube_history:
            self._cube_redo.append(self.cubes.to_dict())
            self.cubes = CubeArrangement.from_dict(self._cube_history.pop())
            self._edited_cubes()

    def redo_cubes(self):
        if self._cube_redo:
            self._cube_history.append(self.cubes.to_dict())
            self.cubes = CubeArrangement.from_dict(self._cube_redo.pop())
            self._edited_cubes()

    def _sync_cube_grid(self, *args):
        z = self.layer_spin.value()-1
        for (x,y), button in self.cell_buttons.items():
            occupied = (x,y,z) in self.cubes.cells
            supported = z>0 and (x,y,z-1) in self.cubes.cells
            button.setChecked(occupied)
            button.setProperty("supportBelow",supported)
            # Empty cells show only a pale footprint from the immediately lower
            # layer; current-layer cubes remain solid blue.
            button.setStyleSheet("QToolButton {border: 1px solid #8195af; background: "+
                ("#dbe6f0" if supported else "#ffffff")+";} QToolButton:checked {background: #5ba3dd; border: 2px solid #2e6b9d;}")
            state = "occupied" if occupied else "supported" if supported else "empty"
            button.setAccessibleName(trf("geometry_cube_cell", x=x+1,y=y+1,z=z+1)+" · "+tr("geometry_cube_cell_"+state))
            button.setToolTip(button.accessibleName())

    def _sync_answers(self, *args):
        self.projection_strip.setVisible(self.tabs.currentIndex()==1 and self.show_views.isChecked())
        self.answer.setText(trf("geometry_cube_answer", count=len(self.cubes.cells)) if self.show_count.isChecked() else tr("geometry_answer_hidden"))
        for view, widget in self.projections.items():
            widget.cells = self.cubes.projection(view)
            widget.setVisible(self.show_views.isChecked())
            widget.update()

    def summary(self):
        return {"solid": self.solid_combo.currentData(), "highlight": self.highlight_combo.currentData(),
                "section": self.section_combo.currentData(), "cubes": len(self.cubes.cells)}

    def exercise(self):
        return {"format": "myscreendraw-geometry", "version": 2, "solid": self.solid_combo.currentData(),
                "sides": self.sides_spin.value(), "dimensions": {k:v.value() for k,v in self.dimensions.items()},
                "cubes": self.cubes.to_dict(), "tab": self.tabs.currentIndex(),
                "solid_state": {"highlight": self.highlight_combo.currentData(),
                    "selected": self.viewport.selected if self.tabs.currentIndex() == 0 else None,
                    "section": {"target": self.section_combo.currentData(), "position": self._section_position_value}},
                "view": {"camera": vars(self.viewport.camera).copy(), "drag_mode": self.viewport.drag_mode},
                "cube_state": {"layer": self.layer_spin.value(), "quantity": self.cube_count.value(),
                    "show_views": self.show_views.isChecked(), "show_count": self.show_count.isChecked()}}

    def load_exercise(self, payload):
        if (not isinstance(payload, dict) or payload.get("format") != "myscreendraw-geometry"
                or type(payload.get("version")) is not int or payload["version"] not in (1, 2)):
            raise ValueError("Invalid exercise format")
        dims = _exercise_fields(payload.get("dimensions"), ("width", "depth", "height"))
        for name, value in dims.items():
            spin = self.dimensions[name]
            _exercise_number(value, spin.minimum(), spin.maximum())
            if round(value, spin.decimals()) != value:
                raise ValueError("Dimensions cannot be represented by the controls")
        model = make_solid(payload.get("solid"), payload.get("sides"), **dims)
        cubes = CubeArrangement.from_dict(payload.get("cubes"))
        if len(cubes.cells) != len(payload["cubes"]["cells"]):
            raise ValueError("Duplicate cube coordinates")
        tab = _exercise_number(payload.get("tab", 0 if payload["version"] == 1 else None), 0, 1, integer=True)
        if payload["version"] == 1:
            solid_state = {"highlight": "none", "selected": None, "section": {"target": "none", "position": 500}}
            view = {"camera": vars(Camera()), "drag_mode": "rotate"}
            cube_state = {"layer": 1, "quantity": max(1, len(cubes.cells)), "show_views": False, "show_count": False}
        else:
            solid_state = _exercise_fields(payload.get("solid_state"), ("highlight", "selected", "section"))
            view = _exercise_fields(payload.get("view"), ("camera", "drag_mode"))
            cube_state = _exercise_fields(payload.get("cube_state"), ("layer", "quantity", "show_views", "show_count"))
        highlight, selected = solid_state["highlight"], solid_state["selected"]
        if highlight not in HIGHLIGHTS or view["drag_mode"] not in ("rotate", "move"):
            raise ValueError("Invalid exercise tool")
        selectable = {"none": (), "vertices": model.teaching_vertices, "faces": set(model.face_groups),
                      "edges": range(len(model.edges)+len(model.boundaries))}[highlight]
        if selected is not None and (type(selected) is not int or selected not in selectable or tab == 1):
            raise ValueError("Invalid selected part")
        section = _exercise_fields(solid_state["section"], ("target", "position"))
        choices = {choice.target: choice for choice in section_choices(model)}
        target = section["target"]
        if not isinstance(target, str) or target != "none" and target not in choices:
            raise ValueError("Section is unavailable for this solid")
        position = _exercise_number(section["position"], 0, 1000, integer=True)
        base = choices.get(target)
        bounds = section_position_limits(model, base) if base else (0., 0.)
        low, high = bounds
        middle = round(1000*(base.offset-low)/(high-low)) if high > low else 500
        if base is None and position != 500:
            raise ValueError("A disabled section has no position")
        choice = _positioned_section(model, base, bounds, middle, position)
        camera = _exercise_fields(view["camera"], ("yaw", "elevation", "scale", "pan_x", "pan_y"))
        limits = {"yaw": (-360, 360), "elevation": (-90, 90), "scale": (.25, 4), "pan_x": (-8, 8), "pan_y": (-8, 8)}
        for name, value in camera.items():
            _exercise_number(value, *limits[name])
        camera = Camera(**camera)
        layer = _exercise_number(cube_state["layer"], 1, 6, integer=True)
        quantity = _exercise_number(cube_state["quantity"], 1, 216, integer=True)
        if any(type(cube_state[name]) is not bool for name in ("show_views", "show_count")):
            raise ValueError("Invalid answer visibility")
        # Validate the whole document and its actual section geometry first.
        # Block observers until every control and rendered answer agrees.
        controls = (self, self.viewport, self.tabs, self.solid_combo, self.sides_spin, self.highlight_combo,
                    self.section_combo, self.section_slider, self.move_mode, self.layer_spin, self.cube_count,
                    self.show_views, self.show_count, *self.dimensions.values())
        blocked = [(control, control.blockSignals(True)) for control in controls]
        self._loading = True
        try:
            self.solid_combo.setCurrentIndex(self.solid_combo.findData(model.kind))
            self.sides_spin.setValue(model.sides)
            for name, value in dims.items():
                self.dimensions[name].setValue(value)
            self.highlight_combo.setCurrentIndex(self.highlight_combo.findData(highlight))
            self._update_section_choices(model)
            self.section_combo.setCurrentIndex(self.section_combo.findData(target))
            self.section_hint.setText(tr("geometry_section_choose_hint"))
            self._section_position_key = (model.kind, model.sides, model.vertices, base)
            self._section_base_choice, self._section_position_choice = base, choice
            self._section_position_bounds, self._section_position_default = bounds, middle
            self._section_position_value = position
            self.cubes = cubes
            self._cube_history, self._cube_redo = [], []
            self.layer_spin.setValue(layer)
            self.cube_count.setValue(quantity)
            self.show_views.setChecked(cube_state["show_views"])
            self.show_count.setChecked(cube_state["show_count"])
            self.move_mode.setCurrentIndex(self.move_mode.findData(view["drag_mode"]))
            self.viewport.drag_mode = view["drag_mode"]
            self.tabs.setCurrentIndex(0)
            self._loading = False
            self._refresh()
            self.tabs.setCurrentIndex(tab)
            if tab == 1:
                self._refresh()
            self.viewport.camera, self.viewport.selected = camera, selected
            self.viewport._last = self.viewport._origin = self.viewport._touch_tap = None
            self.viewport._touch = {}
            self._selection(highlight, -1 if selected is None else selected)
            self._sync_cube_grid()
            self._sync_answers()
            self.status.setText("")
            self.viewport.update()
        finally:
            self._loading = False
            for control, previous in reversed(blocked):
                control.blockSignals(previous)
        self.changed.emit()

    def save_exercise(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("geometry_save"), "geometry.msdgeometry", "MyScreenDraw (*.msdgeometry)")
        if path:
            try:
                atomic_write_json(self._validate_path(path,write=True), self.exercise())
                self.status.setText(tr("geometry_saved"))
            except (OSError, ValueError):
                self.status.setText(tr("geometry_file_error"))

    def open_exercise(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("geometry_open"), "", "MyScreenDraw (*.msdgeometry)")
        if path:
            try:
                with open(self._validate_path(path), "rb") as stream:
                    raw = stream.read(65537)
                if len(raw) > 65536:
                    raise ValueError("Exercise is too large")
                self.load_exercise(json.loads(raw.decode("utf-8-sig")))
                self.status.setText("")
            except (OSError, ValueError, TypeError, RecursionError):
                self.status.setText(tr("geometry_file_error"))
