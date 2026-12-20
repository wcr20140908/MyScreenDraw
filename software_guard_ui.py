# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings cards for built-in and explicitly authorized custom process names."""
from dataclasses import replace
from collections.abc import Mapping
from PyQt6.QtCore import QFileInfo, QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileIconProvider,
                            QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
                            QScrollArea, QSizePolicy,
                            QVBoxLayout, QWidget)
from software_guard import (GuardSettings, TARGETS, MAX_CUSTOM_PROCESSES,
                            custom_target, normalize_custom_process_name)
from wrapping_controls import WrappingCheckBox
from localization_guard_copy import SOURCE_KEYS
from i18n import tr


_PRODUCT_NAMES = {
    '希沃白板（5 / 3 / 轻白板）': 'Seewo EasiNote (5 / 3 / Lite)',
    '希沃白板 5C': 'Seewo EasiNote 5C', '希沃视频展台': 'Seewo EasiCamera',
    '希沃品课': 'Seewo Pinco', '鸿合白板': 'HiteTouch Pro', '鸿合轻白板': 'HiteLightBoard',
    'WxBoardMain 白板': 'WxBoardMain', '安道白板': 'AMDOX Whiteboard',
    '安道视频展台': 'AMDOX Booth', '易云视频展台': 'Yiyun Visual Presenter',
    'MAXHUB 白板': 'MAXHUB Whiteboard', '希沃 PPT 工具': 'Seewo PPT Assistant',
    '鸿合屏幕书写': 'HiteAnnotation', '优教通': 'VCOM Teach', '希沃桌面批注': 'Seewo Desktop Annotation',
}


def _translate(text):
    from i18n import CURRENT, _convert_zh_tw
    if text in SOURCE_KEYS:
        return tr(SOURCE_KEYS[text])
    if text not in _PRODUCT_NAMES or CURRENT == 'zh':
        return text
    return _convert_zh_tw(text) if CURRENT == 'zh_TW' else _PRODUCT_NAMES[text]



_LIGHT = {"panel": "#f7f9fb", "card": "#dfe6e9", "text": "#1f2933", "muted": "#52616b",
          "border": "#cfd8dc", "accent": "#009a9a"}
_DARK = {"panel": "#2d3436", "card": "#3d3d3d", "text": "#ffffff", "muted": "#b2bec3",
         "border": "#555555", "accent": "#00cec9"}


def _colors(theme):
    if theme == "dark":
        return dict(_DARK)
    result = dict(_LIGHT)
    if isinstance(theme, Mapping):
        for key in result:
            value = theme.get(key)
            if isinstance(value, str) and QColor(value).isValid():
                result[key] = QColor(value).name()
    return result


def generic_software_icon(accent="#875521", background="#fffdf8"):
    """Our own board glyph; no third-party image files/resources are bundled."""
    pixmap = QPixmap(40, 40)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(background))
    painter.setPen(QPen(QColor(accent), 2))
    painter.drawRoundedRect(5, 7, 30, 23, 4, 4)
    painter.drawLine(14, 35, 26, 35)
    painter.drawLine(20, 30, 20, 35)
    painter.drawLine(11, 23, 17, 17)
    painter.drawLine(17, 17, 22, 21)
    painter.drawLine(22, 21, 29, 13)
    painter.end()
    return pixmap


def verified_software_icon(identity, policy):
    """Optional local Windows-resource icon access, never copy it into the repo.

    Caller supplies an already confirmed snapshot. This affects display only, never
    trusts a discovered image for termination. Invoke on Qt's thread if used.
    """
    if not policy.decide(identity).eligible:
        return QIcon()
    return QFileIconProvider().icon(QFileInfo(identity.image_path))


class SoftwareGuardCard(QFrame):
    changed = pyqtSignal(bool)

    def __init__(self, target, parent=None, *, confirm_enable=None, translator=None,
                 icon_provider=None, theme=None):
        super().__init__(parent)
        self.target = target
        self.confirm_enable = confirm_enable
        self.tr = translator or _translate
        self._value = False
        colors = _colors(theme)
        self.setObjectName("softwareGuardCard")
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 12, 14, 12)
        row.setSpacing(12)
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(40, 40)
        self.icon_label.setAccessibleName(self.tr("教学软件图标"))
        image = None
        if icon_provider is None:
            from software_guard_icons import software_icon
            icon_provider = software_icon
        if icon_provider:
            try:
                supplied = icon_provider(target)
                if isinstance(supplied, QIcon) and not supplied.isNull():
                    image = supplied.pixmap(40, 40)
                elif isinstance(supplied, QPixmap) and not supplied.isNull():
                    image = supplied.scaled(40, 40, Qt.AspectRatioMode.KeepAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation)
            except Exception:
                pass  # optional icon failures never display internal errors/paths
        if image is None or image.isNull():
            from software_guard_icons import software_icon
            image = software_icon(target).pixmap(40, 40)
        self._uses_generic_icon = image.isNull()
        if self._uses_generic_icon:
            image = generic_software_icon(colors["accent"], colors["card"])
        self.icon_label.setPixmap(image)
        row.addWidget(self.icon_label)
        labels = QVBoxLayout()
        labels.setSpacing(4)
        self.name_label = QLabel(self.tr(target.name))
        self.name_label.setTextFormat(Qt.TextFormat.PlainText)
        font = self.name_label.font()
        font.setBold(True)
        self.name_label.setFont(font)
        self.name_label.setWordWrap(True)
        self.name_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.description_label = QLabel(" / ".join(target.executables))
        self.description_label.setObjectName("guardDescription")
        self.description_label.setTextFormat(Qt.TextFormat.PlainText)
        self.description_label.setWordWrap(True)
        self.description_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        labels.addWidget(self.name_label)
        labels.addWidget(self.description_label)
        row.addLayout(labels, 1)
        self.checkbox = QCheckBox(self.tr("启用"))
        self.checkbox.setAccessibleName(self.tr(target.name) + " · " + self.tr("启用冲突处理"))
        self.checkbox.setToolTip(self.tr("自动结束对应进程"))
        self.checkbox.setEnabled(bool(target.executables))
        self.checkbox.toggled.connect(self._toggled)
        row.addWidget(self.checkbox)
        self.apply_theme(theme)

    def apply_theme(self, theme):
        colors = _colors(theme)
        self.setStyleSheet(f"""
            QFrame#softwareGuardCard {{background:{colors['card']}; border:1px solid {colors['border']}; border-radius:12px;}}
            QLabel {{color:{colors['text']}; border:none; background:transparent;}}
            QLabel#guardDescription {{color:{colors['muted']};}}
            QCheckBox {{color:{colors['text']}; spacing:8px; background:transparent;}}
            QCheckBox::indicator {{width:22px; height:22px; border:2px solid {colors['accent']}; border-radius:5px; background:{colors['card']};}}
            QCheckBox::indicator:checked {{background:{colors['accent']};}}
            QCheckBox:focus {{outline:2px solid {colors['accent']};}}
        """)
        if self._uses_generic_icon:
            self.icon_label.setPixmap(generic_software_icon(colors["accent"], colors["card"]))

    def value(self):
        return self._value

    def set_value(self, value):
        if type(value) is not bool:
            raise ValueError("explicit_boolean_required")
        self._value = value
        with QSignalBlocker(self.checkbox):
            self.checkbox.setChecked(value)

    def _toggled(self, checked):
        if checked == self._value:
            return
        if checked:
            try:
                accepted = self.confirm_enable(self.target) is True if self.confirm_enable else bool(self.target.executables)
            except Exception:
                accepted = False
            if not accepted:
                self.set_value(False)
                return
        self._value = checked
        self.changed.emit(checked)


class SoftwareGuardWidget(QWidget):
    changed = pyqtSignal(object)

    def __init__(self, parent=None, *, value=None, confirm_enable=None, translator=None,
                 icon_provider=None, theme=None, manage_window=None, unmanage_window=None):
        super().__init__(parent)
        self.tr = translator or _translate
        self.confirm_enable = confirm_enable
        self.manage_window, self.unmanage_window = manage_window, unmanage_window
        self._custom_confirmation = None
        self.setObjectName("softwareGuardWidget")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 8, 0, 0)
        title = QLabel(self.tr("进程查杀"))
        title.setTextFormat(Qt.TextFormat.PlainText)
        font = title.font()
        font.setBold(True)
        font.setPointSize(font.pointSize() + 2)
        title.setFont(font)
        layout.addWidget(title)
        hint = QLabel(self.tr("勾选后自动结束对应进程，并打开本软件白板。全部默认关闭。"))
        hint.setTextFormat(Qt.TextFormat.PlainText)
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.scroll = scroll = QScrollArea()
        scroll.setObjectName("softwareGuardScroll")
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.viewport().setObjectName("softwareGuardViewport")
        self.content = content = QWidget()
        content.setObjectName("softwareGuardList")
        cards_layout = QVBoxLayout(content)
        cards_layout.setContentsMargins(0, 0, 0, 0)
        cards_layout.setSpacing(10)
        self._theme = theme
        self.custom_cards = {}
        custom_title = QLabel(self.tr("自定义进程名"))
        custom_title.setTextFormat(Qt.TextFormat.PlainText)
        cards_layout.addWidget(custom_title)
        self.custom_warning = QLabel(self.tr(
            "警告：启用后会强制结束当前用户会话中所有同名进程，未保存的内容可能丢失。"
            "请核对任务管理器中的 .exe 名称；系统进程、本程序和 PowerPoint 不允许添加。新增项默认关闭。"))
        self.custom_warning.setTextFormat(Qt.TextFormat.PlainText)
        self.custom_warning.setWordWrap(True)
        cards_layout.addWidget(self.custom_warning)
        entry = QHBoxLayout()
        self.custom_name_edit = QLineEdit()
        self.custom_name_edit.setPlaceholderText(self.tr("例如 ClassroomBoard.exe"))
        self.custom_name_edit.setAccessibleName(self.tr("自定义进程名（含 .exe）"))
        self.custom_name_edit.setMaxLength(120)
        self.custom_add_button = QPushButton(self.tr("添加"))
        self.custom_add_button.clicked.connect(self._add_custom)
        self.custom_name_edit.returnPressed.connect(self._add_custom)
        entry.addWidget(self.custom_name_edit, 1)
        entry.addWidget(self.custom_add_button)
        cards_layout.addLayout(entry)
        self.custom_feedback = QLabel()
        self.custom_feedback.setTextFormat(Qt.TextFormat.PlainText)
        self.custom_feedback.setWordWrap(True)
        self.custom_feedback.hide()
        cards_layout.addWidget(self.custom_feedback)
        self.custom_layout = QVBoxLayout()
        self.custom_layout.setContentsMargins(0, 0, 0, 0)
        cards_layout.addLayout(self.custom_layout)
        self.cards = {}
        kwargs = dict(confirm_enable=self._confirm, translator=self.tr, icon_provider=icon_provider, theme=theme)
        for target in TARGETS:
            if not target.executables or target.id in {"seewo_whiteboard3", "seewo_light_whiteboard"}:
                continue
            if target.id == "seewo_whiteboard5":
                target = replace(target, name="希沃白板（5 / 3 / 轻白板）")
            card = SoftwareGuardCard(target, **kwargs)
            card.changed.connect(self._edited)
            cards_layout.addWidget(card)
            self.cards[target.id] = card
        self.annotation_checkbox = WrappingCheckBox(self.tr("鸿合屏幕书写结束后改为批注"))
        self.annotation_checkbox.setAccessibleName(self.tr("鸿合屏幕书写处理后模式"))
        self.annotation_checkbox.toggled.connect(self._edited)
        cards_layout.addWidget(self.annotation_checkbox)
        cards_layout.addStretch()
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)
        self.set_value(value)
        self.apply_theme(theme)

    def apply_theme(self, theme):
        self._theme = theme
        colors = _colors(theme)
        self.setStyleSheet(f"""
            QWidget#softwareGuardWidget, QWidget#softwareGuardList, QWidget#softwareGuardViewport {{background:{colors['panel']}; color:{colors['text']};}}
            QLabel, QCheckBox {{color:{colors['text']}; background:transparent;}}
            QScrollArea#softwareGuardScroll {{border:none; background:{colors['panel']};}}
        """)
        for card in (*self.cards.values(), *self.custom_cards.values()):
            card.apply_theme(theme)

    def _confirm_custom(self, target):
        # Custom names need their own warning even when built-in entries are direct toggles.
        box = QMessageBox(QMessageBox.Icon.Warning, self.tr("启用自定义进程查杀"),
            self.tr("将持续强制结束当前用户会话中所有同名进程：") + "\n\n" + target.name + "\n\n" +
            self.tr("这些程序未保存的内容可能永久丢失，也可能影响其他软件。确认名称无误后再启用；取消可保持关闭。"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, self)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.button(QMessageBox.StandardButton.Yes).setText(self.tr("确认风险并启用"))
        box.button(QMessageBox.StandardButton.Cancel).setText(self.tr("取消"))
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        box.setEscapeButton(QMessageBox.StandardButton.Cancel)
        self._custom_confirmation = box
        try:
            if self.manage_window is not None:
                self.manage_window(box)
            return box.exec() == QMessageBox.StandardButton.Yes
        finally:
            self._custom_confirmation = None
            if self.unmanage_window is not None:
                self.unmanage_window(box)
            box.deleteLater()

    def hideEvent(self, event):
        if self._custom_confirmation is not None:
            self._custom_confirmation.reject()
        super().hideEvent(event)

    def _append_custom(self, name, enabled=False):
        card = SoftwareGuardCard(custom_target(name), confirm_enable=self._confirm_custom,
                                 translator=self.tr, theme=self._theme)
        remove = QPushButton(self.tr("移除"))
        remove.setAccessibleName(self.tr("移除自定义进程") + " " + name)
        remove.clicked.connect(lambda _=False, name=name: self._remove_custom(name))
        card.layout().addWidget(remove)
        card.changed.connect(self._edited)
        card.set_value(enabled)
        self.custom_cards[name] = card
        self.custom_layout.addWidget(card)

    def _add_custom(self):
        try:
            name = normalize_custom_process_name(self.custom_name_edit.text())
            if name in self.custom_cards:
                raise ValueError("duplicate_process_name")
            if len(self.custom_cards) >= MAX_CUSTOM_PROCESSES:
                raise ValueError("too_many_custom_processes")
        except ValueError as error:
            messages = {
                "invalid_process_name": "请输入单个完整 .exe 名称，不要填写路径、通配符或命令参数。",
                "protected_process_name": "此名称受保护，不能添加：系统进程、本程序、Python 或 PowerPoint。",
                "built_in_process_name": "此进程已包含在内置列表中，请使用对应开关。",
                "duplicate_process_name": "此进程名已经添加。",
                "too_many_custom_processes": "最多添加 32 个自定义进程，请先移除不再使用的条目。",
            }
            self.custom_feedback.setText(self.tr(messages[str(error)]))
            self.custom_feedback.show()
            return
        self._append_custom(name)
        self.custom_name_edit.clear()
        self.custom_feedback.setText(self.tr("已添加，当前关闭。核对名称后勾选启用。"))
        self.custom_feedback.show()
        self._edited()

    def _remove_custom(self, name):
        card = self.custom_cards.pop(name)
        self.custom_layout.removeWidget(card)
        card.hide()
        card.deleteLater()
        self._edited()

    def _confirm(self, target):
        return (self.confirm_enable(target) is True if self.confirm_enable is not None
                else bool(target.executables))

    def value(self):
        return GuardSettings(frozenset(key for key, card in self.cards.items() if card.value()),
                             False,
                             {"hite_annotation": "annotation"} if self.annotation_checkbox.isChecked() else {},
                             {name: card.value() for name, card in self.custom_cards.items()}).to_value()

    def set_value(self, value):
        settings = GuardSettings.from_value(value)
        for card in self.custom_cards.values():
            self.custom_layout.removeWidget(card)
            card.hide()
            card.deleteLater()
        self.custom_cards.clear()
        for name, enabled in settings.custom_processes.items():
            self._append_custom(name, enabled)
        for key, card in self.cards.items():
            card.set_value(key in settings.enabled)
        seewo_enabled = settings.continuous_seewo5 or bool(settings.enabled & {
            "seewo_whiteboard5", "seewo_whiteboard3", "seewo_light_whiteboard"})
        self.cards["seewo_whiteboard5"].set_value(seewo_enabled)
        with QSignalBlocker(self.annotation_checkbox):
            self.annotation_checkbox.setChecked(settings.mode_for("hite_annotation") == "annotation")

    def _edited(self, *_):
        self.changed.emit(self.value())


class SoftwareGuardDialog(QDialog):
    changed = pyqtSignal(object)

    def __init__(self, parent=None, **kwargs):
        super().__init__(parent)
        translator = kwargs.get("translator") or _translate
        self.setWindowTitle(translator("进程查杀"))
        self.resize(640, 740)
        layout = QVBoxLayout(self)
        self.widget = SoftwareGuardWidget(self, **kwargs)
        self.widget.changed.connect(self.changed)
        layout.addWidget(self.widget)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def value(self):
        return self.widget.value()

    def set_value(self, value):
        self.widget.set_value(value)
