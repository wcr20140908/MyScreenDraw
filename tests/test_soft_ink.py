# SPDX-License-Identifier: GPL-3.0-or-later
"""Timed gestures and pressure sweeps through the live stroke and actual canvas."""
import math

import pytest
from PyQt6.QtCore import QPointF

import main
from ink_stroke import RealtimeStroke
from test_realtime_ink import canvas, render


def line(style, pressure=1., speed=100.):
    stroke = RealtimeStroke(QPointF(0, 0), 10, style, {}, True, pressure, 1., 4.)
    steps = max(2, round(120 * 280 / (speed * 4)))
    for i in range(1, steps + 1):
        x = 280 * i / steps
        stroke.add(QPointF(x, 0), pressure, 1 + x / (4 * speed))
    return stroke


@pytest.mark.parametrize('style', ['brush', 'pen'])
def test_body_keeps_weight_without_losing_dynamic_range(style):
    light, heavy = line(style, .2, 480.), line(style, 1., 35.)
    assert 1.15 < heavy.width / light.width < 1.65
    slow, fast = line(style, .7, 35.), line(style, .7, 480.)
    assert 1.03 < slow.width / fast.width < 1.18


@pytest.mark.parametrize('style', ['brush', 'fountain', 'pen'])
def test_unpressured_flick_and_slow_stop_have_different_tips(style):
    slow, fast = line(style, speed=22.), line(style, speed=520.)
    stop = slow.tip_width(slow.width, slow.length) / slow.width
    flick = fast.tip_width(fast.width, fast.length) / fast.width
    assert flick < stop - .10
    assert flick < (.43 if style == 'pen' else .13)
    assert fast.tip_width(fast.width, fast.length - 5) < slow.tip_width(slow.width, slow.length - 5)


def test_brush_recovers_after_a_turn_without_speed_or_pressure_change():
    stroke = RealtimeStroke(QPointF(0, 0), 10, 'brush', {'taper': 0}, False, .7, 1., 4.)
    for i in range(1, 41):
        stroke.add(QPointF(i * 3, 0), .7, 1 + i * .01)
    straight = stroke.width
    widths = []
    for i in range(1, 41):
        stroke.add(QPointF(120, i * 3), .7, 1.4 + i * .01)
        widths.append(stroke.width)
    assert 1.015 < max(widths) / straight < 1.14
    assert widths[-1] == pytest.approx(straight, rel=.005)
    assert stroke.tip_width(stroke.width, stroke.length) == round(stroke.width, 3)


@pytest.mark.parametrize('style', ['brush', 'fountain'])
def test_dot_and_short_tick_keep_ink_and_continuous_contact(canvas, style):
    canvas.pen_style = style
    canvas._pointer_press(1, QPointF(50, 100), .65, 1.)
    dot = canvas.all_segments[0]['ink'][0]
    assert dot >= 3
    canvas._pointer_move(1, QPointF(52, 100), .65, 1.01)
    assert canvas.all_segments[-1]['ink'][1] >= dot * .55
    assert canvas.all_segments[1]['ink'][0] == dot
    assert render(canvas).pixelColor(51, 100).lightness() < 120


def test_brush_profiles_are_rate_independent_at_equal_travel():
    profiles = []
    for hz in (60, 120, 240):
        stroke = RealtimeStroke(QPointF(0, 0), 10, 'brush', {}, True, .3, 1., 4.)
        widths = []
        for i in range(1, hz+1):
            t = i / hz
            pos = QPointF(340*t, 32*math.sin(t*7))
            stroke.add(pos, .3 + .65*math.sin(math.pi*t), 1 + t)
            assert math.dist(stroke.point, (pos.x(), pos.y())) <= .501
            if i % (hz // 10) == 0:
                widths.append(stroke.width)
        profiles.append(widths)
    assert max(max(w) - min(w) for w in zip(*profiles)) < .28


def test_brush_round_trip_and_live_tip_after_speed_reversal(canvas):
    canvas.pen_style = 'brush'
    canvas._pointer_press(1, QPointF(40, 100), .5, 1.)
    x = 40
    for i in range(1, 61):
        x += 1 if i < 30 else 13
        canvas._pointer_move(1, QPointF(x, 100 + 15 * math.sin(i/7)), .6, 1 + i*.01)
    before = render(canvas)
    canvas._pointer_release(1, QPointF(x, 100 + 15 * math.sin(60/7)), 1.62)
    assert before == render(canvas)
    canvas.load_page(main.deserialize_page(main.serialize_page(canvas.capture_page())))
    assert before == render(canvas)
    for a, b in zip(canvas.all_segments, canvas.all_segments[1:]):
        assert a['ink'][1] == b['ink'][0]
