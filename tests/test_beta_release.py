# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit beta publication with fake HTTPS services and ephemeral test keys."""
import base64
import hashlib
import json
import zipfile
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


class GitCodeBetaService(ReleaseService):
    def seed(self, source, public=False):
        super().seed(source, public)
        self.releases[source].pop('id', None)
        self.releases[source].update(release_status='pre', prerelease=True)

    def open(self, request, timeout=120):
        parsed = urllib.parse.urlsplit(request.full_url)
        if request.get_method() == 'POST' and parsed.path.endswith('/releases'):
            assert json.loads(request.data)['release_status'] == 'pre'
        if parsed.path.endswith('/upload_url'):
            name = urllib.parse.parse_qs(parsed.query)['file_name'][0]
            response = Response(dict(url='https://file.gitcode.com/upload?name=' + urllib.parse.quote(name),
                headers={'Content-Type': 'application/zip', 'x-obs-acl': 'public-read'}), request.full_url)
        else:
            if parsed.hostname == 'file.gitcode.com':
                assert request.get_header('Content-type') == 'application/zip'
            response = super().open(request, timeout)
        response.status = 200
        return response


@pytest.fixture
def gitcode_publication(publication, monkeypatch):
    service = GitCodeBetaService(publication.files, publication.tag, publication.notes)
    monkeypatch.setattr(publisher.RELEASE_HTTP, 'open', service.open)
    folder = publication.archive.parent
    service.run = lambda resume=False: beta.publish(folder, folder, publication.commit, 'gitcode', resume)
    return service


def test_gitcode_beta_is_public_pre_and_never_promoted_to_latest(gitcode_publication):
    result = gitcode_publication.run()
    assert result['release_id'] == gitcode_publication.tag
    assert result['prerelease'] and result['public_attachments_verified']
    assert gitcode_publication.releases['gitcode']['release_status'] == 'pre'
    assert [method for source, method, path in gitcode_publication.mutations] == ['POST'] + ['PUT'] * 3


def test_gitcode_public_pre_resume_is_verification_only(gitcode_publication):
    gitcode_publication.seed('gitcode', public=True)
    assert gitcode_publication.run(resume=True)['public_attachments_verified']
    assert not gitcode_publication.mutations


def test_gitcode_latest_is_rejected_even_with_prerelease_flag(gitcode_publication):
    gitcode_publication.seed('gitcode', public=True)
    gitcode_publication.releases['gitcode']['release_status'] = 'latest'
    with pytest.raises(publisher.PublicationError, match='state'):
        gitcode_publication.run(resume=True)
    assert not gitcode_publication.mutations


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


@pytest.fixture
def sealed_beta(monkeypatch, tmp_path):
    from test_release_artifact import fake_pe
    version = '6.0.0-beta.1'
    monkeypatch.setattr(beta, 'VERSION', version)
    monkeypatch.setattr(beta.artifact, 'verify_repository', lambda *args: None)
    root = tmp_path
    for name in beta.artifact.SOURCE_REQUIRED:
        (root / name).write_text('synthetic release input')
    candidate = root / 'candidate'
    (candidate / 'validated').mkdir(parents=True)
    snapshot = beta.artifact.source_snapshot(root)
    (candidate / 'source.json').write_text(json.dumps(snapshot))
    name = beta.artifact.preview_artifact_name(version)
    exe = fake_pe()
    manifest = dict(beta._manifest(version, hashlib.sha256(exe).hexdigest()), ci_validation_only=True)
    files = {name: b'dependency' for name in beta.artifact.REQUIRED_FILES}
    files.update({'_internal/python311.dll': b'runtime', 'MyScreenDraw.exe': exe,
                  'RELEASE-MANIFEST.json': json.dumps(manifest).encode()})
    with zipfile.ZipFile(candidate / 'validated' / name, 'w') as stream:
        for name, data in files.items():
            stream.writestr(name, data)
    name = beta.artifact.preview_artifact_name(version)
    checked = beta.artifact.validate_release_zip(candidate / 'validated' / name, version, root=root, preview=True)
    (candidate / 'validated/preview-receipt.json').write_text(json.dumps(dict(checked,
        source_sha256=beta.artifact.source_hash(snapshot))))
    report = root / 'results.xml'
    report.write_text('<testsuite tests="2" errors="0" failures="0"/>')
    startup_calls = []
    # Structurally valid PE is never executed; only startup is substituted.
    monkeypatch.setattr(beta, 'frozen_startup', startup_calls.append)
    output = root / 'published'
    result = beta.seal(root, candidate, output, 'c' * 40, [report])
    return root, candidate, output, result, startup_calls


def test_seal_changes_only_manifest_and_requires_two_startup_checks(sealed_beta):
    root, candidate, output, result, startups = sealed_beta
    assert len(startups) == 2
    assert result['prerelease'] is True and result['ci_validation_only'] is False
    name = beta.artifact.preview_artifact_name(beta.VERSION)
    with zipfile.ZipFile(candidate / 'validated' / name) as old, zipfile.ZipFile(output / name) as new:
        assert set(old.namelist()) == set(new.namelist())
        assert all(old.read(p) == new.read(p) for p in old.namelist() if p != 'RELEASE-MANIFEST.json')
    assert beta.verify_beta(root, output, 'c' * 40) == result


@pytest.mark.parametrize('problem', ['source', 'report', 'checksum', 'acceptance', 'commit'])
def test_verify_sealed_beta_rejects_changed_inputs_before_signing(sealed_beta, problem):
    root, candidate, output, result, _ = sealed_beta
    if problem == 'source':
        (root / 'main.py').write_text('changed input')
    elif problem == 'report':
        (root / 'results.xml').write_text('<testsuite tests="2" errors="1"/>')
    elif problem == 'checksum':
        (output / (result['artifact'] + '.sha256')).write_text('wrong checksum')
    else:
        receipt = json.loads((output / 'beta-receipt.json').read_text())
        if problem == 'commit':
            receipt['source_commit'] = 'd' * 40
        else:
            receipt['acceptance']['checks']['staging_smoke'] = False
        (output / 'beta-receipt.json').write_text(json.dumps(receipt))
    with pytest.raises(ValueError):
        beta.verify_beta(root, output, 'c' * 40)
