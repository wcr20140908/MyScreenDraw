# MyScreenDraw 液态玻璃：怎样接近手机系统的质感

调研日期：2026-11-29。下方原调研只读现有代码、第三方插件说明与公开一手资料，未实屏。随后用户提供源码并授权重构，已实施的部分见本文补记及 [重构验证记录](../liquid-glass-refactor-2026-11-29.md)；下方“当前实现”指重构前基线。

## 源码取得与实施补记

用户补充了实际仓库 `https://github.com/LYN-luyuan-code/ClassIsland-LiquidGlass`。网页访问曾返回 404，但 `git ls-remote` 与 GitHub API 可读，不能据网页失败断言源码不存在。已取得提交 `ad386702ee945463d1da08feb9209c21bf133473` 的 `LensMap.cs`、`OpticalRenderer.cs`、设置、捕获服务与许可证。它的光学实现是 C# 像素计算，包含连续圆角距离场、Snell 形折射、模糊、微弱色散和沿轮廓高光；不能将其描述为已核实的 GPU 着色器方案。该提交与本机安装的 1.4.1 插件不是同一版本。

本轮改编其圆角透镜剖面到 `liquid_glass.py`，用 Qt 原生网格采样完成连续折射，并分离背景柔化、输入动画与采集节拍。未移植色散、WGC 或插件 DLL。QtQuick 在离屏基础矩形探针可绘制，但未完成着色器、GPU 性能和生产窗口的兼容验收；因此本轮采用能够离屏验证的 Qt 光栅路径，不宣称 GPU 加速或达到手机系统原生效果。没有新增运行时依赖。

旧的七圈缩放和随取图呼吸已删除；新增按钮按压、拖动光照与松开回落。控件位置与命中区域不变，未重做菜单展开动画。详细结果、测量边界和待实机项目见上述验证记录。上游 GPL-3.0 来源与改编范围已加入中英文 README 及第三方声明。

**建议升级材质背景的绘制方式：以 Apple 的视觉与交互原则为目标，参考 Kyant Backdrop 的控件效果和 LiquidGlassAvaloniaUI 的光学处理；ClassIsland 这个插件主要借鉴背景采集与异常处理。**

## 现在为什么差一点

当前 `toolbar_materials.py:254` 的液态模式，先铺一张清晰背景，再用 7 圈逐级放大的边带表现折射，边带最宽 7 像素。中部没有模糊处理；高光是一条固定方向的渐变。动态只是周期性改变一点缩放量，尚未与按压、拖动和展开关联。[L1]

这能产生玻璃边缘，但整块面板的厚度、背景柔和程度和操作手感都比较单薄。继续降低透明度不会补齐这些差距。

已经正确实现的背景与内容分层、有界后台采集、超时取消及缓存应保留。文字、图标和选中颜色继续清晰显示，不参与折射。[L1][L2]

## 最值得参考的方案

| 参考 | 值得学什么 | 对本项目的用途 |
| --- | --- | --- |
| Apple《Meet Liquid Glass》 | 连续的透镜效果、跟随操作的柔和形变、按背景调整清晰度 | 确定外观与交互目标；其官方平台实现不是 Windows/PyQt 的现成依赖 [S1] |
| Kyant0 / AndroidLiquidGlass，现文档称 Backdrop | 可定制玻璃材质，提供底栏、互动底栏、滑块、底部面板等教程 | 我建议优先参考手机控件的整体手感；它属于 Compose Multiplatform，接入咱们需要移植思路 [S2][S3] |
| KaranocaVe / LiquidGlassAvaloniaUI | 色彩处理、模糊、圆角透镜折射、可选色散、边缘高光；还有按压/拖动形变和离屏示例 | 与桌面应用较接近，适合研究绘制顺序和对照测试；依赖 Avalonia/Skia，并非 PyQt 即插即用组件 [S4] |
| shuding / liquid-glass | 用 SVG 滤镜展示简洁玻璃效果 | 适合做视觉比较、研究位移效果，不能直接替代桌面窗口背景采集 [S5] |

这些是经过资料核对的参考对象，本轮没有在这台电脑运行它们，不能据仓库演示保证移植后的帧率。

## 刚才那个 ClassIsland 主题能参考哪些部分

它的本地 README 声明使用 Windows Graphics Capture 按后方窗口层级取图，并处理透明窗口、屏幕边缘、无效像素、缓存预算和过期帧；这些对跨应用浮动工具栏有参考价值。[L3] Microsoft 的官方接口确实支持窗口/显示器取帧，并提醒避免在界面线程做繁重处理。[S6]

原调研时本地只有 DLL、XAML 和说明，未找到光学部分源码；这项限制在用户提供 GitHub 地址后已解除，见顶部补记。此前仅凭 XAML 不能认定折射公式、GPU 实现或性能优势。[L3][L4]

取到正确的背景与把背景画得像玻璃，是两件事。仅更换取图方式，不能解决咱们分圈缩放、高光固定和交互不足的问题。

## 我建议的实际路线

**首选：保留现有界面功能，单独升级材质背景层。** 先在一个普通工具栏尺寸和一个 PPT 竖栏尺寸上做小原型，使用同样的课件背景与现版并排比较。

期望看到的变化：

1. **圆润的厚度**：背景经过边缘时连续弯折，圆角处自然过渡，不出现一圈圈放大的接缝。
2. **通透但不乱**：中间保留背景色彩，细密文字适度柔化；公式课件、地图、深色视频都能看清按钮。
3. **克制的高光**：亮边随轮廓和操作变化，只有少量细微彩边；不用粗白框和强彩虹边表现厚度。
4. **操作时有反馈**：按下微收缩、拖动轻微形变、展开平滑过渡；静止时保持安静。
5. **内容始终清楚**：笔形、笔色、选中态和文字保持正常清晰度。

实现上优先验证 GPU 背景绘制。Qt Quick 的 ShaderEffect 能承载自定义模糊、颜色和形变处理，Qt 6 支持包括 Direct3D 11 在内的图形后端；但软件后端不支持这些 ShaderEffect，必须明确回退。[S7]

保留 QWidget 控件、将 Qt Quick 用作背景层是一条可验证的路线。QQuickWidget 允许普通控件覆盖其上，但会增加绘制步骤、关闭线程渲染循环；这说明“用了 GPU”不能直接等同于“更快”。应先测嵌入成本、背景上传、拖动延迟及窗口恢复，再确定最终结构。[S8]

背景源先复用已有路径以便独立比较画质，同时研究 WGC；若采用新的采集方式，再单独验证多个后方窗口、PPT、视频、屏幕边缘和捕获失败。避免把取图与光学一起改动后无法判断问题来自哪里。

另外两条路线：

- **继续在当前 CPU 绘制上精修**：改动较小，可改善柔化和轮廓，但我认为不适合承载复杂动态玻璃的长期目标。
- **连同工具栏全面迁移界面框架**：空间更大，但涉及菜单、键盘、窗口层级和已有输入逻辑；仅为材质升级，目前投入不划算。

## 怎么判断真的变好了

建议第一阶段交付同一背景上的现版/新版离屏图，以及固定输入动画，而不是只展示彩色壁纸上的效果。背景至少包含白底公式、黑底小字、密集表格、彩色图片与移动图案；检查边缘连续性、按钮对比、拖动跟随及切换后的旧帧。

背景采集与玻璃动画应分开调度：旧背景可以在短时间内复用，按压/展开不必等下一张背景才推进。60 Hz 屏幕的动画可把每帧约 16.7 ms 作为测试目标，这不是当前实现承诺。最终跨应用、显卡、多屏与实际拖动仍需之后另行授权的实屏验收。

## 来源

在线资料核对日期为 2026-11-29。以下均为官方文档或项目作者仓库，链接保留供继续研究。

- [S1] Apple：Meet Liquid Glass，WWDC25。`https://developer.apple.com/videos/play/wwdc2025/219/`
- [S2] Kyant0：AndroidLiquidGlass / Backdrop。`https://github.com/Kyant0/AndroidLiquidGlass`
- [S3] Backdrop 作者文档与教程目录。`https://kyant.gitbook.io/backdrop`
- [S4] KaranocaVe：LiquidGlassAvaloniaUI。`https://github.com/KaranocaVe/LiquidGlassAvaloniaUI`
- [S5] shuding：liquid-glass。`https://github.com/shuding/liquid-glass`
- [S6] Microsoft：Screen capture。`https://learn.microsoft.com/en-us/windows/apps/develop/media-authoring-processing/screen-capture`
- [S7] Qt：ShaderEffect。`https://doc.qt.io/qt-6/qml-qtquick-shadereffect.html`
- [S8] Qt：QQuickWidget，性能与控件叠放限制。`https://doc.qt.io/qt-6/qquickwidget.html`
- [L1] 当前源码：`D:/MyScreenDraw/toolbar_materials.py`，液态绘制 254 行起、调度 390 行附近、背景绘制缓存 539 行起。
- [L2] 当前源码：`D:/MyScreenDraw/native_material_capture.py`，后台任务、采样区域与图像缩小。
- [L3] 本地插件说明：`D:/ClassIsland/data/Plugins/luyuan.liquidglass.settings/README.md`。其中性能和测试数字为作者声明，本轮未独立验收。
- [L4] 本地主题：`D:/ClassIsland/data/Config/Themes/luyuan.liquidglass.portable/Styles.axaml`。
