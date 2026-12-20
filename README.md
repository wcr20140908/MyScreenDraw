# MyScreenDraw

> English documentation: [README.en.md](README.en.md)

MyScreenDraw 是面向 Windows 教室触控大屏的开源批注、白板和课堂工具。它可以覆盖在课件、浏览器或桌面应用之上书写，也可以切换到多页白板完成板书、导入素材和导出课程结果。

当前版本 **v6.5.0-beta.2**（预览版）重点改进图片批注、双人白板、三语界面和笔触。图片直接成为普通全屏批注页的底图，与笔迹一起缩放、平移；单击清屏清批注，长按删底图，白板往返保留内容。粗细按钮右侧上下排列，两块双人画布铺到屏幕底边。详见[Beta 2 发布说明](release-notes-v6.5.0-beta.2.md)和[试用指南](docs/beta2-tryout.md)。

在设置里选择 **预览版** 和任一更新来源，或从 [GitHub Beta 2](https://github.com/wcr20140908/MyScreenDraw/releases/tag/v6.5.0-beta.2)与 [GitCode 发布列表](https://gitcode.com/wcr20140908/MyScreenDraw/releases)下载。两平台使用同一 ZIP、SHA-256 和 Ed25519 更新描述文件；包摘要与验收结果见[Beta 2 发布记录](docs/beta2-publication-2026-12-20.md)。界面支持简体中文、繁体中文和英文。

手掌擦和双人白板各有一节练习，在 **工具 → 软件使用教学 → 功能实操**。练习使用独立板书。实际使用双人白板时，从白板右下角点「双人」。展台与图片操作见[Beta 2 操作说明](docs/beta2-media-preview.md)。

最新正式版 **v6.4.0** 已发布到 GitHub 和 GitCode，以下下载仍为正式版。新增功能与操作见 [6.4.0 发布说明](release-notes-v6.4.0.md)。两平台提供相同 ZIP、SHA-256 和 Ed25519 更新描述文件，公开下载已核对一致。

## 6.4.0 新功能

- PPT 使用两侧小图标栏、单列“更多”、页码缩略图和页内动画步骤进度；课件批注与白板页分开管理。
- 设置分为四组 15 页，整列左侧目录可收起；修复弹窗拖动、工具窗层级、重复屏幕键盘和文字窗关闭收尾。
- 增加白板背景模板、可选手写识别、ClassIsland 已保存档案捕获与课前自检、最多三个课堂配置档案，以及保存失败提示与脱敏支持导出。
- 增加 C14 六章教学，修复计算器教学按键和手写转文字指引。OCR 模型需另装。

安装与操作见[当前完整指南](docs/user-guide.md)，熟悉旧版可看[新版快速上手](docs/user-guide-6.4.0.md)。本版已完成 244 文件离屏回归：5,407 项测试、3,814 项子测试通过，26 跳过；构建、解压及启动退出检查通过。[文档核对记录](docs/documentation-audit-6.4.0-2026-11-28.md)列出本轮同步范围。

## 下载与安装

**Beta 2 试用版：** [GitHub 发布页](https://github.com/wcr20140908/MyScreenDraw/releases/tag/v6.5.0-beta.2) · [GitHub Windows x64 ZIP](https://github.com/wcr20140908/MyScreenDraw/releases/download/v6.5.0-beta.2/MyScreenDraw-v6.5.0-beta.2-windows-x64.zip) · [GitCode Windows x64 ZIP](https://api.gitcode.com/api/v5/repos/wcr20140908/MyScreenDraw/releases/v6.5.0-beta.2/attach_files/MyScreenDraw-v6.5.0-beta.2-windows-x64.zip/download) · [SHA-256](https://github.com/wcr20140908/MyScreenDraw/releases/download/v6.5.0-beta.2/MyScreenDraw-v6.5.0-beta.2-windows-x64.zip.sha256)。下方是最新正式版的下载与安装说明。

- [GitHub v6.4.0 发布页](https://github.com/wcr20140908/MyScreenDraw/releases/tag/v6.4.0)
- [GitHub Windows x64 便携 ZIP](https://github.com/wcr20140908/MyScreenDraw/releases/download/v6.4.0/MyScreenDraw-v6.4.0-windows-x64.zip)
- [GitCode Windows x64 便携 ZIP](https://api.gitcode.com/api/v5/repos/wcr20140908/MyScreenDraw/releases/v6.4.0/attach_files/MyScreenDraw-v6.4.0-windows-x64.zip/download)
- [GitHub SHA-256 校验文件](https://github.com/wcr20140908/MyScreenDraw/releases/download/v6.4.0/MyScreenDraw-v6.4.0-windows-x64.zip.sha256)

1. 将便携 ZIP 的全部内容解压到一个新的、当前用户可写的目录，例如 `D:\Apps\MyScreenDraw-6.4.0`。
2. 保持 `MyScreenDraw.exe` 与 `_internal` 目录在一起，双击 `MyScreenDraw.exe`。
3. 不要在压缩包内直接运行，也不要安装到无写入权限的 `C:\Program Files`。

正式版不需要另装 Python，Windows EXE 尚未进行 Authenticode 代码签名。

## 快速上手

- 在当前开发版中，选择 **批注 → 软笔** 即可书写。在 **设置 → 绘制** 中开启“笔速影响粗细”后，写得越快，线条越细；关闭后等宽书写。颜色和粗细可在 **设置 → 画笔预设 → 软笔** 中保存。
- “批注”还提供钢笔、毛笔、书法笔、铅笔、蜡笔、粉笔、霓虹笔、虚线笔、彩虹笔、箭头笔、荧光笔和激光笔。
- 切换到白板可管理多页内容、黑白板样式和无限白板视图，并导出 PNG、PDF、SVG 或 EPS。
- 文件工具支持保存和打开项目、导入图片或 PDF；项目文件会保存页面、笔迹、文本、公式、视图和内嵌素材。
- 课堂工具包括直尺、三角板、量角器、随机点名、计时器、放大镜、聚光灯和多模式计算器。
- 内置教学中心提供离线练习，练习板书、配置和进度在独立的应用环境中管理。

按 **F12** 或点击主栏关闭按钮会把界面隐藏到系统托盘，程序仍在运行。单击托盘图标恢复；要完全退出，请使用托盘菜单的“退出”并处理保存确认。

6.4.0 的完整说明见[用户指南](docs/user-guide.md)；仍在使用旧版的用户可查阅[6.3.0 指南](docs/user-guide-6.3.0.md)。版本变化见 [CHANGELOG](CHANGELOG.md)和[6.4.0 发布说明](release-notes-v6.4.0.md)。

## 数据与隐私

MyScreenDraw 无需账号，不会把项目、板书、名单或本地日志上传到项目服务器。普通便携运行的数据默认位于程序目录：

- `data/`：配置、名单、自动保存、教学进度和本地诊断文件；
- `exports/`：默认导出结果；
- 另存的 `.msd` / `.json`：用户项目文件。

启用更新检查后，程序会在正常启动、配置加载完成后立即发起一次异步检查，之后每 24 小时检查；可在设置中关闭。检查、说明和下载使用所选的 GitHub 或 GitCode 线路，发布元数据分别请求 `api.github.com` 或 `api.gitcode.com`。服务端会看到 HTTPS 请求通常包含的网络信息，例如 IP 地址，但程序不会随请求发送课堂内容、名单或日志。下载与安装分别需要用户确认，不会静默安装。

开启“开机自动启动”会在当前用户的 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 写入或修复 `MyScreenDraw` 项；关闭后删除该项，不写入 `HKLM`。

6.4.0 已实现诊断脱敏、清理和支持导出，但不会追溯改写 6.3.0 或旧日志。请把旧日志当作敏感文件，详见 [安全策略](SECURITY.md)。

手写识别在本机运行，在线组件安装需要访问所选来源；只有实际存在兼容且通过验证的组件才能安装。

升级、移动程序或更换电脑前，请先完全退出程序，并备份 `data/`、`exports/` 和另存的项目文件。不要让两个版本同时写同一份数据。

## 更新说明

v6.4.0 支持 GitHub 与 GitCode 双线路，默认 GitHub。发现新版时设置按钮会显示更新提示；切换线路不会上传或迁移课堂数据。客户端会验证签名更新描述文件、ZIP 大小与 SHA-256、EXE SHA-256、源码提交和归档清单。

两平台发布的 v6.4.0 字节一致，正式包、签名和公开下载核验见 [6.4.0 发布与验收记录](docs/release-publication-6.4.0-2026-11-28.md)。

## 获取帮助

- 使用与故障排查：[用户指南](docs/user-guide.md)
- 已知开发状态与未发布工作：[开发状态](docs/development-status.md)
- Bug 与需求：[GitHub Issues](https://github.com/wcr20140908/MyScreenDraw/issues)
- 安全问题：[安全策略](SECURITY.md)
- 参与开发：[贡献指南](CONTRIBUTING.md)、[架构说明](docs/architecture.md)、[测试指南](docs/testing.md)

当前只有键盘快捷键与无障碍现状的调研报告，尚未发布完整的键盘导航或快捷键无障碍实现；不要把报告当成功能承诺。F12 的已发布语义仅为隐藏到托盘。

## 致谢

感谢 **[Linux.Do 社区](https://linux.do/)** 的开放交流与知识分享。

MyScreenDraw 的设计、开发与调研参考了以下项目及其公开资料，感谢作者和维护者的投入：

| 项目 | 参考或使用的内容 |
| --- | --- |
| [ClassIsland](https://github.com/ClassIsland/ClassIsland) 及其文档 | 设置导航、互动教学、课表档案、课堂联动与自动化设计 |
| [ClassIsland-LiquidGlass](https://github.com/LYN-luyuan-code/ClassIsland-LiquidGlass) | 液态玻璃圆角透镜与连续折射剖面的来源，按 GPL-3.0 改编；背景与控件分层、光照设计参考 |
| [Ink Canvas Artistry](https://github.com/InkCanvas/Ink-Canvas-Artistry) | 屏幕批注、PPT 配合及同类软件冲突处理的参考 |
| [InkCanvasForClass CE](https://github.com/InkCanvasForClass/community) | PPT 导航、预览、逐页批注与进程控制的参考，以及部分软件标识图标的来源记录 |
| [智绘教 Inkeys](https://github.com/Alan-CRL/Inkeys) | PPT 连接、翻页、批注保存及课堂工具交互的参考 |
| [DesktopDrawpadBlocker](https://github.com/Alan-CRL/DesktopDrawpadBlocker) | 教学软件浮窗识别与冲突处理机制的研究 |
| [UI UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | 主面板配色、明暗主题、对比度与交互设计资料 |
| [PaddleOCR / PP-OCRv5](https://github.com/PaddlePaddle/PaddleOCR)、[RapidOCR](https://github.com/RapidAI/RapidOCR)、[ONNX Runtime](https://github.com/microsoft/onnxruntime) | 可选本地手写识别的模型、接入与推理支持 |

也感谢为方案比较和后续功能研究提供参考的项目与产品：

- **自动化与课堂工具**：[SuperAutoIsland](https://github.com/lrsgzs/SuperAutoIsland)、[Classroomscreen](https://classroomscreen.com/widgets/)、[Lumio](https://support.smarttech.com/docs/software/lumio/en/about/about-lumio.cshtml)、[希沃白板](https://www.seewo.com/article/detail/2976)和[希沃授课助手](https://e.seewo.com/product/seewolink)。
- **数学与科学教学**：[GeoGebra](https://geogebra.github.io/docs/manual/en/3D_Graphics_View/)、[Desmos](https://www.desmos.com/api/v1.11/docs/index.html)和[PhET](https://phet.colorado.edu/en/help-center/offline)。
- **手写识别方案**：[TrOCR / UniLM](https://github.com/microsoft/unilm)、[Tesseract](https://tesseract-ocr.github.io/tessdoc/)、[HunyuanOCR](https://github.com/Tencent-Hunyuan/HunyuanOCR)、[MyScript](https://developer.myscript.com/)、[Google ML Kit Digital Ink](https://developers.google.com/ml-kit/vision/digital-ink-recognition)、[百度手写文字识别](https://ai.baidu.com/ai-doc/OCR/hk3h7y2qq)、[Azure Document Intelligence](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/prebuilt/read)和[腾讯云手写体识别](https://cloud.tencent.com/document/api/866/36212)。
- **界面与渲染资料**：Microsoft 的 [Mica](https://learn.microsoft.com/en-us/windows/apps/design/style/mica) / [Acrylic](https://learn.microsoft.com/en-us/windows/apps/design/style/acrylic)、[Apple Materials](https://developer.apple.com/design/human-interface-guidelines/materials)和 [Qt Quick 3D](https://doc.qt.io/qt-6/qtquick3d-intro-example.html)
- **液态玻璃方案调研**：[Apple Liquid Glass](https://developer.apple.com/videos/play/wwdc2025/219/)、[Kyant Backdrop](https://github.com/Kyant0/AndroidLiquidGlass)、[LiquidGlassAvaloniaUI](https://github.com/KaranocaVe/LiquidGlassAvaloniaUI)和 [shuding/liquid-glass](https://github.com/shuding/liquid-glass)。

参考、使用依赖与资源引用的具体范围以仓库记录为准组件声明见 [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt)，软件标识图标的出处见 [NOTICE](assets/software_guard/NOTICE.md)，相关名称和标识归各自权利人所有。

## 许可证

MyScreenDraw 以 [GNU GPL v3 或更高版本](LICENSE)发布。第三方组件与许可证见 [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt)。
