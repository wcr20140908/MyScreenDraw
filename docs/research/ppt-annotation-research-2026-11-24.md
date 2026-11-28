# PPT / PowerPoint / WPS 批注功能静态研究（2026-11-24）

## 0. 结论与工作边界

- **本项目尚无 PPT 专用联动。** 已有通用透明屏幕批注、鼠标穿透、白板分页、原生项目保存/恢复和通用导出；没有发现 PowerPoint/WPS COM 连接、放映会话识别、控制真实幻灯片、幻灯片与墨迹自动绑定或 PPT 专项测试。不能把白板翻页条、聚光灯或“希沃 PPT 工具”进程冲突处理当成 PPT 联动。
- **最值得先做的不是 PPTX 导入或大控制台，而是可靠连接/显式目标、受保护的导航、逐页墨迹和可靠保存/退出（P0）。** 其次才是轻量导航/缩略跳页与可配置进入退出体验（P1）。本文件仅研究与提出验收目标，不规定实现类、产品代码修改点或排期。
- **三款参考的核心差异：** ICA 有 COM 放映事件与逐页 ISF 墨迹；CE 增加 ROT 选择、异步页检查、缩略预览等，但有设置名与实际导航链不一致之处；Inkeys 的 C# PptCOM 服务与原生宿主分工、逐页图像缓存和布局调节有源码证据，跨重启恢复完整演示批注没有在本次证据中闭合。
- **行为置信度必须分层。** 本次没有启动任何产品或参考软件，没有操作桌面，也没有执行测试。源码中的调用不等于本地安装版本已经运行成功；配置为 true 不等于功能已生效。

已阅读项目 AGENTS.md 与 docs/agents/domain.md；GLOSSARY.md、docs/adr/ 不存在，按说明继续，未创建它们。主控已登记研究工单 #24（仅依据主控消息，不读取/修改工单）。不创建代理，不 commit/push/release，不访问签名私钥，不在报告记录凭据。不读取日志、设备标识、遥测、课堂截图或保存墨迹的正文。第三方源码为匿名读取的文本，全部在内存处理；没有下载/执行二进制，没有更改第三方配置。

**唯一写入：D:/MyScreenDraw/docs/research/ppt-annotation-research-2026-11-24.md。** 未使用隔离工作区。当前工作树有大量未提交改动，本研究按当前文件而不是纯 HEAD 分析，不重置或暂存他人改动。记录基点 HEAD：d8b4f403c8b4ccba8c1ed017ea35d47b2313b726。研究收尾前读取 main.py 的 SHA256 为 0b7475191918073c820ba533ad20c4baa7a7aa7e478b0e5ce265be1135a84f20；并行工作可能改变后续行号。

## 1. 证据等级

| 标识 | 可确认的内容 | 不可据此声称 |
|---|---|---|
| L（高） | 本地代码、测试定义、文件 SHA256、PE/CLR 标志、相关配置字段 | Qt/Office/WPS 实屏操作已经成功 |
| S（高，限所读源码） | 第一方固定 commit 的真实调用、控制流及菜单文案 | 本地程序是该源码的逐字节可重现构建；所有间接分支均覆盖 |
| M（中） | 本地版本/哈希/程序集名称与同版本固定源码相互支持的产品能力判断 | 静态方法名存在就等于调用执行了；宣传支持范围已通过兼容矩阵 |
| U（待验） | 真机焦点、WPS 版本兼容、双屏/DPI、文件落盘可读性、动画/末页效果 | “已验证”“稳定兼容”“自动保存成功” |

本次对 .NET 样本只做字节与 PE/CLR 读取、相关标识查找，不 Assembly.Load、不运行样本、不声称完整反编译。前期同类进程研究记录仅用于定位历史版本，不代替此次 PPT 控制流研究。

## 2. 当前 MyScreenDraw：现有能力及明确缺口

### 2.1 现有能力（L，高；全部为静态代码/测试定义）

| 主题 | 当前行为/含义 | 证据（绝对路径与一基行号） |
|---|---|---|
| 通用屏幕批注 | 透明、无边框画布，WindowDoesNotAcceptFocus；屏幕上可绘图，不要求宿主应用的文档对象 | D:/MyScreenDraw/main.py:3468–3491 |
| 鼠标穿透 | 绘图/鼠标模式切换会同步输入模式；Windows 分层与穿透样式专门处理，不是 PPT 专用“下一页” | D:/MyScreenDraw/main.py:13712–13736；D:/MyScreenDraw/tests/test_canvas_passthrough.py:22–43 |
| 白板页面 | 进/退白板保留同一本页面；屏幕批注继续编辑当前文档页，不是每个外部窗口一页 | D:/MyScreenDraw/main.py:4163–4167、4638–4677 |
| 白板翻页 | switch_page 对自身 pages 保存旧页、切目标页、重置撤销历史、可回笔；page_rail 属于白板 UI | D:/MyScreenDraw/main.py:4818–4835、11106 起、11509–11538 |
| 原生项目 | save_project 收集 serialized_document_pages，make_project_data 后 atomic_write_project；失败报告给用户 | D:/MyScreenDraw/main.py:16581–16624；D:/MyScreenDraw/persistence.py:115–158、421–422 |
| 导入/导出 | 图片、PDF 可作为白板页/对象；通用 PNG/PDF 文档导出有失败/取消保护。不是 PPTX 导入、PPT 内嵌批注或与放映同步导出 | D:/MyScreenDraw/main.py:18188–18194、18347 起；D:/MyScreenDraw/export_pipeline.py:75 起 |
| 进退软件 | F12 请求退到后台/托盘；真正退出经生命周期管理。不是 Esc 退出幻灯片，也没有随 PPT Begin/End 自动进退 | D:/MyScreenDraw/main.py:11717–11736；D:/MyScreenDraw/app_lifecycle.py:1074 起、1134 起、551 起 |
| 快捷键 | 全局 pynput listener 的 F12；文本编辑器有方向/Home/End、Backspace/Delete、Esc 等局部语义。未见 PPT 导航按键注册或全局翻页映射 | D:/MyScreenDraw/main.py:10426、11717–11726、9687–9732 |

**特别注意：** main.py:11726 的回调返回 False 是 pynput 停止监听语义，不是“吞掉外部应用的 F12”；创建 listener 时没有 suppress=True。不能依赖它保证 PowerPoint 不收到 F12，也不能据此声称托盘恢复后热键一定仍有效（待实屏/专项测试）。这不是本任务新增修复。

### 2.2 搜索闭环与缺口

对仓库当前生产 Python、依赖/打包声明和 tests 进行了 PowerPoint、WPS、PPT、slideshow/slide_show、win32com、comtypes、窗口识别与输入相关搜索；排除 build/dist 与凭据文件。命中主要是通用功能和 software_guard 中的 seewo_ppt/PPTService 名称。requirements.txt 的 pynput 说明为 F12 全局监听；未发现 Office 自动化依赖/连接代码。结论是**在检查范围内不存在 PPT 专用实现**，不以“没有某个依赖”作为唯一证据。

1. **检测缺口：** 无放映开始/结束/页变化事件，不能分辨“打开编辑器”和“正在放映”，没有已选文稿/目标放映窗口。
2. **翻页缺口：** 自身白板翻页不会控制 PowerPoint/WPS。鼠标穿透后由宿主自行接收点击/遥控是可能使用方式，不是已完成的集成能力。
3. **批注缺口：** 没有文稿身份 + 幻灯片身份关联；真实 PPT 从第 1 页换到第 2 页，通用画布没有自动切换契约，旧墨迹可能继续覆盖新幻灯片（由现有状态流推断，实屏未测）。
4. **保存缺口：** .msd/通用自动保存保留本项目页面，不记录 PowerPoint/WPS 会话、PPT 文稿/幻灯片身份；没有 PPT 切页前快照、随演示结束落盘、重开对应课件恢复或写回 PPTX。
5. **进退缺口：** 只存在本软件/白板/绘图状态切换；没有“演示开始时进入批注或保持鼠标、退出恢复演示前状态”的选项/事件绑定。
6. **快捷键与测试缺口：** 无 PPT 自己的快捷键表和场景守卫，也无 PowerPoint/WPS 的连接、页切换、末页、动画、焦点、多文稿集成回归。

### 2.3 现有测试能证明什么

本次**只读定义，执行数为 0**；不把旧报告或测试函数名当成本次通过结果。

- D:/MyScreenDraw/tests/test_canvas_passthrough.py:22–43：mock Windows 样式保留、重复写入抑制、失败不假报成功。D:/MyScreenDraw/tests/manual_mouse_passthrough.py 是需显式运行的跨进程实屏探针，本次未执行；也不是 Office 专项。
- D:/MyScreenDraw/tests/test_project_roundtrip.py:112、129：白板退出/重入保页、初次单页；其自动保存结构测试在 :35。不验证幻灯片绑定。
- D:/MyScreenDraw/tests/test_images_in_project.py:95、141：图片几何与整页 roundtrip。
- D:/MyScreenDraw/tests/test_export_pipeline_610.py:34、90、119、214：PNG 回读、PDF 页数、失败保留旧目标和取消清理；不验证“课件背景 + 墨迹”逐页截图的身份/时间一致性。
- D:/MyScreenDraw/tests/test_lifecycle_regressions.py:112、145：成功保存才退出、保存失败不重启；并非 PPT End 事件处理。
- D:/MyScreenDraw/tests/test_text_workflow.py:1848：延迟文本快照不能落到另一白板页；可借鉴为未来幻灯片异步回调的负例，不是已实现 PPT 测试。

## 3. 参考样本身份与原配置事实

| 样本 | 本地绝对路径 | 版本（主控确认；哈希与前期静态身份记录一致） | 本次 SHA256 / 架构 |
|---|---|---|---|
| ICA | D:/王程睿的应用程序/下载/屏幕批注/Ink.Canvas.Artistry/Ink Canvas Artistry/Ink Canvas Artistry.exe | 4.9.4.0 | 003a91901624e631bdf68f2d06c048a8858fcc6964ee67f09bb09240f863c7f7；PE I386，CLR 0x20003 含 32BITREQUIRED |
| CE | D:/王程睿的应用程序/下载/屏幕批注/InkCanvasForClassCE/InkCanvasForClass CE/InkCanvasForClass.exe | 1.7.18.10 | 541aa5c4e7f93046b5b1d2c9fe2050c16ea16d459c0e4ac7747389999b66db14；PE I386，CLR 0x1 ILONLY，不能据 PE 头断定只跑 32 位 |
| Inkeys | D:/王程睿的应用程序/下载/屏幕批注/Inkeys智慧教/Inkeys20260502a-x64/Inkeys.exe | 目录 20260502a；EXE 1.0.0.1 不等于发行版本日期 | e7ae482832925d393548d0266a7314f18e062eb6d20bce54ff38576dac7fbf76；原生 x64，无 CLR |
| Inkeys 桥 | D:/王程睿的应用程序/下载/屏幕批注/Inkeys智慧教/Inkeys20260502a-x64/PptCOM.dll | 仅确认字节/组件，不从文件名推断兼容版本 | dea8e4a7d3ea38f38b11de3f416083557e4162f05787ec4f921d71eda2b22a1d；PE I386，CLR 0x1 ILONLY |

本地 ICA 存在 PptApplication_SlideShowNextSlide 标识；CE 存在 PPTInkManager/TryNavigateNext/PPTROTConnectionHelper；Inkeys/PptCOM.dll 存在 PptComService/NextSlideShow。**标识证据只确认表面存在，不作为执行成功或源码全等证明。**

第一方固定版本来源：ICA 18246e05f2cd24414059751ef76d923c2a45b2ca；CE 8383002b5cc263e5bdf9104b3b559005d3a8b1c4；Inkeys b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0。对应版本定位沿用 D:/MyScreenDraw/docs/research/annotation-process-conflict-research-2026-11-14.md:62–76，PPT 源码本次另行匿名读取。没有宣称源码与二进制可重现构建一致。

### 3.1 配置只说明当前字段，不说明运行有效

| 配置绝对路径 | 只读观察到的 PPT 相关值 | 限定 |
|---|---|---|
| D:/王程睿的应用程序/下载/屏幕批注/Ink.Canvas.Artistry/Ink Canvas Artistry/Settings.json | powerPointSupport=true；isSupportWPS=true；进入放映显示画布=true；PPT 墨迹/截图自动保存=true；放映自动折叠=false；手势翻页=false | 文件中的设置；不证明有成功检测、保存或 WPS 兼容 |
| D:/王程睿的应用程序/下载/屏幕批注/InkCanvasForClassCE/InkCanvasForClass CE/Configs/Settings.json | powerPointSupport=true；isSupportWPS=false；isShowCanvasAtNewSlideShow=false；PPT 墨迹/截图保存=true；放映自动折叠=true；useRotPptLink=false；页码点击/长按=true；enablePPTTimeCapsule=true | **原配置当前关闭 WPS/ROT，不可把软件“可选支持”写成原样本启用了它**；不运行原目录 |
| D:/王程睿的应用程序/下载/屏幕批注/Inkeys智慧教/Inkeys20260502a-x64/opt/pptcom_configuration.json | FixedHandWriting=true；MemoryWidgetPosition=true；ShowBottomBoth=true；ShowBottomMiddle=true；ShowMiddleBoth=false；ShowLoadingScreen=false；三个缩放值均 1 | PPT 配置独立于 deploy.json（I8）；本次发现/读取该文件，不从 deploy.json 的缺少字段误判“无 PPT 设置” |

不转存自动保存位置、设备标识或整份配置。CE 的自动结束其他批注程序、自动更新、遥测风险遵守主控补充：**不得直接运行原目录**。主控拟在私有隔离副本中做界面检查；本研究未制作或运行副本。

## 4. 三款 PPT 功能可证据化对照

### 4.1 Ink Canvas Artistry（ICA）

- **检测/进退（S 高，安装行为 M/U）：** MW_PPT.cs 用 Marshal.GetActiveObject("PowerPoint.Application")，注册 PresentationClose、SlideShowBegin、SlideShowNextSlide、SlideShowEnd；若已在放映可进入 Begin 处理（A1）。WPS 主要体现为进程/支持开关与兼容 Office COM 路径，所读文件没有 CE 那样单独 kwpp.Application 的显式连接，不能推断不同 WPS 产品一定可连。
- **导航（S 高）：** 指定 SlideShowWindows[1]，Activate 后 View.Previous()/Next()；另有开始 SlideShowSettings.Run 与退出 View.Exit（A4）。值得借鉴的是可触摸的两侧/底部导航与结束入口（A2）；索引 1 和静态全局文稿状态不构成多窗口正确性保证。
- **按页墨迹（S 高）：** 放映开始建立 memoryStreams；切页时 Strokes.Save 旧页、清画布/撤销栈、载入目标页的 StrokeCollection；返回旧页可按缓存恢复（A2/A3）。它不是将墨迹写进 PPTX，而是独立 .icstk 文件。
- **持久化（S 高）：** 目录以 Presentation.Name + Slides.Count 命名，结束时写 Position 与 0001.icstk 等（A3）；不是原子事务，失败分支可能删除对应文件。借鉴用户能力，不借鉴可能破坏旧文件的失败方式。
- **风险（I 高依据）：** 页 key 使用 CurrentShowPosition，名称变量 previousSlideID 不等于 PowerPoint SlideID；自定义放映位置不等于原文稿索引（M3/M4）。同名同页数课件会落到相同目录。源码还有提示后修改隐藏页/自动播放设置的分支（A1），不能照搬成后台静默修改课件。

### 4.2 InkCanvasForClass CE

- **检测（S 高）：** 初始化选择 ROTPPTManager 或 ComPPTLinkManager（C1）；内层 PPTManager 尝试 PowerPoint.Application，启用 WPS 后另尝试 kwpp.Application，注册事件（C2）。ROT helper 枚举文稿对象并按放映/前景优先级选实例（C3/C4）。这是能力增强，不是多窗口完美解决。
- **按页保存/恢复（S 高）：** 页面改变先序列化当前 Strokes 到 prev，再清空、更新目标、异步载入目标页；载入完成时检查 _currentSlideShowPosition == loadingPage，防止旧异步结果加到新页（C6）。独立 PPTInkManager 有保存锁、重复切页保护、.icstk 序列化/恢复（C8）；主窗口另有 _memoryStreams 数据流，不能用单个 helper 的存在概括所有路径。
- **文稿身份（S 高）：** Name + Slides.Count + HashHelper.GetFileHash(FullName)（C9/C10）。**GetFileHash 实际是路径字符串 UTF-8 的 MD5 前 8 位，不是课件内容哈希。** 比 ICA 同名同页数目录更有区分，但移动/重命名会改变身份，同一路径替换课件/重排页面仍有错配风险；页数据仍按数字索引。
- **页码点击/预览（S 高）：** 页码点击检查已连接/正在放映；增强预览生成 Slide.Export PNG 缩略图，否则尝试宿主 SlideNavigation；点预览跳指定页（C15/C16）。缩略图有真实生成与选择调用，不只是设置项。图像生成的临时文件、耗时、WPS 方法支持与焦点效果均待验。
- **进入退出（S 高）：** Begin/End 对应自动折叠、可选进入批注、逐页写盘（C5/C7）。必须区分折叠、鼠标穿透与隐藏软件：三种不是同一状态。
- **快捷键风险（S 高）：** MW_Hotkeys.cs 在“退出放映按钮可见 + currentMode==0”时将滚轮、Down/PageDown/Right/N/Space、Up/PageUp/Left/P 映射为导航（C14）。此处没有看见文本编辑/IME/修饰键/目标焦点等完整守卫，也没有据此证明全局 hook 不重复处理。**不建议照抄单字母/空格作为默认全局翻页键。**
- **必须纠正的设置名误读（S 高）：** SkipAnimationsWhenNavigating 在 ComPPTLinkManager 只是委托属性；所读 PPTManager 和 ROTPPTManager 的 Next/Previous 链调用的是 View.Next()/Previous()，没有据该属性改为明确跳动画的动作（C11–C13）。设置变化另影响主窗口 Activate 等，不足以宣称“跳动画已验证”。动画效果留给主控实测。
- **PPTTimeCapsule 不是批注时光机（S 高）：** 控件有 clock/countdown timers、DateTime.Now、parent TimerControl，是时钟/倒计时（C17），不可推荐成“按页历史恢复”。
- **不借鉴 WPS 进程结束（S 高）：** 窗口消失检查后有释放 COM、CloseMainWindow、等待和兜底 Kill（C19）。PPT 集成功能不得为“断开/退出放映”杀掉 WPS 或其他演示实例，避免伤及用户文档。

### 4.3 智绘教 Inkeys

- **桥接/检测（S 高，安装行为 M/U）：** 原生宿主经 PptCOM 服务交互（I5）；C# 源码有 ROT 候选、PowerPoint.Application/KWPP.Application/Wpp.Application/WPP.Application 的 ProgID 与轮询/事件处理（I1/I3）。本地独立 PptCOM.dll 为 ILONLY，源码 csproj 为 AnyCPU/.NET Framework 4.0（I10）。不能由 ProgID 列表推断所有 WPS 桌面版本、商店/受限版本都能用。
- **焦点（S 高）：** 获取演示 HWND、尝试 SetForegroundWindow/COM Activate；识别 helper 比较 PID，并对 wps*/wpp* 有跨进程名称启发式（I2/I5）。**同 PID 多个文稿/窗口与 WPS 名称规则仍可能歧义，不能替代准确目标窗口绑定。**
- **控制（S 高）：** .View.Next/Previous/Exit、SlideNavigation.Visible 调用；末页多一层 check/polling 保护，源码仍有“没有结束放映页”的 TODO（I4）。不是已经证明末页不退出/不双翻。
- **固定墨迹有实现证据（S 高）：** 固定模式页变化时存 PptImg.Image[旧页]、调用 SaveScreenShot，返回时恢复 PptImg.Image[目标页]（I6/I7），不只是 I9 文案。这里是图像画板缓存，不是可编辑矢量 ISF 墨迹，不是 PPTX 内嵌 Ink。
- **保存边界（U）：** 截图调用可确认，但未闭合“文稿稳定身份 + 全页可编辑数据 + 跨退出/重启重载”的持久化链；不宣称重开同课件自动恢复，截图输出成功/合成时间也未实测。
- **值得借鉴的体验（S 高/U）：** 分别显示底部两侧/中部两侧/底部主栏，记忆位置和独立缩放；插件状态/错误/帮助入口明确（I8/I9/I11）。界面文案宣称支持 PowerPoint 2007/WPS 2013 及以上，只能记为第一方声明，不是本次兼容性验证。

## 5. 建议借鉴的六项能力（研究优先级，不是实施设计）

| 项 | 优先级 | 用户价值 / 可借鉴点 | 技术限制与不能照搬处 | 建议验收 |
|---|---|---|---|---|
| R1：可见、可取消的 PPT 连接与明确目标 | **P0** | 显示“未连接/已连接/正在放映/暂不可用”，区分 PowerPoint 与 WPS，避免看见编辑器就切批注；参考 CE ROT 与 Inkeys 诊断（C1–C4、I1–I3、I11） | 普通用户权限；断线只断开本软件引用，不创建/退出用户演示进程；多候选不能静默选错 | T1/T2/T3/T9 |
| R2：受保护的前后翻页、页号与结束入口 | **P0** | 可触摸上一/下一、当前/总页、显式结束演示；允许触摸批注与遥控并用（A4、C11、I4） | 必须识别目标放映窗、边界/自定义放映/动画语义；控件点击不等于全局任意键注入；末页结束须有明确策略 | T4/T5/T6/T8 |
| R3：每张幻灯片独立墨迹，返回不串页 | **P0** | 真正达到“笔迹固定在课件页上”；参考 ICA/CE ISF 与 Inkeys 缓存、CE 异步页守卫（A3、C6、I6/I7） | 区分文稿身份、真实幻灯片身份、show position；不能仅名称+页数；自定义顺序/重排/换文稿必须隔离 | T4/T7/T10/T11 |
| R4：切页/退出保存及可恢复的外部批注 | **P0** | 展示保存位置/结果，结束与异常时不丢最后一页；保留可编辑数据，并可选截图作为课堂记录（A3、C7/C8） | sidecar 项目 != 写回 PPTX；旧成功快照不能被失败覆盖；截图必须与旧页墨迹/课件背景一致；不开隐式全桌面截图 | T10/T12/T13 |
| R5：轻量可调整导航与按需缩略跳页 | **P1** | 底部/侧边布局、透明度/大小、记忆位置；按需预览页后跳转，不强制多条常驻工具栏（A2、C15/C16、I8/I9） | 多屏/DPI 与投影可读性；WPS 无 SlideNavigation/Export 时明确降级；长按不能无限翻页；缩略导出不可卡住授课 | T3/T6/T14 |
| R6：可配置演示开始/结束状态恢复 | **P1** | 放映开始可选保持鼠标/进入批注/折叠；结束恢复用户演示前状态，时钟/倒计时作为可选小件（C5/C7/C17） | 不默认自动开白板遮住课件，不修改隐藏页/自动计时，不抢其他应用焦点、不杀 WPS；保存属于 P0 不能等 P1 | T1/T8/T9/T15 |

置信度：R1–R6 的“参考源码存在上述机制”高；“本地参考软件实际稳定效果”中/待验；“推荐在本项目实现后用户体验更好”是研究判断，不是既有事实。暂不推荐全局手势/单字母翻页、写回 PPTX、直接 PPTX 渲染导入或复制参考软件的进程清理策略。

## 6. 技术边界（适配能力的验收边界，不限定实现方案）

1. **PowerPoint COM 与 WPS 分开宣告能力。** PowerPoint 事件、Slide/SlideShowView 是主要第一方契约。WPS 可能实现兼容对象，但版本/ProgID/事件/SlideNavigation/Export/属性不一定完整一致；缺功能要显式降级，不假报“支持所有 WPS”。未安装 Office、COM 注册损坏、只打开编辑器与真正放映应分别显示。
2. **32/64 位分清 in-process 与 out-of-process。** Microsoft M7 说明不能交叉加载不同位数 DLL，但可跨位数调用进程外 COM；因此“x64 MyScreenDraw 必须配 x64 PowerPoint”不是普遍定律，也不能因为 CE/PptCOM 的 PE I386 就判定只能支持 32 位。注册视图、互操作组件、桥 DLL 和完整性级别都可能影响实际可用性，需 x86/x64 Office/WPS 组合实测；不得自动写注册表、装 Office、提权或运行修复包。
3. **COM 生命周期/线程与可用性。** Office COM 引用受 apartment/线程规则约束（M6）；事件、轮询和 Qt 更新不能只因“放后台线程”就认为安全。临时忙/模态框/断线须能退出和重连、UI 不冻结；不能死循环重试、关闭用户 Office，或调用参考的 WPS Kill。
4. **多文稿/多窗口/双屏。** ActivePresentation、SlideShowWindows[1]、前景 PID 是提示，不是唯一目标；同进程下两个演示窗口、同名课件、演讲者视图、独立幻灯片显示器都需要确认关联。不能把用户在另一个 Word/浏览器窗口的输入映射到此前连接的 PPT。
5. **幻灯片身份与事件时序。** CurrentShowPosition 是放映序号，自定义 show 下不等于原文稿页码（M3）；SlideID 在插入/重排后相较 SlideIndex 更稳定（M4），WPS 不具备相同属性时必须降级说明。SlideShowNextSlide 在转场前触发，首张在 Begin 后立即触发（M5）；截图/墨迹不能简单“收到事件就认为底图已经切换完”。
6. **键盘与焦点安全。** 默认不全局截获字母 N/P、Space、方向键、Esc、F12；文字/公式编辑、IME composition、菜单、对话框、教学演练、后台托盘、用户禁用时不应触发导航。若可选遥控映射，应只在已确认的演示会话/目标上下文执行，一次按键只能有一个导航所有者，按下/自动重复/释放不得导致“双翻”。
7. **输入模拟不是免焦点接口。** M8：SendInput 受 UIPI 限制，只能注入相同/更低完整性级别，失败值也不能直接诊断为 UIPI；M9：SetForegroundWindow 受系统限制，调用并不保证成功。不能失败后向当时全局前景盲发 Space/PageDown，也不能强抢焦点。
8. **翻页与动画不是同一动作。** M1 对 Next 的文档语义是下一张，末页在 speaker 模式关闭、kiosk 模式回首页；M2 的 GotoSlide 有 ResetSlide 动画重演参数。键盘/点击“下一步”、COM 导航、跳页/跳动画应分别测试，不能把设置名或调用名称当作实测行为。
9. **保存/隐私边界。** 默认保留自有批注 sidecar，不修改原 PPT/PPTX 文件或隐藏页/动画配置；保存失败保留旧好文件，显示失败与可重试状态。截图与课件原文属于课堂数据，应允许关闭、清理和选择位置；不得上传或把其他显示器/私人窗口顺带截入。

## 7. 可验收测试清单（全部尚未执行）

未来验证分两层：模型/事件序列测试用于去重、页身份、保存失败及焦点守卫；真实 PowerPoint/WPS 与输入/双屏验证用于证明 COM/窗口实际行为。仅 mock 通过不能宣告 Office 兼容。

| ID | 场景与操作 | 必须可观察的通过条件 |
|---|---|---|
| T1 | 未安装 Office/WPS；只有编辑器；先开本软件/先开放映；开始、退出、重开 | 未连接不显示可用导航；Begin/End 仅改变允许的演示状态；普通白板/文稿不被清空 |
| T2 | PowerPoint x86/x64、WPS x86/x64 各单独；共存；COM 无效/受限实例 | 分别报告能力，正确连接目标；失败可诊断/退回普通批注，不自动修注册表/安装/提权 |
| T3 | 同名同页数不同路径文稿；同进程两个文稿/两个放映窗；演讲者双屏 | 页号/按钮/墨迹/保存皆属于选定目标；不能只按 PID 或窗口序号误选；显示器拔插/DPI 改变后可操作 |
| T4 | 三页分别写 A/B/C；触摸按钮、PPT 自带导航、翻页笔、直接跳 3→1→2；重复/乱序页事件 | 各页只见自己的墨迹；页号准确；不因外部翻页遗漏；旧事件不覆盖新页 |
| T5 | 隐藏页、自定义 show 顺序 3→1→5、插入/删除/重排；一页文稿 | 原页身份与 show position 分开，不按序号串页；页边界无越界 |
| T6 | 带分步动画、自动计时、末页黑结束页、无黑结束页、speaker/kiosk；连续点击/长按 | 明确每次动作是下一步还是下一张；无双翻；长按松开停止；末页策略符合提示；不修改课件动画设置 |
| T7 | 起笔未抬笔时切页；后台异步载入 1 页延迟，用户已切到 3 页；连续快速切页 100 次 | 未完成笔画不串页；迟到的载入/识别只影响原页或安全丢弃；无重复叠加 |
| T8 | 文本/公式输入、中文 IME、菜单/模态/软键盘中按 Space/N/P/箭头/Esc/F12；按 Ctrl/Alt 组合 | 只执行当前编辑语义/显式软件动作，不翻 PPT、不双重处理；退出幻灯片与退托盘不是混同命令 |
| T9 | Alt-Tab 到浏览器/Word；演示后台；本软件隐藏；权限不同；Office 模态忙/关闭/崩溃 | 不向无关前景发送翻页或抢焦点；不可用时按钮停用/提示；暂忙/重连不冻结本软件，不结束 Office 进程 |
| T10 | 任意页画完后保存/退出/重启/重开；最后一页画完直接结束；断连仍有未保存墨迹 | 对应课件/页恢复可编辑墨迹；最後一页不丢；保存路径与成功/失败明确，旧好文件可读取 |
| T11 | 课件移动/重命名/另存为；原路径替换成新课件；修改页序/页数 | 不把旧课件笔迹静默套到新课件；迁移/无法匹配有明确提示；数据保留而不是删除 |
| T12 | 注入只读目录、磁盘不足、写入中断、损坏单页 sidecar；保存取消 | 不破坏上次成功文件；失败页定位清楚；允许恢复/重试；原 PPTX 字节和用户其他文档未改 |
| T13 | 翻页前截图，自动转场，混合 DPI 双屏，隐私窗口在另屏；截图开/关 | 文件页身份、旧课件底图和对应墨迹一致；不夹入其他窗口/显示器；关闭截图不停止墨迹保存 |
| T14 | 大课件按需预览、缩略图导出失败、WPS 无对应方法、窗口边缘拖布局 | 失败降级可操作；不误选/错页；窗口不跑屏外；预览不阻塞绘图/翻页；未操作时不持续重导出全部课件 |
| T15 | 演示前分别为白板/屏幕批注/鼠标/折叠/托盘；选择自动进入或保持；正常/异常退出 | 按所选策略恢复，不把白板误盖到演示上；关闭演示不退出本软件，不强制显示私密保存窗口 |

P0 验收优先 T1–T13 中连接、输入、页隔离和数据安全场景；P1 体验 T14/T15 不得替代前者。

## 8. 待主控私有隔离副本实屏检查

本次不操作桌面、不排队控制窗口。以下是具体问题，主控自行安排与手掌擦研究错峰；**只在主控已处理自动结束其他软件、更新/遥测等风险的私有隔离副本中进行**。菜单名称中未读取对应汉化字符串者只给源码入口，不能保证本地汉字完全一致。

### ICA 4.9.4.0

1. 设置中的 PPT/PowerPoint 支持、WPS 支持、放映时显示批注、两侧/底部导航、PPT 自动保存（对应 MW_PPT.cs 与本地 behavior 字段）：开始放映后实际是绘图、鼠标还是折叠？结束会恢复什么？
2. 三页各画不同记号，用原 PowerPoint 翻页笔/按钮跳回：墨迹是否真的按页恢复，动画/隐藏页/自定义放映是否错位？
3. 最后页直接 Esc 结束，关闭并重开同课件：是否恢复最后页，Position 是否提示续讲？同名同页数另一课件是否混入？只检查隔离副本新产生的测试数据。
4. WPS 支持打开时实际绑定何种 ProgID/窗口？PowerPoint 与 WPS 同时开是否只能操作第一窗口？请记录明确版本/位数，不以开关亮起作为通过。

### CE 1.7.18.10

1. PowerPointPage.xaml 对应 PPT 设置页：分别检查 PowerPoint 支持、WPS、ROT、进入放映自动批注、自动折叠/结束折叠；原配置 WPS/ROT 关闭，测试条件必须记录开关变化（只改隔离副本）。
2. **跳过动画选项重点核对：** 同一带多个动画的课件，开/关选项，比较 CE 下一按钮、外部遥控与 PowerPoint 原生操作；它改变翻页还是仅改变焦点？报告静态未见跳动画动作，不能预填“有效”。
3. 页码点击、增强预览、长按：显示自有缩略还是宿主导航？松开是否停止、能否无意连续跨多页？WPS 不支持时有何降级提示？
4. 打开“PPT 时间胶囊”：确认时钟/倒计时、遮挡与屏幕位置；**不要把它当成笔迹时光机**。
5. 文本/IME 输入期间按 N/P/空格/箭头/滚轮是否误翻；Alt-Tab/演讲者视图、双文稿后是否操控错窗；快速跳页时墨迹有无迟到叠加。
6. 退出放映、杀掉测试 Office 实例、写只读保存目标分别观察错误呈现和最后页保存；不可在原目录验证 WPS 清理，不允许因此损害用户其他 WPS 文档。

### Inkeys20260502a-x64

1. 设置 → 插件 → **PPT演示助手 3 Lite** → 基础逻辑“墨迹固定在对应页面上”、显示加载页面；控件显示中的底部两侧/中部两侧/底部主栏、控件位置记忆、三个缩放（I9）：实际可否分开控制，双屏时随哪个屏幕？
2. 连接状态/错误码/“解决方案”入口是否清楚？只观察本地提示，**不要点击执行重装/修注册表/提权流程**。
3. 固定墨迹开/关后，各页往返、末页/无黑结束页、PPT/WPS 双开：是否串页、双翻、抢焦点？同 PID 多窗口能否区分？
4. 退出/重启并重新打开同课件：是重新得到可编辑逐页批注，还是只能看到课堂历史截图？确认截图/缓存/持久化的实际区别；源码证据尚不能证明前者。

**主控回填建议：** 软件/Office/WPS 版本与位数、隔离副本开关值、测试课件页/动画结构、实际输入动作、实屏结果、是否出现可读的错误/保存产物；不复制用户原课堂内容。PPT 当前代码盘点已在本报告完成，无需主控重做。

## 9. 来源索引

### 9.1 固定 commit 第一方源码（本次读取）

- **A1**：[连接、事件注册、WPS 开关及演示文稿提示](https://github.com/InkCanvas/Ink-Canvas-Artistry/blob/18246e05f2cd24414059751ef76d923c2a45b2ca/Ink%20Canvas/MainWindow_cs/MW_PPT.cs#L90-L242)；Ink Canvas/MainWindow_cs/MW_PPT.cs 90–242 行。
- **A2**：[放映开始、导航显示、墨迹载入](https://github.com/InkCanvas/Ink-Canvas-Artistry/blob/18246e05f2cd24414059751ef76d923c2a45b2ca/Ink%20Canvas/MainWindow_cs/MW_PPT.cs#L278-L426)；Ink Canvas/MainWindow_cs/MW_PPT.cs 278–426 行。
- **A3**：[结束落盘和切页保存/恢复](https://github.com/InkCanvas/Ink-Canvas-Artistry/blob/18246e05f2cd24414059751ef76d923c2a45b2ca/Ink%20Canvas/MainWindow_cs/MW_PPT.cs#L427-L550)；Ink Canvas/MainWindow_cs/MW_PPT.cs 427–550 行。
- **A4**：[前后翻页、开始/退出放映](https://github.com/InkCanvas/Ink-Canvas-Artistry/blob/18246e05f2cd24414059751ef76d923c2a45b2ca/Ink%20Canvas/MainWindow_cs/MW_PPT.cs#L555-L684)；Ink Canvas/MainWindow_cs/MW_PPT.cs 555–684 行。
- **C1**：[选择 ROT 或 COM 连接与初始化](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/MainWindow_cs/MW_PPT.cs#L222-L307)；Ink Canvas/MainWindow_cs/MW_PPT.cs 222–307 行。
- **C2**：[PowerPoint/kwpp 连接与事件](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/Helpers/PPTManager.cs#L260-L362)；Ink Canvas/Helpers/PPTManager.cs 260–362 行。
- **C3**：[ROT 枚举和候选优先级](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/Helpers/PPTROTConnectionHelper.cs#L162-L349)；Ink Canvas/Helpers/PPTROTConnectionHelper.cs 162–349 行。
- **C4**：[前景窗口/PID 判定](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/Helpers/PPTROTConnectionHelper.cs#L401-L448)；Ink Canvas/Helpers/PPTROTConnectionHelper.cs 401–448 行。
- **C5**：[放映开始、自动折叠/进入批注](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/MainWindow_cs/MW_PPT.cs#L1011-L1209)；Ink Canvas/MainWindow_cs/MW_PPT.cs 1011–1209 行。
- **C6**：[切页保存、锁定及异步载入页检查](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/MainWindow_cs/MW_PPT.cs#L1269-L1368)；Ink Canvas/MainWindow_cs/MW_PPT.cs 1269–1368 行。
- **C7**：[退出放映与逐页落盘](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/MainWindow_cs/MW_PPT.cs#L1375-L1480)；Ink Canvas/MainWindow_cs/MW_PPT.cs 1375–1480 行。
- **C8**：[独立墨迹管理、序列化和恢复](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/Helpers/PPTInkManager.cs#L134-L359)；Ink Canvas/Helpers/PPTInkManager.cs 134–359 行。
- **C9**：[演示文稿身份](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/Helpers/PPTInkManager.cs#L558-L575)；Ink Canvas/Helpers/PPTInkManager.cs 558–575 行。
- **C10**：[路径字符串 MD5 前缀，不是文件内容哈希](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/Helpers/HashHelper.cs#L13-L33)；Ink Canvas/Helpers/HashHelper.cs 13–33 行。
- **C11**：[导航 GotoSlide/Next/Previous](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/Helpers/PPTManager.cs#L802-L970)；Ink Canvas/Helpers/PPTManager.cs 802–970 行。
- **C12**：[配置属性与导航委托](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/Helpers/ComPPTLinkManager.cs#L40-L91)；Ink Canvas/Helpers/ComPPTLinkManager.cs 40–91 行。
- **C13**：[ROT 导航同样调用 Next/Previous](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/Helpers/ROTPPTManager.cs#L1491-L1617)；Ink Canvas/Helpers/ROTPPTManager.cs 1491–1617 行。
- **C14**：[滚轮、箭头、PageUp/PageDown、字母键映射](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/MainWindow_cs/MW_Hotkeys.cs#L10-L44)；Ink Canvas/MainWindow_cs/MW_Hotkeys.cs 10–44 行。
- **C15**：[页码点击、增强预览、跳页](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/MainWindow_cs/MW_PPT.cs#L2258-L2338)；Ink Canvas/MainWindow_cs/MW_PPT.cs 2258–2338 行。
- **C16**：[Slide.Export 生成缩略图](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/MainWindow_cs/MW_PPT.cs#L2466-L2529)；Ink Canvas/MainWindow_cs/MW_PPT.cs 2466–2529 行。
- **C17**：[TimeCapsule 是时钟/倒计时](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/Windows/PPTTimeCapsule.xaml.cs#L15-L31)；Ink Canvas/Windows/PPTTimeCapsule.xaml.cs 15–31 行。
- **C18**：[设置页入口、WPS、导航、进入批注、时间控件](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/Windows/SettingsViews/Pages/PowerPointPage.xaml#L34-L286)；Ink Canvas/Windows/SettingsViews/Pages/PowerPointPage.xaml 34–286 行。
- **C19**：[WPS 窗口消失后的进程清理风险](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/Helpers/PPTManager.cs#L1409-L1695)；Ink Canvas/Helpers/PPTManager.cs 1409–1695 行。
- **I1**：[PowerPoint 与 WPS ProgID](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/PptCOM/PptCOM.cs#L384-L410)；PptCOM/PptCOM.cs 384–410 行。
- **I2**：[焦点识别含 PID 和 WPS 名称启发式](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/PptCOM/PptCOM.cs#L306-L362)；PptCOM/PptCOM.cs 306–362 行。
- **I3**：[服务轮询、切换及 COM 错误处理](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/PptCOM/PptCOM.cs#L811-L1166)；PptCOM/PptCOM.cs 811–1166 行。
- **I4**：[页码、翻页、结束、导航及激活](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/PptCOM/PptCOM.cs#L1360-L1515)；PptCOM/PptCOM.cs 1360–1515 行。
- **I5**：[宿主调用 PptCOM 与焦点激活](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/%E6%99%BA%E7%BB%98%E6%95%99/IdtPlug-in.cpp#L432-L574)；智绘教/IdtPlug-in.cpp 432–574 行。
- **I6**：[逐页图像缓存和截图保存调用](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/%E6%99%BA%E7%BB%98%E6%95%99/IdtDrawpad.cpp#L1654-L1760)；智绘教/IdtDrawpad.cpp 1654–1760 行。
- **I7**：[固定墨迹切页/恢复、退出状态变化](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/%E6%99%BA%E7%BB%98%E6%95%99/IdtDrawpad.cpp#L1801-L1911)；智绘教/IdtDrawpad.cpp 1801–1911 行。
- **I8**：[独立 pptcom_configuration.json 配置](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/%E6%99%BA%E7%BB%98%E6%95%99/IdtConfiguration.cpp#L588-L667)；智绘教/IdtConfiguration.cpp 588–667 行。
- **I9**：[PPT 演示助手、基础逻辑、控件位置/缩放文案](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/%E6%99%BA%E7%BB%98%E6%95%99/src/i18n/zh-CN.jsonc#L404-L455)；智绘教/src/i18n/zh-CN.jsonc 404–455 行。
- **I10**：[AnyCPU、.NET Framework 4.0、Office Interop](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/PptCOM/PptCOM.csproj#L19-L49)；PptCOM/PptCOM.csproj 19–49 行。
- **I11**：[插件状态和故障帮助入口](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/%E6%99%BA%E7%BB%98%E6%95%99/IdtSetting.cpp#L5496-L5604)；智绘教/IdtSetting.cpp 5496–5604 行。

### 9.2 官方接口与第一方支持文档（2026-11-24 匿名读取）

- **M1**：[SlideShowView.Next](https://learn.microsoft.com/en-us/office/vba/api/powerpoint.slideshowview.next)：下一张及 speaker/kiosk 末页行为。
- **M2**：[SlideShowView.GotoSlide](https://learn.microsoft.com/en-us/office/vba/api/powerpoint.slideshowview.gotoslide)：跳指定页与 ResetSlide 动画重演。
- **M3**：[CurrentShowPosition](https://learn.microsoft.com/en-us/office/vba/api/powerpoint.slideshowview.currentshowposition)：自定义放映中的相对位置。
- **M4**：[Slide.SlideID](https://learn.microsoft.com/en-us/office/vba/api/powerpoint.slide.slideid)：插页/重排不改变 ID 的语义。
- **M5**：[SlideShowNextSlide event](https://learn.microsoft.com/en-us/office/vba/api/powerpoint.application.slideshownextslide)：转场前触发与第一张事件顺序。
- **M6**：[COM Processes, Threads, and Apartments](https://learn.microsoft.com/en-us/windows/win32/com/processes--threads--and-apartments)：COM 的线程/apartment 边界。
- **M7**：[32/64 位 Process Interoperability](https://learn.microsoft.com/en-us/windows/win32/winprog64/process-interoperability)：DLL 装载与进程外 COM 跨位数区别。
- **M8**：[SendInput](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendinput)：UIPI/完整性级别限制。
- **M9**：[SetForegroundWindow](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setforegroundwindow)：激活资格限制。
- **W1**：[Inkeys COM 识别支持说明](https://www.inkeys.top/tutorial/ppt-com)：第一方兼容/故障声明（不是本次验证）。页面含卸载重装/修注册表步骤，**本研究未执行且不建议作为本产品自动处理策略**。

### 9.3 完成核验

本次测试/实屏执行：0；产品代码/测试/第三方配置写入：0。已以 UTF-8 重读并与写入文本核对一致；34 个固定 commit 源码引用的文件均已读取，行号锚点未越界；报告凭据模式检查无命中。本次采样的 4 个 EXE/DLL 与 4 份相关配置在写入前后 SHA256 全部一致。相对于写报告前记录的 Git 状态，唯一新增条目为本报告。以上不声称独占整个工作树：并行主控可能修改其他文件，不能把其他会话的变化误归因于本任务。
