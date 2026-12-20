# SPDX-License-Identifier: GPL-3.0-or-later
"""The three writing tools must stay distinct on the same physical gesture."""
import json
import math

import pytest
from PyQt6.QtCore import QLineF, QPointF

import eps_export
import main
from ink_stroke import RealtimeStroke, ink_outline
from test_realtime_ink import canvas, render


def sweep(style, speed=100., direction=(1, 0), **options):
    stroke = RealtimeStroke(QPointF(), 10., style, options, True, 1., 1., 4.)
    start = stroke.width / stroke.body
    ux, uy = direction
    for i in range(1, 101):
        stroke.add(QPointF(ux * i * 2, uy * i * 2), 1., 1 + i * 2 / (4 * speed))
    return start, stroke


def test_entry_and_slow_stop_separate_even_without_hardware_pressure():
    entry, stop = {}, {}
    for style in ('pen', 'brush', 'fountain'):
        entry[style], s = sweep(style, 22.)
        stop[style] = s.tip_width(s.width, s.length) / s.width
    assert entry['pen'] > entry['brush'] > entry['fountain'] + .08
    assert stop['pen'] > stop['brush'] > stop['fountain'] + .15
    assert .3 < stop['brush'] < .5 and .1 < stop['fountain'] < .25


def test_brush_pulls_a_long_fine_tail_but_fountain_snaps_back_to_full_width():
    brush, fountain = (sweep(style, 520.)[1] for style in ('brush', 'fountain'))
    def shoulder(s):
        return s.tip_width(s.width, s.length - 12) / s.width
    assert shoulder(brush) < .6
    assert shoulder(fountain) > .93
    assert brush.taper >= 1.8 * fountain.taper


def test_only_fountain_has_a_strong_horizontal_vertical_contrast():
    for style in ('pen', 'brush', 'fountain'):
        h, v = (sweep(style, direction=d)[1].width for d in ((1, 0), (0, 1)))
        if style == 'fountain':
            assert 1.25 < v/h < 1.65
        else:
            assert h == pytest.approx(v, rel=.01)


def outline(style, version):
    return ink_outline([{'line': QLineF(20, 40, 120, 40), 'ink': (14, 14),
                         'style': style, 'options': {'ink_version': version}}])


def test_v2_shared_rail_kept_but_v3_nib_imprints_differ_at_identical_width():
    old = outline('fountain', 2)
    assert old == outline('brush', 2)
    assert old.boundingRect().right() == pytest.approx(127., abs=.01)
    brush, fountain = (outline(style, 3) for style in ('brush', 'fountain'))
    assert fountain != brush and fountain != old
    assert brush.contains(QPointF(125, 40)) and not fountain.contains(QPointF(125, 40))
    assert all(path.contains(QPointF(75, 40)) for path in (brush, fountain))


@pytest.mark.parametrize('style', ['brush', 'fountain'])
def test_nib_survives_commit_history_json_and_eps(canvas, style, monkeypatch):
    canvas.pen_style = style
    canvas._pointer_press(3, QPointF(51, 80), .8, 1.)
    for i in range(1, 42):
        pt = QPointF(51 + 6*i, 80 + 25*math.sin(i/4))
        canvas._pointer_move(3, pt, .75, 1 + .01*i)
    before = render(canvas)
    canvas._pointer_release(3, pt, 1.5)
    assert before == render(canvas)
    expected = ink_outline(canvas.all_segments)
    assert all(s['options']['ink_version'] == 3 for s in canvas.all_segments)
    canvas.undo()
    assert not canvas.all_segments
    canvas.redo()
    assert before == render(canvas)
    data = json.loads(json.dumps(main.serialize_page(canvas.capture_page())))
    canvas.load_page(main.deserialize_page(data))
    assert before == render(canvas)
    seen = []
    def check(parts):
        seen.append(ink_outline(parts))
        return seen[-1]
    monkeypatch.setattr('ink_stroke.ink_outline', check)
    output = []
    eps_export._emit_ink(output, data['segments'], 300, 'WHITE')
    assert seen == [expected] and output[-1] == 'fill'


@pytest.mark.parametrize('style', ['brush', 'fountain'])
def test_disabled_dynamics_and_zero_taper_are_respected(style):
    samples = []
    for pressure, dt in ((.08, .02), (1., .002)):
        s = RealtimeStroke(QPointF(), 10., style, {'taper': 0, 'pressure': 0}, False, pressure, 1., 4.)
        assert s.width == s.body
        for i in range(1, 30):
            s.add(QPointF(4*i, 0), pressure, 1.+dt*i)
        assert s.tip_width(s.width, s.length) == round(s.width, 3)
        samples.append(s.width)
    assert samples[0] == pytest.approx(samples[1], abs=.001)
