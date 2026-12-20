# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent preview exercises actual contact decisions without document access."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QEvent, QPointF, QSizeF, Qt
from PyQt6.QtGui import QEventPoint, QInputDevice, QMouseEvent, QPointingDevice
from PyQt6.QtWidgets import QApplication, QLabel

from palm_eraser_settings import PalmEraserSettings


class Device:
    def __init__(self, kind=QInputDevice.DeviceType.TouchScreen, area=True):
        self.kind, self.area = kind, area

    def type(self):
        return self.kind

    def capabilities(self):
        return QInputDevice.Capability.Position | (QInputDevice.Capability.Area if self.area else QInputDevice.Capability(0))


class Point:
    def __init__(self, state, x=150, y=85, area=(100, 100), key=1):
        self.phase, self.xy, self.area, self.key = state, (x, y), area, key

    def state(self):
        return self.phase

    def id(self):
        return self.key

    def position(self):
        return QPointF(*self.xy)

    def ellipseDiameters(self):
        return QSizeF(*self.area) if self.area is not None else QSizeF()


class Touch:
    def __init__(self, kind, points, device=None):
        self.kind, self.values = kind, points
        self.dev = Device() if device is None else device

    def type(self):
        return self.kind

    def points(self):
        return self.values

    def pointingDevice(self):
        return self.dev

    def device(self):
        return self.dev

    def accept(self):
        pass


@pytest.fixture
def settings():
    app = QApplication.instance() or QApplication([])
    widget = PalmEraserSettings()
    widget.resize(420, 650)
    widget.show()
    app.processEvents()
    yield widget
    widget.hide()
    widget.deleteLater()


def enabled(widget, **kwargs):
    widget.set_preferences(dict(enabled=True, area="medium", sensitivity="medium", **kwargs))


def touch(preview, clock, phase, x=150, y=85, area=(100, 100), **kwargs):
    kind = {QEventPoint.State.Pressed: QEvent.Type.TouchBegin,
            QEventPoint.State.Released: QEvent.Type.TouchEnd}.get(phase, QEvent.Type.TouchUpdate)
    clock[0] += .1
    return preview.event(Touch(kind, [Point(phase, x, y, area)], **kwargs))


@pytest.fixture
def clock(monkeypatch):
    value = [10.0]
    monkeypatch.setattr("palm_eraser_settings.time.perf_counter", lambda: value[0])
    return value


def test_defaults_silent_load_and_user_changes(settings):
    changes = []
    settings.changed.connect(changes.append)
    assert settings.preferences() == {"enabled": False, "area": "medium", "sensitivity": "medium"}
    settings.set_preferences({"enabled": True, "area": "small", "sensitivity": "high"})
    assert not changes
    assert settings.preview.controller.config.min_short_axis == 40
    assert settings.preview.controller.config.confirm_seconds == .04
    settings.area_combo.setCurrentIndex(settings.area_combo.findData("large"))
    assert changes[-1] == {"enabled": True, "area": "large", "sensitivity": "high"}


def test_actual_palm_erases_only_after_confirmation_and_restore_is_local(settings, clock):
    enabled(settings)
    preview = settings.preview
    original = list(preview.segments)
    touch(preview, clock, QEventPoint.State.Pressed)
    assert preview.segments == original
    touch(preview, clock, QEventPoint.State.Updated)
    assert len(preview.segments) < len(original)
    assert preview.status_key == "palm_erasing"
    touch(preview, clock, QEventPoint.State.Released)
    settings.restore_button.click()
    assert preview.segments == original


def test_preview_visualizes_sensor_patch_then_clears_on_cancel(settings, clock):
    enabled(settings)
    preview = settings.preview
    before = preview.grab().toImage()
    touch(preview, clock, QEventPoint.State.Pressed, area=(16, 55))
    assert preview.status_key == 'palm_wait'
    assert preview.grab().toImage() != before
    preview.event(QEvent(QEvent.Type.TouchCancel))
    assert preview.grab().toImage() == before


@pytest.mark.parametrize("device,area", [(Device(area=False), (100, 100)),
    (Device(), None), (Device(), (0, 0)), (Device(QInputDevice.DeviceType.TouchPad), (100, 100))])
def test_missing_or_untrusted_contact_area_never_erases(settings, clock, device, area):
    enabled(settings)
    preview = settings.preview
    original = list(preview.segments)
    for phase in (QEventPoint.State.Pressed, QEventPoint.State.Updated, QEventPoint.State.Released):
        touch(preview, clock, phase, area=area, device=device)
    assert preview.segments == original


def test_multitouch_cancels_without_bridge_on_remaining_finger(settings, clock):
    enabled(settings)
    p = settings.preview
    touch(p, clock, QEventPoint.State.Pressed, x=35)
    touch(p, clock, QEventPoint.State.Updated, x=35)
    old = list(p.segments)
    p.event(Touch(QEvent.Type.TouchUpdate, [Point(QEventPoint.State.Stationary, 35),
                                          Point(QEventPoint.State.Pressed, 380, key=2)]))
    assert p.status_key == "palm_conflict"
    touch(p, clock, QEventPoint.State.Updated, x=380)
    assert p.segments == old


@pytest.mark.parametrize("boundary", ["cancel", "hide", "configure", "restore"])
def test_boundaries_require_new_press_and_do_not_bridge(settings, clock, boundary):
    enabled(settings)
    p = settings.preview
    touch(p, clock, QEventPoint.State.Pressed, x=35)
    touch(p, clock, QEventPoint.State.Updated, x=35)
    if boundary == "cancel":
        p.event(QEvent(QEvent.Type.TouchCancel))
    elif boundary == "hide":
        p.hide()
        p.show()
    elif boundary == "configure":
        settings.set_preferences({"enabled": True, "area": "small", "sensitivity": "high"})
    else:
        p.reset_samples()
    old = list(p.segments)
    touch(p, clock, QEventPoint.State.Updated, x=380)
    assert p.segments == old


def mouse(p, kind, x=150, y=85):
    event = QMouseEvent(kind, QPointF(x, y), QPointF(x, y),
        Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier)
    {QEvent.Type.MouseButtonPress: p.mousePressEvent, QEvent.Type.MouseMove: p.mouseMoveEvent,
     QEvent.Type.MouseButtonRelease: p.mouseReleaseEvent}[kind](event)


def test_mouse_is_labelled_simulation_and_disabled_mode_preserves_samples(settings):
    p = settings.preview
    original = list(p.segments)
    mouse(p, QEvent.Type.MouseButtonPress)
    mouse(p, QEvent.Type.MouseButtonRelease)
    assert p.segments == original
    enabled(settings)
    mouse(p, QEvent.Type.MouseButtonPress)
    assert len(p.segments) < len(original)
    assert p.status_key == "palm_simulation"
    mouse(p, QEvent.Type.MouseButtonRelease)
    assert p.status_key == "palm_simulation"


def test_layout_fits_narrow_page_and_exposes_accessible_names(settings):
    settings.resize(260, 750)
    QApplication.processEvents()
    for control in (settings.enabled_checkbox, settings.area_combo, settings.sensitivity_combo,
                    settings.preview, settings.restore_button):
        assert control.accessibleName()
        assert control.width() <= settings.width()
    assert settings.area_combo.count() == settings.sensitivity_combo.count() == 3
    assert settings.preview.minimumWidth() < 260


def test_syncing_same_preferences_preserves_active_trial(settings, clock):
    enabled(settings)
    p = settings.preview
    touch(p, clock, QEventPoint.State.Pressed, x=35)
    touch(p, clock, QEventPoint.State.Updated, x=35)
    assert p.status_key == "palm_erasing"
    settings.set_preferences(settings.preferences())
    assert p.status_key == "palm_erasing"
    old = list(p.segments)
    touch(p, clock, QEventPoint.State.Updated, x=300)
    assert len(p.segments) < len(old)


def test_touchscreen_mouse_does_not_bypass_area_rejection(settings, clock):
    enabled(settings)
    p = settings.preview
    original = list(p.segments)
    touch(p, clock, QEventPoint.State.Pressed, area=None)
    touch(p, clock, QEventPoint.State.Released, area=None)
    device = QPointingDevice("test-touchscreen", 64, QInputDevice.DeviceType.TouchScreen,
        QPointingDevice.PointerType.Finger, QInputDevice.Capability.Position, 10, 0)
    event = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(150, 85), QPointF(150, 85),
        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, device)
    p.mousePressEvent(event)
    assert p.segments == original
    assert p.status_key == "palm_missing_area"


def test_pen_input_blocks_palm_until_lift_and_new_touch(settings, clock):
    enabled(settings)
    p = settings.preview
    original = list(p.segments)
    p.tabletEvent(Touch(QEvent.Type.TabletPress, []))
    touch(p, clock, QEventPoint.State.Pressed)
    touch(p, clock, QEventPoint.State.Updated)
    assert p.segments == original
    assert p.status_key == "palm_conflict"
    p.tabletEvent(Touch(QEvent.Type.TabletRelease, []))
    touch(p, clock, QEventPoint.State.Updated)
    assert p.segments == original
    touch(p, clock, QEventPoint.State.Released)
    touch(p, clock, QEventPoint.State.Pressed)
    touch(p, clock, QEventPoint.State.Updated)
    assert len(p.segments) < len(original)


def test_pen_hover_does_not_leave_trial_permanently_blocked(settings, clock):
    enabled(settings)
    p = settings.preview
    p.tabletEvent(Touch(QEvent.Type.TabletMove, []))
    original = list(p.segments)
    touch(p, clock, QEventPoint.State.Pressed)
    touch(p, clock, QEventPoint.State.Updated)
    assert len(p.segments) < len(original)


@pytest.mark.parametrize("language", ("zh", "zh_TW", "en"))
def test_translated_controls_fit_narrow_width(monkeypatch, language):
    import i18n
    monkeypatch.setattr(i18n, "CURRENT", language)
    app = QApplication.instance() or QApplication([])
    widget = PalmEraserSettings()
    widget.resize(260, 900)
    widget.show()
    app.processEvents()
    assert widget.minimumSizeHint().width() <= 260
    assert widget.enabled_checkbox.height() >= widget.enabled_checkbox.heightForWidth(widget.enabled_checkbox.width())
    assert widget.restore_button.height() >= widget.restore_button.heightForWidth(widget.restore_button.width())
    for label in widget.findChildren(QLabel):
        assert not label.text().startswith("palm_")
    widget.hide()
    widget.deleteLater()


@pytest.mark.parametrize("theme_name", ["light", "dark"])
def test_preview_labels_share_the_actual_theme_background(settings, theme_name):
    import main
    from PyQt6.QtGui import QColor
    from test_theme_contrast import contrast_ratio
    theme = main.ControlPanel.theme_for(theme_name)
    settings.apply_theme(theme)
    QApplication.instance().processEvents()
    image = settings.preview.grab().toImage()
    background = image.pixelColor(20, 38)
    assert background == QColor(theme["panel"])
    assert contrast_ratio(QColor(theme["text"]).getRgb()[:3], background.getRgb()[:3]) >= 7.0
