# SPDX-License-Identifier: GPL-3.0-or-later
"""Source-bound process icons must survive the actual portable release gates."""
import hashlib
import json
import os
from pathlib import Path
import zipfile

import pytest
import release_artifact as artifact
from test_opencv_release_payload import archive, stage

PNG = bytes.fromhex("89504e470d0a1a0a") + b"synthetic source-bound icon"
PREFIX = "_internal/assets/software_guard/"


@pytest.fixture
def icon_source(tmp_path):
    root = tmp_path / "source"
    root.mkdir()
    for name in artifact.SOURCE_REQUIRED:
        (root / name).write_text("synthetic build input\n", encoding="utf-8")
    (root / "software_guard_icons.py").write_text("# synthetic marker\n", encoding="utf-8")
    tutorials = root / "assets/tutorials"
    tutorials.mkdir(parents=True)
    (tutorials / "catalog.json").write_bytes(b"{}")
    icons = root / "assets/software_guard"
    icons.mkdir()
    (icons / "easinote.png").write_bytes(PNG)
    (icons / "NOTICE.md").write_text("Synthetic product-mark notice\n", encoding="utf-8")
    (icons / "sources.json").write_text(json.dumps([{
        "file": "easinote.png", "bytes": len(PNG),
        "sha256": hashlib.sha256(PNG).hexdigest(),
    }]), encoding="utf-8")
    return root


def payload(root):
    files = {"_internal/assets/tutorials/catalog.json": b"{}"}
    files.update({PREFIX + p.name: p.read_bytes()
                  for p in (root / "assets/software_guard").iterdir() if p.is_file()})
    return files


def validate(tmp_path, root, files, kind):
    if kind == "stage":
        artifact.check_package(stage(tmp_path, files), "6.3.0", root)
        return
    candidate = archive(tmp_path, files, directories=(PREFIX,))
    artifact.validate_release_zip(candidate, "6.3.0", root=root)
    if kind == "extracted":
        directory = tmp_path / "extracted"
        directory.mkdir()
        with zipfile.ZipFile(candidate) as source:
            source.extractall(directory)
        artifact.check_extracted(candidate, directory, "6.3.0", root=root)


@pytest.mark.parametrize("kind", ["stage", "zip", "extracted"])
def test_declared_icons_and_provenance_survive_portable_validation(tmp_path, icon_source, kind):
    validate(tmp_path, icon_source, payload(icon_source), kind)


@pytest.mark.parametrize("kind", ["stage", "zip"])
@pytest.mark.parametrize("defect", ["changed-icon", "missing-icon", "changed-notice", "missing-notice",
                                   "changed-provenance", "missing-provenance"])
def test_package_requires_exact_icon_notice_and_provenance_bytes(tmp_path, icon_source, kind, defect):
    files = payload(icon_source)
    name = {"icon": "easinote.png", "notice": "NOTICE.md", "provenance": "sources.json"}[defect.split("-")[1]]
    if defect.startswith("missing"):
        files.pop(PREFIX + name)
    else:
        files[PREFIX + name] += b"changed after source acceptance"
    with pytest.raises(ValueError, match="teaching.*(content|hash)|missing required (file|teaching resource)"):
        validate(tmp_path, icon_source, files, kind)


@pytest.mark.parametrize("kind", ["stage", "zip"])
@pytest.mark.parametrize("name", ["private.png", "config.json", "other.json", "AGENTS.md", "nested/private.png"])
def test_icon_directory_never_exempts_undeclared_files(tmp_path, icon_source, kind, name):
    files = payload(icon_source)
    files[PREFIX + name] = b"synthetic private content"
    with pytest.raises(ValueError, match="private/source|unlisted software icon"):
        validate(tmp_path, icon_source, files, kind)


@pytest.mark.parametrize("defect", ["changed-icon", "missing-icon", "invalid-manifest", "empty-manifest",
                                   "duplicate-name", "unsafe-name", "incorrect-size", "incorrect-hash"])
def test_invalid_source_provenance_is_rejected_before_packaging(icon_source, defect):
    icons = icon_source / "assets/software_guard"
    manifest = icons / "sources.json"
    rows = json.loads(manifest.read_text(encoding="utf-8"))
    if defect == "changed-icon":
        (icons / "easinote.png").write_bytes(PNG + b"changed source")
    elif defect == "missing-icon":
        (icons / "easinote.png").unlink()
    elif defect == "invalid-manifest":
        manifest.write_text("not JSON", encoding="utf-8")
    elif defect == "empty-manifest":
        manifest.write_text("[]", encoding="utf-8")
    else:
        if defect == "duplicate-name":
            rows.append(dict(rows[0]))
        elif defect == "unsafe-name":
            rows[0]["file"] = "../private.png"
        elif defect == "incorrect-size":
            rows[0]["bytes"] += 1
        else:
            rows[0]["sha256"] = "0" * 64
        manifest.write_text(json.dumps(rows), encoding="utf-8")
    with pytest.raises(ValueError, match="software icon"):
        artifact.teaching_inventory(icon_source, required=True)


@pytest.mark.parametrize("name", ["sources.json", "NOTICE.md"])
def test_source_provenance_and_notice_are_required(icon_source, name):
    (icon_source / "assets/software_guard" / name).unlink()
    with pytest.raises(ValueError, match="software icon"):
        artifact.teaching_inventory(icon_source, required=True)


def test_hardlinked_icon_source_is_rejected(tmp_path, icon_source):
    external = tmp_path / "external.png"
    external.write_bytes(PNG)
    icon = icon_source / "assets/software_guard/easinote.png"
    icon.unlink()
    os.link(external, icon)
    with pytest.raises(ValueError, match="software icon"):
        artifact.teaching_inventory(icon_source, required=True)


def test_icon_provenance_is_in_the_source_acceptance_snapshot(icon_source):
    snapshot = artifact.source_snapshot(icon_source)["files"]
    for name in ("easinote.png", "NOTICE.md", "sources.json"):
        source = icon_source / "assets/software_guard" / name
        assert snapshot["assets/software_guard/" + name] == hashlib.sha256(source.read_bytes()).hexdigest()


def test_released_source_without_process_module_does_not_require_icons(icon_source):
    (icon_source / "software_guard_icons.py").unlink()
    icons = icon_source / "assets/software_guard"
    for name in ("easinote.png", "NOTICE.md", "sources.json"):
        (icons / name).unlink()
    icons.rmdir()
    assert artifact.teaching_inventory(icon_source, required=True) == {
        "_internal/assets/tutorials/catalog.json": hashlib.sha256(b"{}").hexdigest(),
    }
