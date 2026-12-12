# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage the bundled companion in ClassIsland's own next-start install queue."""
from dataclasses import dataclass
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import tempfile
import zipfile

PLUGIN_ID = 'myscreendraw.automation'
PACKAGE_NAME = 'ClassIsland.MyScreenDraw.cipx'
ASSET_DIR = 'assets/classisland'
MIN_HOST = (2, 1, 0, 1)
MAX_PACKAGE = 16 * 1024 * 1024


class InstallError(ValueError):
    """Stable, user-translatable diagnostics, without private file contents."""


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d+\.\d+\.\d+(?:\.\d+)?', value):
        raise InstallError('invalid_version')
    parts = tuple(map(int, value.split('.')))
    return parts + (0,) * (4 - len(parts))


def checked_path(path):
    path = Path(os.path.abspath(path))
    for node in (path, *path.parents):
        try:
            info = node.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise InstallError('linked_path')
    return path


def _read(path, limit=MAX_PACKAGE):
    with checked_path(path).open('rb') as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise InstallError('file_too_large')
    return data


def _manifest(data):
    # These four SDK manifest fields are simple top-level scalars. Do not load
    # YAML tags or guess nested configuration from third-party plugin files.
    result = {}
    for line in data.decode('utf-8-sig').splitlines():
        match = re.fullmatch(r'(id|version|apiVersion|entranceAssembly):\s*(.*?)\s*', line)
        if match:
            key, value = match.groups()
            if key in result:
                raise InstallError('invalid_package')
            result[key] = value.strip('\'"')
    if result.get('id') != PLUGIN_ID or result.get('entranceAssembly') != 'ClassIsland.MyScreenDraw.dll':
        raise InstallError('wrong_plugin')
    version(result.get('version'))
    version(result.get('apiVersion'))
    return result


def inspect_package(data):
    try:
        if len(data) > MAX_PACKAGE:
            raise InstallError('file_too_large')
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            seen = set()
            if not 1 <= len(entries) <= 128 or sum(x.file_size for x in entries) > 64 * 1024 * 1024:
                raise InstallError('invalid_package')
            for entry in entries:
                name = entry.filename
                path = PurePosixPath(name)
                if (entry.orig_filename != name or path.is_absolute() or '..' in path.parts or '\\' in name or ':' in name
                        or name.casefold() in seen or stat.S_ISLNK(entry.external_attr >> 16)
                        or entry.flag_bits & 1):
                    raise InstallError('invalid_package')
                seen.add(name.casefold())
            info = _manifest(archive.read('manifest.yml'))
            if not archive.read(info['entranceAssembly']).startswith(b'MZ'):
                raise InstallError('invalid_package')
            if archive.testzip() is not None:
                raise InstallError('invalid_package')
            return info
    except (KeyError, UnicodeError, zipfile.BadZipFile, RuntimeError, OSError) as exc:
        raise InstallError('invalid_package') from exc


def source_files(root):
    root = Path(root)
    return sorted(p for p in root.rglob('*') if p.is_file() and
                  not set(p.relative_to(root).parts) & {'Tests', 'bin', 'obj', 'cipx'} and
                  p.suffix in {'.cs', '.csproj', '.json', '.yml', '.md'})


def source_digest(root):
    """Bind a bundled plugin to its production C# inputs, excluding build outputs."""
    root = Path(root)
    digest = hashlib.sha256()
    for path in source_files(root):
        digest.update(path.relative_to(root).as_posix().encode() + b'\0')
        digest.update(_read(path) + b'\0')
    return digest.hexdigest()


@dataclass(frozen=True)
class Bundle:
    data: bytes
    version: str
    api_version: str
    sha256: str


def load_bundle(resource_root):
    base = Path(resource_root) / ASSET_DIR
    try:
        descriptor = json.loads(_read(base/'bundle.json', 8192))
        data = _read(base/PACKAGE_NAME)
        info = inspect_package(data)
        digest = hashlib.sha256(data).hexdigest()
        if (descriptor.get('id') != PLUGIN_ID or descriptor.get('file') != PACKAGE_NAME
                or descriptor.get('bytes') != len(data) or descriptor.get('sha256') != digest
                or descriptor.get('version') != info['version']
                or descriptor.get('apiVersion') != info['apiVersion']):
            raise InstallError('bundle_damaged')
        source = Path(resource_root)/'plugins/ClassIsland.MyScreenDraw'
        if source.is_dir() and descriptor.get('source_sha256') != source_digest(source):
            raise InstallError('bundle_stale')
        return Bundle(data, info['version'], info['apiVersion'], digest)
    except (OSError, UnicodeError, json.JSONDecodeError, AttributeError) as exc:
        raise InstallError('bundle_missing') from exc


@dataclass(frozen=True)
class Installation:
    executable: Path
    data_dir: Path
    host_version: str


def file_version(path):
    # deps.json uses NuGet package version 1.0.0 even in ClassIsland 2.1.0.1.
    # Read the actual binary version resource instead.
    import ctypes
    from ctypes import wintypes as w
    checked_path(path)
    api = ctypes.WinDLL('version', use_last_error=True)
    api.GetFileVersionInfoSizeW.argtypes = [w.LPCWSTR, ctypes.POINTER(w.DWORD)]
    api.GetFileVersionInfoSizeW.restype = w.DWORD
    api.GetFileVersionInfoW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p]
    api.GetFileVersionInfoW.restype = w.BOOL
    api.VerQueryValueW.argtypes = [ctypes.c_void_p, w.LPCWSTR, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(w.UINT)]
    api.VerQueryValueW.restype = w.BOOL
    unused = w.DWORD()
    size = api.GetFileVersionInfoSizeW(str(path), ctypes.byref(unused))
    if not 0 < size <= 1024 * 1024:
        raise InstallError('host_version_unknown')
    buffer = ctypes.create_string_buffer(size)
    value, length = ctypes.c_void_p(), w.UINT()
    if (not api.GetFileVersionInfoW(str(path), 0, size, buffer)
            or not api.VerQueryValueW(buffer, '\\', ctypes.byref(value), ctypes.byref(length))
            or length.value < 52):
        raise InstallError('host_version_unknown')
    words = ctypes.cast(value, ctypes.POINTER(w.DWORD))
    if words[0] != 0xFEEF04BD:
        raise InstallError('host_version_unknown')
    return '.'.join(str(x) for x in (words[2] >> 16, words[2] & 65535, words[3] >> 16, words[3] & 65535))


def _host_version(directory):
    for name in ('ClassIsland.Core.dll', 'ClassIsland.dll', 'ClassIsland.Desktop.exe', 'ClassIsland.exe'):
        path = directory/name
        if path.is_file():
            try:
                return file_version(path)
            except (InstallError, OSError, AttributeError):
                continue
    raise InstallError('host_version_unknown')


def locate_installation(location):
    """Folder/updater layout, legacy folderClassic, and installer/MSIX data."""
    selected = checked_path(location)
    directory = selected.parent if selected.is_file() else selected
    candidates = [directory]
    if directory.name == 'data':
        candidates.append(directory.parent)
    for base in tuple(candidates):
        if base.is_dir():
            candidates.extend(p for p in base.glob('app-*') if p.is_dir())
    hosts = []
    for candidate in candidates:
        executable = next((candidate/name for name in ('ClassIsland.Desktop.exe', 'ClassIsland.exe')
                           if (candidate/name).is_file()), None)
        if executable is None:
            continue
        try:
            host_version = _host_version(candidate)
        except InstallError:
            continue
        root = candidate.parent if candidate.name.startswith('app-') else candidate
        marker = root/'PackageType'
        package_type = _read(marker, 128).decode('utf-8-sig').strip() if marker.is_file() else 'folderClassic'
        if package_type == 'folder':
            data = root/'data'
        elif package_type in ('installer', 'msix'):
            if not os.environ.get('APPDATA'):
                raise InstallError('data_not_found')
            data = Path(os.environ['APPDATA'])/'ClassIsland/Data'
        elif package_type == 'folderClassic':
            data = candidate
        else:
            raise InstallError('unsupported_host')
        if not checked_path(data/'Settings.json').is_file():
            continue
        checked_path(executable)
        hosts.append(Installation(executable, checked_path(data), host_version))
    if not hosts:
        raise InstallError('host_not_found')
    if len({x.data_dir for x in hosts}) != 1:
        raise InstallError('ambiguous_host')
    host = max(hosts, key=lambda x: version(x.host_version))
    if version(host.host_version) < MIN_HOST or version(host.host_version)[0] != 2:
        raise InstallError('unsupported_host')
    return host


def registered_locations():
    if os.name != 'nt':
        return ()
    import winreg
    result = set()
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for key in (r'Software\Classes\classisland\shell\open\command',
                    r'Software\Microsoft\Windows\CurrentVersion\App Paths\ClassIsland.exe'):
            try:
                with winreg.OpenKey(hive, key) as handle:
                    value = winreg.QueryValue(handle, None)
                match = re.match(r'\s*(?:"([^"]+\.exe)"|(.+?\.exe))(?:\s|$)', value, re.I)
                if match:
                    result.add(os.path.expandvars(match.group(1) or match.group(2)))
            except OSError:
                pass
    return tuple(sorted(result))


def discover_installations():
    from classisland_capture import running_installations
    results = {}
    try:
        running = running_installations()
    except OSError:
        running = ()
    for location in (*running, *registered_locations()):
        try:
            host = locate_installation(location)
            results[host.data_dir] = host
        except (InstallError, OSError, ValueError):
            continue
    return tuple(results.values())


def stage_install(bundle, host):
    """Atomic queue write. Never unpack into live Plugins or touch Config/Plugins."""
    host = locate_installation(host.executable)
    if version(host.host_version) < version(bundle.api_version):
        raise InstallError('unsupported_host')
    if hashlib.sha256(bundle.data).hexdigest() != bundle.sha256:
        raise InstallError('bundle_damaged')
    info = inspect_package(bundle.data)
    if (info['version'], info['apiVersion']) != (bundle.version, bundle.api_version):
        raise InstallError('bundle_damaged')
    queue = checked_path(host.data_dir/'Cache/PluginPackages')
    target = checked_path(queue/(PLUGIN_ID+'.cipx'))
    # Any pending copy of this companion takes precedence at next startup.
    pending_companion = []
    if queue.exists():
        for pending in queue.glob('*.cipx'):
            try:
                existing = inspect_package(_read(pending))
            except InstallError as exc:
                if exc.args[0] == 'wrong_plugin' and pending != target:
                    continue
                raise InstallError('pending_conflict') from exc
            pending_companion.append((pending, existing))
    if len(pending_companion) > 1:
        raise InstallError('pending_conflict')
    if pending_companion:
        pending, existing = pending_companion[0]
        if version(existing['version']) > version(bundle.version):
            return 'newer_pending'
        if pending != target:
            raise InstallError('pending_conflict')
    manifest = checked_path(host.data_dir/'Plugins'/PLUGIN_ID/'manifest.yml')
    if manifest.is_file():
        installed = _manifest(_read(manifest, 65536))
        if version(installed['version']) > version(bundle.version):
            if target.exists():
                raise InstallError('pending_conflict')
            return 'newer_installed'
        if (version(installed['version']) == version(bundle.version) and not target.exists()
                and not (manifest.parent/'.uninstall').exists()
                and checked_path(manifest.parent/'ClassIsland.MyScreenDraw.dll').is_file()):
            return 'installed'
    if target.exists() and _read(target) == bundle.data:
        return 'pending'
    queue.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=queue, prefix='.myscreendraw-', suffix='.tmp', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(bundle.data)
            stream.flush()
            os.fsync(stream.fileno())
        checked_path(target)
        os.replace(temporary, target)
        temporary = None
        if hashlib.sha256(_read(target)).hexdigest() != bundle.sha256:
            raise InstallError('write_failed')
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return 'staged'
