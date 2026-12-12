# SPDX-License-Identifier: GPL-3.0-or-later
import math

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from geometry3d import (SectionChoice, describe_section, dot, make_solid,
                        section_choices, section_matches_target, section_position_limits, section_target)
from geometry_lab import GeometryLab


def choice_for(solid, target):
    return next(choice for choice in section_choices(solid) if choice.target == target)


@pytest.mark.parametrize("kind,sides", [("prism", n) for n in (3, 4, 5, 8, 12)] +
                         [("pyramid", n) for n in (3, 4, 5, 8, 12)] +
                         [("cylinder", 4), ("cone", 4)])
@pytest.mark.parametrize("dimensions", [(2, 2, 2), (.3, 4.1, 5), (5, .3, .4)])
def test_position_range_keeps_each_offered_shape_on_its_real_plane(kind, sides, dimensions):
    solid = make_solid(kind, sides, *dimensions)
    for choice in section_choices(solid):
        low, high = section_position_limits(solid, choice)
        assert low <= choice.offset <= high
        for index in range(31):
            offset = low + (high-low)*index/30
            result = describe_section(solid, choice.normal, offset)
            assert section_matches_target(result, choice.target), (kind, sides, dimensions, choice.target, offset)
            assert all(dot(choice.normal, point) == pytest.approx(offset, abs=1e-8) for point in result.points)
            area = abs(sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(result.flat, result.flat[1:]+result.flat[:1])))/2
            assert area > 1e-8
            if choice.target in ("square", "rhombus"):
                lengths = [math.dist(a, b) for a, b in zip(result.points, result.points[1:]+result.points[:1])]
                assert max(lengths)-min(lengths) <= max(lengths)*1e-6
            if choice.target == "ellipse":
                assert result.straight_edges == 0
                assert all(-dimensions[2]/2 < point[2] < dimensions[2]/2 for point in result.points)


@pytest.mark.parametrize("kind,target", [
    ("prism", "triangle"), ("prism", "square"), ("prism", "polygon_5"), ("prism", "polygon_6"),
    ("pyramid", "square"), ("cylinder", "circle"), ("cylinder", "ellipse"),
    ("cylinder", "rectangle"), ("cone", "circle"), ("cone", "ellipse")])
def test_common_sections_can_move_a_useful_distance(kind, target):
    solid = make_solid(kind)
    low, high = section_position_limits(solid, choice_for(solid, target))
    assert high-low > .1


@pytest.mark.parametrize("kind,sides,width,height,target", [
    ("cylinder", 4, 2, 2, "square"), ("cylinder", 4, 3, 1.4, "square"),
    ("cone", 4, 2, 2, "triangle"), ("pyramid", 3, 2, 2, "square")])
def test_isolated_shapes_do_not_offer_a_misleading_position_slider(kind, sides, width, height, target):
    solid = make_solid(kind, sides, width=width, height=height)
    choice = choice_for(solid, target)
    assert section_position_limits(solid, choice) == (choice.offset, choice.offset)


@pytest.mark.parametrize("offset", [-.9, 0., .9])
def test_cylinder_rectangle_never_crosses_an_isolated_square_or_joins_separate_ranges(offset):
    solid = make_solid("cylinder", height=1.2)
    choice = SectionChoice("rectangle", (1., 0., 0.), offset, describe_section(solid, "vertical", offset))
    low, high = section_position_limits(solid, choice)
    if offset == 0:
        assert -.8 < low < -.7 and .7 < high < .8
    elif offset > 0:
        assert .8 < low < offset < high < 1
    else:
        assert -1 < low < offset < high < -.8


def test_polyhedron_rectangle_stops_before_its_square_position():
    solid = make_solid("pyramid", 3)
    square = choice_for(solid, "square")
    offset = square.offset+.05
    result = describe_section(solid, square.normal, offset)
    assert result.shape == "rectangle"
    choice = SectionChoice("rectangle", square.normal, offset, result)
    low, high = section_position_limits(solid, choice)
    assert square.offset < low < offset < high


@pytest.mark.parametrize("kind,target", [("prism", "polygon_6"), ("pyramid", "square"),
                                         ("cylinder", "ellipse"), ("cone", "ellipse")])
def test_slider_updates_plane_flat_view_and_markers_together_without_changing_target(kind, target):
    lab = GeometryLab()
    lab.set_solid(kind)
    lab.set_section(target)
    assert lab.section_slider.isEnabled()
    offsets = []
    for value in (0, 1, 125, 250, 499, 500, 501, 750, 999, 1000):
        lab.section_slider.setValue(value)
        choice = lab.viewport.section_choice
        offsets.append(choice.offset)
        assert lab.viewport.offset == choice.offset
        assert lab.section_preview.flat_view.result is choice.result
        assert section_target(choice.result) == lab.summary()["section"] == target
        assert all(dot(choice.normal, point) == pytest.approx(choice.offset) for point in choice.result.points)
    assert max(offsets)-min(offsets) > .1
    QTest.keyClick(lab.section_slider, Qt.Key.Key_Home)
    assert lab.viewport.offset == pytest.approx(min(offsets))
    QTest.keyClick(lab.section_slider, Qt.Key.Key_End)
    assert lab.viewport.offset == pytest.approx(max(offsets))
    lab.close()


def test_highlight_rotation_and_cube_tab_preserve_position_but_dimensions_reset_it(monkeypatch):
    import geometry_lab
    lab = GeometryLab()
    lab.set_section("polygon_6")
    lab.section_slider.setValue(720)
    chosen = lab.viewport.section_choice
    with monkeypatch.context() as guarded:
        guarded.setattr(geometry_lab, "section_position_limits", lambda *args: pytest.fail("recomputed range"))
        lab.set_highlight("edges")
        lab.viewport.camera.rotate(17, 10)
        lab.tabs.setCurrentIndex(1)
        assert lab.viewport.section_choice is None and lab.section_preview.isHidden()
        lab.section_slider.setValue(100)
        assert lab.viewport.section_choice is None
        lab.tabs.setCurrentIndex(0)
        assert lab.viewport.section_choice == chosen
        assert lab.section_slider.value() == 720
    lab.dimensions["width"].setValue(3)
    assert lab.section_slider.value() == lab._section_position_default
    assert lab.viewport.section_choice == choice_for(lab.viewport.solid, "polygon_6")
    assert lab.viewport.section_choice != chosen
    lab.close()


def test_fixed_unavailable_and_no_cut_states_have_no_active_position_controls():
    from i18n import tr
    lab = GeometryLab()
    assert lab.section_position_box.isHidden()
    lab.set_solid("cylinder")
    lab.set_section("square")
    assert not lab.section_slider.isEnabled()
    assert lab.section_position_hint.text() == tr("geometry_section_position_fixed")
    lab.section_slider.setValue(1000)
    assert lab.viewport.offset == 0
    lab.dimensions["height"].setValue(3)
    assert lab.summary()["section"] == "none"
    assert lab.section_position_box.isHidden() and lab.section_preview.isHidden()
    lab.set_section("rectangle")
    assert lab.section_slider.isEnabled()
    assert lab.section_position_hint.text() == tr("geometry_section_position_hint")
    lab.set_section("none")
    assert lab.section_position_box.isHidden() and lab.viewport.section_choice is None
    lab.close()
