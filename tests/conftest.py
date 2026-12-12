# SPDX-License-Identifier: GPL-3.0-or-later
"""Offscreen tests must never persist into the developer's data directory."""
import os
from pathlib import Path

import pytest


def _dispose_offscreen_widgets(app, owned_windows=None):
    """Dispose Qt trees while Python/SIP and isolated runtime paths are alive."""
    import gc
    import main
    from PyQt6 import sip
    from PyQt6.QtCore import QCoreApplication, QEvent, QTimer

    windows = list(app.topLevelWidgets() if owned_windows is None else owned_windows)
    for window in windows:
        if sip.isdeleted(window):
            continue
        for timer in window.findChildren(QTimer):
            timer.stop()
        if isinstance(window, main.ControlPanel):
            window.stop_update_worker()
            window.shutdown_autosave()
            listener = getattr(window, "listener", None)
            if listener is not None:
                try:
                    listener.stop()
                except NotImplementedError:
                    if os.environ.get("PYNPUT_BACKEND") != "dummy":
                        raise
                try:
                    listener.join(timeout=1)
                except RuntimeError:
                    pass  # A constructor may not have started the listener.
        # closeEvent may prompt or hide to tray: deferred deletion is non-interactive.
        window.hide()
        window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    windows.clear()
    gc.collect()
    if owned_windows is None:
        assert not app.topLevelWidgets(), "Offscreen test windows survived session teardown"


@pytest.fixture(scope="session", autouse=True)
def isolated_offscreen_runtime(tmp_path_factory):
    if os.environ.get("QT_QPA_PLATFORM", "").split(":", 1)[0] != "offscreen":
        yield
        return

    import main

    root = tmp_path_factory.mktemp("myscreendraw-runtime")
    data = root / "data"
    paths = {
        "DATA_DIR": data,
        "EXPORT_DIR": root / "exports",
        "AUTOSAVE_DIR": data / "autosave",
        "CONFIG_FILE": data / "config.json",
        "ROSTER_FILE": data / "roster.json",
        "TELEMETRY_FILE": data / "events.jsonl",
        "LOG_FILE": data / "app.log",
    }
    checkout = Path(__file__).resolve().parents[1]
    if root.resolve().is_relative_to(checkout):
        raise RuntimeError("Offscreen runtime must be outside the checkout")
    for name in ("DATA_DIR", "EXPORT_DIR", "AUTOSAVE_DIR"):
        paths[name].mkdir(parents=True, exist_ok=True)
    with pytest.MonkeyPatch.context() as patch:
        for name, path in paths.items():
            patch.setattr(main, name, str(path))
        from system_input import SystemInputApplication
        # Use the production notifier for Qt software-input events too.
        app = SystemInputApplication.instance() or SystemInputApplication([])
        try:
            yield
        finally:
            _dispose_offscreen_widgets(app)


@pytest.fixture(autouse=True)
def isolated_offscreen_widgets(isolated_offscreen_runtime):
    """Release each case's Qt trees after its function fixtures have finished."""
    if os.environ.get("QT_QPA_PLATFORM", "").split(":", 1)[0] != "offscreen":
        yield
        return

    from PyQt6.QtWidgets import QApplication
    from PyQt6 import sip
    import main

    app = QApplication.instance()
    previous_windows = set(app.topLevelWidgets())
    try:
        yield
    finally:
        # Shared panels can also create parentless dialogs lazily during a case.
        # Keep those with their owner; they are released at session teardown.
        shared_panels = [window for window in previous_windows
                         if isinstance(window, main.ControlPanel) and not sip.isdeleted(window)]
        new_windows = set(app.topLevelWidgets()) - previous_windows
        owned = {window for window in new_windows if not any(
            panel.lifecycle._owns_window(window) for panel in shared_panels)}
        # Function fixture locals are now released, so GC cannot defer their Qt
        # callbacks/destructors to an unrelated test's allocator-heavy operation.
        _dispose_offscreen_widgets(app, owned)
