# 测试与验收

本文区分源码逻辑、Qt 离屏回归、真实 Windows 输入、冻结便携包和公开发布附件。任何一层通过都不能自动代表其他层通过。

2026-11-28 的最终 6.4.0 候选完成 244 文件离屏回归：**5,407 项测试、3,814 项子测试通过，26 跳过，0 失败、0 错误**。详情与证据见[最终收尾记录](release-closeout-6.4.0-2026-11-28.md)。正式封装前另运行 120 项发布专项测试、379 项子测试，全部通过；原程序与解压程序启动检查及两次独立压缩核对通过，见[发布记录](release-publication-6.4.0-2026-11-28.md)。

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
- `PYNPUT_BACKEND=dummy`：阻止无桌面/CI 环境初始化真实全局键盘后端；
- `MYSCREENDRAW_NO_KEYBOARD=1`：禁用应用启动系统屏幕键盘。

旧检查点曾因未设置 dummy 后端出现 82 个 setup error；该历史环境失败保留在进度记录，后续最终运行已完成，不能继续写成“正在运行到 40%”。

以下是避免原生桌面测试的通用命令。它额外排除 `test_window_stacking.py`，与最终收尾的逐文件驱动不是同一命令：最终驱动收集了这个文件并明确跳过 19 个原生窗口层级用例。三份真实触控文件均未运行；另有 4 个真实键盘、3 个托盘用例跳过，共 26 项。记录结果时同时写出排除文件与跳过用例。

PowerShell 示例：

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

`tests/conftest.py` 在 offscreen 模式下把配置、名单、自动保存、导出和日志重定向到仓库外的临时目录，并在用例后及会话结束时清理 Qt 窗口、定时器和后台工作。该 fixture 不会为原生实屏脚本自动提供授权或隔离。

## 针对性回归

先运行与改动直接相关的最小集合，再运行完整离屏套件。6.4.0 相关测试文件包括：

| 领域 | 测试 |
| --- | --- |
| 保存健康与恢复 | `tests/test_persistence_health.py` |
| 诊断隐私、清理、保留、脱敏导出 | `tests/test_diagnostic_privacy.py` |
| 课堂配置档案 | `tests/test_classroom_profiles.py` |
| Qt/DLL/翻译来源门禁 | `tests/test_build_dependencies.py`、`tests/test_qt_packaging_policy.py` |
| 固定归档器 | `tests/test_portable_archive.py` |
| 工具栏配置、布局与弹窗 | `tests/test_toolbar_layout_profiles.py`、`tests/test_centered_popups.py` |
| 键盘与弹窗 | `tests/test_keyboard_sessions.py`、`tests/test_touch_keyboard.py`、`tests/test_popup_drag.py` |
| PPT 会话、文档与界面 | `tests/test_ppt_session.py`、`tests/test_ppt_document.py`、`tests/test_ppt_integration.py`、`tests/test_ppt_ui.py` |
| 设置导航 | `tests/test_settings_navigation.py`、`tests/test_settings_typography.py` |
| 背景与手掌擦除 | `tests/test_board_backgrounds.py`、`tests/test_board_background_integration.py`、`tests/test_palm_eraser.py` |
| ClassIsland 捕获与课表 | `tests/test_classisland_capture.py`、`tests/test_classisland_schedule.py`、`tests/test_classisland_integration.py` |
| OCR 组件与工作流 | `tests/test_handwriting_components.py`、`tests/test_handwriting_component_ipc.py`、`tests/test_handwriting_optional_workflow.py` |
| 进程控制 | `tests/test_software_guard.py`、`tests/test_software_guard_integration.py` |
| 教学操作与遮挡 | `tests/test_teaching_features.py`、`tests/test_teaching_calculator_input.py`、`tests/test_teaching_ocr_occlusion.py` |
| 自检退出与 fixture 清理 | `tests/test_build_smoke.py`、`tests/test_offscreen_fixture_lifecycle.py` |

示例：

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYNPUT_BACKEND = 'dummy'
$env:MYSCREENDRAW_NO_KEYBOARD = '1'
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

`build.ps1` 是有写入和清理动作的正式构建流程：校验版本后先清理 `build/`、`dist/`，记录源码快照，再运行测试、PyInstaller、原 EXE/解压 EXE 启动、包清单与哈希验证，最后生成 ZIP、校验和与收据。脚本 pytest 阶段只排除三份触控文件，不包含上述通用命令对原生层级文件的额外排除。详见[发布指南](releasing.md)。

`--smoke-ui` 本身不强制离屏；`build.ps1` 和 `scripts/ci_frozen_smoke.py` 的包装器设置环境后才运行它。自检证明生产窗口及运行依赖能构造并正常清理退出，不执行完整课堂交互。当前回归还检查成功前没有遗留 Qt 顶层窗口；历史成功日志后的异常退出不能仅凭“已打印成功”认定通过。

最终本地候选使用独立验证目录构建，主程序 ZIP 为 43,949,945 字节。原包和解压包启动、精确资源/隐私检查、确定性 ZIP 及解压核对通过；源码和解压 EXE 分别连续启动退出 30 次通过。构建源码与最终被测源码一致，哈希和原始证据位置见[收尾记录](release-closeout-6.4.0-2026-11-28.md)。

上述候选证据不是正式发行收据，也不是线上 CI 或新的自动实屏验收。6.4.0 正式收据、维护者实屏验收确认与双平台结果另见[发布记录](release-publication-6.4.0-2026-11-28.md)。历史 6.4.0 实屏、教学修复和首次退出异常分别保存在各自报告中，最终候选没有抹去它们。

## CI 分层

当前工作树的 `.github/workflows/windows-ci.yml` 已定义、但尚待线上验证的三个层级为：

- **quick**：每次 push 和 pull request；运行较快的静态/针对性/离屏门禁；
- **full**：默认分支 push，或手动触发且 `full=true`；运行完整离屏回归；
- **frozen**：full 成功后执行；手动运行时需 `full=true`，因此同样先经过 quick/full；构建 PyInstaller 并执行冻结包检查。

工作流全局权限为 `contents: read`，不读取 secrets、不发布版本、不上传 Release、不签名。`requirements-ci.lock` 只安装 pytest 等 CI 工具，不进入便携包。

quick/full 各上传测试 XML；frozen 调用 `scripts/ci_frozen_smoke.py`，只上传 `unsigned-validation.zip` 和 `validation.json`。所有产物保留 7 天。未签名 ZIP 会做固定归档重复性、归档校验、解压核对和解压后 `--smoke-ui`，但其 `ci_validation_only` 标记明确表示它不是 Release 资产或发行验收收据。

CI 的 full 命令直接运行 pytest，私有最终回归按文件隔离并明确记录原生跳过；两者不能混作同一运行。工作流文件被提交不等于已在线执行成功；只有 GitHub Actions 对对应提交的结果和日志才能作为 CI 证据。

## 发布验收

正式发布必须把结果绑定到明确提交和不可变字节：

- 源码快照、ZIP、EXE 和收据一致；
- 签名更新描述文件绑定版本、标签、大小、哈希和提交；
- GitHub/GitCode 附件字节一致；
- 匿名回下载后重新验证 ZIP、checksum、描述文件和 `--smoke-ui`；
- 把离屏、原生、物理设备和未覆盖范围分别记录；
- 不使用历史通过数为当前包背书。

v6.3.0 已完成的双平台发布事实只适用于发布提交 `d12e1e03a379d574c64c1ddfb5fd9a8310ba0ec1` 和验收记录中的包哈希。6.4.0 已独立封存、签名并发布，没有改变 6.3.0 标签或附件。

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
