# SPDX-License-Identifier: GPL-3.0-or-later
"""Result-based feature lessons; ordinary application calls stay unchanged."""
from functools import wraps
from PyQt6.QtWidgets import QPushButton, QToolButton

from .board_lessons import BOARD_EVENTS, BOARD_TARGETS, board_bindings, reveal_board_target

FEATURE_EVENTS = frozenset({'background.applied', 'profiles.saved', 'profiles.applied',
    'profiles.undone', 'profiles.exported', 'profiles.imported', 'ppt.practiced',
    'classisland.captured', 'ocr.practiced'}) | BOARD_EVENTS
FEATURE_TARGETS = frozenset({'feature.background', 'feature.profiles', 'feature.capture',
    'feature.ocr', 'ppt.pen', 'ppt.eraser', 'ppt.more', 'ppt.next', 'ppt.previous',
    'ppt.preview', 'ppt.return', 'ppt.undo'}) | BOARD_TARGETS


def lesson_dialog(*names):
    """Modal operations publish results only after the dialog has closed."""
    def decorate(function):
        @wraps(function)
        def wrapped(panel):
            if getattr(panel, 'teaching_events', None) is None:
                return function(panel)
            from main import teaching_document_action
            with teaching_document_action(panel, names):
                return function(panel)
        return wrapped
    return decorate


def publish(panel, name, details):
    bus = getattr(panel, '_teaching_document_batch', None) or getattr(panel, 'teaching_events', None)
    if bus is None:
        return
    batch = getattr(panel, '_teaching_document_batch', None)
    operation = batch.operation(name) if batch is not None else bus.begin_operation(name)
    try:
        bus.emit_result(operation, name, 'success', details)
    finally:
        if batch is None:
            bus.discard_operation(operation)


def profile_action(name):
    def decorate(function):
        @wraps(function)
        def wrapped(panel, *args, **kwargs):
            result = function(panel, *args, **kwargs)
            if result is True:
                publish(panel, name, {'saved': True})
            return result
        return wrapped
    return decorate


def ppt_action(function):
    @wraps(function)
    def wrapped(controller, key, anchor=None):
        panel = controller.panel
        bus = getattr(panel, 'teaching_events', None)
        operation = bus.begin_operation('ppt.practiced') if bus is not None else None
        active = controller.active
        try:
            result = function(controller, key, anchor)
            success = (key == 'more' and controller.ui.more_menu.isVisible()
                or key == 'preview' and any(p.isVisible() for p in controller.ui.previews)
                or key == 'pen' and controller.canvas.draw_state in ('PEN', 'MARKER', 'LASER')
                or key == 'eraser' and controller.canvas.draw_state == 'ERASER'
                or key == 'ppt_return' and not controller.active)
            if bus is not None and active and success:
                bus.emit_result(operation, 'ppt.practiced', 'success', {'action': key})
            return result
        finally:
            if bus is not None:
                bus.discard_operation(operation)
    return wrapped


def feature_bindings(panel):
    def more(key):
        ppt = getattr(panel, 'ppt', None)
        if ppt is not None:
            return next((b for b in ppt.ui.more_menu.findChildren(QToolButton)
                         if b.defaultAction() and b.defaultAction().data() == key), None)
    def profiles():
        navigation = getattr(panel, 'settings_navigation', None)
        if navigation:
            import main
            return next((b for b in navigation.pages['storage'].findChildren(QPushButton)
                         if b.accessibleName() == main.tr('class_profiles')), None)
    bindings = {
        'feature.background': lambda: panel.tool_menu_buttons.get('open_background_picker'),
        'feature.ocr': lambda: panel.btn_recognize,
        'feature.profiles': profiles,
        'feature.capture': lambda: getattr(panel.classisland.widget, 'capture_button', None),
        'ppt.return': lambda: more('ppt_return'),
        'ppt.undo': lambda: more('undo'),
    }
    for key in ('pen', 'eraser', 'more'):
        bindings['ppt.' + key] = lambda key=key: panel.ppt.ui.toolbars[0].buttons[key] if panel.ppt else None
    for key, attr in (('next', 'next_button'), ('previous', 'previous_button'), ('preview', 'page_button')):
        bindings['ppt.' + key] = lambda attr=attr: getattr(panel.ppt.ui.navigation[0], attr, None) if panel.ppt else None
    bindings.update(board_bindings(panel))
    return bindings


def reveal_feature(panel, target):
    bus = panel.teaching_events
    with bus.suppress():
        if target in BOARD_TARGETS:
            reveal_board_target(panel, target)
            return
        if target.startswith('ppt.'):
            if target in ('ppt.return', 'ppt.undo') and not panel.ppt.ui.more_menu.isVisible():
                panel.ppt.action('more', panel.ppt.ui.toolbars[0].buttons['more'])
            return
        if target == 'feature.ocr':
            panel.sync_selection_controls()
            panel.position_selection_panel(panel.canvas.selection_bounds())
        elif target == 'feature.background':
            if panel.settings_panel:
                panel.settings_panel.hide()
            panel.show_only_sub(panel.tools_sub)
        else:
            panel.open_settings_panel()
            widget = feature_bindings(panel)[target]()
            if widget:
                panel.settings_scroll.ensureWidgetVisible(widget)
