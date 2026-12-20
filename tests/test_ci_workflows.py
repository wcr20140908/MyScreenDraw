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
    from startup_preferences import LANGUAGE_NAMES
    translations = [p for p in payload if "/translations/" in p]
    assert len(translations) == len(LANGUAGE_NAMES)
    assert "_internal/PyQt6/Qt6/translations/qtbase_zh_TW.qm" in translations
    manifest = validation_manifest("6.3.0", "a"*64)
    assert manifest["ci_validation_only"] is True
    assert "signature" not in manifest and manifest["sha256"] == "a"*64



def test_ci_outputs_are_gitignored_and_uploads_exclude_extracted_runtime():
    assert "artifacts/" in (ROOT / ".gitignore").read_text(encoding="utf-8")
    data = workflow()
    upload = data["jobs"]["frozen"]["steps"][-1]["with"]["path"]
    assert "extracted" not in upload and "validation.json" in upload
    assert "unsigned-validation.zip" in upload



def test_quick_selection_supports_baseline_and_requires_tests_for_new_modules(tmp_path):
    import pytest
    from scripts.ci_quick_tests import BASE_TESTS, FEATURE_TESTS, selected_tests
    for relative in BASE_TESTS:
        file = tmp_path / relative
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("", encoding="utf-8")
    assert selected_tests(tmp_path) == list(BASE_TESTS)
    module, test = FEATURE_TESTS[0]
    (tmp_path / module).write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="test"):
        selected_tests(tmp_path)
    for feature_module, feature_test in FEATURE_TESTS:
        if feature_module == module:
            (tmp_path / feature_test).write_text("", encoding="utf-8")
    assert test in selected_tests(tmp_path)


def test_ci_frozen_tool_has_no_dependency_on_uncommitted_packaging_policy():
    text = (ROOT / "scripts/ci_frozen_smoke.py").read_text(encoding="utf-8")
    assert "from packaging_policy" not in text


def test_quick_includes_beta2_regression_gates():
    from scripts.ci_quick_tests import selected_tests

    assert {
        "tests/test_media_workspace.py",
        "tests/test_ppt_media_handoff.py",
        "tests/test_distinct_nibs.py",
        "tests/test_soft_ink.py",
        "tests/test_palm_edge.py",
        "tests/test_dual_whiteboard_regressions.py",
        "tests/test_dialog_stack_regressions.py",
        "tests/test_toolbar_auto_dock.py",
        "tests/test_localized_controls.py",
        "tests/test_localization_semantics.py",
    } <= set(selected_tests(ROOT))


def test_quick_includes_software_icon_packaging_gate():
    from scripts.ci_quick_tests import selected_tests

    assert "tests/test_software_guard_packaging.py" in selected_tests(ROOT)


def test_quick_requires_packaging_gate_when_software_icons_land(tmp_path):
    import pytest
    from scripts.ci_quick_tests import BASE_TESTS, selected_tests

    for relative in BASE_TESTS:
        source = tmp_path / relative
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("", encoding="utf-8")
    (tmp_path / "software_guard_icons.py").write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="Feature module has no CI test"):
        selected_tests(tmp_path)
    (tmp_path / "tests/test_software_guard_packaging.py").write_text("", encoding="utf-8")
    assert "tests/test_software_guard_packaging.py" in selected_tests(tmp_path)
