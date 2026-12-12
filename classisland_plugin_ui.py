# SPDX-License-Identifier: GPL-3.0-or-later
"""One-click companion installation with truthful queued/installed feedback."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDialog, QFileDialog, QInputDialog, QLabel, QVBoxLayout, QWidget

import classisland_plugin_install as installer
from wrapping_controls import WrappingButton


def _text(zh, en):
    import i18n
    return zh if i18n.CURRENT == 'zh' else en


class PluginInstallWidget(QWidget):
    def __init__(self, panel, parent=None):
        super().__init__(parent)
        self.panel = panel
        self.selected = None
        self._dialog = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.button = WrappingButton(_text('一键安装 / 更新 ClassIsland 配套插件',
                                          'Install / update the ClassIsland companion'))
        self.button.clicked.connect(self.install)
        layout.addWidget(self.button)
        self.result = QLabel(_text('使用软件附带的离线插件包。准备安装后，重启 ClassIsland 生效。',
            'Uses the bundled offline plugin. Restart ClassIsland after staging the installation.'))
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
            dialog.setWindowTitle(_text('选择 ClassIsland', 'Choose ClassIsland'))
            dialog.setLabelText(_text('发现多个实例，选择要安装插件的实例：', 'Choose the instance to install into:'))
            dialog.setComboBoxItems(labels)
            dialog.setComboBoxEditable(False)
            return hosts[labels.index(dialog.textValue())] if self._exec_dialog(dialog) else None
        dialog = QFileDialog(self,
            _text('选择 ClassIsland 安装目录', 'Choose the ClassIsland installation folder'))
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
            messages = {
                'staged': ('插件已准备安装，请重启 ClassIsland；随后开启联动并复制配对信息完成连接。',
                           'Plugin staged. Restart ClassIsland, enable automation, then copy pairing information to connect.'),
                'pending': ('此插件已在安装队列中，请重启 ClassIsland。',
                            'This plugin is already queued. Restart ClassIsland.'),
                'installed': ('已安装相同版本。如未连接，请在 ClassIsland 中确认插件已启用并完成配对。',
                              'The same version is installed. Check that it is enabled in ClassIsland and complete pairing.'),
                'newer_installed': ('ClassIsland 已安装更新版本，已保留。',
                                    'ClassIsland already has a newer version; it was kept.'),
                'newer_pending': ('安装队列中已有更新版本，已保留；请重启 ClassIsland。',
                                  'A newer version is already queued; it was kept. Restart ClassIsland.'),
            }
            self.result.setText(_text(*messages[result]) + '\n' + str(host.data_dir))
        except installer.InstallError as exc:
            messages = {
                'host_not_found': ('未找到有效的 ClassIsland，请选择包含程序的安装目录，并先运行一次 ClassIsland。', 'Choose a valid ClassIsland installation folder and run ClassIsland once first.'),
                'unsupported_host': ('此插件需要 ClassIsland 2.1.0.1 或更新的 2.x 版本，请先更新 ClassIsland。', 'Update ClassIsland to version 2.1.0.1 or a newer 2.x version first.'),
                'bundle_stale': ('配套插件与当前源码不一致，请重新构建插件包。', 'Rebuild the companion: its bundled package does not match the current sources.'),
                'bundle_missing': ('软件附带的插件包缺失，请重新解压完整的 MyScreenDraw 安装包。', 'The bundled plugin is missing. Extract a complete MyScreenDraw package.'),
                'pending_conflict': ('安装队列中存在冲突或损坏的插件包，请先在 ClassIsland 中处理后重试。', 'Resolve the conflicting or damaged pending package in ClassIsland, then retry.'),
            }
            self.result.setText(_text(*messages.get(str(exc),
                ('无法安装：插件包或安装目录校验未通过，请检查后重试。', 'Installation failed validation. Check the plugin package and installation folder.'))))
        except (OSError, ValueError):
            self.result.setText(_text('安装未完成，请检查 ClassIsland 目录的写入权限和剩余空间后重试。',
                                      'Installation did not complete. Check folder permissions and free space, then retry.'))
        finally:
            self.button.setEnabled(True)
