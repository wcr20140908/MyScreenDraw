# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the actual process token. No elevation, token replacement or policy edits."""
import ctypes
import sys
from ctypes import wintypes


def is_enabled():
    """Return True/False for TokenUIAccess, or None if it cannot be queried."""
    if sys.platform != 'win32':
        return None
    token = wintypes.HANDLE()
    try:
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        advapi = ctypes.WinDLL('advapi32', use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                           ctypes.POINTER(wintypes.HANDLE)]
        advapi.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                              wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), 0x0008, ctypes.byref(token)):
            return None
        enabled, needed = wintypes.DWORD(), wintypes.DWORD()
        if not advapi.GetTokenInformation(token, 26, ctypes.byref(enabled),
                                         ctypes.sizeof(enabled), ctypes.byref(needed)):
            return None
        return bool(enabled.value)
    except (OSError, AttributeError):
        return None
    finally:
        if token.value:
            kernel.CloseHandle(token)
