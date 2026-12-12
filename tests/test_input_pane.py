# SPDX-License-Identifier: GPL-3.0-or-later
"""Windows ABI contract tested through fake COM functions, without system UI."""
import ctypes
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import touch_keyboard as keyboard


@pytest.fixture(autouse=True)
def isolate_keyboard_requests(monkeypatch):
    monkeypatch.setattr(keyboard, '_accepted_pane_hwnd', 0)
    monkeypatch.setattr(keyboard, '_osk_launched_until', 0.)
    keyboard.cancel_pending()
    yield
    keyboard.cancel_pending()


@pytest.fixture
def runtime(monkeypatch):
    # Explicitly replace every Windows entry; never call the desktop WinRT API.
    monkeypatch.setenv('QT_QPA_PLATFORM', 'windows')
    monkeypatch.delenv('MYSCREENDRAW_NO_KEYBOARD', raising=False)
    monkeypatch.setattr(keyboard, 'launch_allowed', lambda: True)
    monkeypatch.setattr(keyboard, '_at_target', lambda hwnd: True)
    monkeypatch.setattr(keyboard, '_guid', lambda _: keyboard._GUID())
    events = []
    def create(text, count, out):
        assert text == 'Windows.UI.ViewManagement.InputPane' and count == len(text)
        out._obj.value = 31
        return 0
    def factory(name, iid, out):
        assert name.value == 31
        out._obj.value = 41
        return 0
    api = SimpleNamespace(RoInitialize=Mock(return_value=0),
        WindowsCreateString=Mock(side_effect=create), RoGetActivationFactory=Mock(side_effect=factory),
        WindowsDeleteString=Mock(), RoUninitialize=Mock())
    monkeypatch.setattr(ctypes, 'WinDLL', lambda name: api)
    def method(ptr, slot, result, *args):
        if slot == 2:
            return lambda ref: events.append(('release', ref.value))
        assert slot == 6
        if ptr.value == 41:
            def get(ref, hwnd, iid, out):
                events.append(('window', hwnd.value))
                out._obj.value = 51
                return 0
            return get
        def show(ref, accepted):
            accepted._obj.value = 1
            events.append(('show', ref.value))
            return 0
        return show
    monkeypatch.setattr(keyboard, '_com_method', method)
    return api, events


def test_documented_interop_preserves_64_bit_hwnd_and_releases_interfaces(runtime):
    api, events = runtime
    assert keyboard._try_show_input_pane(0x123456789A)
    assert events == [('window', 0x123456789A), ('show', 51), ('release', 51), ('release', 41)]
    api.WindowsDeleteString.assert_called_once()
    api.RoUninitialize.assert_called_once()


def test_existing_mta_does_not_uninitialize_someone_elses_apartment(runtime):
    api, _ = runtime
    api.RoInitialize.return_value = -2147417850
    assert keyboard._try_show_input_pane(2)
    api.RoUninitialize.assert_not_called()


def test_failed_factory_still_frees_hstring_and_apartment(runtime):
    api, events = runtime
    api.RoGetActivationFactory.side_effect = None
    api.RoGetActivationFactory.return_value = -1
    assert not keyboard._try_show_input_pane(2)
    assert events == []
    api.WindowsDeleteString.assert_called_once()
    api.RoUninitialize.assert_called_once()


def test_offscreen_guard_prevents_even_loading_winrt(monkeypatch):
    monkeypatch.setenv('QT_QPA_PLATFORM', 'offscreen')
    monkeypatch.setattr(keyboard, 'launch_allowed', lambda: True)
    load = Mock(side_effect=AssertionError('Native call from offscreen test'))
    monkeypatch.setattr(ctypes, 'WinDLL', load)
    assert not keyboard._try_show_input_pane(1)
    load.assert_not_called()


def test_accepted_request_waits_for_visibility_without_toggling_it_off(monkeypatch):
    now = [10.]
    visible = [None]
    monkeypatch.setattr(keyboard.time, 'monotonic', lambda: now[0])
    monkeypatch.setattr(keyboard, '_target_hwnd', 37)
    monkeypatch.setattr(keyboard, '_at_target', lambda hwnd: hwnd == 37)
    monkeypatch.setattr(keyboard, 'launch_allowed', lambda: True)
    monkeypatch.setattr(keyboard, 'backend', lambda: visible[0])
    show = Mock(return_value=True)
    monkeypatch.setattr(keyboard, '_try_show_input_pane', show)
    toggle = Mock(); launch = Mock()
    monkeypatch.setattr(keyboard, '_invoke_com', toggle)
    monkeypatch.setattr(keyboard, '_shell_execute', launch)
    try:
        assert keyboard.show_tabtip()
        assert not keyboard.pump()
        assert keyboard.toggle_pending()  # proof that the offscreen gate did not cancel the request
        visible[0] = 'tabtip'
        now[0] += 1
        assert not keyboard.pump()
        assert not keyboard.toggle_pending()
        toggle.assert_not_called(); launch.assert_not_called()
    finally:
        keyboard.cancel_pending()


@pytest.mark.parametrize('accepted', [True, False])
def test_slow_input_pane_only_retries_the_same_non_toggling_request(monkeypatch, accepted):
    now = [10.]
    monkeypatch.setattr(keyboard.time, 'monotonic', lambda: now[0])
    monkeypatch.setattr(keyboard, 'backend', lambda: None)
    monkeypatch.setattr(keyboard, 'tabtip_running', lambda: False)
    monkeypatch.setattr(keyboard, '_first_existing', lambda paths: 'TabTip.exe')
    show = Mock(return_value=accepted)
    launch = Mock(return_value=True)
    toggle = Mock(return_value=True)
    monkeypatch.setattr(keyboard, '_target_hwnd', 37)
    monkeypatch.setattr(keyboard, 'launch_allowed', lambda: True)
    monkeypatch.setattr(keyboard, '_at_target', lambda hwnd: hwnd == 37)
    monkeypatch.setattr(keyboard, '_try_show_input_pane', show)
    monkeypatch.setattr(keyboard, '_shell_execute', launch)
    monkeypatch.setattr(keyboard, '_invoke_com', toggle)
    try:
        assert keyboard.show_tabtip()
        now[0] += 1
        keyboard.pump()
        assert show.call_count == 2
        show.assert_called_with(37)
        launch.assert_not_called()
        toggle.assert_not_called()
    finally:
        keyboard.cancel_pending()


def test_pane_appearing_during_request_is_not_recorded_as_ours(monkeypatch):
    monkeypatch.setattr(keyboard, 'launch_allowed', lambda: True)
    monkeypatch.setattr(keyboard, 'available', lambda: True)
    monkeypatch.setattr(keyboard, 'is_visible', Mock(side_effect=[False, True]))
    pane, spawn = Mock(return_value=True), Mock(return_value=True)
    monkeypatch.setattr(keyboard, '_try_show_input_pane', pane)
    monkeypatch.setattr(keyboard, '_shell_execute', spawn)
    assert keyboard.request(prefer='tabtip') is None
    assert keyboard._accepted_pane_hwnd == 0
    pane.assert_not_called(); spawn.assert_not_called()


def test_switching_editors_does_not_switch_families_while_osk_is_launching(monkeypatch):
    monkeypatch.setattr(keyboard, '_target_hwnd', 37)
    monkeypatch.setattr(keyboard, '_osk_launched_until', 0.)
    monkeypatch.setattr(keyboard, '_at_target', lambda hwnd: True)
    monkeypatch.setattr(keyboard, 'backend', lambda: None)
    monkeypatch.setattr(keyboard, 'launch_allowed', lambda: True)
    monkeypatch.setattr(keyboard, 'available', lambda: True)
    monkeypatch.setattr(keyboard, '_first_existing', lambda paths: 'osk.exe')
    pane, spawn = Mock(return_value=True), Mock(return_value=True)
    monkeypatch.setattr(keyboard, '_try_show_input_pane', pane)
    monkeypatch.setattr(keyboard, '_shell_execute', spawn)
    try:
        assert keyboard.show(prefer='osk')
        keyboard.cancel_pending()
        keyboard.set_target_window(41)
        assert keyboard.show(prefer='tabtip')
        spawn.assert_called_once_with('osk.exe')
        pane.assert_not_called()
    finally:
        keyboard.cancel_pending()


def test_classic_keyboard_can_reopen_after_an_owned_late_window_was_closed(monkeypatch):
    monkeypatch.setattr(keyboard, '_target_hwnd', 0)
    monkeypatch.setattr(keyboard, '_osk_launched_until', 0.)
    monkeypatch.setattr(keyboard, 'backend', lambda: None)
    monkeypatch.setattr(keyboard, '_first_existing', lambda paths: 'osk.exe')
    spawn, close = Mock(return_value=True), Mock(return_value=True)
    monkeypatch.setattr(keyboard, '_shell_execute', spawn)
    monkeypatch.setattr(keyboard, 'hide_backend', close)
    assert keyboard.show_osk()
    assert keyboard.hide_owned_osk()
    close.assert_called_once_with('osk', owned_only=True)
    assert keyboard.show_osk()
    assert spawn.call_count == 2


def test_touch_hide_is_scoped_to_hwnd_that_accepted_the_request(monkeypatch):
    import os
    monkeypatch.setattr(keyboard, '_target_hwnd', 37)
    monkeypatch.setattr(keyboard, '_at_target', lambda hwnd: True)
    monkeypatch.setattr(keyboard, '_window_pid', lambda hwnd: os.getpid())
    monkeypatch.setattr(keyboard, 'launch_allowed', lambda: True)
    monkeypatch.setattr(keyboard, 'backend', lambda: None)
    pane = Mock(return_value=True)
    monkeypatch.setattr(keyboard, '_try_show_input_pane', pane)
    try:
        assert keyboard.show_tabtip()
        keyboard.set_target_window(99)
        assert keyboard.hide('tabtip')
        assert [c.args for c in pane.call_args_list] == [(37,), (37,)]
        assert pane.call_args.kwargs == {'showing': False}
    finally:
        keyboard.cancel_pending()


def test_request_cannot_probe_or_toggle_wrong_foreground_window(monkeypatch):
    now = [10.]
    foreground = [None]
    monkeypatch.setattr(keyboard.time, 'monotonic', lambda: now[0])
    monkeypatch.setattr(keyboard, 'backend', lambda: None)
    monkeypatch.setattr(keyboard, 'launch_allowed', lambda: True)
    monkeypatch.setattr(keyboard, '_target_hwnd', 41)
    monkeypatch.setattr(keyboard, '_at_target', lambda hwnd: hwnd == foreground[0])
    show = Mock(return_value=True)
    launch = Mock(return_value=True)
    toggle = Mock(return_value=True)
    monkeypatch.setattr(keyboard, '_try_show_input_pane', show)
    monkeypatch.setattr(keyboard, '_shell_execute', launch)
    monkeypatch.setattr(keyboard, '_invoke_com', toggle)
    try:
        assert keyboard.show_tabtip()
        now[0] += 1
        assert not keyboard.pump()
        show.assert_not_called()
        keyboard.set_target_window(53)
        foreground[0] = 53
        assert keyboard.pump()
        show.assert_called_once_with(53)
        foreground[0] = None
        now[0] += 7
        assert not keyboard.pump() and not keyboard.toggle_pending()
        launch.assert_not_called(); toggle.assert_not_called()
    finally:
        keyboard.cancel_pending()
