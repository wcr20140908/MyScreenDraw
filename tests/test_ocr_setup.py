# SPDX-License-Identifier: GPL-3.0-or-later
"""Setup safety tests use synthetic bytes; they do not measure OCR accuracy."""
import hashlib
import io
import json
from pathlib import Path

import pytest

from scripts import setup_handwriting_ocr as setup


def sha(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def resources(monkeypatch):
    payloads = {"det.onnx": b"fake-det", "rec.onnx": b"fake-rec", "LICENSE.txt": b"fake-apache-license"}
    assets = tuple(setup.Asset(name, "https://example.invalid/" + name, sha(data), len(data))
                   for name, data in payloads.items())
    monkeypatch.setattr(setup, "ASSETS", assets)
    dictionary = "中\n文\nA\n".encode()
    monkeypatch.setattr(setup, "DICTIONARY_SHA256", sha(dictionary))
    monkeypatch.setattr(setup, "DICTIONARY_SIZE", len(dictionary))
    monkeypatch.setattr(setup, "_dictionary_from_model", lambda path: dictionary)
    return payloads


def opener_for(payloads, calls=None):
    def open_url(url, **kwargs):
        if calls is not None:
            calls.append(url)
        response = io.BytesIO(payloads[url.rsplit("/", 1)[1]])
        response.status = 200
        return response
    return open_url


def test_pinned_mobile_v5_sources_not_default_v6():
    models = {a.name: a for a in setup.ASSETS if a.name.endswith(".onnx")}
    assert set(models) == {"det.onnx", "rec.onnx"}
    assert all("/v3.10.0/onnx/PP-OCRv5/" in a.url and "mobile.onnx" in a.url for a in models.values())
    assert models["det.onnx"].sha256 == "4d97c44a20d30a81aad087d6a396b08f786c4635742afc391f6621f5c6ae78ae"
    assert models["rec.onnx"].sha256 == "5825fc7ebf84ae7a412be049820b4d86d77620f204a041697b0494669b1742c5"


def test_success_writes_strict_manifest_and_verifies(tmp_path, resources):
    target = tmp_path / "bundle"
    result = setup.setup_bundle(target, opener=opener_for(resources))
    assert result == target
    manifest = json.loads((target / "manifest.json").read_text("utf-8"))
    assert set(manifest) == {"version", "ocr_version", "engine", "rapidocr_version", "models"}
    assert manifest["ocr_version"] == "PP-OCRv5"
    assert manifest["rapidocr_version"] == "3.10.0"
    assert manifest["models"]["det"]["model_type"] == "mobile"
    assert manifest["models"]["rec"]["model_type"] == "mobile"
    assert setup.verify_bundle(target) == manifest
    assert not any(p.name.startswith(".setup-") for p in target.iterdir())


@pytest.mark.parametrize("raw", ["relative", "../escape", "https://host/bundle", "\\\\server\\share", "//server/share", "C:\\safe\\..\\escape", "C:\\safe\\bundle:stream", "C:\\safe\\NUL", "C:\\safe\\bundle."])
def test_rejects_malicious_target_before_network(tmp_path, raw, resources):
    calls = []
    with pytest.raises(setup.SetupError):
        setup.setup_bundle(raw, opener=opener_for(resources, calls))
    assert not calls


@pytest.mark.parametrize("raw", ["../det.onnx", "/tmp/det.onnx", "C:/det.onnx", "det.onnx:ads", "NUL.onnx", "det.onnx.", "a\\det.onnx", "https://host/model", "a/../det.onnx"])
def test_rejects_malicious_asset_path(raw):
    with pytest.raises(setup.SetupError):
        setup.validate_asset_name(raw)


def test_existing_target_is_never_overwritten(tmp_path, resources):
    target = tmp_path / "bundle"
    target.mkdir()
    (target / "keep.txt").write_text("untouched")
    calls = []
    with pytest.raises(setup.SetupError):
        setup.setup_bundle(target, opener=opener_for(resources, calls))
    assert (target / "keep.txt").read_text() == "untouched"
    assert not calls


def test_failed_checksum_removes_new_target_only(tmp_path, resources):
    target = tmp_path / "bundle"
    outside = tmp_path / "keep.txt"
    outside.write_text("keep")
    resources["rec.onnx"] = b"bad-model"
    with pytest.raises(setup.SetupError, match="checksum|size"):
        setup.setup_bundle(target, opener=opener_for(resources))
    assert not target.exists()
    assert outside.read_text() == "keep"


def test_partial_network_failure_publishes_nothing(tmp_path, resources):
    target = tmp_path / "bundle"
    def failing(url, **kwargs):
        if url.endswith("rec.onnx"):
            raise OSError("synthetic interrupted download")
        return opener_for(resources)(url, **kwargs)
    with pytest.raises(setup.SetupError):
        setup.setup_bundle(target, opener=failing)
    assert not target.exists()


def test_dictionary_checksum_failure_publishes_nothing(tmp_path, resources, monkeypatch):
    monkeypatch.setattr(setup, "_dictionary_from_model", lambda path: b"wrong")
    with pytest.raises(setup.SetupError):
        setup.setup_bundle(tmp_path / "bundle", opener=opener_for(resources))
    assert not (tmp_path / "bundle").exists()


def test_manifest_is_last_commit_marker(tmp_path, resources, monkeypatch):
    real_replace = setup.os.replace
    published = []
    def fail_after_first(source, destination):
        published.append(Path(destination).name)
        assert not (tmp_path / "bundle" / "manifest.json").exists()
        if len(published) == 2:
            raise OSError("synthetic publish failure")
        return real_replace(source, destination)
    monkeypatch.setattr(setup.os, "replace", fail_after_first)
    with pytest.raises(setup.SetupError):
        setup.setup_bundle(tmp_path / "bundle", opener=opener_for(resources))
    assert "manifest.json" not in published
    assert not (tmp_path / "bundle").exists()


def test_verify_rejects_tampered_file(tmp_path, resources):
    target = tmp_path / "bundle"
    setup.setup_bundle(target, opener=opener_for(resources))
    (target / "rec.onnx").write_bytes(b"corrupt")
    with pytest.raises(setup.SetupError):
        setup.verify_bundle(target)


def test_verify_rejects_manifest_path_and_duplicate_key(tmp_path, resources):
    target = tmp_path / "bundle"
    setup.setup_bundle(target, opener=opener_for(resources))
    manifest = json.loads((target / "manifest.json").read_text())
    manifest["models"]["det"]["path"] = "../outside.onnx"
    (target / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(setup.SetupError):
        setup.verify_bundle(target)
    (target / "manifest.json").write_text('{"version":1,"version":1}')
    with pytest.raises(setup.SetupError):
        setup.verify_bundle(target)


def test_reparse_parent_rejected_before_network(tmp_path, resources, monkeypatch):
    calls = []
    original = setup._is_reparse
    monkeypatch.setattr(setup, "_is_reparse", lambda info: True)
    with pytest.raises(setup.SetupError):
        setup.setup_bundle(tmp_path / "bundle", opener=opener_for(resources, calls))
    assert not calls


def test_help_does_not_install_or_import_runtime():
    import subprocess
    import sys
    result = subprocess.run([sys.executable, str(Path(setup.__file__)), "--help"], capture_output=True, text=True)
    assert result.returncode == 0
    assert "--target" in result.stdout
    assert "--verify" in result.stdout
