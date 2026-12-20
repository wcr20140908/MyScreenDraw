# SPDX-FileCopyrightText: MyScreenDraw contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Project persistence helpers shared by autosave and user project files."""
from __future__ import annotations

import base64
import binascii
import gzip
import json
import math
import os
import re
import tempfile
from datetime import datetime
from typing import Any
from uuid import UUID

SCHEMA_VERSION = 1
PROJECT_KIND = "myscreendraw-project"
AUTOSAVE_KIND = "myscreendraw-autosave"
MAX_PROJECT_BYTES = 64 * 1024 * 1024
MAX_PAGES = 1000
MAX_SEGMENTS_PER_PAGE = 100000
MAX_TEXTS_PER_PAGE = 10000
MAX_SHAPES_PER_PAGE = 10000
MAX_POLY_POINTS = 10000
MAX_TOTAL_POLY_POINTS = 200000
MAX_IMAGES_PER_PAGE = 500
MAX_IMAGE_DATA_BYTES = 8 * 1024 * 1024
MAX_ABS_COORD = 1_000_000.0
MAX_ID_LENGTH = 128
_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")

POLY_POINT_COUNTS = {
    "LINE": 2,
    "DASHED_LINE": 2,
    "TRIANGLE": 3,
    "RECT": 4,
    "PARALLELOGRAM": 4,
    "TRAPEZOID": 4,
    "DIAMOND": 4,
}
RECT_TYPES = {"CUBE", "CUBOID", "CYLINDER", "CONE"}


class ProjectValidationError(ValueError):
    """Keep diagnostics independent of the language selected by the UI."""
    def __init__(self, reason, key="project_invalid_format", **values):
        super().__init__(reason)
        self.key = key
        self.values = values


def _size_error(reason, maximum):
    for unit, scale in (("MiB", 1024**2), ("KiB", 1024)):
        if maximum >= scale and maximum % scale == 0:
            return ProjectValidationError(reason, "project_size_limit", limit=f"{maximum // scale} {unit}")
    return ProjectValidationError(reason, "project_size_limit", limit=f"{maximum} B")


def ensure_file_size(path: str, maximum: int = MAX_PROJECT_BYTES) -> None:
    """Reject an oversized project before json.load allocates it in memory."""
    try:
        size = os.path.getsize(path)
    except OSError:
        raise
    if size > maximum:
        raise _size_error(f"项目文件过大（上限 {maximum // (1024 * 1024)} MiB）", maximum)


def atomic_write_json(path: str, data: Any, *, indent: int = 2) -> None:
    """Write JSON durably, replacing the destination only after success."""
    directory = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(directory, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="." + os.path.basename(path) + ".", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=indent, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def atomic_write_json_gz(path: str, data: Any, *, compresslevel: int = 6) -> None:
    """Same durability as atomic_write_json, but gzip-compressed.

    Autosave payloads are extremely repetitive -- one object per line segment, each
    carrying its own pen description and a 36-char UUID -- so gzip shrinks them by
    an order of magnitude. No indent: pretty-printing only adds bytes that then
    have to be compressed away again.

    mtime=0 keeps the gzip header byte-identical for identical content, so callers
    can compare files without the embedded timestamp making every write look new.
    """
    directory = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(directory, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="." + os.path.basename(path) + ".", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "wb") as raw:
            with gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=compresslevel, mtime=0) as gz:
                payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
                gz.write(payload.encode("utf-8"))
            raw.flush()
            os.fsync(raw.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


# The normalized payload is already bounded to MAX_PROJECT_BYTES by contract.
# Let the C JSON encoder produce one compact UTF-8 buffer: it avoids nearly a
# million Python generator/write calls on dense handwriting projects. The cap
# still applies before the bytes reach the destination file.
def _write_bounded_json(stream: Any, encoder: json.JSONEncoder, data: dict) -> None:
    encoded = encoder.encode(data).encode("utf-8")
    if len(encoded) > MAX_PROJECT_BYTES:
        raise _size_error("Project JSON exceeds reader's uncompressed size limit", MAX_PROJECT_BYTES)
    stream.write(encoded)

def _atomic_write_project_payload(path: str, data: Any, *, kind: str, compressed: bool,
                                  validated: bool = False) -> None:
    """Write a validated payload atomically to a same-directory temp file.

    Public callers always validate. The application save path can set
    ``validated`` because it just built the payload from its own typed runtime
    objects; autosave deliberately validates again in its worker.
    """
    if validated:
        if (not isinstance(data, dict) or not isinstance(data.get("pages"), list)
                or not 1 <= len(data["pages"]) <= MAX_PAGES):
            raise ProjectValidationError("Invalid generated project page count", "project_invalid_pages", limit=MAX_PAGES)
        page_ids = set()
        image_page_seen = False
        for page_number, page in enumerate(data["pages"], 1):
            if not isinstance(page, dict):
                raise ProjectValidationError("Invalid generated page", "project_invalid_page", page=page_number)
            page_id = page.get("page_id")
            if page_id is not None and (not isinstance(page_id, str) or page_id in page_ids):
                raise ProjectValidationError("Invalid or duplicate generated page ID", "project_invalid_page", page=page_number)
            if page_id is not None:
                page_ids.add(page_id)
            if page.get("image_annotation") is True:
                if image_page_seen:
                    raise ProjectValidationError("Duplicate generated image page", "project_invalid_page", page=page_number)
                image_page_seen = True
            objects_by_key = {}
            for key, maximum in (("segments", MAX_SEGMENTS_PER_PAGE), ("texts", MAX_TEXTS_PER_PAGE),
                                 ("shapes", MAX_SHAPES_PER_PAGE), ("images", MAX_IMAGES_PER_PAGE)):
                objects = page.get(key, [])
                if not isinstance(objects, list) or len(objects) > maximum:
                    raise ProjectValidationError("Generated page exceeds object limit", "project_invalid_page", page=page_number)
                objects_by_key[key] = objects
            if any(not isinstance(item, dict) or not isinstance(item.get("text", ""), str)
                   or len(item.get("text", "")) > 100000 for item in objects_by_key["texts"]):
                raise ProjectValidationError("Generated text exceeds size limit", "project_invalid_page", page=page_number)
            total_poly_points = 0
            for shape in objects_by_key["shapes"]:
                if shape.get("kind") == "poly":
                    points = shape.get("points")
                    if not isinstance(points, list) or len(points) > MAX_POLY_POINTS:
                        raise ProjectValidationError("Generated shape exceeds point limit", "project_invalid_page", page=page_number)
                    total_poly_points += len(points)
            if total_poly_points > MAX_TOTAL_POLY_POINTS:
                raise ProjectValidationError("Generated page exceeds point limit", "project_invalid_page", page=page_number)
            for image in objects_by_key["images"]:
                encoded = image.get("data") if isinstance(image, dict) else None
                if not isinstance(encoded, str) or not encoded or len(encoded) > MAX_IMAGE_DATA_BYTES:
                    raise ProjectValidationError("Generated image exceeds size limit", "project_invalid_page", page=page_number)
        normalized = dict(data)
    else:
        normalized = normalize_project_data(data, kind=kind)
    # _revision is a runtime thumbnail cache, not persisted page state.
    normalized["pages"] = [{k: v for k, v in page.items() if k != "_revision"}
                           for page in normalized["pages"]]
    # Whitespace is not part of the project format. Compact JSON enables the
    # native encoder on the bounded fast path and reduces bytes read/written.
    encoder = json.JSONEncoder(ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    directory = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(directory, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="." + os.path.basename(path) + ".", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "wb") as raw:
            if compressed:
                with gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=6, mtime=0) as stream:
                    _write_bounded_json(stream, encoder, normalized)
            else:
                _write_bounded_json(raw, encoder, normalized)
            if raw.tell() > MAX_PROJECT_BYTES:
                raise _size_error("Project file exceeds reader's on-disk size limit", MAX_PROJECT_BYTES)
            raw.flush()
            os.fsync(raw.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def atomic_write_project(path: str, data: Any) -> None:
    """Validate and atomically write a reader-compatible plain .msd project."""
    _atomic_write_project_payload(path, data, kind=PROJECT_KIND, compressed=False)


def atomic_write_generated_project(path: str, data: Any) -> None:
    """Fast writer for pages freshly encoded from the application's runtime model.

    The runtime serializers own the field/value invariants; this path still
    enforces page/object/image and file-size limits and atomic replacement.
    External/imported data must use ``atomic_write_project`` and its full
    structural, geometry, duplicate-ID and image-decode validation.
    """
    if not isinstance(data, dict) or data.get("kind") != PROJECT_KIND:
        raise ProjectValidationError("Invalid generated project kind")
    _atomic_write_project_payload(path, data, kind=PROJECT_KIND, compressed=False,
                                  validated=True)


def atomic_write_autosave(path: str, data: Any) -> None:
    """Atomically write a validated, bounded gzip autosave (.json.gz)."""
    _atomic_write_project_payload(path, data, kind=AUTOSAVE_KIND, compressed=True)


def read_json_maybe_gz(path: str) -> Any:
    """Load a .json or .json.gz payload. Autosaves written before 5.2.2 are plain."""
    ensure_file_size(path)
    # Files may be renamed or saved with arbitrary extensions. Inspect the
    # stream itself, while retaining both physical and decompressed size limits.
    with open(path, "rb") as raw:
        compressed = raw.read(2) == b"\x1f\x8b"
        raw.seek(0)
        if compressed:
            with gzip.GzipFile(fileobj=raw, mode="rb") as handle:
                payload = handle.read(MAX_PROJECT_BYTES + 1)
        else:
            payload = raw.read(MAX_PROJECT_BYTES + 1)
    if len(payload) > MAX_PROJECT_BYTES:
        raise _size_error("项目解压后大小超出限制", MAX_PROJECT_BYTES)
    return json.loads(payload.decode("utf-8"))


def cleanup_temp_files(directory: str) -> int:
    removed = 0
    try:
        for name in os.listdir(directory):
            if name.endswith(".tmp") and name.startswith("."):
                try:
                    os.remove(os.path.join(directory, name))
                    removed += 1
                except OSError:
                    pass
    except OSError:
        pass
    return removed


def _finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _bounded_number(value: Any, low: float = -MAX_ABS_COORD, high: float = MAX_ABS_COORD) -> bool:
    # All bounds are finite; the inclusive test also rejects NaN and infinities.
    return isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high


def _point(value: Any) -> bool:
    return (isinstance(value, (list, tuple)) and len(value) == 2
            and _bounded_number(value[0]) and _bounded_number(value[1]))


def _color(value: Any) -> bool:
    return isinstance(value, str) and _COLOR_RE.fullmatch(value) is not None


def _valid_id(value: Any) -> bool:
    return value is None or isinstance(value, str) and 0 < len(value) <= MAX_ID_LENGTH


def _object_id(item: dict) -> str | None:
    value = item.get("id")
    return value if isinstance(value, str) else None


def validate_page_data(page: Any) -> tuple[bool, str]:
    if not isinstance(page, dict):
        return False, "页面必须是对象"
    for key in ("segments", "texts", "shapes", "images"):
        if not isinstance(page.get(key, []), list):
            return False, f"{key} 必须是数组"
    segments = page.get("segments", [])
    texts = page.get("texts", [])
    shapes = page.get("shapes", [])
    images = page.get("images", [])
    if (len(segments) > MAX_SEGMENTS_PER_PAGE or len(texts) > MAX_TEXTS_PER_PAGE
            or len(shapes) > MAX_SHAPES_PER_PAGE or len(images) > MAX_IMAGES_PER_PAGE):
        return False, "页面对象数量超出限制"

    # Optional persistent page identity/name. _revision is runtime-only.
    if "page_id" in page:
        page_id = page["page_id"]
        if not isinstance(page_id, str) or len(page_id) != 36:
            return False, "Invalid page ID"
        try:
            if str(UUID(page_id)) != page_id:
                return False, "Invalid page ID"
        except ValueError:
            return False, "Invalid page ID"
    if "name" in page and (not isinstance(page["name"], str) or len(page["name"]) > 256):
        return False, "Invalid page name"

    if 'image_annotation' in page and not isinstance(page['image_annotation'], bool):
        return False, 'Invalid normal image page marker'
    if "view" in page:
        view = page["view"]
        if (not isinstance(view, dict) or set(view) != {"x", "y", "zoom"}
                or not _finite_number(view["x"]) or not _finite_number(view["y"])
                or not _bounded_number(view["zoom"], 0.1, 8.0)):
            return False, "Invalid page view"

    # One stroke legitimately consists of many segments sharing an id. Texts and
    # shapes are individual objects, and ids may not alias another object class.
    stroke_ids: set[str] = set()
    object_ids: set[str] = set()
    for seg in segments:
        if not isinstance(seg, dict) or not _valid_id(seg.get("id")):
            return False, "笔迹 ID 无效"
        if not _point(seg.get("p1")) or not _point(seg.get("p2")):
            return False, "笔迹坐标无效"
        if not _color(seg.get("color", "#000000")) or not _bounded_number(seg.get("width", 1), 0.000001, 200):
            return False, "笔迹样式无效"
        object_id = _object_id(seg)
        if object_id:
            stroke_ids.add(object_id)

    for item in texts:
        if not isinstance(item, dict) or not _valid_id(item.get("id")):
            return False, "文本 ID 无效"
        if not isinstance(item.get("text", ""), str) or len(item.get("text", "")) > 100000:
            return False, "文本无效"
        if not _point(item.get("pos", [0, 0])) or not _color(item.get("color", "#000000")):
            return False, "文本位置或颜色无效"
        for key, low, high in (("width", 0, 200), ("size", 1, 500), ("scale", 0.01, 100), ("rotation", -36000, 36000)):
            default_value = 1 if key == "width" else 24 if key == "size" else 1 if key == "scale" else 0
            if not _bounded_number(item.get(key, default_value), low, high):
                return False, "文本数值无效或超出范围"
        object_id = _object_id(item)
        if object_id:
            if object_id in stroke_ids or object_id in object_ids:
                return False, "对象 ID 冲突"
            object_ids.add(object_id)

    total_poly_points = 0
    for item in shapes:
        if not isinstance(item, dict) or not _valid_id(item.get("id")):
            return False, "图形 ID 无效"
        if not _color(item.get("color", "#000000")):
            return False, "图形样式无效"
        object_id = _object_id(item)
        if object_id:
            if object_id in stroke_ids or object_id in object_ids:
                return False, "对象 ID 冲突"
            object_ids.add(object_id)
        kind = item.get("kind", "rect")
        shape_type = item.get("type", "RECT")
        if kind == "poly":
            points = item.get("points")
            if shape_type not in POLY_POINT_COUNTS or not isinstance(points, list):
                return False, "多边形类型或点无效"
            expected = POLY_POINT_COUNTS[shape_type]
            if len(points) != expected or len(points) > MAX_POLY_POINTS or not all(_point(p) for p in points):
                return False, "多边形点无效"
            closed = item.get("closed", shape_type not in ("LINE", "DASHED_LINE"))
            if not isinstance(closed, bool) or closed == (shape_type in ("LINE", "DASHED_LINE")):
                return False, "多边形闭合状态无效"
            total_poly_points += len(points)
            if total_poly_points > MAX_TOTAL_POLY_POINTS:
                return False, "多边形点总数超出限制"
        elif kind == "angle":
            if shape_type != "ANGLE" or not all(_point(item.get(k)) for k in ("vertex", "p1", "p2")):
                return False, "角的点无效"
        elif kind == "circle":
            if shape_type != "CIRCLE" or not _point(item.get("center")) or not _bounded_number(item.get("radius"), 0.000001, MAX_ABS_COORD):
                return False, "圆参数无效"
        elif kind == "ellipse":
            if (shape_type != "ELLIPSE" or not _point(item.get("center"))
                    or not _bounded_number(item.get("rx"), 0.000001, MAX_ABS_COORD)
                    or not _bounded_number(item.get("ry"), 0.000001, MAX_ABS_COORD)
                    or not _bounded_number(item.get("rotation", 0), -36000, 36000)):
                return False, "椭圆参数无效"
        elif kind == "rect":
            if shape_type not in RECT_TYPES:
                return False, "矩形图形类型无效"
            rect = item.get("rect")
            if not isinstance(rect, list) or len(rect) != 4 or not all(_bounded_number(v) for v in rect):
                return False, "矩形参数无效"
            x, y, width, height = (float(v) for v in rect)
            if width <= 0 or height <= 0 or not _bounded_number(x + width) or not _bounded_number(y + height):
                return False, "矩形参数无效"
            if not _bounded_number(item.get("rotation", 0), -36000, 36000):
                return False, "矩形旋转无效"
        else:
            return False, "未知图形类型"
        if not _bounded_number(item.get("width", 1), 0.000001, 200):
            return False, "图形粗细无效"

    # 图片：pos 为中心、size 为显示尺寸，data 为 base64 PNG（自包含内嵌）
    for item in images:
        if not isinstance(item, dict) or not _valid_id(item.get("id")):
            return False, "图片 ID 无效"
        object_id = _object_id(item)
        if object_id:
            if object_id in stroke_ids or object_id in object_ids:
                return False, "对象 ID 冲突"
            object_ids.add(object_id)
        if not _point(item.get("pos", [0, 0])):
            return False, "图片位置无效"
        size = item.get("size", [1, 1])
        if not (isinstance(size, list) and len(size) == 2
                and all(_bounded_number(value, 1.0, MAX_ABS_COORD) for value in size)):
            return False, "图片尺寸无效"
        if not _bounded_number(item.get("rotation", 0), -36000, 36000):
            return False, "图片旋转无效"
        data = item.get("data")
        if not isinstance(data, str) or not data or len(data) > MAX_IMAGE_DATA_BYTES:
            return False, "图片数据无效"
        try:
            raw = base64.b64decode(data, validate=True)
        except (ValueError, binascii.Error):
            return False, "Invalid image base64"
        # Match deserialize_image's Qt decoder, not merely a PNG magic prefix.
        from PyQt6.QtGui import QImage
        if QImage.fromData(raw).isNull():
            return False, "Image cannot be decoded"

    return True, ""


def normalize_project_data(data: Any, *, kind: str | None = None) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ProjectValidationError("项目顶层必须是对象")
    pages = data.get("pages")
    if pages is None:
        if all(k in data for k in ("segments", "texts", "shapes")):
            pages = [data]
        else:
            raise ProjectValidationError("项目缺少 pages", "project_invalid_pages", limit=MAX_PAGES)
    if not isinstance(pages, list) or not pages or len(pages) > MAX_PAGES:
        raise ProjectValidationError("项目 pages 无效", "project_invalid_pages", limit=MAX_PAGES)
    page_ids: set[str] = set()
    image_page_seen = False
    for page_number, page in enumerate(pages, 1):
        ok, reason = validate_page_data(page)
        if not ok:
            raise ProjectValidationError(reason, "project_invalid_page", page=page_number)
        if page.get('image_annotation') is True:
            if image_page_seen:
                raise ProjectValidationError('Duplicate normal image page', 'project_invalid_page', page=page_number)
            image_page_seen = True
        page_id = page.get("page_id")
        if page_id is not None:
            if page_id in page_ids:
                raise ProjectValidationError("Duplicate page ID", "project_invalid_page", page=page_number)
            page_ids.add(page_id)
    current = data.get("current_page", 0)
    if not isinstance(current, int) or isinstance(current, bool):
        current = 0
    try:
        schema_version = int(data.get("schema_version", 1))
    except (TypeError, ValueError):
        schema_version = SCHEMA_VERSION
    if schema_version < 1 or schema_version > SCHEMA_VERSION:
        raise ProjectValidationError("项目格式版本不受支持", "project_unsupported_version")
    actual_kind = data.get("kind")
    expected_kind = kind
    if expected_kind is not None and actual_kind is not None and actual_kind != expected_kind:
        raise ProjectValidationError("项目类型不匹配")
    if actual_kind is not None and actual_kind not in (PROJECT_KIND, AUTOSAVE_KIND):
        raise ProjectValidationError("项目类型无效")
    return {
        "schema_version": schema_version,
        "kind": actual_kind or expected_kind or PROJECT_KIND,
        "app_version": data.get("app_version", ""),
        "saved_at": data.get("saved_at", ""),
        "timestamp": data.get("timestamp", ""),
        "whiteboard_mode": bool(data.get("whiteboard_mode", True)),
        "board_style": data.get("board_style") if data.get("board_style") in ("WHITE", "BLACK") else "WHITE",
        "current_page": max(0, min(len(pages) - 1, current)),
        "pages": pages,
        "metadata": data.get("metadata") if isinstance(data.get("metadata"), dict) else {},
    }


def make_project_data(*, pages: list[dict], current_page: int, whiteboard_mode: bool, board_style: str, app_version: str, metadata: dict | None = None, kind: str = PROJECT_KIND) -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "kind": kind, "app_version": app_version, "saved_at": datetime.now().isoformat(timespec="seconds"), "whiteboard_mode": bool(whiteboard_mode), "board_style": board_style if board_style in ("WHITE", "BLACK") else "WHITE", "current_page": max(0, min(max(0, len(pages) - 1), int(current_page))), "pages": pages, "metadata": metadata or {}}
