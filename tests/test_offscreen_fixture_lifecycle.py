# SPDX-License-Identifier: GPL-3.0-or-later
"""The offscreen fixture releases function-owned Qt trees, not shared class trees."""
import os
from pathlib import Path
import subprocess
import sys
import textwrap

ROOT = Path(__file__).resolve().parents[1]


def test_function_window_is_deleted_after_fixture_references_are_released(tmp_path):
    suite = tmp_path / "fixture-contract"
    suite.mkdir()
    source = ROOT / "tests" / "conftest.py"
    (suite / "conftest.py").write_text(
        "from pathlib import Path\n"
        f"source = Path({str(source)!r})\n"
        "namespace = {'__file__': str(source)}\n"
        "exec(compile(source.read_text(encoding='utf-8'), str(source), 'exec'), namespace)\n"
        "globals().update({name: value for name, value in namespace.items() "
        "if name not in {'__file__', '__name__', '__builtins__'}})\n",
        encoding="utf-8",
    )
    (suite / "test_fixture_contract.py").write_text(textwrap.dedent("""\
        import pytest
        from PyQt6 import sip
        from PyQt6.QtCore import QCoreApplication, QEvent, QTimer
        from PyQt6.QtWidgets import QDialog
        import main

        retained = []

        @pytest.fixture(scope="class")
        def shared_window():
            window = QDialog()
            window.setObjectName("class-owned")
            timer = QTimer(window)
            timer.start(1000)
            yield window, timer
            timer.stop()
            window.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

        @pytest.fixture
        def function_window():
            window = QDialog()
            window.setObjectName("function-owned")
            timer = QTimer(window)
            timer.start(1000)
            retained.append((window, timer))
            yield window
            # The shared offscreen fixture, not this fixture, owns final disposal.

        class TestWindowScopes:
            def test_create_function_tree(self, shared_window, function_window):
                assert not sip.isdeleted(function_window)
                assert not sip.isdeleted(shared_window[0])

            def test_previous_function_tree_is_gone(self, shared_window):
                assert sip.isdeleted(retained[0][0]), "function-owned window leaked"
                assert sip.isdeleted(retained[0][1]), "function-owned timer leaked"
                assert not sip.isdeleted(shared_window[0]), "class-owned window removed"
                assert shared_window[1].isActive(), "class-owned timer stopped"

        @pytest.fixture(scope="class")
        def shared_panel():
            panel = main.ControlPanel()
            yield panel
            panel.deleteLater()

        class TestLazyOwnedWindows:
            def test_create_dialog_for_shared_panel(self, shared_panel):
                shared_panel.lazy_dialog = QDialog()
                shared_panel.lifecycle.register_tool_window(shared_panel.lazy_dialog)

            def test_shared_panel_still_owns_its_dialog(self, shared_panel):
                assert not sip.isdeleted(shared_panel.lazy_dialog), "shared host's lazy dialog removed"
        """), encoding="utf-8")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", MYSCREENDRAW_NO_KEYBOARD="1",
               PYNPUT_BACKEND="dummy", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    result = subprocess.run(
        [sys.executable, "-m", "pytest", str(suite), "-q", "--tb=short",
         "-p", "no:cacheprovider"], cwd=ROOT, env=env, text=True,
        capture_output=True, encoding="utf-8", timeout=45,
        **({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}),
    )
    assert result.returncode == 0, result.stdout + result.stderr
