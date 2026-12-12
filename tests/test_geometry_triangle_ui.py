# SPDX-License-Identifier: GPL-3.0-or-later
import math

import pytest

from geometry3d import section_matches_target, triangle_properties
from geometry_lab import GeometryLab
from test_upgrade_settings import app, rig


TRIANGLE_TYPES = ("equilateral", "isosceles", "right", "isosceles_right", "acute", "obtuse")


@pytest.mark.parametrize("subtype", TRIANGLE_TYPES)
def test_selecting_a_triangle_type_displays_its_real_side_and_angle_properties(subtype):
    from i18n import tr
    lab = GeometryLab()
    lab.set_solid("cone")
    lab.dimensions["width"].setValue(4)
    lab.dimensions["height"].setValue(1)
    target = "triangle_"+subtype
    lab.set_section(target)
    choice = lab.viewport.section_choice
    result = lab.section_preview.flat_view.result
    assert result is choice.result
    assert lab.summary()["section"] == target
    assert section_matches_target(result, target)
    assert tr("geometry_section_shape_"+target) in lab.section_preview.shape_label.text()
    sides, angles = triangle_properties(result)
    details = lab.section_preview.features_label.text()
    assert tr("geometry_triangle_sides_"+sides) in details
    assert tr("geometry_triangle_angles_"+angles) in details
    for index, vertex in enumerate(result.points):
        a, b = result.points[index-1], result.points[(index+1)%3]
        adjacent = math.dist(a, vertex), math.dist(b, vertex)
        angle = math.degrees(math.acos(max(-1., min(1.,
            (adjacent[0]**2+adjacent[1]**2-math.dist(a, b)**2)/(2*adjacent[0]*adjacent[1])))))
        assert f"∠{chr(65+index)}≈{angle:.1f}°" in details
    assert not lab.section_slider.isEnabled()


def test_box_does_not_offer_impossible_right_or_obtuse_triangles():
    lab = GeometryLab()
    for dimensions in ((2, 2, 2), (.3, 5, 4.1)):
        for name, value in zip(("width", "depth", "height"), dimensions):
            lab.dimensions[name].setValue(value)
        for subtype in ("right", "isosceles_right", "obtuse"):
            assert lab.section_combo.findData("triangle_"+subtype) == -1
        for subtype in ("equilateral", "isosceles", "acute"):
            lab.set_section("triangle_"+subtype)
            assert lab.section_slider.isEnabled()
            for position in (0, 100, 499, 500, 501, 900, 1000):
                lab.section_slider.setValue(position)
                result = lab.viewport.section_choice.result
                assert section_matches_target(result, "triangle_"+subtype)
                if subtype == "equilateral":
                    lengths = [math.dist(a, b) for a, b in zip(result.points, result.points[1:]+result.points[:1])]
                    assert max(lengths) == pytest.approx(min(lengths), rel=1e-6)


def test_dimension_change_clears_an_unavailable_triangle_subtype():
    from i18n import tr
    lab = GeometryLab()
    lab.set_solid("cone")
    lab.dimensions["width"].setValue(4)
    lab.dimensions["height"].setValue(1)
    lab.set_section("triangle_right")
    lab.dimensions["height"].setValue(5)
    assert lab.section_combo.findData("triangle_right") == -1
    assert lab.summary()["section"] == "none"
    assert lab.viewport.section_choice is None
    assert lab.section_preview.isHidden() and lab.section_position_box.isHidden()
    assert lab.section_hint.text() == tr("geometry_section_unavailable")
    lab.set_section("triangle_isosceles")
    assert lab.section_preview.isVisibleTo(lab)


@pytest.mark.parametrize("language", ("zh", "en", "fr", "es", "de", "ru", "ko", "ja"))
def test_triangle_menu_and_explanation_are_translated_in_all_languages(language):
    import i18n
    previous = i18n.CURRENT
    try:
        i18n.set_language(language)
        lab = GeometryLab()
        lab.set_solid("cone")
        lab.dimensions["width"].setValue(4)
        lab.dimensions["height"].setValue(1)
        for subtype in TRIANGLE_TYPES:
            lab.set_section("triangle_"+subtype)
            text = " ".join((lab.section_combo.currentText(), lab.section_preview.shape_label.text(),
                             lab.section_preview.features_label.text(), lab.section_hint.text()))
            assert "geometry_" not in text and "{sides}" not in text and "{a:" not in text
            assert i18n.tr("geometry_section_shape_triangle_"+subtype) in text
    finally:
        i18n.set_language(previous)


@pytest.mark.parametrize("language", ("zh", "en", "fr", "es", "de", "ru", "ko", "ja"))
@pytest.mark.parametrize("size", ((1024, 600), (1120, 760)))
def test_long_triangle_labels_do_not_push_the_sidebar_outside_its_scroll_area(rig, language, size):
    import i18n
    from PyQt6.QtWidgets import QApplication, QScrollArea
    panel, _ = rig.fresh()
    previous = i18n.CURRENT
    try:
        i18n.set_language(language)
        panel.open_geometry_lab()
        lab = panel.geometry_lab
        panel.geometry_window.resize(*size)
        lab.set_section("triangle_equilateral")
        QApplication.processEvents()
        scroll = lab.findChild(QScrollArea)
        assert scroll.horizontalScrollBar().maximum() == 0
        for widget in (lab.section_combo, lab.section_slider, lab.dimensions["height"]):
            assert widget.mapTo(scroll.viewport(), widget.rect().topRight()).x() <= scroll.viewport().width()
    finally:
        i18n.set_language(previous)
