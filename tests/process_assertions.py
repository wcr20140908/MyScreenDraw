# SPDX-License-Identifier: GPL-3.0-or-later
"""Check a single tutorial runtime against its owned QProcess launcher."""
import json
import os
import sys

from PyQt6.QtCore import QProcess


def wait_for_runtime_proof(path, *, stage='all_complete'):
    """IPC completion can arrive before the child's final proof file write."""
    from test_teaching_application import until

    proof = None

    def ready():
        nonlocal proof
        try:
            proof = json.loads(path.read_text(encoding='utf-8'))
        except (FileNotFoundError, json.JSONDecodeError):
            return False
        assert not proof.get('error'), proof['error']
        return proof.get('stage') == stage

    until(ready, diagnostic=lambda: proof)
    return proof


def assert_owned_runtime(proof, process):
    pids, parents = proof['pids'], proof['ppids']
    assert pids and len(pids) == len(parents)
    assert len(set(pids)) == 1 and len(set(parents)) == 1
    runtime_pid, parent_pid = pids[0], parents[0]
    assert runtime_pid > 0 and parent_pid > 0
    assert process.state() == QProcess.ProcessState.Running
    launcher_pid = process.processId()
    if runtime_pid == launcher_pid:
        assert parent_pid == os.getpid()
    else:
        # Windows venv python.exe can redirect to the base Python executable.
        # The runtime must still be a direct child of this exact owned launcher.
        assert os.name == 'nt' and sys.prefix != sys.base_prefix
        assert parent_pid == launcher_pid
