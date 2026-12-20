# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit profile capture, difference confirmation, import/export and one-step undo."""
import copy
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QMessageBox, QVBoxLayout)
from classroom_profiles import differences, normalize_document, normalize_settings, read_profiles, write_profiles
from wrapping_controls import WrappingButton


# Display names only: profile files and their schema remain unchanged.
_PROFILE_LABELS = {
    "theme": ("theme",), "color_scheme": ("color_scheme",),
    "pen_style": ("pen_defaults_tool",), "board_style": ("whiteboard",),
    "orientation": ("orientation",), "eraser_type": ("eraser",),
    "toolbar_material": ("material_title",),
    "pen_width": ("pen", "width"), "eraser_size": ("eraser", "width"),
    "marker_width": ("marker", "width"), "marker_alpha_pct": ("marker", "pen_defaults_alpha_pct"),
    "laser_width": ("laser", "width"), "calligraphy_angle": ("pen_defaults_calligraphy_angle",),
    "text_font_size": ("profile_text_size",),
    "whiteboard_auto_pen": ("page_pen_return",), "submenu_animations_enabled": ("submenu_animations",),
    "pen_color": ("pen", "pen_defaults_color"), "marker_color": ("marker", "pen_defaults_color"),
    "laser_color": ("laser_color",), "toolbar_layout": ("toolbar_editor_title",),
    "palm_eraser": ("settings_palm_eraser",), "pen_profiles": ("settings_pen_defaults",),
    "color": ("pen_defaults_color",), "width": ("width",), "speed_width": ("pen_defaults_speed_width",),
    "enabled": ("palm_enabled",), "area": ("palm_area",), "sensitivity": ("palm_sensitivity",),
}
_SWITCH_KEYS = {"smart_shapes": "smart_shapes", "smart_multitouch": "multitouch", "speed_width": "speed_width"}
_ENUM_KEYS = {"theme": {"light": "light_theme", "dark": "dark_theme"},
              "board_style": {"WHITE": "board_white", "BLACK": "board"},
              "eraser_type": {"CIRCLE": "eraser_circle", "STROKE": "eraser_stroke"}}
_ENUM_PREFIXES = {"pen_style": "pen_defaults_style_", "color_scheme": "color_scheme_",
                  "orientation": "orient_", "toolbar_material": "material_",
                  "area": "palm_area_", "sensitivity": "palm_sensitivity_"}
_TOOLBAR_LABELS = {"mode": "mouse", "pen": "annotate", "folder": "file", "board_style": "board"}


class ClassProfilesDialog(QDialog):
    def __init__(self, panel, translate, translate_format):
        super().__init__(panel)
        self.panel, self.tr, self.trf = panel, translate, translate_format
        self.data = panel.classroom_profiles()
        self.setWindowTitle(translate("class_profiles"))
        self.resize(650, 540)
        self.setStyleSheet(f"QDialog {{background:{panel.theme['panel']}; color:{panel.theme['text']};}} QLabel {{color:{panel.theme['text']};}}")
        layout = QVBoxLayout(self)
        hint = QLabel(translate("profiles_hint"))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.list = QListWidget()
        self.list.setAccessibleName(translate("class_profiles"))
        self.list.currentRowChanged.connect(self.selection_changed)
        layout.addWidget(self.list)
        self.name_edit = QLineEdit()
        self.name_edit.setMaxLength(80)
        self.name_edit.setPlaceholderText(translate("profile_name"))
        self.name_edit.setAccessibleName(translate("profile_name"))
        layout.addWidget(self.name_edit)
        self.preview = QLabel()
        self.preview.setTextFormat(Qt.TextFormat.PlainText)
        self.preview.setWordWrap(True)
        self.preview.setMaximumHeight(180)
        layout.addWidget(self.preview)
        for choices in ((("profile_save", self.save_current), ("profile_apply", self.apply_selected), ("profile_undo", self.undo_switch)),
                        (("profile_delete", self.delete_selected), ("profile_import", self.import_profiles), ("profile_export", self.export_profiles))):
            row = QHBoxLayout()
            for key, action in choices:
                button = WrappingButton(translate(key))
                button.setAccessibleName(translate(key))
                button.clicked.connect(action)
                row.addWidget(button)
            layout.addLayout(row)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.refresh()

    def refresh(self):
        row = self.list.currentRow()
        self.list.blockSignals(True)
        self.list.clear()
        self.list.addItems([profile["name"] for profile in self.data["profiles"]])
        self.list.blockSignals(False)
        self.list.setCurrentRow(min(max(row, 0), self.list.count()-1))
        self.selection_changed(self.list.currentRow())

    def selection_changed(self, row):
        if not 0 <= row < len(self.data["profiles"]):
            self.preview.clear()
            return
        profile = self.data["profiles"][row]
        self.name_edit.setText(profile["name"])
        changes = differences(self.panel.collect_settings(), profile["settings"])
        lines = [self._preview_line(key, before, after) for key, (before, after) in changes.items()]
        self.preview.setText(self.tr("profile_preview")+"\n"+"\n".join(lines)[:2500])

    def _preview_label(self, key):
        return " · ".join(self.tr(label) for label in _PROFILE_LABELS[key])

    def _preview_value(self, key, value):
        if value is None:
            return self.tr("profile_value_unset")
        if isinstance(value, bool):
            return self.tr("profile_value_on" if value else "profile_value_off")
        if key == "toolbar_layout":
            return "; ".join(self.tr("toolbar_" + state) + ": " + ", ".join(
                self.tr(_TOOLBAR_LABELS.get(action, action)) for action in actions)
                for state, actions in value.items())
        if key == "pen_profiles":
            return "; ".join(self.tr("pen_defaults_style_" + style) + ": " + self._preview_value("preset", preset)
                             for style, preset in value.items())
        if isinstance(value, dict):
            return "; ".join(self._preview_label(field) + ": " + self._preview_value(field, item)
                             for field, item in value.items())
        if key in _ENUM_KEYS:
            return self.tr(_ENUM_KEYS[key][value])
        if key in _ENUM_PREFIXES:
            return self.tr(_ENUM_PREFIXES[key] + value)
        # Numbers, color codes and user-authored values are not interface copy.
        return str(value)

    def _preview_line(self, key, before, after):
        if key in _SWITCH_KEYS:
            prefix = _SWITCH_KEYS[key]
            state = lambda value: (self.tr("profile_value_unset") if value is None
                                   else self.tr(prefix + ("_on" if value else "_off")))
            return state(before) + " → " + state(after)
        if key in ("timer_alarm_volume", "ui_opacity"):
            template = "timer_alarm_volume" if key == "timer_alarm_volume" else "opacity_value"
            state = lambda value: (self.tr("profile_value_unset") if value is None
                                   else self.trf(template, value=value))
            prefix = self.tr("settings_group_interface") + " · " if key == "ui_opacity" else ""
            return prefix + state(before) + " → " + state(after)
        return self._preview_label(key) + ": " + self._preview_value(key, before) + " → " + self._preview_value(key, after)

    def commit(self, data):
        try:
            data = normalize_document(data)
        except ValueError:
            QMessageBox.warning(self, self.tr("class_profiles"), self.tr("profile_invalid"))
            return False
        if not self.panel.store_classroom_profiles(data):
            return False  # Persistent non-modal health warning already explains the write failure.
        self.data = data
        self.refresh()
        return True

    def save_current(self):
        name = self.name_edit.text().strip()
        data = copy.deepcopy(self.data)
        item = {"name": name, "settings": normalize_settings(self.panel.collect_settings())}
        matching = next((i for i,p in enumerate(data["profiles"]) if p["name"] == name), None)
        if matching is not None:
            if QMessageBox.question(self, self.tr("class_profiles"), self.tr("profile_save_confirm")) != QMessageBox.StandardButton.Yes:
                return
            data["profiles"][matching] = item
        else:
            data["profiles"].append(item)
        self.commit(data)

    def apply_selected(self):
        row = self.list.currentRow()
        if not 0 <= row < len(self.data["profiles"]):
            return
        self.selection_changed(row)
        if QMessageBox.question(self, self.tr("class_profiles"), self.preview.text()) == QMessageBox.StandardButton.Yes:
            self.panel.apply_classroom_profile(self.data["profiles"][row]["settings"])
            self.selection_changed(row)

    def undo_switch(self):
        self.panel.undo_classroom_profile()
        self.selection_changed(self.list.currentRow())

    def delete_selected(self):
        row = self.list.currentRow()
        if 0 <= row < len(self.data["profiles"]):
            if QMessageBox.question(self, self.tr("class_profiles"), self.tr("profile_delete_confirm")) != QMessageBox.StandardButton.Yes:
                return
            data = copy.deepcopy(self.data)
            del data["profiles"][row]
            self.commit(data)

    def import_profiles(self):
        paths = self.panel.runtime_context.paths
        default = str(paths.data_dir / 'class-profiles.json') if paths.practice else ""
        path, _ = QFileDialog.getOpenFileName(self, self.tr("profile_import"), default, "JSON (*.json)")
        if not path:
            return
        try:
            import main
            data = read_profiles(main.runtime_file_path(path))
        except (OSError, ValueError):
            QMessageBox.warning(self, self.tr("class_profiles"), self.tr("profile_invalid"))
            return
        if QMessageBox.question(self, self.tr("class_profiles"), self.tr("profile_import_confirm")) == QMessageBox.StandardButton.Yes:
            if self.commit(data):
                from teaching.feature_actions import publish
                publish(self.panel, 'profiles.imported', {'saved': True})

    def export_profiles(self):
        paths = self.panel.runtime_context.paths
        default = str(paths.data_dir / 'class-profiles.json') if paths.practice else 'class-profiles.json'
        path, _ = QFileDialog.getSaveFileName(self, self.tr("profile_export"), default, "JSON (*.json)")
        if not path:
            return
        try:
            import main
            write_profiles(main.runtime_file_path(path, write=True), self.data)
            from teaching.feature_actions import publish
            publish(self.panel, 'profiles.exported', {'saved': True})
        except (OSError, ValueError):
            QMessageBox.warning(self, self.tr("class_profiles"), self.tr("save_failed"))
