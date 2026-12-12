# SPDX-License-Identifier: GPL-3.0-or-later
"""Real Qt dialogs on an offscreen canvas; native stacking is substituted."""
from unittest.mock import Mock
import json

import pytest
from PyQt6 import sip
from PyQt6.QtCore import QCoreApplication, QEvent, QTimer, Qt
from PyQt6.QtWidgets import QApplication, QDialog, QFileDialog, QInputDialog, QMessageBox, QProgressDialog, QWidget

import classisland_ui as classroom_ui
import software_guard_integration as software_ui
from software_guard import TARGET_BY_ID
from test_classisland_integration import rig
from test_classisland_schedule import at
from test_classisland_ui import synthetic
from test_classisland_plugin_install import host
from test_software_guard_integration import sample as pin_sample


@pytest.fixture
def surface(rig, monkeypatch):
    import main
    rig.panel.runtime_context.activate()
    rig.move(at(8, 39))
    rig.panel.build_settings_panel()
    rig.panel.settings_panel.show()
    rig.panel.set_drawing_mode(True)
    rig.owner = Mock()
    rig.order = Mock(return_value=(False, None, set()))
    monkeypatch.setattr(main, "set_window_owner", rig.owner)
    monkeypatch.setattr(main, "enforce_topmost_order", rig.order)
    monkeypatch.setattr(main, "mark_tool_window", Mock())
    monkeypatch.setattr(main, "disable_touch_gestures", Mock())
    return rig


def check_stack(surface, dialog, *, independent=False):
    panel, canvas = surface.panel, surface.canvas
    assert dialog.isVisible()
    assert dialog in panel.lifecycle.teaching_windows()
    assert not dialog.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    stack = panel.floating_stack()
    assert stack.index(dialog) < stack.index(panel.settings_panel)
    for _ in range(3):
        panel._bound_key = None
        panel.bind_topmost_stack()
        chain = surface.order.call_args.args[0]
        assert chain.index(int(dialog.winId())) < chain.index(int(canvas.winId()))
    if independent:
        assert not any(call.args[0] == int(dialog.winId()) for call in surface.owner.call_args_list)
    else:
        assert any(call.args == (int(dialog.winId()), int(canvas.winId()))
                   for call in surface.owner.call_args_list)


@pytest.mark.parametrize('choice', ['folder', 'instance'])
def test_plugin_install_choice_is_managed_and_cancel_does_not_install(surface, monkeypatch, choice):
    from pathlib import Path
    from types import SimpleNamespace
    import classisland_plugin_install as installer
    from classisland_plugin_ui import PluginInstallWidget
    widget = PluginInstallWidget(surface.panel, surface.panel.settings_panel)
    hosts = () if choice == 'folder' else tuple(SimpleNamespace(data_dir=Path(name)) for name in ('one', 'two'))
    monkeypatch.setattr(installer, 'discover_installations', lambda: hosts)
    kind = QFileDialog if choice == 'folder' else QInputDialog
    original = kind.exec
    seen, errors = [], []

    def execute(dialog):
        seen.append(dialog)
        assert dialog in surface.panel.lifecycle.teaching_windows()
        def inspect():
            try:
                check_stack(surface, dialog)
                if choice == 'folder':
                    assert dialog.testOption(QFileDialog.Option.DontUseNativeDialog)
                    assert dialog.fileMode() == QFileDialog.FileMode.Directory
            except Exception as exc:
                errors.append(str(exc))
            finally:
                dialog.reject()
        QTimer.singleShot(0, inspect)
        return original(dialog)

    monkeypatch.setattr(kind, 'exec', execute)
    monkeypatch.setattr(QFileDialog, 'getExistingDirectory', lambda *args: '')
    monkeypatch.setattr(QInputDialog, 'getItem', lambda *args: ('', False))
    assert widget._choose() is None
    assert len(seen) == 1 and not errors, errors
    assert seen[0] not in surface.panel.lifecycle.teaching_windows()


def test_hiding_plugin_install_section_cancels_folder_dialog(surface, monkeypatch):
    import classisland_plugin_install as installer
    from classisland_plugin_ui import PluginInstallWidget
    window = QWidget()
    widget = PluginInstallWidget(surface.panel, window)
    window.show()
    widget.show()
    monkeypatch.setattr(installer, 'discover_installations', lambda: ())
    original = QFileDialog.exec
    timed_out = []

    def execute(dialog):
        QTimer.singleShot(0, window.hide)
        watchdog = QTimer(dialog)
        watchdog.setSingleShot(True)
        watchdog.timeout.connect(lambda: (timed_out.append(True), dialog.reject()))
        watchdog.start(1000)
        result = original(dialog)
        watchdog.stop()
        return result

    monkeypatch.setattr(QFileDialog, 'exec', execute)
    monkeypatch.setattr(QFileDialog, 'getExistingDirectory', lambda *args: '')
    assert widget._choose() is None
    assert not timed_out
    assert widget._dialog is None
    window.deleteLater()


@pytest.mark.parametrize('choice', ['folder', 'instance'])
def test_plugin_install_selection_stages_only_accepted_instance(surface, host, monkeypatch, choice):
    from types import SimpleNamespace
    import classisland_plugin_install as installer
    from classisland_plugin_ui import PluginInstallWidget
    widget = PluginInstallWidget(surface.panel, surface.panel.settings_panel)
    hosts = () if choice == 'folder' else (SimpleNamespace(data_dir=host.data_dir/'other'), host)
    monkeypatch.setattr(installer, 'discover_installations', lambda: hosts)
    kind = QFileDialog if choice == 'folder' else QInputDialog
    original = kind.exec
    timed_out = []

    def execute(dialog):
        if choice == 'folder':
            dialog.setDirectory(str(host.executable.parent))
            dialog.selectFile(str(host.executable.parent))
        else:
            dialog.setTextValue(str(host.data_dir))
        QTimer.singleShot(0, dialog.accept)
        watchdog = QTimer(dialog)
        watchdog.setSingleShot(True)
        watchdog.timeout.connect(lambda: (timed_out.append(True), dialog.reject()))
        watchdog.start(1500)
        result = original(dialog)
        watchdog.stop()
        return result

    monkeypatch.setattr(kind, 'exec', execute)
    widget.install()
    assert not timed_out
    assert '准备安装' in widget.result.text()
    assert (host.data_dir/'Cache/PluginPackages/myscreendraw.automation.cipx').is_file()
    assert not (host.data_dir/'other').exists()


def observe_modal(surface, monkeypatch, kind):
    original = kind.exec
    seen, errors = [], []

    def execute(dialog):
        seen.append(dialog)
        # Check BEFORE Qt enters the modal loop (and before its Show event).
        if dialog not in surface.panel.lifecycle.teaching_windows():
            errors.append("dialog was not registered before exec")

        def inspect_and_close():
            try:
                check_stack(surface, dialog)
                assert QApplication.activeModalWidget() is dialog
                if isinstance(dialog, QFileDialog):
                    assert dialog.testOption(QFileDialog.Option.DontUseNativeDialog)
                    assert dialog.fileMode() == QFileDialog.FileMode.ExistingFile
                if isinstance(dialog, QMessageBox):
                    assert dialog.textFormat() == Qt.TextFormat.PlainText
            except Exception as error:
                errors.append(str(error))
            finally:
                dialog.reject()

        QTimer.singleShot(0, inspect_and_close)
        return original(dialog)

    monkeypatch.setattr(kind, "exec", execute)
    # Legacy static native helpers cannot be observed/managed. Never open them
    # even on the broken implementation: record the missing layer and cancel.
    def unmanaged(*args, **kwargs):
        errors.append("static dialog bypasses the canvas layer")
        return ("", "")
    def unmanaged_question(*args, **kwargs):
        unmanaged()
        return QMessageBox.StandardButton.No
    monkeypatch.setattr(QFileDialog, "getOpenFileName", unmanaged)
    monkeypatch.setattr(QMessageBox, "question", unmanaged_question)
    return seen, errors


def test_custom_process_warning_is_above_canvas_and_cancel_keeps_disabled(surface, monkeypatch):
    widget = surface.panel.software_guard.widget
    widget.custom_name_edit.setText("classroomboard.exe")
    widget.custom_add_button.click()
    seen, errors = observe_modal(surface, monkeypatch, QMessageBox)
    widget.custom_cards["classroomboard.exe"].checkbox.click()
    assert not errors, errors
    assert len(seen) == 1
    assert not widget.custom_cards["classroomboard.exe"].value()
    assert seen[0] not in surface.panel.lifecycle.teaching_windows()


def test_hiding_settings_cancels_custom_process_confirmation(surface, monkeypatch):
    widget = surface.panel.software_guard.widget
    widget.custom_name_edit.setText("classroomboard.exe")
    widget.custom_add_button.click()
    # Make the nested settings section visible without interacting with a desktop.
    window = QWidget()
    widget.setParent(window)
    window.show()
    widget.show()
    original = QMessageBox.exec
    outcomes, timed_out = [], []
    def execute(box):
        QTimer.singleShot(0, window.hide)
        watchdog = QTimer(box)
        watchdog.setSingleShot(True)
        watchdog.timeout.connect(lambda: (timed_out.append(True), box.reject()))
        watchdog.start(1500)
        result = original(box)
        watchdog.stop()
        outcomes.append((result, box.isVisible()))
        return result
    monkeypatch.setattr(QMessageBox, "exec", execute)
    widget.custom_cards["classroomboard.exe"].checkbox.click()
    assert not widget.custom_cards["classroomboard.exe"].value()
    assert outcomes and not outcomes[0][1]
    assert not timed_out
    assert widget._custom_confirmation is None
    window.deleteLater()


@pytest.mark.parametrize("whiteboard", [True, False])
@pytest.mark.parametrize("entry", ["verify", "set_password", "clear_password", "profile"])
def test_classroom_modal_is_above_canvas_and_released(surface, monkeypatch, whiteboard, entry):
    if whiteboard:
        surface.canvas.enter_whiteboard()
    widget = surface.guard.widget
    kind = {"verify": classroom_ui.PasswordDialog, "set_password": classroom_ui.PasswordDialog,
            "clear_password": QMessageBox, "profile": QFileDialog}[entry]
    seen, errors = observe_modal(surface, monkeypatch, kind)
    if entry == "verify":
        surface.move(at(8, 45))
        assert not surface.guard.authorize("annotation")
    elif entry == "set_password":
        widget.set_password()
    elif entry == "clear_password":
        widget.clear_password()
    else:
        widget.choose_import()
    assert not errors, errors
    assert len(seen) == 1
    dialog = seen[0]
    assert not dialog.isVisible()
    assert dialog not in surface.panel.lifecycle.teaching_windows()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert sip.isdeleted(dialog)
    assert QApplication.activeModalWidget() is None


@pytest.mark.parametrize("action", ["annotation", "settings"])
@pytest.mark.parametrize("instant", [at(8, 49, 30), at(8, 50), at(9, 30)])
def test_managed_password_timer_releases_at_safe_boundary(surface, monkeypatch, action, instant):
    surface.move(at(8, 49, 29))
    original = classroom_ui.PasswordDialog.exec
    seen, timed_out = [], []

    def execute(dialog):
        seen.append(dialog)
        assert dialog in surface.panel.lifecycle.teaching_windows()
        dialog.password_edit.setText("synthetic unfinished input")
        boundary = QTimer(dialog)
        boundary.setSingleShot(True)
        boundary.timeout.connect(lambda: surface.move(instant))
        boundary.start(10)
        watchdog = QTimer(dialog)
        watchdog.setSingleShot(True)
        def timeout():
            timed_out.append(True)
            dialog.reject()
        watchdog.timeout.connect(timeout)
        watchdog.start(1500)
        result = original(dialog)  # The real PasswordDialog timer must close it.
        watchdog.stop()
        return result

    monkeypatch.setattr(classroom_ui.PasswordDialog, "exec", execute)
    assert surface.guard.authorize(action)
    assert not timed_out and len(seen) == 1
    dialog = seen[0]
    assert not dialog.verified
    assert not dialog.password_edit.text() and not dialog.timer.isActive()
    assert not surface.guard._grants
    assert dialog not in surface.panel.lifecycle.teaching_windows()
    assert QApplication.activeModalWidget() is None


def test_managed_profile_choice_applies_selected_file_only_after_accept(surface, monkeypatch, tmp_path):
    path = tmp_path / "课堂 档案.json"
    original_bytes = json.dumps(synthetic()).encode("utf-8")
    path.write_bytes(original_bytes)
    original_exec = QFileDialog.exec
    seen, timed_out = [], []
    def choose(dialog):
        seen.append(dialog)
        dialog.setDirectory(str(tmp_path))
        dialog.selectFile(str(path))
        QTimer.singleShot(0, dialog.accept)
        watchdog = QTimer(dialog)
        watchdog.setSingleShot(True)
        def timeout():
            timed_out.append(True)
            dialog.reject()
        watchdog.timeout.connect(timeout)
        watchdog.start(1500)
        result = original_exec(dialog)
        watchdog.stop()
        return result
    monkeypatch.setattr(QFileDialog, "exec", choose)
    imported = []
    surface.guard.widget.profile_imported.connect(imported.append)
    surface.guard.widget.choose_import()
    assert len(imported) == 1
    assert not timed_out and len(seen) == 1
    assert path.read_bytes() == original_bytes
    assert seen[0] not in surface.panel.lifecycle.teaching_windows()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert sip.isdeleted(seen[0])


@pytest.mark.parametrize("pause", ["background", "teaching"])
def test_preflight_delayed_raise_respects_background_and_teaching(surface, monkeypatch, pause):
    surface.move(at(8, 49, 30))
    surface.guard.tick()
    dialog = surface.guard.dialog
    raised = Mock()
    monkeypatch.setattr(surface.panel, "raise_floating", raised)
    try:
        if pause == "background":
            surface.panel.lifecycle.hide_to_background()
        else:
            surface.panel._teaching_suspended = True
            dialog.hide()
        QApplication.processEvents()
        assert dialog.isVisible() == (pause == "background")
        assert (dialog in surface.panel.floating_stack()) == (pause == "background")
        raised.assert_not_called()
        surface.guard.shutdown()
        assert surface.guard.dialog is None
        assert dialog not in surface.panel.lifecycle.teaching_windows()
    finally:
        surface.panel._teaching_suspended = False
    assert QApplication.activeModalWidget() is None


@pytest.mark.parametrize("whiteboard", [True, False])
def test_preflight_is_nonmodal_above_canvas_and_released(surface, whiteboard):
    if whiteboard:
        surface.canvas.enter_whiteboard()
    surface.move(at(8, 49, 30))
    surface.guard.tick()
    dialog = surface.guard.dialog
    assert dialog is not None
    check_stack(surface, dialog, independent=True)
    assert dialog.windowModality() == Qt.WindowModality.NonModal
    assert QApplication.activeModalWidget() is None
    dialog.reject()
    assert surface.guard.dialog is None
    assert dialog not in surface.panel.lifecycle.teaching_windows()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert sip.isdeleted(dialog)


@pytest.mark.parametrize("whiteboard", [True, False])
def test_process_switch_above_canvas_does_not_ask_for_a_path_or_open_a_modal(surface, monkeypatch, whiteboard):
    if whiteboard:
        surface.canvas.enter_whiteboard()
    guard = surface.panel.software_guard
    monkeypatch.setattr(guard.controller, "start", lambda: None)
    def unexpected(*args, **kwargs):
        pytest.fail("The process switch must not open a modal")
    monkeypatch.setattr(QFileDialog, "exec", unexpected)
    monkeypatch.setattr(QMessageBox, "exec", unexpected)
    monkeypatch.setattr(QProgressDialog, "exec", unexpected)
    card = guard.widget.cards["seewo_camera"]
    before = surface.panel.lifecycle.teaching_windows()
    card.checkbox.click()
    assert guard.value["enabled"]["seewo_camera"]
    assert guard.controller.engine.adapter._native is None
    assert surface.panel.lifecycle.teaching_windows() == before
    assert QApplication.activeModalWidget() is None
    card.checkbox.click()
