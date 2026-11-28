import json
import pytest
from classroom_profiles import normalize_settings, normalize_document, read_profiles, write_profiles, differences


def test_allowlist_discards_private_and_machine_fields():
    result = normalize_settings({"pen_width": 9, "board_style": "BLACK", "toolbar_layout": {"expanded": ["mode", "pen", "settings"]}, "timer_alarm_volume": 42, "roster": ["张小明"], "path": "D:/private", "update_source": "gitcode", "language": "zh", "teaching_progress": {"done": True}, "pen_profiles": {"pen": {"color": "#ff1234", "width": 3, "secret": "张小明"}}})
    assert result["pen_width"] == 9 and result["board_style"] == "BLACK"
    assert result["timer_alarm_volume"] == 42
    assert not {"roster", "path", "update_source", "language", "teaching_progress"} & result.keys()
    assert "张小明" not in json.dumps(result, ensure_ascii=False)


@pytest.mark.parametrize("bad", [True, "999", None, float("nan")])
def test_bad_numeric_fields_are_ignored(bad):
    assert "pen_width" not in normalize_settings({"pen_width": bad})


def test_versioned_profiles_and_multilingual_names(tmp_path):
    names = ["数学白板", "Русский", "日本語"]
    payload = {"version": 1, "profiles": [{"name": n, "settings": {"pen_width": i+1}} for i,n in enumerate(names)]}
    path = tmp_path / "profiles.json"
    write_profiles(path, payload)
    assert [p["name"] for p in read_profiles(path)["profiles"]] == names
    assert normalize_document(payload["profiles"])["version"] == 1


def test_limits_and_future_schema_rejected(tmp_path):
    with pytest.raises(ValueError):
        normalize_document({"version": 999, "profiles": []})
    with pytest.raises(ValueError):
        normalize_document({"version": 1, "profiles": [{"name": str(i), "settings": {}} for i in range(4)]})
    path = tmp_path / "large.json"
    path.write_bytes(b"x" * (65536+1))
    with pytest.raises(ValueError):
        read_profiles(path)


def test_difference_preview_is_allowlisted_and_does_not_mutate_inputs():
    current = {"pen_width": 4, "update_source": "github"}
    target = {"pen_width": 8, "update_source": "gitcode"}
    assert differences(current, target) == {"pen_width": (4, 8)}
    assert current["pen_width"] == 4


from test_document_safety_610 import document, ink
import main


def test_real_apply_and_undo_preserves_ink_and_update_settings(document, monkeypatch):
    panel, canvas = document
    monkeypatch.setattr(panel, "save_settings", lambda: None)
    ink(canvas, "never-replace-document")
    before = panel.collect_settings()
    assert panel.apply_classroom_profile({"pen_width": 15, "timer_alarm_volume": 20, "update_source": "gitcode", "roster": ["张小明"]})
    assert canvas.pen_width == 15 and panel.timer_alarm_volume == 20
    assert panel.update_source == before["update_source"]
    assert canvas.all_segments[0]["id"] == "never-replace-document"
    assert panel.undo_classroom_profile()
    assert canvas.pen_width == before["pen_width"]
    assert panel.timer_alarm_volume == before["timer_alarm_volume"]
    assert canvas.all_segments[0]["id"] == "never-replace-document"
    assert not panel.undo_classroom_profile()


def test_profiles_persist_only_after_success(document, tmp_path, monkeypatch):
    panel, canvas = document
    monkeypatch.setattr(main, "DATA_DIR", str(tmp_path))
    initial = {"version": 1, "profiles": []}
    panel._classroom_profiles = initial
    with monkeypatch.context() as patcher:
        patcher.setattr(main, "write_profiles", lambda *args: (_ for _ in ()).throw(PermissionError(13, "locked")))
        assert not panel.store_classroom_profiles({"version": 1, "profiles": [{"name": "数学", "settings": {"pen_width": 9}}]})
    assert panel._classroom_profiles == initial
    assert panel.store_classroom_profiles({"version": 1, "profiles": [{"name": "数学", "settings": {"pen_width": 9}}]})
    assert "profiles" not in panel.persistence_health.failures


from PyQt6.QtWidgets import QMessageBox


def test_actual_profile_editor_save_preview_and_undo(document, tmp_path, monkeypatch):
    from classroom_profiles_ui import ClassProfilesDialog
    panel, canvas = document
    monkeypatch.setattr(main, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(panel, "save_settings", lambda: None)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    dialog = ClassProfilesDialog(panel, main.tr, main.trf)
    dialog.name_edit.setText("日本語の授業")
    dialog.save_current()
    assert dialog.list.count() == 1
    canvas.pen_width = 17
    dialog.apply_selected()
    assert canvas.pen_width != 17
    dialog.undo_switch()
    assert canvas.pen_width == 17
    dialog.deleteLater()



def test_extremely_large_numeric_preference_is_ignored():
    assert normalize_settings({"pen_width": 10**400}) == {}



def test_new_private_practice_can_open_empty_profile_list(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from runtime_paths import RuntimePaths, RuntimeContext
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    paths = RuntimePaths.create_practice(app_dir, app_dir, temp_root=tmp_path)
    monkeypatch.setattr(main, "RUNTIME_CONTEXT", RuntimeContext(paths))
    monkeypatch.setattr(main, "DATA_DIR", str(paths.data_dir))
    panel = SimpleNamespace(_classroom_profiles=None, persistence_health=Mock())
    assert main.ControlPanel.classroom_profiles(panel) == {"version": 1, "profiles": []}
    assert not (paths.data_dir / "class_profiles.json").exists()
