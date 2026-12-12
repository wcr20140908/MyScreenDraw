# SPDX-License-Identifier: GPL-3.0-or-later
"""Saved teaching exercises restore the question exactly and reject partial data."""
import copy
import json

import pytest

from geometry3d import Camera, CubeArrangement, section_matches_target
from geometry_lab import GeometryLab


def configured_lab():
    lab = GeometryLab()
    lab.set_solid('cone')
    lab.set_section('ellipse')
    lab.section_slider.setValue(730)
    lab.set_highlight('faces')
    lab.viewport.selected = 1
    lab._selection('faces', 1)
    lab.viewport.camera = Camera(83., 35., 1.8, 1.2, -.7)
    lab.move_mode.setCurrentIndex(lab.move_mode.findData('move'))
    return lab


def observed(lab):
    return (lab.exercise(), lab.viewport.solid, lab.viewport.section_choice,
        vars(lab.viewport.camera).copy(), lab.viewport.selected, lab.viewport.drag_mode,
        lab.summary(), lab.section_slider.value(), lab.layer_spin.value(), lab.cube_count.value(),
        lab.show_views.isChecked(), lab.show_count.isChecked(), lab.selection_label.text(),
        copy.deepcopy(lab._cube_history), copy.deepcopy(lab._cube_redo))


def test_cone_ellipse_file_roundtrip_restores_section_selected_face_and_camera(tmp_path):
    lab = configured_lab()
    saved = lab.exercise()
    path = tmp_path / 'cone-ellipse.msdgeometry'
    path.write_text(json.dumps(saved), encoding='utf-8')
    restored = GeometryLab()
    emitted = []
    restored.changed.connect(lambda: emitted.append(restored.exercise()))
    restored.load_exercise(json.loads(path.read_text(encoding='utf-8')))
    assert restored.summary()['section'] == 'ellipse'
    assert restored.viewport.section_choice == lab.viewport.section_choice
    assert restored.viewport.selected == 1 and restored.viewport.highlight == 'faces'
    assert restored.section_slider.value() == 730
    assert restored.selection_label.text() == lab.selection_label.text()
    assert vars(restored.viewport.camera) == vars(lab.viewport.camera)
    assert restored.viewport.drag_mode == 'move'
    assert restored.exercise() == saved
    assert emitted == [saved], 'Observers must see only the fully restored exercise'
    assert saved['version'] == 2


@pytest.mark.parametrize('show_views,show_count', [(False, False), (False, True), (True, False), (True, True)])
@pytest.mark.parametrize('view', ['front', 'side', 'top'])
def test_cube_exercise_restores_layer_named_view_answers_and_inactive_solid(show_views, show_count, view):
    lab = configured_lab()
    lab.tabs.setCurrentIndex(1)
    lab.cube_count.setValue(37)
    lab.generate_cubes()
    lab.layer_spin.setValue(3)
    lab.viewport.set_view(view)
    lab.viewport.camera.zoom(1.4)
    lab.show_views.setChecked(show_views)
    lab.show_count.setChecked(show_count)
    saved = json.loads(json.dumps(lab.exercise()))
    restored = GeometryLab()
    restored.load_exercise(saved)
    assert restored.tabs.currentIndex() == 1
    assert restored.cubes.cells == lab.cubes.cells
    assert restored.layer_spin.value() == 3 and restored.cube_count.value() == 37
    assert restored.show_views.isChecked() is show_views and restored.show_count.isChecked() is show_count
    assert vars(restored.viewport.camera) == vars(lab.viewport.camera)
    assert restored.exercise() == saved
    assert restored._cube_history == restored._cube_redo == []
    for key in restored.projections:
        assert restored.projections[key].cells == lab.projections[key].cells
    restored.tabs.setCurrentIndex(0)
    assert restored.summary()['section'] == 'ellipse'
    assert restored.section_slider.value() == 730


def test_version_one_load_uses_safe_defaults_instead_of_inheriting_current_lesson():
    lab = configured_lab()
    lab.tabs.setCurrentIndex(1)
    lab.layer_spin.setValue(5)
    lab.show_views.setChecked(True)
    lab.show_count.setChecked(True)
    old = dict(format='myscreendraw-geometry', version=1, solid='cone', sides=4,
        dimensions=dict(width=2., depth=2., height=2.), cubes={'cells': [[0, 0, 0]]}, tab=0)
    lab.load_exercise(old)
    assert lab.summary() == dict(solid='cone', highlight='none', section='none', cubes=1)
    assert lab.viewport.selected is None and lab.viewport.section_choice is None
    assert vars(lab.viewport.camera) == vars(Camera()) and lab.viewport.drag_mode == 'rotate'
    assert lab.layer_spin.value() == 1 and lab.cube_count.value() == 1
    assert not lab.show_views.isChecked() and not lab.show_count.isChecked()


def test_actual_save_open_entry_points_restore_the_lesson_and_reject_a_broken_file(tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QFileDialog
    from i18n import tr
    source = configured_lab()
    path = tmp_path / 'lesson.msdgeometry'
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args: (str(path), ''))
    source.save_exercise()
    assert source.status.text() == tr('geometry_saved')
    restored = GeometryLab()
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *args: (str(path), ''))
    restored.open_exercise()
    assert restored.exercise() == source.exercise()
    before = observed(restored)
    bad = json.loads(path.read_text(encoding='utf-8'))
    del bad['tab']
    path.write_text(json.dumps(bad), encoding='utf-8')
    restored.open_exercise()
    assert observed(restored) == before
    assert restored.status.text() == tr('geometry_file_error')


def test_legacy_load_does_not_keep_the_previous_unavailable_section_hint():
    from i18n import tr
    lab = configured_lab()
    legacy = dict(format='myscreendraw-geometry', version=1, solid='prism', sides=3,
        dimensions=dict(width=2., depth=2., height=2.), cubes={'cells': []})
    lab.load_exercise(legacy)
    assert lab.summary()['section'] == 'none'
    assert lab.section_hint.text() == tr('geometry_section_choose_hint')


@pytest.mark.parametrize('kind,highlight,selected', [
    ('prism', 'vertices', 7), ('prism', 'edges', 5), ('pyramid', 'faces', 4),
    ('cone', 'vertices', 72), ('cone', 'edges', 0), ('cylinder', 'edges', 1),
    ('cylinder', 'faces', 2),
])
def test_saved_highlight_uses_the_real_part_identity(kind, highlight, selected):
    source = GeometryLab()
    source.set_solid(kind)
    source.set_highlight(highlight)
    source.viewport.selected = selected
    source._selection(highlight, selected)
    restored = GeometryLab()
    restored.load_exercise(source.exercise())
    assert restored.viewport.selected == selected
    assert restored.viewport.highlight == highlight
    assert restored.selection_label.text() == source.selection_label.text()


def assign(payload, path, value):
    for key in path[:-1]:
        payload = payload[key]
    payload[path[-1]] = value


@pytest.mark.parametrize('path,value', [
    (('version',), True), (('version',), 3), (('tab',), True), (('tab',), 4),
    (('dimensions', 'width'), .1), (('dimensions', 'height'), 50),
    (('dimensions', 'depth'), float('nan')), (('dimensions', 'width'), 2.345),
    (('solid_state', 'highlight'), 'unknown'), (('solid_state', 'selected'), True),
    (('solid_state', 'selected'), 999), (('solid_state', 'selected'), -1),
    (('solid_state', 'section', 'target'), 'square'),
    (('solid_state', 'section', 'position'), -1), (('solid_state', 'section', 'position'), 1001),
    (('solid_state', 'section', 'position'), True), (('solid_state', 'section', 'position'), 12.5),
    (('view', 'camera', 'scale'), 0), (('view', 'camera', 'scale'), float('inf')),
    (('view', 'camera', 'yaw'), True), (('view', 'camera', 'elevation'), 91),
    (('view', 'camera', 'pan_x'), -9), (('view', 'camera', 'yaw'), 10**400),
    (('view', 'drag_mode'), 'teleport'),
    (('cube_state', 'layer'), 7), (('cube_state', 'quantity'), 0),
    (('cube_state', 'show_views'), 1), (('cube_state', 'show_count'), 'false'),
    (('cube_state',), None), (('solid_state', 'section'), None), (('view', 'camera'), {}),
    (('cubes',), {'cells': [[0, 0, 4]]}),
    (('cubes',), {'cells': [[0, 0, 0], [0, 0, 0]]}),
])
def test_invalid_extended_state_never_partially_changes_the_current_exercise(path, value):
    source = configured_lab()
    payload = source.exercise()
    # Different valid model fields expose mutation before a later field is checked.
    payload['dimensions']['height'] = 3.
    assign(payload, path, value)
    current = configured_lab()
    current.cubes.generate(20)
    current._cube_history = [{'cells': []}]
    current._cube_redo = [{'cells': [[0, 0, 0]]}]
    before = observed(current)
    emissions = []
    current.changed.connect(lambda: emissions.append(1))
    with pytest.raises(ValueError):
        current.load_exercise(payload)
    assert observed(current) == before
    assert not emissions


@pytest.mark.parametrize('kind,target,width,height', [
    ('prism', 'polygon_6', 2., 2.), ('pyramid', 'square', 2., 2.),
    ('cylinder', 'square', 2., 2.), ('cylinder', 'ellipse', 2., 2.),
    ('cone', 'ellipse', 2., 2.), ('cone', 'triangle_isosceles_right', 4., 1.),
])
@pytest.mark.parametrize('position', [0, 317, 1000])
def test_saved_shape_and_position_recreate_the_same_plane(kind, target, width, height, position):
    lab = GeometryLab()
    lab.set_solid(kind)
    lab.dimensions['width'].setValue(width)
    lab.dimensions['height'].setValue(height)
    lab.set_section(target)
    lab.section_slider.setValue(position)
    restored = GeometryLab()
    restored.load_exercise(json.loads(json.dumps(lab.exercise())))
    assert restored.summary()['section'] == target
    assert restored.viewport.section_choice == lab.viewport.section_choice
    assert section_matches_target(restored.viewport.section_choice.result, target)
    assert restored.section_slider.value() == lab.section_slider.value()


@pytest.mark.parametrize('kind,target', [
    ('prism', 'triangle_equilateral'), ('pyramid', 'square'),
    ('cylinder', 'ellipse'), ('cone', 'ellipse'),
])
def test_repeated_edit_save_restore_preserves_projection_and_shape(kind, target):
    """Exercise the interactive camera path and save it after each lesson edit."""
    from PyQt6.QtCore import QPointF
    source, restored = GeometryLab(), GeometryLab()
    source.set_solid(kind)
    source.set_section(target)
    source.viewport.resize(620, 440)
    restored.viewport.resize(620, 440)
    for index in range(24):
        source.section_slider.setValue((index*137) % 1001)
        source.viewport._move(QPointF(700 if index % 2 else -700, index-12))
        source.viewport._move(QPointF(index-12, 8-index), pan=True)
        source.viewport.camera.zoom(1.3 if index % 2 else .7)
        source.set_highlight(('vertices', 'edges', 'faces')[index % 3])
        source.tabs.setCurrentIndex(index % 2)
        source.cube_count.setValue(1+(index*17) % 216)
        source.generate_cubes()
        source.layer_spin.setValue(1+index % 6)
        source.show_views.setChecked(index % 3 == 0)
        source.show_count.setChecked(index % 4 == 0)
        saved = json.loads(json.dumps(source.exercise()))
        restored.load_exercise(saved)
        assert restored.exercise() == saved
        assert restored.viewport.projected() == source.viewport.projected()
        assert restored.summary() == source.summary()
        if source.tabs.currentIndex() == 0:
            assert restored.viewport.section_choice == source.viewport.section_choice
            assert section_matches_target(restored.viewport.section_choice.result, target)
        # Re-use the loaded document so small drift and stale controls accumulate.
        source.load_exercise(restored.exercise())
