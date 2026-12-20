# SPDX-License-Identifier: GPL-3.0-or-later
"""One-click companion installation with truthful queued/installed feedback."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDialog, QFileDialog, QInputDialog, QLabel, QVBoxLayout, QWidget

import classisland_plugin_install as installer
from wrapping_controls import WrappingButton
from i18n import tr


class PluginInstallWidget(QWidget):
    def __init__(self, panel, parent=None):
        super().__init__(parent)
        self.panel = panel
        self.selected = None
        self._dialog = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.button = WrappingButton(tr('ci_plugin_install'))
        self.button.clicked.connect(self.install)
        layout.addWidget(self.button)
        self.result = QLabel()
        self.button.setToolTip(tr('ci_plugin_hint'))
        self.result.setWordWrap(True)
        self.result.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.result)
        context = panel.runtime_context
        self.button.setEnabled(not context.paths.practice and not context.embedded)

    def _exec_dialog(self, dialog):
        self._dialog = dialog
        lifecycle = self.panel.lifecycle
        try:
            lifecycle.register_teaching_window(dialog)
            return dialog.exec() == QDialog.DialogCode.Accepted
        finally:
            lifecycle.unregister_tool_window(dialog)
            self._dialog = None
            dialog.deleteLater()

    def hideEvent(self, event):
        if self._dialog is not None:
            self._dialog.reject()
        super().hideEvent(event)

    def _choose(self):
        hosts = installer.discover_installations()
        if self.selected is not None and not hosts:
            try:
                return installer.locate_installation(self.selected)
            except (OSError, ValueError):
                self.selected = None
        if len(hosts) == 1:
            return hosts[0]
        if len(hosts) > 1:
            labels = [str(host.data_dir) for host in hosts]
            dialog = QInputDialog(self)
            dialog.setWindowTitle(tr('ci_choose_instance'))
            dialog.setLabelText(tr('ci_choose_instance_hint'))
            dialog.setComboBoxItems(labels)
            dialog.setComboBoxEditable(False)
            return hosts[labels.index(dialog.textValue())] if self._exec_dialog(dialog) else None
        dialog = QFileDialog(self, tr('ci_choose_folder'))
        dialog.setOption(QFileDialog.Option.DontUseNativeDialog, True)
        dialog.setOption(QFileDialog.Option.ShowDirsOnly, True)
        dialog.setFileMode(QFileDialog.FileMode.Directory)
        if self._exec_dialog(dialog) and dialog.selectedFiles():
            return installer.locate_installation(dialog.selectedFiles()[0])
        return None

    def install(self):
        context = self.panel.runtime_context
        if context.paths.practice or context.embedded or not context.ui_active:
            return
        self.button.setEnabled(False)
        try:
            bundle = installer.load_bundle(context.paths.resource_dir)
            host = self._choose()
            if host is None or not context.ui_active or getattr(self.panel, '_teaching_suspended', False):
                return
            self.selected = host.executable
            result = installer.stage_install(bundle, host)
            self.result.setText(tr('ci_plugin_' + result) + '\n' + str(host.data_dir))
        except installer.InstallError as exc:
            keys = {
                'host_not_found': 'ci_plugin_host_not_found',
                'unsupported_host': 'ci_plugin_unsupported',
                'bundle_stale': 'ci_plugin_stale',
                'bundle_missing': 'ci_plugin_missing',
                'pending_conflict': 'ci_plugin_conflict',
            }
            self.result.setText(tr(keys.get(str(exc), 'ci_plugin_failed')))
        except (OSError, ValueError):
            self.result.setText(tr('ci_plugin_write_failed'))
        finally:
            self.button.setEnabled(True)
