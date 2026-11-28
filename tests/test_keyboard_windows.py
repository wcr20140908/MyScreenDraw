# SPDX-License-Identifier: GPL-3.0-or-later
"""Keyboard detection and dismissal against isolated Win32 window records."""
import ctypes
from types import SimpleNamespace

import touch_keyboard as keyboard


def fake_windows(monkeypatch, records):
    """Only replace OS calls; exercise the real candidate and closing logic."""
    posted = []

    def number(value):
        return value.value if hasattr(value, 'value') else value

    def find_after(_parent, after, cls, title):
        after = number(after)
        past = not after
        for hwnd, record in records.items():
            if not past:
                past = hwnd == after
                continue
            if record['class'] == cls and (title is None or record['title'] == title):
                return hwnd
        return 0

    def post(hwnd, message, parameter, unused):
        hwnd = number(hwnd)
        posted.append(hwnd)
        if records[hwnd].get('accepts_close', True):
            records[hwnd]['visible'] = False
            for controlled in records[hwnd].get('controls', ()):
                records[controlled]['visible'] = False
            return 1
        return 0

    def find(cls, title):
        return find_after(0, 0, cls, title)

    # Python functions accept ctypes' argtypes/restype metadata as well.
    user = SimpleNamespace(FindWindowW=find, FindWindowExW=find_after, PostMessageW=post)
    monkeypatch.setattr(ctypes, 'windll', SimpleNamespace(user32=user))
    monkeypatch.setattr(keyboard, 'launch_allowed', lambda: True)
    monkeypatch.setattr(keyboard, '_showing', lambda hwnd: records[hwnd]['visible'])
    monkeypatch.setattr(keyboard, '_window_rect', lambda hwnd: records[hwnd]['rect'])
    return posted


def core(visible, **extra):
    return dict({'class': keyboard.TABTIP_CORE_CLASS,
                 'title': keyboard.TABTIP_CORE_TITLE,
                 'visible': visible, 'rect': (0, 600, 1200, 300)}, **extra)


def osk(visible):
    return {'class': keyboard.OSK_WINDOW_CLASS, 'title': 'On-Screen Keyboard',
            'visible': visible, 'rect': (100, 500, 800, 250)}


def test_hidden_first_corewindow_does_not_mask_a_visible_keyboard(monkeypatch):
    fake_windows(monkeypatch, {11: core(False), 12: core(True)})
    assert keyboard.backend() == 'tabtip'
    assert keyboard.keyboard_rect() == (0, 600, 1200, 300)


def test_late_duplicate_corewindow_is_closed_while_osk_is_kept(monkeypatch):
    records = {11: core(False), 12: core(True), 20: osk(True)}
    fake_windows(monkeypatch, records)
    keyboard.enforce_single('osk')
    assert not records[12]['visible']
    assert records[20]['visible']


def test_tabtip_close_reaches_hidden_control_window(monkeypatch):
    # The legacy command belongs to IPTip, even when modern TextInputHost draws UI.
    records = {12: core(True, accepts_close=False), 20: osk(True),
               30: {'class': keyboard.TABTIP_WINDOW_CLASS, 'title': '',
                    'visible': False, 'rect': (0, 0, 0, 0), 'controls': (12,)}}
    posted = fake_windows(monkeypatch, records)
    keyboard.enforce_single('osk')
    assert 30 in posted
    assert not records[12]['visible']
    assert records[20]['visible']


def test_failed_postmessage_is_not_reported_as_success(monkeypatch):
    fake_windows(monkeypatch, {20: dict(osk(True), accepts_close=False)})
    assert keyboard.hide_backend('osk') is False


def test_all_visible_osk_windows_are_dismissed(monkeypatch):
    records = {11: core(True), 20: osk(False), 21: osk(True)}
    fake_windows(monkeypatch, records)
    keyboard.enforce_single('tabtip')
    assert not records[21]['visible']
    assert records[11]['visible']


def test_disabled_keyboard_mode_cannot_dismiss_real_windows(monkeypatch):
    records = {11: core(True), 20: osk(True)}
    posted = fake_windows(monkeypatch, records)
    monkeypatch.setattr(keyboard, 'launch_allowed', lambda: False)
    assert keyboard.hide() is False
    assert keyboard._close_all_windows() == []
    assert posted == []
