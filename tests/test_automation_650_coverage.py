# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise added automation through the actual widgets and isolated canvases."""
import math
import pytest
from PyQt6.QtCore import QPointF

from automation_catalog import ACTIONS, STATES, validate_arguments
from automation_integration import AutomationUnavailable
from test_automation_integration import integration, app, rig, call


def test_geometry_dimensions_position_and_camera_follow_real_controls(integration):
    owner, panel, _ = integration
    adapter = owner.adapter
    adapter.execute('geometry.dimensions', {'width': 2.4, 'depth': 3.1, 'height': 4.2})
    lab = panel.geometry_lab
    assert {k: s.value() for k, s in lab.dimensions.items()} == {'width': 2.4, 'depth': 3.1, 'height': 4.2}
    adapter.execute('geometry.section', {'value': 'rectangle'})
    adapter.execute('geometry.section_position', {'value': 25.5})
    assert lab.section_slider.value() == 255
    assert adapter.snapshot()['geometry.section_position'] == 25.5
    adapter.execute('geometry.view', {'value': 'top'})
    assert lab.viewport.camera.elevation == 90
    adapter.execute('geometry.zoom', {'value': 175})
    assert lab.viewport.camera.scale == 1.75
    adapter.execute('geometry.rotation', {'yaw': 42.5, 'elevation': -20.5})
    adapter.execute('geometry.pan', {'x': 1.5, 'y': -2.5})
    state = adapter.snapshot()
    assert state['geometry.yaw'] == 42.5 and state['geometry.pan_y'] == -2.5
    assert state['geometry.edges'] == 12 and state['geometry.faces'] == 6


def test_fixed_section_position_rejects_without_changing_geometry(integration):
    owner, panel, _ = integration
    owner.adapter.execute('geometry.solid', {'value': 'cone', 'sides': 4})
    owner.adapter.execute('geometry.section', {'value': 'triangle'})
    lab = panel.geometry_lab
    before = lab.viewport.section_choice
    with pytest.raises(AutomationUnavailable, match='section_position_unavailable'):
        owner.adapter.execute('geometry.section_position', {'value': 50.0})
    assert lab.viewport.section_choice == before


def test_zoom_can_cross_full_range_in_one_action(integration):
    owner, panel, _ = integration
    for value in (25, 400, 25, 400):
        owner.adapter.execute('geometry.zoom', {'value': value})
        assert panel.geometry_lab.viewport.camera.scale == value / 100
        assert owner.adapter.snapshot()['geometry.zoom'] == value


def test_cube_actions_are_explicit_supported_idempotent_and_undoable(integration):
    owner, panel, _ = integration
    adapter = owner.adapter
    adapter.execute('cubes.generate', {'value': 1})
    lab = panel.geometry_lab
    assert lab.tabs.currentIndex() == 1 and len(lab.cubes.cells) == 1
    cell = {'x': 1, 'y': 1, 'z': 2, 'occupied': True}
    adapter.execute('cubes.cell', cell)
    history = len(lab._cube_history)
    adapter.execute('cubes.cell', cell)
    assert len(lab.cubes.cells) == 2 and len(lab._cube_history) == history
    before = set(lab.cubes.cells)
    with pytest.raises(AutomationUnavailable, match='cube_support_required'):
        adapter.execute('cubes.cell', dict(cell, x=6, y=6, z=6))
    with pytest.raises(AutomationUnavailable, match='cube_support_required'):
        adapter.execute('cubes.cell', dict(cell, z=1, occupied=False))
    assert lab.cubes.cells == before
    adapter.execute('cubes.show_views', {'value': True})
    adapter.execute('cubes.show_count', {'value': True})
    adapter.execute('geometry.view', {'value': 'front'})
    state = adapter.snapshot()
    assert state['cubes.show_views'] and state['cubes.show_count']
    assert state['cubes.front_cells'] == 2 and state['cubes.top_cells'] == 1
    adapter.execute('cubes.undo', {})
    assert len(lab.cubes.cells) == 1
    adapter.execute('cubes.redo', {})
    assert lab.cubes.cells == before


@pytest.mark.parametrize('tool', ['pen', 'marker', 'eraser', 'select', 'text', 'shape', 'laser'])
def test_each_side_all_normal_tools_and_pages_are_independent(integration, tool):
    owner, panel, root = integration
    a = owner.adapter
    a.execute('dual.enabled', {'value': True})
    workspace = panel.dual_board_window.workspace
    left, right = workspace.canvases['left'], workspace.canvases['right']
    original = (right.current_page, len(right.pages), right.draw_state, root.current_page, len(root.pages))
    a.execute('dual.tool', {'side': 'left', 'value': tool})
    assert left.draw_state == tool.upper()
    a.execute('dual.page.new', {'side': 'left'})
    a.execute('dual.page.copy', {'side': 'left'})
    a.execute('dual.page.go', {'side': 'left', 'value': 1})
    a.execute('dual.page.next', {'side': 'left'})
    a.execute('dual.page.previous', {'side': 'left'})
    assert len(left.pages) == 3 and left.current_page == 0
    assert (right.current_page, len(right.pages), right.draw_state, root.current_page, len(root.pages)) == original
    assert a.snapshot()['dual.left.page.count'] == 3
    with pytest.raises(AutomationUnavailable, match='page_out_of_range'):
        a.execute('dual.page.go', {'side': 'left', 'value': 9999})
    assert left.current_page == 0


@pytest.mark.parametrize('key,value', [
    ('pen.style', 'chalk'), ('pen.speed_width', False), ('pen.calligraphy_angle', 70),
    ('marker.color', '#123456'), ('marker.width', 33),
    ('marker.opacity', 55), ('laser.color', '#234567'), ('laser.width', 19),
    ('eraser.type', 'STROKE'), ('eraser.size', 100), ('canvas.board_style', 'BLACK'),
    ('canvas.background', 'staff'), ('canvas.infinite', False),
    ('input.multitouch', True), ('input.smart_shapes', True),
    ('document.auto_pen', False), ('document.copy_placement', 'last'),
])
def test_side_settings_do_not_mutate_sibling_or_root(integration, key, value):
    owner, panel, _ = integration
    a = owner.adapter
    a.execute('dual.enabled', {'value': True})
    before = a.snapshot()
    a.execute('dual.' + key, {'side': 'right', 'value': value})
    after = a.snapshot()
    assert after['dual.right.' + key] == value
    assert after['dual.left.' + key] == before['dual.left.' + key]
    assert after[key] == before[key]


@pytest.mark.parametrize('busy', ['mouse', 'touch'])
def test_geometry_drag_blocks_automation_until_release(integration, busy):
    owner, panel, _ = integration
    owner.adapter.execute('geometry.open', {})
    view = panel.geometry_lab.viewport
    if busy == 'mouse':
        view._last = QPointF(2, 3)
    else:
        view._touch = {1: QPointF(2, 3)}
    assert owner.adapter.snapshot()['app.busy']
    with pytest.raises(AutomationUnavailable, match='input_busy'):
        owner.adapter.execute('geometry.reset', {})
    view._last, view._touch = None, {}
    assert owner.adapter.execute('geometry.reset', {})['status'] == 'completed'


@pytest.mark.parametrize('value', [True, False, .29, 5.01, 1.234, 10**400, '2', None, math.inf, math.nan])
def test_fractional_dimensions_reject_invalid_values(value):
    with pytest.raises(ValueError):
        validate_arguments('geometry.dimensions', {'width': value, 'depth': 2, 'height': 2})


def test_valid_fractional_dimensions_are_accepted_without_coercion():
    values = {'width': .3, 'depth': 1.25, 'height': 5}
    assert validate_arguments('geometry.dimensions', values) == values


def test_section_position_rejects_precision_which_slider_cannot_represent():
    with pytest.raises(ValueError):
        validate_arguments('geometry.section_position', {'value': 25.55})


def test_geometry_visibility_and_remaining_control_actions(integration):
    owner, panel, _ = integration
    a = owner.adapter
    a.execute('geometry.visible', {'value': False})
    assert panel.geometry_lab is None
    a.execute('geometry.visible', {'value': True})
    a.execute('geometry.tab', {'value': 'cubes'})
    a.execute('geometry.drag_mode', {'value': 'move'})
    a.execute('cubes.layer', {'value': 6})
    state = a.snapshot()
    assert state['geometry.visible'] and state['geometry.tab'] == 'cubes'
    assert state['geometry.drag_mode'] == 'move' and state['cubes.layer'] == 6
    a.execute('geometry.visible', {'value': False})
    assert not a.snapshot()['geometry.visible']


def test_new_action_errors_survive_real_transport_and_do_not_change_state(integration, app):
    owner, panel, _ = integration
    owner.set_enabled(True, persist=False)
    owner.adapter.execute('cubes.generate', {'value': 1})
    before = panel.geometry_lab.cubes.to_dict()
    status, result = call(owner, app, method='POST', path='/api/v1/action', payload={
        'id': 'unsupported_cube01', 'action': 'cubes.cell',
        'arguments': {'x': 6, 'y': 6, 'z': 6, 'occupied': True}})
    assert not result['ok'] and result['error'] == 'cube_support_required'
    assert panel.geometry_lab.cubes.to_dict() == before


def test_all_advertised_states_exist_after_contexts_are_created_and_keep_types(integration):
    owner, panel, _ = integration
    owner.adapter.execute('dual.enabled', {'value': True})
    owner.adapter.execute('geometry.open', {})
    state = owner.adapter.snapshot()
    for definition in STATES:
        key, kind = definition['id'], definition['type']
        assert key in state, f'Advertised state is never populated: {key}'
        value = state[key]
        if value is None:
            continue  # e.g. PPT page when no slideshow exists.
        if kind == 'integer':
            assert type(value) is int, key
        elif kind == 'number':
            assert type(value) in (int, float) and math.isfinite(value), key
        elif kind == 'boolean':
            assert type(value) is bool, key
        elif kind == 'enum':
            assert value in {option['value'] for option in definition['options']}, key
        else:
            assert type(value) is str, key


@pytest.mark.parametrize('definition', ACTIONS, ids=lambda item: item['id'])
def test_every_action_rejects_bad_shapes_and_enforces_each_parameter_boundary(definition):
    key = definition['id']
    arguments = {field['name']: field['default'] for field in definition['fields']}
    for malformed in (None, [], dict(arguments, unknown=True)):
        with pytest.raises(ValueError):
            validate_arguments(key, malformed)
    for field in definition['fields']:
        name, kind = field['name'], field['type']
        missing = dict(arguments)
        del missing[name]
        with pytest.raises(ValueError):
            validate_arguments(key, missing)
        if kind in ('integer', 'number'):
            valid = [field['minimum'], field['maximum']]
            invalid = [None, True, False, str(field['default']), [], {}, math.nan, math.inf,
                       field['minimum'] - 1, field['maximum'] + 1, 10**400]
            if kind == 'integer':
                invalid.append(field['minimum'] + .5)
            else:
                invalid.append(field['minimum'] + 10 ** (-field['decimals'] - 1))
        elif kind == 'boolean':
            valid, invalid = [True, False], [None, 0, 1, 'true', 'false', [], {}]
        elif kind == 'enum':
            valid = [option['value'] for option in field['options']]
            invalid = [None, True, False, {}, [], '__unknown__']
        else:
            valid, invalid = ['#000000', '#FFFFFF', '#12AbCd'], [None, 0, True, '#fff', 'red', '#12345g', {}, []]
        for value in valid:
            assert name in validate_arguments(key, dict(arguments, **{name: value}))
        for value in invalid:
            with pytest.raises(ValueError, match='invalid_arguments'):
                validate_arguments(key, dict(arguments, **{name: value}))
