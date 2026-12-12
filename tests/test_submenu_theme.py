# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise rendered submenu colours through repeated live theme changes."""
import pytest
from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QLabel, QPushButton

from test_color_schemes import rig, SCHEMES


SUBMENUS = ('annotate_sub', 'draw_sub', 'eraser_sub', 'shape_sub', 'tools_sub',
            'laser_sub', 'marker_sub', 'magnifier_sub', 'file_sub', 'aid_sub')


@pytest.mark.parametrize('scheme', SCHEMES)
def test_ordinary_submenu_labels_follow_the_same_text_colour_as_controls(rig, scheme):
    create, app = rig
    panel = create()
    panel.set_submenu_animations_enabled(False, persist=False)
    panel.set_color_scheme(scheme, persist=False)
    errors = []
    for mode in ('light', 'dark', 'light'):
        if panel.theme_name != mode:
            panel.toggle_theme()
        for name in SUBMENUS:
            menu = getattr(panel, name)
            panel.show_only_sub(menu)
            app.processEvents()
            image = menu.grab().toImage()
            assert image.pixelColor(image.width() // 2, 4) == QColor(panel.theme['panel'])
            for label in menu.findChildren(QLabel):
                if not label.isEnabled() or not label.text():
                    continue
                actual = label.palette().color(QPalette.ColorRole.WindowText)
                if actual != QColor(panel.theme['text']):
                    errors.append((mode, name, label.text(), actual.name(), panel.theme['text']))
    assert not errors, errors


@pytest.mark.parametrize('scheme', SCHEMES)
def test_hidden_submenu_and_lazy_tool_window_get_current_text_colour(rig, scheme):
    create, app = rig
    panel = create()
    panel.set_color_scheme(scheme, persist=False)
    panel.show_only_sub(None)
    panel.toggle_theme()
    panel._build_text_panel()
    panel.text_panel.show()
    panel.show_only_sub(panel.draw_sub)
    app.processEvents()
    panel.text_panel.grab()
    expected = QColor(panel.theme['text'])
    assert panel.label_w.palette().color(QPalette.ColorRole.WindowText) == expected
    title = panel.text_panel.findChild(QLabel)
    assert title.palette().color(QPalette.ColorRole.WindowText) == expected
    assert panel.text_input.palette().color(QPalette.ColorRole.Text) == expected


def test_selected_tool_keeps_its_own_legible_foreground(rig):
    create, app = rig
    panel = create()
    panel.set_color_scheme('warm_indigo', persist=False)
    for _ in range(2):
        panel.toggle_theme()
        panel.show_only_sub(panel.annotate_sub)
        app.processEvents()
        selected = panel.btn_ann_pen
        assert selected.objectName() == 'ActiveTool'
        selected.grab()
        assert selected.palette().color(QPalette.ColorRole.ButtonText) == QColor(panel.theme['active_text'])
        ordinary = next(b for b in panel.annotate_sub.findChildren(QPushButton)
                        if b.objectName() != 'ActiveTool' and b.isEnabled())
        assert ordinary.palette().color(QPalette.ColorRole.ButtonText) == QColor(panel.theme['text'])


def test_opening_settings_and_reapplying_theme_does_not_restore_previous_colours(rig):
    create, app = rig
    panel = create()
    panel.set_color_scheme('slate_blue', persist=False)
    panel.toggle_theme()
    panel.open_settings_panel()
    panel.apply_theme(relayout=False)
    panel.show_only_sub(panel.annotate_sub)
    app.processEvents()
    label = panel.annotate_sub.findChild(QLabel)
    assert label.palette().color(QPalette.ColorRole.WindowText) == QColor(panel.theme['text'])
    assert panel.btn_ann_pen.palette().color(QPalette.ColorRole.ButtonText) == QColor(panel.theme['active_text'])


def test_new_pen_option_labels_and_colour_scheme_changes_use_current_theme(rig):
    create, app = rig
    panel = create()
    for scheme in ('warm_indigo', 'classic', 'graphite_teal', 'slate_blue'):
        panel.set_color_scheme(scheme, persist=False)
        panel.toggle_theme()
        panel.canvas.pen_style = 'calligraphy'
        panel.update_pen_style_controls()
        panel.show_only_sub(panel.draw_sub)
        app.processEvents()
        for label in (panel.label_w, panel.nib_label):
            assert label.palette().color(QPalette.ColorRole.WindowText) == QColor(panel.theme['text'])


def test_dual_board_hidden_submenus_receive_shared_theme(rig):
    panel = rig[0]()
    panel.open_dual_board()
    workspace = panel.dual_board_window.workspace
    panel.set_color_scheme('warm_indigo', persist=False)
    panel.toggle_theme()
    workspace.sync_shared_preferences()
    for side in workspace.panels.values():
        side.show_only_sub(side.annotate_sub)
        rig[1].processEvents()
        label = side.annotate_sub.findChild(QLabel)
        assert label.palette().color(QPalette.ColorRole.WindowText) == QColor(panel.theme['text'])


def test_custom_scheme_edit_updates_existing_hidden_submenu(rig):
    from test_custom_colors import custom_palette
    panel = rig[0]()
    colors = custom_palette()
    scheme = panel.save_custom_color_scheme('Theme test', colors)
    colors['dark']['text'] = '#fedcba'
    panel.save_custom_color_scheme('Theme test', colors, scheme)
    panel.show_only_sub(panel.draw_sub)
    rig[1].processEvents()
    assert panel.label_w.palette().color(QPalette.ColorRole.WindowText) == QColor('#fedcba')
