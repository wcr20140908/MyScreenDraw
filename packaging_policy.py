# SPDX-License-Identifier: GPL-3.0-or-later
"""Fail-closed PyInstaller collection policy for the Windows portable build."""
import os
import sys


QT_TRANSLATION_DIRECTORY = 'pyqt6/qt6/translations/'
SUPPORTED_QTBASE_TRANSLATIONS = frozenset({
    'qtbase_zh_cn.qm', 'qtbase_zh_tw.qm', 'qtbase_en.qm',
})
EXCLUDED_BINARIES = frozenset({
    'libcrypto-3-x64.dll',
    'libssl-3-x64.dll',
    'pyqt6/qt6/plugins/platforms/qminimal.dll',
    'pyqt6/qt6/plugins/tls/qopensslbackend.dll',
})
EXCLUDED_BINARY_PREFIXES = ('api-ms-win-', 'ext-ms-win-')
PYTHON_SECURITY_RUNTIMES = frozenset({'_ssl.pyd', 'libcrypto-3.dll', 'libssl-3.dll'})


def _destination(entry):
    return str(entry[0]).replace('\\', '/').casefold()


def _inside(path, root):
    try:
        return os.path.commonpath((os.path.normcase(path), os.path.normcase(root))) == os.path.normcase(root)
    except ValueError:
        return False


def trusted_binary_roots():
    roots = {os.path.abspath(sys.base_prefix), os.path.abspath(sys.prefix)}
    if os.name == 'nt':
        windows = os.environ.get('SystemRoot')
        if not windows:
            raise ValueError('SystemRoot is required for a Windows release build')
        roots.add(os.path.abspath(windows))
    return tuple(sorted(roots, key=str.casefold))


def _audit_binary_sources(binaries):
    roots = trusted_binary_roots()
    for entry in binaries:
        source = os.path.abspath(os.fspath(entry[1]))
        if not any(_inside(source, root) for root in roots):
            raise ValueError(f'untrusted binary source for {entry[0]}: {source}')
        destination_name = os.path.basename(_destination(entry))
        if destination_name in PYTHON_SECURITY_RUNTIMES:
            expected = os.path.abspath(os.path.join(sys.base_prefix, 'DLLs', destination_name))
            if os.path.normcase(source) != os.path.normcase(expected):
                raise ValueError(
                    f'unexpected Python security runtime source for {entry[0]}: {source}')


def _keep_data(entry):
    destination = _destination(entry)
    if not destination.startswith(QT_TRANSLATION_DIRECTORY):
        return True
    return destination.removeprefix(QT_TRANSLATION_DIRECTORY) in SUPPORTED_QTBASE_TRANSLATIONS


def _keep_binary(entry):
    destination = _destination(entry)
    name = os.path.basename(destination)
    return (destination not in EXCLUDED_BINARIES
            and not name.startswith(EXCLUDED_BINARY_PREFIXES))


def qt_payload_root():
    from PyQt6.QtCore import QLibraryInfo
    from pathlib import Path
    return Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.PrefixPath)).resolve()


def audit_qt_sources(binaries, datas):
    from pathlib import Path
    root = qt_payload_root()
    for entry in (*binaries, *datas):
        destination = str(entry[0]).replace("\\", "/")
        if not destination.casefold().startswith("pyqt6/qt6/"):
            continue
        expected = root / destination[len("PyQt6/Qt6/"):]
        source = Path(entry[1]).resolve()
        if source != expected.resolve() or not _inside(str(source), str(root)):
            raise ValueError(f"Unexpected Qt payload source for {entry[0]}")


def collect_locale_datas():
    """Collect the required converter dictionary and both upstream licenses."""
    from importlib.metadata import distribution
    package = distribution("zhconv")
    if package.version != "1.4.3":
        raise ValueError("Traditional Chinese conversion requires locked zhconv 1.4.3")
    dictionary = package.locate_file("zhconv/zhcdict.json")
    licenses = [package.locate_file(path) for path in package.files or ()
                if str(path).endswith(("/licenses/LICENSE", "/licenses/LICENSE.data"))]
    if not dictionary.is_file() or len(licenses) != 2 or not all(path.is_file() for path in licenses):
        raise ValueError("Traditional Chinese dictionary or licenses are missing")
    return [(str(dictionary), "zhconv")] + [(str(path), "locale-licenses/zhconv") for path in licenses]


def finalize_analysis(analysis):
    """Prune unused Qt payload, then reject every remaining foreign binary source."""
    analysis.binaries = [entry for entry in analysis.binaries if _keep_binary(entry)]
    analysis.datas = [entry for entry in analysis.datas if _keep_data(entry)]
    _audit_binary_sources(analysis.binaries)
    audit_qt_sources(analysis.binaries, analysis.datas)
    return analysis
