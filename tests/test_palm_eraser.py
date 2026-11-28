# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic contact frames: pure logic, not Qt or real-device acceptance."""
import importlib
import importlib.util
import math
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def api():
    assert importlib.util.find_spec("palm_eraser") is not None, "palm_eraser module is not implemented"
    return importlib.import_module("palm_eraser")


def controller(**settings):
    return api().PalmEraser(api().PalmEraserConfig(enabled=True, **settings))


def contact(key=7, phase="pressed", size=(80.0, 60.0), pos=(12.5, 25.75)):
    return api().TouchContact(key, phase, pos, size)


def frame(eraser, contacts, timestamp=0.0, **overrides):
    args = dict(drawing_allowed=True, roaming=False, pen_active=False,
                writing_active=False, zoom=1.0, timestamp=timestamp)
    args.update(overrides)
    return eraser.update(contacts, **args)


def begin(eraser, **overrides):
    first = frame(eraser, [contact()], 0.0, **overrides)
    assert first.action == "candidate"
    return frame(eraser, [contact(phase="stationary")], 0.08, **overrides)


def assert_no_erase(decision):
    assert decision.action not in ("begin", "move")
    assert decision.position is None
    assert decision.radius_document is None


def test_default_disabled_never_consumes_or_erases_large_contact():
    eraser = api().PalmEraser()
    for t, phase in [(0.0, "pressed"), (0.08, "updated"), (0.2, "released")]:
        result = frame(eraser, [contact(phase=phase)], t)
        assert result.action == "none"
        assert not result.consume_touch
        assert_no_erase(result)


def test_single_large_contact_requires_two_frames_and_eighty_ms():
    eraser = controller()
    result = frame(eraser, [contact()], 10.0)
    assert result.action == "candidate"
    assert result.contact_id == 7
    assert result.consume_touch
    assert_no_erase(result)
    result = frame(eraser, [contact(phase="updated")], 10.079)
    assert result.action == "candidate"
    assert_no_erase(result)
    result = frame(eraser, [contact(phase="stationary")], 10.08)
    assert result.action == "begin"
    assert result.position == (12.5, 25.75)
    assert result.radius_document == 40.0
    assert result.consume_touch


def test_two_frames_at_exact_threshold_work_from_nonzero_time():
    eraser = controller()
    frame(eraser, [contact()], 0.1)
    assert frame(eraser, [contact(phase="updated")], 0.18).action == "begin"


def test_stationary_active_frame_does_not_emit_repeated_erasure():
    eraser = controller()
    assert begin(eraser).action == "begin"
    result = frame(eraser, [contact(phase="stationary")], 0.2)
    assert result.action == "none"
    assert result.consume_touch
    assert_no_erase(result)


def test_active_update_emits_only_current_view_position():
    eraser = controller()
    begin(eraser)
    result = frame(eraser, [contact(phase="updated", pos=(-2.25, 30.5))], 0.2)
    assert result.action == "move"
    assert result.contact_id == 7
    assert result.position == (-2.25, 30.5)
    assert result.radius_document == 40.0


@pytest.mark.parametrize("size", [(80, 60), (60, 80), (80, 80), (160, 60)])
def test_ellipse_axes_are_order_independent_and_accept_inclusive_threshold(size):
    eraser = controller()
    assert frame(eraser, [contact(size=size)]).action == "candidate"
    assert frame(eraser, [contact(phase="updated", size=size)], 0.08).action == "begin"


@pytest.mark.parametrize("size", [None, (0, 80), (-1, 80), (80, 59.99), (79.99, 60),
                                  (30, 30), (200, 8), (513, 60), (60, 513),
                                  (math.nan, 80), (80, math.inf), (80, -math.inf),
                                  (True, 80), ("80", 60), (), (80,), (80, 60, 50)])
def test_missing_small_or_invalid_area_cannot_escalate_mid_contact(size):
    eraser = controller()
    result = frame(eraser, [contact(size=size)])
    assert result.action == "none"
    assert not result.consume_touch
    assert_no_erase(result)
    assert_no_erase(frame(eraser, [contact(phase="updated")], 0.1))
    assert_no_erase(frame(eraser, [contact(phase="stationary")], 0.3))
    frame(eraser, [contact(phase="released")], 0.4)
    assert frame(eraser, [contact()], 0.5).action == "candidate"


@pytest.mark.parametrize("gate,value", [("drawing_allowed", False), ("drawing_allowed", None),
                                       ("drawing_allowed", 1), ("roaming", True), ("roaming", None),
                                       ("pen_active", True), ("pen_active", None),
                                       ("writing_active", True), ("writing_active", None)])
def test_unsafe_or_unknown_gate_blocks_entire_contact_sequence(gate, value):
    eraser = controller()
    result = frame(eraser, [contact()], **{gate: value})
    assert_no_erase(result)
    assert not result.consume_touch
    assert_no_erase(frame(eraser, [contact(phase="updated")], 0.1))
    assert_no_erase(frame(eraser, [contact(phase="updated")], 0.2))
    frame(eraser, [], 0.3)
    assert frame(eraser, [contact()], 0.4).action == "candidate"


def test_omitting_pen_activity_is_not_assumed_safe():
    eraser = controller()
    result = eraser.update([contact()], timestamp=0.0, drawing_allowed=True,
                           roaming=False, writing_active=False)
    assert_no_erase(result)
    assert not result.consume_touch


@pytest.mark.parametrize("gate", ["pen_active", "writing_active", "roaming", "drawing_allowed"])
def test_conflict_ends_active_session_and_does_not_resume_when_conflict_leaves(gate):
    eraser = controller()
    begin(eraser)
    unsafe = False if gate == "drawing_allowed" else True
    result = frame(eraser, [contact(phase="updated")], 0.1, **{gate: unsafe})
    assert result.action == "end"
    assert result.contact_id == 7
    assert result.consume_touch
    assert_no_erase(result)
    assert_no_erase(frame(eraser, [contact(phase="updated")], 0.2))


def test_two_fingers_never_start_and_remaining_finger_cannot_upgrade():
    eraser = controller()
    result = frame(eraser, [contact(), contact(11, size=(100, 100))])
    assert result.action == "none"
    assert not result.consume_touch
    assert_no_erase(frame(eraser, [contact(phase="updated")], 0.1))
    assert_no_erase(frame(eraser, [contact(phase="updated")], 0.2))


def test_second_contact_stops_active_eraser_and_drain_does_not_erase():
    eraser = controller()
    begin(eraser)
    result = frame(eraser, [contact(phase="updated"), contact(11)], 0.1)
    assert result.action == "end"
    assert result.consume_touch
    assert_no_erase(result)
    result = frame(eraser, [contact(phase="updated")], 0.2)
    assert result.action == "none"
    assert result.consume_touch
    frame(eraser, [contact(phase="released")], 0.3)
    assert frame(eraser, [contact()], 0.4).action == "candidate"


@pytest.mark.parametrize("size", [None, (40, 40), (math.nan, 80), (80, 513)])
def test_losing_reliable_area_stops_active_erase_immediately(size):
    eraser = controller()
    begin(eraser)
    result = frame(eraser, [contact(phase="updated", size=size)], 0.1)
    assert result.action == "end"
    assert_no_erase(result)
    assert_no_erase(frame(eraser, [contact(phase="updated")], 0.2))


def test_candidate_losing_area_does_not_fall_back_to_synthetic_mouse():
    eraser = controller()
    frame(eraser, [contact()])
    result = frame(eraser, [contact(phase="updated", size=None)], 0.08)
    assert result.action == "none"
    assert result.consume_touch
    assert_no_erase(result)


@pytest.mark.parametrize("zoom,radius", [(0.5, 80), (1.0, 40), (2.0, 20), (4.0, 10)])
def test_radius_uses_logical_pixels_divided_by_document_zoom(zoom, radius):
    eraser = controller()
    result = begin(eraser, zoom=zoom)
    assert result.radius_document == radius
    assert result.position == (12.5, 25.75)


def test_radius_is_capped_without_discarding_valid_large_contact():
    eraser = controller()
    frame(eraser, [contact(size=(512, 100))], zoom=2)
    result = frame(eraser, [contact(phase="updated", size=(512, 100))], 0.08, zoom=2)
    assert result.action == "begin"
    assert result.radius_document == 40.0


@pytest.mark.parametrize("zoom", [0, -1, math.nan, math.inf, True, "1"])
def test_invalid_zoom_does_not_begin_or_move(zoom):
    eraser = controller()
    assert_no_erase(frame(eraser, [contact()], zoom=zoom))
    eraser = controller()
    begin(eraser)
    result = frame(eraser, [contact(phase="updated")], 0.1, zoom=zoom)
    assert result.action == "end"
    assert_no_erase(result)


def test_zoom_change_ends_session_instead_of_connecting_different_transforms():
    eraser = controller()
    begin(eraser)
    result = frame(eraser, [contact(phase="updated")], 0.1, zoom=2)
    assert result.action == "end"
    assert_no_erase(result)


@pytest.mark.parametrize("timestamp", [math.nan, math.inf, -1, True, "0"])
def test_invalid_time_cannot_confirm_contact(timestamp):
    eraser = controller()
    assert_no_erase(frame(eraser, [contact()], timestamp))
    eraser = controller()
    frame(eraser, [contact()], 0)
    assert_no_erase(frame(eraser, [contact(phase="updated")], timestamp))


def test_out_of_order_time_ends_active_session():
    eraser = controller()
    begin(eraser)
    result = frame(eraser, [contact(phase="updated")], 0.07)
    assert result.action == "end"
    assert_no_erase(result)


def test_duplicate_timestamp_cannot_confirm_or_move():
    eraser = controller()
    frame(eraser, [contact()])
    assert frame(eraser, [contact(phase="updated")], 0).action == "candidate"
    assert frame(eraser, [contact(phase="updated")], 0.08).action == "begin"
    result = frame(eraser, [contact(phase="updated")], 0.08)
    assert result.action == "none"
    assert_no_erase(result)


@pytest.mark.parametrize("phase", ["updated", "stationary"])
def test_contact_first_seen_mid_stream_cannot_start(phase):
    eraser = controller()
    assert_no_erase(frame(eraser, [contact(phase=phase)]))
    assert_no_erase(frame(eraser, [contact(phase="updated")], 0.1))


@pytest.mark.parametrize("phase", ["pressed", "unexpected", None])
def test_repeated_press_or_unknown_state_cannot_erase_or_restart(phase):
    eraser = controller()
    begin(eraser)
    result = frame(eraser, [contact(phase=phase)], 0.1)
    assert result.action == "end"
    assert_no_erase(result)


@pytest.mark.parametrize("key", [None, True, -1, "7"])
def test_invalid_id_is_not_a_palm(key):
    eraser = controller()
    assert_no_erase(frame(eraser, [contact(key=key)]))


def test_changed_id_without_observed_lift_ends_session():
    eraser = controller()
    begin(eraser)
    result = frame(eraser, [contact(key=11)], 0.1)
    assert result.action == "end"
    assert result.contact_id == 7
    assert_no_erase(result)


@pytest.mark.parametrize("pos", [(math.nan, 1), (1, math.inf), (1,), (1, 2, 3), None, (True, 2), ("1", 2)])
def test_invalid_position_stops_erase_without_geometry(pos):
    eraser = controller()
    begin(eraser)
    result = frame(eraser, [contact(phase="updated", pos=pos)], 0.1)
    assert result.action == "end"
    assert_no_erase(result)


@pytest.mark.parametrize("released", [True, False])
def test_lift_closes_once_and_never_erases_at_release_position(released):
    eraser = controller()
    begin(eraser)
    points = [contact(phase="released", size=None, pos=(math.nan, math.inf))] if released else []
    result = frame(eraser, points, math.nan)
    assert result.action == "end"
    assert result.contact_id == 7
    assert result.consume_touch
    assert_no_erase(result)
    result = frame(eraser, [], 0.2)
    assert result.action == "none"
    assert not result.consume_touch
    assert frame(eraser, [contact()], 0.3).action == "candidate"


def test_cancel_is_idempotent_and_requires_lift_before_new_session():
    eraser = controller()
    begin(eraser)
    result = eraser.cancel()
    assert result.action == "end"
    assert result.consume_touch
    assert_no_erase(result)
    assert eraser.cancel().action == "none"
    assert_no_erase(frame(eraser, [contact(phase="updated")], 0.2))
    frame(eraser, [], 0.3)
    assert frame(eraser, [contact()], 0.4).action == "candidate"


def test_cancel_before_confirmation_never_opens_erase_transaction():
    eraser = controller()
    frame(eraser, [contact()])
    result = eraser.cancel()
    assert result.action == "none"
    assert result.consume_touch
    assert_no_erase(result)
    frame(eraser, [], 0.1)
    assert frame(eraser, [contact()], 0.2).action == "candidate"


def test_cancel_while_idle_does_not_block_first_contact():
    eraser = controller()
    assert not eraser.cancel().consume_touch
    assert frame(eraser, [contact()]).action == "candidate"


def test_disabling_closes_active_session_and_enabling_does_not_reuse_down_contact():
    eraser = controller()
    begin(eraser)
    result = eraser.configure(api().PalmEraserConfig(enabled=False))
    assert result.action == "end"
    assert_no_erase(result)
    eraser.configure(api().PalmEraserConfig(enabled=True))
    assert_no_erase(frame(eraser, [contact(phase="updated")], 0.2))
    frame(eraser, [], 0.3)
    assert frame(eraser, [contact()], 0.4).action == "candidate"


def test_enabling_after_disabled_contact_requires_lift():
    eraser = api().PalmEraser()
    frame(eraser, [contact()])
    eraser.configure(api().PalmEraserConfig(enabled=True))
    assert_no_erase(frame(eraser, [contact(phase="updated")], 0.1))
    frame(eraser, [], 0.2)
    assert frame(eraser, [contact()], 0.3).action == "candidate"


def test_multiple_sessions_produce_balanced_begin_end_actions():
    eraser = controller()
    actions = []
    for base in (0.0, 1.0):
        for dt, phase in [(0, "pressed"), (0.08, "updated"), (0.1, "updated"), (0.2, "released")]:
            actions.append(frame(eraser, [contact(phase=phase)], base + dt).action)
    assert actions == ["candidate", "begin", "move", "end"] * 2


@pytest.mark.parametrize("kwargs", [dict(enabled=1), dict(min_short_axis=0), dict(min_long_axis=math.nan),
                                   dict(min_short_axis=90, min_long_axis=80), dict(min_long_axis=600),
                                   dict(confirm_seconds=0), dict(max_contact_axis=math.inf),
                                   dict(max_eraser_diameter=-1), dict(max_eraser_diameter=True)])
def test_unsafe_configuration_is_rejected_before_use(kwargs):
    with pytest.raises(ValueError):
        api().PalmEraserConfig(**kwargs)


def test_invalid_config_cannot_replace_live_session():
    eraser = controller()
    begin(eraser)
    with pytest.raises(TypeError):
        eraser.configure(None)
    assert frame(eraser, [contact(phase="updated")], 0.1).action == "move"


def test_configuration_and_decisions_are_immutable():
    eraser = controller()
    with pytest.raises(FrozenInstanceError):
        eraser.config.enabled = False
    result = frame(eraser, [contact()])
    with pytest.raises(FrozenInstanceError):
        result.action = "begin"


@pytest.mark.parametrize("points", [None, [object()], [dict(id=7)]])
def test_malformed_frame_never_erases_and_ends_active_session(points):
    eraser = controller()
    assert_no_erase(frame(eraser, points))
    eraser = controller()
    begin(eraser)
    assert frame(eraser, points, 0.1).action == "end"


def test_system_cancel_can_mark_sequence_ended_without_waiting_for_touch_end():
    eraser = controller()
    begin(eraser)
    result = eraser.cancel(sequence_ended=True)
    assert result.action == "end"
    assert result.consume_touch
    assert_no_erase(result)
    assert frame(eraser, [contact()], 0.2).action == "candidate"


def test_unrepresentable_document_radius_is_rejected_safely():
    eraser = controller()
    assert_no_erase(frame(eraser, [contact()], zoom=5e-324))


def test_duplicate_contact_ids_are_not_single_palm():
    eraser = controller()
    assert_no_erase(frame(eraser, [contact(), contact()]))
    assert_no_erase(frame(eraser, [contact(phase="updated")], 0.1))


@pytest.mark.parametrize("diameter,zoom", [(5e-324, 1.0), (1e-323, 2.0)])
def test_underflowed_zero_radius_cannot_open_erase_session(diameter, zoom):
    eraser = controller(max_eraser_diameter=diameter)
    result = frame(eraser, [contact()], zoom=zoom)
    assert result.action == "none"
    assert_no_erase(result)
    result = frame(eraser, [contact(phase="updated")], 0.08, zoom=zoom)
    assert_no_erase(result)
