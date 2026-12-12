# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import pytest
import classisland_capture as capture
from test_classisland_schedule import synthetic_profile


@pytest.fixture
def installation(tmp_path):
    root = tmp_path / 'ClassIsland' / 'data'
    (root / 'Profiles').mkdir(parents=True)
    (root / 'Settings.json').write_text(json.dumps({'SelectedProfile': 'sample.json'}), encoding='utf-8')
    (root / 'Profiles/sample.json').write_text(json.dumps(synthetic_profile()), encoding='utf-8')
    return root


def test_captures_selected_file_without_writes_or_private_names(installation):
    before = {p: p.read_bytes() for p in installation.rglob('*.json')}
    result = capture.capture_installation(installation.parent)
    assert len(result.profile.plans) == 1
    assert result.profile.supported
    assert 'PRIVATE_SENTINEL' not in repr(result.profile)
    assert {p: p.read_bytes() for p in before} == before
    assert capture.revalidate_capture(result) == result.profile


@pytest.mark.parametrize('name', ['../secret.json', r'..\secret.json', 'C:\\secret.json', '/x.json',
                                 'sample.json:secret', '', None, '_management-profile.json'])
def test_invalid_selector_never_reads_another_file(installation, name):
    (installation / 'Settings.json').write_text(json.dumps({'SelectedProfile': name}), encoding='utf-8')
    with pytest.raises(capture.CaptureError, match='invalid_selected_profile'):
        capture.capture_installation(installation)


def test_changed_profile_cannot_apply_old_preview(installation):
    result = capture.capture_installation(installation)
    source = installation / 'Profiles/sample.json'
    source.write_bytes(source.read_bytes() + b' ')
    with pytest.raises(capture.CaptureError, match='source_changed'):
        capture.revalidate_capture(result)


def test_updated_app_layout_and_duplicate_installations(installation, monkeypatch):
    exe = installation.parent / 'app-2.1.0' / 'ClassIsland.exe'
    exe.parent.mkdir()
    exe.touch()
    monkeypatch.setattr(capture, 'running_installations', lambda: (exe, exe))
    monkeypatch.setattr(capture, 'user_management_settings', lambda: ())
    assert len(capture.capture_current_profiles()) == 1


def test_ambiguous_roots_do_not_guess(installation):
    (installation.parent / 'Settings.json').write_text('{}')
    with pytest.raises(capture.CaptureError, match='ambiguous_source'):
        capture.capture_installation(installation.parent)


@pytest.mark.parametrize('content', ['{', '[]', '{"SelectedProfile":"a","SelectedProfile":"b"}'])
def test_invalid_settings_are_rejected(installation, content):
    (installation / 'Settings.json').write_text(content)
    with pytest.raises(capture.CaptureError, match='invalid_settings'):
        capture.capture_installation(installation)


def test_managed_profile_not_mistaken_for_selected_local_profile(installation):
    folder = installation / 'Management'
    folder.mkdir()
    (folder / 'Settings.json').write_text('{"IsManagementEnabled":true}')
    with pytest.raises(capture.CaptureError, match='managed_profile'):
        capture.capture_installation(installation)


def test_failed_persistence_keeps_widget_profile(installation):
    from PyQt6.QtWidgets import QApplication
    from classisland_ui import ClassIslandSettingsWidget
    app = QApplication.instance() or QApplication([])
    widget = ClassIslandSettingsWidget(apply_profile=lambda value: False)
    assert not widget.import_file(installation / 'Profiles/sample.json')
    assert widget.profile is None
    widget.deleteLater()


def test_cancel_capture_never_applies(installation, monkeypatch):
    from PyQt6.QtWidgets import QApplication, QDialog
    from classisland_ui import ClassIslandSettingsWidget
    app = QApplication.instance() or QApplication([])
    applied = []
    widget = ClassIslandSettingsWidget(apply_profile=lambda value: applied.append(value))
    monkeypatch.setattr(QDialog, 'exec', lambda self: QDialog.DialogCode.Rejected)
    assert not widget.review_capture((capture.capture_installation(installation),))
    assert not applied
    widget.deleteLater()


def test_global_management_switch_and_late_enabling_are_checked(installation, tmp_path):
    settings = tmp_path / 'management-settings.json'
    settings.write_text('{"IsManagementEnabled":false}')
    result = capture.capture_installation(installation, management_settings=(settings,))
    settings.write_text('{"IsManagementEnabled":true}')
    with pytest.raises(capture.CaptureError, match='managed_profile'):
        capture.revalidate_capture(result)


def test_native_discovery_only_queries_same_user_and_session(monkeypatch):
    from types import SimpleNamespace as NS
    import software_guard
    class Adapter:
        def __init__(self, **kwargs):
            assert kwargs == {'match_process_names':True}
        def current_principal(self):
            return NS(user_sid='same', session_id=1)
        def candidate_pids(self, names):
            assert names == {'classisland.exe', 'classisland.desktop.exe'}
            return [100, 101, 102]
        def read_process(self, pid):
            return NS(user_sid='same' if pid != 101 else 'other',
                      session_id=2 if pid == 102 else 1, image_path='synthetic/ClassIsland.exe')
    monkeypatch.setattr(software_guard, 'WindowsProcessAdapter', Adapter)
    if capture.os.name == 'nt':
        assert capture.running_installations() == ('synthetic/ClassIsland.exe',)


def test_installer_marker_selects_roaming_data_only(installation, tmp_path, monkeypatch):
    import shutil
    roaming = tmp_path / 'Roaming'
    target = roaming / 'ClassIsland' / 'Data'
    shutil.copytree(installation, target)
    (installation.parent / 'PackageType').write_text('installer\n')
    exe = installation.parent / 'app-2.1' / 'ClassIsland.exe'
    exe.parent.mkdir(); exe.touch()
    monkeypatch.setenv('APPDATA', str(roaming))
    result = capture.capture_installation(exe)
    assert result.data_dir == target


def test_unmarked_executable_does_not_guess_roaming_profile(installation, tmp_path, monkeypatch):
    monkeypatch.setenv('APPDATA', str(installation.parent.parent))
    exe = tmp_path / 'unrelated' / 'ClassIsland.exe'
    exe.parent.mkdir(); exe.touch()
    with pytest.raises(capture.CaptureError, match='source_not_found'):
        capture.capture_installation(exe)


def test_custom_underscore_filename_is_allowed(installation):
    (installation / 'Profiles/sample.json').rename(installation / 'Profiles/_custom.json')
    (installation / 'Settings.json').write_text('{"SelectedProfile":"_custom.json"}')
    assert capture.capture_installation(installation).profile.supported


@pytest.mark.parametrize('failure', ['changed', 'persistence'])
def test_review_failure_keeps_previous_profile(installation, monkeypatch, failure):
    from PyQt6.QtWidgets import QApplication, QDialog
    from classisland_ui import ClassIslandSettingsWidget
    app = QApplication.instance() or QApplication([])
    old = capture.capture_installation(installation).profile
    applied = []
    widget = ClassIslandSettingsWidget(apply_profile=lambda value: applied.append(value) or False)
    widget.set_profile(old)
    selected = capture.capture_installation(installation)
    def confirm(dialog):
        if failure == 'changed':
            path = installation / 'Profiles/sample.json'
            path.write_bytes(path.read_bytes() + b' ')
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(QDialog, 'exec', confirm)
    assert not widget.review_capture((selected,))
    assert widget.profile is old
    assert len(applied) == (failure == 'persistence')
    widget.deleteLater()


def test_cancelled_or_hidden_capture_cannot_open_late_review(installation, monkeypatch):
    from concurrent.futures import Future
    from PyQt6.QtWidgets import QApplication
    from classisland_ui import ClassIslandSettingsWidget
    app = QApplication.instance() or QApplication([])
    widget = ClassIslandSettingsWidget()
    monkeypatch.setattr(widget, 'review_capture', lambda _: pytest.fail('late review'))
    future = Future()
    widget._capture_future = future
    widget.cancel_capture()
    widget._capture_finished()
    assert future.cancelled() and widget._capture_future is None
    future = Future(); future.set_result((capture.capture_installation(installation),))
    widget._capture_future = future
    widget.hide()
    widget._capture_finished()
    assert widget._capture_future is None and widget.profile is None
    widget.deleteLater()
