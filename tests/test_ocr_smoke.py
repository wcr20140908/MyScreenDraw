# SPDX-License-Identifier: GPL-3.0-or-later
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from ocr_smoke import block_network

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("event", ["socket.connect", "socket.connect_ex", "socket.getaddrinfo", "socket.sendto", "urllib.Request"])
def test_offline_probe_rejects_network_events(event):
    with pytest.raises(RuntimeError, match="Network is disabled"):
        block_network(event, ())


def run_entry(script, cwd, *args):
    environment = dict(os.environ, QT_QPA_PLATFORM="offscreen", MYSCREENDRAW_NO_KEYBOARD="1", PYNPUT_BACKEND="dummy")
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    return subprocess.run([sys.executable, "-c", script, *map(str, args)], cwd=cwd,
                          env=environment, capture_output=True, timeout=30, **options)


def test_application_ocr_probe_never_enters_normal_startup(tmp_path):
    receipt = tmp_path / "result.json"
    script = r'''
import runpy, sys
from pathlib import Path
root, output = sys.argv[1:]
sys.path.insert(0, root)
sys.argv = [str(Path(root) / "main.py"), "--smoke-ocr", "--bundle", "absent-models", "--output", output]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except SystemExit as error:
    assert error.code == 1
    assert not {"runtime_paths", "single_instance_bootstrap", "pynput", "touch_keyboard", "teaching.bootstrap"}.intersection(sys.modules)
else:
    raise AssertionError("Probe fell through to application startup")
'''
    completed = run_entry(script, tmp_path, ROOT, receipt)
    assert completed.returncode == 0, completed.stderr
    result = json.loads(receipt.read_text(encoding="utf-8"))
    assert not result["passed"] and result["code"] == "invalid_bundle"
    assert result["qt_platform"] == "offscreen" and result["network_attempts"] == 0
    assert not (tmp_path / "data").exists()


def test_blocked_network_is_reported_even_when_backend_swallows_error(tmp_path):
    receipt = tmp_path / "result.json"
    script = r'''
import sys
sys.path.insert(0, sys.argv[1])
import ocr_smoke
def probe(bundle):
    try:
        sys.audit("socket.connect", None, ("127.0.0.1", 1))
    except RuntimeError:
        pass
    return {"passed": True}
ocr_smoke.probe = probe
raise SystemExit(ocr_smoke.main(["--smoke-ocr", "--bundle", "unused", "--output", sys.argv[2]]))
'''
    completed = run_entry(script, tmp_path, ROOT, receipt)
    assert completed.returncode == 1, completed.stderr
    assert json.loads(receipt.read_text()) == {"passed": False, "network_attempts": 1}


def test_existing_receipt_is_not_overwritten(tmp_path):
    receipt = tmp_path / "existing.json"
    receipt.write_text("keep original", encoding="utf-8")
    script = 'import sys; sys.path.insert(0,sys.argv[1]); import ocr_smoke; ocr_smoke.main(["--smoke-ocr","--bundle","unused","--output",sys.argv[2]])'
    completed = run_entry(script, tmp_path, ROOT, receipt)
    assert completed.returncode != 0
    assert receipt.read_text(encoding="utf-8") == "keep original"
