# MyScreenDraw 快捷键及键盘无障碍操作实现调研

- **日期**：2026-11-14（Asia/Shanghai）。
- **证据快照**：首次静态盘点 2026-11-14 21:56:41；main.py / app_lifecycle.py 引用刷新至 2026-11-14 22:10:43；HEAD 为 `a282730dcc100bb6b4e5fbef8b34fc86e2b66906`，同时存在既有及并行任务的未提交改动。
- **性质**：只读实现调研；下文“已实现”指在该源码快照找到实现，不代表当前工作区已经发布、通过测试或经过 Narrator 验收。
- **执行边界**：没有启动应用、创建 QApplication、运行测试、操作实屏、调用软键盘或创建其他代理；没有操作 GitHub Issues。唯一写入是本报告，不修改生产代码、测试或配置。
- **协作边界**：不重复保存健康、日志隐私、Qt 打包及课堂配置档案实现。仅讨论这些入口未来如何被键盘调用，不设计其业务内部或配置存储。

## 1. 最重要结论

1. **目前没有完整的自定义应用快捷键层**：全局只有 pynput 的 F12 收起到后台；未发现实际注册的 QShortcut、setShortcut 或 setShortcuts。QAction 已用于托盘及 QMenu，但不能把“有 QAction”理解为“有快捷键”。文字编辑器、计算器拥有部分原生局部按键行为。[E01–E04]
2. **F12 有高置信监听生命周期风险**：普通路径回调返回 False，pynput 契约规定这会停止监听线程；未找到恢复主界面时重新创建监听器的路径。可能形成“首次 F12 可收起，恢复后再次 F12 无效”。本次未运行监听器、未做实屏复现，不将此写成动态验收结论。[E01、E02、P01]
3. **只补 StrongFocus 不够**：文字面板对输入框以外所有子控件使用 NoFocus，动态符号按钮也是 NoFocus；更关键的是，文字面板可见期间心跳会把焦点拉回输入框。QTextEdit 默认 Tab 为输入而非切换焦点，项目未显式改变。导航、触控和 IME 必须分层设计。[E06–E10、P04]
4. **计算器和教学窗口需要独立补齐**：计算器输入及 Enter 求值已实现，但按钮不能 Tab 到达；教学控制器顶层窗口使用 WindowDoesNotAcceptFocus，内部“下一步/暂停/退出”即便是普通 QPushButton 也没有可靠的窗口键盘入口。教学 InputBarrier 又会拦截 KeyPress、Shortcut、ShortcutOverride、InputMethod，新增动作不能绕开它。[E14–E19]
5. **无障碍是部分基础，不是零支持，也不是已经支持 Narrator**：主图标栏、部分设置、恢复页选择器、更新提示和发布卡片已有名称/描述或焦点支持；普通有文字的 Qt 控件可由内建接口提供信息。但图标/颜色/符号语义、工具选中状态、公式槽位、自绘画布对象树和动态播报仍有明显缺口。[E11–E13、E20–E25]
6. **建议先做“统一命令登记 + 显式进入键盘导航 + 非抢焦点的触控编辑”，而非全局钩子扩张或一次重写**。第一阶段可完成常用动作和窗口导航；第二阶段补文字创建与结构化公式槽位；完整自由绘图手势、测量教具和自绘对象语义树另行评估。

## 2. 前置约定、资料和事实边界

已先读取 `D:\MyScreenDraw\docs\agents\domain.md:1-22`。根目录 GLOSSARY.md 和 docs/adr/ 在探索时均不存在，因此没有可引用的相关 ADR，也没有为满足流程创建空文档。遵循 single-context，用现有代码中的“画布、工具栏、文字面板、公式槽、教学控制器、私有练习进程”等名称。

已读取 `D:\MyScreenDraw\docs\agents\issue-tracker.md:1-42`，但本任务不需要实时读取/创建/更新工单，故没有调用 gh、访问 Issue 接口或改变任何工单。后续实现若转为需求/规格，应按该文档进入 GitHub Issues；本报告不是已认领的实现工单，也不宣称已查明当前工单负责人。

既有研究重点：

- `D:\MyScreenDraw\docs\research\myscreendraw-improvement-research-2026-11-02.md:183-193`：软键盘单会话、取消迟到回调、用户主动关闭等约束。
- 同文件 `207-216`：NoFocus 影响键盘及屏幕阅读器；建议触控和无障碍焦点分层、名称/角色/状态/快捷键、Tab 测试和 Narrator 人工检查。
- 同文件 `431-439`：快捷键帮助、可见焦点、Tab、核心动作及 Narrator 名称/状态为 MVP；不要求首版替代所有绘图手势。
- 同文件 `561-568`：演示遥控与 F12 分离，应用级快捷键优先，全局键应显式开启。

**本报告的细化与修正**：继承上述方向，但不照抄旧行号或旧测试通过数；强调心跳抢焦点、Tab 默认行为、多顶层窗口、教学屏障及 PyQt 绑定可用性。原研究的“用 event filter 保持 IME 焦点”不能实现为对所有 FocusOut 都抢回焦点，否则正好破坏键盘导航和其他应用输入。

### 2.1 静态盘点

数量保留首次 21:56:41 盘点，不把随后其他任务新增控件混入本次覆盖率判断。盘点范围：仓库 Python 文件，排除 tests/、tools/、scripts/；对下列表达式计数，数量是**匹配源码行数**，不是实际运行控件数，也不是无障碍缺陷数。

| 表达式/接口 | 快照盘点 | 解释 |
| --- | ---: | --- |
| QPushButton 构造 | 137 | 含循环中的单处构造，运行实例数不同 |
| QToolButton 构造 | 12 | 含主栏、页面条等 |
| setAccessibleName | 13 | 含同一控件的动态刷新，不能解释为 13 个已覆盖控件 |
| setAccessibleDescription | 1 | 更新提示同步，可能作用于多实例 |
| setBuddy | 4 | 语言、缩放、配色、笔默认值等已有局部标签关系 |
| setTabOrder | 0 | 没有显式声明；不意味着 Qt 完全没有默认焦点链 |
| QShortcut 实例、setShortcut、setShortcuts | 0 | 教学代码提到类名只是屏障注释，不是注册 |
| QAccessible 自定义接口/工厂/事件 | 未找到 | 标准 Qt 控件仍可有内建接口；不能据此断言屏幕阅读器完全不可用 |

快照中的主要缺口也能在 HEAD 定位到：F12 回调、文字面板 NoFocus、输入重聚焦、非经典主题焦点环、教学控制器拒绝焦点和 InputBarrier。因此它们不是仅由当前并行新增任务造成。dialog_presentation.py、toolbar_layout.py 是未跟踪 WIP，不能作为正式发布能力。报告引用行号均属于工作区快照，而非 tag 的行号。

## 3. 源码证据索引（绝对路径 + 行号）

| ID | 证据 | 源码事实 |
| --- | --- | --- |
| E01 | `D:\MyScreenDraw\main.py:9984`、`10283-10286`、`11503-11522` | background_requested 以 QueuedConnection 进入 UI 线程；运行上下文及环境开关决定是否创建 pynput Listener；普通 F12 发信号后返回 False；F12 是收起，不是退出或恢复切换 |
| E02 | `D:\MyScreenDraw\main.py:18141-18142`；`D:\MyScreenDraw\app_lifecycle.py:565`、`1062-1081` | 关闭/退出时有 listener.stop；全仓 listener 搜索没有发现恢复时新建/重启路径；收起时可结束文字编辑 |
| E03 | `D:\MyScreenDraw\app_lifecycle.py:245-272` | 托盘显示/隐藏、设置、重启、退出使用 QAction；此段无快捷键设置 |
| E04 | `D:\MyScreenDraw\calculator_panel.py:57-76`、`148-168`、`980-985` | QLineEdit 原生键处理、粘贴前准备、IME 提交前准备；Enter 连接 commit_expression；Esc 发 hide_requested；复制下拉菜单有 QAction，但无快捷键设置 |
| E05 | `D:\MyScreenDraw\main.py:3446-3465`、`9397-9413` | 画布顶层拒绝焦点；文字和公式通过真正的 QTextEdit 接收输入并同步画布，不是画布直接收键盘字符 |
| E06 | `D:\MyScreenDraw\main.py:16875-16921`、`16972-16987` | 打开文字面板自动请求软键盘、重排后聚焦；关闭文字面板停定时器并 hide 软键盘；面板除 text_input 全部 NoFocus |
| E07 | `D:\MyScreenDraw\main.py:17054-17087`、`17089-17103` | 动态符号按钮 NoFocus；切组/插入符号后明确回焦点；符号组切换会 deleteLater 旧按钮 |
| E08 | `D:\MyScreenDraw\main.py:15027-15032`、`17105-17151` | 文字面板可见且输入失焦就重聚焦；回焦点包含 activateWindow、setFocus、processEvents，带重入保护；没有“用户正在键盘导航”的区分 |
| E09 | `D:\MyScreenDraw\main.py:9546-9609` | 公式截获 Backspace/Delete/Enter/方向/Home/End/可打印字符；预编辑期间避免原始字符重复插入，IME commitString 单独进入公式；Esc 结束文字编辑；失焦清空 composing |
| E10 | `D:\MyScreenDraw\main.py:9451-9472`、`9525-9543`；`D:\MyScreenDraw\formula.py:535-549` | 公式编辑器只投影当前槽位，结构为单字符占位；原生粘贴等改变文档后以画布还原，不能当作完整结构编辑/粘贴已支持 |
| E11 | `D:\MyScreenDraw\main.py:10669-10697`、`10824-10843` | 主图标栏有本地化 accessibleName，enabled 随经典按钮同步；工具活动状态主要用 objectName/QSS 投影，不是该段的 checked 状态 |
| E12 | `D:\MyScreenDraw\toolbar_windows.py:55-83`、`113-149`；`D:\MyScreenDraw\main.py:10939-10954` | LOGO 按钮只有图标/tooltip，该段没有明确 accessibleName；拖动过滤器处理鼠标而非键盘；页面新建“+”、计数“1/1”依赖符号/数字文字 |
| E13 | `D:\MyScreenDraw\main.py:9612-9649`、`10474-10482` | 非经典配色给按钮绘制独立焦点环；经典配色直接跳过该环；该覆盖不等于所有窗口、全部主题的焦点可见已验收 |
| E14 | `D:\MyScreenDraw\calculator_panel.py:204-218`、`288-313`、`382-417` | QPushButton/QToolButton 全部 NoFocus；输入、下拉和历史搜索仍有标准控件；数字/复制/历史二级操作不能因此认定键盘可达 |
| E15 | `D:\MyScreenDraw\main.py:16834-16855`、`17318-17354` | 浮动工具窗口是独立 QWidget，显示不自动激活；标题由 QLabel 表示，通用关闭键是“×”；计算器 hide_requested 连到实际工具窗口 hide |
| E16 | `D:\MyScreenDraw\teaching\widgets.py:470-476`、`509-516` | 教学控制器拒绝顶层焦点，但内部提供 previous/next/pause/skip/retry/exit 六个按钮 |
| E17 | `D:\MyScreenDraw\teaching\widgets.py:665-713`、`785-814` | InputBarrier 是应用本地、显式窗口归属的输入过滤器；包括 KeyPress/KeyRelease/Shortcut/ShortcutOverride/InputMethod；只放行目标/控制器及其关联菜单，禁止输入会 accept 并吞掉 |
| E18 | `D:\MyScreenDraw\teaching\application.py:1386-1418` | 教学 readiness 检查焦点编辑器、文字面板、模态窗口等；composition_active=False 通过整个编辑会话保守阻止激活，不等于没有 IME 风险 |
| E19 | `D:\MyScreenDraw\teaching\welcome.py:19-43`、`87-95`；`D:\MyScreenDraw\teaching\hint_widget.py:151-194` | 欢迎/上下文提示为非模态 Tool，不自动激活，有文字按钮；未找到显式 Tab 顺序/键盘聚焦入口 |
| E20 | `D:\MyScreenDraw\main.py:14001-14032`、`14194`、`14490-14495` | 部分设置已有名称/buddy；更新可用状态写入父按钮 accessibleDescription，而非只画红点 |
| E21 | `D:\MyScreenDraw\pen_defaults.py:287-306`；`D:\MyScreenDraw\recovery_dialog.py:53-89` | 部分笔设置有名称/buddy；恢复页选择器有名称；恢复按钮最初禁用，默认按钮是“暂不恢复” |
| E22 | `D:\MyScreenDraw\release_notice.py:80-89`、`164-167` | 发布卡片关闭按钮有明确 accessibleName、StrongFocus、非默认按钮及 focus 样式，是可复用的正面样例 |
| E23 | `D:\MyScreenDraw\main.py:4806-4841`、`5155-5173`、`5335-5364`、`13125-13132`；`D:\MyScreenDraw\formula.py:68-76` | 文本工具只切工具；正常新建需拖拽框；公式结构进入首槽，点击命中切槽，槽结构已定义；未找到按键遍历槽位入口 |
| E24 | `D:\MyScreenDraw\main.py:16339-16351`、`17670-17689`；`D:\MyScreenDraw\dialog_presentation.py:33-65` | 未保存确认已有 Cancel 默认/Esc；点名投影任意按键即关闭；WIP 弹窗呈现层改为无边框，不专门处理键盘，文件/颜色原生选择器排除 |
| E25 | `D:\MyScreenDraw\app_lifecycle.py:1028-1035`；`D:\MyScreenDraw\teaching\targets.py:163-166` | 教学恢复已有归属/可见/启用且非外部焦点条件下恢复焦点；targets 过滤器用于追踪，不是快捷键路由 |
| E26 | `D:\MyScreenDraw\toolbar_layout.py:220-235` | WIP 工具栏预览按钮 NoFocus，但点击能移除项目；不是纯展示，需查其列表控件能否提供等价键盘操作 |
| E27 | `D:\MyScreenDraw\main.py:9354-9372`；`D:\MyScreenDraw\i18n.py:395` | Shift/Ctrl 与指针/滚轮配合改变聚光灯、直尺尺寸等；这属于混合手势，不是纯键盘替代 |

## 4. 现有全局、局部按键和冲突矩阵

### 4.1 全局快捷键

**已实现**：正常宿主在 global_keyboard 为真且 MYSCREENDRAW_NO_KEYBOARD 不等于 1 时启动监听；私有练习不拥有全局监听，见 `D:\MyScreenDraw\runtime_paths.py:249-251`。F12 发送 queued 信号，调用收起业务入口。教学宿主挂起时另有 F12 路由。[E01]

**风险**：

- 普通回调的 False 是**停止监听**，不是“吞掉 F12”，见 P01；创建 Listener 时也没有传 suppress=True。外部应用仍可能收到 F12，例如开发者工具或演示软件动作，不能宣称独占该键。
- 未检查当前前台是否本应用，也未限制修饰键或做按下/释放去抖。教学分支和普通分支返回值不一致，需分别验证重复按压、长按和恢复。
- F12 是单向收起，不是“F12 再按恢复”；恢复/真正退出经托盘，参见 `D:\MyScreenDraw\README.md:112`。后台状态不能指望 Qt ApplicationShortcut 自动响应（需要本应用窗口处于活动状态）。
- 建议先修既有监听生命周期并确认产品语义，再考虑可关闭/可重绑的**可选**全局键。不新增全局数字键、空格、方向键或字母工具键。

### 4.2 局部键、Qt 默认行为和手势

| 场景 | 已实现/继承的行为 | 冲突及边界 |
| --- | --- | --- |
| 纯文字 QTextEdit | 原生文本编辑/IME；文本变化同步画布；Esc 结束编辑 [E09、E10] | Ctrl+C/V/Z/Y/A 应先属于编辑器；不要触发画布 Undo/Redo/SelectAll。未显式 setTabChangesFocus，Tab 依 Qt 默认可能输入制表符；不能宣称已有面板 Tab 导航 |
| 公式当前槽 | Backspace、Delete；左右/Home/End，上下委托一行投影；IME 提交；Enter 被吞掉 [E09] | 方向键不能同时翻页；上下不是分子/分母导航；Ctrl+V 的原生文档改动可能被镜像还原；结构复制不是纯文本槽位复制，需专门契约 [E10、E23] |
| 计算器 | QLineEdit 文本/粘贴/IME；Enter 求值；Esc 请求隐藏 [E04] | 导航至输入/下拉不代表能求全部模式、复制、历史召回；面板关闭需归还来源焦点。统计等页不能未经验证套用“Enter 总是计算” |
| 工具栏/页面条 | 按钮 clicked 连接业务入口，主栏有名称 [E11、E12] | 未定义快捷键、跨窗口循环和显式 Tab 顺序；重排/隐藏后焦点可能悬空；纯数字页码没有“页列表，第 x/y 页”含义 |
| QMenu/托盘 | Qt 菜单及 QAction [E03、E04] | 可依赖标准菜单导航，但系统托盘到达方式、菜单位置和 Narrator 需人工检查；不能注册同一动作到每个菜单造成快捷键重复 |
| 模态弹窗 | 原生 QDialog/QMessageBox 及已有默认/Cancel/Esc [E21、E24] | 应先让弹窗处理 Enter/Esc/Tab；禁用父文档命令。无边框后需要明确关闭键、窗口标题和回焦点；不要让 Esc 同时关弹窗、结束编辑又收起主界面 |
| 教学中心/欢迎/提示 | 普通文字按钮、搜索/过滤等标准控件；欢迎不自动激活 [E19] | 自动提示不能抢输入焦点；用户应能显式“转到提示/教学中心”；教学中心搜索 Ctrl+A 等不应影响画布 |
| 教学控制器/练习 | 屏障按目标归属放行；六个控制器动作 [E16、E17] | 控制器本身拒绝焦点；动作父对象若挂到全局 panel，屏障可能吞掉 ShortcutOverride，或不经屏障直接调用而绕过教学授权；必须增加合法入口并验证归属 |
| 点名投影 | 收到任意键即关闭 [E24] | Tab、箭头、修饰键和阅读器发键也可能关闭；建议仅 Esc/明确关闭操作，且不顺带改学生名单等业务 |
| 测量/聚光灯 | Ctrl/Shift+滚轮或 Shift 手势 [E27] | 仍依赖指针命中，不能算纯键盘完成。首版不替代全部手势；后续需数值属性和对象选择入口 |

## 5. 无障碍、焦点及软键盘专项判断

### 5.1 名称、描述、角色和状态

**已实现的可利用基础**：主栏名称随经典按钮文案更新，enabled 已同步；设置 buddy 与名称；更新 available 描述；恢复 Cancel 默认；发布卡片“关闭”语义与焦点环。这些应保留而不是统一抹掉。[E11、E20–E22]

**建议补齐**：

- LOGO：“显示/收起工具栏”；“+”：“新建白板页”；页计数：“打开页面列表，第 x 页，共 y 页”；通用“×”：“关闭计算器/文字面板/设置”；颜色块：“红色，#…”，必要时加当前选中含义；“▾”：“复制选项”。符号按钮区分“减号”“乘号”“分数”“根号/上下标”等，不依赖 Unicode 的默认发音。[E07、E12、E15]
- 对有清晰文字的普通 QPushButton，无需机械重复 name；优先空/符号控件、标签未关联的输入框。Description 解释用途与快捷键，不堆入整段界面说明。名称/描述都走 i18n。
- 工具选中状态不要只靠 objectName、颜色和图标。可用真实 checkable/checked、互斥 QActionGroup 或显式 accessible 状态；必须和现有 set_tool/状态投影一致，不能因按钮自动 toggle 就错误改变业务模式。[E11]
- 页面变化、计算结果/错误、公式“分母槽/上标槽”、教学步骤需要能读到的文本。先增加标准 QLabel/编辑字段或对象列表及关联语义；对动态播报使用平台支持的 Qt 无障碍事件方案，做去重，不能在每 500ms 心跳刷 name 或播报。
- 非交互绘制叠层保持 NoFocus 是正确的，例如 `_ColorSchemeFocusRing`、动画覆盖层、教学 HighlightOverlay（`D:\MyScreenDraw\teaching\widgets.py:635-650`）；不要为了计数把装饰层放进 Tab 链。

### 5.2 Tab 顺序与焦点恢复

默认 Qt Tab 链是已有基础；**没有 setTabOrder 不等于没有 Tab**。但当前存在多顶层 Tool 窗口，setTabOrder 不能跨独立顶层窗口建立全应用循环；窗口所有者的 Win32 层级也不是 Qt 焦点链。[E05、E15]

建议每个交互窗口提供：稳定初始焦点、逻辑 Tab/Shift+Tab、禁用/隐藏控件跳过、退出回焦点。参考链：

- 工具栏：LOGO/展开入口 → 当前可见工具 →撤销/重做 →白板 →设置/关闭；顺序随用户布局的**实际可见顺序**重建。
- 文字面板：文字字段 →符号组 →当前符号 →编辑动作 →关闭。组切换删除控件时，把焦点放到新组首项或原组入口，不留在 deleteLater 对象上。
- 计算器：模式 →表达式/当前模式输入 →计算/复制 →历史开关/搜索/列表/动作 →设置/关闭；隐藏页面不参加遍历。
- 弹窗：正文/当前必填字段 →安全默认动作 →其他动作；关闭后恢复来源控件；来源已隐藏/销毁时回到可见工具栏/命令面板。

跨窗口用显式“下一个交互区域”入口（候选 F6/Shift+F6），而非把 Tab 劫持为跨窗；区域是工具栏、打开的子面板、页列表、文字/计算器、教学控制器。自动欢迎/提示不抢焦点，但可由该入口主动进入。回焦点沿用教学恢复已有的归属、可见/启用、非外部应用焦点保护。[E25]

### 5.3 IME 与软键盘会话

现有代码已解决若干触屏问题：真实编辑字段、组字标志、按键与 commitString 分流、回焦点早退和重入保护、取消迟到软键盘调用、只保留首个可见后端。不能为了快捷键删掉这些行为。[E05–E10]

主要冲突：

1. 打开文本总是 `_request_keyboard()`，实体键盘用户没有显式“只用实体键盘”的路径。[E06]
2. 心跳的“编辑器必须始终有焦点”会和 Tab、模态框、计算器、阅读器导航和外部应用输入竞争。回焦点循环还会 processEvents，应避免新增每次 FocusOut 都调用的过滤器。[E08]
3. setFocus 会使 IME 预编辑取消；“锁定 IME”不能成为永久键盘陷阱。组字期间应让候选窗先处理 Enter/Esc；用户明确移出编辑区域时，按产品契约提交或取消并能继续导航，不能永久拒绝 Tab。[E09]
4. 当前 soft keyboard `enforce_single` 会关闭非 keeper 后端，hide 会关闭所有识别到的可见后端，不仅检查本次创建的进程：`D:\MyScreenDraw\touch_keyboard.py:435-489`、`531-546`。如果键盘由用户或另一应用预先打开，关闭文字面板可能收掉用户的辅助工具。这是所有权风险，不是本次已观察到的跨应用故障。

建议把状态细化为“编辑输入/键盘导航/模态暂停/外部应用活动”与“组字中/未组字”，并记录打开面板前的软键盘可见状态及本次会话的请求/借用关系。触控按钮可保持 TabFocus（可 Tab、不因鼠标点击抢焦点）或触控路径的 NoFocus；键盘显式导航不能被心跳抢回。自动软键盘由用户策略决定，显式按钮仍可调起；关闭时不误关借用键盘。此处仅提出键盘会话契约，不修改课堂配置档案或现有配置格式。

### 5.4 屏幕阅读器：本次不能证明的部分

Qt 标准控件已有无障碍接口，不能以未调用 QAccessible 为由宣称无支持。相反，自绘画布上的笔迹、图形、公式节点和测量教具目前没有找到独立可访问对象树/动作接口；QTextEdit 的当前槽位镜像也不是整棵公式树。[E05、E10、E23]

**重要实施可行性提醒**：既有研究提出的“Qt accessibility 接口单测”需要先验证 Python 绑定。只读查看本机 PyQt6 6.11.0 的 `<user-profile>\AppData\Local\Programs\Python\Python311\Lib\site-packages\PyQt6\QtGui.pyi` 与 QtWidgets.pyi，未发现 QAccessible 类声明；QtWidgets.pyi 有 QWidget 的 accessible 属性。此为类型声明静态结果，不是运行时 API 缺失的最终证明。

所以自动测试可先断言 QWidget accessibleName/Description、focusPolicy、checked/enabled 和焦点链；不要直接写未经确认的 `from PyQt6.QtGui import QAccessible`。需要 role/state/event/tree 的真实断言时，后续单独验证绑定可用性，采用隔离进程的原生辅助探针或 Windows 无障碍树检查。**不因此切换到 PySide、不展开 Qt 打包改动**。Narrator 是否读到名称、状态、动态结果及公式位置，必须留给授权后的 Windows 实机测试。

## 6. 风险及优先级

| 优先级 | 风险 | 可验证的改进方向 |
| --- | --- | --- |
| P1 | F12 False 停止监听，后台后再次不可用；与其他程序 F12 冲突 [E01、E02] | 使用真实 pynput 回调包装契约验证两次按压；UI 操作仍 queued；不要把 False 当 suppress。显式全局键策略与应用键分离 |
| P1 | 文字 NoFocus + 心跳回焦点造成导航不可达；盲改可能取消 IME [E06–E09] | 导航原因/模式可识别；触控点击不抢焦点，明确 Tab 不被拉回；组字退出有清晰提交/取消规则 |
| P1 | QAction 默认 WindowShortcut 对独立浮窗不生效；重复 ApplicationShortcut 触发冲突 [E03、E15、P02、P03] | 单一登记，按实际窗口范围启用；快捷键碰撞校验，不每个窗口建一份同键 |
| P1 | 文本/计算器/公式/菜单的 Ctrl+Z、Delete、Enter、Esc 被文档动作抢走 [E04、E09、E10] | 编辑器/IME/模态/菜单优先；文档动作只在明确上下文启用；每次按键只产生一个业务动作 |
| P1 | 教学控制器无焦点；快捷键父对象与屏障 allowlist 不一致 [E16–E18] | 键盘入口能合法到达控制器；依据接收窗口和允许目标路由，不直接绕过 InputBarrier |
| P1 | 辅助键盘借用/拥有未分清，收尾误关用户键盘 [E06、软键盘源码] | 会话 ownership 和 cancel 边界测试，关闭借用键盘行为由产品明确 |
| P2 | 工具状态仅视觉表示；符号/颜色控件语义不足，动态结果无可靠播报 [E11、E12、E20] | 优先真实标准状态/稳定名称；动态播报去重；Narrator 实机走查 |
| P2 | 多窗、隐藏/禁用/销毁按钮后焦点丢失；点名投影任意键关闭 [E07、E24] | 每窗初始/返回焦点；动态焦点修复；点名关闭限定动作 |
| P2 | “切换文字工具”仍需要拖拽新建；“公式输入可用”不等于槽导航可用 [E23] | 独立默认位置/数值定位创建文字入口；公式槽结构遍历；不伪造纯键盘完整工作流 |
| P2 | 宣称“有 accessibleName/测试文件”就等于支持屏幕阅读器 | 绑定属性单测 + Windows 无障碍树 + Narrator 人工检查三层证据分开 |

## 7. 渐进实施方案（均为建议，未实现）

### 7.1 三种路线比较

| 路线 | 优点 | 代价/风险 | 结论 |
| --- | --- | --- | --- |
| A. 每个窗口零散 QShortcut，所有控件一律 StrongFocus | 初期代码少 | 窗口作用域、重复键、焦点/IME/教学屏障不可控，容易修此坏彼 | 不推荐 |
| B. 统一命令登记 + 局部策略 + 显式区域导航 | 可复用已有业务入口；支持多窗、帮助、状态与去重；兼容触控 | 需先明确所有权、输入上下文、焦点模式；逐步接入 | **推荐** |
| C. 画布/工具栏全面改成新对象树/新窗口架构 | 长期可覆盖完整对象级操作 | 牵涉层叠、触控、教学、IME 大面积变化，超出本次 MVP | 暂缓；只对必要自绘语义局部深化 |

### 7.2 命令登记和路由契约

以现有业务 handler 为执行入口，不模拟鼠标、不发送系统按键，也不重写保存/日志/发布/课堂档案业务。主栏动作映射已提供动作键与 handler 基础：`D:\MyScreenDraw\main.py:10502-10523`；撤销/重做状态由 `D:\MyScreenDraw\main.py:13659-13670` 投影。

建议最小命令描述：稳定 command_id、本地化标题/简要说明、候选键、适用上下文、can_execute、执行 handler、状态、是否允许自动重复。QAction 用于菜单/工具栏/状态统一；必要的纯导航用 QShortcut。工具状态实际由画布决定，再回投 QAction/按钮，避免两份状态源。

路由优先级应是：

1. 外部应用活动：Qt 文档快捷键不处理；只保留明确启用的既有全局命令契约。
2. 系统菜单、模态窗口、IME 候选及原生文本编辑按键优先。
3. 当前计算器/公式/文本专属动作。
4. 教学策略检查“接收窗口、目标控件、关联菜单、私有练习归属”；不允许就拒绝执行。
5. 其余文档/工具动作依据 enabled、当前模式、正在进行的手势等前置条件执行一次。

不宜只写一个无条件 ApplicationShortcut；Qt 文档规定它在任一本应用窗口活动时可触发，计算器、欢迎和模态框也属于窗口。WindowShortcut/WidgetWithChildrenShortcut 又不能自动跨独立顶层 Tool 窗口。若使用单份 ApplicationShortcut 覆盖多窗，必须随输入上下文及时禁用冲突动作（编辑器是否接收 ShortcutOverride 需测试），并在执行前再次校验；不要只在 triggered 中发现不该执行才丢弃，导致原生按键已被吞掉。

eventFilter 只做输入上下文/导航意图/ShortcutOverride 的明确仲裁，不做 OS 全局监听，不无条件 swallow 全部 KeyPress，不对 FocusOut 永久抢焦点。不从全局监听线程直接调用 QWidget。

### 7.3 分阶段交付

| 阶段 | 建议范围 | 退出条件 |
| --- | --- | --- |
| S0：冻结契约和最小回归 | 明确 F12 是收起、是否可选全局、监听生命周期；建立输入上下文/权限矩阵和键位保留表 | 确认单次/长按/再次恢复语义；命令无重复注册；Qt/PyQt 无障碍测试路径可行 |
| S1：核心动作与帮助 | 统一登记常用切工具、撤销/重做、白板翻页、新页、已有保存/打开、设置/恢复/退出入口；F1 帮助/命令面板；清晰名称和 checked/enabled | 允许上下文的核心命令测试通过（完整十步待 S2）；无侵入文本/IME/模态/菜单/外部应用；不增加破坏性单字母/Delete 默认动作 |
| S2：焦点与浮窗 | 每窗 Tab/Shift+Tab、区域切换、初始/返回焦点；文字 touch/key 分层；计算器按钮和历史可达；最小既有文字/公式对象列表入口；教学控制器合法聚焦入口 | 核心十步（既有对象范围）可执行；导航焦点跨多次心跳不被拉回；动态隐藏/删除后有后继；触控/IME/软键盘回归不退化 |
| S3：文字/公式闭环 | 默认位置/数值位置新建文字；显式符号面板；分子/分母/上下标等槽导航、当前槽说明；明确定义公式复制粘贴和撤销 | 纯键盘创建文本和分数，不需要画布点选；结构/历史/IME一致；不能只通过调用内部函数伪造用户完成 |
| S4：屏幕阅读器与扩展 | Narrator 名称/状态/动态结果验收；自绘画布以可操作对象列表先提供文本/图形/页面选择及属性，再评估完整自定义树 | Windows 可访问树与 Narrator 有明确记录；未覆盖自由绘图/测量手势如实标注 |

实现前应形成明确决策并按项目流程在 Issue/必要 ADR 记录“键盘入口、全局策略、焦点原因、公式槽键位”。当前没有 ADR 与建议冲突；这不构成绕过评审的批准。

### 7.4 候选键位（不是现有实现，不是已批准最终绑定）

| 动作 | 候选 | 作用域/排除 |
| --- | --- | --- |
| 帮助/命令列表 | F1 | 本应用；模态框存在时仅提供上下文帮助或不处理，不打开抢焦点窗口 |
| 下/上一交互区域 | F6 / Shift+F6 | 本应用；不跨到外部应用；组字按明确退出契约处理 |
| 工具入口 | 命令面板，或无编辑态的 Ctrl+Alt+数字 | 后者有 AltGr/IME/本地布局冲突，须通过矩阵后再开放；首版不绑定裸字母 |
| 撤销/重做 | Ctrl+Z / Ctrl+Y（可评估 Ctrl+Shift+Z） | 用 QKeySequence StandardKey/平台绑定；编辑器获得相应原生操作时文档动作禁用 |
| 保存/打开 | Ctrl+S / Ctrl+O | 调用现有业务；模态/教学禁止态/进行中的操作拒绝；不重新实现保存 |
| 上/下一白板页 | Ctrl+PageUp / Ctrl+PageDown | 只在白板且不在编辑器、计算器、菜单、模态/教学禁区时；不绑定裸方向键 |
| 新建白板页 | Ctrl+Shift+N | 白板文档上下文；不要把 Ctrl+N 默认为清空或新项目 |
| 编辑完成/关闭当前面板 | Ctrl+Enter / Esc（按上下文区分） | IME 先处理；Escape 每次最多关闭一层；普通 Enter 保留换行/计算，公式 Enter 保留现有无换行语义 |
| 公式下/上一槽 | 独立公式导航命令，候选 Ctrl+Tab / Ctrl+Shift+Tab | 需避免 Tab 导航和系统文本行为冲突；应有菜单等价入口和槽名播报，最终键位另决策 |
| 收起 | 既有 F12 | 不冒称切换恢复；真正退出从可达退出命令进入确认，不能与收起混同 |

快捷键文本在帮助中以本地平台格式展示；重绑定/重复键检测使用稳定格式，不用本地化显示字符串作为身份。八语言名称不能改变 command_id；同屏按钮、菜单、帮助显示一致。首版可不提供用户重绑定 UI，但应具备注册冲突断言。

## 8. 验收与测试清单（拟议，全部未在本次执行）

### 8.1 自动/离屏层

未来执行须沿用隔离规则：`D:\MyScreenDraw\docs\testing.md:7-35`、`165-167`。设置 offscreen、禁止全局键盘监听、使用临时用户数据；不得运行实屏驱动冒充自动单元测试。本任务只列计划，没有设置环境或运行 pytest。

| ID | 场景及步骤 | 必须验证的断言 |
| --- | --- | --- |
| K01 | 以实际 pynput 回调包装或忠实 contract fixture 包装 on_global_key_press，普通 F12→恢复→F12；另测教学挂起分支 | 回调不得以停止监听的方式处理普通收起；两次各发一次请求；UI handler 使用 queued；停止只在明确关闭；不能只直接调用方法并忽略 False |
| K02 | 长按/重复/修饰 F12；关闭后残留回调；创建练习上下文 | 按语义去抖；不多次转后台；退出后不调用销毁窗口；练习不安装系统监听。外部应用是否收到键留给原生层 |
| K03 | 注册两相同键、不同上下文；重复构建/打开关闭窗口 | 拒绝同一有效作用域冲突或给出明确处理；命令单实例；QShortcut ambiguous 不能任意执行；销毁解绑 |
| K04 | 工具栏、子面板、文字、计算器、教学中心分别成为活动窗口 | 文档快捷键只在许可上下文生效；独立顶层窗口不因默认 WindowShortcut 漏掉或多触发 |
| K05 | 文本/计算器/教学搜索中 Ctrl+A/C/V/X/Z/Y，公式当前槽粘贴 | 原生编辑器动作优先；画布页数、对象、历史不意外改变；公式粘贴按确定的结构/文本契约，不“输入后被镜像还原却报告成功” |
| K06 | 菜单、下拉、模态确认打开时 Enter/Esc/Tab/方向键 | 不执行父文档动作；取消默认保持；Esc 一次只结束最内层；方向只操纵当前菜单/列表/候选 |
| K07 | 每个窗口正向/逆向完整遍历，含禁用/隐藏/折叠/删除控件 | 与产品清单一致，所有交互控件可达且无装饰层；窗口内循环可退出；动态重建后焦点落在有效对象 |
| K08 | 文字面板从输入 Tab 到符号/完成；跨两次以上心跳和软键盘复查定时器 | 显式导航焦点不被 _refocus_input 抢回；关闭回到来源；触控点击仍保持输入焦点。需要实际驱动事件循环，不能只断言 focusPolicy |
| K09 | QTextEdit 输入 Tab、Shift+Tab、换行，键盘导航模式与普通文本输入模式分别测 | Tab 的输入/导航政策明确；Shift+Tab 可逆向退出；文本字符不意外丢失；若保留制表符须有可达替代插入入口 |
| K10 | 构造 QInputMethodEvent：中文预编辑→提交；组字 Enter/Esc；随后明确导航、关闭/重开面板 | 单次提交、不混入拼音；预编辑按合同提交/取消；不永久焦点陷阱；_composing 在失焦/关闭后正确恢复 |
| K11 | mock TabTip/osk 可见状态：借用既有键盘、连续请求、迟到第二后端、用户主动关闭、面板关闭 | 不重复启动/切换；迟到回调不重新弹出；只关闭合同允许的会话键盘；借用状态保留；实体键盘策略不自动请求 |
| K12 | 计算器五模式、历史开关/搜索/过滤/召回/复制/设置/关闭全部键盘操作 | 隐藏页不进链；输入、提交、复制结果、历史动作可达；Esc 一次隐藏实际浮窗；计算结果和错误有可访问文本 |
| K13 | 教学屏障 policies/target/controller/menu；允许目标与禁止目标分别发按键/ShortcutOverride | 许可动作生效一次；禁止动作不改变宿主/练习数据；父对象符合窗口归属；控制器可达；不放开整个工具栏绕过屏障 |
| K14 | 自动欢迎/上下文提示显示；随后显式区域导航/教学中心进入、关闭/恢复 | 自动显示不夺取编辑/外部焦点；用户能主动到达并关闭；来源销毁时有 fallback；练习退出不激活外部应用 |
| K15 | 名称、description、buddy、enabled、checked 的控件清单；语言/工具/页变化 | 图标/符号控件有语义，不只“×/+”；活动工具 checked 与画布一致；八语言更新后不遗留旧名称；动态变化不按心跳重复通知 |
| K16 | 文字默认位置创建；公式建分数、进分子/分母、嵌套上下标，前后槽循环 | 无鼠标路径；槽路径稳定且能返回根；空/嵌套槽不丢失；撤销/重做及复制粘贴遵守结构契约；教学事件不重复 |

现有回归入口可复用但**本次没有读取其测试逻辑或执行，不能据文件名宣称覆盖**：`D:\MyScreenDraw\tests\test_keyboard_delivery.py`、`D:\MyScreenDraw\tests\test_keyboard_sessions.py`、`D:\MyScreenDraw\tests\test_touch_keyboard.py`、`D:\MyScreenDraw\tests\test_text_workflow.py`、`D:\MyScreenDraw\tests\test_formula.py`、`D:\MyScreenDraw\tests\test_calculator_panel.py`、`D:\MyScreenDraw\tests\test_color_schemes.py`、`D:\MyScreenDraw\tests\test_teaching_widgets.py`、`D:\MyScreenDraw\tests\test_teaching_targets.py` 及对应 test_teaching_*。以后添加上述断言时再核对其真实覆盖范围。

### 8.2 核心十步，仅键盘验收

**预置条件**：授权后的隔离安装/用户数据，合成的多页白板，含一个普通文字框、一个公式框、可撤销的图形；程序正常前台启动。预置夹具不是用户完成计分，禁止用调用内部 handler 代替步骤。S1/S2 的十步不是“全新创建任意绘图”的验收，S3 要另测无鼠标新建文字和分数。

1. 用键盘到达工具栏/命令面板，读到当前模式；进入/退出批注各一次，基础状态一致。
2. 选择笔、橡皮、选择工具各一次；当前工具可见且可读；不要求此步用键盘画自由曲线。
3. 撤销、重做预置对象各一次；空历史时动作禁用；不会把按钮 pressed 当作成功。
4. 进入白板，新建一页，前后翻页；读到页号/总数，页边界不越界。
5. 打开页列表，只用键盘选择既有文字对象的等价入口/对象列表，进入编辑；输入中英文、换行，完成后回到有效来源。（对象入口尚未实现时，此步不通过，不能以测试自动 begin_text_edit 算用户成功。）
6. 打开既有公式对象，输入当前槽；S3 完成后必须再只用键盘从分子移到分母/上标并读到槽名。S1/S2 未覆盖结构导航应明确记为范围外。
7. 打开计算器，输入表达式、Enter 计算、复制结果、切换模式/历史后关闭；编辑区 Ctrl+Z 不触发画布撤销。
8. 调用现有保存入口，操作路径选择/确认，然后进入现有恢复入口、浏览合成预览并取消；不改变保存健康等业务实现。
9. 进入帮助/教学中心，导航及关闭；在隔离练习里到达下一步/暂停/退出，不绕过教学屏障，不改变原宿主文档。
10. F12 收起，通过系统托盘的键盘可达方式恢复后再次 F12；随后经真正退出命令，取消一次确认再保存/退出；收起与退出明确区分。

**通过标准**：不使用鼠标/触控/脚本直接调用业务函数，不借点击截图定位代替 Tab；每步记录初始上下文、按键、焦点目标、可见/可读状态和业务结果。未实现步骤、无法到达对象或设备阻碍均记失败/未测，不缩水为“快捷键能触发方法”。

### 8.3 Windows/Narrator/实体键盘层（未来需明确授权）

- [ ] Win10/Win11，至少普通键盘电脑与触控教学设备；单屏及混合 DPI；100%/175%/200% 缩放。记录实测设备，不用离屏通过替代。
- [ ] 深浅主题、经典与非经典配色、横竖工具栏、八语言：焦点清晰不靠颜色独占，不被浮窗/软键盘遮住；界面没有焦点但“看似已选中”的歧义。
- [ ] Narrator 逐窗口检查 name/role/checked/enabled/focused、页数、公式槽、计算结果/错误、教学步骤、更新提示；可访问树与实际播报分别留证。不会每半秒重复播报。
- [ ] 全局 F12 与外部浏览器/演示软件、托盘导航、恢复后第二次 F12；不得只测进程仍存在；确认外部程序没有收到未释放的输入。
- [ ] 中文/日文/韩文 IME：候选窗 Enter/Esc/数字/方向，文字和公式连续提交；实体键盘与 TabTip/osk 输入分别测，mock InputMethodEvent 不代替 OS 输入法验收。
- [ ] 阅读器操作和软键盘用户预先打开键盘→本应用借用→关闭面板→切外部应用；借用键盘不意外关闭；取消迟到回调和长时间重复编辑不抢外部焦点。
- [ ] 原生文件/颜色选择器、无边框通知及点名投影；Enter/Esc/Tab 不意外确认删除/清空或关闭多层；关闭后回焦点符合预期。
- [ ] 教学控制器窗口能通过键盘进入，InputBarrier 仍只允许合法目标；练习结束恢复原工作和键盘焦点，不抢用户已切换的外部窗口。

## 9. 一手资料及 API 限制

仓库固定 PyQt6/Qt 为 6.11.0：`D:\MyScreenDraw\requirements.lock:15-20`。官方默认 qt-6 URL 本次已指向 6.12，因此另读取 **Qt 6.11** 系列页面；该系列当前页面标为 6.11.3，涉及下述基础契约，6.11.0 的实际绑定仍需后续验证。本次 HTTP 读取成功，不使用浏览器/实屏，不下载依赖或生成缓存文件。

| ID | 一手资料 | 本报告采用的契约 |
| --- | --- | --- |
| P01 | [pynput 键盘监听官方文档](https://pynput.readthedocs.io/en/latest/keyboard.html) | 回调返回 False 停止监听；停止后的线程不可重新 start，需新 Listener 或内部忽略标志；默认 suppress=False |
| P02 | [Qt 6.11 QShortcut](https://doc.qt.io/qt-6.11/qshortcut.html) | 默认 WindowShortcut；autoRepeat 默认 true；activatedAmbiguously 与正常 activated 分开，冲突不能随意执行 |
| P03 | [Qt 6.11 QAction](https://doc.qt.io/qt-6.11/qaction.html) | 默认 WindowShortcut；动作可 checkable/checked、enabled，并用 QActionGroup 表达互斥状态 |
| P04 | [Qt 6.11 QWidget](https://doc.qt.io/qt-6.11/qwidget.html)、[QTextEdit](https://doc.qt.io/qt-6.11/qtextedit.html) | TabFocus/ClickFocus/StrongFocus/NoFocus 含义；普通按钮 name 可来自文字；Description 可回退 tooltip；QTextEdit tabChangesFocus 默认 false |
| P05 | [Qt 6.11 ShortcutContext / WindowType](https://doc.qt.io/qt-6.11/qt.html#ShortcutContext-enum) | ApplicationShortcut 需要本应用某窗口活动；WidgetWithChildren 不涵盖一般独立顶层子窗；WindowDoesNotAcceptFocus 请求窗口系统不给焦点 |
| P06 | [Qt 6.11 Accessibility](https://doc.qt.io/qt-6.11/accessible.html)、[QWidget Accessibility](https://doc.qt.io/qt-6.11/accessible-qwidget.html)、[QAccessible](https://doc.qt.io/qt-6.11/qaccessible.html) | 标准控件可提供接口，自定义对象需补接口/角色/动作/事件；Qt 通过平台 API 提供语义结构；Qt C++ 可用不等于 PyQt 直接暴露全部类 |

本机 pynput 一手源码也确认返回值处理：`<user-profile>\AppData\Local\Programs\Python\Python311\Lib\site-packages\pynput\_util\__init__.py:130-154`，回调 `is False` 时抛 StopException。本报告不启动它。

## 10. 证据快照、复核及交付边界

下面 SHA256 是源码快照标识，不是发布包、签名或验收证明；用来避免并行编辑后的行号被误认为仍是相同版本。后续若修改同一文件，应按新的源码重新定位证据，不直接套用本报告行号。

| 文件（绝对路径） | 快照 SHA256 |
| --- | --- |
| `D:\MyScreenDraw\main.py` | `d160ddb0a4cc6cfeed9436aefeef3d8eb9bd4acef95747ec4557810ca91b83fb` |
| `D:\MyScreenDraw\app_lifecycle.py` | `46dc2323a0e1473549e672e4654b652882bfc2f2138d506659720e482f090bd8` |
| `D:\MyScreenDraw\calculator_panel.py` | `106d92c1a9295dc19fc8fe2466f786fd44eed6734d39699d6daff44d90ad63f9` |
| `D:\MyScreenDraw\toolbar_windows.py` | `1d82ea96b14e79c67167972df9bea9f6e21e6a2bfbb6011a4482de7586597839` |
| `D:\MyScreenDraw\touch_keyboard.py` | `657f78ef444f9ab65206fed12691e4441334bf248bfde197dc79c5c7396de801` |
| `D:\MyScreenDraw\teaching\widgets.py` | `3ef6b2de396efbdf5f941c10e9a0b6cad1ba7f602f435cc34000b6797ee0d790` |
| `D:\MyScreenDraw\dialog_presentation.py` | `b5476fe1145a9ef7dfc54b73fdbee2fdaaefbf80a64fe1e723f0712e72b788a55` |
| `D:\MyScreenDraw\toolbar_layout.py` | `4df23a998b616ac2f3cc34019e022089adb81712f5e52ccf888245e60319f932` |

交付复核发现并行任务已修改 main.py / app_lifecycle.py。已逐段确认本文 34 处 main.py 引用及 4 处 app_lifecycle.py 引用的源片段仍一致，并重定位行号、更新上表哈希；没有回退、复制或修改其他任务的代码。后续继续并行编辑仍可能移动行号，应以记录的源码哈希和语义重新定位。

本次完成的是：前置约定和旧研究读取、源码路由/焦点/可访问性静态调查、HEAD 与 WIP 层级区分、Qt/pynput 一手契约核对，以及本中文报告。没有生产实现、测试新增或动态验收；报告中没有复制访问凭据或签名秘密，也没有使用这些秘密的位置作为绕过平台限制的方案。
最终只读复核：main.py 在引用刷新后又发生并行变更；本文 34 处主文件引文的代码片段仍可完整定位、未见这些引文片段的语义改写。为不追逐其他任务持续改动，行号与哈希固定于上述 22:10:43 证据版本；阅读更新后的工作区时需按语义重新定位。本报告未对并行代码作任何写入。
