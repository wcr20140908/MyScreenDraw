# SPDX-License-Identifier: GPL-3.0-or-later
"""Standalone Chinese template chooser; no main/config imports or persistence.

BackgroundPickerDialog(parent=None, background=None, *, colors=None, options=None)
uses the same renderer for icons and the full preview. selected_background is a
canonical string, committed only by accept(); reject() retains the initial ID.
"""
from collections.abc import Mapping

from i18n import tr, trf
from PyQt6.QtCore import QRect, QSize, Qt
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QLabel, QListWidget,
    QListWidgetItem, QVBoxLayout, QHBoxLayout, QSpinBox,
)

from board_backgrounds import (BACKGROUND_TEMPLATES, create_preview, normalize_background,
                               normalize_background_options)


class BackgroundPickerDialog(QDialog):
    def __init__(self, parent=None, background=None, *, colors=None, options=None):
        super().__init__(parent)
        self._selected_background = normalize_background(background)
        self._colors = dict(colors) if isinstance(colors, Mapping) else colors
        self._options = normalize_background_options(options, self._selected_background)
        self._selected_options = dict(self._options)
        self._spacing_edited = False
        self.setWindowTitle(tr('background_title'))
        self.resize(610, 570)
        layout = QVBoxLayout(self)
        hint = QLabel(tr('background_hint'))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.background_list = QListWidget(self)
        self.background_list.setAccessibleName(tr('background_templates'))
        self.background_list.setViewMode(QListWidget.ViewMode.IconMode)
        self.background_list.setMovement(QListWidget.Movement.Static)
        self.background_list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.background_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.background_list.setIconSize(QSize(96, 60))
        self.background_list.setWordWrap(True)
        self.background_list.setTextElideMode(Qt.TextElideMode.ElideNone)
        # Reserve full wrapped labels below the icons, without widening the dialog.
        metrics = self.background_list.fontMetrics()
        label_height = max(metrics.boundingRect(QRect(0, 0, 124, 1000), Qt.TextFlag.TextWordWrap,
                                                tr('background_' + kind)).height()
                           for kind in BACKGROUND_TEMPLATES)
        self.background_list.setGridSize(QSize(140, 60 + label_height + 20))
        self.background_list.setMinimumHeight(210)
        for kind, template in BACKGROUND_TEMPLATES.items():
            icon_options = dict(self._options) if isinstance(self._options, Mapping) else {}
            if kind in ('basketball', 'football'):
                icon_options['line_width'] = 6
            image = create_preview(kind, QSize(96, 60), colors=self._colors, options=icon_options)
            item = QListWidgetItem(QIcon(QPixmap.fromImage(image)), tr('background_' + kind))
            item.setData(Qt.ItemDataRole.UserRole, kind)
            item.setToolTip(tr('background_' + kind))
            self.background_list.addItem(item)
        layout.addWidget(self.background_list)
        self.preview = QLabel(self)
        self.preview.setAccessibleName(tr('background_preview'))
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setFixedSize(420, 260)
        layout.addWidget(self.preview, alignment=Qt.AlignmentFlag.AlignHCenter)
        spacing_row = QHBoxLayout()
        spacing_row.addWidget(QLabel(tr('background_spacing')))
        self.spacing_spin = QSpinBox(self)
        self.spacing_spin.setRange(16, 160)
        self.spacing_spin.setSuffix(tr('background_pixels'))
        self.spacing_spin.setAccessibleName(tr('background_spacing'))
        self.spacing_spin.setValue(round(self._options.get('spacing', 32)))
        self.spacing_spin.valueChanged.connect(self._spacing_changed)
        spacing_row.addWidget(self.spacing_spin)
        layout.addLayout(spacing_row)
        self.spacing_hint = QLabel(tr('background_spacing_hint'))
        self.spacing_hint.setWordWrap(True)
        layout.addWidget(self.spacing_hint)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr('ok'))
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr('cancel'))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        background_color = create_preview('none', QSize(1, 1), colors=self._colors).pixelColor(0, 0)
        dark = background_color.lightnessF() < .5
        text, selected = ('#f1f5f3', '#426b59') if dark else ('#25323c', '#d4e2ef')
        self.setStyleSheet(f'''
            QDialog, QListWidget {{background:{background_color.name()}; color:{text};}}
            QLabel {{color:{text};}}
            QListWidget::item:selected {{background:{selected}; color:{text};}}
        ''')
        self.background_list.currentRowChanged.connect(self._kind_changed)
        self.background_list.setCurrentRow(list(BACKGROUND_TEMPLATES).index(self._selected_background))

    @property
    def selected_background(self):
        """The confirmed ID (or initial ID after cancellation), never raw metadata."""
        return self._selected_background

    @property
    def selected_options(self):
        return dict(self._selected_options)

    def _kind_changed(self, row):
        kind = self._current_background()
        ruled = kind in ('horizontal', 'vertical', 'four_line', 'pinyin', 'staff')
        self.spacing_spin.setEnabled(ruled)
        if not self._spacing_edited:
            default = (self._options if kind == self._selected_background
                       else normalize_background_options(None, kind))
            self.spacing_spin.blockSignals(True)
            self.spacing_spin.setValue(round(default.get('spacing', 32)))
            self.spacing_spin.blockSignals(False)
        self._update_preview(row)

    def _spacing_changed(self, _value):
        self._spacing_edited = True
        self._update_preview(self.background_list.currentRow())

    def _preview_options(self):
        options = dict(self._options) if self._current_background() == self._selected_background else {}
        options['spacing'] = self.spacing_spin.value()
        return options

    def _current_background(self):
        item = self.background_list.currentItem()
        return normalize_background(item.data(Qt.ItemDataRole.UserRole) if item else None)

    def _update_preview(self, _row):
        kind = self._current_background()
        image = create_preview(kind, QSize(420, 260), colors=self._colors, options=self._preview_options())
        self.preview.setPixmap(QPixmap.fromImage(image))
        self.preview.setToolTip(tr('background_' + kind))

    def accept(self):
        self._selected_background = self._current_background()
        self._selected_options = normalize_background_options(self._preview_options(), self._selected_background)
        super().accept()
