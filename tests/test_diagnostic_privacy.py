import json
import logging
from pathlib import Path
import pytest
from diagnostic_privacy import sanitize_payload, error_metadata, PrivacyFormatter, clear_diagnostics, export_support


def test_nested_pii_and_free_text_never_survive():
    secret = "学生张小明"
    data = sanitize_payload({"selected_name": secret, "path": r"D:\课堂\学生张小明.msd", "file": "学生张小明.pdf", "error": secret, "nested": {"names": [secret], "pages": 2}, "pages": 3, "source": "github"})
    encoded = json.dumps(data, ensure_ascii=False)
    assert secret not in encoded and ".msd" not in encoded and ".pdf" not in encoded
    assert data["pages"] == 3 and data["source"] == "github"
    assert data["nested"]["pages"] == 2


def test_error_metadata_and_text_log_do_not_include_exception_or_message():
    exc = PermissionError(13, "学生李敏", r"D:\学生李敏.msd")
    assert error_metadata(exc) == {"error_type": "PermissionError", "errno": 13}
    record = logging.LogRecord("MyScreenDraw", logging.ERROR, r"D:\学生李敏.py", 12, "打开 %s", ("学生李敏.msd",), (type(exc), exc, exc.__traceback__))
    text = PrivacyFormatter().format(record)
    assert "李敏" not in text and "D:" not in text
    assert "PermissionError" in text


def test_clear_only_owned_diagnostics(tmp_path):
    for name in ("events.jsonl", "events.jsonl.1", "app.log", "app.log.2", "roster.json", "config.json", "class_profiles.json"):
        (tmp_path / name).write_text("学生李敏", encoding="utf-8")
    clear_diagnostics(tmp_path)
    assert (tmp_path / "events.jsonl").read_bytes() == b""
    assert (tmp_path / "app.log").read_bytes() == b""
    assert not (tmp_path / "events.jsonl.1").exists()
    assert (tmp_path / "roster.json").read_text(encoding="utf-8") == "学生李敏"


def test_support_sanitizes_old_logs_and_excludes_documents(tmp_path):
    (tmp_path / "events.jsonl").write_text(json.dumps({"event": "roster_draw", "payload": {"selected_name": "学生李敏", "left": 5}}, ensure_ascii=False)+"\n", encoding="utf-8")
    output = tmp_path / "support.json"
    export_support(tmp_path, output, "6.3.0")
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["events"][0]["payload"] == {"left": 5}
    assert "李敏" not in output.read_text(encoding="utf-8")


import ast


def test_event_call_sites_have_no_direct_private_payloads():
    tree = ast.parse(Path("main.py").read_text(encoding="utf-8-sig"))
    forbidden = {"selected_name", "file", "path", "object_id", "error"}
    offenders = [(node.lineno, kw.arg) for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "track_event" for kw in node.keywords if kw.arg in forbidden]
    assert not offenders



def test_clear_rejects_symlink_without_touching_other_logs(tmp_path):
    (tmp_path / "app.log").write_text("keep", encoding="utf-8")
    outside = tmp_path.parent / (tmp_path.name+"-outside.txt")
    outside.write_text("do not touch", encoding="utf-8")
    try:
        (tmp_path / "events.jsonl").symlink_to(outside)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip("Windows symlink creation privilege unavailable")
        raise
    with pytest.raises(ValueError):
        clear_diagnostics(tmp_path)
    assert outside.read_text(encoding="utf-8") == "do not touch"
    assert (tmp_path / "app.log").read_text(encoding="utf-8") == "keep"


def test_old_diagnostic_files_pruned_but_roster_kept(tmp_path):
    import os
    from diagnostic_privacy import prune_diagnostics
    for name in ("events.jsonl", "events.jsonl.1", "roster.json"):
        (tmp_path / name).write_text("old", encoding="utf-8")
        os.utime(tmp_path / name, (1,1))
    prune_diagnostics(tmp_path, now=40*86400)
    assert (tmp_path / "events.jsonl").read_bytes() == b""
    assert not (tmp_path / "events.jsonl.1").exists()
    assert (tmp_path / "roster.json").read_text(encoding="utf-8") == "old"


def test_enormous_count_cannot_break_event_sanitization():
    assert sanitize_payload({"pages": 10**400, "left": 3}) == {"left": 3}
