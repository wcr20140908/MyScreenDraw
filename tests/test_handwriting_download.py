# SPDX-License-Identifier: GPL-3.0-or-later
"""Download recovery uses verified packages and synthetic network responses."""
import io
import threading
import urllib.error

import pytest

import handwriting_components as components
from test_handwriting_components import signed_package


class Response(io.BytesIO):
    def __init__(self, url, data):
        super().__init__(data)
        self.url = url
        self.headers = {"Content-Length": str(len(data))}

    def geturl(self):
        return self.url


def fake_network(monkeypatch, signed_package, failures):
    archive, manifest, envelope = signed_package
    calls = []

    class Opener:
        def open(self, request, timeout):
            url = request.full_url
            source = "gitcode" if "gitcode.com" in url else "github"
            calls.append(source)
            error = failures.get(source)
            if error:
                raise urllib.error.HTTPError(url, error, "synthetic", {}, None)
            data = envelope(manifest) if ".json" in url else archive.read_bytes()
            return Response(url, data)

    monkeypatch.setattr(components.urllib.request, "build_opener", lambda *_: Opener())
    return calls


@pytest.mark.parametrize("source,other", [("github", "gitcode"), ("gitcode", "github")])
@pytest.mark.parametrize("failure", [404, 503])
def test_missing_or_unreachable_preferred_line_tries_other_verified_line(
        tmp_path, monkeypatch, signed_package, source, other, failure):
    calls = fake_network(monkeypatch, signed_package, {source: failure})
    archive, raw = components.download_component(tmp_path / "download.zip", source=source)
    assert archive.read_bytes() == signed_package[0].read_bytes()
    assert components.verify_component_descriptor(raw) == signed_package[1]
    assert calls == [source, other, other]


def test_both_absent_is_distinct_from_network_failure(tmp_path, monkeypatch, signed_package):
    calls = fake_network(monkeypatch, signed_package, {"github": 404, "gitcode": 404})
    with pytest.raises(components.ComponentError, match="^not_published$"):
        components.download_component(tmp_path / "download.zip")
    assert calls == ["github", "gitcode"]
    fake_network(monkeypatch, signed_package, {"github": 503, "gitcode": 404})
    with pytest.raises(components.ComponentError, match="^download_failed$"):
        components.download_component(tmp_path / "download.zip")


def test_cancel_does_not_try_second_line(tmp_path, monkeypatch, signed_package):
    calls = fake_network(monkeypatch, signed_package, {"github": 404})
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(components.ComponentError, match="^cancelled$"):
        components.download_component(tmp_path / "download.zip", cancel_event=cancel)
    assert not calls


def test_invalid_signature_does_not_silently_switch_lines(tmp_path, monkeypatch, signed_package):
    calls = fake_network(monkeypatch, signed_package, {})
    monkeypatch.setattr(components, "verify_component_descriptor",
                        lambda _: (_ for _ in ()).throw(components.ComponentError("invalid_signature")))
    with pytest.raises(components.ComponentError, match="^invalid_signature$"):
        components.download_component(tmp_path / "download.zip")
    assert calls == ["github"]


def test_interrupted_archive_is_removed_before_retry(tmp_path, monkeypatch, signed_package):
    archive, manifest, envelope = signed_package
    calls = []

    class BrokenResponse(Response):
        def read(self, size=-1):
            if self.tell():
                raise OSError("synthetic connection reset")
            return super().read(64)

    class Opener:
        def open(self, request, timeout):
            url = request.full_url
            calls.append(url)
            if ".json" in url:
                return Response(url, envelope(manifest))
            return (BrokenResponse if "github.com" in url else Response)(url, archive.read_bytes())

    monkeypatch.setattr(components.urllib.request, "build_opener", lambda *_: Opener())
    target = tmp_path / "download.zip"
    downloaded, _ = components.download_component(target)
    assert downloaded.read_bytes() == archive.read_bytes()
    assert len(calls) == 4


def test_existing_destination_is_never_removed_or_overwritten(tmp_path, monkeypatch, signed_package):
    calls = fake_network(monkeypatch, signed_package, {})
    target = tmp_path / "existing.zip"
    target.write_bytes(b"keep existing file")
    with pytest.raises(components.ComponentError, match="^invalid_path$"):
        components.download_component(target)
    assert target.read_bytes() == b"keep existing file" and not calls


def test_checksum_failure_removes_partial_and_does_not_fallback(tmp_path, monkeypatch, signed_package):
    archive, manifest, envelope = signed_package
    manifest["sha256"] = "0" * 64
    calls = fake_network(monkeypatch, signed_package, {})
    target = tmp_path / "download.zip"
    with pytest.raises(components.ComponentError, match="^checksum_mismatch$"):
        components.download_component(target)
    assert calls == ["github", "github"] and not target.exists()
