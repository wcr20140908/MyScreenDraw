# SPDX-License-Identifier: GPL-3.0-or-later
"""Frozen OpenCV sources have exact paths and hashes; no third-party execution."""
import hashlib
import json
from pathlib import Path
import zipfile

import pytest
import release_artifact as artifact
from test_release_artifact import fake_pe

NAMES = (
    "__init__.py", "config-3.py", "config.py", "data/__init__.py",
    "load_config_py3.py", "mat_wrapper/__init__.py", "misc/__init__.py",
    "misc/version.py", "typing/__init__.py", "utils/__init__.py", "version.py",
)


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    files = {"_internal/cv2/" + name: ("synthetic vendor runtime " + name).encode()
             for name in NAMES}
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    monkeypatch.setattr(artifact, "OPENCV_RUNTIME_FILES", hashes, raising=False)
    monkeypatch.setattr(artifact, "_release_teaching", lambda *a: {})
    files["_internal/cv2/cv2.pyd"] = b"synthetic extension, never executed"
    return files


def stage(tmp_path, files):
    directory = tmp_path / "stage"
    directory.mkdir()
    for name, data in files.items():
        target = directory / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return directory


def archive(tmp_path, files, *, directories=()):
    exe = fake_pe()
    members = {name: b"synthetic dependency" for name in artifact.REQUIRED_FILES}
    members.update({"MyScreenDraw.exe": exe, "_internal/python311.dll": b"runtime",
        "RELEASE-MANIFEST.json": json.dumps({"app_version": "6.3.0",
            "executable": "MyScreenDraw.exe", "hash_algorithm": "SHA-256",
            "sha256": hashlib.sha256(exe).hexdigest()}).encode()})
    members.update(files)
    path = tmp_path / "candidate.zip"
    with zipfile.ZipFile(path, "w") as output:
        for name in directories:
            output.writestr(name, b"")
        for name, data in members.items():
            output.writestr(name, data)
    return path


@pytest.mark.parametrize("kind", ["stage", "zip", "extracted"])
def test_complete_original_runtime_is_accepted(tmp_path, runtime, kind):
    if kind == "stage":
        artifact.check_package(stage(tmp_path, runtime), "6.3.0", tmp_path)
    else:
        path = archive(tmp_path, runtime, directories=("_internal/cv2/data/",))
        artifact.validate_release_zip(path, "6.3.0", root=tmp_path)
        if kind == "extracted":
            extracted = tmp_path / "extracted"
            extracted.mkdir()
            with zipfile.ZipFile(path) as source:
                source.extractall(extracted)
            artifact.check_extracted(path, extracted, "6.3.0", root=tmp_path)


@pytest.mark.parametrize("kind", ["stage", "zip"])
@pytest.mark.parametrize("defect", ["changed-source", "missing-source", "missing-extension"])
def test_corrupt_or_partial_runtime_is_rejected(tmp_path, runtime, kind, defect):
    if defect == "changed-source":
        runtime["_internal/cv2/config.py"] = b"replaced source"
    else:
        runtime.pop("_internal/cv2/cv2.pyd" if defect == "missing-extension"
                    else "_internal/cv2/config.py")
    with pytest.raises(ValueError, match="OpenCV"):
        if kind == "stage":
            artifact.check_package(stage(tmp_path, runtime), "6.3.0", tmp_path)
        else:
            artifact.validate_release_zip(archive(tmp_path, runtime), "6.3.0", root=tmp_path)


@pytest.mark.parametrize("name", ["private.py", "config.json", "data/roster.json",
    "data/class_profiles.json", "data/screenshot.png", "update-ed25519.pem"])
@pytest.mark.parametrize("kind", ["stage", "zip"])
def test_runtime_paths_never_allow_extra_private_or_source_files(tmp_path, runtime, name, kind):
    runtime["_internal/cv2/" + name] = b"synthetic private content"
    with pytest.raises(ValueError, match="private/source"):
        if kind == "stage":
            artifact.check_package(stage(tmp_path, runtime), "6.3.0", tmp_path)
        else:
            artifact.validate_release_zip(archive(tmp_path, runtime), "6.3.0", root=tmp_path)


def test_optional_runtime_absent_remains_valid(tmp_path, runtime):
    artifact.validate_release_zip(archive(tmp_path, {}), "6.3.0", root=tmp_path)
    artifact.check_package(stage(tmp_path, {"dependency.dll": b"dependency"}), "6.3.0", tmp_path)


def test_runtime_inventory_version_is_bound_to_the_optional_lock():
    root = Path(__file__).resolve().parents[1]
    lock = (root / "requirements-ocr.lock").read_text(encoding="utf-8")
    assert "opencv-python-headless==" + artifact.OPENCV_RUNTIME_VERSION in lock.splitlines()
    assert set(artifact.OPENCV_RUNTIME_FILES) == {"_internal/cv2/" + name for name in NAMES}
