# SPDX-License-Identifier: GPL-3.0-or-later
"""Identical, compact PPT controls at both edges; one shared UI state."""
from PyQt6.QtCore import (QEasingCurve, QEvent, QObject, QPoint, QRect, QRectF, QSize, Qt,
                         QSignalBlocker, QVariantAnimation, pyqtSignal)
from PyQt6.QtGui import QAction, QColor, QFont, QFontMetrics, QIcon, QImage, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QLabel,
                             QListWidget, QListWidgetItem, QScrollArea, QScroller, QStyle,
                             QToolButton, QVBoxLayout, QWidget)
from page_list import PageListWidget
from ui_icons import make_ui_icon
from toolbar_materials import attach_material, prepare_material_window

PPT_ACTIONS = (("mouse", "mouse", "ppt_mouse"), ("pen", "pen", "annotate"),
               ("eraser", "eraser", "eraser"), ("more", "more", "ppt_more"),
               ("end", "stop", "ppt_end"))


class PptSurface(QWidget):
    page_requested = pyqtSignal(str)

    def __init__(self, name):
        super().__init__()
        self.setObjectName(name)
        self.setWindowTitle(name)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
                            | Qt.WindowType.WindowStaysOnTopHint)
        prepare_material_window(self)
        self._background = QColor("#353b48")
        self.setWindowOpacity(1.)
        self.material_layer = attach_material(self)
        self.material_layer.draw_on_parent = True
        self.material_layer.configure(context="ppt", alpha=.86)
        self.hide()

    def button(self, key, label, icon, *, width=36, height=36, icon_only=True):
        button = QToolButton(self)
        button.setObjectName("PptButton")
        button.setProperty("ppt_action", key)
        button.setProperty("icon_name", icon)
        button.setFixedSize(width, height)
        button.setFont(QFont("Segoe UI", 9))
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly if icon_only
                                  else Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        button.setIconSize(QSize(20, 20))
        self.label_button(button, label)
        button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        button.installEventFilter(self)
        return button

    @staticmethod
    def label_button(button, label):
        button.setText(QFontMetrics(button.font()).elidedText(label, Qt.TextElideMode.ElideRight,
                                                            button.width() - 4))
        button.setAccessibleName(label)
        button.setToolTip(label)

    def eventFilter(self, watched, event):
        if (event.type() == QEvent.Type.KeyPress and isinstance(watched, QToolButton)
                and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)):
            if watched.isEnabled():
                watched.click()
            return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_PageDown, Qt.Key.Key_PageUp):
            self.page_requested.emit("next" if event.key() == Qt.Key.Key_PageDown else "previous")
            event.accept()
        else:
            super().keyPressEvent(event)

    def apply_theme(self, theme):
        self._background = QColor(theme.get("panel", "#353b48"))
        layer = self.material_layer
        layer.configure(kind=layer.kind, context=layer.context, alpha=layer.alpha,
                        radius=8, theme=theme)
        self.setStyleSheet(f"""
            QToolButton {{ color: {theme['text']}; background: transparent; border: none;
                          border-radius: 5px; padding: 0px; }}
            QToolButton:hover {{ background: {theme['button_hover']}; }}
            QToolButton:checked {{ background: {theme['accent']}; color: {theme['active_text']}; }}
            QToolButton:focus {{ border: 1px solid {theme['accent']}; }}
            QToolButton:disabled {{ color: {theme.get('hint', theme['text'])}; }}
            QLabel, QListWidget {{ color: {theme['text']}; background: transparent; border: none; }}
            QListWidget::item {{ padding: 4px; border-radius: 5px; }}
            QListWidget::item:selected {{ background: {theme['accent']}; color: {theme['active_text']}; }}
            QListWidget::item:hover {{ background: {theme['button_hover']}; }}
        """)
        for button in self.findChildren(QToolButton):
            color = theme["danger"] if button.property("ppt_action") == "end" else theme["text"]
            button.setIcon(make_ui_icon(button.property("icon_name"), color, 20,
                                        self.devicePixelRatioF()))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        layer = self.material_layer
        layer.paint(painter, QRectF(self.rect()))
        painter.end()


class PptToolbar(PptSurface):
    action_requested = pyqtSignal(str, object)

    def __init__(self, side, translate):
        super().__init__("PptToolbar-" + side)
        self.side, self.buttons = side, {}
        self.setFixedSize(40, 196)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 4, 2, 4)
        layout.setSpacing(2)
        for key, icon, label in PPT_ACTIONS:
            button = self.button(key, translate(label), icon)
            button.setCheckable(key in ("mouse", "pen", "eraser", "more"))
            button.clicked.connect(lambda checked=False, key=key, button=button:
                                   self.action_requested.emit(key, button))
            self.buttons[key] = button
            layout.addWidget(button)
        self.page_requested.connect(lambda key: self.action_requested.emit(key, self))


class PptNavigation(PptSurface):
    action_requested = pyqtSignal(str, object)

    def __init__(self, side, translate):
        super().__init__("PptNavigation-" + side)
        self.side = side
        self._progress = None
        self._progress_target = None
        self._progress_identity = None
        self._progress_color = QColor("#60a5fa")
        self._progress_color.setAlpha(95)
        self.progress_animation = QVariantAnimation(self)
        self.progress_animation.setDuration(280)
        self.progress_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.progress_animation.valueChanged.connect(self._set_progress_value)
        self.material_layer.configure(context="ppt", alpha=.60)
        self.setFixedSize(174, 44)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0); layout.setSpacing(2)
        self.previous_button = self.button("previous", translate("prev"), "page_prev",
                                           width=42, height=44, icon_only=False)
        self.page_button = self.button("preview", translate("page_list"), "",
                                       width=78, height=44, icon_only=False)
        self.page_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.next_button = self.button("next", translate("next"), "page_next",
                                       width=42, height=44, icon_only=False)
        for key, button in (("previous", self.previous_button), ("preview", self.page_button),
                            ("next", self.next_button)):
            button.clicked.connect(lambda checked=False, key=key, button=button:
                                   self.action_requested.emit(key, button))
        layout.addWidget(self.previous_button); layout.addWidget(self.page_button)
        layout.addWidget(self.next_button)
        self.page_requested.connect(lambda key: self.action_requested.emit(key, self))

    @property
    def progress(self):
        return self._progress

    def _set_progress_value(self, value):
        self._progress = float(value)
        self.update()

    def set_progress(self, identity, value):
        changed_slide = identity != self._progress_identity
        if not changed_slide and value == self._progress_target:
            return
        self.progress_animation.stop()
        self._progress_identity, self._progress_target = identity, value
        if changed_slide or value is None or self._progress is None:
            self._progress = value
            self.update()
            return
        self.progress_animation.setStartValue(self._progress)
        self.progress_animation.setEndValue(value)
        self.progress_animation.start()

    def apply_theme(self, theme):
        self._progress_color = QColor(theme["accent"])
        self._progress_color.setAlpha(95)
        super().apply_theme(theme)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._progress is None or self._progress <= 0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 8, 8)
        painter.setClipPath(clip)
        painter.fillRect(QRectF(0, 0, self.width() * self._progress, self.height()), self._progress_color)
        painter.end()


class PptSlidePreview(PptSurface):
    jump_requested = pyqtSignal(int)

    def __init__(self, side, translate):
        super().__init__("PptPreview-" + side)
        self.side = side
        self.resize(672, 420)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12); layout.setSpacing(6)
        header = QHBoxLayout()
        self.title = QLabel(translate("page_list"), self)
        header.addWidget(self.title); header.addStretch()
        self.close_button = self.button("close_preview", translate("close_panel"), "close", width=36, height=36)
        self.close_button.setText("×")
        self.close_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.close_button.clicked.connect(self.hide)
        header.addWidget(self.close_button)
        layout.addLayout(header)
        self.page_list = PageListWidget(self)
        self.page_list.setAccessibleName(translate("ppt_preview"))
        self.page_list.setViewMode(QListWidget.ViewMode.IconMode)
        self.page_list.setIconSize(QSize(260, 170))
        self.page_list.setGridSize(QSize(280, 205))
        self.page_list.setMinimumSize(0, 0)
        self.page_list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.page_list.setMovement(QListWidget.Movement.Static)
        self.page_list.setDragDropMode(QAbstractItemView.DragDropMode.NoDragDrop)
        self.page_list.setDragEnabled(False); self.page_list.setAcceptDrops(False)
        self.page_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.page_list.currentRowChanged.connect(self._choose_page)
        self.page_list.itemActivated.connect(lambda item: self.hide())
        QScroller.grabGesture(self.page_list.viewport(), QScroller.ScrollerGestureType.TouchGesture)
        layout.addWidget(self.page_list)

    def _choose_page(self, index):
        item = self.page_list.item(index)
        value = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if type(value) is int:
            self.jump_requested.emit(value)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.hide(); event.accept()
        else:
            super().keyPressEvent(event)

    def visible_slide_ids(self):
        if not self.isVisible():
            return ()
        viewport = self.page_list.viewport().rect()
        return tuple(self.page_list.item(i).data(Qt.ItemDataRole.UserRole)
                     for i in range(self.page_list.count())
                     if self.page_list.visualItemRect(self.page_list.item(i)).intersects(viewport))


class PptMorePanel(QFrame):
    """Fit one compact column above navigation; scroll only below the usable minimum."""
    def __init__(self):
        super().__init__()
        self.setObjectName("PptMorePanel")
        self.setProperty("class", "Sub")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        self.scroll = QScrollArea(self)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content = QWidget()
        self.column = QVBoxLayout(self.content)
        self.column.setContentsMargins(0, 0, 0, 0); self.column.setSpacing(1)
        self.column.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.scroll.setWidget(self.content)
        layout.addWidget(self.scroll)
        self._available_height = 900
        QScroller.grabGesture(self.scroll.viewport(), QScroller.ScrollerGestureType.TouchGesture)
        self.hide()

    def clear(self):
        for action in self.actions():
            self.removeAction(action); action.deleteLater()
        while self.column.count():
            widget = self.column.takeAt(0).widget()
            widget.hide(); widget.deleteLater()

    def add_entry(self, key, label, icon):
        action = QAction(label, self)
        action.setData(key); self.addAction(action)
        button = QToolButton(self.content)
        button.setProperty("icon_name", icon)
        button.setDefaultAction(action)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        button.setIconSize(QSize(20, 20))
        button.setFixedSize(32, 32)
        button.setFont(QFont("Segoe UI", 9))
        PptSurface.label_button(button, label)
        self.column.addWidget(button)
        self.set_available_height(self._available_height)
        return action

    def set_available_height(self, height):
        self._available_height = max(100, int(height))
        count = self.column.count()
        # Reserve the layout margins and theme border before choosing the size.
        # Keep every action reachable on very short displays without making the
        # icon targets arbitrarily small.
        chrome = 6 + 2 * max(2, self.frameWidth())
        gaps = max(0, count - 1) * self.column.spacing()
        size = max(26, min(32, (self._available_height - chrome - gaps) // max(1, count)))
        for index in range(count):
            button = self.column.itemAt(index).widget()
            button.setFixedSize(size, size)
            button.setIconSize(QSize(18, 18) if size < 30 else QSize(20, 20))
        self.column.invalidate()
        natural_height = count * size + gaps + chrome
        overflow = natural_height > self._available_height
        scrollbar = self.scroll.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent) if overflow else 0
        self.setFixedSize(size + chrome + scrollbar, min(self._available_height, natural_height))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.window().hide(); event.accept()
        else:
            super().keyPressEvent(event)

    def apply_theme(self, theme):
        for button in self.findChildren(QToolButton):
            button.defaultAction().setIcon(make_ui_icon(button.property("icon_name"), theme["text"], 20))
        self.setStyleSheet("QFrame#PptMorePanel { padding: 0px; }"
                           "QScrollArea, QScrollArea > QWidget, QScrollArea > QWidget > QWidget"
                           " { background: transparent; border: none; }"
                           f"QToolButton {{ color: {theme['text']}; background: {theme['button']};"
                           " border: none; border-radius: 5px; padding: 0px; }"
                           f"QToolButton:hover {{ background: {theme['button_hover']}; }}"
                           f"QToolButton:disabled {{ color: {theme.get('hint', theme['text'])}; }}")
        self.set_available_height(self._available_height)


class PptControls(QObject):
    action_requested = pyqtSignal(str, object)
    jump_requested = pyqtSignal(int)

    def __init__(self, *, translate, parent=None):
        super().__init__(parent)
        self.translate = translate
        self.toolbars = tuple(PptToolbar(side, translate) for side in ("left", "right"))
        self.navigation = tuple(PptNavigation(side, translate) for side in ("left", "right"))
        self.previews = tuple(PptSlidePreview(side, translate) for side in ("left", "right"))
        self.more_menu = PptMorePanel()
        self._theme = None
        self._more_anchor = None
        self._pages, self._current, self._busy, self._screen = (), None, False, QRect()
        for window in (*self.toolbars, *self.navigation):
            window.action_requested.connect(self.action_requested)
        for preview in self.previews:
            preview.jump_requested.connect(self.jump_requested)
        self.set_pages((), None)

    @property
    def windows(self):
        return (*self.previews, *self.toolbars, *self.navigation)

    def place(self, screen):
        self._screen = QRect(screen)
        for side, toolbar, nav, preview in zip(("left", "right"), self.toolbars, self.navigation, self.previews):
            x = screen.left() if side == "left" else screen.right() - toolbar.width() + 1
            toolbar.move(x, screen.top() + (screen.height() - toolbar.height()) // 2)
            nx = screen.left() + 8 if side == "left" else screen.right() - nav.width() - 7
            nav.move(nx, screen.bottom() - nav.height() - 7)
            preview.resize(min(1000, max(320, int(screen.width() * .70)), screen.width() - 16),
                           min(680, max(1, nav.y() - screen.top() - 16)))
            px = nx if side == "left" else screen.right() - preview.width() - 7
            preview.move(px, max(screen.top() + 8, nav.y() - preview.height() - 6))

    def show(self):
        for window in (*self.toolbars, *self.navigation):
            window.show()

    def hide(self):
        self.more_menu.hide()
        for window in self.windows:
            window.hide()

    def set_tool(self, tool):
        for toolbar in self.toolbars:
            for key, button in toolbar.buttons.items():
                if button.isCheckable():
                    button.setChecked(key == tool)

    def set_pages(self, ids, current):
        changed_order = tuple(ids) != self._pages
        self._pages, self._current = tuple(ids), current
        index = self._pages.index(current) + 1 if current in self._pages else 0
        for nav in self.navigation:
            nav.page_button.setText(f"{index}/{len(self._pages)}")
            if not self._pages:
                nav.set_progress(None, None)
        for preview in self.previews:
            blocker = QSignalBlocker(preview.page_list)
            if changed_order:
                preview.page_list.clear()
                for i, value in enumerate(self._pages):
                    item = QListWidgetItem(str(i + 1))
                    item.setData(Qt.ItemDataRole.UserRole, value)
                    item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
                    preview.page_list.addItem(item)
            preview.page_list.setCurrentRow(index - 1)
            if index:
                preview.page_list.scrollToItem(preview.page_list.item(index - 1))
            del blocker
            if not self._pages:
                preview.hide()
        self.set_busy(self._busy)

    def set_busy(self, busy):
        self._busy = bool(busy)
        available = bool(self._pages) and self._current in self._pages
        for toolbar in self.toolbars:
            for button in toolbar.buttons.values():
                button.setEnabled(available and (not self._busy or button.property("ppt_action") == "mouse"))
        for nav in self.navigation:
            nav.previous_button.setEnabled(available and not self._busy)
            nav.next_button.setEnabled(available and not self._busy)
            nav.page_button.setEnabled(available)
        for preview in self.previews:
            preview.page_list.setEnabled(available and not self._busy)

    def set_image(self, image, slide_id=None):
        if not isinstance(image, QImage):
            raise ValueError("ppt_preview_image_required")
        slide_id = self._current if slide_id is None else slide_id
        if slide_id not in self._pages:
            return
        index = self._pages.index(slide_id)
        icon = QIcon(QPixmap.fromImage(image))
        for preview in self.previews:
            preview.page_list.item(index).setIcon(icon)

    def clear_images(self):
        for preview in self.previews:
            for index in range(preview.page_list.count()):
                preview.page_list.item(index).setIcon(QIcon())

    def toggle_preview(self, anchor):
        side = anchor.window().side
        preview = self.previews[0 if side == "left" else 1]
        opening = not preview.isVisible()
        for other in self.previews:
            other.hide()
        preview.setVisible(opening)
        preview.page_list.doItemsLayout()
        return preview

    def set_more_actions(self, entries):
        self.more_menu.clear()
        seen = set()
        for entry in entries:
            key, label = entry[:2]
            icon = entry[2] if len(entry) > 2 else key
            if key in seen or key in ("mouse", "pen", "eraser", "end", "close"):
                raise ValueError("unique_non_primary_ppt_actions_required")
            seen.add(key)
            action = self.more_menu.add_entry(key, label, icon)
            action.triggered.connect(lambda checked=False, key=key:
                                     self.action_requested.emit(key, self._more_anchor))
        if self._theme is not None:
            self.more_menu.apply_theme(self._theme)

    def apply_theme(self, theme):
        self._theme = theme
        for window in (*self.toolbars, *self.navigation, *self.previews):
            window.apply_theme(theme)
        self.more_menu.apply_theme(theme)

    def retranslate(self):
        for toolbar in self.toolbars:
            for key, icon, label in PPT_ACTIONS:
                toolbar.label_button(toolbar.buttons[key], self.translate(label))
        for nav in self.navigation:
            for button, key in ((nav.previous_button, "prev"), (nav.next_button, "next")):
                nav.label_button(button, self.translate(key))
            nav.page_button.setAccessibleName(self.translate("page_list"))
            nav.page_button.setToolTip(self.translate("page_list"))
        for preview in self.previews:
            preview.title.setText(self.translate("page_list"))
            preview.page_list.setAccessibleName(self.translate("ppt_preview"))
            preview.close_button.setAccessibleName(self.translate("close_panel"))
            preview.close_button.setToolTip(self.translate("close_panel"))
