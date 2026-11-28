# SPDX-License-Identifier: GPL-3.0-or-later
"""Compact controls preserve complete translated labels and their click behavior."""
import pytest
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QScrollArea, QStyleOptionButton, QVBoxLayout, QWidget

from wrapping_controls import WrappingButton, WrappingCheckBox


@pytest.mark.parametrize("control", [WrappingButton, WrappingCheckBox])
@pytest.mark.parametrize("width", [148, 322])
@pytest.mark.parametrize("label", [
    "Beim Start nie nach Autosave-Wiederherstellung fragen",
    "Не предлагать восстановление автоматически сохранённого документа",
    "在下课期间打开批注前需要先输入密码验证",
])
def test_wrapped_text_fits_and_last_line_is_clickable(control, width, label):
    app = QApplication.instance() or QApplication([])
    window = QScrollArea()
    window.setWidgetResizable(True)
    content = QWidget()
    layout = QVBoxLayout(content)
    button = control(label)
    layout.addWidget(button)
    window.setWidget(content)
    window.setFixedSize(width, 240)
    clicked = []
    button.clicked.connect(lambda: clicked.append(True))
    try:
        window.show()
        app.processEvents()
        assert window.width() == width
        assert button.text() == label
        assert button.minimumSizeHint().width() == 0
        assert button.height() >= button.heightForWidth(button.width())
        option = QStyleOptionButton()
        button.initStyleOption(option)
        contents = button.style().subElementRect(button._contents_element, option, button)
        measured = button.fontMetrics().boundingRect(contents, button._text_flags(), label)
        assert measured.height() <= contents.height()
        QTest.mouseClick(button, Qt.MouseButton.LeftButton,
                         pos=QPoint(button.width() // 2, button.height() - 3))
        assert clicked == [True]
        if isinstance(button, WrappingCheckBox):
            assert button.isChecked()
    finally:
        window.hide()
        window.deleteLater()
