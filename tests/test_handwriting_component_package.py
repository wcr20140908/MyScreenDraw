# SPDX-License-Identifier: GPL-3.0-or-later
import base64
import hashlib
import json
from types import SimpleNamespace
import zipfile

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

import handwriting_components as components
from update_sources import canonical_manifest

from scripts import package_handwriting_component as packaging


@pytest.fixture
def component_inputs(tmp_path, monkeypatch):
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    (runtime / "MyScreenDrawOCR.exe").write_bytes(b"MZ-test-runtime")
    (runtime / "_internal").mkdir()
    for name in ("LICENSE", "THIRD_PARTY_LICENSES.txt"):
        (runtime / "_internal" / name).write_bytes((packaging.ROOT / name).read_bytes())
    models = tmp_path / "models"
    models.mkdir()
    model = b"pinned test model"
    (models / "det.onnx").write_bytes(model)
    (models / "rec.onnx").write_bytes(model)
    (models / "dict.txt").write_text("123", encoding="utf-8")
    (models / "manifest.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(packaging, "ASSETS", [SimpleNamespace(name=name, size=len(model),
        sha256=hashlib.sha256(model).hexdigest()) for name in ("det.onnx", "rec.onnx")])
    monkeypatch.setattr(packaging, "verify_bundle", lambda *_: None)
    monkeypatch.setattr(packaging, "validate_notices", lambda *_: None)
    monkeypatch.setattr(packaging, "self_test_component", lambda *_: True)
    certificate = b"-----BEGIN CERTIFICATE-----\npublic test certificate\n-----END CERTIFICATE-----\n"
    name = "_internal/certifi/cacert.pem"
    monkeypatch.setattr(packaging, "PUBLIC_CERTIFICATE_FILES",
        {name: hashlib.sha256(certificate).hexdigest()}, raising=False)
    return runtime, models, tmp_path, name, certificate


def add_file(runtime, name, content):
    destination = runtime / name
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)


def test_original_public_certificate_survives_package_and_self_test(component_inputs, monkeypatch):
    runtime, models, root, name, certificate = component_inputs
    add_file(runtime, name, certificate)
    inspected = []
    def probe(stage):
        inspected.append((stage / name).read_bytes())
        return True
    monkeypatch.setattr(packaging, "self_test_component", probe)
    result = packaging.package_component(runtime, models, root / "output")
    assert inspected == [certificate]
    with zipfile.ZipFile(root / "output" / result["archive"]) as archive:
        assert archive.read(name) == certificate
    envelope = json.loads((root / "output" / packaging.DESCRIPTOR_NAME).with_suffix(".unsigned.json").read_text())
    assert envelope["files"][name]["sha256"] == hashlib.sha256(certificate).hexdigest()
    assert not (root / "output" / packaging.DESCRIPTOR_NAME).exists()
    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    monkeypatch.setattr(components, "PUBLIC_KEY", base64.b64encode(public).decode())
    raw = json.dumps(dict(manifest=envelope,
        signature=base64.b64encode(key.sign(canonical_manifest(envelope))).decode())).encode()
    assert components.verify_component_descriptor(raw) == envelope


@pytest.mark.parametrize("name,content", [
    ("_internal/certifi/cacert.pem", b"changed or private certificate"),
    ("_internal/other/cacert.pem", b"public test certificate"),
    ("_internal/update-ed25519.pem", b"private key"),
    ("_internal/maintenance.key", b"private key"),
    ("_internal/AGENTS.md", b"private configuration"),
    ("data/config.json", b"user configuration"),
    ("exports/screenshot.png", b"user image"),
    ("_internal/tests/private.txt", b"test source"),
])
def test_component_package_still_rejects_private_or_changed_runtime(component_inputs, name, content):
    runtime, models, root, _, _ = component_inputs
    add_file(runtime, name, content)
    with pytest.raises(ValueError, match="Private runtime"):
        packaging.package_component(runtime, models, root / "output")
    assert not (root / "output" / packaging.ASSET_NAME).exists()


def test_component_package_is_deterministic_with_original_certificate(component_inputs):
    runtime, models, root, name, certificate = component_inputs
    add_file(runtime, name, certificate)
    first = packaging.package_component(runtime, models, root / "first")
    second = packaging.package_component(runtime, models, root / "second")
    assert (root / "first" / first["archive"]).read_bytes() == (root / "second" / second["archive"]).read_bytes()


def test_component_that_fails_local_probe_has_no_archive(component_inputs, monkeypatch):
    runtime, models, root, _, _ = component_inputs
    monkeypatch.setattr(packaging, "self_test_component", lambda *_: False)
    with pytest.raises(ValueError, match="self-test"):
        packaging.package_component(runtime, models, root / "output")
    assert not (root / "output" / packaging.ASSET_NAME).exists()


@pytest.mark.parametrize("name", ["LICENSE", "THIRD_PARTY_LICENSES.txt"])
def test_component_runtime_notice_cannot_replace_original_license(component_inputs, name):
    runtime, models, root, _, _ = component_inputs
    (runtime / "_internal" / name).write_bytes(b"substituted notice")
    with pytest.raises(ValueError, match="license"):
        packaging.package_component(runtime, models, root / "output")
    assert not (root / "output" / packaging.ASSET_NAME).exists()
