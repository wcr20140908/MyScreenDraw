# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise translated controls with no active servers, external apps or devices."""
from datetime import datetime, timedelta
from string import Formatter
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QLocale

import i18n
from automation_integration import AutomationSettings
from classisland_ui import ClassIslandSettingsWidget, PasswordDialog, PreflightResultDialog
from handwriting_ocr import OCRCode, OCRResult
from software_guard_ui import SoftwareGuardWidget
from startup_preferences import normalize_language
from test_upgrade_settings import app, rig


def test_localized_formats_match():
    def fields(text):
        return sorted((key, spec, conversion or '') for _, key, spec, conversion in Formatter().parse(text)
                      if key is not None)
    for key, source in i18n.TEXT['en'].items():
        for language in i18n._ALL_LANGS:
            assert fields(i18n.TEXT[language][key]) == fields(source), (language, key)


@pytest.mark.parametrize('territory,expected', [('TW', 'zh_TW'), ('HK', 'zh_TW'), ('MO', 'zh_TW'), ('CN', 'zh')])
def test_chinese_system_locale(monkeypatch, territory, expected):
    monkeypatch.setattr(QLocale, 'system', lambda: QLocale('zh_' + territory))
    assert i18n.system_language() == expected
    assert normalize_language('zh-TW') == 'zh_TW'


@pytest.mark.parametrize('locale', ['fr_FR', 'es_ES', 'de_DE', 'ru_RU', 'ko_KR', 'ja_JP'])
def test_non_offered_system_locales_fall_back_to_english(monkeypatch, locale):
    monkeypatch.setattr(QLocale, 'system', lambda: QLocale(locale))
    assert i18n.system_language() == 'en'


@pytest.mark.parametrize('language', i18n._ALL_LANGS)
def test_localized_controls(app, monkeypatch, language):
    monkeypatch.setattr(i18n, 'CURRENT', language)
    strings = i18n.TEXT[language]
    context = SimpleNamespace(paths=SimpleNamespace(practice=False), embedded=False)
    owner = SimpleNamespace(panel=SimpleNamespace(runtime_context=context), preferences={'enabled': True},
                            server=SimpleNamespace(last_client_at=None), last_result='',
                            set_enabled=Mock(), status_changed=Mock())
    bridge = AutomationSettings(owner)
    from board_backgrounds import BACKGROUND_TEMPLATES
    from board_backgrounds_ui import BackgroundPickerDialog
    backgrounds = BackgroundPickerDialog()
    for index, kind in enumerate(BACKGROUND_TEMPLATES):
        assert backgrounds.background_list.item(index).text() == strings['background_' + kind]
    settings = ClassIslandSettingsWidget()
    password = PasswordDialog()
    guard = SoftwareGuardWidget()
    preflight = PreflightResultDialog(datetime.now() + timedelta(seconds=20), [('test', True)])
    for widget, key in ((bridge.status, 'automation_waiting'), (bridge.copy_button, 'automation_copy_pairing'),
                        (bridge.plugin_installer.button, 'ci_plugin_install'), (settings.capture_button, 'ci_capture_current'),
                        (settings.preflight_checkbox, 'ci_preflight'), (preflight.close_button, 'close'),
                        (guard.custom_warning, 'guard_warning'), (guard.custom_add_button, 'guard_add')):
        assert widget.text() == strings[key], (language, key)
        if language != 'en' and key in ('automation_waiting', 'automation_copy_pairing'):
            assert widget.text() != i18n.TEXT['en'][key]
    assert password.password_edit.placeholderText() == strings['ci_password']
    assert strings['ci_check_passed'] in preflight.result_labels[0].text()
    for code in OCRCode:
        assert OCRResult(code).message == strings['ocr_' + code.value]
    if language == 'zh':
        assert (bridge.status.text(), bridge.copy_button.text()) == ('已开启，等待插件连接', '复制配对信息')
    if language == 'zh_TW':
        assert bridge.copy_button.text() == '複製配對資訊'
        assert strings['settings'] == '設定' and strings['save'] == '儲存'
        for key in ('ocr_error_signature', 'ocr_error_unpublished', 'ocr_error_descriptor_missing'):
            assert '簽名' in strings[key] and '籤名' not in strings[key]
    owner.set_enabled.assert_not_called()


@pytest.mark.parametrize('language', i18n._ALL_LANGS)
def test_soft_pen_entry_and_preset(app, rig, monkeypatch, language):
    monkeypatch.setattr(i18n, 'CURRENT', language)
    panel, _ = rig.fresh()
    panel.apply_theme()
    panel.set_submenu_animations_enabled(False, persist=False)
    panel.show_only_sub(panel.annotate_sub)
    app.processEvents()
    t = i18n.TEXT[language]
    button = panel.pen_style_buttons['pen']
    assert button.text() == button.toolTip() == t['pen']
    assert button.width() >= button.sizeHint().width()
    panel.open_settings_panel()
    panel.settings_navigation.select_page('pens')
    app.processEvents()
    combo = panel.pen_defaults_editor.pen_combo
    index = combo.findData('pen')
    assert index >= 0 and combo.itemText(index) == t['pen']
    assert panel.pen_defaults_checkbox.text() == t['pen_defaults_enabled']
    assert panel.pen_defaults_editor.capture_button.text() == t['pen_defaults_capture']


@pytest.mark.parametrize('language', i18n._ALL_LANGS)
def test_project_errors_are_localized_at_display_time(app, monkeypatch, language, tmp_path):
    import main
    import persistence

    monkeypatch.setattr(i18n, 'CURRENT', 'en')
    errors = []
    for data, key, values in (
            ([], 'project_invalid_format', {}),
            ({'pages': []}, 'project_invalid_pages', {'limit': persistence.MAX_PAGES}),
            ({'pages': [{}, {'texts': False}]}, 'project_invalid_page', {'page': 2}),
            ({'pages': [{}], 'schema_version': 999}, 'project_unsupported_version', {})):
        with pytest.raises(ValueError) as error:
            persistence.normalize_project_data(data)
        errors.append((error.value, key, values))
    path = tmp_path / 'example.msd'
    path.write_bytes(b'x' * 1025)
    with pytest.raises(ValueError) as error:
        persistence.ensure_file_size(path, 1024)
    errors.append((error.value, 'project_size_limit', {'limit': '1 KiB'}))
    monkeypatch.setattr(i18n, 'CURRENT', language)
    for error, key, values in errors:
        assert main.runtime_io_message(error, str(path)) == i18n.TEXT[language][key].format(**values)
    if language == 'zh_TW':
        assert i18n.tr('open_project') == '開啟專案'


@pytest.mark.parametrize('size,dpr', [(16, 1), (22, 1.5), (24, 2)])
def test_toolbar_icons_are_registered_distinct_and_visible(app, size, dpr):
    from main import ControlPanel
    from settings_navigation import _PAGE_ICONS
    from ui_icons import _DRAWERS, make_ui_pixmap
    actions = ControlPanel.ICON_ACTIONS + ControlPanel.ICON_WB_ACTIONS
    names = [icon for _, icon, *_ in actions]
    assert len(names) == len(set(names))
    assert set(names + list(_PAGE_ICONS.values())) <= _DRAWERS.keys()
    images = {}
    for name in _DRAWERS:
        image = make_ui_pixmap(name, '#213445', size, dpr).toImage()
        pixels = image.constBits().asstring(image.sizeInBytes())
        assert any(pixels), name
        assert pixels not in images, (name, images.get(pixels))
        images[pixels] = name
