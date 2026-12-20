"""主题文字与控件状态的对比度回归。

正常文字采用 4.5:1，禁用文字采用本项目的 3.0:1 可识别度目标。
12/13px 的标签不会仅因为加粗而降低正常文字阈值。检查 Qt 的实际
调色板、透明 placeholder 合成色和按下态绘制底色，覆盖亮暗四配色。
"""
import os
import re
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MIN_RATIO = 4.5
MIN_DISABLED_RATIO = 3.0


def _relative_luminance(rgb):
    """WCAG 相对亮度。"""
    channels = []
    for value in rgb:
        srgb = value / 255.0
        channels.append(srgb / 12.92 if srgb <= 0.04045
                        else ((srgb + 0.055) / 1.055) ** 2.4)
    r, g, b = channels
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg, bg):
    """WCAG 对比度，1.0（完全相同）到 21.0（黑白）。"""
    lighter = max(_relative_luminance(fg), _relative_luminance(bg))
    darker = min(_relative_luminance(fg), _relative_luminance(bg))
    return (lighter + 0.05) / (darker + 0.05)


class ContrastMathTests(unittest.TestCase):
    """先证明尺子本身是准的——尺子错了，后面的结论全是噪声。"""

    def test_known_ratios(self):
        self.assertAlmostEqual(contrast_ratio((0, 0, 0), (255, 255, 255)), 21.0, places=1)
        self.assertAlmostEqual(contrast_ratio((255, 255, 255), (255, 255, 255)), 1.0, places=3)
        # 正是当初那个 bug 的配色：白字打在亮色 .Sub 背景上
        self.assertLess(contrast_ratio((255, 255, 255), (0xed, 0xf2, 0xf7)), 1.2)


class ThemeContrastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])
        import main

        cls.main = main
        try:
            cls.panel = main.ControlPanel()
            cls.canvas = main.DrawingCanvas(cls.panel)
            cls.panel.canvas = cls.canvas
        except Exception as exc:  # pragma: no cover - no display / no input hook
            raise unittest.SkipTest(f"cannot build ControlPanel: {exc}")

    @classmethod
    def tearDownClass(cls):
        panel = getattr(cls, "panel", None)
        for stopper in (getattr(panel, "listener", None),
                        getattr(panel, "timer", None),
                        getattr(panel, "autosave_timer", None)):
            try:
                stopper.stop()
            except Exception:
                pass

    def _use_theme(self, name):
        while self.panel.theme_name != name:
            self.panel.toggle_theme()
        self.panel.apply_theme()

    @staticmethod
    def _declared_color(widget):
        """从控件自己的样式表里取 color: 值；没写就返回 None。"""
        match = re.search(r"color:\s*(#[0-9a-fA-F]{3,8}|\w+)", widget.styleSheet() or "")
        return match.group(1) if match else None

    def _rendered_background(self, widget):
        """把控件渲染一遍，取左上角那个像素当背景色。

        直接读样式表推不出背景：``.Sub`` 的背景写在祖先 QFrame 上，标签自己是透明的。
        渲染是唯一能把「层层叠上来之后到底是什么颜色」问出来的办法。
        """
        from PyQt6.QtGui import QPixmap

        widget.setFixedSize(max(24, widget.sizeHint().width()),
                            max(12, widget.sizeHint().height()))
        pixmap = QPixmap(widget.size())
        pixmap.fill(self._parent_fill(widget))
        widget.render(pixmap)
        image = pixmap.toImage()
        color = image.pixelColor(0, 0)
        return (color.red(), color.green(), color.blue())

    def _parent_fill(self, widget):
        """祖先里最近一个有背景色的 QFrame 的颜色。"""
        from PyQt6.QtGui import QColor

        node = widget.parentWidget()
        while node is not None:
            match = re.search(r"background(?:-color)?:\s*(#[0-9a-fA-F]{3,8})",
                              node.styleSheet() or "")
            if match:
                return QColor(match.group(1))
            node = node.parentWidget()
        # 兜底用主题的面板色：主样式表把它下发给 .Sub/#MainFrame
        return QColor(self.panel.theme["panel"])

    def test_label_w_follows_the_theme(self):
        """回归：粗细标签不能写死颜色。"""
        from PyQt6.QtGui import QColor, QPalette

        for theme in ("dark", "light"):
            self._use_theme(theme)
            self.panel.show_only_sub(self.panel.draw_sub)
            self.app.processEvents()
            self.panel.label_w.grab()
            self.assertEqual(self.panel.label_w.palette().color(QPalette.ColorRole.WindowText),
                             QColor(self.panel.theme["text"]),
                             f"{theme} 主题下粗细标签应与普通文字使用同一颜色")

    def test_label_w_is_readable_in_both_themes(self):
        """量渲染出来的实际对比度，而不是「代码里看着对」。"""
        from PyQt6.QtGui import QPalette

        for theme in ("dark", "light"):
            self._use_theme(theme)
            self.panel.show_only_sub(self.panel.draw_sub)
            self.app.processEvents()
            rendered = self.panel.draw_sub.grab().toImage()
            fg = self.panel.label_w.palette().color(QPalette.ColorRole.WindowText)
            background = rendered.pixelColor(rendered.width() // 2, 4)
            ratio = contrast_ratio((fg.red(), fg.green(), fg.blue()),
                                   (background.red(), background.green(), background.blue()))
            self.assertGreaterEqual(
                ratio, MIN_RATIO,
                f"{theme} 主题下「粗细」标签对比度只有 {ratio:.2f}:1（{fg.name()} on {background.name()}）")

    def test_theme_token_pairs_are_readable(self):
        """主题里成对使用的前景/背景 token 都要过阈值。

        这些配对来自 apply_theme() 里实际的用法：文字打在面板上、标签打在子面板上、
        高亮文字打在强调色上。正常文字必须达到 4.5，不能把小字号加粗当成大字。
        """
        from PyQt6.QtGui import QColor

        pairs = (
            ("text", "panel"), ("text", "frame"), ("label", "panel"),
            ("label", "frame"), ("text", "button"),
            ("text", "button_hover"), ("hint", "panel"), ("hint", "frame"),
            # accent 作背景，上面压 active_text：ActiveTool / IconBtnActive /
            # QPushButton:pressed / :checked / QMenu::item:selected
            ("active_text", "accent"),
            # accent 作文字，打在浅色面板/外框上：QLabel#SettingsSection（5.5.0 新增）、
            # QLabel#TimerDisplay、QLabel#MiniTimer。这个方向当初漏了，
            # 结果亮色主题下设置页的分区标题只有 2.60:1。
            ("accent", "panel"), ("accent", "frame"),
        )
        failures = []
        for mode, scheme in ((mode, scheme) for mode in ("dark", "light")
                             for scheme in self.main.ControlPanel.COLOR_SCHEMES):
            name = f"{mode}/{scheme}"
            theme = self.main.ControlPanel.theme_for(mode, scheme)
            for fg_key, bg_key in pairs:
                if fg_key not in theme or bg_key not in theme:
                    continue
                fg, bg = QColor(theme[fg_key]), QColor(theme[bg_key])
                if not fg.isValid() or not bg.isValid():
                    continue
                ratio = contrast_ratio((fg.red(), fg.green(), fg.blue()),
                                       (bg.red(), bg.green(), bg.blue()))
                if ratio < MIN_RATIO:
                    failures.append(f"{name}: {fg_key}({fg.name()}) on "
                                    f"{bg_key}({bg.name()}) = {ratio:.2f}:1")
        self.assertEqual(failures, [], "以下配色读不出来:\n  " + "\n  ".join(failures))

    def _use_scheme(self, mode, scheme):
        self._use_theme(mode)
        self.panel.set_color_scheme(scheme, persist=False)
        self.panel.apply_theme()

    def _scheme_host(self):
        """使用生产生成的完整 QSS，在独立离屏宿主中测控件。"""
        from PyQt6.QtWidgets import QFrame
        from themed_controls import theme_palette

        host = QFrame()
        host.setObjectName("MainFrame")
        host.resize(360, 260)
        host.theme = self.panel.theme
        host.color_scheme = self.panel.color_scheme
        host.color_scheme_stylesheet = self.panel.color_scheme_stylesheet
        host.setPalette(theme_palette(self.panel.theme))
        host.setStyleSheet(self.panel.styleSheet())
        return host

    @staticmethod
    def _color_rgb(color):
        return (color.red(), color.green(), color.blue())

    @staticmethod
    def _composited_rgb(foreground, background):
        """透明文字必须先合成到底色，不能丢掉 alpha。"""
        alpha = foreground.alpha()
        return tuple(round((front * alpha + back * (255 - alpha)) / 255)
                     for front, back in zip(foreground.getRgb()[:3],
                                            background.getRgb()[:3]))

    def test_disabled_input_and_button_states_are_readable(self):
        from PyQt6.QtGui import QPalette
        from PyQt6.QtWidgets import (QPushButton, QLineEdit, QPlainTextEdit,
                                     QDoubleSpinBox)

        original = self.panel.theme_name, self.panel.color_scheme
        failures = []
        try:
            for mode in ("light", "dark"):
                for scheme in self.main.ControlPanel.COLOR_SCHEMES:
                    self._use_scheme(mode, scheme)
                    host = self._scheme_host()
                    try:
                        widgets = (QPushButton("", host), QLineEdit(host),
                                   QPlainTextEdit(host), QDoubleSpinBox(host))
                        for widget in widgets:
                            widget.setEnabled(False)
                            widget.ensurePolished()
                            palette = widget.palette()
                            group = QPalette.ColorGroup.Disabled
                            is_button = isinstance(widget, QPushButton)
                            foreground_role = (QPalette.ColorRole.ButtonText if is_button
                                               else QPalette.ColorRole.Text)
                            background_role = (QPalette.ColorRole.Button if is_button
                                               else QPalette.ColorRole.Base)
                            foreground = palette.color(group, foreground_role)
                            background = palette.color(group, background_role)
                            ratio = contrast_ratio(self._composited_rgb(foreground, background),
                                                   self._color_rgb(background))
                            if ratio < MIN_DISABLED_RATIO:
                                failures.append(f"{mode}/{scheme} {type(widget).__name__}: "
                                                f"{foreground.name()} on {background.name()} "
                                                f"= {ratio:.3f}:1")
                    finally:
                        host.close()
                        host.deleteLater()
        finally:
            self._use_scheme(*original)
            self.app.processEvents()
        self.assertEqual(failures, [], "禁用状态文字过淡:\n" + "\n".join(failures))

    def test_small_label_and_editor_palettes_cover_all_schemes(self):
        from PyQt6.QtGui import QColor, QPalette
        from PyQt6.QtWidgets import (QWidget, QLabel, QLineEdit, QPlainTextEdit,
                                     QDoubleSpinBox)

        original = self.panel.theme_name, self.panel.color_scheme
        failures = []
        try:
            for mode in ("light", "dark"):
                for scheme in self.main.ControlPanel.COLOR_SCHEMES:
                    self._use_scheme(mode, scheme)
                    theme = self.panel.theme
                    host = self._scheme_host()
                    try:
                        ordinary = QLabel("正文 中文 M", host)
                        content = QWidget(host)
                        content.setObjectName("SettingsContent")
                        body = QLabel("设置正文", content)
                        hint = QLabel("设置提示", content)
                        hint.setObjectName("SettingsHint")
                        line = QLineEdit(content)
                        plain = QPlainTextEdit(content)
                        spin = QDoubleSpinBox(content)
                        inputs = (line, plain, spin.lineEdit())
                        for widget in inputs:
                            widget.setPlaceholderText("中文 placeholder")
                        widgets = (ordinary, body, hint, line, plain, spin)
                        self.main.ControlPanel._apply_color_scheme_controls(host)
                        for widget in (host, content, *widgets, spin.lineEdit()):
                            widget.ensurePolished()
                        for phase in ("initial", "native-parent-palette-reset"):
                            if phase != "initial":
                                # Existing standalone editor regression exercises this reset.
                                host.setPalette(QPalette())
                                self.app.processEvents()
                            for label in (ordinary, body, hint):
                                palette = label.palette()
                                foreground = palette.color(QPalette.ColorRole.WindowText)
                                if foreground != QColor(theme["text"]):
                                    failures.append(f"{mode}/{scheme} {phase} label "
                                                    f"{label.objectName() or 'body'}: "
                                                    f"foreground {foreground.name()}")
                                if label.font().pixelSize() not in (12, 13):
                                    failures.append(f"{mode}/{scheme} {phase} label: "
                                                    f"font {label.font().pixelSize()}px")
                            for widget in inputs:
                                palette = widget.palette()
                                foreground = palette.color(QPalette.ColorRole.Text)
                                background = palette.color(QPalette.ColorRole.Base)
                                placeholder = palette.color(QPalette.ColorRole.PlaceholderText)
                                ratio = contrast_ratio(self._composited_rgb(placeholder, background),
                                                       self._color_rgb(background))
                                if (foreground != QColor(theme["text"])
                                        or background != QColor(theme["panel"])
                                        or widget.font().pixelSize() not in (12, 13)):
                                    failures.append(f"{mode}/{scheme} {phase} "
                                                    f"{type(widget).__name__}: "
                                                    f"text/base/font {foreground.name()}/"
                                                    f"{background.name()}/{widget.font().pixelSize()}px")
                                if placeholder.alpha() != 255 or ratio < MIN_RATIO:
                                    failures.append(f"{mode}/{scheme} {phase} "
                                                    f"{type(widget).__name__} placeholder "
                                                    f"{placeholder.name()} alpha={placeholder.alpha()} "
                                                    f"on {background.name()} = {ratio:.3f}:1")
                    finally:
                        host.close()
                        host.deleteLater()
        finally:
            self._use_scheme(*original)
            self.app.processEvents()
        self.assertEqual(failures, [], "小字号或编辑器调色板回归:\n" + "\n".join(failures))

    def test_clear_button_pressed_text_is_readable(self):
        from PyQt6.QtGui import QColor
        from PyQt6.QtWidgets import QPushButton

        original = self.panel.theme_name, self.panel.color_scheme
        failures = []
        try:
            for mode in ("light", "dark"):
                for scheme in self.main.ControlPanel.COLOR_SCHEMES:
                    self._use_scheme(mode, scheme)
                    host = self._scheme_host()
                    try:
                        button = QPushButton("", host)
                        button.setObjectName(self.panel.btn_clear.objectName())
                        button.setGeometry(12, 12, 128, 40)
                        button.setStyleSheet(self.panel.btn_clear.styleSheet())
                        button.setDown(True)
                        button.ensurePolished()
                        self.app.processEvents()
                        # QSS changes the rendered pressed color without changing
                        # QPalette.ButtonText; inspect the active selector itself.
                        pressed = re.search(r"QPushButton:pressed\s*\{([^}]*)\}",
                                            button.styleSheet(), re.DOTALL)
                        color = (re.search(r"\bcolor\s*:\s*([^;]+)", pressed.group(1))
                                 if pressed else None)
                        image = button.grab().toImage()
                        self.assertFalse(image.isNull())
                        background = image.pixelColor(image.width() // 2, image.height() // 2)
                        if color is None:
                            failures.append(f"{mode}/{scheme}: pressed text color is not specified")
                            continue
                        foreground = QColor(color.group(1).strip())
                        ratio = contrast_ratio(self._composited_rgb(foreground, background),
                                               self._color_rgb(background))
                        if ratio < MIN_RATIO:
                            failures.append(f"{mode}/{scheme}: {foreground.name()} "
                                            f"on {background.name()} = {ratio:.3f}:1")
                    finally:
                        host.close()
                        host.deleteLater()
        finally:
            self._use_scheme(*original)
            self.app.processEvents()
        self.assertEqual(failures, [], "????????????:\n" + "\n".join(failures))

    def test_no_hardcoded_white_text_on_theme_surfaces(self):
        """扫一遍源码：不允许再出现写死的白色文字样式。

        写死白色在暗色主题下看不出问题，切到亮色就消失——正是当初那个 bug 的形态。
        """
        source = (ROOT / "main.py").read_text(encoding="utf-8")
        offenders = []
        for index, line in enumerate(source.splitlines(), start=1):
            if "setStyleSheet" not in line:
                continue
            if re.search(r'color:\s*white', line) and "background" not in line:
                offenders.append(f"main.py:{index}: {line.strip()}")
        self.assertEqual(offenders, [],
                         "写死白色文字，切到亮色主题就看不见了:\n  " + "\n  ".join(offenders))

    def test_settings_page_labels_are_readable(self):
        """设置页是 5.5.0 新增的一整屏文字，两个主题都要能读。"""
        from PyQt6.QtWidgets import QLabel
        from PyQt6.QtGui import QColor

        self.panel.open_settings_panel()
        failures = []
        for theme in ("dark", "light"):
            self._use_theme(theme)
            self.panel.sync_settings_panel()
            for label in self.panel.settings_panel.findChildren(QLabel):
                if not label.text().strip():
                    continue
                declared = self._declared_color(label)
                fg = QColor(declared) if declared else QColor(self.panel.theme["text"])
                bg = self._parent_fill(label)
                if not fg.isValid():
                    continue
                ratio = contrast_ratio((fg.red(), fg.green(), fg.blue()),
                                       (bg.red(), bg.green(), bg.blue()))
                if ratio < MIN_RATIO:
                    failures.append(f"{theme}: {label.text()[:24]!r} "
                                    f"{fg.name()} on {bg.name()} = {ratio:.2f}:1")
        self.assertEqual(failures, [], "设置页有读不出来的文字:\n  " + "\n  ".join(failures))


if __name__ == "__main__":
    unittest.main(verbosity=2)
