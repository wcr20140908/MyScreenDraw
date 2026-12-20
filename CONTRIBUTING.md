# 贡献指南 / Contributing to MyScreenDraw

MyScreenDraw 面向课堂触控大屏。改动不仅要在单元测试中成立，还要明确区分离屏逻辑、真实 Windows 输入、冻结包和物理设备的证据边界。

开始前请阅读 [架构说明](docs/architecture.md)、[测试指南](docs/testing.md)和 [安全策略](SECURITY.md)。需求、问题和规格以 [GitHub Issues](https://github.com/wcr20140908/MyScreenDraw/issues) 为准。

## 开发环境

- Windows 10/11 x64；应用依赖 Win32 和 PyQt6，不支持在 macOS/Linux 上运行成品界面。
- Python 3.11；当前锁文件由 Python 3.11.9 生成。
- PowerShell。

```powershell
git clone https://github.com/wcr20140908/MyScreenDraw.git
cd MyScreenDraw

python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.lock -r requirements-ci.lock
```

需要打包时再安装构建依赖：

```powershell
python -m pip install -r requirements-build.lock
```

本地回归与 CI 使用 `requirements-ci.lock` 固定 pytest 等测试工具；这些依赖不进入应用便携包。

源码启动：

```powershell
python main.py
```

F12 和主栏关闭按钮会隐藏到托盘，不会退出进程。完全退出请使用托盘菜单。

## Issue 与改动范围

较大功能、行为变化、数据格式或发布流程修改应先关联 Issue。当前数据保存健康、诊断隐私、课堂配置档案和 Qt 打包验收在 [#21](https://github.com/wcr20140908/MyScreenDraw/issues/21) 跟踪；Qt 便携包收窄也延续 [#20](https://github.com/wcr20140908/MyScreenDraw/issues/20)。

保持提交单一目的并尽量小：

- 不把功能、格式化、依赖升级和历史文档清理混在一个提交；
- 不覆盖或清理其他贡献者的未提交/已暂存工作；
- 不提交 `data/`、`exports/`、构建产物、真实名单、项目、日志、截图、凭据或签名私钥；
- 不通过放宽断言、删除测试或跳过失败来制造绿色结果。

## 项目结构

| 路径 | 主要职责 |
| --- | --- |
| `main.py` | 应用编排、画布、控制面板、输入、页面、工具和更新 UI |
| `app_lifecycle.py` | 托盘、隐藏/恢复、退出和重启 |
| `persistence.py` | 项目与自动保存校验、大小边界和原子写入 |
| `runtime_paths.py` | 普通运行、冻结包和私有教学运行的数据路径 |
| `teaching/` | 离线课程、独立练习进程、协议、状态和教学展示 |
| `update_sources.py`、`update_notes.py` | GitHub/GitCode 更新来源和本地说明历史 |
| `release_artifact.py`、`sign_update.py` | 发布收据、包/源码绑定和更新描述验证/签名 |
| `tests/` | 单元、离屏回归、原生输入探针和冻结包验收 |
| `docs/` | 用户、架构、测试、发布和历史验收记录 |

当前源码与预览版为 **6.5.0-beta.2**，最新正式版为 **6.4.0**。本轮加入图片与展台工作空间、笔触与密集板书交互优化、三语界面和双人白板收尾；详细职责见[架构说明](docs/architecture.md)，版本变化与验收见[Beta 2 发布记录](docs/beta2-publication-2026-12-20.md)。

## 测试

### 针对性测试

先运行与改动直接相关的测试。离屏 Qt 测试同时设置 `QT_QPA_PLATFORM=offscreen` 和 `PYNPUT_BACKEND=dummy`；后者避免全局键盘后端在无桌面/CI 环境初始化失败。

```powershell
$oldQt = $env:QT_QPA_PLATFORM
$oldPynput = $env:PYNPUT_BACKEND
$oldKeyboard = $env:MYSCREENDRAW_NO_KEYBOARD
try {
    $env:QT_QPA_PLATFORM = 'offscreen'
    $env:PYNPUT_BACKEND = 'dummy'
    $env:MYSCREENDRAW_NO_KEYBOARD = '1'
    python -m pytest -q tests/test_project_roundtrip.py
    if ($LASTEXITCODE -ne 0) { throw 'Targeted tests failed' }
} finally {
    $env:QT_QPA_PLATFORM = $oldQt
    $env:PYNPUT_BACKEND = $oldPynput
    $env:MYSCREENDRAW_NO_KEYBOARD = $oldKeyboard
}
```

### 离屏回归范围

```powershell
$oldQt = $env:QT_QPA_PLATFORM
$oldPynput = $env:PYNPUT_BACKEND
$oldKeyboard = $env:MYSCREENDRAW_NO_KEYBOARD
try {
    $env:QT_QPA_PLATFORM = 'offscreen'
    $env:PYNPUT_BACKEND = 'dummy'
    $env:MYSCREENDRAW_NO_KEYBOARD = '1'
    python -m pytest -q -rs `
        --ignore=tests/test_touch_injection.py `
        --ignore=tests/test_multitouch_injection.py `
        --ignore=tests/test_multitouch.py `
        --ignore=tests/test_window_stacking.py
    if ($LASTEXITCODE -ne 0) { throw 'Regression tests failed' }
} finally {
    $env:QT_QPA_PLATFORM = $oldQt
    $env:PYNPUT_BACKEND = $oldPynput
    $env:MYSCREENDRAW_NO_KEYBOARD = $oldKeyboard
}
```

上面的通用命令排除了原生窗口层级文件，不等同于最终收尾的逐文件驱动。后者收集 244 文件并明确跳过 19 项原生层级、4 项真实键盘和 3 项托盘；5,407 项测试与 3,814 项子测试通过，见[最终证据](docs/release-closeout-6.4.0-2026-11-28.md)。

真实输入和截图测试会占用桌面，必须获得用户授权并单独运行。不要在 CI、上课期间或其他程序有未保存工作时自动启动。完整分层见 [测试指南](docs/testing.md)。

### 回归测试要求

- Bug 修复应包含能复现旧行为的回归测试；重要判定器应有已知坏输入或 mutation 负对照。
- 新功能覆盖正常路径、失败路径和至少一个边界条件。
- UI/布局使用尺寸、状态和真实入口断言；不要只直接调用最终业务方法。
- 数据写入测试使用临时目录和合成数据，并验证失败后没有触碰真实用户目录。
- 隐私测试应注入姓名、路径、文件名和异常文本，确认日志/支持导出不泄露，而不是只测普通字符串。
- 打包策略同时验证源码逻辑与冻结产物；源码测试不能代替 EXE 启动和包内容核对。

## 构建

```powershell
.\build.ps1
```

`build.ps1` 会在测试前删除并重建仓库内的 `build/` 与 `dist/`，运行脚本定义的回归、PyInstaller、构建目录和解压目录的 `--smoke-ui`，然后生成便携 ZIP、校验与收据。不要在这些目录存放用户数据。脚本的测试筛选与上方命令不同，并不自动保证排除所有原生桌面行为；运行前阅读[发布流程](docs/releasing.md)。

本地构建成功不等于正式发布。发布还需要干净且明确的源码提交、冻结包验收、包/源码收据、签名更新描述文件、平台附件核对和公开回下载验证。不要在普通 PR 中发布、签名或使用维护者凭据。

`.github/workflows/windows-ci.yml` 的冻结层调用 `scripts/ci_frozen_smoke.py` 生成 `unsigned-validation.zip` 和 `validation.json`。两者都是 CI 验证证据，不是正式 Release 资产；脚本不签名、不发布，也不封存发行验收。

## 代码与文案规范

- Python 使用 4 空格缩进，优先保持现有模块边界和命名。
- `main.py` 仍然较大；每次只提取一个可测试职责，不做无法审查的大规模重写。
- 所有用户可见文案通过 `tr()` / `trf()`，覆盖简体中文、繁体中文和英文。基础词典按简中、英文两元组维护，繁中由转换与定向覆盖装配；新增测试同时检查三语控件和格式字段。
- Qt 虚函数和异步回调不能让异常逃逸到事件循环；错误需要可诊断，但日志不得记录任意用户文本或路径。
- 捕获具体异常；确需兜底时记录经过脱敏的错误类别，并保持用户可理解的提示。
- Win32 窗口层级、输入穿透、触控和 DPI 代码应注释“为什么”，并配套相应层级的验收。
- 持久化格式必须有版本、类型/大小边界和旧数据迁移策略；写入优先使用原子替换。

## 提交与 PR

提交信息建议采用 Conventional Commits，例如：

```text
fix(persistence): surface autosave write failures
feat(profiles): add bounded classroom profiles
test(packaging): audit Qt payload sources
docs(readme): separate user and development guidance
```

PR 描述应列出：

- 关联 Issue 和范围；
- 用户可见变化及未实现项；
- 实际运行的命令、退出码、通过/失败/跳过情况；
- 是否运行过原生桌面、冻结包或物理设备测试；
- 数据迁移、隐私、回滚和发布影响。

不要把“测试文件已添加”“CI 已配置”或“构建脚本存在”写成已经在线通过。证据必须来自对应提交和对应产物的实际执行。

## 行为准则与许可证

参与项目即表示同意遵守 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。贡献按 [GNU GPL v3 或更高版本](LICENSE)发布；新增依赖或素材前必须核对许可证并更新 [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt)。
