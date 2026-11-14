# SPDX-License-Identifier: GPL-3.0-or-later
"""Unsigned CI validation; never signs, seals acceptance, uploads or publishes."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import release_artifact as artifact
from packaging_policy import SUPPORTED_QTBASE_TRANSLATIONS
from portable_archive import create_archive


def required_payload():
    return tuple(name for name in artifact.REQUIRED_FILES if name != "RELEASE-MANIFEST.json")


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
        raise ValueError("Frozen Qt translations must be exactly the supported eight")
    artifact.check_package(directory, VERSION, root)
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
    checked = artifact.validate_release_zip(archive, VERSION, root=root)
    extracted = output / "extracted"
    extracted.mkdir()
    # validate_release_zip has rejected unsafe/duplicate/link members before extraction.
    with zipfile.ZipFile(archive) as stream:
        stream.extractall(extracted)
    artifact.check_extracted(archive, extracted, VERSION, root=root)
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
