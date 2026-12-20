# SPDX-License-Identifier: GPL-3.0-or-later
"""Fail-closed release gates; stdlib only, no application import or GUI.

Receipts are local build evidence, not signatures. Only build.ps1 records successful
acceptance. Publishing verifies existing evidence and never regenerates it.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
import zipfile
import zlib

SOURCE_REQUIRED = ('main.py', 'version.py', 'version_info.txt', 'MyScreenDraw.spec',
                   'build.ps1', 'create_release.ps1', 'release_artifact.py',
                   'packaging_policy.py', 'portable_archive.py', 'LICENSE',
                   'THIRD_PARTY_LICENSES.txt', 'requirements.txt', 'requirements.lock',
                   'requirements-build.lock')
REQUIRED_FILES = ('MyScreenDraw.exe', 'RELEASE-MANIFEST.json', 'LICENSE',
                  'THIRD_PARTY_LICENSES.txt',
                  '_internal/PyQt6/Qt6/plugins/platforms/qwindows.dll',
                  '_internal/PyQt6/Qt6/plugins/platforms/qoffscreen.dll',
                  '_internal/PyQt6/Qt6/plugins/imageformats/qjpeg.dll',
                  '_internal/PyQt6/Qt6/plugins/imageformats/qpdf.dll',
                  '_internal/PyQt6/Qt6/plugins/imageformats/qsvg.dll',
                  '_internal/PyQt6/Qt6/bin/Qt6Pdf.dll',
                  '_internal/PyQt6/Qt6/bin/Qt6Svg.dll',
                  '_internal/PyQt6/Qt6/bin/Qt6Network.dll',
                  '_internal/PyQt6/Qt6/bin/opengl32sw.dll',
                  '_internal/_ssl.pyd',
                  '_internal/libcrypto-3.dll',
                  '_internal/libssl-3.dll',
                  '_internal/_cffi_backend.cp311-win_amd64.pyd',
                  '_internal/cryptography/hazmat/bindings/_rust.pyd')
from packaging_policy import SUPPORTED_QTBASE_TRANSLATIONS
REQUIRED_FILES += tuple('_internal/PyQt6/Qt6/translations/' + name.replace('zh_cn', 'zh_CN').replace('zh_tw', 'zh_TW')
                        for name in sorted(SUPPORTED_QTBASE_TRANSLATIONS))
TRADITIONAL_CHINESE_FILES = ('_internal/PyQt6/Qt6/translations/qtbase_zh_TW.qm',
                             '_internal/zhconv/zhcdict.json',
                             '_internal/locale-licenses/zhconv/LICENSE',
                             '_internal/locale-licenses/zhconv/LICENSE.data')
REQUIRED_FILES += TRADITIONAL_CHINESE_FILES[1:]
# Qt wheel pinned by requirements.lock. Do not retroactively require these
# DLLs in an already published Beta 1 or an older stable package.
MEDIA_RUNTIME_FILES = tuple('_internal/PyQt6/' + path for path in (
    'QtMultimedia.pyd', 'Qt6/bin/Qt6Multimedia.dll',
    'Qt6/plugins/multimedia/ffmpegmediaplugin.dll', 'Qt6/plugins/multimedia/windowsmediaplugin.dll',
    'Qt6/bin/avcodec-61.dll', 'Qt6/bin/avformat-61.dll', 'Qt6/bin/avutil-59.dll',
    'Qt6/bin/swresample-5.dll', 'Qt6/bin/swscale-8.dll'))


def media_runtime_files(version):
    base, _, suffix = version.partition('-')
    numeric = tuple(map(int, base.split('.')))
    return MEDIA_RUNTIME_FILES if (numeric > (6, 5, 0) or numeric == (6, 5, 0)
        and (not suffix or int(suffix.removeprefix('beta.')) >= 2)) else ()


def required_files(version):
    if media_runtime_files(version):
        return REQUIRED_FILES + MEDIA_RUNTIME_FILES
    return tuple(name for name in REQUIRED_FILES if name not in TRADITIONAL_CHINESE_FILES)


CHECKS = ('unit_tests', 'staging_smoke', 'extracted_files', 'extracted_smoke')
FORBIDDEN_BINARY_NAMES = frozenset({
    'libcrypto-3-x64.dll', 'libssl-3-x64.dll', 'qminimal.dll', 'qopensslbackend.dll',
})
FORBIDDEN_BINARY_PREFIXES = ('api-ms-win-', 'ext-ms-win-')


# Original Windows opencv-python-headless 5.1.0.95 runtime sources.
# Its PyInstaller hook requires source-form imports; update these hashes only
# together with requirements-ocr.lock and a verified frozen payload.
OPENCV_RUNTIME_VERSION = "5.1.0.95"
OPENCV_RUNTIME_FILES = {
    '_internal/cv2/__init__.py': '30be05f65e1b087d9e086cfdd16b198d1d4c7110d4b82b1b4f10143369e63f9a',
    '_internal/cv2/config-3.py': 'de28c7b5213cca148f09469916584611b3d66c1c8c432880259d6a3a92380213',
    '_internal/cv2/config.py': '6c6367abce55995ae4a8d3c199420ec53afab287cb17dfc2f430378af75dd301',
    '_internal/cv2/data/__init__.py': 'f4ce16721ed7f623a4dcc443ba600d1856db610cb2c3d53c13a8ca028cc68f6d',
    '_internal/cv2/load_config_py3.py': '074dfaf20ac94f2ca3815393de3a394944470334c51a85b9521f452e0e17bb85',
    '_internal/cv2/mat_wrapper/__init__.py': 'c44707ea1c76f35518ae572b6c1989d76c2ada7e850432e41805dfe112d4e306',
    '_internal/cv2/misc/__init__.py': '495bd79594cce174673e372c85c4dd8f4ffdf2b3a73fd4623955b0d55de0d462',
    '_internal/cv2/misc/version.py': 'c93a418793fcb15b9b4316c0741b8336740e490e94f3b7d1ebe8cd5f6f23815c',
    '_internal/cv2/typing/__init__.py': 'ee7d5c14de6946b1ceaa31cefcfbbc0016617259f3f7255db700c7c41791e922',
    '_internal/cv2/utils/__init__.py': '2b16990b35b569af1ca7239dc10f7b24ec62f27a46626b1e2f1271d2e1aa3554',
    '_internal/cv2/version.py': 'ad66aa192153dd802533653c59d0cf390c80116d006f1cf1b216189b362fdf46',
}


def artifact_name(version):
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('invalid stable version')
    return f'MyScreenDraw-v{version}-windows-x64.zip'


def preview_artifact_name(version):
    if not re.fullmatch(r'\d+\.\d+\.\d+-beta\.[1-9]\d*', version):
        raise ValueError('invalid beta version')
    return f'MyScreenDraw-v{version}-windows-x64.zip'


def safe_path(path, boundary):
    """Strict descendant, including missing outputs; reject reparse ancestors."""
    path, boundary = Path(os.path.abspath(path)), Path(os.path.abspath(boundary))
    if path == boundary or not path.is_relative_to(boundary):
        raise ValueError(f'path outside boundary: {boundary.name}')
    for node in (path, *path.parents):
        try:
            info = node.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError('reparse point in release path')
    return path


def sha256(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _json(path, label):
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError) as exc:
        raise ValueError(f'invalid or missing {label}') from exc
    if not isinstance(value, dict):
        raise ValueError(f'invalid {label}')
    return value


def _write_new(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, sort_keys=True, indent=2)
        stream.write('\n')


def _software_guard_inventory(root):
    """Only source-declared product icons and their provenance enter a release."""
    if not safe_path(root / 'software_guard_icons.py', root).is_file():
        return {}
    icons = safe_path(root / 'assets/software_guard', root)

    def regular_file(name):
        path = safe_path(icons / name, root)
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size <= 0:
            raise ValueError('invalid software icon source file')
        return path

    try:
        manifest = regular_file('sources.json')
        if manifest.stat().st_size > 512 * 1024:
            raise ValueError('software icon provenance is too large')
        raw = manifest.read_bytes()
        records = json.loads(raw.decode('utf-8'))
        if not isinstance(records, list) or not 0 < len(records) <= 64:
            raise ValueError('invalid software icon provenance')
        prefix = '_internal/assets/software_guard/'
        inventory = {prefix + 'sources.json': hashlib.sha256(raw).hexdigest(),
                     prefix + 'NOTICE.md': sha256(regular_file('NOTICE.md'))}
        seen = set()
        for record in records:
            if not isinstance(record, dict):
                raise ValueError('invalid software icon record')
            name, size, digest = (record.get(key) for key in ('file', 'bytes', 'sha256'))
            if (not isinstance(name, str) or not re.fullmatch(r'[a-z0-9_-]+\.png', name)
                    or name in seen or type(size) is not int or not 0 < size <= 1024 * 1024
                    or not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest)):
                raise ValueError('invalid software icon record')
            source = regular_file(name)
            if source.stat().st_size != size or sha256(source) != digest:
                raise ValueError('software icon source hash or size mismatch')
            inventory[prefix + name] = digest
            seen.add(name)
        return inventory
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError('invalid or missing software icon source/provenance') from exc


def teaching_inventory(root, *, required=False):
    """Exact spec data paths and hashes, never a blanket image-extension exemption."""
    root = Path(os.path.abspath(root))
    tutorials = safe_path(root / 'assets' / 'tutorials', root)
    entries = []
    if tutorials.exists():
        # Share the spec's link/type/path checks; no Qt/application imports.
        from teaching.packaging import collect_teaching_datas
        entries = collect_teaching_datas(root)
    elif required:
        raise ValueError('teaching source assets/tutorials is required')
    inventory = {'_internal/' + (Path(destination) / Path(source).name).as_posix(): sha256(source)
                 for source, destination in entries}
    inventory.update(_software_guard_inventory(root))
    if (root / 'classisland_plugin_install.py').is_file():
        from classisland_plugin_install import ASSET_DIR, PACKAGE_NAME, load_bundle
        load_bundle(root)
        for name in (PACKAGE_NAME, 'bundle.json'):
            path = safe_path(root / ASSET_DIR / name, root)
            inventory['_internal/' + ASSET_DIR + '/' + name] = sha256(path)
    return inventory


def _release_teaching(root, version):
    required = tuple(int(part) for part in version.split('-', 1)[0].split('.')) >= (6, 2, 0)
    if root is None:
        if required:
            raise ValueError('source root is required to verify teaching release resources')
        return {}
    return teaching_inventory(root, required=required)


def _package_sources(root):
    """Walk importable source packages only; do not inspect user or generated trees."""
    pending = []
    for child in root.iterdir():
        if child.name.startswith('.') or child.name in {'data', 'exports', 'build', 'dist', 'tests', 'docs', '__pycache__'}:
            continue
        if child.name == 'teaching' or (child / '__init__.py').is_file():
            pending.append(safe_path(child, root))
    while pending:
        directory = pending.pop()
        for child in directory.iterdir():
            if child.name.startswith('.') or child.name == '__pycache__':
                continue
            child = safe_path(child, root)
            if child.is_dir():
                pending.append(child)
            elif child.suffix in {'.py', '.ps1', '.spec'}:
                yield child


def source_snapshot(root):
    """Hash onedir code (including packages), spec data and release gates, not user data.

    Tests and documentation may be finalized/committed after acceptance without
    rebuilding identical binaries. Publishing still requires the entire tree clean,
    and every included input (including new teaching assets) tracked by that commit.
    """
    root = Path(os.path.abspath(root))
    paths = {root / name for name in SOURCE_REQUIRED}
    for pattern in ('*.py', '*.ps1', '*.spec'):
        paths.update(root.glob(pattern))
    paths.update(_package_sources(root))
    if (root / 'classisland_plugin_install.py').is_file():
        from classisland_plugin_install import source_files
        paths.update(source_files(root / 'plugins/ClassIsland.MyScreenDraw'))
    icons = root / "assets/software_guard"
    if icons.exists():
        paths.update(safe_path(path, root) for path in icons.iterdir() if path.is_file())
    paths.update(root / name.removeprefix('_internal/') for name in teaching_inventory(root))
    hashes = {}
    for path in sorted(paths):
        path = safe_path(path, root)
        if not path.is_file():
            raise ValueError(f'missing source input: {path.name}')
        hashes[path.relative_to(root.absolute()).as_posix()] = sha256(path)
    return {'schema': 1, 'files': hashes}


def source_hash(snapshot):
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True,
                                     separators=(',', ':')).encode()).hexdigest()


def write_source_snapshot(root, output):
    output = safe_path(output, Path(root) / 'build')
    snapshot = source_snapshot(root)
    _write_new(output, snapshot)
    return snapshot


def _check_pe(data):
    try:
        if data[:2] != b'MZ':
            raise ValueError
        pe = struct.unpack_from('<I', data, 0x3c)[0]
        if pe < 64 or data[pe:pe + 4] != b'PE\0\0':
            raise ValueError
        machine, sections, _, _, _, optional_size, flags = struct.unpack_from('<HHIIIHH', data, pe + 4)
        optional = pe + 24
        if (machine != 0x8664 or not 0 < sections <= 96 or not flags & 2
                or flags & 0x2000 or optional_size < 112
                or struct.unpack_from('<H', data, optional)[0] != 0x20b):
            raise ValueError
        entry = struct.unpack_from('<I', data, optional + 16)[0]
        executable_entry = False
        for i in range(sections):
            section = optional + optional_size + 40 * i
            virtual_size, address, size, offset = struct.unpack_from('<IIII', data, section + 8)
            flags = struct.unpack_from('<I', data, section + 36)[0]
            if size and (offset < optional + optional_size + 40 * sections or offset + size > len(data)):
                raise ValueError
            if size and address <= entry < address + max(size, virtual_size) and flags & 0x20000000:
                executable_entry = True
        if not executable_entry:
            raise ValueError
    except (ValueError, struct.error) as exc:
        raise ValueError('invalid x64 executable PE') from exc


def _opencv_required_members(names):
    names = set(names)
    if not any(name.casefold() == '_internal/cv2' or
               name.casefold().startswith('_internal/cv2/') for name in names):
        return []
    required = [*OPENCV_RUNTIME_FILES, '_internal/cv2/cv2.pyd']
    if set(required) - names:
        raise ValueError('incomplete OpenCV runtime in package')
    return required


def _check_private_member(name, teaching, *, is_directory=False):
    if not is_directory and name in OPENCV_RUNTIME_FILES:
        return  # check_package/validate_release_zip also verify the exact bytes.
    if is_directory and any(path.startswith(name.rstrip('/') + '/')
                            for path in OPENCV_RUNTIME_FILES):
        return
    parts = name.split('/')
    lowered = [part.casefold() for part in parts]
    binary_name = lowered[-1]
    if '/'.join(lowered[:4]) == '_internal/pyqt6/qt6/translations' and not is_directory:
        if len(lowered) != 5 or binary_name not in SUPPORTED_QTBASE_TRANSLATIONS:
            raise ValueError('unsupported Qt translation in package')
    if (binary_name in FORBIDDEN_BINARY_NAMES
            or binary_name.startswith(FORBIDDEN_BINARY_PREFIXES)):
        raise ValueError('forbidden portable binary')
    if (set(lowered) & {'data', 'exports', 'build', 'dist', 'autosave', 'screenshots', '__pycache__', 'ppt-ink'}
            or lowered[-1] in {'config.json', 'roster.json', 'class_profiles.json', 'class-profiles.json', 'classisland-private.json', 'events.jsonl', 'app.log', 'agent.md', 'update-ed25519.pem'}
            or (Path(lowered[-1]).suffix in {'.py', '.pyc', '.jsonl', '.tmp', '.log', '.png', '.jpg', '.jpeg'}
                and name not in teaching)):
        raise ValueError('private/source file in archive or package')
    if not is_directory and '/'.join(lowered[:3]) == '_internal/assets/tutorials' and name not in teaching:
        raise ValueError('unlisted teaching resource in archive or package')
    if not is_directory and '/'.join(lowered[:3]) == '_internal/assets/software_guard' and name not in teaching:
        raise ValueError('unlisted software icon resource in archive or package')
    if not is_directory and '/'.join(lowered[:3]) == '_internal/assets/classisland' and name not in teaching:
        raise ValueError('unlisted companion resource in archive or package')


def check_package(directory, version, root, *, preview=False):
    """Stage hygiene before/after smoke, with complete source-bound teaching resources."""
    (preview_artifact_name if preview else artifact_name)(version)
    teaching = _release_teaching(root, version)
    directory = Path(os.path.abspath(directory))
    actual = {}
    files = set()
    pending = [directory]
    while pending:
        parent = pending.pop()
        for child in parent.iterdir():
            child = safe_path(child, directory)
            if child.is_dir():
                pending.append(child)
            elif child.is_file():
                name = child.relative_to(directory).as_posix()
                _check_private_member(name, teaching)
                files.add(name)
                if name in OPENCV_RUNTIME_FILES and sha256(child) != OPENCV_RUNTIME_FILES[name]:
                    raise ValueError('OpenCV runtime hash mismatch: ' + name)
                if name in teaching:
                    actual[name] = sha256(child)
            else:
                raise ValueError('unsafe package member type')
    for name in _opencv_required_members(files):
        if not (directory / name).stat().st_size:
            raise ValueError('empty OpenCV runtime file: ' + name)
    if set(teaching) - set(actual):
        raise ValueError('missing required teaching resource in package')
    if actual != teaching:
        raise ValueError('teaching content hash mismatch in package')
    return {'teaching_files': len(teaching)}


def _members(archive, teaching=None):
    teaching = teaching or {}
    infos = archive.infolist()
    if len(infos) > 10000 or sum(i.file_size for i in infos) > 1024 ** 3:
        raise ValueError('archive size limit exceeded')
    members, seen = {}, {}
    for info in infos:
        # Windows Compress-Archive uses backslashes. Check traversal and
        # duplicate aliases after normalization, while still detecting NUL truncation.
        name = info.filename.replace("\\", "/")
        parts = name.rstrip('/').split('/')
        if (info.orig_filename.replace("\\", "/") != name
                or any(not p or p in ('.', '..') or p.endswith((' ', '.'))
                       or re.search(r'[<>:"|?*\x00-\x1f]', p)
                       or re.match(r'(?i)^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)', p)
                       for p in parts)):
            raise ValueError('unsafe archive path')
        lowered = [p.casefold() for p in parts]
        _check_private_member(name.rstrip('/'), teaching, is_directory=info.is_dir())
        mode = info.external_attr >> 16
        if (stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR)
                or bool(stat.S_ISDIR(mode)) and not info.is_dir() or info.flag_bits & 1):
            raise ValueError('unsafe archive member type')
        key = '/'.join(lowered)
        if key in seen:
            raise ValueError('duplicate archive member')
        seen[key] = info.is_dir()
        members[name.rstrip('/')] = info
    for key in seen:
        parts = key.split('/')
        if any(seen.get('/'.join(parts[:i])) is False for i in range(1, len(parts))):
            raise ValueError('archive file/directory collision')
    return members


def validate_release_zip(path, version, *, root=None, preview=False, beta_release=False):
    if preview and beta_release:
        raise ValueError('validation-only and published beta modes are exclusive')
    name_for_version = (preview_artifact_name if preview or beta_release else artifact_name)(version)
    teaching = _release_teaching(root, version)
    path = Path(path)
    if path.stat().st_size > 512 * 1024 ** 2:
        raise ValueError('archive size limit exceeded')
    before = sha256(path)
    try:
        with zipfile.ZipFile(path) as archive:
            members = _members(archive, teaching)
            required = [*required_files(version), *teaching, *_opencv_required_members(members)]
            runtimes = [name for name in members if re.fullmatch(r'_internal/python3\d+\.dll', name)]
            if not runtimes:
                raise ValueError('missing required Python runtime')
            for name in required + runtimes:
                if name not in members or members[name].is_dir():
                    raise ValueError(f'missing required file: {name}')
                if not members[name].file_size:
                    raise ValueError(f'empty required file: {name}')
            # Read every entry to check its CRC, including non-required dependencies.
            for name, info in members.items():
                with archive.open(info) as stream:
                    expected_hash = teaching.get(name) or OPENCV_RUNTIME_FILES.get(name)
                    if expected_hash:
                        if hashlib.file_digest(stream, 'sha256').hexdigest() != expected_hash:
                            label = 'OpenCV runtime' if name in OPENCV_RUNTIME_FILES else 'teaching content'
                            raise ValueError(f'{label} hash mismatch: {name}')
                    else:
                        while stream.read(1024 * 1024):
                            pass
            if members['RELEASE-MANIFEST.json'].file_size > 65536:
                raise ValueError('manifest too large')
            manifest = json.loads(archive.read('RELEASE-MANIFEST.json').decode('utf-8-sig'))
            if not isinstance(manifest, dict) or manifest.get('app_version') != version:
                raise ValueError('manifest version mismatch')
            if preview and manifest.get('ci_validation_only') is not True:
                raise ValueError('beta archives must be marked validation-only')
            if beta_release and (manifest.get('prerelease') is not True
                    or manifest.get('ci_validation_only') is not False):
                raise ValueError('published beta requires a non-CI prerelease manifest')
            if manifest.get('executable') != 'MyScreenDraw.exe' or manifest.get('hash_algorithm') != 'SHA-256':
                raise ValueError('invalid manifest executable/hash algorithm')
            exe = archive.read('MyScreenDraw.exe')
            _check_pe(exe)
            exe_hash = hashlib.sha256(exe).hexdigest()
            if manifest.get('sha256') != exe_hash:
                raise ValueError('manifest executable hash mismatch')
    except (zipfile.BadZipFile, UnicodeError, json.JSONDecodeError, RuntimeError, NotImplementedError, zlib.error) as exc:
        raise ValueError('invalid release archive or manifest') from exc
    if sha256(path) != before:
        raise ValueError('archive changed during validation')
    return {'version': version, 'artifact': name_for_version,
            'zip_sha256': before, 'exe_sha256': exe_hash}


def check_extracted(path, directory, version, *, root=None, preview=False, beta_release=False):
    result = validate_release_zip(path, version, root=root, preview=preview, beta_release=beta_release)
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            target = safe_path(Path(directory) / info.filename, directory)
            if not info.is_dir():
                with archive.open(info) as stream:
                    expected = hashlib.file_digest(stream, 'sha256').hexdigest()
                if not target.is_file() or sha256(target) != expected:
                    raise ValueError('extracted file mismatch')
    return result


def _acceptance(value, validated):
    if (not isinstance(value, dict) or value.get('schema') != 1
            or any(value.get(key) != validated[key] for key in ('version', 'zip_sha256', 'exe_sha256'))
            or not isinstance(value.get('checks'), dict)
            or any(value['checks'].get(check) is not True for check in CHECKS)):
        raise ValueError('missing or mismatched passed acceptance receipt')


def seal_candidate(path, version, root, snapshot, checksum, receipt, *, acceptance=None):
    path = safe_path(path, root)
    snapshot = safe_path(snapshot, Path(root) / 'build')
    receipt = safe_path(receipt, Path(root) / 'build')
    checksum = safe_path(checksum, root)
    validated = validate_release_zip(path, version, root=root)
    current = source_snapshot(root)
    if _json(snapshot, 'source snapshot') != current:
        raise ValueError('source changed during build')
    _acceptance(acceptance, validated)
    if receipt.exists() or checksum.exists():
        raise ValueError('refusing to overwrite existing release evidence')
    sealed = dict(validated, schema=1, source_sha256=source_hash(current), acceptance=acceptance)
    checksum.parent.mkdir(parents=True, exist_ok=True)
    with checksum.open('x', encoding='ascii', newline='\n') as stream:
        stream.write(f"{validated['zip_sha256']}  {artifact_name(version)}\n")
    _write_new(receipt, sealed)  # Last write is the acceptance commit marker.
    return sealed


def _git(root, *args):
    result = subprocess.run(['git', '-C', str(root), *args], capture_output=True)
    if result.returncode:
        raise ValueError('Git release verification failed')
    return result.stdout


def verify_repository(root, commit, version='6.0.0'):
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ValueError('invalid release commit')
    top = os.fsdecode(_git(root, 'rev-parse', '--show-toplevel')).strip()
    if Path(top).resolve() != Path(root).resolve():
        raise ValueError('release root is not repository root')
    head = _git(root, 'rev-parse', '--verify', 'HEAD^{commit}').decode().strip()
    target = _git(root, 'rev-parse', '--verify', commit + '^{commit}').decode().strip()
    if head != commit or target != commit:
        raise ValueError('release commit does not match HEAD')
    if _git(root, 'status', '--porcelain=v1', '--untracked-files=all', '--ignore-submodules=none'):
        raise ValueError('release requires a clean index and worktree (including untracked files)')
    entries = _git(root, 'ls-files', '-v', '-z').split(b'\0')
    if any(entry and (entry[:1].islower() or entry[:1] == b'S') for entry in entries):
        raise ValueError('hidden worktree changes: skip-worktree/assume-unchanged is not allowed')
    tracked = {os.fsdecode(entry[2:]) for entry in entries if entry}
    if not set(source_snapshot(root)['files']).issubset(tracked):
        raise ValueError('source inputs must be tracked by the release commit')
    tag = subprocess.run(['git', '-C', str(root), 'rev-parse', '--verify',
                          '--quiet', f'refs/tags/v{version}^{{commit}}'], capture_output=True)
    if tag.returncode not in (0, 1) or (tag.returncode == 0 and tag.stdout.decode().strip() != commit):
        raise ValueError('existing release tag does not match commit')


def verify_release(path, version, root, checksum, receipt, *, commit=None):
    path = safe_path(path, root)
    checksum = safe_path(checksum, root)
    receipt = safe_path(receipt, Path(root) / 'build')
    if path.name != artifact_name(version):
        raise ValueError('wrong release artifact name')
    if commit is not None:
        verify_repository(root, commit, version)
    validated = validate_release_zip(path, version, root=root)
    try:
        text = checksum.read_text(encoding='ascii')
    except (OSError, UnicodeError) as exc:
        raise ValueError('invalid or missing checksum') from exc
    if text != f"{validated['zip_sha256']}  {artifact_name(version)}\n":
        raise ValueError('checksum mismatch')
    sealed = _json(receipt, 'receipt')
    if sealed.get('schema') != 1 or any(sealed.get(key) != value for key, value in validated.items()):
        raise ValueError('receipt does not match artifact')
    _acceptance(sealed.get('acceptance'), validated)
    if sealed.get('source_sha256') != source_hash(source_snapshot(root)):
        raise ValueError('source does not match accepted build')
    return sealed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    snapshot = sub.add_parser('snapshot')
    snapshot.add_argument('--root', required=True)
    snapshot.add_argument('--output', required=True)
    package = sub.add_parser('check-package')
    for name in ('root', 'directory', 'version'):
        package.add_argument('--' + name, required=True)
    for command in ('validate', 'check-extracted', 'seal', 'verify'):
        child = sub.add_parser(command)
        child.add_argument('--zip', required=True)
        child.add_argument('--version', required=True)
        if command == 'check-extracted':
            child.add_argument('--directory', required=True)
        if command in ('validate', 'check-extracted'):
            child.add_argument('--root')  # Mandatory at runtime for teaching releases >= 6.2.0.
        if command in ('seal', 'verify'):
            for name in ('root', 'checksum', 'receipt'):
                child.add_argument('--' + name, required=True)
            if command == 'seal':
                child.add_argument('--snapshot', required=True)
                child.add_argument('--acceptance', required=True)
            else:
                child.add_argument('--commit', required=True)
    args = parser.parse_args()
    try:
        if args.command == 'snapshot':
            write_source_snapshot(args.root, args.output)
            result = {'source_snapshot': 'saved'}
        elif args.command == 'check-package':
            result = check_package(args.directory, args.version, args.root)
        elif args.command == 'validate':
            result = validate_release_zip(args.zip, args.version, root=args.root)
        elif args.command == 'check-extracted':
            result = check_extracted(args.zip, args.directory, args.version, root=args.root)
        elif args.command == 'seal':
            result = seal_candidate(args.zip, args.version, args.root, args.snapshot,
                                    args.checksum, args.receipt,
                                    acceptance=_json(safe_path(args.acceptance, Path(args.root) / 'build'), 'acceptance'))
        else:
            result = verify_release(args.zip, args.version, args.root, args.checksum,
                                    args.receipt, commit=args.commit)
        print(json.dumps(result, sort_keys=True))
    except (OSError, ValueError) as exc:
        print(f'Release gate rejected: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
