# SPDX-License-Identifier: GPL-3.0-or-later
"""Host integration for checked teaching software process names."""
import ntpath
import re
from dataclasses import asdict
from PyQt6.QtCore import QObject, QTimer
from software_guard import (GuardController, GuardEngine, GuardSettings, TARGET_BY_ID,
    TrustedProductIdentity, WindowsProcessAdapter, _CtypesWin32, _path, is_hite_camera,
    target_for_id)

# Product resource evidence must agree with the selected catalog entry. This is
# a user-authorized local pin, not a claim of a vendor signature verification.
# Exact, unambiguous resource labels only; intentionally sparse. In particular,
# EasiNote does not identify the light/5C variants, and a vendor name such as
# Seewo/Hite/AMDox does not identify a product. Unreviewed entries fail closed.
# These labels constrain local enrollment; they are NOT vendor signature evidence.
_PRODUCT_NAMES = {
    "seewo_whiteboard5": frozenset(("easinote",)),
    "seewo_whiteboard3": frozenset(("easinote",)),
    "hite_annotation": frozenset(("hiteannotation",)),
    "microsoft_whiteboard": frozenset(("microsoft whiteboard",)),
}


def _product_allowed(target_id, name, versions):
    target = TARGET_BY_ID.get(target_id)
    return (target is not None and not is_hite_camera(name)
            and name.casefold() in _PRODUCT_NAMES.get(target_id, ())
            and bool(versions)
            and all(re.fullmatch(r"[0-9]+(?:[.,][0-9]+){1,3}", version)
                    and (target.version_major is None
                         or int(re.split(r"[.,]", version)[0]) == target.version_major)
                    for version in versions))


def encode_identities(identities):
    rows = []
    for rule in identities:
        row = asdict(rule)
        row["versions"], row["sha256s"] = list(rule.versions), list(rule.sha256s)
        rows.append(row)
    return {"version": 1, "identities": rows}


def decode_identities(value):
    try:
        if not isinstance(value, dict) or value.get("version") != 1:
            return ()
        entries = value.get("identities", [])
        if not isinstance(entries, list) or len(entries) > 64:
            return ()
        rules = tuple(TrustedProductIdentity(**entry) for entry in entries)
        if any(rule.executable not in TARGET_BY_ID[rule.target_id].executables
               or not _product_allowed(rule.target_id, rule.product_name, rule.versions)
               for rule in rules):
            return ()
        return tuple(dict.fromkeys(rules))
    except (TypeError, ValueError, AttributeError):
        return ()


def identity_from_selected_file(target_id, path, product):
    target = TARGET_BY_ID.get(target_id)
    name = ntpath.basename(_path(path))
    if target is None or name not in target.executables:
        raise ValueError("unapproved_executable")
    if not _product_allowed(target_id, product.product_name, (product.product_version,)):
        raise ValueError("product_not_verified")
    if product.original_filename.casefold() != name or is_hite_camera(name, product.original_filename):
        raise ValueError("original_filename_not_verified")
    return TrustedProductIdentity(target_id, name, ntpath.dirname(path), product.product_name,
                                  product.company_name, (product.product_version,), (product.sha256,))


def inspect_selected_executable(target_id, path):
    """Read a locked canonical file, bounded hashing, no process launch/termination."""
    _path(path)
    native = _CtypesWin32()
    # Shared backend contract: file AND ancestors remain locked while path-based
    # version resources and handle-based SHA256 are read. Cleanup also covers errors.
    with native.locked_image(path) as handle:
        product = native._metadata(handle.image_path, native._hash(handle.image_file))
        return identity_from_selected_file(target_id, handle.image_path, product)


def _host_allowed(panel):
    context = getattr(panel, "runtime_context", None)
    lifecycle = getattr(panel, "lifecycle", None)
    return not (getattr(panel, "_teaching_suspended", False)
        or getattr(panel, "_profile_apply_in_progress", False)
        or (context is not None and (not context.ui_active or getattr(context, "embedded", False) or getattr(context.paths, "practice", False)))
        or (lifecycle is not None and (lifecycle.is_exiting() or lifecycle._quit_dialog_showing))
        or getattr(panel, "_update_installing", False))


def restore_after_guard(panel, target, outcome, mode, *, authorize_mode=None):
    if not outcome.exited or not _host_allowed(panel) or target_for_id(target.id) is None:
        return False
    if mode not in ("whiteboard", "annotation"):
        return False
    # Host plugs its existing ClassIsland/break-password gate here. Authorize
    # before restoring/showing anything; recheck host state after any modal gate.
    if authorize_mode is not None:
        if authorize_mode(target, mode) is not True or not _host_allowed(panel):
            return False
    ppt = getattr(panel, "ppt", None)
    if ppt is not None and ppt.active:
        return True  # keep the bound slide's canvas and normal document isolated
    panel.lifecycle.restore_from_background()
    if getattr(panel, "_toolbar_collapsed", False):
        panel.toggle_toolbar_collapsed()
    if mode == "annotation" and target.id == "hite_annotation":
        if panel.canvas.whiteboard_mode:
            panel.canvas.exit_whiteboard()
        panel.set_tool("PEN", panel.btn_pen)
    elif not panel.canvas.whiteboard_mode:
        panel.canvas.enter_whiteboard()
    panel.update_whiteboard_ui()
    panel.heartbeat_refresh()
    return True


class SoftwareGuardIntegration(QObject):
    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.identities = ()
        self.value = GuardSettings().to_value()
        engine = GuardEngine(
            adapter=WindowsProcessAdapter(allow_termination=True, match_process_names=True),
            match_process_names=True)
        self.controller = GuardController(self, engine=engine)
        self.controller.action_requested.connect(self._restore)
        self.widget = None
        self._started = False
        self.mode_authorizer = None
        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self._sync_blocked)
        # Pure worker callback: never dereference a deleted Qt wrapper in destroyed.
        self.destroyed.connect(self.controller.worker.stop)
        from PyQt6.QtWidgets import QApplication
        QApplication.instance().aboutToQuit.connect(self.controller.shutdown)

    def export_identities(self):
        return encode_identities(self.identities)

    def ppt_open_guard(self):
        from ppt_guard import PptGuardRunner, PptOpenGuard
        runner = PptGuardRunner(self.controller.engine)
        return PptOpenGuard(runner, lambda request:
            self.controller.worker.submit_scan(lambda: runner.run(request).events))

    def load(self, settings):
        try:
            self.value = GuardSettings.from_value(settings.get("software_guard")).to_value()
        except (ValueError, TypeError):
            self.value = GuardSettings().to_value()
        self.identities = ()
        self.controller.set_settings(self.value)
        if self.widget is not None:
            self.widget.set_value(self.value)
        self._start_if_needed()

    def _start_if_needed(self):
        self._sync_blocked()
        if GuardSettings.from_value(self.value).active and not self._started:
            self.controller.start()
            self.timer.start()
            self._started = True

    def _sync_blocked(self):
        self.controller.set_blocked("host", not _host_allowed(self.panel))

    def set_blocked(self, reason, blocked=True):
        """Call synchronously BEFORE save/update/teaching/break/exit transitions.

        Uses the same brief authorization lock as termination. The 250ms host
        timer is only a fallback; it cannot close the transition race by itself.
        """
        self.controller.set_blocked(reason, blocked)

    def shutdown(self):
        self.timer.stop()
        self.controller.shutdown()

    def create_widget(self, parent=None):
        from software_guard_ui import SoftwareGuardWidget
        lifecycle = getattr(self.panel, "lifecycle", None)
        self.widget = SoftwareGuardWidget(parent, value=self.value, confirm_enable=self.confirm_enable,
            icon_provider=self.icon_for, theme=self._widget_theme(),
            manage_window=getattr(lifecycle, "register_teaching_window", None),
            unmanage_window=getattr(lifecycle, "unregister_tool_window", None))
        self.widget.setMinimumHeight(340)
        self.widget.changed.connect(self.changed)
        return self.widget

    def _widget_theme(self):
        theme = self.panel.theme
        return dict(panel=theme["frame"], card=theme["button"], text=theme["text"],
                    muted=theme["text"],
                    border=theme.get("border", theme["button_hover"]), accent=theme["accent"])

    def apply_theme(self):
        if self.widget is not None:
            self.widget.apply_theme(self._widget_theme())

    def icon_for(self, target):
        from software_guard_icons import software_icon
        return software_icon(target)

    def confirm_enable(self, target):
        return bool(target.executables)

    def changed(self, value):
        self.value = GuardSettings.from_value(value).to_value()
        self.controller.set_settings(self.value)
        self._start_if_needed()
        self.panel.save_settings()

    def _restore(self, target, outcome, mode):
        restore_after_guard(self.panel, target, outcome, mode, authorize_mode=self.mode_authorizer)
