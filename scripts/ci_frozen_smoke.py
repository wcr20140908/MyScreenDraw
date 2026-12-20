# SPDX-License-Identifier: GPL-3.0-or-later
"""Unsigned CI validation; never signs, seals acceptance, uploads or publishes."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import shutil
import zlib
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import release_artifact as artifact
from startup_preferences import LANGUAGE_NAMES
SUPPORTED_QTBASE_TRANSLATIONS = frozenset(
    f"qtbase_{'zh_cn' if language == 'zh' else language.lower()}.qm" for language in LANGUAGE_NAMES)
QT_REQUIRED = (
    "_internal/PyQt6/Qt6/plugins/platforms/qwindows.dll",
    "_internal/PyQt6/Qt6/plugins/platforms/qoffscreen.dll",
    "_internal/PyQt6/Qt6/bin/Qt6Network.dll",
    "_internal/PyQt6/Qt6/bin/Qt6Pdf.dll",
    "_internal/PyQt6/Qt6/bin/Qt6Svg.dll",
    "_internal/PyQt6/Qt6/bin/opengl32sw.dll",
)


def create_archive(source, output, excludes=()):
    # CI remains runnable before pending release-packager changes are committed.
    # This unsigned archive is validation evidence, not the official release ZIP.
    if sys.version_info[:2] != (3, 11) or zlib.ZLIB_VERSION != "1.3.1" or zlib.ZLIB_RUNTIME_VERSION != "1.3.1":
        raise RuntimeError("CI archive requires Python 3.11 and zlib 1.3.1")
    source, output = Path(source).resolve(), Path(output).resolve()
    if output.exists() or output == source or output.is_relative_to(source):
        raise ValueError("Use a fresh archive outside its source")
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(source.rglob("*"), key=lambda p: p.relative_to(source).as_posix()):
            relative = path.relative_to(source)
            if relative.parts[0] in excludes:
                continue
            artifact.safe_path(path, source)
            if not path.is_file():
                continue
            info = zipfile.ZipInfo(relative.as_posix(), date_time=(1980,1,1,0,0,0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            info._compresslevel = 9
            with path.open("rb") as stream, archive.open(info, "w") as target:
                shutil.copyfileobj(stream, target, 1024*1024)


def required_payload():
    from version import VERSION
    translations = tuple("_internal/PyQt6/Qt6/translations/"+name.replace("zh_cn", "zh_CN").replace("zh_tw", "zh_TW") for name in sorted(SUPPORTED_QTBASE_TRANSLATIONS))
    return tuple(dict.fromkeys(tuple(name for name in artifact.REQUIRED_FILES if name != "RELEASE-MANIFEST.json") + artifact.media_runtime_files(VERSION) + QT_REQUIRED + translations))


def validation_manifest(version, executable_hash):
    return {"app_version": version, "executable": "MyScreenDraw.exe",
            "sha256": executable_hash, "hash_algorithm": "SHA-256",
            "ci_validation_only": True}


def frozen_startup(executable):
    environment = dict(os.environ, QT_QPA_PLATFORM="offscreen", MYSCREENDRAW_NO_KEYBOARD="1", PYNPUT_BACKEND="dummy")
    options = {}
    if os.name == "nt":
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
        options.update(startupinfo=startup, creationflags=subprocess.CREATE_NO_WINDOW)
    subprocess.run([str(executable), "--smoke-ui"], cwd=executable.parent,
                   env=environment, timeout=60, check=True, **options)


def validate(directory, output, root=ROOT):
    from version import VERSION
    preview = '-beta.' in VERSION
    directory, output, root = Path(directory).resolve(), Path(output).resolve(), Path(root).resolve()
    if directory == root or not directory.is_relative_to(root) or output == root or not output.is_relative_to(root) or output.is_relative_to(directory):
        raise ValueError("CI outputs must be isolated descendants of the checkout")
    if output.exists():
        raise ValueError("Use a fresh CI validation output directory")
    for name in required_payload():
        path = artifact.safe_path(directory / name, directory)
        if not path.is_file() or not path.stat().st_size:
            raise ValueError("Missing required frozen component: " + name)
    catalogs = directory / "_internal/PyQt6/Qt6/translations"
    if {path.name.casefold() for path in catalogs.iterdir()} != SUPPORTED_QTBASE_TRANSLATIONS:
        raise ValueError("Frozen Qt translations do not match the supported languages")
    artifact.check_package(directory, VERSION, root, preview=preview)
    executable = directory / "MyScreenDraw.exe"
    before = artifact.sha256(executable)
    frozen_startup(executable)
    if artifact.sha256(executable) != before:
        raise ValueError("Frozen executable changed during startup")
    (directory / "RELEASE-MANIFEST.json").write_text(json.dumps(validation_manifest(VERSION, before)), encoding="utf-8")
    output.mkdir(parents=True)
    archive = output / "unsigned-validation.zip"
    repeated = output / "repeat.zip"
    create_archive(directory, archive, excludes=("data", "exports"))
    create_archive(directory, repeated, excludes=("data", "exports"))
    if artifact.sha256(archive) != artifact.sha256(repeated):
        raise ValueError("Repeated archives are not byte-identical")
    checked = artifact.validate_release_zip(archive, VERSION, root=root, preview=preview)
    extracted = output / "extracted"
    extracted.mkdir()
    # validate_release_zip has rejected unsafe/duplicate/link members before extraction.
    with zipfile.ZipFile(archive) as stream:
        stream.extractall(extracted)
    artifact.check_extracted(archive, extracted, VERSION, root=root, preview=preview)
    frozen_startup(extracted / "MyScreenDraw.exe")
    checked.update(ci_validation_only=True, zip_bytes=archive.stat().st_size,
                   deterministic_zip=True, frozen_startup=True, extracted_startup=True,
                   qt_catalogs=sorted(SUPPORTED_QTBASE_TRANSLATIONS))
    (output / "validation.json").write_text(json.dumps(checked, indent=2), encoding="utf-8")
    print(json.dumps(checked, sort_keys=True))
    return checked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    validate(args.directory, args.output)


if __name__ == "__main__":
    main()
