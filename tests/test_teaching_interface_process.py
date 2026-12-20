# SPDX-License-Identifier: GPL-3.0-or-later
"""Real offscreen child startup and C13 chapter switches, with parent restoration."""
import pytest
from test_teaching_complete_process import (
    BRIDGE, CHAPTERS, parent_coordinator, practice_request, run_course_process,
)
from teaching.application import application_catalog
from pathlib import Path
from types import SimpleNamespace

from PyQt6.QtCore import QRect
from test_teaching_application_lifecycle import rig


def test_private_chapter_rebuild_keeps_exact_position_and_current_fixed_size(rig, monkeypatch):
    monkeypatch.setattr(rig.panel.runtime_context, "paths", SimpleNamespace(practice=True), raising=False)
    original = {window: QRect(window.geometry()) for window in rig.owned}
    window = rig.registered
    token = rig.manager.suspend_for_teaching()
    window.setFixedSize(166, 116)
    # The real C13 process exposed a stale hidden size of 74x734 with fixed
    # constraints already at 70x730. Inject that one accessor result here;
    # the QWidget, constraints, show and exact restoration stay real.
    monkeypatch.setattr(window, "size", lambda: original[window].size())
    assert window.size().width() == 170 and window.minimumWidth() == window.maximumWidth() == 166
    rig.manager.restore_practice_after_chapter_change(token)
    assert window.geometry() == QRect(original[window].topLeft(), window.maximumSize())
    assert window.isVisible() and token.restored and not rig.panel._teaching_suspended
    for other in rig.owned:
        if other is not window:
            assert other.geometry() == original[other]


def test_original_work_restore_still_rejects_a_four_pixel_size_change(rig):
    original = QRect(rig.registered.geometry())
    token = rig.manager.suspend_for_teaching()
    rig.registered.setFixedSize(original.width() - 4, original.height() - 4)
    with pytest.raises(RuntimeError, match="visibility/state/geometry"):
        rig.manager.restore_after_teaching(token)
    assert not token.restored and rig.panel._teaching_suspended
    assert not rig.registered.isVisible()
    rig.registered.setMinimumSize(0, 0)
    rig.registered.setMaximumSize(16777215, 16777215)
    rig.manager.restore_after_teaching(token)
    assert rig.registered.geometry() == original


@pytest.mark.parametrize('include_layout', [False, True])
def test_last_three_courses_start_via_private_process_and_center(
        parent_coordinator, tmp_path, monkeypatch, include_layout):
    catalog, _ = application_catalog(None, Path(__file__).resolve().parents[1])
    course = catalog.course_by_id('c13')
    chapters = tuple(ch.id for ch in course.chapters)[0 if include_layout else 1:]
    bridge = BRIDGE.replace('chapters = ' + repr(CHAPTERS), 'chapters = ' + repr(chapters))
    steps = sum(len(catalog.chapter_by_id(ch).steps) for ch in chapters) - 1
    proof = run_course_process(parent_coordinator, tmp_path, monkeypatch,
        chapters=chapters, bridge_source=bridge, expected_steps=steps)
    assert proof['c13_paused'] and proof['c13_resumed']
    assert proof['parent_restored'] and proof['private_root_removed']
