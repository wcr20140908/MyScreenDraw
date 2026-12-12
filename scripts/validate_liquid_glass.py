# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic optical comparison and repeatable offscreen timing; no desktop reads.

python scripts/validate_liquid_glass.py --output <directory> [--before <old module>]
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import statistics
import sys
from time import perf_counter

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QPoint, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QImage, QLinearGradient, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QWidget

from liquid_glass import GlassPose, lens_mesh, _lens_patches
from toolbar_materials import MaterialLayer, paint_material
from ui_icons import make_ui_icon


def background(width, height, dark=False):
    image = QImage(width, height, QImage.Format.Format_RGB32)
    p = QPainter(image)
    gradient = QLinearGradient(0, 0, width, height)
    gradient.setColorAt(0, QColor('#254775' if dark else '#e6edf9'))
    gradient.setColorAt(.6, QColor('#242f52' if dark else '#f8ecd4'))
    gradient.setColorAt(1, QColor('#374d68' if dark else '#d8ebdf'))
    p.fillRect(image.rect(), gradient)
    p.setPen(QPen(QColor('#496581' if dark else '#b4c8de'), 1))
    for x in range(0, width, 18):
        p.drawLine(x, 0, x, height)
    for y in range(0, height, 18):
        p.drawLine(0, y, width, y)
    p.setPen(QPen(QColor('#d19062' if dark else '#ab632c'), 7))
    p.drawLine(5, height-10, width-15, 14)
    p.setPen(QPen(QColor('#58a4e0' if dark else '#4688be'), 5))
    p.drawEllipse(QRectF(width*.25, height*.13, width*.54, height*.65))
    p.setFont(QFont('Microsoft YaHei', 18))
    p.setPen(QColor('#b9d0ea' if dark else '#516981'))
    p.drawText(32, height//2, 'a² + b² = c²')
    p.end()
    return image


def draw_bar(p, rect, scene, renderer, *, pose=None, vertical=False):
    source = scene.copy(rect.toRect())
    args = dict(kind='liquid', color=QColor('#2d3436' if vertical else '#f7f9fb'), accent=QColor('#60a5fa'),
                alpha=.65, radius=16, backdrop=source)
    if pose is not None:
        args['pose'] = pose
    renderer(p, rect, **args)
    icons = ('pen', 'eraser', 'undo', 'more')
    for i, icon in enumerate(icons):
        x = rect.x()+18 if vertical else rect.x()+22+i*58
        y = rect.y()+24+i*66 if vertical else rect.y()+18
        # Exactly the same foreground pixels in all versions.
        pixmap = make_ui_icon(icon, '#f4f7fb' if vertical else '#172435', 26, 1).pixmap(26, 26)
        p.drawPixmap(round(x), round(y), pixmap)


def comparison(old):
    image = QImage(1120, 880, QImage.Format.Format_RGB32)
    image.fill(QColor('#f7f9fc'))
    p = QPainter(image)
    p.setPen(QColor('#172435'))
    p.setFont(QFont('Microsoft YaHei', 22, QFont.Weight.Bold))
    p.drawText(36, 47, '液态玻璃 · 重构前后')
    p.setFont(QFont('Microsoft YaHei', 11))
    p.setPen(QColor('#5c6a7d'))
    p.drawText(36, 76, '同一合成背景、同一不透明度与图标。离屏渲染，不是桌面截图。')
    for col, (title, renderer) in enumerate((('旧版：分圈缩放', old), ('重构后：连续曲面折射', paint_material))):
        x = 36 + col*546
        p.setFont(QFont('Microsoft YaHei', 15, QFont.Weight.Bold))
        p.setPen(QColor('#253a53'))
        p.drawText(x, 120, title)
        scene = background(500, 190)
        p.save()
        p.translate(x, 138)
        p.drawImage(0, 0, scene)
        draw_bar(p, QRectF(110, 65, 280, 64), scene, renderer)
        p.restore()
        scene = background(500, 420, True)
        p.save()
        p.translate(x, 350)
        p.drawImage(0, 0, scene)
        draw_bar(p, QRectF(80, 48, 64, 320), scene, renderer, vertical=True)
        draw_bar(p, QRectF(356, 48, 64, 320), scene, renderer, vertical=True)
        p.restore()
    p.setFont(QFont('Microsoft YaHei', 11))
    p.setPen(QColor('#5c6a7d'))
    p.drawText(36, 810, '观察：背景细线变柔和；边缘连续弯折；图标颜色、锐度与位置一致。')
    p.drawText(36, 838, '实际 PPT、混合 DPI 与不同显卡上的观感和流畅度仍需实机确认。')
    p.end()
    return image


def interaction_sheet():
    image = QImage(980, 320, QImage.Format.Format_RGB32)
    image.fill(QColor('#f7f9fc'))
    p = QPainter(image)
    p.setFont(QFont('Microsoft YaHei', 14))
    p.setPen(QColor('#253a53'))
    p.drawText(24, 34, '按压与光照反馈（材质变化，按钮不移动）')
    for index, (label, pose) in enumerate((('静止', GlassPose()), ('按下', GlassPose(1., .8, .25)),
                                          ('松开后', GlassPose()))):
        scene = background(296, 180)
        p.save()
        p.translate(24+index*322, 66)
        p.drawImage(0, 0, scene)
        draw_bar(p, QRectF(8, 60, 280, 64), scene, paint_material, pose=pose)
        p.setPen(QColor('#253a53'))
        p.drawText(0, 210, label)
        p.restore()
    p.end()
    return image


def measure():
    results = []
    for width, height in ((196, 56), (600, 64), (64, 600), (68, 220)):
        window = QWidget()
        window.resize(width, height)
        source = background(width, height)
        layer = MaterialLayer(window, provider=lambda: source)
        layer.configure(kind='liquid', context='annotation', radius=16)
        window.show()
        QApplication.processEvents()
        layer.refresh()
        layer.timer.stop()
        output = QImage(width, height, QImage.Format.Format_RGB32)
        def paint():
            p = QPainter(output)
            layer.paint(p, QRectF(output.rect()))
            p.end()
        paint()
        timings = {}
        for mode in ('new_geometry', 'new_background', 'cached', 'light_only', 'pressure'):
            values = []
            for n in range(40):
                if mode in ('new_geometry', 'new_background'):
                    frame = source.copy()
                    frame.setPixelColor(n % width, height//2, QColor('#aaaaaa'))
                    layer.backdrop = frame
                if mode == 'new_geometry':
                    lens_mesh.cache_clear()
                    _lens_patches.cache_clear()
                if mode == 'light_only':
                    layer.motion.pose = GlassPose(0., n/40, .3)
                elif mode == 'pressure':
                    layer.motion.pose = GlassPose((n % 9)/8, .3, .3)
                start = perf_counter()
                paint()
                values.append((perf_counter()-start)*1000)
            timings[mode] = {'median_ms': round(statistics.median(values), 3),
                             'p95_ms': round(sorted(values)[37], 3)}
        calls = []
        layer.provider = lambda: calls.append(True) or source
        layer._sync_timer()
        start = perf_counter()
        for n in range(100):
            window.move(QPoint(100+n, 120+n))
        timings['100_moves'] = {'ms': round((perf_counter()-start)*1000, 3),
                                'synchronous_captures': len(calls)}
        window.hide()
        window.deleteLater()
        results.append({'size': [width, height], 'timings': timings})
    return {'platform': QApplication.platformName(), 'capture_included': False,
            'backend': 'Qt raster mesh', 'iterations_per_case': 40, 'results': results}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--before', type=Path)
    args = parser.parse_args()
    app = QApplication([])
    assert app.platformName() == 'offscreen'
    font_dir = Path(os.environ.get('WINDIR', 'C:/Windows'))/'Fonts'
    for name in ('msyh.ttc', 'msyhbd.ttc', 'segoeui.ttf'):
        if (font_dir/name).exists():
            QFontDatabase.addApplicationFont(str(font_dir/name))
    args.output.mkdir(parents=True, exist_ok=True)
    if args.before:
        spec = importlib.util.spec_from_file_location('old_materials', args.before)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        comparison(module.paint_material).save(str(args.output/'comparison.png'))
    interaction_sheet().save(str(args.output/'interaction.png'))
    result = measure()
    (args.output/'timings.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
