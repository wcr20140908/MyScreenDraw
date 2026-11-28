# SPDX-License-Identifier: GPL-3.0-or-later
"""The two PPT toolbars are projections of one state, never separate tool modes."""
import importlib
import importlib.util

import pytest
from PyQt6.QtCore import QPoint, QRect, Qt
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QToolButton
from main import tr


def controls():
    assert importlib.util.find_spec("ppt_ui"), "PPT twin controls are not implemented"
    ui = importlib.import_module("ppt_ui").PptControls(translate=tr)
    ui.set_pages((301, 901), 301)
    return ui


def test_both_vertical_toolbars_have_the_exact_same_five_buttons():
    ui = controls()
    assert len(ui.toolbars) == 2
    for toolbar in ui.toolbars:
        assert tuple(toolbar.buttons) == ("mouse", "pen", "eraser", "more", "end")
        assert [button.accessibleName() for button in toolbar.buttons.values()] == [
            tr("ppt_mouse"), tr("annotate"), tr("eraser"), tr("ppt_more"), tr("ppt_end")]
        assert all(button.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
                   and button.width() <= 36 and button.height() <= 36
                   and button.toolTip() for button in toolbar.buttons.values())
        assert toolbar.width() <= 42 and toolbar.height() <= 200
        assert all(button.window() is toolbar for button in toolbar.buttons.values())
    assert ui.toolbars[0].size() == ui.toolbars[1].size()


@pytest.mark.parametrize("screen", [QRect(0, 0, 1920, 1080), QRect(-1280, -720, 1280, 720),
                                      QRect(100, 80, 800, 600)])
def test_toolbars_are_flush_at_both_edges_and_vertically_centered(screen):
    ui = controls()
    ui.place(screen)
    left, right = ui.toolbars
    assert left.x() == screen.left()
    assert right.geometry().right() == screen.right()
    assert abs(left.geometry().center().y() - screen.center().y()) <= 1
    assert left.y() == right.y()
    assert all(screen.contains(window.geometry()) for window in (*ui.toolbars, *ui.navigation))
    assert ui.navigation[0].x() < screen.center().x() < ui.navigation[1].x()
    assert ui.navigation[0].y() == ui.navigation[1].y()


def test_either_toolbar_requests_the_same_action_and_mirrors_real_tool_state():
    ui = controls()
    actions = []
    ui.action_requested.connect(lambda key, anchor: actions.append((key, anchor)))
    for toolbar in ui.toolbars:
        toolbar.buttons["pen"].click()
    assert [value[0] for value in actions] == ["pen", "pen"]
    assert actions[0][1] is ui.toolbars[0].buttons["pen"]
    assert actions[1][1] is ui.toolbars[1].buttons["pen"]
    ui.set_tool("eraser")
    for toolbar in ui.toolbars:
        assert toolbar.buttons["eraser"].isChecked()
        assert not toolbar.buttons["pen"].isChecked()
        assert not toolbar.buttons["mouse"].isChecked()


def test_slide_and_busy_state_are_shared_by_both_navigation_widgets():
    ui = controls()
    ui.set_pages((301, 901, 777), 901)
    for nav in ui.navigation:
        assert nav.page_button.text() == "2/3"
    ui.set_busy(True)
    assert all(not toolbar.buttons["end"].isEnabled() for toolbar in ui.toolbars)
    assert all(not nav.next_button.isEnabled() for nav in ui.navigation)
    ui.set_busy(False)
    assert all(toolbar.buttons["end"].isEnabled() for toolbar in ui.toolbars)


def test_keyboard_tab_enter_and_page_down_work_without_an_end_show_shortcut():
    ui = controls()
    ui.place(QRect(0, 0, 1000, 700)); ui.show()
    toolbar = ui.toolbars[1]
    toolbar.activateWindow()
    QApplication.processEvents()
    actions = []
    ui.action_requested.connect(lambda key, anchor: actions.append(key))
    toolbar.buttons["mouse"].setFocus()
    QTest.keyClick(toolbar.buttons["mouse"], Qt.Key.Key_Tab)
    assert toolbar.buttons["pen"].hasFocus()
    QTest.keyClick(toolbar.buttons["pen"], Qt.Key.Key_Return)
    assert actions == ["pen"]
    QTest.keyClick(toolbar, Qt.Key.Key_PageDown)
    assert actions == ["pen", "next"]
    QTest.keyClick(toolbar, Qt.Key.Key_Escape)
    assert "end" not in actions


def test_programmatic_preview_page_sync_never_jumps_but_user_choice_uses_slide_id():
    ui = controls()
    jumps = []
    ui.jump_requested.connect(jumps.append)
    ui.set_pages((301, 901, 777), 901)
    assert not jumps
    ui.previews[0].page_list.setCurrentRow(2)
    assert jumps == [777]


def test_both_preview_panels_display_the_same_composited_image_and_clear_on_disconnect():
    ui = controls()
    image = QImage(260, 146, QImage.Format.Format_ARGB32)
    image.fill(QColor("#123456"))
    ui.set_image(image)
    assert all(preview.page_list.item(0).icon().pixmap(image.size()).toImage().convertToFormat(image.format())
               == image for preview in ui.previews)
    ui.set_pages((), None)
    assert all(preview.page_list.count() == 0 for preview in ui.previews)
    assert all(not toolbar.buttons["end"].isEnabled() for toolbar in ui.toolbars)


def test_more_keeps_all_non_primary_actions_once_and_never_exits_the_app():
    ui = controls()
    entries = [("select", "Select"), ("text", "Text"), ("undo", "Undo"), ("settings", "Settings")]
    ui.set_more_actions(entries)
    assert [action.data() for action in ui.more_menu.actions()] == [key for key, _ in entries]
    assert "close" not in [action.data() for action in ui.more_menu.actions()]
    assert not ui.more_menu.isVisible()
    assert all(not window.isVisible() for window in ui.toolbars)


def test_navigation_labels_follow_chinese_and_retranslate_with_the_toolbar(monkeypatch):
    import i18n
    monkeypatch.setattr(i18n, "CURRENT", "zh")
    ui = controls()
    for nav in ui.navigation:
        assert nav.previous_button.accessibleName() == "上页"
        assert nav.next_button.accessibleName() == "下页"
        assert nav.page_button.accessibleName() == "页面列表"
    monkeypatch.setattr(i18n, "CURRENT", "en")
    ui.retranslate()
    for nav in ui.navigation:
        assert nav.previous_button.accessibleName() == tr("prev")
        assert nav.page_button.accessibleName() == tr("page_list")
        assert nav.page_button.text() == "1/2"


def test_preview_is_a_page_overview_with_clickable_slide_thumbnails():
    from page_list import PageListWidget
    ui = controls()
    ui.place(QRect(0, 0, 960, 540))
    ui.show()
    jumps = []
    ui.jump_requested.connect(jumps.append)
    preview = ui.toggle_preview(ui.navigation[0].page_button)
    assert isinstance(preview.page_list, PageListWidget)
    assert preview.page_list.count() == 2
    assert preview.width() > 500 and preview.height() > 300
    assert not preview.page_list.dragEnabled()
    assert not jumps
    preview.page_list.setCurrentRow(1)
    assert jumps == [901]
    image = QImage(260, 146, QImage.Format.Format_ARGB32)
    image.fill(QColor("red"))
    ui.set_image(image, 901)
    for panel in ui.previews:
        assert not panel.page_list.item(1).icon().isNull()
    other = ui.toggle_preview(ui.navigation[1].page_button)
    assert other.isVisible() and not preview.isVisible()


def test_navigation_has_only_previous_page_count_and_next_like_whiteboard():
    ui = controls()
    actions = []
    ui.action_requested.connect(lambda key, button: actions.append((key, button)))
    for nav in ui.navigation:
        assert nav.findChildren(QToolButton) == [nav.previous_button, nav.page_button, nav.next_button]
        assert nav.page_button.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextOnly
        nav.page_button.click()
        assert actions[-1] == ("preview", nav.page_button)


def test_progress_smoothly_advances_reverses_and_resets_for_a_different_slide():
    from PyQt6.QtCore import QAbstractAnimation
    ui = controls()
    nav = ui.navigation[0]
    nav.set_progress(("show", 301), 0.)
    nav.set_progress(("show", 301), .5)
    animation = nav.progress_animation
    assert animation.state() == QAbstractAnimation.State.Running
    animation.setCurrentTime(animation.duration() // 2)
    halfway = nav.progress
    assert 0 < halfway < .5
    nav.set_progress(("show", 301), .5)
    assert nav.progress == halfway and animation.currentTime() > 0  # Identical polls do not restart.
    animation.setCurrentTime(animation.duration())
    assert nav.progress == .5
    nav.set_progress(("show", 301), .25)
    animation.setCurrentTime(animation.duration() // 2)
    assert .25 < nav.progress < .5
    nav.set_progress(("show", 901), 0.)
    assert nav.progress == 0 and animation.state() == QAbstractAnimation.State.Stopped
    nav.set_progress(("show", 901), None)
    assert nav.progress is None


def test_progress_fill_spans_the_entire_rail_background():
    from main import ControlPanel
    ui = controls()
    ui.apply_theme(ControlPanel.THEMES["dark"])
    nav = ui.navigation[0]
    nav.set_progress(("show", 301), 0.)
    empty = nav.grab().toImage()
    nav.set_progress(("show", 301), .5)
    nav.progress_animation.setCurrentTime(nav.progress_animation.duration())
    half = nav.grab().toImage()
    for y in (3, nav.height() - 4):
        assert empty.pixelColor(12, y) != half.pixelColor(12, y)
        assert empty.pixelColor(nav.width() - 12, y) == half.pixelColor(nav.width() - 12, y)
