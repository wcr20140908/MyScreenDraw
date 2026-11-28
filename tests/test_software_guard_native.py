"""Mocked file/metadata contracts; the one Windows smoke reads ONLY this Python EXE."""
import ctypes
import hashlib
import os
import sys
from ctypes import wintypes as w

import pytest
import software_guard as guard
import software_guard_integration as integration


def file_backend():
    n = guard._CtypesWin32.__new__(guard._CtypesWin32)
    n.w = w
    class FileInfo(ctypes.Structure):
        _fields_ = [('dwFileAttributes', ctypes.c_uint32)]
    n.FileInfo = FileInfo
    opened, closed = {}, []
    def file(*args):
        handle = len(opened) + 100
        opened[handle] = args
        return handle
    def info(handle, pointer):
        pointer._obj.dwFileAttributes = 0x10 if opened[handle][1] == 0x80 else 0x80
        return 1
    def final(handle, buffer, size, flags):
        buffer.value = chr(92) * 2 + '?' + chr(92) + opened[handle][0]
        return len(buffer.value)
    n._file, n._file_info, n._final_path, n._close = file, info, final, closed.append
    return n, opened, closed


def test_locked_image_retains_file_and_ancestors_until_cleanup():
    n, opened, closed = file_backend()
    with n.locked_image(r'C:\Teaching\EasiNote.exe') as handle:
        assert len(opened) == 3
        assert not closed
        assert handle.image_path == r'C:\Teaching\EasiNote.exe'
        # CreateFileW: share mode, creation disposition, flags, template handle.
        assert all(args[2] == 1 and args[4] == 3 and args[5] & 0x200000
                   and args[6] is None for args in opened.values())
        assert all(opened[h][5] & 0x02000000 for h in handle.image_locks)
        assert not opened[handle.image_file][5] & 0x02000000
        assert len(handle.image_locks) == 2
    assert closed == [102, 101, 100]
    n.close(handle)
    assert closed == [102, 101, 100]  # idempotent, never double-close a reused handle


@pytest.mark.parametrize('phase', ['hash', 'metadata', 'product'])
def test_selection_closes_exact_native_file_and_directory_handles_on_error(monkeypatch, phase):
    n, opened, closed = file_backend()
    calls = []
    def hash_file(handle):
        assert handle == 102 and not closed
        calls.append('hash')
        if phase == 'hash': raise guard.NativeProcessError(13)
        return 'a' * 64
    def metadata(path, digest):
        assert not closed and path == r'C:\Teaching\EasiNote.exe'
        calls.append('metadata')
        if phase == 'metadata': raise guard.NativeProcessError(13)
        return guard.ProductIdentity('Wrong product', 'Vendor', '5.2.1', 'EasiNote.exe', digest)
    n._hash, n._metadata = hash_file, metadata
    monkeypatch.setattr(integration, '_CtypesWin32', lambda: n)
    with pytest.raises((guard.NativeProcessError, ValueError)):
        integration.inspect_selected_executable('seewo_whiteboard5', r'C:\Teaching\EasiNote.exe')
    assert closed == [102, 101, 100]


def test_canonical_alias_fails_and_closes_all_retained_handles():
    n, opened, closed = file_backend()
    def alias(handle, buffer, size, flags):
        buffer.value = r'\?\C:\Other\EasiNote.exe'
        return len(buffer.value)
    n._final_path = alias
    with pytest.raises((guard.NativeProcessError, ValueError)):
        with n.locked_image(r'C:\Teaching\EasiNote.exe'):
            pytest.fail('alias must not bind')
    assert closed == [102, 101, 100]


def test_reparse_ancestor_is_refused_without_opening_executable():
    n, opened, closed = file_backend()
    def reparse(handle, pointer):
        pointer._obj.dwFileAttributes = 0x410
        return 1
    n._file_info = reparse
    with pytest.raises(guard.NativeProcessError):
        with n.locked_image(r'C:\Teaching\EasiNote.exe'):
            pytest.fail('reparse must not bind')
    assert len(opened) == 1 and closed == [100]


def test_name_filter_runs_before_opening_hashing_or_locking_unrelated_images():
    n, opened, closed = file_backend()
    def image(handle, flags, buffer, size):
        buffer.value = r'C:\Other\msedgewebview2.exe'
        return 1
    n._image = image
    with pytest.raises(guard.NativeProcessError):
        n._bind_image(guard._ProcessHandle(123))
    assert not opened and not closed


@pytest.mark.parametrize('offset,length', [(-1, 4), (1, 32), (0, 0), (32, 1)])
def test_version_resource_spans_are_bounded_before_dereference(offset, length):
    buffer = ctypes.create_string_buffer(32)
    with pytest.raises(guard.NativeProcessError):
        guard._CtypesWin32._resource_span(buffer, ctypes.c_void_p(ctypes.addressof(buffer) + offset), length)


def test_malformed_translation_pointer_is_rejected():
    n, opened, closed = file_backend()
    n._version_size = lambda *a: 128
    n._version_read = lambda *a: 1
    def query(buffer, key, pointer, length):
        pointer._obj.value = ctypes.addressof(buffer) + 128
        length._obj.value = 4
        return 1
    n._version_query = query
    with pytest.raises(guard.NativeProcessError):
        n._metadata(r'C:\Teaching\EasiNote.exe', 'a' * 64)


@pytest.mark.skipif(os.name != 'nt', reason='read-only Win32 smoke')
def test_actual_ctypes_signatures_and_own_executable_readonly():
    n = guard._CtypesWin32()
    assert n._file.restype == w.HANDLE
    assert n._open.restype == w.HANDLE
    assert n._close.argtypes == [w.HANDLE]
    # LARGE_INTEGER distance is passed by value; the optional output is a pointer.
    assert n._seek.argtypes == [w.HANDLE, ctypes.c_longlong, ctypes.c_void_p, w.DWORD]
    assert ctypes.sizeof(n.FileInfo) == 52
    assert ctypes.sizeof(n.ProcessEntry) == (568 if ctypes.sizeof(ctypes.c_void_p) == 8 else 556)
    assert n.current_principal().pid == os.getpid()
    # Does not inspect/terminate any unrelated process, and never enables guard.
    with n.locked_image(sys.executable) as handle:
        digest = n._hash(handle.image_file)
        assert digest == hashlib.sha256(open(sys.executable, 'rb').read()).hexdigest()
        product = n._metadata(handle.image_path, digest)
        # Windows venv redirectors retain py.exe in their version resources.
        assert product.original_filename.casefold() in {'python.exe', 'py.exe'}
        assert product.sha256 == digest
    assert handle.image_file is None and not handle.image_locks
