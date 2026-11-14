# 测试与验收

本文区分源码逻辑、Qt 离屏回归、真实 Windows 输入、冻结便携包和公开发布附件。任何一层通过都不能自动代表其他层通过。

已发布 v6.3.0 的固定结果见 [6.3.0 构建与离屏验收记录](release-validation-6.3.0.md)。本页描述当前工作树的测试方法，不把历史通过数当作当前提交结果。

## 证据层级

| 层级 | 证明什么 | 不能证明什么 |
| --- | --- | --- |
| 纯单元/模块测试 | 解析、校验、几何、状态机、隐私过滤等本地逻辑 | Qt 窗口、Win32 输入、冻结依赖 |
| Qt offscreen 回归 | 真实 Qt 控件/画布在隔离数据目录中的业务流程 | 桌面合成、鼠标穿透、物理触摸、打包 |
| Windows 原生输入 | 目标 HWND/PID 下的鼠标、键盘、拖放和截图判定 | 冻结包、另一台设备、物理触屏 |
| PyInstaller + `--smoke-ui` | 冻结依赖可导入、生产窗口可离屏构造并退出 | 完整交互、长期课堂、发布附件 |
| 冻结业务验收 | 指定 EXE/ZIP 的文档、教学、更新或升级流程 | 公开平台资产与匿名下载 |
| 发布核验 | 指定提交、ZIP、哈希、签名描述和远端附件一致 | 未来服务可用性、所有硬件环境 |

## 默认离屏环境

离屏测试必须在启动 Python 前同时设置：

- `QT_QPA_PLATFORM=offscreen`：阻止全屏 Qt 窗口占用真实桌面；
- `PYNPUT_BACKEND=dummy`：阻止无桌面/CI 环境初始化真实全局键盘后端。

当前工作曾因未正确设置 `PYNPUT_BACKEND` 出现 **82 个 setup error**。这些错误发生在测试环境初始化，不是 82 个产品断言失败；完整回归必须在修正环境后重新运行，不能把该次结果记为产品失败或通过。

PowerShell 示例：

```powershell
$oldQt = $env:QT_QPA_PLATFORM
$oldPynput = $env:PYNPUT_BACKEND
try {
    $env:QT_QPA_PLATFORM = 'offscreen'
    $env:PYNPUT_BACKEND = 'dummy'
    python -m pytest -q -rs `
        --ignore=tests/test_touch_injection.py `
        --ignore=tests/test_multitouch_injection.py `
        --ignore=tests/test_multitouch.py
    if ($LASTEXITCODE -ne 0) { throw 'Regression tests failed' }
} finally {
    $env:QT_QPA_PLATFORM = $oldQt
    $env:PYNPUT_BACKEND = $oldPynput
}
```

`tests/conftest.py` 在 offscreen 模式下把配置、名单、自动保存、导出和日志重定向到仓库外的临时目录，并在会话结束时清理 Qt 窗口。该 fixture 不会为原生实屏脚本自动提供授权或隔离。

## 针对性回归

先运行与改动直接相关的最小集合，再运行完整离屏套件。当前 #21/#20 工作的主要测试文件包括：

| 领域 | 测试 |
| --- | --- |
| 保存健康与恢复 | `tests/test_persistence_health.py` |
| 诊断隐私、清理、保留、脱敏导出 | `tests/test_diagnostic_privacy.py` |
| 课堂配置档案 | `tests/test_classroom_profiles.py` |
| Qt/DLL/翻译来源门禁 | `tests/test_build_dependencies.py`、`tests/test_qt_packaging_policy.py` |
| 固定归档器 | `tests/test_portable_archive.py` |
| 工具栏配置、布局与弹窗 | `tests/test_toolbar_layout_profiles.py`、`tests/test_centered_popups.py` |
| 键盘会话回归 | `tests/test_keyboard_sessions.py` |

示例：

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYNPUT_BACKEND = 'dummy'
python -m pytest -q `
    tests/test_persistence_health.py `
    tests/test_diagnostic_privacy.py `
    tests/test_classroom_profiles.py `
    tests/test_qt_packaging_policy.py `
    tests/test_portable_archive.py
```

该命令只是建议范围；只有实际运行并记录退出码后才能写“通过”。完成后恢复或关闭当前 PowerShell，避免把离屏/虚拟键盘环境带入人工实屏运行。

## 主要回归领域

| 领域 | 代表性测试 |
| --- | --- |
| 项目、自动保存与恢复 | `test_project_roundtrip.py`、`test_persistence_safety.py`、`test_autosave_size.py`、`test_recovery_*_610.py` |
| 笔迹、识别与导出 | `test_pen_styles.py`、`test_speed_width.py`、`test_export_pipeline_610.py`、`test_eps_export.py` |
| 白板、页面与无限视图 | `test_whiteboard_pages.py`、`test_page_management_610.py`、`test_infinite_whiteboard.py`、`test_thumbnail_*` |
| 生命周期与窗口层级 | `test_lifecycle*.py`、`test_background_windows.py`、`test_window_stacking.py`、`test_single_instance.py` |
| 设置、语言和缩放 | `test_upgrade_settings.py`、`test_interface_preferences.py`、`test_interface_scaling.py`、`test_i18n_and_telemetry.py` |
| 更新与发布收据 | `test_update_sources.py`、`test_beta6_updater.py`、`test_release_artifact.py`、`test_publish_release_state.py` |
| 教学进程与业务结果 | `test_teaching_*`，特别是 protocol、state、process、business adapters 和 safety review |
| 构建与冻结冒烟 | `test_build_smoke.py`、`test_build_dependencies.py`、`test_release_hygiene.py` |

文件名中的旧版本号记录测试引入背景，不代表测试失效。测试数量会变化，不是永久门槛。

## 数据与隐私测试

数据测试只使用合成内容和临时目录。至少检查：

- 配置、名单、自动保存和课堂档案分别失败、分别恢复，一个组件不能清除另一个组件的错误；
- 写失败后不留下半写文件，不覆盖原文件，不把临时文件当作成功；
- 退出时自动保存仍失败，要给出手动备份建议；
- 诊断输入包含真实形态的姓名、Unicode 文件名、绝对路径和异常文本时，事件和文本日志仍不泄露；
- 清理只触碰自有诊断文件，不枚举或删除名单、配置、课堂档案、自动保存和项目；
- 脱敏支持导出要能安全处理 6.3.0 时代可能含个人信息的旧日志；
- 档案导入有版本、数量、名称和字节上限，过滤路径、更新、名单、日志、教学进度和未知字段。

原始日志、项目、截图和桌面报告不能作为公开测试夹具。需要公开样本时，使用明显合成内容并再次人工审查。

## 真实 Windows 输入与实屏

原生测试会移动鼠标、发送键盘/滚轮、进入 OLE 拖放或抓取桌面。运行前必须：

1. 获得当前用户明确授权；
2. 保存并关闭其他重要工作；
3. 使用新的私有输出目录；
4. 确认目标 HWND/PID 和物理 Escape 中止路径；
5. 串行运行，不与其他输入驱动并行；
6. 结束后确认按键/触点释放、拥有的进程退出和私有目录状态。

常用入口：

- `tests/manual_mouse_passthrough.py`：跨进程鼠标穿透人工探针；
- `tests/run_touch_injection.py`：独立触摸注入层；
- `tests/real_teaching_620.py`：逐章教学原生驱动；
- `tests/real_features_620.py`：缩略图、排序、立体图形等实屏判定；
- `tests/real_release_acceptance.py`：历史 Windows 原生发行验收。

`--self-check` 或 `--plan` 只验证驱动/判定器结构，不代表产品实屏通过。Windows 注入也不等于物理教学触屏；多屏混合 DPI、驱动差异和长期课堂使用要在目标设备单独记录。

截图通过 `SRCCOPY|CAPTUREBLT` 获取时可能包含窗口标题、桌面文件和个人信息。原始截图、输入日志与 report 只能保存在忽略的私有目录，公开摘要只写脱敏命令、哈希、退出码、结果和未覆盖项。

## 构建与冻结包

`build.ps1` 是发布式本地流程，会：

1. 校验版本并生成源码快照；
2. 运行完整离屏回归；
3. 清理并重建 `build/`、`dist/`；
4. 执行 PyInstaller；
5. 对构建目录和解压目录运行 `MyScreenDraw.exe --smoke-ui`；
6. 核对清单、版本、哈希和收据；
7. 生成便携 ZIP 与校验文件。

`--smoke-ui` 强制 Qt offscreen、禁用软键盘，只证明生产窗口和运行依赖可以构造并正常退出；它不执行完整课堂交互。

2026-11-14 的当前 WIP 已完成独立 PyInstaller 构建和原冻结 EXE 的 `--smoke-ui`。随后，本地 CI 同款冻结验证也成功完成：

- 两次固定 ZIP 字节一致，`deterministic_zip=true`；
- ZIP 验收和解压内容核对通过；
- 原冻结 EXE 与解压后 EXE 的启动检查均通过，`frozen_startup=true`、`extracted_startup=true`；
- 未签名 ZIP 为 **42,657,631 bytes**，SHA-256 为 `d9f963ed78f554879d000657040e59d7bb501c129bedb7a4b73ad65b9d3fe105`；
- `validation.json` 明确记录 `ci_validation_only=true`。

这组结果只证明当前本地固定归档、ZIP 校验、解压核对和离屏启动路径，不是正式发布、发行收据、在线 CI 结果或完整业务验收。使用 dummy backend 的全仓回归仍在后台运行，本快照约完成 40%，尚无最终结论，因此不能声称当前工作树“全量通过”“发行冻结包已完成完整业务验收”或“可发布”。完整状态见 [开发状态](development-status.md)。

## CI 分层

当前工作树的 `.github/workflows/windows-ci.yml` 已定义、但尚待线上验证的三个层级为：

- **quick**：每次 push 和 pull request；运行较快的静态/针对性/离屏门禁；
- **full**：默认分支 push，或手动触发且 `full=true`；运行完整离屏回归；
- **frozen**：full 成功后执行；手动运行时需 `full=true`，因此同样先经过 quick/full；构建 PyInstaller 并执行冻结包检查。

工作流全局权限为 `contents: read`，不读取 secrets、不发布版本、不上传 Release、不签名。`requirements-ci.lock` 只安装 pytest 等 CI 工具，不进入便携包。

quick/full 各上传测试 XML；frozen 调用 `scripts/ci_frozen_smoke.py`，只上传 `unsigned-validation.zip` 和 `validation.json`。所有产物保留 7 天。未签名 ZIP 会做固定归档重复性、归档校验、解压核对和解压后 `--smoke-ui`，但其 `ci_validation_only` 标记明确表示它不是 Release 资产或发行验收收据。

工作流文件被提交不等于已在线执行成功；只有 GitHub Actions 对对应提交的结果和日志才能作为 CI 证据。

## 发布验收

正式发布必须把结果绑定到明确提交和不可变字节：

- 源码快照、ZIP、EXE 和收据一致；
- 签名更新描述文件绑定版本、标签、大小、哈希和提交；
- GitHub/GitCode 附件字节一致；
- 匿名回下载后重新验证 ZIP、checksum、描述文件和 `--smoke-ui`；
- 把离屏、原生、物理设备和未覆盖范围分别记录；
- 不使用历史通过数为当前包背书。

v6.3.0 已完成的双平台发布事实只适用于发布提交 `d12e1e03a379d574c64c1ddfb5fd9a8310ba0ec1` 和验收记录中的包哈希。当前 WIP 没有发布、没有重签，也没有改变 6.3.0 标签。

## 记录规则

每次测试报告至少记录：

- commit 或工作树状态；
- 精确命令和关键环境变量；
- 操作系统、Python/Qt/PyInstaller 版本；
- 退出码、通过/失败/跳过数量及跳过原因；
- 是否使用 mock、offscreen、原生输入、冻结 EXE 或物理设备；
- 产物哈希和证据目录；
- 未覆盖项、失败原因和是否需要重跑。

setup error、环境失败、断言失败、跳过和未运行是不同状态，不能合并成一个“失败/通过”数字。证据先于结论。
