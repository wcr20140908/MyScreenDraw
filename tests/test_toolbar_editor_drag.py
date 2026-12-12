# SPDX-License-Identifier: GPL-3.0-or-later
"""Card drag must change the saved model order, not just icon positions."""
import pytest
from PyQt6.QtCore import QMimeData, QPointF, Qt
from PyQt6.QtGui import QDropEvent
from PyQt6.QtWidgets import QApplication, QLabel
import main
from toolbar_layout import KEYS
from test_toolbar_layout_profiles import _editor


class InternalDrop(QDropEvent):
    def __init__(self, choices, point, mime):
        super().__init__(QPointF(point), Qt.DropAction.MoveAction, mime,
                         Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        self.choices = choices

    def source(self):
        return self.choices


@pytest.mark.parametrize("profile", ["expanded", "mouse"])
@pytest.mark.parametrize("source_row,target_row,after", [(0, 4, True), (4, 0, False)])
def test_drag_reorders_cards_saved_value_and_preview(profile, source_row, target_row, after):
    app = QApplication.instance() or QApplication([])
    editor = _editor({"expanded": list(KEYS), "mouse": list(KEYS)})
    try:
        editor.show()
        editor.tabs.setCurrentIndex(0 if profile == "expanded" else 1)
        app.processEvents()
        choices = editor.lists[profile]
        source = choices.item(source_row)
        key = source.data(Qt.ItemDataRole.UserRole)
        check = source.checkState()
        before = editor.value()[profile]
        other = editor.value()["mouse" if profile == "expanded" else "expanded"]
        mime = QMimeData()
        mime.setData("application/x-myscreendraw-toolbar-key", key.encode())
        rect = choices.visualItemRect(choices.item(target_row))
        point = rect.center()
        point.setX(rect.right() - 3 if after else rect.left() + 3)
        event = InternalDrop(choices, point, mime)
        choices.dropEvent(event)
        app.processEvents()
        expected = list(before)
        expected.pop(source_row)
        destination = target_row + int(after)
        destination -= int(source_row < destination)
        expected.insert(destination, key)
        assert event.isAccepted()
        assert editor.value()[profile] == expected
        assert source.checkState() == check
        assert choices.currentItem() is source
        assert editor.value()["mouse" if profile == "expanded" else "expanded"] == other
        preview = editor.previews[profile]
        assert [preview.itemAt(i).widget().text() for i in range(preview.count())] == [
            editor._translate(editor._actions[k][2]) for k in expected]
    finally:
        editor.hide()
        editor.deleteLater()
        app.processEvents()


def test_settings_no_longer_query_or_display_uiaccess(monkeypatch):
    import ui_access
    app = QApplication.instance() or QApplication([])
    previous = set(app.topLevelWidgets())
    monkeypatch.setattr(ui_access, "is_enabled", lambda: pytest.fail("UIAccess is not a user setting"))
    try:
        panel = main.ControlPanel()
        panel.canvas = main.DrawingCanvas(panel)
        panel.build_settings_panel()
        labels = panel.settings_panel.findChildren(QLabel)
        assert not any("uiaccess" in label.text().lower() for label in labels)
        assert not hasattr(panel, "uiaccess_status_label")
    finally:
        from conftest import _dispose_offscreen_widgets
        _dispose_offscreen_widgets(app, set(app.topLevelWidgets()) - previous)


@pytest.mark.parametrize("cancelled", [False, True])
def test_native_drag_keeps_checkbox_state_and_clears_click_tracking(monkeypatch, cancelled):
    import toolbar_layout
    from PyQt6.QtTest import QTest
    app = QApplication.instance() or QApplication([])
    editor = _editor({"mouse": list(KEYS)})
    try:
        editor.show()
        editor.tabs.setCurrentIndex(1)
        app.processEvents()
        choices = editor.lists["mouse"]
        item = choices.item(4)
        rect = choices.visualItemRect(item)
        QTest.mousePress(choices.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
        original = editor.value()
        original_check = item.checkState()
        calls = []

        class NativeDrag:
            def __init__(self, source):
                assert source is choices
            def setMimeData(self, mime):
                self.mime = mime
            def setPixmap(self, pixmap):
                assert not pixmap.isNull()
            def setHotSpot(self, point):
                pass
            def exec(self, action):
                calls.append(action)
                if not cancelled:
                    target = choices.visualItemRect(choices.item(0))
                    event = InternalDrop(choices, target.topLeft() + (target.center() - target.topLeft()) / 2, self.mime)
                    choices.dropEvent(event)
                    assert event.isAccepted()
                return Qt.DropAction.IgnoreAction if cancelled else Qt.DropAction.MoveAction

        monkeypatch.setattr(toolbar_layout, "QDrag", NativeDrag)
        choices.startDrag(Qt.DropAction.MoveAction)
        assert calls == [Qt.DropAction.MoveAction]
        assert choices._pressed_item is None
        assert choices._pressed_state is None
        assert item.checkState() == original_check
        if cancelled:
            assert editor.value() == original
        else:
            assert editor.value()["mouse"][0] == item.data(Qt.ItemDataRole.UserRole)
    finally:
        editor.hide()
        editor.deleteLater()
        app.processEvents()
