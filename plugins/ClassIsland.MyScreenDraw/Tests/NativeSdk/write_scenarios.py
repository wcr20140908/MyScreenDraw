# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare local test fixtures; never launches apps or sends automation commands."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from automation_catalog import ACTIONS

output = Path(sys.argv[1]).resolve()
output.mkdir(parents=True, exist_ok=True)
actions = []
coverage = set()


def step(key, arguments=None, *, expect=None, expected_error=None):
    definition = next(item for item in ACTIONS if item['id'] == key)
    arguments = arguments if arguments is not None else {field['name']: field['default'] for field in definition['fields']}
    item = {'action': key, 'arguments': arguments}
    if expect is not None:
        item['expect'] = expect
    elif definition['state']:
        item['expect'] = {definition['state']: arguments['value']}
    if expected_error:
        item['expectedError'] = expected_error
        item.pop('expect', None)
    actions.append(item)
    coverage.add(key)


step('app.visible', {'value': True})
step('dual.enabled', {'value': False})
step('canvas.whiteboard', {'value': True})
for definition in ACTIONS:
    key = definition['id']
    if key.startswith(('dual.', 'geometry.', 'cubes.', 'ppt.', 'page.', 'classroom.')) or key in ('ocr.enabled', 'app.visible', 'timer.running'):
        continue
    step(key, expected_error='action_rejected' if key in ('history.undo', 'history.redo') else None)
step('timer.running', {'value': True})
step('timer.running', {'value': False})
step('ocr.enabled', {'value': False})
step('app.collapsed', {'value': False})
step('page.new', expect={'page.count': 2})
step('page.copy', expect={'page.count': 3})
step('page.go', {'value': 1}, expect={'page.current': 1})
step('page.next', expect={'page.current': 2})
step('page.previous', expect={'page.current': 1})
# Fresh isolated run has no saved classroom profiles or current PPT show. These
# rows explicitly verify rejection, not successful profile/PPT operation.
step('classroom.apply', expected_error='profile_not_found')
# Earlier individual appearance/tool setters save a restorable settings snapshot.
step('classroom.undo')
step('ppt.next', expected_error='ppt_unavailable')
step('ppt.previous', expected_error='ppt_unavailable')
step('dual.enabled', {'value': True})
for definition in ACTIONS:
    key = definition['id']
    if key.startswith('dual.') and key != 'dual.enabled' and not key.startswith('dual.page.'):
        step(key)
step('dual.page.new', {'side': 'left'}, expect={'dual.left.page.count': 2, 'dual.right.page.count': 1})
step('dual.page.copy', {'side': 'left'}, expect={'dual.left.page.count': 3, 'dual.right.page.count': 1})
step('dual.page.go', {'side': 'left', 'value': 1}, expect={'dual.left.page.current': 1})
step('dual.page.next', {'side': 'left'}, expect={'dual.left.page.current': 2})
step('dual.page.previous', {'side': 'left'}, expect={'dual.left.page.current': 1})
step('dual.enabled', {'value': False})
step('geometry.open')
step('geometry.solid')
step('geometry.dimensions', {'width': 2.5, 'depth': 3.25, 'height': 4}, expect={'geometry.width': 2.5, 'geometry.depth': 3.25, 'geometry.height': 4})
step('geometry.highlight', {'value': 'edges'}, expect={'geometry.highlight': 'edges'})
step('geometry.section', {'value': 'rectangle'}, expect={'geometry.section': 'rectangle'})
step('geometry.section_position', {'value': 75.5})
step('geometry.rotation', {'yaw': 42.5, 'elevation': -20.5}, expect={'geometry.yaw': 42.5, 'geometry.elevation': -20.5})
step('geometry.pan', {'x': 1.5, 'y': -2.5}, expect={'geometry.pan_x': 1.5, 'geometry.pan_y': -2.5})
step('geometry.zoom', {'value': 25})
step('geometry.zoom', {'value': 400})
step('geometry.drag_mode', {'value': 'move'})
step('geometry.reset', expect={'geometry.zoom': 100})
step('geometry.tab', {'value': 'cubes'})
step('cubes.generate', {'value': 1}, expect={'geometry.cubes': 1})
step('cubes.cell', {'x': 1, 'y': 1, 'z': 2, 'occupied': True}, expect={'geometry.cubes': 2})
step('cubes.cell', {'x': 1, 'y': 1, 'z': 2, 'occupied': True}, expect={'geometry.cubes': 2})
step('cubes.cell', {'x': 6, 'y': 6, 'z': 6, 'occupied': True}, expected_error='cube_support_required')
step('cubes.undo', expect={'geometry.cubes': 1})
step('cubes.redo', expect={'geometry.cubes': 2})
step('cubes.layer', {'value': 2})
step('cubes.show_views', {'value': True})
step('cubes.show_count', {'value': True})
step('geometry.view', {'value': 'top'}, expect={'geometry.elevation': 90})
step('geometry.visible', {'value': False}, expect={'geometry.visible': False})
assert coverage == {item['id'] for item in ACTIONS}, sorted({item['id'] for item in ACTIONS} - coverage)
payload = {'requires': 'Fresh isolated MyScreenDraw runtime; no saved profiles; no active PPT; same user plugin pairing folder.',
           'warning': 'Mutates test drawings/settings. Never run against personal documents.',
           'actions': actions}
(output / 'all-actions-isolated-scenario.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
print(f'{len(actions)} scenario steps covering {len(coverage)} actions; includes explicit unavailable-context rejection tests.')
