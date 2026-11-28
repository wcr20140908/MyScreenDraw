# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline, opt-in PP-OCRv5 for an already-rendered selection of ink only.

Public entry point: recognize(QImage, bundle_dir, cancel_event=None) -> OCRResult.
This module does not capture screens, persist ink/text, install packages or fetch
resources. PyQt6 is required; RapidOCR/NumPy/ONNX Runtime are imported lazily.

Bundle manifest.json (strict schema; provenance receipts belong outside it)::

    {"version": 1, "ocr_version": "PP-OCRv5", "engine": "onnxruntime",
     "rapidocr_version": "3.10.0", "models": {
       "det": {"path": "det.onnx", "size": 123, "sha256": "<64 lowercase hex>",
               "model_type": "mobile"},
       "rec": {"path": "rec.onnx", "size": 456, "sha256": "<64 lowercase hex>",
               "model_type": "server"},
       "dict": {"path": "dict.txt", "size": 789, "sha256": "<64 lowercase hex>"}}}

size is the exact byte count. Only mobile/server Det/Rec, ONNX Runtime CPU and
PP-OCRv5 are allowed. Integrity hashes are not an authenticity signature; the
caller must supply a bundle from independently verified official resources.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
import hashlib
from importlib import metadata
import json
import math
import os
from pathlib import Path
import re
import stat
import threading
from typing import Callable

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPolygonF

RAPIDOCR_VERSION = "3.10.0"
OCR_VERSION = "PP-OCRv5"
MANIFEST_FILENAME = "manifest.json"
MAX_MANIFEST_BYTES = 64 * 1024
MAX_MODEL_BYTES = 256 * 1024 * 1024
MAX_DICTIONARY_BYTES = 4 * 1024 * 1024
MAX_IMAGE_SIDE = 4096
MAX_IMAGE_PIXELS = 16 * 1024 * 1024
MAX_TEXT_CHARS = 8192
MAX_RESULT_LINES = 256
LOW_CONFIDENCE_THRESHOLD = 0.8
DETECTION_RETRY_SIDES = (480, 320, 192)


class OCRCode(str, Enum):
    OK = "ok"
    CANCELLED = "cancelled"
    INVALID_IMAGE = "invalid_image"
    INVALID_BUNDLE = "invalid_bundle"
    DEPENDENCY_MISSING = "dependency_missing"
    UNSUPPORTED_RUNTIME = "unsupported_runtime"
    INFERENCE_FAILED = "inference_failed"
    NO_TEXT = "no_text"


SAFE_MESSAGES = {
    OCRCode.OK: "识别完成，请人工核对后插入；原笔迹保留。",
    OCRCode.CANCELLED: "识别已取消；原笔迹保留。",
    OCRCode.INVALID_IMAGE: "选中的笔迹图像无效或过大，请缩小选区；原笔迹保留。",
    OCRCode.INVALID_BUNDLE: "离线 PP-OCRv5 模型包缺失或校验失败；原笔迹保留。",
    OCRCode.DEPENDENCY_MISSING: "离线识别未就绪：缺少 numpy、rapidocr==3.10.0 或 onnxruntime 运行依赖；原笔迹保留。",
    OCRCode.UNSUPPORTED_RUNTIME: "离线识别未就绪：仅支持 rapidocr==3.10.0 与 ONNX Runtime CPU；原笔迹保留。",
    OCRCode.INFERENCE_FAILED: "离线识别失败，未生成可用结果，请手动输入；原笔迹保留。",
    OCRCode.NO_TEXT: "未识别出可用文字，请调整选区或手动输入；原笔迹保留。",
}


@dataclass(frozen=True)
class OCRLine:
    text: str = field(repr=False)
    confidence: float


@dataclass(frozen=True)
class OCRResult:
    code: OCRCode
    text: str = field(default="", repr=False)
    confidence: float | None = None
    lines: tuple[OCRLine, ...] = field(default=(), repr=False)
    ink_coverage: float | None = None

    @property
    def ok(self) -> bool:
        return self.code == OCRCode.OK and bool(self.text.strip())

    @property
    def cancelled(self) -> bool:
        return self.code == OCRCode.CANCELLED

    @property
    def message(self) -> str:
        return SAFE_MESSAGES[self.code]

    @property
    def low_confidence(self) -> bool:
        scores = [line.confidence for line in self.lines]
        if self.confidence is not None:
            scores.append(self.confidence)
        return not scores or min(scores) < LOW_CONFIDENCE_THRESHOLD


@dataclass(frozen=True)
class RuntimeStatus:
    """Installed distribution status only, not a successful model/DLL test."""
    available: bool
    code: OCRCode
    rapidocr_version: str | None = None
    onnxruntime_version: str | None = None

    @property
    def message(self) -> str:
        if self.available:
            return "依赖已检测；模型、DLL 与实际离线推理尚未验证。"
        return SAFE_MESSAGES[self.code]


def probe_runtime() -> RuntimeStatus:
    """No imports of the OCR runtime, installation, downloads or network calls."""
    try:
        rapid_version = metadata.version("rapidocr")
        ort_version = metadata.version("onnxruntime")
        metadata.version("numpy")
    except metadata.PackageNotFoundError:
        return RuntimeStatus(False, OCRCode.DEPENDENCY_MISSING)
    if rapid_version != RAPIDOCR_VERSION:
        return RuntimeStatus(False, OCRCode.UNSUPPORTED_RUNTIME, rapid_version, ort_version)
    return RuntimeStatus(True, OCRCode.OK, rapid_version, ort_version)


class BundleValidationError(ValueError):
    """Contains only a fixed safe message, never an offending path/content."""
    def __init__(self):
        super().__init__(SAFE_MESSAGES[OCRCode.INVALID_BUNDLE])


class _Cancelled(Exception):
    pass


class _Unavailable(Exception):
    def __init__(self, code: OCRCode):
        self.code = code


def _check_cancel(cancel_event) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise _Cancelled()


@dataclass(frozen=True)
class VerifiedFile:
    path: Path
    sha256: str
    size: int
    model_type: str | None
    content: bytes = field(repr=False, compare=False)


@dataclass(frozen=True)
class ValidatedBundle:
    root: Path
    det: VerifiedFile
    rec: VerifiedFile
    dictionary: VerifiedFile
    ocr_version: str = OCR_VERSION

    @property
    def fingerprint(self) -> tuple:
        return (str(self.root), self.det.sha256, self.det.model_type,
                self.rec.sha256, self.rec.model_type, self.dictionary.sha256)


def _local_root(bundle_dir) -> Path:
    raw = os.fspath(bundle_dir)
    if not isinstance(raw, str) or not raw or raw.startswith(("\\\\", "//")) or "://" in raw:
        raise BundleValidationError()
    candidate = Path(os.path.abspath(Path(raw).expanduser()))
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        drive_type = ctypes.WinDLL("kernel32", use_last_error=True).GetDriveTypeW
        drive_type.argtypes, drive_type.restype = [wintypes.LPCWSTR], wintypes.UINT
        # Reject mapped network drives before any filesystem resolution/read.
        if drive_type(candidate.anchor) not in (2, 3, 6):
            raise BundleValidationError()
    for component in (candidate, *candidate.parents):
        info = component.lstat()
        if _is_reparse(info):
            raise BundleValidationError()
    root = candidate.resolve(strict=True)
    if not root.is_dir() or str(root).startswith(("\\\\", "//")):
        raise BundleValidationError()
    return root


def _is_reparse(info) -> bool:
    return (stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0)
            & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)))


def _bundle_file(root: Path, relative: str) -> Path:
    # Portable ASCII paths, no URLs, drive names, UNC, ADS, traversal or reparse points.
    if not isinstance(relative, str) or len(relative) > 240:
        raise BundleValidationError()
    parts = relative.split("/")
    if not parts or any(p in ("", ".", "..") or not re.fullmatch(r"[A-Za-z0-9_.-]+", p) for p in parts):
        raise BundleValidationError()
    if any(p.endswith(".") or re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", p.split(".")[0], re.I) for p in parts):
        raise BundleValidationError()
    path = root
    for part in parts:
        path = path / part
        info = path.lstat()
        if _is_reparse(info):
            raise BundleValidationError()
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise BundleValidationError()
    return resolved


def _verify_opened_file(stream, path: Path) -> None:
    """Reject a junction/symlink/open race before reading any payload bytes."""
    if os.name == "nt":
        import ctypes
        import msvcrt
        from ctypes import wintypes
        get_path = ctypes.WinDLL("kernel32", use_last_error=True).GetFinalPathNameByHandleW
        get_path.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
        get_path.restype = wintypes.DWORD
        buffer = ctypes.create_unicode_buffer(32768)
        length = get_path(msvcrt.get_osfhandle(stream.fileno()), buffer, len(buffer), 0)
        if not 0 < length < len(buffer):
            raise BundleValidationError()
        raw = buffer.value
        # Win32 returns an extended local path (\\?\); UNC remains forbidden.
        if raw.startswith("\\\\?\\"):
            raw = raw[4:]
        if raw.startswith(("UNC\\", "\\\\")) or Path(raw) != path:
            raise BundleValidationError()
    elif Path("/proc/self/fd").is_dir():
        if Path(os.readlink(f"/proc/self/fd/{stream.fileno()}")) != path:
            raise BundleValidationError()
    else:
        if path.resolve(strict=True) != path or _is_reparse(path.lstat()):
            raise BundleValidationError()
        if not os.path.samestat(os.fstat(stream.fileno()), path.stat()):
            raise BundleValidationError()


def _read_bounded(path: Path, limit: int, cancel_event, expected_size=None, expected_hash=None) -> bytes:
    _check_cancel(cancel_event)
    with path.open("rb") as stream:
        _verify_opened_file(stream, path)
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
            raise BundleValidationError()
        if expected_size is not None and info.st_size != expected_size:
            raise BundleValidationError()
        chunks, total, digest = [], 0, hashlib.sha256()
        while True:
            _check_cancel(cancel_event)
            chunk = stream.read(min(1024 * 1024, limit + 1 - total))
            if not chunk:
                break
            total += len(chunk)
            if total > limit:
                raise BundleValidationError()
            chunks.append(chunk)
            digest.update(chunk)
    if total != info.st_size or (expected_hash is not None and digest.hexdigest() != expected_hash):
        raise BundleValidationError()
    return b"".join(chunks)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise BundleValidationError()
        result[key] = value
    return result


def validate_bundle(bundle_dir, cancel_event=None) -> ValidatedBundle:
    """Read-only strict validation; returns snapshots of SHA256-verified bytes.

    Raises BundleValidationError (safe fixed message), or _Cancelled internally.
    Model caps: 256 MiB each; dictionary: 4 MiB; manifest: 64 KiB. No default model
    lookup. Snapshot bytes avoid model file replacement and ONNX external-data
    path loading between validation and session creation.
    """
    try:
        _check_cancel(cancel_event)
        root = _local_root(bundle_dir)
        payload = _read_bounded(_bundle_file(root, MANIFEST_FILENAME), MAX_MANIFEST_BYTES, cancel_event)
        manifest = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_object)
        keys = {"version", "ocr_version", "engine", "rapidocr_version", "models"}
        if not isinstance(manifest, dict) or set(manifest) != keys:
            raise BundleValidationError()
        if type(manifest["version"]) is not int or manifest["version"] != 1:
            raise BundleValidationError()
        if (manifest["ocr_version"], manifest["engine"], manifest["rapidocr_version"]) != (OCR_VERSION, "onnxruntime", RAPIDOCR_VERSION):
            raise BundleValidationError()
        models = manifest["models"]
        if not isinstance(models, dict) or set(models) != {"det", "rec", "dict"}:
            raise BundleValidationError()
        verified = {}
        for role in ("det", "rec", "dict"):
            entry = models[role]
            entry_keys = {"path", "sha256", "size"} | ({"model_type"} if role != "dict" else set())
            if not isinstance(entry, dict) or set(entry) != entry_keys:
                raise BundleValidationError()
            size, sha = entry["size"], entry["sha256"]
            limit = MAX_DICTIONARY_BYTES if role == "dict" else MAX_MODEL_BYTES
            if type(size) is not int or not 0 < size <= limit:
                raise BundleValidationError()
            if not isinstance(sha, str) or re.fullmatch(r"[0-9a-f]{64}", sha) is None:
                raise BundleValidationError()
            model_type = entry.get("model_type")
            if role != "dict" and model_type not in ("mobile", "server"):
                raise BundleValidationError()
            path = _bundle_file(root, entry["path"])
            if path.suffix != (".txt" if role == "dict" else ".onnx"):
                raise BundleValidationError()
            content = _read_bounded(path, limit, cancel_event, size, sha)
            verified[role] = VerifiedFile(path, sha, size, model_type, content)
        if len({file.path for file in verified.values()}) != 3:
            raise BundleValidationError()
        characters = _dictionary_characters(verified["dict"].content)
        if not characters or any(not char or "\x00" in char for char in characters):
            raise BundleValidationError()
        return ValidatedBundle(root, verified["det"], verified["rec"], verified["dict"])
    except _Cancelled:
        raise
    except (OSError, TypeError, ValueError, RecursionError):
        raise BundleValidationError() from None


def _dictionary_characters(content: bytes) -> list[str]:
    # Match RapidOCR CTCLabelDecode.read_character_file, not str.splitlines()
    # (which would also split Unicode characters that are valid dictionary keys).
    return [line.decode("utf-8").strip("\n").strip("\r\n") for line in content.split(b"\n")[:-1 if content.endswith(b"\n") else None]]


def _prepare_image(image) -> QImage:
    if not isinstance(image, QImage) or image.isNull():
        raise ValueError()
    width, height = image.width(), image.height()
    if not (0 < width <= MAX_IMAGE_SIDE and 0 < height <= MAX_IMAGE_SIDE) or width * height > MAX_IMAGE_PIXELS:
        raise ValueError()
    # Deep copy and flatten alpha against white, never the desktop/background.
    prepared = QImage(width, height, QImage.Format.Format_RGB888)
    prepared.fill(QColor("white"))
    source = QImage(image)
    source.setDevicePixelRatio(1.0)
    painter = QPainter(prepared)
    try:
        painter.drawImage(0, 0, source)
    finally:
        painter.end()
    prepared.setDevicePixelRatio(1.0)
    return prepared


def valid_insertion_text(text) -> bool:
    return (isinstance(text, str) and bool(text.strip()) and len(text) <= MAX_TEXT_CHARS
            and not any(ord(char) < 32 and char not in "\n\r\t" for char in text))


def _parse_output(raw) -> OCRResult:
    # RapidOCR 3.10 returns an object with txts/scores, NOT the old tuple API.
    if not hasattr(raw, "txts") or not hasattr(raw, "scores"):
        raise ValueError()
    texts, scores = raw.txts, raw.scores
    if texts is None and scores is None:
        return OCRResult(OCRCode.NO_TEXT)
    if texts is None or scores is None or isinstance(texts, (str, bytes)):
        raise ValueError()
    if len(texts) != len(scores) or len(texts) > MAX_RESULT_LINES:
        raise ValueError()
    lines, total = [], 0
    for text, score in zip(texts, scores):
        if not isinstance(text, str) or isinstance(score, (bool, str, bytes)):
            raise ValueError()
        confidence = float(score)
        if not math.isfinite(confidence) or not 0 <= confidence <= 1:
            raise ValueError()
        if not text.strip():
            continue
        if not valid_insertion_text(text):
            raise ValueError()
        total += len(text) + (1 if lines else 0)
        if total > MAX_TEXT_CHARS:
            raise ValueError()
        lines.append(OCRLine(text, confidence))
    if not lines:
        return OCRResult(OCRCode.NO_TEXT)
    return OCRResult(OCRCode.OK, "\n".join(line.text for line in lines),
                     sum(line.confidence for line in lines) / len(lines), tuple(lines))


def _ink_coverage_probe(image):
    # A small grayscale mask keeps quality checks independent of canvas size.
    probe = image.scaled(256, 256, Qt.AspectRatioMode.KeepAspectRatio,
                         Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_Grayscale8)
    pixels = probe.constBits().asstring(probe.sizeInBytes())
    stride = probe.bytesPerLine()
    indices = [y * stride + x for y in range(probe.height()) for x in range(probe.width())
               if pixels[y * stride + x] < 192]
    return probe, indices


def _recognized_ink_coverage(raw, image, probe, indices):
    # Custom text-only backends have no detector geometry to assess.
    if not hasattr(raw, "boxes"):
        return 1.0
    if raw.boxes is None:
        return 0.0
    if len(raw.boxes) != len(raw.txts):
        raise ValueError()
    mask = QImage(probe.size(), QImage.Format.Format_Grayscale8)
    mask.fill(0)
    painter = QPainter(mask)
    try:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("white"))
        painter.scale(probe.width() / image.width(), probe.height() / image.height())
        for box, text in zip(raw.boxes, raw.txts):
            if not text.strip():
                continue
            if len(box) != 4 or any(len(point) != 2 for point in box):
                raise ValueError()
            points = [QPointF(float(x), float(y)) for x, y in box]
            if not all(math.isfinite(point.x()) and math.isfinite(point.y()) for point in points):
                raise ValueError()
            painter.drawPolygon(QPolygonF(points))
    finally:
        painter.end()
    pixels = mask.constBits().asstring(mask.sizeInBytes())
    return sum(pixels[index] > 0 for index in indices) / len(indices)


def _recognize_scaled_ink(image, infer, cancel_event):
    # Large board letters can disappear or split into stroke fragments in the
    # detector even though the v5 recognizer can read them. Retry smaller views
    # only when confidence/ink coverage is insufficient; retain one whole result.
    probe, indices = _ink_coverage_probe(image)
    best, best_quality = OCRResult(OCRCode.NO_TEXT), -1.0
    for side in (None, *DETECTION_RETRY_SIDES):
        _check_cancel(cancel_event)
        if side is not None and max(image.width(), image.height()) <= side:
            continue
        candidate = image if side is None else image.scaled(
            side, side, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        raw = infer(candidate)
        _check_cancel(cancel_event)
        result = _parse_output(raw)
        if not indices:
            return result  # No usable dark-ink probe; do not force a fallback.
        if not result.ok:
            continue
        coverage = _recognized_ink_coverage(raw, candidate, probe, indices)
        result = replace(result, ink_coverage=coverage)
        quality = coverage * result.confidence
        if quality > best_quality:
            best, best_quality = result, quality
        if coverage >= .9 and not result.low_confidence:
            return result
    return best


def _rapidocr_backend(bundle: ValidatedBundle, cancel_event) -> Callable:
    status = probe_runtime()
    if not status.available:
        raise _Unavailable(status.code)
    try:
        import numpy as np
        import onnxruntime as ort
        from omegaconf import flag_override
        from rapidocr import EngineType, LangDet, LangRec, ModelType, OCRVersion, RapidOCR
        from rapidocr.ch_ppocr_rec import TextRecognizer
    except (ImportError, OSError):
        raise _Unavailable(OCRCode.DEPENDENCY_MISSING) from None

    _check_cancel(cancel_event)
    if "CPUExecutionProvider" not in ort.get_available_providers():
        raise _Unavailable(OCRCode.UNSUPPORTED_RUNTIME)
    threads = min(2, max(1, os.cpu_count() or 1))

    def session(model):
        _check_cancel(cancel_event)
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        options.log_severity_level = 4
        options.enable_cpu_mem_arena = False
        # Bytes, not paths: external-data ONNX bundles are intentionally unsupported.
        result = ort.InferenceSession(model.content, sess_options=options, providers=["CPUExecutionProvider"])
        result.disable_fallback()
        if result.get_providers() != ["CPUExecutionProvider"]:
            raise _Unavailable(OCRCode.UNSUPPORTED_RUNTIME)
        return result

    det_session, rec_session = session(bundle.det), session(bundle.rec)
    characters = _dictionary_characters(bundle.dictionary.content)
    dictionary_path = str(bundle.dictionary.path)

    class LocalTextRecognizer(TextRecognizer):
        def get_character_dict(self, cfg):
            # 3.10.0 otherwise prefers embedded keys or may download a fallback dict.
            # Use precisely the hashed local dictionary, with no second file read.
            return list(characters), dictionary_path

    class LocalRapidOCR(RapidOCR):
        def _load_rec_model(self):
            if self.text_rec is None:
                with self._rec_model_lock:
                    if self.text_rec is None:
                        self.cfg.Rec.engine_cfg = self.cfg.EngineConfig[self.cfg.Rec.engine_type.value]
                        self.cfg.Rec.font_path = self.cfg.Global.font_path
                        self.cfg.Rec.model_root_dir = self.cfg.Global.model_root_dir
                        self.text_rec = LocalTextRecognizer(self.cfg.Rec)
            return self.text_rec

    params = {
        "Global.use_det": True, "Global.use_rec": True, "Global.use_cls": False,
        "Global.text_score": 0.0,  # Show uncertain results for human review; don't silently drop them.
        "Global.return_word_box": False, "Global.return_single_char_box": False,
        "Global.log_level": "critical", "Global.model_root_dir": str(bundle.root),
        "Global.max_side_len": MAX_IMAGE_SIDE,
        "Global.use_preprocess_img": False,  # Preserve the already normalized ink selection.
        # v3.10 defaults are for v6 (mean/std=0.5); v5 uses ImageNet normalization.
        "Det.limit_type": "max", "Det.limit_side_len": 960,
        "Det.mean": [0.485, 0.456, 0.406], "Det.std": [0.229, 0.224, 0.225],
        "Det.engine_type": EngineType.ONNXRUNTIME, "Rec.engine_type": EngineType.ONNXRUNTIME,
        "Det.lang_type": LangDet.CH, "Rec.lang_type": LangRec.CH,
        "Det.ocr_version": OCRVersion.PPOCRV5, "Rec.ocr_version": OCRVersion.PPOCRV5,
        "Det.model_type": ModelType(bundle.det.model_type), "Rec.model_type": ModelType(bundle.rec.model_type),
        "Det.model_path": str(bundle.det.path), "Rec.model_path": str(bundle.rec.path),
        "Rec.rec_keys_path": str(bundle.dictionary.path), "Rec.rec_batch_num": 2,
        "Det.max_candidates": MAX_RESULT_LINES,
        "EngineConfig.onnxruntime.intra_op_num_threads": threads,
        "EngineConfig.onnxruntime.inter_op_num_threads": 1,
        "EngineConfig.onnxruntime.use_cuda": False, "EngineConfig.onnxruntime.use_dml": False,
        "EngineConfig.onnxruntime.use_cann": False, "EngineConfig.onnxruntime.use_coreml": False,
    }
    engine = LocalRapidOCR(params=params)
    # update_batch() rejects arbitrary Python objects by default in OmegaConf.
    # Use its public flag context to inject 3.10.0's supported custom sessions.
    with flag_override(engine.cfg, "allow_objects", True):
        engine.cfg.Det.session = det_session
        engine.cfg.Rec.session = rec_session
    _check_cancel(cancel_event)

    def infer(image: QImage):
        pointer = image.constBits()
        pointer.setsize(image.sizeInBytes())
        rows = np.frombuffer(pointer, dtype=np.uint8).reshape(image.height(), image.bytesPerLine())
        rgb = rows[:, :image.width() * 3].reshape(image.height(), image.width(), 3)
        bgr = np.ascontiguousarray(rgb[:, :, ::-1])
        # Never vis(), to_json(), to_markdown(), font_path or an image path/URL.
        return engine(bgr, use_det=True, use_rec=True, use_cls=False,
                      return_word_box=False, return_single_char_box=False)
    return infer


class HandwritingOCRService:
    """Serialized CPU inference; retains only one engine, never inputs/results.

    backend_factory is a test seam, not a configured fallback. Normal callers
    leave it unset. Cancellation is cooperative: a native session.run cannot be
    interrupted, but its cancelled/obsolete result is never returned as text.
    """
    def __init__(self, *, backend_factory=None):
        self._factory = backend_factory or _rapidocr_backend
        self._lock = threading.Lock()
        self._backend = None
        self._fingerprint = None

    def recognize(self, image, bundle_dir, cancel_event=None) -> OCRResult:
        acquired = False
        try:
            _check_cancel(cancel_event)
            try:
                prepared = _prepare_image(image)
            except (TypeError, ValueError):
                return OCRResult(OCRCode.INVALID_IMAGE)
            while not acquired:
                _check_cancel(cancel_event)
                acquired = self._lock.acquire(timeout=0.05)
            bundle = validate_bundle(bundle_dir, cancel_event)
            _check_cancel(cancel_event)
            if self._backend is None or self._fingerprint != bundle.fingerprint:
                self._backend = None
                self._fingerprint = None
                backend = self._factory(bundle, cancel_event)
                _check_cancel(cancel_event)
                self._backend, self._fingerprint = backend, bundle.fingerprint
            result = _recognize_scaled_ink(prepared, self._backend, cancel_event)
            _check_cancel(cancel_event)
            return result
        except _Cancelled:
            return OCRResult(OCRCode.CANCELLED)
        except BundleValidationError:
            return OCRResult(OCRCode.INVALID_BUNDLE)
        except _Unavailable as error:
            return OCRResult(error.code)
        except Exception:
            # Backend exceptions can contain image/text/path data: never log/echo.
            return OCRResult(OCRCode.INFERENCE_FAILED)
        finally:
            if acquired:
                self._lock.release()


_default_service = HandwritingOCRService()


def recognize(image, bundle_dir, cancel_event=None) -> OCRResult:
    """Infer only the caller's selected-ink QImage; always return a safe result."""
    return _default_service.recognize(image, bundle_dir, cancel_event)
