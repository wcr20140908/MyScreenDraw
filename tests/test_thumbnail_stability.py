# SPDX-License-Identifier: GPL-3.0-or-later
"""Preview layout settles at scrollbar boundaries; deletion names its actual page."""
import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QListWidget, QListWidgetItem, QMessageBox

import main
from page_list import PageListWidget
from test_document_safety_610 import document


@pytest.mark.parametrize("count,width,height", [(2, 240, 340), (3, 320, 590),
                                               (4, 470, 400), (6, 760, 410)])
def test_thumbnail_layout_settles_without_scrollbar_feedback(document, count, width, height):
    listing = PageListWidget()
    try:
        listing.setViewMode(QListWidget.ViewMode.IconMode)
        listing.setResizeMode(QListWidget.ResizeMode.Adjust)
        for index in range(count):
            listing.addItem(QListWidgetItem(str(index)))
        listing.resize(width, height)
        listing.show()
        states = []
        for _ in range(50):
            QApplication.processEvents()
            states.append((listing.viewport().width(), listing.viewport().height(),
                listing.gridSize().width(), listing.gridSize().height(),
                listing.verticalScrollBar().maximum()))
        assert len(set(states[-15:])) == 1, f"Idle preview keeps relaying out: {states[-15:]}"
        assert listing.horizontalScrollBar().maximum() == 0
    finally:
        listing.hide()
        listing.deleteLater()


@pytest.mark.parametrize("custom_name", [None, "三角函数复习", "<b>课后 & 练习</b>"])
def test_delete_prompt_uses_persistent_page_name_after_reordering(document, monkeypatch, custom_name):
    panel, canvas = document
    canvas.enter_whiteboard()
    canvas.new_page()
    canvas.new_page()
    target = canvas._page_id
    if custom_name is not None:
        canvas.rename_page(canvas.current_page, custom_name)
    expected_name = canvas._page_name
    assert canvas.move_page(2, 0)
    assert canvas.current_page == 0
    observed = []
    def inspect(box):
        observed.append((box.text(), box.textFormat()))
        return QMessageBox.StandardButton.Cancel
    monkeypatch.setattr(QMessageBox, "exec", inspect)
    panel.delete_whiteboard_page()
    assert len(observed) == 1 and expected_name in observed[0][0]
    assert observed[0][1] == Qt.TextFormat.PlainText
    assert canvas._page_id == target and len(canvas.pages) == 3


def test_delete_confirmation_remains_bound_to_page_identity(document, monkeypatch):
    panel, canvas = document
    canvas.enter_whiteboard()
    canvas.new_page()
    canvas.new_page()
    target = canvas._page_id
    def accept_after_reorder(box):
        assert canvas.move_page(2, 0)
        return QMessageBox.StandardButton.Yes
    monkeypatch.setattr(QMessageBox, "exec", accept_after_reorder)
    panel.delete_whiteboard_page()
    assert len(canvas.pages) == 2
    assert target not in {page["page_id"] for page in canvas.pages}


@pytest.mark.parametrize("replacement", ["document", "removed"])
def test_stale_delete_confirmation_cannot_delete_a_different_page(document, monkeypatch, replacement):
    panel, canvas = document
    canvas.enter_whiteboard()
    canvas.new_page()
    target = canvas._page_id
    def accept_after_replacement(box):
        if replacement == "document":
            panel._document_generation += 1
        else:
            assert canvas.delete_page(canvas.current_page)
        return QMessageBox.StandardButton.Yes
    monkeypatch.setattr(QMessageBox, "exec", accept_after_replacement)
    panel.delete_whiteboard_page()
    assert len(canvas.pages) == (2 if replacement == "document" else 1)
    assert (target in {page["page_id"] for page in canvas.pages}) == (replacement == "document")
