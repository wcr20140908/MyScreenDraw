# SPDX-License-Identifier: GPL-3.0-or-later
"""Copy an isolated runtime pairing through stdin into the plugin's DPAPI store.

Does not start apps, manipulate the desktop, change automation settings, or print
keys. The parent test driver must enable MyScreenDraw and select test directories.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from classisland_integration import PrivateClassroomStore

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--app-data', required=True, type=Path)
parser.add_argument('--plugin-config', required=True, type=Path)
parser.add_argument('--dotnet', required=True, type=Path)
args = parser.parse_args()
try:
    saved = PrivateClassroomStore(args.app_data.resolve() / 'automation-private.json').load()
    port, token = saved.get('port'), saved.get('token')
    if type(port) is not int or not 1024 <= port <= 65535 or not isinstance(token, str) or len(token) != 43:
        raise ValueError('missing pairing')
    assembly = Path(__file__).resolve().parent / 'bin/Release/net8.0/NativeSdkTests.dll'
    pairing = json.dumps({'protocol': 1, 'endpoint': f'http://127.0.0.1:{port}', 'key': token})
    result = subprocess.run([str(args.dotnet), str(assembly), '--save-pairing-stdin', str(args.plugin_config.resolve())],
        input=pairing + '\n', text=True, encoding='utf-8', capture_output=True,
        timeout=20, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if result.returncode:
        raise RuntimeError('encrypted store save failed')
except Exception:
    raise SystemExit('Pairing was not copied. Check the test runtime, current Windows user, SDK build, and destination permissions; secret data was not logged.') from None
print('Encrypted test pairing saved; restart the test ClassIsland instance to load it. No key was printed.')
