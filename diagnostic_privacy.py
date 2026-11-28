# SPDX-License-Identifier: GPL-3.0-or-later
"""Diagnostics contain categories/counts, never arbitrary user text or file paths."""
import json
import logging
import math
import re
import time
from pathlib import Path
from persistence import atomic_write_json

ERROR_TYPES = frozenset({"PermissionError", "FileNotFoundError", "OSError", "ValueError", "RuntimeError", "TimeoutError", "JSONDecodeError", "UnicodeDecodeError", "RecursionError", "TypeError", "Exception"})
PRIVATE_KEYS = frozenset({"name", "names", "selected_name", "roster", "path", "paths", "file", "filename", "basename", "title", "text", "error", "message", "object_id", "screen", "version"})
TEXT_VALUES = frozenset({"github", "gitcode", "stable", "preview", "success", "failed", "cancelled", "enabled", "disabled", "PEN", "MARKER", "LASER", "ERASER", "SELECT", "TEXT", "SHAPE", "WHITE", "BLACK", "UP", "DOWN", "light", "dark", "classic", "icon", "portrait", "landscape", "CIRCLE", "STROKE", "zh", "zh_CN", "en", "fr", "es", "de", "ru", "ko", "ja", "pen", "fountain", "brush", "calligraphy", "pencil", "crayon", "chalk", "neon", "dashed", "rainbow", "arrow", *ERROR_TYPES})
DIAGNOSTIC_NAMES = ("events.jsonl", "events.jsonl.1", "events.jsonl.2", "app.log", "app.log.1", "app.log.2")


def error_metadata(exc):
    name = type(exc).__name__
    code = getattr(exc, "errno", None)
    return {"error_type": name if name in ERROR_TYPES else "Exception", "errno": code if isinstance(code, int) and not isinstance(code, bool) else None}


def _safe_number(value):
    return (isinstance(value, (int, float)) and -2**63 <= value <= 2**63-1
            and math.isfinite(value))


_LAST_PRUNED = {}


def maybe_prune_diagnostics(root):
    key = str(Path(root).resolve())
    now = time.monotonic()
    if now - _LAST_PRUNED.get(key, -3600) >= 3600:
        prune_diagnostics(root)
        _LAST_PRUNED[key] = now


def sanitize_payload(payload, _depth=0):
    if _depth > 8 or not isinstance(payload, dict):
        return {}
    result = {}
    for key, value in list(payload.items())[:128]:
        if not isinstance(key, str) or key.casefold() in PRIVATE_KEYS or not re.fullmatch(r"[a-z_]{1,48}", key):
            continue
        if value is None or isinstance(value, bool):
            result[key] = value
        elif _safe_number(value):
            result[key] = value
        elif isinstance(value, str):
            if value in TEXT_VALUES or (key in ("color", "marker_color", "pen_color", "laser_color") and re.fullmatch(r"#[0-9a-fA-F]{6,8}", value)):
                result[key] = value
        elif isinstance(value, dict):
            result[key] = sanitize_payload(value, _depth+1)
        elif isinstance(value, (tuple, list)):
            result[key] = [v for v in value[:128] if _safe_number(v)]
    return result


class PrivacyFormatter(logging.Formatter):
    """Free-form messages and traceback source lines may contain names and paths."""
    def format(self, record):
        function = record.funcName if re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]{0,80}", record.funcName or "") else "callback"
        text = f"{self.formatTime(record, '%H:%M:%S')} [{record.levelname}] {function}:{record.lineno}"
        if record.exc_info:
            text += " " + error_metadata(record.exc_info[1])["error_type"]
        return text


def _owned_file(root, name):
    root = Path(root).resolve()
    path = root / name
    if path.is_symlink() or path.resolve().parent != root:
        raise ValueError("Unsafe diagnostic file")
    return path


def clear_diagnostics(root):
    # Validate all targets before touching any, never enumerate user data for deletion.
    paths = [_owned_file(root, name) for name in DIAGNOSTIC_NAMES]
    for path in paths:
        if path.name in ("events.jsonl", "app.log"):
            if path.exists():
                with path.open("wb"):
                    pass
        else:
            path.unlink(missing_ok=True)


def prune_diagnostics(root, *, now=None, days=30):
    cutoff = (time.time() if now is None else now) - days*86400
    for name in DIAGNOSTIC_NAMES:
        path = _owned_file(root, name)
        if path.exists() and path.stat().st_mtime < cutoff:
            if name in ("events.jsonl", "app.log"):
                with path.open("wb"):
                    pass
            else:
                path.unlink()


def export_support(root, destination, app_version):
    events = []
    destination = Path(destination)
    if destination.resolve() in [_owned_file(root, name).resolve() for name in DIAGNOSTIC_NAMES]:
        raise ValueError("Support export cannot replace diagnostics")
    for name in ("events.jsonl.2", "events.jsonl.1", "events.jsonl"):
        path = _owned_file(root, name)
        if not path.exists():
            continue
        with path.open("rb") as stream:
            # Bounded input, including old logs which may contain private payloads.
            for raw in stream.read(1024*1024).splitlines()[-500:]:
                try:
                    event = json.loads(raw)
                    key = event.get("event", "")
                    if isinstance(key, str) and re.fullmatch(r"[a-z_]{1,64}", key):
                        events.append({"event": key, "payload": sanitize_payload(event.get("payload"))})
                except (ValueError, UnicodeError, AttributeError, RecursionError):
                    continue
    atomic_write_json(str(destination), {"schema": 1, "app_version": app_version, "events": events[-500:]})
