# SPDX-License-Identifier: GPL-3.0-or-later
"""Latest active tools retain their order across native owner-chain refreshes."""
import pytest
from PyQt6.QtCore import QEvent, QPointF, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QApplication, QPushButton

import main
from test_document_safety_610 import document


@pytest.fixture
def tools(document, monkeypatch):
    panel, canvas = document
    owners = {}
    chains = []

    def own(child, parent):
        ancestor = parent
        seen = set()
        while ancestor and ancestor not in seen:
            assert ancestor != child, 'Native ownership cycle while reordering tools'
            seen.add(ancestor)
            ancestor = owners.get(ancestor)
        owners[child] = parent

    def order(chain, **unused):
        chains.append(chain)
        return False, None, set()

    monkeypatch.setattr(main, 'set_window_owner', own)
    monkeypatch.setattr(main, 'enforce_topmost_order', order)
    monkeypatch.setattr(main, 'mark_tool_window', lambda *_: None)
    monkeypatch.setattr(main, 'disable_touch_gestures', lambda *_: None)
    for name in ('settings_panel', 'calc_panel', 'roster_panel'):
        window, layout = panel._make_tool_window(name)
        setattr(panel, name, window)
        button = QPushButton('Interact', window)
        layout.addWidget(button)
        window.show()
    QApplication.processEvents()
    return panel, owners, chains


def test_reopening_calculator_promotes_it_above_settings_through_heartbeat(tools):
    panel, owners, chains = tools
    panel.raise_floating(panel.settings_panel)
    panel.raise_floating(panel.calc_panel)
    for _ in range(3):
        panel.bind_topmost_stack()
        stack = panel.floating_stack()
        assert stack.index(panel.calc_panel) < stack.index(panel.settings_panel)
        assert chains[-1].index(int(panel.calc_panel.winId())) < chains[-1].index(int(panel.settings_panel.winId()))


@pytest.mark.parametrize('activation', ['click', 'activate'])
def test_interacting_with_an_older_tool_promotes_it(tools, activation):
    panel, _, _ = tools
    panel.raise_floating(panel.settings_panel)
    panel.raise_floating(panel.roster_panel)
    panel.raise_floating(panel.calc_panel)
    if activation == 'activate':
        QApplication.sendEvent(panel.roster_panel, QEvent(QEvent.Type.WindowActivate))
    else:
        button = panel.roster_panel.findChildren(QPushButton)[-1]
        point = button.rect().center()
        event = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(point),
                            QPointF(button.mapToGlobal(point)), Qt.MouseButton.LeftButton,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(button, event)
    assert panel.floating_stack()[0] is panel.roster_panel


def test_tool_promotion_preserves_transient_input_and_menu_layers(tools):
    panel, _, _ = tools
    for name in ('text_panel', 'select_panel', 'menu_panel'):
        window = getattr(panel, name, None)
        if window is None:
            window, _ = panel._make_tool_window(name)
            setattr(panel, name, window)
        window.show()
    panel.raise_floating(panel.calc_panel)
    stack = panel.floating_stack()
    for name in ('text_panel', 'select_panel', 'menu_panel'):
        assert stack.index(getattr(panel, name)) < stack.index(panel.calc_panel)


def test_reordering_three_tools_never_creates_a_native_owner_cycle(tools):
    panel, owners, _ = tools
    for window in (panel.settings_panel, panel.calc_panel, panel.roster_panel,
                   panel.settings_panel, panel.calc_panel):
        panel.raise_floating(window)
        stack = panel.floating_stack()
        for upper, lower in zip(stack, stack[1:]):
            assert owners[int(upper.winId())] == int(lower.winId())
