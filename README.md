# MyScreenDraw

> English documentation: [README.en.md](README.en.md)

MyScreenDraw 是面向 Windows 教室触控大屏的开源批注、白板和课堂工具。它可以覆盖在课件、浏览器或桌面应用之上书写，也可以切换到多页白板完成板书、导入素材和导出课程结果。

当前版本 **v6.3.0** 为正式版，于 **2026-10-29** 在 GitHub 与 GitCode 发布。两平台提供相同的 Windows x64 便携 ZIP、SHA-256 校验文件和 Ed25519 签名更新描述文件。

## 下载与安装

- [GitHub v6.3.0 发布页](https://github.com/wcr20140908/MyScreenDraw/releases/tag/v6.3.0)
- [GitHub Windows x64 便携 ZIP](https://github.com/wcr20140908/MyScreenDraw/releases/download/v6.3.0/MyScreenDraw-v6.3.0-windows-x64.zip)
- [GitCode Windows x64 便携 ZIP](https://api.gitcode.com/api/v5/repos/wcr20140908/MyScreenDraw/releases/v6.3.0/attach_files/MyScreenDraw-v6.3.0-windows-x64.zip/download)
- [GitHub SHA-256 校验文件](https://github.com/wcr20140908/MyScreenDraw/releases/download/v6.3.0/MyScreenDraw-v6.3.0-windows-x64.zip.sha256)

不要下载 GitHub 自动生成的 **Source code** 压缩包，也不要把仓库源码 ZIP 当成成品程序。

1. 将便携 ZIP 的全部内容解压到一个新的、当前用户可写的目录，例如 `D:\Apps\MyScreenDraw-6.3.0`。
2. 保持 `MyScreenDraw.exe` 与 `_internal` 目录在一起，双击 `MyScreenDraw.exe`。
3. 不要在压缩包内直接运行，也不要安装到无写入权限的 `C:\Program Files`。

正式版不需要另装 Python。Windows EXE 尚未进行 Authenticode 代码签名；Ed25519 更新描述文件用于验证更新元数据和包内容，两者不是同一种签名。

## 快速上手

- 选择“批注”后，可在当前屏幕上使用普通笔、钢笔、毛笔、书法笔、铅笔、蜡笔、粉笔、霓虹笔、虚线笔、彩虹笔、箭头笔、荧光笔和激光笔。
- 切换到白板可管理多页内容、黑白板样式和无限白板视图，并导出 PNG、PDF、SVG 或 EPS。
- 文件工具支持保存和打开项目、导入图片或 PDF；项目文件会保存页面、笔迹、文本、公式、视图和内嵌素材。
- 课堂工具包括直尺、三角板、量角器、随机点名、计时器、放大镜、聚光灯和多模式计算器。
- 内置教学中心提供离线练习；它与普通课堂工作分开运行，但不是操作系统沙箱，也不代表已经在你的物理触屏或真实课堂环境中验收。

按 **F12** 或点击主栏关闭按钮只会把界面隐藏到系统托盘，程序仍在运行。单击托盘图标恢复；要完全退出，请使用托盘菜单的“退出”并处理保存确认。

更完整的操作、保存、升级和故障处理说明见 [用户指南](docs/user-guide.md)。版本变化见 [CHANGELOG](CHANGELOG.md) 和 [v6.3.0 发布说明](release-notes-v6.3.0.md)。

## 数据与隐私

MyScreenDraw 无需账号，不会把项目、板书、名单或本地日志上传到项目服务器。普通便携运行的数据默认位于程序目录：

- `data/`：配置、名单、自动保存、教学进度和本地诊断文件；
- `exports/`：默认导出结果；
- 另存的 `.msd` / `.json`：用户项目文件。

启用更新检查后，程序会在正常启动、配置加载完成后立即发起一次异步检查，之后每 24 小时检查；可在设置中关闭。检查、说明和下载使用所选的 GitHub 或 GitCode 线路，发布元数据分别请求 `api.github.com` 或 `api.gitcode.com`。服务端会看到 HTTPS 请求通常包含的网络信息，例如 IP 地址，但程序不会随请求发送课堂内容、名单或日志。下载与安装分别需要用户确认，不会静默安装。

开启“开机自动启动”会在当前用户的 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 写入或修复 `MyScreenDraw` 项；关闭后删除该项，不写入 `HKLM`。

**v6.3.0 的本地 `data/events.jsonl` 和 `data/app.log` 可能包含姓名、文件名或路径、异常文本等个人或环境信息。** 当前未发布源码正在收紧诊断脱敏，但这不会追溯改变已发布的 6.3.0。请把旧日志当作敏感文件，不要直接附到公开 Issue，也不要随项目或名单一起分发。详见 [安全策略](SECURITY.md)。

升级、移动程序或更换电脑前，请先完全退出程序，并备份 `data/`、`exports/` 和另存的项目文件。不要让两个版本同时写同一份数据。

## 更新说明

v6.3.0 支持 GitHub 与 GitCode 双线路，默认 GitHub。发现新版时设置按钮会显示更新提示；切换线路不会上传或迁移课堂数据。客户端会验证签名更新描述文件、ZIP 大小与 SHA-256、EXE SHA-256、源码提交和归档清单。

两平台发布的 v6.3.0 字节一致，正式验收范围和仍未覆盖的 Windows 11、物理触屏、多屏混合 DPI、实际听感及长时间课堂使用见 [6.3.0 构建与离屏验收记录](docs/release-validation-6.3.0.md)。

## 获取帮助

- 使用与故障排查：[用户指南](docs/user-guide.md)
- 已知开发状态与未发布工作：[开发状态](docs/development-status.md)
- Bug 与需求：[GitHub Issues](https://github.com/wcr20140908/MyScreenDraw/issues)
- 安全问题：[安全策略](SECURITY.md)
- 参与开发：[贡献指南](CONTRIBUTING.md)、[架构说明](docs/architecture.md)、[测试指南](docs/testing.md)

当前只有键盘快捷键与无障碍现状的调研报告，尚未发布完整的键盘导航或快捷键无障碍实现；不要把报告当成功能承诺。F12 的已发布语义仅为隐藏到托盘。

## 许可证

MyScreenDraw 以 [GNU GPL v3 或更高版本](LICENSE)发布。第三方组件与许可证见 [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt)。
