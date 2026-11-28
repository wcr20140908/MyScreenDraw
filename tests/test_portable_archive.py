# SPDX-License-Identifier: GPL-3.0-or-later
"""Behavioral tests for the fixed portable ZIP compressor."""
import subprocess
import sys
from pathlib import Path
import zipfile
import os

import pytest

import portable_archive


ROOT = Path(__file__).resolve().parents[1]


def test_portable_archive_uses_deflate_and_excludes_mutable_directories(tmp_path):
    source = tmp_path / 'portable source'
    source.mkdir()
    (source / 'MyScreenDraw.exe').write_bytes(b'MZ' + b'compressible payload' * 100)
    internal = source / '_internal'
    internal.mkdir()
    (internal / 'library.dll').write_bytes(b'library payload' * 100)
    for excluded in ('data', 'exports'):
        directory = source / excluded
        directory.mkdir()
        (directory / 'private.txt').write_text('must not ship', encoding='utf-8')
    output = tmp_path / 'candidate.zip'

    result = subprocess.run(
        [sys.executable, '-B', str(ROOT / 'portable_archive.py'),
         '--source', str(source), '--output', str(output),
         '--exclude', 'data', '--exclude', 'exports'],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    with zipfile.ZipFile(output) as archive:
        assert archive.namelist() == ['_internal/library.dll', 'MyScreenDraw.exe']
        assert all(info.compress_type == zipfile.ZIP_DEFLATED for info in archive.infolist())
        assert archive.read('MyScreenDraw.exe').startswith(b'MZ')


def test_portable_archive_refuses_output_inside_source(tmp_path):
    source = tmp_path / 'portable'
    source.mkdir()
    (source / 'MyScreenDraw.exe').write_bytes(b'MZ')
    output = source / 'candidate.zip'

    result = subprocess.run(
        [sys.executable, '-B', str(ROOT / 'portable_archive.py'),
         '--source', str(source), '--output', str(output)],
        capture_output=True, text=True,
    )
    assert result.returncode != 0
    assert not output.exists()


def test_portable_archive_rejects_unpinned_zlib_runtime(tmp_path, monkeypatch):
    source = tmp_path / 'portable'
    source.mkdir()
    (source / 'MyScreenDraw.exe').write_bytes(b'MZ')
    output = tmp_path / 'candidate.zip'
    monkeypatch.setattr(portable_archive.zlib, 'ZLIB_RUNTIME_VERSION', 'unexpected')

    with pytest.raises(RuntimeError, match='zlib runtime'):
        portable_archive.create_archive(source, output)
    assert not output.exists()


def test_portable_archive_is_byte_reproducible_for_same_tree(tmp_path):
    source = tmp_path / 'portable'
    source.mkdir()
    (source / 'MyScreenDraw.exe').write_bytes(b'MZ' + b'payload' * 100)
    first = tmp_path / 'first.zip'
    second = tmp_path / 'second.zip'

    portable_archive.create_archive(source, first)
    os.utime(source / 'MyScreenDraw.exe', (1_900_000_000, 1_900_000_000))
    portable_archive.create_archive(source, second)

    assert first.read_bytes() == second.read_bytes()
