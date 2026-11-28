# SPDX-License-Identifier: GPL-3.0-or-later
"""The picker is standalone, canonical and has no preference side effects."""
import pytest
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtWidgets import QApplication, QDialog, QDialogButtonBox

from board_backgrounds import BACKGROUND_TEMPLATES, create_preview
from board_backgrounds_ui import BackgroundPickerDialog


@pytest.fixture
def dialog():
    # The existing session fixture owns QApplication and isolated runtime paths.
    assert QApplication.instance() is not None
    widget = BackgroundPickerDialog(background='horizontal', colors='dark')
    yield widget
    widget.hide()
    widget.deleteLater()
    QApplication.processEvents()


def test_picker_lists_none_and_all_seven_chinese_names_with_real_icons(dialog):
    assert dialog.background_list.count() == 8
    for index, kind in enumerate(BACKGROUND_TEMPLATES):
        item = dialog.background_list.item(index)
        assert item.text() == BACKGROUND_TEMPLATES[kind]['name']
        assert item.data(Qt.ItemDataRole.UserRole) == kind
        assert not item.icon().isNull()
    assert dialog.selected_background == 'horizontal'


def test_selecting_updates_actual_preview_but_commits_only_on_accept(dialog):
    row = list(BACKGROUND_TEMPLATES).index('football')
    dialog.background_list.setCurrentRow(row)
    expected = create_preview('football', QSize(420, 260), colors='dark')
    assert dialog.preview.pixmap().toImage().convertToFormat(expected.format()) == expected
    assert dialog.selected_background == 'horizontal'
    dialog.buttons.button(QDialogButtonBox.StandardButton.Ok).click()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert dialog.selected_background == 'football'


def test_cancel_does_not_return_an_uncommitted_selection(dialog):
    dialog.background_list.setCurrentRow(list(BACKGROUND_TEMPLATES).index('staff'))
    dialog.buttons.button(QDialogButtonBox.StandardButton.Cancel).click()
    assert dialog.result() == QDialog.DialogCode.Rejected
    assert dialog.selected_background == 'horizontal'


def test_unknown_initial_value_and_selecting_none_are_supported():
    widget = BackgroundPickerDialog(background={'kind': 'bogus'})
    try:
        assert widget.selected_background == 'none'
        assert widget.background_list.currentRow() == 0
        widget.background_list.setCurrentRow(1)
        widget.background_list.setCurrentRow(0)
        widget.accept()
        assert widget.selected_background == 'none'
    finally:
        widget.deleteLater()


def test_dialog_copies_inputs_without_loading_main_or_saving_preferences(dialog, monkeypatch):
    import main

    def forbidden(*args, **kwargs):
        raise AssertionError('Picker must not save preferences')

    monkeypatch.setattr(main.ControlPanel, 'save_settings', forbidden)
    metadata = {'kind': 'pinyin', 'untrusted': ['keep']}
    colors = {'background': '#f7f7f1', 'line': '#667788'}
    widget = BackgroundPickerDialog(background=metadata, colors=colors)
    try:
        widget.accept()
        assert widget.selected_background == 'pinyin'
        assert metadata == {'kind': 'pinyin', 'untrusted': ['keep']}
        assert colors == {'background': '#f7f7f1', 'line': '#667788'}
    finally:
        widget.deleteLater()


@pytest.mark.parametrize('kind', ['basketball', 'football'])
def test_court_icons_keep_real_geometry_but_use_legible_thumbnail_strokes(dialog, kind):
    item = dialog.background_list.item(list(BACKGROUND_TEMPLATES).index(kind))
    expected = create_preview(kind, QSize(96, 60), colors='dark', options={'line_width': 6})
    actual = item.icon().pixmap(QSize(96, 60)).toImage().convertToFormat(expected.format())
    assert actual == expected


def test_large_writing_spacing_is_adjustable_and_confirmed():
    from PyQt6.QtWidgets import QApplication
    from board_backgrounds_ui import BackgroundPickerDialog
    app = QApplication.instance() or QApplication([])
    dialog = BackgroundPickerDialog(background="pinyin")
    assert dialog.spacing_spin.value() >= 24
    dialog.spacing_spin.setValue(40)
    dialog.accept()
    assert dialog.selected_options["spacing"] == 40
    dialog.deleteLater()
