# SPDX-License-Identifier: GPL-3.0-or-later
from importlib import metadata
import json
from pathlib import Path, PurePosixPath
from types import SimpleNamespace

import pytest

import ocr_packaging as packaging
from scripts.ci_ocr_smoke import validate_notices


@pytest.fixture
def installed(tmp_path, monkeypatch):
    root = tmp_path / "source"
    root.mkdir()
    site = tmp_path / "site"
    site.mkdir()
    (root / "requirements-ocr.lock").write_text("rapidocr==3.10.0\nonnxruntime==1.32.0\n", encoding="utf-8")
    distributions = {}
    for name, version in (("rapidocr", "3.10.0"), ("onnxruntime", "1.32.0")):
        folder = site / name
        folder.mkdir()
        (folder / "LICENSE").write_text("original notice " + name, encoding="utf-8")
        distributions[name] = SimpleNamespace(version=version,
            files=[PurePosixPath(name + "/LICENSE")], locate_file=lambda p: site / str(p))
    monkeypatch.setattr(packaging.util, "find_spec", lambda name: object())
    monkeypatch.setattr(packaging.metadata, "distribution", distributions.__getitem__)
    import PyInstaller.utils.hooks as hooks
    monkeypatch.setattr(hooks, "copy_metadata", lambda name: [])
    monkeypatch.setattr(hooks, "collect_data_files", lambda *a, **k: [])
    return root, site, distributions


def stage_payload(datas, target):
    for source, destination in datas:
        path = target / destination / Path(source).name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(Path(source).read_bytes())


def test_optional_ocr_absent_requires_no_lock_or_output(tmp_path, monkeypatch):
    monkeypatch.setattr(packaging.util, "find_spec", lambda name: None)
    assert packaging.collect_optional_ocr_payload(tmp_path / "absent", tmp_path / "work") == ([], [])
    assert not (tmp_path / "work").exists()


def test_notices_retain_original_bytes_and_are_verifiable(installed, tmp_path):
    root, site, distributions = installed
    datas, hidden = packaging.collect_optional_ocr_payload(root, tmp_path / "work")
    assert "rapidocr.main" in hidden
    stage_payload(datas, tmp_path / "internal")
    assert validate_notices(tmp_path / "internal", root) == {"distributions": 2, "notice_files": 2}
    assert (tmp_path / "internal/ocr-licenses/rapidocr/rapidocr/LICENSE").read_bytes() == (site / "rapidocr/LICENSE").read_bytes()


@pytest.mark.parametrize("defect", ["wrong-version", "missing-license", "empty-license", "outside-distribution"])
def test_partial_ocr_installation_cannot_be_packaged(installed, tmp_path, defect):
    root, site, distributions = installed
    distribution = distributions["rapidocr"]
    if defect == "wrong-version":
        distribution.version = "0.0.0"
    elif defect == "missing-license":
        distribution.files = []
    elif defect == "empty-license":
        (site / "rapidocr/LICENSE").write_bytes(b"")
    else:
        distribution.files = [PurePosixPath("../LICENSE")]
    with pytest.raises(ValueError):
        packaging.collect_optional_ocr_payload(root, tmp_path / "work")


def test_missing_optional_dependency_aborts_build(installed, tmp_path, monkeypatch):
    root, _, _ = installed
    def missing(name):
        raise metadata.PackageNotFoundError(name)
    monkeypatch.setattr(packaging.metadata, "distribution", missing)
    with pytest.raises(metadata.PackageNotFoundError):
        packaging.collect_optional_ocr_payload(root, tmp_path / "work")


@pytest.mark.parametrize("corrupt", [False, True])
def test_flatbuffers_reuses_only_explicit_original_notice(installed, tmp_path, corrupt):
    root, site, distributions = installed
    (root / "requirements-ocr.lock").write_text("flatbuffers==25.12.19\n", encoding="utf-8")
    distributions["flatbuffers"] = SimpleNamespace(version="25.12.19", files=[], locate_file=lambda p: site / str(p))
    notice = "unrelated notice" if corrupt else "google/flatbuffers\noriginal complete notice"
    (site / "onnxruntime/ThirdPartyNotices.txt").write_text(notice, encoding="utf-8")
    if corrupt:
        with pytest.raises(ValueError, match="FlatBuffers notice"):
            packaging.collect_optional_ocr_payload(root, tmp_path / "work")
    else:
        datas, _ = packaging.collect_optional_ocr_payload(root, tmp_path / "work")
        stage_payload(datas, tmp_path / "internal")
        assert validate_notices(tmp_path / "internal", root)["distributions"] == 1


@pytest.mark.parametrize("defect", ["changed-file", "missing-distribution", "empty-files", "path-escape"])
def test_frozen_notice_damage_fails_validation(installed, tmp_path, defect):
    root, _, _ = installed
    datas, _ = packaging.collect_optional_ocr_payload(root, tmp_path / "work")
    internal = tmp_path / "internal"
    stage_payload(datas, internal)
    manifest = internal / "ocr-licenses/ocr-license-manifest.json"
    value = json.loads(manifest.read_text(encoding="utf-8"))
    if defect == "changed-file":
        (internal / value["distributions"][0]["files"][0]["path"]).write_bytes(b"changed")
    elif defect == "missing-distribution":
        value["distributions"].pop()
    elif defect == "empty-files":
        value["distributions"][0]["files"] = []
    else:
        value["distributions"][0]["files"][0]["path"] = "../outside.txt"
    manifest.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ValueError):
        validate_notices(internal, root)
