# SPDX-License-Identifier: GPL-3.0-or-later
"""Install and opt in to offline handwriting from the application's settings."""
from __future__ import annotations

from pathlib import Path
import tempfile
import threading
import weakref

from PyQt6 import sip
from PyQt6.QtCore import QEvent, QObject, QThread, Qt, pyqtSignal
from PyQt6.QtWidgets import QComboBox, QDoubleSpinBox, QFileDialog, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget
from wrapping_controls import WrappingButton, WrappingCheckBox
from handwriting_components import ComponentError, ComponentStore, MAX_DESCRIPTOR, _local, download_component
from handwriting_component_ipc import recognize_with_component, self_test_component

_LIVE_INSTALLERS = set()
_MESSAGES = {
    "invalid_signature": "组件签名验证失败，请重新下载官方组件。",
    "checksum_mismatch": "组件文件不完整或已损坏，请重新下载。",
    "incompatible_component": "此组件与当前软件不兼容，请下载匹配的官方组件。",
    "self_test_failed": "本地识别自检未通过，组件尚未安装完成。",
    "not_published": "两条官方线路均尚未提供此版本的识别组件（404）。请导入官方离线组件包；反复切换线路无法解决资源未发布的问题。",
    "download_failed": "已尝试两条官方线路，仍无法完成下载。请检查网络后重试，或导入官方离线组件包。",
    "untrusted_download": "下载地址验证失败，未安装组件。",
    "cancelled": "已取消安装，未启用手写识别。",
}


class _InstallWorker(QThread):
    phase_changed = pyqtSignal(str, int, int)
    completed = pyqtSignal(str)

    def __init__(self, store, source, archive=None):
        super().__init__()
        self.store, self.source, self.archive = store, source, archive
        self.cancel_event = threading.Event()

    def run(self):
        try:
            with tempfile.TemporaryDirectory(prefix="myscreendraw-component-download-") as temporary:
                if self.archive is None:
                    archive, raw = download_component(Path(temporary) / "component.zip", source=self.source,
                        cancel_event=self.cancel_event, progress=self.phase_changed.emit)
                else:
                    archive = _local(self.archive)
                    descriptor = _local(archive.with_suffix(".json"))
                    if descriptor.stat().st_size > MAX_DESCRIPTOR:
                        raise ComponentError("invalid_descriptor")
                    raw = descriptor.read_bytes()
                self.store.install(archive, raw, self_test=self_test_component,
                    cancel_event=self.cancel_event, progress=self.phase_changed.emit)
            self.completed.emit("")
        except ComponentError as error:
            self.completed.emit(error.code)
        except Exception:
            self.completed.emit("installation_failed")


class HandwritingComponentManager(QObject):
    changed = pyqtSignal()

    def __init__(self, panel, root):
        super().__init__(panel)
        self.panel = panel
        self.store = ComponentStore(root)
        self._worker = None
        self.phase, self.progress, self.error = "not_installed", (0, 0), ""
        self.ready = False
        self.refresh()

    @property
    def busy(self):
        return self._worker is not None

    def refresh(self):
        try:
            self.ready = self.store.current() is not None
            self.phase = "installed" if self.ready else "not_installed"
        except ComponentError:
            self.ready = False
            self.phase = "damaged"
        self.changed.emit()

    def recognize(self, image, _bundle=None, cancel_event=None):
        return recognize_with_component(self.store, image, cancel_event)

    def install(self, archive=None):
        if self.busy or self.panel.runtime_context.paths.practice:
            return False
        if not self.panel.classisland.authorize("settings"):
            return False
        self.panel.set_handwriting_preferences(enabled=False)
        self.error = ""
        self.phase, self.progress = "downloading" if archive is None else "verifying", (0, 0)
        worker = _InstallWorker(self.store, self.panel.ocr_download_source, archive)
        self._worker = worker
        _LIVE_INSTALLERS.add(worker)
        worker.phase_changed.connect(self._phase, Qt.ConnectionType.QueuedConnection)
        worker.completed.connect(self._completed, Qt.ConnectionType.QueuedConnection)
        worker.finished.connect(self._finished, Qt.ConnectionType.QueuedConnection)
        worker.finished.connect(lambda worker=worker: _release_installer(worker))
        self.destroyed.connect(lambda _=None, event=worker.cancel_event: event.set())
        self.changed.emit()
        worker.start()
        return True

    def _phase(self, phase, done, total):
        self.phase, self.progress = phase, (done, total)
        self.changed.emit()

    def _completed(self, error):
        self.error = _MESSAGES.get(error, "组件安装失败，请重试或导入官方离线组件包。") if error else ""
        self.refresh()

    def _finished(self):
        self._worker = None
        self.changed.emit()

    def cancel(self):
        if self._worker is not None:
            self._worker.cancel_event.set()
            self.phase = "cancelling"
            self.changed.emit()

    def uninstall(self):
        host = self.panel.handwriting_ocr
        if self.busy or (host is not None and host.adapter.busy) or self.panel.runtime_context.paths.practice:
            return False
        if not self.panel.classisland.authorize("settings"):
            return False
        self.panel.set_handwriting_preferences(enabled=False)
        try:
            self.store.uninstall()
            self.error = ""
        except (OSError, ComponentError):
            self.error = "无法移除组件，请关闭识别任务后重试。"
        self.refresh()
        return not self.ready

    def shutdown(self, timeout_ms=0):
        self.cancel()
        return self._worker is None or self._worker.wait(timeout_ms)


def _release_installer(worker):
    _LIVE_INSTALLERS.discard(worker)
    worker.deleteLater()


class _SettingsWatcher(QObject):
    def __init__(self, window, widget):
        super().__init__(window)
        self._widget = weakref.ref(widget)
        window.installEventFilter(self)

    def eventFilter(self, watched, event):
        widget = self._widget()
        if widget is not None and not sip.isdeleted(widget) and event.type() in (QEvent.Type.Hide, QEvent.Type.Close):
            picker = widget._picker
            if picker is not None and not sip.isdeleted(picker):
                picker.reject()
        return False


class HandwritingComponentWidget(QWidget):
    def __init__(self, panel, parent=None):
        super().__init__(parent)
        self.panel = panel
        self.manager = panel._ensure_handwriting_components()
        self._picker = None
        self.setObjectName("HandwritingSettings")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        title = QLabel("手写识别", self)
        title.setObjectName("SettingsSection")
        layout.addWidget(title)
        self.status_label = QLabel(self)
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self.source_combo = QComboBox(self)
        self.source_combo.setAccessibleName("识别组件下载线路")
        self.source_combo.addItem("国内线路（GitCode）", "gitcode")
        self.source_combo.addItem("备用线路（GitHub）", "github")
        self.source_combo.setCurrentIndex(self.source_combo.findData(panel.ocr_download_source))
        self.source_combo.currentIndexChanged.connect(lambda _: panel.set_handwriting_preferences(download_source=self.source_combo.currentData()))
        layout.addWidget(self.source_combo)
        self.install_button = WrappingButton("下载并安装", self)
        self.install_button.clicked.connect(lambda: self.manager.install())
        layout.addWidget(self.install_button)
        self.progress_bar = QProgressBar(self)
        layout.addWidget(self.progress_bar)
        self.cancel_button = WrappingButton("取消安装", self)
        self.cancel_button.clicked.connect(self.manager.cancel)
        layout.addWidget(self.cancel_button)
        self.import_button = WrappingButton("导入离线组件包…", self)
        self.import_button.clicked.connect(self._import)
        layout.addWidget(self.import_button)
        self.enable_checkbox = WrappingCheckBox("启用手写识别", self)
        self.enable_checkbox.toggled.connect(lambda checked: panel.set_handwriting_preferences(enabled=checked))
        layout.addWidget(self.enable_checkbox)
        self.auto_checkbox = WrappingCheckBox("写完自动识别", self)
        self.auto_checkbox.toggled.connect(lambda checked: panel.set_handwriting_preferences(automatic=checked))
        layout.addWidget(self.auto_checkbox)
        pause_label = QLabel("停笔后等待（秒）", self)
        layout.addWidget(pause_label)
        self.delay_spin = QDoubleSpinBox(self)
        self.delay_spin.setRange(.5, 5.0)
        self.delay_spin.setSingleStep(.1)
        self.delay_spin.setDecimals(1)
        self.delay_spin.setAccessibleName(pause_label.text())
        pause_label.setBuddy(self.delay_spin)
        self.delay_spin.valueChanged.connect(lambda seconds: panel.set_handwriting_preferences(delay_ms=round(seconds * 1000)))
        layout.addWidget(self.delay_spin)
        result_label = QLabel("识别后的文字", self)
        layout.addWidget(result_label)
        self.output_combo = QComboBox(self)
        self.output_combo.addItem("新增文本，保留原笔迹", "add")
        self.output_combo.addItem("替换原笔迹为文本", "replace")
        self.output_combo.setAccessibleName(result_label.text())
        result_label.setBuddy(self.output_combo)
        self.output_combo.currentIndexChanged.connect(lambda _: panel.set_handwriting_preferences(output_mode=self.output_combo.currentData()))
        layout.addWidget(self.output_combo)
        hint = QLabel("框选笔迹后点“识”可校对结果；自动识别只处理新写笔迹。低置信度或失败时保留笔迹，可框选后手动识别。安装完成后需主动启用，识别过程不联网。", self)
        hint.setObjectName("SettingsHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.uninstall_button = WrappingButton("卸载识别组件", self)
        self.uninstall_button.clicked.connect(self.manager.uninstall)
        layout.addWidget(self.uninstall_button)
        self.manager.changed.connect(self.refresh)
        self._settings_watcher = _SettingsWatcher(panel.settings_panel, self)
        self.refresh()

    def refresh(self):
        panel, manager = self.panel, self.manager
        enabled = bool(panel.ocr_enabled and manager.ready)
        if manager.busy:
            messages = dict(downloading="正在下载识别组件…", verifying="正在校验组件文件…",
                            switching_source_github="当前线路不可用，正在尝试 GitHub…",
                            switching_source_gitcode="当前线路不可用，正在尝试 GitCode…",
                            self_testing="正在本地自检…", cancelling="正在取消安装…", installed="自检通过，等待启用。")
            message = messages.get(manager.phase, "正在准备识别组件…")
        elif manager.error:
            message = manager.error
        elif manager.ready:
            message = "已启用，可离线识别。" if enabled else "已安装，本地自检通过；请点击启用。"
        else:
            message = "组件未安装，点击“下载并安装”准备离线识别。" if manager.phase != "damaged" else "组件文件损坏，请重新安装。"
        self.status_label.setText(message)
        practice = panel.runtime_context.paths.practice
        host_busy = panel.handwriting_ocr is not None and panel.handwriting_ocr.adapter.busy
        self.install_button.setText("重新下载安装" if manager.ready or manager.phase == "damaged" else "下载并安装")
        self.install_button.setEnabled(not manager.busy and not practice and not host_busy)
        self.import_button.setEnabled(not manager.busy and not practice and not host_busy)
        self.source_combo.setEnabled(not manager.busy)
        self.cancel_button.setVisible(manager.busy)
        self.progress_bar.setVisible(manager.busy)
        done, total = manager.progress
        self.progress_bar.setRange(0, 100 if total else 0)
        if total:
            self.progress_bar.setValue(min(100, round(done * 100 / total)))
        for widget, value in ((self.enable_checkbox, enabled), (self.auto_checkbox, panel.ocr_auto)):
            widget.blockSignals(True)
            widget.setChecked(value)
            widget.blockSignals(False)
        self.enable_checkbox.setEnabled(manager.ready and not manager.busy)
        self.delay_spin.blockSignals(True)
        self.delay_spin.setValue(panel.ocr_pause_ms / 1000)
        self.delay_spin.blockSignals(False)
        self.output_combo.blockSignals(True)
        self.output_combo.setCurrentIndex(self.output_combo.findData(panel.ocr_output_mode))
        self.output_combo.blockSignals(False)
        self.source_combo.blockSignals(True)
        self.source_combo.setCurrentIndex(self.source_combo.findData(panel.ocr_download_source))
        self.source_combo.blockSignals(False)
        self.uninstall_button.setEnabled(not manager.busy and not host_busy and not practice and manager.phase != "not_installed")

    def _import(self):
        if self._picker is not None:
            self._picker.show()
            return
        if not self.panel.classisland.authorize("settings"):
            return
        picker = QFileDialog(self.panel, "选择官方离线识别组件包")
        picker.setOption(QFileDialog.Option.DontUseNativeDialog, True)
        picker.setFileMode(QFileDialog.FileMode.ExistingFile)
        picker.setNameFilter("识别组件包（*.zip）")
        self._picker = picker
        self.panel.lifecycle.register_teaching_window(picker)
        picker.finished.connect(self._import_finished)
        picker.open()

    def _import_finished(self, code):
        picker, self._picker = self._picker, None
        if code == QFileDialog.DialogCode.Accepted and picker.selectedFiles():
            self.manager.install(picker.selectedFiles()[0])
        self.panel.lifecycle.unregister_tool_window(picker)
        picker.deleteLater()
