# ClassIsland 课堂守护只读调研

日期：2026-11-14（Asia/Shanghai）
类型：**调研与建议，不是实施、接口联调或安全认证**
范围：MyScreenDraw 接入 ClassIsland 档案／课表／状态，用于课前自检、课间防误触、课后防拖堂。

## 0. 简洁结论

1. **可接入，不需要先改 ClassIsland 档案。** 本机是 **2.1.0.1**，源码提交 `15273f82c9d2d55929df83b5fb806e68ee4547c0`；官方稳定版同为 2.1.0.1，最近预发布为 **2.1.2.0**。官方已有 .NET IPC 课程／档案服务和四类通知，不应编造 HTTP 接口。[V1–V4][C1–C5]
2. **推荐先只读状态与提醒，再做教师显式开启的应用内防误触。** 使用官方 IPC 的受限适配器，Python 不直接假定 QLocalSocket 能读懂 dotnetCampus.Ipc 协议。插件可作为更完整快照与时钟信息的可选路线，不是首版必需。[C1][C12]
3. **“下课通知”不是每节课结束的保证。** 本地 OnBreakingTime 表示进入课间类型时间段；连续课、漏填课间、启动／切档案／时钟跳变都可能漏报或造成不适合直接执行动作的通知。OnBreakingTimeLeftTime 按下一课间开始计算，未必是当前课程 EndTime。[C6][C7]
4. **后台不是锁定，ceiling 不是权限系统。** 托盘／重复启动能恢复界面，后台设置可打开，隐藏还会暂停自动保存计时；现有 ClassIsland ceiling 只管理自家窗口层级。[M1–M5]
5. **防拖堂只能温和提醒、允许延期，不强制退出或清空文档。** 防误触只限制本程序编辑；明确保留教师解锁、保存、正常退出与紧急停用。共享账号下不承诺防恶意学生，不锁屏、不拦全局输入、不绕过学校／Windows 安全策略。[建议]

## 1. 方法、范围和证据边界

### 1.1 本次执行的只读调查

- 已先读 `D:/MyScreenDraw/AGENTS.md`、`D:/MyScreenDraw/docs/agents/domain.md`。领域规则要求检查术语表和 ADR；本次检查时 `GLOSSARY.md`、`docs/adr/` 不存在，未创建空文件。[R1]
- 已读已有 ClassIsland 教学调研，以及忽略目录里的版本和分析笔记。它们研究的是软件使用教程，不能证明课堂课表接入已经实现。[R2]
- 本地目录盘点发现 ClassIsland 安装目录；只读 `D:/ClassIsland/app-2.1.0.1-0` 的 DLL 版本、随包 XML 接口文档和 Desktop runtimeconfig，不加载执行程序集、不读真实档案。[V1]
- 匿名 GET 查询官方 GitHub Releases、固定提交源码和官方文档；远程源码仅放在调研进程内存，未另建下载缓存。
- 静态阅读 MyScreenDraw 生命周期、窗口层级、工具栏、文档保存及并行开发的课堂预设／健康模块。未运行应用或测试；测试文件只作为后续验收线索。

**未做**：没有读取或改写真实人员、ClassIsland 档案／课表／个人 data；没有连接实际 IPC（连接本身可能让对端记录 peer 日志）；没有修改注册表、操作实屏、启动应用／服务、锁屏、禁输入、终止进程；没有写生产／测试／配置或其他代理文件，没有工单操作、代理创建或 commit。未复制令牌或私钥。

**标记规则**：事实可追溯到安装元数据、本地代码或固定提交官方源码；建议是本报告提出且未实施的设计；未验证是运行、权限、兼容或硬件行为尚未测试。静态接口存在不等于运行成功，更不等于权限隔离。

本地 HEAD：`8332921790d44ee642cf60040300198ca818a8b4`。工作区开始即有其他代理未提交改动，以下行号针对**读取时工作树**，不是已发布版本承诺；并行修改可能让行号漂移，快照摘要见末尾。

## 2. 当前版本与网络核验

| 对象 | 核验结果 | 边界／来源 |
| --- | --- | --- |
| 本机安装 | FileVersion 2.1.0.1；ProductVersion 2.1.0.1+15273f82c9d2d55929df83b5fb806e68ee4547c0 | [V1]；安装版本不证明当前运行版本、档案或课程 |
| 本机运行时 | Desktop runtimeconfig：net8.0；随包 .NETCore.App／WindowsDesktop.App 8.0.28 | [V1]；不证明 MyScreenDraw 已有 .NET SDK／桥接运行时 |
| 官方稳定 | Releases latest：2.1.0.1，2026-06-27，prerelease=false | [V2] |
| 最近预发布 | Releases 列表首项 2.1.2.0，2026-11-04，prerelease=true；提交 d62329d093e146cf9d51758c82c8c9f6aa174b3b | [V3]；本机未升级、未运行 |
| 默认分支 | master，查询提交 235914a2fac1733cc2a169457c7bad4edb2ca2f6 | [V4]；默认分支不能代替最新预发布证据 |
| 文档源码 | classisland-docs-next；快照 6b254076437bf92107ce9dabefc9b326ef2f0bb2 | [D1–D4]；不宣称网站部署必定等于此快照 |

随包 ClassIsland.Shared.IPC.dll/.xml 存在，XML 明确列出 CurrentState、当前时间点、两个倒计时、公开档案和通知成员。采用“本机元数据＋随包接口文档＋对应官方提交”交叉核验。[V1]

本次 GitHub API、raw.githubusercontent.com、下列官方文档均可达（文档页 HTTP 200），没有真实权限／联网阻碍：

- [使用 IPC](https://docs.classisland.tech/dev/ipc/ipc.html)
- [IPC 参考](https://docs.classisland.tech/dev/ipc/reference.html)
- [事件](https://docs.classisland.tech/dev/events.html)
- [课程服务](https://docs.classisland.tech/dev/lessons-service.html)
- [时间表](https://docs.classisland.tech/app/profile/time-layout.html)

一次候选路径 ClassIsland/App.xaml.cs 返回 404，随后依官方树纠正为 App.axaml.cs 并成功读取。它是路径修正，不是网络不可达或接口缺失。没有使用项目凭据或尝试绕过权限。

## 3. ClassIsland 的真实档案、时间线和课程状态

### 3.1 概念及数据所有权【事实】

官方“档案”将课表、时间表和科目存于同一文件；档案相互独立，可以切换。Profile 有 Name、Id、TimeLayouts、ClassPlans、Subjects、OrderedSchedules、临时课表／课表群等。[D1][C8]

- TimeLayout 是作息时间表，Layouts 是时间点集合。
- TimeLayoutItem 用一天内的 TimeSpan StartTime／EndTime；TimeType：0 上课、1 课间、2 分割线、3 行动。[C9]
- UI 的“列表／时间轴”是**同一时间表的编辑视图**，不是另一个外部实时状态流。[D2]
- ClassPlan 通过 TimeLayoutId 关联时间表、Classes 关联科目与启用情况；运行时有效时间点会过滤禁用课程影响的点，不等于原始 Layouts 全量。[C10]
- MyScreenDraw 的 classroom_profiles.py 是限量本地偏好预设，**不是 ClassIsland Profile，也不是学生／教师账户**。[M6]

【建议】使用“ClassIsland 档案”和“MyScreenDraw 课堂预设”两个名称，避免按显示名称自动合并；首版不按档案／科目自动应用设置，不靠修改上游课表修复接入。

### 3.2 课程服务、事件与边界【事实】

ILessonsService 继承公开课程接口，另有进程内主计时器前／后事件。默认主计时器 50ms；正式 IPC 通知不带课程 ID、结束时间等业务负载，只适合告诉接入方“重新取状态”。[C4][C11]

| 事件／状态 | 本地 2.1.0.1 的语义 | 设计影响 |
| --- | --- | --- |
| OnClass | CurrentState 变为 OnClass | 初始化已在上课时也可能建立状态，不能当作精确一次铃声 |
| OnBreakingTime | 变为 Breaking，通常是进入 TimeType=1 时间段 | 没课间、未定义空隙、连续课不保证每节都有下课通知 |
| OnAfterSchool | 没有当前／后续上课和课间点时为 AfterSchool | 不证明行政“放假”；无课表走 None，不能据此强退 |
| CurrentTimeStateChanged | 枚举状态改变 | A 课→B 课仍为 OnClass，不保证触发；应比较时间点／课表身份 |
| PrepareOnClass | 枚举明确“预留” | 不能当作现成课前预告接口 |
| Pre/PostMainTimerTicked | 进程内每拍处理前／后回调 | 插件可用，但不是本机四个公开 IPC 通知 |

来源：[C6] 431–526、[C7]、[D3]。当前点搜索使用 StartTime <= now && EndTime >= now 的首个匹配点，共享边界／重叠段不能自行假定半开区间或精确毫秒触发。

### 3.3 倒计时的关键限制【事实＋建议】

源码 [C6] 477–498：上课时 OnBreakingTimeLeftTime = 下一课间 StartTime - now；非上课时才计算 OnClassLeftTime；缺失、不适用和负值均可归零。

因此 **0 无法区分“到点／缺失／不适用”**，最后一课无课间、连续课、课间晚于课程结束时尤其不能将其直接触发锁定。

【建议】课尾使用经过确认的当前上课点 EndTime／课程身份并重取状态，两个倒计时仅交叉校验。来源未提供可信日期／时区／时钟质量时，不拼接本机 DateTime.Now 后自动锁定；降为“时间依据不足／只提示”。

### 3.4 真实生效安排不只是按星期选表【事实】

[C6] 143–201、549–635：指定日期 OrderedSchedules 优先，之后临时课表，再按课表群优先级、启用状态、星期和多周轮换选择。禁用课表加载可让 CurrentClassPlan=null；过期临时安排会清理。集控模式会合并档案，直接读某个静态 JSON 不等于当前生效状态。[C13]

【建议】以 ClassIsland 实际加载状态为主，不在 MyScreenDraw 复制完整选择算法。学校节假日／调休是否正确编码、临时代课是否教师确认，接口不能证明；本次未读实际校历／课表，不用全国日历覆盖学校安排。

### 3.5 时钟不是无条件可信【事实】

[C14]：精确时间可关闭，关闭则返回系统时间；NtpClock 初始可为 LocalFallback，NTP 失败会记录失败。实现含 Stopwatch、系统 TimeChanged、约 30 秒突变检测和重同步时 LastTime 暂停返回，另外有普通／调试偏移。

IExactTimeService 提供本地 DateTime、文本 SyncStatusMessage 与 Sync()；本次公开 IPC 契约没有已确认的结构化时钟可信度、最后成功同步时间或时区服务。[C1][C14]

【建议】不调用 Sync() 强迫对端联网；不把同步文本当安全凭据。保留独立单调时钟观测，检测壁钟差、停滞、时区变化与唤醒；“观察稳定”不是“真实时间准确”。不确定就只提示，教师可确认本次起止。

## 4. API／IPC／插件支持矩阵

### 4.1 已核验的真实契约

- IpcClient.PipeName = **ClassIsland.IPC.v2.Server**，依赖 dotnetCampus.Ipc，并非逐行 JSON、HTTP 或 Qt 本地套接字协议。[C1]
- 官方库 Windows 目标 net8.0／net472；源码依赖 dotnetCampus.Ipc 2.0.0-alpha410 及分析器。[C1]
- 连接前注册 JsonIpcProvider.AddNotifyHandler；连接后 Provider.CreateIpcProxy<IPublicLessonsService>(PeerProxy) 等获取代理。官方 demo 读取 CurrentSubject、CurrentTimeLayoutItem。[C2][D4]
- 本体启动后启动两个 IPC provider，课程和档案服务通过 CreateIpcJoint 注册。[C11][C13]
- 公开接口标注 IpcPublic(IgnoresIpcException = true)，失败／默认值表现需运行验证；不能用“没抛异常”证明健康。[C4][C5]
- 广播遍历连接 peer 并移除断开项；上述契约未提供原子快照版本、事件序号、重放或身份认证保证。**不因此断言底层不安全**；ACL／跨用户／会话隔离尚未审计。[C3]

| 常量 | 真实路由 |
| --- | --- |
| OnClassNotifyId | classisland.lessonsService.onClass |
| OnBreakingTimeNotifyId | classisland.lessonsService.onBreakingTime |
| OnAfterSchoolNotifyId | classisland.lessonsService.onAfterSchool |
| CurrentTimeStateChangedNotifyId | classisland.lessonsService.currentTimeStateChanged |

来源：[C2]。本次查阅契约未证实 lessonEnded、profileChanged、课表推送 WebSocket 或通用 REST endpoint，**不是对所有第三方插件的全局否定**。集控／更新接口不能当成本机课程状态 API。

### 4.2 能力与版本矩阵

“契约有”是静态确认，**不是本次已连接成功**。

| 能力 | 本地／稳定 2.1.0.1 | 预发布 2.1.2.0 | MyScreenDraw 当前／结论 |
| --- | --- | --- | --- |
| 当前状态／点／科目、下一上课／课间 | IPublicLessonsService 有 | 公开课程接口与稳定版逐字一致 | 未发现课程 IPC 接入，可做只读状态入口 [C4] |
| 计时器、启用、加载、已确定 | IsTimerRunning、IsClassPlanEnabled、IsClassPlanLoaded、IsLessonConfirmed | 同上 | 组合判定，单一布尔不证明新鲜可信 |
| 当前档案、名称／ID、时间表／科目集合 | IPublicProfileService.Profile、CurrentProfilePath；Profile.Id 等 | 读属性保留；增写能力 | 最小化提取身份，不记录全量内容 [C5][C8][C15] |
| 按日期取课表 | GetClassPlanByDate(DateTime) | 公开签名保留 | 只读核对，不替代当下状态 [C4] |
| 四类 IPC 通知 | 有 | 客户端、通知常量、IpcService 与稳定版一致 | 通知只促进重采样 [C2][C3] |
| 每节必有结束通知 | 无保证 | 四通知契约同样不能保证 | 需课程身份／点边界，不能只靠 OnBreakingTime |
| 课前触发 | 进程内 PreTimePointTrigger；PrepareOnClass 预留 | 不依赖预发布扩展 | IPC 首版自行只读提示，不改上游自动化 [C7][C16] |
| 原子状态／修订、结构化可信时间 | 上述 IPC 无确认契约 | 本次未证实公开增补 | 降级提示；完整信息可另评只读插件 [C14] |
| 插件访问课程／时间、应用停止 | DI、PluginBase、AppStarted/AppStopping | PluginBase 源码相同 | 可选，需兼容／许可／安全审计 [C12][D3] |
| Python 原生 REST／WebSocket | 本次未确认 | 本次未确认 | 不给虚构 URL／端口／消息体 |
| 防误触／防拖堂 | 上游供状态，不替下游决策 | 同理 | 尚未实施，只建议应用内策略 |
| 禁修改其他程序／ClassIsland／Windows | 不是课程读取能力 | 同理 | 不做；归学校批准的 OS 设备管理 |
| ClassIsland ceiling | 与课程 IPC 无关 | 同理 | 本项目已有自家 Z 序约束，不是上游开放 API [M5] |

版本对照确认：IpcClient、四通知、IpcService、IPublicLessonsService、IExactTimeService、PluginBase 相同；**IPublicProfileService 与 LessonsService 实现不同**。预发布新增 ForkAndReplaceScheduleItem(Guid, DateTime) 写能力。[C15] 不推导内部模型／算法全面兼容，不将新写接口作为只读修复。

### 4.3 只读必须由适配器限定

【事实】课程多数公开属性有 setter；档案服务能 SaveProfile、创建／清空／转换临时课表及设置课表群。IsCurrentProfileTrusted 是上游档案信任标志，不是本程序教师身份。[C4][C5]

【建议】只给下游最小不可变快照，远端 proxy 不交 UI；严格 allowlist：

- 默认只读计时器／加载／启用／确认标记、当前／下一时间点、状态、必要科目提示。
- 档案身份内部处理；确需 Profile.Id／完整作息时才经教师同意取 Profile，立即剥离非必要内容。首版可以先不用全量档案，显示“档案未确认”。
- 可选 GetClassPlanByDate 仅作教师选定日期的只读核对。
- **禁止所有远端 setter**、SaveProfile、临时安排 Create/Clear/Convert/Setup/ForkAndReplace、TrustCurrentProfile、Start/StopMainTimer、Sync、URI 导航、任意行动／脚本或通用远程调用。

【模型限制】ClassPlan.TimeLayout／ValidTimeLayoutItems 带 JsonIgnore，单取 CurrentClassPlan 不能假定有完整运行时关联；需要时明确按 Profile.TimeLayouts 与 TimeLayoutId 解析副本，但有效点过滤、序列化和临时层效果仍需联调。默认优先直接取 CurrentTimeLayoutItem／NextClassTimeLayoutItem，不盲目重建完整时间线。[C10]

### 4.4 三条路线取舍【建议】

| 路线 | 优点 | 代价／局限 | 选择 |
| --- | --- | --- | --- |
| A 官方 IPC＋受控 .NET 只读适配器 | 不需插件或改档案，契约与示例明确 | 打包／依赖、权限、失败默认值、非原子快照、时钟质量待验证 | **推荐第一阶段，只做提示**，不硬编码 D 盘位置 |
| B 教师主动安装只读插件 | 进程内 DI 可合并处理后状态、时间、应用停止 | 上游进程内代码、插件权限、卸载／版本／故障责任扩大 | 后续可选；插件不是 OS 沙箱 |
| C 教师主动选择静态导出副本 | 可离线人工核对 | 不知当前档案、临时层、暂停、时钟或真实授课 | 只作人工预览，**不自动锁定**；本次未读真实副本 |

插件有 PluginEntrance、PluginBase.Initialize、manifest ApiVersion／依赖／平台约束，加载器拒绝部分 2.0 前 API 插件，不意味着任意宣称兼容的插件安全。[C12] 未来适配器运行时与许可需单独选择，不能因 ClassIsland 随包 .NET 就直接复用其目录。

## 5. MyScreenDraw 可复用架构【事实】

| 现有能力 | 证据 | 复用边界 |
| --- | --- | --- |
| AppLifecycleManager 四态 | [M1] | 无课堂 LOCKED；课堂策略应与显示生命周期正交 |
| 自家窗口所有权、Show guard、后台／托盘／恢复 | [M1][M2] | 可复用只管自家窗口；不是安全锁，外部激活与后台设置仍可操作 |
| F12／关闭走后台，真正退出保存确认 | [M3][M4] | 课后区分隐藏、退出、保存，不能混用 |
| GUI 文档快照＋后台单任务原子保存，退出排空 | [M4] | 保留文档 generation／页面／撤销／已有任务；隐藏会停 autosave_timer |
| ceiling／所有者绑定／按需 Z 序审计 | [M5] | 提示／解锁窗不越过 ClassIsland，不争抢 UIAccess 层 |
| 独立 LOGO／工具栏与布局白名单 | [M7] | 隐藏按钮不保护业务；教师入口不能被自定义布局删掉 |
| 本地课堂预设白名单、失败回退、撤销 | [M6] | 并行工作树能力，不是上游同步器，自检不自动 apply |
| 独立组件健康失败表、非焦点提示 | [M8] | 档案连接成功不能清除 autosave／设置等其他失败 |
| 教学会话／nonce／有界帧／防重放、Qt transport | [M9] | 可参考设计，但不复用练习会话或当上游是可信教学子进程 |
| 单实例激活通道 | [M2][M10] | 当前语义是展示 UI，不是解锁授权；适配需独立通道 |
| 目标屏、屏幕增删、工作区／DPI／负坐标 | [M11] | 可复用；现有弹窗优先 LOGO／面板屏，不证明等于注释屏 |

**陷阱**：pause_callbacks 停自动保存计时，hide_to_background 还含既有软键盘收尾。未来不能不经评审整段调用／复制来做课堂锁，更不能扩展终止进程行为。[M2][M3]

**ceiling 不是认证**：本项目以进程名 startswith("classisland") 匹配受保护窗口，仅排列启发式，同名前缀进程也可能匹配。可见窗口／最高层／进程存在不证明 API 健康、课表可信或教师授权。恢复入口被遮挡应使用托盘／安全移位，不跨越上游／OS 安全层。[M5]

## 6. 最小安全设计【建议，未实施】

### 6.1 单一领域上下文与只读状态流

保留既有文档和生命周期所有权，在单一领域上下文内增加小适配边界，不拆集控服务，不修改并行健康／隐私／课堂预设模块：

> 官方只读来源 → 受限适配器 → 最小不可变快照 → 纯课堂策略 → Qt 主线程提醒／本程序编辑覆盖层

桥接不支持任意命令、URI、文件动作或强制退出。若未来用辅助子进程，仅为本程序控制的普通权限组件，不是系统常驻服务；本次没有编写或启动它。

快照建议字段（**本程序自定义，不是声称上游已有同名 API**）：

- 来源版本／能力、连接会话代次、采样序号、接收单调时间、有效期；connected/stale/unknown 分开。
- 状态及计时器／启用／加载／确认标记；当前／下一点起止、类型与可用性；缺失不能当有效零点。
- 必要档案／作息规范化摘要；课表字典键可靠解析时才使用。2.1.0.1 不假造时间点 GUID，可用本次档案代次＋教师日期确认＋点起止／类型／序位形成临时课键。
- 时间依据、教师确认日期／时区、观测异常；缺失就 unknown，不造“同步成功”。
- 本次授课授权、延期／停用；姓名、完整档案路径／科目表、名单、笔迹不进桥接日志。

非原子 getter 应前后重读身份／关键状态确认一致，事件仅促采样；不能证实同一修订则留在提示级。同名档案内容变更也作废摘要，不沿用旧连接／档案的锁定／延期授权。

### 6.2 正交策略与安全优先级

建议课堂策略分：未启用／无可靠来源 → 课前摘要 → 授课 → 课尾提醒待决定 → 教师确认的课间应用内只读 → 异常回退。它不替换 SHOWING／HIDDEN／QUITTING。

优先级：**正常退出／紧急停用／保存恢复 ＞ 教师解锁延期 ＞ 来源失效回退 ＞ 自动提醒／保护请求**。保存／恢复对话框、QUITTING、教学练习或原文档挂起期间不叠加课堂状态写入或提示罩。

**首版不自动锁**。以后若教师另行同意自动课间保护，需要本次明确授权、一致新鲜快照、正常单调边界、可达恢复控件和可取消预告；不确定即取消升级。OnClass 不自动解除教师手动保持的保护；时间／连接恢复不自动重新锁定。

### 6.3 课前自检清单：只读，不冒充硬件验收

| 检查项 | 最小只读来源／展示 | 不足时行为 |
| --- | --- | --- |
| 连接／版本 | 安装元数据；真正接入后的能力、快照年龄、IsTimerRunning | 标未知，不自动拉起 ClassIsland，允许手工授课 |
| 生效档案／课程 | 状态与加载／启用／确认；教师核对今天课程 | 错课／临时安排不符让教师正常检查，不自动切档案／写课表 |
| 时间依据 | 教师日期／时区确认、单调与壁钟增量、起止 | 断网／跳变仅提示；连接成功不等于时间准确 |
| 作息合理性 | 上课类型、起止正序、重叠／空隙／连续课、下一点可用 | 不足禁自动保护，无课表不按默认星期猜 |
| 未保存文档／健康 | has_unsaved_changes、已有保存任务、独立健康失败／完成结果（若可用） | 无结果为未知；不写探针、不把自动保存当项目已保存 |
| 工具栏／课堂预设 | 当前模式、白名单布局、恢复入口可达性 | 不自动应用预设或修改配置 |
| 多屏／校准 | 已知目标屏、工作区、DPI／校准记录；控制屏／展示屏分开 | 断屏／缺记录请教师确认，不截图、不改主屏、不测试输入 |
| 隐私 | 公共屏只放通用状态，细节留教师侧 | 不显示真实人员、路径、全课表，不默认上传 |
| 教师回退 | 解锁、托盘停用、保存／退出、取消可达 | 恢复通道不可用时不启动保护 |

### 6.4 下课防误触：只限制本程序

- 门控本程序画布变更、清空／撤销／页操作、替换文档以及菜单／QAction／快捷键／按钮的同一业务入口，不仅是隐藏工具栏。不创建吞掉全桌面输入的透明罩；查看已有笔迹、教师保存／恢复／退出保持可用。
- 基本模式明确叫“防误触”，教师确认即可恢复，不承诺防恶意学生。若以后需教师 PIN／学校账号确认，要另行批准身份与恢复方案，不复用档案信任标记，不记录明文 PIN，不将隐藏按钮／长按当认证。本次不配置凭据。
- 固定、不可被布局删掉的“教师解锁／本次停用／正常退出”；托盘也可达。解锁只撤销覆盖层，不改课表、页面、撤销、项目路径或持久化设置；退出仍走保存／取消路径。
- 紧急停用始终可达，二次确认且默认取消，明确说明恢复编辑会降低防误触。它不是教师认证，不能同时声称防恶意学生。UI 回退不可达、适配器失效或策略崩溃：取消未执行保护；已保护保留解锁，并按事先告知的短单调超时撤销应用内保护，不依赖网络、上游或系统时刻，不重入自动锁。
- 生效前让落笔／文字编辑事务安全完成；保留文档身份、未保存标志与保存任务。保护不应停必要恢复保障；现有后台会停保存计时，不能直接当合格实现。若进入后台，需先证明最新内容有恢复保障并说明未保存状态。[M3][M4]
- 误触与重复事件只更新提示，不重复锁；点击提醒、触控长按、LOGO 拖动和定时到点都不解释成教师授权。
- **不做** LockWorkStation、BlockInput、拦截系统热键／任务管理器、终止学生程序、提权、改学校策略、安全桌面覆盖、防逃逸，或阻止其他应用／ClassIsland 输入。强防篡改由学校批准的 OS 管理承担。

### 6.5 课后防拖堂：提醒、可延期、不丢文档

1. 教师确认的课尾前轻量提醒，结束边界到来只更新“本节课时间已到”，不抢焦点。可选音效须教师选择，不自动播放或修改系统音量。
2. 提供“结束本次授课／稍后提醒／继续授课并停用本次提醒”。延期示例 1／3／5 分钟只是建议，可有合理上限，显示剩余时间。
3. 延期按**单调截止点**，只属于本次课程键／连接代次，不写上游临时课表；影响下一节时提示重新确认，不强行打断。
4. 教师选择结束后保留原文档和未保存标志，提供“保存后结束／保留工作转后台／取消”；取消或保存失败留原状。自动提醒永远不调用无保存退出、清空或新建替换。
5. 内存保留不等于断电安全。转后台须说明未保存与最近成功恢复副本；自动保存不可用时保持可见、允许另存为／取消，或教师明确暂不保存，不能自动藏掉错误。[M3][M4][M8]
6. 不压过保存／恢复／解锁对话框，不做跨屏警告罩；公共屏通用提醒，文件／健康细节留教师侧。
7. 保证目标是提醒可见、延期明确、选择可逆，不是强制下课；不回应、误点或来源变化均不应丢文档。

## 7. 异常、离线、多屏与安全行为矩阵【建议】

| 场景 | 识别 | 最小安全行为 |
| --- | --- | --- |
| 断网但 ClassIsland 在线 | 本地 IPC 新鲜，时间质量可能未知 | IPC 不依赖互联网；人工确认后可提示，不认定时间可信 |
| 上游停止／崩溃／计时器停 | 断开、超时、IsTimerRunning=false、快照年龄／停滞 | 不自动启动、不沿用旧表；取消待执行保护，已保护走回退／短单调超时 |
| 切档案／同名内容变更 | 身份重读、规范化摘要变化，不依赖虚构 profileChanged | 作废旧课键／倒计时／延期，重新确认，旧锁不转移 |
| 节假日／调休／临时代课 | 生效安排＋教师确认，不能由接口证明行政校历 | 不按系统星期猜；老师正常调整上游，只提示 |
| 壁钟跳变／NTP 调整 | 与单调增量不符、跨越／重复边界 | 不补播过期动作、不立即锁，重新确认 |
| 时区／夏令时／午夜／跨日课程 | 日期时区变化、起止不明确 | TimeSpan 无时区证明，作废旧日定时，不默认上海时区永远正确 |
| 连续课／无课间／重叠／零长点 | 类型、点身份、区间合理性 | EndTime 与课间倒计时分开，未确定只提醒 |
| 漏／重复／乱序通知、重连 | 本程序代次／序号／新鲜度 | 通知不是命令，重取状态修复，不追溯执行旧动作 |
| 休眠唤醒／暂停 | 观测间隔、来源过期 | 先作废再重取，不马上执行错过的锁 |
| 多屏拔插／镜像／DPI／负坐标 | Qt 屏幕变化、目标工作区 | 恢复入口迁回可用教师屏，无法解锁就停保护，不接管桌面 |
| ceiling／外部提示窗遮挡 | 仅审计自家 Z 序、恢复控件可达性 | 托盘／移位回退，不越过 ClassIsland／UIAccess 层 |
| 教学练习／挂起文档／退出／保存并发 | runtime_context、QUITTING、文档 generation／对话框 | 保存恢复退出优先，课堂不控制练习或挂起原文档 |
| 磁盘满／保存失败／副本未知 | 真实结果和独立健康状态 | 不强退／清空／冒充已保存，提供另存／取消 |
| 恶意本地程序／共享账号 | 本次未证隔离，固定管道名不是认证 | 桥接只传数据，不直接锁／解锁命令；身份加强另行批准 |

可讨论起始参数：约 1 秒低频采样、约 3 秒过期、连续两次关键字段一致、壁钟／单调偏差约 2 秒即暂停自动动作。**均为待实验建议，不是上游标准或已验证安全值**。不能调大超时来掩盖失效。

## 8. 后续验证清单【未执行，不在本次范围】

### 8.1 隔离环境只读联调优先

另行教师授权，用虚构数据验证官方库／本机版本组合：getter 序列化、超时、异常默认值、断开重连和连接日志；动态证明无 setter／保存／临时安排／URI／Sync。审计 named pipe ACL、用户／登录会话、对端身份、多实例冲突和资源上限，固定管道名不算安全保证。

完整 Profile／ClassPlan 关联、JsonIgnore、有效点、临时层、预发布模型分别验证；未通过前不开自动保护。

### 8.2 纯策略与保存不变量

离桌面的虚构快照＋可注入壁钟／单调测试：状态不变的连续课、None／AfterSchool、0 倒计时、最后一课无课间、临时代课、重切档案、同名内容变化和第 7 节异常。

不变量：更新不改笔迹／页／撤销／项目路径／未保存签名；编辑入口一致门控，解锁／停用／保存／取消／退出永远可达；自动提示不退出／清空／写上游；保护与后台并发不破坏恢复保障；激活通道不是解锁授权，布局不删恢复通道。

既有参考：`D:/MyScreenDraw/tests/test_window_stacking.py:164–224,293–308`；`D:/MyScreenDraw/tests/test_background_windows.py`、`D:/MyScreenDraw/tests/test_lifecycle_regressions.py`、`D:/MyScreenDraw/tests/test_single_instance.py`。**本次未运行，存在不等于课堂功能通过。**

### 8.3 最后才做另行授权的实机验收

触控误触、教师／展示屏不同、多屏拔插、上游提醒窗、保存／解锁被遮挡、后台恢复和普通权限都需实机授权。本次没有实施。Qt 离屏通过不能证明物理触屏／真实 Z 序合格。

## 9. 未验证与不能承诺

- 未观察运行中的上游及真实档案／课表／日志，安装版本不等于当前状态。
- 未运行 IPC demo、桥接、应用、服务或测试，运行可靠性尚未证明。
- 未验证当前 NuGet 可下载版本、生成代理组合、底层权限／认证或其他账号连接行为。
- 不将预发布公开接口相同推导内部模型完全兼容，不为 1.x／第三方插件背书。
- 没有结构化可信时间、正确校历或教师身份的现成 IPC 证明，NTP／系统时间／信任档案都不是独立授权。
- 完整远端模型关联、数据最小化、便携依赖／许可、安全边界需联调和审计。
- 应用内防误触不防恶意共享账号、不管其他应用，强锁屏／防逃逸／绕过策略不在范围。
- 并行健康／隐私／课堂预设／弹窗文件仅为工作树观察，不是发布或测试通过承诺。

## 10. 证据索引

正文 [编号] 指向下表。C 系列默认固定到本机对应稳定提交，预发布差异明确使用另一个提交。所有本地代码证据为绝对路径。

| 编号 | 可核验路径／官方 URL 与行号 |
| --- | --- |
| R1 | `D:/MyScreenDraw/docs/agents/domain.md:5–21`；AGENTS 已读但不摘录敏感内容 |
| R2 | `D:/MyScreenDraw/docs/classisland-teaching-research-2026-10-07.md:17–37`；`D:/MyScreenDraw/.ccgui/classisland-reference-15273f82c9d2/local-version.json:1–5`；`D:/MyScreenDraw/.ccgui/classisland-reference-15273f82c9d2/analysis-notes.md:1–6` |
| V1 | `D:/ClassIsland/app-2.1.0.1-0/ClassIsland.dll` FileVersion／ProductVersion；`D:/ClassIsland/app-2.1.0.1-0/ClassIsland.Desktop.runtimeconfig.json:1–13`；`D:/ClassIsland/app-2.1.0.1-0/ClassIsland.Shared.IPC.xml:22–97,107–117,203–207,233–257`；`D:/ClassIsland/app-2.1.0.1-0/ClassIsland.Core.xml:1079–1083,1144–1173` |
| V2 | [官方稳定发布](https://github.com/ClassIsland/ClassIsland/releases/tag/2.1.0.1)；[latest API](https://api.github.com/repos/ClassIsland/ClassIsland/releases/latest) |
| V3 | [官方预发布](https://github.com/ClassIsland/ClassIsland/releases/tag/2.1.2.0)；[最近发布 API](https://api.github.com/repos/ClassIsland/ClassIsland/releases?per_page=10)；[预发布固定提交](https://github.com/ClassIsland/ClassIsland/commit/d62329d093e146cf9d51758c82c8c9f6aa174b3b) |
| V4 | [master 查询](https://api.github.com/repos/ClassIsland/ClassIsland/commits/master)；[本次分支提交](https://github.com/ClassIsland/ClassIsland/commit/235914a2fac1733cc2a169457c7bad4edb2ca2f6) |
| C1 | [ClassIsland.Shared.IPC/IpcClient.cs:9–46](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland.Shared.IPC/IpcClient.cs#L9-L46)；[ClassIsland.Shared.IPC/ClassIsland.Shared.IPC.csproj:4–24](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland.Shared.IPC/ClassIsland.Shared.IPC.csproj#L4-L24) |
| C2 | [ClassIsland.Shared.IPC/IpcRoutedNotifyIds.cs:8–26](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland.Shared.IPC/IpcRoutedNotifyIds.cs#L8-L26)；[Demos/ClassIsland.IpcDemo/MainWindow.xaml.cs:28–54](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/Demos/ClassIsland.IpcDemo/MainWindow.xaml.cs#L28-L54) |
| C3 | [ClassIsland/Services/IpcService.cs:21–59](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland/Services/IpcService.cs#L21-L59) |
| C4 | [ClassIsland.Shared.IPC/Abstractions/Services/IPublicLessonsService.cs:11–92](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland.Shared.IPC/Abstractions/Services/IPublicLessonsService.cs#L11-L92) |
| C5 | [ClassIsland.Shared.IPC/Abstractions/Services/IPublicProfileService.cs:9–84](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland.Shared.IPC/Abstractions/Services/IPublicProfileService.cs#L9-L84) |
| C6 | [生效课表选择:143–201](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland/Services/LessonsService.cs#L143-L201)；[时间点／倒计时／事件:431–526](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland/Services/LessonsService.cs#L431-L526)；[加载／轮换:549–635](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland/Services/LessonsService.cs#L549-L635) |
| C7 | [ClassIsland.Shared/Enums/TimeState.cs:6–27](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland.Shared/Enums/TimeState.cs#L6-L27) |
| C8 | [ClassIsland.Shared/Models/Profile/Profile.cs:227–284](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland.Shared/Models/Profile/Profile.cs#L227-L284)；[ClassIsland.Shared/Models/Profile/Profile.cs:313–483](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland.Shared/Models/Profile/Profile.cs#L313-L483) |
| C9 | [ClassIsland.Shared/Models/Profile/TimeLayoutItem.cs:59–138](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland.Shared/Models/Profile/TimeLayoutItem.cs#L59-L138)；[ClassIsland.Shared/Models/Profile/TimeLayout.cs:250–266](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland.Shared/Models/Profile/TimeLayout.cs#L250-L266) |
| C10 | [有效点:35–98](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland.Shared/Models/Profile/ClassPlan.cs#L35-L98)；[JsonIgnore／关联:369–434](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland.Shared/Models/Profile/ClassPlan.cs#L369-L434) |
| C11 | [ClassIsland.Core/Abstractions/Services/ILessonsService.cs:13–88](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland.Core/Abstractions/Services/ILessonsService.cs#L13-L88)；[服务注册／广播:223–265](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland/Services/LessonsService.cs#L223-L265)；[计时器:39–44](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland/Services/LessonsService.cs#L39-L44)；[启动 IPC:851–853](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland/App.axaml.cs#L851-L853) |
| C12 | [ClassIsland.Core/Abstractions/PluginBase.cs:12–29](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland.Core/Abstractions/PluginBase.cs#L12-L29)；[ClassIsland.ExamplePlugin/Plugin.cs:10–17](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland.ExamplePlugin/Plugin.cs#L10-L17)；[加载／兼容:150–205](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland/Services/PluginService.cs#L150-L205)；[ClassIsland.Core/Models/Plugin/PluginManifest.cs:50–74](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland.Core/Models/Plugin/PluginManifest.cs#L50-L74) |
| C13 | [档案 IPC 注册:65–74](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland/Services/ProfileService.cs#L65-L74)；[加载／集控合并:139–179](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland/Services/ProfileService.cs#L139-L179) |
| C14 | [ClassIsland.Core/Abstractions/Services/IExactTimeService.cs:8–24](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland.Core/Abstractions/Services/IExactTimeService.cs#L8-L24)；[Fallback／同步周期:20–44](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland/Services/ExactTimeService.cs#L20-L44)；[同步与返回时间:137–213](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland/Services/ExactTimeService.cs#L137-L213) |
| C15 | [预发布新增写能力:53–59](https://github.com/ClassIsland/ClassIsland/blob/d62329d093e146cf9d51758c82c8c9f6aa174b3b/ClassIsland.Shared.IPC/Abstractions/Services/IPublicProfileService.cs#L53-L59)；[预发布公开课程接口](https://github.com/ClassIsland/ClassIsland/blob/d62329d093e146cf9d51758c82c8c9f6aa174b3b/ClassIsland.Shared.IPC/Abstractions/Services/IPublicLessonsService.cs)；[预发布课程实现](https://github.com/ClassIsland/ClassIsland/blob/d62329d093e146cf9d51758c82c8c9f6aa174b3b/ClassIsland/Services/LessonsService.cs) |
| C16 | [ClassIsland/Services/Automation/Triggers/PreTimePointTrigger.cs:13–80](https://github.com/ClassIsland/ClassIsland/blob/15273f82c9d2d55929df83b5fb806e68ee4547c0/ClassIsland/Services/Automation/Triggers/PreTimePointTrigger.cs#L13-L80) |
| D1 | [官方档案概念:12–56](https://github.com/ClassIsland/classisland-docs-next/blob/6b254076437bf92107ce9dabefc9b326ef2f0bb2/src/app/profile/README.md#L12-L56) |
| D2 | [时间表／时间轴／课间要求:15–64](https://github.com/ClassIsland/classisland-docs-next/blob/6b254076437bf92107ce9dabefc9b326ef2f0bb2/src/app/profile/time-layout.md#L15-L64) |
| D3 | [应用／计时器／课程事件:43–140](https://github.com/ClassIsland/classisland-docs-next/blob/6b254076437bf92107ce9dabefc9b326ef2f0bb2/src/dev/events.md#L43-L140) |
| D4 | [src/dev/ipc/ipc.md:8–79](https://github.com/ClassIsland/classisland-docs-next/blob/6b254076437bf92107ce9dabefc9b326ef2f0bb2/src/dev/ipc/ipc.md#L8-L79)；[src/dev/ipc/reference.md:7–25](https://github.com/ClassIsland/classisland-docs-next/blob/6b254076437bf92107ce9dabefc9b326ef2f0bb2/src/dev/ipc/reference.md#L7-L25) |
| M1 | `D:/MyScreenDraw/app_lifecycle.py:29–34,114–151,154–189`：四态、窗口所有权与新窗 guard |
| M2 | `D:/MyScreenDraw/app_lifecycle.py:363–385,461–481,1062–1197`：托盘设置、外部激活、后台／恢复 |
| M3 | `D:/MyScreenDraw/main.py:11510–11525,14988–15011`：F12／关闭、暂停计时 |
| M4 | `D:/MyScreenDraw/app_lifecycle.py:491–605`；`D:/MyScreenDraw/main.py:15767–15808,15846–15852,16226–16270,16344–16354`；`D:/MyScreenDraw/persistence.py:56–66,115–158`：保存／退出／原子写入 |
| M5 | `D:/MyScreenDraw/main.py:1245–1247,1308–1314,1360–1437,13700–13757`：ClassIsland 前缀、ceiling、按需 Z 序 |
| M6 | `D:/MyScreenDraw/classroom_profiles.py:1–17,20–74`；`D:/MyScreenDraw/main.py:15229–15264`：偏好预设白名单与回退 |
| M7 | `D:/MyScreenDraw/toolbar_windows.py:47–80`；`D:/MyScreenDraw/toolbar_layout.py:10–31`：LOGO／布局白名单 |
| M8 | `D:/MyScreenDraw/persistence_health.py:9–38`：独立组件健康与非焦点提示 |
| M9 | `D:/MyScreenDraw/teaching/protocol.py:213–247`；`D:/MyScreenDraw/teaching/transport.py:16–65`：会话、nonce 与有界传输 |
| M10 | `D:/MyScreenDraw/single_instance.py:22–50`：激活通道 |
| M11 | `D:/MyScreenDraw/main.py:9940–9941,16548–16551,16619–16651`；`D:/MyScreenDraw/popup_placement.py:31–70`；`D:/MyScreenDraw/dialog_presentation.py:109–127`：多屏／工作区定位 |

## 11. 读取快照与唯一写入

主要被引用文件的 SHA256（读取时 UTF-8 原始内容，不是发行包验收）：

| 绝对路径 | SHA256 |
| --- | --- |
| `D:/MyScreenDraw/app_lifecycle.py` | `c5df7a85a356e10c23621405beaafd7de070532540e00c860a728b218111ddd5` |
| `D:/MyScreenDraw/main.py` | `3153612aec0bfed7514ff7ec9fc01a51e4af3231bfb9b68ceaef1f752e58b51e` |
| `D:/MyScreenDraw/toolbar_windows.py` | `1d82ea96b14e79c67167972df9bea9f6e21e6a2bfbb6011a4482de7586597839` |
| `D:/MyScreenDraw/classroom_profiles.py` | `ea4c9612dd8c14e7dc3d11094604a8423bba691e7dab6222c9f1df4403e5b2d1` |
| `D:/MyScreenDraw/persistence_health.py` | `158ec77b7c46de0248c05953b530345e9df8a17ab0d8d5774e3a3f4bcc5c2e26` |
| `D:/MyScreenDraw/toolbar_layout.py` | `4df23a998b616ac2f3cc34019e022089adb81712f5e52ccf888245e60319f932` |
| `D:/MyScreenDraw/popup_placement.py` | `b3b3579397e35613e1deab08e1bde906a25dd8283ed2e702dc791872c7c26830` |
| `D:/MyScreenDraw/dialog_presentation.py` | `b5476fe1145a9ef7dfc54b73fdbee2fdaaefb80a64fe1e723f0712e72b788a55` |
| `D:/MyScreenDraw/teaching/protocol.py` | `e5b64125fa9aa5d92c26b37dcdce303fd6f66d68a046bab7647e92359383f04c` |
| `D:/MyScreenDraw/teaching/transport.py` | `fc0f40533085970c3dcf6008aca661ca0afdb3720635f5def9f49ec8f1bd9db1` |
| `D:/MyScreenDraw/single_instance.py` | `14ecf40eb6adec5891450d76679c4e303d1c56f013686c78dc143a6c375cac65` |

摘要核对时，上述文件与读取内容一致。其他代理可继续修改；复核以快照与固定官方链接为准。

本任务只新增本报告，不修改任何既有文件；不写生产、测试、配置、CI、README、SECURITY、健康／隐私／课堂预设文件，未 commit。实际保存路径见下行。

**建议后续决策**：先批准“只读状态适配＋课前摘要＋可延期课尾提示”的隔离验证；课间防误触及教师恢复另行验收。没有可靠档案／时间／连接依据时宁可提示与人工决定，也不错误锁定或丢未保存文档。

**唯一新增路径**：`D:/MyScreenDraw/docs/research/classisland-classroom-guard-research-2026-11-14.md`。
