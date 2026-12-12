# SPDX-License-Identifier: GPL-3.0-or-later
"""Build and inventory the offline companion bundled with MyScreenDraw."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from classisland_plugin_install import ASSET_DIR, PACKAGE_NAME, PLUGIN_ID, inspect_package, source_digest


def bundle(root=ROOT, *, dotnet='dotnet'):
    root = Path(root)
    project = root/'plugins/ClassIsland.MyScreenDraw'
    before = source_digest(project)
    subprocess.run([dotnet, 'build', str(project/'ClassIsland.MyScreenDraw.csproj'),
                    '-c', 'Release', '--nologo'], check=True, cwd=root)
    if source_digest(project) != before:
        raise ValueError('Plugin sources changed during build')
    data = (project/'cipx'/PACKAGE_NAME).read_bytes()
    info = inspect_package(data)
    destination = root/ASSET_DIR
    destination.mkdir(parents=True, exist_ok=True)
    (destination/PACKAGE_NAME).write_bytes(data)
    (destination/'bundle.json').write_text(json.dumps(dict(
        id=PLUGIN_ID, file=PACKAGE_NAME, version=info['version'], apiVersion=info['apiVersion'],
        bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), source_sha256=before,
    ), indent=2)+'\n', encoding='utf-8')
    print(f'Bundled {PACKAGE_NAME} {info["version"]}: {len(data)} bytes')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--dotnet', default='dotnet')
    bundle(dotnet=parser.parse_args().dotnet)
