# SPDX-License-Identifier: GPL-3.0-or-later
"""Grouped settings pages with one scroll surface and automatic target reveal."""
from PyQt6.QtCore import QCoreApplication, QEvent, QPoint, QSize, Qt
from PyQt6.QtGui import QIcon, QKeySequence, QPalette, QShortcut
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QMenu, QScrollArea,
                            QScroller, QSizePolicy, QToolButton, QTreeWidget,
                            QTreeWidgetItem, QVBoxLayout, QWidget)

from ui_icons import make_ui_pixmap
from themed_controls import theme_palette


_PAGE_ICONS = {
    "general": "settings", "appearance": "appearance", "toolbar": "layout",
    "canvas": "whiteboard", "drawing": "shape", "pens": "pen", "palm_eraser": "eraser",
    "handwriting": "brush", "calculator": "calculator", "classisland": "clock",
    "document": "folder", "storage": "save", "protection": "shield",
    "startup": "start", "updates": "download", "about": "info",
}


class _NavigationButton(QToolButton):
    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Right):
            self.click()
            event.accept()
            return
        super().keyPressEvent(event)


class _PaneDismiss(QWidget):
    def __init__(self, navigation):
        super().__init__(navigation.body)
        self.navigation = navigation
        self.setObjectName("SettingsPaneDismiss")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

    def mousePressEvent(self, event):
        self.navigation._dismiss_drawer()
        event.accept()


class _SettingsScroll(QScrollArea):
    def __init__(self, navigation):
        super().__init__(navigation)
        self.navigation = navigation

    def ensureWidgetVisible(self, widget, xMargin=50, yMargin=50):
        # Existing shortcuts and teaching targets can reveal a hidden page too.
        self.navigation.reveal(widget)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
        super().ensureWidgetVisible(widget, xMargin, yMargin)


class _SettingsCategories(QTreeWidget):
    """Whole-row group toggles, with the standard tree's arrow-key navigation."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setExpandsOnDoubleClick(False)
        self.itemClicked.connect(self._toggle_group)

    def _toggle_group(self, item, _column=0):
        if item is not None and item.parent() is None and item.childCount():
            item.setExpanded(not item.isExpanded())

    def keyPressEvent(self, event):
        item = self.currentItem()
        if (item is not None and item.parent() is None and item.childCount()
                and event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter)):
            if not event.isAutoRepeat():
                self._toggle_group(item)
            event.accept()
            return
        super().keyPressEvent(event)


class SettingsNavigation(QWidget):
    PANE_WIDTH = 196
    RAIL_WIDTH = 44

    def __init__(self, translate, parent=None, *, groups=()):
        super().__init__(parent)
        self.setObjectName("SettingsNavigation")
        self.pages = {}
        self._groups = {}
        self._items = {}
        self._positions = {}
        self.current_page = None
        self._translate = translate
        self._compact = True
        self._sidebar_collapsed = False
        self._drawer_open = False
        self._rail_buttons = {}
        self._group_icons = {}
        self.group_menu = None
        self._theme_palette = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(10)
        layout.addLayout(header)
        self._header_pane = QWidget(self)
        menu_row = QHBoxLayout(self._header_pane)
        menu_row.setContentsMargins(0, 0, 0, 0)
        menu_row.setSpacing(0)
        header.addWidget(self._header_pane)
        self.sidebar_toggle = _NavigationButton(self)
        self.sidebar_toggle.setObjectName("SettingsSidebarToggle")
        self.sidebar_toggle.setFixedSize(40, 36)
        self.sidebar_toggle.setIconSize(QSize(20, 20))
        self.sidebar_toggle.setAutoRaise(True)
        self.sidebar_toggle.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.sidebar_toggle.clicked.connect(self._toggle_sidebar)
        menu_row.addWidget(self.sidebar_toggle, 0, Qt.AlignmentFlag.AlignLeft)
        menu_row.addStretch(1)
        self.breadcrumb = QLabel(self)
        self.breadcrumb.setObjectName("SettingsPageTitle")
        self.breadcrumb.setWordWrap(True)
        header.addWidget(self.breadcrumb, 1)
        self.body = QWidget(self)
        self.body.installEventFilter(self)
        body = QHBoxLayout(self.body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(10)
        layout.addWidget(self.body, 1)
        # The reserved space shrinks to an icon rail on wide screens. On narrow
        # screens the same tree overlays the content without squeezing its width.
        self._pane_space = QWidget(self.body)
        body.addWidget(self._pane_space)
        self.scrim = _PaneDismiss(self)
        self.tree = _SettingsCategories(self.body)
        self.tree.setObjectName("SettingsCategories")
        self.tree.setHeaderHidden(True)
        self.tree.setAccessibleName(translate("settings_categories"))
        self.tree.setIndentation(10)
        self.tree.setFixedWidth(self.PANE_WIDTH)
        self.tree.setIconSize(QSize(20, 20))
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tree.setWordWrap(True)
        self.tree.installEventFilter(self)
        self.rail = QWidget(self.body)
        self.rail.setObjectName("SettingsNavigationRail")
        self._rail_layout = QVBoxLayout(self.rail)
        self._rail_layout.setContentsMargins(2, 0, 2, 0)
        self._rail_layout.setSpacing(4)
        self._rail_layout.addStretch(1)
        for group in groups:
            self._add_group(group)
        self.scroll = _SettingsScroll(self)
        self.scroll.setObjectName("SettingsScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setMinimumWidth(0)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.content = QWidget()
        self.content.setObjectName("SettingsContent")
        self.content.setMinimumWidth(0)
        self._content_layout = QVBoxLayout(self.content)
        self._content_layout.setContentsMargins(2, 2, 2, 2)
        self._content_layout.setSpacing(0)
        self.scroll.setWidget(self.content)
        self.content.setAutoFillBackground(False)
        self.scroll.viewport().setAutoFillBackground(False)
        QScroller.grabGesture(self.scroll.viewport(), QScroller.ScrollerGestureType.TouchGesture)
        body.addWidget(self.scroll, 1)
        self.tree.currentItemChanged.connect(
            lambda item, _previous: self.select_page(item.data(0, Qt.ItemDataRole.UserRole)) if item else None)
        self.tree.itemClicked.connect(
            lambda item, _column: self.select_page(item.data(0, Qt.ItemDataRole.UserRole)))
        self.tree.itemActivated.connect(
            lambda item, _column: self.select_page(item.data(0, Qt.ItemDataRole.UserRole)))
        self._escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self._escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._escape.activated.connect(self._dismiss_drawer)
        self.set_compact(True)
        self._refresh_icons()

    def _add_group(self, group):
        index = len(self._groups)
        self._groups[group] = QTreeWidgetItem(self.tree, [group])
        self._groups[group].setToolTip(0, group)
        self._group_icons[group] = ("display", "ruler", "classroom", "tools")[index % 4]
        button = _NavigationButton(self.rail)
        button.setObjectName("SettingsRailButton")
        button.setFixedSize(40, 38)
        button.setIconSize(QSize(20, 20))
        button.setCheckable(True)
        button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        button.setToolTip(group)
        button.setAccessibleName(group)
        button.clicked.connect(lambda _checked, name=group: self._open_group_menu(name))
        self._rail_layout.insertWidget(self._rail_layout.count() - 1, button)
        self._rail_buttons[group] = button

    def _icon(self, name, *, checked=False):
        # Native style polishing can replace QWidget's inherited Text role while
        # QSS still paints the application theme. Raster icons must follow the
        # same explicit theme as that background, not the transient OS palette.
        palette = self._theme_palette or self.palette()
        icon = QIcon()
        for mode, state, role in (
                (QIcon.Mode.Normal, QIcon.State.Off, QPalette.ColorRole.Text),
                (QIcon.Mode.Normal, QIcon.State.On,
                 QPalette.ColorRole.HighlightedText if checked else QPalette.ColorRole.Text),
                (QIcon.Mode.Selected, QIcon.State.Off, QPalette.ColorRole.HighlightedText)):
            icon.addPixmap(make_ui_pixmap(name, palette.color(role), 20, self.devicePixelRatioF()), mode, state)
        return icon

    def set_theme(self, theme):
        self._theme_palette = theme_palette(theme)
        self.setPalette(self._theme_palette)
        self._refresh_icons()

    def _refresh_icons(self):
        self.sidebar_toggle.setIcon(self._icon("menu"))
        for group, item in self._groups.items():
            icon = self._icon(self._group_icons[group])
            item.setIcon(0, icon)
            self._rail_buttons[group].setIcon(self._icon(self._group_icons[group], checked=True))
        for key, item in self._items.items():
            item.setIcon(0, self._icon(_PAGE_ICONS[key]))
        if self.group_menu is not None:
            self.group_menu.setPalette(self._theme_palette or self.palette())
            for action in self.group_menu.actions():
                if action.data() in _PAGE_ICONS:
                    action.setIcon(self._icon(_PAGE_ICONS[action.data()]))

    def changeEvent(self, event):
        super().changeEvent(event)
        if (event.type() in (QEvent.Type.PaletteChange, QEvent.Type.ApplicationPaletteChange,
                             QEvent.Type.StyleChange) and hasattr(self, "rail")):
            self._refresh_icons()

    def add_page(self, key, title, group):
        page = QWidget(self.content)
        page.setObjectName("SettingsPage_" + key)
        page.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        form = QVBoxLayout(page)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(5)
        self._content_layout.addWidget(page)
        page.hide()
        self.pages[key] = page
        if group not in self._groups:
            self._add_group(group)
        item = QTreeWidgetItem(self._groups[group], [title])
        item.setData(0, Qt.ItemDataRole.UserRole, key)
        item.setToolTip(0, group + " / " + title)
        item.setIcon(0, self._icon(_PAGE_ICONS[key]))
        self._items[key] = item
        return form

    def set_compact(self, compact):
        # Screen fitting must not overwrite the user's choice when reopening
        # settings or returning from a narrow display.
        if self._compact != bool(compact):
            self._drawer_open = False
            self._close_group_menu()
        self._compact = bool(compact)
        self._update_sidebar()

    def _toggle_sidebar(self):
        self._close_group_menu()
        if self._compact:
            self._drawer_open = not self._drawer_open
        else:
            self._sidebar_collapsed = not self._sidebar_collapsed
        self._update_sidebar()
        if self._drawer_open:
            self.tree.setFocus()

    def _dismiss_drawer(self):
        if self._drawer_open:
            self._drawer_open = False
            self._update_sidebar()
            self.sidebar_toggle.setFocus()

    def _close_group_menu(self):
        if self.group_menu is not None:
            self.group_menu.close()
            self.group_menu.deleteLater()
            self.group_menu = None

    def _open_group_menu(self, group):
        self._sync_rail_selection()
        self._close_group_menu()
        menu = self.group_menu = QMenu(self)
        menu.setPalette(self._theme_palette or self.palette())
        menu.setObjectName("SettingsGroupFlyout")
        menu.setAccessibleName(group)
        menu.setTitle(group)
        heading = menu.addAction(group)
        heading.setEnabled(False)
        menu.addSeparator()
        parent = self._groups[group]
        for index in range(parent.childCount()):
            item = parent.child(index)
            key = item.data(0, Qt.ItemDataRole.UserRole)
            action = menu.addAction(self._icon(_PAGE_ICONS[key]), item.text(0))
            action.setData(key)
            action.setCheckable(True)
            action.setChecked(key == self.current_page)
            action.triggered.connect(lambda _checked, target=key: self.select_page(target))
        button = self._rail_buttons[group]
        menu.aboutToHide.connect(button.setFocus)
        menu.popup(button.mapToGlobal(QPoint(button.width() + 4, 0)))

    def _sync_rail_selection(self):
        selected = self._items.get(self.current_page)
        for group, button in self._rail_buttons.items():
            active = selected is not None and selected.parent() is self._groups[group]
            button.setChecked(active)
            button.setAccessibleDescription(selected.text(0) if active else "")

    def _update_sidebar(self):
        sidebar_visible = self._drawer_open if self._compact else not self._sidebar_collapsed
        self.tree.setVisible(sidebar_visible)
        self.rail.setVisible(not self._compact and self._sidebar_collapsed)
        self._pane_space.setVisible(not self._compact)
        self._pane_space.setFixedWidth(self.RAIL_WIDTH if self._sidebar_collapsed else self.PANE_WIDTH)
        self._header_pane.setFixedWidth(
            self.PANE_WIDTH if not self._compact and not self._sidebar_collapsed else self.RAIL_WIDTH)
        self.scrim.setVisible(self._compact and self._drawer_open)
        self._escape.setEnabled(self._drawer_open)
        key = "settings_sidebar_collapse" if sidebar_visible else "settings_sidebar_expand"
        label = self._translate(key)
        self.sidebar_toggle.setToolTip(label)
        self.sidebar_toggle.setAccessibleName(label)
        self._position_pane()

    def _position_pane(self):
        self.scrim.setGeometry(self.body.rect())
        self.tree.setGeometry(0, 0, self.PANE_WIDTH, self.body.height())
        self.rail.setGeometry(0, 0, self.RAIL_WIDTH, self.body.height())
        if self._drawer_open:
            self.scrim.raise_()
        self.tree.raise_()
        self.rail.raise_()

    def eventFilter(self, watched, event):
        if watched is self.body and event.type() == QEvent.Type.Resize and hasattr(self, "rail"):
            self._position_pane()
        if (watched is getattr(self, "tree", None) and self._drawer_open and event.type() == QEvent.Type.KeyPress
                and event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Tab, Qt.Key.Key_Backtab)):
            self._dismiss_drawer()
            return True
        return super().eventFilter(watched, event)

    def hideEvent(self, event):
        self._close_group_menu()
        self._drawer_open = False
        self._update_sidebar()
        super().hideEvent(event)

    def select_page(self, key):
        if key not in self.pages:
            return
        blocked = self.tree.blockSignals(True)
        item = self._items[key]
        item.parent().setExpanded(True)
        self.tree.setCurrentItem(item)
        self.tree.scrollToItem(item)
        self.tree.blockSignals(blocked)
        self._dismiss_drawer()
        if key == self.current_page:
            return
        bar = self.scroll.verticalScrollBar()
        if self.current_page is not None:
            self._positions[self.current_page] = bar.value()
            self.pages[self.current_page].hide()
        self.current_page = key
        self.pages[key].show()
        self._sync_rail_selection()
        self.breadcrumb.setText(item.text(0))
        self.breadcrumb.setToolTip(item.toolTip(0))
        self._content_layout.invalidate()
        self._content_layout.activate()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
        bar.setValue(self._positions.get(key, 0))

    def reveal(self, widget):
        for key, page in self.pages.items():
            if widget is page or page.isAncestorOf(widget):
                self.select_page(key)
                return
