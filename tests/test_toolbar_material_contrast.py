# SPDX-License-Identifier: GPL-3.0-or-later
"""A material must process background detail, not reveal sharp detail through alpha."""
import pytest
from PyQt6.QtCore import QRectF, QSize
from PyQt6.QtGui import QColor, QImage, QPainter

from toolbar_materials import paint_material


def bars():
    image = QImage(QSize(160, 120), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor('white'))
    painter = QPainter(image)
    for x in range(0, 160, 4):
        painter.fillRect(x, 0, 2, 120, QColor('black'))
    painter.end()
    return image


@pytest.mark.parametrize('opacity', [.35, .59, 1.])
def test_frost_removes_background_detail_even_at_low_tint_opacity(opacity):
    background = bars()
    # Final composition over the real unprocessed background, not a transparent image.
    final = background.copy()
    painter = QPainter(final)
    paint_material(painter, QRectF(final.rect()), kind='frost', color=QColor('#353b48'),
                   accent=QColor('#60a5fa'), alpha=opacity, radius=12, backdrop=background)
    painter.end()
    levels = [final.pixelColor(x, 60).lightness() for x in range(24, 136)]
    assert max(levels) - min(levels) < 15, 'Sharp background bars leaked through the material'


@pytest.mark.parametrize('kind', ['frost', 'mica', 'liquid'])
@pytest.mark.parametrize('background,frame,text', [
    ('#f6f6ee', '#2d3436', '#ffffff'),
    ('#12131a', '#f7f9fb', '#1f2933'),
])
def test_bright_or_dark_material_backdrop_keeps_normal_text_readable(kind, background, frame, text):
    from PyQt6.QtWidgets import QWidget
    from test_theme_contrast import contrast_ratio
    from toolbar_materials import MaterialLayer

    window = QWidget()
    window.resize(80, 200)
    source = QImage(window.size(), QImage.Format.Format_RGB32)
    source.fill(QColor(background))
    layer = MaterialLayer(window, provider=lambda: source)
    layer.configure(kind=kind, context='annotation', alpha=.43,
                    theme={'frame': frame, 'text': text})
    window.show()
    layer.refresh()
    assert layer.live
    actual = layer.grab().toImage()
    for y in (25, 80, 135, 175):
        pixel = actual.pixelColor(40, y)
        assert contrast_ratio(QColor(text).getRgb()[:3], pixel.getRgb()[:3]) >= 7.0
    window.hide()


def test_unavailable_liquid_is_not_misreported_as_frost():
    from PyQt6.QtWidgets import QWidget
    from toolbar_materials import MaterialLayer
    window = QWidget()
    layer = MaterialLayer(window, provider=QImage)
    layer.configure(kind='liquid', context='annotation')
    window.show()
    layer.refresh()
    assert layer.status == 'unavailable'
    assert layer.effective_kind == 'unavailable'
    window.hide()


@pytest.mark.parametrize('kind', ['frost', 'mica', 'liquid'])
def test_repainting_controls_reuses_blur_until_background_or_size_changes(monkeypatch, kind):
    import toolbar_materials as materials
    from PyQt6.QtWidgets import QWidget
    from unittest.mock import Mock
    blur = Mock(wraps=materials.blur_backdrop)
    monkeypatch.setattr(materials, 'blur_backdrop', blur)
    window = QWidget()
    window.resize(160, 120)
    background = bars()
    layer = materials.MaterialLayer(window, provider=lambda: background)
    layer.configure(kind=kind, context='ppt', alpha=.35)
    window.show()
    layer.refresh()
    layer.grab()
    first = blur.call_count
    assert first > 0
    layer.grab()
    layer.configure(kind=kind, context='ppt', alpha=.7)
    layer.grab()
    assert blur.call_count == first, 'Control repaints and tint changes must reuse the blurred pixels'
    background.fill(QColor('blue'))
    layer.refresh()
    layer.grab()
    assert blur.call_count == first + 1
    layer.resize(150, 100)
    layer.grab()
    assert blur.call_count == first + 2
    window.hide()
    assert layer.backdrop.isNull() and layer._blurred.isNull()


def test_failure_discards_processed_frame_and_mode_change_retries():
    from PyQt6.QtWidgets import QWidget
    from toolbar_materials import MaterialLayer
    window = QWidget()
    window.resize(160, 120)
    layer = MaterialLayer(window, provider=bars)
    layer.configure(kind='frost', context='ppt')
    window.show()
    layer.refresh()
    layer.grab()
    assert not layer._blurred.isNull()
    layer.provider = QImage
    layer.refresh()
    assert layer.status == 'unavailable'
    assert layer.backdrop.isNull() and layer._blurred.isNull()
    assert not layer.timer.isActive()
    layer.provider = bars
    layer.configure(kind='liquid', context='annotation')
    assert layer.status == 'idle'
    layer.refresh()
    assert layer.status == 'live' and layer.effective_kind == 'liquid'
    window.hide()


def test_offscreen_capture_never_reads_desktop(monkeypatch):
    from PyQt6.QtGui import QScreen
    from PyQt6.QtWidgets import QApplication, QWidget
    from toolbar_materials import NativeBackdrop
    assert QApplication.platformName() == 'offscreen'
    monkeypatch.setattr(QScreen, 'grabWindow', lambda *args: pytest.fail('Desktop read forbidden'))
    window = QWidget()
    window.show()
    native = NativeBackdrop(window)
    assert native.capture().isNull()
    assert native.failure_reason == 'native-platform-unavailable'
    window.hide()
