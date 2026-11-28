# SPDX-License-Identifier: GPL-3.0-or-later
import dataclasses
import threading
import time

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QMessageBox, QWidget


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def test_cards_off_by_default_with_product_icons_and_shared_process_group(app):
    from software_guard_ui import SoftwareGuardWidget
    from software_guard import TARGETS
    panel = SoftwareGuardWidget()
    expected = {target.id for target in TARGETS if target.executables} - {
        "seewo_whiteboard3", "seewo_light_whiteboard"}
    assert set(panel.cards) == expected
    assert not any(card.value() for card in panel.cards.values())
    assert all(not card.icon_label.pixmap().isNull() for card in panel.cards.values())
    assert "EasiNote.exe".casefold() in panel.cards["seewo_whiteboard5"].description_label.text().casefold()
    assert "hite_camera" not in panel.cards
    assert not panel.value()["continuous_seewo5"]


def test_risk_confirmation_refusal_stays_off_and_emits_nothing(app):
    from software_guard_ui import SoftwareGuardWidget
    asked, changes = [], []
    panel = SoftwareGuardWidget(confirm_enable=lambda target: asked.append(target.id) or False)
    panel.changed.connect(changes.append)
    panel.cards["seewo_whiteboard5"].checkbox.click()
    assert asked == ["seewo_whiteboard5"]
    assert not panel.cards["seewo_whiteboard5"].value()
    assert changes == []


def test_confirmation_accepts_only_true_and_each_enable_prompts(app):
    from software_guard_ui import SoftwareGuardWidget
    asked, changes = [], []
    panel = SoftwareGuardWidget(confirm_enable=lambda target: asked.append(target.id) or True)
    panel.changed.connect(changes.append)
    card = panel.cards["hite_annotation"]
    card.checkbox.click()
    assert card.value()
    card.checkbox.click()
    card.checkbox.click()
    assert len(asked) == 2
    assert len(changes) == 3
    panel.confirm_enable = lambda target: "yes"
    card.checkbox.click()
    card.checkbox.click()
    assert not card.value()


def test_initialization_and_sync_never_authorize_or_emit(app):
    from software_guard_ui import SoftwareGuardWidget
    from software_guard import GuardSettings
    asked, changes = [], []
    panel = SoftwareGuardWidget(value=GuardSettings(enabled={"seewo_whiteboard5"}),
                                confirm_enable=lambda target: asked.append(target.id) or False)
    panel.changed.connect(changes.append)
    panel.set_value({"enabled": {"hite_annotation": True}, "continuous_seewo5": True,
                     "post_actions": {"hite_annotation": "annotation"}})
    assert panel.cards["hite_annotation"].value()
    assert panel.cards["seewo_whiteboard5"].value()
    assert panel.value()["post_actions"]["hite_annotation"] == "annotation"
    assert not panel.value()["continuous_seewo5"]
    assert not asked and not changes


def test_default_enable_is_direct_and_does_not_open_a_confirmation(app, monkeypatch):
    from software_guard_ui import SoftwareGuardWidget
    from PyQt6.QtWidgets import QFileDialog
    def unexpected(*args, **kwargs):
        pytest.fail("Enabling a fixed process name must not open a dialog")
    monkeypatch.setattr(QMessageBox, "question", unexpected)
    monkeypatch.setattr(QFileDialog, "exec", unexpected)
    panel = SoftwareGuardWidget()
    changes = []
    panel.changed.connect(changes.append)
    panel.cards["seewo_ppt"].checkbox.click()
    assert panel.cards["seewo_ppt"].value()
    assert len(changes) == 1
    assert changes[0]["enabled"]["seewo_ppt"]


def test_process_names_are_visible_without_installation_paths_or_enrollment(app):
    from software_guard_ui import SoftwareGuardWidget
    panel = SoftwareGuardWidget()
    text = " ".join(card.description_label.text() for card in panel.cards.values())
    assert "easicamera.exe" in text
    assert "身份" not in text and "核实" not in text and "选择" not in text
    assert "C:" not in text and "Traceback" not in text
    assert "zhongyuan_legacy" not in panel.cards


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_injected_theme_translation_and_icon_fallback(app, theme):
    from software_guard_ui import SoftwareGuardWidget
    seen = []
    panel = SoftwareGuardWidget(theme=theme, translator=lambda text: "T:" + text,
                                icon_provider=lambda target: seen.append(target.id) or QIcon())
    assert seen
    assert panel.cards["maxhub_whiteboard"].name_label.text().startswith("T:")
    assert not panel.cards["maxhub_whiteboard"].icon_label.pixmap().isNull()
    assert panel.cards["seewo_ppt"].checkbox.accessibleName()
    panel.resize(620, 900)
    panel.grab()  # offscreen paint only; no shared display


def test_dialog_is_adapter_and_sync_is_silent(app):
    from software_guard_ui import SoftwareGuardDialog
    dialog = SoftwareGuardDialog(confirm_enable=lambda target: False)
    changes = []
    dialog.changed.connect(changes.append)
    dialog.set_value({"enabled": {"seewo_ppt": True}})
    assert dialog.value()["enabled"]["seewo_ppt"]
    assert changes == []


def test_controller_result_queued_to_qt_thread_and_stale_suppressed(app):
    from software_guard import GuardController, GuardSettings, GuardEvent, Outcome, OutcomeStatus, TARGET_BY_ID
    from test_software_guard import engine
    e, native = engine()
    controller = GuardController(engine=e)
    received = []
    controller.action_requested.connect(lambda target, result, mode: received.append((threading.get_ident(), mode)))
    e.set_settings(GuardSettings(enabled={"seewo_whiteboard5"}))
    event = GuardEvent(TARGET_BY_ID["seewo_whiteboard5"], Outcome(OutcomeStatus.SUCCESS), "whiteboard", e.generation)
    background = threading.Thread(target=lambda: controller.submit_result(event))
    background.start()
    background.join()
    for _ in range(10):
        app.processEvents()
        if received:
            break
    assert received == [(threading.get_ident(), "whiteboard")]
    controller.submit_result(event)
    controller.set_blocked("saving", True)
    app.processEvents()
    assert len(received) == 1
    controller.shutdown()


def test_controller_failure_never_requests_ui_lifecycle_action(app):
    from software_guard import GuardController, GuardSettings, GuardEvent, Outcome, OutcomeStatus, TARGET_BY_ID
    from test_software_guard import engine
    e, native = engine()
    controller = GuardController(engine=e)
    controller.set_settings(GuardSettings(enabled={"seewo_whiteboard5"}))
    actions, results = [], []
    controller.action_requested.connect(lambda *args: actions.append(args))
    controller.result_ready.connect(lambda *args: results.append(args))
    controller.submit_result(GuardEvent(TARGET_BY_ID["seewo_whiteboard5"],
                                       Outcome(OutcomeStatus.PERMISSION_ERROR), "whiteboard", e.generation))
    app.processEvents()
    assert not actions and len(results) == 1
    controller.shutdown()


@pytest.mark.parametrize("theme", [
    {"panel": "#202c30", "card": "#38454a", "text": "#ffffff"},
    {"panel": "#f7f9fb", "card": "#dfe6e9", "text": "#1f2933"},
])
def test_rendered_scroll_gutters_and_cards_follow_the_host_colors(app, theme):
    from PyQt6.QtCore import QPoint
    from PyQt6.QtGui import QColor
    from software_guard_ui import SoftwareGuardWidget
    panel = SoftwareGuardWidget(theme=theme)
    panel.resize(340, 520)
    panel.show()
    app.processEvents()
    cards = list(panel.cards.values())
    gutter = QPoint(3, cards[0].geometry().bottom() + 5)
    image = panel.content.grab().toImage()
    assert image.pixelColor(gutter) == QColor(theme["panel"])
    card_image = cards[0].grab().toImage()
    assert card_image.pixelColor(card_image.width()//2, card_image.height()-7) == QColor(theme["card"])
    assert panel.scroll.horizontalScrollBar().maximum() == 0
    panel.close()


def test_old_shared_process_and_continuous_settings_merge_silently(app):
    from software_guard_ui import SoftwareGuardWidget
    panel = SoftwareGuardWidget()
    changes = []
    panel.changed.connect(changes.append)
    panel.set_value({"enabled": {"seewo_whiteboard3": True}})
    assert panel.cards["seewo_whiteboard5"].value()
    assert panel.value()["enabled"]["seewo_whiteboard5"]
    panel.set_value({"continuous_seewo5": True})
    assert panel.cards["seewo_whiteboard5"].value()
    assert not changes
