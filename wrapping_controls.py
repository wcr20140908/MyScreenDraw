# SPDX-License-Identifier: GPL-3.0-or-later
"""Native checkable controls whose labels fit a compact, translated settings page."""
from PyQt6.QtCore import QRect, QSize, Qt
from PyQt6.QtGui import QPalette
from PyQt6.QtWidgets import (QCheckBox, QPushButton, QSizePolicy, QStyle,
                            QStyleOptionButton, QStylePainter)


class _WrappingText:
    _contents_element = None
    _control_element = None
    _text_role = None
    _alignment = Qt.AlignmentFlag.AlignCenter

    def _text_flags(self):
        return (int(QStyle.visualAlignment(self.layoutDirection(), self._alignment))
                | int(Qt.TextFlag.TextWordWrap) | int(Qt.TextFlag.TextWrapAnywhere)
                | int(Qt.TextFlag.TextShowMnemonic))

    def heightForWidth(self, width):
        option = QStyleOptionButton()
        self.initStyleOption(option)
        base_height = super().sizeHint().height()
        option.rect = QRect(0, 0, max(1, width), base_height)
        contents = self.style().subElementRect(self._contents_element, option, self)
        text_rect = self.fontMetrics().boundingRect(
            QRect(0, 0, max(1, contents.width()), 16777215), self._text_flags(), self.text())
        return max(base_height, text_rect.height() + base_height - contents.height())

    def sizeHint(self):
        width = min(380, super().sizeHint().width())
        return QSize(width, self.heightForWidth(width))

    def minimumSizeHint(self):
        return QSize(0, super().sizeHint().height())

    def paintEvent(self, event):
        option = QStyleOptionButton()
        self.initStyleOption(option)
        contents = self.style().subElementRect(self._contents_element, option, self)
        text = option.text
        option.text = ""
        painter = QStylePainter(self)
        painter.setFont(self.font())
        painter.drawControl(self._control_element, option)
        painter.drawItemText(contents, self._text_flags(), option.palette,
                             self.isEnabled(), text, self._text_role)


class WrappingButton(_WrappingText, QPushButton):
    _contents_element = QStyle.SubElement.SE_PushButtonContents
    _control_element = QStyle.ControlElement.CE_PushButton
    _text_role = QPalette.ColorRole.ButtonText

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setAutoDefault(False)
        self.setDefault(False)


class WrappingCheckBox(_WrappingText, QCheckBox):
    _contents_element = QStyle.SubElement.SE_CheckBoxContents
    _control_element = QStyle.ControlElement.CE_CheckBox
    _text_role = QPalette.ColorRole.WindowText
    _alignment = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def hitButton(self, position):
        # Qt's default single-line click rect excludes the wrapped label's last rows.
        return self.rect().contains(position)
