# SPDX-FileCopyrightText: MyScreenDraw contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Show and hide an on-screen keyboard, so the text box can be filled without hardware keys.

Why use an OS keyboard rather than drawing our own alphanumeric pad: TabTip
already carries every IME, all 8 UI languages, handwriting recognition and emoji.
Re-implementing that would be strictly worse. We only add the part it lacks --
maths and Greek symbols -- in our own panel above it.

Two backends, because neither covers every machine:

* **TabTip** -- the modern touch keyboard. Preferred where it actually appears,
  which in practice means machines with a touch digitizer.
* **osk.exe** -- the classic On-Screen Keyboard. Ancient, but it shows up on any
  desktop and sends real WM_KEYDOWN/WM_CHAR to the focused window, which is all
  we need. Selected up front on machines without a touch digitizer, not as an
  automatic second launch when the touch pane is slow.

Three Windows details drive the shape of this module; all three were found the
hard way, and getting any of them wrong makes the keyboard button do nothing:

1. **Neither exe can be started with CreateProcess.** Both TabTip.exe and osk.exe
   are marked as requiring elevation, so ``subprocess.Popen`` fails outright with
   ``WinError 740`` in a normal user session. ``ShellExecuteEx`` is the launcher
   that works, because it goes through the shell's UAC path. 5.3.0 and 5.3.1 used
   Popen, so this half never worked at all. 5.4.0 switched from ``ShellExecuteW``
   to ``ShellExecuteExW`` for one reason: it hands back a process handle, so we can
   record the PID we started and, at exit, close exactly the keyboard we opened --
   and not one the user already had up.
2. **ITipInvocation is only registered while TabTip.exe is already running.**
   ``CoCreateInstance`` returns ``REGDB_E_CLASSNOTREG`` (0x80040154) otherwise. So
   the COM call cannot bootstrap the keyboard -- the process has to be up first.
   Combined with (1) this produced a deadlock that hid behind session state: if
   something else had started TabTip earlier in the login session the button
   worked, and after a reboot the identical build failed every time.
3. **On Windows 10 1809+ the visible keyboard is not the window you would guess.**
   ``IPTip_Main_Window`` still exists but is a stub with a ``0,0,0,0`` rect; the
   real surface belongs to ``TextInputHost.exe`` and is a ``CoreWindow`` that is
   *DWM-cloaked* rather than hidden when down. Checking ``IsWindowVisible`` on the
   stub therefore reports "not visible" forever, which also silently broke the
   panel's keep-clear-of-the-keyboard logic.

Everything here is best-effort: a classroom PC may have the tablet input service
disabled by policy, so every entry point reports success as a bool (or None) and
never raises.
"""
from __future__ import annotations

import ctypes
import os
import sys
import time
from ctypes import wintypes

TABTIP_PATHS = (
    r"C:\Program Files\Common Files\microsoft shared\ink\TabTip.exe",
    r"C:\Program Files\Common Files\Microsoft Shared\ink\TabTip.exe",
)
OSK_PATHS = (
    r"C:\Windows\System32\osk.exe",
    # A 32-bit process sees System32 redirected to SysWOW64, where osk.exe is
    # absent; Sysnative is the un-redirected door back to the real System32.
    r"C:\Windows\Sysnative\osk.exe",
)

TABTIP_WINDOW_CLASS = "IPTip_Main_Window"
TABTIP_CORE_CLASS = "Windows.UI.Core.CoreWindow"
TABTIP_CORE_TITLE = "Microsoft Text Input Application"
OSK_WINDOW_CLASS = "OSKMainClass"

# ITipInvocation: {4CE576FA-83DC-4F88-951C-9D0782B4E376}
# IID_ITipInvocation: {37c994e7-432b-4834-a2f7-dce1f13b834b}
_CLSID_UIHostNoLaunch = "{4CE576FA-83DC-4F88-951C-9D0782B4E376}"
_IID_ITipInvocation = "{37c994e7-432b-4834-a2f7-dce1f13b834b}"

CLSCTX_LOCAL_SERVER = 0x4
WM_SYSCOMMAND = 0x0112
SC_CLOSE = 0xF060
SW_SHOWNOACTIVATE = 4
DWMWA_CLOAKED = 14
SM_DIGITIZER = 94
SM_MAXIMUMTOUCHES = 95

SEE_MASK_NOCLOSEPROCESS = 0x00000040
SEE_MASK_FLAG_NO_UI = 0x00000400
WAIT_TIMEOUT = 0x00000102

LAUNCH_SETTLE_S = 0.6
REQUEST_TIMEOUT_S = 5.8

# Keep the ShellExecute process handles. A PID alone may later belong to a
# different process; close windows only for still-live handles we acquired.
_owned_processes = {}

# Monotonic deadline for a COM toggle owed to a TabTip we just launched, or None.
# See show_tabtip(): the settle time is waited out by pump() on the caller's
# timer instead of by sleeping on the UI thread.
_toggle_due_at = None
_target_hwnd = 0
_input_pane_wait = False
_input_pane_expires = 0.
_osk_wait = False
_tabtip_focus_wait = False
_osk_launched_until = 0.
_accepted_pane_hwnd = 0


def _at_target(hwnd):
    if not hwnd:
        return False
    try:
        user = ctypes.windll.user32
        user.GetForegroundWindow.restype = wintypes.HWND
        user.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        user.GetAncestor.restype = wintypes.HWND
        user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user.GetWindowThreadProcessId.restype = wintypes.DWORD
        foreground = user.GetForegroundWindow()
        owner = wintypes.DWORD()
        root = user.GetAncestor(hwnd, 2)
        return bool(root and foreground and root == user.GetAncestor(foreground, 2)
                    and user.GetWindowThreadProcessId(root, ctypes.byref(owner))
                    and owner.value == os.getpid())
    except (OSError, AttributeError, ValueError):
        return False


def set_target_window(hwnd):
    """Bind a request to the actual focused editor window, never the desktop."""
    global _target_hwnd
    _target_hwnd = int(hwnd or 0)


def _com_method(interface, slot, result, *arguments):
    table = ctypes.cast(interface, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))
    return ctypes.WINFUNCTYPE(result, ctypes.c_void_p, *arguments)(table[0][slot])


def _release(interface):
    if interface:
        _com_method(interface, 2, ctypes.c_ulong)(interface)


def _try_show_input_pane(hwnd, *, showing=True):
    """Request the Windows pane. None means the modern API is unavailable."""
    if not hwnd:
        return None
    if not launch_allowed():
        return False
    if (os.environ.get('MYSCREENDRAW_NO_KEYBOARD') == '1' or
            os.environ.get('QT_QPA_PLATFORM', '').split(':')[0] == 'offscreen'):
        return False
    if showing and not _at_target(hwnd):
        return False
    factory, pane, name = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    initialized = False
    try:
        api = ctypes.WinDLL('combase')
        api.RoInitialize.argtypes = [ctypes.c_uint]
        api.RoInitialize.restype = ctypes.c_long
        result = api.RoInitialize(0)  # UI thread STA; tolerate existing MTA.
        initialized = result >= 0
        if not initialized and result != -2147417850:  # RPC_E_CHANGED_MODE
            return False
        api.WindowsCreateString.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p)]
        api.WindowsCreateString.restype = ctypes.c_long
        runtime_class = 'Windows.UI.ViewManagement.InputPane'
        if api.WindowsCreateString(runtime_class, len(runtime_class), ctypes.byref(name)) < 0:
            return False
        api.RoGetActivationFactory.argtypes = [ctypes.c_void_p, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)]
        api.RoGetActivationFactory.restype = ctypes.c_long
        interop = _guid('{75CF2C57-9195-4931-8332-F0B409E916AF}')
        if api.RoGetActivationFactory(name, ctypes.byref(interop), ctypes.byref(factory)) < 0:
            return None
        pane2 = _guid('{8A6B3F26-7090-4793-944C-C3F2CDE26276}')
        get_for_window = _com_method(factory, 6, ctypes.c_long, wintypes.HWND,
                                    ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p))
        if get_for_window(factory, wintypes.HWND(hwnd), ctypes.byref(pane2), ctypes.byref(pane)) < 0:
            return False
        accepted = ctypes.c_ubyte()
        request = _com_method(pane, 6 if showing else 7, ctypes.c_long, ctypes.POINTER(ctypes.c_ubyte))
        return request(pane, ctypes.byref(accepted)) >= 0 and bool(accepted.value)
    except (OSError, AttributeError, ValueError):
        return False
    finally:
        _release(pane)
        _release(factory)
        if name:
            api.WindowsDeleteString.argtypes = [ctypes.c_void_p]
            api.WindowsDeleteString.restype = ctypes.c_long
            api.WindowsDeleteString(name)
        if initialized:
            api.RoUninitialize()


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]


class _SHELLEXECUTEINFOW(ctypes.Structure):
    """ShellExecuteExW's parameter block.

    Used in preference to plain ShellExecuteW for one reason: with
    SEE_MASK_NOCLOSEPROCESS it hands back a process handle, which is the only way
    to learn the PID of the keyboard we just started. Without that PID, shutdown
    cannot tell our keyboard apart from one the user opened themselves.
    """
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("fMask", ctypes.c_ulong),
        ("hwnd", wintypes.HWND),
        ("lpVerb", wintypes.LPCWSTR),
        ("lpFile", wintypes.LPCWSTR),
        ("lpParameters", wintypes.LPCWSTR),
        ("lpDirectory", wintypes.LPCWSTR),
        ("nShow", ctypes.c_int),
        ("hInstApp", wintypes.HINSTANCE),
        ("lpIDList", ctypes.c_void_p),
        ("lpClass", wintypes.LPCWSTR),
        ("hkeyClass", ctypes.c_void_p),
        ("dwHotKey", wintypes.DWORD),
        ("hIcon", ctypes.c_void_p),
        ("hProcess", wintypes.HANDLE),
    ]


def _guid(text):
    guid = _GUID()
    ole32 = ctypes.windll.ole32
    ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(guid))
    return guid


def _first_existing(paths):
    for path in paths:
        try:
            if os.path.exists(path):
                return path
        except Exception:
            continue
    return None


def available():
    """True if some on-screen keyboard looks usable on this machine."""
    if not sys.platform.startswith("win"):
        return False
    return bool(_first_existing(TABTIP_PATHS) or _first_existing(OSK_PATHS))


def has_touch():
    """Whether this machine reports a touch digitizer.

    Windows suppresses TabTip on plain desktops, so this decides which backend to
    reach for first -- and lets the UI say *why* rather than just "unavailable".
    """
    try:
        user32 = ctypes.windll.user32
        if user32.GetSystemMetrics(SM_MAXIMUMTOUCHES) > 0:
            return True
        # NID_READY/NID_MULTI_INPUT can describe a pen-only digitizer.
        # Only integrated/external TOUCH indicates a touch keyboard candidate.
        return bool(user32.GetSystemMetrics(SM_DIGITIZER) & 0x03)
    except Exception:
        return False


def _is_cloaked(hwnd):
    """DWM cloaking: the modern way a shell window is 'not really there'."""
    try:
        value = ctypes.c_int(0)
        result = ctypes.windll.dwmapi.DwmGetWindowAttribute(
            wintypes.HWND(hwnd), DWMWA_CLOAKED, ctypes.byref(value), 4)
        if result != 0:
            return False
        return value.value != 0
    except Exception:
        return False


def _window_rect(hwnd):
    try:
        rect = wintypes.RECT()
        if not ctypes.windll.user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect)):
            return None
        return (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
    except Exception:
        return None


def _showing(hwnd):
    """A window counts as showing only if it is visible, uncloaked and has area.

    All three matter: the TabTip stub passes the first test but has no area, and
    the TextInputHost CoreWindow passes the first two while cloaked.
    """
    if not hwnd:
        return False
    try:
        if not ctypes.windll.user32.IsWindowVisible(hwnd):
            return False
    except Exception:
        return False
    if _is_cloaked(hwnd):
        return False
    rect = _window_rect(hwnd)
    return bool(rect and rect[2] > 0 and rect[3] > 0)


def _find(window_class, title=None):
    try:
        find = ctypes.windll.user32.FindWindowW
        find.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        find.restype = wintypes.HWND
        return find(window_class, title) or 0
    except Exception:
        return 0


def _find_all(window_class, title=None):
    """Find every matching surface, including hidden shell-owned duplicates.

    TextInputHost can keep more than one CoreWindow with the same title. The
    first one returned by FindWindowW need not be the visible input surface.
    EnumWindows omits some shell surfaces, so walk FindWindowExW instead.
    """
    found = []
    first = _find(window_class, title)
    if first:
        found.append(first)
    try:
        find = ctypes.windll.user32.FindWindowExW
        find.argtypes = [wintypes.HWND, wintypes.HWND,
                         wintypes.LPCWSTR, wintypes.LPCWSTR]
        find.restype = wintypes.HWND
        previous = first
        while True:
            hwnd = find(None, previous, window_class, title) or 0
            if not hwnd or hwnd in found:
                break
            found.append(hwnd)
            previous = hwnd
    except Exception:
        pass
    return found


def _candidates():
    """(backend, hwnd) for every keyboard window that currently exists."""
    found = []
    for name, cls, title in (
        ("tabtip", TABTIP_CORE_CLASS, TABTIP_CORE_TITLE),
        ("tabtip", TABTIP_WINDOW_CLASS, None),
        ("osk", OSK_WINDOW_CLASS, None),
    ):
        found.extend((name, hwnd) for hwnd in _find_all(cls, title))
    return found


def backend():
    """Which keyboard is on screen right now: 'tabtip', 'osk' or None."""
    global _osk_launched_until
    for name, hwnd in _candidates():
        if _showing(hwnd):
            if name == 'osk':
                # Visibility ends the outstanding launch. After the user
                # dismisses it, a fresh request must be able to open it again.
                _osk_launched_until = 0.
            return name
    return None


def is_visible():
    """Whether any on-screen keyboard is actually occupying screen space."""
    return backend() is not None


def tabtip_running():
    """Whether TabTip.exe is up -- the precondition for ITipInvocation existing."""
    return bool(_find(TABTIP_WINDOW_CLASS) or _find(TABTIP_CORE_CLASS, TABTIP_CORE_TITLE))


def launch_allowed():
    """Whether this process may spawn a keyboard onto the real screen.

    A keyboard is a system-wide window: it lands on the user's actual display no
    matter how headless *we* are. The test suite runs on the offscreen platform
    precisely so it cannot disturb the screen, so launching there would break that
    promise -- and a real keyboard's rect would also fight the fake ones the panel
    placement tests inject. MYSCREENDRAW_NO_KEYBOARD=1 is the explicit override.
    """
    if os.environ.get("MYSCREENDRAW_NO_KEYBOARD") == "1":
        return False
    return os.environ.get("QT_QPA_PLATFORM", "").lower() != "offscreen"


def _shell_execute(path):
    """Launch via the shell and retain the process handle when supplied."""
    if not launch_allowed():
        return False
    try:
        info = _SHELLEXECUTEINFOW()
        info.cbSize = ctypes.sizeof(_SHELLEXECUTEINFOW)
        info.fMask = SEE_MASK_NOCLOSEPROCESS | SEE_MASK_FLAG_NO_UI
        info.lpVerb = "open"
        info.lpFile = path
        info.nShow = SW_SHOWNOACTIVATE
        if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(info)):
            return False
        handle = info.hProcess
        if handle:
            _remember_process(handle)
        return True
    except Exception:
        return False


def _invoke_com():
    """Ask the shell to toggle the touch keyboard through ITipInvocation."""
    if not launch_allowed():
        return False
    try:
        ole32 = ctypes.windll.ole32
    except Exception:
        return False
    initialized = False
    interface = ctypes.c_void_p()
    try:
        result = ole32.CoInitialize(None)
        initialized = result >= 0
        if not initialized and result != -2147417850:
            return False
    except Exception:
        return False
    try:
        ole32.CoCreateInstance.argtypes = [ctypes.POINTER(_GUID), ctypes.c_void_p,
            ctypes.c_ulong, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)]
        ole32.CoCreateInstance.restype = ctypes.c_long
        result = ole32.CoCreateInstance(
            ctypes.byref(_guid(_CLSID_UIHostNoLaunch)), None, CLSCTX_LOCAL_SERVER,
            ctypes.byref(_guid(_IID_ITipInvocation)), ctypes.byref(interface))
        if result < 0 or not interface:
            return False
        # vtable slot 3 is Toggle(HWND) -- slots 0..2 are the IUnknown methods.
        vtable = ctypes.cast(interface, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))
        toggle_address = vtable[0][3]
        toggle = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p)(toggle_address)
        get_foreground = ctypes.windll.user32.GetForegroundWindow
        get_foreground.restype = wintypes.HWND
        target = _target_hwnd or get_foreground()
        return toggle(interface, ctypes.c_void_p(target)) >= 0
    except Exception:
        return False
    finally:
        try:
            _release(interface)
            if initialized:
                ole32.CoUninitialize()
        except Exception:
            pass


def _ask_input_pane(hwnd):
    global _accepted_pane_hwnd
    accepted = _try_show_input_pane(hwnd)
    if accepted is True:
        _accepted_pane_hwnd = hwnd
    return accepted


def show_tabtip(*, adopt_visible=True):
    """Use the idempotent Windows input pane, or one legacy request if absent."""
    global _input_pane_wait, _input_pane_expires, _tabtip_focus_wait
    if is_visible():
        return adopt_visible
    if toggle_pending():
        return True
    if _target_hwnd and not _at_target(_target_hwnd):
        _tabtip_focus_wait = True
        _input_pane_expires = time.monotonic() + REQUEST_TIMEOUT_S
        _owe_toggle()
        return True
    if _ask_input_pane(_target_hwnd) is not None:
        _input_pane_wait = True
        _input_pane_expires = time.monotonic() + REQUEST_TIMEOUT_S
        _owe_toggle()
        return True
    # Legacy TabTip needs its process and COM server before a single Toggle.
    # Do not fall back to this when the modern pane is present but not yet visible.
    if not tabtip_running():
        path = _first_existing(TABTIP_PATHS)
        if path and _shell_execute(path):
            _owe_toggle()
            return True
        return False
    return _invoke_com()


def _owe_toggle():
    """Record that a COM toggle is due once the launched process is ready."""
    global _toggle_due_at
    _toggle_due_at = time.monotonic() + LAUNCH_SETTLE_S


def _forget_toggle():
    """Drop any owed toggle. Called whenever the keyboard is dismissed.

    Without this a toggle owed from an earlier request would fire after the user
    closed the panel and pop the keyboard back onto their screen.
    """
    global _toggle_due_at, _input_pane_wait, _osk_wait, _tabtip_focus_wait
    _toggle_due_at = None
    _input_pane_wait = _osk_wait = _tabtip_focus_wait = False


def toggle_pending():
    """Whether a deferred TabTip toggle is still owed."""
    return _toggle_due_at is not None


def cancel_pending():
    """Drop an owed toggle without touching any window.

    For callers that stop wanting a keyboard before it arrived -- closing the text
    panel, say. Issuing the toggle at that point would raise a keyboard onto a UI
    that no longer has anywhere to put the characters.
    """
    was_owed = _toggle_due_at is not None
    _forget_toggle()
    return was_owed


def pump():
    """Issue any owed TabTip toggle. Cheap when idle; safe to call on a timer.

    Returns True if a toggle was issued by this call. Replaces the blocking wait
    that used to sit inside :func:`show_tabtip`.
    """
    if _toggle_due_at is None:
        return False
    if not launch_allowed() or is_visible():
        _forget_toggle()
        return False
    now = time.monotonic()
    if _input_pane_wait or _osk_wait or _tabtip_focus_wait:
        if now >= _input_pane_expires:
            _forget_toggle()
            return False
        if _target_hwnd and not _at_target(_target_hwnd):
            return False
        if _osk_wait or _tabtip_focus_wait:
            resume = show_osk if _osk_wait else show_tabtip
            _forget_toggle()
            return resume()
        if now < _toggle_due_at:
            return False
        # TryShow is idempotent. A late pane must never be followed by Toggle.
        _owe_toggle()
        return bool(_ask_input_pane(_target_hwnd))
    if _target_hwnd and not _at_target(_target_hwnd):
        if now >= _toggle_due_at:
            _forget_toggle()
        return False
    if not tabtip_running() and now < _toggle_due_at:
        return False
    _forget_toggle()
    return _invoke_com()


def show_osk(*, adopt_visible=True):
    """Request the classic keyboard only once its editor can accept characters."""
    global _osk_wait, _input_pane_expires, _osk_launched_until
    if is_visible():
        return adopt_visible
    if toggle_pending() or time.monotonic() < _osk_launched_until:
        return True
    path = _first_existing(OSK_PATHS)
    if not path:
        return False
    if _target_hwnd and not _at_target(_target_hwnd):
        _osk_wait = True
        _input_pane_expires = time.monotonic() + REQUEST_TIMEOUT_S
        _owe_toggle()
        return True
    if not _shell_execute(path):
        return False
    # ShellExecute returns before OSK has a window. Reopening another editor
    # in this interval must adopt the launch, even if it cancelled its timers.
    _osk_launched_until = time.monotonic() + REQUEST_TIMEOUT_S
    return True


def _window_pid(hwnd):
    try:
        pid = wintypes.DWORD()
        proc = ctypes.windll.user32.GetWindowThreadProcessId
        proc.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        proc.restype = wintypes.DWORD
        return pid.value if proc(wintypes.HWND(hwnd), ctypes.byref(pid)) else 0
    except (OSError, AttributeError, ValueError):
        return 0


def hide_owned_osk():
    """Do not close a classic accessibility keyboard started outside the app."""
    global _osk_launched_until
    if not hide_backend('osk', owned_only=True):
        return False
    # Late cleanup may see and close OSK before backend() ever sees it.
    _osk_launched_until = 0.
    return True


def hide_backend(name, *, owned_only=False):
    """Close one specific backend, leaving the other alone."""
    if not launch_allowed():
        return False
    ours = launched_pids() if owned_only else None
    if owned_only and not ours:
        return False
    candidates = [(found, hwnd) for found, hwnd in _candidates()
                  if found == name and (ours is None or _window_pid(hwnd) in ours)]
    visible = [hwnd for _found, hwnd in candidates if _showing(hwnd)]
    if not visible:
        return False
    # SC_CLOSE is handled by the legacy IPTip controller even when TextInputHost
    # owns the visible surface. Its controller can be hidden or have zero area.
    targets = list(visible)
    if name == "tabtip":
        targets.extend(hwnd for hwnd in _find_all(TABTIP_WINDOW_CLASS)
                       if hwnd not in targets and (ours is None or _window_pid(hwnd) in ours))
    closed = False
    for hwnd in targets:
        try:
            if ctypes.windll.user32.PostMessageW(
                    wintypes.HWND(hwnd), WM_SYSCOMMAND, SC_CLOSE, 0):
                closed = True
        except Exception:
            continue
    return closed


def enforce_single(keep):
    """Guarantee at most one keyboard is on screen: close everything but `keep`.

    Two keyboards at once is unusable in a classroom -- the reported symptom was
    TabTip flashing up, vanishing, and osk arriving in its place. Whichever
    backend won, the other one must be gone.
    """
    closed = []
    for name in ("tabtip", "osk"):
        if name == keep:
            continue
        if hide_backend(name):
            closed.append(name)
    return closed


def request(prefer=None):
    """Return the family requested or already in flight, not a borrowed window."""
    if not launch_allowed() or not available() or is_visible():
        return None
    if _osk_wait or time.monotonic() < _osk_launched_until:
        return 'osk'
    if toggle_pending():
        return 'tabtip'
    selected = prefer or preferred_backend()
    if selected not in ('tabtip', 'osk'):
        return None
    start = show_tabtip if selected == 'tabtip' else show_osk
    return selected if start(adopt_visible=False) else None


def show(prefer=None):
    """Legacy boolean result; the GUI uses request() to track the actual family."""
    return bool(launch_allowed() and available() and (is_visible() or request(prefer)))


def preferred_backend():
    """Which backend to try first on this machine.

    TabTip is the better keyboard -- real touch layout, every IME, all languages --
    so it is the default choice. But Windows will not show it at all without a touch
    digitizer: the COM toggle reports success and the window stays cloaked forever.
    Trying it first on such a machine buys nothing and costs the whole escalation
    delay before any keyboard appears, which in a classroom reads as "broken".
    """
    return "tabtip" if has_touch() else "osk"


def escalate(tried=("tabtip",)):
    """Try the next backend after the previous one failed to appear.

    Returns the backend name that was attempted, or None when there is nothing
    left to try. Closes anything still lingering from the failed attempt first,
    so the two keyboards can never be on screen together.
    """
    if not available() or not launch_allowed():
        return None
    if is_visible():
        return None
    for name in ("tabtip", "osk"):
        if name in tried:
            continue
        # The previous backend did not appear, but it may still have a process or a
        # cloaked window hanging around. Clear it before bringing up another.
        enforce_single(name)
        if name != "tabtip":
            # Moving on from TabTip: drop any toggle still owed to it, or it fires
            # later and puts a second keyboard on screen beside this one.
            _forget_toggle()
        started = show_tabtip() if name == "tabtip" else show_osk()
        if started:
            return name
    return None


def _hide_input_pane():
    global _accepted_pane_hwnd
    hwnd, _accepted_pane_hwnd = _accepted_pane_hwnd, 0
    # A different editor may already be focused. TryHide only the pane whose
    # window received our accepted show request; never close shared TextInputHost.
    return bool(hwnd and _window_pid(hwnd) == os.getpid()
                and _try_show_input_pane(hwnd, showing=False))


def hide(which=None):
    """Cancel pending work and dismiss the specified keyboard if we own it."""
    _forget_toggle()
    if which == 'tabtip':
        return _hide_input_pane() or hide_backend('tabtip', owned_only=True)
    if which == 'osk':
        return hide_owned_osk()
    # Historical low-level entry point, not used by the editor lifecycle.
    return any([hide('tabtip'), hide('osk')])


def _close_handle(handle):
    try:
        close = ctypes.windll.kernel32.CloseHandle
        close.argtypes = [wintypes.HANDLE]
        close.restype = wintypes.BOOL
        close(wintypes.HANDLE(handle))
    except Exception:
        pass


def _remember_process(handle):
    try:
        get_pid = ctypes.windll.kernel32.GetProcessId
        get_pid.argtypes = [wintypes.HANDLE]
        get_pid.restype = wintypes.DWORD
        pid = get_pid(wintypes.HANDLE(handle))
    except Exception:
        pid = 0
    if not pid:
        _close_handle(handle)
        return
    launched_pids()  # reap finished handles instead of accumulating them
    previous = _owned_processes.get(pid)
    _owned_processes[pid] = handle
    if previous is not None:
        _close_handle(previous)


def _handle_alive(handle):
    try:
        wait = ctypes.windll.kernel32.WaitForSingleObject
        wait.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        wait.restype = wintypes.DWORD
        return wait(wintypes.HANDLE(handle), 0) == WAIT_TIMEOUT
    except Exception:
        return False


def launched_pids():
    """PIDs proved live by their original handles, not reopened by PID."""
    for pid, handle in tuple(_owned_processes.items()):
        if not _handle_alive(handle):
            del _owned_processes[pid]
            _close_handle(handle)
    return set(_owned_processes)


def _close_all_windows():
    """Close process-owned keyboard windows, including cloaked controllers."""
    closed = []
    if not launch_allowed():
        return closed
    ours = launched_pids()
    if not ours:
        return closed
    for name, hwnd in _candidates():
        if _window_pid(hwnd) not in ours:
            continue
        try:
            if ctypes.windll.user32.PostMessageW(
                    wintypes.HWND(hwnd), WM_SYSCOMMAND, SC_CLOSE, 0):
                closed.append(name)
        except Exception:
            continue
    return closed


def shutdown():
    """Dismiss scoped windows without ever terminating a shared system process."""
    global _target_hwnd, _osk_launched_until
    closed = []
    try:
        _forget_toggle()
        if _hide_input_pane():
            closed.append('tabtip')
        closed.extend(_close_all_windows())
    except Exception:
        pass
    finally:
        for handle in _owned_processes.values():
            _close_handle(handle)
        _owned_processes.clear()
        _target_hwnd = 0
        _osk_launched_until = 0.
    return closed, []


def keyboard_rect():
    """Screen rect the keyboard occupies, or None.

    The symbol panel has to sit above the keyboard rather than under it, and the
    text box being edited must not end up hidden behind either.
    """
    for _name, hwnd in _candidates():
        if _showing(hwnd):
            rect = _window_rect(hwnd)
            if rect:
                return rect
    return None
