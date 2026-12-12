# SPDX-License-Identifier: GPL-3.0-or-later
"""Background reminders stay independent of the hidden drawing interface."""
from PyQt6.QtWidgets import QApplication, QDialog

from app_lifecycle import LifecycleState
from classisland_schedule import GuardConfig
from test_classisland_integration import rig
from test_classisland_schedule import at


def test_hidden_interface_keeps_scheduler_and_shows_preflight(rig):
    rig.guard.timer.start()
    rig.panel.lifecycle.hide_to_background()
    assert rig.guard.timer.isActive()
    rig.guard.timer.stop()
    rig.move(at(8, 49, 25))
    rig.guard.tick()
    assert len(rig.guard._results) == 5
    rig.move(at(8, 49, 30))
    rig.guard.tick()
    QApplication.processEvents()
    dialog = rig.guard.dialog
    assert dialog is not None and dialog.isVisible()
    assert dialog.parentWidget() is None  # No native owner that disappears with the toolbar.
    assert rig.panel.lifecycle.state == LifecycleState.HIDDEN
    assert not rig.panel.isVisible() and not rig.canvas.isVisible()
    assert not rig.panel.toolbar_window.isVisible()
    unrelated = QDialog(rig.panel)
    rig.panel.lifecycle.register_teaching_window(unrelated)
    unrelated.show()
    assert not unrelated.isVisible()
    rig.move(at(8, 50))
    rig.guard.tick()
    assert rig.guard.dialog is None
    assert not dialog.isVisible()


def test_visible_preflight_survives_hide_and_dismissal_never_reopens(rig):
    rig.move(at(8, 49, 30))
    rig.guard.tick()
    dialog = rig.guard.dialog
    rig.panel.lifecycle.hide_to_background()
    QApplication.processEvents()
    assert dialog.isVisible()
    dialog.reject()
    assert not rig.panel.lifecycle._allowed_in_background(dialog)
    rig.panel.lifecycle.restore_from_background()
    rig.guard.tick()
    assert rig.guard.dialog is None
    assert not dialog.isVisible()


def test_disabling_or_shutdown_closes_background_preflight(rig):
    rig.panel.lifecycle.hide_to_background()
    rig.move(at(8, 49, 30))
    rig.guard.tick()
    dialog = rig.guard.dialog
    assert dialog.isVisible()
    rig.guard.config = GuardConfig(preflight=False)
    rig.guard.tick()
    assert rig.guard.dialog is None and not dialog.isVisible()
    rig.guard.shutdown()
    assert not rig.guard.timer.isActive()


def test_teaching_suspension_does_not_allow_background_reminder(rig):
    rig.panel._teaching_suspended = True
    rig.move(at(8, 49, 30))
    rig.guard.tick()
    assert rig.guard.dialog is None


def test_preflight_stays_out_of_canvas_native_owner_chain(rig):
    import main
    rig.move(at(8, 49, 30))
    rig.guard.tick()
    dialog = rig.guard.dialog
    assert dialog.isVisible()
    assert dialog in rig.panel.floating_stack()
    assert dialog not in main.canvas_owned_windows(rig.panel, main.teaching_floating_windows(rig.panel))
    assert dialog not in main.canvas_owned_windows(rig.panel, rig.panel.floating_stack())
    normal = QDialog(rig.panel)
    rig.panel.lifecycle.register_teaching_window(normal)
    normal.show()
    assert normal in main.teaching_floating_windows(rig.panel)
    assert normal in rig.panel.floating_stack()
