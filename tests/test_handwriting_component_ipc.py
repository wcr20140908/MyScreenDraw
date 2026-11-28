# SPDX-License-Identifier: GPL-3.0-or-later
"""Authenticated domestic download, offline process isolation and response validation."""
import io
import json
import threading
from pathlib import Path

import pytest
from handwriting_components import ComponentError, download_component
from handwriting_component_ipc import invoke_component, parse_component_result
from handwriting_ocr import OCRCode
from test_handwriting_components import signed_package


def response_value(**changes):
    result = dict(protocol=1, network_attempts=0, code="ok", text="synthetic", confidence=.98,
                  ink_coverage=1.0, lines=[dict(text="synthetic", confidence=.98)])
    result.update(changes)
    return result


@pytest.mark.parametrize("change", [dict(confidence=float("nan")), dict(confidence=True), dict(ink_coverage=2),
                                   dict(code="unknown"), dict(text=""), dict(lines=[dict(text="x", confidence=-1)])])
def test_invalid_worker_output_cannot_insert(change):
    assert parse_component_result(response_value(**change)).code == OCRCode.INFERENCE_FAILED


def test_worker_output_preserves_coverage_for_automatic_gate():
    result = parse_component_result(response_value(ink_coverage=.2))
    assert result.ok and result.ink_coverage == .2


def test_worker_environment_has_no_python_or_maintenance_credentials(tmp_path, monkeypatch):
    import handwriting_component_ipc as ipc
    monkeypatch.setenv("GH_TOKEN", "synthetic-credential")
    monkeypatch.setenv("PYTHONPATH", "untrusted-python")
    monkeypatch.setenv("QT_PLUGIN_PATH", "untrusted-qt")
    seen = []
    class Process:
        returncode = 0
        def poll(self): return 0
    def spawn(command, **kwargs):
        seen.append((command, kwargs))
        Path(command[command.index("--output") + 1]).write_text(json.dumps(response_value()), encoding="utf-8")
        return Process()
    monkeypatch.setattr(ipc.subprocess, "Popen", spawn)
    result = invoke_component(tmp_path, ["--self-test"])
    command, options = seen[0]
    assert result["protocol"] == 1
    assert isinstance(command, list) and not options.get("shell")
    assert all(name not in options["env"] for name in ("GH_TOKEN", "PYTHONPATH", "QT_PLUGIN_PATH"))
    assert options["env"]["QT_QPA_PLATFORM"] == "offscreen"
    assert not Path(command[command.index("--output") + 1]).exists()


def test_cancel_terminates_only_the_started_worker(tmp_path, monkeypatch):
    import handwriting_component_ipc as ipc
    cancelled = threading.Event()
    class Process:
        returncode = None
        terminated = False
        def poll(self): return self.returncode
        def terminate(self): self.terminated = True; self.returncode = 1
        def wait(self, timeout=None): return self.returncode
    process = Process()
    def spawn(*_args, **_kwargs):
        cancelled.set()
        return process
    monkeypatch.setattr(ipc.subprocess, "Popen", spawn)
    with pytest.raises(ComponentError, match="cancelled"):
        invoke_component(tmp_path, ["--self-test"], cancel_event=cancelled)
    assert process.terminated


class Response(io.BytesIO):
    def __init__(self, content, url, length=None):
        super().__init__(content)
        self.url = url
        self.headers = {} if length is None else {"Content-Length": str(length)}
    def geturl(self): return self.url


def test_domestic_download_uses_gitcode_without_github_or_account_header(signed_package, tmp_path, monkeypatch):
    import handwriting_components as components
    archive, manifest, envelope = signed_package
    responses = [Response(envelope(manifest), "https://file-cdn.gitcode.com/descriptor"),
                 Response(archive.read_bytes(), "https://file-cdn.gitcode.com/archive", manifest["size"])]
    requests = []
    class Opener:
        def open(self, request, **kwargs):
            requests.append(request)
            return responses.pop(0)
    monkeypatch.setattr(components.urllib.request, "build_opener", lambda *_: Opener())
    path, raw = download_component(tmp_path / "download.zip", source="gitcode")
    assert path.read_bytes() == archive.read_bytes()
    assert raw == envelope(manifest)
    assert len(requests) == 2
    assert all(request.full_url.startswith("https://api.gitcode.com/") for request in requests)
    assert all(not request.has_header("Authorization") for request in requests)


@pytest.mark.parametrize("address", ["http://file-cdn.gitcode.com/file", "https://untrusted.example/file"])
def test_untrusted_redirect_never_downloads_component(signed_package, tmp_path, monkeypatch, address):
    import handwriting_components as components
    archive, manifest, envelope = signed_package
    class Opener:
        def open(self, *_args, **_kwargs):
            return Response(envelope(manifest), address)
    monkeypatch.setattr(components.urllib.request, "build_opener", lambda *_: Opener())
    target = tmp_path / "download.zip"
    with pytest.raises(ComponentError, match="untrusted_download"):
        download_component(target, source="gitcode")
    assert not target.exists()


def test_unsigned_descriptor_stops_before_archive_download(tmp_path, monkeypatch):
    import handwriting_components as components
    requests = []
    class Opener:
        def open(self, request, **kwargs):
            requests.append(request)
            return Response(b'{"manifest":{}}', "https://file-cdn.gitcode.com/descriptor")
    monkeypatch.setattr(components.urllib.request, "build_opener", lambda *_: Opener())
    target = tmp_path / "download.zip"
    with pytest.raises(ComponentError):
        download_component(target, source="gitcode")
    assert len(requests) == 1 and not target.exists()


def test_component_launch_path_falls_back_when_windows_has_no_alias(tmp_path, monkeypatch):
    import handwriting_component_ipc as ipc
    monkeypatch.setattr(ipc, "_windows_short_path", lambda *_: None, raising=False)
    assert ipc._launch_directory(tmp_path) == tmp_path


def test_component_launch_path_cannot_use_an_unrelated_directory(tmp_path, monkeypatch):
    import handwriting_component_ipc as ipc
    original = tmp_path / "component"
    other = tmp_path / "untrusted"
    original.mkdir()
    other.mkdir()
    monkeypatch.setattr(ipc, "_windows_short_path", lambda *_: str(other), raising=False)
    assert ipc._launch_directory(original) == original


def test_component_launch_path_reuses_the_same_windows_file_identity(tmp_path):
    import handwriting_component_ipc as ipc
    if ipc.os.name != "nt":
        pytest.skip("Windows alias compatibility")
    alias = ipc._windows_short_path(tmp_path)
    if not alias:
        pytest.skip("This volume has no short filename aliases")
    assert Path(alias).samefile(tmp_path)
    assert ipc._launch_directory(tmp_path).samefile(tmp_path)
