# SPDX-License-Identifier: GPL-3.0-or-later
"""Create the portable release ZIP with a fixed deflate implementation and level."""
import argparse
import os
from pathlib import Path
import shutil
import stat
import sys
import uuid
import zipfile
import zlib


EXPECTED_PYTHON = (3, 11)
EXPECTED_ZLIB = '1.3.1'
COMPRESSION_LEVEL = 9
ARCHIVE_TIMESTAMP = (1980, 1, 1, 0, 0, 0)


def _assert_compressor_version():
    if sys.version_info[:2] != EXPECTED_PYTHON:
        raise RuntimeError(
            f'portable ZIP requires Python {EXPECTED_PYTHON[0]}.{EXPECTED_PYTHON[1]}')
    if zlib.ZLIB_VERSION != EXPECTED_ZLIB or zlib.ZLIB_RUNTIME_VERSION != EXPECTED_ZLIB:
        raise RuntimeError(
            f'portable ZIP requires zlib runtime {EXPECTED_ZLIB}; found '
            f'{zlib.ZLIB_VERSION}/{zlib.ZLIB_RUNTIME_VERSION}')


def _is_reparse(info):
    return bool(getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def create_archive(source, output, excludes=()):
    _assert_compressor_version()
    source = Path(source).resolve()
    output = Path(output).resolve()
    if not source.is_dir():
        raise ValueError('archive source must be a directory')
    if output == source or source in output.parents:
        raise ValueError('archive output must be outside source')
    if output.exists():
        raise ValueError('archive output already exists')
    excluded = frozenset(excludes)
    if any(not name or Path(name).name != name or name in {'.', '..'} for name in excluded):
        raise ValueError('archive exclusions must be top-level names')

    files = []
    for path in source.rglob('*'):
        relative = path.relative_to(source)
        if relative.parts[0] in excluded:
            continue
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or _is_reparse(info):
            raise ValueError(f'archive source contains a link: {relative.as_posix()}')
        if path.is_file():
            files.append((relative.as_posix(), path))
        elif not path.is_dir():
            raise ValueError(f'archive source contains a special file: {relative.as_posix()}')
    if not files:
        raise ValueError('archive source has no files')
    files.sort(key=lambda item: (item[0].casefold(), item[0]))

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with zipfile.ZipFile(
                temporary, 'x', compression=zipfile.ZIP_DEFLATED,
                compresslevel=COMPRESSION_LEVEL, allowZip64=True) as archive:
            for relative, path in files:
                member = zipfile.ZipInfo(relative, date_time=ARCHIVE_TIMESTAMP)
                member.compress_type = zipfile.ZIP_DEFLATED
                member._compresslevel = COMPRESSION_LEVEL
                member.create_system = 3
                member.external_attr = (stat.S_IFREG | 0o644) << 16
                with path.open('rb') as source_file, archive.open(
                        member, 'w', force_zip64=path.stat().st_size >= zipfile.ZIP64_LIMIT) as target:
                    shutil.copyfileobj(source_file, target, length=1024 * 1024)
        os.replace(temporary, output)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--exclude', action='append', default=[])
    args = parser.parse_args(argv)
    create_archive(args.source, args.output, args.exclude)


if __name__ == '__main__':
    main()
