# 6.1.0 implementation and verification plan

> 本页保留各日期的历史计划与执行记录，不作为当前状态。2026-11-28 的 6.4.0 候选、验证范围和未发布状态见[开发状态](docs/development-status.md)与[最终收尾](docs/release-closeout-6.4.0-2026-11-28.md)。历史授权和“当前”描述仅适用于其记录时点。

## Objective / acceptance

> 2026-11-27 最新执行约束：不操作实屏，最多一个子代理；本轮实际未使用子代理。下方 6.1.0/6.3.0 发布计划及实屏授权均为历史记录，以本条最新约束和 [PPT 续接进度](docs/development-progress-2026-11-27.md) 为准。

最新增量：用户确认Python重启后出现PPT双竖栏。按最新反馈改为36×36纯图标主栏和单列“更多”，删除预览按钮，页码打开白板式缩略图；翻页条降至60%不透明度并按原生动画步骤平滑填充整条背景。相关代码和离屏验证已完成；新的真实Office交互仍未验收，EXE未重建，之前包验收不覆盖这些改动。详细结果见上方最新进度链接。

Preserve the complete requested scope. Keep extensive offscreen verification. Latest explicit user instruction (2026-10-06) now authorizes and requests extensive real-screen testing, superseding the earlier offscreen-only restriction. Real tests must use isolated synthetic data and operate only owned application windows. At most one child agent is active at a time. Never write credentials into tracked files or logs.

## Design / decisions

Use incremental changes around the existing PyQt6 application rather than a rewrite. Keep the complete document independent of visible whiteboard mode; desktop annotation edits its active page; revision-keyed caches and immutable serialization snapshots feed background persistence. Keep Qt painting on its owning thread and stream one export page at a time. Modal unsaved-content and partial-export dialogs are required. Retain compatibility with existing projects. New controls follow the current page rail/settings patterns. PDF import creates one board page per PDF page. Page copy placement defaults after source, with before/front/back choices. Teaching-feature discussion is an assessment, not an unrequested feature build.

## Phases

- [complete] 1. Inspect and reproduce data-loss/open failures; run full offscreen baseline.
- [complete] 2. Fix document state, readable atomic writes, unsaved guards (open/update/exit).
- [complete] 3. Revision-aware background autosave, recovery history preview, interval settings.
- [complete] 4. Streaming PNG/PDF exports, cancellation/progress/failed-page dialogs; PDF page import.
- [complete] 5. Page duplicate/rename/drag reorder; revision/visible-first thumbnails.
- [complete] 6. Baseline stroke rendering benchmark then completed-path/bounds and incremental stroke caches.
- [complete] 7. Monitor settings and timer-end volume default 100; teaching feature assessment.
- [complete] 8. Full offscreen regressions, package smoke/reopen verification, 6.1.0 release evidence and publish.

## Requirement evidence matrix

Each phase must record relevant tests and commands in progress.md, with explicit release acceptance in docs/release-validation-6.1.0.md. A green test unrelated to a requirement is not evidence for it. Native Windows testing is explicitly authorized by the latest instruction. Keep native-input runs serial, synthetic and isolated; monitor selection is checked by code and synthetic screens without changing the OS primary monitor.

## Errors

Custom autosave selector resynchronized itself to its preceding preset; fixed and verified. Legacy update tests needed separate install-confirmation and Save/Discard/Cancel dialog results. Compression-by-suffix prevented reopening renamed files; regression reproduced, magic-byte reader implemented.

## Final acceptance

All implementation and local/public release phases are complete. Version 6.1.0 is published at release commit bfd172c5d15546b7a8c4b0181d7821f55fe71646. Public assets match the accepted ZIP/EXE hashes and extracted smoke exited 0. Hardware limits are explicit in docs/release-validation-6.1.0.md. Final documentation follow-up and clean remote status are checked before closing the goal.


---

# 6.3.0 双更新线路与双平台发布

## 目标与授权

用户授权：核实 GitCode 仓库，新增 GitHub／GitCode 更新线路，真实检查／下载／校验／安装；完成 commit、push、打包及两边 release。本地 agent.md 保存授权和凭据，绝不提交、上传、打包或打印。已有工作树改动均为待纳入6.3.0的前序功能；保留用户数据和私有证据。

## 阶段

1. [in_progress] 核实两平台真实 API、匿名更新与附件访问、发布与 Git 认证；记录可信下载域名和限制。
2. [pending] 已授权方案细化，GitHub Issue 跟踪；新增线路偏好、统一发布模型、校验清单、下载与界面同步，兼容现有稳定／预览与关闭自动检查偏好。
3. [pending] 回归、版本统一6.3.0、更新说明和文档链接，完成源代码与凭据隔离审计。
4. [pending] commit并push同一源码至两平台，确认同一提交／标签；归档旧构建目录并生成候选ZIP、收据及校验文件。
5. [pending] 最终解压EXE、教学资源、更新事务／旧数据保留、隔离原生界面与触控验证，完成接受收据。
6. [pending] 同一包上传两平台（先draft或等价预发布保护），核对远端附件；公开后匿名回下载校验两边SHA-256，确认实际线路能检查／下载；更新正式README和收据状态。

## 约束

正常客户端不含维护者token；所有请求必须可匿名执行。agent.md只在本机，Git和ZIP双重检查。新线路元数据、附件URL和重定向继续限制可信来源，不能削弱路径／体积／EXE／版本验证。当前6.2.0公开包不替换，6.3.0新标签不得覆盖既有发布。保留失效历史说明时优先归档与修正链接，避免恢复被删除的根目录旧文件。

## 错误

- 先前独立代码审查代理有 Azure 资源不匹配，若本次仍不可用，主代理逐项审查并如实记录。


## 2026-11-21 课堂工具批次（进行中，更新11月19日状态）

详见 [开发进度检查点](docs/development-progress-2026-11-21.md)。继续实施；用户后续明确禁止子代理和实屏测试，以此最新约束为准。

- [代码已接入/验收未完成] LOGO比例和圆角、编辑拖动、大画布稀疏索引、白板底部几何。
- [代码已接入/验收未完成] 七种背景、放大默认线距及调节、逐页保存/撤销/导出；设置页360逻辑像素、上限400；错误默认顺序的白板入口迁移。
- [代码已接入/验收未完成] CE/Artistry去重图标开关与软件冲突处理；所有开关默认关闭，鸿合视频展台永久排除；没有结束现有第三方教学软件。
- [已接入/扩大验证中] ClassIsland手动档案、实际schema兼容、轮周、自检和课间密码保护；上课/课前30秒/未知阶段放行。Windows私人侧文件DPAPI加密。
- [已接入/限定冻结验证通过] PP-OCRv5固定模型准备、断网真实推理、选中墨迹人工校正插入/撤销；原笔迹保留。实际主程序EXE合成识别、缺模型拒绝及20依赖49份许可声明核对通过；真实中文手写语料与完整发布包验收仍待完成。
- [明确不执行] 实屏、多屏/触控输入和子代理；后续只做静态与offscreen自动化验证。
- [已完成限定离屏范围] 分批记录按ID核对4378项：4371通过、7项按离屏限制跳过，无未执行/未解决失败；不同源码检查点的记录不等于单次最终源码全仓全绿。设置升级390项另批通过。
- [已修复/离屏验证] 橡皮整页快照卡顿、连续擦除撤销顺序、交错笔画重做、复制页丢背景和默认参数指纹漂移；组合525项及28子测试通过。
- [已修复/离屏验证] 预览滚动条导致高频布局闪烁、删页提示忽略实际页名；按页面ID及文档代次绑定确认，相关组合126项及7子测试通过，额外边界/更新器36项通过。
- [已修复/离屏验证] 软件冲突卡片跟随主题、长翻译按钮/复选框换行、自定义自动保存输入框滚动定位；最后相关178项及13子测试通过，75%至200%六档缩放及横竖布局通过。预览和换行控件回归已纳入快速CI选择器，未运行远端CI。
- [本次执行] 补齐11月19—21日开发文档并独立提交；保留全部代码WIP、私有证据和密钥，不提交令牌，不发布、不移动6.3.0标签。
- [已修复/离屏验证] OCR模型设置、进度、人工校正和目录选择器显示前加入画布层级，关闭时注销；父设置关闭同步收起选择器。相关198项及12子测试通过；冻结收集与检测入口109项通过。
- [已修复/离屏验证] 未框选笔迹错误提示曾遗漏层级且为应用模态，新增白板/普通批注用例修复前2项失败。改为可复用非模态提示，首次显示前加入现有画布层级，关闭/有效重试/取消/退出清理，拒绝旧识别结果。最终相关157项及28子测试通过，包含宿主25项；旧冻结EXE未重建、不含本次修复。
- [已完成本机环境修复] 用户实际由py.exe启动默认Python3.11，OCR依赖原本只在隔离验证环境。当前默认解释器补齐12个缺失包，原55个包版本不变、pip check通过；同解释器实际断网识别123及56项离屏回归通过。用户保存并完全退出后按原方式重开即可，模型配置已正确；未操作实屏、未结束用户进程或修改发行包。
- [已修复/限定样例验证] 大号中文笔迹检测漏字/拆部件：增加按墨迹覆盖和置信度触发的有限缩小重试。用户“我是”预览7档尺寸均读出，双行/单字/数字/空白合计13个相关场景符合预期、0联网，不能代表总体准确率；141项离屏回归通过。保留多行、取消与人工确认，无模型更换或EXE重建，独立真实手写语料评估仍待完成。
- [已修复/离屏验证] ClassIsland密码验证/设置/清除、档案导入、自检及教学软件提示/确认/选择/核实进度共9类入口补齐画布层级，显示前登记、完成后注销；文件选择采用受管理的Qt实例。修复前两模式18项失败，新增28项回归已入快速CI；最终相关289项、28子测试通过，覆盖课前/上课放行、后台不重弹和文件确认/取消。三份文档独立提交，源码保留工作区；没有新增产品信任、实屏、子代理、EXE重建或发布。


## 2026-11-22 — 后续验证检查点

- [completed] 隔离spec测试的可选OCR收集，修正取消/屏幕连接的测试约束；不改变产品取消和连接注销逻辑。
- [completed] 真实重建当前便携包，精确审查OpenCV运行时原版文件，确认目录、重复ZIP、解压、离屏启动和实际EXE离线推理；保留未签名本地证据。
- [completed] 全仓诊断取得完整结果（4891通过、12失败、11跳过、3770子测试通过），定位12项失败并完成相关范围224项/80子测试验证；193项构建输入一致。
- [pending] 修正后再次单次全仓回归；独立中文手写语料评估、其他教学软件产品身份、远端CI。

本检查点详见 [11月22日进度](docs/development-progress-2026-11-22.md)。诊断有失败，相关范围通过不能冒充全仓通过；源码留工作区，只提交文档。不使用子代理、实屏、真实输入注入，不签名、推送、发布或移动既有标签。


## 2026-11-24 — 已验收源码与文档推送 GitHub

用户明确要求先将确认无问题的代码与文档一起推送 GitHub。继续禁止子代理、实屏和桌面输入；不发布、不签名、不移动标签，不推送本地凭据、课堂数据或原始验证产物。

1. [completed] 核对 GitHub main 仍为 a282730（2026-10-29）；本地已有12个未推送提交。当前479个源码/测试/构建文件与上轮完整离屏验收摘要完全一致。
2. [in_progress] 复跑快速CI实际入口及单进程全仓回归；审查候选改动、CI依赖兼容、文档与敏感信息。
3. [pending] 只暂存已验收源码、测试、必要资源与文档；检查暂存差异、秘密与源码摘要，独立提交。
4. [pending] 安全推送GitHub main并通过匿名远端API核对提交与必要文件；如网络/权限失败，记录实际错误，不宣称推送成功。

本次只读Git探测遇到HTTPS连接重置；匿名GitHub提交API可用并核对main。早期解释器探测误查PySide6，实际项目使用PyQt6，已更正；未安装或修改依赖。

### 本轮发现与诊断

- 单进程全仓原生中止：0xC0000409，约12%，无完整JUnit；先定位顺序相关原生对象/测试生命周期，不删除失败测试或改成通过。
- Git已有全局sslVerify=false；本轮命令显式sslVerify=true，不修改全局配置。采用已有启用的Windows系统代理后安全读取Git成功。
- 当前凭据不含workflow权限，已有CI提交新增工作流；独立工作先完成，真实认证/推送结果另外记录。


## 最新授权更新 — 手掌擦与PPT

用户已明确允许实屏，并授权两个子代理：一个sol开发手掌擦，另一个独立PPT能力。旧的禁止子代理/实屏说明为历史约束，本轮不再适用；但仅操作自建测试实例和合成课件，原始文档、已有放映、第三方真实进程仍不用于测试。手掌擦写集合为palm_eraser.py/tests/test_palm_eraser.py，PPT写集合另行限定；父线程独立审查/集成main.py，先推送已验收批次，新功能未验收前不纳入。

Qt测试夹具最小回归先重现“上一用例窗口仍存活”失败；仅新增每用例结束后的自有Qt树清理，保留类级窗口/定时器，回归已转绿。正在复跑曾原生中止的32文件前缀。默认开发环境与精确锁定CI环境均曾中止，不归咎某个额外插件，也不冒称根因已解决。
