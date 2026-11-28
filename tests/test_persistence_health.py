import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication
from persistence_health import PersistenceHealth


def test_independent_failures_and_recovery():
    app = QApplication.instance() or QApplication([])
    health = PersistenceHealth()
    changes = []
    health.changed.connect(lambda: changes.append(dict(health.failures)))
    health.failure("settings", PermissionError(13, "private"))
    health.failure("autosave", OSError(28, "full"))
    health.success("settings")
    assert set(health.failures) == {"autosave"}
    health.success("autosave")
    assert health.healthy and len(changes) == 4
    assert "private" not in repr(changes)


def test_repeat_failure_does_not_spam_but_recovery_changes_state():
    app = QApplication.instance() or QApplication([])
    health = PersistenceHealth()
    calls = []
    health.changed.connect(lambda: calls.append(1))
    health.failure("roster", PermissionError(13, "x"))
    health.failure("roster", PermissionError(13, "y"))
    assert len(calls) == 1
    health.success("roster")
    assert len(calls) == 2


import errno
import main
from test_document_safety_610 import document, ink
from unittest.mock import Mock
from PyQt6.QtCore import Qt


def test_real_settings_failure_then_recovery(document, tmp_path, monkeypatch):
    panel, canvas = document
    monkeypatch.setattr(main, "CONFIG_FILE", str(tmp_path / "config.json"))
    original = main.atomic_write_json
    monkeypatch.setattr(main, "atomic_write_json", Mock(side_effect=PermissionError(13, "sensitive")))
    panel.save_settings()
    assert "settings" in panel.persistence_health.failures
    assert panel.health_banner.isVisible()
    assert panel.health_banner.focusPolicy() == Qt.FocusPolicy.NoFocus
    monkeypatch.setattr(main, "atomic_write_json", original)
    panel.save_settings()
    assert "settings" not in panel.persistence_health.failures


def test_real_roster_disk_full_then_recovery(document, tmp_path, monkeypatch):
    panel, canvas = document
    monkeypatch.setattr(main, "ROSTER_FILE", str(tmp_path / "roster.json"))
    original = main.atomic_write_json
    monkeypatch.setattr(main, "atomic_write_json", Mock(side_effect=OSError(errno.ENOSPC, "full")))
    panel.save_roster()
    assert "roster" in panel.persistence_health.failures
    monkeypatch.setattr(main, "atomic_write_json", original)
    panel.save_roster()
    assert "roster" not in panel.persistence_health.failures


def test_real_async_autosave_failure_then_recovery(document, tmp_path, monkeypatch):
    panel, canvas = document
    monkeypatch.setattr(main, "AUTOSAVE_DIR", str(tmp_path))
    monkeypatch.setattr(panel, "save_settings", lambda: None)
    original = main.atomic_write_autosave
    ink(canvas, "ink")
    monkeypatch.setattr(main, "atomic_write_autosave", Mock(side_effect=OSError(errno.ENOSPC, "full")))
    panel.auto_save()
    assert not panel.wait_for_autosave(5)
    assert "autosave" in panel.persistence_health.failures
    monkeypatch.setattr(main, "atomic_write_autosave", original)
    panel.auto_save()
    assert panel.wait_for_autosave(5)
    assert "autosave" not in panel.persistence_health.failures



def test_roster_read_failure_during_constructor_is_visible(tmp_path, monkeypatch):
    path = tmp_path / "roster.json"
    path.write_bytes(b"not-json")
    monkeypatch.setattr(main, "ROSTER_FILE", str(path))
    from conftest import _dispose_offscreen_widgets
    app = QApplication.instance() or QApplication([])
    previous = set(app.topLevelWidgets())
    try:
        panel = main.ControlPanel()
        assert "roster" in panel.persistence_health.failures
        assert panel.health_banner.isVisible()
    finally:
        _dispose_offscreen_widgets(app, set(app.topLevelWidgets()) - previous)



def test_explicit_retry_recovers_failed_storage(document, tmp_path, monkeypatch):
    panel, canvas = document
    for name in ("DATA_DIR", "EXPORT_DIR", "AUTOSAVE_DIR"):
        monkeypatch.setattr(main, name, str(tmp_path / name))
    monkeypatch.setattr(main, "CONFIG_FILE", str(tmp_path / "DATA_DIR" / "config.json"))
    monkeypatch.setattr(main, "ROSTER_FILE", str(tmp_path / "DATA_DIR" / "roster.json"))
    panel.persistence_health.failure("directories", PermissionError(13, "denied"))
    panel.persistence_health.failure("settings", PermissionError(13, "denied"))
    panel.retry_data_storage()
    assert "directories" not in panel.persistence_health.failures
    assert "settings" not in panel.persistence_health.failures
