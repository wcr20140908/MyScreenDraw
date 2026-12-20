# 架构与维护边界

本文描述 **6.5.0-beta.2** 源码与维护职责。当前界面提供简体中文、繁体中文和英文；包、签名及双平台验证见[Beta 2 发布记录](beta2-publication-2026-12-20.md)。最新正式版为 **6.4.0**，其历史发行见[6.4.0 发布记录](release-publication-6.4.0-2026-11-28.md)。

MyScreenDraw 是 Windows x64 桌面应用，使用 Python、PyQt6、Win32 和 PyInstaller onedir。项目采用单一业务上下文：批注、白板、课堂工具、教学与更新都属于同一应用，不拆成网络服务，也没有远程形状识别模型。

## 运行拓扑

普通运行由一个主 Qt 进程拥有画布、悬浮工具栏和用户数据。内置教学练习按需启动受父进程管理的私有子进程；可选 OCR 组件使用独立识别进程。PowerPoint COM 访问由专用工作线程处理，避免界面线程等待放映查询。

1. `main.py` 创建 `ControlPanel` 与 `DrawingCanvas`，加载运行路径、配置和本地状态。
2. `app_lifecycle.py` 管理显示、折叠、隐藏到托盘、重启和真正退出。
3. 画布处理批注、白板页面、选择、文本、公式、媒体和教具；工具栏与子窗口通过 Win32/Qt 层级规则保持在画布上方。
4. 项目、配置、名单、自动保存和教学进度写入本地运行目录；导出写入用户选择的位置或 `exports/`。
5. 启用更新时，配置加载后在第一个 UI 事件循环异步检查所选 GitHub/GitCode 线路。
6. 教学中心启动私有练习目录与独立进程，通过有界本地协议回传结果；普通课堂文档不交给练习进程持久化。

## 基础模块

| 模块 | 责任 |
| --- | --- |
| `main.py` | 应用启动、`DrawingCanvas`、`ControlPanel`、输入路由、页面/工具编排和更新 UI |
| `app_lifecycle.py` | 托盘、隐藏/恢复、退出确认、重启和生命周期状态 |
| `toolbar_windows.py` | 独立 LOGO/工具栏窗口、拖动、折叠和屏幕边界 |
| `persistence.py` | 项目与自动保存 schema、大小/数量边界、JSON/gzip 和原子写入 |
| `runtime_paths.py` | 安装资源、普通用户数据和私有教学数据的路径所有权 |
| `board_view.py` | 每页相机变换、平移/缩放与文档坐标映射 |
| `page_list.py` | 多列页面缩略图、选择、排序提示和显式重排请求 |
| `formula.py`、`touch_keyboard.py` | 结构化公式和 Windows 触摸键盘管理 |
| `display_utils.py` | 屏幕、DPI、校准和测量数学 |
| `eps_export.py`、`export_pipeline.py` | 导出序列化和逐页导出流程 |
| `calculator.py`、`calculator_panel.py` | AST 白名单计算和课堂计算器 UI |
| `i18n.py`、`ui_icons.py` | 三语文案装配和程序生成图标 |
| `update_sources.py` | GitHub/GitCode API、官方附件 URL 和来源约束 |
| `update_notes.py`、`update_indicator.py` | 本地更新说明历史和设置按钮提示 |
| `release_artifact.py`、`sign_update.py` | 源码/包收据和 Ed25519 更新描述文件 |
| `teaching/` | 离线目录、练习子进程、协议、状态、展示和业务结果适配 |
| `version.py` | 应用版本唯一来源；构建资源与发布门禁必须同步 |

`main.py` 仍包含大量耦合的课堂交互。维护策略是一次提取一个可测试职责，而不是同时重写画布、生命周期和窗口层级。

## 6.5.0 Beta 2 模块

| 模块 | 当前职责 |
| --- | --- |
| `image_annotation.py`、`media_workspace.py` | 普通批注画布的图片页身份、共同变换、白板往返、清屏/撤销和项目持久化 |
| `media_sources.py`、`media_copy.py` | 展台设备、显式采集与冻结、无画面超时及三语状态 |
| `toolbar_placement.py` | LOGO 与工具栏整体自动贴边和安全位置 |
| `ink_stroke.py`、`stroke_cache.py` | 笔尖轮廓、活动笔迹和密集板书缓存、局部擦除 |
| `localization_copy.py`、`localization_ocr_copy.py` | 当前三语的运行提示、档案字段、背景入口及定向文案 |

图片页与普通白板分别保存内容、视图和撤销记录；实时展台与 PPT 使用同一画布，交接前先提交活动输入并释放原模式。三语基础词典保持简中/英文两元组，繁中使用转换与明确覆盖。

## 6.4.0 新增与拆分模块

以下职责已在 6.4.0 实现：

| 模块 | 已实现职责 |
| --- | --- |
| `persistence_health.py` | 按配置、名单、自动保存、课堂档案等组件记录独立失败/恢复状态，并显示非模态、不抢焦点的状态提示 |
| `diagnostic_privacy.py` | 诊断字段白名单、错误类型化、文本日志格式、按文件修改时间清理旧诊断、只清理自有日志和脱敏支持导出 |
| `classroom_profiles.py`、`classroom_profiles_ui.py` | 最多三个本地课堂偏好档案；过滤文档、名单、路径、更新和教学进度；预览、确认和一次撤销 |
| `packaging_policy.py` | PyInstaller 二进制/Qt 资源来源审计，精确保留八个 Qt 翻译并排除已确认的外部 DLL/未用插件 |
| `portable_archive.py` | 固定 Python/zlib/压缩等级和成员顺序的可复现便携 ZIP |
| `toolbar_layout.py`、`interface_layout_copy.py` | 展开/鼠标状态的工具栏配置、校验和八语言文案 |
| `dialog_presentation.py`、`popup_placement.py` | 应用拥有的对话框外观和基于逻辑屏幕坐标的稳定放置 |
| `ui_access.py` | 只读查询当前进程 TokenUIAccess；不提权、不改令牌或系统策略 |
| `feature_copy.py` | 数据健康、诊断、课堂档案等功能的八语言文案 |
| `settings_navigation.py` | 四组 15 页设置、整列目录收起、宽屏图标栏与窄屏覆盖式目录 |
| `ppt_com.py`、`ppt_session.py`、`ppt_document.py`、`ppt_integration.py`、`ppt_ui.py` | COM 工作线程、放映状态、课件页笔迹、模式切换、双侧栏与缩略图 |
| `board_backgrounds.py`、`board_backgrounds_ui.py` | 页面背景模板、间距与线宽、绘制及选择界面 |
| `classisland_capture.py`、`classisland_schedule.py`、`classisland_integration.py`、`classisland_ui.py` | 已保存档案定位/校验/预览、课表快照、课前自检与应用内保护 |
| `handwriting_ocr*.py`、`handwriting_component*.py` | 识别调度、校正界面、子进程协议及可选组件安装/验证；主包不带模型 |
| `software_guard*.py` | 用户启用的固定软件进程查杀、触发白板或批注；默认关闭 |
| `palm_eraser.py` | 手掌擦除判定与橡皮输入协调 |

这些模块的接口仍可能变化。6.4.0 的已发布行为由版本标签、发行包和[发布记录](release-publication-6.4.0-2026-11-28.md)对应。当前状态见[开发状态](development-status.md)。

## 窗口、输入与生命周期

画布是全屏透明/白板窗口；LOGO、工具栏、菜单、文字/选择面板和课堂工具构成应用拥有的浮窗链。绘图模式由画布接收输入；鼠标模式依赖 Windows 原生窗口样式把输入交给下层应用，Qt 标志本身不能证明跨进程穿透有效。

LOGO 与已附着工具栏按横竖布局作为整体拖动；折叠后只保留 LOGO。窗口层级维护必须尊重外部受保护窗口和教学提示，避免用高频无条件 `SetWindowPos` 造成白板重组闪烁。

F12 由全局键盘监听线程捕获，再通过 Qt 信号切回主线程。F12 与主栏关闭按钮调用“隐藏到后台”，不是 `QApplication.quit()`。真正退出、保存确认、更新线程停止、自动保存排空和触摸键盘清理由托盘退出/统一退出路径负责。私有教学进程不启用普通全局键盘与托盘策略。

完整键盘导航、快捷键发现和无障碍实现目前只有调研，没有发布实现；不能从现有 F12、accessible name 或 Qt 默认焦点行为推导为已完成。

## 文档、设置与数据所有权

普通便携运行的数据默认位于程序目录：

- `data/config.json`：普通设置；
- `data/roster.json`：点名名单；
- `data/autosave/`：自动保存；
- `data/tutorial_state.json`：父进程拥有的教学进度；
- `data/class_profiles.json`：最多三个课堂偏好档案；
- `data/classisland-private.json`：导入的课表快照及联动私有配置；
- `data/ppt-ink/`：与课件身份关联的独立页批注；
- `data/components/handwriting/`：可选手写识别组件；
- `data/events.jsonl`、`data/app.log`：本地诊断；
- `exports/`：默认导出。

项目文件包含页面身份、名称、内容、每页视图和内嵌媒体。持久化层验证对象数量、坐标、缩放、媒体大小和解压后大小，并使用临时文件、`fsync` 与 `os.replace` 原子替换。无限白板表示可导航文档平面，不表示无限内存或取消文件上限。

设置、名单、自动保存、课堂档案和教学进度是不同组件。一个组件恢复成功不能清除其他组件的失败状态。6.4.0 的数据健康模块遵循这个独立状态原则。

v6.3.0 的事件和文本日志仍可能记录姓名、文件名/路径或异常文本。当前工作树的脱敏模块不会追溯改变旧包或旧日志；安全保证必须按发行版本书写，详见 [安全策略](../SECURITY.md)。

## PPT、白板与异步结果

PPT 放映会话与普通白板文档分开维护。PPT 页码请求课件缩略图，白板页码请求白板页面；隐藏列表、过期图片回调或旧放映会话不能反向修改新模式。离开放映时保存对应页笔迹并恢复普通模式的笔形、颜色、激光和工具状态；从 PPT 主动返回白板会脱离放映，重新接管使用“选择放映”。

页内进度来自 PowerPoint 可识别的放映步骤，不是计时器，也不能对未知动画提供精确完成率。PPT 笔迹属于本应用数据，不写回 PPT 原文件。

ClassIsland 捕获从运行实例及明确选择的目录定位已保存档案，预览后再次检查源文件，再保存标准化快照。源目录只读；没有持续同步、未保存内存捕获或集控合并档案自动导入。课间保护只作用于本应用，不锁 Windows。

OCR 模型和运行依赖通过兼容组件另装；下载与离线导入均要验证组件。识别在本机子进程运行，教学演示使用明确标识的数据，不能作为实际模型验收。软件进程查杀是另一项默认关闭的主动行为，会终止所选外部进程。

## 更新流程与信任边界

正常启动在配置加载后调用 `schedule_startup_update_check()`，通过零延迟 Qt 任务开始第一次异步检查，并启动 24 小时周期计时。关闭更新、私有教学运行、退出中或已有检查/下载任务时不会叠加请求。

更新来源和频道是两个独立设置：

- 来源：GitHub（默认）或 GitCode；
- 频道：稳定版或预览版。

检查、说明和下载都使用当前来源；切换来源会丢弃旧来源的候选和过期响应。自动检查只提示新版，下载与安装分别确认。

v6.3.0 起，客户端先验证内置公钥签名的更新描述文件，再校验 ZIP 大小/哈希、EXE 哈希、源码提交、归档安全和安装清单。Ed25519 描述文件签名不是 Windows Authenticode。平台凭据和私钥不属于运行时架构，不能进入应用、配置或包。

## 教学与真实桌面边界

`TeachingCoordinator` 由普通父进程拥有，`PracticeSession` 启动受控子进程。子进程在日志和窗口创建前绑定私有 `RuntimePaths`，禁用普通恢复、全局键盘、托盘、更新、自启、使用统计和桌面采集。协议使用会话 ID、nonce、阶段和操作 token 限制旧结果、重放和越界消息。

课程是 `assets/tutorials/` 中的离线声明数据。教学引擎依据真实业务结果推进，不以点击次数、夹具准备或直接赋值冒充完成。父进程持久化教学进度，并在练习结束后恢复普通工作。

这仍是应用级隔离，不是 OS 沙箱。教学离屏流程、Windows 原生注入、冻结 EXE 和物理触屏是不同验收层级；内置教学通过不能证明当前投影软件、驱动或教学一体机的真实行为。

## 构建、CI 与发布边界

`MyScreenDraw.spec` 生成 PyInstaller onedir。当前构建包含许可证、三语 Qt 翻译、繁中字典与许可、教学资源及媒体运行依赖；用户数据、测试证据、截图、日志和凭据不得进入包。

`build.ps1` 的发布式流程包括源码快照、完整离屏回归、PyInstaller、构建目录/解压目录 `--smoke-ui`、包清单和收据。它会重建 `build/` 与 `dist/`，不是普通只读测试。

当前工作树的 `.github/workflows/windows-ci.yml` 定义 Windows quick、full 和 frozen 三层；`requirements-ci.lock` 只锁定 CI 测试工具，`scripts/ci_frozen_smoke.py` 只生成未签名验证 ZIP 与 JSON。这些检查是本地可执行验证层，不代表与私有逐文件回归命令完全相同。工作流权限为 `contents: read`，不读取 secrets、不发布、不签名。上传内容限定为 quick/full 测试 XML，以及 frozen 的 `unsigned-validation.zip` 和 `validation.json`，保留 7 天。

工作流文件存在或本地脚本成功不等于线上通过；在对应提交的 GitHub Actions 实际运行前，不得把它写成发布证据。详细状态见 [开发状态](development-status.md)，测试分层见 [测试指南](testing.md)。

正式发布还需要明确源码提交、完整回归、冻结包验证、收据、签名描述文件、平台附件核对和匿名回下载验证。6.3.0 的历史完成证据不能自动覆盖当前工作树。

启动自检 `--smoke-ui` 在成功前停止异步工作与定时器、销毁应用窗口、处理 Qt 延后删除并回收对象；仅调用窗口 `close()` 不足以证明退出清理完成。该自检分支的修复没有替代正常课堂退出流程。离屏由调用环境设置，参数本身不强制 offscreen。

## 增量维护规则

- 保持序列化格式、页面身份、撤销语义和公开帮助行为兼容；变更格式必须有版本和迁移。
- 先为旧缺陷添加回归，再移动实现；提取后运行原模块与新模块的同层测试。
- Win32 窗口层级、鼠标穿透、触控和 DPI 逻辑在有明确适配层与原生验收前保持聚合。
- 诊断只记录有限类别、计数和白名单枚举，不把任意异常文本、路径或用户内容交给日志。
- 发布包输入使用精确清单和来源审计，不能用文件扩展名或目录前缀代替信任判断。
- 文档始终区分“已发布”“当前源码已实现”“测试已运行”和“计划中”四种状态。
