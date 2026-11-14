"""CI must be explicit Windows/offscreen validation, never a publishing credential holder."""
from pathlib import Path
import re
import yaml

ROOT = Path(__file__).resolve().parents[1]


def workflow():
    return yaml.load((ROOT / ".github/workflows/windows-ci.yml").read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def test_ci_triggers_readonly_permissions_and_windows_jobs():
    data = workflow()
    assert {"push", "pull_request", "workflow_dispatch"} <= data["on"].keys()
    assert data["permissions"] == {"contents": "read"}
    assert set(data["jobs"]) == {"quick", "full", "frozen"}
    for job in data["jobs"].values():
        assert job["runs-on"] == "windows-2022"
    assert data["env"]["QT_QPA_PLATFORM"] == "offscreen"
    assert data["env"]["MYSCREENDRAW_NO_KEYBOARD"] == "1"
    assert data["env"]["PYNPUT_BACKEND"] == "dummy"


def test_quick_always_runs_and_frozen_depends_on_full_success():
    data = workflow()
    assert "if" not in data["jobs"]["quick"]
    assert data["jobs"]["full"]["needs"] == "quick"
    assert "github.event_name == 'push'" in data["jobs"]["full"]["if"]
    assert "default_branch" in data["jobs"]["full"]["if"]
    assert data["jobs"]["frozen"]["needs"] == "full"
    assert "always()" not in data["jobs"]["frozen"].get("if", "")
    commands = "\n".join(step.get("run", "") for step in data["jobs"]["frozen"]["steps"])
    assert "PyInstaller" in commands and "ci_frozen_smoke.py" in commands


def test_ci_uses_locked_dependencies_no_secrets_and_no_publication():
    data = workflow()
    text = (ROOT / ".github/workflows/windows-ci.yml").read_text(encoding="utf-8")
    assert "secrets." not in text and "pull_request_target" not in text
    assert "create_release" not in text and "sign_update" not in text
    for job in data["jobs"].values():
        install = "\n".join(step.get("run", "") for step in job["steps"])
        assert "requirements.lock" in install and "requirements-ci.lock" in install
        assert "--junitxml" in install or "PyInstaller" in install


def test_ci_support_script_keeps_unsigned_receipt_distinct_from_release():
    from scripts.ci_frozen_smoke import required_payload, validation_manifest
    payload = required_payload()
    assert "_internal/PyQt6/Qt6/bin/Qt6Network.dll" in payload
    assert len([p for p in payload if "/translations/" in p]) == 8
    manifest = validation_manifest("6.3.0", "a"*64)
    assert manifest["ci_validation_only"] is True
    assert "signature" not in manifest and manifest["sha256"] == "a"*64



def test_ci_outputs_are_gitignored_and_uploads_exclude_extracted_runtime():
    assert "artifacts/" in (ROOT / ".gitignore").read_text(encoding="utf-8")
    data = workflow()
    upload = data["jobs"]["frozen"]["steps"][-1]["with"]["path"]
    assert "extracted" not in upload and "validation.json" in upload
    assert "unsigned-validation.zip" in upload
