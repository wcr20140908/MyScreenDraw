import pytest
from software_guard import TrustedProductIdentity, TargetSpec, Outcome, OutcomeStatus
from software_guard_integration import (encode_identities, decode_identities,
    identity_from_selected_file, restore_after_guard)
from types import SimpleNamespace


def sample(**kw):
    values = dict(target_id="seewo_whiteboard5", executable="easinote.exe",
        install_directory=r"C:\Seewo\EasiNote", product_name="EasiNote",
        company_name="Seewo", versions=("5.2.1",), sha256s=("a" * 64,))
    values.update(kw)
    return TrustedProductIdentity(**values)


def test_pin_roundtrip_and_corrupt_value_fails_closed():
    assert decode_identities(encode_identities((sample(),))) == (sample(),)
    assert decode_identities({"version": 1, "identities": [dict(target_id="hite_camera")]}) == ()
    assert decode_identities({"version": 1, "identities": "bad"}) == ()


def test_selected_file_requires_named_product_and_major_version():
    from software_guard import ProductIdentity
    product = ProductIdentity("EasiNote", "Seewo", "5.2.1", "EasiNote.exe", "a" * 64)
    assert identity_from_selected_file("seewo_whiteboard5", r"C:\Seewo\EasiNote\EasiNote.exe", product) == sample()
    with pytest.raises(ValueError):
        identity_from_selected_file("seewo_whiteboard3", r"C:\Seewo\EasiNote\EasiNote.exe", product)
    with pytest.raises(ValueError):
        identity_from_selected_file("maxhub_whiteboard", r"C:\Other\WhiteBoard.exe",
             ProductIdentity("Other Board", "Other", "1.0", "WhiteBoard.exe", "a" * 64))
    with pytest.raises(ValueError):
        identity_from_selected_file("hite_annotation", r"C:\Hite\HiteAnnotation.exe",
             ProductIdentity("鸿合视频展台", "Hite", "1.0", "HiteAnnotation.exe", "a" * 64))


def host():
    calls = []
    cv = SimpleNamespace(whiteboard_mode=False, enter_whiteboard=lambda: calls.append("board"))
    panel = SimpleNamespace(canvas=cv, runtime_context=None, _teaching_suspended=False,
        _toolbar_collapsed=True, lifecycle=SimpleNamespace(is_exiting=lambda: False,
            _quit_dialog_showing=False, restore_from_background=lambda: calls.append("restore")),
        toggle_toolbar_collapsed=lambda: calls.append("expand"), update_whiteboard_ui=lambda: calls.append("ui"),
        heartbeat_refresh=lambda: calls.append("heartbeat"))
    return panel, calls


def test_only_verified_exit_restores_and_enters_board():
    panel, calls = host()
    target = TargetSpec("seewo_whiteboard5", "希沃白板5", ("easinote.exe",))
    assert restore_after_guard(panel, target, Outcome(OutcomeStatus.SUCCESS), "whiteboard")
    assert calls == ["restore", "expand", "board", "ui", "heartbeat"]
    panel, calls = host()
    assert not restore_after_guard(panel, target, Outcome(OutcomeStatus.PERMISSION_ERROR), "whiteboard")
    assert calls == []
    panel._teaching_suspended = True
    assert not restore_after_guard(panel, target, Outcome(OutcomeStatus.SUCCESS), "whiteboard")
    assert calls == []


def test_host_settings_have_default_off_cards_and_no_worker():
    import main
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    panel = main.ControlPanel()
    canvas = main.DrawingCanvas(panel)
    panel.canvas = canvas
    panel.pause_callbacks()
    panel.build_settings_panel()
    assert not any(panel.collect_settings()["software_guard"]["enabled"].values())
    assert len(panel.software_guard.widget.cards) == 17
    assert panel.software_guard.controller.engine.adapter._native is None
    assert not panel.software_guard._started
    panel.load_settings(values={"software_guard": {"enabled": {"hite_annotation": False}}})
    assert not panel.software_guard._started


def test_settings_width_uses_reading_space_without_overflow_from_software_cards():
    import main
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    panel = main.ControlPanel()
    cv = main.DrawingCanvas(panel)
    panel.canvas = cv
    panel.pause_callbacks()
    panel.open_settings_panel()
    app.processEvents()
    screen = panel.screen_geometry(panel)
    assert 600 <= panel.settings_panel.width() <= screen.width()
    assert panel._settings_want_width == 840
    assert panel.settings_scroll.widget().width() <= panel.settings_scroll.viewport().width()
