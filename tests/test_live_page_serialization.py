"""Serialization should detach the live page without cloning a Qt undo snapshot."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from unittest.mock import patch
from PyQt6.QtCore import QLine, QPoint
from PyQt6.QtGui import QPen
import main
from persistence import read_json_maybe_gz
from test_document_safety_610 import document


def test_export_page_snapshot_skips_live_qt_clone(document):
    _, canvas = document
    canvas.all_segments.append({"line": QLine(1, 2, 30, 40), "pen": QPen(), "id": "export"})
    canvas.mark_content_changed()
    with patch.object(canvas, "capture_page", side_effect=AssertionError("read-only export snapshot must not clone")):
        pages = canvas.snapshot_document_pages()
    assert [segment["id"] for segment in pages[0]["segments"]] == ["export"]


def test_serialized_live_page_skips_clone_and_reuses_revision_cache(document):
    _, canvas = document
    canvas.all_segments.append({"line": QLine(1, 2, 30, 40), "pen": QPen(), "id": "live"})
    canvas.mark_content_changed()

    with patch.object(canvas, "capture_page", side_effect=AssertionError("save must not clone undo snapshot")), \
         patch.object(main, "serialize_page", wraps=main.serialize_page) as serialize:
        first = canvas.serialized_document_pages()
        assert [segment["id"] for segment in first[0]["segments"]] == ["live"]
        canvas.serialized_document_pages()
        serialize.assert_called_once()

        # Serialized cache values are detached from the mutable runtime QLineF.
        canvas.all_segments[0]["line"].setP2(QPoint(99, 101))
        canvas.mark_content_changed()
        second = canvas.serialized_document_pages()
        assert first[0]["segments"][0]["p2"] == [30.0, 40.0]
        assert second[0]["segments"][0]["p2"] == [99.0, 101.0]
        assert serialize.call_count == 2


def test_application_save_uses_generated_writer_without_snapshot_clone(document, tmp_path):
    panel, canvas = document
    canvas.all_segments.append({"line": QLine(1, 2, 30, 40), "pen": QPen(), "id": "live"})
    canvas.mark_content_changed()
    path = tmp_path / "generated.msd"

    with patch.object(canvas, "capture_page", side_effect=AssertionError("save must serialize the live page")):
        assert panel.save_project(str(path))

    saved = read_json_maybe_gz(str(path))
    assert [segment["id"] for segment in saved["pages"][0]["segments"]] == ["live"]
