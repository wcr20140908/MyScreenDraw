# SPDX-License-Identifier: GPL-3.0-or-later
import copy
import math

import pytest
from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QEventPoint
from types import SimpleNamespace
from PyQt6.QtTest import QTest

from geometry3d import (Camera, CubeArrangement, KINDS, cross, cube_mesh, describe_section,
                        dot, make_solid, section_choices, section_limits, section_matches_target, section_polygon, section_target, sub)
from geometry_lab import GeometryLab


@pytest.mark.parametrize("kind", ["prism", "pyramid"])
@pytest.mark.parametrize("sides", range(3,13))
def test_prisms_and_pyramids_have_closed_mesh_and_euler_counts(kind,sides):
    solid = make_solid(kind,sides)
    counts = solid.counts
    assert counts["vertices"]-counts["edges"]+counts["faces"] == 2
    assert counts["vertices"] == (2*sides if kind=="prism" else sides+1)
    occurrences = {}
    for face in solid.faces:
        for a,b in zip(face,face[1:]+face[:1]):
            edge = tuple(sorted((a,b)))
            occurrences[edge] = occurrences.get(edge,0)+1
    assert set(occurrences.values()) == {2}


@pytest.mark.parametrize("kind,vertices,faces,circles", [("cylinder",0,3,2),("cone",1,2,1)])
def test_curved_solids_do_not_count_mesh_tessellation_as_edges(kind,vertices,faces,circles):
    solid = make_solid(kind)
    assert solid.counts == dict(vertices=vertices,edges=0,faces=faces,curved_edges=circles,
                                plane_faces=faces-1,curved_faces=1)
    assert len(set(solid.face_groups)) == faces
    assert not solid.edges


@pytest.mark.parametrize("kind", ["prism","pyramid","cylinder","cone"])
@pytest.mark.parametrize("section,normal", [("horizontal",(0,0,1)),("vertical",(1,0,0)),("oblique",(.6,0,1))])
def test_sections_lie_in_plane_and_are_convex(kind,section,normal):
    polygon = section_polygon(make_solid(kind),section)
    assert len(polygon)>=3
    assert all(abs(dot(v,normal))<1e-8 for v in polygon)
    signs = [dot(cross(sub(polygon[(i+1)%len(polygon)],a),sub(polygon[(i+2)%len(polygon)],polygon[(i+1)%len(polygon)])),normal)
             for i,a in enumerate(polygon)]
    assert all(s>=-1e-8 for s in signs) or all(s<=1e-8 for s in signs)


def test_common_sections_are_mathematically_right():
    assert len(section_polygon(make_solid("prism",3),"horizontal"))==3
    assert len(section_polygon(make_solid("cylinder"),"vertical"))==4
    assert len(section_polygon(make_solid("cone"),"vertical"))==3
    for kind,radius in (("cylinder",1),("cone",.5)):
        assert all(math.hypot(x,y)==pytest.approx(radius) for x,y,z in section_polygon(make_solid(kind),"horizontal"))
    assert not section_polygon(make_solid(),"horizontal",4)


def test_camera_rotates_3d_not_just_the_flat_picture():
    camera=Camera(yaw=0,elevation=0)
    a=camera.project((1,0,0))
    camera.rotate(150,0)
    b=camera.project((1,0,0))
    assert a[0]==1 and abs(b[0])<1e-8 and b[2]==pytest.approx(-1)
    camera.zoom(10)
    assert camera.scale==4


def test_cube_three_views_hide_occluded_blocks_but_keep_total():
    cubes=CubeArrangement([(0,0,0),(0,0,1),(1,0,0),(1,1,0),(1,1,1),(1,1,2)])
    assert len(cubes.cells)==6
    assert cubes.projection("front")=={(0,0),(0,1),(1,0),(1,1),(1,2)}
    assert cubes.projection("side")=={(0,0),(0,1),(1,0),(1,1),(1,2)}
    assert cubes.projection("top")=={(0,0),(1,0),(1,1)}
    assert cubes.column_heights()[1,1]==3


def test_cube_support_and_shared_faces():
    cubes=CubeArrangement()
    assert not cubes.toggle(0,0,1)
    assert cubes.toggle(0,0,0) and cubes.toggle(0,0,1)
    assert not cubes.toggle(0,0,0)
    assert len(cube_mesh(cubes).faces)==10
    assert cubes.toggle(0,0,1) and cubes.toggle(0,0,0)


@pytest.mark.parametrize("count",[0,1,6,36,37,101,216])
def test_generated_count_and_exercise_roundtrip(count):
    cubes=CubeArrangement()
    cubes.generate(count)
    assert len(cubes.cells)==count
    assert CubeArrangement.from_dict(cubes.to_dict()).cells==cubes.cells


def test_cube_generation_has_no_preset_examples():
    from feature_650_copy import COPY
    from PyQt6.QtWidgets import QComboBox
    lab=GeometryLab()
    expected=CubeArrangement()
    expected.generate(10)
    assert lab.cubes.cells==expected.cells
    assert not hasattr(CubeArrangement,"example") and not hasattr(lab,"apply_cube_example")
    assert not hasattr(lab,"example_combo")
    assert not any(key.startswith("geometry_example") or key=="geometry_apply_example" for key in COPY)
    assert not any(combo.findData("stairs")>=0 for combo in lab.findChildren(QComboBox))


def test_generating_selected_cube_count_hides_answers_and_can_be_undone():
    lab=GeometryLab()
    lab.tabs.setCurrentIndex(1)
    before=lab.cubes.to_dict()
    lab.show_count.setChecked(True)
    lab.show_views.setChecked(True)
    lab.cube_count.setValue(7)
    lab.generate_cubes()
    assert len(lab.cubes.cells)==7 and not lab.show_count.isChecked() and not lab.show_views.isChecked()
    lab.undo_cubes()
    assert lab.cubes.to_dict()==before


@pytest.mark.parametrize("view,yaw,elevation,expected",[
    ("front",0,0,(1,3,-2)),("side",-90,0,(2,3,1)),("top",0,90,(1,2,3)),
])
@pytest.mark.parametrize("entry",["button","preview"])
def test_cube_view_controls_change_main_3d_camera_to_exact_projection(view,yaw,elevation,expected,entry):
    lab=GeometryLab()
    lab.tabs.setCurrentIndex(1)
    lab.show_views.setChecked(True)
    lab.viewport.camera.pan_x=2
    target=lab.view_buttons[view] if entry=="button" else lab.projections[view]
    QTest.mouseClick(target,Qt.MouseButton.LeftButton,pos=target.rect().center())
    camera=lab.viewport.camera
    assert (camera.yaw,camera.elevation)==(yaw,elevation)
    assert camera.project((1,2,3))==pytest.approx(expected)
    assert (camera.pan_x,camera.pan_y)==(0,0)
    lab.viewport._move(QPointF(20,10))
    assert (camera.yaw,camera.elevation)!=(yaw,elevation)


@pytest.mark.parametrize("kind,section,shape,sides",[
    ("prism","horizontal","square",4),("prism","vertical","square",4),
    ("prism","oblique","rectangle",4),("pyramid","horizontal","square",4),
    ("pyramid","vertical","triangle",3),("pyramid","oblique","trapezoid",4),
    ("cylinder","horizontal","circle",0),("cylinder","vertical","square",4),
    ("cylinder","oblique","ellipse",0),("cone","horizontal","circle",0),
    ("cone","vertical","triangle",3),("cone","oblique","ellipse",0),
])
def test_section_names_match_actual_finite_intersections(kind,section,shape,sides):
    result=describe_section(make_solid(kind),section)
    assert (result.shape,result.sides)==(shape,sides)
    # The flat view preserves every edge length, rather than flattening the
    # camera projection and misrepresenting a slanted rectangle as a trapezoid.
    for i,point in enumerate(result.points):
        following=(i+1)%len(result.points)
        assert math.dist(result.flat[i],result.flat[following])==pytest.approx(math.dist(point,result.points[following]))


@pytest.mark.parametrize("kind",["prism","pyramid"])
@pytest.mark.parametrize("sides",[3,5,6,8,12])
def test_polygon_sections_report_real_side_count(kind,sides):
    result=describe_section(make_solid(kind,sides),"horizontal")
    assert result.sides==sides
    assert result.shape==("triangle" if sides==3 else "polygon")


def test_rectangles_are_distinguished_from_squares_by_actual_dimensions():
    assert describe_section(make_solid("prism",width=3),"horizontal").shape=="rectangle"
    assert describe_section(make_solid("cylinder",height=3),"vertical").shape=="rectangle"


@pytest.mark.parametrize("kind",["cylinder","cone"])
def test_oblique_sections_clipped_by_bottom_are_not_labelled_ellipses(kind):
    result=describe_section(make_solid(kind),"oblique",-.8)
    assert result.shape=="curved_region" and result.curve=="ellipse" and result.straight_edges==1
    assert any(abs(point[2]+1)<1e-9 for point in result.points)
    at_bottom=describe_section(make_solid(kind),"horizontal",-1)
    assert at_bottom.shape=="circle" and at_bottom.sides==0


@pytest.mark.parametrize("height,curve",[(.6,"parabola"),(.3,"hyperbola"),(2,"ellipse")])
def test_cone_curve_type_follows_height_and_cut_not_just_oblique_name(height,curve):
    result=describe_section(make_solid("cone",width=2,height=height),"oblique")
    assert result.curve==curve
    if curve!="ellipse":
        assert result.shape=="curved_region" and result.straight_edges==1


def test_off_axis_vertical_cone_cut_is_curved_but_apex_cut_is_triangle():
    solid=make_solid("cone")
    assert describe_section(solid,"vertical").shape=="triangle"
    result=describe_section(solid,"vertical",.3)
    assert result.shape=="curved_region" and result.curve=="hyperbola"
    assert result.straight_edges==1


@pytest.mark.parametrize("kind",KINDS)
def test_shape_selection_uses_a_real_plane_and_keeps_matching_true_shape_view(kind):
    from i18n import tr
    from PyQt6.QtWidgets import QSlider
    lab=GeometryLab()
    lab.set_solid(kind)
    expected="circle" if kind in ("cone","cylinder") else "square"
    lab.set_section(expected)
    result=lab.section_preview.flat_view.result
    choice=lab.viewport.section_choice
    assert result is choice.result
    assert all(dot(choice.normal,point)==pytest.approx(choice.offset) for point in result.points)
    assert lab.summary()["section"]==expected
    assert lab.findChildren(QSlider) == [lab.section_slider]
    assert lab.section_slider.isEnabled()
    assert all(lab.section_combo.findData(old)<0 for old in ("horizontal","vertical","oblique"))
    assert result.shape==expected
    assert tr("geometry_section_shape_"+expected) in lab.section_preview.shape_label.text()
    before=result
    lab.viewport._move(QPointF(40,40))
    assert lab.section_preview.flat_view.result==before
    lab.tabs.setCurrentIndex(1)
    assert lab.section_preview.isHidden()


@pytest.mark.parametrize("kind",["prism","pyramid"])
@pytest.mark.parametrize("sides",range(3,13))
@pytest.mark.parametrize("dimensions",[(2,2,2),(.3,4.1,5),(5,.3,.4)])
def test_every_offered_polygon_has_a_plane_witness_on_the_exact_solid(kind,sides,dimensions):
    solid=make_solid(kind,sides,*dimensions)
    choices=section_choices(solid)
    assert choices and len({choice.target for choice in choices})==len(choices)
    assert section_choices(solid) is choices
    for choice in choices:
        result=choice.result
        assert section_matches_target(describe_section(solid,choice.normal,choice.offset), choice.target)
        assert result.sides==len(result.points)>=3
        assert all(dot(choice.normal,point)==pytest.approx(choice.offset,abs=1e-8) for point in result.points)
        # All section vertices lie inside every solid halfspace, and on at
        # least one real face; this rejects unrelated but correctly named art.
        for point in result.points:
            distances=[]
            for face in solid.faces:
                a,b,c=(solid.vertices[i] for i in face[:3])
                normal=cross(sub(b,a),sub(c,a))
                distances.append(dot(normal,sub(point,a)))
            assert max(distances)<1e-7
            assert any(abs(distance)<1e-7 for distance in distances)
        for i,point in enumerate(result.points):
            following=(i+1)%len(result.points)
            assert math.dist(result.flat[i],result.flat[following])==pytest.approx(math.dist(point,result.points[following]))
        vectors=[sub(b,a) for a,b in zip(result.points,result.points[1:]+result.points[:1])]
        lengths=[math.sqrt(dot(v,v)) for v in vectors]
        if choice.target in ("rectangle","square"):
            assert len(vectors)==4
            assert all(abs(dot(vectors[i-1],v))<1e-6*lengths[i-1]*lengths[i] for i,v in enumerate(vectors))
        if choice.target in ("square","rhombus"):
            assert all(length==pytest.approx(lengths[0],rel=1e-6) for length in lengths)
        if choice.target.startswith("polygon_"):
            assert len(vectors)==int(choice.target.split("_")[1])


def test_box_shape_menu_includes_real_triangle_square_rectangle_trapezoid_pentagon_hexagon():
    choices={c.target:c for c in section_choices(make_solid())}
    assert {"triangle","square","rectangle","trapezoid","polygon_5","polygon_6"}<=choices.keys()
    hexagon=choices["polygon_6"].result.points
    lengths=[math.dist(a,b) for a,b in zip(hexagon,hexagon[1:]+hexagon[:1])]
    assert min(lengths)/max(lengths)==pytest.approx(1)
    for dimensions in ((.3,1,5),(4,.3,2),(3,4,.3)):
        assert "square" in {c.target for c in section_choices(make_solid("prism",4,*dimensions))}
    assert "polygon_14" in {c.target for c in section_choices(make_solid("prism",12))}


@pytest.mark.parametrize("kind",["cylinder","cone"])
@pytest.mark.parametrize("width,height",[(.3,5),(5,.3),(2,2),(3,1.4)])
def test_curved_shape_choices_obey_analytic_surface_and_do_not_mislabel_clipped_ellipses(kind,width,height):
    solid=make_solid(kind,width=width,height=height)
    choices={c.target:c for c in section_choices(solid)}
    assert {"circle","ellipse","curved_region"}<=choices.keys()
    assert ("square" in choices)==(kind=="cylinder" and height<=width)
    for choice in choices.values():
        result=choice.result
        for x,y,z in result.points:
            assert dot(choice.normal,(x,y,z))==pytest.approx(choice.offset,abs=1e-8)
            expected_radius=width/2 if kind=="cylinder" else width/2*(height/2-z)/height
            assert math.hypot(x,y)==pytest.approx(expected_radius,abs=1e-8)
            assert -height/2-1e-8<=z<=height/2+1e-8
        if choice.target=="ellipse":
            assert result.straight_edges==0 and result.sides==0
            assert min(p[2] for p in result.points)>-height/2+1e-6
            assert max(p[2] for p in result.points)<height/2-1e-6
        if choice.target=="curved_region":
            assert result.straight_edges>0 and result.sides==0


def test_target_unavailable_after_dimension_change_clears_cut_and_rejects_it_without_side_effects():
    lab=GeometryLab()
    lab.set_solid("cylinder")
    lab.set_section("square")
    lab.dimensions["height"].setValue(3)
    assert lab.section_combo.findData("square")<0
    assert lab.summary()["section"]=="none" and lab.viewport.section_choice is None
    assert lab.section_preview.isHidden()
    before=lab.summary()
    with pytest.raises(ValueError):
        lab.set_section("square")
    assert lab.summary()==before
    lab.set_section("rectangle")
    assert lab.section_preview.flat_view.result.shape=="rectangle"


def test_cone_ellipse_choice_has_a_visible_axis_difference_without_cap_clipping():
    ellipse=next(c.result for c in section_choices(make_solid("cone")) if c.target=="ellipse")
    xs,ys=zip(*ellipse.flat)
    spans=(max(xs)-min(xs),max(ys)-min(ys))
    assert max(spans)/min(spans)>1.5
    assert min(p[2] for p in ellipse.points)>-1 and max(p[2] for p in ellipse.points)<1


@pytest.mark.parametrize("dimensions",[(2,2,2),(.3,4.1,5),(5,.3,.4)])
def test_triangular_pyramid_supports_opposite_edge_rectangle_and_square_sections(dimensions):
    choices={choice.target:choice.result for choice in section_choices(make_solid("pyramid",3,*dimensions))}
    assert {"rectangle","square"}<=choices.keys()
    square=choices["square"].points
    edges=[sub(b,a) for a,b in zip(square,square[1:]+square[:1])]
    assert len(edges)==4
    assert all(dot(edge,edge)==pytest.approx(dot(edges[0],edges[0])) for edge in edges)
    assert all(abs(dot(edge,edges[i-1]))<1e-8 for i,edge in enumerate(edges))


def test_arbitrary_y_normal_and_invalid_plane_normals_are_handled():
    assert describe_section(make_solid(),(0,1,0)).shape=="square"
    for normal in ((0,0,0),(float("nan"),0,1),(0,1),"triangle"):
        with pytest.raises(ValueError):
            section_polygon(make_solid(),normal)


def test_small_curved_cap_never_becomes_a_tessellation_triangle():
    solid=make_solid("cylinder")
    low,high=section_limits(solid,"oblique")
    result=describe_section(solid,"oblique",high-.0001)
    assert result.shape=="curved_region" and result.sides==0


def test_matching_section_letters_include_the_clipped_straight_boundary():
    from geometry_lab import _section_markers
    result=describe_section(make_solid("cone"),"oblique",-.8)
    endpoints={i for i,point in enumerate(result.points) if abs(point[2]+1)<1e-9}
    assert len(endpoints)==2
    assert endpoints.issubset(_section_markers(result))


@pytest.mark.parametrize("kind",KINDS)
def test_section_results_have_complete_copy_at_all_cut_positions(kind):
    from feature_650_copy import COPY
    from geometry_lab import SectionPreview
    solid=make_solid(kind)
    preview=SectionPreview()
    for cut in ("horizontal","vertical","oblique"):
        low,high=section_limits(solid,cut)
        for factor in (-1,-.99,-.6,-.2,0,.2,.6,.99,1):
            result=describe_section(solid,cut,factor*(high if factor>=0 else -low))
            preview.set_section(result)
            assert "geometry_section_" not in preview.shape_label.text()+preview.features_label.text()
            assert all(math.isfinite(value) for point in result.flat for value in point)
    import i18n
    for key, values in COPY.items():
        if key.startswith("geometry_"):
            assert len(values) == len(i18n._LANGS) and all(values)
            assert all(i18n.TEXT[lang][key] for lang in ("zh", "zh_TW", "en"))


@pytest.mark.parametrize("bad",[None,{}, {"cells":[[1,2,1]]},{"cells":[[True,0,0]]},{"cells":[[6,0,0]]}])
def test_malformed_cube_payload_rejected(bad):
    with pytest.raises(ValueError):
        CubeArrangement.from_dict(bad)


def test_lab_controls_render_rotate_pick_and_restore_saved_answer_visibility():
    lab=GeometryLab()
    lab.resize(1000,680)
    lab.show()
    QTest.qWait(10)
    lab.set_solid("prism",4)
    lab.set_highlight("vertices")
    first=lab.viewport.projected()[0][0]
    assert lab.viewport.pick(first) in lab.viewport.solid.teaching_vertices
    yaw=lab.viewport.camera.yaw
    QTest.mousePress(lab.viewport,Qt.MouseButton.LeftButton,pos=QPoint(100,100))
    QTest.mouseMove(lab.viewport,QPoint(150,130))
    QTest.mouseRelease(lab.viewport,Qt.MouseButton.LeftButton,pos=QPoint(150,130))
    assert lab.viewport.camera.yaw!=yaw
    for kind in ("prism","pyramid","cylinder","cone"):
        lab.set_solid(kind)
        for section in [lab.section_combo.itemData(i) for i in range(1,lab.section_combo.count())]:
            lab.set_section(section)
            assert not lab.viewport.grab().isNull()
    lab.tabs.setCurrentIndex(1)
    lab.show_views.setChecked(True)
    lab.show_count.setChecked(True)
    saved=lab.exercise()
    lab.empty_cubes()
    assert not lab.cubes.cells
    lab.undo_cubes()
    assert len(lab.cubes.cells)==10
    lab.load_exercise(saved)
    assert lab.show_count.isChecked() and lab.show_views.isChecked()
    before=lab.exercise()
    corrupted=copy.deepcopy(before)
    corrupted["cubes"]={"cells":[[0,0,4]]}
    with pytest.raises(ValueError):
        lab.load_exercise(corrupted)
    assert lab.exercise()==before


class Touch:
    def __init__(self,kind,points):
        self.kind,self.values=kind,points
    def type(self): return self.kind
    def points(self):
        return [SimpleNamespace(id=lambda i=i:i,position=lambda p=p:p,state=lambda s=s:s)
                for i,p,s in self.values]
    def accept(self): pass


def tap(widget):
    point=QPointF(widget.rect().center())
    widget.event(Touch(QEvent.Type.TouchBegin,[(1,point,QEventPoint.State.Pressed)]))
    widget.event(Touch(QEvent.Type.TouchEnd,[(1,point,QEventPoint.State.Released)]))


def test_upper_layer_cells_show_immediate_support_and_touch_adds_once():
    from i18n import tr
    lab=GeometryLab()
    lab.tabs.setCurrentIndex(1)
    lab.empty_cubes()
    lab.toggle_cube(0,0)
    lab.layer_spin.setValue(2)
    supported,empty=lab.cell_buttons[0,0],lab.cell_buttons[1,0]
    assert supported.property("supportBelow") and not supported.isChecked()
    assert not empty.property("supportBelow") and not empty.isChecked()
    assert supported.styleSheet()!=empty.styleSheet()
    assert tr("geometry_cube_cell_supported") in supported.accessibleName()
    tap(supported)
    assert supported.isChecked() and len(lab.cubes.cells)==2
    assert tr("geometry_cube_cell_occupied") in supported.accessibleName()
    lab.layer_spin.setValue(3)
    assert supported.property("supportBelow") and not supported.isChecked()
    lab.layer_spin.setValue(4)
    assert not supported.property("supportBelow")


@pytest.mark.parametrize("view",["front","side","top"])
def test_touching_projection_preview_switches_main_model_view(view):
    lab=GeometryLab()
    lab.tabs.setCurrentIndex(1)
    tap(lab.projections[view])
    expected=Camera()
    expected.set_view(view)
    assert lab.viewport.camera==expected


def test_cube_cell_drag_does_not_accidentally_toggle_a_cube():
    lab=GeometryLab()
    lab.tabs.setCurrentIndex(1)
    button=lab.cell_buttons[0,0]
    before=lab.cubes.to_dict()
    point=QPointF(button.rect().center())
    button.event(Touch(QEvent.Type.TouchBegin,[(1,point,QEventPoint.State.Pressed)]))
    button.event(Touch(QEvent.Type.TouchUpdate,[(1,point+QPointF(20,0),QEventPoint.State.Updated)]))
    button.event(Touch(QEvent.Type.TouchEnd,[(1,point,QEventPoint.State.Released)]))
    assert lab.cubes.to_dict()==before


def test_touch_can_select_cones_only_vertex_using_teaching_number():
    from i18n import tr,trf
    lab=GeometryLab()
    lab.set_solid("cone")
    lab.set_highlight("vertices")
    viewport=lab.viewport
    tip=viewport.solid.teaching_vertices[0]
    pos=viewport.projected()[tip][0]
    viewport.event(Touch(QEvent.Type.TouchBegin,[(1,pos,QEventPoint.State.Pressed)]))
    viewport.event(Touch(QEvent.Type.TouchEnd,[(1,pos,QEventPoint.State.Released)]))
    assert viewport.selected==tip
    assert lab.selection_label.text()==trf("geometry_selected",part=tr("geometry_vertices"),number=1)


@pytest.mark.parametrize("gesture",["drag","two_fingers","cancel"])
def test_touch_manipulation_does_not_select_parts(gesture):
    lab=GeometryLab()
    lab.set_highlight("vertices")
    view=lab.viewport
    pos=view.projected()[0][0]
    view.event(Touch(QEvent.Type.TouchBegin,[(1,pos,QEventPoint.State.Pressed)]))
    if gesture=="drag":
        view.event(Touch(QEvent.Type.TouchUpdate,[(1,pos+QPointF(20,0),QEventPoint.State.Updated)]))
    elif gesture=="two_fingers":
        view.event(Touch(QEvent.Type.TouchUpdate,[(1,pos,QEventPoint.State.Stationary),(2,pos+QPointF(20,20),QEventPoint.State.Pressed)]))
    else:
        view.event(QEvent(QEvent.Type.TouchCancel))
    view.event(Touch(QEvent.Type.TouchEnd,[(1,pos,QEventPoint.State.Released)]))
    assert view.selected is None


@pytest.mark.parametrize("kind",["cone","cylinder"])
def test_circular_boundaries_can_be_selected_without_fabricating_straight_edges(kind):
    from i18n import tr,trf
    lab=GeometryLab()
    lab.set_solid(kind)
    lab.set_highlight("edges")
    view=lab.viewport
    pos=view.projected()[view.solid.boundaries[0][0]][0]
    view._select_at(pos)
    assert view.selected==0
    assert view.solid.counts["edges"]==0
    assert lab.selection_label.text()==trf("geometry_selected",part=tr("geometry_circular_boundary"),number=1)
