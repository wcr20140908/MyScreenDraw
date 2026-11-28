# SPDX-License-Identifier: GPL-3.0-or-later
"""Non-invasive PPT identities and atomic, SlideID-keyed ink sidecars.

Storage is always supplied by the host. No Office object, document modification,
process scan, default data directory, or UI is created by this module.
"""
from __future__ import annotations

import copy
import hashlib
import json
import ntpath
import os
import re
import tempfile
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path

from persistence import atomic_write_json

_ID = re.compile(r"[a-f0-9]{32}\Z")
_SHA = re.compile(r"[a-f0-9]{64}\Z")
MAX_PAGE_BYTES = 32 * 1024 * 1024
MAX_INDEX_BYTES = 4 * 1024 * 1024


class DocumentDataError(ValueError):
    """Fixed error codes only; callers must not expose source paths."""


class DocumentIdentityConflict(ValueError):
    pass


def _document_id(value):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError("invalid_document_id")
    return value


def slide_id(value):
    if type(value) is not int or not 0 < value <= 0xFFFFFFFF:
        raise ValueError("invalid_slide_id")
    return value


def _viewport(value):
    if (not isinstance(value, (tuple, list)) or len(value) != 2
            or any(type(v) is not int or not 0 < v <= 100000 for v in value)):
        raise ValueError("invalid_ink_viewport")
    return tuple(value)


def _inside(root, target):
    resolved = target.resolve()
    if not resolved.is_relative_to(root):
        raise DocumentDataError("storage_path_escaped")
    return resolved


def _read_json(target, maximum):
    if target.stat().st_size > maximum:
        raise DocumentDataError("document_data_too_large")
    try:
        with target.open("r", encoding="utf-8") as handle:
            return json.load(handle, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, UnicodeError):
        raise DocumentDataError("document_data_invalid") from None


@dataclass(frozen=True)
class SourceIdentity:
    path: str
    sha256: str

    def __post_init__(self):
        raw = os.fspath(self.path)
        if not raw or "\0" in raw or not (ntpath.isabs(raw) or os.path.isabs(raw)):
            raise ValueError("absolute_source_path_required")
        canonical = (ntpath.normcase(ntpath.normpath(raw)) if ntpath.splitdrive(raw)[0]
                     else os.path.normcase(os.path.realpath(raw)))
        digest = self.sha256.lower() if isinstance(self.sha256, str) else ""
        if not _SHA.fullmatch(digest):
            raise ValueError("source_sha256_required")
        object.__setattr__(self, "path", canonical)
        object.__setattr__(self, "sha256", digest)

    @property
    def key(self):
        value = json.dumps([self.path, self.sha256], ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(value).hexdigest()

    @classmethod
    def from_file(cls, path, *, maximum=512 * 1024 * 1024):
        target = Path(path).resolve(strict=True)
        if not target.is_file() or target.stat().st_size > maximum:
            raise DocumentDataError("source_file_unavailable")
        digest = hashlib.sha256()
        with target.open("rb") as handle:
            total = 0
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                total += len(block)
                if total > maximum:
                    raise DocumentDataError("source_file_too_large")
                digest.update(block)
        return cls(str(target), digest.hexdigest())


@dataclass(frozen=True)
class DocumentIdentity:
    document_id: str
    source: SourceIdentity | None = None

    def __post_init__(self):
        _document_id(self.document_id)
        if self.source is not None and not isinstance(self.source, SourceIdentity):
            raise ValueError("typed_source_identity_required")

    @property
    def persistent(self):
        return self.source is not None


class DocumentRegistry:
    """Saved copies/replacements never collide; unsaved identities are per-open.

    Same live object + same path may add a newly saved content fingerprint.
    First save retains the unsaved identity. Save As of a saved document forks.
    Offline edits with a new fingerprint fail closed into a new identity.
    """
    def __init__(self, root):
        self.root = Path(root).resolve()
        self._index = _inside(self.root, self.root / "identities.json")
        self._live = {}
        self._aliases = {}
        if self._index.exists():
            value = _read_json(self._index, MAX_INDEX_BYTES)
            if (not isinstance(value, dict) or value.get("version") != 1
                    or not isinstance(value.get("aliases"), dict)
                    or len(value["aliases"]) > 10000):
                raise DocumentDataError("identity_index_invalid")
            for key, identity in value["aliases"].items():
                if not isinstance(key, str) or not _SHA.fullmatch(key):
                    raise DocumentDataError("identity_index_invalid")
                try:
                    _document_id(identity)
                except ValueError:
                    raise DocumentDataError("identity_index_invalid") from None
            self._aliases = dict(value["aliases"])

    def _bind(self, key, identity):
        aliases = dict(self._aliases, **{key: identity})
        if len(aliases) > 10000:
            raise DocumentDataError("identity_index_full")
        atomic_write_json(str(self._index), {"version": 1, "aliases": aliases})
        self._aliases = aliases

    def get(self, instance_key):
        return self._live[instance_key]

    def opened(self, instance_key, source=None, *, prepare_fork=None):
        if not isinstance(instance_key, str) or not instance_key or len(instance_key) > 256:
            raise ValueError("invalid_presentation_instance")
        if source is not None and not isinstance(source, SourceIdentity):
            raise ValueError("typed_source_identity_required")
        if instance_key in self._live:
            return (self.update_source(instance_key, source, prepare_fork=prepare_fork)
                    if source is not None else self.get(instance_key))
        identity = self._aliases.get(source.key) if source is not None else None
        identity = identity or uuid.uuid4().hex
        if source is not None and source.key not in self._aliases:
            self._bind(source.key, identity)
        result = DocumentIdentity(identity, source)
        self._live[instance_key] = result
        return result

    def update_source(self, instance_key, source, *, prepare_fork=None):
        old = self.get(instance_key)
        if source == old.source:
            return old
        if not isinstance(source, SourceIdentity):
            raise ValueError("typed_source_identity_required")
        occupied = self._aliases.get(source.key)
        if occupied is not None and occupied != old.document_id:
            raise DocumentIdentityConflict("source_identity_already_bound")
        fork = old.persistent and old.source.path != source.path
        identity = uuid.uuid4().hex if fork else old.document_id
        if occupied is not None and fork:
            raise DocumentIdentityConflict("saved_copy_requires_separate_identity")
        # Publish the alias only after all ink is safely copied. If the index
        # write then fails, the complete unreferenced copy is harmless; the
        # live binding and existing source aliases retain their old values.
        if fork and prepare_fork is not None:
            prepare_fork(old.document_id, identity)
        self._bind(source.key, identity)
        result = DocumentIdentity(identity, source)
        self._live[instance_key] = result
        return result

    def closed(self, instance_key):
        self._live.pop(instance_key, None)


@dataclass(frozen=True)
class InkRecord:
    slide_id: int
    page: dict
    viewport: tuple[int, int]


class InkStore:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self._lock = threading.RLock()

    def _directory(self, document):
        return _inside(self.root, self.root / _document_id(document))

    def _file(self, document, slide):
        return _inside(self.root, self._directory(document) / f"{slide_id(slide)}.json")

    @staticmethod
    def _page(value):
        if not isinstance(value, dict) or any(not isinstance(value.get(key), list)
                for key in ("segments", "texts", "shapes", "images")):
            raise ValueError("serialized_ink_page_required")
        # The host's existing serializer owns drawing geometry; we store its
        # pure JSON exactly, rather than introducing a second ink renderer.
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
        if len(encoded) > MAX_PAGE_BYTES:
            raise DocumentDataError("ink_page_too_large")
        # JSON decoding makes a detached snapshot in bulk, avoiding a Python
        # deepcopy traversal of every coordinate in a large ink page.
        return json.loads(encoded)

    def _record(self, document, slide, page, viewport):
        record = {"version": 1, "document_id": document, "slide_id": slide,
                  "viewport": list(_viewport(viewport)), "page": self._page(page)}
        if len(json.dumps(record, ensure_ascii=False).encode("utf-8")) > MAX_PAGE_BYTES:
            raise DocumentDataError("ink_page_too_large")
        return record

    def save(self, document, slide, page, viewport):
        target = self._file(document, slide)
        record = self._record(document, slide, page, viewport)
        with self._lock:
            # Match the validated byte size; indentation can otherwise make
            # an accepted page too large for this store to read back.
            atomic_write_json(str(target), record, indent=None)

    def load(self, document, slide, *, viewport=(1920, 1080)):
        target = self._file(document, slide)
        with self._lock:
            if not target.exists():
                page = {key: [] for key in ("segments", "texts", "shapes", "images")}
                page["page_id"] = uuid.uuid5(uuid.NAMESPACE_OID, f"{document}:{slide}").hex
                return InkRecord(slide, page, _viewport(viewport))
            record = _read_json(target, MAX_PAGE_BYTES)
            if (not isinstance(record, dict) or record.get("version") != 1
                    or record.get("document_id") != document
                    or type(record.get("slide_id")) is not int or record["slide_id"] != slide):
                raise DocumentDataError("ink_identity_mismatch")
            try:
                return InkRecord(slide, self._page(record["page"]), _viewport(record["viewport"]))
            except (KeyError, TypeError, ValueError):
                raise DocumentDataError("ink_page_invalid") from None

    def clone_document(self, source, destination):
        source_dir, destination_dir = self._directory(source), self._directory(destination)
        with self._lock:
            if source_dir == destination_dir or (destination_dir.exists() and any(destination_dir.iterdir())):
                raise FileExistsError("ink_destination_exists")
            records = []
            for target in sorted(source_dir.glob("*.json")):
                try:
                    slide = slide_id(int(target.stem))
                except ValueError:
                    raise DocumentDataError("invalid_ink_filename") from None
                records.append(self.load(source, slide))
            self.root.mkdir(parents=True, exist_ok=True)
            # Staging and destination share a filesystem. Only the completed
            # directory becomes visible; a failed write can never publish half
            # a presentation or prevent a later retry of the same destination.
            with tempfile.TemporaryDirectory(prefix=".clone-", dir=self.root,
                                             ignore_cleanup_errors=True) as temporary:
                staging = _inside(self.root, Path(temporary))
                for record in records:
                    atomic_write_json(str(staging / f"{record.slide_id}.json"),
                        self._record(destination, record.slide_id, record.page, record.viewport), indent=None)
                if destination_dir.exists():
                    destination_dir.rmdir()  # Only an empty destination may be replaced.
                staging.rename(destination_dir)
