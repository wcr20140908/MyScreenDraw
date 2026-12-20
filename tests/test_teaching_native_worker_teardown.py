# SPDX-License-Identifier: GPL-3.0-or-later
"""Offscreen native-worker teardown parity checks; no native worker is run."""
import ast
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest
from PyQt6 import sip
from PyQt6.QtWidgets import QApplication, QWidget

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def driver_module():
    spec = importlib.util.spec_from_file_location(
        'teaching_native_teardown_driver', ROOT / 'tests/real_teaching_620.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_native_teardown_uses_production_dispose_and_destroys_private_backdrop(driver_module):
    from teaching.application import ApplicationTeachingHost
    assert QApplication.instance().platformName() == 'offscreen'
    root = QWidget()
    child = QWidget(root)
    backdrop = QWidget()
    closed = []
    # Use the production dispose implementation on real Qt trees without starting
    # a teaching session, native harness, file operation or application event loop.
    host = SimpleNamespace(close=lambda: closed.append(True), _dispose_windows=[root])
    host.dispose = lambda: ApplicationTeachingHost.dispose(host)
    driver_module.dispose_worker_windows(host, backdrop)
    assert closed == [True]
    assert sip.isdeleted(root) and sip.isdeleted(child) and sip.isdeleted(backdrop)
    assert host._dispose_windows == []


def test_native_teardown_preserves_dispose_error_and_still_deletes_backdrop(driver_module):
    backdrop = QWidget()
    original = RuntimeError('private teaching cleanup failed')
    def fail():
        raise original
    with pytest.raises(RuntimeError, match='private teaching cleanup failed') as failure:
        driver_module.dispose_worker_windows(SimpleNamespace(dispose=fail), backdrop)
    assert failure.value is original
    assert sip.isdeleted(backdrop)


def test_backdrop_is_disposed_even_if_host_construction_failed(driver_module):
    backdrop = QWidget()
    driver_module.dispose_worker_windows(None, backdrop)
    assert sip.isdeleted(backdrop)


def test_worker_releases_input_then_disposes_widgets_before_logging_and_temp_cleanup():
    tree = ast.parse((ROOT / 'tests/real_teaching_620.py').read_text(encoding='utf-8'))
    worker = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'worker')
    calls = [node for node in ast.walk(worker) if isinstance(node, ast.Call)]
    loop = next(node for node in calls if isinstance(node.func, ast.Attribute) and node.func.attr == 'exec')
    cleanup = next(node for node in calls if isinstance(node.func, ast.Name) and node.func.id == 'dispose_worker_windows')
    restores = [node for node in calls if isinstance(node.func, ast.Name) and node.func.id == 'restore_worker_inputs']
    log_flush = next(node for node in calls if isinstance(node.func, ast.Attribute) and node.func.attr == 'flush')
    assert any(loop.lineno < node.lineno < cleanup.lineno for node in restores)
    assert loop.lineno < cleanup.lineno < log_flush.lineno
    owner = next(node for node in ast.walk(worker) if isinstance(node, ast.Try)
                 and any(node is cleanup for child in node.body for node in ast.walk(child)))
    assert any(isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == 'result'
                                                  for target in node.targets)
               and isinstance(node.value, ast.Constant) and node.value.value == 1
               for handler in owner.handlers for node in ast.walk(handler))


@pytest.mark.parametrize('code,outcome,confirmed,expected', [
    (0, 'passed', True, True), (3221225477, 'passed', True, False),
    (124, 'passed', True, False), (1, 'passed', True, False),
    (0, 'failed', True, False), (0, 'passed', False, False)])
def test_native_summary_requires_zero_exit_code_despite_passed_step_report(
        code, outcome, confirmed, expected):
    source = (ROOT / 'tests/real_teaching_620.py').read_text(encoding='utf-8')
    tree = ast.parse(source)
    check = next(node for node in ast.walk(tree) if isinstance(node, ast.Assign)
                 and any(isinstance(target, ast.Name) and target.id == 'passed' for target in node.targets))
    # Evaluate only the supervisor's pure boolean acceptance expression, never
    # start a worker or write a synthetic chapter/summary report.
    decision = compile(ast.Expression(check.value), '<supervisor acceptance>', 'eval')
    assert eval(decision, {}, {'code': code, 'payload': {'outcome': outcome},
                              'cleanup': {'confirmed': confirmed}}) is expected
