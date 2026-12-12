# SPDX-License-Identifier: GPL-3.0-or-later
"""Real scheduler gaps, without resetting its last observation between ticks."""
from datetime import timedelta

import pytest
from PyQt6.QtWidgets import QApplication

from classisland_schedule import GuardConfig, Phase
from test_classisland_integration import rig
from test_classisland_schedule import at


@pytest.mark.parametrize('hidden', [False, True])
@pytest.mark.parametrize('gap', [6, 90, 3600])
def test_normal_pause_does_not_disable_preflight_for_the_week(rig, hidden, gap):
    rig.move(at(8, 49, 30) - timedelta(seconds=gap))
    rig.guard.tick()
    if hidden:
        rig.panel.lifecycle.hide_to_background()
    rig.clock[0] += timedelta(seconds=gap)
    rig.mono[0] += gap
    rig.guard.tick()
    QApplication.processEvents()
    assert rig.guard.state().phase == Phase.PRECLASS
    assert rig.guard.dialog is not None and rig.guard.dialog.isVisible()
    rig.clock[0] += timedelta(seconds=30)
    rig.mono[0] += 30
    rig.guard.tick()
    assert rig.guard.dialog is None


@pytest.mark.parametrize('blocker', ['teaching', 'inactive'])
def test_temporary_presentation_block_does_not_consume_lesson(rig, blocker):
    if blocker == 'teaching':
        rig.panel._teaching_suspended = True
    else:
        rig.panel.runtime_context.ui_active = False
    rig.move(at(8, 49, 30))
    rig.guard.tick()
    assert rig.guard.dialog is None
    rig.panel._teaching_suspended = False
    rig.panel.runtime_context.ui_active = True
    rig.clock[0] += timedelta(seconds=1)
    rig.mono[0] += 1
    rig.guard.tick()
    assert rig.guard.dialog is not None and rig.guard.dialog.isVisible()


def test_genuine_clock_change_still_fails_open_and_explains_recovery(rig):
    widget = rig.guard.create_widget()
    rig.guard.tick()
    rig.clock[0] -= timedelta(hours=1)
    rig.guard.tick()
    assert not rig.guard.annotation_locked()
    assert rig.guard.dialog is None
    assert '时间' in widget.preflight_status.text()
    assert '重新' in widget.preflight_status.text()


def test_preflight_status_explains_missing_profile_and_next_time(rig):
    widget = rig.guard.create_widget()
    rig.guard.scheduler.profile = None
    rig.guard.tick()
    assert '档案' in widget.preflight_status.text()
    assert '读取' in widget.preflight_status.text()
    from test_classisland_schedule import profile
    rig.guard.scheduler.profile = profile()
    rig.guard.tick()
    assert '08:49:30' in widget.preflight_status.text()
    rig.guard.config = GuardConfig(preflight=False)
    rig.guard.tick()
    assert '关闭' in widget.preflight_status.text()
