# SPDX-License-Identifier: GPL-3.0-or-later
"""Deterministic touch frames, no native digitizer or mouse injection."""
import pytest
from PyQt6.QtCore import QEvent

import main
from test_palm_eraser_integration import AreaPoint, Touch, canvas, stroke


def frame(c, elapsed_ms, *points, area=True, kind=None):
    event = Touch(*points, area=area)
    if kind is not None:
        event.type = lambda: kind
    event.timestamp = lambda: 1000 + elapsed_ms
    event.accept = lambda: None
    c.test_time = 10. + elapsed_ms / 1000
    return c.event(event)


def patch(phase, x, sizes=((14, 17), (16, 20), (16, 16)), keys=(1, 2, 3)):
    return [AreaPoint(phase, x+dx, 100+dy, area=size, contact_id=key)
            for (dx, dy), size, key in zip(((-23, 6), (0, -7), (22, 3)), sizes, keys)]


@pytest.mark.parametrize('size', [(14, 56), (48, 18), (34, 38)])
def test_edge_sweep_recovers_the_part_before_confirmation(canvas, size):
    canvas.all_segments = [stroke('start', 80), stroke('end', 175), stroke('keep', 300)]
    before = main.page_signature(canvas.capture_page())
    assert frame(canvas, 0, AreaPoint('Pressed', 80, area=size))
    assert len(canvas.all_segments) == 3
    assert frame(canvas, 24, AreaPoint('Updated', 175, area=size))
    assert canvas.palm_eraser.active
    assert frame(canvas, 40, AreaPoint('Released', 175, area=None))
    assert [s['id'] for s in canvas.all_segments] == ['keep']
    assert len(canvas.undo_stack) == 1 and canvas.undo()
    assert main.page_signature(canvas.capture_page()) == before


@pytest.mark.parametrize('area', [True, False])
@pytest.mark.parametrize('multitouch', [True, False])
def test_split_palm_tracks_a_compact_synchronous_sweep(canvas, area, multitouch):
    canvas.smart_multitouch_enabled = multitouch
    assert frame(canvas, 0, *patch('Pressed', 100), area=area)
    assert frame(canvas, 16, *patch('Updated', 108), area=area)
    assert frame(canvas, 32, *patch('Updated', 124), area=area)
    assert canvas.palm_eraser.active and not canvas._pointer_slots
    assert frame(canvas, 48, *patch('Updated', 207), area=area)
    assert frame(canvas, 56, *patch('Released', 207), area=area)
    assert [s['id'] for s in canvas.all_segments] == ['right', 'far']
    assert len(canvas.undo_stack) == 1


@pytest.mark.parametrize('sizes', [(None, None, None), ((14, 17), None, (16, 16))])
def test_advertised_area_with_empty_qt_sizes_still_tracks_split_palm(canvas, sizes):
    canvas.smart_multitouch_enabled = True
    before = main.page_signature(canvas.capture_page())
    assert frame(canvas, 0, *patch('Pressed', 100, sizes=sizes))
    assert frame(canvas, 24, *patch('Updated', 115, sizes=sizes))
    assert canvas.palm_eraser.active and not canvas._pointer_slots
    assert frame(canvas, 40, *patch('Updated', 205, sizes=sizes))
    assert frame(canvas, 56, *patch('Released', 205, sizes=sizes))
    assert [s['id'] for s in canvas.all_segments] == ['right', 'far']
    assert len(canvas.undo_stack) == 1 and canvas.undo()
    assert main.page_signature(canvas.capture_page()) == before


@pytest.mark.parametrize('invalid', [(-1, 50), (0, 40), (float('nan'), 18), (15, 900)])
def test_malformed_axis_is_not_an_empty_qt_size(canvas, invalid):
    canvas.smart_multitouch_enabled = True
    sizes = ((14, 17), invalid, (16, 16))
    for t, phase in ((0, 'Pressed'), (24, 'Updated'), (48, 'Released')):
        assert frame(canvas, t, *patch(phase, 100 + t, sizes=sizes))
        assert not canvas.palm_eraser.active
    assert [s['id'] for s in canvas.all_segments[:4]] == ['left', 'middle', 'right', 'far']


def test_narrow_touch_can_expand_before_it_becomes_handwriting(canvas):
    canvas.pen_style = 'brush'
    assert frame(canvas, 0, AreaPoint('Pressed', 100, area=(9, 11)))
    assert frame(canvas, 8, AreaPoint('Updated', 103, area=(12, 16)))
    assert frame(canvas, 16, AreaPoint('Updated', 106, area=(20, 52)))
    assert frame(canvas, 40, AreaPoint('Updated', 122, area=(18, 57)))
    assert canvas.palm_eraser.active
    assert frame(canvas, 55, AreaPoint('Released', 122))
    assert not canvas._pointer_slots and len(canvas.undo_stack) == 1
    assert [s['id'] for s in canvas.all_segments] == ['middle', 'right', 'far']
    assert canvas.undo() and len(canvas.all_segments) == 4


def test_two_lobes_then_three_and_a_contact_replacement(canvas):
    def pair(state, x):
        return [AreaPoint(state, x, area=(17, 31)),
                AreaPoint(state, x+28, area=(14, 25), contact_id=2)]
    assert frame(canvas, 0, *pair('Pressed', 90))
    assert frame(canvas, 24, *pair('Updated', 105))
    assert canvas.palm_eraser.active
    assert frame(canvas, 40, *pair('Updated', 130), AreaPoint('Pressed', 172, area=(12, 16), contact_id=3))
    assert frame(canvas, 56, AreaPoint('Released', 130),
                 *patch('Updated', 200, keys=(2, 3)), AreaPoint('Pressed', 222, area=(14, 18), contact_id=4))
    assert frame(canvas, 64, *patch('Released', 200, keys=(2, 3, 4)))
    assert [s['id'] for s in canvas.all_segments] == ['right', 'far']
    assert len(canvas.undo_stack) == 1


def test_real_finger_keeps_ink_and_is_never_promoted_late(canvas):
    canvas.smart_multitouch_enabled = False
    assert frame(canvas, 0, AreaPoint('Pressed', 100, area=(10, 10)))
    assert frame(canvas, 25, AreaPoint('Updated', 148, area=(10, 10)))
    assert frame(canvas, 40, AreaPoint('Updated', 179, area=(85, 90)))
    assert frame(canvas, 120, AreaPoint('Updated', 210, area=(85, 90)))
    assert frame(canvas, 130, AreaPoint('Released', 220))
    assert not canvas.palm_eraser.active and not canvas._pointer_slots
    assert len(canvas.all_segments) > 4 and len(canvas.undo_stack) == 1
    assert canvas.undo() and len(canvas.all_segments) == 4


@pytest.mark.parametrize('area', [True, False])
def test_two_close_fingers_are_still_independent_writers(canvas, area):
    canvas.smart_multitouch_enabled = True
    for t, phase in ((0, 'Pressed'), (24, 'Updated'), (48, 'Updated'), (80, 'Released')):
        assert frame(canvas, t, AreaPoint(phase, 90+t, area=(13, 14)),
                     AreaPoint(phase, 120+t, area=(12, 14), contact_id=2), area=area)
    assert len(canvas.undo_stack) == 2
    assert canvas.undo() and canvas.undo() and len(canvas.all_segments) == 4


def test_stationary_or_diverging_small_points_do_not_erase(canvas):
    frame(canvas, 0, *patch('Pressed', 100), area=False)
    frame(canvas, 100, *patch('Stationary', 100), area=False)
    changed = patch('Updated', 100)
    changed[0] = AreaPoint('Updated', 39, area=None)
    frame(canvas, 130, *changed, area=False)
    frame(canvas, 170, *patch('Released', 100), area=False)
    assert [s['id'] for s in canvas.all_segments[:4]] == ['left', 'middle', 'right', 'far']


def test_two_moving_fingers_next_to_a_stationary_one_do_not_erase(canvas):
    frame(canvas, 0, *patch('Pressed', 100), area=False)
    moved = patch('Updated', 109)
    moved[0] = patch('Stationary', 100)[0]
    frame(canvas, 24, *moved, area=False)
    assert not canvas.palm_eraser.active
    assert [s['id'] for s in canvas.all_segments[:4]] == ['left', 'middle', 'right', 'far']


def test_fast_sweep_in_two_reports_still_erases(canvas):
    frame(canvas, 0, *patch('Pressed', 100))
    frame(canvas, 16, *patch('Updated', 162))
    frame(canvas, 24, *patch('Released', 162))
    assert [s['id'] for s in canvas.all_segments] == ['middle', 'right', 'far']
    assert len(canvas.undo_stack) == 1


def test_area_spike_in_established_touch_does_not_erase_when_time_is_missing(canvas):
    for phase, x, size in [('Pressed', 100, (10, 12)), ('Updated', 150, (11, 14)),
                           ('Updated', 200, (90, 90)), ('Released', 210, (90, 90))]:
        event = Touch(AreaPoint(phase, x, area=size))
        event.accept = lambda: None
        canvas.test_time += .008
        assert canvas.event(event)
    assert canvas.undo() and len(canvas.all_segments) == 4


def test_active_edge_tolerates_jitter_but_does_not_bridge_a_far_jump(canvas):
    for t, x, size in ((0, 100, (19, 54)), (24, 110, (18, 50)), (35, 112, (13, 37)),
                       (48, 120, (18, 52))):
        assert frame(canvas, t, AreaPoint('Pressed' if not t else 'Updated', x, area=size))
    assert canvas.palm_eraser.active
    assert frame(canvas, 64, AreaPoint('Updated', 900, area=(18, 52)))
    assert canvas.event(QEvent(QEvent.Type.TouchCancel))
    assert [s['id'] for s in canvas.all_segments] == ['middle', 'right', 'far']
    assert len(canvas.undo_stack) == 1


def test_cluster_does_not_end_on_one_thin_dropout_frame(canvas):
    assert frame(canvas, 0, *patch('Pressed', 100))
    assert frame(canvas, 25, *patch('Updated', 120))
    assert frame(canvas, 35, AreaPoint('Updated', 132, area=(13, 15), contact_id=2),
                 AreaPoint('Released', 100), AreaPoint('Released', 146, contact_id=3))
    assert frame(canvas, 48, AreaPoint('Updated', 168, area=(19, 51), contact_id=2))
    assert frame(canvas, 62, AreaPoint('Updated', 205, area=(18, 51), contact_id=2))
    assert frame(canvas, 70, AreaPoint('Released', 205, contact_id=2))
    assert [s['id'] for s in canvas.all_segments] == ['right', 'far']
    assert len(canvas.undo_stack) == 1


def test_unrelated_contacts_are_not_connected_on_full_id_rollover(canvas):
    assert frame(canvas, 0, *patch('Pressed', 100))
    assert frame(canvas, 25, *patch('Updated', 120))
    assert frame(canvas, 36, *patch('Released', 120), *patch('Pressed', 300, keys=(4, 5, 6)))
    assert frame(canvas, 72, *patch('Updated', 320, keys=(4, 5, 6)))
    assert frame(canvas, 90, *patch('Released', 320, keys=(4, 5, 6)))
    assert [s['id'] for s in canvas.all_segments] == ['middle', 'right', 'far']


@pytest.mark.parametrize('sensitivity,expected', [('low', False), ('medium', False), ('high', True)])
def test_sensitivity_changes_edge_shape_threshold_and_delay(canvas, sensitivity, expected):
    canvas.palm_eraser.configure({'enabled': True, 'sensitivity': sensitivity})
    frame(canvas, 0, AreaPoint('Pressed', 100, area=(11, 38)))
    frame(canvas, 12, AreaPoint('Updated', 120, area=(11, 38)))
    assert canvas.palm_eraser.active == expected
    frame(canvas, 22, AreaPoint('Released', 120))
    assert ('left' not in [s['id'] for s in canvas.all_segments]) == expected


def test_no_area_three_points_join_one_at_a_time_without_any_ghost_ink(canvas):
    canvas.smart_multitouch_enabled = True
    canvas.pen_style = 'brush'
    for i in range(1, 4):
        previous = patch('Updated', 100+i)[:i-1]
        assert frame(canvas, i*8, *previous, patch('Pressed', 100+i)[i-1], area=False)
    assert frame(canvas, 50, *patch('Updated', 120), area=False)
    assert frame(canvas, 60, *patch('Released', 120), area=False)
    assert [s['id'] for s in canvas.all_segments] == ['middle', 'right', 'far']
    assert not canvas._pointer_slots and len(canvas.undo_stack) == 1
    assert canvas.undo() and len(canvas.all_segments) == 4


def test_disabling_mid_finger_does_not_rearm_or_duplicate_ink(canvas):
    assert frame(canvas, 0, AreaPoint('Pressed', area=(12, 12)))
    canvas.palm_eraser.configure({'enabled': False})
    assert frame(canvas, 80, AreaPoint('Updated', 168))
    assert frame(canvas, 100, AreaPoint('Released', 178))
    assert not canvas._pointer_slots and len(canvas.undo_stack) == 1
    assert canvas.undo() and len(canvas.all_segments) == 4


@pytest.mark.parametrize('tool', ['ERASER', 'SELECT', 'TEXT', 'MARKER'])
def test_tool_change_drains_native_fingers_before_accepting_a_new_sequence(canvas, tool):
    canvas.smart_multitouch_enabled = True
    assert frame(canvas, 0, AreaPoint('Pressed', 100), area=False)
    assert frame(canvas, 16, AreaPoint('Updated', 120), area=False)
    assert canvas._pointer_slots and len(canvas.all_segments) > 4
    canvas.finish_active_ink()
    canvas.draw_state = tool
    before = main.page_signature(canvas.capture_page())
    assert not canvas._pointer_slots and len(canvas.undo_stack) == 1

    assert frame(canvas, 40, AreaPoint('Stationary', 120),
                 AreaPoint('Pressed', 300, contact_id=2), area=False, kind=QEvent.Type.TouchUpdate)
    assert frame(canvas, 56, AreaPoint('Stationary', 120),
                 AreaPoint('Updated', 320, contact_id=2), area=False)
    assert frame(canvas, 72, AreaPoint('Released', 120),
                 AreaPoint('Released', 340, contact_id=2), area=False)
    assert main.page_signature(canvas.capture_page()) == before
    assert not canvas._pointer_slots and not canvas.palm_eraser._fingers
    assert len(canvas.undo_stack) == 1
    assert canvas.undo() and len(canvas.all_segments) == 4
    assert canvas.redo() and main.page_signature(canvas.capture_page()) == before

    canvas.draw_state = 'PEN'
    assert frame(canvas, 88, AreaPoint('Pressed', 500), area=False)
    assert frame(canvas, 104, AreaPoint('Updated', 520), area=False)
    assert frame(canvas, 120, AreaPoint('Released', 540), area=False)
    assert len(canvas.undo_stack) == 2 and not canvas._pointer_slots


def test_fresh_touch_rearms_after_tool_change_without_an_old_touch_end(canvas):
    assert frame(canvas, 0, AreaPoint('Pressed', 100), area=False)
    canvas.finish_active_ink()
    assert len(canvas.undo_stack) == 1
    assert frame(canvas, 40, AreaPoint('Pressed', 500), area=False)
    assert frame(canvas, 56, AreaPoint('Updated', 520), area=False)
    assert frame(canvas, 72, AreaPoint('Released', 540), area=False)
    assert len(canvas.undo_stack) == 2 and not canvas._pointer_slots
    assert not canvas.palm_eraser._fingers


@pytest.mark.parametrize('disable', [False, True])
def test_cancelled_native_finger_sequence_cannot_fall_back_to_multitouch(canvas, disable):
    canvas.smart_multitouch_enabled = True
    assert frame(canvas, 0, AreaPoint('Pressed', 100), area=False)
    if disable:
        canvas.palm_eraser.configure({'enabled': False})
    assert canvas.event(QEvent(QEvent.Type.TouchCancel))
    before = main.page_signature(canvas.capture_page())
    assert frame(canvas, 40, AreaPoint('Updated', 140),
                 AreaPoint('Pressed', 300, contact_id=2), area=False, kind=QEvent.Type.TouchUpdate)
    assert frame(canvas, 56, AreaPoint('Released', 160),
                 AreaPoint('Released', 320, contact_id=2), area=False)
    assert main.page_signature(canvas.capture_page()) == before
    assert not canvas._pointer_slots and len(canvas.undo_stack) == 1


def test_page_snapshot_does_not_cancel_an_active_native_finger(canvas):
    canvas.whiteboard_mode = True
    assert frame(canvas, 0, AreaPoint('Pressed', 100), area=False)
    assert frame(canvas, 16, AreaPoint('Updated', 140), area=False)
    stroke_id = canvas.palm_eraser._fingers[1]
    canvas.save_current_page()
    assert frame(canvas, 32, AreaPoint('Updated', 200), area=False)
    assert frame(canvas, 48, AreaPoint('Released', 220), area=False)
    assert max(segment['line'].x2() for segment in canvas.all_segments
               if segment['id'] == stroke_id) >= 219
    assert len(canvas.undo_stack) == 1 and not canvas._pointer_slots


def test_pen_rest_does_not_spawn_touch_ink_or_an_erase(canvas):
    canvas.smart_multitouch_enabled = True
    canvas.palm_eraser.pen_event(QEvent.Type.TabletPress)
    assert frame(canvas, 0, *patch('Pressed', 100))
    assert frame(canvas, 32, *patch('Updated', 140))
    canvas.palm_eraser.pen_event(QEvent.Type.TabletRelease)
    assert frame(canvas, 48, *patch('Updated', 182))
    assert frame(canvas, 64, *patch('Released', 182))
    assert not canvas._pointer_slots and not canvas.undo_stack
    assert [s['id'] for s in canvas.all_segments] == ['left', 'middle', 'right', 'far']
    assert frame(canvas, 80, *patch('Pressed', 100))
    assert frame(canvas, 112, *patch('Updated', 120))
    assert frame(canvas, 128, *patch('Released', 120))
    assert len(canvas.undo_stack) == 1 and len(canvas.all_segments) == 3
