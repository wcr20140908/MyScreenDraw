# SPDX-License-Identifier: GPL-3.0-or-later
"""Real 6.5 entrypoints with isolated files, Qt offscreen and synthetic Office."""
import json
from pathlib import Path

import pytest
from PyQt6.QtCore import QEvent, QPointF, Qt
from PyQt6.QtGui import QInputDevice, QMouseEvent, QPointingDevice, QTabletEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from test_upgrade_settings import app, rig
from test_ppt_integration import host, info
from test_teaching_application_isolation import private_runtime, panel
from test_dual_whiteboard import point, stroke


def test_actual_more_menu_opens_tools_and_dual_work_cannot_change_normal_document(rig):
    owner,canvas=rig.fresh()
    owner.toggle_whiteboard()
    normal=canvas.document_signature()
    history=list(canvas.undo_stack)
    owner.tool_menu_buttons["open_geometry_lab"].click()
    assert owner.geometry_window.isVisible()
    assert owner.geometry_window in owner.floating_stack()
    owner.geometry_lab.set_solid("pyramid",5)
    assert owner.geometry_lab.viewport.solid.counts["faces"]==6
    owner.rail_dual.click()
    dual=owner.dual_board_window
    assert dual.isVisible() and dual in owner.floating_stack()
    stroke(dual.workspace,"left")
    stroke(dual.workspace,"right")
    QTest.keyClick(dual.workspace.canvases["right"],Qt.Key.Key_Z,Qt.KeyboardModifier.ControlModifier)
    assert dual.workspace.sides["left"].strokes and not dual.workspace.sides["right"].strokes
    assert canvas.document_signature()==normal and canvas.undo_stack==history
    expected=dual.workspace.document()
    owner.set_dual_board_enabled(False)
    assert not dual.isVisible() and dual.path.exists()
    owner.open_dual_board()
    assert dual.workspace.document()==expected
    owner.toggle_whiteboard()
    assert not dual.isVisible()


def test_background_hides_both_new_tools_settles_gesture_and_preserves_answers(rig):
    owner,canvas=rig.fresh()
    owner.open_geometry_lab()
    owner.open_dual_board()
    dual=owner.dual_board_window
    assert dual.workspace.begin_contact(1,point(dual.workspace,"left",100,100))
    dual.workspace.move_contact(1,point(dual.workspace,"left",500,300))
    assert dual.workspace.canvases["left"].all_segments
    owner.lifecycle.hide_to_background()
    assert not dual.isVisible() and not owner.geometry_window.isVisible()
    assert not dual.workspace.contacts
    assert len(dual.workspace.canvases["left"].undo_stack) == 1
    saved = json.loads(dual.path.read_text("utf-8"))
    assert saved["version"] == 2
    document = saved["sides"]["left"]["document"]
    assert document["pages"][document["current_page"]]["segments"]


def test_ppt_entering_hides_dual_board_without_mixing_any_document(host):
    controller,owner,canvas,worker=host
    owner.open_dual_board()
    normal=canvas.document_signature()
    dual=owner.dual_board_window
    stroke(dual.workspace,"left")
    answers=dual.workspace.document()
    worker.snapshot_ready.emit((info(),))
    assert controller.active and not dual.isVisible()
    assert not owner.open_dual_board()
    assert dual.workspace.document()==answers
    worker.snapshot_ready.emit(())
    assert canvas.document_signature()==normal
    owner.open_dual_board()
    assert dual.workspace.document()==answers


def test_material_persists_but_automation_remains_disabled_by_default(rig):
    owner,canvas=rig.fresh()
    owner.set_toolbar_material("mica")
    restored,_=rig.load()
    assert restored.toolbar_material=="mica"
    assert restored.collect_settings()["automation"]=={"enabled":False}
    assert restored.automation.server is None


@pytest.mark.parametrize("operation",["geometry_read","geometry_write","dual_read","dual_write","dual_image"])
def test_practice_tools_validate_external_paths_at_actual_io(private_runtime,panel,tmp_path,monkeypatch,operation):
    import geometry_lab
    import dual_whiteboard
    main,paths,context,_=private_runtime
    context.activate()
    external=tmp_path/"normal-user-file"
    sentinel=b'original-user-work'
    external.write_bytes(sentinel)
    panel.open_geometry_lab()
    panel.open_dual_board()
    assert panel.dual_board_window.path.is_relative_to(paths.runtime_root)
    chooser=lambda *args,**kwargs:(str(external),"")
    monkeypatch.setattr(geometry_lab.QFileDialog,"getOpenFileName",chooser)
    monkeypatch.setattr(geometry_lab.QFileDialog,"getSaveFileName",chooser)
    import builtins
    real_open=builtins.open
    def guard_open(path,*args,**kwargs):
        if isinstance(path,(str,Path)) and Path(path)==external:
            raise AssertionError("External file reached open before path validation")
        return real_open(path,*args,**kwargs)
    monkeypatch.setattr(builtins,"open",guard_open)
    lab,dual=panel.geometry_lab,panel.dual_board_window
    operations={"geometry_read":lab.open_exercise,"geometry_write":lab.save_exercise,
                "dual_read":dual.open_file,"dual_write":dual.save_as,"dual_image":dual.export}
    operations[operation]()
    assert external.read_bytes()==sentinel


def test_real_tablet_event_and_synthetic_mouse_do_not_duplicate_or_interrupt_other_ink(rig):
    owner, normal = rig.fresh()
    owner.open_dual_board()
    board = owner.dual_board_window.workspace
    left_canvas, right_canvas = (board.canvases[side] for side in ("left", "right"))
    for canvas in (left_canvas, right_canvas):
        canvas.smart_shapes_enabled = False
        canvas.speed_width_enabled = False
    device=QPointingDevice("synthetic pen",650,QInputDevice.DeviceType.Stylus,
                          QPointingDevice.PointerType.Pen,QInputDevice.Capability.Position|QInputDevice.Capability.Pressure,1,2)
    start,end=(QPointF(*board.to_model("left",point(board,"left",x,y)))
               for x,y in ((100,100),(500,300)))
    no=Qt.MouseButton.NoButton
    left=Qt.MouseButton.LeftButton
    right_start=QPointF(*board.to_model("right",point(board,"right",100,100)))
    QApplication.sendEvent(right_canvas,QMouseEvent(QEvent.Type.MouseButtonPress,right_start,right_start,
        left,left,Qt.KeyboardModifier.NoModifier))
    assert "mouse" in board.contacts and right_canvas.last_point is not None
    right_before=board.core.serialize_page(right_canvas.live_page())
    for kind,pos in ((QEvent.Type.TabletPress,start),(QEvent.Type.TabletMove,end),(QEvent.Type.TabletRelease,end)):
        event=QTabletEvent(kind,device,pos,pos,.7,0,0,0,0,0,Qt.KeyboardModifier.NoModifier,
                           no if kind==QEvent.Type.TabletMove else left,no if kind==QEvent.Type.TabletRelease else left)
        QApplication.sendEvent(left_canvas,event)
    assert len(board.sides["left"].strokes)==1
    assert len(board.sides["left"].undo)==1
    left_before=board.core.serialize_page(left_canvas.live_page())
    for kind in (QEvent.Type.MouseButtonPress,QEvent.Type.MouseMove,QEvent.Type.MouseButtonRelease):
        event=QMouseEvent(kind,end,no if kind==QEvent.Type.MouseMove else left,
                          no if kind==QEvent.Type.MouseButtonRelease else left,
                          Qt.KeyboardModifier.NoModifier,device)
        QApplication.sendEvent(left_canvas,event)
    assert "mouse" in board.contacts
    assert right_canvas.last_point is not None
    assert board.core.serialize_page(left_canvas.live_page())==left_before
    assert board.core.serialize_page(right_canvas.live_page())==right_before
    assert len(board.sides["left"].undo)==1
    right_end=QPointF(*board.to_model("right",point(board,"right",500,300)))
    for kind in (QEvent.Type.MouseMove,QEvent.Type.MouseButtonRelease):
        QApplication.sendEvent(right_canvas,QMouseEvent(kind,right_end,right_end,
            no if kind==QEvent.Type.MouseMove else left,
            no if kind==QEvent.Type.MouseButtonRelease else left,Qt.KeyboardModifier.NoModifier))
    assert not board.contacts and right_canvas.last_point is None
    assert len(board.sides["right"].strokes)==1 and len(board.sides["right"].undo)==1
    assert board.core.serialize_page(right_canvas.live_page())!=right_before
