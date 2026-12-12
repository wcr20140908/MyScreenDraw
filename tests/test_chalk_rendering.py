"""Chalk remains continuous while preserving the appearance of saved strokes."""
import json
import math

import pytest
from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPen, QPainterPath

import main
from test_realtime_ink import mouse


@pytest.fixture
def canvas():
    c = main.DrawingCanvas(None)
    c.resize(800, 300)
    c.is_drawing_mode = True
    c.draw_state = "PEN"
    c.pen_style = "chalk"
    c.pen_width = 6
    c.pen_color = QColor('#c42e22')
    c.smart_shapes_enabled = False
    return c


def render(canvas, segments=None, clip=None, zoom=1):
    image = QImage(800, 300, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(zoom, zoom)
    if clip is not None:
        p.setClipRect(clip)
    canvas.draw_segments(p, canvas.all_segments if segments is None else segments, clip)
    p.end()
    return image


def draw(canvas, y=120):
    mouse(canvas, QEvent.Type.MouseButtonPress, 40, y, 1000)
    for i in range(1, 61):
        mouse(canvas, QEvent.Type.MouseMove, 40 + i * 7, y + 18 * math.sin(i / 8), 1000 + i * 12)


def test_new_stroke_records_material_version_and_release_keeps_pixels(canvas):
    draw(canvas)
    assert canvas.all_segments
    assert all(s['options'].get('texture_version') == 2 for s in canvas.all_segments)
    before = render(canvas)
    mouse(canvas, QEvent.Type.MouseButtonRelease, 460, 120 + 18 * math.sin(7.5), 1740)
    assert render(canvas) == before


@pytest.mark.parametrize('width', [2, 4, 8, 16, 32])
def test_new_material_has_no_transparent_break_across_straight_stroke(canvas, width):
    image = QImage(720, 64, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    path = QPainterPath(QPointF(10, 32))
    path.lineTo(710, 32)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    canvas._draw_styled_path(p, path, QPen(QColor('red'), width), 'chalk', {'texture_version': 2})
    p.end()
    coverage = [max(image.pixelColor(x, y).alpha() for y in range(31-width//2, 34+width//2))
                for x in range(16, 704)]
    assert min(coverage) >= 25, '大片透明区切断了整条笔身'
    assert max(coverage) - min(coverage) > 12, '仍应保留粉粒的浓淡变化'


def test_version_survives_file_roundtrip_clone_undo_and_redo(canvas, tmp_path):
    from persistence import atomic_write_json, make_project_data, normalize_project_data
    draw(canvas)
    canvas._finish_pointer_stroke()
    before = render(canvas)
    serialized = main.serialize_page(canvas.capture_page())
    path = tmp_path / 'chalk.msdraw'
    atomic_write_json(path, make_project_data(pages=[serialized], current_page=0,
        whiteboard_mode=True, board_style='WHITE', app_version='6.5.0-beta.1'))
    project = normalize_project_data(json.loads(path.read_text(encoding='utf-8')))
    restored = main.deserialize_page(project['pages'][0])['segments']
    assert all(s['options'].get('texture_version') == 2 for s in restored)
    assert render(canvas, restored) == before
    assert render(canvas, [main.clone_segment(s) for s in restored]) == before
    canvas.undo()
    assert not canvas.all_segments
    canvas.redo()
    assert render(canvas) == before


def test_legacy_material_remains_separate_from_new_cache_entries(canvas):
    from chalk_texture import make_chalk_texture
    color = QColor('#c42e22')
    old = main.style_texture('chalk', color)
    new = main.style_texture('chalk', color, {'texture_version': 2})
    assert old == make_chalk_texture(color)
    assert new != old
    assert main.style_texture('chalk', color) == old
    draw(canvas)
    legacy = main.serialize_page(canvas.capture_page())
    for s in legacy['segments']:
        s['options'].pop('texture_version', None)
    restored = main.deserialize_page(legacy)
    resaved = main.serialize_page(restored)
    assert all('texture_version' not in s['options'] for s in resaved['segments'])
    assert render(canvas, restored['segments']) != render(canvas)


@pytest.mark.parametrize('value', [None, True, 1, 2.0, 3, '2', [], {}, float('nan')])
def test_invalid_or_unknown_material_version_uses_legacy(value):
    assert 'texture_version' not in main.normalize_pen_options('chalk', {'texture_version': value})
    assert 'texture_version' not in main.normalize_pen_options('pencil', {'texture_version': 2})


@pytest.mark.parametrize('zoom', [.5, 1, 2])
def test_cached_uncached_and_clipped_paint_agree(canvas, zoom):
    draw(canvas)
    before = render(canvas, zoom=zoom)
    assert render(canvas, [main.clone_segment(s) for s in canvas.all_segments], zoom=zoom) == before
    clip = QRectF(120, 90, 100, 80)
    partial = render(canvas, clip=clip, zoom=zoom)
    pixels = QRectF(clip.x()*zoom, clip.y()*zoom, clip.width()*zoom, clip.height()*zoom).toRect()
    assert partial.copy(pixels) == before.copy(pixels)


def test_erased_gap_stays_empty_after_save_and_repaint(canvas):
    draw(canvas)
    canvas._finish_pointer_stroke()
    canvas.draw_state = 'ERASER'
    canvas.eraser_type = 'CIRCLE'
    canvas.eraser_size = 40
    point = QPointF(250, 120 + 18 * math.sin(30/8))
    canvas.execute_erase(point)
    assert render(canvas).pixelColor(round(point.x()), round(point.y())).alpha() == 0
    page = main.deserialize_page(main.serialize_page(canvas.capture_page()))
    assert render(canvas, page['segments']) == render(canvas)


def test_two_contacts_capture_options_and_keep_stable_ink(canvas):
    canvas.pen_options['chalk']['density'] = 30
    canvas._pointer_press(1, QPointF(40, 70), 1., 1.)
    canvas.pen_options['chalk']['density'] = 90
    canvas._pointer_press(2, QPointF(40, 210), 1., 1.)
    for i in range(1, 31):
        for key, y in ((1,70),(2,210)):
            canvas._pointer_move(key, QPointF(40+i*10,y), 1., 1+i*.01)
    ids = [canvas._pointer_slots[k]['current_stroke_id'] for k in (1,2)]
    for sid, density in zip(ids, (30,90)):
        assert all(s['options'] == {'density': density, 'opacity': 94, 'texture_version': 2}
                   for s in canvas.all_segments if s['id'] == sid)
    before = render(canvas)
    assert render(canvas, [main.clone_segment(s) for s in canvas.all_segments]) == before
    for key,y in ((1,70),(2,210)):
        canvas._pointer_release(key, QPointF(340,y),1.4)
    assert render(canvas) == before


def test_edit_copy_and_page_reload_keep_both_material_versions(canvas):
    draw(canvas, 70)
    canvas._finish_pointer_stroke()
    for s in canvas.all_segments:
        s['options'].pop('texture_version')
    canvas._stroke_geometry_cache.invalidate()
    draw(canvas, 170)
    canvas._finish_pointer_stroke()
    canvas.selected_ids = {s['id'] for s in canvas.all_segments}
    canvas.move_selection(QPointF(10,5))
    canvas.rotate_selection(10)
    canvas.scale_selection(.9)
    canvas.apply_selection_width(12)
    assert {s['options'].get('texture_version',1) for s in canvas.all_segments} == {1,2}
    canvas.duplicate_selection()
    assert {s['options'].get('texture_version',1) for s in canvas.all_segments
            if s['id'] in canvas.selected_ids} == {1,2}
    before = render(canvas)
    page = main.deserialize_page(main.serialize_page(canvas.capture_page()))
    canvas.load_page(page)
    assert render(canvas) == before


@pytest.mark.parametrize('width', [2, 10, 32])
def test_drawing_extension_does_not_shuffle_finished_grains(canvas, width):
    canvas.pen_width = width
    mouse(canvas, QEvent.Type.MouseButtonPress, 40, 140, 1000)
    mouse(canvas, QEvent.Type.MouseMove, 280, 140, 1100)
    stable_area = QRectF(35,100,180,80).toRect()
    before = render(canvas).copy(stable_area)
    mouse(canvas, QEvent.Type.MouseMove, 500, 140, 1200)
    assert render(canvas).copy(stable_area) == before


@pytest.mark.parametrize('background', ['WHITE','BLACK'])
def test_png_pdf_export_keeps_colored_chalk_and_grain(canvas, tmp_path, background):
    from PyQt6.QtCore import QSize
    from PyQt6.QtPdf import QPdfDocument
    from export_pipeline import export_document
    draw(canvas)
    canvas._finish_pointer_stroke()
    page = main.serialize_page(canvas.capture_page())
    def renderer(page, index, total):
        return canvas.render_page_pixmap(page, QSize(800,300), board_style=background)
    expected = renderer(page,1,1).toImage()
    png = tmp_path / 'chalk.png'
    pdf = tmp_path / 'chalk.pdf'
    assert export_document('PNG',png,[page],renderer).success
    assert QImage(str(png)) == expected
    assert export_document('PDF',pdf,[page],renderer).success
    document = QPdfDocument(None)
    try:
        assert document.load(str(pdf)) == QPdfDocument.Error.None_
        assert document.pageCount() == 1
        readback = document.render(0,QSize(800,300))
        assert not readback.isNull()
        colors = [readback.pixelColor(x,y) for y in range(300) for x in range(800)]
        reds = [c for c in colors if c.red() > c.green()+30 and c.red() > c.blue()+30]
        assert len(reds) > 1000, '导出丢失了粉笔颜色或整条笔迹'
        assert len({c.rgb() for c in reds}) > 50, '导出不应把粉粒浓淡压成单一纯色'
    finally:
        document.close()


def test_svg_and_eps_keep_existing_solid_color_fallback(canvas, tmp_path):
    from PyQt6.QtCore import QSize
    from PyQt6.QtSvg import QSvgRenderer
    from eps_export import _eps_lines
    draw(canvas)
    canvas._finish_pointer_stroke()
    page = main.serialize_page(canvas.capture_page())
    svg = tmp_path / 'chalk.svg'
    canvas.write_svg_page(str(svg),page,QSize(800,300))
    renderer = QSvgRenderer(str(svg))
    assert renderer.isValid()
    text = svg.read_text(encoding='utf-8')
    assert '#c42e22' in text and '<image' not in text
    eps = '\n'.join(_eps_lines(page,800,300,'WHITE',{}))
    assert 'setrgbcolor' in eps and 'lineto' in eps
    for s in page['segments']:
        s['options'].pop('texture_version')
    assert '\n'.join(_eps_lines(page,800,300,'WHITE',{})) == eps
