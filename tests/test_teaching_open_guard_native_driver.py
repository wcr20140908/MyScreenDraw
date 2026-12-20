# SPDX-License-Identifier: GPL-3.0-or-later
"""Offscreen dialog dispatch checks; input probes never accept a project."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def driver_module():
    spec = importlib.util.spec_from_file_location('teaching_open_guard_dialog_driver',
                                                  ROOT / 'tests/real_teaching_620.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_cancel_open_question_is_serviced_while_seen_picker_handler_is_current(driver_module):
    app = QApplication.instance()
    assert app is not None and app.platformName() == 'offscreen'
    driver = driver_module.ChapterDriver.__new__(driver_module.ChapterDriver)
    driver.dialog_handler = None
    driver.dialog_busy = False
    driver.dialog_error = None
    driver.closed = False
    driver.timeout = 0.2
    driver.rows, driver.inputs, driver.state = [], [], {}
    driver.current = lambda: ('waiting', 0, 'running')
    driver.host = SimpleNamespace(presenter=SimpleNamespace(_missing=[]))
    calls = []
    driver.h = SimpleNamespace(app=app, capture=lambda *_args: None,
        mouse=SimpleNamespace(click=lambda button: calls.append(('choice', button)),
                              release_all=lambda: None))
    driver.pump = lambda _ms=0: app.processEvents()
    picker = QFileDialog(None, 'Open fixture')
    question = QMessageBox(QMessageBox.Icon.Question, 'Open fixture', 'Unsaved fixture',
        QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard |
        QMessageBox.StandardButton.Cancel)
    def observe_picker(box):
        assert not driver.dialog_busy
        calls.append(('picker', box))
    try:
        with driver.message_choice(QMessageBox.StandardButton.Cancel):
            with driver.dialog(QFileDialog, observe_picker):
                picker.show()
                app.processEvents()
                driver.service_dialogs()
                app.processEvents()
                assert calls == [('picker', picker)]
                # Stage fixture windows only; no input probe closes/accepts them.
                picker.hide()
                question.show()
                app.processEvents()
                for _ in range(3):
                    driver.service_dialogs()
                app.processEvents()
                assert calls == [('picker', picker),
                                 ('choice', question.button(QMessageBox.StandardButton.Cancel))]
                for _ in range(3):
                    driver.service_dialogs()
                app.processEvents()
                assert len(calls) == 2  # Neither responder may run twice.
                assert question.isVisible()  # The probe did not accept the guard.
        assert driver.dialog_handler is None and driver.dialog_error is None
    finally:
        picker.hide()
        question.hide()
        picker.deleteLater()
        question.deleteLater()
