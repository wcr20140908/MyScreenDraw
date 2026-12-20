# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in Windows synthetic touch through WM_POINTER and Qt QTouchEvent.

Initialize before constructing QApplication, and use real, owned screen pixels.
Synthetic contacts exercise OS/Qt delivery, not a physical HID device. Importing
this helper loads no native DLL and sends no input.
"""
import ctypes
import os
import sys
import time
from ctypes import wintypes

user32 = None

PT_TOUCH = 2
POINTER_FLAG_INRANGE = 0x00000002
POINTER_FLAG_INCONTACT = 0x00000004
POINTER_FLAG_CANCELED = 0x00008000
POINTER_FLAG_DOWN = 0x00010000
POINTER_FLAG_UPDATE = 0x00020000
POINTER_FLAG_UP = 0x00040000
TOUCH_MASK_CONTACTAREA = 0x00000001
TOUCH_MASK_PRESSURE = 0x00000004
TOUCH_FEEDBACK_INDIRECT = 0x2

DOWN = POINTER_FLAG_DOWN | POINTER_FLAG_INRANGE | POINTER_FLAG_INCONTACT
MOVE = POINTER_FLAG_UPDATE | POINTER_FLAG_INRANGE | POINTER_FLAG_INCONTACT
UP = POINTER_FLAG_UP

HWND_TOPMOST = -1
SWP_SHOWWINDOW = 0x0040
_initialized_contacts = 0
_active_contacts = {}
_successful_frames = 0


class POINTER_INFO(ctypes.Structure):
    _fields_ = [
        ('pointerType', wintypes.DWORD),
        ('pointerId', wintypes.UINT),
        ('frameId', wintypes.UINT),
        ('pointerFlags', wintypes.UINT),
        ('sourceDevice', wintypes.HANDLE),
        ('hwndTarget', wintypes.HWND),
        ('ptPixelLocation', wintypes.POINT),
        ('ptHimetricLocation', wintypes.POINT),
        ('ptPixelLocationRaw', wintypes.POINT),
        ('ptHimetricLocationRaw', wintypes.POINT),
        ('dwTime', wintypes.DWORD),
        ('historyCount', wintypes.UINT),
        ('InputData', ctypes.c_int32),
        ('dwKeyStates', wintypes.DWORD),
        ('PerformanceCount', ctypes.c_uint64),
        ('ButtonChangeType', ctypes.c_int),
    ]


class POINTER_TOUCH_INFO(ctypes.Structure):
    _fields_ = [
        ('pointerInfo', POINTER_INFO),
        ('touchFlags', wintypes.UINT),
        ('touchMask', wintypes.UINT),
        ('rcContact', wintypes.RECT),
        ('rcContactRaw', wintypes.RECT),
        ('orientation', wintypes.UINT),
        ('pressure', wintypes.UINT),
    ]


class TouchInjectionUnavailable(RuntimeError):
    """Unavailable injection, with the native error code retained for retries."""
    def __init__(self, message, *, winerror=None):
        super().__init__(message)
        self.winerror = winerror if winerror is not None else getattr(message, 'winerror', None)


def native_test_unavailable_reason():
    if os.environ.get('MYSCREENDRAW_NATIVE_TOUCH') != '1':
        return 'Set MYSCREENDRAW_NATIVE_TOUCH=1 to opt into native touch tests'
    if sys.platform != 'win32':
        return 'Native touch tests require Windows'
    platform = os.environ.get('QT_QPA_PLATFORM', '').split(':', 1)[0].lower()
    if platform not in ('', 'windows'):
        return 'Native touch tests refuse an offscreen/non-Windows QPA backend'
    return None


def _api():
    global user32
    if user32 is None:
        if sys.platform != 'win32':
            raise TouchInjectionUnavailable('Touch injection requires Windows')
        api = ctypes.WinDLL('user32', use_last_error=True)
        signatures = {
            'InitializeTouchInjection': ([wintypes.UINT, wintypes.DWORD], wintypes.BOOL),
            'InjectTouchInput': ([wintypes.UINT, ctypes.POINTER(POINTER_TOUCH_INFO)], wintypes.BOOL),
            'WindowFromPoint': ([wintypes.POINT], wintypes.HWND),
            'SetWindowPos': ([wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                              ctypes.c_int, ctypes.c_int, wintypes.UINT], wintypes.BOOL),
            'GetClientRect': ([wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL),
            'ClientToScreen': ([wintypes.HWND, ctypes.POINTER(wintypes.POINT)], wintypes.BOOL),
        }
        for name, (arguments, result) in signatures.items():
            function = getattr(api, name, None)
            if function is not None:
                function.argtypes, function.restype = arguments, result
        user32 = api
    return user32


def _native_error():
    code = ctypes.get_last_error()
    return TouchInjectionUnavailable(ctypes.WinError(code), winerror=code)


def init_injection(max_contacts=10):
    """Explicit initialization before QApplication; repeated calls never reset it."""
    global _initialized_contacts
    if type(max_contacts) is not int or not 1 <= max_contacts <= 256:
        raise ValueError('max_contacts must be an integer from 1 to 256')
    if _initialized_contacts:
        if max_contacts > _initialized_contacts:
            raise TouchInjectionUnavailable('Cannot expand an initialized touch device in this process')
        return
    widgets = sys.modules.get('PyQt6.QtWidgets')
    if widgets is not None and widgets.QApplication.instance() is not None:
        raise TouchInjectionUnavailable('Initialize touch before QApplication is constructed')
    api = _api()
    if not hasattr(api, 'InitializeTouchInjection'):
        raise TouchInjectionUnavailable('InitializeTouchInjection missing (pre-Win8)')
    if not api.InitializeTouchInjection(max_contacts, TOUCH_FEEDBACK_INDIRECT):
        raise _native_error()
    _initialized_contacts = max_contacts


def qt_sees_touchscreen():
    """Requires QApplication; enumeration is not proof of physical hardware."""
    from PyQt6.QtGui import QInputDevice
    return any(d.type() == QInputDevice.DeviceType.TouchScreen for d in QInputDevice.devices())


def make_contact(contact_id, x, y, flags, radius=4, pressure=512):
    """One contact in physical pixels; Windows pressure is normalized to 0..1024."""
    if type(pressure) is not int or not 0 <= pressure <= 1024:
        raise ValueError('pressure must be an integer from 0 to 1024')
    if type(contact_id) is not int or not 0 <= contact_id <= 0xffffffff:
        raise ValueError('contact_id must be an unsigned 32-bit integer')
    if type(radius) is not int or radius < 0:
        raise ValueError('radius must be a nonnegative integer')
    x, y = int(x), int(y)
    if any(not -0x80000000 <= value <= 0x7fffffff
           for value in (x-radius, x+radius, y-radius, y+radius)):
        raise ValueError('contact geometry is outside signed 32-bit screen coordinates')
    touch = POINTER_TOUCH_INFO()
    touch.pointerInfo.pointerType = PT_TOUCH
    touch.pointerInfo.pointerId = contact_id
    touch.pointerInfo.pointerFlags = flags
    touch.pointerInfo.ptPixelLocation = wintypes.POINT(x, y)
    touch.touchMask = TOUCH_MASK_CONTACTAREA | TOUCH_MASK_PRESSURE
    touch.pressure = pressure
    touch.rcContact = wintypes.RECT(x-radius, y-radius, x+radius, y+radius)
    return touch


def _copy_contact(contact):
    return POINTER_TOUCH_INFO.from_buffer_copy(contact)


def active_contacts():
    """Copies of the last successfully injected contact frame, never guessed ends."""
    return tuple(_copy_contact(contact) for contact in _active_contacts.values())


def injected_frames():
    return _successful_frames


def _validate_frame(contacts):
    if not _initialized_contacts:
        raise TouchInjectionUnavailable('Call init_injection before injecting any contacts')
    if not 1 <= len(contacts) <= _initialized_contacts:
        raise ValueError('Contact count is outside the initialized device capacity')
    ids = [contact.pointerInfo.pointerId for contact in contacts]
    if len(set(ids)) != len(ids) or not set(_active_contacts).issubset(ids):
        raise ValueError('Each frame must include every active contact exactly once')
    for contact in contacts:
        info = contact.pointerInfo
        if info.pointerType != PT_TOUCH:
            raise ValueError('Only touch contacts are supported')
        if contact.touchMask & TOUCH_MASK_PRESSURE and not 0 <= contact.pressure <= 1024:
            raise ValueError('Contact pressure is outside 0..1024')
        phases = [flag for flag in (POINTER_FLAG_DOWN, POINTER_FLAG_UPDATE, POINTER_FLAG_UP)
                  if info.pointerFlags & flag]
        if len(phases) != 1:
            raise ValueError('A contact must have exactly one DOWN/UPDATE/UP phase')
        previous = _active_contacts.get(info.pointerId)
        if phases[0] == POINTER_FLAG_DOWN:
            if previous is not None:
                raise ValueError('Refusing a repeated DOWN for an active contact')
        elif previous is None:
            raise ValueError('Refusing UPDATE/UP for an untracked contact')
        elif phases[0] == POINTER_FLAG_UP:
            point = info.ptPixelLocation
            last = previous.pointerInfo
            if (not last.pointerFlags & POINTER_FLAG_UPDATE or
                    (point.x, point.y) != (last.ptPixelLocation.x, last.ptPixelLocation.y)):
                raise ValueError('UP must match the last successful UPDATE')


def _inject_once(contacts):
    array = (POINTER_TOUCH_INFO * len(contacts))(*contacts)
    if not _api().InjectTouchInput(len(contacts), array):
        raise _native_error()


def inject(contacts, retry=True):
    """Inject a complete frame; retry only a bounded transient native failure."""
    global _successful_frames
    contacts = tuple(_copy_contact(contact) for contact in contacts)
    _validate_frame(contacts)
    try:
        _inject_once(contacts)
    except TouchInjectionUnavailable as error:
        if not retry or error.winerror not in (21, 1460):  # NOT_READY / TIMEOUT
            raise
        time.sleep(0.12)
        _inject_once(contacts)
    # Record before a GUI pump can fail; a rejected frame must not advance state.
    for contact in contacts:
        identifier = contact.pointerInfo.pointerId
        if contact.pointerInfo.pointerFlags & POINTER_FLAG_UP:
            del _active_contacts[identifier]
        else:
            _active_contacts[identifier] = contact
    _successful_frames += 1


def release_active_contacts(*, cancel=False):
    """Release tracked contacts only; failed release remains explicitly tracked."""
    contacts = active_contacts()
    if not contacts:
        return
    if any(not contact.pointerInfo.pointerFlags & POINTER_FLAG_UPDATE for contact in contacts):
        for contact in contacts:
            contact.pointerInfo.pointerFlags = MOVE
        inject(contacts)
        contacts = active_contacts()
    for contact in contacts:
        contact.pointerInfo.pointerFlags = UP | (POINTER_FLAG_CANCELED if cancel else 0)
    inject(contacts)


def raise_topmost(widget):
    """Raise without resizing a high-DPI native window."""
    if not _api().SetWindowPos(int(widget.winId()), HWND_TOPMOST, 0, 0, 0, 0,
                              SWP_SHOWWINDOW | 0x0001 | 0x0002 | 0x0010):
        raise _native_error()


def native_client_geometry(widget):
    """Physical screen x/y/width/height, excluding the native title bar."""
    api = _api()
    rect, origin = wintypes.RECT(), wintypes.POINT()
    handle = int(widget.winId())
    if not (api.GetClientRect(handle, ctypes.byref(rect)) and
            api.ClientToScreen(handle, ctypes.byref(origin))):
        raise TouchInjectionUnavailable('Could not read native client geometry')
    return origin.x, origin.y, rect.right-rect.left, rect.bottom-rect.top


def owns_pixel(widget, x, y):
    return _api().WindowFromPoint(wintypes.POINT(int(x), int(y))) == int(widget.winId())


def _drag(starts, ends, identifiers, steps, pump):
    if type(steps) is not int or steps < 1:
        raise ValueError('steps must be a positive integer')
    if _active_contacts:
        raise TouchInjectionUnavailable('Previous gesture has unreleased contacts; refusing a new DOWN')
    failure = None
    try:
        inject([make_contact(identifier, *start, DOWN)
                for identifier, start in zip(identifiers, starts)])
        if pump is not None:
            pump()
        for index in range(1, steps+1):
            t = index / steps
            inject([make_contact(identifier, a[0]+(b[0]-a[0])*t,
                                 a[1]+(b[1]-a[1])*t, MOVE)
                    for identifier, a, b in zip(identifiers, starts, ends)])
            if pump is not None:
                pump()
    except BaseException as error:
        failure = error
        raise
    finally:
        if _active_contacts:
            try:
                release_active_contacts(cancel=failure is not None)
                if pump is not None:
                    pump()
            except BaseException as cleanup_error:
                if failure is not None:
                    raise BaseExceptionGroup('Touch gesture failed and cleanup also failed',
                                             [failure, cleanup_error]) from None
                raise


def drag_two_fingers(a_start, b_start, a_end, b_end, steps=5, pump=None):
    """Full two-contact gesture, with complete frames and failure-safe release."""
    _drag((a_start, b_start), (a_end, b_end), (0, 1), steps, pump)


def drag_one_finger(start, end, steps=5, pump=None, contact_id=0):
    _drag((start,), (end,), (contact_id,), steps, pump)
