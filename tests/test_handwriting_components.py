# SPDX-License-Identifier: GPL-3.0-or-later
"""No network, external keys or user directories: signed optional component contracts."""
import base64
import hashlib
import io
import json
import threading
import zipfile
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from handwriting_components import (ASSET_NAME, COMPONENT_ID, COMPONENT_VERSION, HOST_API,
                                   ComponentError, ComponentStore, verify_component_descriptor)
from update_sources import canonical_manifest


@pytest.fixture
def signed_package(tmp_path, monkeypatch):
    import handwriting_components as components
    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    monkeypatch.setattr(components, "PUBLIC_KEY", base64.b64encode(public).decode())
    contents = {"MyScreenDrawOCR.exe": b"synthetic worker", "models/ppocrv5/manifest.json": b"{}",
                "models/ppocrv5/det.onnx": b"det", "models/ppocrv5/rec.onnx": b"rec",
                "models/ppocrv5/dict.txt": b"dictionary", "LICENSE": b"original license"}
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in contents.items():
            archive.writestr(name, data)
    payload = stream.getvalue()
    manifest = dict(schema=1, component=COMPONENT_ID, version=COMPONENT_VERSION, host_api=HOST_API,
                    platform="windows-x64", asset_name=ASSET_NAME, size=len(payload),
                    sha256=hashlib.sha256(payload).hexdigest(), entrypoint="MyScreenDrawOCR.exe",
                    model_dir="models/ppocrv5", files={name: dict(size=len(data), sha256=hashlib.sha256(data).hexdigest())
                                                      for name, data in contents.items()})
    def envelope(value):
        return json.dumps(dict(manifest=value, signature=base64.b64encode(key.sign(canonical_manifest(value))).decode())).encode()
    archive = tmp_path / "component.zip"
    archive.write_bytes(payload)
    return archive, manifest, envelope


def test_install_requires_successful_self_test_and_does_not_enable(signed_package, tmp_path):
    archive, manifest, envelope = signed_package
    store = ComponentStore(tmp_path / "components")
    seen = []
    installed = store.install(archive, envelope(manifest), self_test=lambda root, cancel: seen.append(root) or True)
    assert seen and store.current().directory == installed.directory
    assert store.current().manifest == manifest
    assert not hasattr(installed, "enabled")
    assert store.current(validate_files=True)
    store.uninstall()
    assert store.current() is None


@pytest.mark.parametrize("failure", ["bad-signature", "wrong-api", "wrong-platform", "path-escape", "changed-bytes", "no-self-test"])
def test_invalid_component_never_becomes_active(signed_package, tmp_path, failure):
    archive, manifest, envelope = signed_package
    if failure == "wrong-api": manifest["host_api"] += 1
    elif failure == "wrong-platform": manifest["platform"] = "linux-x64"
    elif failure == "path-escape": manifest["files"]["../outside"] = dict(size=1, sha256="0" * 64)
    elif failure == "changed-bytes": archive.write_bytes(archive.read_bytes() + b"changed")
    raw = envelope(manifest)
    if failure == "bad-signature": raw = raw.replace(b'"schema": 1', b'"schema": 2')
    store = ComponentStore(tmp_path / "components")
    with pytest.raises(ComponentError):
        store.install(archive, raw, self_test=lambda *_: failure != "no-self-test")
    assert store.current() is None
    assert not (tmp_path / "outside").exists()


def test_damage_after_install_is_detected_before_execution(signed_package, tmp_path):
    archive, manifest, envelope = signed_package
    store = ComponentStore(tmp_path / "components")
    installed = store.install(archive, envelope(manifest), self_test=lambda *_: True)
    (installed.directory / "MyScreenDrawOCR.exe").write_bytes(b"tampered")
    with pytest.raises(ComponentError):
        store.current(validate_files=True)


def test_cancelled_install_keeps_previous_component(signed_package, tmp_path):
    archive, manifest, envelope = signed_package
    store = ComponentStore(tmp_path / "components")
    first = store.install(archive, envelope(manifest), self_test=lambda *_: True)
    cancelled = threading.Event()
    cancelled.set()
    with pytest.raises(ComponentError):
        store.install(archive, envelope(manifest), cancel_event=cancelled, self_test=lambda *_: True)
    assert store.current().directory == first.directory


def test_active_path_cannot_escape_component_directory(tmp_path):
    store = ComponentStore(tmp_path / "components")
    store.root.mkdir()
    (store.root / "active.json").write_text('{"schema":1,"slot":"../../outside"}')
    with pytest.raises(ComponentError):
        store.current()
