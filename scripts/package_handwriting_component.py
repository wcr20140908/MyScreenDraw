# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a self-tested optional OCR ZIP; signing is an explicit maintainer action."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from handwriting_components import (ASSET_NAME, COMPONENT_ID, COMPONENT_VERSION, DESCRIPTOR_NAME,
                                   HOST_API, _digest, _local, safe_member, validate_component_manifest, verify_component_descriptor)
from handwriting_component_ipc import self_test_component
from release_artifact import OPENCV_RUNTIME_FILES
from scripts.ci_ocr_smoke import validate_notices
from scripts.setup_handwriting_ocr import ASSETS, verify_bundle
from update_sources import canonical_manifest


# Original certifi 2026.11.20 public roots, verified against its wheel RECORD.
# Update only with requirements-ocr.lock and a verified frozen payload.
PUBLIC_CERTIFICATE_FILES = {
    "_internal/certifi/cacert.pem": "bb92c6ac31c92f4f553bffd6bf093db02c858c23e111b0b4df9bafa3fdbe00d1",
}


def package_component(runtime, models, output, *, signing_key=None):
    runtime, models, output = _local(runtime), _local(models), _local(output)
    if not (runtime / "MyScreenDrawOCR.exe").is_file():
        raise ValueError("The actual frozen OCR executable is required")
    verify_bundle(models)
    validate_notices(runtime / "_internal")
    for asset in ASSETS:
        if _digest(models / asset.name) != (asset.size, asset.sha256):
            raise ValueError("Pinned model asset or original license differs")
    licenses = {name: _local(runtime / "_internal" / name)
                for name in ("LICENSE", "THIRD_PARTY_LICENSES.txt")}
    for name, source in licenses.items():
        if not source.is_file() or _digest(source) != _digest(ROOT / name):
            raise ValueError("Frozen component license differs from the original: " + name)
    output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="component-stage-", dir=output) as temporary:
        stage = _local(temporary)
        for source in sorted(runtime.rglob("*")):
            _local(source)
            if not source.is_file():
                continue
            relative = source.relative_to(runtime).as_posix()
            safe_member(relative)
            parts = source.relative_to(runtime).parts
            if (parts[0].casefold() in {"data", "exports", "autosave", "logs"}
                    or any(part.casefold() in {".git", "tests", "__pycache__"} for part in parts)):
                raise ValueError("Private runtime content rejected")
            if source.suffix.casefold() in {".pem", ".key"}:
                original = PUBLIC_CERTIFICATE_FILES.get(relative)
                if original is None or _digest(source)[1] != original:
                    raise ValueError("Private runtime content rejected: " + relative)
            if source.name.casefold() in {"agents.md", "agent.md"}:
                raise ValueError("Private runtime content rejected: " + relative)
            if source.suffix.casefold() in {".py", ".pyw"} and (relative not in OPENCV_RUNTIME_FILES
                    or _digest(source)[1] != OPENCV_RUNTIME_FILES[relative]):
                raise ValueError("Unexpected source-form runtime file")
            destination = stage / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
        for name, source in licenses.items():
            shutil.copyfile(source, stage / name)
        target_models = stage / "models/ppocrv5"
        target_models.mkdir(parents=True)
        for name in {"manifest.json", "dict.txt", *(asset.name for asset in ASSETS)}:
            shutil.copyfile(models / name, target_models / name)
        if not self_test_component(stage):
            raise ValueError("Actual frozen component failed the offline local self-test")
        entries = {}
        archive_path = output / ASSET_NAME
        with zipfile.ZipFile(archive_path, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for source in sorted(stage.rglob("*")):
                if not source.is_file():
                    continue
                name = source.relative_to(stage).as_posix()
                size, digest = _digest(source)
                entries[name] = dict(size=size, sha256=digest)
                info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info._compresslevel = 9
                info.external_attr = 0o100644 << 16
                with source.open("rb") as stream, archive.open(info, "w") as target:
                    shutil.copyfileobj(stream, target, 1024 * 1024)
    size, digest = _digest(archive_path)
    manifest = dict(schema=1, component=COMPONENT_ID, version=COMPONENT_VERSION, host_api=HOST_API,
                    platform="windows-x64", asset_name=ASSET_NAME, size=size, sha256=digest,
                    entrypoint="MyScreenDrawOCR.exe", model_dir="models/ppocrv5", files=entries)
    validate_component_manifest(manifest)
    (output / (ASSET_NAME + ".sha256")).write_text(digest + "  " + ASSET_NAME + "\n", encoding="ascii")
    if signing_key is not None:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        key = serialization.load_pem_private_key(Path(signing_key).read_bytes(), password=None)
        if not isinstance(key, Ed25519PrivateKey):
            raise ValueError("An Ed25519 signing key is required")
        envelope = dict(manifest=manifest, signature=base64.b64encode(key.sign(canonical_manifest(manifest))).decode())
        raw = json.dumps(envelope, sort_keys=True, indent=2).encode("utf-8") + b"\n"
        verify_component_descriptor(raw)
        (output / DESCRIPTOR_NAME).write_bytes(raw)
    else:
        (output / (ASSET_NAME.removesuffix(".zip") + ".unsigned.json")).write_text(
            json.dumps(manifest, sort_keys=True, indent=2), encoding="utf-8")
    return dict(archive=ASSET_NAME, bytes=size, sha256=digest, signed=signing_key is not None,
                files=len(entries), self_test_passed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="A new local output directory")
    parser.add_argument("--signing-key", type=Path, help="Explicit accepted-package signing; never embedded or copied")
    args = parser.parse_args()
    print(json.dumps(package_component(args.runtime, args.models, args.output, signing_key=args.signing_key), indent=2))


if __name__ == "__main__":
    main()
