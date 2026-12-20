# SPDX-License-Identifier: GPL-3.0-or-later
"""Runtime copy contracts, not a substitute for native-language review."""
import re
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import i18n
from test_upgrade_settings import app


@pytest.mark.parametrize('language', i18n._ALL_LANGS)
def test_catalog_scripts_and_literals(language):
    # Ignore format fields, symbols, units and acronyms, not whole messages.
    scripts = {'han': r'[一-鿿]', 'kana': r'[ぁ-ヺ]', 'hangul': r'[가-힣]', 'cyrillic': r'[А-яЁё]'}
    allowed = {'zh': {'han'}, 'zh_TW': {'han'}, 'ja': {'han', 'kana'},
               'ko': {'hangul'}, 'ru': {'cyrillic'}}.get(language, set())
    filters = re.compile(r'\*\.(?:\w+|\*)|;;')
    literals = re.compile(r'manifest\.json|rapidocr==[\d.]+|PP-OCRv5|SHA256|GitHub|GitCode|ZIP|JSON|PNG|PDF')
    for key, source in i18n.TEXT['zh'].items():
        value = i18n.TEXT[language][key]
        assert value != key and not re.search(r'[\x00\ufffd]', value), (language, key)
        assert filters.findall(value) == filters.findall(source), (language, key)
        assert set(literals.findall(value)) == set(literals.findall(source)), (language, key)
        text = re.sub(r'\{[^}]+\}', '', value)
        found = {name for name, pattern in scripts.items() if re.search(pattern, text)}
        assert found <= allowed, (language, key, found)
        if allowed and re.search('[a-zA-Z]{2,}', text) and text.strip() not in ('OCR', 'px'):
            assert found, (language, key, text)
        if language in ('fr', 'es'):
            assert not re.search(r'\b(?:ON|OFF)\b', text), (language, key)
        if language != 'en' and len(re.findall('[A-Za-z]+', text)) >= 4:
            assert value.casefold() != i18n.TEXT['en'][key].casefold(), (language, key)


@pytest.mark.parametrize('language', i18n._ALL_LANGS)
def test_referenced_controls_match_their_labels(language):
    t = i18n.TEXT[language]
    assert t['settings_handwriting'] == t['ocr_title']
    assert f"{t['file']} → {t['restore_autosave']}" in t['never_prompt_autosave_recovery_hint']
    for key in ('ocr_selection_hint', 'teaching_c14_ocr_intro'):
        assert f"{t['settings']} → {t['settings_handwriting']}" in t[key], key
    assert f"{t['settings']} → {t['settings_palm_eraser']}" in t['teaching_c14_palm_enable']
    assert t['palm_restore'] in t['teaching_c14_palm_restore']
    assert t['cancel_points'] in t['shape_hint_default']
    assert re.findall(r'\d+', t['ci_preflight']) == ['35', '30']
    for state in ('on', 'off'):
        assert t['pen_defaults_speed_width'] in t['speed_width_' + state]
        assert t['smart_shapes_' + state] in t['teaching_c06_recognition_snap_enable_body']
    for key, label in t.items():
        if key.startswith('pen_defaults_style_'):
            style = key.removeprefix('pen_defaults_style_')
            assert label == t[style if style in ('pen', 'marker', 'laser') else 'pen_' + style], key
    for option in ('pressure', 'density', 'glow_strength', 'nib_aspect'):
        label = t['pen_defaults_option_' + option].removesuffix(' (%)')
        assert t['pen_option_' + option].startswith(label), (language, option)


@pytest.mark.parametrize('language', i18n._ALL_LANGS)
def test_higher_marker_alpha_means_more_opaque(language):
    t = i18n.TEXT[language]
    opacity = t['opacity']
    assert t['opacity'] == opacity
    assert t['opacity_value'].format(value=35).startswith(opacity)
    assert t['pen_defaults_alpha_pct'] == opacity + ' (%)'
    assert opacity.casefold() in t['teaching_interface_layout_title'].casefold()


@pytest.mark.parametrize('language', i18n._ALL_LANGS)
def test_palm_edge_guidance(app, monkeypatch, language):
    from PyQt6.QtCore import QEvent
    from PyQt6.QtGui import QEventPoint
    from PyQt6.QtWidgets import QLabel
    from palm_eraser_settings import PalmEraserSettings
    from test_palm_eraser_settings import Device, Point, Touch, enabled

    monkeypatch.setattr(i18n, 'CURRENT', language)
    t = i18n.TEXT[language]
    edge, together, two_fingers = ('\u638c\u7de3', '\u4e00\u8d77\u79fb\u52d5', '\u5169\u6839\u624b\u6307') if language == 'zh_TW' else (('\u638c\u7f18', '\u4e00\u8d77\u79fb\u52a8', '\u4e24\u6839\u624b\u6307') if language == 'zh' else ('edge of your palm', 'move together', 'two fingers'))
    single, independent, threshold, time = (('\u55ae\u9ede', '\u7368\u7acb', '\u9580\u6abb', '\u78ba\u8a8d\u6642\u9593') if language == 'zh_TW' else (('\u5355\u70b9', '\u72ec\u7acb', '\u95e8\u69db', '\u786e\u8ba4\u65f6\u95f4') if language == 'zh' else ('single', 'independent', 'threshold', 'confirmation time')))
    for key, terms in {
        'palm_hint': (edge, together, two_fingers), 'palm_missing_area': (single, edge),
        'palm_conflict': (independent,), 'palm_sensitivity_hint': (threshold, time),
        'teaching_c14_palm_intro': (edge,),
    }.items():
        for term in terms:
            assert term.casefold() in t[key].casefold(), (key, term)
    widget = PalmEraserSettings()
    labels = {label.text() for label in widget.findChildren(QLabel)}
    assert {t['palm_hint'], t['palm_area_hint'], t['palm_sensitivity_hint']} <= labels
    assert widget.minimumSizeHint().width() <= 260
    enabled(widget)
    # Route synthetic frames through the preview only. No system input or devices.
    def frame(count, kind, state, ms, offset):
        points = [Point(state, 125 + offset + i * 22, 85 + dy, area=None, key=i + 1)
                  for i, dy in enumerate((6, -7, 3)[:count])]
        event = Touch(kind, points, Device(area=False))
        event.timestamp = lambda: ms
        widget.preview.event(event)
        return widget.status_label.text()

    for count, key in ((1, 'palm_missing_area'), (2, 'palm_conflict'), (3, 'palm_wait')):
        start = 1000 * count
        assert frame(count, QEvent.Type.TouchBegin, QEventPoint.State.Pressed, start, 0) == t[key]
        frame(count, QEvent.Type.TouchUpdate, QEventPoint.State.Updated, start + 16, 8)
        status = frame(count, QEvent.Type.TouchUpdate, QEventPoint.State.Updated, start + 32, 24)
        assert status == t['palm_erasing' if count == 3 else key]
        frame(count, QEvent.Type.TouchEnd, QEventPoint.State.Released, start + 60, 24)
    assert widget.status_label.text() == t['palm_finished']


@pytest.mark.parametrize('language', i18n._ALL_LANGS)
def test_camera_and_clear_messages(app, monkeypatch, language):
    from PyQt6.QtWidgets import QWidget
    from media_sources import CameraSource
    from media_workspace import DocumentCameraControls

    monkeypatch.setattr(i18n, 'CURRENT', language)
    owner = QWidget()
    doc = SimpleNamespace(live=True, frame=None)
    doc.stop_live = lambda: setattr(doc, 'live', False)
    owner._ensure_image_annotation = lambda: doc
    camera = Mock()
    controls = DocumentCameraControls(owner, camera_factory=lambda parent: camera)
    assert controls.buttons['media_live'].text() == i18n.tr('media_stop')
    controls._failed('camera_stalled')
    assert not doc.live and controls.buttons['media_live'].text() == i18n.tr('media_live')
    message = controls.status.text()
    assert message == i18n.tr('media_camera_stalled')
    assert str(CameraSource.STALL_SECONDS) in message and message
    assert i18n.tr('media_clear_hint')
    camera.devices.assert_not_called()
    camera.start.assert_not_called()


def test_tw_profile_and_copy_are_not_file_and_restore():
    t = i18n.TEXT['zh_TW']
    for key in ('profile_import_confirm', 'ci_capture_review', 'ci_profile_filter', 'ci_preflight_clock'):
        assert '設定檔' in t[key], key
    assert '原檔案' in t['ci_capture_review']
    assert t['duplicate'] == '複'
    for key in ('teaching_c04_copy_delete_copy_body', 'teaching_c07_format_copy_body'):
        assert '「複」' in t[key]
    assert t['undo'] == '復原'
    assert '文字' in t['ocr_add'] and '文字' in t['ocr_replace']


@pytest.mark.parametrize('language', i18n._ALL_LANGS)
def test_soft_pen_names_and_lesson_controls(language):
    t = i18n.TEXT[language]
    name = t['pen']
    assert t['pen'] == t['pen_defaults_style_pen'] == name
    assert name not in (t['pen_brush'], t['pen_fountain'], t['pen_pencil'])
    for key, source in i18n.TEXT['zh'].items():
        if '软笔' in source:
            assert name in t[key], key
        assert not re.search('普通[笔筆]', t[key]), key
    for style in ('pen', 'fountain', 'brush', 'calligraphy', 'pencil', 'crayon',
                  'chalk', 'neon', 'dashed', 'rainbow', 'arrow'):
        for action in ('choose', 'try'):
            for part in ('title', 'body'):
                key = f'teaching_c02_styles_{action}_{style}_{part}'
                assert t['pen_defaults_style_' + style] in t[key], key
    capture = t['teaching_c02_color_width_preset_capture_body']
    assert f"{t['settings']} → {t['settings_pen_defaults']}" in capture
    assert name in capture and t['pen_defaults_capture'] in capture
    assert t['pen_defaults_enabled'] in t['teaching_c02_color_width_preset_enable_body']
    assert t['marker'] in t['teaching_c02_color_width_preset_apply_body']
    assert t['pen_defaults_speed_width'] in t['teaching_c02_styles_try_pen_body']
    assert t['annotate'] in t['teaching_c05_roam_pen_body']
    assert t['shape_line'] in t['teaching_c06_recognition_snap_choose_line_body']
    assert t['select'] in t['teaching_c09_image_select_mode_body']
    assert 'SELECT' not in t['teaching_c09_image_select_mode_body']
    assert '16' in t['teaching_interface_intro']
