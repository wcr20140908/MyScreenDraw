# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit beta publication with fake HTTPS services and ephemeral test keys."""
import base64
import hashlib
import json
import urllib.parse
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import publish_release as publisher
from scripts import beta_release as beta
import sign_update
import update_sources
from test_publish_release_state import ReleaseService, Response


class BetaService(ReleaseService):
    def seed(self, source, public=False):
        super().seed(source, public)
        self.releases[source]['prerelease'] = True

    def open(self, request, timeout=120):
        if request.get_method() == 'GET' and urllib.parse.urlsplit(request.full_url).path.endswith('/releases/1'):
            return Response(self.metadata('github'), request.full_url)
        if request.get_method() == 'POST' and request.full_url.endswith('/releases'):
            body = json.loads(request.data)
            assert body['draft'] is True and body['prerelease'] is True and body['make_latest'] == 'false'
        response = super().open(request, timeout)
        response.status = 200
        return response


@pytest.fixture
def publication(monkeypatch, tmp_path):
    version = '6.5.0-beta.1'
    monkeypatch.setattr(beta, 'VERSION', version)
    tag, commit = 'v' + version, 'c' * 40
    archive = tmp_path / beta.artifact.preview_artifact_name(version)
    archive.write_bytes(b'synthetic already sealed beta')
    checksum = archive.with_name(archive.name + '.sha256')
    checksum.write_text(f'{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n', encoding='ascii')
    descriptor = tmp_path / beta.descriptor_name(tag)
    key = Ed25519PrivateKey.generate()
    monkeypatch.setattr(update_sources, 'PUBLIC_KEY', base64.b64encode(key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode())
    accepted = {'zip_sha256': beta.artifact.sha256(archive), 'exe_sha256': 'a' * 64}
    manifest = dict(schema=1, version=version, tag=tag, asset_name=archive.name, size=archive.stat().st_size,
                    sha256=accepted['zip_sha256'], exe_sha256=accepted['exe_sha256'], commit=commit)
    descriptor.write_text(json.dumps(dict(manifest=manifest, signature=base64.b64encode(
        key.sign(update_sources.canonical_manifest(manifest))).decode())), encoding='utf-8')
    notes = 'Synthetic beta notes'
    (tmp_path / f'release-notes-{tag}.md').write_text(notes, encoding='utf-8')
    service = BetaService([archive, checksum, descriptor], tag, notes)
    monkeypatch.setattr(beta, 'verify_beta', lambda *args: accepted)
    monkeypatch.setattr(beta, 'credentials', lambda source: {'Authorization': 'Bearer SYNTHETIC'})
    monkeypatch.setattr(publisher, 'headers', beta.credentials)
    monkeypatch.setattr(publisher.RELEASE_HTTP, 'open', service.open)
    original_api = publisher.api
    monkeypatch.setattr(publisher, 'api', lambda source, suffix='', **kw:
        [service.metadata(source)] if suffix.startswith('?per_page') and service.releases[source]
        else [] if suffix.startswith('?per_page') else original_api(source, suffix, **kw))
    monkeypatch.setattr(beta.subprocess, 'check_output', lambda *a, **k: f'{commit}\trefs/tags/{tag}\n')
    monkeypatch.setattr(beta, 'verify_downloaded_manifest', lambda *args: None)
    service.run = lambda resume=False: beta.publish(tmp_path, tmp_path, commit, 'github', resume)
    service.archive, service.accepted, service.commit = archive, accepted, commit
    return service


def test_beta_uploads_three_assets_before_publication_and_remains_prerelease(publication):
    result = publication.run()
    assert result['prerelease'] and result['public_attachments_verified']
    assert publication.releases['github']['prerelease'] is True
    assert publication.releases['github']['draft'] is False
    assert len(publication.contents['github']) == 3
    assert [method for source, method, path in publication.mutations] == ['POST'] * 4 + ['PATCH']


def test_public_beta_resume_verifies_without_upload_or_patch(publication):
    publication.seed('github', public=True)
    assert publication.run(resume=True)['public_attachments_verified']
    assert not publication.mutations


def test_existing_beta_requires_explicit_resume(publication):
    publication.seed('github')
    with pytest.raises(publisher.PublicationError, match='Existing release'):
        publication.run()
    assert not publication.mutations


def test_resume_refuses_corrupt_published_attachment(publication):
    publication.seed('github', public=True)
    name = publication.archive.name
    publication.contents['github'][name] = b'x' * publication.archive.stat().st_size
    with pytest.raises(publisher.PublicationError, match='bytes mismatch'):
        publication.run(resume=True)
    assert not publication.mutations


def test_resume_refuses_stable_flag_for_beta(publication):
    publication.seed('github', public=True)
    publication.releases['github']['prerelease'] = False
    with pytest.raises(publisher.PublicationError, match='prerelease'):
        publication.run(resume=True)
    assert not publication.mutations


def test_upload_handles_non_json_object_storage_reply(publication):
    publication.run()  # Fake uploads return raw empty bytes, not JSON.
    assert len(publication.contents['github']) == 3


def test_report_rejects_empty_and_failed_test_suites(tmp_path):
    path = tmp_path / 'tests.xml'
    for text in ('<testsuites/>', '<testsuite tests="2" failures="1"/>', '<testsuite tests="2" errors="1"/>'):
        path.write_text(text)
        with pytest.raises(ValueError):
            beta._report(path)
    path.write_text('<testsuites><testsuite tests="2" failures="0" errors="0"/></testsuites>')
    assert beta._report(path) == beta.artifact.sha256(path)


def test_signer_uses_explicit_beta_receipt_and_original_client_trust_key(monkeypatch, tmp_path):
    version = '6.5.0-beta.1'
    monkeypatch.setattr(sign_update, 'VERSION', version)
    archive = tmp_path / beta.artifact.preview_artifact_name(version)
    archive.write_bytes(b'synthetic sealed beta')
    accepted = dict(zip_sha256=beta.artifact.sha256(archive), exe_sha256='a' * 64)
    monkeypatch.setattr(beta, 'verify_beta', lambda *args: accepted)
    key = Ed25519PrivateKey.generate()
    keypath = tmp_path / 'ephemeral.pem'
    keypath.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()))
    monkeypatch.setattr(update_sources, 'PUBLIC_KEY', base64.b64encode(key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode())
    raw = sign_update.descriptor_for(tmp_path, 'c' * 40, keypath, beta_directory=tmp_path)
    manifest = update_sources.verify_descriptor(raw, 'v' + version, archive.name)
    assert manifest['sha256'] == accepted['zip_sha256']
    with pytest.raises(ValueError, match='stable version'):
        sign_update.descriptor_for(tmp_path, 'c' * 40, keypath)
