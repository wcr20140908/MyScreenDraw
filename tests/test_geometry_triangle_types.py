# SPDX-License-Identifier: GPL-3.0-or-later
"""Triangle teaching labels must describe the actual finite 3-D section."""
import math

import pytest

from geometry3d import (SectionChoice, SectionResult, TRIANGLE_TARGETS, cross,
                        describe_section, dot, make_solid, section_choices,
                        section_matches_target, section_position_limits,
                        section_target, section_targets, sub, triangle_properties)


def triangle(points):
    return SectionResult("triangle", tuple(points), tuple((p[0],p[1]) for p in points), sides=3)


@pytest.mark.parametrize("points,properties,targets", [
    (((0,0,0),(2,0,0),(1,math.sqrt(3),0)), ("equilateral","acute"),
     {"triangle_equilateral","triangle_isosceles","triangle_acute"}),
    (((0,0,0),(1,0,0),(0,1,0)), ("isosceles","right"),
     {"triangle_isosceles","triangle_right","triangle_isosceles_right"}),
    (((0,0,0),(3,0,0),(0,4,0)), ("scalene","right"), {"triangle_right"}),
    (((-2,0,0),(2,0,0),(0,1,0)), ("isosceles","obtuse"),
     {"triangle_isosceles","triangle_obtuse"}),
    (((0,0,0),(3,0,0),(.5,2,0)), ("scalene","acute"), {"triangle_acute"}),
    (((0,0,0),(3,0,0),(.5,.5,0)), ("scalene","obtuse"), {"triangle_obtuse"}),
])
@pytest.mark.parametrize("scale", [.001,1,1000])
def test_side_and_angle_classes_overlap_and_do_not_depend_on_scale(points,properties,targets,scale):
    result=triangle([tuple(scale*v for v in point) for point in points])
    assert triangle_properties(result)==properties
    assert section_target(result)=="triangle"  # compatibility API
    assert set(section_targets(result))==targets|{"triangle"}
    assert all(section_matches_target(result,target) for target in targets)


@pytest.mark.parametrize("result", [
    triangle(((0,0,0),(1,0,0),(2,0,0))),
    triangle(((0,0,0),(0,0,0),(2,0,0))),
    SectionResult("empty",(),()),
])
def test_degenerate_intersections_do_not_get_triangle_labels(result):
    assert triangle_properties(result)==("","")
    assert not section_targets(result)
    assert not section_matches_target(result,"triangle")


@pytest.mark.parametrize("dimensions", [(2,2,2),(.3,4.1,5),(5,.3,.4),(3.31,2.17,.77)])
def test_box_has_exact_equilateral_isosceles_and_acute_cuts_but_no_right_or_obtuse(dimensions):
    choices={c.target:c for c in section_choices(make_solid("prism",4,*dimensions))}
    assert set(TRIANGLE_TARGETS)&choices.keys()=={
        "triangle_equilateral","triangle_isosceles","triangle_acute"}
    points=choices["triangle_equilateral"].result.points
    lengths=[math.dist(a,b) for a,b in zip(points,points[1:]+points[:1])]
    assert all(length==pytest.approx(lengths[0],rel=1e-8) for length in lengths)
    assert len(points)==3


@pytest.mark.parametrize("radius,height", [
    (.15,.3),(.5,.3),(1,.3),(1,1-1e-4),(1,1),(1,1+1e-4),
    (1,math.sqrt(3)-1e-4),(1,math.sqrt(3)),(1,math.sqrt(3)+1e-4),
    (1,5),(2.5,.3),(2.5,2.5),(2.5,5),
])
def test_cone_triangle_catalog_obeys_exact_radius_height_conditions(radius,height):
    solid=make_solid("cone",width=2*radius,height=height)
    choices={c.target:c for c in section_choices(solid)}
    assert {"triangle","triangle_isosceles","triangle_acute"}<=choices.keys()
    assert ("triangle_equilateral" in choices)==(height<=math.sqrt(3)*radius+1e-12)
    assert ("triangle_right" in choices)==(height<=radius)
    assert ("triangle_isosceles_right" in choices)==(height<=radius)
    assert ("triangle_obtuse" in choices)==(height<radius)
    for target,choice in choices.items():
        if not target.startswith("triangle"):
            continue
        points=choice.result.points
        assert len(points)==3 and (0.,0.,height/2) in points
        base=[point for point in points if point[2]==pytest.approx(-height/2)]
        assert len(base)==2
        assert all(math.hypot(point[0],point[1])==pytest.approx(radius) for point in base)
        assert math.dist(points[0],points[1])>0
        assert triangle_properties(choice.result)[0] in ("equilateral","isosceles")
        assert section_position_limits(solid,choice)==(choice.offset,choice.offset)


@pytest.mark.parametrize("kind", ["prism","pyramid"])
@pytest.mark.parametrize("sides", range(3,13))
@pytest.mark.parametrize("dimensions", [(2,2,2),(.3,4.1,5),(5,.3,.4)])
def test_every_fine_triangle_choice_has_exact_plane_metric_and_finite_solid_witness(kind,sides,dimensions):
    solid=make_solid(kind,sides,*dimensions)
    choices=[c for c in section_choices(solid) if c.target in TRIANGLE_TARGETS]
    assert choices
    for choice in choices:
        result=describe_section(solid,choice.normal,choice.offset)
        assert result==choice.result
        assert section_matches_target(result,choice.target)
        points=result.points
        assert len(points)==3
        lengths=sorted(math.dist(a,b)**2 for a,b in zip(points,points[1:]+points[:1]))
        tolerance=lengths[-1]*2e-7
        if choice.target=="triangle_equilateral":
            assert lengths[-1]-lengths[0]<=tolerance
        if choice.target in ("triangle_isosceles","triangle_isosceles_right"):
            assert min(lengths[1]-lengths[0],lengths[2]-lengths[1])<=tolerance
        if choice.target in ("triangle_right","triangle_isosceles_right"):
            assert abs(lengths[0]+lengths[1]-lengths[2])<=tolerance
        if choice.target=="triangle_acute":
            assert lengths[0]+lengths[1]-lengths[2]>0
        if choice.target=="triangle_obtuse":
            assert lengths[0]+lengths[1]-lengths[2]<0
        for point in points:
            assert dot(choice.normal,point)==pytest.approx(choice.offset,abs=1e-8)
            distances=[]
            for face in solid.faces:
                a,b,c=(solid.vertices[i] for i in face[:3])
                normal=cross(sub(b,a),sub(c,a))
                distances.append(dot(normal,sub(point,a)))
            assert max(distances)<1e-7
            assert any(abs(distance)<1e-7 for distance in distances)
        low,high=section_position_limits(solid,choice)
        for index in range(17):
            offset=low+(high-low)*index/16
            moved=describe_section(solid,choice.normal,offset)
            assert section_matches_target(moved,choice.target),(kind,sides,dimensions,choice.target,offset)
            assert len(moved.points)==3


def test_common_equilateral_box_slice_can_move_without_losing_its_fine_type():
    solid=make_solid()
    choice=next(c for c in section_choices(solid) if c.target=="triangle_equilateral")
    low,high=section_position_limits(solid,choice)
    assert high-low>.1
    assert all(section_matches_target(describe_section(solid,choice.normal,low+(high-low)*i/100),choice.target)
               for i in range(101))


def test_overlapping_options_prefer_visually_distinct_existing_representatives():
    choices={c.target:c for c in section_choices(make_solid())}
    assert triangle_properties(choices["triangle_equilateral"].result)==("equilateral","acute")
    assert triangle_properties(choices["triangle_isosceles"].result)==("isosceles","acute")
    assert triangle_properties(choices["triangle_acute"].result)==("scalene","acute")
    pyramid={c.target:c for c in section_choices(make_solid("pyramid"))}
    assert triangle_properties(pyramid["triangle_right"].result)==("scalene","right")
    assert triangle_properties(pyramid["triangle_isosceles_right"].result)==("isosceles","right")


def test_cylinder_does_not_acquire_fabricated_triangle_options():
    for width,height in ((.3,5),(5,.3),(2,2)):
        assert not any(c.target.startswith("triangle") for c in section_choices(make_solid("cylinder",width=width,height=height)))
