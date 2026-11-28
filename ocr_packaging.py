# SPDX-License-Identifier: GPL-3.0-or-later
"""Collect the explicitly installed OCR runtime and its original notices."""
from importlib import metadata, util
import hashlib
import json
from pathlib import Path, PurePosixPath
import re


def _locked_distributions(root):
    rows = []
    for line in (Path(root) / "requirements-ocr.lock").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if not re.fullmatch(r"[A-Za-z0-9_.-]+==[A-Za-z0-9_.+-]+", line):
            raise ValueError("OCR build dependencies must be exactly pinned")
        rows.append(tuple(line.split("==")))
    if not rows:
        raise ValueError("OCR dependency lock is empty")
    return rows


def _notice_files(distribution):
    root = Path(distribution.locate_file("")).resolve()
    result = []
    for item in distribution.files or ():
        name = item.name.upper()
        if not (name.startswith(("LICENSE", "LICENCE", "COPYING", "NOTICE", "THIRDPARTYNOTICES"))
                or name == "MODEL_LICENSES.MD"):
            continue
        relative = PurePosixPath(str(item).replace("\\", "/"))
        source = Path(distribution.locate_file(item)).resolve()
        if relative.is_absolute() or ".." in relative.parts or not source.is_relative_to(root):
            raise ValueError("OCR notice is outside its installed distribution")
        if not source.is_file() or not source.stat().st_size:
            raise ValueError("OCR distribution notice is missing or empty")
        result.append((source, relative))
    return result


def collect_optional_ocr_payload(source_root, workdir):
    """No OCR installed means no optional payload; partial installs fail closed."""
    if util.find_spec("rapidocr") is None:
        return [], []
    from PyInstaller.utils.hooks import collect_data_files, copy_metadata
    datas = collect_data_files("rapidocr", includes=["**/*.yaml", "*.yaml"])
    inventory = []
    for name, version in _locked_distributions(source_root):
        distribution = metadata.distribution(name)
        if distribution.version != version:
            raise ValueError(f"OCR dependency {name} does not match requirements-ocr.lock")
        datas += copy_metadata(name)
        notices = _notice_files(distribution)
        notice_source = "installed distribution"
        # This pinned FlatBuffers wheel has no license file. ONNX Runtime ships
        # the complete original google/flatbuffers notice; retain it unmodified.
        if not notices and name.casefold() == "flatbuffers":
            ort = metadata.distribution("onnxruntime")
            source = Path(ort.locate_file("onnxruntime/ThirdPartyNotices.txt"))
            if "google/flatbuffers" not in source.read_text(encoding="utf-8"):
                raise ValueError("FlatBuffers notice is missing from ONNX Runtime")
            notices = [(source, PurePosixPath("ThirdPartyNotices.txt"))]
            notice_source = "onnxruntime/ThirdPartyNotices.txt: google/flatbuffers"
        if not notices:
            raise ValueError(f"OCR dependency {name} has no bundled notice")
        files = []
        for source, relative in sorted(notices, key=lambda item: str(item[1])):
            destination = PurePosixPath("ocr-licenses", name.lower(), relative)
            content = source.read_bytes()
            datas.append((str(source), str(destination.parent)))
            files.append({"path": str(destination), "bytes": len(content),
                          "sha256": hashlib.sha256(content).hexdigest()})
        inventory.append({"distribution": name, "version": version,
                          "notice_source": notice_source, "files": files})
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    manifest = workdir / "ocr-license-manifest.json"
    manifest.write_text(json.dumps({"schema": 1, "distributions": inventory},
                                   indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    datas.append((str(manifest), "ocr-licenses"))
    return datas, ["rapidocr", "rapidocr.main", "rapidocr.ch_ppocr_det",
                   "rapidocr.ch_ppocr_rec", "rapidocr.inference_engine.onnxruntime",
                   "onnxruntime", "numpy"]
