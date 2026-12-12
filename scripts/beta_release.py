# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit beta sealing and publication; stable release gates stay unchanged."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import release_artifact as artifact
import publish_release as publisher
from portable_archive import create_archive
from scripts.ci_frozen_smoke import frozen_startup
from update_sources import SOURCES, descriptor_name, verify_descriptor, verify_downloaded_manifest
from version import VERSION


def _report(path):
    document = ET.parse(path).getroot()
    suites = [document] if document.tag == 'testsuite' else list(document.findall('testsuite'))
    if (not suites or sum(int(s.get('tests', 0)) for s in suites) <= 0
            or any(int(s.get('failures', 0)) or int(s.get('errors', 0)) for s in suites)):
        raise ValueError('Unit test report failed or empty')
    return artifact.sha256(path)


def _manifest(version, exe_hash):
    artifact.preview_artifact_name(version)
    return {'app_version': version, 'executable': 'MyScreenDraw.exe', 'sha256': exe_hash,
            'hash_algorithm': 'SHA-256', 'signature': 'none',
            'package_type': 'PyInstaller onedir portable', 'prerelease': True, 'ci_validation_only': False}


def verify_beta(root, directory, commit):
    root, directory = Path(root).resolve(), Path(directory).resolve()
    artifact.safe_path(directory, root)
    artifact.verify_repository(root, commit, VERSION)
    name = artifact.preview_artifact_name(VERSION)
    archive = artifact.safe_path(directory / name, directory)
    result = artifact.validate_release_zip(archive, VERSION, root=root, beta_release=True)
    receipt = json.loads((directory / 'beta-receipt.json').read_text('utf-8'))
    if (receipt.get('schema') != 1 or receipt.get('source_commit') != commit
            or receipt.get('source_sha256') != artifact.source_hash(artifact.source_snapshot(root))
            or any(receipt.get(k) != v for k, v in result.items())
            or receipt.get('prerelease') is not True or receipt.get('ci_validation_only') is not False
            or not receipt.get('reports')):
        raise ValueError('Beta receipt differs from archive, source or commit')
    artifact._acceptance(receipt.get('acceptance'), result)
    for relative, digest in receipt['reports'].items():
        path = artifact.safe_path(root / relative, root)
        if _report(path) != digest:
            raise ValueError('Beta test report changed')
    if (directory / (name + '.sha256')).read_text('ascii') != f"{result['zip_sha256']}  {name}\n":
        raise ValueError('Beta checksum mismatch')
    return receipt


def seal(root, candidate, directory, commit, reports):
    root, candidate, directory = Path(root).resolve(), Path(candidate).resolve(), Path(directory).resolve()
    artifact.safe_path(candidate, root)
    artifact.safe_path(directory, root)
    artifact.verify_repository(root, commit, VERSION)
    current = artifact.source_snapshot(root)
    if json.loads((candidate / 'source.json').read_text('utf-8')) != current:
        raise ValueError('Candidate source differs from current inputs')
    evidence = {artifact.safe_path(Path(p).resolve(), root).relative_to(root).as_posix(): _report(p) for p in reports}
    if not evidence:
        raise ValueError('Passed unit-test reports required')
    old = json.loads((candidate / 'validated/preview-receipt.json').read_text('utf-8'))
    name = artifact.preview_artifact_name(VERSION)
    original = candidate / 'validated' / name
    checked = artifact.validate_release_zip(original, VERSION, root=root, preview=True)
    if any(old.get(k) != v for k, v in checked.items()) or old.get('source_sha256') != artifact.source_hash(current):
        raise ValueError('Preview receipt does not match inputs')
    directory.mkdir(exist_ok=False)
    extracted, repeated, target = directory / 'staging', directory / 'repeat.zip', directory / name
    extracted.mkdir()
    with zipfile.ZipFile(original) as incoming:
        incoming.extractall(extracted)  # Full paths/types/CRC were verified first.
    artifact.check_extracted(original, extracted, VERSION, root=root, preview=True)
    (extracted / 'RELEASE-MANIFEST.json').write_text(json.dumps(_manifest(VERSION, checked['exe_sha256']),
        indent=2) + '\n', encoding='utf-8')
    frozen_startup(extracted / 'MyScreenDraw.exe')
    create_archive(extracted, target, excludes=('data', 'exports'))
    create_archive(extracted, repeated, excludes=('data', 'exports'))
    if artifact.sha256(target) != artifact.sha256(repeated):
        raise ValueError('Beta ZIPs differ')
    published = artifact.validate_release_zip(target, VERSION, root=root, beta_release=True)
    output = directory / 'extracted'
    output.mkdir()
    with zipfile.ZipFile(target) as bundle:
        bundle.extractall(output)
    artifact.check_extracted(target, output, VERSION, root=root, beta_release=True)
    frozen_startup(output / 'MyScreenDraw.exe')
    artifact.check_extracted(target, output, VERSION, root=root, beta_release=True)
    if artifact.source_snapshot(root) != current:
        raise ValueError('Source changed while sealing')
    with (directory / (name + '.sha256')).open('x', encoding='ascii') as stream:
        stream.write(f"{published['zip_sha256']}  {name}\n")
    receipt = dict(published, schema=1, source_commit=commit, source_sha256=artifact.source_hash(current),
        prerelease=True, ci_validation_only=False, zip_bytes=target.stat().st_size,
        reports=evidence, acceptance=dict(published, schema=1, checks={key: True for key in artifact.CHECKS}))
    with (directory / 'beta-receipt.json').open('x', encoding='utf-8') as stream:
        json.dump(receipt, stream, indent=2)
        stream.write('\n')
    verify_beta(root, directory, commit)
    return receipt


def credentials(source):
    """Use a process token, or the repository's noninteractive Git credential."""
    variable = 'GITHUB_TOKEN' if source == 'github' else 'GITCODE_TOKEN'
    if not os.environ.get(variable):
        host = SOURCES[source][1]
        result = subprocess.run(['git', 'credential', 'fill'],
            input=f'protocol=https\nhost={host}\npath=wcr20140908/MyScreenDraw.git\n\n',
            text=True, capture_output=True, timeout=30,
            env=dict(os.environ, GCM_INTERACTIVE='never', GIT_TERMINAL_PROMPT='0'))
        fields = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
        if result.returncode or not fields.get('password'):
            raise publisher.PublicationError(f'{source}: release credential unavailable')
        os.environ[variable] = fields['password']
    return publisher.headers(source)


def beta_state(source, release):
    if not isinstance(release, dict):
        raise publisher.PublicationError('Malformed beta release state')
    if source == 'github':
        if type(release.get('draft')) is not bool or release.get('prerelease') is not True:
            raise publisher.PublicationError('Beta must remain a GitHub prerelease')
        return 'staged' if release['draft'] else 'public'
    if source == 'gitcode' and release.get('prerelease') is True and release.get('release_status') == 'pre':
        # GitCode 'pre' is a public prerelease, not a private draft. Never
        # promote a beta to 'latest' (stable) after uploading its attachments.
        return 'public'
    raise publisher.PublicationError('Beta provider state is not confirmed')


def github_release(tag):
    # Drafts may be absent from tags/<tag>. List authenticated releases as well.
    releases = publisher.api('github', '?per_page=100')
    found = [r for r in releases if isinstance(r, dict) and r.get('tag_name') == tag]
    if len(found) > 1:
        raise publisher.PublicationError('Duplicate release tag')
    return found[0] if found else None


def upload_bytes(source, release, tag, file):
    # Storage PUT success can have an XML or plain-text response, not JSON.
    if source == 'github':
        url = release['upload_url'].split('{')[0] + '?name=' + urllib.parse.quote(file.name, safe='')
        headers, method = credentials(source), 'POST'
        if urllib.parse.urlsplit(url).hostname != 'uploads.github.com':
            raise publisher.PublicationError('Unexpected GitHub upload host')
    else:
        signed = publisher.api(source, '/' + tag + '/upload_url?file_name=' + urllib.parse.quote(file.name, safe=''))
        url, headers, method = signed['url'], dict(signed['headers']), 'PUT'
        if urllib.parse.urlsplit(url).hostname != 'file.gitcode.com':
            raise publisher.PublicationError('Unexpected GitCode upload host')
    publisher.require_https(url)
    headers['Content-Length'] = str(file.stat().st_size)
    headers.setdefault('Content-Type', 'application/octet-stream')
    try:
        with file.open('rb') as stream:
            request = urllib.request.Request(url, data=stream, method=method, headers=headers)
            with publisher.RELEASE_HTTP.open(request, timeout=120) as response:
                publisher.require_https(response.geturl())
                if not 200 <= response.status < 300:
                    raise publisher.PublicationError('Upload did not succeed')
                response.read(65536)
    except (urllib.error.HTTPError, urllib.error.URLError):
        raise publisher.PublicationError(source + ': upload failed for ' + file.name) from None


def publish(root, directory, commit, source, resume=False):
    receipt = verify_beta(root, directory, commit)
    directory = Path(directory)
    tag = 'v' + VERSION
    archive = directory / artifact.preview_artifact_name(VERSION)
    descriptor = directory / descriptor_name(tag)
    publisher.verify_manifest_binding(descriptor.read_bytes(), tag, archive, receipt, commit)
    files = [archive, Path(str(archive) + '.sha256'), descriptor]
    frozen = {file: (file.stat().st_size, artifact.sha256(file)) for file in files}
    notes = (Path(root) / f'release-notes-{tag}.md').read_text('utf-8')
    credentials(source)
    refs = subprocess.check_output(['git', 'ls-remote', source if source == 'gitcode' else 'origin',
                                   'refs/tags/' + tag], text=True, timeout=60).splitlines()
    if refs != [commit + '\trefs/tags/' + tag]:
        raise publisher.PublicationError('Remote beta tag differs from sealed commit')
    if source == 'github':
        release = github_release(tag)
    else:
        try:
            release = publisher.api(source, '/tags/' + tag)
        except publisher.PublicationError as error:
            if 'HTTP 404' not in str(error):
                raise
            release = None
    if release is not None:
        if not resume or release.get('name') != f'MyScreenDraw {tag}' or release.get('body') != notes:
            raise publisher.PublicationError('Existing release differs; refusing overwrite')
        state = beta_state(source, release)
    else:
        body = dict(tag_name=tag, target_commitish=commit, name=f'MyScreenDraw {tag}', body=notes, prerelease=True)
        if source == 'github':
            body.update(draft=True, make_latest='false')
        else:
            body['release_status'] = 'pre'
        release = publisher.api(source, method='POST', body=body)
        state = beta_state(source, release)
        if state != ('staged' if source == 'github' else 'public'):
            raise publisher.PublicationError('Beta provider state is not confirmed')
    read = lambda: publisher.api(source, '/' + str(release['id'])) if source == 'github' else publisher.api(source, '/tags/' + tag)
    for file in files:
        publisher.verify_frozen_file(file, frozen[file])
        found = [a for a in publisher.attachments(source, release) if a.get('name') == file.name]
        if not found:
            if state != 'staged' and source != 'gitcode':
                raise publisher.PublicationError('Cannot add assets to an already public beta')
            upload_bytes(source, release, tag, file)
            release = read()
        publisher.verify_attachment(source, release, tag, file, public=state == 'public', expected=frozen[file])
    verify_beta(root, directory, commit)
    for file in files:
        publisher.verify_frozen_file(file, frozen[file])
    if source == 'github' and state == 'staged':
        release = publisher.api(source, '/' + str(release['id']), method='PATCH',
                                body=dict(prerelease=True, draft=False, make_latest='false'))
    if beta_state(source, release) != 'public':
        raise publisher.PublicationError('Published beta state not confirmed')
    for file in files:
        publisher.verify_attachment(source, release, tag, file, public=True, expected=frozen[file])
    verify_downloaded_manifest(archive, verify_descriptor(descriptor.read_bytes(), tag, archive.name))
    return {'source': source, 'tag': tag, 'release_id': release.get('id', tag), 'prerelease': True,
            'public_attachments_verified': True, 'commit': commit, 'zip_sha256': receipt['zip_sha256']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('seal', 'verify', 'publish'))
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--directory', required=True, type=Path)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--candidate', type=Path)
    parser.add_argument('--report', action='append', type=Path, default=[])
    parser.add_argument('--source', choices=tuple(SOURCES))
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args()
    if args.mode == 'seal':
        if args.candidate is None:
            parser.error('--candidate required')
        result = seal(args.root, args.candidate, args.directory, args.commit, args.report)
    elif args.mode == 'verify':
        result = verify_beta(args.root, args.directory, args.commit)
    else:
        if args.source is None:
            parser.error('--source required')
        result = publish(args.root, args.directory, args.commit, args.source, args.resume)
    print(json.dumps(result, sort_keys=True), flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print('Beta release stopped: ' + (str(error) if isinstance(error, (ValueError, publisher.PublicationError))
                                        else type(error).__name__), file=sys.stderr)
        raise SystemExit(1)
