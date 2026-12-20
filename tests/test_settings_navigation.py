# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings navigation keeps hidden controls reachable without changing values."""
import pytest
from PyQt6.QtCore import QPoint, QRect, Qt
from PyQt6.QtTest import QTest

from test_upgrade_settings import app, rig


def settle(app):
    app.processEvents()
    QTest.qWait(5)


@pytest.mark.parametrize('toolbar_y', [280, 390, 500])
def test_settings_keeps_reading_height_when_toolbar_crosses_the_screen(rig, app, monkeypatch, toolbar_y):
    panel, _ = rig.fresh()
    screen = QRect(0, 0, 1280, 720)
    monkeypatch.setattr(panel, 'screen_geometry', lambda *_: QRect(screen))
    panel.set_orientation('landscape')
    panel.toolbar_window.show()
    monkeypatch.setattr(panel.toolbar_window, 'frameGeometry', lambda: QRect(100, toolbar_y, 1000, 60))
    panel.open_settings_panel()
    settle(app)
    settings = panel.settings_panel
    assert settings.height() >= 640, 'Toolbar avoidance must not compress settings into a strip'
    assert settings.width() >= 760
    assert panel.settings_scroll.viewport().height() >= 500
    assert screen.contains(settings.frameGeometry())
    stack = panel.floating_stack()
    assert stack.index(settings) < stack.index(panel.toolbar_window)


@pytest.mark.parametrize('screen', [QRect(0, 0, 800, 600), QRect(-960, 40, 960, 540),
                                  QRect(1920, 100, 1366, 768), QRect(0, 0, 420, 360)])
def test_settings_uses_available_screen_instead_of_a_fixed_narrow_column(rig, app, monkeypatch, screen):
    panel, _ = rig.fresh()
    monkeypatch.setattr(panel, 'screen_geometry', lambda *_: QRect(screen))
    panel.open_settings_panel()
    settle(app)
    settings = panel.settings_panel
    assert settings.width() >= min(760, screen.width()-64)
    assert settings.height() >= min(640, screen.height()-64)
    assert screen.contains(settings.frameGeometry())
    assert panel.settings_scroll.horizontalScrollBar().maximum() == 0


def test_safe_manual_settings_position_and_size_survive_toolbar_updates(rig, app, monkeypatch):
    panel, _ = rig.fresh()
    monkeypatch.setattr(panel, 'screen_geometry', lambda *_: QRect(0, 0, 1920, 1080))
    panel.toolbar_window.show()
    monkeypatch.setattr(panel.toolbar_window, 'frameGeometry', lambda: QRect(20, 20, 70, 400))
    panel.logo_window.hide()
    panel.open_settings_panel()
    panel.settings_panel.move(1000, 100)
    before = panel.settings_panel.geometry()
    panel.reposition_settings_panel()
    settle(app)
    assert panel.settings_panel.geometry() == before


def test_categories_show_only_one_page_and_keep_preferences(rig, app):
    panel, _ = rig.fresh()
    panel.open_settings_panel()
    navigation = panel.settings_navigation
    before = panel.collect_settings()
    assert navigation.current_page == "general"
    assert navigation.tree.topLevelItemCount() == 4
    assert len(navigation.pages) == 16
    for key, page in navigation.pages.items():
        navigation.select_page(key)
        settle(app)
        assert navigation.current_page == key
        assert page.isVisible()
        assert all(not other.isVisible() for name, other in navigation.pages.items() if name != key)
        assert panel.settings_scroll.horizontalScrollBar().maximum() == 0, key
    assert panel.collect_settings() == before


@pytest.mark.parametrize("width,sidebar", [(800, False), (1920, True)])
def test_navigation_adapts_to_available_screen(rig, app, monkeypatch, width, sidebar):
    panel, _ = rig.fresh()
    monkeypatch.setattr(panel, "screen_geometry", lambda *_: QRect(0, 0, width, 900))
    panel.open_settings_panel()
    settle(app)
    navigation = panel.settings_navigation
    assert navigation.tree.isVisible() == sidebar
    assert navigation.sidebar_toggle.isVisible()
    assert not navigation.rail.isVisible()
    assert panel.settings_panel.width() == (840 if sidebar else 752)
    assert QRect(0, 0, width, 900).contains(panel.settings_panel.frameGeometry())


@pytest.mark.parametrize("initial_width,new_width", [(1920, 800), (800, 1920)])
def test_open_settings_reflows_when_the_host_moves_between_screens(rig, app, monkeypatch, initial_width, new_width):
    panel, _ = rig.fresh()
    screen = [QRect(0, 0, initial_width, 900)]
    monkeypatch.setattr(panel, "screen_geometry", lambda *_: QRect(screen[0]))
    panel.open_settings_panel()
    panel.settings_navigation.select_page("document")
    screen[0] = QRect(0, 0, new_width, 900)
    panel.reposition_settings_panel()
    settle(app)
    assert panel.settings_panel.width() == (840 if new_width >= 1100 else 752)
    assert panel.settings_navigation.tree.isVisible() == (new_width >= 1100)
    assert panel.settings_navigation.current_page == "document"
    assert screen[0].contains(panel.settings_panel.frameGeometry())


@pytest.mark.parametrize("attribute,key", [
    ("btn_settings_smart", "drawing"), ("btn_view_fit", "canvas"),
    ("document_preferences", "document"), ("btn_check_update", "updates"),
    ("ui_opacity_slider", "appearance"), ("btn_toolbar_editor", "toolbar"),
])
def test_existing_reveal_opens_the_owning_page(rig, app, attribute, key):
    panel, _ = rig.fresh()
    panel.open_settings_panel()
    target = getattr(panel, attribute)
    assert not target.isVisible()
    panel.settings_scroll.ensureWidgetVisible(target)
    settle(app)
    assert panel.settings_navigation.current_page == key
    assert target.isVisible()
    viewport = panel.settings_scroll.viewport()
    rect = QRect(target.mapTo(viewport, QPoint()), target.size())
    assert viewport.rect().intersects(rect)


def test_calculator_and_handwriting_entry_points_open_the_right_page(rig, app):
    panel, _ = rig.fresh()
    panel.open_calculator_settings()
    settle(app)
    assert panel.settings_navigation.current_page == "calculator"
    assert panel.calculator_history_retention_combo.isVisible()
    panel.open_handwriting_ocr_settings()
    settle(app)
    assert panel.settings_navigation.current_page == "handwriting"
    assert panel.handwriting_settings_widget.install_button.isVisible()


def test_scroll_position_and_selected_page_survive_navigation_and_reopen(rig, app, monkeypatch):
    panel, _ = rig.fresh()
    monkeypatch.setattr(panel, "screen_geometry", lambda *_: QRect(0, 0, 800, 450))
    panel.open_settings_panel()
    navigation = panel.settings_navigation
    navigation.select_page("document")
    settle(app)
    bar = panel.settings_scroll.verticalScrollBar()
    position = bar.maximum() // 2
    assert 0 < position < bar.maximum()
    bar.setValue(position)
    navigation.select_page("general")
    settle(app)
    assert bar.value() == 0
    navigation.select_page("document")
    settle(app)
    assert bar.value() == position
    panel.settings_panel.hide()
    panel.open_settings_panel()
    settle(app)
    assert navigation.current_page == "document"
    assert bar.value() == position


def test_editing_one_page_preserves_other_pages_and_persistence(rig, app):
    panel, _ = rig.fresh()
    panel.open_settings_panel()
    panel.settings_navigation.select_page("appearance")
    panel.ui_opacity_slider.setValue(71)
    panel.settings_navigation.select_page("document")
    panel.never_prompt_recovery_checkbox.setChecked(True)
    panel.settings_navigation.select_page("appearance")
    settle(app)
    assert panel.ui_opacity_slider.value() == 71
    assert panel.collect_settings()["ui_opacity"] == 71
    assert panel.collect_settings()["never_prompt_autosave_recovery"] is True
    restored, _ = rig.load()
    assert restored.ui_opacity == 71
    assert restored.never_prompt_autosave_recovery is True


def test_sidebar_keyboard_selection_changes_page(rig, app, monkeypatch):
    panel, _ = rig.fresh()
    monkeypatch.setattr(panel, "screen_geometry", lambda *_: QRect(0, 0, 1920, 1080))
    panel.open_settings_panel()
    navigation = panel.settings_navigation
    navigation.tree.setFocus()
    QTest.keyClick(navigation.tree, Qt.Key.Key_Down)
    settle(app)
    assert navigation.current_page == "appearance"
    assert panel.ui_opacity_slider.isVisible()


def test_whole_sidebar_collapses_to_an_icon_rail_and_expands_with_the_same_menu_button(rig, app, monkeypatch):
    import i18n
    panel, _ = rig.fresh()
    monkeypatch.setattr(panel, "screen_geometry", lambda *_: QRect(0, 0, 1920, 900))
    panel.open_settings_panel()
    navigation = panel.settings_navigation
    navigation.select_page("appearance")
    panel.ui_opacity_slider.setValue(71)
    settle(app)
    before = panel.collect_settings()
    page_width = navigation.scroll.viewport().width()
    scroll_width = navigation.scroll.width()
    window_width = panel.settings_panel.width()
    assert navigation.breadcrumb.x() == navigation.scroll.mapTo(navigation, QPoint()).x()
    toggle = navigation.sidebar_toggle
    assert toggle.isVisible()
    assert not toggle.icon().isNull()
    assert toggle.arrowType() == Qt.ArrowType.NoArrow
    assert toggle.accessibleName() == i18n.tr("settings_sidebar_collapse")

    QTest.mouseClick(toggle, Qt.MouseButton.LeftButton)
    settle(app)
    assert not navigation.tree.isVisible()
    assert navigation.breadcrumb.isVisible()
    assert navigation.rail.isVisible()
    assert navigation.rail.width() == navigation.RAIL_WIDTH
    assert navigation.breadcrumb.x() == navigation.scroll.mapTo(navigation, QPoint()).x()
    assert toggle.isVisible() and toggle.isEnabled()
    assert toggle.toolTip() == i18n.tr("settings_sidebar_expand")
    # Wider content can remove the vertical scrollbar after the preview reflows.
    assert navigation.scroll.width() == scroll_width + navigation.PANE_WIDTH - navigation.RAIL_WIDTH
    assert navigation.scroll.viewport().width() >= page_width + navigation.PANE_WIDTH - navigation.RAIL_WIDTH
    assert panel.settings_panel.width() == window_width
    assert navigation.current_page == "appearance"
    assert panel.ui_opacity_slider.isVisible()

    toggle.setFocus()
    QTest.keyClick(toggle, Qt.Key.Key_Space)
    settle(app)
    assert navigation.tree.isVisible()
    assert not navigation.rail.isVisible()
    assert navigation.breadcrumb.isVisible()
    assert navigation.scroll.viewport().width() == page_width
    assert navigation.current_page == "appearance"
    assert panel.collect_settings() == before


@pytest.mark.parametrize("collapsed", [False, True])
def test_whole_sidebar_choice_survives_reopen_and_screen_roundtrip(rig, app, monkeypatch, collapsed):
    panel, _ = rig.fresh()
    screen = [QRect(0, 0, 1920, 450)]
    monkeypatch.setattr(panel, "screen_geometry", lambda *_: QRect(screen[0]))
    panel.open_settings_panel()
    navigation = panel.settings_navigation
    navigation.select_page("document")
    if collapsed:
        QTest.mouseClick(navigation.sidebar_toggle, Qt.MouseButton.LeftButton)
    settle(app)
    bar = navigation.scroll.verticalScrollBar()
    assert bar.maximum() > 80
    bar.setValue(80)
    panel.settings_panel.hide()
    panel.open_settings_panel()
    settle(app)
    assert navigation.tree.isVisible() != collapsed
    assert navigation.sidebar_toggle.isVisible()
    assert bar.value() == 80
    for width in (800, 1920, 1920):
        screen[0] = QRect(0, 0, width, 450)
        panel.reposition_settings_panel()
        settle(app)
        assert navigation.tree.isVisible() == (width >= 1100 and not collapsed)
        assert navigation.rail.isVisible() == (width >= 1100 and collapsed)
        assert navigation.current_page == "document"
        assert bar.value() == 80


def test_collapsed_sidebar_keeps_page_selection_and_shortcut_reveal_available(rig, app, monkeypatch):
    panel, _ = rig.fresh()
    monkeypatch.setattr(panel, "screen_geometry", lambda *_: QRect(0, 0, 1920, 900))
    panel.open_settings_panel()
    navigation = panel.settings_navigation
    QTest.mouseClick(navigation.sidebar_toggle, Qt.MouseButton.LeftButton)
    group = navigation._items["document"].parent().text(0)
    button = navigation._rail_buttons[group]
    assert button.isVisible() and not button.icon().isNull()
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    settle(app)
    menu = navigation.group_menu
    assert menu.isVisible()
    panel.heartbeat_refresh()
    settle(app)
    assert menu.isVisible(), "The settings flyout must survive the window heartbeat"
    action = next(action for action in menu.actions() if action.data() == "document")
    QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.actionGeometry(action).center())
    settle(app)
    assert navigation.current_page == "document"
    assert panel.document_preferences.isVisible()
    panel.open_handwriting_ocr_settings()
    settle(app)
    assert not navigation.tree.isVisible()
    assert navigation.current_page == "handwriting"
    assert navigation.breadcrumb.text() == navigation._items["handwriting"].text(0)
    assert panel.handwriting_settings_widget.install_button.isVisible()
    from teaching.interface_actions import reveal_interface_target
    reveal_interface_target(panel, "settings.timer_volume")
    settle(app)
    assert not navigation.tree.isVisible()
    assert navigation.current_page == "document"
    assert panel.document_preferences.volume_slider.isVisible()


def test_icon_rail_group_menu_keyboard_cancel_and_reopen(rig, app, monkeypatch):
    panel, _ = rig.fresh()
    monkeypatch.setattr(panel, "screen_geometry", lambda *_: QRect(0, 0, 1920, 900))
    panel.open_settings_panel()
    navigation = panel.settings_navigation
    QTest.mouseClick(navigation.sidebar_toggle, Qt.MouseButton.LeftButton)
    group = navigation._items["general"].parent().text(0)
    button = navigation._rail_buttons[group]
    button.setFocus()
    QTest.keyClick(button, Qt.Key.Key_Return)
    settle(app)
    menu = navigation.group_menu
    assert menu.isVisible() and button.isChecked()
    QTest.keyClick(menu, Qt.Key.Key_Escape)
    settle(app)
    assert not menu.isVisible() and navigation.current_page == "general"
    QTest.keyClick(button, Qt.Key.Key_Return)
    settle(app)
    assert navigation.group_menu.isVisible()
    QTest.keyClick(navigation.group_menu, Qt.Key.Key_Down)
    QTest.keyClick(navigation.group_menu, Qt.Key.Key_Down)
    QTest.keyClick(navigation.group_menu, Qt.Key.Key_Return)
    settle(app)
    assert navigation.current_page == "appearance"
    assert not navigation.tree.isVisible()
    assert navigation.rail.isVisible()
    assert button.isChecked()
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    settle(app)
    menu = navigation.group_menu
    panel.settings_panel.hide()
    settle(app)
    assert navigation.group_menu is None
    assert app.activePopupWidget() is None


def test_narrow_menu_overlays_content_and_dismisses_without_clicking_through(rig, app, monkeypatch):
    panel, _ = rig.fresh()
    monkeypatch.setattr(panel, "screen_geometry", lambda *_: QRect(0, 0, 800, 700))
    panel.open_settings_panel()
    navigation = panel.settings_navigation
    settle(app)
    content_geometry = navigation.scroll.geometry()
    before = panel.collect_settings()
    for dismiss in ("outside", "escape", "toggle"):
        QTest.mouseClick(navigation.sidebar_toggle, Qt.MouseButton.LeftButton)
        settle(app)
        assert navigation.tree.isVisible() and navigation.scrim.isVisible()
        assert not navigation.rail.isVisible()
        assert navigation.scroll.geometry() == content_geometry
        assert navigation.body.rect().contains(navigation.tree.geometry())
        if dismiss == "outside":
            QTest.mouseClick(navigation.scrim, Qt.MouseButton.LeftButton,
                             pos=QPoint(navigation.body.width() - 8, 25))
        elif dismiss == "escape":
            QTest.keyClick(navigation.tree, Qt.Key.Key_Escape)
        else:
            QTest.mouseClick(navigation.sidebar_toggle, Qt.MouseButton.LeftButton)
        settle(app)
        assert not navigation.tree.isVisible() and not navigation.scrim.isVisible()
        assert navigation.current_page == "general"
    assert panel.collect_settings() == before


@pytest.mark.parametrize("key", ["general", "appearance"])
def test_narrow_drawer_closes_after_selecting_a_page_even_if_already_selected(rig, app, monkeypatch, key):
    panel, _ = rig.fresh()
    monkeypatch.setattr(panel, "screen_geometry", lambda *_: QRect(0, 0, 800, 700))
    panel.open_settings_panel()
    navigation = panel.settings_navigation
    QTest.mouseClick(navigation.sidebar_toggle, Qt.MouseButton.LeftButton)
    settle(app)
    target = navigation._items[key]
    QTest.mouseClick(navigation.tree.viewport(), Qt.MouseButton.LeftButton,
                     pos=navigation.tree.visualItemRect(target).center())
    settle(app)
    assert navigation.current_page == key
    assert navigation.pages[key].isVisible()
    assert not navigation.tree.isVisible() and not navigation.scrim.isVisible()
    assert navigation.sidebar_toggle.isVisible()


def test_narrow_drawer_accepts_the_current_page_with_enter(rig, app, monkeypatch):
    panel, _ = rig.fresh()
    monkeypatch.setattr(panel, "screen_geometry", lambda *_: QRect(0, 0, 800, 700))
    panel.open_settings_panel()
    navigation = panel.settings_navigation
    QTest.mouseClick(navigation.sidebar_toggle, Qt.MouseButton.LeftButton)
    settle(app)
    assert navigation.tree.isVisible() and navigation.current_page == "general"
    QTest.keyClick(navigation.tree, Qt.Key.Key_Return)
    settle(app)
    assert not navigation.tree.isVisible() and not navigation.scrim.isVisible()
    assert navigation.current_page == "general"
    assert navigation.sidebar_toggle.hasFocus()


def test_navigation_icons_follow_theme_for_expanded_collapsed_and_checked_items(rig, app, monkeypatch):
    from PyQt6.QtCore import QSize
    from PyQt6.QtGui import QColor, QIcon
    panel, _ = rig.fresh()
    monkeypatch.setattr(panel, "screen_geometry", lambda *_: QRect(0, 0, 1920, 900))
    panel.open_settings_panel()
    navigation = panel.settings_navigation
    QTest.mouseClick(navigation.sidebar_toggle, Qt.MouseButton.LeftButton)
    group = navigation._items["general"].parent().text(0)
    QTest.mouseClick(navigation._rail_buttons[group], Qt.MouseButton.LeftButton)
    settle(app)
    for theme_name in ("dark", "light"):
        panel.theme_name = theme_name
        panel.theme = panel.theme_for(theme_name, panel.color_scheme, panel.custom_color_schemes)
        panel.apply_theme()
        settle(app)
        action = next(action for action in navigation.group_menu.actions() if action.data() == "general")
        icons = ((navigation.sidebar_toggle.icon(), QIcon.State.Off, "text"),
                 (navigation._groups[group].icon(0), QIcon.State.On, "text"),
                 (navigation._rail_buttons[group].icon(), QIcon.State.On, "active_text"),
                 (action.icon(), QIcon.State.On, "text"))
        for icon, state, role in icons:
            pixels = icon.pixmap(QSize(20, 20), QIcon.Mode.Normal, state).toImage()
            expected = QColor(panel.theme[role])
            # Small antialiased strokes need not contain a fully opaque pixel.
            opaque = [pixels.pixelColor(x, y) for x in range(pixels.width())
                      for y in range(pixels.height()) if pixels.pixelColor(x, y).alpha() > 128]
            assert opaque and all(
                max(abs(actual - target) for actual, target in zip(color.getRgb()[:3], expected.getRgb()[:3])) <= 2
                for color in opaque), (theme_name, state, role)


def test_initial_dark_navigation_icons_survive_native_palette_polish(rig, app, monkeypatch):
    from PyQt6.QtCore import QSize
    from PyQt6.QtGui import QColor, QIcon, QPalette

    panel, _ = rig.fresh()
    panel.theme_name = 'dark'
    panel.theme = panel.theme_for('dark', panel.color_scheme, panel.custom_color_schemes)
    panel.apply_theme()
    monkeypatch.setattr(panel, 'screen_geometry', lambda *_: QRect(0, 0, 1920, 900))
    panel.open_settings_panel()
    navigation = panel.settings_navigation
    # A native Windows style can polish/reset QWidget's inherited palette after
    # initial construction. QSS still draws the configured dark background.
    native = QPalette(navigation.palette())
    native.setColor(QPalette.ColorRole.Text, QColor('#000000'))
    navigation.setPalette(native)
    navigation.hide()
    navigation.show()
    settle(app)
    group = navigation.tree.topLevelItem(1)
    for icon in (navigation.sidebar_toggle.icon(), group.icon(0),
                 navigation._items['appearance'].icon(0)):
        pixels = icon.pixmap(QSize(20, 20), QIcon.Mode.Normal, QIcon.State.Off).toImage()
        expected = QColor(panel.theme['text'])
        opaque = [pixels.pixelColor(x, y) for x in range(pixels.width())
                  for y in range(pixels.height()) if pixels.pixelColor(x, y).alpha() > 128]
        assert opaque and all(
            max(abs(a - b) for a, b in zip(color.getRgb()[:3], expected.getRgb()[:3])) <= 2
            for color in opaque)


@pytest.mark.parametrize('hit', ['heading', 'arrow'])
def test_group_click_toggles_once_without_changing_settings_page(rig, app, monkeypatch, hit):
    panel, _ = rig.fresh()
    monkeypatch.setattr(panel, 'screen_geometry', lambda *_: QRect(0, 0, 1920, 900))
    panel.open_settings_panel()
    navigation = panel.settings_navigation
    group = navigation.tree.topLevelItem(0)
    before = panel.collect_settings()
    for expected in (False, True):
        rect = navigation.tree.visualItemRect(group)
        point = rect.center() if hit == 'heading' else QPoint(rect.left() - 5, rect.center().y())
        QTest.mouseClick(navigation.tree.viewport(), Qt.MouseButton.LeftButton, pos=point)
        settle(app)
        assert group.isExpanded() == expected
        assert navigation.current_page == 'general'
        assert navigation.pages['general'].isVisible()
    assert panel.collect_settings() == before


def test_groups_start_compact_and_support_keyboard_folding(rig, app, monkeypatch):
    panel, _ = rig.fresh()
    monkeypatch.setattr(panel, 'screen_geometry', lambda *_: QRect(0, 0, 1920, 900))
    panel.open_settings_panel()
    tree = panel.settings_navigation.tree
    assert [tree.topLevelItem(i).isExpanded() for i in range(4)] == [True, False, False, False]
    group = tree.topLevelItem(1)
    tree.setCurrentItem(group)
    tree.setFocus()
    for key, expanded in ((Qt.Key.Key_Space, True), (Qt.Key.Key_Return, False),
                          (Qt.Key.Key_Right, True), (Qt.Key.Key_Left, False)):
        QTest.keyClick(tree, key)
        settle(app)
        assert group.isExpanded() == expanded
        assert panel.settings_navigation.current_page == 'general'


def test_folded_groups_and_page_scroll_survive_reopen_and_screen_changes(rig, app, monkeypatch):
    panel, _ = rig.fresh()
    screen = [QRect(0, 0, 1920, 450)]
    monkeypatch.setattr(panel, 'screen_geometry', lambda *_: QRect(screen[0]))
    panel.open_settings_panel()
    navigation = panel.settings_navigation
    navigation.select_page('document')
    settle(app)
    bar = navigation.scroll.verticalScrollBar()
    assert bar.maximum() > 80
    bar.setValue(80)
    group = navigation.tree.currentItem().parent()
    QTest.mouseClick(navigation.tree.viewport(), Qt.MouseButton.LeftButton,
                     pos=navigation.tree.visualItemRect(group).center())
    settle(app)
    assert not group.isExpanded()
    panel.settings_panel.hide()
    panel.open_settings_panel()
    settle(app)
    assert not group.isExpanded() and bar.value() == 80
    for width in (800, 1920):
        screen[0] = QRect(0, 0, width, 450)
        panel.reposition_settings_panel()
        settle(app)
        assert not group.isExpanded()
        assert navigation.current_page == 'document'
        assert bar.value() == 80


def test_reveal_expands_the_current_pages_folded_group(rig, app, monkeypatch):
    panel, _ = rig.fresh()
    monkeypatch.setattr(panel, 'screen_geometry', lambda *_: QRect(0, 0, 1920, 900))
    panel.open_settings_panel()
    panel.open_handwriting_ocr_settings()
    navigation = panel.settings_navigation
    group = navigation.tree.currentItem().parent()
    group.setExpanded(False)
    panel.open_handwriting_ocr_settings()
    settle(app)
    assert navigation.current_page == 'handwriting'
    assert group.isExpanded()
    assert navigation.tree.currentItem().data(0, Qt.ItemDataRole.UserRole) == 'handwriting'
    assert panel.handwriting_settings_widget.install_button.isVisible()


def test_teaching_reveals_smart_shapes_and_document_pages(rig, app):
    from teaching.interface_actions import reveal_interface_target
    panel, _ = rig.fresh()
    reveal_interface_target(panel, "settings.timer_volume")
    settle(app)
    assert panel.settings_navigation.current_page == "document"
    assert panel.document_preferences.volume_slider.isVisible()


@pytest.mark.parametrize("language", ("zh", "zh_TW", "en"))
@pytest.mark.parametrize("screen_width", [800, 1920])
def test_translated_categories_and_all_pages_fit_with_rail_or_minimal_navigation(rig, app, monkeypatch, language, screen_width):
    import i18n
    from wrapping_controls import WrappingButton, WrappingCheckBox
    monkeypatch.setattr(i18n, "CURRENT", language)
    monkeypatch.setattr(rig.main, "CURRENT", language)
    panel, _ = rig.fresh()
    monkeypatch.setattr(panel, "screen_geometry", lambda *_: QRect(0, 0, screen_width, 700))
    panel.open_settings_panel()
    navigation = panel.settings_navigation
    if screen_width >= 1100:
        assert navigation.sidebar_toggle.accessibleName() == i18n.tr("settings_sidebar_collapse")
        QTest.mouseClick(navigation.sidebar_toggle, Qt.MouseButton.LeftButton)
        assert navigation.sidebar_toggle.accessibleName() == i18n.tr("settings_sidebar_expand")
    settle(app)
    assert not navigation.tree.isVisible()
    assert navigation.tree.accessibleName() == i18n.tr("settings_categories")
    assert navigation.rail.isVisible() == (screen_width >= 1100)
    assert navigation.sidebar_toggle.isVisible()
    toggle_rect = QRect(navigation.sidebar_toggle.mapTo(navigation, QPoint()), navigation.sidebar_toggle.size())
    assert not toggle_rect.intersects(navigation.breadcrumb.geometry())
    for key in navigation.pages:
        navigation.select_page(key)
        settle(app)
        assert navigation.rect().contains(navigation.breadcrumb.geometry())
        assert panel.settings_scroll.horizontalScrollBar().maximum() == 0, (language, key)
        assert panel.settings_scroll.widget().width() <= panel.settings_scroll.viewport().width()
        for widget in navigation.pages[key].findChildren((WrappingButton, WrappingCheckBox)):
            if widget.isVisible():
                assert widget.height() >= widget.heightForWidth(widget.width()), (language, key, widget.text())
                left = widget.mapTo(navigation.pages[key], QPoint()).x()
                assert 0 <= left and left + widget.width() <= navigation.pages[key].width(), (language, key, widget.text())
