# Findings — 6.1.0

> 本页保留各日期的历史计划与执行记录，不作为当前状态。2026-11-28 的 6.4.0 候选、验证范围和未发布状态见[开发状态](docs/development-status.md)与[最终收尾](docs/release-closeout-6.4.0-2026-11-28.md)。历史授权和“当前”描述仅适用于其记录时点。

- Initial checkout clean, HEAD 7c270d7; version 6.0.1, origin wcr20140908/MyScreenDraw.
- main.py ~14,449 lines; persistence.py owns atomic JSON/gzip writers and project limits.
- Qt tests already isolate runtime outside checkout when QT_QPA_PLATFORM=offscreen; preserve this isolation.
- Reader enforces 64 MiB physical and decompressed limit; existing generic atomic writers have no symmetric size validation (investigation underway).
- No AGENTS.md found in checkout or D: root.
- Confirmed page loss root cause: save_project/auto_save serialize only capture_page in annotate mode; open_project_from_path/apply_autosave_data clear pages in that mode. Preserve existing semantics (annotate continues editing active board page), not a separate new document.
- Dirty flag was only set in a few UI paths; update handoff relied on this incomplete flag. Added actual content revision detection and explicit modal user choice.
- Serialization cache now exists, but mutation-path audit remains essential (text editing outside whiteboard uses direct content_revision and needs central mark_content_changed).
- persistence.py new atomic_write_project/atomic_write_autosave require integration at main project/autosave call sites; generic writers remain for config/legacy tests.

## Additional confirmed findings

- Custom autosave interval selection had setter/UI feedback: selecting Custom with a preset numeric value immediately reset the combo. Suppressing that sync for the Custom action fixes it.
- File-extension-only compression detection broke successful plain project saves named .gz and compressed snapshots renamed otherwise. Reader now checks gzip magic while retaining physical/decompressed byte limits.
- All-page export raster lists caused avoidable memory pressure; silent exception/null skipping made requested and exported page counts diverge without an explicit failure. Streaming engine retains original indices and validates output.
- PDF insertion previously put all page images onto one active page. New import stages an entire bounded batch and appends independent pages only on success.
- Text-only serialized pages were not recognized by the renderer's serialized-data probe; fixed while adding recovery previews.
- Coalesced angle adjustments changed geometry without incrementing document revision after the first edit. Regression demonstrates stale saved angle; fixed with post-mutation revision invalidation.
- Many heavy function-scoped widgets were only hidden between tests. Native Qt teardown could then occur during a later constructor; explicit owned-tree cleanup resolved two reproduced access violations and subsequent focused runs pass.
- Current-page stroke cache drastically reduces warm clipped redraw/selection work but has a measured cold-build cost. Raw before/after numbers are retained and the tradeoff is documented.
- Full tests that use inspect.getsource are invalidated if main.py is edited while the same pytest process is running; final build freezes source inputs and rejects changed source at sealing.

- Native page drag exposed QListWidget.startDrag performing source-row deletion after custom document reorder/rebuild. Owned QDrag prevents double deletion; refresh also repairs row-count mismatch. QListView IconMode dragMove filtering prevented edge autoscroll until replaced with generic QAbstractItemView housekeeping and explicit own-source MoveAction acceptance.
- Native Windows drag loops can starve Qt timers: deterministic test input now uses a bounded Win32-only worker, steady edge hold, ownership-checked press and guaranteed release.


---

# 6.3.0 核实记录

- 当前origin为GitHub，分支main，源码元数据6.2.0；工作树有前序功能及历史说明删除，尚未提交。
- GitCode仓库由用户提供；官方文档给出 api.gitcode.com/api/v5/repos/{owner}/{repo}/releases 及按tag取得附件上传地址。网页需要客户端渲染，须以真实HTTP验证匿名接口，不依赖搜索摘要。
- 客户端现有更新实现位于main.py，支持稳定／预览；release_artifact.py、build.ps1、create_release.ps1有严格源码／收据／ZIP／教学资源门禁。
- 国内分发既有调研提出第二来源需独立校验的元数据；核实匿名访问后决定确实可用的签名／哈希分发方案。
- cryptography在本机可用，尚未决定新增运行时依赖。
- 本地agent.md已写入，root .gitignore与.git/info/exclude均排除，git ls-files确认未跟踪。

规划文件已存在，原6.1.0记录已保留并追加当前任务；旧记录说明实际屏幕测试须串行、隔离合成数据，不操作其他应用窗口。

真实HTTP核实：GitCode仓库公开且token可读；仓库基本信息匿名返回401，但/releases列表匿名200且目前为空。/releases/latest匿名400，不能照搬GitHub latest路径。GitHub匿名/releases正常，当前最高正式发布v6.2.0。国内客户端可使用公开/releases列表，仍须验证附件URL、上传字段与真正匿名下载。

Git ls-remote 实测两平台 main/HEAD 均为170e3cfeab6e66861ef71c1dc9f8ddcd3142e206，无分歧，v6.3.0标签尚不存在。Git认证使用临时askpass，不修改或保存用户凭据助手。决定新增签名更新清单（两平台同一份）以绑定ZIP大小/SHA-256/版本/EXE哈希；Windows EXE代码签名状态仍如实标明未签名。

GitCode真实创建release_status=pre成功，prerelease=true。通过返回的file.gitcode.com地址PUT合成附件成功；公开assets中附件type=attach，含id/size/digest，browser_download_url与GitHub同路径结构但域名gitcode.com。匿名API附件下载返回200，重定向到file-cdn.gitcode.com，回下载69字节与合成内容SHA-256一致。DELETE release本身返回405；正在按官方附件删除接口及自己创建的标签清理。GitCode不能把draft/prerelease布尔参数照搬GitHub，应使用release_status=pre/latest。


## 2026-11-19 新增课堂工具批次（进行中）

CE截图新增部分与Artistry重叠，应按真实产品/进程身份去重。UI的忽略桌面批注和查杀后切批注是策略项而非新软件。不能把共享WebView2进程当微软白板；不能照抄截图中的删除Office.dll建议。ClassIsland课表有轮换、临时课表、OrderedSchedules与禁用项，JSON不是实时课程状态。密码仅作本程序课间防误触；不可信时间表采用不锁而非误锁。PP-OCRv5/ONNX Runtime在当前系统Python均未安装。

ClassIsland当前安装的数据目录为D:\ClassIsland\data\Profiles。只读核对Default.json字段结构，不记录课程/教师内容。档案含TimeLayouts、ClassPlans、TimeRule、ClassPlanGroups、TempClassPlan/Overlay及OrderedSchedules；时间点有StartTime/EndTime/TimeType及ActionSet/AttachedObjects，导入时绝不执行动作或附件。CE新增候选产品覆盖Amdox.WhiteBoard、Amdox.Booth、QPoint、YiYunVisualPresenter和MaxHub的通用WhiteBoard映像名，后者必须额外核对产品身份。


## 2026-11-21 — 布局反馈与实现边界更新

白板入口掉到关闭按钮下面对应错误默认展开顺序末尾的settings/close/board_style/whiteboard；修复只迁移该完整默认序列，保留其他自定义布局。背景原先四线间距12逻辑像素不适合书写，默认放大为32，拼音汉字格高96，并提供线距调节及逐页参数保存；不是物理毫米比例尺。设置页不能因最长文本sizeHint持续加宽，改为360逻辑像素首选、400上限，并检查内容不横向超出viewport。

当前ClassIsland实际schema含TimeType=3的零时长行动点，现有保守解析使该时间表不可支持，不能据此宣称实际课表已接入。轮周信息必须明确，不猜校历。OCR独立适配器已存在，但真实模型/运行时与main选中墨迹入口尚未验收。最新权威状态见docs/development-progress-2026-11-21.md。


## 2026-11-24 — 中断批次与设置迁移审计

中断批次的summary只完成227/228文件，最后test_upgrade_settings.py没有最终结果。首项重现显示旧安装身份记录被当前进程名模式按约定清空，独立software_guard_review已要求该迁移；升级总审计尚要求原值导致健康字段用例连带失败。显式手工迁移预期后394项通过，产品逻辑未改。软件图标打包测试此前也未被quick选择器收集，新增缺门禁必须报错的红绿回归后已纳入。最终229文件离屏回归5025通过、11跳过、0失败/错误；11跳过是4键盘焦点、3托盘、4触控设备，不是原生通过。

当前主包ZIP43,102,780字节通过确定性归档、来源绑定、解压核对和两次离屏启动。用户最新要求先不实屏，隔离实例已结束；观察过的175%缩放设置/图标不能替代Tab/Enter/Esc、输入法或触控验收。


## 2026-11-24 — GitHub未更新与门禁形态核对

GitHub提交API匿名核对main为a282730，提交日期2026-10-29；本地12个提交尚未推送（11个文档提交、1个CI提交），另有11月24日文档尚未提交。当前479个源码/测试/构建文件与已验收快照一致。CI的full是单进程运行全仓，上轮5025通过记录为按文件隔离运行，推送前需补证该不同门禁。用户已明确授权将确认无问题的代码与文档一起推送GitHub，但不等于发布新版本。


单进程全仓入口本轮在约12%处以Windows原生退出码0xC0000409中止，未取得完整JUnit，不把它记作通过；快速CI506项/115子测试通过与上轮按文件隔离5025项通过仍是独立证据。Git原始进程未使用已启用Windows系统代理；仅为本次命令指定该代理并启用TLS校验后只读Git成功，未修改全局Git配置。当前提供的GitHub凭据有repo写权限但没有workflow范围，已有未推送CI提交含新增工作流；权限边界需实际推送确认或用户补充授权凭据，不能用放宽TLS或公开保存令牌处理。

非交互读取该仓库现有Git凭据后，GitHub API核对其具备repo与workflow范围及push权限；无需修改令牌权限、配置新凭据或绕过平台门禁。后续采用现有认证及现有系统代理，命令级开启TLS校验。
