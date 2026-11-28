# SPDX-License-Identifier: GPL-3.0-or-later
"""Validated toolbar profiles and a visual draft editor."""
from copy import deepcopy

from PyQt6.QtCore import QMimeData, QPoint, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QDrag
from PyQt6.QtWidgets import (QAbstractItemView, QApplication, QDialog, QDialogButtonBox, QGridLayout,
                            QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                            QPushButton, QTabWidget, QToolButton, QVBoxLayout, QWidget)

KEYS = ('mode', 'pen', 'eraser', 'select', 'text', 'shape', 'tools', 'folder',
        'undo', 'redo', 'clear', 'whiteboard', 'settings', 'close', 'board_style')
REQUIRED = ('mode', 'pen', 'settings')
PROFILES = ('expanded', 'mouse')
MOUSE_DEFAULT = ('mode', 'pen', 'settings', 'close')
# A previous generated default appended the board entry after close. Migrate
# only this exact stock sequence; preserve genuinely customized arrangements.
_LEGACY_REORDERED_DEFAULT = ('mode', 'pen', 'eraser', 'select', 'text', 'shape',
    'tools', 'folder', 'undo', 'redo', 'clear', 'settings', 'close', 'board_style', 'whiteboard')


def normalize_layout(value):
    value = value if isinstance(value, dict) else {}
    result = {}
    for state, default in (('expanded', KEYS), ('mouse', MOUSE_DEFAULT)):
        raw = value.get(state)
        if not isinstance(raw, list):
            raw = default
        if state == 'expanded' and tuple(raw) == _LEGACY_REORDERED_DEFAULT:
            raw = KEYS
        keys = []
        for key in raw:
            if isinstance(key, str) and key in KEYS and key not in keys:
                keys.append(key)
        if state == 'expanded':
            keys.extend(key for key in REQUIRED if key not in keys)
        result[state] = keys
    return result


class ToolbarChoiceList(QListWidget):
    """Whole-card toggles and model-based reordering for the wrapped icon grid."""

    order_changed = pyqtSignal()
    MIME_TYPE = "application/x-myscreendraw-toolbar-key"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pressed_item = None
        self._pressed_state = None
        self._pressed_pos = QPoint()

    def startDrag(self, supported_actions):
        item = self.currentItem()
        if item is None:
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(self.MIME_TYPE, item.data(Qt.ItemDataRole.UserRole).encode("utf-8"))
        drag.setMimeData(mime)
        rect = self.visualItemRect(item)
        drag.setPixmap(self.viewport().grab(rect))
        drag.setHotSpot(self._pressed_pos - rect.topLeft())
        try:
            drag.exec(Qt.DropAction.MoveAction)
        finally:
            self._pressed_item = self._pressed_state = None

    def _accepts_drag(self, event):
        return event.source() is self and event.mimeData().hasFormat(self.MIME_TYPE)

    def dragEnterEvent(self, event):
        if self._accepts_drag(event):
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        if not self._accepts_drag(event):
            event.ignore()
            return
        key = bytes(event.mimeData().data(self.MIME_TYPE)).decode("utf-8", errors="replace")
        source = next((i for i in range(self.count())
                       if self.item(i).data(Qt.ItemDataRole.UserRole) == key), None)
        if source is None:
            event.ignore()
            return
        point = event.position().toPoint()
        target = self.itemAt(point)
        destination = self.count()
        if target is not None:
            destination = self.row(target)
            destination += int(point.x() > self.visualItemRect(target).center().x())
        destination -= int(source < destination)
        if source != destination:
            item = self.takeItem(source)
            self.insertItem(destination, item)
            self.setCurrentItem(item)
            self.order_changed.emit()
        self._pressed_item = self._pressed_state = None
        event.setDropAction(Qt.DropAction.MoveAction)
        event.accept()

    def mousePressEvent(self, event):
        self._pressed_item = self.itemAt(event.position().toPoint())
        self._pressed_state = (self._pressed_item.checkState()
                               if self._pressed_item is not None else None)
        self._pressed_pos = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        item = self.itemAt(event.position().toPoint())
        short_click = ((event.position().toPoint() - self._pressed_pos).manhattanLength()
                       < QApplication.startDragDistance())
        pressed_item, pressed_state = self._pressed_item, self._pressed_state
        self._pressed_item = None
        self._pressed_state = None
        super().mouseReleaseEvent(event)
        if (short_click and item is not None and item is pressed_item
                and item.flags() & Qt.ItemFlag.ItemIsUserCheckable
                and item.checkState() == pressed_state):
            item.setCheckState(Qt.CheckState.Unchecked
                               if pressed_state == Qt.CheckState.Checked
                               else Qt.CheckState.Checked)


class ToolbarLayoutEditor(QDialog):
    """Edit copies; only Save commits. Preview buttons never run drawing actions."""
    def __init__(self, value, actions, theme, translate, parent=None):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        from ui_icons import make_ui_icon
        self._translate = translate
        self._actions = {action[0]: action for action in actions}
        self._draft = normalize_layout(value)
        self.setObjectName('ToolbarLayoutEditor')
        self.setWindowTitle(translate('toolbar_editor_title'))
        self.resize(650, 570)
        self.setStyleSheet(f"""
            QDialog#ToolbarLayoutEditor {{
                background-color: {theme['panel']};
                color: {theme['text']};
                border: 2px solid {theme['accent']};
            }}
            QDialog#ToolbarLayoutEditor QLabel {{
                color: {theme['text']};
                background: transparent;
            }}
            QDialog#ToolbarLayoutEditor QTabWidget::pane {{
                background-color: {theme['frame']};
                border: 1px solid {theme['accent']};
                border-radius: 6px;
            }}
            QDialog#ToolbarLayoutEditor QTabBar::tab {{
                background-color: {theme['button']};
                color: {theme['text']};
                border: 1px solid {theme['accent']};
                padding: 7px 14px;
            }}
            QDialog#ToolbarLayoutEditor QTabBar::tab:selected {{
                background-color: {theme['accent']};
                color: {theme['active_text']};
            }}
            QDialog#ToolbarLayoutEditor QListWidget {{
                background-color: {theme['panel']};
                color: {theme['text']};
                border: 1px solid {theme['accent']};
                outline: none;
            }}
            QDialog#ToolbarLayoutEditor QListWidget::item {{
                background-color: {theme['button']};
                color: {theme['text']};
                border: 1px solid {theme['frame']};
                border-radius: 6px;
                padding: 4px;
                margin: 2px;
            }}
            QDialog#ToolbarLayoutEditor QListWidget::item:hover {{
                background-color: {theme['button_hover']};
                border-color: {theme['accent']};
            }}
            QDialog#ToolbarLayoutEditor QListWidget::item:checked {{
                background-color: {theme['accent']};
                color: {theme['active_text']};
                border: 2px solid {theme['text']};
            }}
            QDialog#ToolbarLayoutEditor QPushButton,
            QDialog#ToolbarLayoutEditor QToolButton {{
                background-color: {theme['button']};
                color: {theme['text']};
                border: 1px solid {theme['accent']};
                border-radius: 6px;
                padding: 6px;
            }}
            QDialog#ToolbarLayoutEditor QPushButton:hover,
            QDialog#ToolbarLayoutEditor QToolButton:hover {{
                background-color: {theme['button_hover']};
            }}
        """)
        layout = QVBoxLayout(self)
        heading = QLabel(translate('toolbar_editor_title'))
        heading.setObjectName('TeachingTitle')
        layout.addWidget(heading)
        description = QLabel(translate('toolbar_editor_hint'))
        description.setWordWrap(True)
        layout.addWidget(description)
        self.tabs = QTabWidget()
        self.lists, self.previews = {}, {}
        for state in PROFILES:
            page = QWidget()
            page.setObjectName('ToolbarProfilePage')
            page_layout = QVBoxLayout(page)
            preview = QWidget()
            preview.setObjectName('ToolbarPreview')
            preview.setStyleSheet(
                f"background-color: {theme['frame']}; color: {theme['text']};"
                f"border: 1px solid {theme['accent']}; border-radius: 6px;")
            preview_layout = QGridLayout(preview)
            page_layout.addWidget(preview)
            self.previews[state] = preview_layout
            choices = ToolbarChoiceList()
            choices.setViewMode(QListWidget.ViewMode.IconMode)
            choices.setMovement(QListWidget.Movement.Snap)
            choices.setResizeMode(QListWidget.ResizeMode.Adjust)
            choices.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
            choices.setDefaultDropAction(Qt.DropAction.MoveAction)
            choices.setIconSize(QSize(28, 28))
            choices.setGridSize(QSize(116, 64))
            choices.setWordWrap(True)
            choices.setMinimumHeight(150)
            self.lists[state] = choices
            page_layout.addWidget(choices, 1)
            self.tabs.addTab(page, translate('toolbar_' + state))
            choices.itemChanged.connect(lambda _item, s=state: self._changed(s))
            choices.model().rowsMoved.connect(lambda *_, s=state: self._changed(s))
            choices.order_changed.connect(lambda s=state: self._changed(s))
        layout.addWidget(self.tabs, 1)
        self._make_icon = lambda key: make_ui_icon(self._actions[key][1], theme['text'], 28)
        row = QHBoxLayout()
        self.left_button = QPushButton(translate('toolbar_move_left'))
        self.right_button = QPushButton(translate('toolbar_move_right'))
        self.reset_button = QPushButton(translate('toolbar_reset'))
        self.left_button.clicked.connect(lambda: self._move(-1))
        self.right_button.clicked.connect(lambda: self._move(1))
        self.reset_button.clicked.connect(self.reset_current)
        for button in (self.left_button, self.right_button, self.reset_button):
            row.addWidget(button)
        layout.addLayout(row)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setText(translate('save'))
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(translate('cancel'))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        for state in self.lists:
            self._populate(state)

    def _populate(self, state):
        choices = self.lists[state]
        choices.blockSignals(True)
        choices.clear()
        selected = self._draft[state]
        for key in selected + [key for key in KEYS if key not in selected]:
            item = QListWidgetItem(self._make_icon(key), self._translate(self._actions[key][2]))
            item.setData(Qt.ItemDataRole.UserRole, key)
            flags = item.flags() | Qt.ItemFlag.ItemIsUserCheckable
            if state == 'expanded' and key in REQUIRED:
                flags &= ~Qt.ItemFlag.ItemIsUserCheckable
                item.setToolTip(self._translate('toolbar_required'))
            item.setFlags(flags)
            item.setCheckState(Qt.CheckState.Checked if key in selected else Qt.CheckState.Unchecked)
            choices.addItem(item)
        choices.blockSignals(False)
        self._preview(state)

    def _changed(self, state):
        choices = self.lists[state]
        self._draft[state] = [choices.item(i).data(Qt.ItemDataRole.UserRole)
                              for i in range(choices.count())
                              if choices.item(i).checkState() == Qt.CheckState.Checked]
        self._preview(state)

    def _preview(self, state):
        grid = self.previews[state]
        while grid.count():
            item = grid.takeAt(0)
            item.widget().deleteLater()
        # LOGO is not configurable; the preview only shows editable buttons.
        for index, key in enumerate(self._draft[state]):
            button = QToolButton()
            button.setIcon(self._make_icon(key))
            button.setText(self._translate(self._actions[key][2]))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setMinimumHeight(48)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(lambda _checked=False, s=state, k=key: self._toggle(s, k))
            grid.addWidget(button, index // 6, index % 6)

    def _toggle(self, state, key):
        if state == 'expanded' and key in REQUIRED:
            return
        self._draft[state].remove(key)
        self._populate(state)

    def _move(self, delta):
        state = PROFILES[self.tabs.currentIndex()]
        choices = self.lists[state]
        index = choices.currentRow()
        target = index + delta
        if index < 0 or not 0 <= target < choices.count():
            return
        choices.blockSignals(True)
        item = choices.takeItem(index)
        choices.insertItem(target, item)
        choices.setCurrentRow(target)
        choices.blockSignals(False)
        self._changed(state)

    def reset_current(self):
        state = PROFILES[self.tabs.currentIndex()]
        self._draft[state] = normalize_layout(None)[state]
        self._populate(state)

    def value(self):
        return deepcopy(normalize_layout(self._draft))
