# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import io
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import zipfile

import pytest

import classisland_plugin_install as install

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def bundle():
    return install.load_bundle(ROOT)


@pytest.fixture
def host(tmp_path, monkeypatch):
    root = tmp_path/'ClassIsland'
    root.mkdir()
    (root/'ClassIsland.exe').write_bytes(b'MZsynthetic')
    (root/'PackageType').write_text('folder\n')
    (root/'data').mkdir()
    (root/'data/Settings.json').write_text('{"preserve":"original"}')
    monkeypatch.setattr(install, 'file_version', lambda _: '2.1.0.1')
    return install.locate_installation(root)


def rewrite_package(bundle, *, version=None, extra=None, plugin_id=None):
    result = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(bundle.data)) as old, zipfile.ZipFile(result, 'w') as new:
        for name in old.namelist():
            data = old.read(name)
            if name == 'manifest.yml':
                text = data.decode('utf-8-sig')
                if version:
                    text = text.replace('version: '+bundle.version, 'version: '+version)
                if plugin_id:
                    text = text.replace('id: '+install.PLUGIN_ID, 'id: '+plugin_id)
                data = text.encode('utf-8')
            new.writestr(name, data)
        if extra:
            entry = zipfile.ZipInfo()
            entry.filename = entry.orig_filename = extra
            new.writestr(entry, b'synthetic')
    data = result.getvalue()
    return install.Bundle(data, version or bundle.version, bundle.api_version, hashlib.sha256(data).hexdigest())


def installed(host, bundle, version=None):
    directory = host.data_dir/'Plugins'/install.PLUGIN_ID
    directory.mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(rewrite_package(bundle, version=version).data)) as archive:
        (directory/'manifest.yml').write_bytes(archive.read('manifest.yml'))
        (directory/'ClassIsland.MyScreenDraw.dll').write_bytes(archive.read('ClassIsland.MyScreenDraw.dll'))
    return directory


def test_real_bundled_package_has_companion_and_matching_sources(bundle):
    assert install.inspect_package(bundle.data)['id'] == install.PLUGIN_ID
    with zipfile.ZipFile(io.BytesIO(bundle.data)) as archive:
        assert {'LICENSE', 'README.md', 'ClassIsland.MyScreenDraw.dll'} <= set(archive.namelist())


def test_queue_install_is_atomic_and_does_not_touch_existing_plugins_or_pairing(host, bundle):
    old = installed(host, bundle, '6.5.0.0')
    config = host.data_dir/'Config/Plugins'/install.PLUGIN_ID
    config.mkdir(parents=True)
    (config/'settings.json').write_text('preserve pairing')
    unrelated = host.data_dir/'Plugins/other/keep.dll'
    unrelated.parent.mkdir()
    unrelated.write_bytes(b'keep')
    before = {p: p.read_bytes() for p in host.data_dir.rglob('*') if p.is_file()}
    assert install.stage_install(bundle, host) == 'staged'
    target = host.data_dir/'Cache/PluginPackages'/f'{install.PLUGIN_ID}.cipx'
    assert target.read_bytes() == bundle.data
    assert all(p.read_bytes() == contents for p, contents in before.items())
    assert not list(target.parent.glob('*.tmp'))
    assert install.stage_install(bundle, host) == 'pending'
    assert (old/'manifest.yml').read_bytes() == before[old/'manifest.yml']


@pytest.mark.parametrize('newer,expected', [(False, 'installed'), (True, 'newer_installed')])
def test_installed_same_or_newer_is_preserved(host, bundle, newer, expected):
    installed(host, bundle, '9.0.0.0' if newer else None)
    assert install.stage_install(bundle, host) == expected
    assert not (host.data_dir/'Cache/PluginPackages').exists()


def test_missing_dll_with_existing_manifest_can_be_repaired(host, bundle):
    folder = installed(host, bundle)
    (folder/'ClassIsland.MyScreenDraw.dll').unlink()
    assert install.stage_install(bundle, host) == 'staged'


def test_newer_pending_package_is_not_downgraded(host, bundle):
    newer = rewrite_package(bundle, version='9.0.0.0')
    queue = host.data_dir/'Cache/PluginPackages'
    queue.mkdir(parents=True)
    target = queue/'companion-update.cipx'
    target.write_bytes(newer.data)
    assert install.stage_install(bundle, host) == 'newer_pending'
    assert target.read_bytes() == newer.data


def test_other_plugin_queue_is_preserved(host, bundle):
    queue = host.data_dir/'Cache/PluginPackages'
    queue.mkdir(parents=True)
    other = rewrite_package(bundle, plugin_id='other.plugin')
    (queue/'other.cipx').write_bytes(other.data)
    assert install.stage_install(bundle, host) == 'staged'
    assert (queue/'other.cipx').read_bytes() == other.data


def test_duplicate_companion_queue_never_reports_success(host, bundle):
    queue = host.data_dir/'Cache/PluginPackages'
    queue.mkdir(parents=True)
    (queue/'unexpected.cipx').write_bytes(bundle.data)
    with pytest.raises(install.InstallError, match='pending_conflict'):
        install.stage_install(bundle, host)


def test_duplicate_companion_cannot_hide_behind_matching_pending_copy(host, bundle):
    assert install.stage_install(bundle, host) == 'staged'
    (host.data_dir/'Cache/PluginPackages/duplicate.cipx').write_bytes(bundle.data)
    with pytest.raises(install.InstallError, match='pending_conflict'):
        install.stage_install(bundle, host)


def test_write_failure_preserves_previous_queue_and_removes_own_temp(host, bundle, monkeypatch):
    queue = host.data_dir/'Cache/PluginPackages'
    queue.mkdir(parents=True)
    target = queue/f'{install.PLUGIN_ID}.cipx'
    old = rewrite_package(bundle, version='6.5.0.0').data
    target.write_bytes(old)
    monkeypatch.setattr(install.os, 'replace', Mock(side_effect=PermissionError()))
    with pytest.raises(PermissionError):
        install.stage_install(bundle, host)
    assert target.read_bytes() == old and list(queue.iterdir()) == [target]


@pytest.mark.parametrize('entry', ['../outside.dll', 'C:/outside.dll', 'folder\\escape.dll', '/outside.dll', 'MANIFEST.YML'])
def test_unsafe_or_duplicate_archive_entries_never_enter_queue(host, bundle, entry):
    with pytest.raises(install.InstallError):
        install.stage_install(rewrite_package(bundle, extra=entry), host)
    assert not (host.data_dir/'Cache').exists()


def test_wrong_plugin_is_rejected(host, bundle):
    with pytest.raises(install.InstallError, match='wrong_plugin'):
        install.stage_install(rewrite_package(bundle, plugin_id='unexpected'), host)


@pytest.mark.parametrize('change', ['hash', 'bytes', 'version', 'id', 'file'])
def test_bundle_descriptor_mismatch_is_detected(tmp_path, bundle, change):
    import shutil
    assets = tmp_path/install.ASSET_DIR
    shutil.copytree(ROOT/install.ASSET_DIR, assets)
    descriptor = json.loads((assets/'bundle.json').read_text())
    descriptor[change if change != 'hash' else 'sha256'] = 'wrong'
    (assets/'bundle.json').write_text(json.dumps(descriptor))
    with pytest.raises(install.InstallError, match='bundle_damaged'):
        install.load_bundle(tmp_path)


@pytest.mark.parametrize('kind', ['folder', 'folderClassic', 'installer', 'msix', 'updated', 'data'])
def test_supported_installation_layouts(tmp_path, monkeypatch, kind):
    root = tmp_path/'CI'
    root.mkdir()
    directory = root/'app-2.1.0.1-0' if kind in ('updated', 'data') else root
    directory.mkdir(exist_ok=True)
    (directory/'ClassIsland.Desktop.exe').write_bytes(b'MZtest')
    (root/'PackageType').write_text('folder' if kind in ('updated','data') else kind)
    roaming = tmp_path/'roaming'
    monkeypatch.setenv('APPDATA', str(roaming))
    data = roaming/'ClassIsland/Data' if kind in ('installer','msix') else root if kind == 'folderClassic' else root/'data'
    data.mkdir(parents=True, exist_ok=True)
    (data/'Settings.json').write_text('{}')
    monkeypatch.setattr(install, 'file_version', lambda _: '2.1.0.1')
    selected = data if kind == 'data' else root
    assert install.locate_installation(selected).data_dir == data


@pytest.mark.parametrize('host_version', ['1.7.0.0', '2.1.0.0', '3.0.0.0'])
def test_incompatible_host_is_rejected(host, monkeypatch, host_version):
    monkeypatch.setattr(install, 'file_version', lambda _: host_version)
    with pytest.raises(install.InstallError, match='unsupported_host'):
        install.locate_installation(host.executable)


def test_host_without_settings_is_not_modified(host, bundle):
    (host.data_dir/'Settings.json').unlink()
    with pytest.raises(install.InstallError, match='host_not_found'):
        install.stage_install(bundle, host)


def test_discovery_deduplicates_same_data_root(host, monkeypatch):
    import classisland_capture
    monkeypatch.setattr(classisland_capture, 'running_installations', lambda: (host.executable,))
    monkeypatch.setattr(install, 'registered_locations', lambda: (str(host.executable),))
    assert install.discover_installations() == (host,)


def test_source_and_spec_inventory_require_exact_companion_package(bundle):
    from release_artifact import teaching_inventory
    inventory = teaching_inventory(ROOT)
    assert inventory['_internal/'+install.ASSET_DIR+'/'+install.PACKAGE_NAME] == bundle.sha256
    assert '_internal/'+install.ASSET_DIR+'/bundle.json' in inventory


@pytest.fixture
def widget(host, monkeypatch):
    import i18n
    monkeypatch.setattr(i18n, 'CURRENT', 'zh')
    from PyQt6.QtWidgets import QApplication
    from classisland_plugin_ui import PluginInstallWidget
    app = QApplication.instance() or QApplication([])
    context = SimpleNamespace(paths=SimpleNamespace(resource_dir=ROOT, practice=False), embedded=False, ui_active=True)
    panel = SimpleNamespace(runtime_context=context)
    result = PluginInstallWidget(panel)
    monkeypatch.setattr(install, 'discover_installations', lambda: (host,))
    yield result
    result.close()
    result.deleteLater()
    app.processEvents()


def test_one_click_stages_real_bundle_and_result_survives_refresh(widget, host):
    widget.button.click()
    assert '重启' in widget.result.text()
    assert (host.data_dir/'Cache/PluginPackages'/f'{install.PLUGIN_ID}.cipx').exists()
    assert widget.button.isEnabled()
    widget.button.click()
    assert '队列' in widget.result.text()


def test_cancel_location_selection_does_not_write_anything(widget, host, monkeypatch):
    monkeypatch.setattr(widget, '_choose', lambda: None)
    widget.button.click()
    assert not (host.data_dir/'Cache').exists()
    assert widget.button.isEnabled()


def test_installer_respects_isolated_practice_context(widget, host):
    widget.panel.runtime_context.paths.practice = True
    widget.install()
    assert not (host.data_dir/'Cache').exists()


def test_install_failure_has_no_success_message(widget, host, monkeypatch):
    monkeypatch.setattr(install, 'stage_install', Mock(side_effect=PermissionError()))
    widget.button.click()
    assert '未完成' in widget.result.text()
    assert widget.button.isEnabled()
