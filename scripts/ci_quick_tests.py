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
    ('media_workspace.py', 'tests/test_media_workspace.py'),
    ("main.py", "tests/test_image_import_responsiveness.py"),
    ("chalk_texture.py", "tests/test_chalk_texture.py"),
    ("chalk_texture.py", "tests/test_chalk_rendering.py"),
    ("ink_stroke.py", "tests/test_realtime_ink.py"),
    ("ink_stroke.py", "tests/test_soft_ink.py"),
    ("ink_stroke.py", "tests/test_distinct_nibs.py"),
    ("main.py", "tests/test_submenu_theme.py"),
    ("classisland_plugin_install.py", "tests/test_classisland_plugin_install.py"),
    ("classisland_integration.py", "tests/test_classisland_preflight_recovery.py"),
    ("classisland_integration.py", "tests/test_classisland_background_preflight.py"),
    ("system_input.py", "tests/test_system_input.py"),
    ("touch_keyboard.py", "tests/test_input_pane.py"),
    ("touch_keyboard.py", "tests/test_keyboard_sessions.py"),
    ("touch_keyboard.py", "tests/test_keyboard_windows.py"),
    ("geometry3d.py", "tests/test_geometry_cube_colors.py"),
    ("liquid_glass.py", "tests/test_liquid_glass.py"),
    ("toolbar_materials.py", "tests/test_toolbar_materials.py"),
    ("toolbar_materials.py", "tests/test_toolbar_material_rendering.py"),
    ("toolbar_materials.py", "tests/test_toolbar_material_contrast.py"),
    ("toolbar_materials.py", "tests/test_toolbar_material_drag.py"),
    ("toolbar_materials.py", "tests/test_toolbar_native_backdrop.py"),
    ("geometry3d.py", "tests/test_geometry3d.py"),
    ("geometry3d.py", "tests/test_geometry_section_positions.py"),
    ("geometry3d.py", "tests/test_geometry_triangle_types.py"),
    ("geometry_lab.py", "tests/test_geometry_triangle_ui.py"),
    ("geometry_lab.py", "tests/test_geometry_native_findings.py"),
    ("geometry_lab.py", "tests/test_geometry_exercise.py"),
    ("main.py", "tests/test_settings_native_findings.py"),
    ("dual_whiteboard.py", "tests/test_dual_whiteboard.py"),
    ("dual_whiteboard.py", "tests/test_dual_whiteboard_regressions.py"),
    ("app_lifecycle.py", "tests/test_dialog_stack_regressions.py"),
    ("dual_whiteboard.py", "tests/test_features650_workflows.py"),
    ("palm_eraser_qt.py", "tests/test_palm_eraser_integration.py"),
    ("palm_eraser.py", "tests/test_palm_eraser.py"),
    ("palm_eraser_qt.py", "tests/test_palm_edge.py"),
    ("palm_eraser_settings.py", "tests/test_palm_eraser_settings.py"),
    ("palm_eraser_qt.py", "tests/test_palm_eraser_workflows.py"),
    ("automation_bridge.py", "tests/test_automation_bridge.py"),
    ("automation_integration.py", "tests/test_automation_integration.py"),
    ("automation_integration.py", "tests/test_automation_650_coverage.py"),
    ("automation_catalog.py", "tests/test_automation_plugin.py"),
    ("classisland_capture.py", "tests/test_classisland_capture.py"),
    ("teaching/feature_fixtures.py", "tests/test_teaching_features.py"),
    ("teaching/board_lessons.py", "tests/test_teaching_board_lessons.py"),
    ("teaching/interface_actions.py", "tests/test_teaching_toolbox_interface.py"),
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
    ("toolbar_placement.py", "tests/test_toolbar_auto_dock.py"),
    ("localization_copy.py", "tests/test_localized_controls.py"),
    ("localization_copy.py", "tests/test_localization_semantics.py"),
    ("localization_copy.py", "tests/test_beta2_hardcoded_ui.py"),
    ("teaching/interface_copy.py", "tests/test_beta2_teaching_localization.py"),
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
    ("ppt_integration.py", "tests/test_ppt_media_handoff.py"),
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
