# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit model setup only. The application never invokes pip or downloads models."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import sys
import tempfile
from urllib.request import urlopen


class SetupError(ValueError):
    pass


@dataclass(frozen=True)
class Asset:
    name: str
    url: str
    sha256: str
    size: int


_MODEL_ROOT = "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5"
ASSETS = (
    Asset("det.onnx", _MODEL_ROOT + "/det/ch_PP-OCRv5_det_mobile.onnx",
          "4d97c44a20d30a81aad087d6a396b08f786c4635742afc391f6621f5c6ae78ae", 4819576),
    Asset("rec.onnx", _MODEL_ROOT + "/rec/ch_PP-OCRv5_rec_mobile.onnx",
          "5825fc7ebf84ae7a412be049820b4d86d77620f204a041697b0494669b1742c5", 16631306),
    Asset("PaddleOCR-LICENSE.txt", "https://raw.githubusercontent.com/PaddlePaddle/PaddleOCR/v3.0.0/LICENSE",
          "3840c5c0c61c294264d2dd77b8777be6ddd90121ef4e0e64abcd22edea581d6e", 11376),
    Asset("RapidOCR-LICENSE.txt", "https://raw.githubusercontent.com/RapidAI/RapidOCR/v3.10.0/LICENSE",
          "3e0af25fdd06aa9586ae97adb00ea927ebe5a3805ac77d2d3a81ce5f55693333", 11422),
)
DICTIONARY_SHA256 = "d1979e9f794c464c0d2e0b70a7fe14dd978e9dc644c0e71f14158cdf8342af1b"
DICTIONARY_SIZE = 74012


def _is_reparse(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def validate_asset_name(name):
    if (not isinstance(name, str) or not name or name in (".", "..")
            or any(c in name for c in '/\\:<>"|?*') or name.rstrip(". ") != name
            or any(ord(c) < 32 for c in name) or PureWindowsPath(name).is_reserved()):
        raise SetupError("invalid asset path")
    return name


def _target(path):
    text = str(path)
    target = Path(path)
    if (not target.is_absolute() or text.startswith(("\\\\", "//"))
            or "://" in text or ".." in target.parts):
        raise SetupError("target must be an absolute local directory")
    for part in target.parts[1:]:
        validate_asset_name(part)
    for part in (target, *target.parents):
        if part.exists() and _is_reparse(part.lstat()):
            raise SetupError("linked target rejected")
    return target


def _dictionary_from_model(path):
    # Only called after checking the pinned model digest, never for arbitrary ONNX.
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.intra_op_num_threads, options.inter_op_num_threads = 2, 1
    options.enable_cpu_mem_arena = False
    session = ort.InferenceSession(path.read_bytes(), sess_options=options, providers=["CPUExecutionProvider"])
    session.disable_fallback()
    return ("\n".join(session.get_modelmeta().custom_metadata_map["character"].splitlines()) + "\n").encode("utf-8")


def _check(data, size, digest):
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        raise SetupError("model size/checksum mismatch")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise SetupError("duplicate manifest key")
        result[key] = value
    return result


def verify_bundle(target):
    try:
        target = _target(target)
        manifest = target / "manifest.json"
        if _is_reparse(manifest.lstat()) or manifest.stat().st_size > 65536:
            raise SetupError("invalid manifest")
        value = json.loads(manifest.read_text(encoding="utf-8"), object_pairs_hook=_unique)
        if (set(value) != {"version", "ocr_version", "engine", "rapidocr_version", "models"}
                or type(value["version"]) is not int or value["version"] != 1
                or value["ocr_version"] != "PP-OCRv5" or value["engine"] != "onnxruntime"
                or value["rapidocr_version"] != "3.10.0"
                or set(value["models"]) != {"det", "rec", "dict"}):
            raise SetupError("invalid manifest")
        pinned = {asset.name: asset for asset in ASSETS}
        for role in ("det", "rec", "dict"):
            row = value["models"][role]
            name = role + (".txt" if role == "dict" else ".onnx")
            digest = DICTIONARY_SHA256 if role == "dict" else pinned[name].sha256
            size = DICTIONARY_SIZE if role == "dict" else pinned[name].size
            expected = {"path": name, "sha256": digest, "size": size}
            if role != "dict":
                expected["model_type"] = "mobile"
            if row != expected or _is_reparse((target / name).lstat()):
                raise SetupError("invalid model entry")
            with (target / name).open("rb") as handle:
                _check(handle.read(size + 1), size, digest)
        return value
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise SetupError("bundle verification failed") from None


def setup_bundle(target, *, opener=urlopen):
    target = _target(target)
    if target.exists() or not target.parent.is_dir():
        raise SetupError("target must be new with an existing parent")
    for asset in ASSETS:
        validate_asset_name(asset.name)
    created = []
    target.mkdir()
    try:
        with tempfile.TemporaryDirectory(prefix=".setup-", dir=target) as staging:
            staging = Path(staging)
            for asset in ASSETS:
                with opener(asset.url, timeout=60) as response:
                    if getattr(response, "status", 200) != 200:
                        raise SetupError("model download failed")
                    data = response.read(asset.size + 1)
                _check(data, asset.size, asset.sha256)
                (staging / asset.name).write_bytes(data)
            dictionary = _dictionary_from_model(staging / "rec.onnx")
            _check(dictionary, DICTIONARY_SIZE, DICTIONARY_SHA256)
            (staging / "dict.txt").write_bytes(dictionary)
            model_assets = {asset.name: asset for asset in ASSETS}
            models = {}
            for role in ("det", "rec", "dict"):
                name = role + (".txt" if role == "dict" else ".onnx")
                models[role] = {"path": name,
                    "size": DICTIONARY_SIZE if role == "dict" else model_assets[name].size,
                    "sha256": DICTIONARY_SHA256 if role == "dict" else model_assets[name].sha256}
                if role != "dict":
                    models[role]["model_type"] = "mobile"
            manifest = {"version": 1, "ocr_version": "PP-OCRv5", "engine": "onnxruntime",
                        "rapidocr_version": "3.10.0", "models": models}
            (staging / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            # Manifest appears last. Cleanup owns only this newly created directory.
            for name in [a.name for a in ASSETS] + ["dict.txt", "manifest.json"]:
                destination = target / name
                os.replace(staging / name, destination)
                created.append(destination)
        verify_bundle(target)
        return target
    except Exception as exc:
        for file in reversed(created):
            file.unlink(missing_ok=True)
        target.rmdir()
        if isinstance(exc, SetupError):
            raise
        raise SetupError("model setup failed; no bundle published") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Explicit PP-OCRv5 mobile model setup; does not install Python packages.")
    parser.add_argument("--target", type=Path, required=True, help="Absolute NEW local model directory")
    parser.add_argument("--verify", action="store_true", help="Read-only verification of an existing bundle")
    args = parser.parse_args(argv)
    try:
        verify_bundle(args.target) if args.verify else setup_bundle(args.target)
    except SetupError as exc:
        parser.exit(1, str(exc) + "\n")
    print("PP-OCRv5 bundle verified.")


if __name__ == "__main__":
    main()
