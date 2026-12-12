# SPDX-License-Identifier: GPL-3.0-or-later
"""Hidden Windows handles only. Never shows a window or captures the desktop."""
import sys

import pytest
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtWidgets import QApplication

from toolbar_windows import LogoWindow, ToolbarWindow
from toolbar_materials import NativeBackdrop, attach_material
from ppt_ui import PptToolbar, PptNavigation, PptSlidePreview


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows handle contract')
@pytest.mark.parametrize('factory', [ToolbarWindow, LogoWindow,
    lambda: PptToolbar('left', str), lambda: PptToolbar('right', str),
    lambda: PptNavigation('left', str), lambda: PptSlidePreview('right', str)])
def test_production_toolbar_supports_capture_exclusion_before_first_show(factory, monkeypatch):
    app = QApplication.instance() or QApplication([])
    if app.platformName() != 'windows':
        pytest.skip('Run explicitly with QT_QPA_PLATFORM=windows; no window is shown')
    from PyQt6.QtGui import QScreen
    monkeypatch.setattr(QScreen, 'grabWindow', lambda *args: pytest.fail('No desktop reads in hidden-handle tests'))
    window = factory()
    assert not window.isVisible()
    backdrop = NativeBackdrop(window)
    try:
        import ctypes
        from ctypes import wintypes
        api = ctypes.WinDLL('user32', use_last_error=True)
        api.GetWindowDisplayAffinity.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        api.GetWindowDisplayAffinity.restype = wintypes.BOOL
        hwnd = int(window.winId())
        old = wintypes.DWORD()
        assert api.GetWindowDisplayAffinity(hwnd, ctypes.byref(old))
        assert backdrop.enable(), backdrop.failure_reason
        assert not window.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        current = wintypes.DWORD()
        assert api.GetWindowDisplayAffinity(hwnd, ctypes.byref(current)) and current.value == 0x11
        layer = attach_material(window)
        layer.configure(context='ppt', radius=12)
        assert window.mask().contains(window.rect().center())
        assert not window.mask().contains(QPoint(0, 0))
        assert not layer.timer.isActive()
        # Capture must not touch the screen for a hidden native window.
        assert backdrop.capture().isNull()
        backdrop.release()
        assert api.GetWindowDisplayAffinity(hwnd, ctypes.byref(current)) and current.value == old.value
        assert not window.isVisible()
    finally:
        backdrop.release()
        window.destroy()
