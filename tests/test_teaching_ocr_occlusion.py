# SPDX-License-Identifier: GPL-3.0-or-later
"""C14's visible blue sample remains reachable through real owned Qt events."""
import pytest
from PyQt6.QtCore import QEvent, QPointF, QRect, Qt
from PyQt6.QtGui import QMouseEvent, QScreen
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from board_view import BoardView
from test_teaching_application_isolation import drain
from test_teaching_selection_occlusion import global_box
from test_teaching_writing_courses import writing_host, next_info, assert_step


@pytest.fixture(autouse=True)
def no_desktop(monkeypatch):
    assert QApplication.instance().platformName() == 'offscreen'
    monkeypatch.setattr(QScreen, 'grabWindow', lambda *args: pytest.fail('No desktop capture'))


def layout_ocr(host, monkeypatch, area, dpr=1.0):
    panel, presenter = host.panel, host.presenter
    canvas = panel.canvas
    monkeypatch.setattr(presenter, '_available_geometry', lambda target: QRect(area))
    monkeypatch.setattr(panel, 'screen_geometry', lambda *widgets: QRect(area))
    monkeypatch.setattr(canvas, 'devicePixelRatioF', lambda: dpr)
    import toolbar_windows
    monkeypatch.setattr(toolbar_windows, '_available_rect', lambda *args, **kwargs: QRect(area))
    canvas.setWindowState(Qt.WindowState.WindowNoState)
    canvas.setGeometry(area)
    panel.toolbar_window.move(area.topLeft())
    panel.logo_window.move(area.topLeft())
    presenter.controller.resize(735, 525)
    drain(QApplication.instance())
    presenter.refresh_layout()


@pytest.mark.parametrize('writing_host', ['c14.ocr'], indirect=True)
@pytest.mark.parametrize('area,dpr,zoom', [
    (QRect(0, 0, 2363, 1354), 1.0, 1.0),
    (QRect(0, 0, 1280, 720), 1.0, 1.0),
    (QRect(-1600, -200, 1280, 720), 2.0, 1.5),
])
def test_ocr_example_and_marquee_stay_clear(writing_host, monkeypatch, area, dpr, zoom):
    host, progress = writing_host
    panel, presenter = host.panel, host.presenter
    canvas = panel.canvas
    layout_ocr(host, monkeypatch, area, dpr)
    canvas.board_view = BoardView(0, 0, zoom)
    next_info(host)
    assert_step(host, 'select_tool')
    target = host.registry.resolve('toolbar.select')
    tool_center = target.mapToGlobal(target.rect().center())
    assert not presenter.controller.frameGeometry().contains(tool_center)
    QTest.mouseClick(target, Qt.MouseButton.LeftButton)
    drain(QApplication.instance())
    assert_step(host, 'select')

    sample = global_box(canvas, canvas.page_content_bounds(canvas.live_page()))
    assert not sample.isEmpty()
    snapshot, records = presenter._snapshot(), list(progress)
    signature = canvas.document_signature()
    for size in ((735, 525), (820, 560)):
        presenter.controller.resize(*size)
        presenter.refresh_layout()
        drain(QApplication.instance())
        assert area.contains(presenter.controller.frameGeometry())
        assert not presenter.controller.frameGeometry().intersects(sample)
        assert presenter._snapshot() == snapshot and progress == records
        assert canvas.document_signature() == signature

    # Offscreen Qt cannot provide native widgetAt hit testing for this canvas.
    # Check the complete corridor against visible top-level blockers before
    # sending application events, so direct dispatch cannot hide an occlusion.
    corridor = sample.adjusted(2, 2, -2, -2)
    assert not any(corridor.intersects(rect) for rect in host._layout_obstacles())
    assert not presenter.controller.frameGeometry().intersects(corridor)

    def mouse(kind, point):
        event_type = {'press': QEvent.Type.MouseButtonPress, 'move': QEvent.Type.MouseMove,
                      'release': QEvent.Type.MouseButtonRelease}[kind]
        button = Qt.MouseButton.NoButton if kind == 'move' else Qt.MouseButton.LeftButton
        buttons = Qt.MouseButton.NoButton if kind == 'release' else Qt.MouseButton.LeftButton
        local = canvas.mapFromGlobal(point)
        QApplication.sendEvent(canvas, QMouseEvent(event_type, QPointF(local), QPointF(point),
            button, buttons, Qt.KeyboardModifier.NoModifier))

    mouse('press', corridor.topLeft())
    mouse('move', corridor.bottomRight())
    presenter.refresh_layout()
    assert_step(host, 'select')
    assert not presenter.controller.frameGeometry().intersects(corridor)
    assert not canvas.selected_ids
    mouse('release', corridor.bottomRight())
    assert canvas.selected_ids == {segment['id'] for segment in canvas.all_segments}
    assert_step(host, 'recognize')
    assert canvas.document_signature() == signature
