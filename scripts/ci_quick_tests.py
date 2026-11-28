# SPDX-License-Identifier: GPL-3.0-or-later
"""Always test the released baseline; include feature gates as their modules land."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE_TESTS = (
    "tests/test_ci_workflows.py", "tests/test_autosave_async_610.py",
    "tests/test_startup_preferences.py", "tests/test_i18n_and_telemetry.py",
    "tests/test_lifecycle_regressions.py", "tests/test_release_artifact.py",
    "tests/test_build_dependencies.py", "tests/test_qt_dialog_i18n.py",
    "tests/test_runtime_isolation.py",
)
FEATURE_TESTS = (
    ("classisland_capture.py", "tests/test_classisland_capture.py"),
    ("teaching/feature_fixtures.py", "tests/test_teaching_features.py"),
    ("persistence_health.py", "tests/test_persistence_health.py"),
    ("diagnostic_privacy.py", "tests/test_diagnostic_privacy.py"),
    ("classroom_profiles.py", "tests/test_classroom_profiles.py"),
    ("packaging_policy.py", "tests/test_qt_packaging_policy.py"),
    ("classisland_integration.py", "tests/test_classisland_integration.py"),
    ("classisland_integration.py", "tests/test_classroom_dialog_layers.py"),
    ("handwriting_ocr_host.py", "tests/test_handwriting_ocr_host.py"),
    ("handwriting_ocr.py", "tests/test_handwriting_ocr_scaling.py"),
    ("handwriting_components.py", "tests/test_handwriting_components.py"),
    ("scripts/package_handwriting_component.py", "tests/test_handwriting_component_package.py"),
    ("handwriting_component_ipc.py", "tests/test_handwriting_component_ipc.py"),
    ("handwriting_component_ui.py", "tests/test_handwriting_optional_workflow.py"),
    ("scripts/setup_handwriting_ocr.py", "tests/test_ocr_setup.py"),
    ("ocr_packaging.py", "tests/test_ocr_packaging.py"),
    ("release_artifact.py", "tests/test_opencv_release_payload.py"),
    ("ocr_smoke.py", "tests/test_ocr_smoke.py"),
    ("stroke_cache.py", "tests/test_eraser_transactions.py"),
    ("page_list.py", "tests/test_thumbnail_stability.py"),
    ("wrapping_controls.py", "tests/test_wrapping_controls.py"),
    ("settings_navigation.py", "tests/test_settings_navigation.py"),
    ("software_guard.py", "tests/test_software_guard.py"),
    ("software_guard.py", "tests/test_software_guard_process_names.py"),
    ("software_guard_ui.py", "tests/test_software_guard_ui.py"),
    ("software_guard_icons.py", "tests/test_software_guard_packaging.py"),
    ("software_guard_integration.py", "tests/test_software_guard_integration.py"),
    ("ppt_document.py", "tests/test_ppt_document.py"),
    ("ppt_session.py", "tests/test_ppt_session.py"),
    ("ppt_guard.py", "tests/test_ppt_guard.py"),
    ("ppt_com.py", "tests/test_ppt_com.py"),
    ("ppt_ui.py", "tests/test_ppt_ui.py"),
    ("ppt_integration.py", "tests/test_ppt_integration.py"),
)


def selected_tests(root=ROOT):
    root = Path(root)
    result = list(BASE_TESTS)
    if any(not (root / path).is_file() for path in result):
        raise ValueError("Missing baseline CI test")
    for module, test in FEATURE_TESTS:
        if (root / module).exists() or (root / test).exists():
            if not (root / test).is_file():
                raise ValueError("Feature module has no CI test: " + module)
            result.append(test)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--junitxml", required=True)
    args = parser.parse_args()
    tests = selected_tests()
    print("Core test files: " + ", ".join(tests), flush=True)
    result = subprocess.run([sys.executable, "-m", "pytest", *tests,
        "-q", "-ra", "--tb=short", "--junitxml="+args.junitxml], cwd=ROOT)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
