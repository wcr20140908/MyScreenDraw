# SPDX-License-Identifier: GPL-3.0-or-later
"""Whiteboard controls use logical full-screen bounds, not the desktop work area."""
from dataclasses import dataclass

import pytest
from PyQt6.QtCore import QPoint, QPointF, QRect, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QApplication

import main
import toolbar_windows


@dataclass
class Screen:
    bounds: QRect
    work_area: QRect

    def geometry(self):
        return QRect(self.bounds)

    def availableGeometry(self):
        return QRect(self.work_area)


@pytest.fixture(scope="module")
def panel():
    app = QApplication.instance() or QApplication([])
    previous = set(app.topLevelWidgets())
    window = main.ControlPanel()
    canvas = main.DrawingCanvas(window)
    window.canvas = canvas
    window.pause_callbacks()
    try:
        yield window
    finally:
        from conftest import _dispose_offscreen_widgets
        _dispose_offscreen_widgets(app, set(app.topLevelWidgets()) - previous)


@pytest.fixture
def display(panel, monkeypatch, request):
    # Qt reports logical pixels. Never multiply these bounds by devicePixelRatio.
    scale = getattr(request, "param", 1.5)
    width, height = round(1920 / scale), round(1080 / scale)
    bounds = QRect(-width, -120, width, height)
    screen = Screen(bounds, bounds.adjusted(0, 0, 0, -round(48 / scale)))
    for widget in (panel, panel.canvas, panel.logo_window, panel.toolbar_window):
        monkeypatch.setattr(widget, "screen", lambda: screen)
    monkeypatch.setattr(panel, "active_screen", lambda *widgets: screen)
    monkeypatch.setattr(main.QGuiApplication, "screenAt", lambda point: screen if bounds.contains(point) else None)
    panel.show_only_sub(None)
    panel.close_thumbnail_panel()
    panel.page_rail.hide()
    panel._toolbar_collapsed = False
    panel.logo_window.show()
    panel.toolbar_window.show()
    panel.canvas.whiteboard_mode = True
    panel.orientation = "landscape"
    panel.toolbar_window.set_orientation("landscape")
    panel._sync_split_geometry()
    return screen


@pytest.mark.parametrize("display", [1.25, 1.5, 2.0], indirect=True)
def test_page_rail_uses_canvas_screen_bottom_not_its_previous_monitor(panel, display, monkeypatch):
    # Independent Tool windows can still belong to the primary screen after the
    # canvas moved to a negative-coordinate secondary screen.
    primary = Screen(QRect(0, 0, 1920, 1080), QRect(0, 0, 1920, 1032))
    monkeypatch.setattr(panel.page_rail, "screen", lambda: primary)
    panel._position_page_rail()
    rail = panel.page_rail.geometry()
    assert display.bounds.contains(rail), (display.bounds, rail)
    assert rail.bottom() == display.bounds.bottom() - 16
    assert rail.right() == display.bounds.right() - 16


@pytest.mark.parametrize("display", [1.25, 1.5, 2.0], indirect=True)
@pytest.mark.parametrize("orientation", ["landscape", "portrait"])
@pytest.mark.parametrize("edge", ["left", "right"])
@pytest.mark.parametrize("dragged", ["logo", "toolbar"])
def test_attached_group_can_touch_whiteboard_bottom_without_overlap(panel, display, orientation, edge, dragged):
    panel.orientation = orientation
    panel.toolbar_window.set_orientation(orientation)
    panel._sync_split_geometry()
    x = display.bounds.left() if edge == "left" else display.bounds.right()
    requested = QPoint(x, display.bounds.bottom())
    if dragged == "logo":
        panel.logo_window.move(requested)
        panel._on_logo_dragged(requested)
    else:
        panel.toolbar_window.move(requested)
        panel._on_toolbar_dragged(requested)
    logo = panel.logo_window.geometry()
    toolbar = panel.toolbar_window.geometry()
    group = logo.united(toolbar)
    if orientation == "portrait":
        assert logo.width() == toolbar.width() and logo.height() == 40
    else:
        assert logo.width() == 40 and logo.height() == toolbar.height()
    assert not logo.intersects(toolbar), (logo, toolbar)
    assert display.bounds.contains(group), (display.bounds, group)
    assert group.bottom() == display.bounds.bottom(), (display.bounds, group)
    if orientation == "portrait":
        assert toolbar.top() - logo.bottom() - 1 == toolbar_windows.LOGO_GAP
    else:
        assert toolbar.left() - logo.right() - 1 == toolbar_windows.LOGO_GAP


@pytest.mark.parametrize("orientation", ["landscape", "portrait"])
def test_collapsed_logo_reaches_bottom_and_expansion_fits_whole_group(panel, display, orientation, monkeypatch):
    monkeypatch.setattr(panel, "auto_dock_controls", False)
    panel.orientation = orientation
    panel.toolbar_window.set_orientation(orientation)
    panel.toggle_toolbar_collapsed()
    requested = QPoint(display.bounds.right(), display.bounds.bottom())
    panel.logo_window.move(requested)
    panel._on_logo_dragged(requested)
    assert display.bounds.contains(panel.logo_window.geometry())
    assert panel.logo_window.geometry().bottom() == display.bounds.bottom()
    panel.toggle_toolbar_collapsed()
    logo, toolbar = panel.logo_window.geometry(), panel.toolbar_window.geometry()
    assert not logo.intersects(toolbar)
    assert display.bounds.contains(logo.united(toolbar))
    assert logo.united(toolbar).bottom() == display.bounds.bottom()


@pytest.mark.parametrize("display", [1.25, 1.5, 2.0], indirect=True)
@pytest.mark.parametrize("orientation", ["landscape", "portrait"])
def test_mode_round_trip_refits_group_to_full_screen_or_work_area(panel, display, orientation):
    panel.orientation = orientation
    for whiteboard in (True, False, True, False):
        if whiteboard:
            panel.canvas.enter_whiteboard()
        else:
            panel.canvas.exit_whiteboard()
        panel.update_whiteboard_ui()
        # Sync is the relayout/show path; test it as well as drag below.
        panel.logo_window.move(display.bounds.right(), display.bounds.bottom())
        panel._sync_split_geometry()
        group = panel.logo_window.geometry().united(panel.toolbar_window.geometry())
        area = display.bounds if whiteboard else display.work_area
        assert area.contains(group), (whiteboard, area, group)
        assert group.bottom() == area.bottom(), (whiteboard, area, group)
        assert not panel.logo_window.geometry().intersects(panel.toolbar_window.geometry())
        assert panel.page_rail.isVisible() == whiteboard


@pytest.mark.parametrize("whiteboard", [True, False])
@pytest.mark.parametrize("operation", ["clamp", "drag"])
def test_main_panel_bottom_limit_uses_mode_and_inclusive_qrect_edge(panel, display, whiteboard, operation, request):
    panel.canvas.whiteboard_mode = whiteboard
    previous_size = panel.size()
    panel.setFixedSize(240, 60)
    request.addfinalizer(lambda: panel.setFixedSize(previous_size))
    panel.move(display.bounds.left() + 20, display.bounds.bottom())
    if operation == "clamp":
        panel.clamp_into_screen()
    else:
        panel._drag_offset = QPoint(4, 4)
        pointer = QPointF(display.bounds.left() + 24, display.bounds.bottom())
        event = QMouseEvent(main.QEvent.Type.MouseMove, QPointF(4, 4), pointer,
                            Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton,
                            Qt.KeyboardModifier.NoModifier)
        panel.mouseMoveEvent(event)
        panel._drag_offset = None
    area = display.bounds if whiteboard else display.work_area
    assert area.contains(panel.geometry()), (area, panel.geometry())
    assert panel.geometry().bottom() == area.bottom(), (area, panel.geometry())

@pytest.mark.parametrize("dragged", ["logo", "toolbar"])
def test_drag_can_cross_from_primary_to_negative_coordinate_monitor(panel, display, monkeypatch, dragged):
    primary = Screen(QRect(0, 0, 1920, 1080), QRect(0, 0, 1920, 1032))
    # Before Qt refreshes screen ownership, screen() may still return primary.
    monkeypatch.setattr(panel.logo_window, "screen", lambda: primary)
    monkeypatch.setattr(panel.toolbar_window, "screen", lambda: primary)
    panel.logo_window.move(30, 30)
    panel._reposition_toolbar_next_to_logo()
    target = QPoint(display.bounds.left() + 20, display.bounds.bottom() - 10)
    if dragged == "logo":
        button = panel.logo_window.logo_btn
        press = QMouseEvent(main.QEvent.Type.MouseButtonPress, QPointF(10, 10), QPointF(40, 40),
                            Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                            Qt.KeyboardModifier.NoModifier)
        move = QMouseEvent(main.QEvent.Type.MouseMove, QPointF(10, 10), QPointF(target),
                           Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton,
                           Qt.KeyboardModifier.NoModifier)
        release = QMouseEvent(main.QEvent.Type.MouseButtonRelease, QPointF(10, 10), QPointF(target),
                              Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                              Qt.KeyboardModifier.NoModifier)
        try:
            panel.logo_window.eventFilter(button, press)
            panel.logo_window.eventFilter(button, move)
        finally:
            panel.logo_window.eventFilter(button, release)
    else:
        panel.toolbar_window.move(target)
        panel._on_toolbar_dragged(target)
    group = panel.logo_window.geometry().united(panel.toolbar_window.geometry())
    assert display.bounds.contains(group), (display.bounds, group)


@pytest.mark.parametrize("display", [1.25, 1.5, 2.0], indirect=True)
@pytest.mark.parametrize("orientation", ["landscape", "portrait"])
@pytest.mark.parametrize("collapsed", [False, True])
def test_page_rail_stays_near_bottom_without_covering_attached_controls(panel, display, orientation, collapsed):
    panel.orientation = orientation
    panel.toolbar_window.set_orientation(orientation)
    panel.update_whiteboard_ui()
    panel._sync_split_geometry()
    if collapsed:
        panel.toggle_toolbar_collapsed()
    requested = QPoint(display.bounds.right(), display.bounds.bottom())
    panel.logo_window.move(requested)
    panel._on_logo_dragged(requested)
    rail = panel.page_rail.geometry()
    logo = panel.logo_window.geometry()
    assert display.bounds.contains(rail)
    assert not rail.intersects(logo), (rail, logo)
    group = logo
    if not collapsed:
        toolbar = panel.toolbar_window.geometry()
        assert not rail.intersects(toolbar), (rail, toolbar)
        group = group.united(toolbar)
    # Stay on the bottom row whenever there is enough horizontal room. On a
    # narrow screen the full horizontal toolbar and rail cannot share that row.
    if display.bounds.width() >= group.width() + rail.width() + 16:
        assert rail.bottom() == display.bounds.bottom() - 16
    else:
        assert rail.bottom() < group.top()
        assert group.top() - rail.bottom() <= 24
