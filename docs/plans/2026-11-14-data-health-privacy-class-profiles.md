# Data health, diagnostic privacy, Qt packaging and class profiles Implementation Plan

**Goal:** Implement F-07, F-08, the Qt part of F-12, and N-03 from the 2026-11-02 research without discarding existing WIP or publishing a version.
**Architecture:** Independent bounded/validated profile and diagnostic modules; a non-modal Qt health presenter integrated into real persistence results; reuse settings normalization for reversible classroom preferences. Keep keyboard research read-only and separate.
**Tech Stack:** Python 3.11, PyQt6, pytest, PyInstaller.

## Approved scope and design
- F07: per-component health (settings, autosave, roster, profiles, startup directory), immediate non-focus-stealing warning after failure, persistent settings status, recovery clears only that component, exit backup advice. Do not turn logging failures into recursive health writes.
- F08: minimize event payloads at the sink and remove sensitive caller fields; store error categories/errno instead of raw exceptions. Bound log size/retention, clear only owned diagnostic files, export a sanitized support JSON without documents/rosters/config. Never migrate/delete roster data.
- F12 Qt: require all eight Qt catalogs and verify their exact installed sources; constrain Qt DLL/plugin sources to the installed PyQt6 tree. Retain mandatory rendering/network/platform components. Package inventory and actual Qt dialog translations are separate gates; do not claim frozen acceptance from source tests.
- N03: three user-named local profiles, settings-subset allowlist, bounded versioned JSON import/export, difference preview and undo. No identity/path/update/teaching/document payload. Reuse existing validators and merge with current settings. No account/sync or destructive document replace.

## Tasks (RED -> GREEN -> integration)
1. Create tests/test_diagnostic_privacy.py and diagnostic_privacy.py: nested PII, exception privacy, safe support export, owned clear/rotation/retention. Run python -m pytest tests/test_diagnostic_privacy.py -q.
2. Create tests/test_persistence_health.py and persistence_health.py: independent failure/recovery, no modal/focus, async autosave and roster/settings injection integration, exit advice. Run python -m pytest tests/test_persistence_health.py tests/test_autosave_async_610.py -q.
3. Create tests/test_classroom_profiles.py, classroom_profiles.py and classroom_profiles_ui.py: bounded schema/allowlist, max three, multilingual names, preview/apply/undo and document/updates invariants. Integrate in main.py and feature_copy.py/i18n.py; run targeted profile/settings regression.
4. Add tests/test_qt_packaging_policy.py; strengthen packaging_policy.py, release_artifact.py and tests/test_qt_dialog_i18n.py as necessary. Verify installed catalog paths and required component inventory; no dependency upgrade without evidence.
5. Run targeted new tests then related persistence, preferences, lifecycle, telemetry, i18n, packaging, classroom tests. Run git diff --check and production UI smoke offscreen. Report inherited failures separately and record unavailable frozen/physical-device checks.
6. Review the sol/high keyboard-accessibility report in docs/research, fix evidence if necessary, report its recommendations without silently implementing them.

## Repository and tracker boundaries
All existing modified/untracked files are pre-existing WIP. Do not reset/stage/commit them wholesale, do not publish/tag/sign. GitHub Issues is the sole tracker; gh is not callable in the current PATH and usual locations, so no issue operation has succeeded. Document this real blocker rather than inventing an issue number. Plan stays an implementation record, not a replacement tracker.

## Tracker update
GitHub CLI installed outside the repository; authenticated using process-only GH_TOKEN from local AGENTS.md. Anonymous API was rate-limited; first GraphQL issue-create returned HTTP 499, duplicate check found none, retry succeeded: https://github.com/wcr20140908/MyScreenDraw/issues/21. Qt scope continues existing #20. No token persisted by this work.
