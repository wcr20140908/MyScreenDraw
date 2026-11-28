# 三款屏幕批注软件的同类软件进程冲突处理：只读调研

- 调研日期：2026-11-14，Asia/Shanghai。
- 样本根目录：`<reference-root>`。
- 目的：理解现有产品的“杀掉/关闭同类软件”机制，为 MyScreenDraw 提供安全设计建议；**不实现关闭/杀进程功能**。
- 派发配置：主代理按用户要求以 gpt-6.1-sol / xhigh 创建此只读调研任务。
- 写入边界：仅本报告。静态解析依赖和两项内嵌 PE 资源曾提取到经绝对路径验证的独立临时目录，未写入样本目录或仓库其他路径。

## 1. 摘要：不能把三款软件概括成同一种“杀进程”功能

| 产品及本地版本 | 已证实的冲突处理 | 识别范围 | 本地配置快照 |
| --- | --- | --- | --- |
| Ink Canvas Artistry 4.9.4.0 | 定时构造 `taskkill` 参数，带 `/F` 和 `/IM`；没有先请求正常退出 | 两个开关控制若干硬编码映像名 | 两个关闭开关均 false |
| InkCanvasForClass CE 1.7.18.10 | 同类软件定时分支同样通过 `taskkill` 强制终止；**不是** CloseMainWindow 后再杀 | 八个开关、硬编码映像名及联带进程 | Ink Canvas 与 Inkeys 开关 true，其余六个 false |
| 智绘教 Inkeys 20260502a，版本资源为 1.0.0.1 | 使用内嵌 DesktopDrawpadBlocker 20260502a；按窗口规则 Hide/Move，少量规则 PostMessage(WM_CLOSE) | 17 个产品功能分组、28 条拦截窗口规则，另有检测窗口规则 | 插件 Enable=false、RunAsAdmin=false、SleepTime=5000 |

**事实**：Artistry、CE 的受检主程序没有 Authenticode 签名；Inkeys 的签名检查为 Valid。Inkeys 内嵌助手与该产品官方 20260502a 源码标签中的助手二进制 SHA256 完全一致。

**风险推断**：按映像名强制终止可能覆盖同名多实例及未保存文档；按窗口规则操作比“全部同名进程强杀”粒度细，但不等于不会误匹配、不会丢数据。WM_CLOSE 是否询问保存由目标应用决定。

**建议**：MyScreenDraw 默认只提示冲突并调整自己的窗口；若未来允许教师关闭已确认的批注产品，应以明确产品名单、规范化路径、签名/发布身份及当前 PID 身份共同约束，先温和请求，提供取消与有界等待，超时停止而非自动升级为强杀。不得扩展为学生软件或系统工具的广泛禁用器。

## 2. 范围、证据等级与只读方法

### 2.1 约束及项目上下文

先读取了 `D:\MyScreenDraw\AGENTS.md` 和 `D:\MyScreenDraw\docs\agents\domain.md`。未读取或操作工单；未访问 Issue API。领域布局为 single-context，`GLOSSARY.md` 和 `docs\adr\` 均不存在，按领域说明正常继续，没有创建空文档或 ADR。

工作树开始时已有大量生产、测试、配置和文档修改。本任务不重置、不提交、不更改这些文件。研究技能中“创建后台代理”以及设计技能中的“另写计划、提交、转实现”等步骤与本次明确限制冲突，均未执行；保留其主来源、事实溯源与完成前验证原则。

全程未启动三款软件、安装器、卸载器或内嵌助手；未调用任何进程终止/窗口关闭 API，未注入 DLL，未修改注册表，未操作实屏，未提权。只读获取版本资源、SHA256、Authenticode、PE/.NET 元数据、CIL 和原生机器码，以及公开源码/微软文档。样本内容没有上传到第三方服务。

### 2.2 证据分类

- **F（本地事实）**：受检字节、文件属性、Windows 签名检查、元数据、静态 CIL/机器码、仅相关配置字段。
- **S（官方源码事实）**：固定版本标签解析得到的 commit，以及源码中的实际语句。标签同版本不自动证明本地主程序是可重现构建；两款 .NET 软件的关键控制流另由本地 CIL 交叉确认。
- **I（推断）**：依据 F/S 和 Windows API 语义得出的可能风险，不是本次运行观察。
- **B（边界）**：静态分析不能证明用户曾开启功能、真实执行成功、成功保存数据、所有间接调用或所有插件均已覆盖。

偏移统一为**零基十六进制文件偏移**。CIL 的 IL_XXXX 从方法代码区起算；“指令偏移”指 opcode 所在位置，不是被引用的字符串正文位置。RVA 是相对虚拟地址，不能直接当作文件偏移。原生助手的文件偏移相对提取出的助手 PE；若需定位回 Inkeys 主程序，应加资源起点 `0x1B122C0`。

静态工具：Python 3.11、已有 pefile；临时解出的 dnfile 0.18.0、dncil 1.0.2、Capstone 5.0.9。依赖 wheel 从 PyPI 获取并按其公布的 SHA256 检查，只运行解析器，不把样本 Assembly.Load/反射加载到进程中。不依赖执行反编译后的代码。没有 .NET SDK/全局 ilspycmd 可用，因此 .NET 证据来自元数据和 CIL 解码，不伪称运行了 ILSpy。

未读取日志正文、崩溃信息、设备 ID、点名历史、课堂截图、保存墨迹或记忆数据；配置仅展示本任务相关字段，未转存个人路径和其他完整配置。没有把原始样本、整份字符串、源码镜像、凭据或私钥写入仓库。

## 3. 目录枚举、选择理由与样本身份

### 3.1 实际布局及非主样本

枚举发现顶层正好三个目录分组，未发现重解析点；并非三份单层 EXE：

| 顶层分组 | 文件数 / 总字节数 | 选择的主要对象 |
| --- | --- | --- |
| Ink.Canvas.Artistry | 20 / 21,753,250 | 已展开的 Ink Canvas Artistry.exe；同组安装器仅核对版本/哈希/签名，不运行或解包 |
| InkCanvasForClassCE | 67 / 34,715,192 | InkCanvasForClass CE 子目录内的 InkCanvasForClass.exe |
| Inkeys智慧教 | 11 / 38,835,589 | Inkeys20260502a-x64 子目录内的 Inkeys.exe，以及其中 EXE/237 内嵌资源 |

全目录共 98 个文件。DLL 是依赖，unins000.exe 是卸载器，日志/截图/保存目录不是额外产品；不将它们充数为另一款软件。DesktopDrawpadBlocker 是 Inkeys 内嵌插件，不单独计为第四个产品。

Inkeys 的 installer 子目录含一个更新 .tmp。它虽以 `50 4B 03 04` 开头，但没有 ZIP EOCD，Python zipfile 报 BadZipFile；首条本地记录为 Inkeys.exe，声明压缩长度 29,622,028、原长度 44,449,560，而可用数据仅 8,405,572 字节。**可证实当前文件不是可完整读取的 ZIP；截断/下载未完成只是解释，不认定其具体形成原因。**未修复、未强行解压、未据它声称发现新的可分析发行版本。

### 3.2 主程序：实际名称、版本、哈希和签名

完整样本路径：

1. `<reference-root>\Ink.Canvas.Artistry\Ink Canvas Artistry\Ink Canvas Artistry.exe`
2. `<reference-root>\InkCanvasForClassCE\InkCanvasForClass CE\InkCanvasForClass.exe`
3. `<reference-root>\Inkeys智慧教\Inkeys20260502a-x64\Inkeys.exe`

| 样本 | 字节数 | 版本/产品资源与 .NET 身份 | SHA256 | Authenticode |
| --- | --- | --- | --- | --- |
| Artistry 主程序 | 1,408,000 | ProductName=Ink Canvas Artistry；FileVersion/ProductVersion/AssemblyVersion=4.9.4.0；MVID=fe39ca44-8f23-4ab6-baa4-2ba89060324c | `003A91901624E631BDF68F2D06C048A8858FCC6964EE67F09BB09240F863C7F7` | NotSigned；PE 证书目录为 0/0 |
| CE 主程序 | 23,969,792 | ProductName=InkCanvasForClass，CompanyName=CJK_mkp；FileVersion/ProductVersion/AssemblyVersion=1.7.18.10；MVID=c36f3073-d5ed-4330-98b6-b1b59eb83828 | `541AA5C4E7F93046B5B1D2C9FE2050C16EA16D459C0E4AC7747389999B66DB14` | NotSigned；PE 证书目录为 0/0 |
| Inkeys 主程序 | 29,038,872 | ProductName=智绘教Inkeys，CompanyName=AlanCRL(陈润林) 工作室；FileVersion=1.0.0.1；ProductVersion 指向版本界面，不是可用的语义版本。UTF-16LE 字符串 `20260502a` 位于 0x6CD840、0x6D99D8、0x1B77724，且官方同标签源码 editionDate 一致 | `E7AE482832925D393548D0266A7314F18E062EB6D20BCE54FF38576DAC7FBF76` | Valid；证书表偏移 0x1BAEA00，长度 12,056 |

Artistry PE Machine=0x14C、CLR flags=0x20003（含 32BITREQUIRED）；CE PE Machine=0x14C、CLR flags=0x1（ILONLY，**不能因 PE 头为 I386 就断言只能以 32 位运行**）。Inkeys PE Machine=0x8664，无 CLR 目录，主程序是原生 x64 PE。

Inkeys 签名证书：Subject=`CN=SignPath Foundation, O=SignPath Foundation, L=Lewes, S=Delaware, C=US`；指纹=`DC593879740F334F578F57A871F6E376FC6C998D`；Issuer=GlobalSign GCC R45 CodeSigning CA 2020；时间戳证书 Subject 为 DigiCert SHA256 RSA4096 Timestamp Responder 2025 1。这是当前 Windows Authenticode 检查结果，不是“所有版本永远可信”，也不是“同一个签名主体下的所有程序都是批注产品”。未进行签名绕过。

相关配置的完整路径（仅摘录功能字段）：

- `<reference-root>\Ink.Canvas.Artistry\Ink Canvas Artistry\Settings.json`
- `<reference-root>\InkCanvasForClassCE\InkCanvasForClass CE\Configs\Settings.json`
- `<reference-root>\Inkeys智慧教\Inkeys20260502a-x64\opt\deploy.json`

更新临时文件的完整路径：`<reference-root>\Inkeys智慧教\Inkeys20260502a-x64\installer\new_procedure_1792320716854.tmp`。

### 3.3 辅助文件身份

| 文件 | 字节数 | SHA256 | 结论 |
| --- | --- | --- | --- |
| 同组 Ink.Canvas.Artistry.V4.9.4.Setup.exe | 5,148,421 | `1D11DF56F9ABED036B2D273584958DA29460CACD20D4622EED4FDE66E37D5553` | ProductVersion 去空白后为 4.9.4，ProductName=Ink Canvas Artistry，CompanyName=ChangSakura；FileVersion 为空白；NotSigned。未证明其载荷等于已展开主程序 |
| Inkeys installer/new_procedure_1792320716854.tmp | 8,405,612 | `6429A790548DE18DA3A60D7B28425E940552684BE27E11FCB032BEF8A807054C` | 无完整 ZIP 结构；签名检查 UnknownError/不支持格式，**不是“有效签名”或“确定未签名 PE”** |
| Inkeys 内嵌 EXE/237/2052 | 486,400 | `24DE028E1A429FD12C82CE8F807BA67ECFE8CE8F68086E284EA8D731951F1A4E` | 原生 I386 助手，独立 Authenticode=NotSigned；无可用版本资源，以资源映射、内置版本/SHA 常量及官方二进制字节一致性确定 DesktopDrawpadBlocker 20260502a |

DLL/222/2052 同时作为资源边界校验静态提取，位于 0x1B89098、43,520 字节，SHA256=`DEA8E4A7D3EA38F38B11DE3F416083557E4162F05787EC4F921D71EDA2B22A1D`；它是 PptCOM 组件，不承担本报告所分析的同类窗口拦截。

## 4. Ink Canvas Artistry 4.9.4.0

### 4.1 事实：识别与动作

本地 `Ink_Canvas.MainWindow::TimerKillProcess_Elapsed`：MethodDef token=`0x06000151`，RVA=`0x113EC`，方法文件起点=`0xF5EC`，12 字节 CIL 头、206 字节代码区。官方版本：v4.9.4，commit=`18246e05f2cd24414059751ef76d923c2a45b2ca`。

[[A1] 固定版本的完整关闭分支](https://github.com/InkCanvas/Ink-Canvas-Artistry/blob/18246e05f2cd24414059751ef76d923c2a45b2ca/Ink%20Canvas/MainWindow_cs/MW_Timer.cs#L31-L73)与受检 CIL 对应：

| 开关 | 首先检查的 Process.GetProcessesByName 名称 | 加入的映像名 | 指令证据 |
| --- | --- | --- | --- |
| IsAutoKillPptService | PPTService | PPTService.exe | IL_0017 / 0xF60F 载入名称，IL_001C / 0xF614 调用枚举 |
| 同上 | SeewoIwbAssistant | SeewoIwbAssistant.exe、Sia.Guard.exe | IL_0030 / 0xF628、IL_003E / 0xF636；Sia.Guard 没有独立存在性判断 |
| IsAutoKillEasiNote | EasiNote | EasiNote.exe | IL_005A / 0xF652、IL_0068 / 0xF660 |

参数初始值 `/F` 的 ldstr 指令在 IL_0000 / 0xF5F8；当有目标时，IL_0086 / 0xF67E 引用 `taskkill`，IL_008C / 0xF684 创建 ProcessStartInfo，IL_009D / 0xF695 设置 WindowStyle=Hidden，IL_00A2 / 0xF69A 调用 Process.Start。

这不是直接 P/Invoke TerminateProcess，但**是借系统命令请求强制终止**。本方法未设置 `/PID`、`/FI`、`/T`，不限制到特定窗口、已确认 PID、用户会话或安装路径。只枚举进程名，然后按映像名执行；名相同的多实例可能均被覆盖。

### 4.2 事实：时机、开关、权限和反馈

- [[A2] InitTimers](https://github.com/InkCanvas/Ink-Canvas-Artistry/blob/18246e05f2cd24414059751ef76d923c2a45b2ca/Ink%20Canvas/MainWindow_cs/MW_Timer.cs#L19-L29)将间隔设为 **5,000 ms**。本地 InitTimers token=0x06000150、文件起点=0xF530，5000.0 常量指令在 IL_0048 / 0xF584，set_Interval 在 IL_0051 / 0xF58D。
- [[A3] 配置载入时的启动/停止](https://github.com/InkCanvas/Ink-Canvas-Artistry/blob/18246e05f2cd24414059751ef76d923c2a45b2ca/Ink%20Canvas/MainWindow_cs/MW_SettingsToLoad.cs#L624-L649)：任一关闭开关为 true 时启动，否则停止。LoadSettings token=0x06000113、文件起点=0x8148；对应 Start/Stop 指令在 0x9525/0x9532。
- [[A4] 用户切换开关后保存配置并控制定时器](https://github.com/InkCanvas/Ink-Canvas-Artistry/blob/18246e05f2cd24414059751ef76d923c2a45b2ca/Ink%20Canvas/MainWindow_cs/MW_Settings.cs#L378-L409)：不是仅一次“关闭现有程序”，开启后会持续周期检查。本地 ToggleSwitchAutoKillPptService_Toggled token=0x060000E8，保存调用在 0x71EF，Start/Stop 在 0x721C/0x7228。
- [[A5] 两个开关默认 false](https://github.com/InkCanvas/Ink-Canvas-Artistry/blob/18246e05f2cd24414059751ef76d923c2a45b2ca/Ink%20Canvas/Resources/Settings.cs#L218-L223)。本地 Settings.json 第 42–43 行亦均为 false；只说明磁盘快照，不证明历史运行时状态。
- 受检主程序 manifest 位于 **0x156860**；排除 XML 注释中的示例后，活动元素为 `requestedExecutionLevel level="asInvoker" uiAccess="false"`。受检定时分支没有 runas 或调试特权请求，权限取决于已启动父进程的令牌。高完整性、其他权限域或受保护目标可能失败，不能宣称“必杀”。
- 源码 A1 第 63–69 行是启动命令后立即切换自身状态并显示“希沃白板 5 已自动关闭”；没有等待 taskkill 完成、检查退出码或复查目标是否仍存活；catch 为空。它是**尝试后的宣告**，不是本次或产品运行中经过核实的成功证据。

### 4.3 推断与边界

受检分支没有目标路径/签名校验、关闭前教师确认、未保存数据检测、温和请求、逐个实例选择、超时/取消或结构化失败反馈。硬编码固定名单比通配符小，但仍不足以防止重命名文件/同名软件误匹配以及多实例误关。附带 Sia.Guard 的范围也比“一个桌面画笔窗口”大。

没有先保存/确认的强制结束可能丢失 EasiNote 文档和笔迹；并不证明每次都会丢失。未覆盖该程序每一个依赖/扩展，结论限定为本地明确闭合的受检定时调用链。

## 5. InkCanvasForClass CE 1.7.18.10

### 5.1 事实：同类软件关闭仍是强制终止

本地 `Ink_Canvas.MainWindow::TimerKillProcess_Elapsed`：token=`0x060004CB`，RVA=`0x3AE2C`，文件起点=`0x3902C`，头 12 字节，代码区 779 字节。官方标签 1.7.18.10，commit=`8383002b5cc263e5bdf9104b3b559005d3a8b1c4`。

[[C1] 同类软件关闭分支](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/MainWindow_cs/MW_Timer.cs#L505-L650)与 CIL 一致：

| 开关 | 名称检查 → 强制目标映像 | ldstr 名称指令文件偏移 / 关联行号 |
| --- | --- | --- |
| IsAutoKillPptService | PPTService → PPTService.exe；SeewoIwbAssistant → SeewoIwbAssistant.exe + Sia.Guard.exe | 0x3904F、0x39068 / 511–517 |
| IsAutoKillEasiNote | EasiNote → EasiNote.exe；SeewoStart → SeewoStart.exe | 0x39092、0x390AB / 519–525 |
| IsAutoKillHiteAnnotation | HiteAnnotation → HiteAnnotation.exe | 0x390D5 / 527–531 |
| IsAutoKillVComYouJiao | VcomTeach → VcomTeach.exe + VcomDaemon.exe + VcomRender.exe | 0x390FF，联带字符串指令 0x3910D / 533–537 |
| IsAutoKillICA | Ink Canvas Annotation、Ink Canvas Artistry → 各自同名 .exe | 0x39129、0x39133 / 539–545 |
| IsAutoKillInkCanvas | Ink Canvas → Ink Canvas.exe | 0x3916E / 547–551 |
| IsAutoKillIDT | Inkeys → Inkeys.exe | 0x39198 / 553–557 |
| IsAutoKillSeewoLauncher2DesktopAnnotation | DesktopAnnotation → DesktopAnnotation.exe | 0x391C2 / 559–564 |

初始 `/F` 指令为 IL_0000 / 0x39038；`taskkill` 字符串引用在 IL_01BA / 0x391F2；创建 ProcessStartInfo 在 IL_01C0 / 0x391F8；Hidden 在 IL_01D1 / 0x39209；Process.Start 在 IL_01D7 / **0x3920F**。名称有空格时加入引号，但引号只保证参数边界，**不提供产品身份校验**。

该方法没有调用 CloseMainWindow、发送 WM_CLOSE 或等待温和关闭后再杀。源码中有关“32 位无法精准匹配 64 位桌面批注”的注释只说明作者此处采用名称匹配的理由，不能当作 Windows 的普遍能力限制；本地 CE 的 CLR flags=0x1 也不支持简单断言只能 32 位运行。

### 5.2 事实：周期、配置和权限

- [[C2] InitTimers](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/MainWindow_cs/MW_Timer.cs#L221-L244)：间隔 **2,000 ms**，初始化还会直接启动定时器。本地 token=0x060004C3、文件起点=0x38C10；2000.0 指令在 0x38C39，set_Interval 在 0x38C42，启动 timerKillProcess 在 0x38D9E。
- [[C3] 配置载入后的启动/停止](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/MainWindow_cs/MW_SettingsToLoad.cs#L585-L596)：八开关全关闭则停止，任一开启则启动；本地 LoadSettings token=0x0600044C，对应 Start/Stop 在 0x2E3F4/0x2E401。开关事件也保存配置并控制定时器，例如 IsAutoKillIDT 的事件 token=0x060003AD、文件起点=0x2783C，保存/Start/Stop 分别在 0x2786B/0x278FE/0x2790A。
- [[C4] 固定配置范围](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/Resources/Settings.cs#L530-L553)：八个 bool 自动属性无 true 初值，即新对象的相关默认值为 false，不是任意用户自定义进程名列表。本地 Configs/Settings.json 第 109–116 行：InkCanvas=true、IDT=true，其余六项=false。它们代表**本地持久配置**，不是证明目前程序已经被启动或其他程序已经被终止。
- 本地配置第 125 行 IsAutoEnterAnnotationAfterKillHite=false。C1 第 583–603 行会根据开关在尝试关闭鸿合后切换自身批注状态；这并不是保存目标文档的机制。
- 主程序活动 manifest 在 **0x16DAC38**，requestedExecutionLevel=asInvoker、uiAccess=false。定时方法没有 runas、提权或请求 SeDebugPrivilege。目录存在 UIAccessDLL_x86/x64 等组件，不能据此认为它们在该关闭分支被调用；也不能从该分支推出整款程序绝无其他权限相关行为。
- C1 第 570–572 行只是启动命令；随后按参数中的产品名发送“已自动关闭”通知。受检链无退出码检查或关闭确认；Dispose(Process) 也不是等待命令执行完成。和 Artistry 一样，真实成功与否受权限、竞态和外部程序行为影响。

### 5.3 关键区分：CE 的 WPS 清理使用温和关闭，但不是上面的功能

受检程序集确实含 CloseMainWindow，若只搜索字符串会得出错误结论：

| 方法 | token / 文件起点 | CloseMainWindow 指令 | WaitForExit 指令 | Kill 指令 |
| --- | --- | --- | --- | --- |
| Ink_Canvas.Helpers.PPTManager::SafeTerminateWpsProcess | 0x0600143D / 0xA72F8 | IL_017E / 0xA7482 | IL_018F / 0xA7493 | IL_01E3 / 0xA74E7 |
| Ink_Canvas.Helpers.ROTPPTManager::SafeTerminateWpsProcess | 0x0600152A / 0xB98B8 | IL_0666 / 0xB9F2A | IL_0677 / 0xB9F3B | IL_06CB / 0xB9F8F |

[[C5] WPS 清理方法](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/Helpers/PPTManager.cs#L1584-L1695)依次释放 COM 引用，GC 后等待 1 秒，再 CloseMainWindow，WaitForExit(3000)，未退出则 Kill。[[C6] WPS 窗口消失检查](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/Helpers/PPTManager.cs#L1409-L1459)是它的调用场景；[[C7] 名称回退选择第一个 WPS 进程](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/Helpers/PPTManager.cs#L1370-L1388)说明它也不是所有情况下都由强产品身份验证定位。

该 WPS 路径有“窗口仍存在就暂不清理”的检查，比无条件杀更谨慎，但没有证明目标文档已经保存，3 秒后自动 Kill 仍可能打断保存对话框或后台操作。它不能给八项同类软件 taskkill 分支提供安全性背书。Configs/Settings.json 第 191 行 enableWppProcessKill=true 作为另一个相关配置事实保留，不能仅凭字段名断言全部调用条件；未穷尽其所有监控初始化链。

### 5.4 推断与边界

同类软件分支的固定名单没有路径、签名、PID 创建时间、会话、窗口或教师逐次确认约束；联带 VcomDaemon/VcomRender/Sia.Guard 的操作可超出纯批注浮窗范围。按名称轮询并强制关闭也可能与目标的正常重启/守护机制形成重复冲突。

本地配置恰好允许自动关闭 Ink Canvas 和 Inkeys，**不代表本次运行测试成功、更不代表本次已实际关闭任何程序**。本任务没有进行运行验证；没有因为另有 WPS 保护或进程保护组件就推断八项关闭策略“安全”。


## 6. 智绘教 Inkeys 20260502a：窗口拦截，不宜笼统称作杀进程

### 6.1 事实：内嵌助手的身份闭合

Inkeys 主程序的资源 `EXE / 237 / 2052` 起点为 **0x1B122C0**，长度 **486,400**，提取内容是 I386 原生 PE，无 CLR。其 SHA256 为 `24DE028E1A429FD12C82CE8F807BA67ECFE8CE8F68086E284EA8D731951F1A4E`。

身份交叉证据：

1. [[I1] IDR_EXE4=237](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/%E6%99%BA%E7%BB%98%E6%95%99/resource.h#L34)与 [[I2] EXE 资源指向 DesktopDrawpadBlocker.exe](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/%E6%99%BA%E7%BB%98%E6%95%99/%E6%99%BA%E7%BB%98%E6%95%99.rc#L193-L196)对应。
2. [[I3] DdbEdition 与 DdbSHA256 常量](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/%E6%99%BA%E7%BB%98%E6%95%99/IdtConfiguration.h#L227-L263)写明 20260502a 及完全相同的 SHA256。
3. 匿名读取 [[I4] 该固定 commit 的官方内附二进制](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/%E6%99%BA%E7%BB%98%E6%95%99/exe/DesktopDrawpadBlocker.exe)，长度和 SHA256 均完全相同，Git blob SHA 为 `b734317cab603978ebbde8fe57f32a301322e0a2`。这里比较的是内嵌助手，不是宣称 Inkeys 整个主程序的可重现构建已证明。
4. Inkeys 固定标签 20260502a commit=`b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0`；配套 DesktopDrawpadBlocker 标签 20260502a commit=`78bf09c5b60df96be197db5c4490845c13f55cf0`。**不以 20261019a 或仓库最新 main 的实现冒充本地版本**。

内嵌助手自身未签名，但它的受检字节处于这份签名 Valid 的 Inkeys 主程序内；源码也对外置助手做内置 SHA 校验。**这一校验校验的是自带插件，不是被拦截软件的发布者、签名或安装路径。**

### 6.2 事实：识别规则不是只看进程名

[[D1] IsMatchWindow](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbIntercept.cpp#L245-L375)检查各个已 enable 的条件，失败任一项即不匹配：

- 窗口标题：GetWindowText，按 wregex 的**整串匹配**，不是 Contains；[[D2] RegexMatch](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMatch.cpp#L3-L14)遇到无效正则返回 false。
- 窗口类：GetClassName，同样 regex_match。
- 窗口 style：按指定 Subset 或 Exact 比较。
- 可选进程名：GetWindowThreadProcessId → OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION) → QueryFullProcessImageNameW → `filesystem::path(fullPath).filename()` → 字符串等值比较。**读取了完整路径，但最终只使用 basename，没有完整路径允许名单，也没有目标签名检查。**
- 可选尺寸：Exact/比例/DPI 缩放/全屏/全高/全宽等；DPI 分支允许约 ±2 像素误差。

[[D3] 枚举过滤](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbIntercept.cpp#L397-L412)先跳过未启用的分组，再评估组内窗口规则。匹配的是特定浮窗及其关系窗口，不是系统上所有某类进程。

下面是**源码编译进本版本的全部 17 个拦截分组**。合并同组多条规则以避免大量复制字符串；完整窗口类/样式/尺寸表达式请按给出的固定源码行复核。

| 分组 | 目标 basename；主要窗口限定摘要 | 实际动作 / 规则数 | 固定源码行 |
| --- | --- | --- | --- |
| SeewoWhiteboard3Floating | EasiNote.exe；标题 Note，WPF 类，全屏等 | Hide / 1 | [77–102](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMain.cpp#L77-L102) |
| SeewoWhiteboard5Floating | EasiNote.exe；空标题，EasiNote WPF 类，全屏等 | Hide / 1 | [104–129](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMain.cpp#L104-L129) |
| SeewoWhiteboard5CFloating | EasiNote5C.exe；空标题，EasiNote5C WPF 类，全屏等 | Hide / 1 | [131–158](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMain.cpp#L131-L158) |
| SeewoPincoSideBarFloating | seewoPincoTeacher.exe；希沃品课——appBar，Chrome_WidgetWin_1 | WM_CLOSE，Self / 1 | [160–184](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMain.cpp#L160-L184) |
| SeewoPincoDrawingFloating | seewoPincoTeacher.exe 的 integration 窗口，或 BoardService.exe 的 WPF 窗口；全屏等 | WM_CLOSE / 2 | [186–238](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMain.cpp#L186-L238) |
| SeewoPPTFloating | PPTService.exe；空标题，PPTService WPF 类，全屏等 | Hide / 1 | [240–268](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMain.cpp#L240-L268) |
| SeewoIwbAssistantFloating | SeewoIwbAssistant.exe；空标题、指定 WPF 类、全屏等 | Hide / 1 | [270–298](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMain.cpp#L270-L298) |
| YiouBoardFloating | WriteBoard.exe；WinYODesktop 或 WinDesktop、指定 WPF 类及尺寸 | Hide / 2 | [300–357](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMain.cpp#L300-L357) |
| AiClassFloating | wisdom_class.exe；TransparentWindow / UIWndTransparent、全屏等 | Hide / 1 | [359–387](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMain.cpp#L359-L387) |
| ClassInXFloating | ClassIn X.exe；ClassIn X / Qt5151QWindowIcon、全屏等 | Hide / 1 | [389–417](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMain.cpp#L389-L417) |
| IntelligentClassFloating | 一条要求 IntelligentClassApp.exe 的桌面小工具；另一条只要求空标题、Office PowerPoint VSTO 类与全屏，**不要求进程名** | Hide / 2 | [419–469](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMain.cpp#L419-L469) |
| ChangYanFloating | ifly.qzk.Toolbar.exe；DrawWindow / Qt5QWindowToolSaveBits、全屏等 | Hide / 1 | [471–503](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMain.cpp#L471-L503) |
| ChangYan5Floating | 同一 basename；DrawWindow / Qt5152QWindowIcon、全屏等 | Hide / 1 | [505–537](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMain.cpp#L505-L537) |
| Iclass30SidebarFloating | teach.exe；控制工具条/ctrltool、浮动工具条/fold_ctrl | Move / 2 | [539–585](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMain.cpp#L539-L585) |
| Iclass30Floating | teach.exe；工具栏、draw_CTransDrawWnd、左/右翻页、PPT 缩略图等特定窗口 | Move / 5 | [587–739](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMain.cpp#L587-L739) |
| SeewoDesktopSideBarFloating | ResidentSideBar.exe 的 ResidentSideBar/SideBar；EasiSideBar.exe 的 SideToggle | Hide / 3 | [741–814](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMain.cpp#L741-L814) |
| SeewoDesktopDrawingFloating | DesktopAnnotation.exe；空标题，两类 WPF 类、全屏等 | Hide / 2 | [816–868](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMain.cpp#L816-L868) |

这些规则中没有 Artistry、InkCanvasForClass 或 MyScreenDraw 的普通进程强杀项。不能因此证明未来版本/用户外置插件永远不会增加这些项。

具体匹配示例：SeewoPincoSideBar 的条件为标题 `希沃品课——appBar`、类 `Chrome_WidgetWin_1`、basename `seewoPincoTeacher.exe`，作用域 Self；它比只看名称精细。另一方面 IntelligentClass 的第二条没有进程名条件，提示“多特征匹配”并不保证每条都具备同等身份约束。

### 6.3 事实：动作及精确机器码

[[D4] 活动 DdbIntercept 动作](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbIntercept.cpp#L469-L560)：

- Close 分支调用 **PostMessage(WM_CLOSE)**，不直接 TerminateProcess 目标。局部实现先 IsWindow；源码第 503 行是活动语句。第 639 行的另一个 WM_CLOSE 处于第 613 行开始的块注释，**不作为第二条活动调用链**。
- Hide 调用 ShowWindow(SW_HIDE)，可因匹配检测窗口而恢复为 SW_SHOWNOACTIVATE。
- Move 将窗口移到约 `(-32000,-32000)`，见 [[D5] Move 与恢复分支](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbIntercept.cpp#L562-L608)。
- 源码还有 Minimize 分支，但上述 28 条默认拦截规则使用的是 Hide、Move、Close；不能把“存在 API 分支”当作所有规则的动作。

本地助手机器码关键证据：ImageBase=`0x400000`。

| 证据 | 助手 RVA / 文件偏移 | 说明 |
| --- | --- | --- |
| OpenProcess 的参数 `0x1000` | push 在 0x9A74 / **0x8E74**；调用在 0x9A79 / **0x8E79** | PROCESS_QUERY_LIMITED_INFORMATION，用于读取目标名称而非 PROCESS_TERMINATE |
| PostMessageW 前的 `0x10` | push 在 0xA69B / **0x9A9B** | WM_CLOSE=0x0010；其余两个参数为 0 |
| PostMessageW 调用 | 0xA6A4 / **0x9AA4** | 对应 Close 活动动作；定位回主程序文件为 0x1B1BD64 |
| 三处静态直接 TerminateProcess 调用 | 0x34284 / 0x33684；0x3866B / 0x37A6B；0x43515 / 0x42915 | 三处均先从 GetCurrentProcess 取本进程伪句柄，再调用终止；不是这里的目标浮窗关闭 |

助手 IAT 地址 `0x45B158` 对应 GetCurrentProcess，`0x45B15C` 对应 TerminateProcess。第一/第二处附近退出状态分别为 `0xC0000409` / `0xC0000417`；符合自身 fail-fast/运行库终止路径。**存在 TerminateProcess 导入或字符串，不足以认定该产品在强杀同类程序。**这一判断由句柄来源和实际调用参数支持；没有据此声称所有间接调用已被数学上穷尽。

### 6.4 事实：执行时机、配置、权限和停止边界

- [[I5] 启动阶段调用 StartDesktopDrawpadBlocker](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/%E6%99%BA%E7%BB%98%E6%95%99/IdtMain.cpp#L1097-L1098)；[[I6] 启动助手流程](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/%E6%99%BA%E7%BB%98%E6%95%99/IdtPlug-in.cpp#L4267-L4330)在 Enable=true 时准备配置、校验/提取助手再启动。模式被设为 1，即与宿主关联，源码另有宿主/配置关闭检查。
- 配置在 `opt/deploy.json` 的 PlugIn.DesktopDrawpadBlocker 下。本地第 65–89 行：**Enable=false、RunAsAdmin=false、SleepTime=5000**。样本目录未发现已经展开的 DesktopDrawpadBlocker 程序目录或 interaction_configuration.json。因此只能证明功能随主程序内嵌存在，不能说本地插件当前已经在运行。
- I3 的构造器默认 Enable=false、RunAsAdmin=false、SleepTime=5000。17 项中 SeewoPincoSideBar、Iclass30Sidebar、SeewoDesktopSideBar 默认 false，其他分组默认 true；只有总开关启用后这些规则才有作用。本地持久配置也呈同样逐项布尔值。
- [[I7] 界面提供的间隔档位](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/%E6%99%BA%E7%BB%98%E6%95%99/IdtSetting.cpp#L7488-L7529)为 500 ms / 1 s / 3 s / 5 s / 10 s。[[I8] 配置读取](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/%E6%99%BA%E7%BB%98%E6%95%99/IdtConfiguration.cpp#L225-L234)还从 JSON 读取整数 SleepTime；此处未见范围校验，不能把 UI 五档误说成所有手工配置都必定受同样范围保护。规则标题/进程名/动作属于编译代码，受检配置只启用/停用分组，不是任意进程名字或正则编辑器。
- [[D6] 后台拦截循环](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbMain.cpp#L1027-L1056)按配置周期检查关闭信号和配置变化，再拦截；因此也会处理后来出现的目标窗口，不限首次启动时已有窗口。
- [[D7] 窗口事件追踪](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbIntercept.cpp#L102-L135)使用 SetWinEventHook、nullptr 模块、WINEVENT_OUTOFCONTEXT，以及部分规则启用的追踪机制。它不是本任务实施 DLL 注入；本任务没有创建这些钩子或操作任何窗口。源码行为说明：只看轮询间隔不能完整理解某些窗口的持续隐藏/移位。
- 助手活动 manifest 在 **0x72860**，asInvoker/uiAccess=false。I6 第 4322 行在 RunAsAdmin=true 时明确 ShellExecuteW 的 verb=runas，否则普通启动；本地值是 false，但实际完整性仍取决于宿主如何被启动。权限相关选项存在，不能声称产品从不可能请求管理员权限。
- Inkeys 主程序所读 RT_MANIFEST/221 在 **0x1B88EC0** 是 PptCOM COM 激活清单，**不含 requestedExecutionLevel**，不能用它给整款主程序下“不会提权”的结论。主程序虽有令牌相关导入，也不能仅据导入表归因于这个插件。
- [[D8] CloseSoftware](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbConfiguration.cpp#L129-L178)通过 interaction_configuration.json 的 `~KeepOpen` 等状态决定退出；Inkeys 更新/重启助手时写关闭状态并轮询等待，不是向全系统广泛发出杀进程命令。停止是配置/宿主级停止，不是对已经发出的 WM_CLOSE 进行撤销。

### 6.5 推断：更细粒度不等于无数据风险

- [[D9] 默认作用域](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbIntercept.h#L131-L132)是 SelfAndChild；[[D10] CollectChild](https://github.com/Alan-CRL/DesktopDrawpadBlocker/blob/78bf09c5b60df96be197db5c4490845c13f55cf0/DesktopDrawpadBlocker/DdbIntercept.cpp#L417-L465)还收集 owned 顶层窗口。匹配一扇浮窗可能扩大到其子/从属窗口，而这些窗口并没有逐个重新校验目标路径/签名。源码 D4 第 504 行也明确提醒父/子窗口可能因消息传递而关闭。
- WM_CLOSE 可以由应用显示保存确认、拒绝或忽略；它不是“安全保存后成功退出”的保证。D4 不检查 PostMessage 返回值/错误码，也没有等待成功或监测保存提示。其 hasIntercept 仅表示走入尝试处理分支，不代表真正完成关闭。
- 隐藏/移位不直接销毁进程，通常比强终止更可逆，但用户可能暂时找不到已有笔迹或保存入口。部分规则有条件恢复；不能推断停用插件一定恢复所有已隐藏/移位窗口。
- 多特征减少某些误匹配，仍无目标完整路径/签名验证。正则中的未转义点等也不等于密码学身份；目标 UI 更新、DPI/窗口类变化可能造成漏判，其他程序构造相同类/标题可能导致误判。
- 后台持久拦截、事件追踪和默认 SelfAndChild 应与教师授权区分：打开总开关并不是每次关闭的逐次确认。本报告未发现逐窗口未保存文档检查、取消当前 WM_CLOSE 或受检 Close 分支超时反馈。

## 7. Windows / .NET 官方语义与权限底线

以下主来源已匿名读取（HTTP 200），用于解释静态语句，不代替产品运行测试：

| 主来源 | 本报告采用的事实 |
| --- | --- |
| [Microsoft taskkill](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/taskkill) | /IM 按映像名选择进程；/F 指定强制结束；/T 为另一个独立选项。两款 .NET 受检分支没有 /PID、会话筛选或 /T |
| [Microsoft WM_CLOSE](https://learn.microsoft.com/en-us/windows/win32/winmsg/wm-close) | WM_CLOSE=0x0010；应用可以先请求用户确认再 DestroyWindow，是否询问由目标应用处理 |
| [Microsoft PostMessageW](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-postmessagew) | 投递到目标线程队列后即返回，不等待处理；Windows Vista 起受 UIPI 限制，通常只能向等/较低完整性进程发消息，受阻可返回 access denied |
| [Microsoft TerminateProcess](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-terminateprocess) | 需要 PROCESS_TERMINATE；无条件导致进程退出，可能破坏 DLL 全局数据状态；跨进程终止本身也可异步，需另等完成 |
| [Microsoft Process Security and Access Rights](https://learn.microsoft.com/en-us/windows/win32/procthread/process-security-and-access-rights) | OpenProcess 请求权限由进程对象 DACL 等控制；PROCESS_TERMINATE=0x0001，应请求所需最小权限，而非默认 PROCESS_ALL_ACCESS |
| [.NET Process.CloseMainWindow](https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.process.closemainwindow?view=netframework-4.8) | 只是向主窗口发退出请求，应用可确认、拒绝；无主窗口或主窗口禁用时可返回 false。不是 Kill |
| [.NET Process.Kill](https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.process.kill?view=netframework-4.8) | 强制终止接口；文档说明异步性，需要单独验证进程退出。不能当成“保存文档后的正常关闭” |

由此推断：普通用户权限、管理员权限、UIAccess、受保护进程等边界不能用“所有关闭命令都可成功”一句话概括。遇到权限拒绝，应保持用户程序运行、报告“未获权限/未完成”，不绕过保护、注入 DLL、改注册表或自动提升权限。本次没有对这些权限边界做破坏性/交互式验证。

## 8. 面向 MyScreenDraw 的安全设计建议（尚未实现）

### 8.1 三种路线与推荐

1. **推荐默认：只检测/提示，调整 MyScreenDraw 自身浮窗。**不操作别家窗口和进程；允许教师暂时折叠、隐藏或暂停自己的批注输入。兼容性和数据风险最低。
2. **可讨论的显式功能：教师逐次批准后，向已验证的特定批注产品实例发送正常退出请求。**需要产品规则、身份校验、取消和超时；对普通 GUI 可用 CloseMainWindow 或明确已验证顶层窗口的 WM_CLOSE，对无主窗口实例只提示手工退出。不得由名称碰巧相同直接执行动作。
3. **不推荐：自动周期强杀、持续隐藏/移位对方所有窗口，或把同类软件问题泛化为“课堂禁止进程”。**本次不实现，不借本报告给这种方案默示授权。初版安全方案不提供超时自动 Kill；若将来提出强制终止，应另做需求和风险审查，而非悄悄升级温和关闭策略。

### 8.2 明确名单、规范路径、签名/发布身份与 PID 身份联合验证

**最低充分约束不是某一个进程名或签名 CN，而是多项同时成立：**

- 仅建立教师明确启用的、具体批注产品允许名单；每条记录产品 ID、适用版本、期望映像名、经批准的安装根路径、发布签名身份/信任策略、允许的窗口特征及操作范围。默认未知项只提示，不动作。
- 通过系统查询得到进程真实映像路径，规范化为绝对路径并核实链接/重解析后的目标；拒绝相对路径、文件名包含/前缀/通配符规则、未经批准的下载或临时目录。路径与文件名只是匹配条件，不能单独替代签名验证。
- 对真实映像做 Authenticode/链/签名者校验，并结合已确认的产品发布元数据、版本及必要的官方签名描述文件/摘要；不能仅接受资源里的 CompanyName/ProductName，也不能因 SignPath Foundation 这类共享签名主体而允许其签过的所有程序。证书轮换必须有明确审核，不靠绕过校验解决。
- **未签名、不支持验证、校验失败或无法确认发布身份的旧软件：只展示提醒/手动退出指导，不纳入自动关闭范围。**这不是破解旧样本签名的理由。官方已验证哈希可帮助识别研究样本，但不应擅自把研究时的一次文件哈希长期硬编码成执行授权。
- 每次动作前重新绑定实例：PID + 创建时间/稳定进程句柄 + 实际路径 + 当前会话/用户 + 目标 HWND 所属 PID。校验后到动作前仍可能被替换或退出，需防 PID/HWND 复用和文件替换竞态；失败即停止。
- 严格限制本交互用户/会话、明确产品、明确实例；不给管理员目标自动提权，也不借 UIAccess 或调试权限扩大范围。不要把后缀 Guard/Daemon 等进程因名称相近自动联带加入。
- 系统组件、安全软件、教学辅助工具、学生任意程序、远程运维、浏览器等不属于“批注冲突处理”允许范围。禁用任务管理器/编辑器/命令行等行为不在本需求中。

### 8.3 温和关闭、教师确认、取消和超时

建议采用“发现 → 展示候选 → 教师确认 → 复核身份 → 发退出请求 → 可取消的异步等待 → 经核实的结果”状态流程，而不是每两秒启动一次隐藏的强制命令。

- 教师确认面板列出产品、版本、签名状态、实例数及动作范围，明确提示“可能出现保存确认，请先保存”；仅本地展示必要路径，不把完整路径塞进日志。确认权限属于教师当前明确操作，不等同于学生侧的广泛禁用授权。
- 把“关闭一个批注浮窗”和“退出整个产品”分开，不能默认 SelfAndChild，更不能关闭不在名单内的 owned 窗口；文档编辑器/课堂软件的正常保存对话框不得作为拦截对象。
- 先由目标自己的正常退出逻辑处理保存。没有主窗口、模态禁用、目标拒绝、权限不足或退出条件不明时，返回“不支持/等待人工处理”，不无条件回退 Kill。
- 全流程不阻塞主 UI；等待有总预算、有限重试和可见取消按钮。退出请求已投递后，取消只能停止之后的等待/重复操作，**不能承诺撤回已送达的 WM_CLOSE**。目标出现保存对话框或需要人工处理时暂停后续动作。
- 超时意味着“退出未确认”，不是强杀倒计时。允许保留两款软件并行、折叠 MyScreenDraw 或由教师手工完成保存/退出；不再重复发关闭请求去干扰对话框。
- 关闭开关、取消、应用退出或教师更改候选列表后，使用会话/任务代次使旧回调失效，避免一个之前允许的目标在用户反悔后被旧任务继续操作。
- 只有收到进程/窗口实际退出的可验证状态才显示“已退出”。“请求已发送”“目标拒绝/被权限阻止”“超时”“实例已改变”应分开，不能沿用对比样本的先宣告成功做法。

### 8.4 日志脱敏和文档/数据保留

- 按白名单记录规则 ID、应用内部任务 ID、动作类别、阶段、规范化错误类别、数量和耗时；常规日志不记录窗口标题、用户名、完整路径、命令行、名单、课件名称、屏幕内容或任意异常字符串。
- PID 仅在必要且有保留期限的本地诊断中使用；导出优先使用内部匿名实例编号。不可用稳定用户/路径哈希假冒匿名化；明确日志 TTL、删除范围只限自有日志、支持导出前教师确认与预览。
- 操作前保证 MyScreenDraw 自身文档可保存/恢复：当前页面、墨迹、视图和媒体仍归普通课堂文档持久化层；数据健康失败时先提示并暂停涉及退出的动作。
- **绝不删除、覆盖、移动对方课件、墨迹、自动保存、配置或日志来“消除冲突”**；不把进程退出当成对方数据已保存的证明，也不绕过对方保存提示。
- 本次研究原目录中的 Saves、ScreenShot、Logs、设备信息和历史记录保持原样。报告只保留必要的样本身份、最小片段、偏移和公开来源。

### 8.5 与当前项目边界保持一致；将来应保留的说明材料

只读参照：

- `D:\MyScreenDraw\docs\architecture.md` 第 60–85 行：隐藏到后台不等于退出，真正退出应走统一生命周期/保存确认/自动保存排空；文档与不同组件的数据健康状态不能混淆。第 125–127 行强调日志白名单及“已发布/当前源码/测试/计划”状态区分。
- `D:\MyScreenDraw\touch_keyboard.py` 第 96–99 行：已有键盘清理边界明确只清理由自己启动的 PID，预先存在的键盘不触碰。这是**所有权边界的参考**，不是把键盘终止能力扩展成对第三方任意进程的授权。
- `D:\MyScreenDraw\tests\test_update_preservation.py` 第 326–333 行：更新脚本测试约束不能强杀复用 PID 或任意 Python 进程。本任务未运行或修改该测试，引用仅用于现有维护边界。

GLOSSARY/ADR 尚不存在，未发现可引用的正式 ADR 冲突。未来若决定允许操作第三方窗口，应明确这是一条新增信任边界，而非悄悄扩大现有自有子进程清理职责。

未来如果另行获准开发，应保留（**本次不创建这些额外文档/工单**）：

1. 产品允许名单的来源、适用版本、发布身份、路径策略和更新/撤销规则。
2. 教师确认文案、默认关闭状态、取消真实语义、超时不强杀、手动退出方案。
3. 威胁/风险说明：同名进程、PID/HWND 复用、文件替换、UIPI、未保存数据和多实例范围。
4. 数据所有权及保留政策：自身恢复，对方文档/配置/日志绝不清理；日志字段、保留时间与导出脱敏。
5. 模拟/隔离验证计划：无真实关闭的接口替身；无签名/签名轮换/路径异常/权限拒绝/保存对话框/超时/取消/旧回调等场景；日后任何实屏验证必须另获授权，本任务不做。
6. 按发行版本记录实际已实现、已验证与尚计划的行为，避免把“静态查到 API”或“命令已启动”记作“已安全关闭”。

## 9. 分析边界、未能分析的对象及复核摘要

- 未执行任何样本，因而无法提供真实执行时权限、窗口消息处理、退出码、保存对话框或未保存笔迹的运行结论。
- Artistry 安装器未运行/展开；其版本与同目录主程序一致不等于其载荷逐字节已核对。卸载器、第三方通用依赖没有当作额外产品完整反编译。
- 更新 .tmp 缺少完整 ZIP 结构，不能正常列目录/提取；没有假装完成其载荷分析或更新版验证，也没有修复/绕过它。
- 两款 .NET 关键方法在本地元数据/CIL 上闭合；源码使用对应历史 commit。其余程序集、动态插件、自修改和全部间接调用不声称穷尽。
- Inkeys 主程序为原生 PE；本报告没有全面反编译主程序。核心助手取得了本地资源、官方相同二进制 SHA、版本常量、源码、机器码 WM_CLOSE 参数及自身 TerminateProcess 句柄来源的交叉证据。主程序其他令牌/输入/COM 功能不从导入表臆测。
- 三组本地开关是读盘快照，不能据此断言历史授权或当前运行状态。NotSigned、Valid、UnknownError 按本次 Windows 签名检查各自保留，不互相替换。
- 公开源码/API文档均匿名访问，未用仓库说明中的令牌；没有访问或复制更新私钥。没有 commit、push、Issue、PR、代理创建、生产/测试/配置实现。

### 9.1 供人工复核的最小定位

| 对象 | 最小复核入口 |
| --- | --- |
| Artistry 强杀 | 主程序 SHA256 → MethodDef 0x06000151 → 文件 0xF5EC；taskkill Start 指令 0xF69A；A1 源码 31–73 行 |
| CE 强杀 | 主程序 SHA256 → MethodDef 0x060004CB → 文件 0x3902C；Inkeys 名称指令 0x39198；taskkill Start 指令 0x3920F；C1 源码 505–650 行 |
| CE 正常关闭不是同类分支 | PPTManager token 0x0600143D → CloseMainWindow 0xA7482 → WaitForExit 0xA7493 → Kill 0xA74E7；C5 |
| Inkeys 核心插件 | EXE/237/2052：0x1B122C0 + 486,400 字节 → SHA256 与 I4 同；I1–I3 资源映射/版本常量 |
| 助手 WM_CLOSE | 助手文件 0x9A9B 的 0x10 参数、0x9AA4 的 PostMessageW 调用；D4 第 503 行 |
| 助手 TerminateProcess 不可误归因 | 0x33684、0x37A6B、0x42915，前置 GetCurrentProcess；IAT 0x45B158/0x45B15C |
| 当前插件未启用 | 本地 opt/deploy.json 65–89 行，只摘录 Enable、RunAsAdmin、SleepTime，不读取日志来推断运行 |

### 9.2 收尾复核

写入后以 UTF-8 重读报告、检查来源链接和关键证据；重新计算受检主程序/更新临时文件及三份相关配置的 SHA256/文件属性，核对报告写入前后的既有修改文件内容，不运行产品或测试。临时解析/提取目录独立于样本及仓库。具体收尾结果见下。

#### 实际核验记录

- 47 个 GitHub 固定 commit 来源链接的 commit/文件/行号锚点已与匿名获取的源码检查，无越界或错版本锚点；另有 7 个已读取的 Microsoft 官方 API/命令文档来源。
- 写入前，受检的 4 个主/辅助文件与 3 份相关配置的 SHA256、大小和修改时间均未变化；当时已有修改的 20 个跟踪文件与写入前记录的内容摘要一致。此项验证不把其他会话可能产生的变化归因于本任务。
- 临时目录为 `<user-profile>\AppData\Local\Temp\annotation-static-research-GiSGUP`，内容仅是静态解析依赖及提取的 EXE/237、DLL/222。执行过绝对路径/临时根/名称/非重解析点检查，但清理命令被执行环境策略拒绝，未实际删除；**没有改用其他工具绕过拒绝，目录暂时保留**。它不位于样本目录或仓库内，不含截图、课堂文档、完整配置、令牌或私钥。
- 未运行产品、安装器、助手或测试；不以本报告替代运行验收。
- 写入后再次核验：报告 UTF-8 往返一致；三款身份/哈希、事实与推断、API/偏移、教师确认/取消/超时/脱敏/保留及禁止执行边界检查通过；7 个受检文件/配置无变化，20 个既有修改跟踪文件摘要无变化。
