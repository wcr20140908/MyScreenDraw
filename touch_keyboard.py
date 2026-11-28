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
  we need. Used when TabTip declines to appear.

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
PROCESS_TERMINATE = 0x0001
SYNCHRONIZE = 0x00100000
WAIT_TIMEOUT = 0x00000102

# How long to let a freshly launched keyboard turn into a visible window.
LAUNCH_SETTLE_S = 0.6
VISIBLE_TIMEOUT_S = 2.5
# How long to wait for a closed keyboard process to actually go away before
# resorting to TerminateProcess.
SHUTDOWN_GRACE_S = 1.2

# PIDs of keyboard processes this process started, so shutdown can clean up
# exactly what we launched and nothing else. A keyboard the user had already
# opened before us is deliberately left alone -- see shutdown().
_OUR_PIDS = set()

# Monotonic deadline for a COM toggle owed to a TabTip we just launched, or None.
# See show_tabtip(): the settle time is waited out by pump() on the caller's
# timer instead of by sleeping on the UI thread.
_toggle_due_at = None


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
    for name, hwnd in _candidates():
        if _showing(hwnd):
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
    """Launch via the shell, which is the only way these two exes will start.

    SW_SHOWNOACTIVATE keeps the keyboard from stealing activation from the panel
    that is about to receive its characters.

    ShellExecuteExW rather than ShellExecuteW so the child's PID can be recorded:
    closing a keyboard window is not the same as ending its process, and on exit we
    have to do both -- but only for processes we started ourselves.
    """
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
            try:
                pid = ctypes.windll.kernel32.GetProcessId(wintypes.HANDLE(handle))
                if pid:
                    _OUR_PIDS.add(int(pid))
            finally:
                ctypes.windll.kernel32.CloseHandle(wintypes.HANDLE(handle))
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
    try:
        if ole32.CoInitialize(None) < 0:
            return False
    except Exception:
        return False
    try:
        interface = ctypes.c_void_p()
        result = ole32.CoCreateInstance(
            ctypes.byref(_guid(_CLSID_UIHostNoLaunch)), None, CLSCTX_LOCAL_SERVER,
            ctypes.byref(_guid(_IID_ITipInvocation)), ctypes.byref(interface))
        if result < 0 or not interface:
            return False
        # vtable slot 3 is Toggle(HWND) -- slots 0..2 are the IUnknown methods.
        vtable = ctypes.cast(interface, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))
        toggle_address = vtable[0][3]
        toggle = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p)(toggle_address)
        desktop = ctypes.windll.user32.GetDesktopWindow()
        return toggle(interface, ctypes.c_void_p(desktop)) >= 0
    except Exception:
        return False
    finally:
        try:
            ole32.CoUninitialize()
        except Exception:
            pass


def show_tabtip():
    """Best effort at raising TabTip. Returns True if the attempt was made.

    Order matters and is not obvious: the process must exist before the COM class
    is registered, so a cold machine needs the exe launched *first* and the COM
    toggle issued after. Conversely the toggle is a *toggle*, so it must not be
    fired when the keyboard is already showing.

    Never blocks. 5.4.0 slept up to LAUNCH_SETTLE_S here waiting for the freshly
    launched process to register ITipInvocation -- on the UI thread, inside the
    text-edit entry path, so every re-entry froze the whole app for that long on
    exactly the touch devices where this branch runs. The wait is now owed rather
    than taken: :func:`pump` issues the toggle from the caller's existing timer.
    """
    if backend() == "tabtip":
        return True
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
    global _toggle_due_at
    _toggle_due_at = None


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
    global _toggle_due_at
    if _toggle_due_at is None:
        return False
    if backend() == "tabtip":
        _toggle_due_at = None       # already up; the toggle would dismiss it
        return False
    # Toggle as soon as the process is up, or give up waiting at the deadline and
    # try anyway -- a failed toggle is recoverable, a permanently owed one is not.
    if not tabtip_running() and time.monotonic() < _toggle_due_at:
        return False
    _toggle_due_at = None
    return _invoke_com()


def show_osk():
    """Raise the classic On-Screen Keyboard. Returns True if the attempt was made."""
    if backend() == "osk":
        return True
    path = _first_existing(OSK_PATHS)
    if not path:
        return False
    return _shell_execute(path)


def hide_backend(name):
    """Close one specific backend, leaving the other alone."""
    if not launch_allowed():
        return False
    candidates = [(found, hwnd) for found, hwnd in _candidates() if found == name]
    visible = [hwnd for _found, hwnd in candidates if _showing(hwnd)]
    if not visible:
        return False
    # SC_CLOSE is handled by the legacy IPTip controller even when TextInputHost
    # owns the visible surface. Its controller can be hidden or have zero area.
    targets = list(visible)
    if name == "tabtip":
        targets.extend(hwnd for hwnd in _find_all(TABTIP_WINDOW_CLASS)
                       if hwnd not in targets)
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


def show(prefer=None):
    """Ask for an on-screen keyboard. Returns True if an attempt was made.

    Never blocks: no waiting for the keyboard to appear, no second backend. 5.3.2
    got both wrong, and 5.4.0 half-undid the first -- this docstring already said
    "does NOT wait" while show_tabtip() slept up to LAUNCH_SETTLE_S on the UI
    thread, which is what made entering a text box freeze for the better part of a
    second on touch devices. The settle wait now runs on the caller's timer via
    :func:`pump`. Why waiting here was wrong in the first place:

    A cold-started osk.exe needs about a second to draw itself, and the old code
    gave up after 0.6s and launched the other backend too -- so the user saw
    TabTip appear, vanish, and osk take its place. Worse, the cutoff sat right at
    osk's real launch time, making it a coin flip: warm it appeared in ~0.45s and
    nothing seemed wrong, cold it took ~1.0s and two keyboards showed up.

    Escalation is the caller's job, on a timer, via :func:`escalate`. That keeps
    the UI thread free and gives the first backend a realistic amount of time.
    """
    if not available() or not launch_allowed():
        return False
    if is_visible():
        return True
    return show_tabtip() if (prefer or preferred_backend()) == "tabtip" else show_osk()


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


def hide():
    """Close whichever on-screen keyboard is up."""
    # A toggle owed from an earlier request must not survive a dismissal, or it
    # would fire afterwards and put the keyboard back on screen by itself.
    _forget_toggle()
    # Do not short-circuit: both visible backends need dismissal.
    closed = [hide_backend(name) for name in ("tabtip", "osk")]
    return any(closed)


def launched_pids():
    """PIDs of keyboard processes this process started. Copy, so callers can't mutate."""
    return set(_OUR_PIDS)


def _process_alive(pid):
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(SYNCHRONIZE, False, int(pid))
        if not handle:
            return False
        try:
            # A live process never signals; an exited one signals immediately.
            return kernel32.WaitForSingleObject(wintypes.HANDLE(handle), 0) == WAIT_TIMEOUT
        finally:
            kernel32.CloseHandle(wintypes.HANDLE(handle))
    except Exception:
        return False


def _terminate(pid):
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_TERMINATE | SYNCHRONIZE, False, int(pid))
        if not handle:
            return False
        try:
            return bool(kernel32.TerminateProcess(wintypes.HANDLE(handle), 0))
        finally:
            kernel32.CloseHandle(wintypes.HANDLE(handle))
    except Exception:
        return False


def _close_all_windows():
    """Post SC_CLOSE to every keyboard window that exists, showing or not.

    Deliberately not gated on :func:`_showing`, unlike :func:`hide`. A TabTip that
    is merely DWM-cloaked still has a live window and a live process; skipping it
    because it is "not visible" is exactly how a keyboard survives our exit and is
    left sitting on the desktop.
    """
    closed = []
    if not launch_allowed():
        return closed
    for name, hwnd in _candidates():
        try:
            if ctypes.windll.user32.PostMessageW(
                    wintypes.HWND(hwnd), WM_SYSCOMMAND, SC_CLOSE, 0):
                closed.append(name)
        except Exception:
            continue
    return closed


def shutdown():
    """Take the on-screen keyboard down for good, on the way out of the app.

    Closing the window is not enough on either backend. osk.exe usually does exit
    on SC_CLOSE but is not guaranteed to; TabTip normally just re-cloaks itself and
    keeps running, so the user is left with a keyboard that pops back up on the next
    text field they touch, with our app gone and nothing to dismiss it.

    So: close every keyboard window, give the processes a moment to leave on their
    own, then terminate whatever we started that is still alive.

    Only PIDs from :func:`_shell_execute` are terminated. If the user had a keyboard
    open before launching us -- a touch-only tablet may well keep one docked -- it is
    not ours to kill, and killing it would be a worse bug than leaving it.

    Returns (closed_backends, terminated_pids). Never raises: this runs during
    application teardown, where an exception would turn a clean exit into a crash.
    """
    closed, terminated = [], []
    try:
        _forget_toggle()
        closed = _close_all_windows()
        ours = [pid for pid in _OUR_PIDS if _process_alive(pid)]
        if ours:
            deadline = time.monotonic() + SHUTDOWN_GRACE_S
            while time.monotonic() < deadline:
                ours = [pid for pid in ours if _process_alive(pid)]
                if not ours:
                    break
                time.sleep(0.05)
        terminated = [pid for pid in ours if _terminate(pid)]
    except Exception:
        pass
    finally:
        # 清空即便中途出错：留着已经处理过的 PID，只会让下一次 shutdown 去杀一个可能
        # 已经被系统复用的 PID。
        _OUR_PIDS.clear()
    return closed, terminated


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
