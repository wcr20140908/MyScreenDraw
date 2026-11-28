# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings cards for directly enabling fixed software process names."""
from dataclasses import replace
from collections.abc import Mapping
from PyQt6.QtCore import QFileInfo, QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileIconProvider,
                            QFrame, QHBoxLayout, QLabel, QScrollArea, QSizePolicy,
                            QVBoxLayout, QWidget)
from software_guard import GuardSettings, TARGETS, TARGET_BY_ID
from wrapping_controls import WrappingCheckBox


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
        self.tr = translator or (lambda text: text)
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
                 icon_provider=None, theme=None):
        super().__init__(parent)
        self.tr = translator or (lambda text: text)
        self.confirm_enable = confirm_enable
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
        colors = _colors(theme)
        self.setStyleSheet(f"""
            QWidget#softwareGuardWidget, QWidget#softwareGuardList, QWidget#softwareGuardViewport {{background:{colors['panel']}; color:{colors['text']};}}
            QLabel, QCheckBox {{color:{colors['text']}; background:transparent;}}
            QScrollArea#softwareGuardScroll {{border:none; background:{colors['panel']};}}
        """)
        for card in self.cards.values():
            card.apply_theme(theme)

    def _confirm(self, target):
        return (self.confirm_enable(target) is True if self.confirm_enable is not None
                else bool(target.executables))

    def value(self):
        return GuardSettings(frozenset(key for key, card in self.cards.items() if card.value()),
                             False,
                             {"hite_annotation": "annotation"} if self.annotation_checkbox.isChecked() else {}).to_value()

    def set_value(self, value):
        settings = GuardSettings.from_value(value)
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
        translator = kwargs.get("translator") or (lambda text: text)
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
