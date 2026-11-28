import main
import pytest
from PyQt6.QtCore import QSize
from PyQt6.QtWidgets import QApplication

@pytest.fixture
def canvas():
    app = QApplication.instance() or QApplication([])
    panel = main.ControlPanel()
    cv = main.DrawingCanvas(panel)
    panel.canvas = cv
    panel.pause_callbacks()
    cv.enter_whiteboard()
    try:
        yield cv
    finally:
        from conftest import _dispose_offscreen_widgets
        _dispose_offscreen_widgets(app, [panel, cv])


def test_background_is_page_content_with_undo_roundtrip_and_new_page(canvas):
    cv = canvas
    cv.set_board_background("staff")
    assert cv.live_page()["background_template"] == "staff"
    page = main.serialize_page(cv.capture_page())
    assert main.deserialize_page(page)["background_template"] == "staff"
    cv.undo()
    assert cv.background_template == "none"
    cv.redo()
    assert cv.background_template == "staff"
    cv.new_page()
    assert cv.background_template == "none"
    cv.switch_page(-1)
    assert cv.background_template == "staff"


def test_empty_background_export_contains_real_template(canvas):
    cv = canvas
    page = cv.capture_page()
    plain = cv.render_page_pixmap(page, QSize(400, 300)).toImage()
    page["background_template"] = "basketball"
    board = cv.render_page_pixmap(page, QSize(400, 300)).toImage()
    assert plain != board
    assert cv.page_content_bounds(page).width() >= 840
    assert main.page_signature(page) != main.page_signature(cv.capture_page())


def test_unknown_background_is_none_on_open(canvas):
    cv = canvas
    page = cv.capture_page()
    page["background_template"] = {"kind": "remote-image", "url": "https://untrusted.invalid"}
    cv.load_page(page)
    assert cv.background_template == "none"


def test_writing_spacing_survives_save_undo_and_page_switch(canvas):
    cv = canvas
    cv.set_board_background("pinyin", {"spacing": 40})
    assert cv.background_options["spacing"] == 40
    serialized = main.serialize_page(cv.capture_page())
    assert main.deserialize_page(serialized)["background_options"]["spacing"] == 40
    cv.set_board_background("pinyin", {"spacing": 60})
    cv.undo()
    assert cv.background_options["spacing"] == 40
    cv.redo()
    assert cv.background_options["spacing"] == 60
    cv.new_page()
    cv.switch_page(-1)
    assert cv.background_options["spacing"] == 60


@pytest.mark.parametrize("placement", ["before", "after", "first", "last"])
def test_page_duplicate_preserves_background_and_spacing_without_sharing_options(canvas, placement):
    canvas.set_board_background("pinyin", {"spacing": 56, "line_width": 2})
    original_id = canvas._page_id
    assert canvas.duplicate_page(placement=placement)
    assert canvas._page_id != original_id
    assert canvas.background_template == "pinyin"
    assert canvas.background_options == {"spacing": 56, "line_width": 2}
    canvas.set_board_background("pinyin", {"spacing": 80, "line_width": 3})
    source = next(page for page in canvas.document_pages() if page["page_id"] == original_id)
    assert source["background_template"] == "pinyin"
    assert source["background_options"] == {"spacing": 56, "line_width": 2}
