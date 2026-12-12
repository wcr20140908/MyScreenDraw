# SPDX-License-Identifier: GPL-3.0-or-later
"""Regressions discovered in the Windows 6.5.0 UI session."""
import pytest
from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication

from geometry3d import CubeArrangement, cube_mesh
from geometry_lab import GeometryViewport
from test_upgrade_settings import app, rig


@pytest.mark.parametrize('count', [1, 10, 72, 216])
def test_cube_arrangements_fit_after_rotation_and_named_views(count):
    cubes = CubeArrangement()
    cubes.generate(count)
    viewport = GeometryViewport()
    viewport.resize(790, 442)
    viewport.set_model(cube_mesh(cubes))
    for view in (None, 'front', 'side', 'top'):
        if view:
            viewport.set_view(view)
        else:
            viewport.camera.rotate(120, 70)
        points = [point for point, _ in viewport.projected()]
        assert all(viewport.rect().adjusted(12, 12, -12, -12).contains(p.toPoint()) for p in points)
        # Occupied extents, not the empty 6x6 storage grid, define the centre.
        assert (min(p.x() for p in points)+max(p.x() for p in points))/2 == pytest.approx(viewport.width()/2, abs=25)
        assert (min(p.y() for p in points)+max(p.y() for p in points))/2 == pytest.approx(viewport.height()/2, abs=25)


def test_geometry_controls_use_current_theme_at_creation_and_after_switch(rig):
    panel, _ = rig.fresh()
    panel.theme_name = 'dark'
    panel.apply_theme()
    panel.open_geometry_lab()
    lab = panel.geometry_lab
    for theme in ('dark', 'light'):
        panel.theme_name = theme
        panel.apply_theme()
        QApplication.processEvents()
        for index in (0, 1):
            lab.tabs.setCurrentIndex(index)
            QApplication.processEvents()
            assert lab.tabs.currentWidget().palette().color(QPalette.ColorRole.Window) == QColor(panel.theme['panel'])
        assert lab.counts_label.palette().color(QPalette.ColorRole.WindowText) == QColor(panel.theme['text'])
        assert lab.tabs.palette().color(QPalette.ColorRole.Window) == QColor(panel.theme['panel'])
    lab.tabs.setCurrentIndex(1)
    QApplication.processEvents()
    # Keep cell boundaries adjacent; scattered narrow columns obscure the map.
    first, second = lab.cell_buttons[0,0], lab.cell_buttons[1,0]
    assert second.x() - first.geometry().right() <= 4
    assert first.width() == first.height()
    grid = first.parentWidget()
    siblings = [lab.tabs.widget(1).layout().itemAt(i).widget() for i in range(lab.tabs.widget(1).layout().count())]
    following = [w for w in siblings if w is not None and w is not grid and w.y() > grid.y()]
    assert following and min(w.y() for w in following) > grid.geometry().bottom()
