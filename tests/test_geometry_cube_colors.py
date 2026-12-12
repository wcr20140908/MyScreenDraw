# SPDX-License-Identifier: GPL-3.0-or-later
"""Editing a cube arrangement must not recolor existing blocks."""
import json

import pytest

from geometry3d import CubeArrangement, cube_mesh
from geometry_lab import GeometryLab


def face_groups_by_corners(cells):
    mesh = cube_mesh(CubeArrangement(cells))
    return {tuple(sorted(mesh.vertices[index] for index in face)): group
            for face, group in zip(mesh.faces, mesh.face_groups)}


@pytest.mark.parametrize("added", [(0, 0, 0), (1, 3, 0), (2, 2, 1), (5, 5, 0)])
def test_unaffected_faces_keep_their_identity_when_a_block_is_added_or_removed(added):
    cells = {(2, 2, 0), (3, 3, 0)}
    before = face_groups_by_corners(cells)
    after = face_groups_by_corners(cells | {added})
    shared = before.keys() & after.keys()
    assert len(shared) >= 10
    assert {face: before[face] for face in shared} == {face: after[face] for face in shared}
    assert face_groups_by_corners(cells) == before


def make_lab():
    lab = GeometryLab()
    lab.tabs.setCurrentIndex(1)
    lab.empty_cubes()
    lab.toggle_cube(2, 2)
    lab.toggle_cube(3, 3)
    lab.viewport.resize(640, 640)
    return lab


def face_pixels(lab):
    # Centers of the front, right and top faces of the fixed block at (2, 2, 0).
    # Sample rendered pixels, not the renderer's palette or internal color function.
    viewport = lab.viewport
    centers = {"front": (-.5, -1., -1.5), "side": (0., -.5, -1.5), "top": (-.5, -.5, -1.)}
    values = {}
    for view, center in centers.items():
        viewport.set_view(view)
        image = viewport.grab().toImage()
        point, _ = viewport._project(center)
        color = image.pixelColor(round(point.x()), round(point.y()))
        assert color.alpha() == 255
        assert color.name() not in ("#eef3f9", "#dce4ef", "#526782")
        values[view] = color.rgba()
    return values


def test_rendered_faces_keep_color_through_add_remove_undo_redo_and_saved_restore():
    lab = make_lab()
    before = face_pixels(lab)
    lab.toggle_cube(0, 0)
    assert face_pixels(lab) == before
    saved = json.loads(json.dumps(lab.exercise()))
    lab.undo_cubes()
    assert face_pixels(lab) == before
    lab.redo_cubes()
    assert face_pixels(lab) == before
    lab.toggle_cube(0, 0)
    assert face_pixels(lab) == before
    restored = GeometryLab()
    restored.viewport.resize(640, 640)
    restored.load_exercise(saved)
    assert face_pixels(restored) == before


def test_existing_colors_do_not_depend_on_the_order_of_building_an_arrangement():
    first, second = make_lab(), make_lab()
    first.toggle_cube(0, 0)
    second.empty_cubes()
    for x, y in ((0, 0), (3, 3), (2, 2)):
        second.toggle_cube(x, y)
    assert face_pixels(first) == face_pixels(second)
