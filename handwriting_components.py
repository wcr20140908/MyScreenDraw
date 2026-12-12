# SPDX-License-Identifier: GPL-3.0-or-later
"""Authenticated optional handwriting payloads; no Python package installation."""
from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import stat
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from update_sources import PUBLIC_KEY, canonical_manifest, download_url

COMPONENT_ID = "handwriting-ppocrv5"
COMPONENT_VERSION = "1.0.0"
HOST_API = 1
RELEASE_TAG = "ocr-v" + COMPONENT_VERSION
ASSET_NAME = "MyScreenDraw-handwriting-v" + COMPONENT_VERSION + "-windows-x64.zip"
DESCRIPTOR_NAME = ASSET_NAME.removesuffix(".zip") + ".json"
MAX_DESCRIPTOR = 512 * 1024
MAX_ARCHIVE = 512 * 1024 * 1024
MAX_UNPACKED = 1024 * 1024 * 1024
MAX_MEMBERS = 10000
_HASH = re.compile(r"[0-9a-f]{64}")
_SLOT = re.compile(r"[0-9a-f]{32}")


class ComponentError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _cancel(event):
    if event is not None and event.is_set():
        raise ComponentError("cancelled")


def _pairs(rows):
    result = {}
    for key, value in rows:
        if key in result:
            raise ComponentError("invalid_descriptor")
        result[key] = value
    return result


def _local(path):
    path = Path(os.path.abspath(path))
    if str(path).startswith(("\\\\", "//")):
        raise ComponentError("invalid_path")
    for part in (path, *path.parents):
        if part.exists() or part.is_symlink():
            info = part.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                raise ComponentError("invalid_path")
    return path


def safe_member(name):
    if not isinstance(name, str) or not name or len(name) > 240 or "\\" in name:
        raise ComponentError("invalid_archive")
    path = PurePosixPath(name)
    if (path.is_absolute() or PureWindowsPath(name).drive or str(path) != name
            or any(part in ("", ".", "..") or part.endswith((".", " "))
                   or ":" in part or any(ord(c) < 32 for c in part)
                   or part.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
                   for part in path.parts)):
        raise ComponentError("invalid_archive")
    return path


def verify_component_descriptor(raw):
    if not isinstance(raw, bytes) or len(raw) > MAX_DESCRIPTOR:
        raise ComponentError("invalid_descriptor")
    try:
        envelope = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs)
        if not isinstance(envelope, dict) or set(envelope) != {"manifest", "signature"}:
            raise ComponentError("invalid_descriptor")
        manifest = envelope["manifest"]
        if not isinstance(manifest, dict):
            raise ComponentError("invalid_descriptor")
        signature = base64.b64decode(envelope["signature"], validate=True)
        Ed25519PublicKey.from_public_bytes(base64.b64decode(PUBLIC_KEY)).verify(signature, canonical_manifest(manifest))
    except (ValueError, TypeError, KeyError, UnicodeError, InvalidSignature, RecursionError) as exc:
        raise ComponentError("invalid_signature") from exc
    return validate_component_manifest(manifest)


def validate_component_manifest(manifest):
    """Check format and compatibility; installation additionally requires a signature."""
    if not isinstance(manifest, dict):
        raise ComponentError("invalid_descriptor")
    fields = {"schema", "component", "version", "host_api", "platform", "asset_name", "size",
              "sha256", "entrypoint", "model_dir", "files"}
    if (set(manifest) != fields or type(manifest["schema"]) is not int or manifest["schema"] != 1
            or manifest["component"] != COMPONENT_ID or manifest["version"] != COMPONENT_VERSION
            or type(manifest["host_api"]) is not int or manifest["host_api"] != HOST_API
            or manifest["platform"] != "windows-x64" or manifest["asset_name"] != ASSET_NAME
            or manifest["entrypoint"] != "MyScreenDrawOCR.exe" or manifest["model_dir"] != "models/ppocrv5"
            or type(manifest["size"]) is not int or not 0 < manifest["size"] <= MAX_ARCHIVE
            or not isinstance(manifest["sha256"], str) or not _HASH.fullmatch(manifest["sha256"])
            or not isinstance(manifest["files"], dict) or not 1 <= len(manifest["files"]) <= MAX_MEMBERS):
        raise ComponentError("incompatible_component")
    names, total = set(), 0
    for name, entry in manifest["files"].items():
        safe_member(name)
        folded = name.casefold()
        if folded in names or not isinstance(entry, dict) or set(entry) != {"size", "sha256"}:
            raise ComponentError("invalid_descriptor")
        names.add(folded)
        if (type(entry["size"]) is not int or not 0 <= entry["size"] <= MAX_UNPACKED
                or not isinstance(entry["sha256"], str) or not _HASH.fullmatch(entry["sha256"])):
            raise ComponentError("invalid_descriptor")
        total += entry["size"]
    required = {"MyScreenDrawOCR.exe", "models/ppocrv5/manifest.json", "models/ppocrv5/det.onnx",
                "models/ppocrv5/rec.onnx", "models/ppocrv5/dict.txt", "LICENSE"}
    if total > MAX_UNPACKED or not required <= manifest["files"].keys():
        raise ComponentError("invalid_descriptor")
    return manifest


def _digest(path, event=None):
    digest, total = hashlib.sha256(), 0
    with _local(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            _cancel(event)
            total += len(chunk)
            if total > MAX_UNPACKED:
                raise ComponentError("file_too_large")
            digest.update(chunk)
    return total, digest.hexdigest()


@dataclass(frozen=True)
class InstalledComponent:
    directory: Path
    manifest: dict

    @property
    def executable(self):
        return self.directory / self.manifest["entrypoint"]

    @property
    def models(self):
        return self.directory / self.manifest["model_dir"]


class ComponentStore:
    def __init__(self, root):
        self.root = _local(root)

    def _slot(self, token):
        if not isinstance(token, str) or not _SLOT.fullmatch(token):
            raise ComponentError("invalid_path")
        directory = _local(self.root / "versions" / token)
        if directory.parent != _local(self.root / "versions"):
            raise ComponentError("invalid_path")
        return directory

    def _remove_slot(self, directory):
        directory = _local(directory)
        if directory.parent != _local(self.root / "versions") or not _SLOT.fullmatch(directory.name):
            raise ComponentError("invalid_path")
        # Every removed path belongs to a random slot created below this named store.
        for parent, dirs, files in os.walk(directory):
            for name in (*dirs, *files):
                _local(Path(parent) / name)
        if directory.exists():
            shutil.rmtree(directory)

    def current(self, *, validate_files=False, cancel_event=None):
        _local(self.root)
        active = _local(self.root / "active.json")
        if not active.exists():
            return None
        try:
            if active.stat().st_size > 1024:
                raise ComponentError("invalid_installation")
            value = json.loads(active.read_text(encoding="utf-8"), object_pairs_hook=_pairs)
            if not isinstance(value, dict) or set(value) != {"schema", "slot"} or type(value["schema"]) is not int or value["schema"] != 1:
                raise ComponentError("invalid_installation")
            slot = self._slot(value["slot"])
            descriptor = _local(slot / "descriptor.json")
            if descriptor.stat().st_size > MAX_DESCRIPTOR:
                raise ComponentError("invalid_installation")
            raw = descriptor.read_bytes()
            manifest = verify_component_descriptor(raw)
            receipt = _local(slot / "self-test.json")
            if receipt.stat().st_size > 2048:
                raise ComponentError("invalid_installation")
            tested = json.loads(receipt.read_text(encoding="utf-8"), object_pairs_hook=_pairs)
            if tested != dict(protocol=HOST_API, passed=True, network_attempts=0,
                              manifest_sha256=hashlib.sha256(raw).hexdigest()):
                raise ComponentError("self_test_failed")
            directory = _local(slot / "payload")
            if not directory.is_dir() or not _local(directory / manifest["entrypoint"]).is_file():
                raise ComponentError("invalid_installation")
            if validate_files:
                actual = set()
                for parent, dirs, files in os.walk(directory):
                    _cancel(cancel_event)
                    for name in (*dirs, *files):
                        _local(Path(parent) / name)
                    actual.update((Path(parent) / name).relative_to(directory).as_posix() for name in files)
                if actual != manifest["files"].keys():
                    raise ComponentError("damaged_component")
                for name, entry in manifest["files"].items():
                    if _digest(directory / name, cancel_event) != (entry["size"], entry["sha256"]):
                        raise ComponentError("damaged_component")
            return InstalledComponent(directory, manifest)
        except ComponentError:
            raise
        except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
            raise ComponentError("invalid_installation") from exc

    def install(self, archive, raw, *, self_test, cancel_event=None, progress=None):
        report = progress or (lambda *_: None)
        _cancel(cancel_event)
        manifest = verify_component_descriptor(raw)
        report("verifying", 0, 0)
        if (_local(archive).stat().st_size != manifest["size"]
                or _digest(archive, cancel_event) != (manifest["size"], manifest["sha256"])):
            raise ComponentError("checksum_mismatch")
        versions = _local(self.root / "versions")
        versions.mkdir(parents=True, exist_ok=True)
        slot = self._slot(uuid.uuid4().hex)
        slot.mkdir()
        directory = slot / "payload"
        directory.mkdir()
        activated = False
        try:
            with zipfile.ZipFile(archive) as source:
                infos = source.infolist()
                if len(infos) > MAX_MEMBERS or len(infos) != len(manifest["files"]):
                    raise ComponentError("invalid_archive")
                seen = set()
                for info in infos:
                    _cancel(cancel_event)
                    safe_member(info.filename)
                    if (info.filename in seen or info.filename not in manifest["files"] or info.is_dir()
                            or info.flag_bits & 1 or stat.S_ISLNK(info.external_attr >> 16)):
                        raise ComponentError("invalid_archive")
                    seen.add(info.filename)
                    entry = manifest["files"][info.filename]
                    if info.file_size != entry["size"]:
                        raise ComponentError("invalid_archive")
                    target = _local(directory / info.filename)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    digest, total = hashlib.sha256(), 0
                    with source.open(info) as stream, target.open("xb") as out:
                        for chunk in iter(lambda: stream.read(64 * 1024), b""):
                            _cancel(cancel_event)
                            total += len(chunk)
                            if total > entry["size"]:
                                raise ComponentError("invalid_archive")
                            digest.update(chunk)
                            out.write(chunk)
                    if (total, digest.hexdigest()) != (entry["size"], entry["sha256"]):
                        raise ComponentError("checksum_mismatch")
            report("self_testing", 0, 0)
            if not self_test(directory, cancel_event):
                raise ComponentError("self_test_failed")
            _cancel(cancel_event)
            (slot / "descriptor.json").write_bytes(raw)
            (slot / "self-test.json").write_text(json.dumps(dict(protocol=HOST_API, passed=True,
                network_attempts=0, manifest_sha256=hashlib.sha256(raw).hexdigest())), encoding="utf-8")
            pointer = self.root / (".active-" + slot.name + ".json")
            try:
                pointer.write_text(json.dumps(dict(schema=1, slot=slot.name)), encoding="utf-8")
                _local(self.root / "active.json")
                _cancel(cancel_event)
                os.replace(pointer, self.root / "active.json")
                activated = True
            finally:
                pointer.unlink(missing_ok=True)
            report("installed", 0, 0)
            return InstalledComponent(directory, manifest)
        except ComponentError:
            raise
        except (OSError, ValueError, zipfile.BadZipFile, RuntimeError) as exc:
            raise ComponentError("installation_failed") from exc
        finally:
            if not activated:
                self._remove_slot(slot)

    def uninstall(self):
        _local(self.root)
        active = _local(self.root / "active.json")
        active.unlink(missing_ok=True)
        versions = _local(self.root / "versions")
        if versions.is_dir():
            for slot in versions.iterdir():
                if _SLOT.fullmatch(slot.name) and slot.is_dir():
                    self._remove_slot(slot)


_DOWNLOAD_HOSTS = {
    "github": {"github.com", "api.github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"},
    "gitcode": {"api.gitcode.com", "gitcode.com", "file-cdn.gitcode.com"},
}


def _allowed_download(url, source):
    try:
        parsed = urllib.parse.urlsplit(url)
        return (source in _DOWNLOAD_HOSTS and parsed.scheme == "https" and parsed.hostname in _DOWNLOAD_HOSTS[source]
                and parsed.port in (None, 443) and not parsed.username and not parsed.password and not parsed.fragment)
    except ValueError:
        return False


def download_component(destination, *, source="github", cancel_event=None, progress=None):
    """Try the selected official line first; never bypass authentication to recover."""
    if source not in _DOWNLOAD_HOSTS:
        raise ComponentError("invalid_source")
    target = _local(destination)
    if target.exists():
        raise ComponentError("invalid_path")
    failures = []
    report = progress or (lambda *_: None)
    for index, line in enumerate((source, "gitcode" if source == "github" else "github")):
        _cancel(cancel_event)
        if index:
            report("switching_source_" + line, 0, 0)
        try:
            return _download_component_from_source(target, source=line,
                cancel_event=cancel_event, progress=report)
        except ComponentError as error:
            if error.code not in ("not_published", "download_failed"):
                raise
            failures.append(error.code)
    raise ComponentError("not_published" if all(code == "not_published" for code in failures)
                         else "download_failed")


def _download_component_from_source(destination, *, source, cancel_event=None, progress=None):
    report = progress or (lambda *_: None)
    if source not in _DOWNLOAD_HOSTS:
        raise ComponentError("invalid_source")
    class Redirects(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            _cancel(cancel_event)
            if not _allowed_download(newurl, source):
                raise ComponentError("untrusted_download")
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    opener = urllib.request.build_opener(Redirects())
    def open_asset(name):
        _cancel(cancel_event)
        url = download_url(source, RELEASE_TAG, name)
        if not _allowed_download(url, source):
            raise ComponentError("untrusted_download")
        response = opener.open(urllib.request.Request(url, headers={"User-Agent": "MyScreenDraw-Handwriting/1"}), timeout=15)
        if not _allowed_download(response.geturl(), source):
            response.close()
            raise ComponentError("untrusted_download")
        return response
    created = completed = False
    target = _local(destination)
    try:
        with open_asset(DESCRIPTOR_NAME) as response:
            raw = response.read(MAX_DESCRIPTOR + 1)
        manifest = verify_component_descriptor(raw)
        report("downloading", 0, manifest["size"])
        with open_asset(ASSET_NAME) as response, target.open("xb") as out:
            created = True
            declared = response.headers.get("Content-Length")
            if declared is not None and int(declared) != manifest["size"]:
                raise ComponentError("checksum_mismatch")
            total, digest = 0, hashlib.sha256()
            for chunk in iter(lambda: response.read(64 * 1024), b""):
                _cancel(cancel_event)
                total += len(chunk)
                if total > manifest["size"]:
                    raise ComponentError("file_too_large")
                digest.update(chunk)
                out.write(chunk)
                report("downloading", total, manifest["size"])
        if (total, digest.hexdigest()) != (manifest["size"], manifest["sha256"]):
            raise ComponentError("checksum_mismatch")
        _cancel(cancel_event)
        completed = True
        return target, raw
    except urllib.error.HTTPError as exc:
        exc.close()
        raise ComponentError("not_published" if exc.code == 404 else "download_failed") from exc
    except (OSError, ValueError, http.client.HTTPException) as exc:
        if isinstance(exc, ComponentError):
            raise
        raise ComponentError("download_failed") from exc
    finally:
        if created and not completed:
            target.unlink(missing_ok=True)
