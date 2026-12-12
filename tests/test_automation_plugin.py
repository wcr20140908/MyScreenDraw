# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-language smoke against the real Python loopback server, with no desktop."""
from concurrent.futures import Future
import json
import os
from pathlib import Path
import subprocess
import time

import pytest

from automation_bridge import AutomationServer
from automation_catalog import catalog, validate_arguments
from test_automation_integration import integration, app, rig


def test_compiled_classisland_client_speaks_to_python_server():
    runner = os.environ.get("MYSCREENDRAW_DOTNET")
    assembly = Path(__file__).resolve().parents[1] / "plugins/ClassIsland.MyScreenDraw/Tests/bin/Release/net8.0/ContractTests.dll"
    if not runner or not Path(runner).is_file() or not assembly.is_file():
        pytest.skip("Set MYSCREENDRAW_DOTNET and build plugin contract tests first")
    received = []
    def dispatch(kind, payload, deadline):
        future = Future()
        if kind == "state":
            response = {"ok": True, "state": {"app.connected": True}}
        elif kind == "catalog":
            response = {"ok": True, "catalog": catalog()}
        else:
            received.append((payload["action"], validate_arguments(payload["action"], payload["arguments"])))
            response = {"ok": True, "status": "completed", "id": payload["id"]}
        future.set_result(response)
        return future
    server = AutomationServer(dispatch)
    try:
        pairing = json.dumps({"protocol": 1, "endpoint": server.endpoint, "key": server.token})
        result = subprocess.run([runner, str(assembly), "--bridge-smoke"], input=pairing + "\n",
            text=True, encoding="utf-8", capture_output=True, timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        assert result.returncode == 0, result.stdout + result.stderr
        assert "PASS: Python/.NET live loopback protocol" in result.stdout
        assert received == [("timer.target", {"value": 45})]
    finally:
        server.close()


def test_compiled_client_operates_actual_geometry_and_independent_boards(integration, app):
    runner = os.environ.get("MYSCREENDRAW_DOTNET")
    assembly = Path(__file__).resolve().parents[1] / "plugins/ClassIsland.MyScreenDraw/Tests/bin/Release/net8.0/ContractTests.dll"
    if not runner or not Path(runner).is_file() or not assembly.is_file():
        pytest.skip("Set MYSCREENDRAW_DOTNET and build plugin contract tests first")
    owner, panel, canvas = integration
    owner.set_enabled(True, persist=False)
    steps = [
        ("geometry.dimensions", {"width": 2.5, "depth": 3.25, "height": 4}),
        ("geometry.section", {"value": "rectangle"}),
        ("geometry.section_position", {"value": 75.5}),
        ("geometry.zoom", {"value": 125}),
        ("cubes.generate", {"value": 1}),
        ("cubes.cell", {"x": 1, "y": 1, "z": 2, "occupied": True}),
        ("cubes.cell", {"x": 1, "y": 1, "z": 2, "occupied": True}),
        ("cubes.undo", {}), ("cubes.redo", {}),
        ("cubes.show_views", {"value": True}), ("cubes.show_count", {"value": True}),
        ("geometry.view", {"value": "top"}), ("geometry.visible", {"value": False}),
        ("dual.enabled", {"value": True}),
        ("dual.page.new", {"side": "left"}), ("dual.page.copy", {"side": "left"}),
        ("dual.page.go", {"side": "left", "value": 1}),
        ("dual.marker.color", {"side": "right", "value": "#123456"}),
        ("dual.tool", {"side": "right", "value": "marker"}),
        ("dual.eraser.size", {"side": "left", "value": 87}),
    ]
    scenario = {"pairing": owner.pairing_info(), "actions": [
        {"action": key, "arguments": arguments} for key, arguments in steps]}
    process = subprocess.Popen([runner, str(assembly), "--gui-scenario"], stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        process.stdin.write(json.dumps(scenario) + "\n")
        process.stdin.close()
        deadline = time.monotonic() + 45
        while process.poll() is None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.002)
        assert process.poll() is not None, ".NET/Qt scenario timed out"
        output, error = process.stdout.read(), process.stderr.read()
        assert process.returncode == 0, output + error
        assert output.count("PASS action ") == len(steps)
        assert "PASS: .NET/Python/Qt real control scenario" in output
        state = owner.adapter.snapshot()
        assert state["geometry.width"] == 2.5 and state["geometry.section_position"] == 75.5
        assert state["geometry.cubes"] == 2 and state["cubes.show_views"] and state["cubes.show_count"]
        assert state["geometry.elevation"] == 90 and not state["geometry.visible"]
        assert state["dual.left.page.count"] == 3 and state["dual.left.page.current"] == 1
        assert state["dual.right.page.count"] == 1 and state["dual.right.tool"] == "marker"
        assert state["dual.right.marker.color"] == "#123456" and state["dual.left.eraser.size"] == 87
        assert len(canvas.pages) == 1
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=10)


def test_native_sdk_actionbase_operates_every_catalog_action(integration, app, tmp_path):
    """Real SDK lifecycle + real HTTP + real Qt; never a desktop/CI-host claim."""
    import sys
    from automation_catalog import ACTIONS
    runner = os.environ.get("MYSCREENDRAW_DOTNET")
    root = Path(__file__).resolve().parents[1]
    native = root / "plugins/ClassIsland.MyScreenDraw/Tests/NativeSdk"
    assembly = native / "bin/Release/net8.0/NativeSdkTests.dll"
    if not runner or not Path(runner).is_file() or not assembly.is_file():
        pytest.skip("Set MYSCREENDRAW_DOTNET and build native SDK tests first")
    subprocess.run([sys.executable, str(native / "write_scenarios.py"), str(tmp_path)],
        capture_output=True, text=True, check=True, timeout=15)
    scenario = tmp_path / "all-actions-isolated-scenario.json"
    report = tmp_path / "native-live-results.json"
    owner, panel, _ = integration
    panel.logo_window.show()
    panel.toolbar_window.show()
    app.processEvents()
    result = run_native_scenario(owner, app, runner, assembly, scenario, report)
    assert result["total"] >= len(ACTIONS)
    assert {row["action"] for row in result["results"]} == {item["id"] for item in ACTIONS}


def run_native_scenario(owner, app, runner, assembly, scenario, report, pairing_folder=None):
    owner.set_enabled(True, persist=False)
    command = ([runner, str(assembly), "--execute", str(pairing_folder), str(scenario), str(report)] if pairing_folder else
               [runner, str(assembly), "--execute-stdin", str(scenario), str(report)])
    process = subprocess.Popen(command,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        if pairing_folder is None:
            process.stdin.write(json.dumps(owner.pairing_info()) + "\n")
        process.stdin.close()
        deadline = time.monotonic() + 150
        while process.poll() is None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.002)
        assert process.poll() is not None, "Native SDK/Qt all-action scenario timed out"
        output, error = process.stdout.read(), process.stderr.read()
        result = json.loads(report.read_text(encoding="utf-8")) if report.exists() else {}
        evidence = os.environ.get("MYSCREENDRAW_AUTOMATION_REPORT_DIR")
        if evidence and report.exists():
            target = Path(evidence)
            target.mkdir(parents=True, exist_ok=True)
            (target / report.name).write_text(report.read_text(encoding="utf-8"), encoding="utf-8")
        failures = [row for row in result.get("results", []) if row["result"] == "failed"]
        assert process.returncode == 0, json.dumps(failures, ensure_ascii=False) + output + error
        assert result["native_actionbase"] and not result["runs_inside_classisland_process"]
        assert result["failures"] == 0
        assert all(not row["IsWorking"] for row in result["results"])
        return result
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=10)


def test_native_sdk_preserves_drawings_during_history_and_profile_operations(integration, app, tmp_path):
    from PyQt6.QtCore import QLine
    from PyQt6.QtGui import QPen
    runner = os.environ.get("MYSCREENDRAW_DOTNET")
    assembly = Path(__file__).resolve().parents[1] / "plugins/ClassIsland.MyScreenDraw/Tests/NativeSdk/bin/Release/net8.0/NativeSdkTests.dll"
    if not runner or not Path(runner).is_file() or not assembly.is_file():
        pytest.skip("Set MYSCREENDRAW_DOTNET and build native SDK tests first")
    owner, panel, canvas = integration
    owner.adapter.execute('canvas.whiteboard', {'value': True})
    owner.adapter.execute('dual.enabled', {'value': True})
    workspace = panel.dual_board_window.workspace
    for side, drawing in [('root', canvas), *workspace.canvases.items()]:
        drawing.push_undo()
        drawing.all_segments.append({'line': QLine(1, 2, 30, 40), 'pen': QPen(), 'id': 'retained-' + side})
        drawing.mark_content_changed()
    owner.adapter.execute('dual.enabled', {'value': False})
    initial_width = canvas.pen_width
    assert panel.store_classroom_profiles({'version': 1, 'profiles': [
        {'name': '隔离验证', 'settings': {'pen_width': 17, 'board_style': 'BLACK'}}]})
    steps = [
        {'action': 'history.undo', 'arguments': {}, 'expect': {'ink.segments': 0}},
        {'action': 'history.redo', 'arguments': {}, 'expect': {'ink.segments': 1}},
        {'action': 'classroom.apply', 'arguments': {'value': 1}, 'expect': {'pen.width': 17, 'canvas.board_style': 'BLACK', 'ink.segments': 1}},
        {'action': 'classroom.undo', 'arguments': {}, 'expect': {'pen.width': initial_width, 'ink.segments': 1}},
        {'action': 'dual.enabled', 'arguments': {'value': True}},
    ]
    for side in ('left', 'right'):
        sibling = 'right' if side == 'left' else 'left'
        for operation, count in [('undo', 0), ('redo', 1)]:
            steps.append({'action': 'dual.' + operation, 'arguments': {'side': side}, 'expect': {
                'dual.' + side + '.ink.segments': count, 'dual.' + sibling + '.ink.segments': 1, 'ink.segments': 1}})
    scenario = tmp_path / 'native-history-scenario.json'
    scenario.write_text(json.dumps({'actions': steps}), encoding='utf-8')
    result = run_native_scenario(owner, app, runner, assembly, scenario, tmp_path / 'native-history-results.json')
    assert result['total'] == 9
    assert all(row['result'] == 'completed' for row in result['results'])
    assert canvas.all_segments[0]['id'] == 'retained-root'
    for side, drawing in workspace.canvases.items():
        assert drawing.all_segments[0]['id'] == 'retained-' + side


def test_pair_runtime_helper_copies_dpapi_without_disclosing_key(integration, app, tmp_path):
    import sys
    runner = os.environ.get("MYSCREENDRAW_DOTNET")
    native = Path(__file__).resolve().parents[1] / "plugins/ClassIsland.MyScreenDraw/Tests/NativeSdk"
    assembly = native / 'bin/Release/net8.0/NativeSdkTests.dll'
    if not runner or not Path(runner).is_file() or not assembly.is_file():
        pytest.skip("Set MYSCREENDRAW_DOTNET and build native SDK tests first")
    owner, _, _ = integration
    owner.set_enabled(True, persist=False)
    destination = tmp_path / 'test-plugin-config'
    copied = subprocess.run([sys.executable, str(native / 'pair_runtime.py'), '--app-data', str(owner.path.parent),
        '--plugin-config', str(destination), '--dotnet', runner], text=True, encoding='utf-8',
        capture_output=True, timeout=25, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    assert copied.returncode == 0, copied.stdout + copied.stderr
    token = owner.pairing_info()['key']
    assert token not in copied.stdout + copied.stderr
    assert token.encode() not in (destination / 'pairing.dpapi').read_bytes()
    scenario = tmp_path / 'paired-scenario.json'
    scenario.write_text(json.dumps({'actions': [{'action': 'timer.target', 'arguments': {'value': 41},
                                               'expect': {'timer.target': 41}}]}), encoding='utf-8')
    result = run_native_scenario(owner, app, runner, assembly, scenario, tmp_path / 'paired-runtime-results.json', destination)
    assert result['total'] == 1 and token not in json.dumps(result)
