# SPDX-License-Identifier: GPL-3.0-or-later
"""The dual board must be two real normal whiteboards, not a substitute UI."""
import copy
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSizeF, Qt
from PyQt6.QtGui import QColor, QEventPoint, QInputDevice, QPointingDevice, QTabletEvent, QTouchEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from test_upgrade_settings import app, rig


def point(canvas, side, x, y):
    area = canvas.side_rect(side)
    return QPointF(area.x()+x/900*area.width(), area.y()+y/800*area.height())


def stroke(canvas, side, contact="test", x1=100, x2=700, y=400):
    assert canvas.begin_contact(contact, point(canvas, side, x1, y))
    canvas.move_contact(contact, point(canvas, side, x2, y))
    canvas.end_contact(contact)


@pytest.fixture
def dual(rig):
    owner, normal = rig.fresh()
    owner.canvas.smart_shapes_enabled = False
    owner.set_submenu_animations_enabled(False, persist=False)
    owner.open_dual_board()
    window = owner.dual_board_window
    window.resize(1600, 900)
    QApplication.processEvents()
    for canvas in window.workspace.canvases.values():
        canvas.smart_shapes_enabled = False
        canvas.speed_width_enabled = False
    return owner, normal, window


def test_dual_board_covers_display_including_reserved_taskbar_area(rig, monkeypatch):
    owner, _ = rig.fresh()
    display = QRect(-1600, 120, 1600, 900)
    work_area = display.adjusted(0, 0, 0, -48)
    screen = SimpleNamespace(geometry=lambda: display, availableGeometry=lambda: work_area)
    monkeypatch.setattr(owner, 'target_screen', lambda: screen)
    monkeypatch.setattr(owner, 'active_screen', lambda *widgets: screen)

    assert owner.open_dual_board()
    QApplication.processEvents()
    window = owner.dual_board_window
    assert window.geometry() == display
    assert window.workspace.geometry() == window.rect()
    for canvas in window.workspace.canvases.values():
        bottom = canvas.mapToGlobal(QPoint(0, canvas.height() - 1)).y()
        assert bottom == display.bottom()


def test_dual_entry_is_a_compact_accessible_two_person_icon(dual):
    owner, _, _ = dual
    button = owner.rail_dual
    assert button.text() == ""
    assert button.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
    assert not button.icon().isNull()
    assert button.accessibleName()
    assert button.toolTip() == button.accessibleName()


def test_both_sides_use_actual_normal_panels_with_compact_board_controls(dual, rig):
    owner, normal, window = dual
    allowed = {"mode", "pen", "eraser", "board_style", "whiteboard"}
    for side, panel in window.workspace.panels.items():
        assert isinstance(panel, rig.main.ControlPanel)
        assert isinstance(panel.canvas, rig.main.DrawingCanvas)
        assert panel.canvas is not normal
        assert set(panel.icon_buttons) == set(owner.icon_buttons)
        for key, button in owner.icon_buttons.items():
            from i18n import tr
            expected = tr("dual_exit") if key in ("close", "whiteboard") else button.text()
            assert panel.icon_buttons[key].text() == expected
            assert panel.icon_buttons[key].toolButtonStyle() == button.toolButtonStyle()
        assert {key for key, button in panel.icon_buttons.items() if button.isVisible()} == allowed
        assert panel.toolbar_window.isVisible() and panel.logo_window.isVisible()
        assert panel.page_rail.isVisible()
        assert window.owns_widget(panel.menu_panel)
        assert window.owns_widget(panel.toolbar_window)
        assert panel.listener is None and panel.lifecycle.tray_icon is None
        assert panel.automation.server is None
    assert not owner.toolbar_window.isVisible()
    assert window.workspace.canvases["left"].pen_profiles is not window.workspace.canvases["right"].pen_profiles


@pytest.mark.parametrize("key,submenu", [("pen", "annotate_sub"), ("eraser", "eraser_sub")])
def test_real_menus_open_and_stay_on_their_own_side(dual, key, submenu):
    _, _, window = dual
    for side, panel in window.workspace.panels.items():
        panel.icon_buttons[key].click()
        if key == "eraser":
            panel.icon_buttons[key].click()  # Normal board: first select, then configure.
        assert panel.menu_panel.isVisible()
        assert panel.workspace_geometry().contains(panel.menu_panel.frameGeometry())
        assert panel.workspace_geometry().contains(panel.toolbar_window.frameGeometry())
        assert panel.workspace_geometry().contains(panel.page_rail.frameGeometry())
    assert all(p.menu_panel.isVisible() for p in window.workspace.panels.values())


@pytest.mark.parametrize("size", [(1024, 600), (1280, 720), (1920, 1080)])
def test_normal_controls_fit_each_half_at_common_window_sizes(dual, size):
    _, _, window = dual
    window.resize(*size)
    QApplication.processEvents()
    for panel in window.workspace.panels.values():
        panel.heartbeat_refresh()
        area = panel.workspace_geometry()
        for window_part in (panel.toolbar_window, panel.logo_window, panel.page_rail):
            assert area.contains(window_part.frameGeometry())
        for key in ("pen", "eraser"):
            panel.icon_buttons[key].click()
            assert area.contains(panel.menu_panel.frameGeometry()), (size, key, area, panel.menu_panel.geometry())


def test_landscape_controls_keep_outer_bottom_dock_after_window_resize(dual):
    _, _, window = dual
    for panel in window.workspace.panels.values():
        panel.set_orientation("landscape")
    for size in ((1024, 600), (1280, 720), (1920, 1080)):
        window.resize(*size)
        QApplication.processEvents()
        for side, panel in window.workspace.panels.items():
            area = panel.workspace_geometry()
            group = panel.logo_window.frameGeometry().united(panel.toolbar_window.frameGeometry())
            assert area.contains(group), (size, side, area, group)
            assert group.bottom() == area.bottom(), (size, side, area, group)
            edge = "left" if side == "left" else "right"
            assert getattr(group, edge)() == getattr(area, edge)(), (size, side, area, group)


def test_simultaneous_contacts_have_independent_tools_colors_and_undo(dual):
    owner, normal, window = dual
    board = window.workspace
    original = normal.document_signature()
    board.set_side_color("left", "#ef0044")
    board.set_side_color("right", "#2266ff")
    board.set_side_width("left", 3)
    board.set_side_width("right", 11)
    board.begin_contact(1, point(board, "left", 100, 100))
    board.begin_contact(2, point(board, "right", 100, 100))
    board.move_contact(1, point(board, "left", 500, 500))
    board.move_contact(2, point(board, "right", 700, 200))
    board.end_contact(2)
    board.end_contact(1)
    assert all(s["color"] == "#ef0044" for s in board.sides["left"].strokes.values())
    assert all(s["color"] == "#2266ff" for s in board.sides["right"].strokes.values())
    right = board.core.serialize_page(board.canvases["right"].live_page())
    board.panels["left"].icon_buttons["undo"].click()
    assert not board.canvases["left"].all_segments
    assert board.core.serialize_page(board.canvases["right"].live_page()) == right
    board.panels["left"].icon_buttons["redo"].click()
    assert board.canvases["left"].all_segments
    assert normal.document_signature() == original


def test_normal_page_controls_are_independent_and_do_not_finish_other_pen(dual):
    _, _, window = dual
    board = window.workspace
    stroke(board, "left")
    board.begin_contact(2, point(board, "right", 100, 100))
    board.panels["left"].rail_new.click()
    assert len(board.canvases["left"].pages) == 2
    assert len(board.canvases["right"].pages) == 1
    assert 2 in board.contacts and board.canvases["right"].last_point is not None
    board.move_contact(2, point(board, "right", 600, 200))
    board.end_contact(2)
    board.panels["left"].rail_prev.click()
    assert board.canvases["left"].all_segments
    assert len(board.canvases["right"].undo_stack) == 1


def test_real_shape_text_selection_and_board_style_controls(dual):
    _, _, window = dual
    board = window.workspace
    left, right = (board.panels[s] for s in ("left", "right"))
    left.canvas.shape_type = "RECT"
    left.icon_buttons["shape"].click()
    stroke(board, "left", x1=150, x2=150, y=150)
    stroke(board, "left", x1=600, x2=600, y=500)
    assert left.canvas.shape_items and not right.canvas.shape_items
    right.icon_buttons["text"].click()
    assert right.canvas.draw_state == "TEXT" and left.canvas.draw_state == "SHAPE"
    left.icon_buttons["select"].click()
    assert left.canvas.draw_state == "SELECT"
    left.icon_buttons["board_style"].click()
    assert left.canvas.board_style != right.canvas.board_style


@pytest.mark.parametrize("tool", ["pen", "eraser"])
def test_crossing_divider_cannot_change_other_board_or_create_return_bridge(dual, tool):
    _, _, window = dual
    board = window.workspace
    stroke(board, "right")
    right = board.core.serialize_page(board.canvases["right"].live_page())
    board.set_side_tool("left", tool)
    board.begin_contact(1, point(board, "left", 100, 400))
    board.move_contact(1, point(board, "right", 300, 400))
    board.move_contact(1, point(board, "left", 700, 400))
    board.end_contact(1)
    assert board.core.serialize_page(board.canvases["right"].live_page()) == right
    if tool == "pen":
        assert all(seg["line"].length() < 5 for seg in board.canvases["left"].all_segments)


@pytest.mark.parametrize('tool', ['pen', 'marker'])
def test_sparse_mouse_move_across_divider_keeps_stroke_up_to_own_boundary(dual, tool):
    _, _, window = dual
    board = window.workspace
    board.set_side_tool('left', tool)
    board.begin_contact('mouse', point(board, 'left', 300, 400))
    board.move_contact('mouse', point(board, 'right', 300, 500))
    board.end_contact('mouse')
    left, right = board.canvases['left'], board.canvases['right']
    assert left.all_segments, 'A sparse OS mouse move must not drop the whole stroke'
    assert not right.all_segments
    xs = [p.x() for seg in left.all_segments for p in (seg['line'].p1(), seg['line'].p2())]
    assert left.width()-4 < max(xs) <= left.width()
    assert min(xs) >= 0
    assert len(left.undo_stack) == 1
    left.undo()
    assert not left.all_segments and not right.all_segments


@pytest.mark.parametrize('side', ['left', 'right'])
@pytest.mark.parametrize('edge', ['left', 'right', 'top', 'bottom'])
@pytest.mark.parametrize('tool', ['pen', 'marker'])
def test_sparse_ink_exit_clips_each_direction_in_view_coordinates(dual, side, edge, tool):
    _, _, window = dual
    board = window.workspace
    canvas = board.canvases[side]
    other = board.canvases['right' if side == 'left' else 'left']
    board.set_side_tool(side, tool)
    canvas.board_view.zoom, canvas.board_view.x, canvas.board_view.y = 1.7, 25., -15.
    area = board.side_rect(side)
    start = QPointF(area.width()*.5, area.height()*.5)
    exits = {'left': QPointF(-40, start.y()), 'right': QPointF(area.width()+40, start.y()),
             'top': QPointF(start.x(), -40), 'bottom': QPointF(start.x(), area.height()+40)}
    expected = {'left': QPointF(0, start.y()), 'right': QPointF(area.width(), start.y()),
                'top': QPointF(start.x(), 0), 'bottom': QPointF(start.x(), area.height())}[edge]
    assert board.begin_contact('sparse', area.topLeft()+start)
    board.move_contact('sparse', area.topLeft()+exits[edge], pressure=.37)
    board.end_contact('sparse')
    assert canvas.all_segments and not other.all_segments
    points = [canvas.to_view(p) for part in canvas.all_segments for p in (part['line'].p1(), part['line'].p2())]
    assert (points[-1]-expected).manhattanLength() < 1.1
    # Zoom/pan inverse transforms can put an exact boundary at -1e-14.
    assert all(QRectF(0, 0, area.width(), area.height()).adjusted(-1e-8, -1e-8, 1e-8, 1e-8).contains(p) for p in points)
    assert len(canvas.undo_stack) == 1


@pytest.mark.parametrize('side', ['left', 'right'])
@pytest.mark.parametrize('kind', ['circle', 'stroke'])
def test_sparse_eraser_exit_erases_only_owned_ink_and_undo_restores_it(dual, side, kind):
    _, _, window = dual
    board = window.workspace
    other_side = 'right' if side == 'left' else 'left'
    for target in (side, other_side):
        stroke(board, target, x1=50, x2=850, y=400)
    canvas = board.canvases[side]
    # This short stroke lies on the false diagonal from the exit to re-entry.
    sentinel_x = 675 if side == 'left' else 225
    stroke(board, side, x1=sentinel_x-15, x2=sentinel_x+15, y=550)
    sentinel_id = canvas.all_segments[-1]['id']
    original = board.core.serialize_page(canvas.live_page())
    other = board.core.serialize_page(board.canvases[other_side].live_page())
    board.set_side_eraser(side, kind=kind, size=30)
    board.set_side_tool(side, 'eraser')
    area = board.side_rect(side)
    start = point(board, side, 100 if side == 'left' else 800, 400)
    out = QPointF(area.right()+100 if side == 'left' else area.left()-100, start.y())
    assert board.begin_contact('erase', start)
    board.move_contact('erase', out)
    erased = board.core.serialize_page(canvas.live_page())
    assert erased != original
    # Returning far from the erased line must start a separate eraser gesture.
    board.move_contact('erase', point(board, side, 450, 700))
    board.move_contact('erase', point(board, side, 500, 700))
    board.end_contact('erase')
    assert board.core.serialize_page(canvas.live_page()) == erased
    assert any(part['id'] == sentinel_id for part in canvas.all_segments)
    assert board.core.serialize_page(board.canvases[other_side].live_page()) == other
    assert canvas.undo()
    assert board.core.serialize_page(canvas.live_page()) == original
    assert board.core.serialize_page(board.canvases[other_side].live_page()) == other


@pytest.mark.parametrize('side', ['left', 'right'])
def test_laser_exit_is_bounded_transient_and_return_does_not_join_trails(dual, side):
    _, _, window = dual
    board = window.workspace
    canvas = board.canvases[side]
    other = board.canvases['right' if side == 'left' else 'left']
    board.set_side_tool(side, 'laser')
    before = board.document()
    area = board.side_rect(side)
    assert board.begin_contact('laser', point(board, side, 450, 400))
    board.move_contact('laser', QPointF(area.left()-60, area.top()-60))
    assert canvas.laser_trail and not other.laser_trail
    assert all(QRectF(0, 0, area.width(), area.height()).contains(p) for p, _ in canvas.laser_trail)
    board.move_contact('laser', point(board, side, 700, 700))
    assert len(canvas.laser_trail) == 1
    board.move_contact('laser', point(board, side, 750, 700))
    board.end_contact('laser')
    assert len(canvas.laser_trail) == 2
    assert not canvas.undo_stack and not other.undo_stack
    assert board.document() == before


@pytest.mark.parametrize('side', ['left', 'right'])
def test_divider_return_forms_separate_strokes_and_saved_boards_stay_independent(dual, side):
    _, _, window = dual
    board = window.workspace
    other_side = 'right' if side == 'left' else 'left'
    stroke(board, other_side)
    other = board.core.serialize_page(board.canvases[other_side].live_page())
    area = board.side_rect(side)
    board.begin_contact('held', point(board, side, 450, 200))
    board.move_contact('held', QPointF(area.right()+20 if side == 'left' else area.left()-20, area.height()*.25))
    first_ids = set(board.sides[side].strokes)
    board.move_contact('held', point(board, side, 200, 650))
    board.move_contact('held', point(board, side, 500, 650))
    board.end_contact('held')
    strokes = board.sides[side].strokes
    assert len(first_ids) == 1 and len(strokes) == 2
    for part in board.canvases[side].all_segments:
        assert part['line'].y1() == pytest.approx(part['line'].y2()), 'A line bridged the exit and return'
    saved = board.document()
    assert window.save_state()
    assert json.loads(window.path.read_text(encoding='utf-8')) == saved
    board.undo_side(side)
    assert set(board.sides[side].strokes) == first_ids
    assert board.core.serialize_page(board.canvases[other_side].live_page()) == other
    board.load_document(saved)
    assert len(board.sides[side].strokes) == 2
    assert board.core.serialize_page(board.canvases[other_side].live_page()) == other


@pytest.mark.parametrize('source', ['mouse', 'tablet'])
@pytest.mark.parametrize('side', ['left', 'right'])
def test_actual_sparse_input_release_routes_the_final_boundary_segment(dual, source, side):
    from PyQt6.QtGui import QMouseEvent
    _, _, window = dual
    board = window.workspace
    canvas = board.canvases[side]
    start, end = QPointF(canvas.width()/2, 200), QPointF(-100, 200)
    if source == 'tablet':
        device = QPointingDevice('sparse pen', 660, QInputDevice.DeviceType.Stylus,
            QPointingDevice.PointerType.Pen, QInputDevice.Capability.Position | QInputDevice.Capability.Pressure, 1, 1)
        for kind, pos, pressure in ((QEvent.Type.TabletPress, start, .2), (QEvent.Type.TabletRelease, end, .8)):
            event = QTabletEvent(kind, device, pos, QPointF(canvas.mapToGlobal(pos.toPoint())), pressure,
                0, 0, 0, 0, 0, Qt.KeyboardModifier.NoModifier, Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton if kind == QEvent.Type.TabletPress else Qt.MouseButton.NoButton)
            QApplication.sendEvent(canvas, event)
        assert not canvas.palm_eraser.pen_active
    else:
        for kind, pos in ((QEvent.Type.MouseButtonPress, start), (QEvent.Type.MouseButtonRelease, end)):
            event = QMouseEvent(kind, pos, QPointF(canvas.mapToGlobal(pos.toPoint())), Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton if kind == QEvent.Type.MouseButtonPress else Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier)
            QApplication.sendEvent(canvas, event)
    assert canvas.all_segments and len(canvas.undo_stack) == 1
    assert canvas.all_segments[-1]['line'].p2().x() == pytest.approx(0, abs=1.)
    assert not board.contacts


@pytest.mark.parametrize('multitouch', [False, True])
@pytest.mark.parametrize('side', ['left', 'right'])
def test_sparse_touch_exit_keeps_own_path_and_return_does_not_bridge(dual, multitouch, side):
    _, _, window = dual
    board = window.workspace
    canvas = board.canvases[side]
    canvas.smart_multitouch_enabled = multitouch
    area = board.side_rect(side)
    device = QPointingDevice('sparse touch', 661, QInputDevice.DeviceType.TouchScreen,
        QPointingDevice.PointerType.Finger, QInputDevice.Capability.Position, 10, 0)
    samples = ((QEvent.Type.TouchBegin, QEventPoint.State.Pressed, point(board, side, 450, 300)),
        (QEvent.Type.TouchUpdate, QEventPoint.State.Updated, QPointF(area.left()-50, area.height()*300/800)))
    for kind, state, pos in samples:
        points = [(1, state, pos)]
        if multitouch:
            points.append((2, QEventPoint.State.Pressed if kind == QEvent.Type.TouchBegin else QEventPoint.State.Stationary,
                           point(board, side, 600, 700)))
        QApplication.sendEvent(canvas, touch_event(board, device, kind, points))
    assert canvas.all_segments, 'A sparse touch exit discarded the in-bounds stroke'
    assert canvas.all_segments[-1]['line'].p2().x() == pytest.approx(0, abs=1.)
    before = set(board.sides[side].strokes)
    for kind, state, pos in ((QEvent.Type.TouchUpdate, QEventPoint.State.Updated, point(board, side, 200, 600)),
        (QEvent.Type.TouchUpdate, QEventPoint.State.Updated, point(board, side, 500, 600)),
        (QEvent.Type.TouchEnd, QEventPoint.State.Released, point(board, side, 500, 600))):
        points = [(1, state, pos)]
        if multitouch:
            points.append((2, QEventPoint.State.Released if kind == QEvent.Type.TouchEnd else QEventPoint.State.Stationary,
                           point(board, side, 600, 700)))
        QApplication.sendEvent(canvas, touch_event(board, device, kind, points))
    assert len(before) == 1 and len(board.sides[side].strokes) == 2
    assert not board.contacts
    assert all(abs(part['line'].dy()) < 1. for part in canvas.all_segments)


@pytest.mark.parametrize('tool', ['pen', 'marker', 'eraser', 'laser'])
def test_sparse_touch_release_without_move_delivers_final_in_bounds_sample(dual, tool):
    _, _, window = dual
    board = window.workspace
    canvas = board.canvases['left']
    if tool == 'eraser':
        stroke(board, 'left', x1=600, x2=700, y=400)
    board.set_side_tool('left', tool)
    device = QPointingDevice('release-only touch', 662, QInputDevice.DeviceType.TouchScreen,
        QPointingDevice.PointerType.Finger, QInputDevice.Capability.Position, 10, 0)
    for kind, state, x in ((QEvent.Type.TouchBegin, QEventPoint.State.Pressed, 100),
            (QEvent.Type.TouchEnd, QEventPoint.State.Released, 800)):
        QApplication.sendEvent(canvas, touch_event(board, device, kind, [(1, state, point(board, 'left', x, 400))]))
    if tool == 'eraser':
        assert not canvas.all_segments
        assert canvas.undo() and canvas.all_segments
    elif tool == 'laser':
        assert len(canvas.laser_trail) == 2 and not canvas.all_segments and not canvas.undo_stack
    else:
        assert canvas.all_segments and len(canvas.undo_stack) == 1
    assert not board.contacts and not board.canvases['right'].all_segments


def test_one_touch_leaving_does_not_finish_another_active_finger_or_its_undo(dual):
    _, _, window = dual
    board = window.workspace
    canvas = board.canvases['left']
    canvas.smart_multitouch_enabled = True
    device = QPointingDevice('independent boundary touches', 663, QInputDevice.DeviceType.TouchScreen,
        QPointingDevice.PointerType.Finger, QInputDevice.Capability.Position, 10, 0)
    initial = [(1, QEventPoint.State.Pressed, point(board, 'left', 100, 200)),
               (2, QEventPoint.State.Pressed, point(board, 'left', 100, 600))]
    QApplication.sendEvent(canvas, touch_event(board, device, QEvent.Type.TouchBegin, initial))
    frame = [(1, QEventPoint.State.Updated, point(board, 'right', 50, 200)),
             (2, QEventPoint.State.Updated, point(board, 'left', 400, 600))]
    QApplication.sendEvent(canvas, touch_event(board, device, QEvent.Type.TouchUpdate, frame))
    assert 1 not in canvas._pointer_slots and 2 in canvas._pointer_slots
    assert len(canvas.undo_stack) == 1
    first_id = next(part['id'] for part in canvas.all_segments if part['line'].y1() < canvas.height()/2)
    assert window.save_state() and 2 in canvas._pointer_slots
    final = [(1, QEventPoint.State.Released, point(board, 'right', 50, 200)),
             (2, QEventPoint.State.Released, point(board, 'left', 700, 600))]
    QApplication.sendEvent(canvas, touch_event(board, device, QEvent.Type.TouchEnd, final))
    assert len(canvas.undo_stack) == 2 and not canvas._pointer_slots and not board.contacts
    assert canvas.undo()
    assert {part['id'] for part in canvas.all_segments} == {first_id}
    assert not board.canvases['right'].all_segments


def test_a_new_finger_arriving_as_the_first_exits_keeps_both_strokes(dual):
    _, _, window = dual
    board = window.workspace
    canvas = board.canvases['left']
    canvas.smart_multitouch_enabled = True
    device = QPointingDevice('touch ownership handoff', 665, QInputDevice.DeviceType.TouchScreen,
        QPointingDevice.PointerType.Finger, QInputDevice.Capability.Position, 10, 0)
    QApplication.sendEvent(canvas, touch_event(board, device, QEvent.Type.TouchBegin,
        [(1, QEventPoint.State.Pressed, point(board, 'left', 100, 200))]))
    QApplication.sendEvent(canvas, touch_event(board, device, QEvent.Type.TouchUpdate,
        [(1, QEventPoint.State.Updated, point(board, 'right', 100, 200)),
         (2, QEventPoint.State.Pressed, point(board, 'left', 100, 600))]))
    assert len(canvas.undo_stack) == 1 and canvas.all_segments
    first_ids = set(board.sides['left'].strokes)
    QApplication.sendEvent(canvas, touch_event(board, device, QEvent.Type.TouchEnd,
        [(1, QEventPoint.State.Released, point(board, 'right', 100, 200)),
         (2, QEventPoint.State.Released, point(board, 'left', 700, 600))]))
    assert len(canvas.undo_stack) == 2 and len(board.sides['left'].strokes) == 2
    assert first_ids < set(board.sides['left'].strokes)
    assert not board.contacts and not board.canvases['right'].all_segments


@pytest.mark.parametrize('side', ['left', 'right'])
def test_palm_crossing_boundary_finishes_own_erase_without_erasing_other_side(dual, side):
    from test_palm_eraser_integration import AreaPoint
    _, _, window = dual
    board = window.workspace
    other_side = 'right' if side == 'left' else 'left'
    for target in (side, other_side):
        stroke(board, target, x1=650, x2=850, y=400)
    canvas = board.canvases[side]
    original = board.core.serialize_page(canvas.live_page())
    other = board.core.serialize_page(board.canvases[other_side].live_page())
    canvas.palm_eraser.configure({'enabled': True})
    clock = [10.]
    canvas.palm_eraser.clock = lambda: clock[0]
    device = QPointingDevice('bounded palm', 664, QInputDevice.DeviceType.TouchScreen,
        QPointingDevice.PointerType.Finger, QInputDevice.Capability.Position | QInputDevice.Capability.Area, 10, 0)
    area = board.side_rect(side)
    for kind, phase, pos in ((QEvent.Type.TouchBegin, 'Pressed', point(board, side, 300, 400)),
            (QEvent.Type.TouchUpdate, 'Updated', point(board, side, 300, 400)),
            (QEvent.Type.TouchUpdate, 'Updated', QPointF(area.right()+100, area.height()/2)),
            (QEvent.Type.TouchEnd, 'Released', QPointF(area.right()+100, area.height()/2))):
        native = AreaPoint(phase, pos.x(), pos.y(), area=(110, 110))
        native.globalPosition = lambda p=pos: QPointF(board.mapToGlobal(p.toPoint()))
        event = SimpleNamespace(type=lambda k=kind: k, points=lambda p=native: [p], pointingDevice=lambda: device,
            modifiers=lambda: Qt.KeyboardModifier.NoModifier, accept=lambda: None)
        clock[0] += .1
        board.route_touch(event, canvas)
    assert not canvas.all_segments
    assert len(canvas.undo_stack) == 2
    assert canvas.undo() and board.core.serialize_page(canvas.live_page()) == original
    assert board.core.serialize_page(board.canvases[other_side].live_page()) == other
    assert not board.contacts and not canvas.palm_eraser.active


@pytest.mark.parametrize('corner', ['top-left', 'bottom-right'])
def test_diagonal_sparse_move_ends_at_the_first_boundary_intersection(dual, corner):
    _, _, window = dual
    board = window.workspace
    canvas = board.canvases['right']
    area = board.side_rect('right')
    start = QPointF(area.width()/2, area.height()/2)
    direction = QPointF(-area.width(), -2*area.height()) if corner == 'top-left' else QPointF(area.width(), 2*area.height())
    expected = QPointF(area.width()*.25, 0) if corner == 'top-left' else QPointF(area.width()*.75, area.height())
    board.begin_contact('diagonal', area.topLeft()+start)
    board.move_contact('diagonal', area.topLeft()+start+direction)
    board.end_contact('diagonal')
    assert canvas.all_segments
    end = canvas.to_view(canvas.all_segments[-1]['line'].p2())
    assert (end-expected).manhattanLength() < 1.1
    assert not board.canvases['left'].all_segments


def test_autosave_does_not_finish_either_active_gesture(dual):
    _, _, window = dual
    board = window.workspace
    for side in ("left", "right"):
        board.begin_contact(side, point(board, side, 100, 100))
        board.move_contact(side, point(board, side, 300, 300))
    assert window.save_state()
    assert set(board.contacts) == {"left", "right"}
    assert all(c.last_point is not None for c in board.canvases.values())
    for side in ("left", "right"):
        board.move_contact(side, point(board, side, 700, 400))
        board.end_contact(side)
    assert all(len(c.undo_stack) == 1 for c in board.canvases.values())


def test_session_restores_full_pages_and_does_not_write_root_preferences(dual, rig):
    owner, _, window = dual
    owner.save_settings()
    before = rig.path.read_bytes()
    board = window.workspace
    stroke(board, "left")
    board.panels["left"].new_whiteboard_page()
    stroke(board, "left")
    stroke(board, "right")
    board.set_side_color("left", "#133755")
    board.set_side_tool("right", "marker")
    saved = board.document()
    board.clear_side("left")
    board.load_document(saved)
    assert board.document()["sides"]["left"]["document"] == saved["sides"]["left"]["document"]
    assert board.sides["left"].color == "#133755" and board.sides["right"].tool == "marker"
    assert len(board.canvases["left"].pages) == 2
    window.save_state()
    assert rig.path.read_bytes() == before


def test_invalid_right_document_leaves_both_live_boards_untouched(dual):
    _, _, window = dual
    board = window.workspace
    stroke(board, "left")
    before = board.document()
    invalid = copy.deepcopy(before)
    invalid["sides"]["right"]["document"]["pages"] = [{"segments": "bad"}]
    with pytest.raises(ValueError):
        board.load_document(invalid)
    assert board.document() == before


def test_legacy_answers_migrate_into_full_normal_documents(dual):
    _, _, window = dual
    value = {"tool": "pen", "color": "#123456", "width": 7, "eraser_size": 32,
             "eraser_type": "circle", "strokes": {"previous-answer": {
                 "color": "#123456", "width": 7, "points": [[100, 100], [700, 400]]}}}
    window.workspace.load_document({"format": "myscreendraw-dual-board", "version": 1,
                                     "sides": {"left": value, "right": copy.deepcopy(value)}})
    for canvas in window.workspace.canvases.values():
        assert canvas.all_segments[0]["id"] == "previous-answer"
        assert canvas.pen_color == QColor("#123456") and canvas.pen_width == 7
    assert window.workspace.document()["version"] == 2


def test_exit_closes_every_side_window_restores_normal_ui_and_keeps_answers(dual):
    owner, normal, window = dual
    board = window.workspace
    stroke(board, "left")
    board.panels["right"].icon_buttons["pen"].click()
    saved = board.document()
    board.panels["left"].icon_buttons["close"].click()
    assert not window.isVisible()
    assert not window.floating_windows()
    assert normal.whiteboard_mode
    owner.open_dual_board()
    for side in ("left", "right"):
        assert board.document()["sides"][side]["document"] == saved["sides"][side]["document"]


def touch_event(board, device, kind, points):
    values = [QEventPoint(i, state, pos, QPointF(board.mapToGlobal(pos.toPoint())))
              for i, state, pos in points]
    return QTouchEvent(kind, device, Qt.KeyboardModifier.NoModifier, values)


def test_real_grouped_touch_event_routes_each_student_by_global_position(dual):
    _, _, window = dual
    board = window.workspace
    device = QPointingDevice("two students", 650, QInputDevice.DeviceType.TouchScreen,
        QPointingDevice.PointerType.Finger, QInputDevice.Capability.Position, 10, 0)
    for kind, state, x in ((QEvent.Type.TouchBegin, QEventPoint.State.Pressed, 100),
                           (QEvent.Type.TouchUpdate, QEventPoint.State.Updated, 600),
                           (QEvent.Type.TouchEnd, QEventPoint.State.Released, 650)):
        event = touch_event(board, device, kind, [(1, state, point(board, "left", x, 300)),
                                                  (2, state, point(board, "right", x, 400))])
        QApplication.sendEvent(board.canvases["left"], event)
    assert all(c.all_segments for c in board.canvases.values())
    assert all(len(c.undo_stack) == 1 for c in board.canvases.values())
    assert not board.contacts


def test_touch_cancel_does_not_end_another_device_or_mouse(dual):
    _, _, window = dual
    board = window.workspace
    board.begin_contact(("touch", 650, 1), point(board, "left", 100, 100))
    board.begin_contact("mouse", point(board, "right", 100, 100))
    device = QPointingDevice("touch", 650, QInputDevice.DeviceType.TouchScreen,
        QPointingDevice.PointerType.Finger, QInputDevice.Capability.Position, 10, 0)
    QApplication.sendEvent(board, touch_event(board, device, QEvent.Type.TouchCancel, []))
    assert set(board.contacts) == {"mouse"}


def test_tablet_pressure_reaches_the_normal_brush(dual):
    _, _, window = dual
    canvas = window.workspace.canvases["left"]
    device = QPointingDevice("pressure pen", 651, QInputDevice.DeviceType.Stylus,
        QPointingDevice.PointerType.Pen, QInputDevice.Capability.Position | QInputDevice.Capability.Pressure, 1, 1)
    for kind, x, pressure in ((QEvent.Type.TabletPress, 100, .2), (QEvent.Type.TabletMove, 250, .8)):
        pos = QPointF(x, 200)
        QApplication.sendEvent(canvas, QTabletEvent(kind, device, pos, QPointF(canvas.mapToGlobal(pos.toPoint())),
            pressure, 0, 0, 0, 0, 0, Qt.KeyboardModifier.NoModifier,
            Qt.MouseButton.LeftButton if kind == QEvent.Type.TabletPress else Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton))
        assert canvas.current_pressure == pytest.approx(pressure)
    window.workspace.finish_all()
    assert not canvas.palm_eraser.pen_active


def test_native_pen_timestamps_reach_each_boards_realtime_filter(dual):
    _, _, window = dual
    board = window.workspace
    device = QPointingDevice("timed pen", 652, QInputDevice.DeviceType.Stylus,
        QPointingDevice.PointerType.Pen, QInputDevice.Capability.Position | QInputDevice.Capability.Pressure, 1, 1)
    for side in ("left", "right"):
        canvas = board.canvases[side]
        canvas.pen_style = "fountain"
        for kind, x, stamp in ((QEvent.Type.TabletPress, 100, 2000),
                               (QEvent.Type.TabletMove, 250, 2080),
                               (QEvent.Type.TabletRelease, 270, 2100)):
            pos = QPointF(x, 200)
            release = kind == QEvent.Type.TabletRelease
            event = QTabletEvent(kind, device, pos, QPointF(canvas.mapToGlobal(pos.toPoint())),
                0. if release else .7, 0, 0, 0, 0, 0, Qt.KeyboardModifier.NoModifier,
                Qt.MouseButton.NoButton if kind == QEvent.Type.TabletMove else Qt.MouseButton.LeftButton,
                Qt.MouseButton.NoButton if release else Qt.MouseButton.LeftButton)
            event.timestamp = lambda t=stamp: t
            board.route_tablet(event, canvas)
            if not release:
                assert canvas._live_ink.timestamp == pytest.approx(stamp/1000)
        assert canvas._live_ink is None
        assert canvas.current_pressure == pytest.approx(.7)
        assert len(canvas.undo_stack) == 1


def test_two_finger_roaming_uses_normal_gesture_without_moving_other_board(dual):
    _, _, window = dual
    board = window.workspace
    left, right = (board.canvases[s] for s in ("left", "right"))
    board.panels["left"].set_drawing_mode(False)
    device = QPointingDevice("roaming", 653, QInputDevice.DeviceType.TouchScreen,
        QPointingDevice.PointerType.Finger, QInputDevice.Capability.Position, 10, 0)
    initial = right.board_view.to_data()
    for kind, state, coordinates in ((QEvent.Type.TouchBegin, QEventPoint.State.Pressed, (200, 400)),
            (QEvent.Type.TouchUpdate, QEventPoint.State.Updated, (100, 500)),
            (QEvent.Type.TouchEnd, QEventPoint.State.Released, (100, 500))):
        QApplication.sendEvent(left, touch_event(board, device, kind,
            [(i+1, state, point(board, "left", x, 300)) for i, x in enumerate(coordinates)]))
    assert left.board_view.zoom == pytest.approx(2, abs=.02)
    assert right.board_view.to_data() == initial
    assert not left.all_segments and not board.contacts


def test_multiple_normal_touch_strokes_on_one_side_and_divider_boundary(dual):
    _, _, window = dual
    board = window.workspace
    canvas = board.canvases["left"]
    canvas.smart_multitouch_enabled = True
    device = QPointingDevice("multitouch", 654, QInputDevice.DeviceType.TouchScreen,
        QPointingDevice.PointerType.Finger, QInputDevice.Capability.Position, 10, 0)
    for kind, state, x in ((QEvent.Type.TouchBegin, QEventPoint.State.Pressed, 100),
            (QEvent.Type.TouchUpdate, QEventPoint.State.Updated, 400),
            (QEvent.Type.TouchEnd, QEventPoint.State.Released, 500)):
        QApplication.sendEvent(canvas, touch_event(board, device, kind,
            [(1, state, point(board, "left", x, 200)), (2, state, point(board, "left", x, 400))]))
    assert len(board.sides["left"].strokes) == 2 and len(canvas.undo_stack) == 2
    assert not board.canvases["right"].all_segments
    before = len(canvas.all_segments)
    for kind, state, side, x in ((QEvent.Type.TouchBegin, QEventPoint.State.Pressed, "left", 100),
            (QEvent.Type.TouchUpdate, QEventPoint.State.Updated, "right", 200),
            (QEvent.Type.TouchUpdate, QEventPoint.State.Updated, "left", 700),
            (QEvent.Type.TouchEnd, QEventPoint.State.Released, "left", 700)):
        QApplication.sendEvent(canvas, touch_event(board, device, kind, [(3, state, point(board, side, x, 600))]))
    assert not board.canvases["right"].all_segments
    assert all(s["line"].length() < 5 for s in canvas.all_segments[before:])


def test_palm_area_is_preserved_and_erasure_cannot_change_other_student(dual):
    from test_palm_eraser_integration import AreaPoint
    _, _, window = dual
    board = window.workspace
    left, right = (board.canvases[s] for s in ("left", "right"))
    for side in ("left", "right"):
        stroke(board, side)
    before = board.core.serialize_page(right.live_page())
    left.palm_eraser.configure({"enabled": True})
    clock = [10.]
    left.palm_eraser.clock = lambda: clock[0]
    device = QPointingDevice("area touch", 655, QInputDevice.DeviceType.TouchScreen,
        QPointingDevice.PointerType.Finger, QInputDevice.Capability.Position | QInputDevice.Capability.Area, 10, 0)
    initial_count = len(left.all_segments)
    for kind, phase, x in ((QEvent.Type.TouchBegin, "Pressed", 300), (QEvent.Type.TouchUpdate, "Updated", 300),
            (QEvent.Type.TouchUpdate, "Updated", 400), (QEvent.Type.TouchEnd, "Released", 400)):
        pos = point(board, "left", x, 400)
        native = AreaPoint(phase, pos.x(), pos.y(), area=(110, 110))
        native.globalPosition = lambda p=pos: QPointF(board.mapToGlobal(p.toPoint()))
        frame = SimpleNamespace(type=lambda k=kind: k, points=lambda p=native: [p], pointingDevice=lambda: device,
            modifiers=lambda: Qt.KeyboardModifier.NoModifier, accept=lambda: None)
        clock[0] += .1
        board.route_touch(frame, left)
    assert len(left.all_segments) < initial_count and len(left.undo_stack) == 2
    assert left.undo() and len(left.all_segments) == initial_count
    assert board.core.serialize_page(right.live_page()) == before
    assert not board.contacts and not left.palm_eraser.active


def test_editor_handoff_uses_one_keyboard_launch_and_other_tools_do_not_dismiss_it(dual, monkeypatch):
    import touch_keyboard
    from test_keyboard_sessions import prepare
    _, _, window = dual
    left, right = (window.workspace.panels[s] for s in ("left", "right"))
    show = prepare(left, monkeypatch)
    hide = Mock()
    monkeypatch.setattr(touch_keyboard, "hide", hide)
    first = left.canvas.finish_text_box(QRectF(100, 100, 200, 100))
    left.canvas.text_insert("left answer")
    right.canvas.finish_text_box(QRectF(100, 100, 200, 100))
    assert first["text"] == "left answer" and left.canvas.editing_text_id is None
    assert not left.text_panel.isVisible() and right.text_panel.isVisible()
    assert window.workspace.keyboard_owner is right and show.call_count == 1
    assert not left._keyboard_watch.isActive() and right._keyboard_watch.isActive()
    cancel = Mock()
    monkeypatch.setattr(touch_keyboard, "cancel_pending", cancel)
    left._keyboard_watch_tick()
    left._keyboard_dismiss_tick()
    cancel.assert_not_called()
    left.icon_buttons["pen"].click()
    hide.assert_not_called()
    right.canvas.end_text_edit()
    hide.assert_called_once()


def test_finishing_both_boards_keeps_cleanup_for_an_inflight_keyboard(dual, monkeypatch):
    from test_keyboard_sessions import prepare
    _, _, window = dual
    left = window.workspace.panels['left']
    prepare(left, monkeypatch)
    left.canvas.finish_text_box(QRectF(100, 100, 200, 100))
    assert left._keyboard_confirm_timer.isActive()
    window.workspace.finish_all()
    assert not left.text_panel.isVisible()
    assert not left._keyboard_confirm_timer.isActive()
    assert left._keyboard_dismiss_timer.isActive()


def test_editor_reopen_on_other_side_adopts_pending_keyboard_and_cancels_old_dismissal(dual, monkeypatch):
    import touch_keyboard
    from test_keyboard_sessions import prepare
    _, _, window = dual
    left, right = (window.workspace.panels[s] for s in ('left', 'right'))
    real_request = touch_keyboard.request
    prepare(left, monkeypatch)
    launch = Mock(return_value=True)
    monkeypatch.setattr(touch_keyboard, 'request', real_request)
    monkeypatch.setattr(touch_keyboard, 'launch_allowed', lambda: True)
    monkeypatch.setattr(touch_keyboard, 'preferred_backend', lambda: 'osk')
    monkeypatch.setattr(touch_keyboard, '_first_existing', lambda paths: 'osk.exe')
    monkeypatch.setattr(touch_keyboard, '_shell_execute', launch)
    monkeypatch.setattr(touch_keyboard, '_at_target', lambda hwnd: True)
    monkeypatch.setattr(touch_keyboard, '_osk_launched_until', 0.)
    monkeypatch.setattr(touch_keyboard, '_candidates', lambda: [])
    left.canvas.finish_text_box(QRectF(100, 100, 200, 100))
    left.canvas.end_text_edit()
    assert left._keyboard_dismiss_timer.isActive()
    right.canvas.finish_text_box(QRectF(100, 100, 200, 100))
    launch.assert_called_once_with('osk.exe')
    assert not left._keyboard_dismiss_timer.isActive()
    assert right._keyboard_confirm_timer.isActive()


def test_calculators_keep_separate_session_history_even_with_persistent_global_preference(dual, rig):
    _, _, window = dual
    left, right = (window.workspace.panels[s] for s in ("left", "right"))
    for panel in (left, right):
        panel.calculator_history_retention = "7d"
        panel.open_calculator()
        assert panel.calculator_widget.history.retention == "session"
    left._calc_input("2")
    left._calc_input("+")
    left._calc_input("3")
    left._calc_input("=")
    assert left.calculator_widget.history.entries and not right.calculator_widget.history.entries
    assert not (rig.path.parent/"calculator-history.json").exists()


def test_shared_appearance_changes_preserve_both_students_tools_and_documents(dual):
    owner, _, window = dual
    board = window.workspace
    for side in ("left", "right"):
        stroke(board, side)
    board.set_side_color("left", "#123456")
    board.set_side_tool("right", "ERASER")
    before = {side: board.core.serialize_page(c.live_page()) for side, c in board.canvases.items()}
    owner.toggle_theme()
    owner.set_toolbar_material("mica", persist=False)
    owner.set_ui_opacity(62, persist=False)
    board.panels["left"].heartbeat_refresh()
    assert all(p.theme_name == owner.theme_name and p.toolbar_material == "mica" and p.ui_opacity == 62
               for p in board.panels.values())
    assert board.sides["left"].color == "#123456" and board.sides["right"].tool == "eraser"
    assert {side: board.core.serialize_page(c.live_page()) for side, c in board.canvases.items()} == before


def test_new_page_drains_held_contact_only_on_its_own_side(dual):
    _, _, window = dual
    board = window.workspace
    for side in ("left", "right"):
        board.begin_contact(side, point(board, side, 100, 100))
        board.move_contact(side, point(board, side, 300, 300))
    board.panels["left"].rail_new.click()
    assert "left" not in board.contacts and "right" in board.contacts
    board.move_contact("left", point(board, "left", 500, 500))
    assert not board.canvases["left"].all_segments
    board.move_contact("right", point(board, "right", 500, 500))
    board.end_contact("right")
    assert len(board.canvases["right"].undo_stack) == 1


def test_corrupt_recovery_preserves_original_until_new_work_is_saved(rig, tmp_path):
    from dual_whiteboard import DualBoardWindow
    owner, _ = rig.fresh()
    path = tmp_path/"corrupt.json"
    original = b'{unfinished-user-work'
    path.write_bytes(original)
    window = DualBoardWindow(path, owner=owner)
    assert window._restore_failed
    window.show()
    QApplication.processEvents()
    window.hide()
    assert window.save_state() and path.read_bytes() == original
    stroke(window.workspace, "left")
    assert window.save_state()
    assert window._recovery_copy.read_bytes() == original
    assert json.loads(path.read_text("utf-8"))["version"] == 2
