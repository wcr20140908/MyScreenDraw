# SPDX-FileCopyrightText: MyScreenDraw contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# 版本号：见 version.py（唯一来源，代码里统一用 APP_VERSION）
# 更新日志：
# v5.5.1：画布与主面板压过一切浮窗，ClassIsland 永远在上，白板不再闪
# 1. 白板闪的根源不是主面板掉下去（实屏逐毫秒采样，从没掉过），而是旧心跳每 500ms 无条件
#    SetWindowPos 画布/主面板/每个浮窗；白板画布是整块不透明层，每次重排 DWM 都重新合成
# 2. 心跳改成「先审计，有错才改」：topmost_band() 扫置顶带，plan_topmost_order() 以最低的
#    ClassIsland 窗口为天花板，天花板到画布之间有外来窗、画布不在区里、链条乱序才重写；
#    apply_topmost_order() 从天花板起逐个 SetWindowPos(hwnd, 上一个)，整条链贴着天花板排开
# 3. 天花板之上的窗口不归我们管——盖住它就得爬到 ClassIsland 上面去。重写后仍在上面的
#    （UIAccess 之类）记进 _unreachable_topmost 不再反复重写，掉下去了就忘掉
# 4. 零面积 / 被 cloak 的窗口不算盖住了什么；否则系统里的隐形置顶窗会让心跳又变回常态重排
# 5. 选中面板跟随、文字面板、工具提示各自的 force_topmost 一律改为 place_under_ceiling，
#    不再越过天花板
# 6. 实屏探针 tests/zorder_probe.py：无竞争者三阶段零次重写；假精灵球每 300ms 抢置顶
#    ≤430ms 内压回；ClassIsland 在跑且假浮窗硬插到它与我们之间时，ClassIsland 低于我们 0 次
#
# v5.4.0：插入点、闪烁光标、打字不再卡、退出顺带收键盘
# 1. 「越打越卡」不是感觉：实测每键 12.2ms（60 字）→ 19.4ms（180 字）→ 21.6ms（白板
#    180 字）。每敲一个字符都做了四件全量的事——整屏重绘、整页深拷贝、重排整条浮窗链、
#    重新抓焦点；折行还是 O(n²)（每个字符都去量整行的宽度）。软键盘连打必然积压
# 2. 改为：只重绘受影响的那一框（union 前后包围盒）、页面快照合并到 400ms 定时器、打字
#    不重排窗口层级（层级只在浮窗显示/隐藏时才真的变）、折行改成线性（逐字符累加，只
#    在接近边界时才精确量一次）
# 3. 度量全部加缓存：字体度量、单字符宽度、折行结果（按内容+字体规格）、公式排版（按
#    改动计数 _rev，公式树可变不能自己当键）。实测 text_lines 每键被问 3 次、formula_box
#    3～5 次、formula.layout 12 次，入参完全相同
# 4. 「符号面板却没出现」：公式模式下输入控件是【故意留空】的，用户的字只出现在画布上。
#    现在把当前格子投影成一行文本显示出来（formula.project_slot，结构节点占一个占位字符，
#    偏移与插入点一一对应）
# 5. 插入点模型（此前根本不存在）：输入永远追加到末尾、退格永远删最后一个，点到中间也
#    改不了那里。现在插入点是槽内的整数偏移，可点、可用方向键走、可 Home/End，纯文本与
#    公式同一套；面板光标与画布插入点双向同步
# 6. 光标会闪烁了（530ms，跟随 Windows 默认）。此前只有一个静止的高亮方框；闪烁只重绘
#    光标那一条，否则编辑态会永远在重绘
# 7. 折行边界的插入点归属修正：纯软换行处算下一行行首，否则打满一行后光标停在右边框外
# 8. 退出时顺带关掉软键盘：此前没有任何退出路径调用键盘收尾（F12 走 exit_requested →
#    QApplication.quit，main.py 里也没有 closeEvent）。且 SC_CLOSE 对 TabTip 通常只是让它
#    重新 cloak，进程还在跑——用户下次点到输入框它又冒出来，而我们已经退了
# 9. 改用 ShellExecuteExW 启动键盘（同样走 UAC 提升），它能带回进程句柄，从而记下我们
#    启动的 PID；退出时先关窗口、给宽限期、再只终止我们启动的那些。用户自己开着的键盘
#    不动——杀掉它比留着更糟
#
# v5.3.4：层级、数字键、文本换行
# 1. 主面板会闪到符号面板上面：bind_topmost_stack 只把每个浮窗钉到【画布】之上，彼此
#    高低无约束；真实点击激活窗口会让 Windows 重排同 owner 下的其他窗口，而对已在置顶
#    层内的窗口 force_topmost 不改变兄弟高低，拉不回来
# 2. 事后 restack 治不了根（点击引发的重排是异步的，矫正总晚一步，那一步就是「闪」），
#    改为把顺序写进归属关系：chain_floating_owners() 串成 文字→选中→主面板→画布。
#    Windows 保证被归属窗口永远在其 owner 之上，于是没有需要矫正的时刻
# 3. 打不出数字：输入法组字悬着时候选窗是开的，数字键变成「选第 N 个候选」（实测 a 起
#    组字后按 5 得到「阿」）。新增 cancel_ime_composition()，开框/取得焦点时清干净
# 4. 文字超出文本框：text_lines() 原先只按 \n 切分，完全没有换行。现按框宽自动换行
#    （中文任意字符可断，西文优先空格，长串硬断），并把框高撑够到最后一行整行在框内
# 5. 框宽一律不动（用户拖出来的意图），框高不缩到比拖出来的还小（box_min_h，随存档保留）
# 6. 粗细纳入计算：它同时改字号与笔画溢出（描边笔宽的一半溢出到字形两侧）；框高封顶在
#    屏幕可用高度，否则粗细 20 时会长到 4607px，比屏幕还高
#
# v5.3.3：只弹一个键盘，且不再和输入法打架
# 1. 两个键盘先后出现：show() 等 0.6s 没见键盘就把另一个后端也启动了，而冷启动的 osk
#    实测约 1.0s——门槛正好卡在真实耗时上，暖启动看着正常、冷启动就冒出两个
# 2. show() 改为只发起一次请求即返回；换后端交给调用方定时器（3s 升级、6s 才下结论），
#    并用 enforce_single() 兜底：观察到一个出现就立刻关掉另一个
# 3. 无触摸的机器直接用 osk（TabTip 在那里永远不出现），键盘出现时间 3.98s → 0.48s；
#    有触摸的机器仍首选 TabTip
# 4. 用户关掉的键盘不再被硬拉回来、也不再误报「弹不出来」（150ms 轮询代替定点采样）
# 5. 抢激活会取消输入法组字：_refocus_input() 原先无条件 activateWindow()+processEvents()，
#    头 3s 内跑 6 次，正好在用户敲第一个词的时候——中日韩一个字也提交不出来。焦点已正确
#    就立即返回
# 6. 组字期间的原始按键不再被当字符插入（软键盘注入不走输入法，实测串成「z你」）
# 7. 新开文本框不再继承上一个框的组字状态（否则第一下按键被丢掉）
#
# v5.3.2：屏幕键盘真的能弹出来了
# 1. 键盘按钮此前在任何冷启动的机器上都不可能工作，能用纯属侥幸——本次登录会话里若已有
#    别的东西启动过 TabTip 就正常，重启后同一份代码一次也不行
# 2. TabTip.exe / osk.exe 的清单都要求提升，subprocess.Popen 必抛 WinError 740 且异常被吞；
#    改用 ShellExecuteW 走壳层 UAC 路径
# 3. ITipInvocation 只在 TabTip 已在跑时才注册（否则 REGDB_E_CLASSNOTREG），COM 无法自举；
#    与上一条合起来是死锁，被会话状态掩盖成「重启前好、重启后坏」
# 4. Win10 1809+ 真正的键盘是 TextInputHost 的 CoreWindow，且用 DWM cloaked 表示收起；
#    IPTip_Main_Window 只是 0x0 占位窗口，查它的 IsWindowVisible 永远得到「不可见」
# 5. 无触摸数字化仪的台式机上 Windows 压制触摸键盘（Toggle 报成功、窗口恒 cloaked），
#    按机器能力选后端：有触摸先 TabTip，无触摸直接 osk.exe，先试的没出现就换另一个
# 6. 不再谎报成功：show() 只代表已发起请求，界面 700ms/2.5s 复查屏幕，真没出现才提示并说明原因
# 7. 离屏运行禁止启动键盘（键盘是系统级窗口，headless 也会落在用户真实屏幕上）
#
# v5.3.1：修复 5.3.0 的十个报告问题
# 1. 键盘无法输入：新增可聚焦的 _TextInputEdit（画布 NoFocus，键盘无处送字符）；
#    并堵住三个抢焦点的来源——心跳置顶重排、选中面板顶置、面板按钮持有焦点
# 2. 退格/换行按钮改了画布却没同步控件，下次打字会整体回写旧内容
# 3. 面板定位改回复用 _floating_anchor：不压任务栏、被键盘遮挡时翻面、内容变化不重锚
#    （5.3.0 自造第三套定位，一次踩了「压任务栏/被键盘挡/乱跳/层级错」四个坑）
# 4. 点一下不再出文本框（位移 < 12px 视为点击）
# 5. 空文本框统一在 load_page 作废编辑态，并加 discard_empty_text_items 兜底
# 6. 切到非 TEXT 工具无条件收面板与键盘
# 7. 白板模式与批注模式行为一致
# 8. 新增 tests/test_text_workflow.py：只走真实入口的端到端用例。5.3.0 的 381 项
#    测试全是直接调方法，没有一项按过鼠标或敲过键，因此漏掉了全部十个问题
#
# v5.3.0：文本框重做 + 结构化公式编辑器
# 1. 修复停笔定形「光环转完却纹丝不动」：进度环出现前先判可行性，明显不可能成形
#    （开放曲线等）立刻收手，一圈都不画，之后按住多久都保持原样静止
# 2. 文本框改为拖拽定框 + 多行 + 可改色/粗细；旧文件无新字段仍按内容自适应
# 3. 结构化公式编辑器（formula.py）：树而非 LaTeX 字符串，点哪个格子就在哪输入，
#    支持分数/上下标/根号/求和/积分并可嵌套；排版引擎不依赖 Qt，几何可精确断言
# 4. 字母数字交给系统触摸键盘（TabTip，走 ITipInvocation），自己只加符号面板，
#    按类型折叠、展开在键盘上方并按键盘实际矩形避让
# 5. 根号用 QPainterPath 自绘：字体 √ 高度固定且无 MATH 表，自绘才能随内容伸长
#    且保持矢量（SVG/EPS 导出不退化）
# 6. 本版不做 Markdown
#
# v5.2.2：自动保存压缩 + 缩略图层级修复
# 1. 自动保存改 gzip（.json.gz）：纯笔迹页实测 -97.6%；含内嵌图片的页只有 -24.7%
#    （主体是已压缩的 base64 PNG，压不动是预期，已写成测试固定）
# 2. 保留窗口 72 小时 + 数量上限 400 份，最新一份永远保留；内容没变就不写
# 3. 修复清理只按 mtime 排序：同秒写入的文件 mtime 相同，排序退化后
#    「永远保留最新一份」实测保住的是【最旧】那份，超期文件反而留下
# 4. 修复缩略图与子菜单抢置顶：两者都调 raise_floating，压在下面的点不动
# 5. 修复缩略图关闭后实时渲染停不下来（面板被别处 hide 后计时器永久空转）
# 6. 修复清理函数异常分支引用未定义变量导致的 NameError
#
# v5.2.1：笔迹更接近真笔（速度→宽度）
# 1. 快写留细痕、正常速度写正常粗细：笔速按物理尺寸（mm/s）测量，跨屏幕尺寸一致
# 2. 宽度系数上限锁 1.0（只变细不变粗）：「慢＝粗」与停笔定形正面冲突，
#    停笔时手抖会被读成极慢、在用户盯着进度环的那一点涨出墨疙瘩
# 3. 相邻段宽度限幅，避免线条呈串珠状；每指一份速度状态，两指互不干扰
# 4. 修复：多指开关未写入配置，重启即复位（v5.2.0 漏项）
#
# v5.2.0：多指同时书写
# 1. 触控大屏上两名学生可各写一笔：每个接触点一份笔画上下文（_pointer_scope）
# 2. 停笔定形改为每指一个独立计时器，A 指定形不影响 B 指正在写的笔画
# 3. 撤销改为「按 stroke 完成时间入栈」：撤最后完成的一笔，与哪根手指先落笔无关
#    （整页快照无法表达「只撤这一笔」，笔画因此改用增量条目，其余操作仍用快照）
# 4. 单指/鼠标路径保持原样：只有真的出现第二根手指时才接管
#
# v5.1.1：Qt 标准对话框国际化修复
# 1. 文件选择器与自定义颜色选择器正确加载 8 国 qtbase 翻译
#
# v5.1.0：统一文件工作流 + 导入稳定性
# 1. 打开/保存/另存为/导入/导出统一到分组“文件”面板
# 2. 大图在解码器内预缩放；PDF 逐页增量导入并以单次撤销提交
# 3. 修复 EPS RGB colorimage 与 Qt 行对齐填充
#
# v5.0.0：首个公开稳定版
# 1. 版本号统一为 5.0.0（version.py / README / SECURITY / 审计文档同步）
# 2. 国际化完成：补全 i18n theme key（修复测试套件失败）；计算器错误/溢出文案、
#    点名导入对话框改走 tr()，消除硬编码中文
# 3. 关键路径异常收敛：保存/打开/导出/窗口创建改为捕获具体异常类型
#    （OSError / ValueError / json.JSONDecodeError），并经 map_io_exception 映射为
#    用户友好的本地化错误对话框（复用 err_file_missing / err_permission 等文案）
# 4. 新增 SVG（QSvgGenerator）与 EPS（eps_export.py 矢量 PostScript）导出；
#    兑现此前只存在于 i18n 文案与文档中的「矢量导出」承诺
# 5. 新增图片/PDF 导入：页面模型增加 images 对象（PNG→base64 内嵌进 .msd，
#    自包含）；QImageReader 解码图片、QPdfDocument 渲染 PDF 逐页导入
# 6. 发行包合规：PyInstaller 打包纳入 LICENSE 与 THIRD_PARTY_LICENSES.txt
# 7. 新增英文版 README.en.md
#
# v4.8.1：修复 v4.8.0 触控尺寸过度放大造成的 UI 回归
# 1. 撤销全局 QPushButton min-height；它会与上下 padding 相加，把普通按钮实际撑到 50px+
# 2. 主栏按钮恢复紧凑，竖版面板从约 870px 收回约 394px（白板关闭）
# 3. 批注设置的色块/预览条/粗细标签/滑块恢复正常次序与间距
# 4. 横版白板控制区由 5 按钮横摊改回紧凑两行，不再挤乱主题/退出等后续按钮
# 5. 同步修复审查发现的非左键释放中断笔画、撤销后旧停笔计时复活、缩略图抓屏后停更，
#    以及实时缩略图原地移动/改色不更新和重页边界扫描性能问题
#
# v4.8.0：触控大屏专项（横版 UI 修复 + 停笔定形 + 实时缩略图）
# 0. 修复启动即崩溃：样式表引用的 TOUCH_* 常量从未定义，apply_theme 抛 NameError
# 1. 旋转键改为程序化绘制的图标（无文字、不占标题栏），并去掉它的提示气泡
# 2. 白板缩略图实时渲染：面板打开期间按内容指纹比对，落墨即现（当前页取实时内容，
#    不再等松手写回 pages；单页过重时自动退避到慢节拍，不拖慢书写）
# 3. 横版 UI 整改：
#    - 白板控制区按方向重排（竖版两行 / 横版一行），不再把按钮文字压得显示不全
#    - 子菜单锚定到触发它的功能键（横版开在键正下方、竖版与键同高），不再一律贴左上角
#    - 主面板贴屏幕下沿时子菜单翻到上方、贴右沿时翻到左侧；拖动主面板时实时跟随换边
#    - 横竖切换后把面板钳回屏幕内，修复贴边旋转跑出屏幕
# 4. 提示气泡不再被全屏画布压住（心跳会把 QTipLabel 一并抬到画布之上）
# 5/6. 手绘识别重做分类环节：由「阈值级联」改为「建形后量残差、择优采用」，
#    并按合成手绘样本扫参标定拐角检测。梯形不再被判成椭圆、平行四边形不再退化成三角形
# 7. 智能识别的触发时机改为「笔停在末端不动」：抬笔＝保留手绘，停笔＝定形，
#    停留期间笔尖显示进度环；定形后不必抬笔即可接着画
# 8. 触控优化：按钮/滑块/色块统一到 38px 级触控目标，命中容差放宽，缩略图支持手指甩动，
#    并关闭 Windows 的「按住变右键 / 甩动手势 / 等待光环」（它会直接破坏停笔定形）
#
# v4.5.1：恢复白板上页/下页按钮，并修复缩略图列表加载
# 1. 选中工具条：点选/框选图形后，浮动面板新增「复/删/⋯」三个方块按钮——复制（副本贴在
#    旁边不重叠并自动选中）、删除、更多（仅平面图形）：三角形的外接圆/内切圆/中线/高/
#    中位线，矩形对角线/外接圆/内切圆，梯形对角线/高，菱形对角线/内切圆，圆的直径/半径/
#    内接外切正方形/内接三角形，椭圆长短轴/焦点，直线中点/垂直平分线，角的角度调整等
# 2. 框选工具支持直接点选：单击图形/文字/笔迹即可选中并拖动
# 3. 新增图形：菱形（对角 2 点+侧点定宽，手绘识别同步支持）与角（顶点+两边端点，
#    「⋯」里可 ±5° 调整角度、设为常用角、作角平分线）
# 4. 直线端点吸附：点选画线、手绘识别、拖动直线时端点自动吸附到附近直线端点
# 5. 计时器：正计时/倒计时、常用时长预设、分秒上下箭头微调、开始/暂停与重置；子菜单
#    关闭后屏幕顶端居中显示迷你计时器；倒计时结束自动解除静音并调至最大音量+响铃
# 6. 主面板可按住空白处自由拖动，位置退出时记忆
#
# v3.9.2：
# 1. 根治点击闪烁与子菜单叠影：子菜单从主面板拆出，改为独立置顶浮窗；切换子菜单时
#    浮窗先隐藏、在不可见状态下完成换内容/调尺寸/定位再显示——半透明窗口从此不在
#    可见状态下缩放，合成器不再出现新旧画面交替；主面板窗口尺寸恒定（仅白板开关调整）
# 2. owner 绑定只在窗口句柄变化时执行（不再每次心跳重写），心跳不再 raise，
#    消除周期性重合成；子菜单浮窗与选中面板设为不抢焦点（WA_ShowWithoutActivating）
# 3. 选中面板/子菜单浮窗补上主题样式（此前独立顶层窗口吃不到面板样式表）
#
# v3.9.1：
# 1. 修复面板被全屏画布压住无法操作：面板/选中面板通过 GWLP_HWNDPARENT 绑定为画布的
#    owned window，系统级保证 Z 序永远在画布之上；切换穿透/绘图导致画布句柄重建时，
#    心跳自动重新绑定自愈
#
# v3.9.0：
# 1. 智能识别常驻：移除独立的「智能图形」工具，批注笔从启动起就自动识别笔迹——画得接近
#    直线/三角形/矩形/平行四边形/梯形/圆/椭圆时松手即转为标准图形，其余笔迹原样保留；
#    连画 3 段共线短线合成虚线；批注设置里可一键开关；撤销一次找回原笔迹、再撤销回落笔前
# 2. 移除手写文字识别功能及 winsdk 依赖
# 3. 修复面板残影/按钮高频闪烁/穿透与绘图模式看似自动跳变/撤销清屏点不中：子面板显隐后
#    窗口尺寸强制同步收紧并整窗重绘，杜绝旧画面残留；心跳置顶去掉 raise 与强制显示标志，
#    频率降为 500ms
# 4. 穿透模式下点选任意绘图工具自动切回绘图模式，不再出现「画不出来」
# 5. 修复小屏启动时面板顶出屏幕；按钮 emoji 乱码改纯文字
#
# v3.8.0：
# 1. 智能图形：随手画的笔迹松手即自动识别为标准图形；连画 3 段共线短线自动合成虚线
# 2. 手写识别：笔迹停顿后识别为楷体文字（本版已移除）
#
# v3.7.0：
# 1. 图形重做：平面图形改为「点选确认」——三角形点 3 顶点、圆用圆心+圆周点、梯形第 4 点自动
#    吸附保证平行；右键取消取点；立体图形（长方体/正方体/圆柱/圆锥）保留拖拽
# 2. 导出合并：快速截图并入导出；「导出」按钮点开后选 PNG / PDF
# 3. 白板收纳：上页/页码/下页/新页/黑白板切换默认隐藏，进入白板后才显示
# 4. 配置持久化：颜色/粗细/透明度/主题/橡皮/放大镜设置退出时保存，启动时恢复
#
# v3.6.0：
# 1. 导出：新增 PNG / PDF 导出，白板模式按页导出（PDF 合成多页），批注模式导出屏幕+批注
# 2. 荧光笔：颜色/透明度/粗细可调，整笔合成描边保证重叠不叠色，笔迹长期保留不淡出
# 3. 放大镜：进入时冻结屏幕，镜头跟随鼠标，倍率按 50% 步长调节（滚轮亦可），镜面大小可调
# 4. 修复：截图/导出时浮动的选中面板不再入镜
#
# v3.5.0：
# 1. 撤销重做：改为整页快照栈，严格按操作时间顺序回退，新增「重做」按钮
# 2. 撤销覆盖：笔画、橡皮、图形、文本、改色改粗细、移动缩放旋转、清屏全部可撤销
# 3. 日志治理：events.jsonl 超过 1MB 自动轮转，最多保留 3 份，总占用不再无限增长
#
# v3.4.0：
# 1. 垂直压缩：设置布局对齐方式为 AlignTop，彻底消除按钮之间的空缺感
# 2. 紧凑布局：Spacing 设置为 2，取消所有 Stretch，让面板像工具箱一样精致
# 3. 箭头重装：严谨补全批注与橡皮的微调箭头（▲/▼），步长精确为 1
# 4. 交互：默认绘图模式，左侧居中，一键切换工具高亮，二键横向开启紧凑菜单

import sys
import os
from pathlib import Path

# An explicit OCR probe must exit before normal startup, mutexes, user files or
# native hooks. It only paints a synthetic image in memory, with Qt offscreen.
if __name__ == "__main__" and "--smoke-ocr" in sys.argv[1:]:
    from ocr_smoke import main as run_ocr_smoke
    raise SystemExit(run_ocr_smoke(sys.argv[1:]))

from runtime_paths import RuntimeContext, RuntimePaths
from teaching.bootstrap import parse_practice_request

# Private arguments must be validated before importing Qt, configuring logs or
# creating ordinary directories. A malformed internal launch must never fall back.
APP_DIR = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
RESOURCE_DIR = getattr(sys, "_MEIPASS", APP_DIR)
try:
    PRACTICE_REQUEST = parse_practice_request(sys.argv[1:], app_dir=Path(APP_DIR),
                                              resource_dir=Path(RESOURCE_DIR))
except (ValueError, OSError):
    sys.stderr.write("MyScreenDraw: invalid teaching practice request\n")
    raise SystemExit(2)
RUNTIME_CONTEXT = RuntimeContext(PRACTICE_REQUEST.paths if PRACTICE_REQUEST is not None
                                 else RuntimePaths.for_normal(Path(APP_DIR), Path(RESOURCE_DIR)))
globals().update(RUNTIME_CONTEXT.paths.module_aliases())

# Ordinary Windows startup claims its per-session mutex before importing Qt,
# pynput, or the rest of this large module. A duplicate process can therefore
# notify the existing QLocalServer and exit without constructing any UI.
_INSTANCE_STARTUP = None
if __name__ == "__main__" and PRACTICE_REQUEST is None:
    from single_instance_bootstrap import preflight_startup
    try:
        _INSTANCE_STARTUP = preflight_startup(sys.argv[1:])
    except (OSError, RuntimeError) as exc:
        sys.stderr.write(f"MyScreenDraw: single-instance preflight failed: {exc}\n")
        raise SystemExit(1)
    if _INSTANCE_STARTUP.role == "secondary":
        raise SystemExit(0)

from teaching.measurement_actions import measurement_action, measurement_drag
from teaching.toolbox_actions import (toolbox_action, teaching_timer_toggle,
    teaching_timer_finished, teaching_spotlight_move, teaching_magnifier_move,
    record_magnifier_paint)
from teaching.interface_actions import interface_action
from teaching.feature_actions import lesson_dialog, profile_action
from teaching.roam_actions import (begin_roam_action, finish_roam_action,
                                   cancel_roam_action, observe_roam_touch)
from teaching.file_actions import teaching_autosave_setting
from teaching.text_actions import (teaching_text_change, teaching_input_change,
    teaching_text_input_action, teaching_text_panel_action, teaching_text_finish,
    teaching_formula_insert, teaching_cursor_move, teaching_symbol_group, teaching_text_format,
    teaching_symbol_action, same_original)
import errno
import ctypes
import ctypes.wintypes
import uuid
import json
import math
import time
import threading
import random
import csv
import base64
import logging
import ast
import contextlib
from collections import Counter
import copy
import tempfile
from export_pipeline import export_document, ExportResult, ExportFailure
from stroke_cache import StrokeGeometryCache
from ink_stroke import NIB_VERSION, RealtimeStroke, event_time, ink_outline
from board_view import BoardView, BoardGesture
from palm_eraser_qt import PalmCanvasController
from custom_colors import (CustomColorsDialog, normalize_custom_schemes,
                           palette_from_theme, resolved_theme)
from recovery_dialog import RecoveryDialog
import zipfile
import shutil
import stat
import re
import subprocess
import urllib.parse
import urllib.request
import urllib.error
import hashlib
from datetime import datetime
from board_backgrounds import (normalize_background, render_background, background_bounds,
                               normalize_background_options)
from concurrent.futures import ThreadPoolExecutor
from persistence import (atomic_write_json, atomic_write_json_gz, atomic_write_project, atomic_write_autosave, read_json_maybe_gz,
                         cleanup_temp_files, normalize_project_data, make_project_data, atomic_write_generated_project, ProjectValidationError,
                         ensure_file_size, PROJECT_KIND, AUTOSAVE_KIND, MAX_ABS_COORD,
                         MAX_IMAGES_PER_PAGE, MAX_PAGES)
from calculator import evaluate as safe_calculate, CalculatorError, CalculatorEngine
from calculator_history import CalculatorHistoryStore, normalize_retention, MODES as CALCULATOR_MODES
from update_indicator import UpdateIndicator
from calculator_panel import CalculatorPanel
from display_utils import (clamp_rect, choose_screen, clamp_ruler_width, pixels_per_mm_from_dpi, sane_dpi,
                           valid_pixels_per_mm, screen_key, normalize_calibrations,
                           protractor_angle_degrees, ruler_geometry as physical_ruler_geometry,
                           ruler_mm_from_local_x)
from alarm_audio import play_alarm_async
from document_preferences import DocumentPreferences, bounded_int, monitor_key, select_monitor, COPY_PLACEMENTS
from page_list import PageListWidget
from version import APP_VERSION
import formula
import touch_keyboard
from PyQt6 import sip
import i18n
from i18n import tr, trf, CURRENT
from startup_preferences import (InterfacePreferences, LANGUAGE_NAMES, SCALE_MIN, SCALE_MAX,
                                 ACTIVE_LANGUAGE_ENV, normalize_language, normalize_scale,
                                 read_interface_preferences, apply_scale_environment)
import eps_export
from app_lifecycle import AppLifecycleManager, LifecycleState
import toolbar_windows
from release_notice import ReleaseNoticeCard, begin_notice_session, normalize_notice_state
from update_sources import (SOURCES as UPDATE_SOURCES, releases_url, official_asset_url,
                            download_url as source_download_url, descriptor_name,
                            verify_descriptor, verify_downloaded_manifest, MAX_DESCRIPTOR_BYTES)
from update_notes import NotesController, ReleaseNotesSection, UpdateHistoryDialog, release_body, version_tag
from chalk_texture import make_chalk_texture
from themed_controls import apply_combo_theme, apply_theme_stylesheet, controls_stylesheet, theme_palette
from pen_defaults import PenDefaultsEditor, normalize_presets, capture_current, apply_preset
from PyQt6.QtWidgets import (QApplication, QMainWindow, QLabel, QPushButton,
                             QToolButton, QCheckBox,
                             QVBoxLayout, QHBoxLayout, QWidget, QFrame, QGridLayout, QColorDialog, QSlider,
                             QInputDialog, QMessageBox, QMenu, QFileDialog, QLineEdit, QTextEdit, QPlainTextEdit, QListWidget,
                             QAbstractItemView, QSizePolicy, QListWidgetItem, QDialog, QDoubleSpinBox,
                             QScroller, QToolTip, QScrollArea, QComboBox, QProgressBar, QProgressDialog,
                             QGraphicsOpacityEffect)
from PyQt6.QtCore import (Qt, QPoint, QPointF, QRect, QRectF, QTimer, QTranslator, QLibraryInfo, QLine, QLineF, pyqtSignal, QLocale, QEvent,
                          QSizeF, QMarginsF, QEventLoop, QSize, QUrl, QBuffer, QIODevice, QThread,
                          QPropertyAnimation, QParallelAnimationGroup, QEasingCurve)
from PyQt6.QtGui import (QPainter, QPen, QColor, QFont, QPainterPath, QFontMetricsF, QTransform, QPolygonF,
                         QPixmap, QPdfWriter, QPageSize, QCursor, QGuiApplication, QIcon, QImage, QImageReader,
                         QEventPoint, QInputDevice, QPaintEngine, QBrush, QConicalGradient, QDesktopServices, QMouseEvent)
from pynput import keyboard

TELEMETRY_MAX_BYTES = 1024 * 1024   # 单个日志文件上限：1MB
TELEMETRY_BACKUPS = 2               # 额外保留的历史日志份数，总占用上限约 3MB
AUTOSAVE_INTERVAL = 30              # 自动保存间隔（秒）

# --- 触控大屏适配：控件最小可点面积（像素）---
# 本程序的目标环境是教室触控大屏，手指的有效落点直径约 9mm，换算到常见 55~86 寸
# 大屏上大致就是 38~40px。低于这个尺寸的按钮在讲台上「点十次中七次」，因此所有按钮、
# 箭头、滑块手柄的下限统一由这里给出，apply_theme 的样式表引用这些常量。
TOUCH_MIN_BUTTON = 32     # 独立触控按钮目标高度；普通主栏按钮保持紧凑，不全局套用
TOUCH_ARROW = 32          # ▲▼ 微调箭头（方形）
TOUCH_SQUARE = 34         # 方形图标按钮（旋转键 / 复制删除更多）
TOUCH_SLIDER = 30         # 滑块控件整体最小高度（含手柄溢出）
TOUCH_SLIDER_HANDLE = 22  # 滑块手柄直径
TOUCH_SWATCH = 26         # 调色板色块边长
TOUCH_HIT_SLOP = 8        # 画布上手柄/端点等命中判定的额外容差
# 图标主面板：按钮外框仍用 TOUCH_MIN_BUTTON（触控命中面积不能因为换 UI 而缩水），
# 图形本身留出内边距，否则图标顶到按钮边缘看起来是溢出的。
ICON_GLYPH = 20           # 图标图形边长

LOGGER = logging.getLogger("myscreendraw")


def application_runtime(runtime=None):
    context = RUNTIME_CONTEXT if runtime is None else runtime
    if not isinstance(context, RuntimeContext):
        raise ValueError("invalid application runtime")
    if context.paths.practice and context.paths != RUNTIME_CONTEXT.paths:
        raise ValueError("practice paths must be bound before constructing widgets")
    return context


def teaching_blocks_updates(panel):
    coordinator = getattr(panel, "teaching_coordinator", None)
    return (getattr(panel, "_teaching_suspended", False)
            or coordinator is not None and coordinator.active)


def teaching_floating_windows(panel):
    lifecycle = getattr(panel, "lifecycle", None)
    windows = getattr(lifecycle, "teaching_windows", None)
    return list(windows()) if callable(windows) else []


def canvas_owned_windows(panel, windows):
    # Background reminders stay in the visual stack, but must never inherit
    # the canvas's native owner: hiding it would hide the reminder on Windows.
    notifications = getattr(getattr(panel, "lifecycle", None), "_background_notifications", ())
    return [window for window in windows if window not in notifications
            and window.windowType() != Qt.WindowType.Popup
            and not getattr(window, '_keep_qt_owner', False)]


@contextlib.contextmanager
def teaching_native_dialog(panel):
    presenter = getattr(panel, "teaching_presenter", None)
    scope = presenter.native_dialog() if presenter is not None else contextlib.nullcontext()
    with scope:
        yield


@contextlib.contextmanager
def teaching_document_action(panel, names):
    """One outer menu/chooser action; nested adapters borrow its captured tokens."""
    active = getattr(panel, "_teaching_document_batch", None)
    if active is not None:
        yield active
        return
    events = getattr(panel, "teaching_events", None)
    if events is None:
        with teaching_native_dialog(panel):
            yield None
        return
    from teaching.events import TeachingOperationBatch
    batch = TeachingOperationBatch(events, names)
    panel._teaching_document_batch = batch
    try:
        presenter = getattr(panel, "teaching_presenter", None)
        if presenter is None:
            yield batch
            batch.flush()
        else:
            with presenter.native_dialog(before_refresh=batch.flush):
                yield batch
    finally:
        panel._teaching_document_batch = None
        batch.close()


@contextlib.contextmanager
def teaching_document_operation(panel, name):
    with teaching_document_action(panel, (name,)) as batch:
        yield (batch, batch.operation(name)) if batch is not None else (None, None)


def update_work_is_blocked(panel):
    lifecycle = getattr(panel, "lifecycle", None)
    return (teaching_blocks_updates(panel) or lifecycle is not None
            and (lifecycle.is_exiting() or lifecycle._quit_dialog_showing))


class PracticePathRejected(ValueError):
    """A private-boundary failure, distinct from malformed private documents."""


def runtime_file_path(path, *, write=False):
    """Enforce private boundaries at the real reader/writer, not only choosers."""
    if not RUNTIME_CONTEXT.paths.practice:
        return os.fspath(path)
    guard = RUNTIME_CONTEXT.paths.require_write_path if write else RUNTIME_CONTEXT.paths.require_read_path
    try:
        return str(guard(path))
    except ValueError:
        raise PracticePathRejected(tr("teaching_private_path_rejected")) from None


def runtime_directory_path(path):
    if not RUNTIME_CONTEXT.paths.practice:
        return os.fspath(path)
    try:
        return str(RUNTIME_CONTEXT.paths.require_directory_path(path))
    except ValueError:
        raise PracticePathRejected(tr("teaching_private_path_rejected")) from None

def runtime_io_message(exc, path):
    return str(exc) if isinstance(exc, PracticePathRejected) else map_io_exception(exc, path)


def write_runtime_autosave(path, data):
    # Validate again in the worker, not just when the GUI queued its snapshot.
    return atomic_write_autosave(runtime_file_path(path, write=True), data)


from diagnostic_privacy import (sanitize_payload, error_metadata, PrivacyFormatter,
    clear_diagnostics, export_support, prune_diagnostics, maybe_prune_diagnostics)
from persistence_health import PersistenceHealth, HealthBanner
from classroom_profiles import (normalize_settings as normalize_classroom_settings,
    normalize_document as normalize_classroom_document, read_profiles, write_profiles)
STARTUP_DATA_ERRORS = {}


def setup_logging():
    """File + stderr logging; safe to call more than once."""
    LOGGER.setLevel(logging.INFO)
    formatter = PrivacyFormatter()
    # Drop NullHandler / stale handlers so reloads don't duplicate lines.
    LOGGER.handlers.clear()
    try:
        os.makedirs(runtime_directory_path(DATA_DIR), exist_ok=True)
        from logging.handlers import RotatingFileHandler
        prune_diagnostics(DATA_DIR)
        file_handler = RotatingFileHandler(runtime_file_path(LOG_FILE, write=True), maxBytes=1024*1024, backupCount=2, encoding="utf-8")
        file_handler.setFormatter(formatter)
        LOGGER.addHandler(file_handler)
    except OSError as exc:
        # Fall through to stderr-only if data dir is not writable.
        STARTUP_DATA_ERRORS["directories"] = exc
        sys.stderr.write("MyScreenDraw: cannot open diagnostic log\n")
    stream_handler = logging.StreamHandler(sys.stderr)
    stream_handler.setFormatter(formatter)
    LOGGER.addHandler(stream_handler)

def notify_user(parent, title, message, *, level="warning", exc=None):
    """Log and show a dialog. level: information | warning | critical."""
    text = str(message)
    if exc is not None:
        LOGGER.exception("%s: %s", title, text)
    elif level == "information":
        LOGGER.info("%s: %s", title, text)
    elif level == "critical":
        LOGGER.error("%s: %s", title, text)
    else:
        LOGGER.warning("%s: %s", title, text)
    if parent is None:
        return
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(text)
    theme = getattr(parent, "theme", None)
    if theme is not None:
        box.setPalette(theme_palette(theme))
        box.setStyleSheet(f'QMessageBox {{ background: {theme["panel"]}; }} '
                          f'QMessageBox QLabel {{ color: {theme["text"]}; }}')
    box.setIcon({"information": QMessageBox.Icon.Information,
                 "critical": QMessageBox.Icon.Critical}.get(level, QMessageBox.Icon.Warning))
    box.setStandardButtons(QMessageBox.StandardButton.Ok)
    box.setDefaultButton(QMessageBox.StandardButton.Ok)
    box.setEscapeButton(QMessageBox.StandardButton.Ok)
    box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    lifecycle = getattr(parent, "lifecycle", None)
    try:
        # A modal notice outside the managed stack can sit behind the full-screen
        # canvas while blocking every tool until its invisible OK is pressed.
        if lifecycle is not None:
            lifecycle.register_teaching_window(box)
        box.exec()
    finally:
        box.hide()
        if lifecycle is not None:
            lifecycle.unregister_tool_window(box)
        box.deleteLater()


def map_io_exception(exc, path="", *, default_key="err_io"):
    """把文件/解析类异常映射为用户可读的本地化文案（含下一步建议）。

    项目校验错误的原始原因用于诊断，显示时按当前界面语言翻译。
    """
    if isinstance(exc, ProjectValidationError):
        return trf(exc.key, **exc.values)
    if isinstance(exc, FileNotFoundError):
        return trf("err_file_missing", path=path)
    if isinstance(exc, PermissionError):
        return trf("err_permission", path=path)
    if isinstance(exc, OSError) and (getattr(exc, "winerror", None) == 112
                                     or getattr(exc, "errno", None) == errno.ENOSPC):
        return trf("err_disk_full", path=path)
    if isinstance(exc, json.JSONDecodeError):
        return trf("err_bad_json", path=path)
    if isinstance(exc, ValueError):
        return str(exc) if str(exc) else trf(default_key, path=path, detail="")
    return trf(default_key, path=path, detail=str(exc) or "")


# 确保必要的目录存在
def set_windows_app_user_model_id():
    """让所有 Qt 顶层窗口归到同一个 Windows 任务栏应用组。"""
    if sys.platform != "win32":
        return
    try:
        shell32 = ctypes.windll.shell32
        shell32.SetCurrentProcessExplicitAppUserModelID("MyScreenDraw.Desktop")
    except Exception:
        LOGGER.debug("cannot set Windows AppUserModelID", exc_info=True)


def ensure_directories():
    """启动时确保所有必需的目录都已创建。"""
    for directory in [DATA_DIR, EXPORT_DIR, AUTOSAVE_DIR]:
        try:
            os.makedirs(runtime_directory_path(directory), exist_ok=True)
        except Exception as e:
            STARTUP_DATA_ERRORS["directories"] = e
            LOGGER.warning("无法创建目录 %s: %s", directory, e)

def app_path(*parts):
    base_dir = getattr(sys, "_MEIPASS", APP_DIR)
    return os.path.join(base_dir, *parts)

def rotate_telemetry():
    """日志超过上限时轮转：events.jsonl -> .1 -> .2，最老的一份直接丢弃。"""
    try:
        if os.path.getsize(TELEMETRY_FILE) < TELEMETRY_MAX_BYTES:
            return
    except OSError:
        return
    oldest = f"{TELEMETRY_FILE}.{TELEMETRY_BACKUPS}"
    if os.path.exists(oldest):
        os.remove(oldest)
    for index in range(TELEMETRY_BACKUPS - 1, 0, -1):
        older = f"{TELEMETRY_FILE}.{index}"
        if os.path.exists(older):
            os.replace(older, f"{TELEMETRY_FILE}.{index + 1}")
    os.replace(TELEMETRY_FILE, f"{TELEMETRY_FILE}.1")

def _json_safe(value):
    """Coerce telemetry payloads so one bad value never kills event logging."""
    if value is None or isinstance(value, (bool, int, float, str)):
        if isinstance(value, float) and not math.isfinite(value):
            return str(value)
        return value
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(v) for v in value]
    if hasattr(value, "name") and callable(value.name):
        try:
            return value.name()
        except Exception:
            pass
    return str(value)


def track_event(name, **payload):
    """Append one JSON line to data/events.jsonl (local product telemetry)."""
    if not RUNTIME_CONTEXT.usage_tracking:
        return
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        maybe_prune_diagnostics(DATA_DIR)
        rotate_telemetry()
        event = {
            "time": datetime.now().isoformat(timespec="seconds"),
            "event": str(name),
            "payload": sanitize_payload(payload),
        }
        line = json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n"
        with open(TELEMETRY_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
            handle.flush()
    except Exception:
        LOGGER.exception("事件日志写入失败: %s", name)
        return

def _color_to_hex(color):
    """带 alpha 时写 #AARRGGBB，避免荧光笔透明度在 autosave 里丢失。"""
    if color.alpha() >= 255:
        return color.name()
    return color.name(QColor.NameFormat.HexArgb)


# --- 批注笔形（v6.0.0-beta.8） ---
# "pen" 是默认笔形，线段上【不写】style 键：没用到新笔形的页面产出与旧版完全一致的
# JSON，旧版本打开新文件时未知的 style 键会被忽略，笔迹退化成软笔而不是报错。
PEN_STYLES = ("pen", "fountain", "brush", "calligraphy", "pencil", "crayon",
              "chalk", "neon", "dashed", "rainbow", "arrow")
# 这些笔形必须整笔合成一条路径一次画完：纹理、虚线、辉光逐段画会在接缝处叠色/断纹。
GROUPED_STYLES = frozenset(("pencil", "crayon", "chalk", "neon", "dashed"))
_TEXTURE_CACHE = {}
# 参数名、最小/最大值、默认值；同一份表驱动 UI、文件校验与默认值。
PEN_STYLE_OPTIONS = {
    "fountain": (("taper", 0, 200, 100), ("pressure", 0, 100, 100)),
    "brush": (("taper", 0, 200, 100), ("pressure", 0, 100, 100)),
    "calligraphy": (("nib_aspect", 30, 200, 100),),
    "pencil": (("density", 10, 100, 62), ("opacity", 10, 100, 67)),
    "crayon": (("density", 10, 100, 78), ("opacity", 10, 100, 92)),
    "chalk": (("density", 10, 100, 58), ("opacity", 10, 100, 94)),
    "neon": (("glow_size", 100, 500, 300), ("glow_strength", 0, 100, 100)),
    "dashed": (("dash_length", 10, 100, 24), ("dash_gap", 10, 100, 22)),
    "rainbow": (("hue_speed", 5, 200, 55), ("saturation", 0, 100, 88)),
    "arrow": (("head_size", 10, 100, 40), ("head_angle", 10, 70, 28)),
}


def normalize_pen_options(style, values=None):
    values = values if isinstance(values, dict) else {}
    result = {}
    for name, low, high, default in PEN_STYLE_OPTIONS.get(style, ()):
        value = values.get(name, default)
        valid = isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high
        result[name] = int(value) if valid else default
    # Per-stroke metadata, deliberately absent from the UI option/slider table.
    if style == "chalk" and type(values.get("texture_version")) is int and values["texture_version"] == 2:
        result["texture_version"] = 2
    version = values.get("ink_version")
    if style in ("brush", "fountain") and type(version) is int and version in (2, NIB_VERSION):
        result["ink_version"] = version
    return result



def pen_width_value(pen):
    """笔宽写进 JSON：整数保持整数（与旧文件逐字节一致），钢笔/毛笔的渐变宽度保留两位小数。"""
    width = pen.widthF()
    return int(width) if width == int(width) else round(width, 2)


def clone_segment(seg, **overrides):
    """复制一段笔迹。只有这一处知道线段的字段表——此前七个地方各自逐字段构造 dict，
    新增 style/nib 时漏掉任何一处，撤销/复制/换页后笔形就悄悄变回软笔。"""
    clone = {"line": QLineF(seg["line"]), "pen": QPen(seg["pen"]), "id": seg["id"],
             "marker": seg.get("marker", False)}
    style = seg.get("style")
    if style and style != "pen":
        clone["style"] = style
    nib = seg.get("nib")
    if nib is not None:
        clone["nib"] = float(nib)
    if seg.get("options"):
        clone["options"] = dict(seg["options"])
    if "ink" in seg:
        clone["ink"] = tuple(seg["ink"])
    clone.update(overrides)
    return clone


def style_texture(style, color, options=None):
    """纹理笔的颗粒贴图（按笔形+颜色+参数缓存），重绘时不闪烁。"""
    options = normalize_pen_options(style, options)
    density = options.get("density", 70) / 100.0
    grain_alpha = options.get("opacity", 86) * 2.55
    key = (style, color.rgba(), density, grain_alpha)
    if style == "chalk":
        key += (options.get("texture_version", 1),)
    image = _TEXTURE_CACHE.get(key)
    if image is not None:
        return image
    if style == "chalk":
        image = make_chalk_texture(color, options["density"], options["opacity"],
                                   version=options.get("texture_version", 1))
        if len(_TEXTURE_CACHE) > 64:
            _TEXTURE_CACHE.clear()
        _TEXTURE_CACHE[key] = image
        return image
    rng = random.Random(sum(ord(ch) for ch in style))   # hash(str) 每次启动随机，不能当种子
    image = QImage(48, 48, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    base_alpha = color.alpha() / 255.0
    # 铅笔是细密石墨排线；蜡笔是连续蜡质底色加粗颗粒；粉笔是疏松粉块与空隙。
    cells = [[rng.random() for _ in range(16)] for _ in range(16)]
    for y in range(48):
        for x in range(48):
            roll = rng.random()
            if style == "pencil":
                ridge = (x + 2 * y) % 5
                coverage = (0.8 if ridge == 0 else 0.34) if roll < density else 0.06
                alpha = grain_alpha * coverage
            elif style == "crayon":
                wax = cells[((y + rng.randrange(3)) // 3) % 16][((x + rng.randrange(3)) // 3) % 16]
                coverage = 0.68 + 0.32 * wax if wax < density else 0.32
                # 偶发划痕，不把蜡质底色打散成粉笔颗粒。
                alpha = grain_alpha * coverage * (0.35 if (x - y) % 17 == 0 else 1.0)
            else:
                dust = cells[((y + rng.randrange(3)) // 3) % 16][((x + rng.randrange(3)) // 3) % 16]
                coverage = (0.65 + 0.35 * roll) if dust < density else 0.015
                alpha = grain_alpha * coverage * (0.35 if roll < 0.16 else 1.0)
            grain = QColor(color)
            grain.setAlpha(max(0, min(255, int(alpha * base_alpha))))
            image.setPixelColor(x, y, grain)
    if len(_TEXTURE_CACHE) > 64:
        _TEXTURE_CACHE.clear()
    _TEXTURE_CACHE[key] = image
    return image

def _parse_id(value, cache=None):
    """Return a hashable runtime id; untrusted containers never reach set operations."""
    if not isinstance(value, str) or not value or len(value) > 128:
        return uuid.uuid4()
    if cache is not None and value in cache:
        return cache[value]
    try:
        parsed = uuid.UUID(value)
    except ValueError:
        parsed = value
    if cache is not None:
        cache[value] = parsed
    return parsed


def _coerce_bounded_float(value, default, minimum=-MAX_ABS_COORD, maximum=MAX_ABS_COORD):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return number if math.isfinite(number) and minimum <= number <= maximum else default


def _coerce_qt_int(value, default):
    return int(round(_coerce_bounded_float(value, default)))


def _coerce_int(value, default, minimum=None):
    """JSON 里 24 和 24.0 都合法（校验器两者都放行），但 QFont/QPen 只收 int，
    直接把浮点数喂给它们会 TypeError 并在 paintEvent 里炸掉整个程序。"""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(number):
        return default
    result = int(round(number))
    return result if minimum is None else max(minimum, result)

def _coerce_float(value, default):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def _bounded_image_size(width, height, max_side, max_pixels):
    """Return a positive QSize bounded by both the longest side and pixel count."""
    try:
        width = int(math.ceil(float(width)))
        height = int(math.ceil(float(height)))
        max_side = int(max_side)
        max_pixels = int(max_pixels)
    except (TypeError, ValueError, OverflowError):
        return QSize()
    if width <= 0 or height <= 0 or max_side <= 0 or max_pixels <= 0:
        return QSize()
    scale = min(1.0, max_side / max(width, height), math.sqrt(max_pixels / (width * height)))
    return QSize(max(1, int(width * scale)), max(1, int(height * scale)))


def decode_image_pixels(base64_data):
    """把内嵌的 base64 PNG 解码为 (width, height, RGB bytes)，供 EPS 嵌入。"""
    if not base64_data:
        return None
    try:
        raw = base64.b64decode(base64_data)
    except (ValueError, TypeError):
        return None
    image = QImage.fromData(raw)
    if image.isNull():
        return None
    image = image.convertToFormat(QImage.Format.Format_RGB888)
    width, height = image.width(), image.height()
    row_bytes = width * 3
    stride = image.bytesPerLine()
    try:
        raw_pixels = image.constBits().asstring(image.sizeInBytes())
    except (AttributeError, IndexError, TypeError, ValueError):
        return None
    if stride < row_bytes or len(raw_pixels) < stride * height:
        return None
    # Qt aligns Format_RGB888 rows to 32-bit boundaries. EPS colorimage expects
    # exactly width * height * 3 bytes, with no per-row alignment bytes.
    pixels = (raw_pixels if stride == row_bytes else b"".join(
        raw_pixels[row * stride:row * stride + row_bytes] for row in range(height)
    ))
    return (width, height, pixels)


def serialize_image(item):
    """运行时图片 → JSON 可序列化数据（PNG→base64 内嵌，.msd 自包含）。"""
    pixmap = item.get("pixmap")
    data = ""
    if pixmap is not None and not pixmap.isNull():
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        pixmap.save(buffer, "PNG")
        data = base64.b64encode(bytes(buffer.data())).decode("ascii")
        buffer.close()
    return {
        "id": str(item["id"]),
        "pos": [item["pos"].x(), item["pos"].y()],
        "size": [item["size"].width(), item["size"].height()],
        "rotation": float(item["rotation"]),
        "data": data,
    }


def deserialize_image(data):
    """JSON 图片数据 → 运行时图片（base64 解码回 QPixmap）。"""
    pixmap = QPixmap()
    raw = data.get("data")
    if raw:
        try:
            image = QImage.fromData(base64.b64decode(raw))
            if not image.isNull():
                pixmap = QPixmap.fromImage(image)
        except (ValueError, TypeError):
            pixmap = QPixmap()
    pos = data.get("pos", [0, 0])
    size = data.get("size", [1, 1])
    return {
        "id": _parse_id(data.get("id")),
        "pos": QPointF(_coerce_bounded_float(pos[0], 0.0), _coerce_bounded_float(pos[1], 0.0)),
        "size": QSizeF(max(1.0, _coerce_float(size[0], 1.0)), max(1.0, _coerce_float(size[1], 1.0))),
        "rotation": _coerce_float(data.get("rotation", 0.0), 0.0),
        "pixmap": pixmap,
    }


def serialize_page(page):
    """页面 → 可 JSON 化的纯数据（撤销 diff / autosave 共用）。"""
    serialized = {"segments": [], "texts": [], "shapes": [], "images": [],
                  "background_template": normalize_background(page.get("background_template")),
                  "background_options": normalize_background_options(page.get("background_options"), page.get("background_template"))}
    for seg in page.get("segments", []):
        line = seg["line"]
        entry = {
            "id": str(seg["id"]),
            "p1": [float(line.x1()), float(line.y1())],
            "p2": [float(line.x2()), float(line.y2())],
            "color": _color_to_hex(seg["pen"].color()),
            "width": pen_width_value(seg["pen"]),
            "marker": bool(seg.get("marker", False)),
        }
        style = seg.get("style")
        if style in PEN_STYLES and style != "pen":
            entry["style"] = style
            if seg.get("options"):
                entry["options"] = normalize_pen_options(style, seg["options"])
        if seg.get("nib") is not None:
            entry["nib"] = round(float(seg["nib"]), 2)
        if "ink" in seg:
            entry["ink"] = [round(w, 3) for w in seg["ink"]]
        serialized["segments"].append(entry)
    for item in page.get("texts", []):
        entry = {
            "id": str(item["id"]),
            "text": item["text"],
            "pos": [item["pos"].x(), item["pos"].y()],
            "color": _color_to_hex(item["color"]),
            "width": item["width"],
            "size": item["size"],
            "scale": item["scale"],
            "rotation": item["rotation"],
        }
        # box / formula 只在真的有值时写出，让没用到新功能的页面产出与 5.2 一致的
        # JSON——升级后打开旧项目再保存，不会凭空多出字段。
        box = item.get("box")
        if box:
            entry["box"] = [float(box[0]), float(box[1])]
        floor = item.get("box_min_h")
        if floor:
            # 用户拖出来的高度。框会因内容长高，重新打开后若没有这个值，删掉几行就会
            # 缩到比当初拖的还小。
            entry["box_min_h"] = float(floor)
        tree = item.get("formula")
        if tree:
            entry["formula"] = copy.deepcopy(tree)
        serialized["texts"].append(entry)
    for item in page.get("shapes", []):
        shape_data = {
            "id": str(item["id"]),
            "type": item["type"],
            "kind": item.get("kind", "rect"),
            "color": _color_to_hex(item["color"]),
            "width": item["width"],
        }
        kind = shape_data["kind"]
        if kind == "poly":
            shape_data["points"] = [[p.x(), p.y()] for p in item["points"]]
            shape_data["closed"] = item.get("closed", True)
        elif kind == "angle":
            shape_data["vertex"] = [item["vertex"].x(), item["vertex"].y()]
            shape_data["p1"] = [item["p1"].x(), item["p1"].y()]
            shape_data["p2"] = [item["p2"].x(), item["p2"].y()]
        elif kind == "circle":
            shape_data["center"] = [item["center"].x(), item["center"].y()]
            shape_data["radius"] = item["radius"]
        elif kind == "ellipse":
            shape_data["center"] = [item["center"].x(), item["center"].y()]
            shape_data["rx"] = item["rx"]
            shape_data["ry"] = item["ry"]
            shape_data["rotation"] = item["rotation"]
        else:
            rect = item["rect"]
            shape_data["rect"] = [rect.x(), rect.y(), rect.width(), rect.height()]
            shape_data["rotation"] = item["rotation"]
        serialized["shapes"].append(shape_data)
    serialized["images"] = [serialize_image(item) for item in page.get("images", [])]
    for key in ("page_id", "name", "view", "image_annotation"):
        if key in page:
            serialized[key] = page[key]
    return serialized

def deserialize_page(data):
    """JSON 页面数据 → 画布可用的页面快照。"""
    page = {"segments": [], "texts": [], "shapes": [], "images": [],
            "page_id": data.get("page_id", str(uuid.uuid4())),
            "background_template": normalize_background(data.get("background_template")),
            "background_options": normalize_background_options(data.get("background_options"), data.get("background_template"))}
    stroke_ids = {}
    for seg in data.get("segments", []):
        p1, p2 = seg["p1"], seg["p2"]
        color = QColor(seg.get("color", "#000000"))
        pen = QPen(color, 1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        pen.setWidthF(max(0.5, min(200.0, _coerce_float(seg.get("width", 1), 1.0))))
        entry = {
            "id": _parse_id(seg.get("id"), stroke_ids),
            "line": QLineF(float(p1[0]), float(p1[1]), float(p2[0]), float(p2[1])),
            "pen": pen,
            "marker": bool(seg.get("marker", False)),
        }
        style = seg.get("style")
        if isinstance(style, str) and style in PEN_STYLES and style != "pen":
            entry["style"] = style
            if seg.get("options"):
                entry["options"] = normalize_pen_options(style, seg["options"])
            if style == "calligraphy":
                entry["nib"] = _coerce_float(seg.get("nib", 45.0), 45.0) % 360.0
        widths = seg.get("ink")
        if (not entry["marker"] and style in (None, "pen", "fountain", "brush")
                and isinstance(widths, (list, tuple)) and len(widths) == 2
                and all(isinstance(w, (float, int)) and not isinstance(w, bool)
                        and .1 <= w <= 400 and math.isfinite(w) for w in widths)):
            entry["ink"] = tuple(float(w) for w in widths)
            width = max(entry["ink"])
        if "ink" in entry:
            pen.setWidthF(max(entry["ink"]))
        page["segments"].append(entry)
    for item in data.get("texts", []):
        pos = item.get("pos", [0, 0])
        entry = {
            "id": _parse_id(item.get("id")),
            "text": item.get("text", ""),
            "pos": QPointF(_coerce_bounded_float(pos[0], 0.0), _coerce_bounded_float(pos[1], 0.0)),
            "color": QColor(item.get("color", "#000000")),
            "width": _coerce_int(item.get("width", 1), 1, minimum=1),
            "size": _coerce_int(item.get("size", 24), 24, minimum=1),
            "scale": _coerce_float(item.get("scale", 1.0), 1.0),
            "rotation": _coerce_float(item.get("rotation", 0.0), 0.0),
        }
        raw_box = item.get("box")
        if isinstance(raw_box, (list, tuple)) and len(raw_box) >= 2:
            entry["box"] = [_coerce_bounded_float(raw_box[0], 0.0),
                            _coerce_bounded_float(raw_box[1], 0.0)]
        raw_floor = item.get("box_min_h")
        if raw_floor is not None:
            entry["box_min_h"] = _coerce_bounded_float(raw_floor, 0.0)
        # normalize 是全函数：外部文件里的乱数据会被丢掉而不是抛异常
        tree = formula.normalize(item.get("formula"))
        if tree:
            entry["formula"] = tree
        page["texts"].append(entry)
    for item in data.get("shapes", []):
        kind = item.get("kind", "rect")
        shape = {
            "id": _parse_id(item.get("id")),
            "type": item.get("type", "RECT"),
            "kind": kind,
            "color": QColor(item.get("color", "#000000")),
            "width": _coerce_int(item.get("width", 1), 1, minimum=1),
        }
        if kind == "poly":
            shape["points"] = [QPointF(_coerce_bounded_float(p[0], 0.0),
                                             _coerce_bounded_float(p[1], 0.0))
                               for p in item.get("points", [])]
            shape["closed"] = bool(item.get("closed", True))
        elif kind == "angle":
            for key in ("vertex", "p1", "p2"):
                pt = item.get(key, [0, 0])
                shape[key] = QPointF(_coerce_bounded_float(pt[0], 0.0),
                                     _coerce_bounded_float(pt[1], 0.0))
        elif kind == "circle":
            c = item.get("center", [0, 0])
            shape["center"] = QPointF(_coerce_bounded_float(c[0], 0.0),
                                      _coerce_bounded_float(c[1], 0.0))
            shape["radius"] = _coerce_float(item.get("radius", 1), 1.0)
        elif kind == "ellipse":
            c = item.get("center", [0, 0])
            shape["center"] = QPointF(_coerce_bounded_float(c[0], 0.0),
                                      _coerce_bounded_float(c[1], 0.0))
            shape["rx"] = _coerce_float(item.get("rx", 1), 1.0)
            shape["ry"] = _coerce_float(item.get("ry", 1), 1.0)
            shape["rotation"] = _coerce_float(item.get("rotation", 0), 0.0)
        else:
            r = item.get("rect", [0, 0, 0, 0])
            shape["rect"] = QRectF(_coerce_bounded_float(r[0], 0.0),
                                   _coerce_bounded_float(r[1], 0.0),
                                   _coerce_bounded_float(r[2], 0.0),
                                   _coerce_bounded_float(r[3], 0.0))
            shape["rotation"] = _coerce_float(item.get("rotation", 0), 0.0)
        page["shapes"].append(shape)
    page["images"] = [deserialize_image(item) for item in data.get("images", [])]
    for key in ("page_id", "name", "view", "image_annotation"):
        if key in data:
            page[key] = data[key]
    return page

def page_signature(page):
    """稳定内容指纹：不依赖 QLine/QPen/uuid 的对象相等语义。"""
    return json.dumps(serialize_page(page), ensure_ascii=False, sort_keys=True, separators=(",", ":"))

def page_has_content(page):
    return bool(page.get("segments") or page.get("texts") or page.get("shapes") or page.get("images")
                or normalize_background(page.get("background_template")) != "none")

def initialize_interface_preferences():
    """Select language and Qt scale before constructing the application."""
    global CURRENT
    if RUNTIME_CONTEXT.paths.practice:
        # Private teaching processes inherit the active UI, not pending settings.
        language = normalize_language(os.environ.get(ACTIVE_LANGUAGE_ENV))
    else:
        preferences = read_interface_preferences(CONFIG_FILE)
        language = preferences.language
        apply_scale_environment(preferences.ui_scale_percent)
    CURRENT = i18n.set_language(i18n.system_language() if language == "auto" else language)
    os.environ[ACTIVE_LANGUAGE_ENV] = CURRENT
    QLocale.setDefault(QLocale("zh_CN" if CURRENT == "zh" else CURRENT))


def install_qt_translations(app):
    """Install Qt's standard-dialog translations for the app's active language."""
    translator = QTranslator(app)
    translations_path = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    # Both Chinese variants have region-qualified Qt translation filenames.
    language = "zh_CN" if CURRENT == "zh" else CURRENT
    filename = f"qtbase_{language}.qm"
    if translator.load(filename, translations_path):
        app.installTranslator(translator)
        # A translator is removed when its Python wrapper is collected. Retain it
        # for the whole QApplication lifetime so dialogs created later stay localized.
        app.qtbase_translator = translator
        track_event("translation_loaded", source=translations_path, locale=language)
    else:
        track_event("translation_missing", source=translations_path, locale=language)

# --- Windows 底层 API ---
HWND_TOPMOST = ctypes.c_void_p(-1)   # 真 (HWND)-1：在 64 位 Python 上必须是 64 位指针，
                                      # 否则裸传 int -1 会被 ctypes 当 c_int 截断成
                                      # 0x00000000FFFFFFFF，SetWindowPos 进不了置顶层，
                                      # 心跳根本没把面板托到 TOPMOST——面板就被画布盖住。
SWP_NOMOVE, SWP_NOSIZE, SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x0002, 0x0001, 0x0010, 0x0040
GWLP_HWNDPARENT = -8

# 给 SetWindowPos 固定函数签名：HWND 用 c_void_p（64 位指针），坐标/标志用 c_int。
# 不设 argtypes 时 ctypes 默认按 c_int 处理每个参数，64 位上会把真 HWND 和
# HWND_TOPMOST 截成 32 位 → 句柄损坏或进不了置顶层，force_topmost/force_above
# 静默失败（被 except 吞掉），面板就持续被画布盖住无法操作。
_user32 = ctypes.windll.user32
_user32.SetWindowPos.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p,   # hwnd, hWndInsertAfter
    ctypes.c_int, ctypes.c_int,          # X, Y
    ctypes.c_int, ctypes.c_int,          # cx, cy
    ctypes.c_uint,                        # uFlags
]
_user32.SetWindowPos.restype = ctypes.c_int   # BOOL
_user32.SystemParametersInfoW.argtypes = [
    ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint,
]
_user32.SystemParametersInfoW.restype = ctypes.c_int
# SetWindowLongPtrW 仅在 64 位 user32.dll 以独立符号导出；32 位上是宏（→SetWindowLongW），
# 直接访问会 AttributeError 让整个程序在 32 位解释器上启动失败。用 hasattr 守卫。
if hasattr(_user32, "SetWindowLongPtrW"):
    _user32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
    _user32.SetWindowLongPtrW.restype = ctypes.c_void_p

SPI_GETCLIENTAREAANIMATION = 0x1042


def client_area_animations_enabled():
    """Return the Windows reduce-motion preference, defaulting safely to enabled."""
    enabled = ctypes.wintypes.BOOL(True)
    try:
        if not _user32.SystemParametersInfoW(
                SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(enabled), 0):
            return True
    except (AttributeError, OSError):
        return True
    return bool(enabled.value)

NI_COMPOSITIONSTR = 0x0015
CPS_CANCEL = 0x0004

# 文字度量缓存。两层都是纯函数结果（同一字体同一字符的宽度不会变），所以可以
# 无条件缓存，只在长得过大时整体丢弃——不做 LRU，因为一次板书用到的字体规格
# 只有几种，命中率本来就接近 1。
_FONT_METRICS_CACHE = {}
_CHAR_ADVANCE_CACHE = {}


def cancel_ime_composition(window_id):
    """取消该窗口上悬着的输入法组字。

    为什么必须做：组字一旦挂着，输入法的候选窗就是打开的，此时按数字键是【选第 N 个
    候选字】而不是输入数字。实测中文输入法下先按 a 起组字、再按 5，落进去的是「阿」。
    表现就是「键盘打不出数字，得先打字」——数字键被候选选择吃掉了。

    新开文本框、重新取得焦点时都要清一次，让输入法从干净状态开始。
    """
    try:
        hwnd = int(window_id)
        if not hwnd:
            return False
        imm32 = ctypes.windll.imm32
        context = imm32.ImmGetContext(ctypes.c_void_p(hwnd))
        if not context:
            return False
        try:
            imm32.ImmNotifyIME(ctypes.c_void_p(context), NI_COMPOSITIONSTR,
                               CPS_CANCEL, 0)
            return True
        finally:
            imm32.ImmReleaseContext(ctypes.c_void_p(hwnd), ctypes.c_void_p(context))
    except Exception:
        return False


def force_topmost(window_id):
    # Keep HWND_TOPMOST without SWP_SHOWWINDOW: repeatedly forcing show during
    # the heartbeat re-composites layered windows and causes flicker.
    try:
        hwnd = int(window_id)
        if not hwnd:
            return
        _user32.SetWindowPos(
            ctypes.c_void_p(hwnd), HWND_TOPMOST, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
        )
    except Exception:
        pass

def force_above(above_id, below_id):
    """把 above 窗口在 Z 序里排到 below 正上方。

    (HWND_TOPMOST) 只能说明「进了置顶层」，却无法决定同处于置顶层内两个兄弟窗口的相对
    高低；而 GWLP_HWNDPARENT 改归属关系后系统不会立刻重排。于是画布因
    set_drawing_mode 里的 setWindowFlag + show() 重建 HWND 时，新画布默认被创建到置顶
    层最顶端、压在面板之上，心跳的 force_topmost 拉不回来。

    注意参数方向：SetWindowPos(hWnd, hWndInsertAfter) 里 hWndInsertAfter 是「在 Z 序中
    位于 hWnd 之前」的窗口，即 hWnd 会被放到 hWndInsertAfter 的【下面】。所以要把
    above 排到 below 之上，必须定位 below、并以 above 作为插入锚点。写反的话在 owner
    绑定失效时会主动把面板/子菜单塞到全屏画布之下——点击穿到画布上，表现为「点不动」。
    """
    try:
        above = int(above_id)
        below = int(below_id)
        if not above or not below:
            return
        _user32.SetWindowPos(
            ctypes.c_void_p(below), ctypes.c_void_p(above), 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
        )
    except Exception:
        pass


# --- 置顶层的真实 Z 序：读出来、审一遍、只在错了的时候动手 ---
#
# 心跳原先每 500ms 无条件 SetWindowPos 一轮（画布进置顶层顶端、面板压上去、浮窗逐个
# 压上去）。两个后果：
#   1. 白板模式下画布是不透明的全屏窗口，每次被推到置顶层顶端都要整屏重合成，主面板
#      跟着闪一下——用户报告的「白板模式主面板闪烁」，探针实测面板从没真的掉到画布
#      之下，闪的就是这个反复合成。
#   2. 画布每拍都被推到置顶层【最顶端】，ClassIsland 的课表条每 ~3s 重申一次置顶，
#      我们 0.4s 后又把它压回去，两边打架，课表条一闪一闪。
# 现在改成：走一遍真实的置顶层 Z 序，算出「该在谁下面、该压住谁」，顺序已经对的话一次
# SetWindowPos 都不调；错了才按目标顺序重排一次。目标顺序（从上到下）：
#   ClassIsland 的可见窗口（不动它，只把自己塞到它最低那扇窗的正下方）
#   > 我们的浮窗链（文字 → 选中 → 子菜单 → … → 主面板）
#   > 全屏画布
#   > 其他一切置顶窗口（精灵球、悬浮窗、任务栏……）
GW_HWNDNEXT = 2
GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008
DWMWA_CLOAKED = 14
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

# 进程映像名以这些开头的窗口永远留在我们整条链之上（小写比较）。ClassIsland 2.x 的
# 进程是 ClassIsland.Desktop.exe，1.x 是 ClassIsland.exe，前缀匹配两者都盖住。
PRIVILEGED_PROCESS_PREFIXES = ("classisland",)

_user32.GetTopWindow.restype = ctypes.c_void_p
_user32.GetTopWindow.argtypes = [ctypes.c_void_p]
_user32.GetWindow.restype = ctypes.c_void_p
_user32.GetWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
_user32.IsWindowVisible.restype = ctypes.c_int
_user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
_user32.GetWindowRect.restype = ctypes.c_int
_user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.wintypes.RECT)]
_user32.GetWindowThreadProcessId.restype = ctypes.c_uint
_user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.wintypes.DWORD)]
# 32 位 user32 没有 GetWindowLongPtrW 这个导出（同 SetWindowLongPtrW 的守卫）。
_get_window_long = (_user32.GetWindowLongPtrW if hasattr(_user32, "GetWindowLongPtrW")
                    else _user32.GetWindowLongW)
_get_window_long.restype = ctypes.c_void_p
_get_window_long.argtypes = [ctypes.c_void_p, ctypes.c_int]
_kernel32 = ctypes.windll.kernel32
_kernel32.OpenProcess.restype = ctypes.c_void_p
_kernel32.OpenProcess.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_uint]
_kernel32.QueryFullProcessImageNameW.restype = ctypes.c_int
_kernel32.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_wchar_p,
                                                 ctypes.POINTER(ctypes.wintypes.DWORD)]
_kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
_dwmapi = ctypes.windll.dwmapi
_dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long
_dwmapi.DwmGetWindowAttribute.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]

_PROCESS_NAME_CACHE = {}    # pid -> 小写映像文件名；PID 复用很少见，错了也只是多让一扇窗


def window_pid(hwnd):
    pid = ctypes.wintypes.DWORD(0)
    _user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
    return int(pid.value)


def process_image_name(pid):
    """进程映像的小写文件名（如 classisland.desktop.exe），拿不到就是空串。"""
    name = _PROCESS_NAME_CACHE.get(pid)
    if name is not None:
        return name
    name = ""
    try:
        handle = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid)
        if handle:
            try:
                size = ctypes.wintypes.DWORD(1024)
                buf = ctypes.create_unicode_buffer(size.value)
                if _kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                    name = os.path.basename(buf.value).lower()
            finally:
                _kernel32.CloseHandle(handle)
    except Exception:
        name = ""
    if len(_PROCESS_NAME_CACHE) > 512:
        _PROCESS_NAME_CACHE.clear()
    _PROCESS_NAME_CACHE[pid] = name
    return name


def is_privileged_window(hwnd):
    """这扇窗属于必须留在我们之上的进程（ClassIsland）吗。"""
    return process_image_name(window_pid(hwnd)).startswith(PRIVILEGED_PROCESS_PREFIXES)


def is_own_window(hwnd):
    return window_pid(hwnd) == os.getpid()


def _window_is_cloaked(hwnd):
    val = ctypes.wintypes.DWORD(0)
    try:
        _dwmapi.DwmGetWindowAttribute(ctypes.c_void_p(hwnd), DWMWA_CLOAKED, ctypes.byref(val), 4)
    except Exception:
        return False
    return val.value != 0


def window_covers_anything(hwnd):
    """这扇窗真的显示在屏幕上吗：没被 DWM 遮蔽、且有面积。

    收起的触摸键盘、挂起的 UWP 应用都是 IsWindowVisible 为真却被遮蔽的；零面积的窗口
    也盖不住任何东西。为它们重排只会白白合成一次。
    """
    if _window_is_cloaked(hwnd):
        return False
    rect = ctypes.wintypes.RECT()
    if not _user32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rect)):
        return False
    return rect.right > rect.left and rect.bottom > rect.top


def topmost_band():
    """置顶层里可见的窗口，从最上到最下。

    只看 IsWindowVisible，不在这里过滤遮蔽/零面积：我们自己链里的窗口必须能在这份
    名单里找到，否则审计永远判「链不完整」、每拍重排。外来窗口盖不盖得住东西由
    window_covers_anything 在审计时单独判断。置顶窗口在 Z 序里总是排在非置顶之前，
    所以碰到第一扇可见的非置顶窗口就可以停。
    """
    out = []
    hwnd = _user32.GetTopWindow(None)
    while hwnd:
        if _user32.IsWindowVisible(hwnd):
            ex_style = int(_get_window_long(hwnd, GWL_EXSTYLE) or 0)
            if not ex_style & WS_EX_TOPMOST:
                break
            out.append(int(hwnd))
        hwnd = _user32.GetWindow(hwnd, GW_HWNDNEXT)
    return out


def plan_topmost_order(band, chain, is_ours=is_own_window, is_privileged=is_privileged_window,
                       ignore=()):
    """审一遍置顶层，回答「要不要重排」和「重排时排到谁的下面」。

    band：topmost_band() 的结果；chain：我们期望的窗口顺序（从上到下，最后一个是画布）。
    返回 (需要重排, 天花板句柄或 None, 天花板之下压在画布之上的外来窗口列表)。
    天花板 = 特权进程最低的那扇可见窗口；没有特权窗口时天花板就是置顶层顶端。
    天花板之上发生什么不归我们管——想压住那里的东西就得越过 ClassIsland，不做。

    ignore 里的句柄是已经证明压不过的窗口（比如 UIAccess 级别的触摸键盘、放大镜，
    它们在一个我们够不着的更高层带），审计时视而不见，否则每拍都会白白重排一次。
    """
    chain = [int(h) for h in chain if h]
    if not chain:
        return False, None, []
    chain_set = set(chain)
    privileged = [h for h in band if h not in chain_set and is_privileged(h)]
    ceiling = privileged[-1] if privileged else None
    zone = band[band.index(ceiling) + 1:] if ceiling is not None else list(band)
    canvas = chain[-1]
    if canvas not in zone:
        return True, ceiling, []
    above = zone[:zone.index(canvas)]
    foreign = [h for h in above
               if h not in chain_set and h not in ignore and not is_ours(h)
               and window_covers_anything(h)]
    if foreign:
        return True, ceiling, foreign
    if [h for h in zone if h in chain_set] != chain:
        return True, ceiling, []
    return False, ceiling, []


def apply_topmost_order(chain, ceiling):
    """按 chain 的顺序把整条链排到天花板正下方（没有天花板就是置顶层顶端）。

    从链顶往下逐个 SetWindowPos(窗口, 排在它上面的那扇)，每一步只动链里的窗口，
    ClassIsland 和其他外来窗口一个都不碰。hWndInsertAfter 是置顶窗口时被排的窗口
    也保持置顶，所以链不会掉出置顶层。
    """
    anchor = ctypes.c_void_p(int(ceiling)) if ceiling else HWND_TOPMOST
    for hwnd in chain:
        hwnd = int(hwnd)
        if not hwnd:
            continue
        _user32.SetWindowPos(ctypes.c_void_p(hwnd), anchor, 0, 0, 0, 0,
                             SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        anchor = ctypes.c_void_p(hwnd)


def enforce_topmost_order(chain, is_ours=is_own_window, is_privileged=is_privileged_window,
                          ignore=None):
    """审计 + 必要时重排。返回 (是否动手了, 天花板, 重排后仍压不过的外来窗口)。

    重排后立刻再审一次：还压在我们之上的外来窗口就是够不着的（更高的层带），交给
    调用方记进 ignore，下一拍不再为它重排。ignore 是调用方持有的集合，本函数会把
    已经不在画布之上的句柄从里面清掉——它要是哪天又冒到我们上面来，得重新较量一次。
    """
    ignore = ignore if ignore is not None else set()
    band = topmost_band()
    # 只排真的显示着的窗口：Qt 认为可见而原生窗口还没显示出来的那一瞬，排进去只会让
    # 审计永远判「链不完整」。
    chain = [int(h) for h in chain if h and _user32.IsWindowVisible(ctypes.c_void_p(int(h)))]
    if not chain:
        return False, None, []
    if ignore and chain:
        canvas = chain[-1]
        above = set(band[:band.index(canvas)]) if canvas in band else set(band)
        ignore.intersection_update(above)
    need, ceiling, _foreign = plan_topmost_order(band, chain, is_ours, is_privileged, ignore)
    if not need:
        return False, ceiling, []
    apply_topmost_order(chain, ceiling)
    band = topmost_band()
    still, ceiling, unreachable = plan_topmost_order(band, chain, is_ours, is_privileged, ignore)
    if still and unreachable:
        ignore.update(unreachable)
    return True, ceiling, unreachable


def place_under_ceiling(window_id, ceiling):
    """把一扇不在链里的窗口（提示气泡、QMenu、设置页）放到天花板正下方，即我们整条链之上。"""
    try:
        hwnd = int(window_id)
        if not hwnd:
            return
        anchor = ctypes.c_void_p(int(ceiling)) if ceiling else HWND_TOPMOST
        _user32.SetWindowPos(ctypes.c_void_p(hwnd), anchor, 0, 0, 0, 0,
                             SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
    except Exception:
        pass

def set_window_owner(window_id, owner_id):
    """把窗口设为 owner 的 owned window。

    Windows 保证 owned 窗口的 Z 序永远压在 owner 之上——面板绑定到全屏画布后，
    无论画布被点击激活还是切模式后重新显示，都不可能盖住面板，无需轮询抢顶。
    """
    try:
        user32 = ctypes.windll.user32
        fn = user32.SetWindowLongPtrW if hasattr(user32, "SetWindowLongPtrW") else user32.SetWindowLongW
        fn.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        fn.restype = ctypes.c_void_p
        fn(ctypes.c_void_p(int(window_id)), GWLP_HWNDPARENT, ctypes.c_void_p(int(owner_id)))
    except Exception:
        pass


WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000


def set_canvas_passthrough(window_id, enabled):
    """顶层分层窗口必须使用原生穿透；Qt 的鼠标透明属性只管进程内事件分发。"""
    if QApplication.platformName() == "offscreen":
        return
    user32 = ctypes.windll.user32
    get_long = user32.GetWindowLongPtrW if hasattr(user32, "GetWindowLongPtrW") else user32.GetWindowLongW
    set_long = user32.SetWindowLongPtrW if hasattr(user32, "SetWindowLongPtrW") else user32.SetWindowLongW
    get_long.argtypes = [ctypes.c_void_p, ctypes.c_int]
    get_long.restype = ctypes.c_ssize_t
    set_long.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
    set_long.restype = ctypes.c_ssize_t
    hwnd = ctypes.c_void_p(int(window_id))
    style = int(get_long(hwnd, GWL_EXSTYLE) or 0)
    wanted = (style | WS_EX_LAYERED | WS_EX_TRANSPARENT) if enabled else (style & ~WS_EX_TRANSPARENT)
    if style != wanted:
        set_long(hwnd, GWL_EXSTYLE, wanted)
        actual = int(get_long(hwnd, GWL_EXSTYLE) or 0)
        if bool(actual & WS_EX_TRANSPARENT) != bool(enabled):
            raise OSError("Cannot change canvas native mouse passthrough")


def mark_tool_window(window_id):
    """让一扇窗口不上任务栏。

    只改扩展样式不够：Qt 的 Tool 标志在窗口重建后会丢，而且有些窗口即使带了
    工具窗样式，Windows 仍按「无 owner 的可见顶层窗口」给它一个任务栏按钮。
    这里两步都做——补上工具窗样式、去掉应用窗口样式，再调任务栏的删除接口。
    """
    if QApplication.platformName() == "offscreen":
        return
    try:
        hwnd = int(window_id)
        if not hwnd:
            return
        user32 = ctypes.windll.user32
        get_long = user32.GetWindowLongPtrW if hasattr(user32, "GetWindowLongPtrW") else user32.GetWindowLongW
        set_long = user32.SetWindowLongPtrW if hasattr(user32, "SetWindowLongPtrW") else user32.SetWindowLongW
        get_long.argtypes = [ctypes.c_void_p, ctypes.c_int]
        get_long.restype = ctypes.c_ssize_t
        set_long.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
        set_long.restype = ctypes.c_ssize_t
        style = get_long(ctypes.c_void_p(hwnd), GWL_EXSTYLE) or 0
        wanted = (style | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW
        if wanted != style:
            set_long(ctypes.c_void_p(hwnd), GWL_EXSTYLE, wanted)
        _delete_from_taskbar(hwnd)
    except Exception:
        LOGGER.warning("Taskbar style update failed for HWND=%s", window_id, exc_info=True)


def _delete_from_taskbar(hwnd):
    """Remove a taskbar button through ITaskbarList without changing the window.

    COM belongs to the calling thread: balance our own initialization, but leave
    an existing different apartment intact. Native failures must not break UI.
    """
    if not hwnd or QApplication.platformName() == "offscreen":
        return False
    initialized = False
    release = None
    obj = ctypes.c_void_p()
    try:
        ole32 = ctypes.windll.ole32
        ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        ole32.CoInitializeEx.restype = ctypes.c_long
        ole32.CoUninitialize.argtypes = []
        ole32.CoUninitialize.restype = None
        ole32.CoCreateInstance.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong,
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
        ]
        ole32.CoCreateInstance.restype = ctypes.c_long
        hr = ole32.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED
        initialized = hr in (0, 1)  # Both S_OK and S_FALSE require balancing.
        if hr < 0 and hr != -2147417850:  # RPC_E_CHANGED_MODE can use existing COM.
            LOGGER.warning("Taskbar CoInitializeEx failed: HRESULT=0x%08X", hr & 0xFFFFFFFF)
            return False
        # GUID memory uses little-endian fields and four-byte alignment.
        clsid = (ctypes.c_uint32 * 4).from_buffer_copy(
            uuid.UUID("56FDF344-FD6D-11D0-958A-006097C9A090").bytes_le)
        iid = (ctypes.c_uint32 * 4).from_buffer_copy(
            uuid.UUID("56FDF342-FD6D-11D0-958A-006097C9A090").bytes_le)
        hr = ole32.CoCreateInstance(ctypes.byref(clsid), None, 1,
                                    ctypes.byref(iid), ctypes.byref(obj))
        if hr < 0 or not obj:
            LOGGER.warning("Taskbar CoCreateInstance failed: HRESULT=0x%08X", hr & 0xFFFFFFFF)
            return False
        vtable = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtable[2])
        init = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(vtable[3])
        delete = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p)(vtable[5])
        hr = init(obj)
        if hr < 0:
            LOGGER.warning("Taskbar HrInit failed: HRESULT=0x%08X", hr & 0xFFFFFFFF)
            return False
        hr = delete(obj, ctypes.c_void_p(int(hwnd)))
        if hr < 0:
            LOGGER.warning("Taskbar DeleteTab failed for HWND=%s: HRESULT=0x%08X", hwnd, hr & 0xFFFFFFFF)
            return False
        return True
    except Exception:
        LOGGER.warning("Taskbar removal failed for HWND=%s", hwnd, exc_info=True)
        return False
    finally:
        try:
            if release is not None:
                release(obj)
        except Exception:
            LOGGER.warning("Taskbar interface release failed", exc_info=True)
        finally:
            if initialized:
                try:
                    ole32.CoUninitialize()
                except Exception:
                    LOGGER.warning("Taskbar COM cleanup failed", exc_info=True)

# --- 开机自启：写当前用户的 Run 键 ---
# 只碰 HKEY_CURRENT_USER，不碰 HKEY_LOCAL_MACHINE：后者需要管理员权限，且会给这台机器
# 的所有账户装上自启，那不是用户在设置页里勾一个开关所应当承担的后果。
AUTOSTART_ROOT = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_NAME = "MyScreenDraw"


def autostart_command():
    """返回写进注册表的命令行。

    冻结版直接指向 exe。源码运行时用 pythonw.exe（不带控制台窗口）加脚本路径——写
    python.exe 会在开机时弹一个黑色控制台窗口挂在那儿，用户以为中了什么东西。
    路径一律加引号：程序装在「Program Files」这类带空格的目录下，不加引号时
    Windows 会把它当成两个参数，自启静默失效。
    """
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    launcher = sys.executable
    candidate = os.path.join(os.path.dirname(launcher), "pythonw.exe")
    if os.path.exists(candidate):
        launcher = candidate
    return f'"{launcher}" "{os.path.abspath(__file__)}"'


def autostart_enabled():
    """读注册表判断自启是否开着。读不到（非 Windows / 键不存在）都算关。"""
    if not RUNTIME_CONTEXT.autostart:
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_ROOT) as key:
            value, _ = winreg.QueryValueEx(key, AUTOSTART_NAME)
            return bool(str(value).strip())
    except FileNotFoundError:
        return False
    except OSError:
        return False
    except Exception:
        return False


def autostart_stored_command():
    """读回注册表里那条命令，用于判断它是否还指向当前这份程序。"""
    if not RUNTIME_CONTEXT.autostart:
        return ""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_ROOT) as key:
            value, _ = winreg.QueryValueEx(key, AUTOSTART_NAME)
            return str(value)
    except Exception:
        return ""


def set_autostart(enabled):
    """开/关自启。返回 True 表示注册表操作成功。

    失败不抛异常：注册表可能被组策略锁定（教室机器很常见），那种情况下应当告诉用户
    「没设上」，而不是让程序崩在一个开关上。
    """
    if not RUNTIME_CONTEXT.autostart:
        return False
    try:
        import winreg
        if enabled:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, AUTOSTART_ROOT, 0,
                                    winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, AUTOSTART_NAME, 0, winreg.REG_SZ, autostart_command())
            return True
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_ROOT, 0,
                            winreg.KEY_SET_VALUE) as key:
            try:
                winreg.DeleteValue(key, AUTOSTART_NAME)
            except FileNotFoundError:
                pass          # 本来就没开，视作成功
        return True
    except Exception as exc:
        LOGGER.warning("开机自启设置失败: %s", exc)
        return False


def heal_autostart():
    """自启开着、但记录的路径已不是当前程序时，改写成当前路径。

    便携版就是一个可以随便挪的目录。用户把它从 D:\\tools 移到 E:\\教学 之后，注册表里
    还指着旧路径——开机时那条命令找不到文件，静默失败，用户只知道「自启不管用了」。
    程序每次启动都在运行，正是发现这件事的最好时机。
    """
    if not RUNTIME_CONTEXT.autostart:
        return False
    if not autostart_enabled():
        return False
    want = autostart_command()
    if autostart_stored_command().strip() == want.strip():
        return False
    ok = set_autostart(True)
    if ok:
        LOGGER.info("开机自启路径已自愈: %s", want)
        track_event("autostart_healed")
    return ok


# --- 更新检查：默认每日自动检查；下载和安装始终由用户手动确认 ---
# 只发送版本号作为 User-Agent，不携带机器标识和使用数据。
UPDATE_API_URL = "https://api.github.com/repos/wcr20140908/MyScreenDraw/releases/latest"
UPDATE_RELEASES_URL = "https://api.github.com/repos/wcr20140908/MyScreenDraw/releases?per_page=30"
UPDATE_TIMEOUT_S = 6.0
UPDATE_DOWNLOAD_TIMEOUT_S = 15.0
UPDATE_CHECK_INTERVAL_MS = 24 * 60 * 60 * 1000
MAX_UPDATE_ARCHIVE_BYTES = 512 * 1024 * 1024
MAX_UPDATE_ARCHIVE_MEMBERS = 10000
MAX_UPDATE_UNCOMPRESSED_BYTES = 1024 * 1024 * 1024


def parse_version(text):
    """Return a comparable semantic version: beta < rc < final, including beta numbers."""
    if not isinstance(text, str):
        return None
    match = re.fullmatch(r"[vV]?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-(beta|rc)\.(0|[1-9]\d*))?", text.strip())
    if not match:
        return None
    major, minor, patch, kind, number = match.groups()
    return (int(major), int(minor), int(patch), {"beta": 0, "rc": 1, None: 2}[kind], int(number or 0))


def _official_asset_url(url, tag, name, source="github"):
    return official_asset_url(url, tag, name, source)


def _https_response(response):
    """Reject downgrade redirects, including redirects followed automatically by urllib."""
    address = response.geturl() if hasattr(response, "geturl") else None
    if address is not None and urllib.parse.urlsplit(address).scheme != "https":
        raise ValueError("insecure_redirect")


def _read_limited(response, limit):
    data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("response_too_large")
    return data


def fetch_release(channel="stable", url=None, timeout=UPDATE_TIMEOUT_S, source="github"):
    """返回所选频道的完整 release 元数据。"""
    if source not in UPDATE_SOURCES:
        return None, "bad_source"
    if channel not in ("stable", "preview"):
        return None, "bad_channel"
    url = url or releases_url(source)
    if urllib.parse.urlsplit(url).scheme != "https":
        return None, "insecure_url"
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": f"MyScreenDraw/{APP_VERSION}",
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            _https_response(response)
            payload = _read_limited(response, 1024 * 1024)
        data = json.loads(payload.decode("utf-8"))
        releases = data if isinstance(data, list) else [data]
        candidates = []
        for release in releases:
            if not isinstance(release, dict) or release.get("draft"):
                continue
            tag = release.get("tag_name")
            version = parse_version(tag)
            if version is None or not isinstance(tag, str) or not tag.startswith("v"):
                continue
            prerelease = version[3] != 2
            if prerelease != bool(release.get("prerelease")):
                continue
            if channel == "stable" and prerelease:
                continue
            name = f"MyScreenDraw-{tag}-windows-x64.zip"
            assets = release.get("assets")
            if not isinstance(assets, list):
                continue
            for asset in assets:
                if not isinstance(asset, dict) or asset.get("name") != name:
                    continue
                download_url = asset.get("browser_download_url")
                if source == "gitcode" and asset.get("type") != "attach":
                    continue
                if _official_asset_url(download_url, tag, name, source):
                    body, notes_error = release_body(release)
                    candidates.append((version, {"tag": tag, "download_url": download_url,
                                                 "asset_name": name, "prerelease": prerelease,
                                                 "body": body, "notes_error": notes_error, "source": source,
                                                 "_assets": assets, "_asset_size": asset.get("size")}))
        if candidates:
            selected_version, selected = max(candidates, key=lambda item: item[0])
            assets = selected.pop("_assets")
            size = selected.pop("_asset_size")
            tag, name = selected["tag"], selected["asset_name"]
            if selected_version[:3] >= (6, 3, 0):
                metadata_name = descriptor_name(tag)
                metadata = [a for a in assets if isinstance(a, dict)
                            and a.get("name") == metadata_name
                            and (source != "gitcode" or a.get("type") == "attach")
                            and _official_asset_url(a.get("browser_download_url"), tag, metadata_name, source)]
                if len(metadata) != 1:
                    return None, "missing_update_signature"
                metadata_request = urllib.request.Request(source_download_url(source, tag, metadata_name),
                    headers={"User-Agent": f"MyScreenDraw/{APP_VERSION}"})
                with urllib.request.urlopen(metadata_request, timeout=timeout) as response:
                    _https_response(response)
                    raw = _read_limited(response, MAX_DESCRIPTOR_BYTES)
                manifest = verify_descriptor(raw, tag, name)
                if type(size) is not int or size != manifest["size"]:
                    return None, "update_size_mismatch"
                selected["integrity"] = manifest
            elif source == "gitcode":
                return None, "missing_update_signature"
            selected["download_url"] = source_download_url(source, tag, name)
            return selected, None
        return None, "no_release"
    except urllib.error.HTTPError as exc:
        try:
            remaining = exc.headers.get("X-RateLimit-Remaining")
        except Exception:
            remaining = None
        if exc.code in (403, 429) and (remaining == "0" or remaining is None):
            return None, "rate_limited"
        return None, f"http_{exc.code}"
    except urllib.error.URLError as exc:
        return None, f"net_{getattr(exc, 'reason', 'unknown')}"
    except json.JSONDecodeError:
        return None, "bad_json"
    except Exception as exc:
        return None, f"error_{type(exc).__name__}"


def fetch_release_notes(tag, timeout=UPDATE_TIMEOUT_S, source="github"):
    """Fetch an exact tag, independently of asset selection or the latest channel."""
    tag = version_tag(tag)
    if tag is None:
        return None, "bad_release_notes"
    if source not in UPDATE_SOURCES:
        return None, "bad_source"
    url = UPDATE_SOURCES[source][0] + "/tags/" + urllib.parse.quote(tag, safe="")
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json", "User-Agent": f"MyScreenDraw/{APP_VERSION}",
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            _https_response(response)
            payload = _read_limited(response, 1024 * 1024)
        release = json.loads(payload.decode("utf-8"))
        if (not isinstance(release, dict) or release.get("tag_name") != tag
                or release.get("draft")):
            return None, "bad_release_notes"
        return release_body(release)
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429) and (exc.headers is None or exc.headers.get("X-RateLimit-Remaining") in (None, "0")):
            return None, "rate_limited"
        return None, f"http_{exc.code}"
    except urllib.error.URLError as exc:
        return None, f"net_{getattr(exc, 'reason', 'unknown')}"
    except (json.JSONDecodeError, UnicodeError):
        return None, "bad_json"
    except ValueError as exc:
        return None, "notes_too_large" if str(exc) == "response_too_large" else str(exc)
    except Exception as exc:
        return None, f"error_{type(exc).__name__}"


def fetch_latest_version(url=UPDATE_API_URL, timeout=UPDATE_TIMEOUT_S):
    """取远端最新版本号，返回 (tag, error)。二者恰有一个非 None。

    刻意用标准库 urllib 而不引入 requests：多一个第三方依赖就多一份供应链风险，
    而这里只需要一次 GET。
    """
    import urllib.request
    import urllib.error
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        # UA 只带程序名和版本，不带机器信息
        "User-Agent": f"MyScreenDraw/{APP_VERSION}",
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            # 上限 256KB：正常响应几 KB，设上限是防止对端（或中间的劫持页）
            # 返回一个无限流把内存吃光。
            payload = response.read(262144)
        data = json.loads(payload.decode("utf-8", errors="replace"))
        tag = data.get("tag_name") or data.get("name")
        if not isinstance(tag, str) or not tag.strip():
            return None, "no_tag"
        return tag.strip(), None
    except urllib.error.HTTPError as exc:
        # 限流要单独认出来。GitHub 未认证接口是每 IP 每小时 60 次，而本程序的典型场景
        # 是一间教室几十台机器共用一个出口 IP——配额是按出口 IP 算的，所以「被限流」
        # 在这里是常态而不是异常。把它混在 http_403 里，用户看到的是「检查失败：
        # http_403」，既看不懂也无法判断该怎么办（等一会儿？还是网断了？）。
        # 限流时 GitHub 回 403 或 429，并带 X-RateLimit-Remaining: 0。
        try:
            remaining = exc.headers.get("X-RateLimit-Remaining")
        except Exception:                                    # noqa: BLE001
            remaining = None
        if exc.code in (403, 429) and (remaining == "0" or remaining is None):
            return None, "rate_limited"
        return None, f"http_{exc.code}"
    except urllib.error.URLError as exc:
        return None, f"net_{getattr(exc, 'reason', 'unknown')}"
    except json.JSONDecodeError:
        return None, "bad_json"
    except Exception as exc:
        return None, f"error_{type(exc).__name__}"


def validate_update_zip(path):
    """Reject malformed or path-traversal update archives before staging."""
    if os.path.getsize(path) > MAX_UPDATE_ARCHIVE_BYTES:
        raise ValueError("archive_too_large")
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        if len(infos) > MAX_UPDATE_ARCHIVE_MEMBERS:
            raise ValueError("too_many_archive_members")
        total_uncompressed = 0
        seen = set()
        application = False
        for info in infos:
            normalized = info.filename.replace("\\", "/")
            parts = normalized.rstrip("/").split("/")
            if (not normalized or normalized.startswith("/") or "//" in normalized
                    or any(p in ("", ".", "..") or p.endswith((" ", "."))
                           or any(c in p for c in '<>:"|?*')
                           or re.match(r"(?i)^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)", p)
                           for p in parts)
                    or any(ord(c) < 32 for c in normalized)
                    or parts[0].lower() in ("data", "exports")
                    or parts[-1].lower() in ("config.json", "roster.json", "events.jsonl", "app.log")):
                raise ValueError("unsafe_archive")
            mode = (info.external_attr >> 16) & 0xFFFF
            if stat.S_ISLNK(mode) or (mode and stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR)):
                raise ValueError("unsafe_archive")
            key = normalized.rstrip("/").casefold()
            if key in seen:
                raise ValueError("duplicate_archive_member")
            seen.add(key)
            total_uncompressed += int(info.file_size)
            if total_uncompressed > MAX_UPDATE_UNCOMPRESSED_BYTES:
                raise ValueError("archive_uncompressed_too_large")
            if not normalized.rstrip("/").split("/")[-1].lower() == "myscreendraw.exe":
                continue
            if info.is_dir():
                continue
            application = True
        if not application:
            raise ValueError("missing_application")
        return len(infos)


def install_layout_supported(install_dir=None):
    """Only a portable installation with an executable can be updated in place."""
    target = APP_DIR if install_dir is None else install_dir
    return os.path.isfile(os.path.join(target, "MyScreenDraw.exe"))


def acknowledge_update_startup():
    """Acknowledge only after the new application's event loop has started."""
    ready = os.environ.pop("MYSCREENDRAW_UPDATE_READY", None)
    if not ready or not getattr(sys, "frozen", False):
        return False
    temporary = None
    try:
        ready = os.path.abspath(ready)
        folder = os.path.dirname(ready)
        root = os.path.abspath(APP_DIR)
        if (os.path.basename(ready) != "ready.json"
                or not re.fullmatch(r"\.msd-update-[0-9a-f]{32}", os.path.basename(folder))
                or os.path.normcase(os.path.dirname(folder)) != os.path.normcase(root)
                or not os.path.isdir(folder)
                or os.path.normcase(os.path.realpath(ready)) != os.path.normcase(ready)):
            return False
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder,
                                         prefix=".ready-", delete=False) as handle:
            temporary = handle.name
            json.dump({"version": APP_VERSION, "executable": os.path.abspath(sys.executable),
                       "pid": os.getpid()}, handle)
        os.replace(temporary, ready)
        return True
    except (OSError, ValueError):
        LOGGER.warning("Could not acknowledge updater startup", exc_info=True)
        return False
    finally:
        if temporary and os.path.exists(temporary):
            try:
                os.remove(temporary)
            except OSError:
                pass


def make_update_batch(zip_path, install_dir, version="", owner_pid=None):
    """Write a detached PowerShell transaction; never interpolate user paths as code."""
    if not os.path.isfile(zip_path):
        # Keep generation pure and testable; the detached transaction performs final checks.
        raise ValueError("invalid_update_path")
    if not os.path.isfile(os.path.join(install_dir, "MyScreenDraw.exe")):
        raise ValueError("install_dir_incomplete")
    root = tempfile.mkdtemp(prefix="myscreendraw_apply_")
    script = os.path.join(root, "apply.ps1")
    def string_literal(value):
        return "[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('" + base64.b64encode(str(value).encode("utf-8")).decode("ascii") + "'))"
    def literal(path):
        return string_literal(os.path.abspath(path))
    if version and parse_version(version) is None:
        raise ValueError("invalid_update_version")
    # 旧进程 PID 只作为整数参与「等它退出/替它收尾」，不参与任何路径拼接。
    try:
        owner_pid_literal = str(int(owner_pid)) if owner_pid is not None else "0"
    except (TypeError, ValueError):
        owner_pid_literal = "0"
    # Staging and backup remain on the same volume as the installation for atomic file moves.
    text = r'''$ErrorActionPreference = 'Stop'
$zip = ZIP_LITERAL
$install = INSTALL_LITERAL
$scriptRoot = SCRIPT_ROOT_LITERAL
$ownerPid = OWNER_PID_LITERAL
$version = VERSION_LITERAL
$work = Join-Path $install ('.msd-update-' + [guid]::NewGuid().ToString('N'))
$stage = Join-Path $work 'stage'
$backup = Join-Path $work 'backup'
$result = Join-Path $install 'data\update-result.json'
$ready = Join-Path $work 'ready.json'
$retainBackup = $false
$plan = [Collections.Generic.List[object]]::new()
$saved = [Collections.Generic.List[object]]::new()
$landed = [Collections.Generic.List[object]]::new()
$committed = $false
function Assert-Path($path, $owner) {
    $full = [IO.Path]::GetFullPath($path)
    $prefix = [IO.Path]::GetFullPath($owner).TrimEnd('\') + '\'
    if (-not $full.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) { throw 'path_outside_owner' }
    for ($cursor = $full; $cursor; $cursor = Split-Path -Parent $cursor) {
        $item = Get-Item -LiteralPath $cursor -Force -ErrorAction SilentlyContinue
        if ($item -and ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'reparse_point' }
    }
    return $full
}
function Assert-Tree($path) {
    $item = Get-Item -LiteralPath $path -Force -ErrorAction Stop
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'reparse_point' }
    if ($item.PSIsContainer) {
        foreach ($child in @(Get-ChildItem -LiteralPath $path -Force)) { Assert-Tree $child.FullName }
    }
}
function Move-Checked($from, $to, $fromOwner, $toOwner) {
    $from = Assert-Path $from $fromOwner
    $to = Assert-Path $to $toOwner
    Assert-Tree $from
    if (Test-Path -LiteralPath $to) { throw ('destination_exists: ' + $to) }
    Move-Item -LiteralPath $from -Destination $to -ErrorAction Stop
}
function Remove-Checked($path, $owner) {
    $path = Assert-Path $path $owner
    if (Test-Path -LiteralPath $path) {
        Assert-Tree $path
        Remove-Item -LiteralPath $path -Recurse -Force -ErrorAction Stop
    }
}
function Plan-Entry($item, $target) {
    $target = Assert-Path $target $install
    $existing = Get-Item -LiteralPath $target -Force -ErrorAction SilentlyContinue
    if ($item.PSIsContainer -and $existing -and $existing.PSIsContainer) {
        # Merge matching directories; unrelated files inside them are not ours.
        foreach ($child in @(Get-ChildItem -LiteralPath $item.FullName -Force)) {
            Plan-Entry $child (Join-Path $target $child.Name)
        }
    } else {
        $relative = $target.Substring($install.TrimEnd('\').Length + 1)
        $copy = Assert-Path (Join-Path $backup $relative) $backup
        $plan.Add(@{ source = $item.FullName; target = $target; copy = $copy })
    }
}
function Get-ExecutableHash($path) {
    # Use .NET directly: PowerShell 5.1 may inherit a PS7 module search path.
    $stream = [IO.File]::OpenRead($path)
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($algorithm.ComputeHash($stream)).Replace('-', '').ToLowerInvariant() }
    finally { $algorithm.Dispose(); $stream.Dispose() }
}
function Write-Result($value) {
    $path = Assert-Path $result $install
    [IO.Directory]::CreateDirectory((Split-Path -Parent $path)) | Out-Null
    $value | ConvertTo-Json | Set-Content -LiteralPath $path -Encoding UTF8
}
try {
    $install = Assert-Path $install (Split-Path -Parent $install)
    Assert-Tree $install
    $zip = Assert-Path $zip (Split-Path -Parent $zip)
    $work = Assert-Path $work $install
    # Wait for the exact caller; never terminate an arbitrary/reused Python PID.
    if ($ownerPid -gt 0) {
        for ($i = 0; $i -lt 40; $i++) {
            if (-not (Get-Process -Id $ownerPid -ErrorAction SilentlyContinue)) { break }
            Start-Sleep -Milliseconds 250
        }
        if (Get-Process -Id $ownerPid -ErrorAction SilentlyContinue) { throw 'application_still_running' }
    }
    $installedExe = Join-Path $install 'MyScreenDraw.exe'
    if (-not (Test-Path -LiteralPath $installedExe -PathType Leaf)) { throw 'install_dir_incomplete' }
    for ($i = 0; $i -lt 40; $i++) {
        try { $stream = [IO.File]::Open($installedExe, 'Open', 'ReadWrite', 'None'); $stream.Close(); break }
        catch [IO.IOException] { if ($i -eq 39) { throw 'application_still_running' }; Start-Sleep -Milliseconds 250 }
    }
    $stage = Assert-Path $stage $work
    $backup = Assert-Path $backup $work
    [IO.Directory]::CreateDirectory($stage) | Out-Null
    [IO.Directory]::CreateDirectory($backup) | Out-Null
    # Expand-Archive resolves DestinationPath as a wildcard path internally.
    Expand-Archive -LiteralPath $zip -DestinationPath ([Management.Automation.WildcardPattern]::Escape($stage)) -Force
    Assert-Tree $stage
    $source = $stage
    if (-not (Test-Path -LiteralPath (Join-Path $source 'MyScreenDraw.exe') -PathType Leaf)) {
        $children = @(Get-ChildItem -LiteralPath $stage -Force)
        if ($children.Count -ne 1 -or -not $children[0].PSIsContainer) { throw 'invalid_archive_layout' }
        $source = $children[0].FullName
    }
    if (-not (Test-Path -LiteralPath (Join-Path $source 'MyScreenDraw.exe') -PathType Leaf)) { throw 'missing_application' }
    if ($version) {
        $manifest = Get-Content -LiteralPath (Join-Path $source 'RELEASE-MANIFEST.json') -Raw | ConvertFrom-Json
        if ($manifest.app_version -ne $version.TrimStart('v', 'V')) { throw 'update_version_mismatch' }
        $expectedHash = [string]$manifest.sha256
        if ($expectedHash -notmatch '^[a-fA-F0-9]{64}$' -or
            (Get-ExecutableHash (Join-Path $source 'MyScreenDraw.exe')) -ne $expectedHash) {
            throw 'update_executable_hash_mismatch'
        }
    }
    $incoming = @(Get-ChildItem -LiteralPath $source -Force | Where-Object { $_.Name -notin @('data', 'exports') })
    foreach ($item in $incoming) {
        if ($item.Name -like '.msd-update-*') { throw 'reserved_update_path' }
        Plan-Entry $item (Join-Path $install $item.Name)
    }
    foreach ($entry in $plan) {
        if (Test-Path -LiteralPath $entry.target) {
            [IO.Directory]::CreateDirectory((Split-Path -Parent $entry.copy)) | Out-Null
            # Record intent first, including errors reported after a successful move.
            $saved.Add($entry)
            Move-Checked $entry.target $entry.copy $install $backup
        }
    }
    foreach ($entry in $plan) {
        if (Test-Path -LiteralPath $entry.target) { throw ('destination_exists: ' + $entry.target) }
        $landed.Add($entry)
        Move-Checked $entry.source $entry.target $stage $install
    }
    if (-not (Test-Path -LiteralPath (Join-Path $install 'MyScreenDraw.exe') -PathType Leaf)) { throw 'missing_application' }
    if ($version -and (Get-ExecutableHash (Join-Path $install 'MyScreenDraw.exe')) -ne $expectedHash) {
        throw 'installed_executable_hash_mismatch'
    }
    # A fresh bootloader must not inherit PyInstaller worker-process state.
    $env:PYINSTALLER_RESET_ENVIRONMENT = '1'
    if ($version) { $env:MYSCREENDRAW_UPDATE_READY = $ready }
    Write-Result @{ status = 'starting'; version = $version }
    # PowerShell 5.1 Start-Process may resolve bracket paths as wildcards.
    # CreateProcess via .NET treats both executable and working directory literally.
    $startInfo = [Diagnostics.ProcessStartInfo]::new()
    $startInfo.FileName = Join-Path $install 'MyScreenDraw.exe'
    $startInfo.WorkingDirectory = $install
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $launched = @([Diagnostics.Process]::Start($startInfo))
    if ($version) {
        $confirmed = $false
        for ($i = 0; $i -lt 80; $i++) {
            if (Test-Path -LiteralPath $ready -PathType Leaf) {
                $ack = Get-Content -LiteralPath (Assert-Path $ready $work) -Raw | ConvertFrom-Json
                if ($ack.version -eq $version -and $ack.executable -eq (Join-Path $install 'MyScreenDraw.exe')) {
                    $confirmed = $true
                    break
                }
            }
            if ($launched[0].HasExited) { throw 'updated_application_exited_early' }
            Start-Sleep -Milliseconds 250
        }
        if (-not $confirmed) {
            # A live but unready process may still hold payload files. Never delete
            # its files or the rollback backup based merely on elapsed time.
            $retainBackup = $true
            throw 'restart_unconfirmed_backup_retained'
        }
    }
    # Only a ready new application commits the update and permits backup cleanup.
    $committed = $true
    Write-Result @{ status = 'success'; version = $version }
} catch {
    $failure = $_.Exception.Message
    if ($version -and $launched -and -not $launched[0].HasExited) { $retainBackup = $true }
    if (-not $committed -and -not $retainBackup) {
        for ($i = $landed.Count - 1; $i -ge 0; $i--) {
            try { Remove-Checked $landed[$i].target $install }
            catch { $failure += '; rollback_failed: ' + $_.Exception.Message }
        }
        foreach ($entry in $saved) {
            # A failed backup move may leave the original untouched; never delete it.
            if (Test-Path -LiteralPath $entry.copy) {
                try { Move-Checked $entry.copy $entry.target $backup $install }
                catch { $failure += '; rollback_failed: ' + $_.Exception.Message }
            }
        }
    }
    Write-Result @{ status = 'failed'; detail = $failure; backup = $backup }
    exit 1
} finally {
    # Cleanup never discards an uncommitted backup or follows a reparse point.
    if ($committed) {
        try { Remove-Checked $backup $work } catch { Write-Warning $_.Exception.Message }
        try { Remove-Checked $ready $work } catch { Write-Warning $_.Exception.Message }
    }
    try { Remove-Checked $stage $work } catch { Write-Warning $_.Exception.Message }
    try {
        if ((Test-Path -LiteralPath $work) -and @(Get-ChildItem -LiteralPath $work -Force).Count -eq 0) {
            Remove-Checked $work $install
        }
    } catch { Write-Warning $_.Exception.Message }
    try { Remove-Checked $zip (Split-Path -Parent $zip) } catch { Write-Warning $_.Exception.Message }
    try { Remove-Checked $PSCommandPath $scriptRoot } catch { Write-Warning $_.Exception.Message }
    # Only empty helper/download directories under TEMP, never arbitrary siblings.
    foreach ($directory in @($scriptRoot, (Split-Path -Parent $zip))) {
        try {
            $directory = Assert-Path $directory ([IO.Path]::GetTempPath())
            if ((Split-Path -Leaf $directory) -match '^myscreendraw_(apply|update)_' -and
                (Test-Path -LiteralPath $directory) -and @(Get-ChildItem -LiteralPath $directory -Force).Count -eq 0) {
                Remove-Checked $directory ([IO.Path]::GetTempPath())
            }
        } catch { Write-Warning $_.Exception.Message }
    }
}
'''.replace('ZIP_LITERAL', literal(zip_path)).replace('INSTALL_LITERAL', literal(install_dir)).replace('SCRIPT_ROOT_LITERAL', literal(root)).replace('OWNER_PID_LITERAL', owner_pid_literal).replace('VERSION_LITERAL', string_literal(version or ""))
    try:
        with open(script, "w", encoding="utf-8-sig") as handle:
            handle.write(text)
    except Exception:
        if os.path.isfile(script):
            os.remove(script)
        os.rmdir(root)
        raise
    return script


class UpdateDownloadWorker(QThread):
    finished_download = pyqtSignal(object, object)
    progress = pyqtSignal(int, int)

    def __init__(self, url, parent=None, *, integrity=None):
        super().__init__(parent)
        self.url = url
        self.integrity = integrity
        self.download_path = None

    def run(self):
        import urllib.request
        try:
            root = tempfile.mkdtemp(prefix="myscreendraw_update_")
            path = os.path.join(root, "update.zip")
            request = urllib.request.Request(self.url, headers={"User-Agent": f"MyScreenDraw/{APP_VERSION}"})
            with urllib.request.urlopen(request, timeout=UPDATE_DOWNLOAD_TIMEOUT_S) as response:
                _https_response(response)
                declared = int(response.headers.get("Content-Length") or 0)
                if declared < 0 or declared > MAX_UPDATE_ARCHIVE_BYTES:
                    raise ValueError("archive_too_large")
                integrity = self.integrity
                if integrity and declared and declared != integrity["size"]:
                    raise ValueError("update_size_mismatch")
                expected = integrity["size"] if integrity else declared
                digest = hashlib.sha256()
                self.progress.emit(0, expected)
                with open(path, "wb") as out:
                    total = 0
                    while True:
                        if self.isInterruptionRequested():
                            raise InterruptedError("download_cancelled")
                        chunk = response.read(1024 * 64)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > MAX_UPDATE_ARCHIVE_BYTES:
                            raise ValueError("archive_too_large")
                        if expected and total > expected:
                            raise ValueError("update_size_mismatch")
                        digest.update(chunk)
                        out.write(chunk)
                        self.progress.emit(total, expected)
                if declared and total != declared:
                    raise ValueError("download_incomplete")
                if integrity and (total != integrity["size"] or digest.hexdigest() != integrity["sha256"]):
                    raise ValueError("update_hash_mismatch")
            if self.isInterruptionRequested():
                raise InterruptedError("download_cancelled")
            self.download_path = path
            self.finished_download.emit(path, None)
        except Exception as exc:
            try:
                if 'root' in locals():
                    shutil.rmtree(root, ignore_errors=True)
            finally:
                self.finished_download.emit(None, "download_cancelled" if isinstance(exc, InterruptedError)
                                            else f"error_{type(exc).__name__}: {exc}")


class UpdateCheckWorker(QThread):
    """在后台线程里读取所选频道的 release 元数据。"""
    finished_check = pyqtSignal(object, object)

    def __init__(self, channel="stable", parent=None, *, source="github"):
        super().__init__(parent)
        self.channel = channel
        self.source = source

    def run(self):
        release, error = fetch_release(self.channel, source=self.source)
        self.finished_check.emit(release, error)


# Windows 触控/手写笔手势开关（MSDN: Disabling the press and hold gesture）
TABLET_DISABLE_PRESSANDHOLD = 0x00000001
TABLET_DISABLE_PENTAPFEEDBACK = 0x00000008
TABLET_DISABLE_PENBARRELFEEDBACK = 0x00000010
TABLET_DISABLE_TOUCHUIFORCEON = 0x00000100
TABLET_DISABLE_TOUCHSWITCH = 0x00008000
TABLET_DISABLE_FLICKS = 0x00010000
TABLET_DISABLE_SMOOTHSCROLLING = 0x00080000
TABLET_DISABLE_FLICKFALLBACKKEYS = 0x00100000
TABLET_PEN_PROPERTY = "MicrosoftTabletPenServiceProperty"

def disable_touch_gestures(window_id):
    """关掉 Windows 对该窗口的触控手势加工，让触摸像鼠标一样即时、逐点上报。

    教室触控大屏上不关掉会踩三个坑：
    ① 「按住不动 = 右键」：系统按住约 800ms 后发 WM_RBUTTONDOWN，手指停在原地想让直线
       定形时会被判成右键——本程序右键是「取消取点 / 移除教具 / 退出聚光灯」，等于画到
       一半功能乱跳；这也正是「停笔转直线」必须先解决的前置问题。
    ② 按住时屏幕上会先画一圈系统自己的等待光环，盖在笔迹上。
    ③ flick（甩动）手势会把快速划动吞掉当成翻页/滚动，笔画直接丢一截。
    """
    try:
        user32 = ctypes.windll.user32
        flags = (TABLET_DISABLE_PRESSANDHOLD | TABLET_DISABLE_PENTAPFEEDBACK
                 | TABLET_DISABLE_PENBARRELFEEDBACK | TABLET_DISABLE_TOUCHUIFORCEON
                 | TABLET_DISABLE_TOUCHSWITCH | TABLET_DISABLE_FLICKS
                 | TABLET_DISABLE_SMOOTHSCROLLING | TABLET_DISABLE_FLICKFALLBACKKEYS)
        user32.SetPropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_void_p]
        user32.SetPropW(ctypes.c_void_p(int(window_id)), TABLET_PEN_PROPERTY, ctypes.c_void_p(flags))
    except Exception:
        pass

def make_rotate_icon(color, size=22):
    """程序化绘制「旋转」圆弧箭头图标。

    不用 ⟳/🔄 之类字符：Windows 各版本的字体回退不一致，缺字形时按钮上会显示成
    豆腐块方框（本项目历史上已经因为 emoji 乱码退回过纯文字）。自己画则任何环境一致。
    """
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(color), max(2.0, size / 11.0))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        margin = size * 0.22
        box = QRectF(margin, margin, size - 2 * margin, size - 2 * margin)
        painter.drawArc(box, 55 * 16, 265 * 16)          # 缺口留在右上角给箭头
        # 箭头：贴在圆弧起点（约 55°）的切线方向上
        angle = math.radians(55.0)
        radius = box.width() / 2.0
        tip = QPointF(box.center().x() + radius * math.cos(angle),
                      box.center().y() - radius * math.sin(angle))
        head = size * 0.26
        painter.setBrush(QColor(color))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPolygon(QPolygonF([
            QPointF(tip.x() - head * 0.15, tip.y() - head * 0.95),
            QPointF(tip.x() + head * 0.85, tip.y() + head * 0.05),
            QPointF(tip.x() - head * 0.60, tip.y() + head * 0.55),
        ]))
    finally:
        painter.end()
    return QIcon(pixmap)


# --- 图标 UI：全部图标程序化绘制，不引入任何图片资源 ---
# 为什么不用字体图标 / emoji：见 make_rotate_icon 的说明——Windows 各版本字体回退
# 不一致，缺字形就是豆腐块方框，本项目历史上已因此从 emoji 退回纯文字。为什么不用
# .svg/.png：MyScreenDraw.spec 的 datas 只带许可证文件，加图片就得同时改打包清单，
# 且冻结后路径解析多一层出错面。QPainter 画出来的图标任何环境完全一致，零资源依赖。

def make_ui_icon(name, color, size=22):
    """统一使用 ui_icons 的原创图标词典，避免经典栏与图标栏出现两套画法。"""
    from ui_icons import make_ui_icon as _make_new_icon
    return _make_new_icon(name, color, size)


# --- 笔迹图形识别：把手绘的不规则笔迹拟合成标准平面图形（纯几何，零依赖） ---
class StrokeShapeRecognizer:
    """单笔笔迹 → LINE / TRIANGLE / RECT / PARALLELOGRAM / TRAPEZOID / CIRCLE / ELLIPSE。

    流程：去重 → 直线检验(主成分) → 闭合检验 → 等距重采样 → 弦角法找拐角 →
    按拐角数走多边形拟合(顶点=相邻边直线求交)或圆/椭圆拟合；全程带残差校验，
    拟合不达标返回 None，笔迹保留原样。虚线由画布层将连续共线短直线合并而成。
    """
    RESAMPLE_N = 128        # 闭合笔迹重采样点数
    # 下面四个常量用合成手绘样本（工整/潦草两档，各 800 例）扫参标定：
    # 平滑窗口调小 + 拐角弦窗口调大，能在不误伤圆/椭圆的前提下把「潦草梯形」「潦草平行
    # 四边形」的钝角保住——这两类正是被磨钝后掉进圆/椭圆分支的重灾区。
    SMOOTH_WINDOW = 3       # 重采样后的环形移动平均窗口（越大越平滑，但会磨钝真实拐角）
    CORNER_WINDOW = 6       # 拐角检测的弦窗口（重采样步数）
    CORNER_MIN_TURN = 26.0  # 视为拐角的最小转角（度）——细长菱形/平缓梯形的钝角转角很小，
                            # 宁可多收几个弱拐角，再由「建形后量残差」的评分环节筛掉
    CORNER_NMS = 8          # 拐角非极大值抑制半径（重采样步数）
    STRONG_TURN = 48.0      # 硬拐角阈值：≥5 个硬拐角视为不支持的多边形
    PARALLEL_TOL = 12.0     # 对边平行判定容差（度）
    AXIS_SNAP = 7.0         # 方向吸附到水平/垂直的容差（度）

    # ---------- 基础向量工具 ----------
    @staticmethod
    def _dist(a, b):
        return math.hypot(b[0] - a[0], b[1] - a[1])

    @staticmethod
    def _angle_between(v1, v2):
        """两向量夹角（度，0~180）。"""
        n1 = math.hypot(*v1)
        n2 = math.hypot(*v2)
        if n1 < 1e-9 or n2 < 1e-9:
            return 0.0
        c = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)))
        return math.degrees(math.acos(c))

    @staticmethod
    def _line_angle_diff(a_deg, b_deg):
        """两条直线方向差（度，0~90，无向）。"""
        d = abs(a_deg - b_deg) % 180.0
        return min(d, 180.0 - d)

    @classmethod
    def _mean_axis_angle(cls, angles_lens):
        """按长度加权平均一组直线方向（倍角法回避 0/180 折叠）。输入 [(角度, 权重)]。"""
        sx = sy = 0.0
        for ang, weight in angles_lens:
            rad = math.radians(ang * 2.0)
            sx += math.cos(rad) * weight
            sy += math.sin(rad) * weight
        if abs(sx) < 1e-9 and abs(sy) < 1e-9:
            return angles_lens[0][0]
        return math.degrees(math.atan2(sy, sx)) / 2.0 % 180.0

    @classmethod
    def _snap_axis(cls, angle_deg, tol=None):
        """接近水平/垂直时吸附；返回吸附后的角度。"""
        tol = cls.AXIS_SNAP if tol is None else tol
        a = angle_deg % 180.0
        for target in (0.0, 90.0, 180.0):
            if abs(a - target) <= tol:
                return target % 180.0
        return a

    # ---------- 主入口 ----------
    @classmethod
    def recognize(cls, raw_points):
        try:
            return cls._recognize(raw_points)
        except Exception as exc:
            track_event("smart_shape_error", **error_metadata(exc))
            return None

    @classmethod
    def _prepare(cls, raw_points):
        """去重并算出长度/对角线；太短太小的笔迹在这里就否掉。

        抽出来是为了让 recognize 和 can_form_shape 共用同一套早期否决——两边各写
        一份的话，阈值一改就会漂移，UI 会出现「光环转完了但不变形」或者反过来
        「明明能识别却不给光环」。
        """
        pts = []
        for p in raw_points:
            xy = (float(p[0]), float(p[1]))
            if not pts or cls._dist(pts[-1], xy) > 0.7:
                pts.append(xy)
        if len(pts) < 8:
            return None
        length = sum(cls._dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        diag = math.hypot(max(xs) - min(xs), max(ys) - min(ys))
        if length < 40 or diag < 18:
            return None
        return pts, length, diag

    @classmethod
    def _is_open_stroke(cls, pts, length, diag):
        """首尾离得太远 → 没闭合，既不是直线也不可能是多边形/圆。"""
        gap = cls._dist(pts[0], pts[-1])
        return gap > max(22.0, 0.12 * length) or gap > 0.55 * diag

    @classmethod
    def can_form_shape(cls, raw_points):
        """这笔【有没有可能】变成标准图形？保守判断：只在确定不可能时返回 False。

        用途是让「停笔定形」在明显不可能的笔迹上立刻放弃，而不是转满 650ms 光环、
        到点了却纹丝不动——写字时每一笔都是开放曲线，那圈光环纯属干扰。

        注意这不是完整识别：闭合的笔迹这里一律返回 True，因为它还要过重采样、
        拐角检测、多边形/圆拟合和残差校验，那些便宜不了，只能照常等满时间。
        """
        prepared = cls._prepare(raw_points)
        if prepared is None:
            return False
        pts, length, diag = prepared
        if cls._try_line(pts):
            return True
        return not cls._is_open_stroke(pts, length, diag)

    @classmethod
    def _recognize(cls, raw_points):
        prepared = cls._prepare(raw_points)
        if prepared is None:
            return None
        pts, length, diag = prepared
        line = cls._try_line(pts)
        if line:
            return line
        if cls._is_open_stroke(pts, length, diag):
            return None                      # 既不是直线也没闭合 → 保留笔迹
        loop = cls._resample_closed(pts, cls.RESAMPLE_N)
        if loop is None:
            return None
        loop = cls._smooth_loop(loop, cls.SMOOTH_WINDOW)   # 抹掉抖动毛刺，避免噪声被当成拐角
        corners = cls._detect_corners(loop)
        spec = cls._classify_closed(loop, corners, length)
        return spec

    # ---------- 直线 ----------
    @classmethod
    def _pca(cls, pts):
        n = len(pts)
        mx = sum(p[0] for p in pts) / n
        my = sum(p[1] for p in pts) / n
        sxx = sxy = syy = 0.0
        for x, y in pts:
            dx, dy = x - mx, y - my
            sxx += dx * dx
            sxy += dx * dy
            syy += dy * dy
        sxx /= n; sxy /= n; syy /= n
        tr = sxx + syy
        det = sxx * syy - sxy * sxy
        root = math.sqrt(max(0.0, tr * tr / 4.0 - det))
        l1 = tr / 2.0 + root
        l2 = max(0.0, tr / 2.0 - root)
        if abs(sxy) > 1e-9:
            v = (l1 - syy, sxy)
        elif sxx >= syy:
            v = (1.0, 0.0)
        else:
            v = (0.0, 1.0)
        norm = math.hypot(*v)
        v = (v[0] / norm, v[1] / norm)
        return (mx, my), v, l1, l2

    @classmethod
    def _try_line(cls, pts):
        center, direction, l1, l2 = cls._pca(pts)
        proj = [(p[0] - center[0]) * direction[0] + (p[1] - center[1]) * direction[1] for p in pts]
        lo, hi = min(proj), max(proj)
        extent = hi - lo
        if extent < 26:
            return None
        if math.sqrt(l2) > max(3.5, 0.045 * extent):
            return None
        start = (center[0] + direction[0] * lo, center[1] + direction[1] * lo)
        end = (center[0] + direction[0] * hi, center[1] + direction[1] * hi)
        first, last = pts[0], pts[-1]
        if (last[0] - first[0]) * direction[0] + (last[1] - first[1]) * direction[1] < 0:
            start, end = end, start           # 端点顺序跟随书写方向
        return {"type": "LINE", "points": cls._snap_segment(start, end)}

    @classmethod
    def _snap_segment(cls, start, end):
        """直线方向接近 0/45/90/135 度时吸附摆正（绕中点旋转，长度不变）。"""
        angle = math.degrees(math.atan2(end[1] - start[1], end[0] - start[0])) % 180.0
        target = None
        for cand, tol in ((0.0, 6.0), (90.0, 6.0), (180.0, 6.0), (45.0, 4.0), (135.0, 4.0)):
            if abs(angle - cand) <= tol:
                target = cand % 180.0
                break
        if target is None:
            return [start, end]
        half = cls._dist(start, end) / 2.0
        mx = (start[0] + end[0]) / 2.0
        my = (start[1] + end[1]) / 2.0
        rad = math.radians(target)
        dx, dy = math.cos(rad), math.sin(rad)
        if (end[0] - start[0]) * dx + (end[1] - start[1]) * dy < 0:
            dx, dy = -dx, -dy
        return [(mx - dx * half, my - dy * half), (mx + dx * half, my + dy * half)]

    # ---------- 重采样与拐角 ----------
    @classmethod
    def _resample_closed(cls, pts, n):
        loop_pts = pts + [pts[0]]
        seg_lens = [cls._dist(loop_pts[i], loop_pts[i + 1]) for i in range(len(loop_pts) - 1)]
        total = sum(seg_lens)
        if total < 1e-6:
            return None
        step = total / n
        result = [loop_pts[0]]
        seg_index, seg_used = 0, 0.0
        for _ in range(1, n):
            need = step
            while seg_index < len(seg_lens):
                remain = seg_lens[seg_index] - seg_used
                if remain > need:
                    seg_used += need
                    a, b = loop_pts[seg_index], loop_pts[seg_index + 1]
                    t = seg_used / seg_lens[seg_index]
                    result.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
                    break
                need -= remain
                seg_index += 1
                seg_used = 0.0
            else:
                result.append(loop_pts[-1])
        return result

    @classmethod
    def _smooth_loop(cls, loop, window=5):
        """闭环环形移动平均：窗口很小，只压手抖噪声，真实拐角保持锐利。"""
        n = len(loop)
        half = window // 2
        out = []
        for i in range(n):
            sx = sy = 0.0
            for k in range(-half, half + 1):
                px, py = loop[(i + k) % n]
                sx += px
                sy += py
            out.append((sx / (2 * half + 1), sy / (2 * half + 1)))
        return out

    @classmethod
    def _detect_corners(cls, loop):
        n = len(loop)
        w = cls.CORNER_WINDOW
        turns = []
        for i in range(n):
            a = loop[(i - w) % n]
            b = loop[i]
            c = loop[(i + w) % n]
            turns.append(cls._angle_between((b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])))
        candidates = sorted((i for i in range(n) if turns[i] >= cls.CORNER_MIN_TURN),
                            key=lambda i: turns[i], reverse=True)
        picked = []
        for i in candidates:
            if all(min((i - j) % n, (j - i) % n) >= cls.CORNER_NMS for j in picked):
                picked.append(i)
        picked.sort()
        return [(i, turns[i]) for i in picked]

    # ---------- 多边形 ----------
    @classmethod
    def _fit_side_line(cls, loop, i0, i1):
        """取两拐角之间靠中段的点拟合边所在直线，返回 (中心点, 单位方向)。"""
        n = len(loop)
        m = (i1 - i0) % n
        if m < 4:
            a, b = loop[i0], loop[i1 % n]
            d = (b[0] - a[0], b[1] - a[1])
            norm = math.hypot(*d)
            if norm < 1e-9:
                return None
            return a, (d[0] / norm, d[1] / norm)
        trim = max(1, m // 5)
        side_pts = [loop[(i0 + t) % n] for t in range(trim, m - trim + 1)]
        if len(side_pts) < 2:
            side_pts = [loop[i0], loop[i1 % n]]
        center, direction, _, _ = cls._pca(side_pts)
        return center, direction

    @staticmethod
    def _intersect_lines(line_a, line_b):
        (ax, ay), (adx, ady) = line_a
        (bx, by), (bdx, bdy) = line_b
        det = adx * bdy - ady * bdx
        if abs(det) < 1e-6:
            return None
        t = ((bx - ax) * bdy - (by - ay) * bdx) / det
        return (ax + adx * t, ay + ady * t)

    @classmethod
    def _refine_vertices(cls, loop, corner_indices):
        k = len(corner_indices)
        sides = []
        for j in range(k):
            side = cls._fit_side_line(loop, corner_indices[j], corner_indices[(j + 1) % k])
            if side is None:
                return None
            sides.append(side)
        diag = cls._loop_diag(loop)
        vertices = []
        for j in range(k):
            fallback = loop[corner_indices[j]]
            point = cls._intersect_lines(sides[(j - 1) % k], sides[j])
            if point is None or cls._dist(point, fallback) > 0.3 * diag:
                point = fallback
            vertices.append(point)
        return vertices

    @classmethod
    def _loop_diag(cls, loop):
        xs = [p[0] for p in loop]
        ys = [p[1] for p in loop]
        return math.hypot(max(xs) - min(xs), max(ys) - min(ys))

    @classmethod
    def _poly_residual(cls, loop, vertices):
        """重采样点到多边形轮廓的平均距离，衡量拟合好坏。"""
        total = 0.0
        k = len(vertices)
        for p in loop:
            best = float("inf")
            for j in range(k):
                a = vertices[j]
                b = vertices[(j + 1) % k]
                dx, dy = b[0] - a[0], b[1] - a[1]
                len_sq = dx * dx + dy * dy
                if len_sq < 1e-9:
                    d = cls._dist(p, a)
                else:
                    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / len_sq))
                    d = math.hypot(p[0] - a[0] - dx * t, p[1] - a[1] - dy * t)
                best = min(best, d)
            total += best
        return total / len(loop)

    # 候选形状的优先级：自由度越少越「标准」，残差接近时优先采用更受约束的那个。
    # 矩形/菱形 5 自由度 < 三角形/平行四边形 6 < 梯形 7。
    SHAPE_PREFERENCE = ("RECT", "DIAMOND", "TRIANGLE", "PARALLELOGRAM", "TRAPEZOID")
    SPECIALIZE_TOL = 1.18      # 更受约束的候选残差不超过最优候选的 1.18 倍即优先采用
    CLEAR_TURN = 40.0          # 「明确拐角」阈值：真圆/真椭圆上根本不会出现这种转角
    POLY_BIAS_STRONG = 0.80    # 明确拐角 ≥3 个时多边形残差打八折再与圆/椭圆比较
    POLY_BIAS_WEAK = 0.90      # 只有弱拐角时的轻度偏向

    @classmethod
    def _classify_closed(cls, loop, corners, stroke_length):
        """闭合笔迹分类：把所有候选形状「先建形、再量残差」，取拟合最好的那个。

        旧实现是一串阈值级联（先看有没有弱拐角就改试圆/椭圆、再按对边平行度分支），
        任何一个阈值擦边就整体走错分支——手绘梯形被判成椭圆、平行四边形被判成三角形
        都出在这里。现在改成：枚举三角形/矩形/菱形/平行四边形/梯形/圆/椭圆的具体形状，
        逐个量「重采样点到该形状轮廓的平均距离」，谁贴得最紧就是谁，阈值只用来兜底否决。
        """
        strong = [c for c in corners if c[1] >= cls.STRONG_TURN]
        if len(corners) >= 5 and len(strong) >= 5:
            return None                       # 五边形及以上：不在支持列表，保留笔迹
        clear = [c for c in corners if c[1] >= cls.CLEAR_TURN]
        diag = max(1e-6, cls._loop_diag(loop))
        poly = cls._best_polygon(loop, corners, diag)
        if poly is not None and poly[1] > min(20.0, max(5.0, 0.02 * stroke_length)):
            poly = None                       # 多边形拟合太糙，交给圆/椭圆或保留笔迹
        round_spec = cls._fit_round(loop)
        round_score = cls._round_residual(loop, round_spec) if round_spec is not None else None
        if poly is None:
            return round_spec
        if round_spec is None:
            return poly[0]
        # 拐角明确时多边形优先：否则一个略歪的梯形常常被椭圆抢走
        if len(clear) >= 3:
            bias = cls.POLY_BIAS_STRONG
        elif len(corners) >= 3:
            bias = cls.POLY_BIAS_WEAK
        else:
            bias = 1.0
        return poly[0] if poly[1] * bias <= round_score else round_spec

    @classmethod
    def _best_polygon(cls, loop, corners, diag):
        """枚举 3/4 顶点的多边形候选并评分，返回 (spec, 残差) 或 None。"""
        if len(corners) < 3:
            return None
        n = len(loop)
        by_strength = [c[0] for c in sorted(corners, key=lambda c: -c[1])]
        index_sets = [tuple(sorted(c[0] for c in corners))] if len(corners) in (3, 4) else []
        for want in (4, 3):
            if len(by_strength) >= want:
                index_sets.append(tuple(sorted(by_strength[:want])))
        if len(corners) == 3:
            # 只找到 3 个拐角时补一个「离三角形轮廓最远」的顶点再试四边形：
            # 手绘平行四边形的钝角常被平滑吃掉，只按 3 点拟合必然退化成三角形。
            base = sorted(c[0] for c in corners)
            tri = cls._refine_vertices(loop, base)
            if tri is not None:
                extra = cls._farthest_index(loop, tri, base, 0.05 * diag)
                if extra is not None:
                    index_sets.append(tuple(sorted(base + [extra])))
        scored = []
        for idx in dict.fromkeys(index_sets):
            if len(idx) < 3 or len(set(idx)) != len(idx):
                continue
            if any(min((a - b) % n, (b - a) % n) < 3 for a, b in zip(idx, idx[1:] + idx[:1])):
                continue                      # 顶点挨得太近，拟合出的边没有意义
            vertices = cls._refine_vertices(loop, list(idx))
            if vertices is None:
                continue
            for spec in cls._shape_candidates(vertices):
                points = spec.get("points") or []
                if len(points) < 3:
                    continue
                # 评分用「未吸附水平/垂直」的原始形状：摆正是有意的美化，
                # 若拿吸附后的形状去比残差，稍微歪一点的矩形就会输给平行四边形。
                score = cls._poly_residual(loop, spec.pop("raw_points", None) or points)
                rank = cls.SHAPE_PREFERENCE.index(spec["type"]) if spec["type"] in cls.SHAPE_PREFERENCE else 99
                scored.append((score, rank, spec))
        if not scored:
            return None
        best = min(s[0] for s in scored)
        tolerance = best * cls.SPECIALIZE_TOL + 0.004 * diag
        eligible = sorted((s for s in scored if s[0] <= tolerance), key=lambda s: (s[1], s[0]))
        chosen = eligible[0]
        return chosen[2], chosen[0]

    @classmethod
    def _farthest_index(cls, loop, vertices, existing, min_distance):
        """找出离给定多边形轮廓最远的重采样点下标（需与已有拐角拉开距离）。"""
        n = len(loop)
        best_index, best_distance = None, min_distance
        for i, p in enumerate(loop):
            if any(min((i - j) % n, (j - i) % n) < cls.CORNER_NMS for j in existing):
                continue
            distance = cls._poly_residual([p], vertices)
            if distance > best_distance:
                best_index, best_distance = i, distance
        return best_index

    @classmethod
    def _shape_candidates(cls, verts):
        """把一组顶点展开成所有可能的标准形状（建形失败的候选自动跳过）。"""
        if len(verts) == 3:
            return [{"type": "TRIANGLE", "points": list(verts)}]
        sides = [(verts[(i + 1) % 4][0] - verts[i][0], verts[(i + 1) % 4][1] - verts[i][1]) for i in range(4)]
        lens = [math.hypot(*s) for s in sides]
        perimeter = sum(lens)
        if perimeter < 1e-6:
            return []
        out = []
        if min(lens) < 0.12 * perimeter:
            # 一条边明显偏短：并掉这条边退化成三角形，作为候选参与评分（不再直接下结论）
            short = lens.index(min(lens))
            merged = ((verts[short][0] + verts[(short + 1) % 4][0]) / 2.0,
                      (verts[short][1] + verts[(short + 1) % 4][1]) / 2.0)
            out.append({"type": "TRIANGLE",
                        "points": [merged if i == short else verts[i] for i in range(4) if i != (short + 1) % 4]})
        builders = (
            ("RECT", cls._build_rect, ()),
            ("DIAMOND", cls._build_diamond, ()),
            ("PARALLELOGRAM", cls._build_parallelogram, None),
            ("TRAPEZOID", cls._build_trapezoid, (True,)),
            ("TRAPEZOID", cls._build_trapezoid, (False,)),
        )
        for name, build, extra in builders:
            try:
                if extra is None:                      # 平行四边形没有摆正步骤
                    out.append({"type": name, "points": build(verts)})
                else:
                    out.append({"type": name, "points": build(verts, *extra, snap=True),
                                "raw_points": build(verts, *extra, snap=False)})
            except Exception:
                continue
        return out

    @classmethod
    def _round_residual(cls, loop, spec):
        """重采样点到拟合圆/椭圆的平均距离，量纲与 _poly_residual 一致，可直接比大小。"""
        cx, cy = spec["center"]
        if spec["type"] == "CIRCLE":
            radius = spec["radius"]
            return sum(abs(cls._dist(p, (cx, cy)) - radius) for p in loop) / len(loop)
        a = max(1e-6, spec["rx"])
        b = max(1e-6, spec["ry"])
        rad = math.radians(spec.get("rotation", 0.0))
        cos_t, sin_t = math.cos(-rad), math.sin(-rad)
        total = 0.0
        for px, py in loop:
            dx, dy = px - cx, py - cy
            x = dx * cos_t - dy * sin_t
            y = dx * sin_t + dy * cos_t
            t = math.atan2(y / b, x / a)
            total += math.hypot(x - a * math.cos(t), y - b * math.sin(t))
        return total / len(loop)

    @classmethod
    def _build_rect(cls, verts, snap=True):
        cx = sum(v[0] for v in verts) / 4.0
        cy = sum(v[1] for v in verts) / 4.0
        sides = [(verts[(i + 1) % 4][0] - verts[i][0], verts[(i + 1) % 4][1] - verts[i][1]) for i in range(4)]
        lens = [math.hypot(*s) for s in sides]
        entries = []
        for i, s in enumerate(sides):
            ang = math.degrees(math.atan2(s[1], s[0]))
            if i % 2 == 1:
                ang += 90.0                    # 邻边旋转 90 度归到同一轴系
            entries.append((ang % 180.0, lens[i]))
        theta = cls._mean_axis_angle(entries)
        if snap:
            theta = cls._snap_axis(theta)
        rad = math.radians(theta)
        u = (math.cos(rad), math.sin(rad))
        v = (-u[1], u[0])
        pu = sorted((p[0] - cx) * u[0] + (p[1] - cy) * u[1] for p in verts)
        pv = sorted((p[0] - cx) * v[0] + (p[1] - cy) * v[1] for p in verts)
        # 每条边上本来就有两个顶点：取「两两平均」而不是最大最小包络，
        # 否则手绘四边形的外扩误差会被整体放大，建出的矩形永远比画的大一圈，
        # 拿去和平行四边形比残差就总是输——手绘矩形被判成平行四边形的根源。
        hw = ((pu[2] + pu[3]) - (pu[0] + pu[1])) / 4.0
        hh = ((pv[2] + pv[3]) - (pv[0] + pv[1])) / 4.0
        return [
            (cx - u[0] * hw - v[0] * hh, cy - u[1] * hw - v[1] * hh),
            (cx + u[0] * hw - v[0] * hh, cy + u[1] * hw - v[1] * hh),
            (cx + u[0] * hw + v[0] * hh, cy + u[1] * hw + v[1] * hh),
            (cx - u[0] * hw + v[0] * hh, cy - u[1] * hw + v[1] * hh),
        ]

    @classmethod
    def _build_diamond(cls, verts, snap=True):
        """标准菱形＝四边等长的平行四边形。

        先按平行四边形求两条边向量（每条都是一对对边的平均，天然带最小二乘的味道），
        再把两者拉到同一长度即可——四边等长时两条对角线自动互相垂直平分。
        早先的实现是「取两条对角线方向、强制正交、按半对角线长重建」：对角线只由
        单个顶点决定，手绘时那两个顶点的误差会被整份放大，建出来的菱形常常明显歪于
        笔迹，于是评分时输给平行四边形——手绘菱形被判成平行四边形的主因。
        """
        cx = sum(v[0] for v in verts) / 4.0
        cy = sum(v[1] for v in verts) / 4.0
        a, b, c, d = verts
        e1 = ((b[0] - a[0] + c[0] - d[0]) / 2.0, (b[1] - a[1] + c[1] - d[1]) / 2.0)
        e2 = ((c[0] - b[0] + d[0] - a[0]) / 2.0, (c[1] - b[1] + d[1] - a[1]) / 2.0)
        n1 = math.hypot(*e1)
        n2 = math.hypot(*e2)
        if n1 < 1e-6 or n2 < 1e-6:
            raise ValueError("degenerate quad")
        side = max(8.0, (n1 + n2) / 2.0)
        e1 = (e1[0] / n1 * side, e1[1] / n1 * side)
        e2 = (e2[0] / n2 * side, e2[1] / n2 * side)
        if snap:
            # 摆正：把较长的那条对角线吸附到水平/垂直（正菱形的观感）
            long_diag = (e1[0] + e2[0], e1[1] + e2[1])
            short_diag = (e2[0] - e1[0], e2[1] - e1[1])
            if math.hypot(*short_diag) > math.hypot(*long_diag):
                long_diag = short_diag
            angle = math.degrees(math.atan2(long_diag[1], long_diag[0])) % 180.0
            snapped = cls._snap_axis(angle)
            if snapped != angle:
                rad = math.radians(snapped - angle)
                cos_r, sin_r = math.cos(rad), math.sin(rad)
                e1 = (e1[0] * cos_r - e1[1] * sin_r, e1[0] * sin_r + e1[1] * cos_r)
                e2 = (e2[0] * cos_r - e2[1] * sin_r, e2[0] * sin_r + e2[1] * cos_r)
        origin = (cx - (e1[0] + e2[0]) / 2.0, cy - (e1[1] + e2[1]) / 2.0)
        return [
            origin,
            (origin[0] + e1[0], origin[1] + e1[1]),
            (origin[0] + e1[0] + e2[0], origin[1] + e1[1] + e2[1]),
            (origin[0] + e2[0], origin[1] + e2[1]),
        ]

    @staticmethod
    def _build_parallelogram(verts):
        a, b, c, d = verts
        e1 = ((b[0] - a[0] + c[0] - d[0]) / 2.0, (b[1] - a[1] + c[1] - d[1]) / 2.0)
        e2 = ((c[0] - b[0] + d[0] - a[0]) / 2.0, (c[1] - b[1] + d[1] - a[1]) / 2.0)
        cx = sum(v[0] for v in verts) / 4.0
        cy = sum(v[1] for v in verts) / 4.0
        a2 = (cx - (e1[0] + e2[0]) / 2.0, cy - (e1[1] + e2[1]) / 2.0)
        b2 = (a2[0] + e1[0], a2[1] + e1[1])
        c2 = (b2[0] + e2[0], b2[1] + e2[1])
        d2 = (a2[0] + e2[0], a2[1] + e2[1])
        return [a2, b2, c2, d2]

    @classmethod
    def _build_trapezoid(cls, verts, pair02, snap=True):
        order = verts if pair02 else verts[1:] + verts[:1]   # 让平行对总是边 0 与边 2
        s0 = (order[1][0] - order[0][0], order[1][1] - order[0][1])
        s2 = (order[3][0] - order[2][0], order[3][1] - order[2][1])
        theta = cls._mean_axis_angle([
            (math.degrees(math.atan2(s0[1], s0[0])), math.hypot(*s0)),
            (math.degrees(math.atan2(s2[1], s2[0])), math.hypot(*s2)),
        ])
        if snap:
            theta = cls._snap_axis(theta)
        rad = math.radians(theta)
        cx = sum(v[0] for v in order) / 4.0
        cy = sum(v[1] for v in order) / 4.0
        cos_t, sin_t = math.cos(-rad), math.sin(-rad)
        local = [((p[0] - cx) * cos_t - (p[1] - cy) * sin_t,
                  (p[0] - cx) * sin_t + (p[1] - cy) * cos_t) for p in order]
        y01 = (local[0][1] + local[1][1]) / 2.0
        y23 = (local[2][1] + local[3][1]) / 2.0
        local = [(local[0][0], y01), (local[1][0], y01), (local[2][0], y23), (local[3][0], y23)]
        cos_b, sin_b = math.cos(rad), math.sin(rad)
        return [(cx + x * cos_b - y * sin_b, cy + x * sin_b + y * cos_b) for x, y in local]

    # ---------- 圆 / 椭圆 ----------
    @staticmethod
    def _solve3(m, rhs):
        """3x3 高斯消元；奇异返回 None。"""
        a = [row[:] + [rhs[i]] for i, row in enumerate(m)]
        for col in range(3):
            pivot = max(range(col, 3), key=lambda r: abs(a[r][col]))
            if abs(a[pivot][col]) < 1e-12:
                return None
            a[col], a[pivot] = a[pivot], a[col]
            for r in range(3):
                if r != col:
                    factor = a[r][col] / a[col][col]
                    for cc in range(col, 4):
                        a[r][cc] -= factor * a[col][cc]
        return [a[i][3] / a[i][i] for i in range(3)]

    @classmethod
    def _fit_round(cls, loop):
        n = len(loop)
        sx = sy = sxx = sxy = syy = sxz = syz = sz = 0.0
        for x, y in loop:
            z = x * x + y * y
            sx += x; sy += y
            sxx += x * x; sxy += x * y; syy += y * y
            sxz += x * z; syz += y * z; sz += z
        sol = cls._solve3([[sxx, sxy, sx], [sxy, syy, sy], [sx, sy, float(n)]], [sxz, syz, sz])
        if sol is not None:
            cx, cy = sol[0] / 2.0, sol[1] / 2.0
            r_sq = sol[2] + cx * cx + cy * cy
            if r_sq > 1.0:
                radius = math.sqrt(r_sq)
                dists = [cls._dist(p, (cx, cy)) for p in loop]
                mean_r = sum(dists) / n
                if mean_r > 8.0:
                    std = math.sqrt(sum((d - mean_r) ** 2 for d in dists) / n)
                    xs = [p[0] for p in loop]
                    ys = [p[1] for p in loop]
                    w = max(xs) - min(xs)
                    h = max(ys) - min(ys)
                    aspect = max(w, h) / max(1e-6, min(w, h))
                    if std / mean_r <= 0.13 and aspect <= 1.42:
                        return {"type": "CIRCLE", "center": (cx, cy), "radius": mean_r}
        return cls._fit_ellipse(loop)

    @classmethod
    def _fit_ellipse(cls, loop):
        center, u1, l1, l2 = cls._pca(loop)
        if l1 < 1e-6:
            return None
        u2 = (-u1[1], u1[0])
        xi = [(p[0] - center[0]) * u1[0] + (p[1] - center[1]) * u1[1] for p in loop]
        eta = [(p[0] - center[0]) * u2[0] + (p[1] - center[1]) * u2[1] for p in loop]
        abs_xi = sorted(abs(v) for v in xi)
        abs_eta = sorted(abs(v) for v in eta)
        idx = int(len(loop) * 0.95)
        a = max(1e-6, abs_xi[min(idx, len(loop) - 1)])
        b = max(1e-6, abs_eta[min(idx, len(loop) - 1)])
        if a < 14.0 or b < 6.0 or a / b > 6.0:
            return None
        err = sum(abs((x / a) ** 2 + (y / b) ** 2 - 1.0) for x, y in zip(xi, eta)) / len(loop)
        if err > 0.24:
            return None
        if b / a >= 0.82:
            return {"type": "CIRCLE", "center": center, "radius": (a + b) / 2.0}
        rotation = math.degrees(math.atan2(u1[1], u1[0])) % 180.0
        snapped = cls._snap_axis(rotation, tol=8.0)
        if snapped == 90.0:
            a, b = b, a                        # 竖椭圆：主轴换到 ry，旋转归零
            snapped = 0.0
        return {"type": "ELLIPSE", "center": center, "rx": a, "ry": b, "rotation": snapped}

# --- 屏幕直尺校准对话框 ---
class RulerCalibrationDialog(QDialog):
    def __init__(self, screen, estimated_px_per_mm, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("calibration_title"))
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        geometry = screen.availableGeometry() if screen else QRectF(0, 0, 900, 600).toRect()
        width = max(520, min(1000, geometry.width() - 80))
        self.setFixedSize(width, 210)
        self.move(geometry.center().x() - width // 2, geometry.center().y() - 105)
        self.line_y = 62.0
        self.left_x = 55.0
        self.right_x = min(width - 55.0, self.left_x + 100.0 * estimated_px_per_mm)
        self.drag_endpoint = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 112, 18, 14)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("calibration_reference")))
        self.length_input = QDoubleSpinBox()
        self.length_input.setRange(10.0, 1000.0)
        self.length_input.setDecimals(1)
        self.length_input.setValue(100.0)
        self.length_input.setSuffix(" mm")
        row.addWidget(self.length_input)
        row.addStretch()
        layout.addLayout(row)
        hint = QLabel(tr("calibration_hint"))
        layout.addWidget(hint)
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel_btn = QPushButton(tr("cancel"))
        cancel_btn.clicked.connect(self.reject)
        apply_btn = QPushButton(tr("calibration_apply"))
        apply_btn.clicked.connect(self.accept)
        buttons.addWidget(cancel_btn)
        buttons.addWidget(apply_btn)
        layout.addLayout(buttons)

    def measured_pixels(self):
        return abs(self.right_x - self.left_x)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#00cec9"), 3))
        painter.drawLine(QPointF(self.left_x, self.line_y), QPointF(self.right_x, self.line_y))
        painter.setBrush(QColor("#ffb84d"))
        painter.setPen(QPen(QColor("#202020"), 1))
        for x in (self.left_x, self.right_x):
            painter.drawEllipse(QPointF(x, self.line_y), 9, 9)
        painter.setPen(QColor("#f0f0f0"))
        painter.drawText(QRectF(20, 10, self.width() - 40, 24), Qt.AlignmentFlag.AlignCenter, tr("calibration_guide"))
        painter.drawText(QRectF(20, 82, self.width() - 40, 20), Qt.AlignmentFlag.AlignCenter, trf("calibration_length", value=f"{self.measured_pixels():.1f}"))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            point = event.position()
            distances = (abs(point.x() - self.left_x), abs(point.x() - self.right_x))
            if abs(point.y() - self.line_y) <= 20 and min(distances) <= 20:
                self.drag_endpoint = 0 if distances[0] <= distances[1] else 1
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.drag_endpoint is not None and event.buttons() & Qt.MouseButton.LeftButton:
            x = max(25.0, min(self.width() - 25.0, event.position().x()))
            if self.drag_endpoint == 0:
                self.left_x = min(x, self.right_x - 20.0)
            else:
                self.right_x = max(x, self.left_x + 20.0)
            self.update()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self.drag_endpoint = None
        super().mouseReleaseEvent(event)


# --- 1. 全屏画布类 ---
class DrawingCanvas(QMainWindow):
    def pen_profile(self, style=None):
        style = style or getattr(self, "pen_style", "pen")
        if not hasattr(self, "pen_profiles"):
            self.pen_profiles = {}
        return self.pen_profiles.setdefault(style, {"color": "#ff4757", "width": 4, "speed_width": True})

    @property
    def pen_color(self):
        return QColor(self.pen_profile()["color"])

    @pen_color.setter
    def pen_color(self, color):
        color = QColor(color)
        self.pen_profile()["color"] = color.name(QColor.NameFormat.HexArgb) if color.alpha() != 255 else color.name()

    @property
    def pen_width(self):
        return self.pen_profile()["width"]

    @pen_width.setter
    def pen_width(self, width):
        self.pen_profile()["width"] = width

    @property
    def speed_width_enabled(self):
        return self.pen_profile()["speed_width"]

    @speed_width_enabled.setter
    def speed_width_enabled(self, enabled):
        self.pen_profile()["speed_width"] = bool(enabled)

    MAGNIFIER_ZOOM_STEP = 0.5   # 放大倍率步长：每档 50%
    MAGNIFIER_ZOOM_MIN = 1.5
    MAGNIFIER_ZOOM_MAX = 5.0

    # 平面图形：点选确认，值为所需顶点数；立体图形仍用拖拽
    POINT_SHAPES = {
        "LINE": 2, "DASHED_LINE": 2, "RECT": 2, "CIRCLE": 2, "ELLIPSE": 2,
        "TRIANGLE": 3, "PARALLELOGRAM": 3, "TRAPEZOID": 4,
        "DIAMOND": 3, "ANGLE": 3,
    }
    # 「⋯」更多操作只对平面图形开放
    FLAT_TYPES = {"LINE", "DASHED_LINE", "TRIANGLE", "RECT", "PARALLELOGRAM",
                  "TRAPEZOID", "DIAMOND", "CIRCLE", "ELLIPSE", "ANGLE"}
    LINE_SNAP_RADIUS = 18.0   # 直线端点吸附半径（像素，按触控落点精度放宽）

    def __init__(self, panel_ref=None, *, runtime=None):
        panel_runtime = getattr(panel_ref, "runtime_context", None)
        context = application_runtime(runtime if runtime is not None else
                                      panel_runtime if isinstance(panel_runtime, RuntimeContext) else None)
        super().__init__()
        self.panel = panel_ref
        self.runtime_context = context
        # WindowDoesNotAcceptFocus(=WS_EX_NOACTIVATE)：点击画布绘图不触发窗口激活，
        # 画布就永远不会因为被点击而抬升到面板之上——面板被压住的根源之一
        # 注意：画布不需要WindowStaysOnTopHint，LOGO和工具栏才需要置顶
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self._teaching_stroke_operation = None
        self._teaching_recognition_operation = None
        self._teaching_recognition_shape_id = None
        self._teaching_recognized_ink = None
        self._teaching_stroke_tool = None
        self._teaching_edit = None
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowIcon(QIcon())
        self.is_drawing_mode = True
        self._mouse_passthrough = False
        self._page_return_pending = False
        self.draw_state = "PEN"
        self.eraser_type = "CIRCLE"
        self.all_segments = []
        self._stroke_geometry_cache = StrokeGeometryCache()
        self.text_items = []
        self.shape_items = []
        self.image_items = []     # 导入的图片/PDF 页：以 PNG→base64 内嵌进项目文件
        self.whiteboard_mode = False
        self._image_annotation_mode = False
        self._image_touch_navigation = False
        self._image_first_contact = None
        self.board_view = BoardView()
        self._board_gesture = BoardGesture()
        self._pan_point = None
        self._pan_frame = None
        self._prepare_pan_frame = False
        self._teaching_roam_action = None
        self._teaching_roam_anchor = None
        self.board_style = "WHITE"
        self.background_template = "none"
        self.background_options = {}
        self._page_id = str(uuid.uuid4())
        self._page_name = trf("page_label", index=1)
        self._page_revision = 0
        self._revision_counter = 0
        self._serialized_page_cache = {}
        self.content_revision = 0     # O(1) 内容版本号：让实时缩略图看见原地移动/改色/撤销
        self.pages = []
        self.current_page = 0
        self._ink_page_pending = False
        self.undo_stack = []
        self.redo_stack = []
        self.undo_limit = 100  # 智能识别的一笔占两步（先回笔迹再回落笔前），额度放宽到100步，
                               # 约对应50次用户操作，在内存占用和实用性之间取得更好平衡
        self.pending_undo = None
        self.last_undo_key = None
        self.shape_type = "LINE"
        self.shape_start = None
        self.preview_shape = None
        self.pending_points = []   # 点选式图形已确认的顶点
        self.selected_ids = set()
        self.selection_rect = None
        self.selection_start = None
        self.drag_start = None
        self.drag_action = None
        self.drag_moved = False
        self.transform_center = None
        self.transform_start_distance = None
        self.transform_start_angle = None
        self.move_originals = None
        self.text_font_size = 24
        # 文本框拖拽定框（TEXT 工具）；editing_text_id 指向正在编辑的那一框
        self.text_drag_start = None
        self.text_drag_rect = None
        self.editing_text_id = None
        self.editing_slot = None        # 结构化公式里当前插入点所在的槽路径
        # 插入点。纯文本是 text 里的字符下标；公式是 editing_slot 指向的槽内偏移
        # （见 formula.slot_length 的定义）。5.3.x 没有这个概念，所有输入都追加到
        # 末尾、退格永远删最后一个——点到中间也改不了那里。
        self.caret_offset = 0
        self.caret_visible = True       # 闪烁相位
        self._caret_timer = None
        # 上一次真正画出来的光标矩形（画布坐标），擦除时连它一起失效。见
        # invalidate_caret：只报新位置的话，旧位置那条竖线会留在屏幕上。
        self._caret_painted = None
        self.last_point = None
        self.current_stroke_id = None
        self.current_stroke_widths = []
        self.current_stroke_segments = []
        self.current_stroke_points = []
        # 批注笔常驻智能识别：随手画自动转标准图形，可在批注设置里关闭
        self.smart_shapes_enabled = True
        # 多指同时书写：触控大屏上两名学生可以各写一笔。关掉则退回单指（主接触点）
        self.smart_multitouch_enabled = True
        self.palm_eraser = PalmCanvasController(self)
        # 速度→宽度：快写变细，模拟真笔。关掉则恢复 5.2.0 的恒定宽度
        self.speed_width_enabled = True
        self._speed_mm_s = None
        self._speed_at = None
        self._speed_anchor = None
        self._last_seg_width = None
        self._live_ink = None
        self._ink_timestamp = None
        self._native_pen_devices = set()
        self._tablet_forwarding = False
        self._stroke_style = "pen"
        self._stroke_length = 0.0
        self._stroke_hue = 0.0
        self._stroke_options = {}
        # 屏幕像素/毫米缓存。取值开销不小，且【不能放在落笔路径上】——原因见
        # refresh_speed_scale()。仅在校准变更和配置读回时刷新。
        self._speed_px_per_mm = pixels_per_mm_from_dpi(96.0)
        # 智能识别的触发方式：笔按着不动停在图形末端 SMART_HOLD_MS 毫秒才定形（抬笔不触发）
        self.pending_smart = None
        self._smart_recognize_timer = None   # 停笔计时器（周期触发，兼作进度环节拍）
        self._hold_anchor = None             # 停笔判定锚点：最近一次「真的移动」到的位置
        self._hold_since = 0.0
        self._hold_active = False            # 笔是否按下且处于停笔判定中
        self._hold_progress = 0.0            # 0~1，笔尖进度环
        self._hold_can_form = None           # 本次停笔是否可能成形（None=未判）
        self._stroke_uses_delta = False      # 当前这一笔是否按笔入栈
        # --- 多指书写：每根手指一份笔画上下文 ---
        # 鼠标/主指沿用上面那些字段本身（单指路径与 v5.1 逐字节一致）；
        # 第二根及以后的手指各占 _pointer_slots 里的一格，处理某指时用
        # _pointer_scope() 把该格换进这些字段，处理完换回去。这样所有既有的
        # 落墨/停笔/识别代码不用改就能作用在「当前这根手指」上。
        self._pointer_slots = {}             # contact id -> 该指的 per-pointer 字段
        self._pointer_timers = {}            # contact id -> 该指独立的停笔计时器
        self._active_pointer = None          # 正在处理的 contact id；None 表示鼠标/主指
        self._touch_owns_input = False       # 多指已接管：忽略 Windows 补发的合成鼠标事件
        self._touch_sequence_since = None    # 本次触控序列开始的时刻（判断鼠标笔属于谁）
        self._mouse_stroke_since = None      # 鼠标路径当前这一笔的起笔时刻
        self._mouse_stroke_device_type = None
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, True)
        # 虚线连击链（连续共线短直线合并为虚线）
        self.dash_chain = None
        self.pen_color = QColor("#ff4757")
        self.pen_width = 4
        # 批注笔形（见 PEN_STYLES）与书法笔的笔尖角度（度，0=水平）
        self.pen_style = "pen"
        self.pen_options = {style: normalize_pen_options(style) for style in PEN_STYLE_OPTIONS}
        self.calligraphy_angle = 45
        self.current_pressure = 1.0
        # 荧光笔：颜色/透明度/粗细独立于批注笔，笔迹长期保留不淡出
        self.marker_color = QColor("#fff200")
        self.marker_alpha = 89          # 约 35%
        self.marker_width = 24
        # 激光笔：只指示不落墨，不触发智能图形
        self.laser_color = QColor("#ff0000")
        self.laser_width = 14
        self.laser_trail = []           # [(QPointF, birth_time), ...]
        self.laser_trail_ms = 450
        self._teaching_laser_trace_operation = None
        self._teaching_laser_moved = False
        self._teaching_laser_start = None
        # 辅助作图工具（不进撤销栈，可自由移动/缩放/旋转）
        self.aids = []                  # list of dicts
        self.ruler_calibrations = {}    # screen_key -> calibration record
        self.ruler_calibration = None   # 当前屏幕兼容别名
        self.active_aid_id = None
        self.aid_drag = None            # {"id", "mode": move|rotate|scale, "start", ...}
        self.aid_hover_pos = QPointF(-100, -100)
        self.aid_shift_pressed = False
        # 放大镜：进入时冻结一帧屏幕，镜头跟随鼠标
        self.magnifier_zoom = 2.0
        self.magnifier_size = 260
        self.magnifier_pixmap = None
        # 演示聚光灯：暗化全屏，仅在跟随鼠标的圆形亮区透出，滚轮调亮区大小，右键退出
        self.spotlight_radius = 220
        self._spotlight_overlay = None     # 懒加载的暗色叠加 pixmap（带亮区挖洞）
        self.eraser_size = 40
        self.mouse_pos = QPoint(-100, -100)
        self.last_erase_point = None
        self.setMouseTracking(True)
        # 不用 showFullScreen()：它在 show 后还会 activateWindow()，而画布是
        # WindowDoesNotAcceptFocus，Qt 会打一条 requestActivate() 警告；效果上也不需要激活。
        self.setWindowState(self.windowState() | Qt.WindowState.WindowFullScreen)
        if self.runtime_context.ui_active:
            self.show()

    @staticmethod
    def point_to_segment_distance_sq(pos, line):
        px, py = pos.x(), pos.y()
        ax, ay = line.x1(), line.y1()
        dx, dy = line.x2() - ax, line.y2() - ay
        length_sq = dx * dx + dy * dy
        if length_sq == 0:
            return (px - ax) ** 2 + (py - ay) ** 2
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_sq))
        nearest_x = ax + t * dx
        nearest_y = ay + t * dy
        return (px - nearest_x) ** 2 + (py - nearest_y) ** 2

    @staticmethod
    def segment_center(line):
        return QPointF((line.p1().x() + line.p2().x()) / 2, (line.p1().y() + line.p2().y()) / 2)

    def object_bounds(self, object_id):
        for item in self.text_items:
            if item["id"] == object_id:
                return self.text_bounds(item)
        for item in self.shape_items:
            if item["id"] == object_id:
                return self.shape_bounds(item)
        for item in self.image_items:
            if item["id"] == object_id:
                return self.image_bounds(item)
        cache = self._stroke_geometry_cache
        cache.sync(self.all_segments, GROUPED_STYLES, self.segment_ink_radius)
        return cache.bounds_for(object_id)

    def _uncached_stroke_bounds(self, object_id):
        points = []
        for seg in self.all_segments:
            if seg["id"] == object_id:
                line = seg["line"]
                margin = self.segment_ink_radius(seg) if seg.get("style") else 0.0
                for point in (line.p1(), line.p2()):
                    points.extend([QPointF(point.x() - margin, point.y() - margin),
                                   QPointF(point.x() + margin, point.y() + margin)])
        for item in self.text_items:
            if item["id"] == object_id:
                return self.text_bounds(item)
        for item in self.shape_items:
            if item["id"] == object_id:
                return self.shape_bounds(item)
        for item in self.image_items:
            if item["id"] == object_id:
                return self.image_bounds(item)
        if not points:
            return QRectF()
        min_x = min(p.x() for p in points)
        min_y = min(p.y() for p in points)
        max_x = max(p.x() for p in points)
        max_y = max(p.y() for p in points)
        return QRectF(QPointF(min_x, min_y), QPointF(max_x, max_y)).adjusted(-8, -8, 8, 8)

    def text_bounds(self, item):
        """文本框的屏幕包围盒。

        橡皮命中判定、选择框、四种导出全部依赖它，所以它必须与 draw_text_item 用
        同一个矩形来源（text_local_rect），否则会出现「看得见但擦不掉」这类错位。
        """
        transform = QTransform()
        transform.translate(item["pos"].x(), item["pos"].y())
        transform.rotate(item.get("rotation", 0.0))
        transform.scale(item.get("scale", 1.0), item.get("scale", 1.0))
        return transform.mapRect(self.text_local_rect(item))

    def shape_bounds(self, item):
        kind = item.get("kind", "rect")
        if kind == "angle":
            pts = [item["vertex"], item["p1"], item["p2"]]
            xs = [p.x() for p in pts]
            ys = [p.y() for p in pts]
            margin = max(4, item["width"]) + 20   # 留出角度数字的位置
            return QRectF(QPointF(min(xs), min(ys)), QPointF(max(xs), max(ys))).adjusted(-margin, -margin, margin, margin)
        if kind == "poly":
            points = item.get("points") or []
            if not points:
                return QRectF()          # 空多边形（外部文件可能带）不参与包围盒计算
            xs = [p.x() for p in points]
            ys = [p.y() for p in points]
            margin = max(4, item["width"])
            return QRectF(QPointF(min(xs), min(ys)), QPointF(max(xs), max(ys))).adjusted(-margin, -margin, margin, margin)
        if kind == "circle":
            r = item["radius"] + max(4, item["width"])
            c = item["center"]
            return QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
        if kind == "ellipse":
            rx, ry = item["rx"], item["ry"]
            rect = QRectF(-rx, -ry, 2 * rx, 2 * ry)
            transform = QTransform()
            transform.translate(item["center"].x(), item["center"].y())
            transform.rotate(item["rotation"])
            margin = max(4, item["width"])
            return transform.mapRect(rect).adjusted(-margin, -margin, margin, margin)
        transform = QTransform()
        center = item["rect"].center()
        transform.translate(center.x(), center.y())
        transform.rotate(item["rotation"])
        transform.translate(-center.x(), -center.y())
        rect = item["rect"].normalized()
        if item.get("type") in ("CUBE", "CUBOID"):
            front, back = self.box_faces(item["type"], rect)
            margin = max(4, item["width"])
            return transform.mapRect(front.united(back)).adjusted(-margin, -margin, margin, margin)
        return transform.mapRect(rect)

    @staticmethod
    def box_faces(shape, rect):
        if shape == "CUBE":
            offset = min(rect.width(), rect.height()) * 0.18
            return QRectF(rect), rect.translated(offset, -offset)
        offset = min(rect.width(), rect.height()) * 0.2
        return (QRectF(rect.left(), rect.top() + offset, rect.width() - offset, rect.height() - offset),
                QRectF(rect.left() + offset, rect.top(), rect.width() - offset, rect.height() - offset))

    @staticmethod
    def shape_pen(item):
        return QPen(item["color"], max(1, item["width"]),
                    Qt.PenStyle.DashLine if item["type"] == "DASHED_LINE" else Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)

    @staticmethod
    def angle_span(item):
        """角的有向张角（度，Qt 视觉逆时针为正，范围 (-180, 180]）。"""
        v, p1, p2 = item["vertex"], item["p1"], item["p2"]
        a1 = math.degrees(math.atan2(-(p1.y() - v.y()), p1.x() - v.x()))
        a2 = math.degrees(math.atan2(-(p2.y() - v.y()), p2.x() - v.x()))
        span = (a2 - a1) % 360.0
        if span > 180.0:
            span -= 360.0
        return a1, span

    def draw_shape_item(self, painter, item):
        kind = item.get("kind", "rect")
        if kind == "angle":
            v, p1, p2 = item["vertex"], item["p1"], item["p2"]
            painter.setPen(self.shape_pen(item))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawLine(v, p1)
            painter.drawLine(v, p2)
            len1 = math.hypot(p1.x() - v.x(), p1.y() - v.y())
            len2 = math.hypot(p2.x() - v.x(), p2.y() - v.y())
            radius = max(14.0, min(40.0, 0.35 * min(len1, len2)))
            a1, span = self.angle_span(item)
            arc_rect = QRectF(v.x() - radius, v.y() - radius, radius * 2, radius * 2)
            painter.drawArc(arc_rect, int(a1 * 16), int(span * 16))
            mid = math.radians(a1 + span / 2.0)
            text_pos = QPointF(v.x() + (radius + 15) * math.cos(mid), v.y() - (radius + 15) * math.sin(mid))
            painter.setFont(QFont("Microsoft YaHei", 10, QFont.Weight.Bold))
            painter.drawText(QRectF(text_pos.x() - 22, text_pos.y() - 10, 44, 20),
                             Qt.AlignmentFlag.AlignCenter, f"{abs(round(span))}°")
            return
        if kind == "poly":
            painter.setPen(self.shape_pen(item))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            polygon = QPolygonF(item["points"])
            if item.get("closed"):
                painter.drawPolygon(polygon)
            else:
                painter.drawPolyline(polygon)
            return
        if kind == "circle":
            painter.setPen(self.shape_pen(item))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            c = item["center"]
            painter.drawEllipse(c, item["radius"], item["radius"])
            painter.drawLine(QPointF(c.x() - 4, c.y()), QPointF(c.x() + 4, c.y()))
            painter.drawLine(QPointF(c.x(), c.y() - 4), QPointF(c.x(), c.y() + 4))
            return
        if kind == "ellipse":
            painter.save()
            painter.translate(item["center"])
            painter.rotate(item["rotation"])
            painter.setPen(self.shape_pen(item))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(0, 0), item["rx"], item["ry"])
            painter.restore()
            return
        rect = QRectF(item["rect"]).normalized()
        center = rect.center()
        painter.save()
        painter.translate(center)
        painter.rotate(item["rotation"])
        painter.translate(-center)
        painter.setPen(self.shape_pen(item))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        shape = item["type"]
        if shape in ("CUBE", "CUBOID"):
            front, back = self.box_faces(shape, rect)
            points = [point for face in (front, back) for point in
                      (face.topLeft(), face.topRight(), face.bottomRight(), face.bottomLeft())]
            solid_pen = self.shape_pen(item)
            hidden_pen = QPen(solid_pen)
            hidden_pen.setStyle(Qt.PenStyle.DashLine)
            hidden_edges = {(6, 7), (7, 4), (3, 7)}
            edges = ((0, 1), (1, 2), (2, 3), (3, 0),
                     (4, 5), (5, 6), (6, 7), (7, 4),
                     (0, 4), (1, 5), (2, 6), (3, 7))
            for edge in edges:
                painter.setPen(hidden_pen if edge in hidden_edges else solid_pen)
                painter.drawLine(points[edge[0]], points[edge[1]])
        elif shape == "CYLINDER":
            h = rect.height() * 0.2
            painter.drawEllipse(QRectF(rect.left(), rect.top(), rect.width(), h))
            painter.drawLine(QPointF(rect.left(), rect.top() + h / 2), QPointF(rect.left(), rect.bottom() - h / 2))
            painter.drawLine(QPointF(rect.right(), rect.top() + h / 2), QPointF(rect.right(), rect.bottom() - h / 2))
        elif shape == "CONE":
            h = rect.height() * 0.22
            apex = QPointF(rect.center().x(), rect.top())
            left = QPointF(rect.left(), rect.bottom() - h / 2)
            right = QPointF(rect.right(), rect.bottom() - h / 2)
            painter.drawLine(apex, left)
            painter.drawLine(apex, right)
        if shape in ("CYLINDER", "CONE"):
            base = QRectF(rect.left(), rect.bottom() - h, rect.width(), h)
            hidden_pen = QPen(painter.pen())
            hidden_pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(hidden_pen)
            painter.drawArc(base, 0, 180 * 16)
            painter.setPen(self.shape_pen(item))
            painter.drawArc(base, 180 * 16, 180 * 16)
        painter.restore()

    @property
    def preserve_original_images(self):
        return self.image_annotation_mode or getattr(self.panel, "preserve_original_images", True)

    def editable_image_items(self):
        return () if self.preserve_original_images else self.image_items

    def _exclude_preserved_images_from_selection(self):
        if self.preserve_original_images:
            self.selected_ids.difference_update(item["id"] for item in self.image_items)

    def selection_bounds(self):
        self._exclude_preserved_images_from_selection()
        bounds = [self.object_bounds(object_id) for object_id in self.selected_ids]
        bounds = [rect for rect in bounds if not rect.isNull()]
        if not bounds:
            return QRectF()
        result = QRectF(bounds[0])
        for rect in bounds[1:]:
            result = result.united(rect)
        return result

    # 触控大屏上 10px 的手柄用手指基本抓不住，放大到 18px 并加一圈额外容差
    HANDLE_SIZE = 18

    def selection_handles(self):
        rect = self.selection_bounds()
        if rect.isNull():
            return {}
        size = self.HANDLE_SIZE
        half = size / 2
        return {
            "scale": QRectF(rect.right() - half, rect.bottom() - half, size, size),
            "rotate": QRectF(rect.center().x() - half, rect.top() - 38 - half, size, size),
        }

    def hit_selection_handle(self, pos):
        point = QPointF(pos)
        slop = TOUCH_HIT_SLOP
        for name, rect in self.selection_handles().items():
            if rect.adjusted(-slop, -slop, slop, slop).contains(point):
                return name
        return None

    @staticmethod
    def point_angle(center, point):
        return math.degrees(math.atan2(point.y() - center.y(), point.x() - center.x()))

    @staticmethod
    def point_distance(center, point):
        return math.hypot(point.x() - center.x(), point.y() - center.y())

    @staticmethod
    def event_pressure(event):
        if hasattr(event, "_ink_pressure"):
            return max(.05, min(1.0, float(event._ink_pressure)))
        try:
            points = event.points()
            if points:
                return max(0.05, float(points[0].pressure()))
        except Exception:
            pass
        return 1.0

    def clone_segments(self):
        return [clone_segment(seg) for seg in self.all_segments]

    @staticmethod
    def clone_text_item(item):
        """复制一个文本对象。

        只有这一处知道文本的字段表。clone_text_items 和 load_page 原先各自逐字段
        构造 dict，新增字段时必须两边都记得改——漏一处就会「保存后再打开，框大小
        和公式全没了」，而且不报错。

        公式树必须深拷贝：撤销快照与实时对象共享同一棵树的话，编辑公式会就地改掉
        历史快照，撤销回去看到的还是改后的内容。
        """
        clone = {
            "id": item["id"],
            "text": item.get("text", ""),
            "pos": QPointF(item["pos"]),
            "color": QColor(item["color"]),
            "width": item.get("width", 1),
            "size": item.get("size", 24),
            "scale": item.get("scale", 1.0),
            "rotation": item.get("rotation", 0.0),
        }
        if item.get("bold"):
            clone["bold"] = True
        box = item.get("box")
        if box:
            clone["box"] = [float(box[0]), float(box[1])]
        floor = item.get("box_min_h")
        if floor:
            clone["box_min_h"] = float(floor)
        tree = item.get("formula")
        if tree:
            clone["formula"] = copy.deepcopy(tree)
        return clone

    def clone_text_items(self):
        return [
            self.clone_text_item(item)
            for item in self.text_items
        ]

    @staticmethod
    def clone_shape(item):
        clone = {
            "id": item["id"],
            "type": item["type"],
            "kind": item.get("kind", "rect"),
            "color": QColor(item["color"]),
            "width": item["width"],
        }
        kind = clone["kind"]
        if kind == "poly":
            clone["points"] = [QPointF(p) for p in item["points"]]
            clone["closed"] = item.get("closed", True)
        elif kind == "angle":
            clone["vertex"] = QPointF(item["vertex"])
            clone["p1"] = QPointF(item["p1"])
            clone["p2"] = QPointF(item["p2"])
        elif kind == "circle":
            clone["center"] = QPointF(item["center"])
            clone["radius"] = item["radius"]
        elif kind == "ellipse":
            clone["center"] = QPointF(item["center"])
            clone["rx"] = item["rx"]
            clone["ry"] = item["ry"]
            clone["rotation"] = item["rotation"]
        else:
            clone["rect"] = QRectF(item["rect"])
            clone["rotation"] = item["rotation"]
        return clone

    def clone_shape_items(self):
        return [self.clone_shape(item) for item in self.shape_items]

    def clone_image(self, item):
        return {
            "id": item["id"],
            "pos": QPointF(item["pos"]),
            "size": QSizeF(item["size"]),
            "rotation": item["rotation"],
            "pixmap": item["pixmap"],   # QPixmap 隐式共享：快照/克隆共享引用，安全
        }

    def clone_image_items(self):
        return [self.clone_image(item) for item in self.image_items]

    def image_bounds(self, item):
        """图片的包围盒（pos 为中心，含旋转）。"""
        width, height = item["size"].width(), item["size"].height()
        rect = QRectF(-width / 2.0, -height / 2.0, width, height)
        transform = QTransform()
        transform.translate(item["pos"].x(), item["pos"].y())
        transform.rotate(item["rotation"])
        return transform.mapRect(rect)

    @property
    def image_annotation_mode(self):
        return not self.whiteboard_mode and self._image_annotation_mode

    @property
    def board_view_active(self):
        if self.image_annotation_mode:
            return True
        ppt = getattr(self, "_ppt_annotation", None)
        if ppt is not None and ppt.owns_live_page:
            return True
        return (getattr(self, "whiteboard_mode", False) and
                (self.panel is None or self.panel.infinite_whiteboard))

    @property
    def is_roaming(self):
        ppt = getattr(self, "_ppt_annotation", None)
        if ppt is not None and ppt.owns_live_page:
            return False
        if self.image_annotation_mode:
            # Image transforms do not turn normal mouse mode into board roaming.
            return self.is_drawing_mode and (self._image_touch_navigation
                or self.panel.image_annotation.live)
        return self.board_view_active and not self.is_drawing_mode

    def to_document(self, point):
        return self.board_view.to_document(point) if self.board_view_active else QPointF(point)

    def to_view(self, point):
        return self.board_view.to_view(point) if self.board_view_active else QPointF(point)

    def update(self, *args):
        # Drawing paths report dirty rectangles in document coordinates.
        if len(args) == 1 and isinstance(args[0], (QRect, QRectF)) and self.board_view_active:
            rect = self.board_view.transform().mapRect(QRectF(args[0])).adjusted(-2, -2, 2, 2)
            return super().update(rect.toAlignedRect())
        return super().update(*args)

    def view_changed(self):
        self._finish_erase()
        ppt = getattr(self, "_ppt_annotation", None)
        if ppt is not None and ppt.owns_live_page:
            ppt.canvas_changed()
        elif self.panel:
            self.panel.project_dirty = True
        self.update()

    def _end_pan_preview(self):
        if self._pan_frame is not None:
            self._pan_frame = None
            self.update()  # Settle fractional offsets with the original vector paths.

    def _cancel_teaching_roam(self):
        token = getattr(self, "_teaching_roam_action", None)
        self._teaching_roam_action = None
        self._teaching_roam_anchor = None
        cancel_roam_action(token)

    def _teaching_mode_details(self):
        return {"drawing_mode": self.is_drawing_mode,
                "whiteboard_mode": bool(self.whiteboard_mode),
                "board_view_active": bool(self.board_view_active),
                "roaming": bool(self.is_roaming),
                "mouse_passthrough": bool(self._mouse_passthrough)}

    def reset_board_view(self):
        if self.board_view_active:
            token = begin_roam_action(self, "home", "button")
            try:
                self.board_view = BoardView()
                self.view_changed()
                finish_roam_action(self, token)
            finally:
                cancel_roam_action(token)

    def fit_board_view(self):
        if self.board_view_active:
            token = begin_roam_action(self, "fit", "button")
            try:
                self.board_view.fit(self.page_content_bounds(self.live_page()), QRectF(self.rect()))
                self.view_changed()
                finish_roam_action(self, token)
            finally:
                cancel_roam_action(token)

    def capture_page(self):
        return {
            "page_id": self._page_id,
            "name": self._page_name,
            "_revision": self._page_revision,
            "view": self.board_view.to_data(),
            **({'image_annotation': True} if self.image_annotation_mode else {}),
            "background_template": self.background_template,
            "background_options": dict(self.background_options),
            "segments": self.clone_segments(),
            "texts": self.clone_text_items(),
            "shapes": self.clone_shape_items(),
            "images": self.clone_image_items(),
        }

    def live_page(self):
        """当前页的实时内容，直接引用而不克隆——只读场景（实时缩略图）专用。

        capture_page() 会把每条线段/图形/文本深拷贝一份，用来做撤销快照没问题，
        但缩略图每 150ms 就要一次，深拷贝整页会在书写时抢走绘制线程的时间。
        """
        return {"page_id": self._page_id, "name": self._page_name,
                "background_template": self.background_template,
                "background_options": dict(self.background_options),
                "view": self.board_view.to_data(),
                **({'image_annotation': True} if self.image_annotation_mode else {}),
                "_revision": self._page_revision, "segments": self.all_segments,
                "shapes": self.shape_items, "texts": self.text_items, "images": self.image_items}

    def mark_content_changed(self, repaint=True, strokes_changed=True):
        """Invalidate revision caches after mutation, never just navigation."""
        if strokes_changed:
            self._stroke_geometry_cache.invalidate()
        self._pan_frame = None
        self._revision_counter += 1
        self._page_revision = self._revision_counter
        self.content_revision += 1
        ppt = getattr(self, "_ppt_annotation", None)
        if ppt is not None and ppt.owns_live_page:
            ppt.canvas_changed()
        elif self.panel:
            self.panel.project_dirty = True
        if self.panel:
            handwriting = getattr(self.panel, "handwriting_ocr", None)
            if handwriting is not None:
                handwriting.canvas_changed()
        if repaint:
            self.update()

    @staticmethod
    def page_cache_key(page):
        """Revision identity, with O(1) guards for live append/remove operations."""
        segments = page.get("segments", [])
        last = segments[-1]["line"] if segments else None
        return (page.get("page_id", id(page)), page.get("_revision", 0),
                page.get("name", ""), page.get('image_annotation', False), tuple(page.get("view", {}).get(k, v)
                    for k, v in (("x", 0.0), ("y", 0.0), ("zoom", 1.0))), len(segments), len(page.get("texts", [])),
                len(page.get("shapes", [])), len(page.get("images", [])),
                (last.x2(), last.y2()) if last is not None else None)

    def ensure_page_names(self):
        """Materialize legacy default names before any page changes position."""
        used = {page.get("name") for page in self.pages if page.get("name")}
        if self._page_name:
            used.add(self._page_name)
        for index, page in enumerate(self.pages):
            if not page.get("name"):
                if page.get("page_id") == self._page_id and self._page_name:
                    page["name"] = self._page_name
                else:
                    number = index + 1
                    name = trf("page_label", index=number)
                    while name in used:
                        number += 1
                        name = trf("page_label", index=number)
                    page["name"] = name
                used.add(page["name"])
            if page.get("page_id") == self._page_id and not self._page_name:
                self._page_name = page["name"]

    def document_signature(self):
        """No clones/JSON/painting: page navigation alone is not an edit."""
        media = getattr(self.panel, 'image_annotation', None)
        ppt = getattr(self, '_ppt_annotation', None)
        if media is not None and media.page is not None:
            borrowed = getattr(ppt, '_normal', None)
            board = tuple(self.page_cache_key(self.live_page() if self.whiteboard_mode and i == self.current_page
                          else page) for i, page in enumerate(self.pages))
            normal = (borrowed['page'] if borrowed and borrowed['page'].get('image_annotation') is True else
                      self.live_page() if media.owns_live_page and not media.live else media.page)
            return (ppt.normal_board_style if borrowed else self.board_style, board, self.page_cache_key(normal))
        ppt = getattr(self, "_ppt_annotation", None)
        if ppt is not None and ppt.owns_live_page:
            return (ppt.normal_board_style, tuple(self.page_cache_key(page) for page in self.pages))
        self.ensure_page_names()
        live = self.live_page()
        pages = self.pages or [live]
        for page in pages:
            if "page_id" not in page:
                page["page_id"] = str(uuid.uuid4())
        return (self.board_style, tuple(self.page_cache_key(
            live if i == self.current_page else page) for i, page in enumerate(pages)))

    def document_pages(self):
        # A hidden whiteboard is still the same complete document. Desktop ink
        # edits its active page, matching enter/exit-whiteboard behavior.
        media = getattr(self.panel, 'image_annotation', None)
        if media is not None and media.page is not None:
            return media.document_pages()
        self.save_current_page()
        return list(self.pages)

    def snapshot_document_pages(self):
        """Build detached page data without cloning the live page's Qt objects.

        Callers must treat the returned live-page lists/items as read-only and
        consume them synchronously. Media/PPT controllers retain their own page
        ownership rules and use the established document_pages() path.
        """
        media = getattr(self.panel, "image_annotation", None)
        ppt = getattr(self, "_ppt_annotation", None)
        if ((media is not None and media.page is not None)
                or (ppt is not None and ppt.owns_live_page)):
            return self.document_pages()
        self._finish_erase(preserve_fingers=True)
        self.ensure_page_names()
        pages = list(self.pages)
        live = self.live_page()
        if pages:
            if 0 <= self.current_page < len(pages):
                pages[self.current_page] = live
        else:
            pages = [live]
        return pages

    def document_page_count(self):
        media = getattr(self.panel, 'image_annotation', None)
        return len(self.pages) + int(media is not None and media.page is not None)

    def document_current_page(self):
        media = getattr(self.panel, 'image_annotation', None)
        if media is not None and media.page is not None:
            return media.document_current_page()
        return self.current_page

    def restore_document_pages(self, pages, current, whiteboard):
        controls = getattr(self.panel, 'media_window', None)
        if controls is not None:
            controls.stop_live()
        if any(p.get('image_annotation') is True for p in pages):
            self.panel._ensure_image_annotation().restore(pages, current)
        else:
            if self.panel.image_annotation is not None:
                self.panel.image_annotation.stop_live()
            self.panel.image_annotation = None
            self.whiteboard_mode = whiteboard
            self.pages = pages
            self.current_page = current
            self.load_page(pages[current])
            self.reset_history()

    def serialized_document_pages(self):
        """Detach directly into pure data; don't clone a Qt page just to encode it."""
        pages = self.snapshot_document_pages()
        cached = {}
        result = []
        for page in pages:
            key = self.page_cache_key(page)
            data = self._serialized_page_cache.get(key)
            if data is None:
                data = serialize_page(page)
            cached[key] = data
            result.append(data)
        self._serialized_page_cache = cached
        return result

    def content_signature(self):
        """极轻量内容指纹：判断缩略图要不要重画，避免空转重绘。"""
        last = self.all_segments[-1]["line"] if self.all_segments else None
        return (len(self.all_segments), len(self.shape_items), len(self.text_items), len(self.image_items),
                self.current_page, len(self.pages), self.board_style, self.content_revision,
                (last.x2(), last.y2()) if last is not None else None)

    def load_page(self, page):
        self._finish_erase()
        self._cancel_smart_recognition(drop_pending=True)
        for key in list(self._pointer_slots):
            with self._pointer_scope(key):
                self._discard_teaching_operation(self._teaching_stroke_operation)
                self._discard_teaching_recognition(self._take_teaching_recognition())
            self._drop_pointer(key)
        self._discard_teaching_operation(self._teaching_stroke_operation)
        self._teaching_stroke_operation = None
        self._discard_teaching_recognition(self._take_teaching_recognition())
        self.current_stroke_id = self.last_point = self._live_ink = None
        self.current_stroke_segments = []
        self.current_stroke_points = []
        self.current_stroke_widths = []
        self._stroke_uses_delta = False
        self._ink_timestamp = None
        self._cancel_teaching_roam()
        self._discard_teaching_edit()
        self._ink_page_pending = False
        # 整页替换会让「正在编辑的那一框」失去意义（它可能属于上一页）。放在这里而不是
        # 各个调用点：new_page / switch_page / apply_snapshot / 打开项目全都经过 load_page，
        # 逐个去改必然漏掉一个，漏掉的那条路径就会留下一个指向已消失对象的编辑虚线框。
        if getattr(self, "editing_text_id", None) is not None:
            self.editing_text_id = None
            self.editing_slot = None
            self.caret_offset = 0
            self.stop_caret_blink()
            self.text_drag_start = None
            self.text_drag_rect = None
            if self.panel:
                self.panel.close_text_input()
        self.board_view = BoardView.from_data(page.get("view"))
        self._image_annotation_mode = page.get('image_annotation') is True
        self._image_touch_navigation = False
        self._image_first_contact = None
        self.background_template = normalize_background(page.get("background_template"))
        self.background_options = normalize_background_options(page.get("background_options"), self.background_template)
        self._board_gesture.clear()
        self._pan_point = None
        self._pan_frame = None
        self._page_id = page.setdefault("page_id", str(uuid.uuid4()))
        self._page_name = page.get("name", "")
        self.ensure_page_names()
        self._page_revision = page.get("_revision", 0)
        self._revision_counter = max(self._revision_counter, self._page_revision)
        self.all_segments = [clone_segment(seg) for seg in page.get("segments", [])]
        self.text_items = [
            self.clone_text_item(item)
            for item in page.get("texts", [])
        ]
        self.shape_items = [self.clone_shape(item) for item in page.get("shapes", [])]
        self.image_items = [self.clone_image(item) for item in page.get("images", [])]
        self.selected_ids.clear()
        self.pending_points = []
        self.dash_chain = None     # 撤销/换页后虚线连击作废
        # Loading/navigation is not a mutation; preserve this page's cache key.
        self.content_revision += 1
        self.update()

    def ensure_page_state(self):
        if not self.pages:
            self.pages = [self.capture_page()]
            self.current_page = 0

    def save_current_page(self):
        self._finish_erase(preserve_fingers=True)
        media = getattr(self.panel, 'image_annotation', None)
        if media is not None and media.owns_live_page:
            if not media.live:
                media.page = self.capture_page()
            return
        ppt = getattr(self, "_ppt_annotation", None)
        if ppt is not None and ppt.owns_live_page:
            return ppt.save_current_page()
        self._ink_page_pending = False
        # 挂着的合并快照在这里作废：本方法做的就是它要做的事，而且做得更完整。
        # 不取消的话它会在换页之后才响，把新页的内容写进去——或者更糟，写到刚切走
        # 的那一页上。
        timer = getattr(self, "_page_snapshot_timer", None)
        if timer is not None and timer.isActive():
            timer.stop()
        self.ensure_page_state()
        self.ensure_page_names()
        if self.page_cache_key(self.pages[self.current_page]) != self.page_cache_key(self.live_page()):
            self.pages[self.current_page] = self.capture_page()

    # --- 撤销/重做：整页快照栈，按操作发生的时间顺序回退 ---
    def commit_undo(self, snapshot, *, repaint=True, strokes_changed=True):
        self.mark_content_changed(repaint=repaint, strokes_changed=strokes_changed)
        self.undo_stack.append(snapshot)
        if len(self.undo_stack) > self.undo_limit:
            del self.undo_stack[0]
        self.redo_stack.clear()
        self.last_undo_key = None
        if self.panel:
            self.panel.update_history_ui()

    def push_undo(self, coalesce_key=None):
        """在修改画布内容之前调用，压入当前快照。

        coalesce_key 用于合并连续的同类操作（例如拖动粗细滑块），
        让一整次连续调节只占一个撤销步骤。
        """
        self._finish_erase()
        if coalesce_key is not None and coalesce_key == self.last_undo_key and self.undo_stack:
            return
        self.commit_undo(self.capture_page())
        self.last_undo_key = coalesce_key

    def apply_snapshot(self, snapshot):
        # 撤销/重做会整页替换内容：停笔计时、落笔前快照和当前笔画瞬态全部失效。
        # 若不清理，笔还按着时点撤销，650ms 后旧笔迹会以标准图形「复活」并清空重做栈。
        self._cancel_smart_recognition(drop_pending=True)
        self.pending_undo = None
        self.current_stroke_id = None
        self.current_stroke_points = []
        self.current_stroke_widths = []
        self.current_stroke_segments = []
        self.last_point = None
        view = self.board_view
        self.load_page(snapshot)        # 编辑态由 load_page 统一作废
        self.board_view = view          # Undo changes content, never the viewing position.
        self.mark_content_changed()
        if self.whiteboard_mode:
            self.save_current_page()
        self.last_undo_key = None
        if self.panel:
            self.panel.sync_selection_controls()
            self.panel.position_selection_panel(self.selection_bounds())
            self.panel.update_history_ui()

    def snapshot_differs(self, snapshot):
        if self._is_erase_delta(snapshot):
            return bool(snapshot["samples"])
        # ponytail: QLine/QPen/uuid 的 == 不稳定，用序列化指纹比内容
        return page_signature(snapshot) != page_signature(self.capture_page())

    # --- 按笔入栈的增量撤销条目（多指书写用） ---
    # 整页快照无法表达「只撤掉这一笔」：A 指落笔后 B 指落笔，此刻的整页快照里
    # 已经含有 A 的半截墨，拿它做撤销会把 A 没画完的部分一起抹掉。所以笔画改成
    # 记录增量——「删掉 id 为 X 的那些线段」——一笔完成时入栈一条，撤销就撤最后
    # 完成的那一笔，与哪根手指先落笔无关。其余操作（改色、变换、擦除、换页）
    # 继续用整页快照，两种条目共存于同一个栈里，靠 _is_delta 区分。
    DELTA_MARK = "__msd_delta__"

    @staticmethod
    def _is_delta(entry):
        return isinstance(entry, dict) and DrawingCanvas.DELTA_MARK in entry

    def _stroke_delta(self, stroke_id, segments):
        return {self.DELTA_MARK: "stroke_add", "stroke_id": stroke_id,
                "segments": [clone_segment(s) for s in segments]}

    def _restore_stroke_delta(self, entry):
        positions = entry.get("positions")
        if positions is None:
            self.all_segments.extend(clone_segment(s) for s in entry["segments"])
        else:
            for position, segment in zip(positions, entry["segments"]):
                self.all_segments.insert(position, clone_segment(segment))

    @classmethod
    def _is_erase_delta(cls, entry):
        return isinstance(entry, dict) and entry.get(cls.DELTA_MARK) == "erase"

    def _finish_erase(self, *, preserve_fingers=False):
        palm = getattr(self, "palm_eraser", None)
        if palm is not None:
            if preserve_fingers:
                palm.end_before_edit(preserve_fingers=True)
            else:
                palm.end_before_edit()
        entry = self.pending_undo
        if not self._is_erase_delta(entry):
            return False
        self.pending_undo = None
        self.last_erase_point = None
        if not entry["samples"]:
            return False
        self.commit_undo(entry, strokes_changed=False)
        self._ink_page_pending = self.whiteboard_mode
        return True

    def _replay_erase(self, entry, *, restore):
        # Each sample's positions refer to the list immediately before that
        # sample. Undo samples in reverse order to restore exact alpha/z order.
        samples = reversed(entry["samples"]) if restore else entry["samples"]
        for sample in samples:
            for key, items, clone in (("segments", self.all_segments, clone_segment),
                    ("shapes", self.shape_items, self.clone_shape),
                    ("texts", self.text_items, self.clone_text_item),
                    ("images", self.image_items, self.clone_image)):
                removed = sample.get(key, ())
                if restore:
                    for position, item in removed:
                        items.insert(position, clone(item))
                else:
                    for position, _item in reversed(removed):
                        del items[position]

    def _revert_delta(self, entry):
        """撤销一条增量条目。

        故意不走 apply_snapshot：那会清掉当前笔画瞬态和停笔计时，
        而此刻可能有另一根手指正画在半途，不能动它的状态。
        """
        kind = entry[self.DELTA_MARK]
        if kind == "stroke_add":
            stroke_id = entry["stroke_id"]
            # Contacts can interleave. Remember positions at undo time, after
            # later operations have been undone, instead of appending on redo.
            entry["positions"] = [i for i, s in enumerate(self.all_segments) if s["id"] == stroke_id]
            self.all_segments = [s for s in self.all_segments if s["id"] != stroke_id]
        elif kind == "shape_swap":
            shape_id = entry["shape_id"]
            self.shape_items = [i for i in self.shape_items if i["id"] != shape_id]
            self._restore_stroke_delta(entry)
        elif kind == "erase":
            self._replay_erase(entry, restore=True)
        self._after_delta_change()

    def _reapply_delta(self, entry):
        kind = entry[self.DELTA_MARK]
        if kind == "stroke_add":
            self._restore_stroke_delta(entry)
        elif kind == "shape_swap":
            stroke_id = entry["stroke_id"]
            self.all_segments = [s for s in self.all_segments if s["id"] != stroke_id]
            self.shape_items.append(self.clone_shape(entry["shape"]))
        elif kind == "erase":
            self._replay_erase(entry, restore=False)
        self._after_delta_change()

    def _after_delta_change(self):
        self.dash_chain = None       # 线段增删后虚线连击链失效
        alive = ({s["id"] for s in self.all_segments} | {t["id"] for t in self.text_items}
                 | {s["id"] for s in self.shape_items} | {i["id"] for i in self.image_items})
        self.selected_ids &= alive
        self.mark_content_changed()
        if self.whiteboard_mode:
            self.save_current_page()
        if self.panel:
            self.panel.sync_selection_controls()
            self.panel.position_selection_panel(self.selection_bounds())
            self.panel.update_history_ui()
        self.update()

    def commit_stroke_delta(self, stroke_id, segments, *, repaint=True, strokes_changed=True):
        """一笔画完时入栈。segments 为空（点一下没动）则不占撤销步骤。"""
        if not segments:
            return False
        self.commit_undo(self._stroke_delta(stroke_id, segments),
                         repaint=repaint, strokes_changed=strokes_changed)
        return True

    def _begin_teaching_operation(self, name):
        events = getattr(self.panel, "teaching_events", None)
        return events.begin_operation(name) if events is not None else None

    def _emit_teaching_result(self, operation, name, details, *, outcome="success"):
        events = getattr(self.panel, "teaching_events", None)
        if operation is not None and events is not None:
            return events.emit_result(operation, name, outcome, details)

    def _discard_teaching_operation(self, operation):
        if operation is None:
            return
        events = getattr(self.panel, "teaching_events", None)
        if events is not None:
            events.discard_operation(operation)

    def _discard_teaching_edit(self):
        edit, self._teaching_edit = self._teaching_edit, None
        if edit is not None:
            self._discard_teaching_operation(edit[0])

    def _begin_teaching_edit(self, pos=None):
        if self.draw_state == "SELECT":
            name = "selection.changed"
            operation = self._begin_teaching_operation(name)
            if operation is None:
                name = "selection.transformed"
                operation = self._begin_teaching_operation(name)
            before = frozenset(self.selected_ids) if operation is not None else None
        elif self.draw_state == "TEXT":
            name = "text.box_created"
            operation = self._begin_teaching_operation(name)
            if operation is None:
                name = "text.edit_started"
                operation = self._begin_teaching_operation(name)
            if operation is None:
                name = "formula.slot_changed"
                operation = self._begin_teaching_operation(name)
            before = (frozenset(item["id"] for item in self.text_items), self.editing_text_id,
                      tuple(self.editing_slot or ())) if operation is not None else None
        elif self.draw_state == "SHAPE":
            name = "shape.committed"
            operation = self._begin_teaching_operation(name)
            if operation is None:
                name = "shape.point_added"
                operation = self._begin_teaching_operation(name)
            target = (self._line_endpoint_target(pos) if operation is not None and pos is not None
                      and self.shape_type in ("LINE", "DASHED_LINE") and len(self.pending_points) == 1 else None)
            before = (self.shape_type, frozenset(item["id"] for item in self.shape_items),
                      len(self.pending_points), QPointF(pos) if pos is not None else None, target) if operation is not None else None
        elif self.draw_state == "ERASER":
            name = "ink.erased"
            operation = self._begin_teaching_operation(name)
            before = (len(self.all_segments), len(self.shape_items), len(self.text_items),
                      len(self.image_items), self.eraser_type,
                      Counter(s["id"] for s in self.all_segments), self.eraser_size) if operation is not None else None
        else:
            return None
        return (operation, name, before) if operation is not None else None

    @staticmethod
    def _teaching_shape_nonempty(item):
        kind = item.get("kind", "rect")
        if kind == "poly":
            points = item["points"]
            if item["type"] in ("LINE", "DASHED_LINE"):
                return len(points) == 2 and math.hypot(points[0].x()-points[1].x(), points[0].y()-points[1].y()) > 8
            if item["type"] == "TRAPEZOID":
                if len(points) != 4:
                    return False
                a, b, c, d = points
                base = math.hypot(b.x()-a.x(), b.y()-a.y())
                top = math.hypot(d.x()-c.x(), d.y()-c.y())
                if base < 4 or top < 4:
                    return False
                height = abs((b.x()-a.x())*(c.y()-a.y())-(b.y()-a.y())*(c.x()-a.x())) / base
                if height < 4:
                    return False
            area = sum(a.x()*b.y()-b.x()*a.y() for a,b in zip(points, points[1:]+points[:1]))
            return abs(area) > 1
        if kind == "circle":
            return item["radius"] >= 4
        if kind == "ellipse":
            return item["rx"] >= 4 and item["ry"] >= 4
        if kind == "angle":
            vertex = item["vertex"]
            ax, ay = item["p1"].x()-vertex.x(), item["p1"].y()-vertex.y()
            bx, by = item["p2"].x()-vertex.x(), item["p2"].y()-vertex.y()
            return math.hypot(ax, ay) >= 4 and math.hypot(bx, by) >= 4 and abs(ax*by-ay*bx) > 1
        return item["rect"].width() >= 4 and item["rect"].height() >= 4

    def _finish_teaching_edit(self, edit, content_changed, action, selection_method):
        if edit is None:
            return
        operation, name, before = edit
        try:
            if name == "selection.changed":
                if not self.selected_ids or before == self.selected_ids:
                    return
                details = {"count": len(self.selected_ids), "method": selection_method}
            elif name == "selection.transformed":
                if not content_changed or action not in ("move", "scale", "rotate") or not self.selected_ids:
                    return
                image_ids = {item["id"] for item in self.image_items}
                details = {"count": len(self.selected_ids), "action": action,
                           "image_only": self.selected_ids <= image_ids,
                           "same_imported_image": self.selected_ids == {getattr(self.panel, "_teaching_media_original_id", None)}}
            elif name in ("text.box_created", "text.edit_started", "formula.slot_changed"):
                item = self.editing_text_item()
                panel = getattr(self.panel, "text_panel", None)
                if item is None or panel is None or not panel.isVisible():
                    return
                if name == "text.box_created":
                    added = [row for row in self.text_items if row["id"] not in before[0]]
                    if not content_changed or len(added) != 1 or added[0]["id"] != item["id"]:
                        return
                    details = {"count": 1, "item_id": str(item["id"])}
                elif name == "text.edit_started":
                    if item["id"] not in before[0] or item["id"] == before[1] or self.text_item_is_empty(item):
                        return
                    details = {"existing": True, "item_id": str(item["id"]),
                               "same_original": same_original(self, item["id"])}
                else:
                    path = tuple(self.editing_slot or ())
                    if item.get("formula") is None or item["id"] != before[1] or path == before[2]:
                        return
                    details = {"slot": path[-1] if path else "root", "depth": len(path)//2,
                               "item_id": str(item["id"])}
            elif name == "shape.point_added":
                if self.shape_type != before[0] or len(self.pending_points) != before[2] + 1:
                    return
                details = {"type": before[0], "points": len(self.pending_points)}
            elif name == "shape.committed":
                added = [item for item in self.shape_items if item["id"] not in before[1]]
                if not content_changed or len(added) != 1 or added[0]["type"] != before[0] or not self._teaching_shape_nonempty(added[0]):
                    return
                item = added[0]
                details = {"type": item["type"], "count": 1, "snapped": False}
                if item["type"] in ("LINE", "DASHED_LINE"):
                    first, last = item["points"]
                    details.update(start_x=first.x(), start_y=first.y(), end_x=last.x(), end_y=last.y())
                    target = before[4]
                    source = next((shape for shape in self.shape_items if target is not None
                                   and shape["id"] == target[1]), None)
                    # Use the actual snap target, including an exact hit. The
                    # first endpoint and the anchor's document position are free.
                    if source is not None and last == target[0] and last in source["points"]:
                        details.update(snapped=True, snap_target_id=str(source["id"]),
                                       snap_target_endpoint=source["points"].index(last))
            else:
                if not content_changed:
                    return
                removed_segments = before[0] - len(self.all_segments)
                removed_objects = sum(before[1:4]) - len(self.shape_items) - len(self.text_items) - len(self.image_items)
                if removed_segments + removed_objects <= 0:
                    return
                remaining = Counter(s["id"] for s in self.all_segments)
                affected = [stroke_id for stroke_id, count in before[5].items()
                            if remaining[stroke_id] < count]
                stroke_id = affected[0] if len(affected) == 1 else None
                details = {"removed_segments": removed_segments, "removed_objects": removed_objects,
                           "eraser_type": before[4], "eraser_size": before[6],
                           "stroke_id": str(stroke_id) if stroke_id is not None else None,
                           "remaining_segments": remaining[stroke_id] if stroke_id is not None else 0}
            accepted = self._emit_teaching_result(operation, name, details)
            if accepted and name == "text.box_created":
                self.panel._teaching_text_original_id = item["id"]
            if accepted and name == "text.edit_started":
                self.panel._teaching_reedit_prefix = str(item.get("text", ""))
        finally:
            self._discard_teaching_operation(operation)

    def undo(self):
        self._finish_erase()
        if self.image_annotation_mode and self.panel.image_annotation.live:
            return False
        if not self.undo_stack:
            return False
        operation = self._begin_teaching_operation("history.undone")
        try:
            before = page_signature(self.live_page()) if operation is not None else None
            entry = self.undo_stack.pop()
            if self._is_delta(entry):
                self.redo_stack.append(entry)      # 增量条目可反向重放，无需整页快照
                self._revert_delta(entry)
            else:
                self.redo_stack.append(self.capture_page())
                self.apply_snapshot(entry)
            track_event("undo", depth=len(self.undo_stack))
            if operation is not None and before != page_signature(self.live_page()):
                self._emit_teaching_result(operation, "history.undone",
                                           {"undo_depth": len(self.undo_stack), "redo_depth": len(self.redo_stack)})
            return True
        finally:
            self._discard_teaching_operation(operation)

    def redo(self):
        self._finish_erase()
        if self.image_annotation_mode and self.panel.image_annotation.live:
            return False
        if not self.redo_stack:
            return False
        operation = self._begin_teaching_operation("history.redone")
        try:
            before = page_signature(self.live_page()) if operation is not None else None
            entry = self.redo_stack.pop()
            if self._is_delta(entry):
                self.undo_stack.append(entry)
                self._reapply_delta(entry)
            else:
                self.undo_stack.append(self.capture_page())
                self.apply_snapshot(entry)
            track_event("redo", depth=len(self.redo_stack))
            if operation is not None and before != page_signature(self.live_page()):
                self._emit_teaching_result(operation, "history.redone",
                                           {"undo_depth": len(self.undo_stack), "redo_depth": len(self.redo_stack)})
            return True
        finally:
            self._discard_teaching_operation(operation)

    def reset_history(self):
        """切页/进出白板时调用：历史属于当前页面，跨页回退没有意义。"""
        self._discard_teaching_edit()
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.pending_undo = None
        self.last_undo_key = None
        if self.panel:
            self.panel.update_history_ui()

    def enter_whiteboard(self):
        ppt = getattr(self, "_ppt_annotation", None)
        if ppt is not None and ppt.active:
            ppt.detach()
        if self.whiteboard_mode:
            return
        media = getattr(self.panel, 'image_annotation', None)
        if media is not None and media.page is not None:
            media.enter_board()
            self.update()
            return
        operation = self._begin_teaching_operation("whiteboard.entered")
        self._cancel_smart_recognition(drop_pending=True)  # 进白板：放弃当前页未触发的延迟识别
        self.whiteboard_mode = True
        self.setUpdatesEnabled(False)
        # 之前用过白板就保留整本页面，只把当前画布内容写回上次停留的那一页。
        # 早先无条件 self.pages = [capture_page()]，导致「建了多页 → 退出白板 → 再进白板」
        # 时第 2 页及以后的内容被悄悄丢弃，且撤销栈也已重置、无法找回。
        if self.pages:
            self.current_page = max(0, min(len(self.pages) - 1, self.current_page))
            self.pages[self.current_page] = self.capture_page()
        else:
            self.pages = [self.capture_page()]
            self.current_page = 0
        self.selected_ids.clear()
        self.reset_history()
        self.setUpdatesEnabled(True)
        track_event("whiteboard_entered", board_style=self.board_style, pages=len(self.pages))
        self.update()
        self._emit_teaching_result(operation, "whiteboard.entered",
                                   {"whiteboard_mode": True, "pages": len(self.pages)})

    def exit_whiteboard(self):
        if not self.whiteboard_mode:
            return
        media = getattr(self.panel, 'image_annotation', None)
        if media is not None and media.page is not None:
            media.leave_board()
            self.update()
            return
        operation = self._begin_teaching_operation("whiteboard.exited")
        self._cancel_smart_recognition(drop_pending=True)  # 退白板：放弃未触发的延迟识别
        self.save_current_page()
        self.whiteboard_mode = False
        self.cancel_page_pen_return()
        self.setUpdatesEnabled(False)
        self.selected_ids.clear()
        self.reset_history()
        self.setUpdatesEnabled(True)
        track_event("whiteboard_exited", pages=len(self.pages))
        self.update()
        self._emit_teaching_result(operation, "whiteboard.exited",
                                   {"whiteboard_mode": False, "pages": len(self.pages)})

    def cancel_page_pen_return(self):
        if self._page_return_pending:
            self._page_return_pending = False
            if self.panel:
                self.panel.sync_canvas_input_mode()

    def arm_page_pen_return(self):
        self._page_return_pending = bool(
            self.whiteboard_mode and self.panel
            and self.panel.whiteboard_auto_pen
            and (not self.is_drawing_mode or self.draw_state not in ("PEN", "MARKER", "LASER"))
        )
        if self.panel:
            self.panel.sync_canvas_input_mode()

    def consume_page_pen_return(self):
        if not self._page_return_pending:
            return
        self._page_return_pending = False
        panel = self.panel
        if not self.whiteboard_mode or not panel or not panel.whiteboard_auto_pen:
            if panel:
                panel.sync_canvas_input_mode()
            return
        events = getattr(panel, "teaching_events", None)
        with events.suppress() if events is not None else contextlib.nullcontext():
            panel.set_tool(panel.last_annotate_tool, panel.btn_pen)
            panel.update_annotate_buttons()
            panel.sync_settings_ui()

    def new_page(self):
        if self.document_page_count() >= MAX_PAGES:
            if self.panel:
                notify_user(self.panel, tr("page_list"), trf("page_limit", count=MAX_PAGES), level="warning")
            return False
        operation = self._begin_teaching_operation("page.created")
        self.enter_whiteboard()
        self._cancel_smart_recognition(drop_pending=True)  # 新页：放弃上一页未触发的延迟识别
        self.save_current_page()
        self.pages.append({"segments": [], "texts": [], "shapes": []})
        self.current_page = len(self.pages) - 1
        self.load_page(self.pages[self.current_page])
        self.reset_history()
        self.arm_page_pen_return()
        self.mark_content_changed()
        track_event("whiteboard_page_new", page=self.current_page + 1)
        self._emit_teaching_result(operation, "page.created",
                                   {"page": self.current_page + 1, "pages": len(self.pages),
                                    "page_id": self._page_id})

    def delete_page(self, index=None):
        """Delete a whiteboard page, retaining live ink on every surviving page."""
        if not self.whiteboard_mode or not self.pages:
            return False
        index = self.current_page if index is None else index
        if not 0 <= index < len(self.pages):
            return False
        self._cancel_all_pointers()
        self._cancel_smart_recognition(drop_pending=True)
        self.current_stroke_id = None
        self.current_stroke_points = []
        self.current_stroke_widths = []
        self.current_stroke_segments = []
        self.last_point = None
        self.save_current_page()  # Also stops a delayed snapshot before indices change.
        changed_page = index == self.current_page
        del self.pages[index]
        if not self.pages:
            self.pages = [{"segments": [], "texts": [], "shapes": [], "images": []}]
        if index < self.current_page:
            self.current_page -= 1
        self.current_page = min(self.current_page, len(self.pages) - 1)
        self.load_page(self.pages[self.current_page])
        self.reset_history()
        if self.panel:
            self.panel.project_dirty = True
        if changed_page:
            self.arm_page_pen_return()
        return True

    def duplicate_page(self, index=None, placement="after"):
        if not self.whiteboard_mode or self.document_page_count() >= MAX_PAGES:
            return False
        index = self.current_page if index is None else index
        if not 0 <= index < len(self.pages) or placement not in ("after", "before", "first", "last"):
            return False
        self.finish_active_ink()
        self.save_current_page()
        source = self.pages[index]
        duplicate = {
            "page_id": str(uuid.uuid4()), "_revision": 0,
            "view": dict(source.get("view", BoardView().to_data())),
            "background_template": normalize_background(source.get("background_template")),
            "background_options": normalize_background_options(source.get("background_options"),
                                                                 source.get("background_template")),
            "name": trf("page_copy_name", name=source.get("name") or trf("page_label", index=index + 1))[:256],
            "segments": [clone_segment(seg) for seg in source.get("segments", [])],
            "texts": [self.clone_text_item(item) for item in source.get("texts", [])],
            "shapes": [self.clone_shape(item) for item in source.get("shapes", [])],
            "images": [self.clone_image(item) for item in source.get("images", [])],
        }
        destination = {"after": index + 1, "before": index, "first": 0, "last": len(self.pages)}[placement]
        self.pages.insert(destination, duplicate)
        self.current_page = destination
        self.load_page(duplicate)
        self.reset_history()
        self.mark_content_changed()
        self.arm_page_pen_return()
        return True

    def rename_page(self, index, name):
        if not self.whiteboard_mode or not 0 <= index < len(self.pages) or not isinstance(name, str):
            return False
        name = name.strip()
        if not name or len(name) > 256:
            return False
        self.save_current_page()
        if self.pages[index].get("name", "") == name:
            return False
        self.pages[index]["name"] = name
        if index == self.current_page:
            self._page_name = name
        if self.panel:
            self.panel.project_dirty = True
        return True

    def move_page(self, source, destination):
        if (not self.whiteboard_mode or source == destination or
                not 0 <= source < len(self.pages) or not 0 <= destination < len(self.pages)):
            return False
        self.finish_active_ink()
        self.save_current_page()
        page = self.pages.pop(source)
        self.pages.insert(destination, page)
        self.current_page = next(i for i, p in enumerate(self.pages) if p["page_id"] == self._page_id)
        if self.panel:
            self.panel.project_dirty = True
        return True

    def switch_page(self, offset):
        if not self.whiteboard_mode or not self.pages:
            return
        target = max(0, min(len(self.pages) - 1, self.current_page + offset))
        if target == self.current_page:
            return
        operation = self._begin_teaching_operation("page.changed")
        previous_page = self.current_page + 1
        self._cancel_smart_recognition(drop_pending=True)  # 翻页：放弃当前页未触发的延迟识别
        self.save_current_page()
        self.current_page = target
        self.load_page(self.pages[self.current_page])
        self.reset_history()
        self.arm_page_pen_return()
        track_event("whiteboard_page_changed", page=self.current_page + 1)
        self._emit_teaching_result(operation, "page.changed",
                                   {"previous_page": previous_page, "page": self.current_page + 1,
                                    "pages": len(self.pages), "page_id": self._page_id})

    def set_board_background(self, value, options=None):
        kind = normalize_background(value)
        options = normalize_background_options(options, kind)
        if kind == self.background_template and options == self.background_options:
            return False
        self.push_undo()
        self.background_template = kind
        self.background_options = options
        self.mark_content_changed(strokes_changed=False)
        if self.whiteboard_mode:
            self.save_current_page()
        if self.panel:
            self.panel.update_history_ui()
        return True

    def toggle_board_style(self):
        self.board_style = "BLACK" if self.board_style == "WHITE" else "WHITE"
        track_event("whiteboard_style_changed", board_style=self.board_style)
        self.update()

    def board_background(self):
        if self.image_annotation_mode and self.image_items:
            return QColor('#20242b')
        if not self.whiteboard_mode:
            return QColor(0, 0, 0, 1)
        return QColor("#f7f7f1") if self.board_style == "WHITE" else QColor("#254237")

    def transformed_point(self, point, center, scale=1.0, rotation=0.0):
        transform = QTransform()
        transform.translate(center.x(), center.y())
        transform.rotate(rotation)
        transform.scale(scale, scale)
        transform.translate(-center.x(), -center.y())
        return transform.map(QPointF(point))

    def select_objects_in_rect(self, rect):
        normalized = QRectF(rect).normalized()
        self.selected_ids.clear()
        for stroke_id in {segment["id"] for segment in self.all_segments}:
            if normalized.intersects(self.object_bounds(stroke_id)):
                self.selected_ids.add(stroke_id)
        for item in self.text_items:
            if normalized.intersects(self.text_bounds(item)):
                self.selected_ids.add(item["id"])
        for item in self.shape_items:
            if normalized.intersects(self.shape_bounds(item)):
                self.selected_ids.add(item["id"])
        for item in self.editable_image_items():
            if normalized.intersects(self.image_bounds(item)):
                self.selected_ids.add(item["id"])
        self.selection_rect = None
        self.selection_start = None
        if self.panel:
            self.panel.sync_selection_controls()
            self.panel.position_selection_panel(self.selection_bounds())
        track_event("selection_changed", count=len(self.selected_ids))
        self.update()

    def text_at(self, pos):
        """命中最上层的文本框，没有则 None。顺序与绘制相反，先试后画的。"""
        point = QPointF(pos)
        for item in reversed(self.text_items):
            if self.text_bounds(item).contains(point):
                return item
        return None

    TEXT_DRAG_MIN_PX = 12.0     # 小于此位移视为「点击」而不是拖拽

    def finish_text_box(self, rect):
        """拖拽结束：建一个空文本框并进入编辑。

        位移小于 TEXT_DRAG_MIN_PX 的按下-抬起是【点击】，不建框。5.3.0 把它当成
        「拖得太小」并按最小尺寸给一个框，结果只要在画布上点一下就冒出一个空框——
        用户要的是拖拽定框，点一下不该有东西出现。
        """
        if rect is None:
            return None
        rect = QRectF(rect).normalized()
        if rect.width() < self.TEXT_DRAG_MIN_PX and rect.height() < self.TEXT_DRAG_MIN_PX:
            return None
        width = max(self.TEXT_MIN_W, rect.width())
        height = max(self.TEXT_MIN_H, rect.height())
        item = self.create_text_item(rect.topLeft(), box=(width, height))
        if item is not None:
            # 记住拖出来的高度：内容多了框要长高，但绝不能缩到比用户拖的还小——
            # 那尺寸是用户明确表达的意图。
            item["box_min_h"] = height
        if item is not None:
            self.begin_text_edit(item)
        return item

    def begin_text_edit(self, item):
        """进入编辑态：插入点落在公式的第一个空槽，或纯文本末尾。"""
        self.editing_text_id = item["id"]
        self.selected_ids = {item["id"]}
        tree = item.get("formula")
        self.editing_slot = self._first_empty_slot(tree) if tree else None
        # 插入点落在末尾：二次编辑一个已有的框时，接着写是最常见的意图。想改中间
        # 直接点过去（set_caret_at）。
        self.caret_offset = self.caret_limit(item)
        self.caret_visible = True
        self.restart_caret_blink()
        if self.panel:
            self.panel.open_text_input(item)
            self.panel.sync_selection_controls()
            self.panel.position_selection_panel(self.selection_bounds())
        self.update()

    @staticmethod
    def _first_empty_slot(tree, path=()):
        """找第一个空槽，作为新建公式后的默认插入点。"""
        for index, node in enumerate(tree or []):
            for name in formula.SLOTS.get(node.get("k"), ()):
                child = node.get(name) or []
                here = path + (index, name)
                if not child:
                    return here
                found = DrawingCanvas._first_empty_slot(child, here)
                if found is not None:
                    return found
        return None

    def editing_text_item(self):
        if self.editing_text_id is None:
            return None
        return next((t for t in self.text_items if t["id"] == self.editing_text_id), None)

    @staticmethod
    def text_item_is_empty(item):
        return not str(item.get("text", "")).strip() and not item.get("formula")

    def discard_empty_text_items(self):
        """清掉所有空文本框。

        兜底用。任何绕过 end_text_edit 的路径（切模式、撤销、翻页、切工具）都可能
        把一个空框留在画布上，而它带着编辑虚线框却没人能编辑——报告里的「虚空出现
        无法编辑的文本框」就是这么来的。
        """
        empty = [t["id"] for t in self.text_items if self.text_item_is_empty(t)]
        if not empty:
            return False
        keep = set(empty)
        self.text_items = [t for t in self.text_items if t["id"] not in keep]
        for item_id in empty:
            self.selected_ids.discard(item_id)
        if self.editing_text_id in keep:
            self.editing_text_id = None
            self.editing_slot = None
            self.caret_offset = 0
            self.stop_caret_blink()
        self.mark_content_changed()
        return True

    @teaching_text_finish
    def end_text_edit(self, *, discard_empty=True):
        """离开编辑态。空框默认删掉，避免画布上留一堆看不见的空盒子。"""
        item = self.editing_text_item()
        self.editing_text_id = None
        self.editing_slot = None
        self.caret_offset = 0
        self.stop_caret_blink()
        self.text_drag_start = None
        self.text_drag_rect = None
        if item is not None and discard_empty and self.text_item_is_empty(item):
            self.text_items = [t for t in self.text_items if t["id"] != item["id"]]
            self.selected_ids.discard(item["id"])
            self.mark_content_changed()
        if self.whiteboard_mode:
            self.save_current_page()
        if self.panel:
            self.panel.close_text_input()
            self.panel.sync_selection_controls()
            self.panel.position_selection_panel(self.selection_bounds())
        self.update()

    def create_text_item(self, pos, box=None, text=""):
        item_id = uuid.uuid4()
        item = {
            "id": item_id,
            "text": text,
            "pos": QPointF(pos),
            "color": QColor(self.pen_color),
            "width": max(1, self.pen_width),
            "size": self.text_font_size,
            "scale": 1.0,
            "rotation": 0.0,
        }
        if box:
            item["box"] = [float(box[0]), float(box[1])]
        # 文本在「按下即成」流程里：mousePressEvent 已在 3313 行存了 pending_undo = capture_page()
        # （无文本的整页），松开时 mouseReleaseEvent 的 snapshot_differs 守卫会把它 commit 进
        # undo 栈——这与 add_shape_item（finish_shape_item）依赖同一套 pending_undo 机制一致。
        # 因此这里不要重复 push_undo，否则按下捕获一次 + 这里又 capture 一次，会往 undo 栈塞
        # 两份相同的创建前快照，让每个文本创建多占一个空操作的撤销步骤。文本创建本身可被撤销。
        self.text_items.append(item)
        self.selected_ids = {item_id}
        if self.whiteboard_mode:
            self.save_current_page()
        if self.panel:
            self.panel.sync_selection_controls()
            self.panel.position_selection_panel(self.selection_bounds())
        track_event("text_created", length=len(text), boxed=bool(box))
        self.update()
        return item

    # --- 插入点 ---
    def caret_slot_nodes(self, item):
        """插入点所在的槽（公式），纯文本返回 None。

        顺带修掉失效的槽路径：撤销、换页都可能让 editing_slot 指向已经不存在的位置，
        此时退回一个还在的槽，而不是把用户刚敲的字符丢掉。
        """
        tree = item.get("formula")
        if not tree:
            return None
        if self.editing_slot is None:
            return tree
        slot = formula.get_slot(tree, self.editing_slot)
        if slot is None:
            self.editing_slot = self._first_empty_slot(tree)
            slot = formula.get_slot(tree, self.editing_slot) \
                if self.editing_slot else tree
            if slot is None:
                slot = tree
                self.editing_slot = None
        return slot

    def caret_limit(self, item):
        """插入点的最大合法值。"""
        slot = self.caret_slot_nodes(item)
        if slot is None:
            return len(str(item.get("text", "")))
        return formula.slot_length(slot)

    def clamp_caret(self, item):
        self.caret_offset = max(0, min(int(self.caret_offset), self.caret_limit(item)))
        return self.caret_offset

    @teaching_cursor_move
    def set_caret(self, offset, item=None):
        """把插入点移到 offset，并让闪烁相位重新开始。

        重置相位是有意的：刚点过的地方必须立刻看得见光标，否则正好落在熄灭的那半个
        周期里，用户会以为没点中。
        """
        if item is None:
            item = self.editing_text_item()
        if item is None:
            return False
        self.caret_offset = int(offset)
        self.clamp_caret(item)
        self.caret_visible = True
        self.restart_caret_blink()
        self.sync_text_panel()
        self.repaint_text_item(item)
        # 框的重绘范围通常已经盖住了光标的新旧两处，但不能指望它一定盖住（旋转、
        # 缩放、DPI 取整都会让边上漏一条）。多报一次并集，代价是几百个像素。
        self.invalidate_caret(item)
        return True

    def sync_text_panel(self):
        """把插入点/内容同步到面板上的输入框。

        单向的一半：画布 → 面板。另一半（面板 → 画布）在 _TextInputEdit 里。中间靠
        _syncing 标志断环。
        """
        panel = self.panel
        edit = getattr(panel, "text_input", None) if panel else None
        if edit is None:
            return
        try:
            edit.sync_from_canvas()
        except Exception:
            pass

    def restart_caret_blink(self):
        timer = self._caret_timer
        if timer is None:
            timer = QTimer(self)
            timer.timeout.connect(self._caret_tick)
            self._caret_timer = timer
        if self.editing_text_id is None:
            timer.stop()
            return
        timer.start(self.CARET_BLINK_MS)

    def stop_caret_blink(self):
        """停表，并把最后画出来的那条光标擦掉。

        只停表是不够的：退出编辑时屏幕上可能正停在「亮」的相位，那条竖线会一直留在
        画布上——编辑早就结束了，光标却还在闪过的地方立着。
        """
        if self._caret_timer is not None:
            self._caret_timer.stop()
        self.caret_visible = True
        painted = getattr(self, "_caret_painted", None)
        if painted is not None:
            self._caret_painted = None
            self.update(QRectF(painted).adjusted(-3.0, -3.0, 3.0, 3.0).toAlignedRect())

    def _caret_tick(self):
        item = self.editing_text_item()
        if item is None:
            self.stop_caret_blink()
            return
        self.caret_visible = not self.caret_visible
        # 只刷光标那一条，不是整框：闪烁是每半秒一次的常驻开销，刷整框等于让编辑态
        # 永远在重绘。连上一次画出来的位置一起报，见 invalidate_caret。
        self.invalidate_caret(item)

    def caret_rect(self, item):
        """插入点在画布坐标里的矩形（已含旋转/缩放）；拿不到位置则返回 None。"""
        local = self.caret_local_rect(item)
        if local is None:
            return None
        return self.text_transform(item).mapRect(local)

    def text_transform(self, item):
        transform = QTransform()
        transform.translate(item["pos"].x(), item["pos"].y())
        transform.rotate(item.get("rotation", 0.0))
        transform.scale(item.get("scale", 1.0), item.get("scale", 1.0))
        return transform

    def caret_local_rect(self, item):
        rect = self.text_local_rect(item)
        box = self.formula_box(item)
        if box is not None:
            return self._formula_caret_rect(item, box, rect)
        return self._plain_caret_rect(item, rect)

    def _plain_caret_rect(self, item, rect):
        """纯文本的插入点：换行之后它落在第几行、行内第几列。"""
        metrics = self.text_metrics(self.text_font(item))
        lines = self.text_lines(item)
        row, column = self.caret_line_column(item, lines)
        line = lines[row] if row < len(lines) else ""
        x = rect.left() + self.TEXT_PAD + metrics.horizontalAdvance(line[:column])
        y = rect.top() + self.TEXT_PAD + metrics.lineSpacing() * row
        return QRectF(x, y, max(1.5, metrics.lineSpacing() * 0.06),
                      metrics.lineSpacing())

    def caret_line_column(self, item, lines=None):
        """把纯文本插入点换算成 (行号, 行内列号)。

        自动换行让这件事不平凡：text 里没有软换行符，得按 text_lines 的折行结果重新
        数。硬换行的 \\n 在原文里占一个字符；软换行处如果原本是空格，折行时被
        rstrip 掉了，也占一个。两者都要跳过，否则光标会画到错误的行上。

        行边界上的归属：纯软换行（一个字符都没被吃掉，中文连续文本就是这样）处的偏移
        算下一行的行首。算上一行的行尾会有两个后果——点中折行后那一行的开头，报的却是
        上一行；打满一行后光标停在右边框外而不是跳到下一行开头。硬换行和吃掉空格的软
        换行则算本行行尾，因为那里确实还有一个位置（\\n / 空格之前）。
        """
        if lines is None:
            lines = self.text_lines(item)
        text = str(item.get("text", ""))
        offset = max(0, min(int(self.caret_offset), len(text)))
        consumed = 0
        for row, line in enumerate(lines):
            end = consumed + len(line)
            separator = 1 if text[end:end + 1] in ("\n", " ") else 0
            hard_wrap = separator or row == len(lines) - 1
            if offset < end or (offset == end and hard_wrap):
                return row, offset - consumed
            consumed = end + separator
        last = max(0, len(lines) - 1)
        return last, len(lines[last]) if lines else 0

    def caret_line_start(self, item, row, lines=None):
        """第 row 行行首在原文里的下标。"""
        if lines is None:
            lines = self.text_lines(item)
        text = str(item.get("text", ""))
        start = 0
        for index in range(min(row, len(lines))):
            end = start + len(lines[index])
            start = end + (1 if text[end:end + 1] in ("\n", " ") else 0)
        return start

    def _formula_caret_rect(self, item, box, rect):
        """公式的插入点：当前槽内第 caret_offset 个原子之前。"""
        found = self.find_slot_box(box, self.editing_slot)
        if found is None:
            return None
        origin_x, baseline, row = found
        nodes = self.caret_slot_nodes(item) or []
        index, char_index = formula.locate(nodes, self.caret_offset)
        x = origin_x
        if row.children:
            if index < len(row.children):
                dx, _dy, child = row.children[index]
                x = origin_x + dx
                if char_index and child.kind == "t":
                    x += self._formula_metrics(item).advance(
                        child.text[:char_index], child.size)
            else:
                dx, _dy, child = row.children[-1]
                x = origin_x + dx + child.w
        height = max(4.0, row.height)
        return QRectF(x + rect.left() + self.TEXT_PAD,
                      baseline - row.ascent + rect.top() + self.TEXT_PAD + box.ascent,
                      max(1.5, height * 0.06), height)

    @classmethod
    def find_slot_box(cls, box, path, origin_x=0.0, baseline=0.0):
        """找出 path 指名那个槽的行盒，连同它在公式里的绝对原点与基线。"""
        target = () if path is None else tuple(path)
        if (box.kind in ("row", "empty") and box.slot_path is not None
                and tuple(box.slot_path) == target):
            return origin_x, baseline, box
        for dx, dy, child in box.children:
            found = cls.find_slot_box(child, path, origin_x + dx, baseline + dy)
            if found is not None:
                return found
        return None

    def set_caret_at(self, pos):
        """点画布：把插入点移到离点击处最近的那个位置。"""
        item = self.editing_text_item()
        if item is None:
            return False
        inverse, ok = self.text_transform(item).inverted()
        if not ok:
            return False
        local = inverse.map(QPointF(pos))
        rect = self.text_local_rect(item)
        box = self.formula_box(item)
        if box is None:
            return self.set_caret(self._plain_offset_at(item, local, rect), item)
        x = local.x() - (rect.left() + self.TEXT_PAD)
        y = local.y() - (rect.top() + self.TEXT_PAD + box.ascent)
        found = formula.hit_slot(box, x, y)
        if found is not None:
            self.editing_slot = found
        return self.set_caret(self._formula_offset_at(item, box, x), item)

    def _plain_offset_at(self, item, local, rect):
        """纯文本：点击处最接近哪个字符边界。"""
        font = self.text_font(item)
        metrics = self.text_metrics(font)
        lines = self.text_lines(item)
        spacing = metrics.lineSpacing() or 1.0
        row = int((local.y() - rect.top() - self.TEXT_PAD) // spacing)
        row = max(0, min(row, max(0, len(lines) - 1)))
        start = self.caret_line_start(item, row, lines)
        line = lines[row] if lines else ""
        x = local.x() - rect.left() - self.TEXT_PAD
        font_key = (font.family(), font.pointSizeF(), font.bold())
        column = len(line)
        accumulated = 0.0
        for index, ch in enumerate(line):
            advance = self.char_advance(metrics, font_key, ch)
            # 过了这个字的中线就算点在它后面——和所有文本编辑器的手感一致。
            if x < accumulated + advance / 2.0:
                column = index
                break
            accumulated += advance
        return start + column

    def _formula_offset_at(self, item, box, x):
        """公式：在当前槽内，点击的 x 落在第几个原子边界。"""
        found = self.find_slot_box(box, self.editing_slot)
        if found is None:
            return 0
        origin_x, _baseline, row = found
        nodes = self.caret_slot_nodes(item) or []
        metrics = self._formula_metrics(item)
        local_x = x - origin_x
        offset = 0
        for index, (dx, _dy, child) in enumerate(row.children):
            if index >= len(nodes):
                break
            node = nodes[index]
            if node.get("k") == "t":
                text = node.get("v", "")
                accumulated = dx
                for position, ch in enumerate(text):
                    advance = metrics.advance(ch, child.size)
                    if local_x < accumulated + advance / 2.0:
                        return offset + position
                    accumulated += advance
                offset += len(text)
                continue
            if local_x < dx + child.w / 2.0:
                return offset
            offset += 1
        return offset

    def move_caret(self, delta):
        """左右移动插入点。到槽/文本边界就停住。"""
        item = self.editing_text_item()
        if item is None:
            return False
        target = self.caret_offset + delta
        if target < 0 or target > self.caret_limit(item):
            return False
        return self.set_caret(target, item)

    def move_caret_line(self, delta):
        """上下移动插入点，尽量保持横向列位置（纯文本）。"""
        item = self.editing_text_item()
        if item is None or item.get("formula"):
            return False
        lines = self.text_lines(item)
        row, column = self.caret_line_column(item, lines)
        target = row + delta
        if target < 0 or target >= len(lines):
            return False
        start = self.caret_line_start(item, target, lines)
        return self.set_caret(start + min(column, len(lines[target])), item)

    def caret_to_line_edge(self, home):
        """插入点移到本行首/行尾；公式里等价于槽首/槽尾。"""
        item = self.editing_text_item()
        if item is None:
            return False
        if item.get("formula"):
            return self.set_caret(0 if home else self.caret_limit(item), item)
        lines = self.text_lines(item)
        row, _column = self.caret_line_column(item, lines)
        start = self.caret_line_start(item, row, lines)
        return self.set_caret(start if home else start + len(lines[row]), item)

    # --- 编辑态下的内容变更 ---
    @teaching_text_change('insert')
    def text_insert(self, chars):
        """往当前插入点写字符。

        写在插入点处，而不是一律追加到末尾——「点哪就改哪」是 5.4.0 才有的，之前
        无论光标点在哪里，敲的字都落在最后。
        """
        item = self.editing_text_item()
        if item is None or not chars:
            return False
        slot = self.caret_slot_nodes(item)
        if slot is not None:
            self.clamp_caret(item)
            self.caret_offset = formula.insert_text(slot, self.caret_offset, chars)
        else:
            text = str(item.get("text", ""))
            offset = max(0, min(int(self.caret_offset), len(text)))
            item["text"] = text[:offset] + chars + text[offset:]
            self.caret_offset = offset + len(chars)
        self._after_text_change(item)
        return True

    @teaching_text_change('backspace')
    def text_backspace(self):
        """删掉插入点前的一个位置。公式里的结构节点整个删掉。"""
        item = self.editing_text_item()
        if item is None:
            return False
        slot = self.caret_slot_nodes(item)
        if slot is not None:
            self.clamp_caret(item)
            if self.caret_offset <= 0:
                return False
            self.caret_offset = formula.delete_before(slot, self.caret_offset)
        else:
            text = str(item.get("text", ""))
            offset = max(0, min(int(self.caret_offset), len(text)))
            if offset <= 0:
                return False
            item["text"] = text[:offset - 1] + text[offset:]
            self.caret_offset = offset - 1
        self._after_text_change(item)
        return True

    @teaching_text_change('delete')
    def text_delete_forward(self):
        """Delete 键：删掉插入点后的一个位置。插入点自己不动。"""
        item = self.editing_text_item()
        if item is None:
            return False
        slot = self.caret_slot_nodes(item)
        if slot is not None:
            self.clamp_caret(item)
            if self.caret_offset >= formula.slot_length(slot):
                return False
            formula.delete_before(slot, self.caret_offset + 1)
        else:
            text = str(item.get("text", ""))
            offset = max(0, min(int(self.caret_offset), len(text)))
            if offset >= len(text):
                return False
            item["text"] = text[:offset] + text[offset + 1:]
        self._after_text_change(item)
        return True

    def text_newline(self):
        item = self.editing_text_item()
        if item is None or item.get("formula") is not None:
            return False        # 公式里换行没有意义
        return self.text_insert("\n")

    @teaching_formula_insert
    def text_insert_structure(self, kind):
        """插入一个结构节点（分数/根号/上下标/求和/积分）并把插入点移进它的第一个槽。"""
        item = self.editing_text_item()
        if item is None:
            return False
        if item.get("formula") is None:
            # 首次插入结构：把已有纯文本搬进公式树，不丢用户已经打的字
            existing = str(item.get("text", ""))
            item["formula"] = [formula.new_node("t", existing)] if existing else []
            item["text"] = ""
            self.editing_slot = None
        tree = item["formula"]
        target = formula.get_slot(tree, self.editing_slot) if self.editing_slot else tree
        if target is None:
            target = tree
            self.editing_slot = None
        try:
            node = formula.new_node(kind)
        except ValueError:
            return False
        # 插到插入点处，不是追加到槽尾：光标停在 "ab|c" 中间时，分数要落在 ab 和 c
        # 之间。insert_node 会为此把文本节点拆开。
        self.caret_offset = max(0, min(int(self.caret_offset),
                                       formula.slot_length(target)))
        index, _after = formula.insert_node(target, self.caret_offset, node)
        first_slot = formula.SLOTS[kind][0]
        base = self.editing_slot or ()
        self.editing_slot = base + (index, first_slot)
        self.caret_offset = 0            # 新结构的第一个槽是空的
        self._after_text_change(item)
        return True

    def set_editing_slot_at(self, pos):
        """点击编辑中的框：把插入点移到点中的位置（公式里连同所在格子）。

        5.3.x 只认格子，格子内部一律追加到末尾。现在细到字符边界，纯文本也一样——
        这就是「光标点在哪就编辑哪」。
        """
        item = self.editing_text_item()
        if item is None:
            return False
        return self.set_caret_at(pos)

    def _after_text_change(self, item):
        """一次内容变更之后的善后。每敲一个字符都会走这里，所以它必须便宜。

        5.3.4 之前这里做了四件全量的事：整屏重绘、整页深拷贝、重排整条浮窗链、
        重新抓焦点。实测每键 12.2ms（60 字）到 21.6ms（白板模式 180 字），软键盘
        连打必然积压——用户看到的就是「打了字符号面板半天不出来，越打越卡」。
        现在只重绘受影响的那块矩形，页面快照合并到一个定时器上。
        """
        before = self.text_bounds(item)
        self.bump_text_revision(item)
        # 内容变了就把框高撑够：要求是最后一行整行都在框内，而不是任由文字画到框外。
        self.fit_text_box(item)
        self.mark_content_changed(repaint=False, strokes_changed=False)
        if self.whiteboard_mode:
            self.schedule_page_snapshot()
        if self.panel:
            # 只挪位置，不重排窗口层级：框长高时选中面板要跟着走，但重排是 Win32
            # 调用（实测 1.9ms/键），而层级只在浮窗显示/隐藏时才真的会变。
            self.panel.position_selection_panel(self.selection_bounds(), restack=False)
        self.sync_text_panel()
        self.repaint_text_item(item, before)

    def repaint_text_item(self, item, before=None):
        """只重绘这一框占的区域。

        画布是全屏的，update() 意味着整屏重新合成（实测每键约 8ms，占了大头）。
        文字编辑只影响一框，重绘范围就该只有那一框。before 传的是变更前的包围盒：
        框会因内容长高，也会因删字变矮，两种情况都要把旧区域一起擦掉，否则会留下
        上一帧的残影。
        """
        area = self.text_bounds(item)
        if before is not None:
            area = area.united(before)
        # 余量要盖住：编辑虚框、插入点、笔画溢出、选中控制点。给得比实际需要宽一些，
        # 代价只是多刷几十像素，而给少了就是残影。
        margin = 24.0 + float(max(1, int(item.get("width", 1))))
        self.update(area.adjusted(-margin, -margin, margin, margin).toAlignedRect())

    PAGE_SNAPSHOT_MS = 400

    def schedule_page_snapshot(self):
        """把白板页面快照合并到一次定时器里。

        save_current_page 是整页深拷贝（实测每键 3～5ms）。打字时每个字符存一次页
        没有意义——中间那些状态谁也不会回去看，只有最后那一次要落到 pages 里。
        """
        timer = getattr(self, "_page_snapshot_timer", None)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(self._flush_page_snapshot)
            self._page_snapshot_timer = timer
        timer.start(self.PAGE_SNAPSHOT_MS)

    def _flush_page_snapshot(self):
        if self.whiteboard_mode:
            self.save_current_page()

    def flush_pending_snapshot(self):
        """立刻落盘挂着的页面快照。

        任何「读取 pages 才正确」的动作之前都必须调它：换页、保存项目、导出、撤销
        入栈。少了这一步，最后打的几个字会因为定时器还没到而不在页面数据里——表现
        为「换一页回来，刚打的字没了」。
        """
        timer = getattr(self, "_page_snapshot_timer", None)
        if timer is not None and timer.isActive():
            timer.stop()
            self._flush_page_snapshot()
        elif self._ink_page_pending:
            self.save_current_page()

    def make_shape_item(self, rect):
        return {
            "id": uuid.uuid4(),
            "type": self.shape_type,
            "kind": "rect",
            "rect": QRectF(rect).normalized(),
            "color": QColor(self.pen_color),
            "width": max(1, self.pen_width),
            "rotation": 0.0,
        }

    @staticmethod
    def project_to_parallel(anchor, direction, point):
        """把 point 投影到「过 anchor、方向为 direction」的直线上（梯形保平行用）。"""
        dx, dy = direction.x(), direction.y()
        length_sq = dx * dx + dy * dy
        if length_sq == 0:
            return QPointF(point)
        t = ((point.x() - anchor.x()) * dx + (point.y() - anchor.y()) * dy) / length_sq
        return QPointF(anchor.x() + t * dx, anchor.y() + t * dy)

    def build_point_shape(self, shape_type, pts):
        """由顶点序列构造图形。pts 数量不足所需时返回未闭合折线用作预览。"""
        base = {
            "id": uuid.uuid4(),
            "type": shape_type,
            "color": QColor(self.pen_color),
            "width": max(1, self.pen_width),
        }
        required = self.POINT_SHAPES[shape_type]
        pts = [QPointF(p) for p in pts]
        if len(pts) < required:
            return {**base, "kind": "poly", "points": pts, "closed": False} if len(pts) >= 2 else None
        if shape_type in ("LINE", "DASHED_LINE"):
            return {**base, "kind": "poly", "points": pts[:2], "closed": False}
        if shape_type == "TRIANGLE":
            return {**base, "kind": "poly", "points": pts[:3], "closed": True}
        if shape_type == "RECT":
            rect = QRectF(pts[0], pts[1]).normalized()
            return {**base, "kind": "poly", "closed": True,
                    "points": [rect.topLeft(), rect.topRight(), rect.bottomRight(), rect.bottomLeft()]}
        if shape_type == "PARALLELOGRAM":
            a, b, c = pts[:3]
            d = QPointF(a.x() + c.x() - b.x(), a.y() + c.y() - b.y())
            return {**base, "kind": "poly", "points": [a, b, c, d], "closed": True}
        if shape_type == "TRAPEZOID":
            a, b, c = pts[0], pts[1], pts[2]
            direction = QPointF(b.x() - a.x(), b.y() - a.y())
            d = self.project_to_parallel(c, direction, pts[3])   # 第 4 点吸附，保证上下底平行
            return {**base, "kind": "poly", "points": [a, b, c, d], "closed": True}
        if shape_type == "DIAMOND":
            a, c, p = pts[0], pts[1], pts[2]
            center = QPointF((a.x() + c.x()) / 2, (a.y() + c.y()) / 2)
            length = max(1e-6, self.point_distance(a, c))
            ux, uy = (c.x() - a.x()) / length, (c.y() - a.y()) / length
            vx, vy = -uy, ux
            off = (p.x() - center.x()) * vx + (p.y() - center.y()) * vy   # 第三点决定另一条半对角线
            if abs(off) < 6:
                off = 6.0 if off >= 0 else -6.0
            b = QPointF(center.x() + vx * off, center.y() + vy * off)
            d = QPointF(center.x() - vx * off, center.y() - vy * off)
            return {**base, "kind": "poly", "points": [a, b, c, d], "closed": True}
        if shape_type == "ANGLE":
            return {**base, "kind": "angle", "vertex": pts[0], "p1": pts[1], "p2": pts[2]}
        if shape_type == "CIRCLE":
            radius = self.point_distance(pts[0], pts[1])
            return {**base, "kind": "circle", "center": pts[0], "radius": radius}
        if shape_type == "ELLIPSE":
            rx = abs(pts[1].x() - pts[0].x())
            ry = abs(pts[1].y() - pts[0].y())
            return {**base, "kind": "ellipse", "center": pts[0], "rx": rx, "ry": ry, "rotation": 0.0}
        return None

    def add_shape_item(self, item, select=True):
        bounds = self.shape_bounds(item)
        if bounds.width() < 6 and bounds.height() < 6:
            return
        self.shape_items.append(item)
        if select:
            self.selected_ids = {item["id"]}
            if self.panel:
                self.panel.sync_selection_controls()
                self.panel.position_selection_panel(self.selection_bounds())
        if self.whiteboard_mode:
            self.save_current_page()
        track_event("shape_created", shape_type=item["type"])
        self.update()

    def finish_shape_item(self, rect):
        normalized = QRectF(rect).normalized()
        if normalized.width() < 4 and normalized.height() < 4:
            return
        self.add_shape_item(self.make_shape_item(normalized))

    def add_pending_point(self, pos):
        """点选式图形：左键落一个顶点，攒够后成形。画直线时端点自动吸附。"""
        pos = QPointF(pos)
        if self.shape_type in ("LINE", "DASHED_LINE"):
            snapped = self.snap_to_line_endpoint(pos)
            if self.pending_points:
                first = self.pending_points[0]
                if math.hypot(snapped.x() - first.x(), snapped.y() - first.y()) <= 8:
                    snapped = pos              # 两点吸到同一端点会生成零长度线，放弃吸附
                if math.hypot(pos.x() - first.x(), pos.y() - first.y()) <= 8:
                    return                     # 原地双击，忽略这次落点
            pos = snapped
        self.pending_points.append(pos)
        required = self.POINT_SHAPES[self.shape_type]
        if len(self.pending_points) >= required:
            item = self.build_point_shape(self.shape_type, self.pending_points)
            self.pending_points = []
            if item:
                self.add_shape_item(item)
        self.update()

    def cancel_pending_points(self):
        if self.pending_points:
            self.pending_points = []
            track_event("shape_points_cancelled", shape_type=self.shape_type)
            self.update()

    # --- 批注笔常驻识别：笔迹 → 标准图形 ---
    DASH_CHAIN_TIMEOUT = 2.5   # 虚线连击：相邻两段的最大间隔秒数
    DASH_MIN_COUNT = 3         # 连画多少段共线短线后合成虚线

    # --- 「停笔定形」：笔尖停在图形末端不动，才把这一笔换成标准图形 ---
    # 语义必须是「笔还按着、停在原地」，不是「抬笔后等一会儿」：
    # 抬笔后再变形，用户已经在看别处/准备下一笔，图形在眼皮底下自己跳变，既突然又无法
    # 预判，想保留手绘还没有任何办法阻止。改成停笔触发后，规则变成用户完全可控的一句话：
    # 「想要标准图形就停一下笔，想保留手绘就直接抬笔」。
    SMART_HOLD_MS = 650             # 笔停在原地多久触发定形
    SMART_HOLD_TOLERANCE = 6.0      # 停笔判定容差（像素）：手指/笔尖的生理抖动不算移动
    SMART_HOLD_FEEDBACK_MS = 200    # 停多久开始显示笔尖进度环
    SMART_HOLD_TICK_MS = 33         # 进度环刷新节拍
    HOLD_RING_RADIUS = 18.0

    # --- 速度→宽度：真笔快写只留一道浅痕 ---
    # 阈值按物理尺寸（mm/s）而不是像素，否则同一手速在 75 寸大屏和笔记本屏上差好几倍。
    SPEED_REF_MM_S = 150.0        # 参考手速：约等于正常板书速度，此处宽度系数为 1.0
    SPEED_WIDTH_MIN = 0.55        # 快写最细（占笔宽的比例）
    # 上限锁在 1.0：只变细，不变粗。
    #
    # 原本设 1.30 想让慢写显粗（真笔慢写墨会渗开）。但「慢＝粗」和停笔定形正面
    # 打架：停笔那 650ms 用户被迫按住不动盯着进度环，手的生理抖动（实测 1~2px）
    # 被读成「极慢」，笔尖当场涨成墨疙瘩——12px 笔宽实测涨到 16px，正糊在用户盯
    # 着的那一点上。
    #
    # 试过按位移阈值和锚点净位移去区分「抖」和「慢写」，都不成：±2px 抖动的对角
    # 位移约 2.83px，而认真慢写一步才 3px，两者间隔太窄，靠位移量分不开。真正能
    # 分开的是方向一致性（慢写朝一个方向、抖动反复折返），但那是另一个量级的复杂度，
    # 而且阈值只能在真机上对着真人的手调——我这里调出来的数几乎肯定不对。
    #
    # 所以放弃「慢写变粗」这一半。快写变细本来就是真实笔迹里更显眼的那一半，
    # 而上限锁 1.0 让墨疙瘩这类 bug 在结构上不可能出现，不依赖任何阈值调对。
    SPEED_WIDTH_MAX = 1.0
    SPEED_EMA_ALPHA = 0.3         # 逐事件速度抖得厉害，指数平滑后再用
    SPEED_WIDTH_STEP = 0.18       # 相邻段宽度最大变化比例，防止线条一节粗一节细像串珠
    # 位移小于此值视为「笔尖没动」，不更新速度。必须取得很小：0.8mm 在 96dpi 屏上
    # 约合 3px，那是【认真慢写】的正常步长，会把慢写整个吞掉（实测 speed 恒为 None）。
    # 真正的停笔抖动在 1px 上下，0.15mm 只挡得住这个。
    SPEED_STILL_MM = 0.15
    # 测速锚点容差（像素）。手按住不动时的生理抖动实测 1~2px，且在原地来回——
    # 相对锚点的净位移一直很小；慢写则会持续离开锚点。用这个区分「抖」和「慢」，
    # 与智能识别开关无关（_hold_active 只在识别开启时才为真）。
    SPEED_ANCHOR_SLOP_PX = 2.5

    # --- 多指书写：per-pointer 上下文换入换出 ---
    # 这 11 个字段描述「某一根手指正在画的那一笔」，必须每指一份。
    # 其余状态（all_segments / shape_items / draw_state / pen_color …）是全页共享的，
    # 绝不能进这张表——把 all_segments 当成 per-pointer 会让后落笔的手指覆盖先落笔的墨。
    _POINTER_FIELDS = {
        "last_point": None,
        "current_stroke_id": None,
        "current_stroke_points": list,
        "current_stroke_widths": list,
        "current_stroke_segments": list,
        "current_pressure": 1.0,
        "pending_smart": None,
        "_hold_anchor": None,
        "_hold_since": 0.0,
        "_hold_active": False,
        "_hold_progress": 0.0,
        # 本次停笔的可行性判定：None 未判、True 有可能、False 确定不可能。
        # 每次「笔真的动过之后重新停下」都会重置，因为笔迹变了结论可能就变了。
        "_hold_can_form": None,
        # 这一笔是否走「按笔入栈」的增量撤销。_begin_stroke 置 True；
        # 直接摆状态的旧式调用（测试里有）保持 False，走原来的整页快照分支。
        "_stroke_uses_delta": False,
        "_teaching_stroke_operation": None,
        "_teaching_recognition_operation": None,
        "_teaching_recognition_shape_id": None,
        "_teaching_recognized_ink": None,
        "_teaching_stroke_tool": None,
        # 速度→宽度：每指一份，否则两根手指的速度会互相污染。
        "_speed_mm_s": None,      # 平滑后的笔速（mm/s）；None 表示这一笔还没测到
        "_speed_at": None,        # 上一次测速的时刻
        "_speed_anchor": None,    # 测速锚点：手抖在它附近来回，慢写会持续离开它
        "_last_seg_width": None,  # 上一段的宽度，用于限制相邻段的宽度跳变
        "_live_ink": None,
        "_ink_timestamp": None,
        # 笔形：落笔那一刻定下，一笔之内不变；彩虹笔的色相和起笔渐粗都按这一笔走过的长度算
        "_stroke_style": "pen",
        "_stroke_length": 0.0,
        "_stroke_hue": 0.0,
        "_stroke_options": dict,
    }

    def _new_pointer_slot(self):
        return {name: (default() if callable(default) else default)
                for name, default in self._POINTER_FIELDS.items()}

    @contextlib.contextmanager
    def _pointer_scope(self, key):
        """把 key 这根手指的笔画上下文换进实例字段，退出时换回去。

        key 为 None 表示鼠标/主指——它本来就住在这些字段里，直接放行，
        单指路径因此与多指改造前完全一致（零额外开销、零行为差异）。
        """
        if key is None:
            previous, self._active_pointer = self._active_pointer, None
            try:
                yield
            finally:
                self._active_pointer = previous
        else:
            slot = self._pointer_slots.setdefault(key, self._new_pointer_slot())
            saved = {name: getattr(self, name) for name in self._POINTER_FIELDS}
            for name in self._POINTER_FIELDS:
                setattr(self, name, slot[name])
            previous, self._active_pointer = self._active_pointer, key
            try:
                yield
            finally:
                # 先把这根手指的最新状态收回它自己那一格，再恢复主指字段。
                # 顺序反了会把主指的值写进手指的格子里。
                live = self._pointer_slots.get(key)
                if live is not None:
                    for name in self._POINTER_FIELDS:
                        live[name] = getattr(self, name)
                for name, value in saved.items():
                    setattr(self, name, value)
                self._active_pointer = previous

    def _hold_timer(self):
        """当前手指专属的停笔计时器。

        每指一个独立计时器是「决策二」的实现要点：A 指停笔定形不能打断
        B 指的停笔判定，共用一个计时器做不到这件事。
        """
        key = self._active_pointer
        if key is None:
            if self._smart_recognize_timer is None:
                self._smart_recognize_timer = QTimer(self)
                self._smart_recognize_timer.setInterval(self.SMART_HOLD_TICK_MS)
                self._smart_recognize_timer.timeout.connect(self._tick_smart_hold)
            return self._smart_recognize_timer
        timer = self._pointer_timers.get(key)
        if timer is None:
            timer = QTimer(self)
            timer.setInterval(self.SMART_HOLD_TICK_MS)
            # 计时器回调必须回到这根手指的上下文里，否则会去检查主指的笔画状态
            timer.timeout.connect(lambda k=key: self._tick_pointer_hold(k))
            self._pointer_timers[key] = timer
        return timer

    def _tick_pointer_hold(self, key):
        if key not in self._pointer_slots:
            timer = self._pointer_timers.pop(key, None)
            if timer is not None:
                timer.stop()
                timer.deleteLater()
            return
        with self._pointer_scope(key):
            self._tick_smart_hold()

    def _start_smart_hold(self, pos):
        """（重新）开始停笔计时：落笔时、以及每次笔尖真的移动之后。"""
        if self.draw_state != "PEN" or not self.smart_shapes_enabled:
            return
        if self._stroke_style != "pen":
            return      # 智能图形只属于软笔：书法字、虚线、箭头被「识别」成标准图形只会毁掉它
        if self._hold_progress:
            # 先按【旧】锚点擦掉上一个进度环，再挪锚点：顺序反了的话，旧位置那一圈
            # 不在任何失效区域内，会作为残影留在画布上。
            self._hold_progress = 0.0
            self._update_hold_ring()
        self._hold_anchor = QPointF(pos)
        self._hold_since = time.perf_counter()
        self._hold_active = True
        self._hold_can_form = None      # 笔迹变了，可行性重新判
        self._hold_timer().start()

    def _track_smart_hold(self, pos):
        """笔尖移出容差就把计时清零重来——只有真正「停住」才会走到定形。

        这里不看 _hold_active：上一次停笔判定若因为「这一笔还不像任何标准图形」而空手
        而归，计时是停着的；用户继续画、再停下时必须能重新判定一次，否则一笔之内只有
        第一次停顿有效，后面怎么停都没反应。
        """
        anchor = self._hold_anchor
        if anchor is None or math.hypot(pos.x() - anchor.x(), pos.y() - anchor.y()) > self.SMART_HOLD_TOLERANCE:
            self._start_smart_hold(pos)

    def _cancel_smart_recognition(self, *, drop_pending=True):
        """停掉停笔计时并抹掉进度环（抬笔 / 切工具 / 翻页 / 撤销清屏都会调用）。

        在某根手指的上下文里调用只影响那根手指；在上下文之外调用（切工具、
        翻页、撤销）则连所有手指的停笔计时一并收掉——否则切成橡皮之后，
        还按在屏上的手指会在 650ms 后把笔迹定形成图形。
        """
        timer = self._pointer_timers.get(self._active_pointer) if self._active_pointer is not None \
            else self._smart_recognize_timer
        if timer is not None and timer.isActive():
            timer.stop()
        self._hold_active = False
        self._hold_anchor = None
        if self._hold_progress:
            self._hold_progress = 0.0
            self.update()
        if drop_pending:
            self.pending_smart = None
        if self._active_pointer is None:
            for key in list(self._pointer_slots):
                slot = self._pointer_slots[key]
                pointer_timer = self._pointer_timers.get(key)
                if pointer_timer is not None and pointer_timer.isActive():
                    pointer_timer.stop()
                slot["_hold_active"] = False
                slot["_hold_anchor"] = None
                slot["_hold_progress"] = 0.0
                if drop_pending:
                    slot["pending_smart"] = None

    def _tick_smart_hold(self):
        if (not self._hold_active or self._hold_anchor is None or self.current_stroke_id is None
                or self.draw_state != "PEN" or not self.smart_shapes_enabled):
            self._cancel_smart_recognition()
            return
        # 先判「这笔有没有可能成形」，判定一次、结果留到本次停笔结束。
        # 放在进度环出现之前：写字时每一笔都是开放曲线，不可能成形，那就一圈光环
        # 都不该画——原先的行为是照常转满 650ms，到点了笔迹纹丝不动，用户只看到
        # 一个毫无作用的等待动画。
        if self._hold_can_form is None:
            self._hold_can_form = StrokeShapeRecognizer.can_form_shape(
                [(p.x(), p.y()) for p in self.current_stroke_points])
            if not self._hold_can_form:
                # drop_pending=False：这一笔仍在书写中，不能丢掉待提交的撤销快照
                self._cancel_smart_recognition(drop_pending=False)
                track_event("smart_hold_skipped", reason="cannot_form_shape")
                return
        held_ms = (time.perf_counter() - self._hold_since) * 1000.0
        if held_ms >= self.SMART_HOLD_MS:
            self._commit_hold_recognition()
            return
        progress = 0.0
        if held_ms >= self.SMART_HOLD_FEEDBACK_MS:
            progress = (held_ms - self.SMART_HOLD_FEEDBACK_MS) / max(1.0, self.SMART_HOLD_MS - self.SMART_HOLD_FEEDBACK_MS)
        if abs(progress - self._hold_progress) > 0.02:
            self._hold_progress = progress
            self._update_hold_ring()

    def _update_hold_ring(self):
        """只重绘笔尖周围那一小块：进度环 30fps 全屏重绘会明显拖慢正在书写的笔迹。"""
        anchor = self._hold_anchor
        if anchor is None:
            self.update()
            return
        reach = int(self.HOLD_RING_RADIUS + 10)
        self.update(int(anchor.x()) - reach, int(anchor.y()) - reach, reach * 2, reach * 2)

    def _commit_hold_recognition(self):
        """停笔到时：就地把这一笔换成标准图形，笔不需要抬起。"""
        operation, self._teaching_recognition_operation = self._teaching_recognition_operation, None
        ink_operation = self._teaching_stroke_operation
        before = (frozenset(item["id"] for item in self.shape_items)
                  if operation is not None or ink_operation is not None else None)
        staged = False
        try:
            stroke_id = self.current_stroke_id
            points = [(p.x(), p.y()) for p in self.current_stroke_points]
            ink_details = ({"tool": self._teaching_stroke_tool, "style": self._stroke_style,
                            "segments": sum(seg.get("id") == stroke_id for seg in self.all_segments)}
                           if ink_operation is not None else None)
            self._cancel_smart_recognition()
            if stroke_id is None or len(points) < 2:
                return
            self.finish_smart_stroke(stroke_id, points)
            if any(seg.get("id") == stroke_id for seg in self.all_segments):
                return          # 没识别成标准图形：原笔迹还在，继续画就是了
            # 已定形。笔可能还按着，就此收束当前这一笔；继续移动会在 mouseMoveEvent 里另起一笔。
            self.current_stroke_id = None
            self.current_stroke_points = []
            self.current_stroke_widths = []
            self.current_stroke_segments = []
            self._live_ink = None
            self.last_point = None
            self.update()
            if before is not None:
                added = [item for item in self.shape_items if item["id"] not in before]
                if len(added) == 1 and self._teaching_shape_nonempty(added[0]):
                    self._teaching_recognition_operation = operation
                    self._teaching_recognition_shape_id = added[0]["id"]
                    staged = True
                    if ink_details is not None and ink_details["segments"] > 0:
                        # This is still the user's pen stroke, now stored as a
                        # shape. Keep its entry-time context until a real release.
                        self._teaching_recognized_ink = (ink_operation, added[0]["id"], ink_details)
                        self._teaching_stroke_operation = None
        finally:
            if not staged:
                self._discard_teaching_operation(operation)

    def _begin_stroke(self, pos, snapshot=False):
        """开始新的一笔。

        撤销改成按笔入栈之后不再需要 snapshot 参数（续笔自己就是独立的一条
        增量条目），保留形参只为兼容既有调用点。
        """
        self.last_point = pos
        self.current_stroke_id = uuid.uuid4()
        self._discard_teaching_operation(self._teaching_stroke_operation)
        events = getattr(self.panel, "teaching_events", None)
        # Continuing to move after dwell starts fresh raw ink, not a second
        # teaching gesture before the same contact has been released.
        self._teaching_stroke_operation = (events.begin_operation("ink.committed")
                                           if events and self._teaching_recognized_ink is None else None)
        self._discard_teaching_operation(self._teaching_recognition_operation)
        self._teaching_recognition_operation = events.begin_operation("shape.recognized") if events else None
        self._teaching_recognition_shape_id = None
        self._teaching_stroke_tool = self.draw_state
        self.current_stroke_widths = []
        self.current_stroke_segments = []
        self.current_stroke_points = [QPointF(pos)]
        self._stroke_uses_delta = True
        # 速度状态属于「这一笔」：不重置会让新笔沿用上一笔的末速，起笔粗细随机。
        self._speed_mm_s = None
        self._speed_at = None
        self._speed_anchor = None
        self._last_seg_width = None
        self._stroke_style = (self.pen_style if self.draw_state == "PEN" and self.pen_style in PEN_STYLES
                              else "pen")
        self._stroke_length = 0.0
        self._stroke_hue = float(max(0, self.pen_color.hsvHue()))
        self._stroke_options = normalize_pen_options(self._stroke_style, self.pen_options.get(self._stroke_style))
        if self._stroke_style == "chalk":
            self._stroke_options["texture_version"] = 2
        if self._stroke_style in ("brush", "fountain"):
            self._stroke_options["ink_version"] = NIB_VERSION
        self._live_ink = None
        if self.draw_state == "PEN" and self._stroke_style in ("pen", "fountain", "brush"):
            if self._stroke_style != "pen" or self.speed_width_enabled:
                zoom = self.board_view.zoom if self.board_view_active else 1.
                self._live_ink = RealtimeStroke(pos, self.pen_width, self._stroke_style,
                    self._stroke_options, self.speed_width_enabled, self.current_pressure,
                    self._ink_timestamp, self._speed_px_per_mm / zoom, .5 / zoom)
                # An immediate dot avoids waiting for the first move sample.
                # The dot uses the starting width, and becomes the start cap.
                width = round(self._live_ink.width, 3)
                dot = self._append_live_segment(QPointF(pos), QPointF(pos), width, width)
                self.repaint_ink([dot])
        if self._active_pointer is None:
            self._mouse_stroke_since = time.perf_counter()

    def finish_active_ink(self):
        """切工具前提交仍按着的鼠标/触笔，收笔特效与撤销都归到旧笔形。"""
        self._discard_teaching_edit()
        self._finish_erase()
        self._cancel_all_pointers()
        self._cancel_smart_recognition(drop_pending=True)
        self._finish_pointer_stroke()
        self.last_point = None
        self.current_stroke_points = []
        self.current_stroke_widths = []
        self.current_stroke_segments = []
        self._live_ink = None

    def _take_teaching_recognition(self):
        operation = self._teaching_recognition_operation
        shape_id = self._teaching_recognition_shape_id
        ink, self._teaching_recognized_ink = self._teaching_recognized_ink, None
        self._teaching_recognition_operation = None
        self._teaching_recognition_shape_id = None
        return operation, shape_id, ink

    def _discard_teaching_recognition(self, recognition):
        self._discard_teaching_operation(recognition[0])
        if recognition[2] is not None:
            self._discard_teaching_operation(recognition[2][0])

    def _finish_teaching_recognition(self, recognition):
        operation, shape_id, ink = recognition
        if operation is not None and shape_id is not None:
            item = next((shape for shape in self.shape_items if shape["id"] == shape_id), None)
            if item is not None and self._teaching_shape_nonempty(item):
                self._emit_teaching_result(operation, "shape.recognized", {"type": item["type"], "count": 1})
        if ink is not None:
            ink_operation, ink_shape_id, details = ink
            item = next((shape for shape in self.shape_items if shape["id"] == ink_shape_id), None)
            if item is not None and self._teaching_shape_nonempty(item):
                self._emit_teaching_result(ink_operation, "ink.committed", details)

    def _finish_pointer_stroke(self):
        """一笔结束（抬笔/抬指）时按完成时间入栈。

        返回 True 表示这一笔已由增量条目接管，调用方不必再提交 pending_undo。
        """
        if not self._stroke_uses_delta:
            return False
        operation, self._teaching_stroke_operation = self._teaching_stroke_operation, None
        recognition = self._take_teaching_recognition()
        try:
            stroke_id = self.current_stroke_id
            self._stroke_uses_delta = False
            self.pending_undo = None       # 落笔前的整页快照作废，改由增量条目描述这一笔
            if stroke_id is None:
                return True                # 已被停笔定形收束，撤销条目在那时就入栈了
            segments = self.current_stroke_segments
            if not segments or segments[0]["id"] != stroke_id:
                segments = [s for s in self.all_segments if s["id"] == stroke_id]
            # A live nib previews a dot at press time. A writing exercise
            # requires travel; tapping cannot consume a step or leave a mark
            # in its private document. Ordinary drawing still commits dots.
            if (operation is not None and self._live_ink is not None
                    and self._live_ink.length == 0 and len(segments) == 1):
                self._remove_provisional_segments(segments)
                self.current_stroke_id = self._live_ink = self._mouse_stroke_since = None
                self._mouse_stroke_device_type = None
                self.current_stroke_segments = []
                return True
            # Live ink is already visible and its tail has already been shaped.
            # Only styles adding new geometry on release need another ink pass.
            live_ink = self._live_ink is not None
            dirty = QRectF() if live_ink else self.ink_dirty_rect(segments)
            self._finish_stroke_style(stroke_id)
            committed = self.commit_stroke_delta(stroke_id, segments, repaint=False, strokes_changed=False)
            if committed:
                self._ink_page_pending = self.whiteboard_mode
                if not live_ink:
                    dirty = dirty.united(self.ink_dirty_rect(segments))
                    self.update(dirty.toAlignedRect())
            # 这一笔到此结束。留着旧 id 会让「接管时丢弃合成鼠标笔」误判到已画完的笔迹上。
            self.current_stroke_id = None
            self.current_stroke_segments = []
            self._live_ink = None
            self._mouse_stroke_since = None
            self._mouse_stroke_device_type = None
            if committed and self.panel is not None and self.draw_state == "PEN":
                self.panel.handwriting_stroke_committed(stroke_id)
            events = getattr(self.panel, "teaching_events", None)
            if committed and events is not None and segments:
                events.emit_result(operation, "ink.committed", "success",
                                   {"tool": self._teaching_stroke_tool, "style": self._stroke_style,
                                    "segments": len(segments)})
            return True
        finally:
            self._discard_teaching_operation(operation)
            self._discard_teaching_recognition(recognition)

    def draw_hold_ring(self, painter, center=None, progress=None):
        """笔尖停留进度环：转满一圈这一笔就定形。

        没有这个反馈的话，「停笔变形」在触控大屏上就是一次无法预判的突变；
        有了它，用户能看着它决定「继续停住定形」还是「动一下保留手绘」。
        """
        if center is None:
            center = self._hold_anchor
        if progress is None:
            progress = self._hold_progress
        if center is None:
            return
        radius = self.HOLD_RING_RADIUS
        box = QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2)
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 90), 2.0))
        painter.drawEllipse(box)
        arc_pen = QPen(QColor(self.pen_color), 3.0)
        arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(arc_pen)
        painter.drawArc(box, 90 * 16, int(-360 * 16 * max(0.0, min(1.0, progress))))
        painter.restore()

    def draw_hold_rings(self, painter):
        """主指 + 每根手指各画一个进度环：谁停住了谁的笔尖亮圈。"""
        if self._hold_progress > 0.0:
            self.draw_hold_ring(painter)
        for slot in self._pointer_slots.values():
            if slot["_hold_progress"] > 0.0:
                self.draw_hold_ring(painter, slot["_hold_anchor"], slot["_hold_progress"])

    def any_hold_in_progress(self):
        return self._hold_progress > 0.0 or any(
            slot["_hold_progress"] > 0.0 for slot in self._pointer_slots.values())

    def finish_smart_stroke(self, stroke_id=None, points=None):
        """按给定笔迹识别并替换为标准图形（否则原样保留）。

        撤销做成两步：第一次撤销找回原笔迹（识别错了有退路），
        第二次撤销回到落笔之前。

        调用时机只有一个：笔按着停在原地满 SMART_HOLD_MS（_commit_hold_recognition）。
        此时 pending_undo 还挂着「落笔之前」的快照（mouseRelease 尚未发生），先提交它，
        再提交一份含原笔迹的快照，两次撤销就能依次回到「含原笔迹」与「落笔之前」。
        """
        if stroke_id is None or points is None:
            # 兼容历史调用（无入参）：从当前 stroke 状态取
            stroke_id = self.current_stroke_id
            points = [(p.x(), p.y()) for p in self.current_stroke_points]
        spec = StrokeShapeRecognizer.recognize(points)
        if spec is None:
            self.dash_chain = None         # 非直线笔迹打断虚线连击
            return
        # 先把标准图形构造出来，成功后才动撤销栈和笔迹——构造若出错，笔迹原样保留
        try:
            if spec["type"] == "LINE":
                a, b = (QPointF(x, y) for x, y in spec["points"])
                sa, sb = self.snap_line_pair(a, b)       # 识别出的直线端点吸附（带防焊接保护）
                if math.hypot(sa.x() - sb.x(), sa.y() - sb.y()) > 8:
                    spec = {**spec, "points": [(sa.x(), sa.y()), (sb.x(), sb.y())]}
            item = self.build_recognized_item(spec, stroke_id)
        except Exception as exc:
            track_event("smart_build_failed", shape_type=spec.get("type"), **error_metadata(exc))
            self.dash_chain = None
            return
        raw_parts = [(index, s) for index, s in enumerate(self.all_segments) if s["id"] == stroke_id]
        raw_segments = [s for _index, s in raw_parts]
        if self._stroke_uses_delta:
            # 按笔入栈：先记「加了这一笔手绘」，再记「把它换成了图形」。
            # 两条都只描述本指这一笔，另一根手指画到半途也不受影响。
            self.pending_undo = None
            self.commit_stroke_delta(stroke_id, raw_segments)       # 第二步：回到落笔之前
            self.commit_undo({self.DELTA_MARK: "shape_swap", "stroke_id": stroke_id,
                              "segments": [clone_segment(s) for s in raw_segments],
                              "positions": [index for index, _s in raw_parts],
                              "shape_id": item["id"], "shape": self.clone_shape(item)})
        else:
            if self.pending_undo is not None:
                # 能走到这里说明这一笔已经落进 all_segments，必然不同于落笔前快照；
                # 再做 page_signature 双序列化只会在笔仍按着时冻结主线程。
                self.commit_undo(self.pending_undo)            # 第二步：落笔之前
                self.pending_undo = None
            self.commit_undo(self.capture_page())            # 第一步：带原笔迹
        self.all_segments = [s for s in self.all_segments if s["id"] != stroke_id]
        self.add_shape_item(item, select=False)
        if spec["type"] == "LINE":
            self.update_dash_chain(item)
        else:
            self.dash_chain = None
        track_event("smart_shape", shape_type=spec["type"])

    def _recognized_stroke_width(self, stroke_id):
        """识别图形沿用原笔迹的中位宽度，不再另取一档笔宽。"""
        widths = [seg["pen"].widthF() for seg in self.all_segments
                  if seg.get("id") == stroke_id and seg.get("pen") is not None]
        if not widths:
            return max(1, self.pen_width)
        widths.sort()
        return max(1, int(round(widths[len(widths) // 2])))

    def build_recognized_item(self, spec, stroke_id=None):
        base = {
            "id": uuid.uuid4(),
            "type": spec["type"],
            "color": QColor(self.pen_color),
            "width": self._recognized_stroke_width(stroke_id),
        }
        kind = spec["type"]
        if kind in ("LINE", "DASHED_LINE"):
            return {**base, "kind": "poly", "closed": False,
                    "points": [QPointF(x, y) for x, y in spec["points"]]}
        if kind in ("TRIANGLE", "RECT", "PARALLELOGRAM", "TRAPEZOID", "DIAMOND"):
            return {**base, "kind": "poly", "closed": True,
                    "points": [QPointF(x, y) for x, y in spec["points"]]}
        if kind == "CIRCLE":
            cx, cy = spec["center"]
            return {**base, "kind": "circle", "center": QPointF(cx, cy), "radius": spec["radius"]}
        cx, cy = spec["center"]
        return {**base, "kind": "ellipse", "center": QPointF(cx, cy),
                "rx": spec["rx"], "ry": spec["ry"], "rotation": spec["rotation"]}

    def update_dash_chain(self, line_item):
        """连续画出 3 段共线且时间相近的短直线时，自动合并成一条虚线。"""
        p1, p2 = line_item["points"][0], line_item["points"][1]
        now = time.monotonic()
        chain = self.dash_chain
        if chain is not None:
            alive = {s["id"] for s in self.shape_items}
            if now - chain["t"] > self.DASH_CHAIN_TIMEOUT or not all(i in alive for i in chain["ids"]):
                chain = None               # 超时或链上的线段已被撤销/擦除
        if chain is not None:
            dx, dy = chain["dir"]
            ax, ay = chain["anchor"]
            seg_angle = math.degrees(math.atan2(p2.y() - p1.y(), p2.x() - p1.x()))
            chain_angle = math.degrees(math.atan2(dy, dx))
            diff = abs(seg_angle - chain_angle) % 180.0
            diff = min(diff, 180.0 - diff)
            mid_x, mid_y = (p1.x() + p2.x()) / 2.0, (p1.y() + p2.y()) / 2.0
            perp = abs(dx * (mid_y - ay) - dy * (mid_x - ax))
            span = max(1.0, chain["hi"] - chain["lo"])
            if diff > 14.0 or perp > max(16.0, 0.05 * span):
                chain = None
        if chain is None:
            length = math.hypot(p2.x() - p1.x(), p2.y() - p1.y())
            if length < 1e-6:
                return
            dx, dy = (p2.x() - p1.x()) / length, (p2.y() - p1.y()) / length
            self.dash_chain = {
                "dir": (dx, dy), "anchor": (p1.x(), p1.y()),
                "lo": 0.0, "hi": length, "t": now,
                "ids": [line_item["id"]], "count": 1,
            }
            return
        dx, dy = chain["dir"]
        ax, ay = chain["anchor"]
        for pt in (p1, p2):
            proj = (pt.x() - ax) * dx + (pt.y() - ay) * dy
            chain["lo"] = min(chain["lo"], proj)
            chain["hi"] = max(chain["hi"], proj)
        chain["ids"].append(line_item["id"])
        chain["count"] += 1
        chain["t"] = now
        self.dash_chain = chain
        if chain["count"] >= self.DASH_MIN_COUNT:
            self.merge_dash_chain()

    def merge_dash_chain(self):
        chain = self.dash_chain
        ids = set(chain["ids"])
        self.shape_items = [s for s in self.shape_items if s["id"] not in ids]
        self.selected_ids -= ids
        dx, dy = chain["dir"]
        ax, ay = chain["anchor"]
        start = QPointF(ax + dx * chain["lo"], ay + dy * chain["lo"])
        end = QPointF(ax + dx * chain["hi"], ay + dy * chain["hi"])
        dashed = {
            "id": uuid.uuid4(), "type": "DASHED_LINE", "kind": "poly", "closed": False,
            "points": [start, end],
            "color": QColor(self.pen_color), "width": max(1, self.pen_width),
        }
        self.shape_items.append(dashed)
        chain["ids"] = [dashed["id"]]      # 后续共线短线继续延长这条虚线
        if self.whiteboard_mode:
            self.save_current_page()
        track_event("smart_dash_merged", segments=chain["count"])
        self.update()

    # --- 直线端点吸附 ---
    def line_endpoints(self, exclude_ids=frozenset()):
        points = []
        for item in self.shape_items:
            if (item.get("kind") == "poly" and not item.get("closed", True)
                    and len(item["points"]) == 2 and item["type"] in ("LINE", "DASHED_LINE")
                    and item["id"] not in exclude_ids):
                points.extend(item["points"])
        return points

    def _line_endpoint_target(self, pos, exclude_ids=frozenset()):
        best = None
        best_dist = self.LINE_SNAP_RADIUS
        for point, owner, _ in self._line_snap_candidates(exclude_ids):
            distance = math.hypot(point.x() - pos.x(), point.y() - pos.y())
            if distance < best_dist:
                best_dist = distance
                best = (QPointF(point), owner)
        return best

    def snap_to_line_endpoint(self, pos, exclude_ids=frozenset()):
        target = self._line_endpoint_target(pos, exclude_ids)
        return QPointF(target[0]) if target is not None else QPointF(pos)

    def _line_snap_candidates(self, exclude_ids=frozenset()):
        """吸附候选：(端点, 所属直线 id, 所属直线方向角)。"""
        out = []
        for item in self.shape_items:
            if (item.get("kind") == "poly" and not item.get("closed", True)
                    and len(item["points"]) == 2 and item["type"] in ("LINE", "DASHED_LINE")
                    and item["id"] not in exclude_ids):
                a, b = item["points"]
                ang = math.degrees(math.atan2(b.y() - a.y(), b.x() - a.x()))
                out.append((a, item["id"], ang))
                out.append((b, item["id"], ang))
        return out

    @staticmethod
    def _angle_diff_line(a_deg, b_deg):
        d = abs(a_deg - b_deg) % 180.0
        return min(d, 180.0 - d)

    def snap_line_pair(self, p1, p2, exclude_ids=frozenset()):
        """整条直线的端点吸附，带防焊接保护：

        - 位移不超过线长的 25%（短线不被大幅拽走）
        - 与目标线近平行（<20°）不吸——否则写等号/排线会被焊成一条
        - 两端都吸向同一条目标线（意味着重合而非连接）时整体放弃
        """
        length = math.hypot(p2.x() - p1.x(), p2.y() - p1.y())
        if length < 1e-6:
            return QPointF(p1), QPointF(p2)
        limit = min(self.LINE_SNAP_RADIUS, 0.25 * length)
        my_ang = math.degrees(math.atan2(p2.y() - p1.y(), p2.x() - p1.x()))
        candidates = self._line_snap_candidates(exclude_ids)

        def best_for(pt):
            found = None
            for target, owner, ang in candidates:
                if self._angle_diff_line(my_ang, ang) < 20.0:
                    continue
                d = math.hypot(target.x() - pt.x(), target.y() - pt.y())
                if d <= limit and (found is None or d < found[0]):
                    found = (d, target, owner)
            return found

        b1, b2 = best_for(p1), best_for(p2)
        if b1 and b2 and b1[2] == b2[2]:
            return QPointF(p1), QPointF(p2)
        return (QPointF(b1[1]) if b1 else QPointF(p1)), (QPointF(b2[1]) if b2 else QPointF(p2))

    def snap_moved_line(self):
        """拖动单条直线松手后：端点靠近其他直线端点则整条平移贴上（近平行不吸）。"""
        if len(self.selected_ids) != 1:
            return
        item = next((s for s in self.shape_items if s["id"] in self.selected_ids), None)
        if (not item or item.get("kind") != "poly" or item.get("closed", True)
                or len(item["points"]) != 2 or item["type"] not in ("LINE", "DASHED_LINE")):
            return
        p1, p2 = item["points"]
        length = math.hypot(p2.x() - p1.x(), p2.y() - p1.y())
        if length < 1e-6:
            return
        limit = min(self.LINE_SNAP_RADIUS, 0.25 * length)
        my_ang = math.degrees(math.atan2(p2.y() - p1.y(), p2.x() - p1.x()))
        best = None
        for endpoint in (p1, p2):
            for target, owner, ang in self._line_snap_candidates({item["id"]}):
                if self._angle_diff_line(my_ang, ang) < 20.0:
                    continue   # 想摆一条近平行线，不是想接上去
                d = math.hypot(target.x() - endpoint.x(), target.y() - endpoint.y())
                if d <= limit and (best is None or d < best[0]):
                    best = (d, target.x() - endpoint.x(), target.y() - endpoint.y())
        if best:
            item["points"] = [QPointF(p.x() + best[1], p.y() + best[2]) for p in item["points"]]
            self.update()

    # --- 点选命中：框选模式下单击直接选中对象 ---
    @staticmethod
    def _point_segment_dist(px, py, ax, ay, bx, by):
        dx, dy = bx - ax, by - ay
        len_sq = dx * dx + dy * dy
        if len_sq < 1e-9:
            return math.hypot(px - ax, py - ay)
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / len_sq))
        return math.hypot(px - ax - dx * t, py - ay - dy * t)

    def hit_object_at(self, pos):
        px, py = float(pos.x()), float(pos.y())
        # 与 draw_content 的 images → segments → shapes → texts 绘制顺序相反。
        # 原图保持在批注下方，点选优先命中可见的批注。
        for item in reversed(self.text_items):
            if self.text_bounds(item).contains(QPointF(pos)):
                return item["id"]
        # 容差按触控手指的落点精度放宽（TOUCH_HIT_SLOP）：细线图形在大屏上用手指点，
        # 8px 的判定几乎点不中，只能反复戳。
        for item in reversed(self.shape_items):          # 图形优先，后画的在上
            if self._shape_outline_hit(px, py, item, max(float(TOUCH_HIT_SLOP), item["width"] + 5.0)):
                return item["id"]
        for seg in reversed(self.all_segments):
            line = seg["line"]
            tol = max(float(TOUCH_HIT_SLOP), self.segment_ink_radius(seg) + 4.0)
            if self._point_segment_dist(px, py, line.p1().x(), line.p1().y(), line.p2().x(), line.p2().y()) <= tol:
                return seg["id"]
        for item in reversed(self.editable_image_items()):
            if self.image_bounds(item).contains(QPointF(pos)):
                return item["id"]
        return None

    def _shape_outline_hit(self, px, py, item, tol):
        """点 pos 是否落在图形轮廓/边线容差内（execute_erase 与点选共用，保证擦除与命中一致）。

        多边形/圆/椭圆/角等「空心轮廓」图形只接受点击真正靠近边线的情况，
        而不是落在空外接矩形内就命中——否则擦除会误删内部空白的相邻图形。
        立体图形（rect kind）是边线+辅助线的框架结构，按外接包围盒命中。
        """
        kind = item.get("kind", "rect")
        if kind == "poly":
            pts = item["points"]
            n = len(pts)
            count = n if item.get("closed", True) and n > 2 else max(0, n - 1)
            for i in range(count):
                a, b = pts[i], pts[(i + 1) % n]
                if self._point_segment_dist(px, py, a.x(), a.y(), b.x(), b.y()) <= tol:
                    return True
            return False
        if kind == "angle":
            v = item["vertex"]
            for p in (item["p1"], item["p2"]):
                if self._point_segment_dist(px, py, v.x(), v.y(), p.x(), p.y()) <= tol:
                    return True
            return False
        if kind == "circle":
            return abs(math.hypot(px - item["center"].x(), py - item["center"].y()) - item["radius"]) <= tol
        if kind == "ellipse":
            rad = math.radians(item["rotation"])
            dx, dy = px - item["center"].x(), py - item["center"].y()
            xi = dx * math.cos(rad) + dy * math.sin(rad)
            eta = -dx * math.sin(rad) + dy * math.cos(rad)
            rx, ry = max(1e-6, item["rx"]), max(1e-6, item["ry"])
            return abs(math.hypot(xi / rx, eta / ry) - 1.0) * min(rx, ry) <= tol
        # 立体图形框架：按外接包围盒命中
        return self.shape_bounds(item).contains(QPointF(px, py))

    # --- 复制 / 删除选中对象 ---
    def duplicate_selection(self):
        guard = getattr(self.panel, "classisland", None)
        if guard is not None and not guard.authorize("annotation"):
            return
        self._exclude_preserved_images_from_selection()
        if not self.selected_ids:
            return
        operation = self._begin_teaching_operation("selection.duplicated")
        sources = frozenset(self.selected_ids) if operation is not None else None
        try:
            self.push_undo()
            bounds = self.selection_bounds()
            dx, dy = bounds.width() + 14.0, 0.0
            if bounds.right() + dx > self.width() - 4:    # 右边放不下→左边→下面→上面→原地错位
                if bounds.left() - dx >= 4:
                    dx = -dx
                else:
                    dx, dy = 0.0, bounds.height() + 14.0
                    if bounds.bottom() + dy > self.height() - 4:
                        if bounds.top() - dy >= 4:
                            dy = -dy
                        else:
                            dx, dy = 14.0, 14.0   # 大对象四面都放不下：错位叠放，保证副本可见
            delta = QPointF(dx, dy)
            new_ids = set()
            stroke_map = {}
            for seg in list(self.all_segments):
                if seg["id"] in self.selected_ids:
                    if seg["id"] not in stroke_map:
                        stroke_map[seg["id"]] = uuid.uuid4()
                    line = seg["line"]
                    self.all_segments.append(clone_segment(
                        seg,
                        line=QLineF(line.x1() + dx, line.y1() + dy, line.x2() + dx, line.y2() + dy),
                        id=stroke_map[seg["id"]]))
            new_ids.update(stroke_map.values())
            for item in list(self.text_items):
                if item["id"] in self.selected_ids:
                    # 必须走 clone_text_item：{**item} 是浅拷贝，公式树会被原件和副本共用，
                    # 之后编辑副本里的公式会就地改掉原件（撤销快照里的也一起变）。
                    clone = self.clone_text_item(item)
                    clone["id"] = uuid.uuid4()
                    clone["pos"] = QPointF(item["pos"].x() + dx, item["pos"].y() + dy)
                    self.text_items.append(clone)
                    new_ids.add(clone["id"])
            for item in list(self.shape_items):
                if item["id"] in self.selected_ids:
                    clone = self.clone_shape(item)
                    clone["id"] = uuid.uuid4()
                    kind = clone.get("kind", "rect")
                    if kind == "poly":
                        clone["points"] = [QPointF(p.x() + dx, p.y() + dy) for p in clone["points"]]
                    elif kind == "angle":
                        for key in ("vertex", "p1", "p2"):
                            clone[key] = QPointF(clone[key].x() + dx, clone[key].y() + dy)
                    elif kind in ("circle", "ellipse"):
                        clone["center"] = QPointF(clone["center"].x() + dx, clone["center"].y() + dy)
                    else:
                        clone["rect"] = clone["rect"].translated(delta)
                    self.shape_items.append(clone)
                    new_ids.add(clone["id"])
            for item in list(self.image_items):
                if item["id"] in self.selected_ids:
                    clone = self.clone_image(item)
                    clone["id"] = uuid.uuid4()
                    clone["pos"] = QPointF(clone["pos"].x() + dx, clone["pos"].y() + dy)
                    self.image_items.append(clone)
                    new_ids.add(clone["id"])
            self.selected_ids = new_ids
            if self.whiteboard_mode:
                self.save_current_page()
            if self.panel:
                self.panel.sync_selection_controls()
                self.panel.position_selection_panel(self.selection_bounds())
            track_event("selection_duplicated", count=len(new_ids))
            self.update()
            if operation is not None:
                alive = {item["id"] for items in (self.all_segments, self.text_items,
                         self.shape_items, self.image_items) for item in items}
                created = new_ids & alive
                if created:
                    self._emit_teaching_result(operation, "selection.duplicated", {
                        "count": len(created), "preserved": len(sources & alive),
                        "selected_new": len(created & self.selected_ids)})
        finally:
            self._discard_teaching_operation(operation)

    def delete_selection(self):
        guard = getattr(self.panel, "classisland", None)
        if guard is not None and not guard.authorize("annotation"):
            return
        self._exclude_preserved_images_from_selection()
        if not self.selected_ids:
            return
        operation = self._begin_teaching_operation("selection.deleted")
        targets = ({item["id"] for items in (self.all_segments, self.text_items,
                    self.shape_items, self.image_items) for item in items} & self.selected_ids
                   if operation is not None else None)
        try:
            self.push_undo()
            self.all_segments = [s for s in self.all_segments if s["id"] not in self.selected_ids]
            self.text_items = [t for t in self.text_items if t["id"] not in self.selected_ids]
            self.shape_items = [s for s in self.shape_items if s["id"] not in self.selected_ids]
            self.image_items = [i for i in self.image_items if i["id"] not in self.selected_ids]
            count = len(self.selected_ids)
            self.selected_ids = set()
            if self.whiteboard_mode:
                self.save_current_page()
            if self.panel:
                self.panel.sync_selection_controls()
                self.panel.position_selection_panel(QRectF())
            track_event("selection_deleted", count=count)
            self.update()
            if operation is not None:
                alive = {item["id"] for items in (self.all_segments, self.text_items,
                         self.shape_items, self.image_items) for item in items}
                removed = targets - alive
                if removed:
                    self._emit_teaching_result(operation, "selection.deleted", {
                        "count": len(removed),
                        "remaining_ids": ",".join(sorted(map(str, alive))) if len(alive) <= 32 else None})
        finally:
            self._discard_teaching_operation(operation)

    def single_flat_shape(self):
        """「⋯」按钮可用条件：恰好选中一个平面图形。"""
        if len(self.selected_ids) != 1:
            return None
        sid = next(iter(self.selected_ids))
        item = next((s for s in self.shape_items if s["id"] == sid), None)
        if item and item["type"] in self.FLAT_TYPES:
            return item
        return None

    # --- 「⋯」几何构造：每类图形的常用操作 ---
    def _aux_line(self, src, a, b, dashed=True):
        return {"id": uuid.uuid4(), "type": "DASHED_LINE" if dashed else "LINE", "kind": "poly",
                "closed": False, "points": [QPointF(a[0], a[1]), QPointF(b[0], b[1])],
                "color": QColor(src["color"]), "width": max(1, src["width"])}

    def _aux_circle(self, src, center, radius):
        return {"id": uuid.uuid4(), "type": "CIRCLE", "kind": "circle",
                "center": QPointF(center[0], center[1]), "radius": max(2.0, radius),
                "color": QColor(src["color"]), "width": max(1, src["width"])}

    def _aux_poly(self, src, pts, dashed=False, type_=None):
        return {"id": uuid.uuid4(), "type": type_ or ("DASHED_LINE" if dashed else "LINE"), "kind": "poly",
                "closed": True, "points": [QPointF(p[0], p[1]) for p in pts],
                "color": QColor(src["color"]), "width": max(1, src["width"])}

    def _aux_cross(self, src, center, size=7.0):
        cx, cy = center
        return [self._aux_line(src, (cx - size, cy), (cx + size, cy), dashed=False),
                self._aux_line(src, (cx, cy - size), (cx, cy + size), dashed=False)]

    # 值是 i18n key，取用时再翻译，避免把中文钉死在数据表里。
    SHAPE_OPS = {
        "TRIANGLE": [("circumcircle", "op_circumcircle"), ("incircle", "op_incircle"), ("medians", "op_medians"),
                     ("altitudes", "op_altitudes"), ("midsegment", "op_midsegment")],
        "RECT": [("diagonals", "op_diagonals"), ("circumcircle", "op_circumcircle"), ("incircle", "op_incircle"), ("center", "op_center")],
        "PARALLELOGRAM": [("diagonals", "op_diagonals"), ("center", "op_center")],
        "TRAPEZOID": [("diagonals", "op_diagonals"), ("height", "op_height")],
        "DIAMOND": [("diagonals", "op_diagonals"), ("incircle", "op_incircle"), ("center", "op_center")],
        "CIRCLE": [("diameter", "op_diameter"), ("radius", "op_radius"), ("inscribed_square", "op_inscribed_square"),
                   ("circumscribed_square", "op_circumscribed_square"), ("inscribed_triangle", "op_inscribed_triangle")],
        "ELLIPSE": [("axes", "op_axes"), ("foci", "op_foci")],
        "LINE": [("midpoint", "op_midpoint"), ("perp_bisector", "op_perp_bisector")],
        "DASHED_LINE": [("midpoint", "op_midpoint"), ("perp_bisector", "op_perp_bisector")],
    }

    def shape_op_list(self, item):
        """返回 [(操作key, 已翻译的菜单文字)]。"""
        return [(key, tr(label_key)) for key, label_key in self.SHAPE_OPS.get(item["type"], [])]

    def apply_shape_op(self, item, op):
        with teaching_document_operation(self.panel, "shape.constructed") as (events, operation):
            before = frozenset(shape["id"] for shape in self.shape_items) if operation is not None else None
            new_items = self._make_op_items(item, op)
            if not new_items:
                return
            self.push_undo()
            for aux in new_items:
                self.add_shape_item(aux, select=False)
            track_event("shape_op", shape_type=item["type"], op=op)
            if events is not None and operation is not None:
                added = [shape for shape in self.shape_items if shape["id"] not in before]
                if added and item in self.shape_items:
                    events.emit_result(operation, "shape.constructed", "success", {
                        "operation": op, "source_type": item["type"], "added": len(added)})

    def _make_op_items(self, item, op):
        try:
            return self._make_op_items_unsafe(item, op) or []
        except Exception as exc:
            track_event("shape_op_failed", op=op, **error_metadata(exc))
            return []

    def _make_op_items_unsafe(self, item, op):
        kind = item.get("kind", "rect")
        # 只有多边形才有顶点表；旧版本/外部文件里 RECT 可能是 kind="rect"，
        # 那时 pts 必须是空表而不是未定义（否则整个函数 UnboundLocalError，
        # 被 _make_op_items 吞掉后「⋯」菜单点了毫无反应且只留一条失败埋点）。
        pts = [(p.x(), p.y()) for p in item["points"]] if kind == "poly" else []
        if item["type"] == "TRIANGLE":
            if len(pts) < 3:
                return []
            a, b, c = pts[0], pts[1], pts[2]
            if op == "circumcircle":
                d = 2.0 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
                if abs(d) < 1e-9:
                    return []
                ux = ((a[0] ** 2 + a[1] ** 2) * (b[1] - c[1]) + (b[0] ** 2 + b[1] ** 2) * (c[1] - a[1])
                      + (c[0] ** 2 + c[1] ** 2) * (a[1] - b[1])) / d
                uy = ((a[0] ** 2 + a[1] ** 2) * (c[0] - b[0]) + (b[0] ** 2 + b[1] ** 2) * (a[0] - c[0])
                      + (c[0] ** 2 + c[1] ** 2) * (b[0] - a[0])) / d
                return [self._aux_circle(item, (ux, uy), math.hypot(a[0] - ux, a[1] - uy))]
            if op == "incircle":
                la = math.hypot(b[0] - c[0], b[1] - c[1])
                lb = math.hypot(a[0] - c[0], a[1] - c[1])
                lc = math.hypot(a[0] - b[0], a[1] - b[1])
                perimeter = la + lb + lc
                if perimeter < 1e-9:
                    return []
                ix = (la * a[0] + lb * b[0] + lc * c[0]) / perimeter
                iy = (la * a[1] + lb * b[1] + lc * c[1]) / perimeter
                area = abs((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])) / 2.0
                return [self._aux_circle(item, (ix, iy), 2.0 * area / perimeter)]
            if op == "medians":
                out = []
                for i in range(3):
                    v = pts[i]
                    o1, o2 = pts[(i + 1) % 3], pts[(i + 2) % 3]
                    mid = ((o1[0] + o2[0]) / 2, (o1[1] + o2[1]) / 2)
                    out.append(self._aux_line(item, v, mid))
                return out
            if op == "altitudes":
                out = []
                for i in range(3):
                    v = pts[i]
                    o1, o2 = pts[(i + 1) % 3], pts[(i + 2) % 3]
                    dx, dy = o2[0] - o1[0], o2[1] - o1[1]
                    len_sq = dx * dx + dy * dy
                    if len_sq < 1e-9:
                        continue
                    t = ((v[0] - o1[0]) * dx + (v[1] - o1[1]) * dy) / len_sq
                    foot = (o1[0] + dx * t, o1[1] + dy * t)
                    out.append(self._aux_line(item, v, foot))
                return out
            if op == "midsegment":
                mids = [((pts[i][0] + pts[(i + 1) % 3][0]) / 2, (pts[i][1] + pts[(i + 1) % 3][1]) / 2) for i in range(3)]
                return [self._aux_poly(item, mids, type_="DASHED_LINE")]
        if item["type"] in ("RECT", "PARALLELOGRAM", "TRAPEZOID", "DIAMOND"):
            if len(pts) < 4:
                return []
            cx = sum(p[0] for p in pts) / 4.0
            cy = sum(p[1] for p in pts) / 4.0
            if op == "diagonals":
                return [self._aux_line(item, pts[0], pts[2]), self._aux_line(item, pts[1], pts[3])]
            if op == "center":
                return self._aux_cross(item, (cx, cy))
            if op == "circumcircle":     # 矩形：过四顶点
                return [self._aux_circle(item, (cx, cy), math.hypot(pts[0][0] - cx, pts[0][1] - cy))]
            if op == "incircle":
                if item["type"] == "DIAMOND":
                    side = math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
                    d1 = math.hypot(pts[2][0] - pts[0][0], pts[2][1] - pts[0][1])
                    d2 = math.hypot(pts[3][0] - pts[1][0], pts[3][1] - pts[1][1])
                    if side < 1e-9:
                        return []
                    return [self._aux_circle(item, (cx, cy), (d1 * d2 / 4.0) / side)]
                l0 = math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
                l1 = math.hypot(pts[2][0] - pts[1][0], pts[2][1] - pts[1][1])
                return [self._aux_circle(item, (cx, cy), min(l0, l1) / 2.0)]
            if op == "height":           # 梯形：从上底中点向下底所在直线作垂线
                top_mid = ((pts[2][0] + pts[3][0]) / 2, (pts[2][1] + pts[3][1]) / 2)
                dx, dy = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
                len_sq = dx * dx + dy * dy
                if len_sq < 1e-9:
                    return []
                t = ((top_mid[0] - pts[0][0]) * dx + (top_mid[1] - pts[0][1]) * dy) / len_sq
                foot = (pts[0][0] + dx * t, pts[0][1] + dy * t)
                return [self._aux_line(item, top_mid, foot)]
        if item["type"] == "CIRCLE":
            c = (item["center"].x(), item["center"].y())
            r = item["radius"]
            if op == "diameter":
                return [self._aux_line(item, (c[0] - r, c[1]), (c[0] + r, c[1]), dashed=False)]
            if op == "radius":
                return [self._aux_line(item, c, (c[0] + r, c[1]), dashed=False)]
            if op == "inscribed_square":
                corners = [(c[0] + r * math.cos(math.radians(deg)), c[1] + r * math.sin(math.radians(deg)))
                           for deg in (45, 135, 225, 315)]
                return [self._aux_poly(item, corners)]
            if op == "circumscribed_square":
                return [self._aux_poly(item, [(c[0] - r, c[1] - r), (c[0] + r, c[1] - r),
                                              (c[0] + r, c[1] + r), (c[0] - r, c[1] + r)])]
            if op == "inscribed_triangle":
                corners = [(c[0] + r * math.cos(math.radians(deg)), c[1] + r * math.sin(math.radians(deg)))
                           for deg in (-90, 30, 150)]
                return [self._aux_poly(item, corners)]
        if item["type"] == "ELLIPSE":
            c = (item["center"].x(), item["center"].y())
            rad = math.radians(item["rotation"])
            u = (math.cos(rad), math.sin(rad))
            v = (-u[1], u[0])
            rx, ry = item["rx"], item["ry"]
            if op == "axes":
                return [self._aux_line(item, (c[0] - u[0] * rx, c[1] - u[1] * rx), (c[0] + u[0] * rx, c[1] + u[1] * rx)),
                        self._aux_line(item, (c[0] - v[0] * ry, c[1] - v[1] * ry), (c[0] + v[0] * ry, c[1] + v[1] * ry))]
            if op == "foci":
                if abs(rx - ry) < 1e-6:
                    return self._aux_cross(item, c)
                focus = math.sqrt(abs(rx * rx - ry * ry))
                axis = u if rx >= ry else v
                out = []
                for sign in (1, -1):
                    out.extend(self._aux_cross(item, (c[0] + axis[0] * focus * sign, c[1] + axis[1] * focus * sign), size=5))
                return out
        if item["type"] in ("LINE", "DASHED_LINE") and kind == "poly" and len(item["points"]) == 2:
            a, b = pts[0], pts[1]
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            if op == "midpoint":
                return self._aux_cross(item, mid)
            if op == "perp_bisector":
                length = math.hypot(b[0] - a[0], b[1] - a[1])
                if length < 1e-9:
                    return []
                nx, ny = -(b[1] - a[1]) / length, (b[0] - a[0]) / length
                half = max(30.0, length * 0.4)
                return [self._aux_line(item, (mid[0] - nx * half, mid[1] - ny * half),
                                       (mid[0] + nx * half, mid[1] + ny * half))]
        return []

    # --- 角：角度调整与角平分线 ---
    def adjust_angle_item(self, item, delta=None, target=None):
        a1, span = self.angle_span(item)
        magnitude = abs(span)
        sign = 1.0 if span >= 0 else -1.0
        new_mag = max(5.0, min(175.0, (magnitude + delta) if delta is not None else float(target)))
        if abs(new_mag - magnitude) < 0.01:
            return
        self.push_undo(coalesce_key=f"angle_{item['id']}")
        v = item["vertex"]
        ray_len = math.hypot(item["p2"].x() - v.x(), item["p2"].y() - v.y())
        new_angle = math.radians(a1 + sign * new_mag)
        item["p2"] = QPointF(v.x() + ray_len * math.cos(new_angle), v.y() - ray_len * math.sin(new_angle))
        # Coalesced undo may skip push_undo; every visible angle edit still needs
        # its own persistence/thumbnail revision after changing the geometry.
        self.mark_content_changed(strokes_changed=False)
        if self.whiteboard_mode:
            self.save_current_page()
        track_event("angle_adjusted", degrees=round(new_mag))
        self.update()

    def angle_bisector_item(self, item):
        v = item["vertex"]
        a1, span = self.angle_span(item)
        mid = math.radians(a1 + span / 2.0)
        length = min(math.hypot(item["p1"].x() - v.x(), item["p1"].y() - v.y()),
                     math.hypot(item["p2"].x() - v.x(), item["p2"].y() - v.y()))
        end = (v.x() + length * math.cos(mid), v.y() - length * math.sin(mid))
        self.push_undo()
        self.add_shape_item(self._aux_line(item, (v.x(), v.y()), end), select=False)
        track_event("shape_op", shape_type="ANGLE", op="bisector")

    def capture_selection_state(self):
        self._exclude_preserved_images_from_selection()
        return {
            "segments": [
                {
                    "index": i,
                    "line": QLineF(seg["line"]),
                    "pen": QPen(seg["pen"]),
                    "nib": seg.get("nib"),
                    "ink": seg.get("ink"),
                }
                for i, seg in enumerate(self.all_segments)
                if seg["id"] in self.selected_ids
            ],
            "texts": [
                {
                    "index": i,
                    "pos": QPointF(item["pos"]),
                    "scale": item["scale"],
                    "rotation": item["rotation"],
                    "size": item["size"],
                    "width": item["width"],
                    "color": QColor(item["color"]),
                }
                for i, item in enumerate(self.text_items)
                if item["id"] in self.selected_ids
            ],
            "shapes": [
                {"index": i, "item": self.clone_shape(item)}
                for i, item in enumerate(self.shape_items)
                if item["id"] in self.selected_ids
            ],
        }

    def restore_selection_state(self, state):
        self._stroke_geometry_cache.invalidate()
        for saved in state["segments"]:
            self.all_segments[saved["index"]]["line"] = QLineF(saved["line"])
            self.all_segments[saved["index"]]["pen"] = QPen(saved["pen"])
            if saved.get("nib") is not None:
                self.all_segments[saved["index"]]["nib"] = saved["nib"]
            if saved.get("ink") is not None:
                self.all_segments[saved["index"]]["ink"] = saved["ink"]
        for saved in state["texts"]:
            item = self.text_items[saved["index"]]
            item["pos"] = QPointF(saved["pos"])
            item["scale"] = saved["scale"]
            item["rotation"] = saved["rotation"]
            item["size"] = saved["size"]
            item["width"] = saved["width"]
            item["color"] = QColor(saved["color"])
        for saved in state.get("shapes", []):
            # 重新克隆，避免拖动过程中的原地修改污染保存的原始状态
            self.shape_items[saved["index"]] = self.clone_shape(saved["item"])

    def move_selection(self, delta):
        self._exclude_preserved_images_from_selection()
        if not self.selected_ids:
            return
        for seg in self.all_segments:
            if seg["id"] in self.selected_ids:
                line = seg["line"]
                seg["line"] = QLineF(
                    line.x1() + delta.x(), line.y1() + delta.y(),
                    line.x2() + delta.x(), line.y2() + delta.y(),
                )
        for item in self.text_items:
            if item["id"] in self.selected_ids:
                item["pos"] = QPointF(item["pos"].x() + delta.x(), item["pos"].y() + delta.y())
        for item in self.image_items:
            if item["id"] in self.selected_ids:
                item["pos"] = QPointF(item["pos"].x() + delta.x(), item["pos"].y() + delta.y())
        for item in self.shape_items:
            if item["id"] in self.selected_ids:
                kind = item.get("kind", "rect")
                if kind == "poly":
                    item["points"] = [QPointF(p.x() + delta.x(), p.y() + delta.y()) for p in item["points"]]
                elif kind == "angle":
                    for key in ("vertex", "p1", "p2"):
                        item[key] = QPointF(item[key].x() + delta.x(), item[key].y() + delta.y())
                elif kind in ("circle", "ellipse"):
                    item["center"] = QPointF(item["center"].x() + delta.x(), item["center"].y() + delta.y())
                else:
                    item["rect"] = item["rect"].translated(delta)
        self.mark_content_changed()

    def scale_selection(self, factor, emit_event=True):
        self._exclude_preserved_images_from_selection()
        if not self.selected_ids:
            return
        center = self.selection_bounds().center()
        for seg in self.all_segments:
            if seg["id"] in self.selected_ids:
                p1 = self.transformed_point(seg["line"].p1(), center, scale=factor)
                p2 = self.transformed_point(seg["line"].p2(), center, scale=factor)
                seg["line"] = QLineF(p1.x(), p1.y(), p2.x(), p2.y())
                pen = QPen(seg["pen"])
                if seg.get("style") or "ink" in seg:
                    # 钢笔/毛笔的宽度本来就是小数渐变，取整会把收笔的尖锋磨平
                    pen.setWidthF(max(0.5, pen.widthF() * factor))
                else:
                    pen.setWidth(max(1, round(pen.width() * factor)))
                seg["pen"] = pen
                if "ink" in seg:
                    seg["ink"] = tuple(max(.1, w * factor) for w in seg["ink"])
                    pen.setWidthF(max(seg["ink"]))
        for item in self.text_items:
            if item["id"] in self.selected_ids:
                item["pos"] = self.transformed_point(item["pos"], center, scale=factor)
                item["scale"] = max(0.2, item["scale"] * factor)
        for item in self.image_items:
            if item["id"] in self.selected_ids:
                item["pos"] = self.transformed_point(item["pos"], center, scale=factor)
                item["size"] = QSizeF(max(1.0, item["size"].width() * factor),
                                      max(1.0, item["size"].height() * factor))
        for item in self.shape_items:
            if item["id"] in self.selected_ids:
                kind = item.get("kind", "rect")
                if kind == "poly":
                    item["points"] = [self.transformed_point(p, center, scale=factor) for p in item["points"]]
                elif kind == "angle":
                    for key in ("vertex", "p1", "p2"):
                        item[key] = self.transformed_point(item[key], center, scale=factor)
                elif kind == "circle":
                    item["center"] = self.transformed_point(item["center"], center, scale=factor)
                    item["radius"] = item["radius"] * factor
                elif kind == "ellipse":
                    item["center"] = self.transformed_point(item["center"], center, scale=factor)
                    item["rx"] = item["rx"] * factor
                    item["ry"] = item["ry"] * factor
                else:
                    rect = item["rect"]
                    top_left = self.transformed_point(rect.topLeft(), center, scale=factor)
                    bottom_right = self.transformed_point(rect.bottomRight(), center, scale=factor)
                    item["rect"] = QRectF(top_left, bottom_right)
                item["width"] = max(1, round(item["width"] * factor))
        if emit_event:
            track_event("selection_scaled", factor=factor, count=len(self.selected_ids))
        self.mark_content_changed()

    def rotate_selection(self, degrees, emit_event=True):
        self._exclude_preserved_images_from_selection()
        if not self.selected_ids:
            return
        center = self.selection_bounds().center()
        for seg in self.all_segments:
            if seg["id"] in self.selected_ids:
                p1 = self.transformed_point(seg["line"].p1(), center, rotation=degrees)
                p2 = self.transformed_point(seg["line"].p2(), center, rotation=degrees)
                seg["line"] = QLineF(p1.x(), p1.y(), p2.x(), p2.y())
                if seg.get("nib") is not None:
                    # 书法笔的笔尖角度跟着转，否则旋转后粗细分布是错的（横画变竖画的粗细）
                    seg["nib"] = (seg["nib"] + degrees) % 360.0
        for item in self.text_items:
            if item["id"] in self.selected_ids:
                item["pos"] = self.transformed_point(item["pos"], center, rotation=degrees)
                item["rotation"] = (item["rotation"] + degrees) % 360
        for item in self.image_items:
            if item["id"] in self.selected_ids:
                item["pos"] = self.transformed_point(item["pos"], center, rotation=degrees)
                item["rotation"] = (item["rotation"] + degrees) % 360
        for item in self.shape_items:
            if item["id"] in self.selected_ids:
                kind = item.get("kind", "rect")
                if kind == "poly":
                    item["points"] = [self.transformed_point(p, center, rotation=degrees) for p in item["points"]]
                elif kind == "angle":
                    for key in ("vertex", "p1", "p2"):
                        item[key] = self.transformed_point(item[key], center, rotation=degrees)
                elif kind == "circle":
                    item["center"] = self.transformed_point(item["center"], center, rotation=degrees)
                elif kind == "ellipse":
                    item["center"] = self.transformed_point(item["center"], center, rotation=degrees)
                    item["rotation"] = (item["rotation"] + degrees) % 360
                else:
                    item["rect"].moveCenter(self.transformed_point(item["rect"].center(), center, rotation=degrees))
                    item["rotation"] = (item["rotation"] + degrees) % 360
        if emit_event:
            track_event("selection_rotated", degrees=degrees, count=len(self.selected_ids))
        self.mark_content_changed()

    @teaching_text_format('color')
    def apply_selection_color(self, color):
        if not self.selected_ids:
            return
        self.push_undo()
        for seg in self.all_segments:
            if seg["id"] in self.selected_ids:
                pen = QPen(seg["pen"])
                new_color = QColor(color)
                if seg.get("marker"):
                    new_color.setAlpha(pen.color().alpha())   # 荧光笔改色时保留原透明度
                pen.setColor(new_color)
                seg["pen"] = pen
        for item in self.text_items:
            if item["id"] in self.selected_ids:
                item["color"] = QColor(color)
        for item in self.shape_items:
            if item["id"] in self.selected_ids:
                item["color"] = QColor(color)
        self.mark_content_changed()

    @teaching_text_format('size')
    def apply_selection_width(self, width):
        if not self.selected_ids:
            return
        self.push_undo(coalesce_key="selection_width")
        ink_widths = {}
        for seg in self.all_segments:
            if seg["id"] in self.selected_ids and "ink" in seg:
                ink_widths[seg["id"]] = max(ink_widths.get(seg["id"], .1), *seg["ink"])
        for seg in self.all_segments:
            if seg["id"] in self.selected_ids:
                pen = QPen(seg["pen"])
                if "ink" in seg:
                    factor = max(1, width) / ink_widths[seg["id"]]
                    seg["ink"] = tuple(max(.1, w * factor) for w in seg["ink"])
                    pen.setWidthF(max(seg["ink"]))
                else:
                    pen.setWidth(max(1, width))
                seg["pen"] = pen
        for item in self.text_items:
            if item["id"] in self.selected_ids:
                item["width"] = max(1, width)
                item["size"] = max(8, width * 6)
                # 粗细同时改字号和笔画溢出：换行宽度和所需行数都跟着变，必须重排一次，
                # 否则调粗之后文字会直接冲出原来的框。
                self.fit_text_box(item)
        for item in self.shape_items:
            if item["id"] in self.selected_ids:
                item["width"] = max(1, width)
        self.mark_content_changed()

    def marker_pen(self):
        color = QColor(self.marker_color)
        color.setAlpha(max(10, min(255, self.marker_alpha)))
        return QPen(color, max(1, self.marker_width), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)

    def refresh_speed_scale(self):
        """刷新屏幕像素/毫米缓存。校准过的直尺值优先，否则按 DPI 估算。

        【不要放在落笔路径上】。current_screen_calibration() 要查屏幕对象、算
        screen_key、查校准字典——把它放进 _begin_stroke 之后，触控注入测试里那个
        「合成鼠标笔画」竞态的复现率从 1/8 升到 5/8：落笔多出来的这点开销足以让
        Windows 补发的鼠标消息更容易抢在触控帧之前到达。

        改为只在屏幕/校准真的变了的时候调用。一笔之内屏幕不会换，缓存值足够。
        """
        try:
            _key, px_per_mm, _calibrated = self.current_screen_calibration()
            if px_per_mm and px_per_mm > 0.1:
                self._speed_px_per_mm = float(px_per_mm)
        except Exception:
            pass        # 取不到就沿用上一次的值，速度映射降级但不影响落墨

    def _track_stroke_speed(self, pos):
        """更新这一笔的平滑笔速（mm/s）。

        「慢＝粗」和停笔定形会正面打架：停笔那 650ms 里用户被迫按住不动盯着进度环，
        而手的生理抖动（实测 1~2px）会被读成「极慢」，把笔尖涨成一个墨疙瘩——12px
        笔宽实测涨到 16px，正好糊在用户盯着的那个点上。

        判据用【相对锚点的净位移】而不是逐事件位移：手抖是在原地来回，离锚点一直
        很近；慢写会持续离开锚点。这样与智能识别开关无关——_hold_active 只在识别
        开启时才为真，而用户在识别关掉时照样会按住不动。
        """
        now = self._ink_timestamp if self._ink_timestamp is not None else time.perf_counter()
        anchor = self._speed_anchor
        if anchor is None:
            # 这一笔的第一个采样：立锚点、记时刻，还没有速度可算
            self._speed_anchor = QPointF(pos)
            self._speed_at = now
            return
        travelled = math.hypot(pos.x() - anchor.x(), pos.y() - anchor.y())
        if travelled < self.SPEED_ANCHOR_SLOP_PX:
            return          # 在锚点附近抖动：冻住速度，别把宽度吹起来
        previous_at = self._speed_at
        self._speed_anchor = QPointF(pos)
        self._speed_at = now
        if previous_at is None:
            return
        elapsed = now - previous_at
        distance_mm = travelled / self._speed_px_per_mm
        if elapsed <= 1e-4 or distance_mm < self.SPEED_STILL_MM:
            return
        sample = distance_mm / elapsed
        if self._speed_mm_s is None:
            self._speed_mm_s = sample
        else:
            a = self.SPEED_EMA_ALPHA
            self._speed_mm_s = a * sample + (1.0 - a) * self._speed_mm_s

    def _speed_width_factor(self):
        """笔速→宽度系数。速度越快越细，与真笔一致。"""
        speed = self._speed_mm_s
        if speed is None:
            return 1.0          # 还没测到速度，按参考手速走
        factor = self.SPEED_REF_MM_S / max(1.0, speed)
        return max(self.SPEED_WIDTH_MIN, min(self.SPEED_WIDTH_MAX, factor))

    def _damp_width(self, width):
        """限制相邻段的宽度跳变，避免线条呈串珠状。"""
        previous = self._last_seg_width
        if previous is not None:
            step = max(1.0, previous * self.SPEED_WIDTH_STEP)
            width = max(previous - step, min(previous + step, width))
        width = max(1, int(round(width)))
        self._last_seg_width = float(width)
        return width

    def add_smooth_segments(self, pos):
        if self._live_ink is not None:
            self._add_live_ink(pos)
            return
        if self.last_point is None:
            self.last_point = pos
            return
        is_marker = self.draw_state == "MARKER"
        style = "pen" if is_marker else self._stroke_style
        base_width = self.marker_width if is_marker else self.pen_width
        dx = pos.x() - self.last_point.x()
        dy = pos.y() - self.last_point.y()
        distance = math.hypot(dx, dy)
        # 每个输入事件测一次速：同一事件内插值出的各小段共享同一笔速。
        if not is_marker:
            self._track_stroke_speed(pos)
        spacing = base_width * (0.18 if is_marker else 0.35)
        steps = max(1, int(distance / max(2, spacing)))
        previous = self.last_point
        for step in range(1, steps + 1):
            t = step / steps
            point = QPointF(self.last_point.x() + dx * t, self.last_point.y() + dy * t)
            if point != previous:
                if is_marker:
                    # 荧光笔宽度恒定，不受压感和起笔渐变影响
                    pen = self.marker_pen()
                    width = pen.width()
                elif style != "pen":
                    self._stroke_length += math.hypot(point.x() - previous.x(), point.y() - previous.y())
                    width = self._style_width(style, dx, dy)
                    pen = QPen(self._style_color(style), 1, Qt.PenStyle.SolidLine,
                               Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
                    pen.setWidthF(width)
                else:
                    if self.speed_width_enabled:
                        pressure = max(0.08, min(1.0, self.current_pressure))
                        speed = self._speed_width_factor()
                        width = self._damp_width(self.pen_width * pressure * speed)
                    else:
                        # 关闭速度影响时，用户选择的笔宽是唯一来源：不叠加
                        # 压感、速度系数或相邻段阻尼，保证整笔严格恒定。
                        width = int(round(max(1, self.pen_width)))
                    pen = QPen(self.pen_color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
                line = QLineF(previous.x(), previous.y(), point.x(), point.y())
                seg = {"line": line, "pen": pen, "id": self.current_stroke_id, "marker": is_marker}
                if style != "pen":
                    seg["style"] = style
                    seg["options"] = dict(self._stroke_options)
                    if style == "calligraphy":
                        seg["nib"] = float(self.calligraphy_angle)
                self.all_segments.append(seg)
                self.current_stroke_segments.append(seg)
                self.current_stroke_widths.append(width)
                previous = point
        self.last_point = pos

    def _append_live_segment(self, start, end, w0, w1):
        pen = QPen(self.pen_color, 1, Qt.PenStyle.SolidLine,
                   Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        pen.setWidthF(max(w0, w1))
        segment = {"line": QLineF(start, end), "pen": pen, "id": self.current_stroke_id,
                   "marker": False, "ink": (w0, w1)}
        if self._stroke_style != "pen":
            segment.update(style=self._stroke_style, options=dict(self._stroke_options))
        self.all_segments.append(segment)
        self.current_stroke_segments.append(segment)
        self.current_stroke_widths.append(pen.widthF())
        return segment

    def _add_live_ink(self, pos):
        live = self._live_ink
        timestamp = self._ink_timestamp
        if timestamp is None:
            timestamp = time.perf_counter()
        samples = live.add(pos, self.current_pressure, timestamp)
        if not samples:
            self.last_point = pos
            return
        # A flick can narrow an already visible shoulder. Invalidate its old
        # footprint too, including any old/new join at the stable boundary.
        old = self.ink_dirty_rect(item[0] for item in live.tail)
        for x0, y0, x1, y1, w0, w1, start, end in samples:
            segment = self._append_live_segment(QPointF(x0, y0), QPointF(x1, y1), w0, w1)
            live.tail.append((segment, w0, w1, start, end))
        changed = []
        for segment, w0, w1, start, end in live.tail:
            widths = (live.tip_width(w0, start), live.tip_width(w1, end))
            segment["ink"] = widths
            segment["pen"].setWidthF(max(widths))
            changed.append(segment)
        while live.tail and live.tail[0][4] < live.length - live.taper:
            live.tail.popleft()
        cache = self._stroke_geometry_cache
        if cache.source is self.all_segments:
            cache.refresh_ink(self.all_segments, changed, GROUPED_STYLES, self.segment_ink_radius)
        dirty = old.united(self.ink_dirty_rect(changed))
        if not dirty.isEmpty():
            self.update(dirty.toAlignedRect())
        self._stroke_length = live.length
        self.last_point = pos

    def ink_dirty_rect(self, segments, previous_mouse=None):
        """Only new/finished ink and old/new marker cursor can have changed."""
        left, top, right, bottom = math.inf, math.inf, -math.inf, -math.inf
        for segment in segments:
            line = segment["line"]
            margin = self.segment_ink_radius(segment) + 2.0
            x1, y1, x2, y2 = line.x1(), line.y1(), line.x2(), line.y2()
            left, top = min(left, x1-margin, x2-margin), min(top, y1-margin, y2-margin)
            right, bottom = max(right, x1+margin, x2+margin), max(bottom, y1+margin, y2+margin)
        area = QRectF(left, top, right-left, bottom-top) if left != math.inf else QRectF()
        if self.draw_state == "MARKER":
            reach = max(3.0, float(self.marker_width)/2.0) + 3.0
            for point in (previous_mouse, self.mouse_pos):
                if point is not None:
                    area = area.united(QRectF(point.x()-reach, point.y()-reach, reach*2, reach*2))
        return area

    def repaint_ink(self, segments, previous_mouse=None):
        area = self.ink_dirty_rect(segments, previous_mouse)
        if not area.isEmpty():
            self.update(area.toAlignedRect())

    # --- 笔形：宽度、颜色、收笔 ---
    TAPER_START_FACTOR = 0.35     # 钢笔/毛笔起笔从笔宽的 35% 渐粗

    def _style_width(self, style, dx=0, dy=1):
        base = float(max(1, self.pen_width))
        if style in ("fountain", "brush"):
            pressure = 1.0 - (1.0 - max(0.08, min(1.0, self.current_pressure))) * self._stroke_options.get("pressure", 100) / 100.0
            speed = self._speed_width_factor()
            if style == "fountain":
                # 固定斜尖：沿笔尖方向为细线，横过笔尖为粗线；鼠标无压感也清晰可见。
                direction = math.atan2(dy, dx)
                base *= 0.35 + 1.45 * abs(math.sin(direction - math.pi / 4))
            if style == "brush":
                speed = speed ** 1.8          # 毛笔对速度更敏感：快写出飞白般的细锋
                base *= 1.7
            taper_scale = self._stroke_options.get("taper", 100) / 100.0
            ramp_len = max(0.1, max(8.0, base * 3.0) * taper_scale)
            ramp = 1.0 if taper_scale == 0 else min(1.0, self.TAPER_START_FACTOR + (1 - self.TAPER_START_FACTOR) * self._stroke_length / ramp_len)
            target = base * pressure * speed * ramp
            previous = self._last_seg_width
            if previous is not None:
                step = max(0.6, previous * self.SPEED_WIDTH_STEP)
                target = max(previous - step, min(previous + step, target))
            target = max(0.8, target)
            self._last_seg_width = target
            return round(target, 2)
        if style == "pencil":
            return max(1.0, base * 0.6)
        if style in ("crayon", "chalk"):
            return base * 1.7 + 2.0
        return base

    def _style_color(self, style):
        if style == "rainbow":
            hue = int(self._stroke_hue + self._stroke_length * self._stroke_options.get("hue_speed", 55) / 100.0) % 360
            return QColor.fromHsv(hue, round(self._stroke_options.get("saturation", 88) * 2.55), 255)
        return QColor(self.pen_color)

    def _finish_stroke_style(self, stroke_id):
        """实时笔锋已在移动中完成；抬笔只给箭头笔补上箭头。"""
        style = self._stroke_style
        if style != "arrow":
            return
        segments = self.current_stroke_segments
        if not segments or segments[0]["id"] != stroke_id:
            segments = [s for s in self.all_segments if s["id"] == stroke_id]
        if not segments:
            return
        # 箭头：方向取末端往回约 3 倍笔宽处，避免最后一两个像素的抖动把箭头拧歪
        last = segments[-1]
        tip = QPointF(last["line"].p2())
        width = last["pen"].widthF()
        back_len = max(12.0, width * 3.0)
        tail = None
        travelled = 0.0
        for seg in reversed(segments):
            line = seg["line"]
            travelled += math.hypot(line.dx(), line.dy())
            tail = QPointF(line.p1())
            if travelled >= back_len:
                break
        if tail is None or travelled < 4.0:
            return
        angle = math.atan2(tip.y() - tail.y(), tip.x() - tail.x())
        head = max(14.0, width * 4.0) * self._stroke_options.get("head_size", 40) / 40.0
        for side in (-1, 1):
            a = angle + math.pi - side * math.radians(self._stroke_options.get("head_angle", 28))
            end = QPointF(tip.x() + head * math.cos(a), tip.y() + head * math.sin(a))
            segment = clone_segment(last, line=QLineF(QPointF(tip), end))
            self.all_segments.append(segment)
            segments.append(segment)

    @staticmethod
    def segment_ink_radius(seg):
        if "ink" in seg:
            return max(seg["ink"]) * .675
        style = seg.get("style")
        width = seg["pen"].widthF()
        options = seg.get("options", {})
        if style == "calligraphy":
            return width * 1.25 * options.get("nib_aspect", 100) / 100.0 + max(1.0, width * 0.22) / 2.0
        return width * (options.get("glow_size", 300) / 200.0 if style == "neon" else 0.5)

    @staticmethod
    def _segment_visible(seg, clip):
        """这一小段笔迹会不会落在失效区域里。

        一整页笔迹可能有几万段，打字时每键都从头走一遍。逐段建 QRectF 反而更贵，
        所以直接比坐标，笔宽算作两侧余量。
        """
        line = seg["line"]
        pen = seg.get("pen")
        margin = DrawingCanvas.segment_ink_radius(seg) + 1.0 if pen is not None else 1.0
        x1, x2 = line.x1(), line.x2()
        y1, y2 = line.y1(), line.y2()
        if x1 > x2:
            x1, x2 = x2, x1
        if y1 > y2:
            y1, y2 = y2, y1
        return not (x2 + margin < clip.left() or x1 - margin > clip.right()
                    or y2 + margin < clip.top() or y1 - margin > clip.bottom())

    def draw_segments(self, painter, segments, clip=None):
        if segments is not self.all_segments:
            return self._draw_segments_uncached(painter, segments, clip)
        self._stroke_geometry_cache.sync(segments, GROUPED_STYLES, self.segment_ink_radius)
        for command, ink in self._stroke_geometry_cache.paint_commands(clip):
            segment = command.segment
            style = segment.get("style")
            if ink is not None:
                path = self._stroke_geometry_cache.outline(command.ink_key, ink, ink_outline)
                painter.fillPath(path, segment["pen"].color())
                continue
            if command.path is None:
                if style == "calligraphy":
                    self._draw_nib_segment(painter, segment)
                else:
                    painter.setPen(segment["pen"])
                    painter.drawLine(segment["line"])
            elif not segment.get("marker"):
                self._draw_styled_path(painter, command.path, QPen(segment["pen"]),
                                       style, segment.get("options"))
            else:
                pen = QPen(segment["pen"])
                color = QColor(pen.color())
                alpha = color.alpha()
                color.setAlpha(255)
                pen.setColor(color)
                painter.save()
                painter.setOpacity(alpha / 255)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(command.path)
                painter.restore()

    def _draw_segments_uncached(self, painter, segments, clip=None):
        """常规笔迹逐段绘制；荧光笔按整笔合成一条路径，避免重叠处叠色发黑。

        clip 非空时跳过区域外的段。荧光笔那条整笔路径仍然要完整拼出来（一笔的透明度
        必须一次性合成），只是最后判一下要不要画。
        """
        # 多指事件交错到达，一笔的段不一定相邻。按首次落墨顺序合成整笔，
        # 避免每次换手指都重置虚线相位、在荧光笔接缝处重复叠色。
        grouped, ink_groups = {}, {}
        for seg in segments:
            if "ink" in seg:
                key = (seg["id"], seg["pen"].color().rgba())
                ink_groups.setdefault(key, []).append(seg)
            elif seg.get("marker") or seg.get("style") in GROUPED_STYLES:
                key = (seg["id"], seg.get("style"), bool(seg.get("marker")))
                grouped.setdefault(key, []).append(seg)
        index = 0
        total = len(segments)
        while index < total:
            seg = segments[index]
            style = seg.get("style")
            marker = bool(seg.get("marker"))
            if "ink" in seg:
                index += 1
                key = (seg["id"], seg["pen"].color().rgba())
                ink = ink_groups.pop(key, None)
                if ink and (clip is None or any(self._segment_visible(part, clip) for part in ink)):
                    painter.fillPath(ink_outline(ink), seg["pen"].color())
                continue
            if not marker and style not in GROUPED_STYLES:
                if clip is not None and not self._segment_visible(seg, clip):
                    index += 1
                    continue
                if style == "calligraphy":
                    self._draw_nib_segment(painter, seg)
                else:
                    painter.setPen(seg["pen"])
                    painter.drawLine(seg["line"])
                index += 1
                continue
            key = (seg["id"], style, marker)
            stroke_segments = grouped.pop(key, None)
            index += 1
            if stroke_segments is None:
                continue
            path = QPainterPath(QPointF(seg["line"].p1()))
            end = seg["line"].p1()
            for part in stroke_segments:
                line = part["line"]
                if line.p1() != end:            # 中间被擦断，另起一段，不要连成直线
                    path.moveTo(QPointF(line.p1()))
                path.lineTo(QPointF(line.p2()))
                end = line.p2()
            pen = QPen(seg["pen"])
            if clip is not None:
                margin = self.segment_ink_radius(seg) + 1.0
                if not clip.intersects(path.boundingRect().adjusted(-margin, -margin, margin, margin)):
                    continue
            if not marker:
                self._draw_styled_path(painter, path, pen, style, seg.get("options"))
                continue
            color = QColor(pen.color())
            alpha = color.alpha()
            color.setAlpha(255)
            pen.setColor(color)
            painter.save()
            painter.setOpacity(alpha / 255)     # 整条路径一次性合成，透明度均匀
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
            painter.restore()

    @staticmethod
    def _draw_nib_segment(painter, seg):
        """书法笔：扁平笔尖扫过的平行四边形。笔画方向与笔尖垂直时最粗、平行时只剩一道细线。"""
        line = seg["line"]
        pen = seg["pen"]
        half = pen.widthF() * 1.25 * seg.get("options", {}).get("nib_aspect", 100) / 100.0
        angle = math.radians(float(seg.get("nib", 45.0)))
        nx, ny = half * math.cos(angle), half * math.sin(angle)
        p1, p2 = QPointF(line.p1()), QPointF(line.p2())
        polygon = QPolygonF([QPointF(p1.x() + nx, p1.y() + ny), QPointF(p2.x() + nx, p2.y() + ny),
                             QPointF(p2.x() - nx, p2.y() - ny), QPointF(p1.x() - nx, p1.y() - ny)])
        color = pen.color()
        # 细描边同色：盖住相邻四边形之间抗锯齿留下的发丝缝，也是笔尖平行走线时的最细笔画
        edge = QPen(color, max(1.0, pen.widthF() * 0.22), Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(edge)
        painter.setBrush(color)
        painter.drawPolygon(polygon)
        painter.setBrush(Qt.BrushStyle.NoBrush)

    @staticmethod
    def _draw_styled_path(painter, path, pen, style, options=None):
        options = normalize_pen_options(style, options)
        width = pen.widthF()
        color = QColor(pen.color())
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if style == "neon":
            spread = options["glow_size"] / 100.0
            strength = options["glow_strength"] / 100.0
            for scale, alpha in ((spread, 38 * strength), ((spread + 1.0) / 2.0, 80 * strength), (1.0, 255)):
                glow = QColor(color)
                glow.setAlpha(round(alpha * color.alphaF()))
                painter.setPen(QPen(glow, width * scale, Qt.PenStyle.SolidLine,
                                    Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                painter.drawPath(path)
            core = QColor(color).lighter(170)
            painter.setPen(QPen(core, max(1.0, width * 0.38), Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(path)
        elif style == "dashed":
            dash = QPen(pen)
            dash.setDashPattern([options["dash_length"] / 10.0, options["dash_gap"] / 10.0])
            painter.setPen(dash)
            painter.drawPath(path)
        else:
            engine = painter.paintEngine()
            textured = QPen(pen)
            # SVG 生成器不支持纹理画刷（导出成黑块或空白），矢量导出一律退回纯色
            if engine is None or engine.type() != QPaintEngine.Type.SVG:
                brush = QBrush(style_texture(style, color, options))
                if style == "chalk" and options.get("texture_version") == 2:
                    # Small pores follow the pen width, then the canvas transform.
                    scale = max(.5, min(1.5, width / 12.0))
                    brush.setTransform(QTransform.fromScale(scale, scale))
                textured.setBrush(brush)
            else:
                flat = QColor(color)
                flat.setAlpha(round(options.get("opacity", 86) * 2.55 * color.alphaF()))
                textured.setColor(flat)
            painter.setPen(textured)
            painter.drawPath(path)
        painter.restore()

    def draw_image_item(self, painter, item):
        """图片对象：以 pos 为中心、按 size 绘制（含旋转）。"""
        pixmap = item["pixmap"]
        if pixmap is None or pixmap.isNull():
            return
        width, height = item["size"].width(), item["size"].height()
        if width < 1 or height < 1:
            return
        painter.save()
        painter.translate(item["pos"])
        painter.rotate(item["rotation"])
        painter.drawPixmap(QRectF(-width / 2.0, -height / 2.0, width, height),
                           pixmap, QRectF(0, 0, pixmap.width(), pixmap.height()))
        painter.restore()

    def draw_content(self, painter, segments=None, shapes=None, texts=None, images=None,
                     clip=None, skip_text_id=None):
        """只画内容本身（笔迹/图片/图形/文本），不含选中框、预览、光标等辅助图元，导出复用。

        clip 给的是失效区域（屏幕坐标）。传了就按包围盒跳过画不到的对象——省下的不是
        光栅化（那部分 setClipRect 已经省了），而是 Python 侧每个对象的取值、建
        QPainterPath、算变换。导出走的是 clip=None，一个对象都不能少。

        skip_text_id 是正在编辑的那一框：paintEvent 后面会带虚框和插入点再画一次，
        这里跳过它，正好省下打字时最贵的那一次文字渲染。同样只在屏幕上跳，导出不跳。
        """
        for item in (self.image_items if images is None else images):
            if clip is not None and not clip.intersects(self.image_bounds(item)):
                continue
            self.draw_image_item(painter, item)
        self.draw_segments(painter, self.all_segments if segments is None else segments, clip=clip)
        for item in (self.shape_items if shapes is None else shapes):
            if clip is not None and not clip.intersects(self.shape_bounds(item)):
                continue
            self.draw_shape_item(painter, item)
        for item in (self.text_items if texts is None else texts):
            if item["id"] == skip_text_id:
                continue                 # 正在编辑的那框由 paintEvent 带虚框重画，别画两遍
            if clip is not None and not clip.intersects(self.text_bounds(item)):
                continue
            self.draw_text_item(painter, item)

    # --- 文本 / 公式渲染 ---
    TEXT_PAD = 6.0              # 文本框内边距
    TEXT_MIN_W = 60.0           # 拖拽定框的最小尺寸；再小就装不下一个字
    TEXT_MIN_H = 36.0
    CARET_BLINK_MS = 530        # 跟随 Windows 默认的光标闪烁周期

    @staticmethod
    def text_font(item):
        font = QFont("Microsoft YaHei", max(1, int(item.get("size", 24))))
        font.setBold(bool(item.get("bold", False)))
        return font

    @staticmethod
    def text_metrics(font):
        """QFontMetricsF for this font, cached.

        Constructing one is not free, and the layout code asks for advances a few
        hundred times per keystroke（公式排版每个节点都要问字宽）。实测把这一层缓存
        掉，公式排版从 31.6ms/40 键降到几乎不可见。
        """
        key = (font.family(), font.pointSizeF(), font.bold())
        cached = _FONT_METRICS_CACHE.get(key)
        if cached is None:
            cached = QFontMetricsF(font)
            if len(_FONT_METRICS_CACHE) > 256:
                _FONT_METRICS_CACHE.clear()
            _FONT_METRICS_CACHE[key] = cached
        return cached

    @classmethod
    def char_advance(cls, metrics, key, ch):
        """单字符宽度，按 (字体键, 字符) 缓存。

        换行原来对每个字符都量一次【整行】，行越长每次越贵，于是打字越多越卡——
        实测 60 字时 12.2ms/键，180 字时 19.4ms/键。改成累加单字符宽度后，每个新
        字符只量它自己，且同一个字符第二次出现直接命中缓存。
        """
        cache = _CHAR_ADVANCE_CACHE.get(key)
        if cache is None:
            cache = {}
            if len(_CHAR_ADVANCE_CACHE) > 64:
                _CHAR_ADVANCE_CACHE.clear()
            _CHAR_ADVANCE_CACHE[key] = cache
        width = cache.get(ch)
        if width is None:
            width = metrics.horizontalAdvance(ch)
            cache[ch] = width
        return width

    @staticmethod
    def text_pen_bleed(item):
        """描边笔画让字比字体度量本身更宽更高，返回单边溢出量。

        用 QPen(width) 画文字是给字形轮廓描边，笔宽的一半会溢出到轮廓两侧。粗细调到
        20 时这个量比一个字还宽——不算进去的话，换行会按细笔的宽度算，粗笔下必然出框。
        """
        return max(1, int(item.get("width", 1))) / 2.0

    def text_wrap_width(self, item):
        """一行可用的宽度：框宽减去两侧内边距，再减去笔画溢出。

        没有拖拽定框的旧对象（box 缺失）不换行——它们的框是按内容算出来的，
        再去按框宽换行会自我循环。
        """
        stored = item.get("box")
        if not stored:
            return None
        usable = float(stored[0]) - self.TEXT_PAD * 2 - self.text_pen_bleed(item) * 2
        return usable if usable > 1.0 else 1.0

    def text_lines(self, item):
        """显示用的行，含自动换行。

        宽度允许就折行，而不是让文字冲出框外。中文没有空格，所以能在任意字符间断行；
        西文优先在空格处断，断不开的长串（网址、连写公式）才硬断——否则一个长单词
        就会顶穿整框。

        结果按内容缓存：本方法在每次按键中要被调用 3 次（撑高、量尺寸、重绘），
        三次的入参完全一样。
        """
        text = str(item.get("text", ""))
        limit = self.text_wrap_width(item)
        if limit is None:
            return text.split("\n")
        font = self.text_font(item)
        key = (text, round(limit, 2), font.family(), font.pointSizeF(), font.bold())
        cached = item.get("_wrap_cache")
        if cached is not None and cached[0] == key:
            return cached[1]
        metrics = self.text_metrics(font)
        font_key = (font.family(), font.pointSizeF(), font.bold())
        lines = []
        for paragraph in text.split("\n"):
            lines.extend(self._wrap_paragraph(paragraph, metrics, limit, font_key))
        lines = lines or [""]
        item["_wrap_cache"] = (key, lines)
        return lines

    @classmethod
    def _wrap_paragraph(cls, paragraph, metrics, limit, font_key=None):
        """把一个段落折成若干行，每行宽度不超过 limit。

        宽度靠累加单字符宽度得到，而不是每加一个字就重量整行——后者让打字成本随
        已有字数线性上升（实测 180 字时每键 19.4ms）。累加值只用来判断「还早得很」；
        一旦接近 limit 就改量真实字符串，所以贴边处的断行位置与逐次全量测量一致，
        字距调整（kerning）不会让某一行悄悄超出框宽。
        """
        if not paragraph:
            return [""]
        if font_key is None:
            font_key = (metrics.font().family(), metrics.font().pointSizeF(),
                        metrics.font().bold())
        # 进入精确测量的阈值。留 8% 余量：字距调整只会让实际宽度比累加值略小或略大
        # 一点点，8% 远超单个字符能造成的偏差。
        exact_zone = limit * 0.92
        lines = []
        current = ""
        running = 0.0          # current 的累加宽度（近似）
        last_break = -1        # current 里最后一个可断处（空格之后）的下标
        for ch in paragraph:
            advance = cls.char_advance(metrics, font_key, ch)
            estimate = running + advance
            if estimate <= exact_zone:
                fits = True
            else:
                fits = metrics.horizontalAdvance(current + ch) <= limit
            if fits or not current:
                current += ch
                running = estimate
                if ch.isspace():
                    last_break = len(current)
                continue
            # 放不下了：优先回退到最后一个空格处断行，把剩下的挪到下一行。
            if last_break > 0:
                lines.append(current[:last_break].rstrip())
                current = current[last_break:] + ch
                last_break = -1
                if current.strip() == "" and not current:
                    current = ch
            else:
                lines.append(current)
                current = ch
            running = sum(cls.char_advance(metrics, font_key, c) for c in current)
        if current:
            lines.append(current)
        return lines or [""]

    def _formula_metrics(self, item):
        """给 formula.layout 用的度量适配器。

        formula.py 刻意不依赖 Qt，排版只通过这个接口拿字宽和升降部——这样几何
        计算能用假度量做精确断言，而不是「看起来差不多」。

        度量对象走 text_metrics 的缓存：原先每次 advance/ascent/descent 调用都新建
        一个 QFont 和一个 QFontMetricsF，而一次公式排版会调几百次。
        """
        base_font = self.text_font(item)
        owner = self

        class _Metrics:
            @staticmethod
            def _metrics(size):
                font = QFont(base_font)
                font.setPointSizeF(max(1.0, float(size)))
                return owner.text_metrics(font)

            def advance(self, text, size):
                return self._metrics(size).horizontalAdvance(text)

            def ascent(self, size):
                return self._metrics(size).ascent()

            def descent(self, size):
                return self._metrics(size).descent()

        return _Metrics()

    def formula_box(self, item):
        """排好版的公式盒；没有公式则返回 None。

        按「内容改动计数 + 字体规格」缓存。排版一次要问几百次字宽，而每次按键会有
        3～5 处分别调本方法（撑高、量尺寸、重绘、命中测试），入参完全相同。改动计数
        由 bump_text_revision 维护——公式树是可变对象，不能拿它自己当键。
        """
        tree = item.get("formula")
        if not tree:
            return None
        font = self.text_font(item)
        key = (item.get("_rev", 0), font.family(), font.pointSizeF(), font.bold())
        cached = item.get("_box_cache")
        if cached is not None and cached[0] == key:
            return cached[1]
        box = formula.layout(tree, float(max(1, item.get("size", 24))),
                             self._formula_metrics(item))
        item["_box_cache"] = (key, box)
        return box

    @staticmethod
    def bump_text_revision(item):
        """内容改了：让 formula_box 的缓存失效。

        公式树是就地修改的，所以缓存不可能自己发现内容变了——每一处改动都必须经过
        这里。漏掉一处的表现是「打了字公式不变」，比慢更难查，因此所有改动都收束在
        _after_text_change / text_insert_structure 这两条路上。
        """
        item["_rev"] = int(item.get("_rev", 0)) + 1
        item.pop("_wrap_cache", None)

    def text_content_size(self, item):
        """内容自身需要的尺寸（不含边距，未经 scale/rotation）。"""
        bleed = self.text_pen_bleed(item)
        box = self.formula_box(item)
        if box is not None:
            return box.w + bleed * 2, box.height + bleed * 2
        metrics = QFontMetricsF(self.text_font(item))
        lines = self.text_lines(item)
        width = max((metrics.horizontalAdvance(line) for line in lines), default=0.0)
        height = metrics.lineSpacing() * max(1, len(lines))
        return width + bleed * 2, height + bleed * 2

    def text_max_height(self):
        """框高上限：屏幕可用高度。

        没有上限的话会长出荒唐的尺寸。粗细调到 20 时字号是 120pt（size = width * 6），
        一个 300px 宽的框每行只放得下两个字，几十字就要 4000 多像素高——比屏幕还高，
        用户既看不到也点不到。到了这个地步再长高没有意义。
        """
        try:
            screen = self.screen() or QApplication.primaryScreen()
            if screen is not None:
                return float(screen.availableGeometry().height())
        except Exception:
            pass
        return 1080.0

    def text_required_height(self, item):
        """装下当前内容所需的框高。

        要求是「最后一行的顶部在框底之上」，也就是整个最后一行都得在框内，而不是刚好
        压在框线上。所以按行数 × 行距算满，再加上下内边距和笔画溢出。
        """
        bleed = self.text_pen_bleed(item)
        box = self.formula_box(item)
        if box is not None:
            content = box.height + bleed * 2
        else:
            metrics = QFontMetricsF(self.text_font(item))
            lines = self.text_lines(item)
            content = metrics.lineSpacing() * max(1, len(lines)) + bleed * 2
        needed = content + self.TEXT_PAD * 2
        return max(self.TEXT_MIN_H, min(needed, self.text_max_height()))

    def fit_text_box(self, item):
        """按内容把框高撑够。返回是否改动过。

        宽度一律不动：那是用户拖出来的意图，换行要遵守它。高度只在装不下时往上长，
        并且绝不缩到比用户拖出来的还小——删掉内容后框缩得比拖的小，是在替用户改他
        明确表达过的尺寸。
        """
        stored = item.get("box")
        if not stored:
            return False
        floor = max(self.TEXT_MIN_H, float(item.get("box_min_h", 0.0)))
        needed = max(floor, self.text_required_height(item))
        current = float(stored[1])
        if abs(current - needed) < 0.5:
            return False
        item["box"] = [float(stored[0]), needed]
        return True

    def text_local_rect(self, item):
        """文本框在自身局部坐标系里的矩形（未经 scale/rotation）。

        拖拽定过框的用 box；没有的（旧文件、旧版本写的）按内容自适应，
        这样 5.3.0 之前保存的项目打开后位置和大小都不变。
        """
        stored = item.get("box")
        if stored:
            width = max(self.TEXT_MIN_W, float(stored[0]))
            height = max(self.TEXT_MIN_H, float(stored[1]))
            return QRectF(0.0, 0.0, width, height)
        width, height = self.text_content_size(item)
        return QRectF(0.0, 0.0, width + self.TEXT_PAD * 2, height + self.TEXT_PAD * 2)

    def text_paint_bounds(self, item):
        """Document bounds of painted text, including content beyond its saved box."""
        rect = self.text_local_rect(item)
        bleed = self.text_pen_bleed(item)
        box = self.formula_box(item)
        if box is not None:
            content = QRectF(rect.left() + self.TEXT_PAD, rect.top() + self.TEXT_PAD,
                             box.w, box.height)
        else:
            metrics = self.text_metrics(self.text_font(item))
            content = QRectF()
            y = rect.top() + self.TEXT_PAD + metrics.ascent()
            for line in self.text_lines(item):
                glyphs = metrics.boundingRect(line).translated(rect.left() + self.TEXT_PAD, y)
                content = content.united(glyphs)
                y += metrics.lineSpacing()
        local = rect.united(content.adjusted(-bleed - 2, -bleed - 2, bleed + 2, bleed + 2))
        return self.text_transform(item).mapRect(local)

    def draw_text_item(self, painter, item, editing=False):
        painter.save()
        painter.translate(item["pos"])
        painter.rotate(item.get("rotation", 0.0))
        painter.scale(item.get("scale", 1.0), item.get("scale", 1.0))
        rect = self.text_local_rect(item)
        color = QColor(item["color"])
        width = max(1, int(item.get("width", 1)))
        if editing:
            # 编辑中画一个虚框，让用户看清这一框的范围；导出和常态渲染都不画。
            guide = QPen(QColor(color.red(), color.green(), color.blue(), 110),
                         1.0, Qt.PenStyle.DashLine)
            painter.setPen(guide)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(rect)
        painter.setPen(QPen(color, width))
        painter.setFont(self.text_font(item))
        box = self.formula_box(item)
        if box is not None:
            painter.save()
            painter.translate(rect.left() + self.TEXT_PAD,
                              rect.top() + self.TEXT_PAD + box.ascent)
            self._draw_formula_box(painter, box, item, editing=editing)
            painter.restore()
        else:
            metrics = self.text_metrics(self.text_font(item))
            y = rect.top() + self.TEXT_PAD + metrics.ascent()
            for line in self.text_lines(item):
                painter.drawText(QPointF(rect.left() + self.TEXT_PAD, y), line)
                y += metrics.lineSpacing()
        painter.restore()

    def _draw_formula_box(self, painter, box, item, editing=False, active_slot=None):
        """递归画一个排好版的公式盒。painter 原点在这个盒的基线左端。"""
        if box.kind == "empty":
            if editing:
                # 空槽只在编辑时显示，画成一个可点的浅色方框；否则导出会出现空盒子
                pen = QPen(QColor(140, 150, 160, 170), 1.0, Qt.PenStyle.DotLine)
                painter.save()
                painter.setPen(pen)
                painter.setBrush(QColor(140, 150, 160, 28))
                painter.drawRect(QRectF(0.0, -box.ascent, box.w, box.height))
                painter.restore()
        if box.kind == "t" and box.text:
            painter.save()
            font = QFont(self.text_font(item))
            font.setPointSizeF(max(1.0, box.size))
            painter.setFont(font)
            painter.drawText(QPointF(0.0, 0.0), box.text)
            painter.restore()
        if box.glyph is not None:
            symbol, glyph_size, gx, gy = box.glyph
            if symbol == "sqrt":
                self._draw_radical(painter, box)
            else:
                painter.save()
                font = QFont(self.text_font(item))
                font.setPointSizeF(max(1.0, glyph_size))
                painter.setFont(font)
                painter.drawText(QPointF(gx, gy), symbol)
                painter.restore()
        if box.bar is not None and box.kind != "sqrt":
            bx, by, bw, thickness = box.bar
            painter.save()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(item["color"]))
            painter.drawRect(QRectF(bx, by, bw, thickness))
            painter.restore()
        for dx, dy, child in box.children:
            painter.save()
            painter.translate(dx, dy)
            self._draw_formula_box(painter, child, item, editing=editing,
                                   active_slot=active_slot)
            painter.restore()

    def _draw_active_slot(self, painter, item):
        """高亮当前插入点所在的格子——「点哪个格子就在哪输入」必须看得见在哪。"""
        if self.editing_slot is None or not item.get("formula"):
            return
        box = self.formula_box(item)
        if box is None:
            return
        target = None
        for path, x, y, w, h in formula.slot_rects(box):
            if path == self.editing_slot:
                target = QRectF(x, y, w, h)
                break
        if target is None:
            return
        rect = self.text_local_rect(item)
        painter.save()
        painter.translate(item["pos"])
        painter.rotate(item.get("rotation", 0.0))
        painter.scale(item.get("scale", 1.0), item.get("scale", 1.0))
        painter.translate(rect.left() + self.TEXT_PAD,
                          rect.top() + self.TEXT_PAD + box.ascent)
        accent = QColor(self.pen_color)
        painter.setPen(QPen(accent, 1.6))
        painter.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 40))
        painter.drawRect(target.adjusted(-1.5, -1.5, 1.5, 1.5))
        painter.restore()

    def _draw_caret(self, painter, item):
        """画插入点。熄灭相位不画——这就是「闪烁」。

        画在局部坐标里再走同一套 translate/rotate/scale，光标才会跟着框一起旋转、
        缩放；用画布坐标画的竖线在旋转过的框里会明显歪掉。

        画完记下这一条在画布坐标里的位置。擦除不能依赖「别人顺手会刷到这里」——
        5.4.0 就是这么假设的（框的重绘范围一定覆盖光标），一旦不成立，旧位置那条
        竖线就留在屏幕上，用户会同时看到两个光标。记下来，下次失效时连旧的一起报。
        """
        if not self.caret_visible:
            self._caret_painted = None
            return
        local = self.caret_local_rect(item)
        if local is None:
            self._caret_painted = None
            return
        painter.save()
        painter.setTransform(self.text_transform(item), True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(item["color"]))
        painter.drawRect(local)
        painter.restore()
        self._caret_painted = self.text_transform(item).mapRect(QRectF(local))

    def invalidate_caret(self, item=None):
        """让光标那一条失效，连上一次真正画出来的位置一起。

        并集是关键：光标从 A 移到 B 时，只报 B 的话 A 那条没人擦。框的重绘通常会
        盖住 A，但「通常」不是「一定」——旋转、缩放、溢出、DPI 取整都能让它漏出去，
        而漏出去的表现就是屏幕上多一个光标。这里不去分辨是哪种情况，直接两条都报。
        """
        if item is None:
            item = self.editing_text_item()
        area = None
        painted = getattr(self, "_caret_painted", None)
        if painted is not None:
            area = QRectF(painted)
        if item is not None:
            current = self.caret_rect(item)
            if current is not None:
                area = QRectF(current) if area is None else area.united(QRectF(current))
        if area is None:
            return False
        self.update(area.adjusted(-3.0, -3.0, 3.0, 3.0).toAlignedRect())
        return True

    def _draw_radical(self, painter, box):
        """根号：钩部 + 上横线用 QPainterPath 画，不靠字体的 √ 字形。

        字体里的 √ 是固定高度的，套在高内容（比如分数）上会明显不够长；而
        Microsoft YaHei 没有 OpenType MATH 表，取不到可拉伸变体。自己画则任意
        高度都贴合，且是矢量的——SVG/EPS 导出仍保持矢量。
        """
        bar_x, bar_y, bar_w, thickness = box.bar
        top = bar_y
        bottom = box.descent
        lead = bar_x
        path = QPainterPath()
        path.moveTo(0.0, -box.ascent * 0.45)
        path.lineTo(lead * 0.34, -box.ascent * 0.30)
        path.lineTo(lead * 0.60, bottom)
        path.lineTo(lead, top + thickness / 2.0)
        path.lineTo(lead + bar_w, top + thickness / 2.0)
        painter.save()
        pen = QPen(painter.pen())
        pen.setWidthF(max(1.0, thickness))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.restore()

    def page_content_bounds(self, page):
        bounds = QRectF()
        segments = page.get("segments", [])
        if segments:
            left = top = float("inf")
            right = bottom = float("-inf")
            for segment in segments:
                line = segment["line"]
                radius = self.segment_ink_radius(segment)
                x1, y1, x2, y2 = line.x1(), line.y1(), line.x2(), line.y2()
                left = min(left, x1 - radius, x2 - radius)
                right = max(right, x1 + radius, x2 + radius)
                top = min(top, y1 - radius, y2 - radius)
                bottom = max(bottom, y1 + radius, y2 + radius)
            bounds = QRectF(left, top, right - left, bottom - top)
        for key, measure in (("shapes", self.shape_bounds), ("texts", self.text_bounds),
                             ("images", self.image_bounds)):
            for item in page.get(key, []):
                bounds = bounds.united(measure(item))
        template_rect = background_bounds(page.get("background_template"))
        if template_rect is not None:
            bounds = bounds.united(template_rect)
        elif bounds.isEmpty() and normalize_background(page.get("background_template")) != "none":
            bounds = BoardView.from_data(page.get("view")).document_rect(QRectF(0, 0, self.width(), self.height()))
        return bounds

    def page_export_transform(self, page, width, height):
        bounds = self.page_content_bounds(page).adjusted(-20, -20, 20, 20)
        scale = min((max(1, width - 20)) / bounds.width(),
                    (max(1, height - 20)) / bounds.height(), 20.0)
        return scale, width / 2 - bounds.center().x() * scale, height / 2 - bounds.center().y() * scale

    def render_page_pixmap(self, page, size, *, board_style=None):
        """把一页页面数据渲染为缩略图或导出图，兼容 JSON 和运行时页面。"""
        width, height = self._page_px_size(size)
        pixmap = QPixmap(width, height)
        painter = QPainter(pixmap)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            self._render_page_painter(painter, page, width, height, board_style=board_style)
        finally:
            painter.end()
        return pixmap

    @staticmethod
    def _page_px_size(size):
        if hasattr(size, "width"):
            return max(1, int(size.width())), max(1, int(size.height()))
        return 1920, 1080

    def _render_page_painter(self, painter, page, width, height, *, board_style=None):
        """在给定 painter 上渲染一页：探测序列化→deserialize→边界适配→draw_content。

        PNG/SVG/缩略图共用这一绘制体，保证同一页面在各导出格式下外观一致。
        """
        background = (QColor("#254237") if board_style == "BLACK" else QColor("#f7f7f1")) if board_style else self.board_background()
        painter.fillRect(QRectF(0, 0, width, height), background)
        if not isinstance(page, dict):
            page = {"segments": [], "texts": [], "shapes": [], "images": []}
        segments = page.get("segments") or []
        shapes = page.get("shapes") or []
        texts = page.get("texts") or []
        images = page.get("images") or []
        # Detect serialized (JSON) pages without indexing empty lists.
        needs_deserialize = False
        if segments and isinstance(segments[0], dict) and "p1" in segments[0]:
            needs_deserialize = True
        elif shapes and isinstance(shapes[0], dict) and isinstance(shapes[0].get("color"), str):
            needs_deserialize = True
        elif images and isinstance(images[0], dict) and isinstance(images[0].get("data"), str):
            needs_deserialize = True
        elif texts and isinstance(texts[0], dict) and isinstance(texts[0].get("pos"), (list, tuple)):
            needs_deserialize = True
        if needs_deserialize:
            page = deserialize_page(page)
            segments = page.get("segments", [])
            shapes = page.get("shapes", [])
            texts = page.get("texts", [])
            images = page.get("images", [])
        if segments or shapes or texts or images or normalize_background(page.get("background_template")) != "none":
            scale, x, y = self.page_export_transform(page, width, height)
            painter.translate(x, y)
            painter.scale(scale, scale)
            render_background(painter, page.get("background_template"),
                              QRectF(-x / scale, -y / scale, width / scale, height / scale),
                              colors={"background": background}, options=page.get("background_options"))
            self.draw_content(painter, segments, shapes, texts, images)

    def write_svg_page(self, path, page, size):
        """把一页渲染为 SVG（矢量，可再编辑）。"""
        from PyQt6.QtSvg import QSvgGenerator
        width, height = self._page_px_size(size)
        generator = QSvgGenerator()
        generator.setFileName(path)
        generator.setSize(QSize(width, height))
        generator.setViewBox(QRectF(0, 0, width, height))
        generator.setTitle("MyScreenDraw")
        painter = QPainter(generator)
        if not painter.isActive():
            raise OSError("SVG painter could not start")
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            self._render_page_painter(painter, page, width, height)
        finally:
            painter.end()

    @toolbox_action('magnifier.zoom_changed')
    def step_magnifier_zoom(self, direction):
        zoom = round(self.magnifier_zoom + direction * self.MAGNIFIER_ZOOM_STEP, 2)
        self.magnifier_zoom = max(self.MAGNIFIER_ZOOM_MIN, min(self.MAGNIFIER_ZOOM_MAX, zoom))
        if self.panel:
            self.panel.update_magnifier_ui()
        track_event("magnifier_zoom_changed", zoom=self.magnifier_zoom)
        self.update()

    # --- 激光笔（不落墨） ---
    def _discard_teaching_laser_operations(self):
        events = getattr(self.panel, "teaching_events", None)
        for name in ("_teaching_laser_trace_operation",):
            operation = getattr(self, name, None)
            if events is not None:
                events.discard_operation(operation)
            setattr(self, name, None)
        self._teaching_laser_moved = False

    def push_laser_point(self, pos):
        now = time.monotonic()
        self.laser_trail.append((QPointF(pos), now))
        cutoff = now - self.laser_trail_ms / 1000.0
        self.laser_trail = [(p, t) for p, t in self.laser_trail if t >= cutoff]

    def prune_laser_trail(self):
        if not self.laser_trail:
            return False
        cutoff = time.monotonic() - self.laser_trail_ms / 1000.0
        before = len(self.laser_trail)
        self.laser_trail = [(p, t) for p, t in self.laser_trail if t >= cutoff]
        return len(self.laser_trail) != before or bool(self.laser_trail)

    def draw_laser(self, painter):
        self.prune_laser_trail()
        now = time.monotonic()
        if self.laser_trail:
            path = QPainterPath(self.laser_trail[0][0])
            for p, _ in self.laser_trail[1:]:
                path.lineTo(p)
            for width, alpha in ((self.laser_width * 2.2, 40), (self.laser_width * 1.2, 110), (self.laser_width * 0.55, 220)):
                c = QColor(self.laser_color)
                c.setAlpha(alpha)
                painter.setPen(QPen(c, max(2, width), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(path)
        # 光点始终跟鼠标
        glow = QColor(self.laser_color)
        glow.setAlpha(70)
        core = QColor(self.laser_color)
        core.setAlpha(230)
        r = max(6, self.laser_width)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QPointF(self.mouse_pos), r * 1.8, r * 1.8)
        painter.setBrush(core)
        painter.drawEllipse(QPointF(self.mouse_pos), r * 0.55, r * 0.55)
        white = QColor(255, 255, 255, 220)
        painter.setBrush(white)
        painter.drawEllipse(QPointF(self.mouse_pos.x() - r * 0.15, self.mouse_pos.y() - r * 0.15), r * 0.18, r * 0.18)

    # --- 辅助作图工具 ---
    def current_screen_calibration(self):
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return "screen", pixels_per_mm_from_dpi(96.0), False
        geometry = screen.geometry()
        dpr = screen.devicePixelRatio()
        dpi = sane_dpi(screen.logicalDotsPerInch())
        key = screen_key(screen.name(), (geometry.left(), geometry.top(), geometry.width(), geometry.height()), dpr, dpi)
        record = self.ruler_calibrations.get(key)
        if isinstance(record, dict) and valid_pixels_per_mm(record.get("px_per_mm")):
            self.ruler_calibration = record
            return key, float(record["px_per_mm"]), True
        estimate = pixels_per_mm_from_dpi(dpi)
        self.ruler_calibration = {"screen_key": key, "px_per_mm": estimate, "calibrated": False}
        return key, estimate, False

    def ruler_px_per_mm(self, aid):
        key = aid.get("screen_key")
        if not key:
            key, _, _ = self.current_screen_calibration()
            aid["screen_key"] = key
        record = self.ruler_calibrations.get(key)
        if isinstance(record, dict) and valid_pixels_per_mm(record.get("px_per_mm")):
            return float(record["px_per_mm"])
        return self.current_screen_calibration()[1]

    def ruler_width(self, aid):
        width = clamp_ruler_width(aid.get("width", 36.0))
        aid["width"] = width
        return width

    def ruler_geometry(self, aid):
        geometry = physical_ruler_geometry(
            aid.get("length_mm", 150.0),
            aid.get("tick_mm", 1.0),
            aid.get("major_tick_mm", 10.0),
            self.ruler_px_per_mm(aid),
        )
        geometry["width"] = self.ruler_width(aid)
        geometry["top"] = -geometry["width"] / 2.0
        geometry["bottom"] = geometry["width"] / 2.0
        return geometry

    def protractor_measurement(self, aid, pos, snap=False):
        inv, ok = self.aid_transform(aid).inverted()
        if not ok:
            return None
        local = inv.map(QPointF(pos))
        radius = max(20.0, float(aid.get("radius", 160.0)))
        if local.y() > 2.0 or local.x() * local.x() + local.y() * local.y() > (radius + 16.0) ** 2:
            return None
        distance = math.hypot(local.x(), local.y())
        if distance < 8.0:
            return None
        return protractor_angle_degrees(local.x(), local.y(), snap=snap)

    def ruler_measurement(self, aid, pos):
        inv, ok = self.aid_transform(aid).inverted()
        if not ok:
            return None
        local = inv.map(QPointF(pos))
        geometry = self.ruler_geometry(aid)
        if local.y() < geometry["top"] - 4.0 or local.y() > geometry["bottom"] + 4.0:
            return None
        if abs(local.x()) > geometry["length"] / 2.0 + 8.0:
            return None
        return ruler_mm_from_local_x(local.x(), geometry["length"], geometry["length_mm"])

    @measurement_action("aid.added")
    def add_aid(self, kind):
        """放置一把辅助工具到屏幕中央。"""
        screen = self.rect()
        center = self.to_document(QPointF(screen.center()))
        screen_key_value, _, _ = self.current_screen_calibration()
        defaults = {
            "ruler": {
                "scale": 1.0, "length_mm": 150.0, "width": 36.0,
                "tick_mm": 1.0, "major_tick_mm": 10.0, "unit_label": "cm", "screen_key": screen_key_value,
            },
            "set_square_45": {"scale": 1.0, "size": 260, "rotation": 0.0},
            "set_square_30": {"scale": 1.0, "size": 280, "rotation": 0.0},
            "protractor": {"scale": 1.0, "radius": 160, "rotation": 0.0},
        }
        if kind not in defaults:
            return
        item = {"id": uuid.uuid4(), "kind": kind, "pos": center, **defaults[kind]}
        host = getattr(self.panel, "teaching_host", None)
        if host is not None:
            host.place_aid(item)
        self.aids.append(item)
        self.active_aid_id = item["id"]
        # 不把 draw_state 改成 "AID"：教具在任意绘图态下都可直接拖动（mousePressEvent 优先处理 aid_hit），
        # 改 state 反而会让用户放下教具后画布「点不动」直到重选工具。
        track_event("aid_added", kind=kind)
        self.update()
        return item

    @measurement_action("aid.cleared")
    def clear_aids(self):
        self.aids.clear()
        self.active_aid_id = None
        self.aid_drag = None
        self.update()

    def remove_aid(self, aid_id):
        self.aids = [a for a in self.aids if a["id"] != aid_id]
        if self.active_aid_id == aid_id:
            self.active_aid_id = self.aids[-1]["id"] if self.aids else None
        self.aid_drag = None
        self.update()

    def find_aid(self, aid_id):
        return next((a for a in self.aids if a["id"] == aid_id), None)

    def aid_transform(self, aid):
        t = QTransform()
        pos = aid.get("pos", QPointF())
        t.translate(pos.x(), pos.y())
        t.rotate(float(aid.get("rotation", 0.0)))
        try:
            scale = float(aid.get("scale", 1.0))
        except (TypeError, ValueError):
            scale = 1.0
        scale = 1.0 if aid.get("kind") == "ruler" else max(0.4, min(3.0, scale))
        aid["scale"] = scale
        t.scale(scale, scale)
        return t

    def aid_map(self, aid, x, y):
        return self.aid_transform(aid).map(QPointF(x, y))

    def aid_bounds(self, aid):
        kind = aid["kind"]
        if kind == "ruler":
            geometry = self.ruler_geometry(aid)
            local = QRectF(-geometry["length"] / 2 - 8, geometry["top"] - 22,
                           geometry["length"] + 16, geometry["width"] + 26)
        elif kind in ("set_square_45", "set_square_30"):
            size = float(aid.get("size", 260))
            height = size if kind == "set_square_45" else size / math.sqrt(3)
            local = QRectF(-8, -8, size + 16, height + 16)
        else:
            radius = float(aid.get("radius", 160))
            local = QRectF(-radius - 12, -radius - 12, 2 * radius + 24, radius + 50)
        transform = self.aid_transform(aid)
        radius = 14.0 / aid["scale"]
        for handle in (self._aid_rotate_handle_local(aid), self._aid_close_handle_local(aid),
                       self._aid_width_handle_local(aid), self._aid_scale_handle_local(aid)):
            if handle is not None:
                local = local.united(QRectF(handle.x() - radius, handle.y() - radius,
                                           radius * 2, radius * 2))
        return transform.mapRect(local)

    def aid_hit(self, pos):
        """Return the topmost aid and interaction mode under the pointer."""
        p = QPointF(pos)
        for aid in reversed(self.aids):
            inv, ok = self.aid_transform(aid).inverted()
            if not ok:
                continue
            local = inv.map(p)
            handle_radius = 14.0 / max(0.4, float(aid.get("scale", 1.0)))
            # 关闭柄要排在最前面判定，否则它和旋转柄挨着时会先被旋转柄吃掉
            close_handle = self._aid_close_handle_local(aid)
            if QRectF(close_handle.x() - handle_radius, close_handle.y() - handle_radius,
                      handle_radius * 2, handle_radius * 2).contains(local):
                return aid, "close"
            # 旋转柄（统一在工具上方）
            handle = self._aid_rotate_handle_local(aid)
            if QRectF(handle.x() - handle_radius, handle.y() - handle_radius,
                      handle_radius * 2, handle_radius * 2).contains(local):
                return aid, "rotate"
            width_handle = self._aid_width_handle_local(aid)
            if width_handle is not None and QRectF(width_handle.x() - handle_radius, width_handle.y() - handle_radius,
                                                  handle_radius * 2, handle_radius * 2).contains(local):
                return aid, "width"
            scale_handle = self._aid_scale_handle_local(aid)
            if QRectF(scale_handle.x() - handle_radius, scale_handle.y() - handle_radius,
                      handle_radius * 2, handle_radius * 2).contains(local):
                return aid, "scale"
            if self._aid_body_contains(aid, local):
                return aid, "move"
        return None, None

    def _aid_rotate_handle_local(self, aid):
        kind = aid["kind"]
        if kind == "ruler":
            geometry = self.ruler_geometry(aid)
            return QPointF(0, geometry["top"] - 18.0)
        if kind in ("set_square_45", "set_square_30"):
            return QPointF(0, -aid.get("size", 260) * 0.55)
        if kind == "protractor":
            return QPointF(0, -aid.get("radius", 160) - 28)
        return QPointF(0, -40)

    def _aid_close_handle_local(self, aid):
        """关闭柄（红色 ✕）：统一放在旋转柄右侧。

        触控大屏上「右键移除教具」是够不着的——Windows 的按住变右键已被本程序关掉
        （它会打断停笔定形），而触摸屏本来也没有物理右键。所以每把教具都要有一个
        能直接点的移除按钮。鼠标右键移除仍然保留。
        """
        rotate = self._aid_rotate_handle_local(aid)
        return QPointF(rotate.x() + 30.0, rotate.y())

    def _aid_width_handle_local(self, aid):
        if aid.get("kind") == "ruler":
            geometry = self.ruler_geometry(aid)
            return QPointF(0, geometry["bottom"] + 18.0)
        return None

    def _aid_scale_handle_local(self, aid):
        kind = aid["kind"]
        if kind == "ruler":
            geometry = self.ruler_geometry(aid)
            return QPointF(geometry["length"] / 2.0, geometry["bottom"] + 18.0)
        if kind in ("set_square_45", "set_square_30"):
            size = float(aid.get("size", 260))
            return QPointF(size * 0.85, size * 0.45)
        if kind == "protractor":
            radius = float(aid.get("radius", 160))
            return QPointF(radius, 0)
        return QPointF(40, 40)

    def _aid_body_contains(self, aid, local):
        kind = aid["kind"]
        x, y = local.x(), local.y()
        if kind == "ruler":
            geometry = self.ruler_geometry(aid)
            half = geometry["length"] / 2.0
            return -half - 8 <= x <= half + 8 and geometry["top"] - 4 <= y <= geometry["bottom"] + 4
        if kind == "set_square_45":
            s = aid.get("size", 260)
            # 绘制是顶点在原点、向右/下展开的等腰直角三角形 (0,0),(s,0),(0,s)，
            # 命中范围必须与绘制重合：带 8 像素容差地闭合在「右上 + 左下」之外的两个直角边内。
            return -8 <= x <= s + 8 and -8 <= y <= s + 8 and (x + y <= s + 8)
        if kind == "set_square_30":
            s = aid.get("size", 280)
            # 绘制为直角在原点、向右/下展开的 30-60-90 三角形 (0,0),(s,0),(0,s/√3)，
            # 斜边从 (s,0) 到 (0,s/√3)：y <= (s/√3)*(1 - x/s)。命中范围与此绘制重合。
            height = s / math.sqrt(3)
            return -8 <= x <= s + 8 and -8 <= y <= height + 8 and y <= max(0.0, height * (1.0 - max(0.0, x) / (s + 1e-9)) + 8)
        if kind == "protractor":
            r = aid.get("radius", 160)
            return x * x + y * y <= (r + 12) ** 2 and y <= 18
        return False

    def draw_aids(self, painter):
        for aid in self.aids:
            painter.save()
            painter.setTransform(self.aid_transform(aid), True)
            active = aid["id"] == self.active_aid_id
            self._draw_aid_local(painter, aid, active)
            aid_scale = 1.0 if aid.get("kind") == "ruler" else max(0.4, float(aid.get("scale", 1.0)))
            h = self._aid_rotate_handle_local(aid)
            painter.setPen(QPen(QColor(0, 206, 201, 220), 2 / aid_scale))
            painter.setBrush(QColor(0, 206, 201, 230) if active else QColor(255, 255, 255, 200))
            painter.drawLine(QPointF(0, 0), h)
            painter.drawEllipse(h, 8 / aid_scale, 8 / aid_scale)
            scale_handle = self._aid_scale_handle_local(aid)
            painter.setPen(QPen(QColor(255, 184, 77, 230), 2 / aid_scale))
            painter.setBrush(QColor(255, 184, 77, 230) if active else QColor(255, 255, 255, 210))
            painter.drawEllipse(scale_handle, 8 / aid_scale, 8 / aid_scale)
            painter.drawLine(QPointF(0, 0), scale_handle)
            # 关闭柄：红底白 ✕，触屏用户唯一能移除单把教具的入口
            close_handle = self._aid_close_handle_local(aid)
            painter.setPen(QPen(QColor(255, 255, 255, 230), 2 / aid_scale))
            painter.setBrush(QColor(214, 48, 49, 235) if active else QColor(214, 48, 49, 170))
            painter.drawEllipse(close_handle, 9 / aid_scale, 9 / aid_scale)
            tick = 4.0 / aid_scale
            painter.drawLine(QPointF(close_handle.x() - tick, close_handle.y() - tick),
                             QPointF(close_handle.x() + tick, close_handle.y() + tick))
            painter.drawLine(QPointF(close_handle.x() + tick, close_handle.y() - tick),
                             QPointF(close_handle.x() - tick, close_handle.y() + tick))
            width_handle = self._aid_width_handle_local(aid)
            if width_handle is not None:
                painter.setPen(QPen(QColor(162, 155, 254, 235), 2 / aid_scale))
                painter.setBrush(QColor(162, 155, 254, 235) if active else QColor(255, 255, 255, 210))
                painter.drawLine(QPointF(0, 0), width_handle)
                painter.drawRect(QRectF(width_handle.x() - 7 / aid_scale, width_handle.y() - 7 / aid_scale,
                                        14 / aid_scale, 14 / aid_scale))
            painter.restore()
            if aid.get("kind") == "ruler":
                self._draw_ruler_screen_overlay(painter, aid)
            elif aid.get("kind") == "protractor":
                reading = self.protractor_measurement(aid, self.aid_hover_pos, snap=self.aid_shift_pressed)
                if reading is not None:
                    center = self.aid_map(aid, 0, 0)
                    painter.save()
                    painter.setPen(QPen(QColor(0, 206, 201, 235), 1))
                    painter.setBrush(QColor(20, 20, 20, 210))
                    label_rect = QRectF(center.x() - 42, center.y() + 12, 84, 26)
                    painter.drawRoundedRect(label_rect, 4, 4)
                    painter.setFont(QFont("Microsoft YaHei", 10, QFont.Weight.Bold))
                    painter.drawText(label_rect, Qt.AlignmentFlag.AlignCenter, f"{reading:.1f}°")
                    painter.restore()

    def _screen_label_rect(self, painter, center, text, padding=7.0):
        metrics = painter.fontMetrics()
        width = metrics.horizontalAdvance(text) + padding * 2.0
        height = metrics.height() + padding
        x = max(4.0, min(self.width() - width - 4.0, center.x() - width / 2.0))
        y = max(4.0, min(self.height() - height - 4.0, center.y() - height / 2.0))
        return QRectF(x, y, width, height)

    def _draw_ruler_screen_overlay(self, painter, aid):
        geometry = self.ruler_geometry(aid)
        half = geometry["length"] / 2.0
        painter.save()
        painter.resetTransform()
        painter.setFont(QFont("Microsoft YaHei", 8))
        major_count = int(math.floor(geometry["length_mm"] / geometry["major_tick_mm"] + 1e-9))
        min_label_gap = 34.0
        view_zoom = self.board_view.zoom if self.board_view_active else 1.0
        step = max(1, int(math.ceil(min_label_gap / max(1.0, geometry["major_spacing"] * view_zoom))))
        occupied = []
        for major_index in range(major_count + 1):
            if major_index % step != 0 and major_index != major_count:
                continue
            mm_value = major_index * geometry["major_tick_mm"]
            local_x = -half + mm_value * geometry["px_per_mm"]
            anchor = self.to_view(self.aid_map(aid, local_x, geometry["bottom"] + 10.0))
            text = f"{mm_value / 10:g}cm"
            rect = self._screen_label_rect(painter, anchor, text, 4.0)
            collision_rect = rect.adjusted(-3.0, -2.0, 3.0, 2.0)
            if any(existing.intersects(collision_rect) for existing in occupied):
                continue
            occupied.append(collision_rect)
            painter.setPen(QPen(QColor(20, 20, 20, 230), 1))
            painter.setBrush(QColor(255, 248, 220, 225))
            painter.drawRoundedRect(rect, 3, 3)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        reading = self.ruler_measurement(aid, self.aid_hover_pos)
        if reading is not None:
            inv, ok = self.aid_transform(aid).inverted()
            if ok:
                local = inv.map(self.aid_hover_pos)
                local_x = max(-half, min(half, local.x()))
                anchor = self.to_view(self.aid_map(aid, local_x, geometry["bottom"] + 34.0))
                text = f"{reading:.1f} mm / {reading / 10:.2f} cm"
                painter.setFont(QFont("Microsoft YaHei", 10, QFont.Weight.Bold))
                rect = self._screen_label_rect(painter, anchor, text, 8.0)
                painter.setPen(QPen(QColor(0, 206, 201, 240), 2))
                painter.setBrush(QColor(15, 15, 15, 225))
                painter.drawRoundedRect(rect, 5, 5)
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    def _draw_aid_local(self, painter, aid, active):
        kind = aid["kind"]
        edge = QColor(30, 30, 30, 220)
        fill = QColor(255, 248, 220, 150 if active else 110)
        accent = QColor(0, 206, 201, 200)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        try:
            scale = float(aid.get("scale", 1.0))
        except (TypeError, ValueError):
            scale = 1.0
        scale = 1.0 if kind == "ruler" else max(0.4, min(3.0, scale))
        if kind == "ruler":
            geometry = self.ruler_geometry(aid)
            length = geometry["length"]
            half = length / 2.0
            top = geometry["top"]
            bottom = geometry["bottom"]
            body = QRectF(-half, top, length, geometry["width"])
            painter.setPen(QPen(edge, 1.5)); painter.setBrush(fill); painter.drawRoundedRect(body, 4, 4)
            spacing = geometry["spacing"]
            tick_count = int(math.floor(geometry["length_mm"] / geometry["tick_mm"] + 1e-9))
            for index in range(tick_count + 1):
                mm_value = index * geometry["tick_mm"]
                x = -half + mm_value * geometry["px_per_mm"]
                major_index = mm_value / geometry["major_tick_mm"]
                major = abs(major_index - round(major_index)) < 1e-6
                height = min(geometry["width"] * 0.48, 18.0) if major else (min(geometry["width"] * 0.36, 13.0) if index % 5 == 0 else min(geometry["width"] * 0.22, 8.0))
                painter.setPen(QPen(edge, 1)); painter.drawLine(QPointF(x, top), QPointF(x, top + height))
            remainder = length - tick_count * spacing
            if remainder > 1e-6:
                painter.setPen(QPen(edge, 1)); painter.drawLine(QPointF(half, top), QPointF(half, top + min(geometry["width"] * 0.48, 18.0)))
            painter.setPen(QPen(accent if active else edge, 1)); painter.drawText(QRectF(-90, top - 22, 180, 16), Qt.AlignmentFlag.AlignCenter, trf("ruler_length_mm", value=f"{geometry['length_mm']:g}"))
            reading = self.ruler_measurement(aid, self.aid_hover_pos)
            if reading is not None:
                inv, ok = self.aid_transform(aid).inverted()
                if ok:
                    local = inv.map(self.aid_hover_pos)
                    x = max(-half, min(half, local.x()))
                    painter.setPen(QPen(accent, 2)); painter.drawLine(QPointF(x, top), QPointF(x, bottom))
        elif kind == "set_square_45":
            s = aid.get("size", 260)
            poly = QPolygonF([QPointF(0, 0), QPointF(s, 0), QPointF(0, s)])
            painter.setPen(QPen(edge, 1.5)); painter.setBrush(fill); painter.drawPolygon(poly)
            # 45° 角平分线从直角顶点画到斜边中点 (s/2, s/2) 为止，不再画到 (s,s) 穿出斜边。
            painter.setPen(QPen(edge, 1)); painter.drawLine(QPointF(0, 0), QPointF(s * 0.5, s * 0.5))
            painter.setFont(QFont("Microsoft YaHei", 9, QFont.Weight.Bold))
            painter.drawText(QRectF(s * 0.55, s * 0.55, 60, 18), Qt.AlignmentFlag.AlignLeft, "45°")
        elif kind == "set_square_30":
            s = aid.get("size", 280); width = s; height = s / math.sqrt(3)
            poly = QPolygonF([QPointF(0, 0), QPointF(width, 0), QPointF(0, height)])
            painter.setPen(QPen(edge, 1.5)); painter.setBrush(fill); painter.drawPolygon(poly)
            # 三角板 (0,0)=(width,0)=(0,height)：(0,0) 是 90° 顶点，(width,0) 是 30° 顶点，
            # (0,height) 是 60° 顶点。把 30° 标在右下底角、60° 标在左上斜角，与几何对齐。
            painter.setFont(QFont("Microsoft YaHei", 9, QFont.Weight.Bold))
            painter.drawText(QRectF(width - 40, 10, 50, 16), Qt.AlignmentFlag.AlignLeft, "30°")
            painter.drawText(QRectF(10, height - 18, 50, 16), Qt.AlignmentFlag.AlignLeft, "60°")
        elif kind == "protractor":
            try:
                r = float(aid.get("radius", 160))
            except (TypeError, ValueError):
                r = 160.0
            r = max(20.0, r)
            painter.setPen(QPen(edge, 1.5)); painter.setBrush(fill)
            path = QPainterPath(); path.moveTo(-r, 0); path.arcTo(QRectF(-r, -r, 2 * r, 2 * r), 180, -180); path.closeSubpath(); painter.drawPath(path)
            painter.setPen(QPen(edge, 1)); painter.drawLine(QPointF(-r, 0), QPointF(r, 0))
            # 所有 1 度刻度都在局部坐标中绘制，缩放由 aid_transform 统一处理。
            # 标签仅根据缩放后的弧长间距稀疏化，不会改变刻度的角度或位置。
            screen_degree_spacing = math.radians(1) * r * scale
            label_step = 5 if screen_degree_spacing >= 5 else (10 if screen_degree_spacing >= 2.5 else 30)
            for deg in range(181):
                rad = math.radians(deg)
                direction = QPointF(math.cos(math.pi - rad), -math.sin(rad))
                outer = direction * r
                if deg % 10 == 0:
                    inner_len = 20
                elif deg % 5 == 0:
                    inner_len = 14
                else:
                    inner_len = 7
                inner = direction * (r - inner_len)
                painter.setPen(QPen(edge, 1)); painter.drawLine(outer, inner)
                if deg % 5 == 0 and deg % label_step == 0:
                    label_pos = direction * (r - 30)
                    painter.setFont(QFont("Microsoft YaHei", 7))
                    painter.drawText(QRectF(label_pos.x() - 13, label_pos.y() - 7, 26, 14), Qt.AlignmentFlag.AlignCenter, str(deg))
                    # 内圈显示从右端起算的反向读数，测量时两侧基线均可直接读取。
                    if deg not in (0, 90, 180) and label_step >= 10:
                        reverse_pos = direction * (r - 49)
                        painter.setFont(QFont("Microsoft YaHei", 6))
                        painter.drawText(QRectF(reverse_pos.x() - 11, reverse_pos.y() - 6, 22, 12), Qt.AlignmentFlag.AlignCenter, str(180 - deg))
            reading = self.protractor_measurement(aid, self.aid_hover_pos, snap=self.aid_shift_pressed)
            if reading is not None:
                inv, ok = self.aid_transform(aid).inverted()
                if ok:
                    local = inv.map(self.aid_hover_pos)
                    distance = max(1.0, math.hypot(local.x(), local.y()))
                    ray = QPointF(local.x() * r / distance, local.y() * r / distance)
                    painter.setPen(QPen(accent, 2)); painter.drawLine(QPointF(0, 0), ray)
                    painter.setBrush(accent); painter.drawEllipse(ray, 4, 4)
            painter.setBrush(QColor(edge)); painter.drawEllipse(QPointF(0, 0), 3, 3)

    def draw_magnifier(self, painter):
        if not self.magnifier_pixmap or self.magnifier_pixmap.isNull():
            return
        dpr = self.magnifier_pixmap.devicePixelRatio() or 1.0
        radius = self.magnifier_size / 2
        center = self.to_view(self.mouse_pos)
        target = QRectF(center.x() - radius, center.y() - radius, self.magnifier_size, self.magnifier_size)
        src_side = self.magnifier_size / self.magnifier_zoom
        source = QRectF((center.x() - src_side / 2) * dpr, (center.y() - src_side / 2) * dpr, src_side * dpr, src_side * dpr)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        clip = QPainterPath()
        clip.addEllipse(target)
        painter.setClipPath(clip)
        painter.fillRect(target, QColor("#101010"))
        painter.drawPixmap(target, self.magnifier_pixmap, source)
        painter.restore()
        painter.setPen(QPen(QColor(0, 206, 201, 235), 3))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(target)
        badge = QRectF(target.center().x() - 34, target.bottom() + 6, 68, 22)
        painter.setBrush(QColor(0, 0, 0, 170))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(badge, 8, 8)
        painter.setPen(QPen(QColor("#00cec9")))
        painter.setFont(QFont("Microsoft YaHei", 10, QFont.Weight.Bold))
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, f"{int(self.magnifier_zoom * 100)}%")
        record_magnifier_paint(self, painter, target, source)

    def draw_spotlight(self, painter):
        """暗化全屏，只在跟随鼠标的圆形亮区透出底层批注/桌面。"""
        rect = self.rect()
        w, h = rect.width(), rect.height()
        if w < 2 or h < 2:
            return
        radius = self.spotlight_radius
        center = self.to_view(self.mouse_pos)
        # HiDPI：按设备像素率创建 overlay，避免高分屏下暗化层/亮区边缘被放大模糊
        dpr = self.devicePixelRatio() or 1.0
        dev_w, dev_h = int(round(w * dpr)), int(round(h * dpr))
        overlay = self._spotlight_overlay
        if overlay is None or overlay.width() != dev_w or overlay.height() != dev_h:
            overlay = QPixmap(dev_w, dev_h)
            overlay.setDevicePixelRatio(dpr)
            self._spotlight_overlay = overlay
        # 先把整层填成半透明黑，再在亮区圆里用 DestinationOut 挖洞，让该处透出底层
        overlay.fill(QColor(0, 0, 0, 190))
        p = QPainter(overlay)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255))   # DestinationOut 只看 alpha，颜色无所谓
        # overlay 设了 devicePixelRatio，painter 坐标按逻辑像素，圆心/半径用逻辑值即可
        p.drawEllipse(center, radius, radius)
        p.end()
        painter.drawPixmap(0, 0, overlay)
        # 亮区描边，便于看清边界
        painter.setPen(QPen(QColor(255, 230, 0, 200), 3))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(center, radius, radius)

    def _paint_pan_preview(self, painter):
        """Reuse one bounded, native-resolution frame during dense ink pans."""
        if (not self.whiteboard_mode or not self.is_roaming or len(self.all_segments) < 2048
                or len(self._board_gesture.ids) > 1 or self.background_template != "none"
                or self.image_items or self.shape_items or self.text_items or self.aids
                or getattr(self, '_teaching_ppt_background', None) is not None):
            return False
        view = self.board_view
        dpr = self.devicePixelRatioF()
        key = (self.content_revision, id(self.all_segments), len(self.all_segments),
               self.board_style, self.size(), dpr, view.zoom)
        # Round the preview translation only. The camera retains full precision.
        pad = round(min(self.width(), self.height()) * dpr * .16)
        if self._pan_frame is not None:
            previous, x, y, image = self._pan_frame
            dx, dy = round((view.x-x)*dpr), round((view.y-y)*dpr)
            if previous != key or max(abs(dx), abs(dy)) > pad:
                self._pan_frame = None
        if self._pan_frame is None:
            width = math.ceil(self.width()*dpr) + 2*pad
            height = math.ceil(self.height()*dpr) + 2*pad
            if width * height > 12_000_000:
                return False
            image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
            if image.isNull():
                return False
            image.setDevicePixelRatio(dpr)
            image.fill(self.board_background())
            frame = QPainter(image)
            try:
                frame.setRenderHints(painter.renderHints())
                margin = pad/dpr
                frame.translate(margin, margin)
                frame.setWorldTransform(view.transform(), True)
                bounds = QRectF(self.rect()).adjusted(-margin, -margin, margin, margin)
                self.draw_segments(frame, self.all_segments, clip=view.document_rect(bounds))
            finally:
                frame.end()
            self._pan_frame = key, view.x, view.y, image
            dx = dy = 0
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        painter.drawImage(QPointF((dx-pad)/dpr, (dy-pad)/dpr), image)
        return True

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        # Reuse the full redraw on entering roam mode to prepare the first drag.
        # A material grab only needs a small patch, never prime a frame for it.
        preparing = self._prepare_pan_frame and not getattr(self, '_sampling_material', False)
        if preparing:
            self._prepare_pan_frame = False
        if preparing or self._pan_point is not None or self._board_gesture.ids:
            if self._paint_pan_preview(painter):
                return
        # 只重画失效的那块。画布是全屏的，而打一个字只改一框：整屏填背景加逐个对象
        # 重绘实测 9.5ms/帧（白板模式），是每键耗时里最大的一项。裁剪之后 Qt 光栅化
        # 只处理这块，draw_content 里再按包围盒把画不到的对象跳过。
        clip = QRectF(event.rect())
        painter.setClipRect(clip)
        # Fill a stable canvas rectangle, not the dirty rectangle itself. At
        # fractional devicePixelRatio (125%/150%), antialiasing a dirty edge at
        # a partial device pixel leaves translucent seams in the backing store.
        # On this translucent window those seams reveal the desktop as boxes or
        # stray lines. The clip still limits rasterization to the dirty region.
        painter.fillRect(self.rect(), self.board_background())
        practice_slide = getattr(self, '_teaching_ppt_background', None)
        if (practice_slide is not None and self.panel.runtime_context.paths.practice
                and getattr(self, '_ppt_annotation', None) is not None and self._ppt_annotation.active):
            painter.drawImage(self.rect(), practice_slide)
        if self.board_view_active:
            painter.setWorldTransform(self.board_view.transform())
            clip = self.board_view.document_rect(clip)
        if self.whiteboard_mode:
            render_background(painter, self.background_template, clip,
                              colors={"background": self.board_background()}, options=self.background_options)
        # 穿透模式下不画编辑 HUD，那时编辑中的框得走常态渲染，不能跳过。
        editing = self.editing_text_item() if self.is_drawing_mode else None
        self.draw_content(painter, clip=clip,
                          skip_text_id=None if editing is None else editing["id"])
        # 穿透模式下不绘制任何交互 HUD（选择框 / 拖拽框 / 预览图形 / 光标圈），
        # 只保留已落墨的批注内容，避免画布层残留会误导用户的叠加元素。
        if self.is_drawing_mode:
            if self.preview_shape:
                preview = dict(self.preview_shape)
                preview["color"] = QColor(self.pen_color)
                preview["width"] = max(1, self.pen_width)
                self.draw_shape_item(painter, preview)
            if self.text_drag_rect is not None:
                # 拖拽定框的预览：虚线矩形，跟 SHAPE 的实时预览同一套交互语言
                painter.save()
                painter.setPen(QPen(QColor(self.pen_color), 1.0, Qt.PenStyle.DashLine))
                painter.setBrush(QColor(120, 140, 170, 30))
                painter.drawRect(self.text_drag_rect)
                painter.restore()
            if editing is not None:
                # 编辑中的框带虚框和空槽提示画一次；常态渲染与导出都不含这些辅助图元
                self.draw_text_item(painter, editing, editing=True)
                self._draw_active_slot(painter, editing)
                self._draw_caret(painter, editing)
            if self.draw_state == "SHAPE" and self.pending_points:
                preview = self.build_point_shape(self.shape_type, self.pending_points + [QPointF(self.mouse_pos)])
                if preview:
                    painter.setOpacity(0.65)
                    self.draw_shape_item(painter, preview)
                    painter.setOpacity(1.0)
                painter.setPen(QPen(QColor(255, 255, 255, 230), 1))
                painter.setBrush(QColor(self.pen_color))
                for p in self.pending_points:
                    painter.drawEllipse(p, 4, 4)
            if self.selected_ids:
                # selection_handles() 在包围盒为空时返回 {}（选中 id 已失效等边界情况）。
                # 这里不判空直接 handles["scale"] 会在 paintEvent 里抛 KeyError，
                # 而 PyQt6 遇到虚函数里的未捕获异常会直接终止进程。
                handles = self.selection_handles()
                if handles:
                    rect = self.selection_bounds()
                    painter.setPen(QPen(QColor(0, 206, 201, 230), 2))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRect(rect)
                    painter.setBrush(QColor(0, 206, 201, 230))
                    painter.drawRect(handles["scale"])
                    painter.drawEllipse(handles["rotate"])
                    painter.drawLine(QPointF(rect.center().x(), rect.top()), handles["rotate"].center())
            if self.selection_rect is not None:
                painter.setPen(QPen(QColor(255, 255, 255, 220), 1, Qt.PenStyle.DashLine))
                painter.setBrush(QColor(0, 206, 201, 35))
                painter.drawRect(QRectF(self.selection_rect).normalized())
            if self.draw_state == "ERASER" and self.eraser_type == "CIRCLE":
                r = int(self.eraser_size / 2)
                painter.setPen(QPen(QColor(0, 255, 255, 200), 2))
                painter.setBrush(QColor(0, 255, 255, 30))
                painter.drawEllipse(self.mouse_pos, r, r)
            self.palm_eraser.paint(painter)
            if self.draw_state == "MARKER" and self.palm_eraser.cursor is None:
                r = max(3, int(self.marker_width / 2))
                preview_color = QColor(self.marker_color)
                preview_color.setAlpha(max(10, min(255, self.marker_alpha)))
                painter.setPen(QPen(QColor(255, 255, 255, 160), 1))
                painter.setBrush(preview_color)
                painter.drawEllipse(self.mouse_pos, r, r)
            if self.any_hold_in_progress():
                self.draw_hold_rings(painter)
            if self.draw_state == "LASER":
                self.draw_laser(painter)
            if self.draw_state in ("MAGNIFIER", "SPOTLIGHT"):
                painter.save()
                painter.resetTransform()
                if self.draw_state == "MAGNIFIER":
                    self.draw_magnifier(painter)
                else:
                    self.draw_spotlight(painter)
                painter.restore()
        if self.aids:
            self.draw_aids(painter)

    def mousePressEvent(self, event):
        # 画布上的一次左键点击先收起所有临时子菜单；本次事件继续进入
        # 正常绘图/选择路径，不要求用户再点一次才能落墨。
        self._ink_timestamp = event_time(event)
        if self.panel and event.button() == Qt.MouseButton.LeftButton:
            self.panel.show_only_sub(None)
        if self.is_roaming:
            if not self._touch_synthesized(event) and event.button() == Qt.MouseButton.LeftButton:
                self._cancel_teaching_roam()
                self._teaching_roam_action = begin_roam_action(self, "pan", "mouse")
                try:
                    self.cancel_page_pen_return()
                    self._pan_point = event.position()
                    self.setCursor(Qt.CursorShape.ClosedHandCursor)
                    event.accept()
                except Exception:
                    self._cancel_teaching_roam()
                    raise
            return
        if event.button() == Qt.MouseButton.LeftButton and not self._touch_synthesized(event):
            self.consume_page_pen_return()
        if not self.is_drawing_mode: return
        if event.button() == Qt.MouseButton.LeftButton and not self._tablet_forwarding:
            try:
                self._mouse_stroke_device_type = event.pointingDevice().type()
            except (AttributeError, RuntimeError):
                self._mouse_stroke_device_type = QInputDevice.DeviceType.Mouse
        if self._touch_synthesized(event):
            return          # 多指已接管，这是 Windows 为主接触点补发的鼠标消息
        pos = self.to_document(event.position())
        if event.button() == Qt.MouseButton.RightButton:
            if self.draw_state == "SHAPE":
                self.cancel_pending_points()
                return
            # 聚光灯右键退出 → 回到批注笔
            if self.draw_state == "SPOTLIGHT" and self.panel is not None:
                self.panel.set_tool("PEN", self.panel.btn_pen)
                track_event("spotlight_exited", via="right_click")
                return
            # 右键点中辅助工具 → 移除
            aid, _mode = self.aid_hit(pos)
            if aid is not None:
                self.remove_aid(aid["id"])
                track_event("aid_removed", kind=aid["kind"])
            return
        # 只有左键/笔尖接触才能启动一笔或拖动对象；右键已在上面单独处理，
        # 中键/笔侧键不能重置 pending_undo 或把一笔切成两段。
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self.current_pressure = self.event_pressure(event)
        self.drag_moved = False    # 本次按下是否真的拖动过（纯点选不触发吸附/变换埋点）
        self._discard_teaching_edit()
        # An abandoned marquee must not overwrite this press's click selection.
        self.selection_rect = self.selection_start = None
        # 辅助工具优先：任意绘图态下都能拖动已放置的教具
        aid, mode = self.aid_hit(pos)
        if aid is not None and mode == "close" and self.draw_state != "MAGNIFIER":
            self.remove_aid(aid["id"])           # 触屏可点的移除入口（等价于鼠标右键）
            track_event("aid_removed", kind=aid["kind"], via="close_handle")
            return
        if aid is not None and self.draw_state != "MAGNIFIER":
            inv, invertible = self.aid_transform(aid).inverted()
            start_local_y = inv.map(QPointF(pos)).y() if invertible else 0.0
            self.active_aid_id = aid["id"]
            self.aid_drag = {
                "id": aid["id"],
                "mode": mode,
                "start": QPointF(pos),
                "origin_pos": QPointF(aid["pos"]),
                "origin_rot": float(aid.get("rotation", 0.0)),
                "origin_span": float(aid.get("span", 70.0)),
                "origin_scale": float(aid.get("scale", 1.0)),
                "origin_length_mm": float(aid.get("length_mm", 150.0)),
                "origin_width": self.ruler_width(aid) if aid.get("kind") == "ruler" else 36.0,
                "start_local_y": start_local_y,
                "start_pointer_angle": math.degrees(math.atan2(pos.y() - aid["pos"].y(), pos.x() - aid["pos"].x())),
                "start_pointer_distance": max(1.0, math.hypot(pos.x() - aid["pos"].x(), pos.y() - aid["pos"].y())),
                # 进入教具拖拽前把当前工具体存到 aid_drag，松开时原样恢复，
                # 否则 draw_state 永久停留在 "AID"、之后画布点击匹配不到任何工具分支。
                "prev_draw_state": self.draw_state,
            }
            self.draw_state = "AID"
            self.update()
            return
        # Capture the teaching context at press, never at a later release/step.
        self._teaching_edit = self._begin_teaching_edit(pos)
        # Pen and eraser undo records only touched content, not the whole page.
        self._finish_erase()
        if self.draw_state == "ERASER":
            self.pending_undo = {self.DELTA_MARK: "erase", "samples": []}
        else:
            self.pending_undo = None if self.draw_state in ("PEN", "MARKER", "LASER") else self.capture_page()
        if self.draw_state == "LASER":
            self._discard_teaching_laser_operations()
            events = getattr(self.panel, "teaching_events", None)
            if events is not None:
                self._teaching_laser_trace_operation = events.begin_operation("laser.trace")
            self._teaching_laser_moved = False
            self._teaching_laser_start = QPointF(pos)
            self.laser_trail = []
            self.push_laser_point(pos)
            self.update()
            return
        if self.draw_state == "SELECT":
            handle = self.hit_selection_handle(pos) if self.selected_ids else None
            if handle:
                self.drag_action = handle
                self.drag_start = pos
                self.move_originals = self.capture_selection_state()
                self.transform_center = self.selection_bounds().center()
                self.transform_start_distance = max(1, self.point_distance(self.transform_center, QPointF(pos)))
                self.transform_start_angle = self.point_angle(self.transform_center, QPointF(pos))
            elif self.selected_ids and self.selection_bounds().contains(QPointF(pos)):
                self.drag_action = "move"
                self.drag_start = pos
                self.move_originals = self.capture_selection_state()
            else:
                hit = self.hit_object_at(pos)
                if self.selected_ids and not self.selection_bounds().contains(QPointF(pos)) and hit is None:
                    self.selected_ids.clear()
                    self.drag_action = "select"
                    self.selection_start = pos
                    self.selection_rect = QRectF(QPointF(pos), QPointF(pos))
                    if self.panel:
                        self.panel.sync_selection_controls()
                        self.panel.position_selection_panel(QRectF())
                    self.update()
                    return
                if hit is not None:
                    # 单击直接选中对象，并允许按住直接拖动
                    self.selected_ids = {hit}
                    self.drag_action = "move"
                    self.drag_start = pos
                    self.move_originals = self.capture_selection_state()
                    if self.panel:
                        self.panel.sync_selection_controls()
                        self.panel.position_selection_panel(self.selection_bounds())
                    track_event("selection_click")
                    self.update()
                else:
                    self.drag_action = "select"
                    self.selection_start = pos
                    self.selection_rect = QRectF(QPointF(pos), QPointF(pos))
        elif self.draw_state == "TEXT":
            editing = self.editing_text_item()
            if editing is not None and self.text_bounds(editing).contains(QPointF(pos)):
                # 正在编辑这一框：点击是「把插入点移到这里」，不是新建
                self.set_editing_slot_at(pos)
                return
            hit = self.text_at(pos)
            if editing is not None and (hit is None or hit["id"] != editing["id"]):
                self.end_text_edit()        # 点到别处：先收束当前这一框
            if hit is not None:
                self.begin_text_edit(hit)
            else:
                self.selected_ids.clear()
                self.text_drag_start = QPointF(pos)
                self.text_drag_rect = QRectF(QPointF(pos), QPointF(pos))
        elif self.draw_state == "SHAPE":
            self.selected_ids.clear()
            if self.shape_type in self.POINT_SHAPES:
                self.add_pending_point(pos)      # 平面图形：逐点确认
            else:
                self.shape_start = pos           # 立体图形：拖拽
                self.preview_shape = self.make_shape_item(QRectF(QPointF(pos), QPointF(pos)))
        elif self.draw_state in ("PEN", "MARKER"):
            # 又落新笔：先清掉上一笔的停笔计时，避免旧笔在新笔画到一半时突然定形
            self._cancel_smart_recognition(drop_pending=True)
            if self.selected_ids:
                previous_selection = self.selection_bounds().adjusted(-48, -48, 48, 48)
                self.update(previous_selection.toAlignedRect())
            self.selected_ids.clear()
            self._begin_stroke(pos)
            self._start_smart_hold(pos)
            if self.draw_state == "MARKER":
                track_event("marker_stroke_start", color=self.marker_color.name(), width=self.marker_width, alpha=self.marker_alpha)
            else:
                track_event("stroke_start", color=self.pen_color.name(), width=self.pen_width)
        elif self.draw_state == "ERASER":
            self.last_erase_point = pos
            track_event("erase_start", eraser_type=self.eraser_type, size=self.eraser_size)
            self.execute_erase(pos)

    def tabletEvent(self, event):
        """Keep native pen pressure/timestamps, avoiding mouse synthesis."""
        kinds = {QEvent.Type.TabletPress: QEvent.Type.MouseButtonPress,
                 QEvent.Type.TabletMove: QEvent.Type.MouseMove,
                 QEvent.Type.TabletRelease: QEvent.Type.MouseButtonRelease}
        kind = kinds.get(event.type())
        if kind is None:
            event.accept()
            return
        self._native_pen_devices.add(event.pointingDevice().systemId())
        proxy = QMouseEvent(kind, event.position(), event.globalPosition(), event.button(), event.buttons(), event.modifiers())
        proxy.timestamp = event.timestamp
        proxy._ink_pressure = self.current_pressure if kind == QEvent.Type.MouseButtonRelease else event.pressure()
        self._tablet_forwarding = True
        try:
            handler = {QEvent.Type.MouseButtonPress: self.mousePressEvent,
                       QEvent.Type.MouseMove: self.mouseMoveEvent,
                       QEvent.Type.MouseButtonRelease: self.mouseReleaseEvent}[kind]
            handler(proxy)
        finally:
            self._tablet_forwarding = False
        event.accept()

    @teaching_spotlight_move
    @teaching_magnifier_move
    def mouseMoveEvent(self, event):
        self._ink_timestamp = event_time(event)
        if self._touch_synthesized(event):
            return
        if self.is_roaming:
            try:
                if self._pan_point is not None and event.buttons() & Qt.MouseButton.LeftButton:
                    delta = event.position() - self._pan_point
                    self._pan_point = event.position()
                    self.board_view.x += delta.x()
                    self.board_view.y += delta.y()
                    self.view_changed()
                event.accept()
            except Exception:
                self._cancel_teaching_roam()
                raise
            return
        pos = self.to_document(event.position())
        previous_mouse = self.mouse_pos
        first_new_segment = len(self.all_segments)
        self.mouse_pos = pos
        self.aid_hover_pos = QPointF(pos)
        self.aid_shift_pressed = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if self.aids:
            for aid in reversed(self.aids):
                if aid.get("kind") == "protractor" and self.protractor_measurement(aid, pos, snap=self.aid_shift_pressed) is not None:
                    break
                if aid.get("kind") == "ruler" and self.ruler_measurement(aid, pos) is not None:
                    break
        self.current_pressure = self.event_pressure(event)
        if self.is_drawing_mode and self.aid_drag and (event.buttons() & Qt.MouseButton.LeftButton):
            aid = self.find_aid(self.aid_drag["id"])
            if aid is not None:
                mode = self.aid_drag["mode"]
                if mode == "move":
                    delta = QPointF(pos) - self.aid_drag["start"]
                    aid["pos"] = self.aid_drag["origin_pos"] + delta
                elif mode == "rotate":
                    start_angle = self.aid_drag["start_pointer_angle"]
                    current_angle = math.degrees(math.atan2(pos.y() - aid["pos"].y(), pos.x() - aid["pos"].x()))
                    delta_angle = (current_angle - start_angle + 180.0) % 360.0 - 180.0
                    aid["rotation"] = self.aid_drag["origin_rot"] + delta_angle
                elif mode == "width" and aid.get("kind") == "ruler":
                    inv, ok = self.aid_transform(aid).inverted()
                    if ok:
                        local_y = inv.map(QPointF(pos)).y()
                        delta = (local_y - self.aid_drag.get("start_local_y", local_y)) * 2.0
                        aid["width"] = round(clamp_ruler_width(self.aid_drag.get("origin_width", 36.0) + delta), 1)
                elif mode == "scale":
                    distance = max(1.0, math.hypot(pos.x() - aid["pos"].x(), pos.y() - aid["pos"].y()))
                    ratio = distance / self.aid_drag["start_pointer_distance"]
                    if aid.get("kind") == "ruler":
                        aid["length_mm"] = max(10.0, min(1000.0, round(self.aid_drag.get("origin_length_mm", 150.0) * ratio, 1)))
                    else:
                        aid["scale"] = max(0.4, min(3.0, round(self.aid_drag["origin_scale"] * ratio, 3)))
                self.update()
                return
        if self.is_drawing_mode and self.draw_state == "LASER":
            if event.buttons() & Qt.MouseButton.LeftButton:
                self._teaching_laser_moved = self._teaching_laser_moved or (
                    self._teaching_laser_start is not None and pos != self._teaching_laser_start)
                self.push_laser_point(pos)
            self.update()
            return
        if self.is_drawing_mode and self.draw_state == "SELECT" and (event.buttons() & Qt.MouseButton.LeftButton):
            if self.drag_action in ("move", "scale", "rotate") and pos != self.drag_start:
                self.drag_moved = True
            if self.drag_action == "move" and self.drag_start and self.move_originals:
                delta = QPointF(pos - self.drag_start)
                self.restore_selection_state(self.move_originals)
                self.move_selection(delta)
                if self.panel:
                    self.panel.position_selection_panel(self.selection_bounds())
            elif self.drag_action == "scale" and self.move_originals and self.transform_center:
                self.restore_selection_state(self.move_originals)
                distance = max(1, self.point_distance(self.transform_center, QPointF(pos)))
                self.scale_selection(distance / self.transform_start_distance, emit_event=False)
                if self.panel:
                    self.panel.position_selection_panel(self.selection_bounds())
            elif self.drag_action == "rotate" and self.move_originals and self.transform_center:
                self.restore_selection_state(self.move_originals)
                angle = self.point_angle(self.transform_center, QPointF(pos))
                self.rotate_selection(angle - self.transform_start_angle, emit_event=False)
                if self.panel:
                    self.panel.position_selection_panel(self.selection_bounds())
            elif self.drag_action == "select" and self.selection_start:
                self.selection_rect = QRectF(QPointF(self.selection_start), QPointF(pos))
        elif self.is_drawing_mode and self.draw_state in ("PEN", "MARKER") and (event.buttons() & Qt.MouseButton.LeftButton):
            if self.last_point is None:
                # 上一笔刚被「停笔」定形，而笔一直没抬起：就地另起一笔，书写不中断
                self._begin_stroke(pos, snapshot=True)
                self._start_smart_hold(pos)
            else:
                self.current_stroke_points.append(QPointF(pos))
                self.add_smooth_segments(pos)
                self._track_smart_hold(pos)
        elif self.is_drawing_mode and self.draw_state == "SHAPE" and (event.buttons() & Qt.MouseButton.LeftButton) and self.shape_start:
            self.preview_shape = self.make_shape_item(QRectF(QPointF(self.shape_start), QPointF(pos)))
        elif (self.is_drawing_mode and self.draw_state == "TEXT"
                and (event.buttons() & Qt.MouseButton.LeftButton) and self.text_drag_start is not None):
            self.text_drag_rect = QRectF(self.text_drag_start, QPointF(pos)).normalized()
        elif self.is_drawing_mode and self.draw_state == "ERASER" and (event.buttons() & Qt.MouseButton.LeftButton):
            self.execute_erase_path(pos)
        if self.is_drawing_mode and self.draw_state in ("PEN", "MARKER") and not self.aids:
            if self._live_ink is None:
                self.repaint_ink(self.all_segments[first_new_segment:], previous_mouse)
        elif self.is_drawing_mode and self.draw_state == "ERASER" and not self.aids:
            reach = self.eraser_size / 2.0 + 3.0
            for point in (previous_mouse, self.mouse_pos):
                self.update(QRectF(point.x() - reach, point.y() - reach,
                                   reach * 2, reach * 2).toAlignedRect())
        else:
            self.update()

    def execute_erase(self, pos):
        r_sq = (self.eraser_size / 2) ** 2
        point = QPointF(pos)
        px, py = float(pos.x()), float(pos.y())
        r = self.eraser_size / 2.0
        cache = self._stroke_geometry_cache
        cache.sync(self.all_segments, GROUPED_STYLES, self.segment_ink_radius)
        dirty = QRectF(px - r - 3, py - r - 3, 2 * r + 6, 2 * r + 6)
        previous_items = (self.shape_items, self.text_items, self.image_items)
        had_selection = bool(self.selected_ids)
        sample = {} if self._is_erase_delta(self.pending_undo) else None
        candidates = cache.segments_in_rect(QRectF(px - r, py - r, 2 * r, 2 * r))
        if self.eraser_type == "CIRCLE":
            removed = [s for s in candidates if self.point_to_segment_distance_sq(pos, s["line"]) < r_sq]
        else:
            hit_id = next((s["id"] for s in candidates
                           if self.point_to_segment_distance_sq(pos, s["line"]) < r_sq), None)
            removed = cache.segments_for_object(hit_id) if hit_id is not None else []
        if removed:
            if sample is not None:
                sample["segments"] = [(position, clone_segment(segment))
                    for position, segment in cache.indexed_segments(removed)]
            dirty = dirty.united(cache.remove_segments(
                self.all_segments, removed, GROUPED_STYLES, self.segment_ink_radius))
        objects_changed = False
        if self.eraser_type == "CIRCLE":
            # Preserve list identity on blank samples. This avoids allocating
            # replacement lists for every pointer event when nothing is hit.
            shape_before = self.shape_items
            kept_shape = None
            for index, item in enumerate(shape_before):
                if self._shape_outline_hit(px, py, item, r):
                    if kept_shape is None:
                        kept_shape = shape_before[:index]
                    objects_changed = True
                elif kept_shape is not None:
                    kept_shape.append(item)
            if kept_shape is not None:
                self.shape_items = kept_shape

            text_before = self.text_items
            kept_text = None
            for index, item in enumerate(text_before):
                if self.text_bounds(item).contains(point):
                    if kept_text is None:
                        kept_text = text_before[:index]
                    objects_changed = True
                elif kept_text is not None:
                    kept_text.append(item)
            if kept_text is not None:
                self.text_items = kept_text

            if not self.preserve_original_images:
                image_before = self.image_items
                kept_image = None
                for index, item in enumerate(image_before):
                    if self.image_bounds(item).contains(point):
                        if kept_image is None:
                            kept_image = image_before[:index]
                        objects_changed = True
                    elif kept_image is not None:
                        kept_image.append(item)
                if kept_image is not None:
                    self.image_items = kept_image
        else:
            hit_shape = next((item["id"] for item in self.shape_items
                              if self._shape_outline_hit(px, py, item, r)), None)
            if hit_shape:
                self.shape_items = [item for item in self.shape_items if item["id"] != hit_shape]
                objects_changed = True
            hit_text = next((item["id"] for item in self.text_items
                             if self.text_bounds(item).contains(point)), None)
            if hit_text:
                self.text_items = [item for item in self.text_items if item["id"] != hit_text]
                objects_changed = True
            if not self.preserve_original_images:
                hit_image = next((item["id"] for item in self.image_items
                                  if self.image_bounds(item).contains(point)), None)
                if hit_image:
                    self.image_items = [item for item in self.image_items if item["id"] != hit_image]
                    objects_changed = True
        if self.selected_ids and (removed or objects_changed):
            alive = ({t["id"] for t in self.text_items}
                     | {s["id"] for s in self.shape_items}
                     | {i["id"] for i in self.image_items})
            before = len(self.selected_ids)
            self.selected_ids = {object_id for object_id in self.selected_ids
                                 if object_id in alive or object_id in cache.object_bounds}
            if self.panel and len(self.selected_ids) != before:
                self.panel.sync_selection_controls()
                self.panel.position_selection_panel(self.selection_bounds())
        for previous, current, bounds, key, clone in zip(previous_items,
                (self.shape_items, self.text_items, self.image_items),
                (self.shape_bounds, self.text_paint_bounds, self.image_bounds),
                ("shapes", "texts", "images"),
                (self.clone_shape, self.clone_text_item, self.clone_image)):
            if len(previous) != len(current):
                retained = {id(item) for item in current}
                for position, item in enumerate(previous):
                    if id(item) not in retained:
                        if sample is not None:
                            sample.setdefault(key, []).append((position, clone(item)))
                        dirty = dirty.united(bounds(item).adjusted(-2, -2, 2, 2))
        if sample:
            self.pending_undo["samples"].append(sample)
        if had_selection:
            self.update()  # Selection handles may span several disconnected objects.
        else:
            self.update(dirty.toAlignedRect())

    def execute_erase_path(self, pos):
        if not self.last_erase_point:
            self.last_erase_point = pos
        dx = pos.x() - self.last_erase_point.x()
        dy = pos.y() - self.last_erase_point.y()
        distance = math.hypot(dx, dy)
        steps = max(1, int(distance / max(2, self.eraser_size * 0.25)))
        start = self.last_erase_point
        for step in range(1, steps + 1):
            t = step / steps
            point = QPointF(start.x() + dx * t, start.y() + dy * t)
            self.execute_erase(point)
        self.last_erase_point = pos

    @measurement_drag
    def mouseReleaseEvent(self, event):
        self._ink_timestamp = event_time(event)
        pos = self.to_document(event.position())
        if self.is_roaming:
            if self._touch_synthesized(event) or event.button() != Qt.MouseButton.LeftButton:
                return
            token, self._teaching_roam_action = self._teaching_roam_action, None
            try:
                self._pan_point = None
                self._end_pan_preview()
                self.setCursor(Qt.CursorShape.OpenHandCursor)
                event.accept()
                finish_roam_action(self, token)
            finally:
                cancel_roam_action(token)
            return
        if self._touch_synthesized(event):
            return
        # 与 mousePressEvent 对称：右键/中键释放不能结束仍按着的左键笔画、清掉停笔计时。
        if event.button() != Qt.MouseButton.LeftButton:
            return
        edit, self._teaching_edit = self._teaching_edit, None
        recognition = self._take_teaching_recognition()
        try:
            action = self.drag_action
            selection_method = "rectangle" if self.selection_rect is not None else "click"
            if self.aid_drag is not None:
                # 先把暂存的绘图工具恢复回去，否则 draw_state 停在 "AID"，
                # 后续输入匹配不到任何工具分支，导致画布「点不动」直到重选工具。
                prev = self.aid_drag.get("prev_draw_state")
                if prev is not None and prev != "AID" and self.draw_state == "AID":
                    self.draw_state = prev
                self.aid_drag = None
                self.update()
                if self.panel:
                    self.panel.heartbeat_refresh()
                return
            if self.draw_state == "LASER":
                self.pending_undo = None
                events = getattr(self.panel, "teaching_events", None)
                trace = self._teaching_laser_trace_operation
                self._teaching_laser_trace_operation = None
                moved, points = self._teaching_laser_moved, len(self.laser_trail)
                try:
                    self.update()
                    if self.panel:
                        self.panel.heartbeat_refresh()
                    if events is not None and trace is not None:
                        events.emit_result(trace, "laser.trace", "success" if moved else "cancelled",
                                           {"points": points if moved else 0})
                finally:
                    if events is not None:
                        events.discard_operation(trace)
                return
            if self.draw_state == "SELECT" and self.selection_rect is not None:
                self.select_objects_in_rect(self.selection_rect)
                self.selection_rect = None
                self.selection_start = None
            if self.draw_action_changed() and getattr(self, "drag_moved", False):
                track_event("selection_transformed", action=self.drag_action, count=len(self.selected_ids))
                if self.drag_action == "move":
                    self.snap_moved_line()       # 真的拖动过单条直线才做端点吸附，纯点选不动它
            if self.draw_state == "SHAPE" and self.preview_shape:
                self.finish_shape_item(self.preview_shape["rect"])
                self.preview_shape = None
                self.shape_start = None
            if self.draw_state == "TEXT" and self.text_drag_start is not None:
                self.finish_text_box(self.text_drag_rect)
                self.text_drag_start = None
                self.text_drag_rect = None
            # 抬笔＝明确表示「就要这条手绘」，此处不做任何识别，只把停笔计时收掉。
            # 想要标准图形的话，画完最后一点后把笔停在原地别抬即可（见 _tick_smart_hold）。
            if (self.draw_state in ("PEN", "MARKER") and self.last_point is not None
                    and pos != self.last_point):
                self.add_smooth_segments(pos)
            self._cancel_smart_recognition(drop_pending=True)
            # 笔画按「完成时间」入栈；其余操作（擦除/选择变换/图形/文字）仍走整页快照
            handled = self._finish_pointer_stroke()
            self.current_stroke_points = []
            erase_delta = self._is_erase_delta(self.pending_undo)
            content_changed = (not handled and self.pending_undo is not None
                               and self.snapshot_differs(self.pending_undo))
            if content_changed:
                erase_cache_valid = (self.draw_state == "ERASER"
                                     and self._stroke_geometry_cache.source is self.all_segments)
                self.commit_undo(self.pending_undo, strokes_changed=not erase_cache_valid)
            self.pending_undo = None
            if self.panel:
                self.panel.position_selection_panel(self.selection_bounds())
            self.drag_start = None
            self.drag_action = None
            self.transform_center = None
            self.transform_start_distance = None
            self.transform_start_angle = None
            self.move_originals = None
            self.last_point = None
            self.last_erase_point = None
            if self.whiteboard_mode and self.draw_state in {"ERASER", "SELECT", "TEXT"}:
                if erase_delta:
                    self._ink_page_pending |= content_changed
                else:
                    self.save_current_page()
            if self.panel: self.panel.heartbeat_refresh()
            self._finish_teaching_edit(edit, content_changed, action, selection_method)
            self._finish_teaching_recognition(recognition)
        finally:
            self._discard_teaching_recognition(recognition)
            if edit is not None:
                self._discard_teaching_operation(edit[0])

    # --- 多指书写 ---
    # 只有批注笔/荧光笔接管多指：两根手指同时写字是真实的课堂场景。
    # 选择框、图形拖拽、文字、橡皮在「两个接触点同时操作」下没有明确语义，
    # 交回 Qt 由主接触点合成鼠标事件即可（第一根手指说话，其余忽略），
    # 这也保证这些工具的行为与改造前完全一致。
    TOUCH_TOOLS = ("PEN", "MARKER")
    # 合成鼠标事件可能比 TouchBegin 早到多少（秒）。取 0.4s：足以覆盖两者的投递抖动，
    # 又远小于「用户上一笔用真鼠标画的」时间尺度。
    TOUCH_MOUSE_LEAD_S = 0.4
    # 合成鼠标笔的落点与接触点的最大允许偏差（像素）。它跟着主接触点走，本该重合；
    # 留一点余量给取整和帧间位移。
    TOUCH_MOUSE_MATCH_PX = 48.0

    def event(self, ev):
        kind = ev.type()
        palm = getattr(self, "palm_eraser", None)
        if palm is not None:
            if kind in (QEvent.Type.TabletPress, QEvent.Type.TabletRelease):
                palm.pen_event(kind)
            elif kind in (QEvent.Type.Hide, QEvent.Type.WindowDeactivate, QEvent.Type.FocusOut):
                palm.cancel()
        if kind in (QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd):
            if self._handle_touch(ev) or (palm is not None and palm.follow_primary(ev)):
                ev.accept()
                return True
            return False        # 不接受 → Qt 用主接触点合成鼠标事件，单指路径照旧
        if kind in (QEvent.Type.Hide, QEvent.Type.TouchCancel):
            if kind == QEvent.Type.Hide:
                self._pan_frame = None
            self._image_touch_navigation = False
            self._image_first_contact = None
        if kind == QEvent.Type.TouchCancel:
            palm_owned = palm.cancel(sequence_ended=True) if palm is not None else False
            self._cancel_teaching_roam()
            self._end_pan_preview()
            self._board_gesture.clear()
            self._pan_point = None
            if self.is_roaming:
                ev.accept()
                return True
            self._discard_teaching_edit()
            self._discard_teaching_operation(self._teaching_stroke_operation)
            self._teaching_stroke_operation = None
            self._discard_teaching_recognition(self._take_teaching_recognition())
            if self._pointer_slots or palm_owned:
                self._cancel_all_pointers()
                ev.accept()
                return True
            return False
        return super().event(ev)

    def _handle_touch(self, ev):
        if self.image_annotation_mode:
            from image_annotation import handle_image_touch
            handled = handle_image_touch(self, ev)
        else:
            handled = self._dispatch_touch(ev)
        if not handled:
            # 交回鼠标合成：本次触控序列由主接触点以鼠标事件驱动，
            # 必须放开 mouse 事件，否则单指书写会整个失灵。
            self._touch_owns_input = False
        return handled

    def _dispatch_touch(self, ev):
        if not self.is_roaming and ev.type() == QEvent.Type.TouchBegin and ev.points():
            self.consume_page_pen_return()
        if self.palm_eraser.handle(ev):
            return True
        if self.is_roaming:
            self._touch_owns_input = True
            self._pan_point = None
            points = {point.id(): point.position() for point in ev.points()}
            tracked = [points[key] for key in sorted(points)[:2]]
            anchor = (sum(tracked, QPointF()) / len(tracked)) if tracked else self._teaching_roam_anchor
            if ev.type() == QEvent.Type.TouchBegin:
                self._cancel_teaching_roam()
                self._teaching_roam_action = begin_roam_action(self, "gesture", "touch", anchor)
            self._teaching_roam_anchor = anchor
            try:
                changed = self._board_gesture.update(self.board_view, points)
                observe_roam_touch(self, self._teaching_roam_action, points)
                active = {point.id(): point.position() for point in ev.points()
                          if point.state() != QEventPoint.State.Released}
                if active.keys() != points.keys():
                    self._board_gesture.update(self.board_view, active)
                    observe_roam_touch(self, self._teaching_roam_action, active)
                if ev.type() == QEvent.Type.TouchEnd:
                    self._board_gesture.clear()
                    self._end_pan_preview()
                if changed:
                    self.view_changed()
                if ev.type() == QEvent.Type.TouchEnd:
                    token, self._teaching_roam_action = self._teaching_roam_action, None
                    self._teaching_roam_anchor = None
                    try:
                        finish_roam_action(self, token, anchor)
                    finally:
                        cancel_roam_action(token)
            except Exception:
                self._cancel_teaching_roam()
                raise
            return True
        if not self.is_drawing_mode or self.draw_state not in self.TOUCH_TOOLS:
            return False
        device_getter = getattr(ev, "pointingDevice", None)
        if callable(device_getter):
            try:
                device = device_getter()
                if device is not None and device.type() != QInputDevice.DeviceType.TouchScreen:
                    return False
            except (AttributeError, RuntimeError):
                pass
        if not self.smart_multitouch_enabled:
            return False
        if self.palm_eraser.pen_active and self.palm_eraser.preferences["enabled"]:
            # Drain finger contacts while the stylus is active; do not synthesize ink.
            self._touch_owns_input = True
            return True
        # Keep the first contact provisional while its area is still growing.
        # Generic multitouch would otherwise commit it as ordinary handwriting.
        if self.palm_eraser.follow_primary(ev):
            return True
        points = ev.points()
        if not points:
            return False
        # 记下这次触控序列的起点。第二根手指落下时要靠它判断「鼠标路径上那一笔
        # 是不是本次触控的第一根手指画的」——是才丢，不能误伤之前用真鼠标画的。
        if ev.type() == QEvent.Type.TouchBegin and not self._pointer_slots:
            self._touch_sequence_since = time.perf_counter()
            if not self._touch_owns_input:
                # Retract a touchscreen-synthesized mouse lead before native
                # pointer scope replaces the mouse stroke context.
                self._discard_mouse_path_stroke(points)
        # Capture the first contact immediately. Waiting for a second point can
        # miss the first writer when Qt reports it as Stationary in a later frame.
        # _touch_synthesized filters any duplicate legacy mouse stream.
        touched = False
        for point in points:
            key = point.id()
            state = point.state()
            pos = self.to_document(point.position())
            if state == QEventPoint.State.Pressed:
                self._pointer_press(key, pos, point.pressure(), event_time(ev))
                touched = True
            elif state == QEventPoint.State.Updated:
                self._pointer_move(key, pos, point.pressure(), event_time(ev))
                touched = True
            elif state == QEventPoint.State.Released:
                self._pointer_release(key, pos, event_time(ev))
                touched = True
            # Stationary：手指没动，不落墨也不重置停笔计时（停住才能定形）
        if touched:
            # Windows 对主接触点会在 WM_POINTER 之外【另发】一套传统鼠标消息
            # （Qt 里表现为 pointingDevice().type() == TouchScreen 的 QMouseEvent）。
            # 不挡掉的话第一根手指会被画两次——一次走触控、一次走鼠标，凭空多出一笔。
            if not self._touch_owns_input:
                self._discard_mouse_path_stroke(points)
                self.update()  # Once-only takeover may remove already visible synthetic ink.
            self._touch_owns_input = True
            if self.panel:
                self.panel.heartbeat_refresh()
        return touched

    def _discard_provisional_ink(self, fingers):
        """Retract only uncommitted strokes belonging to the expanding patch."""
        parts = []
        for key, stroke_id in fingers.items():
            slot = self._pointer_slots.get(key)
            if slot is None or slot['current_stroke_id'] != stroke_id:
                continue
            with self._pointer_scope(key):
                self._cancel_smart_recognition(drop_pending=True)
                self._discard_teaching_operation(self._teaching_stroke_operation)
                self._discard_teaching_recognition(self._take_teaching_recognition())
                parts.extend(self.current_stroke_segments)
            self._drop_pointer(key)
        if parts:
            self._remove_provisional_segments(parts)

    def _remove_provisional_segments(self, parts):
        cache = self._stroke_geometry_cache
        cache.sync(self.all_segments, GROUPED_STYLES, self.segment_ink_radius)
        dirty = cache.remove_segments(self.all_segments, parts, GROUPED_STYLES, self.segment_ink_radius)
        self.update(dirty.toAlignedRect())

    def _discard_mouse_path_stroke(self, points=()):
        """多指接管的那一刻，丢掉主接触点在鼠标路径上刚起的那一笔。

        第二根手指落下之前，第一根手指是靠 Windows 补发的合成鼠标事件在画的。
        接管之后它的鼠标 release 会被挡掉，这一笔就永远提交不了——既留在屏幕上
        又不占撤销步骤。触控路径会把同一根手指的轨迹完整重画一遍，所以这里直接
        把它丢掉（最多损失接管前那一两帧的几个像素）。
        """
        stroke_id = self.current_stroke_id
        if stroke_id is None or not self._mouse_stroke_belongs_to_touch(points):
            return          # 这一笔是真鼠标画的，与本次触控无关，不能动
        self.all_segments = [s for s in self.all_segments if s["id"] != stroke_id]
        # 合成的鼠标 release 有时【先于】双指帧到达，这一笔已经入栈了。
        # 只删墨不撤条目会留下一个撤不掉任何东西的空步骤。
        if self.undo_stack and self._is_delta(self.undo_stack[-1]) \
                and self.undo_stack[-1].get("stroke_id") == stroke_id:
            self.undo_stack.pop()
            if self.panel:
                self.panel.update_history_ui()
        # 只收掉鼠标路径自己的停笔计时。不能走 _cancel_smart_recognition：在
        # pointer scope 之外它会连所有手指的计时器一起停掉，而那些手指刚刚落笔。
        if self._smart_recognize_timer is not None and self._smart_recognize_timer.isActive():
            self._smart_recognize_timer.stop()
        self._hold_active = False
        self._hold_anchor = None
        self._hold_progress = 0.0
        self.pending_smart = None
        self.current_stroke_id = None
        self.current_stroke_points = []
        self.current_stroke_widths = []
        self.current_stroke_segments = []
        self.last_point = None
        self.last_erase_point = None
        self._live_ink = None
        self._stroke_uses_delta = False
        self.pending_undo = None
        self._mouse_stroke_since = None
        self._mouse_stroke_device_type = None

    def _mouse_stroke_belongs_to_touch(self, points=()):
        """鼠标路径上那一笔是不是本次触控序列的第一根手指画出来的？

        两个证据都要满足，缺一不可：

        1. 时间：合成鼠标事件与触控帧只隔几毫秒。先后并不固定（Windows 有时先发
           鼠标消息，Qt 才投递触控帧），所以留一个 TOUCH_MOUSE_LEAD_S 的前置窗口。
        2. 位置：合成事件跟着主接触点走，所以这一笔的落点必然【压在某个接触点上】。
           用户之前用真鼠标画的笔画不会正好停在手指落下的地方。

        只看时间不够——用户完全可能刚用鼠标画完一笔就立刻上手去触屏。判不出来时
        一律当作「不是」：宁可留一笔多余的墨（看得见、能撤销），也不能凭空吞掉
        他画好的东西。
        """
        started = self._mouse_stroke_since
        sequence = self._touch_sequence_since
        if started is None or sequence is None:
            return False
        if self._mouse_stroke_device_type != QInputDevice.DeviceType.TouchScreen:
            return False
        if started < sequence - self.TOUCH_MOUSE_LEAD_S:
            return False
        anchor = self.last_point
        if anchor is None:
            anchor = self.current_stroke_points[-1] if self.current_stroke_points else None
        if anchor is None:
            return False
        anchor = self.to_view(anchor)
        ax, ay = float(anchor.x()), float(anchor.y())
        for point in points:
            pos = point.position()
            if math.hypot(pos.x() - ax, pos.y() - ay) <= self.TOUCH_MOUSE_MATCH_PX:
                return True
        return False

    def _touch_synthesized(self, event):
        """Identify platform mouse messages duplicated by native touch ownership."""
        if not self._tablet_forwarding:
            try:
                device = event.pointingDevice()
                if (device.type() in (QInputDevice.DeviceType.Stylus, QInputDevice.DeviceType.Airbrush)
                        and device.systemId() in self._native_pen_devices):
                    return True
            except AttributeError:
                pass
        if self.palm_eraser.suppresses_mouse(event):
            return True
        if not self._touch_owns_input:
            return False
        try:
            device = event.pointingDevice()
        except Exception:
            return False
        if device is None:
            return False
        if device.type() != QInputDevice.DeviceType.TouchScreen:
            self._touch_owns_input = False      # 真鼠标回来了，交还控制权
            return False
        return True

    def _pointer_press(self, key, pos, pressure, timestamp=None):
        # 多指第一触也收起临时子菜单，与鼠标 mousePressEvent 对称
        if self.panel:
            self.panel.show_only_sub(None)
        with self._pointer_scope(key):
            self._ink_timestamp = timestamp
            self.current_pressure = max(0.05, float(pressure) or 1.0)
            self._cancel_smart_recognition(drop_pending=True)
            self._begin_stroke(pos)
            self._start_smart_hold(pos)
        self.mouse_pos = pos
        if self.draw_state == "MARKER":
            track_event("marker_stroke_start", color=self.marker_color.name(),
                        width=self.marker_width, alpha=self.marker_alpha, touch=True)
        else:
            track_event("stroke_start", color=self.pen_color.name(), width=self.pen_width, touch=True)

    def _pointer_move(self, key, pos, pressure, timestamp=None):
        if key not in self._pointer_slots:
            # 没收到 Pressed 就来了 Updated（抢到事件流中段）：就地补一次落笔
            self._pointer_press(key, pos, pressure, timestamp)
            return
        first_new_segment = len(self.all_segments)
        previous_mouse = self.mouse_pos
        with self._pointer_scope(key):
            self._ink_timestamp = timestamp
            self.current_pressure = max(0.05, float(pressure) or 1.0)
            if self.last_point is None:
                # 上一笔刚被停笔定形而手指没抬：就地另起一笔，书写不中断
                self._begin_stroke(pos)
                self._start_smart_hold(pos)
            else:
                self.current_stroke_points.append(QPointF(pos))
                self.add_smooth_segments(pos)
                self._track_smart_hold(pos)
            live_ink = self._live_ink is not None
        self.mouse_pos = pos
        if not live_ink:
            self.repaint_ink(self.all_segments[first_new_segment:], previous_mouse)

    def _pointer_release(self, key, pos, timestamp=None):
        if key not in self._pointer_slots:
            return
        recognition = None
        try:
            with self._pointer_scope(key):
                self._ink_timestamp = timestamp
                recognition = self._take_teaching_recognition()
                if self.last_point is not None and pos != self.last_point:
                    self.current_stroke_points.append(QPointF(pos))
                    self.add_smooth_segments(pos)
                self._cancel_smart_recognition(drop_pending=True)
                self._finish_pointer_stroke()
            self._drop_pointer(key)
            self._finish_teaching_recognition(recognition)
        finally:
            if recognition is not None:
                self._discard_teaching_recognition(recognition)

    def _drop_pointer(self, key):
        timer = self._pointer_timers.pop(key, None)
        if timer is not None:
            timer.stop()
            timer.deleteLater()
        self._pointer_slots.pop(key, None)

    def _cancel_all_pointers(self):
        """TouchCancel（系统手势抢走了触控序列）：把每根手指已落的墨按笔收尾。

        不回滚已经画上去的笔迹——用户看得见它，静默抹掉比留下更让人困惑；
        入栈之后一次撤销就能去掉。
        """
        self._finish_erase()
        for key in list(self._pointer_slots):
            with self._pointer_scope(key):
                self._discard_teaching_operation(self._teaching_stroke_operation)
                self._teaching_stroke_operation = None
                self._discard_teaching_recognition(self._take_teaching_recognition())
                self._cancel_smart_recognition(drop_pending=True)
                self._finish_pointer_stroke()
            self._drop_pointer(key)
        self.update()

    def wheelEvent(self, event):
        if (self.is_roaming or self.image_annotation_mode and self.is_drawing_mode) and self.last_point is None and not self._pointer_slots:
            token = begin_roam_action(self, "zoom", "wheel", event.position())
            try:
                delta = event.angleDelta().y() or event.pixelDelta().y()
                if delta:
                    self.board_view.zoom_at(event.position(), self.board_view.zoom * 1.2 ** (delta / 120.0))
                    self.view_changed()
                event.accept()
                finish_roam_action(self, token, event.position())
            finally:
                cancel_roam_action(token)
            return
        if self.is_drawing_mode and self.draw_state == "MAGNIFIER":
            self.step_magnifier_zoom(1 if event.angleDelta().y() > 0 else -1)
            event.accept()
            return
        if self.is_drawing_mode and self.draw_state == "SPOTLIGHT":
            step = 24 if (event.modifiers() & Qt.KeyboardModifier.ShiftModifier) else 12
            self.spotlight_radius = max(60, min(900, int(round(self.spotlight_radius + (step if event.angleDelta().y() > 0 else -step)))))
            self.update()
            event.accept()
            return
        # 滚轮只缩放指针下命中的辅助工具，避免活动工具与指针位置不一致。
        if self.is_drawing_mode and self.aids:
            aid, _ = self.aid_hit(self.to_document(event.position()))
            if aid is not None:
                direction = 1 if event.angleDelta().y() > 0 else -1
                if aid.get("kind") == "ruler":
                    if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                        aid["width"] = round(clamp_ruler_width(self.ruler_width(aid) + direction * 4.0), 1)
                    else:
                        step = 10.0 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 5.0
                        aid["length_mm"] = max(10.0, min(1000.0, round(float(aid.get("length_mm", 150.0)) + direction * step, 1)))
                else:
                    aid["scale"] = max(0.4, min(3.0, round(float(aid.get("scale", 1.0)) + direction * 0.1, 3)))
                self.active_aid_id = aid["id"]
                self.update()
                event.accept()
                return
        super().wheelEvent(event)

    def leaveEvent(self, event):
        """鼠标离开画布时把跟随光标的橡皮/荧光圈、放大镜、聚光灯挪到屏外，避免离开瞬间
        停在某处被反复重绘。否则鼠标移到工具栏或屏幕外后，下次任意 update() 都会按冻结的
        mouse_pos 再画一次光标圈/暗化层，造成"退出/移开后不立刻消失"的残影；聚光灯更会
        让整屏暗化卡在最后位置。同时清除教具的悬停测量读数。
        """
        self.mouse_pos = QPoint(-100, -100)
        self.aid_hover_pos = QPointF(-100, -100)
        if self.is_drawing_mode and (
            self.draw_state in ("ERASER", "MARKER", "MAGNIFIER", "SPOTLIGHT") or self.aids
        ):
            self.update()
        super().leaveEvent(event)

    def draw_action_changed(self):
        return self.draw_state == "SELECT" and self.drag_action in {"move", "scale", "rotate"}

# --- 2. 悬浮面板类 ---
class _TextInputEdit(QTextEdit):
    """文字/公式面板里真正接收按键的控件。

    存在的唯一理由：系统触摸键盘（TabTip）把 WM_CHAR 发给【有焦点的窗口】，而画布
    是 WindowDoesNotAcceptFocus——点它要能绘图，不能抢激活。所以键盘的字符永远到不了
    画布，必须有一个可获得焦点的控件替它收，再同步进画布对象。

    两种模式行为不同：
    * 纯文本：本控件就是真编辑器，保留 Qt 的输入法（中文/日文/韩文的候选窗需要一个
      真正可编辑的字段才能工作），内容变化后整体同步给画布对象。
    * 公式：字符要落进当前那个格子而不是一条平铺的字符串，所以按键被截获转成
      canvas.text_insert / text_backspace；同时把当前格子投影成一行文本显示出来
      （formula.project_slot），偏移与插入点一一对应。5.3.x 这里是空的——用户打的字
      只出现在画布上，面板里什么也没有，正是「符号面板却没出现」。

    两种模式都把光标位置和画布插入点双向同步：在这里挪光标画布跟着动，在画布上点一下
    这里的光标也跟着走。
    """

    def __init__(self, panel):
        super().__init__()
        self._panel = panel
        self._syncing = False
        self._composing = False     # 输入法组字进行中（见 inputMethodEvent）
        self.setAcceptRichText(False)
        self.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.textChanged.connect(self._on_text_changed)
        self.cursorPositionChanged.connect(self._on_cursor_moved)

    def composing(self):
        """是否正在输入法组字。

        面板上的按钮要据此避让：抢焦点会让 Windows 取消组字。
        """
        return self._composing

    def reset_ime(self):
        """把输入法的组字状态清干净，并同步自己的标志。"""
        self._composing = False
        try:
            cancel_ime_composition(int(self.winId()))
        except Exception:
            pass

    def _canvas(self):
        return getattr(self._panel, "canvas", None)

    def _formula_mode(self):
        canvas = self._canvas()
        if canvas is None:
            return False
        item = canvas.editing_text_item()
        return bool(item is not None and item.get("formula"))

    def load_from(self, item):
        """把画布对象的内容灌进来，不触发回写。"""
        # 换一个框＝没有任何组字在进行。这个标志若留着上一个框的 True，下一次按键会被
        # 当成「组字期间」而丢掉——表现为新开的文本框第一下打不出字。
        self._composing = False
        # 光清自己的标志不够：输入法自己也挂着组字，候选窗开着时数字键会被当成「选第
        # N 个候选」而不是输入数字（实测「a」起组字后按 5 得到「阿」）。必须让输入法
        # 也回到干净状态，否则表现为「打不出数字」。
        self.reset_ime()
        self._syncing = True
        try:
            self.setPlainText(self._projection(item))
            self._place_cursor(self._caret_offset())
        finally:
            self._syncing = False

    def _projection(self, item):
        """本控件该显示的字符串。公式显示当前格子的投影，纯文本显示全文。"""
        canvas = self._canvas()
        if item.get("formula") and canvas is not None:
            return formula.project_slot(canvas.caret_slot_nodes(item) or [])
        return str(item.get("text", ""))

    def _caret_offset(self):
        canvas = self._canvas()
        return int(getattr(canvas, "caret_offset", 0)) if canvas is not None else 0

    def _place_cursor(self, offset):
        cursor = self.textCursor()
        offset = max(0, min(int(offset), len(self.toPlainText())))
        cursor.setPosition(offset)
        self.setTextCursor(cursor)

    def sync_from_canvas(self):
        """画布内容或插入点变了：把这里的文本与光标对上。

        只在真的不一致时改动。setPlainText 会重置光标并触发 textChanged，每敲一个字
        都无条件重设一次既是白干，也会把用户在这里的光标位置踩掉。
        """
        canvas = self._canvas()
        if canvas is None or self._syncing:
            return
        item = canvas.editing_text_item()
        if item is None:
            return
        target = self._projection(item)
        offset = self._caret_offset()
        self._syncing = True
        try:
            if self.toPlainText() != target:
                self.setPlainText(target)
                self._place_cursor(offset)
            elif self.textCursor().position() != offset:
                self._place_cursor(offset)
        finally:
            self._syncing = False

    def _on_cursor_moved(self):
        """这里挪光标＝画布插入点跟着挪。方向键、点击本控件都走这条路。"""
        if self._syncing or self._composing:
            return
        canvas = self._canvas()
        item = canvas.editing_text_item() if canvas is not None else None
        if item is None:
            return
        if not item.get("formula") and self.toPlainText() != str(item.get("text", "")):
            # 内容正在改（打字的那一刻光标也会动），交给 _on_text_changed 一并处理。
            # 否则每敲一个字符要多走一次 set_caret，多刷一次画面。
            return
        position = self.textCursor().position()
        if position == self._caret_offset():
            return
        canvas.set_caret(position)

    @teaching_input_change
    def _on_text_changed(self):
        if self._syncing:
            return
        canvas = self._canvas()
        if canvas is None:
            return
        item = canvas.editing_text_item()
        if item is None:
            return
        if item.get("formula"):
            # 公式模式下内容由 keyPressEvent/inputMethodEvent 经画布改，这里只是镜像。
            # 万一被别的路径改了（粘贴、输入法直接改 document），以画布为准还原回去。
            self.sync_from_canvas()
            return
        item["text"] = self.toPlainText()
        # 插入点跟着 Qt 自己的光标走：纯文本模式下本控件才是真编辑器，它的光标位置就
        # 是权威，画布只是照着画。
        canvas.caret_offset = self.textCursor().position()
        canvas._after_text_change(item)

    @teaching_text_input_action
    def keyPressEvent(self, event):
        canvas = self._canvas()
        if canvas is not None and self._formula_mode():
            key = event.key()
            if key == Qt.Key.Key_Backspace:
                canvas.text_backspace()
                self.sync_from_canvas()
                event.accept()
                return
            if key == Qt.Key.Key_Delete:
                canvas.text_delete_forward()
                self.sync_from_canvas()
                event.accept()
                return
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                event.accept()      # 公式里换行没有意义
                return
            if key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Home,
                       Qt.Key.Key_End, Qt.Key.Key_Up, Qt.Key.Key_Down):
                # 交给 QTextEdit 挪光标，_on_cursor_moved 会把画布插入点同步过去。
                # 公式的投影是一行，上/下等价于行首/行尾，正是这里想要的。
                super().keyPressEvent(event)
                return
            text = event.text()
            # 组字进行中不能把原始按键当字符插进去：那正是拼音字母和汉字一起冒出来的
            # 原因（实测「ni」组字中途来一个 z，格子里变成「z你」）。软键盘注入的按键
            # 不走输入法，与实体键盘的组字同时到达，就会这样互相串。组字期间只认
            # inputMethodEvent 的提交串。
            if text and text.isprintable() and not self._composing:
                canvas.text_insert(text)
                self.sync_from_canvas()
                event.accept()
                return
        if event.key() == Qt.Key.Key_Escape:
            if canvas is not None:
                canvas.end_text_edit()
            event.accept()
            return
        super().keyPressEvent(event)

    @teaching_text_input_action
    def inputMethodEvent(self, event):
        """输入法事件：跟踪组字状态，并在公式模式下把提交串转进当前格子。

        组字状态必须在这里维护：Qt 不提供「是否正在组字」的查询接口，而面板上的按钮
        和焦点管理都需要知道——组字期间抢焦点会让 Windows 直接取消这次组字。
        """
        committed = event.commitString()
        # 有未提交的预编辑串＝还在组字；提交或清空预编辑＝组字结束。
        self._composing = bool(event.preeditString()) and not committed
        canvas = self._canvas()
        if canvas is not None and self._formula_mode():
            if committed:
                canvas.text_insert(committed)
                self.sync_from_canvas()
            event.accept()
            return
        super().inputMethodEvent(event)

    def focusOutEvent(self, event):
        # 失焦时 Windows 已经取消了组字，状态不清掉会让下一次按键被误当成组字期间。
        self._composing = False
        super().focusOutEvent(event)


class _ColorSchemeFocusRing(QWidget):
    """Paint an isolated focus ring without changing a button's geometry or input."""
    def __init__(self, button, panel):
        super().__init__(button)
        self.panel = panel
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.hide()
        button.installEventFilter(self)

    def sync(self):
        button = self.parentWidget()
        self.setGeometry(button.rect())
        visible = self.panel.color_scheme != "classic" and button.hasFocus()
        self.setVisible(visible)
        if visible:
            self.raise_()
            self.update()

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut, QEvent.Type.Resize):
            self.sync()
        return False

    def paintEvent(self, event):
        if self.panel.color_scheme == "classic":
            return
        theme = self.panel.theme
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # Neutral pixels separate focus from both plain and selected backgrounds.
        painter.setPen(QPen(QColor(theme["surface"]), 4))
        painter.drawRoundedRect(rect, 4, 4)
        painter.setPen(QPen(QColor(theme["focus"]), 2))
        painter.drawRoundedRect(rect, 4, 4)


class SubmenuCloseOverlay(QWidget):
    """Input-transparent snapshot used after the real submenu closes."""

    def __init__(self):
        super().__init__()
        self._snapshot = QPixmap()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool
                            | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_snapshot(self, pixmap):
        self._snapshot = QPixmap(pixmap)
        self.update()

    def clear_snapshot(self):
        self._snapshot = QPixmap()

    def paintEvent(self, event):
        if self._snapshot.isNull():
            return
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._snapshot)


class ControlPanel(QWidget):
    exit_requested = pyqtSignal()
    # F12 由 pynput 在它自己的线程里回调；隐藏窗口/停计时器必须回到 Qt 主线程做，
    # 否则就是 "QObject::killTimer: Timers cannot be stopped from another thread"。
    background_requested = pyqtSignal()

    HEARTBEAT_MS = 500   # 置顶心跳间隔：200ms 会让分层窗口频繁重新合成产生闪烁
    SUBMENU_OPEN_DURATION_MS = 140
    SUBMENU_CLOSE_DURATION_MS = 100
    SUBMENU_ANIMATION_OFFSET = 10
    SUBMENU_OPEN_START_OPACITY = 0.15

    # 圆角：以「外框圆角」为基准值，其余部件按比例派生（见 radius_tokens）。
    # 默认 12 必须与 5.4.x 的硬编码值一致，否则老用户升级后界面会莫名变形。
    RADIUS_DEFAULT = 12
    RADIUS_MIN = 0
    RADIUS_MAX = 24
    # 透明度：下限不给到 0，否则用户能把面板调成完全看不见，又因为看不见而
    # 找不到设置页把它调回来——那是个不可逆的自锁。35% 仍能看清轮廓与按钮位置。
    OPACITY_MIN = 35
    OPACITY_MAX = 100

    THEMES = {
        "dark": {
            "frame": "#2d3436",
            "panel": "#353b48",
            "button": "#3d3d3d",
            "button_hover": "#555555",
            "text": "#ffffff",
            "label": "#00cec9",
            "hint": "#c5d0d7",
            "accent": "#00cec9",
            "active_text": "#111111",
            "danger": "#c0392b",
            "mode": "#d63031",
            "mode_off": "#a5b3bd",
            "clear": "#fab1a0",
        },
        "light": {
            "frame": "#f7f9fb",
            "panel": "#edf2f7",
            "button": "#dfe6e9",
            "button_hover": "#cfd8dc",
            "text": "#1f2933",
            "label": "#006d75",
            "hint": "#41515e",
            # Accent text and selected white captions must both remain readable.
            "accent": "#00757a",
            "active_text": "#ffffff",
            "danger": "#d63031",
            "mode": "#a84430",
            "mode_off": "#61717b",
            "clear": "#c0392b",
        },
    }

    # Independent from light/dark; classic keeps the legacy token dictionaries intact.
    COLOR_SCHEMES = {
        "classic": "color_scheme_classic",
        "graphite_teal": "color_scheme_graphite_teal",
        "slate_blue": "color_scheme_slate_blue",
        "warm_indigo": "color_scheme_warm_indigo",
    }

    # Approved light/dark roles from docs/ui-main-panel-color-research-2026-10-09.md.
    COLOR_SCHEME_TOKENS = {
        "graphite_teal": {
            "light": {
                "surface": "#f5f7fa",
                "panel": "#ffffff",
                "button": "#e8eef3",
                "border": "#647787",
                "text": "#17212b",
                "muted": "#4a5d6b",
                "accent": "#00746f",
                "selected": "#00746f",
                "on_selected": "#ffffff",
                "hover": "#dae6ec",
                "disabled": "#6b7a88",
                "focus": "#1d4ed8",
                "danger": "#b42318",
                "on_danger": "#ffffff",
            },
            "dark": {
                "surface": "#20272f",
                "panel": "#28323d",
                "button": "#34414f",
                "border": "#a3b4c4",
                "text": "#f5f7fa",
                "muted": "#c5d0da",
                "accent": "#5eead4",
                "selected": "#5eead4",
                "on_selected": "#102a28",
                "hover": "#435365",
                "disabled": "#93a4b4",
                "focus": "#93c5fd",
                "danger": "#ffc1b8",
                "on_danger": "#3b0a06",
            },
        },
        "slate_blue": {
            "light": {
                "surface": "#f4f7fb",
                "panel": "#ffffff",
                "button": "#e8eef7",
                "border": "#66788f",
                "text": "#17243a",
                "muted": "#4b5d75",
                "accent": "#2456a6",
                "selected": "#2456a6",
                "on_selected": "#ffffff",
                "hover": "#d7e4f5",
                "disabled": "#6a7a8f",
                "focus": "#6d28d9",
                "danger": "#b42318",
                "on_danger": "#ffffff",
            },
            "dark": {
                "surface": "#1b2533",
                "panel": "#253246",
                "button": "#31425a",
                "border": "#a0b2cb",
                "text": "#f5f8fd",
                "muted": "#c9d5e5",
                "accent": "#93c5fd",
                "selected": "#93c5fd",
                "on_selected": "#102a4c",
                "hover": "#405574",
                "disabled": "#a0acc0",
                "focus": "#5eead4",
                "danger": "#ffc1b8",
                "on_danger": "#3b0a06",
            },
        },
        "warm_indigo": {
            "light": {
                "surface": "#f7f5f0",
                "panel": "#fffefa",
                "button": "#ece9e2",
                "border": "#746f67",
                "text": "#28251f",
                "muted": "#5d574e",
                "accent": "#4f46e5",
                "selected": "#4f46e5",
                "on_selected": "#ffffff",
                "hover": "#e1ded6",
                "disabled": "#7a746a",
                "focus": "#006d75",
                "danger": "#b42318",
                "on_danger": "#ffffff",
            },
            "dark": {
                "surface": "#252420",
                "panel": "#302e29",
                "button": "#3c3933",
                "border": "#aba394",
                "text": "#faf7f0",
                "muted": "#d0c8ba",
                "accent": "#c4b5fd",
                "selected": "#c4b5fd",
                "on_selected": "#241b4b",
                "hover": "#4b473f",
                "disabled": "#a89f90",
                "focus": "#5eead4",
                "danger": "#ffc1b8",
                "on_danger": "#3b0a06",
            },
        },
    }

    @classmethod
    def theme_for(cls, theme_name, color_scheme="classic", custom_schemes=None):
        """Resolve UI colors without changing the legacy light/dark config key."""
        if not isinstance(theme_name, str) or theme_name not in cls.THEMES:
            theme_name = "dark"
        if isinstance(color_scheme, str) and color_scheme in (custom_schemes or {}):
            return resolved_theme(custom_schemes[color_scheme]["colors"][theme_name])
        if not isinstance(color_scheme, str) or color_scheme not in cls.COLOR_SCHEME_TOKENS:
            return dict(cls.THEMES[theme_name])
        theme = dict(cls.COLOR_SCHEME_TOKENS[color_scheme][theme_name])
        aliases = {"frame": "surface", "button_hover": "hover", "label": "accent",
                   "hint": "muted", "active_text": "on_selected", "mode": "selected",
                   "mode_off": "disabled", "clear": "danger"}
        theme.update({alias: theme[role] for alias, role in aliases.items()})
        return theme

    def __init__(self, *, runtime=None):
        context = application_runtime(runtime)
        super().__init__()
        self.runtime_context = context
        self.persistence_health = PersistenceHealth(self)
        self._teaching_suspended = False
        self.teaching_events = None
        self.teaching_presenter = None
        self.teaching_coordinator = None
        self._teaching_restore_finished = False
        self._teaching_deferred_update_download = None
        self._teaching_deferred_update_result = None
        self._update_install_handoff = False
        self.canvas = None
        self.project_path = None
        self.project_dirty = False
        self._saved_document_signature = None
        self._document_transition_active = False
        self._unsaved_prompt_active = False
        self._document_generation = 0
        self._autosave_executor = None
        self._autosave_future = None
        self._autosave_job = None
        self._autosave_error = None
        self._autosave_stopping = False
        self._autosave_poll_timer = QTimer(self)
        self._autosave_poll_timer.setInterval(100)
        self._autosave_poll_timer.timeout.connect(self._poll_autosave)
        QApplication.instance().aboutToQuit.connect(self.shutdown_autosave)
        self.color_buttons = []
        self.theme_name = "dark"
        self.custom_color_schemes = {}
        self.color_scheme = "classic"
        self.theme = self.theme_for(self.theme_name, self.color_scheme, self.custom_color_schemes)
        # --- 外观与系统设置（全部走 collect_settings / load_settings 持久化）---
        # 图标式分体界面是唯一界面（set_ui_mode 只会写 "icon"）。初值也必须是 icon：
        # 各处 `ui_mode == "icon"` 的判断在 load_settings 之前就会跑（白板区显隐后的
        # 工具栏重排、子菜单锚点），初值留成 classic 会让这些路径在启动早期走错分支。
        self.ui_mode = "icon"
        self._startup_ui_deferred = False
        from toolbar_layout import normalize_layout
        # Keep the persisted button profiles separate from the legacy
        # QVBoxLayout stored in ``self.toolbar_layout`` below.
        self.toolbar_button_layout = normalize_layout(None)
        self._toolbar_collapsed = False
        self.ui_radius = self.RADIUS_DEFAULT
        self.ui_opacity = 100           # 百分比；作用于浮窗，不作用于画布（否则墨迹跟着淡）
        self.toolbar_material = "frost"
        self.geometry_lab = None
        self.geometry_window = None
        self.media_window = None
        self.image_annotation = None
        self.dual_board_window = None
        self.submenu_animations_enabled = True
        self.calculator_history_retention = "session"
        self.calculator_last_mode = "basic"
        self.calculator_angle_mode = "deg"
        self._calculator_saved_pos = None
        self._calculator_saved_screen = None
        self.calculator_widget = None
        self.language = "auto"
        self.ui_scale_percent = 100
        self.never_prompt_autosave_recovery = False
        self.update_check_enabled = True    # 默认自动检查；下载和安装始终需用户确认
        self.update_channel = "stable"
        self.update_source = "github"
        self.whiteboard_auto_pen = True
        self.infinite_whiteboard = True
        self.auto_dock_controls = True
        self.auto_dock_edge = "left"
        self.page_copy_placement = "after"
        self.preserve_original_images = True
        self.autosave_interval_seconds = AUTOSAVE_INTERVAL
        self.timer_alarm_volume = 100
        self.annotation_screen = ""
        QApplication.instance().screenAdded.connect(self._on_screens_changed)
        QApplication.instance().screenRemoved.connect(self._on_screens_changed)
        self.pen_defaults_enabled = False
        self.pen_defaults = normalize_presets(None, PEN_STYLES, PEN_STYLE_OPTIONS)
        self.notice_state = {"launches": 0, "last_version": ""}
        self._notice_session_started = False
        self._notice_visible = False
        self.update_check_timer = QTimer(self)
        self.update_check_timer.setInterval(UPDATE_CHECK_INTERVAL_MS)
        self.update_check_timer.timeout.connect(self.check_for_updates)
        self.settings_panel = None      # 懒建
        self._update_worker = None
        self._update_download_worker = None
        self._pending_update_release = None
        self._update_available_tag = None
        self._update_indicators = []
        self._startup_update_check_scheduled = False
        self._release_notes = NotesController(
            os.path.join(DATA_DIR, "update-history.json"), fetch_release_notes,
            self._release_notes_allowed, self)
        result_path = os.path.join(DATA_DIR, "update-result.json")
        try:
            if context.embedded:
                raise OSError("Embedded board does not consume update receipts")
            with open(result_path, encoding="utf-8-sig") as result_file:
                result = json.load(result_file)
            if result.get("status") in ("starting", "success") and parse_version(result.get("version")) == parse_version(APP_VERSION):
                self._update_status_text = trf("update_installed", value=APP_VERSION)
            else:
                detail = result.get("detail", "installed_version_mismatch")
                self._update_status_text = trf("update_failed", detail=str(detail))
            os.remove(result_path)
        except (OSError, ValueError, AttributeError):
            pass
        self._bound_key = None
        self._topmost_state = None
        self._topmost_ceiling = None    # 上一拍审计得到的天花板（ClassIsland 最低的可见窗口）
        self._unreachable_topmost = set()   # 重排后仍压在我们之上的外来窗口：更高层带，别再较劲
        self._drag_offset = None
        self._grabbing = False
        self.orientation = "portrait"   # portrait=竖版工具栏 | landscape=横版工具栏（标题栏旋转键切换）
        self._menu_anchor = None        # 当前子菜单对齐到哪个主栏按钮
        self._toolbar_detached = False
        self._toolbar_saved_pos = None
        self.last_annotate_tool = "PEN" # 主栏「批注」回到哪支笔：记住上次选的软笔/荧光笔/激光笔
        self.calc_panel = None
        self.roster_panel = None
        self.exit_requested.connect(QApplication.quit)
        self.background_requested.connect(self.close_to_background, Qt.ConnectionType.QueuedConnection)

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        from toolbar_materials import prepare_material_window
        prepare_material_window(self)
        # 接受把 .msd / .json 项目文件拖到主面板直接打开
        self.setAcceptDrops(True)

        # 极致样式控制
        self.apply_theme()

        # 主水平布局：[工具栏] [右侧内容]
        self.h_layout = QHBoxLayout(self)
        self.h_layout.setContentsMargins(0, 0, 0, 0)
        self.h_layout.setSpacing(4)
        self.h_layout.setAlignment(Qt.AlignmentFlag.AlignTop) # 核心：横向也向上对齐

        # 1. 左侧工具栏 (固定宽度，强制紧凑)
        self.main_frame = QFrame(); self.main_frame.setObjectName("MainFrame")
        self.main_frame.setFixedWidth(150)
        self.toolbar_layout = QVBoxLayout(self.main_frame)
        self.toolbar_layout.setContentsMargins(8, 8, 8, 8)
        self.toolbar_layout.setSpacing(2) # 极致压缩上下间距
        self.toolbar_layout.setAlignment(Qt.AlignmentFlag.AlignTop) # 核心：垂直向上对齐，杜绝空缺

        # 标题栏：应用名 + 版本（移除旋转按钮）
        title_row = QHBoxLayout(); title_row.setSpacing(4)
        self.title_label = QLabel(f" ⠿ {tr('app')} {APP_VERSION}")
        title_row.addWidget(self.title_label)
        self.toolbar_layout.addLayout(title_row)

        self.btn_mode = QPushButton(tr("mouse")); self.btn_mode.setObjectName("ModeBtn")
        self.btn_mode.clicked.connect(self.toggle_mode); self.toolbar_layout.addWidget(self.btn_mode)

        self.btn_pen = QPushButton(tr("annotate")); self.btn_pen.setObjectName("ActiveTool")
        self.btn_pen.clicked.connect(self.handle_annotate_click); self.toolbar_layout.addWidget(self.btn_pen)

        self.btn_eraser = QPushButton(tr("eraser")); self.btn_eraser.clicked.connect(self.handle_eraser_click)
        self.toolbar_layout.addWidget(self.btn_eraser)

        self.btn_select = QPushButton(tr("select")); self.btn_select.clicked.connect(self.handle_select_click)
        self.toolbar_layout.addWidget(self.btn_select)

        self.btn_text = QPushButton(tr("text")); self.btn_text.clicked.connect(self.handle_text_click)
        self.toolbar_layout.addWidget(self.btn_text)

        self.btn_shape = QPushButton(tr("shape")); self.btn_shape.clicked.connect(self.handle_shape_click)
        self.toolbar_layout.addWidget(self.btn_shape)

        self.btn_tools = QPushButton(tr("tools")); self.btn_tools.clicked.connect(self.handle_tools_click)
        self.toolbar_layout.addWidget(self.btn_tools)

        self.btn_file = QPushButton(tr("file")); self.btn_file.clicked.connect(self.handle_file_click)
        self.toolbar_layout.addWidget(self.btn_file)

        # 撤销 / 重做 / 清屏
        btn_row = QHBoxLayout(); btn_row.setSpacing(2)
        self.btn_undo = QPushButton(tr("undo")); self.btn_undo.setObjectName("HistoryBtn"); self.btn_undo.clicked.connect(self.undo); self.btn_undo.setEnabled(False); btn_row.addWidget(self.btn_undo)
        self.btn_redo = QPushButton(tr("redo")); self.btn_redo.setObjectName("HistoryBtn"); self.btn_redo.clicked.connect(self.redo); self.btn_redo.setEnabled(False); btn_row.addWidget(self.btn_redo)
        self.btn_clear = QPushButton(tr("clear")); self.btn_clear.setObjectName("HistoryBtn"); btn_row.addWidget(self.btn_clear)
        from image_annotation import ClearButtonGesture
        self._clear_gesture = ClearButtonGesture(self, self.btn_clear)
        self.toolbar_layout.addLayout(btn_row)

        self.btn_whiteboard = QPushButton(tr("whiteboard")); self.btn_whiteboard.clicked.connect(self.toggle_whiteboard); self.toolbar_layout.addWidget(self.btn_whiteboard)

        # 主栏只留白/黑板切换。翻页、新页、页码不占主栏，改到右下角的跑道条。
        self.wb_box = QWidget()
        self.wb_grid = QHBoxLayout(self.wb_box)
        self.wb_grid.setContentsMargins(0, 0, 0, 0); self.wb_grid.setSpacing(0)
        self.btn_board_style = QPushButton(tr("board")); self.btn_board_style.clicked.connect(self.toggle_board_style)
        self.wb_grid.addWidget(self.btn_board_style)
        self.wb_box.setVisible(False)
        self.toolbar_layout.addWidget(self.wb_box)
        # 这些控件不再上主栏，但状态投影和页码刷新还按原名字找它们。
        self.btn_prev_page = QPushButton(tr("prev"))
        self.page_label = QPushButton("1/1")
        self.page_label.setObjectName("PageLabelBtn")
        self.btn_next_page = QPushButton(tr("next"))
        self.btn_new_page = QPushButton(tr("new_page"))
        self._build_page_rail()

        # 主题按钮不再占主栏一行：它连同「主面板旋转」「智能图形识别」一起收进设置页
        # （见 setup_settings_panel）。这里仍然构造它，是因为 apply_theme() 会更新它的
        # 文案，且用户在设置页里点的就是这一颗——只是它的父级在设置面板里。
        self.btn_theme = QPushButton(tr("light_theme"))
        self.btn_theme.clicked.connect(self.toggle_theme)

        self.btn_settings = QPushButton(tr("settings"))
        self.btn_settings.clicked.connect(self.open_settings_panel)
        self.toolbar_layout.addWidget(self.btn_settings)

        self.thumbnail_panel = QWidget()
        self.thumbnail_panel.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.thumbnail_panel.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        thumb_layout = QVBoxLayout(self.thumbnail_panel)
        thumb_layout.setContentsMargins(16, 12, 16, 12)
        thumb_header = QHBoxLayout()
        thumb_title = QLabel(tr("page_list"))
        thumb_title.setObjectName("SettingsSection")
        thumb_header.addWidget(thumb_title)
        thumb_header.addStretch()
        self.btn_close_thumbnails = QToolButton()
        self.btn_close_thumbnails.setText("×")
        self.btn_close_thumbnails.setToolTip(tr("close_panel"))
        self.btn_close_thumbnails.setMinimumSize(36, 36)
        self.btn_close_thumbnails.clicked.connect(self.close_thumbnail_panel)
        thumb_header.addWidget(self.btn_close_thumbnails)
        thumb_layout.addLayout(thumb_header)
        self._thumbnail_cache = {}
        self._thumbnail_order = ()
        self.thumbnail_list = PageListWidget(reorder_scope=lambda: teaching_document_action(self, ("page.reordered",))); self.thumbnail_list.setViewMode(QListWidget.ViewMode.IconMode)
        self.thumbnail_list.setIconSize(QSize(260, 170)); self.thumbnail_list.setGridSize(QSize(280, 205))
        self.thumbnail_list.setMinimumSize(0, 0)
        self.thumbnail_list.setMovement(QListWidget.Movement.Snap)
        self.thumbnail_list.reorder_requested.connect(self.reorder_whiteboard_page)
        self.thumbnail_list.verticalScrollBar().valueChanged.connect(lambda _: self._render_visible_thumbnails())
        self.thumbnail_list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.thumbnail_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.thumbnail_list.currentRowChanged.connect(self._thumbnail_page_changed)
        self.thumbnail_list.itemDoubleClicked.connect(self._thumbnail_page_activated)
        # 触屏：允许直接用手指按住列表甩动翻页，而不是去够那条细滚动条
        try:
            QScroller.grabGesture(self.thumbnail_list.viewport(),
                                  QScroller.ScrollerGestureType.TouchGesture)
        except Exception:
            pass
        thumb_layout.addWidget(self.thumbnail_list)
        self.btn_delete_page = QPushButton(tr("delete_page"))
        self.btn_delete_page.setMinimumHeight(36)
        self.btn_delete_page.setStyleSheet("QPushButton { background: #d93025; color: white; border: none; border-radius: 6px; } QPushButton:hover { background: #b3261e; }")
        self.btn_delete_page.clicked.connect(self.delete_whiteboard_page)
        self.btn_copy_page = QPushButton(tr("copy_page"))
        self.btn_copy_page.setMinimumHeight(36)
        self.btn_copy_page.clicked.connect(self.copy_whiteboard_page)
        self.btn_rename_page = QPushButton(tr("rename_page"))
        self.btn_rename_page.setMinimumHeight(36)
        self.btn_rename_page.clicked.connect(self.rename_whiteboard_page)
        page_actions = QHBoxLayout()
        for button in (self.btn_copy_page, self.btn_rename_page, self.btn_delete_page):
            page_actions.addWidget(button)
        thumb_layout.addLayout(page_actions)
        self.thumbnail_panel.hide()
        self.thumbnail_panel.setStyleSheet(self.styleSheet())

        self.btn_exit = QPushButton(tr("close_app")); self.btn_exit.clicked.connect(self.close_to_background); self.toolbar_layout.addWidget(self.btn_exit)

        # 2. 子菜单浮窗：独立置顶小窗（不再挤在主面板窗口里）。
        #    换内容/调尺寸/定位全部在隐藏状态下完成后再显示——半透明窗口只要不在
        #    可见状态下缩放，合成器就不会出现新旧画面交替（闪烁/叠影的根源）。
        self.menu_panel = QWidget()
        self.menu_panel.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.menu_panel.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.menu_panel.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)   # 不抢焦点
        self._menu_open_animation = None
        self._menu_open_effect = None
        self._menu_open_final_pos = None
        self._menu_close_overlay = SubmenuCloseOverlay()
        self._menu_close_animation = None
        self.menu_layout = QVBoxLayout(self.menu_panel)
        self.menu_layout.setContentsMargins(0, 0, 0, 0)
        self.menu_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.draw_sub = QFrame(); self.draw_sub.setProperty("class", "Sub"); self.draw_sub_layout = QVBoxLayout(self.draw_sub)
        self.draw_sub_layout.setSpacing(4); self.setup_draw_sub(); self.menu_layout.addWidget(self.draw_sub); self.draw_sub.setVisible(False)

        self.annotate_sub = QFrame(); self.annotate_sub.setProperty("class", "Sub"); self.annotate_sub_layout = QVBoxLayout(self.annotate_sub)
        self.annotate_sub_layout.setSpacing(4); self.setup_annotate_sub(); self.menu_layout.addWidget(self.annotate_sub); self.annotate_sub.setVisible(False)

        self.eraser_sub = QFrame(); self.eraser_sub.setProperty("class", "Sub"); self.eraser_sub_layout = QVBoxLayout(self.eraser_sub)
        self.eraser_sub_layout.setSpacing(4); self.setup_eraser_sub(); self.menu_layout.addWidget(self.eraser_sub); self.eraser_sub.setVisible(False)

        self.shape_sub = QFrame(); self.shape_sub.setProperty("class", "Sub"); self.shape_sub_layout = QVBoxLayout(self.shape_sub)
        self.shape_sub_layout.setSpacing(4); self.setup_shape_sub(); self.menu_layout.addWidget(self.shape_sub); self.shape_sub.setVisible(False)

        self.marker_sub = QFrame(); self.marker_sub.setProperty("class", "Sub"); self.marker_sub_layout = QVBoxLayout(self.marker_sub)
        self.marker_sub_layout.setSpacing(4); self.setup_marker_sub(); self.menu_layout.addWidget(self.marker_sub); self.marker_sub.setVisible(False)

        self.laser_sub = QFrame(); self.laser_sub.setProperty("class", "Sub"); self.laser_sub_layout = QVBoxLayout(self.laser_sub)
        self.laser_sub_layout.setSpacing(4); self.setup_laser_sub(); self.menu_layout.addWidget(self.laser_sub); self.laser_sub.setVisible(False)

        self.tools_sub = QFrame(); self.tools_sub.setProperty("class", "Sub"); self.tools_sub_layout = QVBoxLayout(self.tools_sub)
        self.tools_sub_layout.setSpacing(4); self.setup_tools_sub(); self.menu_layout.addWidget(self.tools_sub); self.tools_sub.setVisible(False)

        self.file_sub = QFrame(); self.file_sub.setProperty("class", "Sub"); self.file_sub_layout = QVBoxLayout(self.file_sub)
        self.file_sub_layout.setSpacing(4); self.setup_file_sub(); self.menu_layout.addWidget(self.file_sub); self.file_sub.setVisible(False)

        self.aid_sub = QFrame(); self.aid_sub.setProperty("class", "Sub"); self.aid_sub_layout = QVBoxLayout(self.aid_sub)
        self.aid_sub_layout.setSpacing(4); self.setup_aid_sub(); self.menu_layout.addWidget(self.aid_sub); self.aid_sub.setVisible(False)

        self.magnifier_sub = QFrame(); self.magnifier_sub.setProperty("class", "Sub"); self.magnifier_sub_layout = QVBoxLayout(self.magnifier_sub)
        self.magnifier_sub_layout.setSpacing(4); self.setup_magnifier_sub(); self.menu_layout.addWidget(self.magnifier_sub); self.magnifier_sub.setVisible(False)

        # 计时器：先建引擎状态再建界面
        self.timer_mode = "DOWN"          # DOWN=倒计时 / UP=正计时
        self.timer_target = 300           # 倒计时目标秒数
        self.timer_left = 300.0           # 当前剩余(倒)或已计(正)秒数
        self.timer_running = False
        self.timer_alerting = False
        self._timer_last = 0.0
        self._flash_on = False
        self.timer_clock = QTimer(self); self.timer_clock.setInterval(200); self.timer_clock.timeout.connect(self._timer_tick)
        self.timer_flash = QTimer(self); self.timer_flash.setInterval(350); self.timer_flash.timeout.connect(self._timer_flash)
        self.timer_sub = QFrame(); self.timer_sub.setProperty("class", "Sub"); self.timer_sub_layout = QVBoxLayout(self.timer_sub)
        self.timer_sub_layout.setSpacing(4); self.setup_timer_sub(); self.menu_layout.addWidget(self.timer_sub); self.timer_sub.setVisible(False)

        # 点名名单
        self.roster = []
        self.roster_drawn = set()
        self.load_roster()

        self.select_panel = QFrame()
        self.select_panel.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.select_panel.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.select_panel.setProperty("class", "Sub")
        self.select_sub_layout = QVBoxLayout(self.select_panel)
        self.select_sub_layout.setSpacing(4)
        self.setup_select_sub()
        self.select_panel.hide()

        # 迷你计时器：计时进行中且子菜单关闭时，悬浮在屏幕顶端居中
        self.mini_timer = QWidget()
        self.mini_timer.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.mini_timer.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.mini_timer.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        mini_layout = QVBoxLayout(self.mini_timer)
        mini_layout.setContentsMargins(0, 0, 0, 0)
        self.mini_timer_label = QLabel("00:00")
        self.mini_timer_label.setObjectName("MiniTimer")
        self.mini_timer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mini_layout.addWidget(self.mini_timer_label)
        self.mini_timer.mousePressEvent = lambda e: self.handle_timer_click()   # 点迷你计时器打开计时面板
        self.mini_timer.hide()
        self.update_timer_ui()      # mini 建好后补一次初始同步

        # 计算器 / 点名 独立浮窗
        self.calc_panel = None
        self.roster_panel = None
        # 文字/公式输入面板：懒建，第一次编辑文本时才构造
        self.text_panel = None
        self._open_symbol_group = None
        self._symbol_group_buttons = {}
        self._calc_expr = "0"
        self._calc_display = None

        self.h_layout.addWidget(self.main_frame)

        # 分体设计：LOGO和工具栏作为独立窗口
        from toolbar_windows import LogoWindow, ToolbarWindow
        self.logo_window = LogoWindow()
        self.toolbar_window = ToolbarWindow()

        self.toolbar_window.position_changed.connect(self._on_toolbar_dragged)
        self.logo_window.clicked.connect(self.toggle_toolbar_collapsed)
        # LOGO拖动时工具栏跟随
        self.logo_window.position_changed.connect(self._on_logo_dragged)
        # 设置LOGO图标（使用主题颜色）
        self.logo_window.logo_btn.setIcon(self._make_logo_icon(self.logo_window.icon_size()))

        # 创建工具栏按钮
        self.icon_buttons = {}
        self.build_toolbar_buttons()
        for button in (self.btn_settings, self.icon_buttons['settings']):
            indicator = button._update_indicator = UpdateIndicator(button)
            self._update_indicators.append(indicator)

        self.main_frame.setVisible(False)      # 默认图标 UI；load_settings 里按配置切换

        self._syncing_thumbnails = False
        self._thumbnail_refresh_timer = QTimer(self)
        self._thumbnail_refresh_timer.setSingleShot(True)
        self._thumbnail_refresh_timer.setInterval(100)
        self._thumbnail_refresh_timer.timeout.connect(self.refresh_page_thumbnails)
        # 缩略图实时渲染：面板打开期间按节拍比对内容指纹，变了就重画当前页
        self._thumbnail_signature = None
        self._thumbnail_live_timer = QTimer(self)
        self._thumbnail_live_timer.setInterval(self.THUMBNAIL_LIVE_MS)
        self._thumbnail_live_timer.timeout.connect(self._tick_live_thumbnail)
        self._laser_fade = QTimer(self)
        self._laser_fade.setInterval(33)
        self._laser_fade.timeout.connect(self._tick_laser_fade)
        # 文字面板开着时盯屏幕键盘：只在面板打开期间跑（见 _request_keyboard）
        self._keyboard_watch = QTimer(self)
        self._keyboard_watch.timeout.connect(self._keyboard_watch_tick)
        self._keyboard_confirm_timer = QTimer(self)
        self._keyboard_confirm_timer.setSingleShot(True)
        self._keyboard_confirm_timer.timeout.connect(self._keyboard_confirm)
        self._keyboard_dismiss_timer = QTimer(self)
        self._keyboard_dismiss_timer.timeout.connect(self._keyboard_dismiss_tick)
        self._keyboard_launch_until = 0.0
        self._keyboard_dismiss_until = 0.0
        self._keyboard_dismiss_backends = ()
        self._keyboard_keeper = self._keyboard_initial_backend = None
        self._keyboard_was_seen = False
        self._keyboard_tried = ()
        self._keyboard_target = None
        self._resize_to_content()
        self.timer = QTimer(self); self.timer.timeout.connect(self.heartbeat_refresh)
        if self.runtime_context.ui_active:
            self.timer.start(self.HEARTBEAT_MS)

        # 自动保存定时器：每30秒保存一次画布内容
        self.autosave_timer = QTimer(self)
        self.autosave_timer.timeout.connect(self.auto_save)
        if self.runtime_context.ui_active:
            self.autosave_timer.start(self.autosave_interval_seconds * 1000)

        self.listener = None
        if self.runtime_context.global_keyboard and os.environ.get("MYSCREENDRAW_NO_KEYBOARD") != "1":
            self.listener = keyboard.Listener(on_press=self.on_global_key_press)
            self.listener.start()
        track_event("app_started", theme=self.theme_name)

        # 初始化生命周期管理器（托盘、后台、退出/重启）
        self._classroom_profiles = None
        self._undo_classroom_settings = None
        self._profile_apply_in_progress = False
        self.lifecycle = AppLifecycleManager(self)
        from software_guard_integration import SoftwareGuardIntegration
        self.software_guard = SoftwareGuardIntegration(self)
        from classisland_integration import ClassIslandIntegration
        self.classisland = ClassIslandIntegration(self,
            path=os.path.join(self.runtime_context.paths.data_dir if self.runtime_context.paths.practice else DATA_DIR,
                              "classisland-private.json"),
            enabled=not self.runtime_context.paths.practice and not context.embedded)
        from automation_integration import AutomationIntegration
        self.automation = AutomationIntegration(self,
            path=os.path.join(self.runtime_context.paths.data_dir if self.runtime_context.paths.practice else DATA_DIR,
                              "automation-private.json"))
        self.software_guard.mode_authorizer = lambda _target, _mode: self.classisland.authorize("annotation")
        self.ocr_bundle_dir = ""
        self.ocr_enabled = False
        self.ocr_auto = False
        self.ocr_output_mode = "add"
        self.ocr_pause_ms = 1200
        self.ocr_download_source = "gitcode"
        self.handwriting_components = None
        self.handwriting_settings_widget = None
        self.handwriting_ocr = None
        self.ppt = None
        self.health_banner = HealthBanner(self, self.persistence_health, tr, trf)
        self.lifecycle.register_tool_window(self.health_banner)
        if self.persistence_health.failures:
            self.health_banner.refresh()
        for component, error in STARTUP_DATA_ERRORS.items():
            self.persistence_health.failure(component, error)
        # 禁用默认的关闭即退出行为
        QApplication.instance().setQuitOnLastWindowClosed(False)
        from system_input import install
        self.system_input = install(self)

    def radius_tokens(self):
        """把「圆角」这一个用户可调值派生成样式表要用的一组半径。

        只暴露一个滑块、内部按比例派生，是为了让界面在任何取值下都协调：外框最圆、
        按钮次之、菜单项最方。各项都 clamp 到 >=0，且滑条手柄那一项永远保持圆形
        （手柄是正方形，半径超过边长一半就没有额外效果，取 min 防止样式表出现
        大于半边长的荒谬值）。
        """
        r = max(self.RADIUS_MIN, min(self.RADIUS_MAX, int(self.ui_radius)))
        handle = TOUCH_SLIDER_HANDLE // 2
        return {
            "frame": r,                              # 主外框
            "sub": max(0, round(r * 0.83)),           # 子面板（默认 12 → 10）
            "button": max(0, round(r * 0.5)),         # 普通按钮（默认 12 → 6）
            "mini": max(0, round(r * 0.83)),          # 迷你计时器（默认 12 → 10）
            "item": max(0, round(r * 0.33)),          # 菜单项 / 提示（默认 12 → 4）
            "groove": max(0, min(3, round(r * 0.25))),  # 滑轨凹槽：3px 高，别超过半高
            "handle": handle,                        # 滑块手柄恒为圆形
        }

    def apply_theme(self, *, relayout=True):
        t = self.theme
        border = t.get("border", t["accent"])
        rad = self.radius_tokens()
        # Set base palettes before QSS. Changing a window palette after QSS
        # can restore its children's previously polished colours in Qt.
        self._apply_color_scheme_controls()
        stylesheet = f"""
            QWidget {{ font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"; font-size: 12px; }}
            QWidget#MainFrame {{ background-color: {t["frame"]}; border-radius: {rad["frame"]}px; border: 2px solid {border}; }}
            /* 普通按钮恢复紧凑高度：min-height 会和上下 padding【相加】，之前写成
               min-height:38 + padding:16 + margin:2，实际每颗按钮至少 56px，竖栏因此
               被拉成截图里近百像素一颗。触控命中不能靠粗暴撑高整个界面。 */
            QPushButton {{ background-color: {t["button"]}; color: {t["text"]}; border-radius: {rad["button"]}px; padding: 6px 8px; font-weight: bold; border: none; margin: 1px; }}
            QPushButton:hover {{ background-color: {t["button_hover"]}; }}
            QPushButton:pressed {{ background-color: {t["accent"]}; color: {t["active_text"]}; }}
            QPushButton:disabled {{ background-color: {t["button"]}; color: {t["mode_off"]}; }}
            QPushButton:checked {{ background-color: {t["accent"]}; color: {t["active_text"]}; }}
            QPushButton#HistoryBtn {{ padding: 8px 2px; margin: 1px 0px; }}
            QPushButton#ModeBtn {{ background-color: {t["mode"]}; color: {t.get("on_selected", "white")}; }}
            QPushButton#ActiveTool {{ background-color: {t["accent"]}; color: {t["active_text"]}; }}
            QPushButton#ArrowBtn {{ background-color: {t["button"]}; min-width: {TOUCH_ARROW}px; max-width: {TOUCH_ARROW}px; min-height: {TOUCH_ARROW}px; max-height: {TOUCH_ARROW}px; padding: 0px; font-size: 12px; }}
            QPushButton#SquareBtn {{ min-width: {TOUCH_SQUARE}px; max-width: {TOUCH_SQUARE}px; min-height: {TOUCH_SQUARE}px; max-height: {TOUCH_SQUARE}px; padding: 0px; font-size: 15px; }}
            QPushButton#RotateBtn {{ min-width: {TOUCH_SQUARE}px; max-width: {TOUCH_SQUARE}px; min-height: {TOUCH_SQUARE}px; max-height: {TOUCH_SQUARE}px; padding: 0px; margin: 0px; background-color: transparent; border: none; }}
            QPushButton#RotateBtn:hover {{ background-color: {t["button_hover"]}; border-radius: {rad["button"]}px; }}
            QPushButton#RotateBtn:pressed {{ background-color: {t["accent"]}; border-radius: {rad["button"]}px; }}
            QPushButton#IconBtn {{ min-width: {TOUCH_MIN_BUTTON}px; max-width: {TOUCH_MIN_BUTTON}px; min-height: {TOUCH_MIN_BUTTON}px; max-height: {TOUCH_MIN_BUTTON}px; padding: 0px; margin: 1px; }}
            QPushButton#IconBtnActive {{ min-width: {TOUCH_MIN_BUTTON}px; max-width: {TOUCH_MIN_BUTTON}px; min-height: {TOUCH_MIN_BUTTON}px; max-height: {TOUCH_MIN_BUTTON}px; padding: 0px; margin: 1px; background-color: {t["accent"]}; }}
            QCheckBox {{ color: {t["text"]}; background: transparent; spacing: 6px; padding: 4px 0px; }}
            QLabel {{ color: {t["text"]}; font-size: 12px; padding: 2px; }}
            QLabel#TimerDisplay {{ font-size: 26px; font-weight: bold; color: {t["accent"]}; font-family: Consolas, "Microsoft YaHei"; padding: 2px 6px; }}
            QLabel#MiniTimer {{ background-color: {t["frame"]}; border: 2px solid {t["accent"]}; border-radius: {rad["mini"]}px; font-size: 20px; font-weight: bold; color: {t["accent"]}; font-family: Consolas, "Microsoft YaHei"; padding: 5px 16px; }}
            QLabel#SettingsSection {{ color: {t["accent"]}; font-size: 12px; font-weight: bold; padding: 6px 2px 2px 2px; }}
            QLabel#SettingsHint {{ color: {t["hint"]}; font-size: 12px; font-weight: 500; padding: 0px 2px 4px 2px; }}
            QWidget#SettingsWindow QLabel {{ color: {t["text"]}; font-size: 13px; }}
            QTreeWidget#SettingsCategories {{ background: {t["frame"]}; color: {t["text"]}; border: none; font-size: 12px; }}
            QTreeWidget#SettingsCategories::item {{ min-height: 22px; padding: 4px 2px; border-radius: {rad["item"]}px; }}
            QTreeWidget#SettingsCategories::item:hover {{ background: {t["button_hover"]}; }}
            QTreeWidget#SettingsCategories::item:selected {{ background: {t["accent"]}; color: {t["active_text"]}; }}
            QWidget#SettingsWindow QLabel#SettingsPageTitle {{ color: {t["text"]}; font-size: 16px; font-weight: bold; padding: 0px 4px; }}
            QWidget#SettingsPaneDismiss {{ background-color: rgba(0, 0, 0, 48); }}
            QToolButton#SettingsSidebarToggle, QToolButton#SettingsRailButton {{ background: transparent; color: {t["text"]}; border: 1px solid transparent; border-radius: {rad["item"]}px; padding: 0px; }}
            QToolButton#SettingsSidebarToggle:hover, QToolButton#SettingsRailButton:hover {{ background-color: {t["button_hover"]}; }}
            QToolButton#SettingsSidebarToggle:focus, QToolButton#SettingsRailButton:focus {{ border-color: {t["accent"]}; }}
            QToolButton#SettingsRailButton:checked {{ background-color: {t["accent"]}; color: {t["active_text"]}; border-left: 3px solid {t["active_text"]}; }}
            QWidget#SettingsContent QLabel,
            QWidget#SettingsContent QCheckBox,
            QWidget#SettingsContent QRadioButton {{ color: {t["text"]}; font-size: 13px; }}
            QWidget#SettingsContent QPushButton,
            QWidget#SettingsContent QToolButton,
            QWidget#SettingsContent QComboBox,
            QWidget#SettingsContent QSpinBox,
            QWidget#SettingsContent QLineEdit,
            QWidget#SettingsContent QTextBrowser {{ font-size: 13px; }}
            QWidget#SettingsContent QLabel#SettingsSection {{
                color: {t["text"]}; font-size: 13px; font-weight: bold;
                padding: 12px 2px 4px 2px;
            }}
            QWidget#SettingsContent QLabel#SettingsHint {{
                color: {t["text"]}; font-size: 13px; padding: 0px 2px 4px 2px;
            }}
            QWidget#GeometryLab QLabel {{ color: {t["text"]}; font-size: 12px; }}
            QWidget#GeometryLab QWidget#GeometryControlsPage {{ background-color: {t["panel"]}; }}
            QWidget#GeometryLab QTabWidget,
            QWidget#GeometryLab QTabBar,
            QWidget#GeometryLab QWidget#GeometryControlsViewport,
            QWidget#GeometryLab QScrollArea#GeometryControlsScroll {{ background-color: {t["panel"]}; border: none; }}
            QWidget#GeometryLab QTabWidget::pane {{ background: {t["panel"]}; border: none; }}
            QWidget#GeometryLab QTabBar::tab {{ background: {t["button"]}; color: {t["text"]}; padding: 7px; }}
            QWidget#GeometryLab QTabBar::tab:selected {{ background: {t["panel"]}; }}
            QWidget#GeometryLab QToolButton {{ background-color: {t["button"]}; color: {t["text"]}; border: 1px solid {border}; border-radius: 4px; padding: 4px; }}
            QWidget#GeometryLab QToolButton:hover {{ background-color: {t["button_hover"]}; }}
            QWidget#GeometryLab QCheckBox {{ color: {t["text"]}; }}
            QWidget#GeometryLab QDoubleSpinBox {{ background: {t["panel"]}; color: {t["text"]}; min-height: 26px; border: 1px solid {border}; }}
            QWidget#TeachingSurface {{ background-color: {t["panel"]}; color: {t["text"]}; }}
            QDialog#UpdateHistory {{ background-color: {t["panel"]}; color: {t["text"]}; }}
            QTextBrowser#ReleaseNotesBrowser {{ background-color: {t["panel"]}; color: {t["text"]}; border: 1px solid {border}; padding: 6px; }}
            QToolButton#ReleaseNotesToggle {{ background-color: {t["button"]}; color: {t["text"]}; padding: 6px; border-radius: {rad["button"]}px; }}
            QToolButton#ReleaseNotesToggle:hover {{ background-color: {t["button_hover"]}; }}
            QWidget#TeachingSurface QLabel {{ color: {t["text"]}; font-size: 14px; padding: 0px; }}
            QWidget#TeachingSurface QLabel#TeachingTitle {{ font-size: 16px; font-weight: bold; }}
            QWidget#TeachingSurface QScrollArea,
            QWidget#TeachingSurface QScrollArea > QWidget {{ background-color: {t["panel"]}; border: none; }}
            QWidget#TeachingSurface QWidget#TeachingContent {{ background-color: {t["panel"]}; }}
            QMenu {{ background-color: {t["panel"]}; color: {t["text"]}; border: 1.5px solid {border}; border-radius: {rad["button"]}px; padding: 4px; }}
            QMenu::item {{ padding: 10px 24px; border-radius: {rad["item"]}px; }}
            QMenu::item:selected {{ background-color: {t["accent"]}; color: {t["active_text"]}; }}
            QMenu::item:disabled {{ color: {t["mode_off"]}; }}
            QToolTip {{ background-color: {t["panel"]}; color: {t["text"]}; border: 1px solid {border}; border-radius: {rad["item"]}px; padding: 4px 6px; font-size: 12px; }}
            .Sub {{ background-color: {t["panel"]}; border-radius: {rad["sub"]}px; border: 1.5px solid {border}; padding: 6px; }}
            QSlider {{ min-height: {TOUCH_SLIDER}px; }}
            QSlider::groove:horizontal {{ height: 6px; background: {t["button_hover"]}; border-radius: {rad["groove"]}px; }}
            QSlider::handle:horizontal {{ background: {t["accent"]}; width: {TOUCH_SLIDER_HANDLE}px; height: {TOUCH_SLIDER_HANDLE}px; margin: -{TOUCH_SLIDER_HANDLE // 2 - 3}px 0; border-radius: {rad["handle"]}px; }}
            QScrollArea {{ background: transparent; border: none; }}
            /* 设置页滚动区的内容 widget 必须透明，否则它会拿调色板默认灰铺满、盖掉
               MainFrame 的主题底色（见 build_settings_panel 那段注释）。
               这里按 objectName 点名，是因为「让滚动区里一切都透明」的几种顺手写法
               实测会把按钮底色一起打穿：`QScrollArea *`、`QScrollArea QWidget`、
               全局 `QWidget` 三种都让非高亮按钮变成了 frame 色（而高亮那颗因为带
               `#ActiveTool` 的 objectName 特异性更高，反倒顶住了）——结果是看起来
               「所有按钮都高亮」。`QScrollArea > QWidget > QWidget` 在 Qt6 下实测
               不打穿（精确类匹配优先于基类匹配），但它依赖这条优先级规则，而按
               objectName 点名只命中一个 widget，不依赖任何优先级。 */
            QWidget#SettingsContent {{ background: transparent; }}
            QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0px; }}
            QScrollBar::handle:vertical {{ background: {t["button_hover"]}; border-radius: 5px; min-height: 30px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
            QListWidget {{ background-color: {t["panel"]}; color: {t["text"]}; border: none; }}
            QColorDialog QPushButton, QColorDialog QLabel {{ font-size: 12px; }}
        """ + controls_stylesheet(t) + self.color_scheme_stylesheet()
        # Qt repolishes every descendant even when the same QSS is assigned.
        # Startup reapplies appearance after the canvas and settings are ready.
        apply_theme_stylesheet(self, stylesheet)
        if self.teaching_presenter is not None:
            self.teaching_presenter.controller.setPalette(self.palette())
            apply_theme_stylesheet(self.teaching_presenter.controller, stylesheet)
        # 子菜单浮窗/选中面板/迷你计时器是独立顶层窗口，主面板的样式表覆盖不到，需各自下发
        for floating in (getattr(self, "menu_panel", None), getattr(self, "select_panel", None),
                         getattr(self, "mini_timer", None), getattr(self, "calc_panel", None),
                         getattr(self, "roster_panel", None), getattr(self, "thumbnail_panel", None),
                         getattr(self, "text_panel", None), getattr(self, "settings_panel", None),
                         getattr(self, "geometry_window", None)):
            if floating is not None:
                apply_theme_stylesheet(floating, stylesheet)
        if getattr(self, "pen_defaults_editor", None) is not None:
            self.pen_defaults_editor.apply_theme(t)
        if getattr(self, "software_guard", None) is not None:
            self.software_guard.apply_theme()
        if getattr(self, "ppt", None) is not None:
            self.ppt.apply_theme()
        # repaint_ui_icons below also applies the split-window theme.
        if hasattr(self, "btn_clear"):
            apply_theme_stylesheet(
                self.btn_clear,
                f"QPushButton {{ color: {t['clear']}; }} "
                f"QPushButton:pressed {{ color: {t['active_text']}; }}")
        if hasattr(self, "btn_theme"):
            # Light mode → offer dark; dark mode → offer light.
            self.btn_theme.setText(tr("dark_theme") if self.theme_name == "light" else tr("light_theme"))
        if hasattr(self, "btn_exit"):
            apply_theme_stylesheet(
                self.btn_exit, f"background-color: {t['danger']}; color: {t.get('on_danger', 'white')};")
        self._apply_mode_button_theme()
        # 旋转按钮已移除
        self.repaint_ui_icons(relayout=relayout)

    def color_scheme_stylesheet(self):
        """Semantic overrides keep shared controls and toolbar modules compatible."""
        if self.color_scheme == "classic":
            return ""
        t = self.theme
        return f"""
            QFrame#MainFrame {{ border: 2px solid {t['border']}; }}
            QPushButton#LogoButton {{ border-color: {t['border']}; }}
            QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit, QTextEdit, QPlainTextEdit {{
                border-color: {t['border']}; placeholder-text-color: {t['hint']};
            }}
            QComboBox QAbstractItemView {{ border-color: {t['border']}; }}
            QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {{ border-color: {t['focus']}; }}
            QToolButton#IconBtn:hover {{ background-color: {t['hover']}; }}
            QPushButton:pressed, QToolButton:pressed, QToolButton#IconBtn:pressed,
            QPushButton:checked, QToolButton:checked {{ background-color: {t['selected']}; color: {t['on_selected']}; }}
            QPushButton#ActiveTool, QToolButton#IconBtnActive {{ background-color: {t['selected']}; color: {t['on_selected']}; }}
            QPushButton#ActiveTool:hover, QToolButton#IconBtnActive:hover {{ background-color: {t['selected']}; }}
            QPushButton:disabled, QToolButton:disabled,
            QPushButton#ActiveTool:disabled, QToolButton#IconBtnActive:disabled {{ background-color: {t['button']}; color: {t['disabled']}; }}
            QListWidget::item:selected {{ background-color: {t['selected']}; color: {t['on_selected']}; }}
        """

    def _apply_color_scheme_controls(self):
        windows = [self] + [getattr(self, name, None) for name in (
            "menu_panel", "select_panel", "mini_timer", "calc_panel", "roster_panel",
            "thumbnail_panel", "text_panel", "settings_panel", "toolbar_window", "logo_window", "geometry_window")]
        toolbar = getattr(self, "toolbar_window", None)
        logo = getattr(self, "logo_window", None)
        if logo is not None:
            apply_theme_stylesheet(logo.logo_btn, self.color_scheme_stylesheet() + "QPushButton#LogoButton { background: transparent; }")
        if toolbar is not None:
            # Child QSS survives ToolbarWindow's internal size/theme reapplication.
            apply_theme_stylesheet(toolbar.main_frame, self.color_scheme_stylesheet() + "QFrame#MainFrame { background: transparent; } QToolButton#IconBtn { background: transparent; }")
        for window in windows:
            if window is None:
                continue
            palette = theme_palette(self.theme)
            if window.palette() != palette:
                window.setPalette(palette)
            for combo in window.findChildren(QComboBox):
                apply_combo_theme(combo, self.theme)
            # Give editors an explicit opaque placeholder color as well as the
            # inherited window palette; Qt otherwise applies its translucent
            # platform default and can make small hints difficult to read.
            for widget_type in (QLineEdit, QTextEdit, QPlainTextEdit, QDoubleSpinBox):
                for widget in window.findChildren(widget_type):
                    if widget.palette() != palette:
                        widget.setPalette(palette)
            for button in window.findChildren(QPushButton) + window.findChildren(QToolButton):
                ring = getattr(button, "_color_scheme_focus_ring", None)
                if ring is None and self.color_scheme != "classic":
                    ring = button._color_scheme_focus_ring = _ColorSchemeFocusRing(button, self)
                if ring is not None:
                    ring.sync()
                if self.color_scheme == "classic":
                    button._color_scheme_icon_key = None
        navigation = getattr(self, "settings_navigation", None)
        if navigation is not None:
            navigation.set_theme(self.theme)
        palm_settings = getattr(self, "palm_eraser_settings", None)
        if palm_settings is not None:
            palm_settings.apply_theme(self.theme)

    def _apply_mode_button_theme(self):
        if not hasattr(self, "btn_mode"):
            return
        t = self.theme
        enabled = self.canvas is None or self.canvas.is_drawing_mode
        if self.color_scheme == "classic":
            background, foreground = (t["mode"], "white") if enabled else (t["button"], t["text"])
        else:
            background = t['selected'] if enabled else t['button']
            foreground = t['on_selected'] if enabled else t['text']
        self.btn_mode.setStyleSheet(f"background-color: {background}; color: {foreground};")

    # 图标主面板的按钮清单：(键, 图标名, 提示文案 key, 点击处理器属性名, 对应的经典按钮属性名)
    # 最后一项是【状态镜像源】：经典按钮是唯一状态真相（高亮 / 可用性都写在它身上），
    # 图标按钮只是它的投影，由 sync_icon_buttons() 单向同步过来。这样新增/修改功能时
    # 仍然只需要维护经典按钮那一套状态逻辑，不会出现两套树各记一半、彼此不一致。
    ICON_ACTIONS = (
        ("mode",       "mouse",      "passthrough", "toggle_mode",            "btn_mode"),
        ("pen",        "pen",        "annotate",    "handle_annotate_click",  "btn_pen"),
        ("eraser",     "eraser",     "eraser",      "handle_eraser_click",    "btn_eraser"),
        ("select",     "select",     "select",      "handle_select_click",    "btn_select"),
        ("text",       "text",       "text",        "handle_text_click",      "btn_text"),
        ("shape",      "shape",      "shape",       "handle_shape_click",     "btn_shape"),
        ("tools",      "tools",      "tools",       "handle_tools_click",     "btn_tools"),
        ("folder",     "folder",     "file",        "handle_file_click",      "btn_file"),
        ("undo",       "undo",       "undo",        "undo",                   "btn_undo"),
        ("redo",       "redo",       "redo",        "redo",                   "btn_redo"),
        ("clear",      "clear",      "clear",       "clear",                  "btn_clear"),
        ("whiteboard", "whiteboard", "whiteboard",  "toggle_whiteboard",      "btn_whiteboard"),
        ("settings",   "settings",   "settings",    "open_settings_panel",    "btn_settings"),
        ("close",      "close",      "close_app",   "close_to_background", "btn_exit"),
    )

    # 白板控制区在图标树里只留白/黑板切换，正常按钮大小。
    # 翻页、新页、页码在右下角的跑道条上，不进主栏。
    ICON_WB_ACTIONS = (
        ("board_style", "board",      "board",     "toggle_board_style",    "btn_board_style"),
    )

    def _make_logo_icon(self, size=32):
        """绘制原创LOGO，使用主题颜色

        注意：边框由QPushButton的border提供，这里只绘制图标内容
        """
        pix = QPixmap(size, size); pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # 屏幕框（无边框，只有填充）
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.theme["button"]))
        p.drawRoundedRect(QRectF(4, 4, size - 8, size - 8), size * .18, size * .18)
        # 屏幕内容区域（用强调色勾勒）
        p.setPen(QPen(QColor(self.theme["accent"]), max(1.5, size//20)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(size*.25, size*.28, size*.50, size*.36), size*.06, size*.06)
        # 支架
        p.drawLine(QPointF(size*.42, size*.73), QPointF(size*.58, size*.73))
        p.drawLine(QPointF(size*.50, size*.64), QPointF(size*.50, size*.73))
        # 笔迹使用强调色
        p.setPen(QPen(QColor(self.theme["accent"]), max(1.8, size*.065), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        path = QPainterPath(QPointF(size*.32, size*.50)); path.cubicTo(size*.40, size*.32, size*.46, size*.60, size*.66, size*.38); p.drawPath(path)
        p.end(); return QIcon(pix)

    def toggle_collapsed(self):
        """兼容旧代码：分体设计中改为调用 toggle_toolbar_collapsed"""
        self.toggle_toolbar_collapsed()

    def _on_toolbar_dragged(self, new_toolbar_pos):
        """Move both windows from the toolbar's requested position."""
        logo = self.logo_window
        gap = toolbar_windows.LOGO_GAP
        if self.orientation == "portrait":
            logo.move(new_toolbar_pos.x(), new_toolbar_pos.y() - logo.height() - gap)
        else:
            logo.move(new_toolbar_pos.x() - logo.width() - gap, new_toolbar_pos.y())
        self._reposition_toolbar_next_to_logo(point=new_toolbar_pos)
        self._remember_auto_dock_edge()
        rail = getattr(self, "page_rail", None)
        if rail is not None and rail.isVisible():
            self._position_page_rail()
        self._schedule_split_save()
        if getattr(self, "menu_panel", None) is not None and self.menu_panel.isVisible():
            self.position_menu_panel()

    def _schedule_split_save(self):
        timer = getattr(self, "_split_save_timer", None)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setInterval(400)
            timer.timeout.connect(self.save_settings)
            self._split_save_timer = timer
        timer.start()

    def _on_logo_dragged(self, new_logo_pos):
        """LOGO 拖动时，展开的工具栏始终跟随移动。"""
        if self.toolbar_window.isVisible():
            self._reposition_toolbar_next_to_logo()
            if getattr(self, "menu_panel", None) is not None and self.menu_panel.isVisible():
                self.position_menu_panel()
        else:
            logo = self.logo_window
            x, y = toolbar_windows.clamp_point_into(
                logo.x(), logo.y(), logo.width(), logo.height(),
                toolbar_windows._available_rect(logo))
            logo.move(x, y)
        self._remember_auto_dock_edge(new_logo_pos)
        rail = getattr(self, "page_rail", None)
        if rail is not None and rail.isVisible():
            self._position_page_rail()
        self._schedule_split_save()

    def _toolbar_slot_next_to_logo(self, *, point=None):
        """Clamp the attached pair as one rectangle, with LOGO above/left.

        Oversized groups anchor at the available area's origin; do not clamp the
        toolbar again, which would overlap the LOGO or make the pair oscillate.
        """
        logo = self.logo_window
        toolbar = self.toolbar_window
        area = (toolbar_windows._available_rect(logo) if point is None
                else toolbar_windows._available_rect(logo, point=point))
        gap = toolbar_windows.LOGO_GAP
        if self.orientation == "portrait":
            width = max(logo.width(), toolbar.width())
            height = logo.height() + gap + toolbar.height()
            dx, dy = 0, logo.height() + gap
        else:
            width = logo.width() + gap + toolbar.width()
            height = max(logo.height(), toolbar.height())
            dx, dy = logo.width() + gap, 0
        lx, ly = toolbar_windows.clamp_point_into(logo.x(), logo.y(), width, height, area)
        return lx + dx, ly + dy

    def _reposition_toolbar_next_to_logo(self, *, include_hidden=False, point=None):
        """Position the attached windows together, without independent clamps."""
        if not hasattr(self, 'logo_window') or not self.logo_window:
            return
        if not hasattr(self, 'toolbar_window') or not self.toolbar_window:
            return

        toolbar = self.toolbar_window
        logo = self.logo_window
        # Repair legacy split layouts before every show/relayout/drag.
        self._toolbar_detached = False
        self._toolbar_saved_pos = None
        if not toolbar.isVisible() and not include_hidden:
            return
        x, y = self._toolbar_slot_next_to_logo(point=point)
        gap = toolbar_windows.LOGO_GAP
        if self.orientation == "portrait":
            lx, ly = x, y - logo.height() - gap
        else:
            lx, ly = x - logo.width() - gap, y
        if (lx, ly) != (logo.x(), logo.y()):
            logo.move(lx, ly)
        if (x, y) != (toolbar.x(), toolbar.y()):
            toolbar.move(x, y)

    @interface_action('toolbar.visibility_changed')
    def toggle_toolbar_collapsed(self):
        """LOGO点击：折叠/展开工具栏窗口"""
        if self.toolbar_window.isVisible() and not self._toolbar_collapsed:
            # 收起工具栏，但保留LOGO
            self.show_only_sub(None)
            self.close_thumbnail_panel()
            if self.settings_panel is not None:
                self.settings_panel.hide()
            self._toolbar_collapsed = True
            self.toolbar_window.hide()
            if hasattr(self, "lifecycle"):
                self.lifecycle.state = LifecycleState.COLLAPSED
        else:
            # 展开工具栏
            self._toolbar_collapsed = False
            self.sync_icon_buttons()
            self.toolbar_window.show()
            # 重新定位到LOGO旁边
            self._sync_split_geometry()
            # hide()/show() 不换 winId，心跳不会重绑 owner；不钉回画布之上的话，
            # 绘图模式下展开的工具栏会落在全屏画布底下、点不到。
            self.raise_floating(self.toolbar_window)
            if hasattr(self, "lifecycle"):
                self.lifecycle.state = LifecycleState.SHOWING
        self._sync_split_geometry()
        if not self._toolbar_collapsed and self.auto_dock_controls:
            self._dock_main_controls()

    def build_icon_frame(self):
        """兼容旧代码路径：不再使用，保留空实现"""
        pass

    def build_toolbar_buttons(self):
        """创建工具栏窗口的所有按钮"""
        from ui_icons import make_ui_icon

        # 主工具按钮
        for key, icon_name, tip_key, handler_name, mirror_name in self.ICON_ACTIONS:
            # Give every button an owner before any setVisible()/style/layout pass.
            # A parentless QToolButton is a real top-level window on Windows and
            # used to flash as a succession of tiny 39-121px startup windows.
            btn = QToolButton(self.toolbar_window.main_frame)
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            btn.setObjectName("IconBtn")
            btn.setProperty("icon_name", icon_name)
            btn.setIcon(make_ui_icon(icon_name, self.theme["text"], ICON_GLYPH))
            btn.setIconSize(QSize(ICON_GLYPH, ICON_GLYPH))
            btn.setText(tr(tip_key))
            btn.setToolTip(tr(tip_key))
            btn.setAccessibleName(tr(tip_key))

            # 连接处理器
            handler = getattr(self, handler_name, None)
            if key == 'clear':
                from image_annotation import ClearButtonGesture
                self._icon_clear_gesture = ClearButtonGesture(self, btn)
            elif handler:
                btn.clicked.connect(handler)

            self.icon_buttons[key] = btn
            self.toolbar_window.icon_buttons[key] = btn

        # 白板控制按钮：主栏只留白/黑板切换
        for key, icon_name, tip_key, handler_name, mirror_name in self.ICON_WB_ACTIONS:
            btn = QToolButton(self.toolbar_window.main_frame)
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            btn.setObjectName("IconBtn")
            btn.setProperty("icon_name", icon_name)
            btn.setIcon(make_ui_icon(icon_name, self.theme["text"], ICON_GLYPH))
            btn.setIconSize(QSize(ICON_GLYPH, ICON_GLYPH))
            btn.setText(tr(tip_key))
            btn.setToolTip(tr(tip_key))
            btn.setAccessibleName(tr(tip_key))

            # 连接处理器
            handler = getattr(self, handler_name, None)
            if handler:
                btn.clicked.connect(handler)

            self.icon_buttons[key] = btn
            self.toolbar_window.icon_buttons[key] = btn

        # 先下发样式（按钮的 min/max 尺寸写在样式表里），再重排并按内容收紧窗口；
        # 反过来会先按无样式的 sizeHint 定死窗口，样式一到按钮变大就被裁掉。
        rad = self.radius_tokens()
        self.toolbar_window.apply_theme(self.theme, rad["frame"], self.ui_opacity)
        self.toolbar_window._relayout_buttons()
        self.logo_window.apply_theme(self.theme, rad["frame"], self.ui_opacity,
                                     self._make_logo_icon(self.logo_window.icon_size()))
        self._sync_split_geometry()

        # 初始同步状态
        self.sync_icon_buttons()

    def _sync_split_geometry(self):
        """Keep LOGO and toolbar attached while fitting the current screen."""
        logo = getattr(self, "logo_window", None)
        toolbar = getattr(self, "toolbar_window", None)
        if logo is None or toolbar is None:
            return
        # Tool 窗口没有 QWidget 父级，显式共享模式和 LOGO 所在屏幕。
        logo._geometry_owner = toolbar._geometry_owner = self
        toolbar._geometry_anchor = logo
        area = toolbar_windows._available_rect(logo)
        if getattr(toolbar, "_fit_geometry", None) != area:
            toolbar._fit_geometry = QRect(area)
            toolbar.refresh_layout()
        want_w, want_h = toolbar.logo_size_for()
        if (want_w, want_h) != (logo.width(), logo.height()):
            logo.set_size(want_w, want_h)
            logo.logo_btn.setIcon(self._make_logo_icon(logo.icon_size()))
        area = toolbar_windows._available_rect(logo)
        lx, ly = toolbar_windows.clamp_point_into(logo.x(), logo.y(), logo.width(), logo.height(), area)
        # 竖栏贴底时不能把工具栏单独 clamp 回屏幕：会把中段盖到 LOGO 上。
        # 两扇窗口作为一个整体收进可用区，始终让 LOGO 位于工具栏上方。
        if (self.orientation == "portrait"
                and (toolbar.isVisible() or not self._toolbar_collapsed)):
            combined_height = logo.height() + toolbar_windows.LOGO_GAP + toolbar.height()
            lx, ly = toolbar_windows.clamp_point_into(lx, ly, max(logo.width(), toolbar.width()), combined_height, area)
        if (lx, ly) != (logo.x(), logo.y()):
            logo.move(lx, ly)
        self._reposition_toolbar_next_to_logo(
            include_hidden=not self._toolbar_collapsed)
        rail = getattr(self, "page_rail", None)
        if rail is not None and rail.isVisible():
            self._position_page_rail()

    def _dock_main_controls(self):
        """Center the attached controls on the orientation's preferred screen edge."""
        if not getattr(self, "auto_dock_controls", True):
            return False
        logo = getattr(self, "logo_window", None)
        toolbar = getattr(self, "toolbar_window", None)
        if logo is None or toolbar is None:
            return False

        # Resolve sizes and work-area/full-screen bounds after the current layout.
        self._sync_split_geometry()
        from toolbar_placement import dock_positions, normalize_dock_edge
        edge = getattr(self, "auto_dock_edge", "left")
        if self.orientation == "portrait":
            edge = normalize_dock_edge(edge, self.orientation)
            self.auto_dock_edge = edge
        elif edge not in ("left", "right"):
            edge = "left"
        area = toolbar_windows._available_rect(logo)
        logo_pos, toolbar_pos = dock_positions(
            area, self.orientation, edge, logo.size(), toolbar.size(),
            toolbar_windows.LOGO_GAP, toolbar_visible=not self._toolbar_collapsed)
        logo.move(logo_pos)
        if not self._toolbar_collapsed:
            toolbar.move(toolbar_pos)
        self._sync_split_geometry()
        return True

    def _remember_auto_dock_edge(self, logo_pos=None):
        """Remember the requested left/right dock for portrait or landscape."""
        if not hasattr(self, "logo_window"):
            return
        logo = self.logo_window
        pos = logo.pos() if logo_pos is None else logo_pos
        center = QPoint(pos.x() + logo.width() // 2, pos.y() + logo.height() // 2)
        area = toolbar_windows._available_rect(logo, point=center)
        self.auto_dock_edge = "right" if center.x() >= area.center().x() else "left"
        combo = getattr(self, "auto_dock_edge_combo", None)
        if combo is not None:
            blocked = combo.blockSignals(True)
            combo.setCurrentIndex(combo.findData(self.auto_dock_edge))
            combo.blockSignals(blocked)

    def _relayout_icon_frame(self, orientation):
        """分体设计：重新布局独立的工具栏窗口"""
        if hasattr(self, 'toolbar_window') and self.toolbar_window:
            self.toolbar_window.set_orientation(orientation)

    def _icon_prev_page(self):
        self.switch_whiteboard_page(-1)

    def _icon_next_page(self):
        self.switch_whiteboard_page(1)

    def _layout_icon_grid(self):
        """按当前方向重排图标网格：竖版严格单列、横版单行。"""
        if hasattr(self, 'toolbar_window') and self.toolbar_window:
            self.toolbar_window._relayout_buttons()

    def repaint_ui_icons(self, *, relayout=True):
        """主题变了就按新的文字色重绘所有图标（亮色主题下白色图标看不见）。"""
        buttons = getattr(self, "icon_buttons", None)
        if not buttons:
            return
        # 必须和 build_toolbar_buttons 用同一套图标（ui_icons），否则换主题后按钮换成
        # 旧表的另一种画法，两套风格混在一栏里。
        from ui_icons import make_ui_icon as _make_toolbar_icon
        for btn in buttons.values():
            name = btn.property("icon_name")
            if name:
                if self.color_scheme == "classic":
                    spec = (name, self.theme["text"], ICON_GLYPH)
                    if spec != getattr(btn, "_ui_icon_spec", None):
                        btn.setIcon(_make_toolbar_icon(name, self.theme["text"], ICON_GLYPH))
                        btn._ui_icon_spec = spec
                else:
                    self._sync_scheme_button_icon(btn, name, ICON_GLYPH)
        # 「批注」按钮带颜色点，上面按名字重画会把它抹掉，强制补回来
        self.refresh_annotate_badge(force=False)

        # 同时更新工具栏窗口的样式，并重新按内容收紧（圆角/主题不改按钮尺寸，但
        # 语言切换会改文案长度，按钮宽度跟着最长文案走）
        if hasattr(self, 'toolbar_window') and self.toolbar_window:
            rad = self.radius_tokens()
            self.toolbar_window.apply_theme(self.theme, rad["frame"], self.ui_opacity)
            if relayout:
                self.toolbar_window.refresh_layout()
        if hasattr(self, 'logo_window') and self.logo_window:
            rad = self.radius_tokens()
            self.logo_window.apply_theme(self.theme, rad["frame"], self.ui_opacity,
                                         self._make_logo_icon(self.logo_window.icon_size()))
            if relayout:
                self._sync_split_geometry()

    def sync_icon_buttons(self):
        """把经典按钮的状态单向投影到图标按钮上。

        经典按钮是唯一状态真相：高亮（objectName == "ActiveTool"）、可用性
        （isEnabled）、可见性都写在它身上，散落在 set_active_tool / update_history_ui /
        update_whiteboard_ui 等十几处。图标树不参与这些逻辑，只在这里读一遍、投影一遍。

        这样做的关键好处：以后改任何功能仍然只动经典那一套，不存在「两棵树各写一半」
        的漂移。代价是投影必须在每个状态变化后被调用——所以除了各处显式调用，
        heartbeat_refresh() 里还兜一次底。
        """
        buttons = getattr(self, "icon_buttons", None)
        if not buttons:
            return
        compact_mouse_mode = (self.canvas is not None and not self.canvas.is_drawing_mode
                              and not self.canvas.whiteboard_mode)
        layout_changed = False
        if compact_mouse_mode:
            profile = 'mouse'
        else:
            profile = 'expanded'
        ordered_keys = self.toolbar_button_layout[profile]
        if getattr(self.toolbar_window, 'button_order', None) != ordered_keys:
            self.toolbar_window.button_order = list(ordered_keys)
            layout_changed = True
        for key, icon_name, tip_key, handler_name, mirror_name in self.ICON_ACTIONS + self.ICON_WB_ACTIONS:
            btn = buttons.get(key)
            source = getattr(self, mirror_name, None)
            if btn is None or source is None:
                continue
            wanted_visible = key in ordered_keys
            if btn.isHidden() != (not wanted_visible):
                btn.setVisible(wanted_visible)
                layout_changed = True
            btn.setEnabled(source.isEnabled())
            active = source.objectName() == "ActiveTool"
            # 鼠标模式下高亮的是「鼠标」本身：画布不接收输入，批注工具并没有在生效，
            # 高亮停在批注上会让人以为点了鼠标却没切过去。
            if self.canvas is not None and not self.canvas.is_drawing_mode:
                active = key == "mode"
            want = "IconBtnActive" if active else "IconBtn"
            if btn.objectName() != want:
                btn.setObjectName(want)
                btn.setStyle(btn.style())        # objectName 变了必须重解样式表
            if self.color_scheme != "classic" and key != "pen":
                self._sync_scheme_button_icon(btn, btn.property("icon_name"), ICON_GLYPH)
            # 提示跟着经典按钮的文案走：模式键固定显示「鼠标」，白板键在
            # 「进入白板/退出白板」之间来回，写死 tr(key) 会让提示停在旧文案上。
            text = source.text().strip()
            if text and key not in ("pages",):
                btn.setToolTip(text)
                btn.setAccessibleName(text)
                if key in ("mode", "whiteboard", "board_style") and btn.text() != text:
                    btn.setText(text)
        if self.color_scheme != "classic":
            self.refresh_annotate_badge()
        # 鼠标模式只保留基础入口；进入批注后恢复完整工具集。
        if layout_changed and self.ui_mode == "icon" and hasattr(self, "toolbar_window"):
            # A profile change can resize the group. Preserve an existing dock,
            # but never let a heartbeat undo a manual drag.
            keep_docked = False
            if self.auto_dock_controls and self.toolbar_window.isVisible():
                from toolbar_placement import dock_positions
                logo, toolbar = self.logo_window, self.toolbar_window
                keep_docked = (logo.pos(), toolbar.pos()) == dock_positions(
                    toolbar_windows._available_rect(logo), self.orientation,
                    self.auto_dock_edge, logo.size(), toolbar.size(), toolbar_windows.LOGO_GAP)
            self.toolbar_window.refresh_layout()
            if keep_docked:
                self._dock_main_controls()
            else:
                self._sync_split_geometry()
        page_btn = buttons.get("pages")
        if page_btn is not None and getattr(self, "page_label", None) is not None:
            label = self.page_label.text().strip()
            page_btn.setToolTip(trf("page_of", value=label) if label else tr("page_list"))
        # 白板控制区的显隐跟着经典的 wb_box。
        # 这里【必须】用 isHidden() 而不是 isVisible()：Qt 的 isVisible() 还要求所有祖先
        # 可见，而图标模式下 main_frame 整个是隐藏的，wb_box 的 isVisible() 恒为 False——
        # 用它来投影的话，图标模式下进白板永远看不到翻页栏。isHidden() 只反映「这个控件
        # 自己有没有被显式隐藏」，那才是 update_whiteboard_ui() 写进去的那个意图。
        if getattr(self, "wb_box", None) is not None and hasattr(self, "toolbar_window"):
            want_visible = not self.wb_box.isHidden()
            if self.toolbar_window.icon_wb_box.isHidden() == want_visible:
                self.toolbar_window.icon_wb_box.setVisible(want_visible)
                if self.ui_mode == "icon":
                    self.toolbar_window.refresh_layout()
                    self._sync_split_geometry()
                    if getattr(self, "menu_panel", None) is not None and self.menu_panel.isVisible():
                        self.position_menu_panel()

    def begin_startup_ui(self):
        """Keep every top-level control hidden until settings and geometry settle."""
        self._startup_ui_deferred = True
        self.hide()
        if hasattr(self, 'logo_window'):
            self.logo_window.hide()
        if hasattr(self, 'toolbar_window'):
            self.toolbar_window.hide()

    def complete_startup_ui(self):
        """Reveal only the production split UI after startup initialization."""
        self._startup_ui_deferred = False
        self.set_ui_mode("icon", persist=False)

    def set_ui_mode(self, mode, persist=True):
        """图标主面板是唯一界面，分体设计：显示LOGO和工具栏窗口。"""
        if mode not in ("classic", "icon"):
            return
        self._stop_submenu_animations(hide_overlay=True, snap_open=True)
        # 统一为图标式分体设计
        self.ui_mode = "icon"
        self.main_frame.setVisible(False)
        # 显示分体窗口
        if (self.runtime_context.ui_active and not self._teaching_suspended
                and not (getattr(self, "ppt", None) is not None and self.ppt.active)
                and not self._startup_ui_deferred
                and hasattr(self, 'logo_window')
                and hasattr(self, 'toolbar_window')):
            # 只有没有保存过位置（首次启动）才落到左上角；否则 load_settings 刚恢复的
            # 位置会被这里覆盖，用户每次启动都发现 LOGO 又跑回 (20, 20)。
            if not getattr(self, "_split_position_restored", False):
                self.logo_window.move(20, 20)
                self._split_position_restored = True
            # Visibility, size and attachment must settle before the first
            # native Show event; otherwise Windows briefly paints the toolbar
            # at its stale constructor position and then jumps it beside LOGO.
            self.sync_icon_buttons()
            self._sync_split_geometry()
            if self.auto_dock_controls:
                self._dock_main_controls()
            self.logo_window.show()
            self.toolbar_window.show()
            # 刚 show() 出来的窗口还没进 owner 链，先钉到画布之上，别等心跳
            self.raise_floating(self.toolbar_window)
            self.raise_floating(self.logo_window)
        self.sync_icon_buttons()
        if getattr(self, "menu_panel", None) is not None and self.menu_panel.isVisible():
            self.position_menu_panel()
        self.heartbeat_refresh()
        self.sync_settings_panel()
        self.reposition_settings_panel()
        if persist:
            self.save_settings()
        track_event("ui_mode_unified", from_mode=mode)

    def _build_page_rail(self):
        """右下角的翻页条：一条跑道形连体按钮。

        从左到右是新页（+）、上页（箭头下带文字）、当前页/总页数、下页（箭头下带文字）。
        它是独立的置顶窗口，不进主栏，所以进白板不会把工具栏撑高、压住 LOGO。
        """
        from ui_icons import make_ui_icon
        self.page_rail = QWidget()
        self.page_rail.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.page_rail.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.page_rail.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        row = QHBoxLayout(self.page_rail)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        self.rail_new = QToolButton()
        self.rail_new.setObjectName('PageRailStart')
        self.rail_new.setText("+")
        self.rail_new.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.rail_new.clicked.connect(self.new_whiteboard_page)
        self.rail_prev = QToolButton()
        self.rail_prev.setText(tr("prev"))
        self.rail_prev.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.rail_prev.clicked.connect(lambda: self.switch_whiteboard_page(-1))
        self.rail_count = QToolButton()
        self.rail_count.setText("1/1")
        self.rail_count.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.rail_count.clicked.connect(self.toggle_thumbnail_panel)
        self.rail_next = QToolButton()
        self.rail_next.setObjectName('PageRailEnd' if self.runtime_context.embedded else 'PageRailNext')
        self.rail_next.setText(tr("next"))
        self.rail_next.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.rail_next.clicked.connect(lambda: self.switch_whiteboard_page(1))
        for button in (self.rail_new, self.rail_prev, self.rail_count, self.rail_next):
            row.addWidget(button)
        self.rail_dual = QToolButton(self.page_rail)
        self.rail_dual.setObjectName('PageRailEnd')
        self.rail_dual.setText("")
        self.rail_dual.setAccessibleName(tr("dual_title"))
        self.rail_dual.setToolTip(tr("dual_title"))
        self.rail_dual.setIcon(make_ui_icon("dual", self.theme["text"], ICON_GLYPH))
        self.rail_dual.setIconSize(QSize(ICON_GLYPH, ICON_GLYPH))
        self.rail_dual.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.rail_dual.clicked.connect(self.open_dual_board)
        # Each student's existing whiteboard/close button returns to the host.
        self.rail_dual.setVisible(not self.runtime_context.embedded)
        row.addWidget(self.rail_dual)
        self.page_rail.hide()

    def _position_page_rail(self):
        """贴在白板画布所在屏幕的右下角，不为任务栏预留空白。"""
        rail = getattr(self, "page_rail", None)
        if rail is None:
            return
        rail._geometry_owner = self
        canvas = getattr(self, "canvas", None)
        rail._geometry_anchor = canvas if canvas is not None else self
        area = toolbar_windows._available_rect(rail)
        margin = 16
        for button in (self.rail_prev, self.rail_next):
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setToolTip(button.text())
            button.setAccessibleName(button.text())
        if rail.sizeHint().width() > area.width() - margin * 2:
            for button in (self.rail_prev, self.rail_next):
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        rail.adjustSize()
        x = area.right() - rail.width() - margin + 1
        y = area.bottom() - rail.height() - margin + 1
        x, y = max(area.left(), x), max(area.top(), y)
        controls = [window.geometry() for window in
                    (getattr(self, "logo_window", None), getattr(self, "toolbar_window", None))
                    if window is not None and window.isVisible()]
        if controls:
            group = QRect(controls[0])
            for rect in controls[1:]:
                group = group.united(rect)
            preferred = QRect(x, y, rail.width(), rail.height())
            if preferred.intersects(group):
                gap = 8
                # 先沿底边左右避让；整行放不下时，才紧贴工具栏上方。
                candidates = [QRect(left, top, rail.width(), rail.height())
                              for top in (y, group.top() - rail.height() - gap)
                              for left in (x, group.left() - rail.width() - gap,
                                           group.right() + gap + 1, area.left())]
                for candidate in candidates:
                    if area.contains(candidate) and not candidate.intersects(group):
                        x, y = candidate.x(), candidate.y()
                        break
        rail.move(x, y)
        if getattr(self, "thumbnail_panel", None) is not None and self.thumbnail_panel.isVisible():
            self._position_thumbnail_panel()

    def _position_thumbnail_panel(self):
        """Fit a page overview above the rail, leaving room for teaching controls."""
        area = toolbar_windows._available_rect(self.page_rail)
        rail = self.page_rail.geometry()
        gap = 8
        width = min(1000, max(320, int(area.width() * 0.70)), area.width() - 2 * gap)
        height = min(680, max(1, rail.top() - area.top() - 2 * gap))
        self.thumbnail_panel.setMinimumSize(0, 0)
        self.thumbnail_panel.resize(width, height)
        x = max(area.left(), min(rail.right() - width + 1, area.right() - width + 1))
        y = max(area.top(), rail.top() - height - gap)
        self.thumbnail_panel.move(x, y)

    def _apply_page_rail_style(self):
        """颜色跟着板色走：白底用深色字，黑板用浅色字，两边都看得清。"""
        rail = getattr(self, "page_rail", None)
        if rail is None or self.canvas is None:
            return
        black_board = self.canvas.board_style == "BLACK"
        ink = "#f4f7f4" if black_board else "#1c2420"
        ground = "rgba(28, 36, 32, 210)" if black_board else "rgba(255, 255, 255, 230)"
        divider = "rgba(255, 255, 255, 70)" if black_board else "rgba(28, 36, 32, 45)"
        rail.setStyleSheet(f"""
            QWidget {{
                background: transparent;
            }}
            QToolButton {{
                background-color: {ground};
                color: {ink};
                border: none;
                border-right: 1px solid {divider};
                padding: 2px 14px;
                min-height: 46px;
                font-size: 13px;
            }}
            QToolButton:hover {{
                background-color: {"rgba(255, 255, 255, 40)" if black_board else "rgba(28, 36, 32, 18)"};
            }}
        """)
        rail.setStyleSheet(rail.styleSheet() + """
            QToolButton#PageRailStart { border-top-left-radius: 24px; border-bottom-left-radius: 24px; font-size: 22px; min-width: 46px; }
            QToolButton#PageRailEnd { border-top-right-radius: 24px; border-bottom-right-radius: 24px; border-right: none; }
        """)
        arrow = "#f4f7f4" if black_board else "#1c2420"
        from ui_icons import make_ui_icon
        muted = "#9aa89f" if black_board else "#919991"
        first = self.canvas.current_page <= 0
        last = self.canvas.current_page >= len(self.canvas.pages) - 1
        self.rail_prev.setEnabled(True)
        self.rail_next.setEnabled(True)
        self.rail_prev.setStyleSheet(f"color: {muted if first else ink};")
        self.rail_next.setStyleSheet(f"color: {muted if last else ink};")
        self.rail_dual.setIcon(make_ui_icon("dual", ink, ICON_GLYPH))
        self.rail_prev.setIcon(make_ui_icon("page_prev", muted if first else arrow, 16))
        self.rail_next.setIcon(make_ui_icon("page_next", muted if last else arrow, 16))
        self.rail_prev.setIconSize(QSize(16, 16))
        self.rail_next.setIconSize(QSize(16, 16))

    def _layout_wb_box(self):
        """主栏的白板区现在只有白/黑板切换一颗，保持普通按钮大小。"""
        if hasattr(self, "btn_board_style"):
            self.btn_board_style.setMinimumHeight(0)
            self.btn_board_style.setMaximumHeight(16777215)
            self.btn_board_style.setVisible(True)

    def _thumbnail_page_changed(self, row):
        if getattr(self, "_syncing_thumbnails", False) or row < 0:
            return
        if self.canvas and self.canvas.whiteboard_mode and row != self.canvas.current_page:
            previous = self.canvas.current_page
            with teaching_document_operation(self, "page.changed") as (events, operation):
                with events.suppress() if events is not None else contextlib.nullcontext():
                    self.canvas.switch_page(row - self.canvas.current_page)
                    self.update_whiteboard_ui()
                if events is not None and self.canvas.current_page != previous:
                    events.emit_result(operation, "page.changed", "success", {
                        "previous_page": previous + 1, "page": self.canvas.current_page + 1,
                        "pages": len(self.canvas.pages), "page_id": self.canvas._page_id})

    def _thumbnail_page_activated(self, item):
        row = self.thumbnail_list.row(item)
        if self.canvas and self.canvas.whiteboard_mode and 0 <= row < len(self.canvas.pages):
            self._thumbnail_page_changed(row)
            self.close_thumbnail_panel()

    def close_thumbnail_panel(self):
        """收起缩略图浮窗并停掉实时渲染。

        缩略图是独立浮窗，不在 all_subs() 里，所以 show_only_sub() 原先完全管不到它：
        缩略图开着再点开任意子菜单，两个浮窗都会调 raise_floating 抢置顶，而
        HWND_TOPMOST 决定不了同层兄弟的高低——谁在上全看运气，压在下面的那个点不动。

        必须连计时器一起停：只 hide() 的话 _thumbnail_live_timer 仍以 150ms 节拍把整本
        白板逐页渲染成 pixmap，白占主线程拖慢正在书写的笔迹。
        """
        if not hasattr(self, "thumbnail_panel"):
            return False
        # 计时器无条件停，不受可见性判断影响。面板可能已被别的路径 hide() 掉，此时
        # isVisible() 为假、提前 return，计时器就再也停不下来——实测它会一直以 150ms
        # 节拍把整本白板逐页渲染成 pixmap，白占主线程拖慢正在书写的笔迹。
        was_visible = self.thumbnail_panel.isVisible()
        if was_visible:
            self.thumbnail_panel.hide()
        if self._thumbnail_live_timer.isActive():
            self._thumbnail_live_timer.stop()
        return was_visible

    def toggle_thumbnail_panel(self):
        if not self.canvas or not self.canvas.whiteboard_mode:
            return
        with teaching_document_operation(self, "thumbnails.opened") as (events, operation):
            if self.close_thumbnail_panel():
                return
            # 反向也要让位：否则「开子菜单→缩略图关」之后再开缩略图，子菜单还在，
            # 两个浮窗又并存，争抢原样复现。
            self.show_only_sub(None)
            self._stop_menu_close_animation(hide_overlay=True)
            self._position_thumbnail_panel()
            self.thumbnail_panel.show()
            self.refresh_page_thumbnails(force=True)
            self.raise_floating(self.thumbnail_panel)
            self._thumbnail_live_timer.start()      # 打开即进入实时渲染
            if events is not None and self.thumbnail_panel.isVisible():
                events.emit_result(operation, "thumbnails.opened", "success", {"pages": self.thumbnail_list.count()})

    THUMBNAIL_SIZE = QSize(260, 170)
    THUMBNAIL_LIVE_MS = 150        # 实时刷新节拍：约 7fps，肉眼上就是「落墨即现」
    THUMBNAIL_MAX_MS = 2000        # 退避上限：再重的页面也至少两秒更新一次
    THUMBNAIL_DUTY = 10            # 节拍 ≥ 单帧渲染耗时的 10 倍，即最多占用 10% 的主线程

    def refresh_page_thumbnails(self, force=False):
        if not hasattr(self, "thumbnail_list") or not self.canvas:
            return
        ppt = getattr(self.canvas, "_ppt_annotation", None)
        if ppt is not None and ppt.owns_live_page:
            # The live page belongs to PPT; normal page labels and revision
            # state must wait until the whiteboard document is restored.
            return
        if not force and not self.thumbnail_panel.isVisible():
            return
        cv = self.canvas
        cv.document_signature()  # Assign IDs to legacy pages without serializing.
        pages = cv.pages
        order = tuple(page["page_id"] for page in pages)
        self._syncing_thumbnails = True
        try:
            if order != self._thumbnail_order or self.thumbnail_list.count() != len(order):
                self.thumbnail_list.clear()
                for page in pages:
                    item = QListWidgetItem()
                    item.setData(Qt.ItemDataRole.UserRole, page["page_id"])
                    item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
                    cached = self._thumbnail_cache.get(page["page_id"])
                    if cached is not None:
                        item.setIcon(cached[1])
                    self.thumbnail_list.addItem(item)
                self._thumbnail_order = order
                self._thumbnail_cache = {key: value for key, value in self._thumbnail_cache.items() if key in order}
            for index, page in enumerate(pages):
                name = cv._page_name if index == cv.current_page else page.get("name", "")
                self.thumbnail_list.item(index).setText(name or trf("page_label", index=index + 1))
            if pages and self.thumbnail_list.currentRow() != cv.current_page:
                self.thumbnail_list.setCurrentRow(cv.current_page)
                self.thumbnail_list.scrollToItem(self.thumbnail_list.item(cv.current_page))
            self.thumbnail_list.doItemsLayout()
        finally:
            self._syncing_thumbnails = False
        self._thumbnail_signature = cv.content_signature()
        self._render_visible_thumbnails()

    def _render_visible_thumbnails(self):
        if (getattr(self, "_syncing_thumbnails", False) or not self.canvas or
                not self.thumbnail_panel.isVisible() or not self.canvas.whiteboard_mode or
                getattr(self, "_grabbing", False)):
            return
        cv = self.canvas
        viewport = self.thumbnail_list.viewport().rect()
        started = time.perf_counter()
        rendered = 0
        for index in range(min(self.thumbnail_list.count(), len(cv.pages))):
            item = self.thumbnail_list.item(index)
            if not self.thumbnail_list.visualItemRect(item).intersects(viewport):
                continue
            source = cv.live_page() if index == cv.current_page else cv.pages[index]
            page_id = source.get("page_id")
            key = (cv.page_cache_key(source), cv.board_style, cv.width(), cv.height(),
                   self.THUMBNAIL_SIZE.width(), self.THUMBNAIL_SIZE.height())
            cached = self._thumbnail_cache.get(page_id)
            if cached is not None and cached[0] == key:
                if item.icon().cacheKey() != cached[1].cacheKey():
                    item.setIcon(cached[1])
                continue
            try:
                pixmap = cv.render_page_pixmap(source, self.THUMBNAIL_SIZE)
                icon = QIcon(pixmap)
            except Exception:
                LOGGER.exception("Thumbnail rendering failed for page %s", index + 1)
                icon = QIcon()
            self._thumbnail_cache[page_id] = (key, icon)
            item.setIcon(icon)
            rendered += 1
            # Bound each GUI turn; the next live tick/scroll picks up remaining
            # visible pages, never pre-render every offscreen page.
            if rendered >= 2 or time.perf_counter() - started >= 0.012:
                break
        if rendered:
            cost_ms = (time.perf_counter() - started) * 1000.0
            target = int(max(self.THUMBNAIL_LIVE_MS, min(self.THUMBNAIL_MAX_MS, cost_ms * self.THUMBNAIL_DUTY)))
            self._thumbnail_live_timer.setInterval(target)

    def _tick_live_thumbnail(self):
        if getattr(self, "_grabbing", False):
            return
        if not self.canvas or not self.thumbnail_panel.isVisible() or not self.canvas.whiteboard_mode:
            self._thumbnail_live_timer.stop()
            return
        if self.thumbnail_list.count() != len(self.canvas.pages):
            self.refresh_page_thumbnails(force=True)
        else:
            self._render_visible_thumbnails()
        self._thumbnail_signature = self.canvas.content_signature()

    def copy_whiteboard_page(self):
        with teaching_document_operation(self, "page.copied") as (events, operation):
            cv = self.canvas
            before = [page.get("page_id") for page in cv.pages] if cv and operation is not None else None
            source_id = cv._page_id if cv and operation is not None else None
            source_index = cv.current_page if cv else None
            placement = self.page_copy_placement
            content = serialize_page(cv.capture_page()) if cv and operation is not None else None
            if content is not None:
                content.pop("page_id", None)
                content.pop("name", None)
            if cv and cv.duplicate_page(placement=placement):
                self.update_whiteboard_ui()
                if events is not None and operation is not None:
                    copied = serialize_page(cv.capture_page())
                    copied.pop("page_id", None)
                    copied.pop("name", None)
                    expected = {"before": source_index, "after": source_index + 1,
                                "first": 0, "last": len(before)}[placement]
                    actual = [page.get("page_id") for page in cv.pages]
                    added = set(actual) - set(before)
                    valid = (len(added) == 1 and len(actual) == len(before) + 1
                             and [page_id for page_id in actual if page_id not in added] == before
                             and source_id in actual and cv._page_id in added
                             and cv.current_page == expected and content == copied)
                    events.emit_result(operation, "page.copied", "success" if valid else "failed", {
                        "source_page_id": source_id, "page_id": cv._page_id,
                        "placement": placement, "page": cv.current_page + 1,
                        "pages": len(cv.pages), "added": len(added), "content_matches": content == copied})
            elif cv and len(cv.pages) >= MAX_PAGES:
                notify_user(self, tr("page_list"), trf("page_limit", count=MAX_PAGES), level="warning")

    def rename_whiteboard_page(self):
        if not self.canvas or not self.canvas.whiteboard_mode:
            return
        with teaching_document_operation(self, "page.renamed") as (events, operation):
            page_id = self.canvas._page_id
            changed = False
            self.pause_callbacks()
            try:
                name, accepted = QInputDialog.getText(self, tr("rename_page"), tr("page_name"),
                    text=self.canvas._page_name or trf("page_label", index=self.canvas.current_page + 1))
                if accepted and self.canvas.rename_page(self.canvas.current_page, name):
                    changed = True
                    self.update_whiteboard_ui()
            finally:
                self.resume_callbacks()
                if self.thumbnail_panel.isVisible():
                    self._thumbnail_live_timer.start()
            if events is not None and changed and self.canvas._page_id == page_id:
                events.emit_result(operation, "page.renamed", "success", {
                    "page_id": page_id, "page": self.canvas.current_page + 1, "pages": len(self.canvas.pages)})

    def reorder_whiteboard_page(self, source, destination):
        with teaching_document_operation(self, "page.reordered") as (events, operation):
            page_id = (self.canvas.pages[source].get("page_id") if self.canvas and
                       0 <= source < len(self.canvas.pages) else None)
            before = ([page.get("page_id") for page in self.canvas.pages]
                      if self.canvas and operation is not None else None)
            active_id = self.canvas._page_id if self.canvas and operation is not None else None
            if self.canvas and self.canvas.move_page(source, destination):
                self.update_whiteboard_ui()
                if events is not None and operation is not None:
                    expected = list(before)
                    expected.insert(destination, expected.pop(source))
                    actual = [page.get("page_id") for page in self.canvas.pages]
                    valid = actual == expected and self.canvas._page_id == active_id
                    events.emit_result(operation, "page.reordered", "success" if valid else "failed", {
                        "page_id": page_id, "source": source, "destination": destination,
                        "next_page_id": actual[destination + 1] if destination + 1 < len(actual) else None,
                        "current_page_id": self.canvas._page_id, "page": self.canvas.current_page + 1,
                        "pages": len(self.canvas.pages)})

    def update_whiteboard_ui(self):
        if not self.canvas:
            return
        tip = tr('media_clear_hint') if self.canvas.image_annotation_mode else tr('clear')
        self.btn_clear.setToolTip(tip)
        if 'clear' in self.icon_buttons:
            self.icon_buttons['clear'].setToolTip(tip)
        self.btn_mode.setText(tr("canvas_roam" if self.canvas.whiteboard_mode and self.canvas.board_view_active else "mouse"))
        if hasattr(self, "btn_view_home"):
            self.btn_view_home.setEnabled(self.canvas.board_view_active)
            self.btn_view_fit.setEnabled(self.canvas.board_view_active)
        self.sync_canvas_input_mode()
        total = max(1, len(self.canvas.pages))
        current = self.canvas.current_page + 1
        if hasattr(self, "page_label"):
            self.page_label.setText(f"{current}/{total}")
        if hasattr(self, "btn_whiteboard"):
            self.btn_whiteboard.setText(tr("exit_whiteboard") if self.canvas.whiteboard_mode else tr("whiteboard"))
        if hasattr(self, "btn_board_style"):
            self.btn_board_style.setText(tr("board_white") if self.canvas.board_style == "BLACK" else tr("board"))
        if hasattr(self, "wb_box"):
            self.wb_box.setVisible(self.canvas.whiteboard_mode)   # 白/黑板切换只在白板模式显示
            self._resize_to_content()
        if hasattr(self, "page_rail"):
            total = max(1, len(self.canvas.pages))
            current = self.canvas.current_page + 1
            self.rail_count.setText(f"{current}/{total}")
            self._apply_page_rail_style()
            foreground = not hasattr(self, "lifecycle") or self.lifecycle.state not in (LifecycleState.HIDDEN, LifecycleState.QUITTING)
            dual_active = self.dual_board_window is not None and self.dual_board_window.isVisible()
            if self.canvas.whiteboard_mode and foreground and not dual_active:
                self.page_rail.show()
                self._position_page_rail()
                mark_tool_window(int(self.page_rail.winId()))
                self.raise_floating(self.page_rail)
            else:
                self.page_rail.hide()
        # 退出白板时必须把可能打开着的缩略图面板一起收起：toggle_thumbnail_panel 在非白板态会
        # 直接 return 不允许再关闭，若不在这里主动 hide，面板会一直留在屏幕上、还显示一张
        # 名为「第 1 页」的误导性整屏截图缩略图，直到重启程序。
        if not self.canvas.whiteboard_mode:
            self.close_thumbnail_panel()
            if self.dual_board_window is not None:
                self.dual_board_window.hide()
        self.sync_icon_buttons()
        self.refresh_page_thumbnails()
        # Imports and classroom integrations can change boards without the toolbar button.
        if getattr(self, '_last_board_mode', False) != self.canvas.whiteboard_mode:
            self._last_board_mode = self.canvas.whiteboard_mode
            self._dock_main_controls()

    def toggle_whiteboard(self):
        previous = self.canvas.whiteboard_mode
        name = "whiteboard.exited" if previous else "whiteboard.entered"
        with teaching_document_operation(self, name) as (events, operation):
            with events.suppress() if events is not None else contextlib.nullcontext():
                if previous:
                    self.canvas.exit_whiteboard()
                    self.select_panel.hide()
                else:
                    self.canvas.enter_whiteboard()
                    self.select_panel.hide()
                self.update_whiteboard_ui()
                self.heartbeat_refresh()
            if events is not None and previous != self.canvas.whiteboard_mode:
                events.emit_result(operation, name, "success",
                    {"whiteboard_mode": self.canvas.whiteboard_mode, "pages": len(self.canvas.pages)})
        if self.canvas.whiteboard_mode:
            self.maybe_show_teaching_context_hint("whiteboard.pages")

    def new_whiteboard_page(self):
        before = len(self.canvas.pages)
        with teaching_document_operation(self, "page.created") as (events, operation):
            with events.suppress() if events is not None else contextlib.nullcontext():
                self.canvas.new_page()
                self.update_whiteboard_ui()
                self.select_panel.hide()
            if events is not None and len(self.canvas.pages) > before:
                events.emit_result(operation, "page.created", "success",
                    {"page": self.canvas.current_page + 1, "pages": len(self.canvas.pages),
                     "page_id": self.canvas._page_id})

    def delete_whiteboard_page(self):
        if not self.canvas or not self.canvas.whiteboard_mode:
            return
        with teaching_document_operation(self, "page.deleted") as (events, operation):
            self.canvas.ensure_page_names()
            index = self.canvas.current_page
            page_id = self.canvas._page_id
            document_generation = self._document_generation
            page_name = self.canvas._page_name or trf("page_label", index=index + 1)
            before = {page.get("page_id") for page in self.canvas.pages} if operation is not None else None
            before_content = ([serialize_page(page) for page in self.canvas.document_pages()]
                              if operation is not None else None)
            box = QMessageBox(self.thumbnail_panel)
            # The synchronous Show handler must preserve the same Qt owner
            # as the explicit raise below, including during a nested modal loop.
            box._keep_qt_owner = True
            box.setWindowTitle(tr("delete_page"))
            box.setTextFormat(Qt.TextFormat.PlainText)
            box.setText(trf("delete_named_page_confirm", name=page_name))
            box.setIcon(QMessageBox.Icon.Warning)
            box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
            box.setDefaultButton(QMessageBox.StandardButton.Cancel)
            box.setEscapeButton(QMessageBox.StandardButton.Cancel)
            box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
            box.setStyleSheet(self.styleSheet())
            was_live = self._thumbnail_live_timer.isActive()
            removed = False
            self.pause_callbacks()
            try:
                box.show()
                self.raise_floating(box, bind_owner=False)
                accepted = box.exec() == QMessageBox.StandardButton.Yes
                target_index = next((i for i, page in enumerate(self.canvas.pages)
                                     if page.get("page_id") == page_id), None)
                if (accepted and self._document_generation == document_generation
                        and target_index is not None and self.canvas.delete_page(target_index)):
                    removed = True
                    self.select_panel.hide()
                    self.update_whiteboard_ui()
            finally:
                box.hide()
                box.deleteLater()
                self.resume_callbacks()
                foreground = not hasattr(self, "lifecycle") or self.lifecycle.state not in (LifecycleState.HIDDEN, LifecycleState.QUITTING)
                if was_live and foreground and self.thumbnail_panel.isVisible() and self.canvas.whiteboard_mode:
                    self._thumbnail_live_timer.start()
            if events is not None and operation is not None:
                after = {page.get("page_id") for page in self.canvas.pages}
                if removed:
                    deleted = before - after
                    valid = deleted == {page_id}
                    events.emit_result(operation, "page.deleted", "success" if valid else "failed", {
                        "page_id": page_id, "removed": len(deleted), "pages": len(self.canvas.pages)})
                elif not accepted:
                    retained = (before == after and self.canvas._page_id == page_id and
                                before_content == [serialize_page(page) for page in self.canvas.document_pages()])
                    events.emit_result(operation, "page.deleted", "cancelled", {
                        "page_id": page_id, "retained": retained, "pages": len(self.canvas.pages)})

    def switch_whiteboard_page(self, offset):
        if not self.canvas or not self.canvas.whiteboard_mode:
            return
        if offset < 0 and self.canvas.current_page == 0:
            notify_user(self, tr("page_list"), tr("first_page"), level="information")
            return
        if offset > 0 and self.canvas.current_page >= len(self.canvas.pages) - 1:
            notify_user(self, tr("page_list"), tr("last_page"), level="information")
            return
        previous = self.canvas.current_page
        with teaching_document_operation(self, "page.changed") as (events, operation):
            with events.suppress() if events is not None else contextlib.nullcontext():
                self.canvas.switch_page(offset)
                self.update_whiteboard_ui()
                self.select_panel.hide()
            if events is not None and self.canvas.current_page != previous:
                events.emit_result(operation, "page.changed", "success",
                    {"previous_page": previous + 1, "page": self.canvas.current_page + 1,
                     "pages": len(self.canvas.pages), "page_id": self.canvas._page_id})

    def toggle_board_style(self):
        with teaching_document_operation(self, "board.style_changed") as (events, operation):
            previous = self.canvas.board_style
            self.canvas.toggle_board_style()
            self.project_dirty = True
            self.update_whiteboard_ui()
            if events is not None and previous != self.canvas.board_style:
                events.emit_result(operation, "board.style_changed", "success", {
                    "style": self.canvas.board_style, "whiteboard_mode": self.canvas.whiteboard_mode})

    @interface_action('settings.theme_changed')
    def toggle_theme(self):
        self.theme_name = "light" if self.theme_name == "dark" else "dark"
        self.theme = self.theme_for(self.theme_name, self.color_scheme, self.custom_color_schemes)
        self.apply_theme(relayout=False)
        self.refresh_ui()
        self.sync_settings_panel()
        self.save_settings()
        track_event("theme_changed", theme=self.theme_name)

    @interface_action('settings.color_scheme_changed')
    def set_color_scheme(self, color_scheme, *, persist=True):
        if (not isinstance(color_scheme, str) or
                color_scheme not in self.COLOR_SCHEMES and color_scheme not in self.custom_color_schemes):
            return
        if color_scheme == self.color_scheme:
            return
        self.color_scheme = color_scheme
        self.theme = self.theme_for(self.theme_name, color_scheme, self.custom_color_schemes)
        self.apply_theme(relayout=False)
        self.refresh_ui()
        self.sync_settings_panel()
        if persist:
            self.save_settings()


    def set_infinite_whiteboard(self, enabled):
        self.canvas.finish_active_ink()
        self.canvas._cancel_teaching_roam()
        self.canvas._board_gesture.clear()
        self.canvas._pan_point = None
        self.infinite_whiteboard = bool(enabled)
        self.sync_canvas_input_mode()
        self.update_whiteboard_ui()
        self.sync_settings_panel()
        self.canvas.update()
        self.save_settings()

    def save_custom_color_scheme(self, name, colors, scheme_id=None):
        scheme_id = scheme_id or "custom_" + uuid.uuid4().hex
        preset = normalize_custom_schemes({scheme_id: {"name": name, "colors": colors}})
        if not preset:
            return None
        self.custom_color_schemes.update(preset)
        self.color_scheme = scheme_id
        self.theme = self.theme_for(self.theme_name, scheme_id, self.custom_color_schemes)
        self.apply_theme(relayout=False)
        self.refresh_ui()
        self.sync_settings_panel()
        self.save_settings()
        return scheme_id

    def edit_custom_color_scheme(self, *, new=False):
        scheme_id = None if new else self.color_scheme
        if not new and scheme_id not in self.custom_color_schemes:
            return
        preset = self.custom_color_schemes.get(scheme_id)
        colors = preset["colors"] if preset else {
            mode: palette_from_theme(self.theme_for(mode, self.color_scheme, self.custom_color_schemes))
            for mode in ("light", "dark")}
        dialog = CustomColorsDialog(preset["name"] if preset else tr("custom_scheme_default"),
                                    colors, tr, self.settings_panel or self)
        dialog.findChild(QScrollArea).widget().setObjectName("CustomColorFields")
        dialog.setPalette(theme_palette(self.theme))
        dialog.setStyleSheet(
            f"QDialog {{background-color: {self.theme['panel']}; color: {self.theme['text']};}}"
            f"QLabel {{color: {self.theme['text']};}}"
            f"QWidget#CustomColorFields {{background-color: {self.theme['panel']};}}"
            + controls_stylesheet(self.theme))
        apply_combo_theme(dialog.mode_combo, self.theme)
        heartbeat_active = self.timer.isActive()
        self.timer.stop()
        try:
            with teaching_native_dialog(self):
                if dialog.exec() == QDialog.DialogCode.Accepted:
                    data = dialog.preset()
                    self.save_custom_color_scheme(data["name"], data["colors"], scheme_id)
        finally:
            dialog.deleteLater()
            if heartbeat_active:
                self.timer.start(self.HEARTBEAT_MS)

    def delete_custom_color_scheme(self, scheme_id):
        if scheme_id not in self.custom_color_schemes:
            return
        del self.custom_color_schemes[scheme_id]
        if self.color_scheme == scheme_id:
            self.set_color_scheme("classic", persist=False)
        self.sync_settings_panel()
        self.save_settings()

    def on_global_key_press(self, key):
        if not self.runtime_context.global_keyboard:
            return
        if self._teaching_suspended:
            if key == keyboard.Key.f12 and self.teaching_coordinator is not None:
                self.background_requested.emit()
            return
        if key == keyboard.Key.f12:
            self.background_requested.emit()
            return False

    def close_to_background(self):
        """关闭软件按钮和 F12：收起主界面，程序留在托盘里。真正退出走托盘菜单。"""
        if self.runtime_context.paths.practice:
            self.exit_requested.emit()
            return
        if self.teaching_coordinator is not None and self.teaching_coordinator.hide_to_background():
            return
        if hasattr(self, 'lifecycle'):
            self.lifecycle.hide_to_background()

    def setup_draw_sub(self):
        self.pen_palette = QWidget()
        grid = QGridLayout(self.pen_palette); grid.setSpacing(4)
        grid.setContentsMargins(0, 0, 0, 0)
        colors = ["#ff4757", "#1e90ff", "#2ed573", "#ffa502", "#ffffff", "#a29bfe", "#00cec9", "#000000", "#ff7f50"]
        for i, hex_c in enumerate(colors):
            btn = QPushButton(); btn.setFixedSize(TOUCH_SWATCH, TOUCH_SWATCH); btn.setProperty("color_val", hex_c)
            btn.setStyleSheet(f"background-color: {hex_c}; border: 1px solid #777;")
            btn.clicked.connect(self.on_color_clicked); grid.addWidget(btn, i // 5, i % 5); self.color_buttons.append(btn)
        rainbow = QPushButton("🌈"); rainbow.setFixedSize(TOUCH_SWATCH, TOUCH_SWATCH); rainbow.setStyleSheet("background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 red, stop:1 blue); border: 1px solid #777;")
        rainbow.clicked.connect(self.open_custom_color); grid.addWidget(rainbow, 1, 4); self.color_buttons.append(rainbow)
        self.draw_sub_layout.addWidget(self.pen_palette)
        self.color_preview = QWidget(); self.color_preview.setFixedHeight(6); self.draw_sub_layout.addWidget(self.color_preview)

        self.label_w = QLabel(trf("width_value", value=4))
        self.label_w.setStyleSheet("font-weight: bold;")
        self.draw_sub_layout.addWidget(self.label_w)
        self.pen_width_row = QWidget()
        width_layout = QHBoxLayout(self.pen_width_row)
        width_layout.setSpacing(4)
        width_layout.setContentsMargins(0, 0, 0, 0)
        self.pen_slider = QSlider(Qt.Orientation.Horizontal)
        self.pen_slider.setRange(1, 40)
        self.pen_slider.setValue(4)
        self.pen_slider.setMinimumWidth(80)
        self.pen_slider.valueChanged.connect(self.on_pen_slider_changed)
        width_layout.addWidget(self.pen_slider, 1, Qt.AlignmentFlag.AlignVCenter)

        arrows = QVBoxLayout()
        arrows.setSpacing(2)
        increase = QPushButton("▲")
        increase.setObjectName("ArrowBtn")
        increase.clicked.connect(lambda: self.pen_slider.setValue(self.pen_slider.value() + 1))
        decrease = QPushButton("▼")
        decrease.setObjectName("ArrowBtn")
        decrease.clicked.connect(lambda: self.pen_slider.setValue(self.pen_slider.value() - 1))
        arrows.addWidget(increase)
        arrows.addWidget(decrease)
        width_layout.addLayout(arrows)
        self.draw_sub_layout.addWidget(self.pen_width_row)

        # 书法笔专属：笔尖角度。其余笔形下整行隐藏，不占面板高度。
        self.nib_label = QLabel(trf("nib_angle_value", value=45))
        self.draw_sub_layout.addWidget(self.nib_label)
        self.nib_row = QWidget()
        nib_layout = QHBoxLayout(self.nib_row); nib_layout.setContentsMargins(0, 0, 0, 0); nib_layout.setSpacing(2)
        nib_d = QPushButton("▼"); nib_d.setObjectName("ArrowBtn"); nib_d.clicked.connect(lambda: self.nib_slider.setValue(self.nib_slider.value() - 5))
        self.nib_slider = QSlider(Qt.Orientation.Horizontal); self.nib_slider.setRange(0, 180); self.nib_slider.setValue(45); self.nib_slider.setFixedWidth(80)
        self.nib_slider.valueChanged.connect(self.on_nib_angle_changed)
        nib_u = QPushButton("▲"); nib_u.setObjectName("ArrowBtn"); nib_u.clicked.connect(lambda: self.nib_slider.setValue(self.nib_slider.value() + 5))
        nib_layout.addWidget(nib_d); nib_layout.addWidget(self.nib_slider); nib_layout.addWidget(nib_u)
        self.draw_sub_layout.addWidget(self.nib_row)
        self.nib_label.setVisible(False)
        self.nib_row.setVisible(False)

        self.style_option_controls = {}
        for specs in PEN_STYLE_OPTIONS.values():
            for name, low, high, default in specs:
                if name in self.style_option_controls:
                    continue
                row = QWidget()
                layout = QVBoxLayout(row); layout.setContentsMargins(0, 0, 0, 0); layout.setSpacing(2)
                label = QLabel()
                slider = QSlider(Qt.Orientation.Horizontal)
                slider.setRange(low, high); slider.setValue(default)
                slider.valueChanged.connect(lambda value, key=name: self.on_pen_option_changed(key, value))
                layout.addWidget(label); layout.addWidget(slider)
                self.draw_sub_layout.addWidget(row)
                self.style_option_controls[name] = (row, label, slider)
                row.hide()
        self.reset_pen_options_btn = QPushButton(tr("pen_options_reset"))
        self.reset_pen_options_btn.clicked.connect(self.reset_pen_options)
        self.draw_sub_layout.addWidget(self.reset_pen_options_btn)
        self.reset_pen_options_btn.hide()

        # 智能识别功能保留，但开关移至设置页面，此处不再显示

    # 笔形 → (文案 key, 图标名)。顺序就是批注菜单里的排列顺序。
    PEN_STYLE_META = {
        "pen": ("pen", "pen"), "fountain": ("pen_fountain", "fountain"), "brush": ("pen_brush", "brush"),
        "calligraphy": ("pen_calligraphy", "calligraphy"), "pencil": ("pen_pencil", "pencil"),
        "crayon": ("pen_crayon", "crayon"), "chalk": ("pen_chalk", "chalk"), "neon": ("pen_neon", "neon"),
        "dashed": ("pen_dashed", "dashed"), "rainbow": ("pen_rainbow", "rainbow"), "arrow": ("pen_arrow", "arrow"),
    }
    ANNOTATE_ICON = 18

    def setup_annotate_sub(self):
        """批注入口：十一种笔形 + 荧光笔 + 激光笔，一屏排开，不藏进设置里。"""
        self.annotate_sub_layout.addWidget(QLabel(tr("choose_annotate_tool")))
        grid = QGridLayout(); grid.setSpacing(3)
        self.pen_style_buttons = {}
        entries = [(style, key) for style, (key, _icon) in self.PEN_STYLE_META.items()]
        entries += [("__marker__", "marker"), ("__laser__", "laser")]
        for index, (style, key) in enumerate(entries):
            btn = QPushButton(tr(key))
            btn.setIconSize(QSize(self.ANNOTATE_ICON, self.ANNOTATE_ICON))
            btn.setToolTip(tr(key))
            btn.setStyleSheet("text-align: left;")
            if style == "__marker__":
                btn.clicked.connect(self.choose_marker_tool)
                self.btn_ann_marker = btn
            elif style == "__laser__":
                btn.clicked.connect(self.choose_laser_tool)
                self.btn_ann_laser = btn
            else:
                btn.clicked.connect(lambda _checked=False, s=style: self.choose_pen_style(s))
                self.pen_style_buttons[style] = btn
            grid.addWidget(btn, index // 3, index % 3)
        self.btn_ann_pen = self.pen_style_buttons["pen"]
        self.annotate_sub_layout.addLayout(grid)
        hint = QLabel(tr("annotate_hint"))
        hint.setWordWrap(True)
        self.annotate_sub_layout.addWidget(hint)

    def _scheme_icon(self, icon_name, size, *, active=False, disabled=False,
                     badge_color=None, rainbow=False):
        """Supply explicit Qt modes/states; QSS color cannot recolor a QIcon."""
        from ui_icons import make_ui_pixmap
        t = self.theme
        icon = QIcon()
        pixmaps = {}
        for mode in (QIcon.Mode.Normal, QIcon.Mode.Active, QIcon.Mode.Selected, QIcon.Mode.Disabled):
            for state in (QIcon.State.Off, QIcon.State.On):
                if disabled or mode == QIcon.Mode.Disabled:
                    foreground = t["disabled"]
                elif active or mode == QIcon.Mode.Selected or state == QIcon.State.On:
                    foreground = t["on_selected"]
                else:
                    foreground = t["text"]
                if foreground not in pixmaps:
                    if badge_color is None:
                        pixmaps[foreground] = make_ui_pixmap(icon_name, foreground, size, 2.0)
                    else:
                        pixmaps[foreground] = self._badged_pixmap(
                            icon_name, badge_color, size, rainbow, foreground=foreground)
                icon.addPixmap(pixmaps[foreground], mode, state)
        return icon

    def _refresh_scheme_button_icon(self, button):
        spec = getattr(button, "_color_scheme_icon_spec", None)
        if self.color_scheme != "classic" and spec is not None:
            name, size, badge_color, rainbow = spec
            self._sync_scheme_button_icon(button, name, size, badge_color, rainbow)

    def _sync_scheme_button_icon(self, button, icon_name, size, badge_color=None, rainbow=False):
        if not icon_name:
            return
        active = button.objectName() in ("ActiveTool", "IconBtnActive") or button.isDown() or button.isChecked()
        disabled = not button.isEnabled()
        t = self.theme
        badge = QColor(badge_color) if badge_color is not None else None
        key = (icon_name, size, active, disabled, badge.rgb() if badge is not None else None,
               rainbow, t["text"], t["on_selected"], t["disabled"], t["frame"])
        button._color_scheme_icon_spec = (icon_name, size, badge, rainbow)
        if not getattr(button, "_color_scheme_icon_connected", False):
            button.pressed.connect(lambda: self._refresh_scheme_button_icon(button))
            button.released.connect(lambda: self._refresh_scheme_button_icon(button))
            button._color_scheme_icon_connected = True
        if key != getattr(button, "_color_scheme_icon_key", None):
            button.setIcon(self._scheme_icon(icon_name, size, active=active, disabled=disabled,
                                            badge_color=badge, rainbow=rainbow))
            button._color_scheme_icon_key = key

    def _badged_icon(self, icon_name, color, size, rainbow=False):
        return QIcon(self._badged_pixmap(icon_name, color, size, rainbow))

    def _badged_pixmap(self, icon_name, color, size, rainbow=False, *, foreground=None):
        """图标右下角加一颗当前颜色的小圆点（外圈用面板底色描边，任何主题下都分得清）。

        画在图标里而不是另加控件：主栏按钮的尺寸写死在样式表里，多一个控件就得改宽高。
        """
        from ui_icons import make_ui_pixmap
        pixmap = make_ui_pixmap(icon_name, foreground or self.theme["text"], size, 2.0)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        radius = size * 0.2
        center = QPointF(size - radius - 0.6, size - radius - 0.6)
        painter.setPen(QPen(QColor(self.theme["frame"]), max(1.2, size * 0.08)))
        if rainbow:
            gradient = QConicalGradient(center, 0)
            for stop, hue in ((0.0, 0), (0.17, 60), (0.33, 120), (0.5, 180), (0.67, 240), (0.83, 300), (1.0, 359)):
                gradient.setColorAt(stop, QColor.fromHsv(hue, 230, 255))
            painter.setBrush(QBrush(gradient))
        else:
            solid = QColor(color)
            solid.setAlpha(255)        # 荧光笔的透明色在小圆点上看不清，圆点只表示色相
            painter.setBrush(solid)
        painter.drawEllipse(center, radius, radius)
        painter.end()
        return pixmap

    def refresh_annotate_badge(self, force=False):
        """主栏「批注」按钮与批注菜单里的颜色点。按内容缓存，心跳频繁调用也不重绘。"""
        cv = self.canvas
        if not cv:
            return
        state = cv.draw_state if cv.draw_state in ("PEN", "MARKER", "LASER") else self.last_annotate_tool
        if state == "MARKER":
            name, color, rainbow = "highlighter", cv.marker_color, False
        elif state == "LASER":
            name, color, rainbow = "laser", cv.laser_color, False
        else:
            name = self.PEN_STYLE_META.get(cv.pen_style, ("pen", "pen"))[1]
            color, rainbow = cv.pen_color, cv.pen_style == "rainbow"
        ppt = getattr(self, "ppt", None)
        if ppt is not None:
            for toolbar in ppt.ui.toolbars:
                button = toolbar.buttons["pen"]
                button.setProperty("icon_name", name)
                if self.color_scheme == "classic":
                    badge_key = (name, QColor(color).rgb(), rainbow, self.theme["text"], self.theme["frame"])
                    if force or getattr(button, "_ppt_annotate_badge_key", None) != badge_key:
                        button.setIcon(self._badged_icon(name, color, button.iconSize().width(), rainbow))
                        button._ppt_annotate_badge_key = badge_key
                else:
                    if force:
                        button._color_scheme_icon_key = None
                    self._sync_scheme_button_icon(button, name, button.iconSize().width(), color, rainbow)
        if self.color_scheme != "classic":
            btn = (getattr(self, "icon_buttons", None) or {}).get("pen")
            if btn is not None:
                btn.setProperty("icon_name", name)
                self._sync_scheme_button_icon(btn, name, ICON_GLYPH, color, rainbow)
            size = self.ANNOTATE_ICON
            for style, style_btn in (getattr(self, "pen_style_buttons", None) or {}).items():
                self._sync_scheme_button_icon(style_btn, self.PEN_STYLE_META[style][1], size,
                                              QColor(cv.pen_profile(style)["color"]), style == "rainbow")
            for attr, glyph, user_color in (("btn_ann_marker", "highlighter", cv.marker_color),
                                            ("btn_ann_laser", "laser", cv.laser_color)):
                button = getattr(self, attr, None)
                if button is not None:
                    self._sync_scheme_button_icon(button, glyph, size, user_color)
            return
        theme_key = (self.theme["text"], self.theme["frame"])
        key = (name, QColor(color).rgb(), rainbow, theme_key)
        btn = (getattr(self, "icon_buttons", None) or {}).get("pen")
        if btn is not None and (force or getattr(self, "_annotate_badge_key", None) != key):
            btn.setProperty("icon_name", name)
            btn.setIcon(self._badged_icon(name, color, ICON_GLYPH, rainbow))
            self._annotate_badge_key = key
        buttons = getattr(self, "pen_style_buttons", None)
        grid_key = (tuple(cv.pen_profile(style)["color"] for style in PEN_STYLES), cv.marker_color.rgb(), cv.laser_color.rgb(), theme_key)
        if buttons and (force or getattr(self, "_annotate_grid_key", None) != grid_key):
            size = self.ANNOTATE_ICON
            for style, style_btn in buttons.items():
                style_btn.setIcon(self._badged_icon(self.PEN_STYLE_META[style][1], QColor(cv.pen_profile(style)["color"]), size,
                                                    style == "rainbow"))
            self.btn_ann_marker.setIcon(self._badged_icon("highlighter", cv.marker_color, size))
            self.btn_ann_laser.setIcon(self._badged_icon("laser", cv.laser_color, size))
            self._annotate_grid_key = grid_key

    def setup_laser_sub(self):
        self.laser_sub_layout.addWidget(QLabel(tr("laser_color")))
        grid = QGridLayout(); grid.setSpacing(4)
        colors = ["#ff0000", "#00ff66", "#00e5ff", "#ffea00", "#ff6bff", "#ffffff"]
        self.laser_color_buttons = []
        for i, hex_c in enumerate(colors):
            btn = QPushButton(); btn.setFixedSize(TOUCH_SWATCH, TOUCH_SWATCH); btn.setProperty("color_val", hex_c)
            btn.setStyleSheet(f"background-color: {hex_c}; border: 1px solid #777;")
            btn.clicked.connect(self.on_laser_color_clicked)
            grid.addWidget(btn, i // 3, i % 3)
            self.laser_color_buttons.append(btn)
        rainbow = QPushButton("🌈"); rainbow.setFixedSize(TOUCH_SWATCH, TOUCH_SWATCH)
        rainbow.setStyleSheet("background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 red, stop:1 cyan); border: 1px solid #777;")
        rainbow.clicked.connect(self.open_laser_color)
        grid.addWidget(rainbow, 2, 0)
        self.laser_color_buttons.append(rainbow)
        self.laser_sub_layout.addLayout(grid)
        self.laser_width_label = QLabel(trf("laser_dot", value=14))
        self.laser_sub_layout.addWidget(self.laser_width_label)
        row = QHBoxLayout(); row.setSpacing(2)
        btn_d = QPushButton("▼"); btn_d.setObjectName("ArrowBtn"); btn_d.clicked.connect(lambda: self.laser_width_slider.setValue(self.laser_width_slider.value() - 1))
        self.laser_width_slider = QSlider(Qt.Orientation.Horizontal); self.laser_width_slider.setRange(6, 40); self.laser_width_slider.setValue(14); self.laser_width_slider.setFixedWidth(80)
        self.laser_width_slider.valueChanged.connect(self.on_laser_width_changed)
        btn_u = QPushButton("▲"); btn_u.setObjectName("ArrowBtn"); btn_u.clicked.connect(lambda: self.laser_width_slider.setValue(self.laser_width_slider.value() + 1))
        row.addWidget(btn_d); row.addWidget(self.laser_width_slider); row.addWidget(btn_u)
        self.laser_sub_layout.addLayout(row)
        hint = QLabel(tr("laser_hint"))
        hint.setWordWrap(True)
        self.laser_sub_layout.addWidget(hint)

    def setup_tools_sub(self):
        self.tools_sub_layout.addWidget(QLabel(tr("tools")))
        items = [
            (tr("camera_entry"), self.open_document_camera),
            (tr("geometry_title"), self.open_geometry_lab),
            (tr("calculator"), self.open_calculator),
            (tr("roster"), self.open_roster_panel),
            (tr("aids"), self.open_aid_menu),
            (tr("ppt_choose_target"), self.open_ppt_presentations),
            (tr("timer"), self.handle_timer_click),
            (tr("magnifier"), self.handle_magnifier_click),
            (tr("spotlight"), self.handle_spotlight_click),
            (tr("background_add"), self.open_background_picker),
        ]
        self.tool_menu_buttons = {}
        for label, handler in items:
            btn = QPushButton(label)
            self.tool_menu_buttons[handler.__name__] = btn
            btn.clicked.connect(handler)
            self.tools_sub_layout.addWidget(btn)
        self.btn_teaching = QPushButton(tr("teaching_entry"))
        self.btn_teaching.setEnabled(not self.runtime_context.paths.practice)
        self.btn_teaching.clicked.connect(self.open_teaching_center)
        self.tools_sub_layout.addWidget(self.btn_teaching)

    def _ensure_teaching_coordinator(self):
        if self.runtime_context.paths.practice:
            return None
        if self.teaching_coordinator is None:
            from teaching.application import TeachingCoordinator
            try:
                self.teaching_coordinator = TeachingCoordinator(sys.modules[__name__], self)
            except (ValueError, OSError, KeyError):
                LOGGER.warning("Offline teaching resources are unavailable")
                return None
        return self.teaching_coordinator

    def _ensure_image_annotation(self):
        if self.image_annotation is None:
            from image_annotation import ImageAnnotation
            self.image_annotation = ImageAnnotation(self)
        return self.image_annotation

    def open_document_camera(self):
        if (self.canvas is None or self.runtime_context.paths.practice or self.runtime_context.embedded
                or self._teaching_suspended or not self.runtime_context.ui_active):
            return False
        if not self.classisland.authorize('annotation'):
            return False
        self.show_only_sub(None)
        from media_workspace import DocumentCameraControls
        if self.media_window is None or sip.isdeleted(self.media_window):
            self.media_window = DocumentCameraControls(self)
            self.lifecycle.register_tool_window(self.media_window)
        self.media_window.show()
        self.raise_floating(self.media_window)
        self.media_window.refresh_devices()
        return True

    def open_geometry_lab(self):
        from geometry_lab import GeometryLab
        self.show_only_sub(None)
        if self.geometry_lab is None:
            self.geometry_window, layout = self._make_tool_window(tr("geometry_title"))
            self.geometry_window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
            self.geometry_lab = GeometryLab(self.geometry_window, validate_path=runtime_file_path)
            layout.addWidget(self.geometry_lab)
            area = self.screen_geometry(self) or QApplication.primaryScreen().availableGeometry()
            self.geometry_window.resize(min(1120, area.width()), min(760, area.height()))
            self.geometry_window.move(area.center()-self.geometry_window.rect().center())
        self.geometry_window.show()
        self.raise_floating(self.geometry_window)
        return True

    def open_dual_board(self):
        return self.set_dual_board_enabled(True)

    def set_dual_board_enabled(self, enabled):
        if not enabled:
            if self.dual_board_window is not None:
                self.dual_board_window.hide()
            return True
        if self.canvas is None or self.ppt is not None and self.ppt.active:
            return False
        if not self.classisland.authorize("annotation"):
            return False
        self.show_only_sub(None)
        self.canvas.finish_active_ink()
        if not self.canvas.whiteboard_mode:
            self.toggle_whiteboard()
        if not self.canvas.whiteboard_mode:
            return False
        practice = getattr(self, "_dual_practice", None)
        with practice.opening() if practice is not None else contextlib.nullcontext():
            if self.dual_board_window is None:
                from dual_whiteboard import DualBoardWindow
                root = self.runtime_context.paths.data_dir if self.runtime_context.paths.practice else DATA_DIR
                path = practice.path if practice is not None else os.path.join(root, "dual-whiteboard.json")
                self.dual_board_window = DualBoardWindow(path, owner=self, validate_path=runtime_file_path)
                self.lifecycle.register_tool_window(self.dual_board_window)
                if practice is not None:
                    practice.attach(self.dual_board_window)
            screen = self.target_screen()
            if screen is not None:
                # The board fills the display, including the taskbar's reserved area.
                self.dual_board_window.setGeometry(screen.geometry())
            self.dual_board_window.show()
            self.raise_floating(self.dual_board_window)
        return True

    def open_teaching_center(self):
        if self.runtime_context.paths.practice:
            host = getattr(self, "teaching_host", None)
            if host is not None:
                return host.request_center()
        self.show_only_sub(None)
        coordinator = self._ensure_teaching_coordinator()
        if coordinator is not None:
            return coordinator.open_center()
        notify_user(self, tr("teaching_entry"), tr("teaching_unavailable"), level="information")
        return False

    def maybe_show_teaching_welcome(self):
        coordinator = self._ensure_teaching_coordinator()
        return coordinator.request_startup_welcome() if coordinator is not None else False

    def maybe_show_teaching_context_hint(self, context_id):
        if self.runtime_context.paths.practice:
            return False
        if QApplication.platformName() == "offscreen" and self.teaching_coordinator is None:
            return False
        coordinator = self._ensure_teaching_coordinator()
        return coordinator.request_context_hint(context_id) if coordinator is not None else False

    def setup_file_sub(self):
        """Build one flat file panel; project/import/export remain distinct groups."""
        self.file_sub_layout.addWidget(QLabel(tr("project_group")))
        project_grid = QGridLayout(); project_grid.setSpacing(3)
        self.btn_open_project = QPushButton(tr("open_project"))
        self.btn_open_project.clicked.connect(self.open_project_from_file_panel)
        self.btn_save_project = QPushButton(tr("save_project"))
        self.btn_save_project.clicked.connect(self.save_project_from_file_panel)
        self.btn_save_project_as = QPushButton(tr("save_project_as"))
        self.btn_save_project_as.clicked.connect(self.save_project_as_from_file_panel)
        project_grid.addWidget(self.btn_open_project, 0, 0)
        project_grid.addWidget(self.btn_save_project, 0, 1)
        project_grid.addWidget(self.btn_save_project_as, 1, 0, 1, 2)
        self.btn_recovery = QPushButton(tr("restore_autosave"))
        self.btn_recovery.clicked.connect(self.open_recovery_from_file_panel)
        project_grid.addWidget(self.btn_recovery, 2, 0, 1, 2)
        self.file_sub_layout.addLayout(project_grid)

        self.file_sub_layout.addWidget(QLabel(tr("import_group")))
        self.btn_import_media = QPushButton(tr("import_media"))
        self.btn_import_media.clicked.connect(self.import_media_from_file_panel)
        self.file_sub_layout.addWidget(self.btn_import_media)

        self.file_sub_layout.addWidget(QLabel(tr("export_group")))
        export_grid = QGridLayout(); export_grid.setSpacing(3)
        self.btn_export_png = QPushButton(tr("export_png"))
        self.btn_export_pdf = QPushButton(tr("export_pdf"))
        self.btn_export_svg = QPushButton(tr("export_svg"))
        self.btn_export_eps = QPushButton(tr("export_eps"))
        for button, fmt in (
            (self.btn_export_png, "PNG"), (self.btn_export_pdf, "PDF"),
            (self.btn_export_svg, "SVG"), (self.btn_export_eps, "EPS"),
        ):
            button.clicked.connect(lambda _=False, value=fmt: self.do_export(value))
        export_grid.addWidget(self.btn_export_png, 0, 0)
        export_grid.addWidget(self.btn_export_pdf, 0, 1)
        export_grid.addWidget(self.btn_export_svg, 1, 0)
        export_grid.addWidget(self.btn_export_eps, 1, 1)
        self.file_sub_layout.addLayout(export_grid)
        self.export_hint = QLabel(tr("export_hint"))
        self.file_sub_layout.addWidget(self.export_hint)

    def setup_aid_sub(self):
        self.aid_sub_layout.addWidget(QLabel(tr("aids")))
        grid = QGridLayout(); grid.setSpacing(3)
        aids = [
            (tr("aid_ruler"), "ruler"),
            (tr("aid_set_square_45"), "set_square_45"),
            (tr("aid_set_square_30"), "set_square_30"),
            (tr("aid_protractor"), "protractor"),
        ]
        self.aid_buttons = {}
        for i, (label, kind) in enumerate(aids):
            btn = QPushButton(label)
            self.aid_buttons[kind] = btn
            btn.clicked.connect(lambda _=False, k=kind: self.spawn_aid(k))
            grid.addWidget(btn, i // 2, i % 2)
        self.aid_sub_layout.addLayout(grid)
        self.aid_calibration_label = QLabel(tr("ruler_scale_dpi"))
        self.aid_sub_layout.addWidget(self.aid_calibration_label)
        calibrate_btn = self.btn_aid_calibrate = QPushButton(tr("calibrate_screen"))
        calibrate_btn.clicked.connect(lambda _checked=False: self.calibrate_ruler())
        self.aid_sub_layout.addWidget(calibrate_btn)
        reset_calibration_btn = self.btn_aid_reset = QPushButton(tr("reset_to_dpi"))
        reset_calibration_btn.clicked.connect(lambda _checked=False: self.reset_ruler_calibration())
        self.aid_sub_layout.addWidget(reset_calibration_btn)
        clear_btn = self.btn_aid_clear = QPushButton(tr("aid_clear_all"))
        clear_btn.clicked.connect(self.clear_aids)
        self.aid_sub_layout.addWidget(clear_btn)
        hint = QLabel(tr("aid_hint"))
        hint.setWordWrap(True)
        self.aid_sub_layout.addWidget(hint)

    def on_smart_toggle(self):
        """智能识别开关已移至设置页面，此处不再使用"""
        pass

    def toggle_smart_shapes(self):
        """设置页智能识别按钮的入口：取反当前真实状态。"""
        if not self.canvas:
            return
        self.set_smart_shapes(not self.canvas.smart_shapes_enabled)

    def set_smart_shapes(self, enabled):
        enabled = bool(enabled)
        if not self.canvas:
            return
        operation = (self.canvas._begin_teaching_operation("shape.recognition_changed")
                     if enabled != self.canvas.smart_shapes_enabled else None)
        try:
            self.canvas.smart_shapes_enabled = enabled
            self.canvas.dash_chain = None
            self.sync_settings_panel()
            self.save_settings()
            track_event("smart_shapes_toggled", enabled=enabled)
            if operation is not None:
                marker = getattr(self, "_last_settings_write", None)
                saved = (marker is not None and marker[0] == CONFIG_FILE and os.path.isfile(CONFIG_FILE)
                         and marker[1].get("smart_shapes") == enabled)
                self.canvas._emit_teaching_result(operation, "shape.recognition_changed", {"enabled": enabled},
                                                 outcome="success" if saved else "failed")
        finally:
            self.canvas._discard_teaching_operation(operation)

    # --- 计时器 ---
    def setup_timer_sub(self):
        mode_row = QHBoxLayout(); mode_row.setSpacing(2)
        self.btn_timer_up = QPushButton(tr("timer_up"))
        self.btn_timer_up.clicked.connect(lambda: self.set_timer_mode("UP"))
        self.btn_timer_down = QPushButton(tr("timer_down"))
        self.btn_timer_down.clicked.connect(lambda: self.set_timer_mode("DOWN"))
        mode_row.addWidget(self.btn_timer_up); mode_row.addWidget(self.btn_timer_down)
        self.timer_sub_layout.addLayout(mode_row)

        # xx:yy 数字块，每个数字都有上下箭头微调（长按连发）
        grid = QGridLayout(); grid.setSpacing(2)
        def arrow(text, secs):
            btn = QPushButton(text); btn.setObjectName("ArrowBtn")
            btn.setAutoRepeat(True); btn.setAutoRepeatDelay(320); btn.setAutoRepeatInterval(70)
            btn.clicked.connect(lambda: self.adjust_timer(secs))
            return btn

        # 第一行：4个上箭头（十位分钟、个位分钟、十位秒钟、个位秒钟）
        grid.addWidget(arrow("▲", 600), 0, 0, Qt.AlignmentFlag.AlignCenter)   # 十位分钟 +10分钟
        grid.addWidget(arrow("▲", 60), 0, 1, Qt.AlignmentFlag.AlignCenter)    # 个位分钟 +1分钟
        grid.addWidget(arrow("▲", 10), 0, 3, Qt.AlignmentFlag.AlignCenter)    # 十位秒钟 +10秒
        grid.addWidget(arrow("▲", 1), 0, 4, Qt.AlignmentFlag.AlignCenter)     # 个位秒钟 +1秒

        # 第二行：时间显示
        self.timer_display = QLabel("05:00")
        self.timer_display.setObjectName("TimerDisplay")
        self.timer_display.setAlignment(Qt.AlignmentFlag.AlignCenter)
        grid.addWidget(self.timer_display, 1, 0, 1, 5)

        # 第三行：4个下箭头
        grid.addWidget(arrow("▼", -600), 2, 0, Qt.AlignmentFlag.AlignCenter)  # 十位分钟 -10分钟
        grid.addWidget(arrow("▼", -60), 2, 1, Qt.AlignmentFlag.AlignCenter)   # 个位分钟 -1分钟
        grid.addWidget(arrow("▼", -10), 2, 3, Qt.AlignmentFlag.AlignCenter)   # 十位秒钟 -10秒
        grid.addWidget(arrow("▼", -1), 2, 4, Qt.AlignmentFlag.AlignCenter)    # 个位秒钟 -1秒

        self.timer_sub_layout.addLayout(grid)

        preset_row = QHBoxLayout(); preset_row.setSpacing(2)
        for label, secs in ((trf("timer_preset_min", value=1), 60), (trf("timer_preset_min", value=3), 180),
                            (trf("timer_preset_min", value=5), 300), (trf("timer_preset_min", value=10), 600)):
            btn = QPushButton(label); btn.setObjectName("HistoryBtn")
            btn.clicked.connect(lambda _, s=secs: self.set_timer_preset(s))
            preset_row.addWidget(btn)
        self.timer_sub_layout.addLayout(preset_row)

        control_row = QHBoxLayout(); control_row.setSpacing(2)
        self.btn_timer_start = QPushButton(tr("timer_start"))
        self.btn_timer_start.clicked.connect(self.toggle_timer_running)
        control_row.addWidget(self.btn_timer_start, 1)
        self.btn_timer_reset = QPushButton("↺"); self.btn_timer_reset.setObjectName("SquareBtn")
        self.btn_timer_reset.setToolTip(tr("timer_reset"))
        self.btn_timer_reset.clicked.connect(self.reset_timer)
        control_row.addWidget(self.btn_timer_reset)
        self.timer_sub_layout.addLayout(control_row)
        self.update_timer_ui()

    @staticmethod
    def format_timer(secs):
        total = max(0, int(round(secs)))
        return f"{min(99, total // 60):02d}:{total % 60:02d}"

    @toolbox_action('timer.mode_changed')
    def set_timer_mode(self, mode):
        self.timer_mode = mode
        self.timer_alerting = False
        self.timer_flash.stop()
        if not self.timer_running:
            self.timer_left = float(self.timer_target) if mode == "DOWN" else 0.0
        track_event("timer_mode", mode=mode)
        self.update_timer_ui()

    def adjust_timer(self, secs):
        if self.timer_mode == "UP" and not self.timer_running:
            self.timer_mode = "DOWN"                     # 手调时长即视为要倒计时
        self.timer_left = max(0.0, min(99 * 60 + 59, self.timer_left + secs))
        if self.timer_mode == "DOWN" and not self.timer_running:
            self.timer_target = int(self.timer_left)
        self.timer_alerting = False
        self.timer_flash.stop()
        self.update_timer_ui()

    def set_timer_preset(self, secs):
        self.timer_mode = "DOWN"
        self.timer_target = secs
        self.timer_left = float(secs)
        self.timer_alerting = False
        self.timer_flash.stop()
        track_event("timer_preset", seconds=secs)
        self.update_timer_ui()

    @teaching_timer_toggle
    def toggle_timer_running(self):
        if self.timer_running:
            self.timer_running = False
            self.timer_clock.stop()
        else:
            if self.timer_mode == "DOWN" and self.timer_left <= 0:
                self.timer_left = float(self.timer_target)   # 归零后再按开始 = 重新来
                if self.timer_left <= 0:
                    return
            self.timer_alerting = False
            self.timer_flash.stop()
            self.timer_running = True
            self._timer_last = time.monotonic()
            self.timer_clock.start()
        track_event("timer_toggled", running=self.timer_running, mode=self.timer_mode)
        self.update_timer_ui()

    @toolbox_action('timer.reset')
    def reset_timer(self):
        self.timer_running = False
        self.timer_alerting = False
        self.timer_clock.stop()
        self.timer_flash.stop()
        self.timer_left = float(self.timer_target) if self.timer_mode == "DOWN" else 0.0
        track_event("timer_reset")
        self.update_timer_ui()

    def _timer_tick(self):
        now = time.monotonic()
        delta = max(0.0, now - self._timer_last)
        self._timer_last = now
        if self.timer_mode == "DOWN":
            self.timer_left -= delta
            if self.timer_left <= 0:
                self.timer_left = 0.0
                self._timer_finished()
                return
        else:
            self.timer_left = min(99 * 60 + 59, self.timer_left + delta)
        self.update_timer_ui()

    @teaching_timer_finished
    def _timer_finished(self):
        """倒计时到点：按设置音量响铃并闪烁，不改变系统音量。"""
        self.timer_running = False
        self.timer_alerting = True
        self.timer_clock.stop()
        self.timer_flash.start()
        play_alarm_async(self.timer_alarm_volume)
        track_event("timer_finished", target=self.timer_target)
        self.update_timer_ui()

    def _timer_flash(self):
        self._flash_on = not self._flash_on
        self._apply_timer_alert_style()

    def _apply_timer_alert_style(self):
        alert = self.timer_alerting and self._flash_on
        style = f"color: {self.theme['danger']};" if alert else ""
        self.timer_display.setStyleSheet(style)
        self.mini_timer_label.setStyleSheet(style)

    def update_timer_ui(self):
        # 构建顺序：timer_sub 先于 mini_timer 创建，二者齐备后才允许刷新
        if not hasattr(self, "timer_display") or not hasattr(self, "mini_timer_label"):
            return
        text = self.format_timer(self.timer_left)
        self.timer_display.setText(text)
        self.mini_timer_label.setText(text)
        self.btn_timer_start.setText(tr("timer_pause") if self.timer_running else tr("timer_start"))
        self.btn_timer_up.setObjectName("ActiveTool" if self.timer_mode == "UP" else "")
        self.btn_timer_down.setObjectName("ActiveTool" if self.timer_mode == "DOWN" else "")
        self.btn_timer_up.setStyle(self.btn_timer_up.style())
        self.btn_timer_down.setStyle(self.btn_timer_down.style())
        if not self.timer_alerting:
            self._flash_on = False
            self._apply_timer_alert_style()
        # 迷你计时器：计时中或响铃提醒中、且计时子菜单没开着时，顶端居中显示
        lifecycle = getattr(self, "lifecycle", None)
        foreground = lifecycle is None or lifecycle.state not in (LifecycleState.HIDDEN, LifecycleState.QUITTING)
        want_mini = (foreground and (self.timer_running or self.timer_alerting) and hasattr(self, "mini_timer")
                     and not self.timer_sub.isVisible() and not getattr(self, "_grabbing", False))
        if want_mini and not self.mini_timer.isVisible():
            self.mini_timer.adjustSize()
            screen = self.screen_geometry(self) or QApplication.primaryScreen().availableGeometry()
            self.mini_timer.move(screen.center().x() - self.mini_timer.width() // 2, screen.top() + 8)
            self.mini_timer.show()
            self.raise_floating(self.mini_timer)
        elif not want_mini and hasattr(self, "mini_timer") and self.mini_timer.isVisible():
            self.mini_timer.hide()

    @toolbox_action('timer.panel_opened')
    def handle_timer_click(self):
        self.show_only_sub(None if self.timer_sub.isVisible() else self.timer_sub)
        self.refresh_ui()
        track_event("timer_panel_toggled", visible=self.timer_sub.isVisible())

    def handle_file_click(self):
        self.show_only_sub(None if self.file_sub.isVisible() else self.file_sub)
        self.refresh_ui()

    def do_export(self, fmt):
        if not self.canvas or self._document_transition_active:
            return None
        with teaching_document_operation(self, "export.finished") as (events, operation):
            self.show_only_sub(None)
            self.refresh_ui()
            result = self._export_pages_with_result(fmt, events, operation)
        self.maybe_show_teaching_context_hint("file.export")
        return result

    def setup_marker_sub(self):
        grid = QGridLayout(); grid.setSpacing(4)
        colors = ["#fff200", "#ffa502", "#ff6b81", "#7bed9f", "#70a1ff", "#e84393"]
        self.marker_color_buttons = []
        for i, hex_c in enumerate(colors):
            btn = QPushButton(); btn.setFixedSize(TOUCH_SWATCH, TOUCH_SWATCH); btn.setProperty("color_val", hex_c)
            btn.setStyleSheet(f"background-color: {hex_c}; border: 1px solid #777;")
            btn.clicked.connect(self.on_marker_color_clicked)
            grid.addWidget(btn, i // 3, i % 3)
            self.marker_color_buttons.append(btn)
        marker_rainbow = QPushButton("🌈"); marker_rainbow.setFixedSize(TOUCH_SWATCH, TOUCH_SWATCH)
        marker_rainbow.setStyleSheet("background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 yellow, stop:1 magenta); border: 1px solid #777;")
        marker_rainbow.clicked.connect(self.open_marker_color)
        grid.addWidget(marker_rainbow, 2, 0)
        self.marker_color_buttons.append(marker_rainbow)
        self.marker_sub_layout.addLayout(grid)

        self.marker_alpha_label = QLabel(trf("opacity_value", value=35))
        self.marker_sub_layout.addWidget(self.marker_alpha_label)
        ma_row = QHBoxLayout(); ma_row.setSpacing(2)
        btn_ad = QPushButton("▼"); btn_ad.setObjectName("ArrowBtn"); btn_ad.clicked.connect(lambda: self.marker_alpha_slider.setValue(self.marker_alpha_slider.value() - 1))
        self.marker_alpha_slider = QSlider(Qt.Orientation.Horizontal); self.marker_alpha_slider.setRange(10, 90); self.marker_alpha_slider.setValue(35); self.marker_alpha_slider.setFixedWidth(80)
        self.marker_alpha_slider.valueChanged.connect(self.on_marker_alpha_changed)
        btn_au = QPushButton("▲"); btn_au.setObjectName("ArrowBtn"); btn_au.clicked.connect(lambda: self.marker_alpha_slider.setValue(self.marker_alpha_slider.value() + 1))
        ma_row.addWidget(btn_ad); ma_row.addWidget(self.marker_alpha_slider); ma_row.addWidget(btn_au)
        self.marker_sub_layout.addLayout(ma_row)

        self.marker_width_label = QLabel(trf("width_value", value=24))
        self.marker_sub_layout.addWidget(self.marker_width_label)
        mw_row = QHBoxLayout(); mw_row.setSpacing(2)
        btn_wd = QPushButton("▼"); btn_wd.setObjectName("ArrowBtn"); btn_wd.clicked.connect(lambda: self.marker_width_slider.setValue(self.marker_width_slider.value() - 1))
        self.marker_width_slider = QSlider(Qt.Orientation.Horizontal); self.marker_width_slider.setRange(6, 80); self.marker_width_slider.setValue(24); self.marker_width_slider.setFixedWidth(80)
        self.marker_width_slider.valueChanged.connect(self.on_marker_width_changed)
        btn_wu = QPushButton("▲"); btn_wu.setObjectName("ArrowBtn"); btn_wu.clicked.connect(lambda: self.marker_width_slider.setValue(self.marker_width_slider.value() + 1))
        mw_row.addWidget(btn_wd); mw_row.addWidget(self.marker_width_slider); mw_row.addWidget(btn_wu)
        self.marker_sub_layout.addLayout(mw_row)

    def setup_magnifier_sub(self):
        self.mag_zoom_label = QLabel(trf("zoom_value", value=200))
        self.magnifier_sub_layout.addWidget(self.mag_zoom_label)
        z_row = QHBoxLayout(); z_row.setSpacing(2)
        btn_out = QPushButton("－"); btn_out.setObjectName("ArrowBtn"); btn_out.clicked.connect(lambda: self.canvas.step_magnifier_zoom(-1))
        btn_in = self.btn_mag_zoom_in = QPushButton("＋"); btn_in.setObjectName("ArrowBtn"); btn_in.clicked.connect(lambda: self.canvas.step_magnifier_zoom(1))
        z_row.addWidget(btn_out); z_row.addWidget(QLabel(tr("zoom_step"))); z_row.addWidget(btn_in)
        self.magnifier_sub_layout.addLayout(z_row)

        self.mag_size_label = QLabel(trf("lens_value", value=260))
        self.magnifier_sub_layout.addWidget(self.mag_size_label)
        self.mag_size_slider = QSlider(Qt.Orientation.Horizontal)
        self.mag_size_slider.setRange(120, 600); self.mag_size_slider.setValue(260); self.mag_size_slider.setFixedWidth(110)
        self.mag_size_slider.valueChanged.connect(self.on_magnifier_size_changed)
        self.magnifier_sub_layout.addWidget(self.mag_size_slider)

        refresh_btn = self.btn_mag_refresh = QPushButton(tr("refresh_frame"))
        refresh_btn.clicked.connect(self.refresh_magnifier)
        self.magnifier_sub_layout.addWidget(refresh_btn)
        hint = QLabel(tr("wheel_zoom_hint"))
        hint.setWordWrap(True)
        self.magnifier_sub_layout.addWidget(hint)

    def on_marker_color_clicked(self):
        btn = self.sender()
        self.canvas.marker_color = QColor(btn.property("color_val"))
        self.highlight_marker_color(btn)
        self.canvas.update()
        self.refresh_annotate_badge()
        track_event("marker_color_changed", color=self.canvas.marker_color.name())

    def open_marker_color(self):
        self.timer.stop()
        try:
            d = QColorDialog(self.canvas.marker_color, self)
            d.setWindowTitle(tr("choose_marker_color"))
            d.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
            d.setOption(QColorDialog.ColorDialogOption.ShowAlphaChannel, False)
            if d.exec():
                self.canvas.marker_color = d.selectedColor()
                self.highlight_marker_color(self.marker_color_buttons[-1])
                self.canvas.update()
                self.refresh_annotate_badge()
                track_event("marker_custom_color", color=self.canvas.marker_color.name())
        finally:
            self.timer.start(self.HEARTBEAT_MS)

    def highlight_marker_color(self, active_btn):
        for btn in self.marker_color_buttons:
            base = btn.styleSheet().split("border:")[0]
            btn.setStyleSheet(base + (f"border: 2px solid {self.theme['accent']};" if btn == active_btn else "border: 1px solid #777;"))

    def on_marker_alpha_changed(self, v):
        self.canvas.marker_alpha = max(10, min(255, round(v * 255 / 100)))
        self.marker_alpha_label.setText(trf("opacity_value", value=v))
        self.canvas.update()
        track_event("marker_alpha_changed", percent=v)

    def on_marker_width_changed(self, v):
        self.canvas.marker_width = v
        self.marker_width_label.setText(trf("width_value", value=v))
        self.canvas.update()
        track_event("marker_width_changed", width=v)

    def update_magnifier_ui(self):
        if not hasattr(self, "mag_zoom_label") or not self.canvas:
            return
        self.mag_zoom_label.setText(trf("zoom_value", value=int(self.canvas.magnifier_zoom * 100)))
        self.mag_size_label.setText(trf("lens_value", value=self.canvas.magnifier_size))

    @toolbox_action('magnifier.size_changed')
    def on_magnifier_size_changed(self, v):
        self.canvas.magnifier_size = v
        self.update_magnifier_ui()
        self.canvas.update()

    @toolbox_action('magnifier.refreshed')
    def refresh_magnifier(self):
        if self.runtime_context.paths.practice:
            from teaching.toolbox_fixtures import render_private_magnifier_frame
            self.canvas.magnifier_pixmap = render_private_magnifier_frame(self)
        else:
            self.canvas.magnifier_pixmap = self.grab_screen()
        self.canvas.update()
        track_event("magnifier_refreshed", zoom=self.canvas.magnifier_zoom)

    def setup_eraser_sub(self):
        self.btn_circ = QPushButton(tr("eraser_circle")); self.btn_circ.setObjectName("ActiveTool")
        self.btn_stroke = QPushButton(tr("eraser_stroke"))
        self.btn_circ.clicked.connect(lambda: self.set_eraser_type("CIRCLE")); self.btn_stroke.clicked.connect(lambda: self.set_eraser_type("STROKE"))
        self.eraser_sub_layout.addWidget(self.btn_circ); self.eraser_sub_layout.addWidget(self.btn_stroke)

        self.e_label = QLabel(trf("sensitivity_value", value=40)); self.eraser_sub_layout.addWidget(self.e_label)
        es_row = QHBoxLayout(); es_row.setSpacing(2)
        btn_ed = QPushButton("▼"); btn_ed.setObjectName("ArrowBtn"); btn_ed.clicked.connect(lambda: self.e_slider.setValue(self.e_slider.value()-1))
        self.e_slider = QSlider(Qt.Orientation.Horizontal); self.e_slider.setRange(10, 150); self.e_slider.setValue(40); self.e_slider.setFixedWidth(80)
        self.e_slider.valueChanged.connect(self.on_eraser_slider_changed)
        btn_eu = QPushButton("▲"); btn_eu.setObjectName("ArrowBtn"); btn_eu.clicked.connect(lambda: self.e_slider.setValue(self.e_slider.value()+1))
        es_row.addWidget(btn_ed); es_row.addWidget(self.e_slider); es_row.addWidget(btn_eu); self.eraser_sub_layout.addLayout(es_row)

    # 提示文案统一走 i18n：这里存 key，取用时再 tr()，切换语言不需要重建这张表。
    SHAPE_HINTS = {
        "LINE": "hint_two_endpoints", "DASHED_LINE": "hint_two_endpoints",
        "TRIANGLE": "hint_three_vertices", "RECT": "hint_two_corners",
        "PARALLELOGRAM": "hint_three_adjacent", "TRAPEZOID": "hint_trapezoid",
        "CIRCLE": "hint_circle", "ELLIPSE": "hint_ellipse",
        "DIAMOND": "hint_diamond", "ANGLE": "hint_angle",
    }

    def shape_hint_text(self, shape_type):
        """取图形的操作提示；没有登记的（立体图形）回退到「拖拽绘制」。"""
        key = self.SHAPE_HINTS.get(shape_type)
        return tr(key) if key else tr("hint_drag_draw")

    def setup_shape_sub(self):
        grid = QGridLayout(); grid.setSpacing(3)
        shapes = [
            (tr("shape_line"), "LINE"), (tr("shape_dashed_line"), "DASHED_LINE"),
            (tr("shape_triangle"), "TRIANGLE"), (tr("shape_rect"), "RECT"),
            (tr("shape_parallelogram"), "PARALLELOGRAM"), (tr("shape_trapezoid"), "TRAPEZOID"),
            (tr("shape_diamond"), "DIAMOND"), (tr("shape_angle"), "ANGLE"),
            (tr("shape_circle"), "CIRCLE"), (tr("shape_ellipse"), "ELLIPSE"),
            (tr("shape_cuboid"), "CUBOID"), (tr("shape_cube"), "CUBE"),
            (tr("shape_cylinder"), "CYLINDER"), (tr("shape_cone"), "CONE"),
        ]
        self.shape_buttons = []
        for i, (label, shape_type) in enumerate(shapes):
            btn = QPushButton(label)
            btn.setProperty("shape_type", shape_type)
            btn.setToolTip(self.shape_hint_text(shape_type))
            btn.clicked.connect(self.on_shape_selected)
            grid.addWidget(btn, i // 2, i % 2)
            self.shape_buttons.append(btn)
        self.shape_sub_layout.addLayout(grid)
        # 触屏上没有右键（系统的「按住变右键」被我们关掉了，否则会打断停笔定形），
        # 所以「取消取点」必须有一个可以直接点的按钮。
        self.btn_cancel_points = QPushButton(tr("cancel_points"))
        self.btn_cancel_points.clicked.connect(self.cancel_shape_points)
        self.shape_sub_layout.addWidget(self.btn_cancel_points)
        self.shape_hint_label = QLabel(tr("shape_hint_default"))
        self.shape_sub_layout.addWidget(self.shape_hint_label)
        self.update_shape_buttons()

    def cancel_shape_points(self):
        if not self.canvas or not self.canvas.pending_points:
            return
        operation = self.canvas._begin_teaching_operation("shape.points_cancelled")
        removed = len(self.canvas.pending_points)
        try:
            self.canvas.cancel_pending_points()
            self.canvas._emit_teaching_result(operation, "shape.points_cancelled", {"removed": removed})
        finally:
            self.canvas._discard_teaching_operation(operation)

    def on_shape_selected(self):
        btn = self.sender()
        requested = btn.property("shape_type")
        previous = self.canvas.shape_type
        previous_tool = self.canvas.draw_state
        previous_drawing = self.canvas.is_drawing_mode
        operation = self.canvas._begin_teaching_operation("shape.type_changed")
        try:
            with self._teaching_tool_action():
                self.set_drawing_mode(True)
                self.canvas.cancel_pending_points()          # 换图形类型时丢弃已落的顶点
                self.canvas.shape_type = btn.property("shape_type")
                self.canvas.draw_state = "SHAPE"
                self.set_active_tool(self.btn_shape)
                self.update_shape_buttons()
                key = self.SHAPE_HINTS.get(self.canvas.shape_type)
                self.shape_hint_label.setText(
                    trf("shape_hint_suffix", hint=tr(key)) if key else tr("hint_drag_draw"))
                track_event("shape_selected", shape_type=self.canvas.shape_type)
            # Same-type activation is still a real selection when returning from
            # another tool or from passthrough mode. A repeated click while the
            # same shape tool is already active remains a no-op for teaching.
            reactivated = previous_tool != "SHAPE" or not previous_drawing
            if requested != previous or reactivated:
                self.canvas._emit_teaching_result(operation, "shape.type_changed", {"type": self.canvas.shape_type})
        finally:
            self.canvas._discard_teaching_operation(operation)

    def update_shape_buttons(self):
        if not hasattr(self, "shape_buttons"):
            return
        for btn in self.shape_buttons:
            active = btn.property("shape_type") == self.canvas.shape_type if self.canvas else False
            btn.setObjectName("ActiveTool" if active else "")
            btn.setStyle(btn.style())

    def setup_select_sub(self):
        # 四个方块：复制 / 删除 / 更多（仅平面图形） / 手写识别
        squares = QHBoxLayout(); squares.setSpacing(4)
        self.btn_dup = QPushButton(tr("duplicate")); self.btn_dup.setObjectName("SquareBtn")
        self.btn_dup.setToolTip(tr("duplicate_tip"))
        self.btn_dup.clicked.connect(lambda: self.canvas.duplicate_selection())
        squares.addWidget(self.btn_dup)
        self.btn_del = QPushButton(tr("delete")); self.btn_del.setObjectName("SquareBtn")
        self.btn_del.setToolTip(tr("delete_tip"))
        self.btn_del.clicked.connect(lambda: self.canvas.delete_selection())
        squares.addWidget(self.btn_del)
        self.btn_more = QPushButton("⋯"); self.btn_more.setObjectName("SquareBtn")
        self.btn_more.setToolTip(tr("more_tip"))
        self.btn_more.clicked.connect(self.open_more_menu)
        squares.addWidget(self.btn_more)
        self.btn_recognize = QPushButton(tr('ocr_short')); self.btn_recognize.setObjectName("SquareBtn")
        self.btn_recognize.setAccessibleName(tr('ocr_selection'))
        self.btn_recognize.setToolTip(tr('ocr_selection_hint'))
        self.btn_recognize.clicked.connect(self.open_handwriting_ocr)
        self.btn_recognize.setEnabled(False)
        squares.addWidget(self.btn_recognize)
        squares.addStretch(1)
        self.select_sub_layout.addLayout(squares)

        self.select_label = QLabel(tr("selection_none"))
        self.select_sub_layout.addWidget(self.select_label)

        color_btn = QPushButton(tr("change_color"))
        self.selection_color_button = color_btn
        color_btn.clicked.connect(self.open_selection_color)
        self.select_sub_layout.addWidget(color_btn)

        self.select_width_label = QLabel(trf("width_value", value=4))
        self.select_sub_layout.addWidget(self.select_width_label)
        self.select_width_slider = QSlider(Qt.Orientation.Horizontal)
        self.select_width_slider.setRange(1, 40)
        self.select_width_slider.setValue(4)
        self.select_width_slider.setFixedWidth(110)
        self.select_width_slider.valueChanged.connect(self.on_selection_width_changed)
        self.select_sub_layout.addWidget(self.select_width_slider)


    def all_subs(self):
        return (self.draw_sub, self.annotate_sub, self.eraser_sub, self.shape_sub, self.marker_sub,
                self.laser_sub, self.tools_sub, self.file_sub, self.aid_sub,
                self.magnifier_sub, self.timer_sub) + ((self._ppt_more_sub,)
                    if getattr(self, "_ppt_more_sub", None) is not None else ())

    def _submenu_animations_allowed(self):
        if not self.submenu_animations_enabled or not client_area_animations_enabled():
            return False
        if not self.runtime_context.ui_active or self._teaching_suspended:
            return False
        lifecycle = getattr(self, "lifecycle", None)
        if lifecycle is not None and lifecycle.state in (LifecycleState.HIDDEN, LifecycleState.QUITTING):
            return False
        return True

    def _submenu_animation_delta(self, final_pos):
        """Offset the menu toward its toolbar anchor before it moves outward."""
        offset = self.SUBMENU_ANIMATION_OFFSET
        ppt = getattr(self, "ppt", None)
        if ppt is not None and ppt.active and ppt.anchor is not None:
            return QPoint(offset if getattr(ppt.anchor.window(), "side", "left") == "right" else -offset, 0)
        if self.ui_mode == "icon" and hasattr(self, "toolbar_window") and self.toolbar_window.isVisible():
            frame = self.toolbar_window.frameGeometry()
        else:
            frame = self.frameGeometry()
        menu = QRect(final_pos, self.menu_panel.size())
        if self.orientation == "landscape":
            return QPoint(0, offset if menu.bottom() <= frame.top() else -offset)
        return QPoint(offset if menu.right() <= frame.left() else -offset, 0)

    def _stop_menu_open_animation(self, snap_open=True):
        group = getattr(self, "_menu_open_animation", None)
        final_pos = getattr(self, "_menu_open_final_pos", None)
        self._menu_open_animation = None
        self._menu_open_final_pos = None
        if group is not None:
            group.stop()
            group.deleteLater()
        effect = getattr(self, "_menu_open_effect", None)
        self._menu_open_effect = None
        if effect is not None:
            effect.setOpacity(1.0)
            if self.menu_panel.graphicsEffect() is effect:
                self.menu_panel.setGraphicsEffect(None)
        if snap_open and final_pos is not None and self.menu_panel.isVisible():
            self.menu_panel.move(final_pos)

    def _stop_menu_close_animation(self, hide_overlay=True):
        group = getattr(self, "_menu_close_animation", None)
        self._menu_close_animation = None
        if group is not None:
            group.stop()
            group.deleteLater()
        overlay = getattr(self, "_menu_close_overlay", None)
        if overlay is None:
            return
        if hide_overlay:
            overlay.hide()
            overlay.clear_snapshot()
        overlay.setWindowOpacity(1.0)

    def _stop_submenu_animations(self, hide_overlay=True, snap_open=True):
        self._stop_menu_open_animation(snap_open=snap_open)
        self._stop_menu_close_animation(hide_overlay=hide_overlay)

    def _start_menu_close_animation(self, snapshot, start_pos, delta):
        self._stop_menu_close_animation(hide_overlay=True)
        overlay = self._menu_close_overlay
        overlay.set_snapshot(snapshot)
        overlay.setGeometry(QRect(start_pos, self.menu_panel.size()))
        start_opacity = max(self.OPACITY_MIN, min(self.OPACITY_MAX, int(self.ui_opacity))) / 100.0
        overlay.setWindowOpacity(start_opacity)
        overlay.show()
        self.raise_floating(overlay)

        end_pos = start_pos + delta
        group = QParallelAnimationGroup(self)
        movement = QPropertyAnimation(overlay, b"pos", group)
        movement.setDuration(self.SUBMENU_CLOSE_DURATION_MS)
        movement.setStartValue(start_pos)
        movement.setEndValue(end_pos)
        movement.setEasingCurve(QEasingCurve.Type.InCubic)
        opacity = QPropertyAnimation(overlay, b"windowOpacity", group)
        opacity.setDuration(self.SUBMENU_CLOSE_DURATION_MS)
        opacity.setStartValue(start_opacity)
        opacity.setEndValue(0.0)
        opacity.setEasingCurve(QEasingCurve.Type.InCubic)
        group.addAnimation(movement)
        group.addAnimation(opacity)
        self._menu_close_animation = group

        def finish():
            if self._menu_close_animation is not group:
                return
            self._menu_close_animation = None
            overlay.hide()
            overlay.clear_snapshot()
            overlay.setWindowOpacity(1.0)
            group.deleteLater()

        group.finished.connect(finish)
        group.start()

    def _start_menu_open_animation(self, final_pos):
        self._stop_menu_open_animation(snap_open=False)
        effect = QGraphicsOpacityEffect(self.menu_panel)
        effect.setOpacity(self.SUBMENU_OPEN_START_OPACITY)
        self.menu_panel.setGraphicsEffect(effect)
        start_pos = final_pos + self._submenu_animation_delta(final_pos)
        self.menu_panel.move(start_pos)

        group = QParallelAnimationGroup(self)
        movement = QPropertyAnimation(self.menu_panel, b"pos", group)
        movement.setDuration(self.SUBMENU_OPEN_DURATION_MS)
        movement.setStartValue(start_pos)
        movement.setEndValue(final_pos)
        movement.setEasingCurve(QEasingCurve.Type.OutCubic)
        opacity = QPropertyAnimation(effect, b"opacity", group)
        opacity.setDuration(self.SUBMENU_OPEN_DURATION_MS)
        opacity.setStartValue(self.SUBMENU_OPEN_START_OPACITY)
        opacity.setEndValue(1.0)
        opacity.setEasingCurve(QEasingCurve.Type.OutCubic)
        group.addAnimation(movement)
        group.addAnimation(opacity)

        self._menu_open_animation = group
        self._menu_open_effect = effect
        self._menu_open_final_pos = QPoint(final_pos)

        def finish():
            if self._menu_open_animation is not group:
                return
            self._menu_open_animation = None
            self._menu_open_final_pos = None
            self._menu_open_effect = None
            self.menu_panel.move(final_pos)
            if self.menu_panel.graphicsEffect() is effect:
                self.menu_panel.setGraphicsEffect(None)
            group.deleteLater()

        group.finished.connect(finish)
        group.start()

    def show_only_sub(self, target=None):
        """同一时间只展开一个子面板，并收起浮动的选中面板。

        关键：浮窗先隐藏，在不可见状态下换内容、调尺寸、定位，最后一次性显示。
        半透明窗口在可见状态下缩放会让合成器呈现新旧交替的画面（闪烁/叠影）。
        """
        self.select_panel.hide()
        if target is not None:
            ppt = getattr(self, "ppt", None)
            if ppt is not None and ppt.active:
                for preview in ppt.ui.previews:
                    preview.hide()
            self._stop_menu_close_animation(hide_overlay=True)
            self.close_thumbnail_panel()    # 缩略图让位，避免两个浮窗抢置顶
        if target is not None and target.isVisible() and self.menu_panel.isVisible():
            self._stop_menu_open_animation(snap_open=True)
            self._menu_anchor = self.sub_anchor_button(target)
            self.position_menu_panel()          # 已是目标状态，只校正位置，避免无谓的隐藏重显
            return
        was_visible = self.menu_panel.isVisible()
        opening = self._menu_open_animation is not None
        close_snapshot = None
        close_pos = None
        close_delta = None
        if (target is None and was_visible and not opening and self.runtime_context.desktop_capture
                and self._submenu_animations_allowed()):
            close_snapshot = self.menu_panel.grab()
            close_pos = QPoint(self.menu_panel.pos())
            close_delta = self._submenu_animation_delta(close_pos)
        self._stop_menu_open_animation(snap_open=False)
        self.menu_panel.hide()
        for sub in self.all_subs():
            sub.setVisible(sub is target)
        self._menu_anchor = self.sub_anchor_button(target) if target is not None else None
        if target is None:
            if close_snapshot is not None and not close_snapshot.isNull():
                try:
                    self._start_menu_close_animation(close_snapshot, close_pos, close_delta)
                except (RuntimeError, TypeError) as exc:
                    LOGGER.warning("submenu close animation unavailable: %s", exc)
                    self._stop_menu_close_animation(hide_overlay=True)
            if hasattr(self, "timer_display"):
                self.update_timer_ui()   # 关闭计时面板后，计时中→迷你计时器接管
            return
        layout = self.menu_panel.layout()
        layout.invalidate()
        layout.activate()
        self.menu_panel.setFixedSize(layout.sizeHint())
        self.position_menu_panel()
        final_pos = QPoint(self.menu_panel.pos())
        animate_open = not was_visible and self._submenu_animations_allowed()
        if animate_open:
            # Install the effect and starting geometry while the native window is
            # still hidden, so the compositor never exposes a one-frame flash at
            # the final anchor before the first animation tick.
            try:
                self._start_menu_open_animation(final_pos)
            except (RuntimeError, TypeError) as exc:
                LOGGER.warning("submenu open animation unavailable: %s", exc)
                self._stop_menu_open_animation(snap_open=False)
                self.menu_panel.move(final_pos)
        self.menu_panel.show()
        # 只 force_topmost 不够：画布也是 TOPMOST，HWND_TOPMOST 决定不了同层兄弟的高低，
        # 刚显示的子菜单可能落在全屏画布之下——点它等于点画布（橡皮态下直接擦掉内容，
        # 还会在菜单上画出橡皮光标圈），表现就是「子菜单点不动、其他功能失灵」。
        # raise_floating 会重绑 owner 并补上 force_above(菜单, 画布)。
        self.raise_floating(self.menu_panel)
        # 子菜单间切换不重播整段动画；只有隐藏→显示才弹出。
        if hasattr(self, "timer_display"):
            self.update_timer_ui()      # 计时面板开/关联动迷你计时器显隐
        contexts = {self.annotate_sub: "toolbar.pen", self.draw_sub: "toolbar.pen",
                    self.eraser_sub: "toolbar.eraser", self.shape_sub: "shapes.create",
                    self.file_sub: "file.projects", self.aid_sub: "tools.measure",
                    self.timer_sub: "tools.timer"}
        context_id = contexts.get(target)
        if context_id is not None:
            self.maybe_show_teaching_context_hint(context_id)

    def position_menu_panel(self):
        self._stop_menu_open_animation(snap_open=True)
        x, y = self._floating_anchor(self.menu_panel.width(), self.menu_panel.height(), gap=6,
                                     anchor=getattr(self, "_menu_anchor", None))
        self.menu_panel.move(x, y)

    DODGE_MIN_HEIGHT = 240      # 让位可以压矮窗口，但矮到这个数以下就没法用了

    def _dodge_main_panel(self, panel_width, panel_height, gap=8, anchor=None):
        """给一个大浮窗找「不压住主面板」的落点，返回 (x, y, height)。

        返回的 height 可能比要求的矮：让位比撑足高度重要，而设置页内部是 QScrollArea，
        矮一点只是多滚两下；压住主面板则是让那一片的按钮点不动——被压住的那半边点
        下去是主面板在收事件。

        为什么不能只用 _floating_anchor：它按当前方向只试一个轴（竖版试左右、横版试
        上下），试不下就 clamp 回屏幕内，而 clamp 的结果正是压在主面板身上。子菜单没
        这个问题是因为它比主面板矮；设置页高得多（封顶到屏幕可用高度的 88%）。实测
        横版主面板宽 885（比 800 宽的屏还宽，本身就溢出），左右根本没地方，而它被拖到
        屏幕中间高度时上下也塞不进 686 高的设置页——四个方向全军覆没。所以必须允许压矮。

        做法：把主面板四周的空地各算成一个矩形，按当前方向排优先级，取第一个「宽度够、
        高度不低于 DODGE_MIN_HEIGHT」的，高度取「要多少」和「有多少」里的小者。空地
        矩形本身就排除了主面板，所以不相交是构造出来的，不靠事后判断。

        四块空地都不够时退回 _floating_anchor 的结果并保持原高度——宁可压住主面板，
        也不能把窗口摆到屏幕外（那是彻底点不到，比压住更糟）。
        """
        screen = self.screen_geometry(self) or QApplication.primaryScreen().availableGeometry()
        # Icon模式下应该使用toolbar_window的几何，但需要处理测试场景
        # frameGeometry()包含窗口装饰，在offscreen或未显示时可能无效，回退到geometry()
        frame = self.frameGeometry()
        if not frame.isValid() or frame.width() <= 0 or frame.height() <= 0:
            frame = self.geometry()

        # 分体设计里用户看到的「主面板」是工具栏窗口；只要它显示着就以它为准。
        # ControlPanel 自身在图标模式下是一个透明的空壳（main_frame 隐藏），它的
        # 几何和屏幕上的任何东西都对不上。
        if (hasattr(self, 'toolbar_window') and
            self.toolbar_window.isVisible() and
            self.toolbar_window.width() > 10):
            frame = self.toolbar_window.frameGeometry()

        def fit(value, low, high):
            return max(low, min(high, value)) if high >= low else low

        # 主面板四周的空地。用 (left, top, right, bottom) 闭区间表示，right/bottom 含端点。
        boxes = {
            "right": (frame.right() + gap, screen.top(), screen.right(), screen.bottom()),
            "left": (screen.left(), screen.top(), frame.left() - gap, screen.bottom()),
            "below": (screen.left(), frame.bottom() + gap, screen.right(), screen.bottom()),
            "above": (screen.left(), screen.top(), screen.right(), frame.top() - gap),
        }
        order = ("below", "above", "right", "left") if self.orientation == "landscape" \
            else ("right", "left", "below", "above")
        # 交叉轴跟着锚点走，摆出来才像「从那颗键旁边开出来的」，而不是随便找个角落
        spot = None
        if anchor is not None and anchor.isVisible():
            origin = anchor.mapToGlobal(QPoint(0, 0))
            spot = (origin.x(), origin.y())
        for name in order:
            left, top, right, bottom = boxes[name]
            room_w = right - left + 1
            room_h = bottom - top + 1
            if room_w < panel_width or room_h < self.DODGE_MIN_HEIGHT:
                continue
            height = min(panel_height, room_h)
            want_x = spot[0] if spot else frame.left()
            want_y = (spot[1] - 6) if spot else frame.top()
            x = fit(want_x, left, right - panel_width + 1)
            y = fit(want_y, top, bottom - height + 1)
            return int(x), int(y), int(height)
        x, y = self._floating_anchor(panel_width, panel_height, gap=gap, anchor=anchor)
        return x, y, int(panel_height)

    @contextlib.contextmanager
    def _teaching_tool_action(self):
        """Deliver toolbar results only after the effective tool and menus settle."""
        events = self.teaching_events
        if events is None:
            yield
            return
        before_drawing, before_tool = self.canvas.is_drawing_mode, self.canvas.draw_state
        before_style = self.canvas.pen_style if before_tool == "PEN" else before_tool.lower()
        mode_operation = events.begin_operation("mode.changed")
        tool_operation = events.begin_operation("tool.changed")
        style_operation = events.begin_operation("pen.style_changed")
        preset_operation = events.begin_operation("pen.default_applied")
        try:
            with events.suppress():
                yield
            drawing, tool = self.canvas.is_drawing_mode, self.canvas.draw_state
            style = self.canvas.pen_style if tool == "PEN" else tool.lower()
            changed = tool != before_tool or drawing != before_drawing
            preset_matches = (preset_operation is not None and self.pen_defaults_enabled and
                style in self.pen_defaults and capture_current(self.canvas, style,
                    pen_styles=PEN_STYLES, style_options=PEN_STYLE_OPTIONS) == self.pen_defaults[style])
            results = (
                (mode_operation, "mode.changed", "success" if drawing != before_drawing else "cancelled",
                 self.canvas._teaching_mode_details()),
                (tool_operation, "tool.changed", "success" if changed else "cancelled",
                 {"tool": tool, "drawing_mode": drawing}),
                (style_operation, "pen.style_changed", "success" if drawing and
                 tool in ("PEN", "MARKER", "LASER") and (style != before_style or changed) else "cancelled",
                 {"style": style, "tool": tool}),
                (preset_operation, "pen.default_applied", "success" if preset_matches and
                 (changed or style != before_style) else "cancelled", {"key": style}),
            )
            for context, name, outcome, details in results:
                events.emit_result(context, name, outcome, details)
        finally:
            for operation in (mode_operation, tool_operation, style_operation, preset_operation):
                events.discard_operation(operation)

    @toolbox_action('spotlight.changed')
    def set_tool(self, state, button):
        if not self.classisland.authorize("annotation"):
            return
        was_drawing, previous_tool = self.canvas.is_drawing_mode, self.canvas.draw_state
        operation = (self.canvas._begin_teaching_operation("tool.changed")
                     if not was_drawing or previous_tool != state else None)
        self.canvas.cancel_page_pen_return()
        if state in ("PEN", "MARKER", "LASER"):
            self.last_annotate_tool = state
        if not self.canvas.is_drawing_mode:
            self.set_drawing_mode(True)              # 穿透状态下点工具自动回到绘图模式
        if self.canvas.draw_state == state:
            # 已是该工具则只刷新高亮，不重置状态、不取消正在进行的延迟智能识别
            # （否则 PEN→PEN 再次点击打开设置时会误取消刚画那一笔的延迟识别）
            self.set_active_tool(button)
            self.canvas._emit_teaching_result(operation, "tool.changed",
                                              {"tool": state, "drawing_mode": self.canvas.is_drawing_mode})
            if state == "SELECT":
                self.maybe_show_teaching_context_hint("toolbar.select")
            return
        self.canvas.finish_active_ink()
        self.canvas._cancel_smart_recognition(drop_pending=True)  # 切工具：取消上一笔的延迟识别
        if self.canvas.editing_text_id is not None:
            self.canvas.end_text_edit()
        if state != "TEXT":
            # 无条件收：原先这一步藏在 editing_text_id 判断里，编辑态已经结束但键盘
            # 还开着时就收不掉，键盘留在屏上挡住板书而画布已不接受文字输入。
            self.close_text_input()
            self.canvas.discard_empty_text_items()
        prev = self.canvas.draw_state
        # 离开任意工具时的统一善后：不再有「橡皮特殊分支提前 return」跳过这些清理，
        # 这样从橡皮切到任意绘图工具时，旧工具残留状态（放大镜冻结帧 / 聚光灯叠加 /
        # 图形未完成顶点 / 批注笔虚线连击 / 激光笔轨迹 / 橡皮光标圈与带笔状态）都会被清掉，
        # 杜绝「橡皮退出后仍可使用、绘图不正常」的状态串味。
        if prev == "ERASER" and state != "ERASER":
            self.canvas.last_erase_point = None
            self.canvas.mouse_pos = QPoint(-100, -100)   # 把橡皮光标挪到屏外
            self.canvas.current_stroke_id = None         # 顺带清掉残留的笔迹瞬态，避免拖回时误接
            self.canvas.current_stroke_points = []
            self.canvas.current_stroke_widths = []
            self.canvas.last_point = None
        if prev == "MAGNIFIER" and state != "MAGNIFIER":
            self.canvas.magnifier_pixmap = None      # 离开放大镜时释放冻结帧
        if prev == "SPOTLIGHT" and state != "SPOTLIGHT":
            self.canvas._spotlight_overlay = None    # 离开聚光灯时释放全屏叠加 pixmap
        if prev == "SHAPE" and state != "SHAPE":
            self.canvas.cancel_pending_points()      # 离开图形工具时丢弃未完成的顶点
        if prev == "PEN" and state != "PEN":
            self.canvas.dash_chain = None            # 离开批注笔时打断虚线连击
        if prev == "LASER" and state != "LASER":
            self.canvas._discard_teaching_laser_operations()
            self.canvas.laser_trail = []
            self._laser_fade.stop()
        # 立刻改 draw_state，再 update：确保排队的重绘已经按新工具绘制，不再出现上一工具的光标圈。
        self.canvas.draw_state = state
        self.apply_current_pen_default()
        self.canvas.update()
        self.set_active_tool(button)
        if state == "LASER":
            self._laser_fade.start()
        else:
            self._laser_fade.stop()
        # 调用方各自 track_event("tool_changed")，此处不再重复记录
        self.canvas._emit_teaching_result(operation, "tool.changed",
                                          {"tool": state, "drawing_mode": self.canvas.is_drawing_mode})
        if state == "SELECT":
            self.maybe_show_teaching_context_hint("toolbar.select")

    def _tick_laser_fade(self):
        if self.canvas and self.canvas.draw_state == "LASER":
            if self.canvas.prune_laser_trail() or self.canvas.laser_trail:
                self.canvas.update()
        else:
            self._laser_fade.stop()

    def update_annotate_buttons(self):
        """高亮当前批注子工具（软笔/荧光笔/激光笔）。"""
        if not hasattr(self, "btn_ann_pen") or not self.canvas:
            return
        state = self.canvas.draw_state
        active = None
        if state == "PEN":
            active = self.pen_style_buttons.get(self.canvas.pen_style, self.btn_ann_pen)
        elif state == "MARKER":
            active = self.btn_ann_marker
        elif state == "LASER":
            active = self.btn_ann_laser
        for btn in list(self.pen_style_buttons.values()) + [self.btn_ann_marker, self.btn_ann_laser]:
            want = "ActiveTool" if btn is active else ""
            if btn.objectName() != want:
                btn.setObjectName(want)
                btn.setStyle(btn.style())
        self.refresh_annotate_badge()

    def handle_annotate_click(self):
        """主栏「批注」：始终先出 软笔/荧光笔/激光笔 三选一。

        - 已打开三选一 → 关闭
        - 正在看某工具设置面板 → 回到三选一（方便切换荧光笔/激光笔）
        - 其它情况 → 打开三选一
        """
        with self._teaching_tool_action():
            self.set_drawing_mode(True)
            self.sync_icon_buttons()
            # 这里必须真正把工具切回批注笔，而不是只把高亮挪到「批注」。
            # 只挪高亮会让画布停在上一个工具（典型是橡皮）：高亮说在批注、鼠标却还拖着橡皮
            # 光标圈、点画布是擦除；而且 draw_state 仍是 ERASER，用户再点「橡皮」时
            # handle_eraser_click 只会开关设置面板、不再重置高亮，界面就永久停在错位状态。
            if self.canvas.draw_state not in ("PEN", "MARKER", "LASER"):
                self.set_tool(self.last_annotate_tool, self.btn_pen)
                self.canvas.selected_ids.clear()
            self.set_active_tool(self.btn_pen)
            # 若正开着笔/荧/激光设置，回到三选一，别把另外两个藏死
            if self.draw_sub.isVisible() or self.marker_sub.isVisible() or self.laser_sub.isVisible():
                self.update_annotate_buttons()
                self.show_only_sub(self.annotate_sub)
            elif self.annotate_sub.isVisible():
                self.show_only_sub(None)
            else:
                self.update_annotate_buttons()
                self.show_only_sub(self.annotate_sub)
            self.refresh_ui()
            track_event("annotate_menu")

    def choose_pen_tool(self):
        self.choose_pen_style(self.canvas.pen_style if self.canvas.pen_style in PEN_STYLES else "pen")

    def choose_pen_style(self, style):
        """选中笔形并打开它的设置；不因是否已选中而改变点击结果。"""
        with self._teaching_tool_action():
            if style not in PEN_STYLES:
                style = "pen"
            was_same = self.canvas.draw_state == "PEN" and self.canvas.pen_style == style
            if self.canvas.draw_state == "PEN" and not was_same:
                self.canvas.finish_active_ink()
                self.canvas.dash_chain = None
            self.canvas.pen_style = style
            if not was_same and self.canvas.draw_state == "PEN":
                self.apply_current_pen_default()
            self.pen_slider.blockSignals(True)
            self.pen_slider.setValue(self.canvas.pen_width)
            self.pen_slider.blockSignals(False)
            self.label_w.setText(trf("width_value", value=self.canvas.pen_width))
            self.update_button_highlight(self.highlight_color_for(self.color_buttons, self.canvas.pen_color.name()))
            self.color_preview.setStyleSheet(f"background-color: {self.canvas.pen_color.name()}; border: 1px solid white;")
            self._schedule_split_save()
            self.last_annotate_tool = "PEN"
            self.set_tool("PEN", self.btn_pen)
            self.canvas.selected_ids.clear()
            self.update_annotate_buttons()
            self.update_pen_style_controls()
            self.show_only_sub(self.draw_sub)
            self.refresh_ui()
            track_event("tool_changed", tool="PEN", pen_style=style)

    def update_pen_style_controls(self):
        """笔形专属设置只在对应笔形下出现，别的笔形不占面板高度。"""
        if hasattr(self, "nib_row"):
            visible = self.canvas is not None and self.canvas.pen_style == "calligraphy"
            self.nib_label.setVisible(visible)
            self.nib_row.setVisible(visible)
        if self.canvas is None or not hasattr(self, "style_option_controls"):
            return
        style = self.canvas.pen_style
        options = normalize_pen_options(style, self.canvas.pen_options.get(style))
        for name, (row, label, slider) in self.style_option_controls.items():
            row.setVisible(name in options)
            if name in options:
                slider.blockSignals(True)
                slider.setValue(options[name])
                slider.blockSignals(False)
                label.setText(trf("pen_option_" + name, value=options[name]))
        self.reset_pen_options_btn.setVisible(bool(options))

    def on_pen_option_changed(self, name, value):
        style = self.canvas.pen_style
        options = self.canvas.pen_options.setdefault(style, normalize_pen_options(style))
        if name not in options:
            return
        options[name] = int(value)
        self.style_option_controls[name][1].setText(trf("pen_option_" + name, value=value))
        self._schedule_split_save()

    def reset_pen_options(self):
        style = self.canvas.pen_style
        self.canvas.pen_options[style] = normalize_pen_options(style)
        if style == "calligraphy":
            self.nib_slider.setValue(45)
        self.update_pen_style_controls()
        self._schedule_split_save()

    def choose_marker_tool(self):
        with self._teaching_tool_action():
            self.last_annotate_tool = "MARKER"
            self.set_tool("MARKER", self.btn_pen)
            self.canvas.selected_ids.clear()
            self.update_annotate_buttons()
            self.show_only_sub(self.marker_sub)
            self.refresh_ui()
            track_event("tool_changed", tool="MARKER")

    def choose_laser_tool(self):
        with self._teaching_tool_action():
            self.last_annotate_tool = "LASER"
            self.set_tool("LASER", self.btn_pen)
            self.canvas.selected_ids.clear()
            self.canvas.laser_trail = []
            self.update_annotate_buttons()
            self.show_only_sub(self.laser_sub)
            self.refresh_ui()
            track_event("tool_changed", tool="LASER")

    def handle_pen_click(self):
        self.choose_pen_tool()

    def handle_marker_click(self):
        self.choose_marker_tool()

    def handle_tools_click(self):
        self.show_only_sub(None if self.tools_sub.isVisible() else self.tools_sub)
        self.refresh_ui()
        track_event("tools_menu")

    @lesson_dialog('background.applied')
    def open_background_picker(self):
        from board_backgrounds_ui import BackgroundPickerDialog
        if not self.classisland.authorize("annotation"):
            return
        self.show_only_sub(None)
        if not self.canvas.whiteboard_mode:
            self.toggle_whiteboard()
        dialog = BackgroundPickerDialog(self, self.canvas.background_template,
            colors={"background": self.canvas.board_background()}, options=self.canvas.background_options)
        self.lifecycle.register_teaching_window(dialog)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.canvas.set_board_background(dialog.selected_background, dialog.selected_options)
                from teaching.feature_actions import publish
                publish(self, 'background.applied', {'template': self.canvas.background_template,
                    'spacing': self.canvas.background_options.get('spacing', 0)})
        finally:
            self.lifecycle.unregister_tool_window(dialog)
            dialog.deleteLater()

    def _ensure_handwriting_ocr(self):
        if self.handwriting_ocr is None:
            from handwriting_ocr_host import CanvasHandwritingOCR
            self.handwriting_ocr = CanvasHandwritingOCR(self)
        return self.handwriting_ocr

    def open_handwriting_ocr(self):
        practice_scope = getattr(self, '_teaching_ocr_scope', None)
        if practice_scope is not None:
            practice_scope.begin()
        self.show_only_sub(None)
        started = self._ensure_handwriting_ocr().start()
        if practice_scope is not None and not started:
            practice_scope.finish(False)
        elif practice_scope is not None:
            progress = self.handwriting_ocr.adapter.progress_dialog
            if progress is not None:
                progress.rejected.connect(lambda: practice_scope.finish(False))
        return started

    def _ensure_handwriting_components(self):
        if self.handwriting_components is None:
            from handwriting_component_ui import HandwritingComponentManager
            data = self.runtime_context.paths.data_dir if self.runtime_context.paths.practice else DATA_DIR
            self.handwriting_components = HandwritingComponentManager(self, os.path.join(data, "components", "handwriting"))
        return self.handwriting_components

    def open_handwriting_ocr_settings(self):
        self.open_settings_panel()
        widget = self.handwriting_settings_widget
        if widget is not None:
            self.settings_scroll.ensureWidgetVisible(widget, 0, 8)
            widget.install_button.setFocus(Qt.FocusReason.OtherFocusReason)
        return widget

    def set_handwriting_preferences(self, *, enabled=None, automatic=None, output_mode=None,
                                    delay_ms=None, download_source=None):
        if not self.classisland.authorize("settings"):
            return False
        if enabled is True and (not self._ensure_handwriting_components().ready
                                or self.handwriting_components.busy):
            if self.handwriting_settings_widget is not None:
                self.handwriting_settings_widget.refresh()
            return False
        changed = False
        for name, value, valid in (("ocr_enabled", enabled, type(enabled) is bool),
                ("ocr_auto", automatic, type(automatic) is bool),
                ("ocr_output_mode", output_mode, output_mode in ("add", "replace")),
                ("ocr_download_source", download_source, download_source in ("gitcode", "github"))):
            if valid and getattr(self, name) != value:
                setattr(self, name, value)
                changed = True
        if type(delay_ms) is int:
            pause = max(500, min(5000, delay_ms))
            changed |= self.ocr_pause_ms != pause
            self.ocr_pause_ms = pause
        if changed:
            if self.handwriting_ocr is not None:
                self.handwriting_ocr.preferences_changed()
            self.save_settings()
        if self.handwriting_settings_widget is not None:
            self.handwriting_settings_widget.refresh()
        return True

    def handwriting_stroke_committed(self, stroke_id):
        if self.ocr_enabled and self.ocr_auto:
            self._ensure_handwriting_ocr().stroke_committed(stroke_id)

    def _ensure_ppt(self):
        if self.ppt is None:
            from ppt_integration import PptIntegration
            self.ppt = PptIntegration(self, guard=self.software_guard.ppt_open_guard())
        return self.ppt

    def start_ppt_service(self):
        if os.name != "nt" or self.runtime_context.paths.practice:
            return
        try:
            self._ensure_ppt().start()
        except (OSError, ValueError):
            LOGGER.warning("PPT service unavailable; ordinary drawing remains active")

    def open_ppt_presentations(self):
        if self.runtime_context.paths.practice:
            return
        try:
            self.show_only_sub(None)
            ppt = self._ensure_ppt()
            ppt.start()
            ppt.choose_target(self.anchor_for("btn_tools"))
        except (OSError, ValueError):
            LOGGER.warning("PPT service unavailable; ordinary drawing remains active")

    def prepare_optional_workers_shutdown(self):
        recognition = self.handwriting_ocr is None or self.handwriting_ocr.shutdown()
        installation = self.handwriting_components is None or self.handwriting_components.shutdown()
        presentation = self.ppt is None or self.ppt.shutdown()
        return recognition and installation and presentation

    def open_aid_menu(self):
        self.show_only_sub(self.aid_sub)
        self.refresh_ui()

    def spawn_aid(self, kind):
        self.set_drawing_mode(True)
        if self.canvas.draw_state == "MAGNIFIER":
            self.canvas.magnifier_pixmap = None
        self.canvas.add_aid(kind)
        # 不改 draw_state（教具在任意绘图态下都能拖），因此也不能把高亮挪到「工具」——
        # 那会谎报当前工具。高亮由 refresh_ui → sync_tool_highlight 按真实状态给出。
        self.show_only_sub(self.aid_sub)
        self.refresh_ui()

    def clear_aids(self):
        if self.canvas:
            self.canvas.clear_aids()
        track_event("aids_cleared")

    def update_ruler_calibration_label(self):
        if not hasattr(self, "aid_calibration_label") or not self.canvas:
            return
        _key, px_per_mm, calibrated = self.canvas.current_screen_calibration()
        source = tr("calibrated_source") if calibrated else tr("dpi_source")
        self.aid_calibration_label.setText(trf("ruler_scale_value", source=source, ratio=f"{px_per_mm:.3f}"))

    @measurement_action("aid.calibration_changed")
    def calibrate_ruler(self):
        if not self.canvas:
            return
        current_key, estimated, _ = self.canvas.current_screen_calibration()
        screen = self.canvas.screen() or QApplication.primaryScreen()
        track_event("ruler_calibration_started", screen=current_key)
        self.timer.stop()
        try:
            with teaching_native_dialog(self):
                dialog = RulerCalibrationDialog(screen, estimated, self)
                accepted = dialog.exec() == QDialog.DialogCode.Accepted
        finally:
            self.timer.start(self.HEARTBEAT_MS)
        if not accepted:
            track_event("ruler_calibration_cancelled")
            return
        known_mm = dialog.length_input.value()
        px_per_mm = dialog.measured_pixels() / known_mm
        if not valid_pixels_per_mm(px_per_mm):
            notify_user(self, tr("calibration_invalid"), tr("calibration_invalid_msg"), level="warning")
            track_event("ruler_calibration_invalid", px_per_mm=px_per_mm)
            return
        geometry = screen.geometry() if screen else self.canvas.geometry()
        record = {
            "screen_key": current_key,
            "px_per_mm": px_per_mm,
            "known_length_mm": known_mm,
            "dpr": screen.devicePixelRatio() if screen else 1.0,
            "logical_dpi": sane_dpi(screen.logicalDotsPerInch()) if screen else 96.0,
            "geometry": [geometry.left(), geometry.top(), geometry.width(), geometry.height()],
        }
        self.canvas.ruler_calibrations[current_key] = record
        self.canvas.ruler_calibration = record
        self.canvas.refresh_speed_scale()    # 速度映射按物理尺寸算，校准变了要跟上
        self.update_ruler_calibration_label()
        self.canvas.update()
        self.save_settings()
        track_event("ruler_calibrated", px_per_mm=round(px_per_mm, 5), length_mm=known_mm)

    @measurement_action("aid.calibration_changed")
    def reset_ruler_calibration(self):
        if not self.canvas:
            return
        current_key, _, _ = self.canvas.current_screen_calibration()
        self.canvas.ruler_calibrations.pop(current_key, None)
        self.canvas.ruler_calibration = None
        self.update_ruler_calibration_label()
        self.canvas.update()
        self.save_settings()
        track_event("ruler_calibration_reset")

    def on_laser_color_clicked(self):
        btn = self.sender()
        self.canvas.laser_color = QColor(btn.property("color_val"))
        self.highlight_laser_color(btn)
        self.canvas.update()
        self.refresh_annotate_badge()
        track_event("laser_color_changed", color=self.canvas.laser_color.name())

    def open_laser_color(self):
        self.timer.stop()
        try:
            d = QColorDialog(self.canvas.laser_color, self)
            d.setWindowTitle(tr("choose_laser_color"))
            d.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
            d.setOption(QColorDialog.ColorDialogOption.ShowAlphaChannel, False)
            if d.exec():
                self.canvas.laser_color = d.selectedColor()
                self.highlight_laser_color(self.laser_color_buttons[-1])
                self.canvas.update()
                self.refresh_annotate_badge()
                track_event("laser_custom_color", color=self.canvas.laser_color.name())
        finally:
            self.timer.start(self.HEARTBEAT_MS)

    def highlight_laser_color(self, active_btn):
        for btn in self.laser_color_buttons:
            base = btn.styleSheet().split("border:")[0]
            btn.setStyleSheet(base + (f"border: 2px solid {self.theme['accent']};" if btn == active_btn else "border: 1px solid #777;"))

    def on_laser_width_changed(self, v):
        self.canvas.laser_width = v
        self.laser_width_label.setText(trf("laser_dot", value=v))
        self.canvas.update()

    def handle_eraser_click(self):
        with self._teaching_tool_action():
            self.canvas.cancel_page_pen_return()
            self.set_drawing_mode(True)
            if self.canvas.draw_state != "ERASER":
                self.set_tool("ERASER", self.btn_eraser)
                self.canvas.selected_ids.clear()
                self.show_only_sub(None)
            else:
                self.show_only_sub(None if self.eraser_sub.isVisible() else self.eraser_sub)
            self.refresh_ui()

    @toolbox_action('magnifier.opened')
    def handle_magnifier_click(self):
        self.canvas.cancel_page_pen_return()
        self.set_drawing_mode(True)
        if self.canvas.draw_state != "MAGNIFIER":
            self.set_tool("MAGNIFIER", self.btn_tools)
            self.canvas.selected_ids.clear()
            self.show_only_sub(self.magnifier_sub)
            self.update_magnifier_ui()
            self.refresh_magnifier()
        else:
            self.show_only_sub(None if self.magnifier_sub.isVisible() else self.magnifier_sub)
        self.refresh_ui()
        track_event("tool_changed", tool="MAGNIFIER")

    @toolbox_action('spotlight.changed')
    def handle_spotlight_click(self):
        self.canvas.cancel_page_pen_return()
        """演示聚光灯：暗化全屏，只留跟随鼠标的圆形亮区。再次点击即退出。

        退出原来只有「画布上右键」和「改点别的工具」两条路。触屏没有右键（系统的
        按住变右键已被关掉），而聚光灯下整屏是暗的，最直觉的动作就是再点一次它，
        所以这里做成开关。
        """
        self.set_drawing_mode(True)
        self.show_only_sub(None)
        if self.canvas.draw_state != "SPOTLIGHT":
            self.set_tool("SPOTLIGHT", self.btn_tools)
            self.canvas.selected_ids.clear()
            track_event("tool_changed", tool="SPOTLIGHT")
        else:
            self.choose_pen_tool()               # 再点一次：退出聚光灯回到批注笔
            track_event("spotlight_exited", via="tools_button")
        self.refresh_ui()

    def handle_select_click(self):
        with self._teaching_tool_action():
            self.canvas.cancel_page_pen_return()
            self.set_drawing_mode(True)
            if self.canvas.draw_state != "SELECT":
                self.set_tool("SELECT", self.btn_select)
                self.show_only_sub(None)
            self.position_selection_panel(self.canvas.selection_bounds())
            self.refresh_ui()
            track_event("tool_changed", tool="SELECT")

    def handle_text_click(self):
        with self._teaching_tool_action():
            self.set_drawing_mode(True)
            self.set_tool("TEXT", self.btn_text)
            self.show_only_sub(None)
            self.position_selection_panel(self.canvas.selection_bounds())
            self.refresh_ui()
            track_event("tool_changed", tool="TEXT")

    def handle_shape_click(self):
        with self._teaching_tool_action():
            self.set_drawing_mode(True)
            self.set_tool("SHAPE", self.btn_shape)
            self.show_only_sub(None if self.shape_sub.isVisible() else self.shape_sub)
            self.update_shape_buttons()
            self.refresh_ui()
            track_event("tool_changed", tool="SHAPE")

    def tool_buttons(self):
        return (self.btn_pen, self.btn_eraser, self.btn_select, self.btn_text, self.btn_shape, self.btn_tools)

    def set_active_tool(self, active_button):
        for btn in self.tool_buttons():
            btn.setObjectName("ActiveTool" if btn == active_button else "")
            btn.setStyle(btn.style())
        self.sync_icon_buttons()      # 高亮变了，图标树跟上

    def _resize_to_content(self):
        """子面板显隐后立即按内容收紧窗口并整窗重绘。

        半透明无边框窗口缩放时，旧内容不会自动清除；必须先让布局同步生效
        （activate），再用布局的真实 sizeHint 定死窗口尺寸，最后强制重绘，
        否则会出现残影、按钮视觉位置与真实位置错开导致点不中。
        """
        layout = self.layout()
        if layout:
            # 嵌套布局的 sizeHint 有缓存，白板区显隐后必须逐层失效再重算，
            # 否则窗口只会变大不会缩回
            for nested in (getattr(self, "wb_grid", None), getattr(self, "toolbar_layout", None),
                           getattr(self, "icon_grid", None), getattr(self, "icon_wb_grid", None),
                           getattr(self, "icon_layout", None), layout):
                if nested:
                    nested.invalidate()
                    nested.activate()
            hint = layout.sizeHint()
            # 分体模式下主面板只是个空壳（main_frame 隐藏），sizeHint 是 0×0；0×0 的
            # 分层窗口刷新时 UpdateLayeredWindowIndirect 会报 GEN_FAILURE，至少给 1×1。
            self.setFixedSize(max(1, hint.width()), max(1, hint.height()))
        else:
            self.adjustSize()
        # 尺寸一变就可能越界（进白板变高、横竖切换长宽互换），立刻收回屏幕内
        self.clamp_into_screen()
        self.update()

    def clamp_into_screen(self):
        """把主面板整体收进当前屏幕可用区，并让已展开的子菜单跟着换位。

        横竖切换时长宽互换：竖版贴在屏幕最右侧的窄条转成横版后会有大半截伸到屏幕外，
        反向（横转竖）贴底时同理会掉到屏幕下方——两者都要在尺寸生效后立即钳回来。
        """
        screen_obj = self.active_screen(self)
        screen = toolbar_windows._available_rect(self, screen=screen_obj)
        x, y = clamp_rect(self.x(), self.y(), self.width(), self.height(),
                          (screen.left(), screen.top(), screen.width(), screen.height()))
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)
        if getattr(self, "menu_panel", None) is not None and self.menu_panel.isVisible():
            self.position_menu_panel()

    # 主栏高亮 ← draw_state 的唯一映射表。放大镜/聚光灯没有独立主栏按钮，归到「工具」。
    TOOL_HIGHLIGHT = {
        "PEN": "btn_pen", "MARKER": "btn_pen", "LASER": "btn_pen",
        "ERASER": "btn_eraser", "SELECT": "btn_select", "TEXT": "btn_text",
        "SHAPE": "btn_shape", "MAGNIFIER": "btn_tools", "SPOTLIGHT": "btn_tools",
    }

    def sync_tool_highlight(self):
        """让主栏高亮永远是 canvas.draw_state 的函数。

        以前每个入口各自 set_active_tool()，只要有一处挪了高亮却没换工具（主栏「批注」
        和放教具就是这样），界面就会停在「高亮在 A、实际工具是 B」的错位状态，而且
        再点那个真正生效的工具按钮也只会开关设置面板，错位无法自愈。
        拖动教具期间 draw_state 临时为 "AID"，映射不到按钮时保持原样即可。
        """
        if not self.canvas:
            return
        name = self.TOOL_HIGHLIGHT.get(self.canvas.draw_state)
        button = getattr(self, name, None) if name else None
        if button is not None:
            self.set_active_tool(button)
        self.update_annotate_buttons()

    def refresh_ui(self):
        # 只刷新按钮样式。主面板窗口尺寸恒定（子菜单在独立浮窗里），
        # 频繁点击不再触发半透明窗口缩放，也就没有点击闪烁
        self.sync_tool_highlight()
        for btn in self.tool_buttons():
            btn.setStyle(btn.style())
        self.sync_icon_buttons()
        if self.ppt is not None:
            self.ppt.sync_ui()

    def sync_selection_controls(self):
        if self.canvas is not None:
            selection = frozenset(self.canvas.selected_ids)
            if selection != getattr(self, "_ocr_selected_ids", None):
                self._ocr_selected_ids = selection
                self._ocr_selection_revision = getattr(self, "_ocr_selection_revision", 0) + 1
        if hasattr(self, "select_label"):
            self.select_label.setText(trf("selection_count", count=len(self.canvas.selected_ids)))
        if hasattr(self, "btn_more") and self.canvas:
            has_selection = bool(self.canvas.selected_ids)
            self.btn_dup.setEnabled(has_selection)
            self.btn_del.setEnabled(has_selection)
            self.btn_more.setEnabled(self.canvas.single_flat_shape() is not None)
            selected_ink = False
            if has_selection:
                cache = self.canvas._stroke_geometry_cache
                cache.sync(self.canvas.all_segments, GROUPED_STYLES, self.canvas.segment_ink_radius)
                selected_ink = any(object_id in cache.object_bounds for object_id in selection)
            self.btn_recognize.setEnabled(selected_ink)

    def open_more_menu(self):
        """「⋯」：对唯一选中的平面图形做几何构造 / 角度调整。"""
        with teaching_document_action(self, ("shape.constructed",)):
            item = self.canvas.single_flat_shape()
            if item is None:
                return

            # 临时隐藏 select_panel，避免遮挡菜单
            select_was_visible = self.select_panel.isVisible()
            if select_was_visible:
                self.select_panel.hide()

            # 不挂父窗口：select_panel 的 owner 被我们手工改写过（GWLP_HWNDPARENT），
            # 作为弹出菜单的 transient parent 会破坏 Qt 的内部假设导致崩溃
            menu = QMenu()
            # 设置菜单为置顶窗口，确保不被其他窗口遮挡
            menu.setWindowFlags(menu.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
            menu.setStyleSheet(self.styleSheet())
            self._more_menu = menu             # 持引用防止弹出期间被回收

            if item["type"] == "ANGLE":
                _, span = self.canvas.angle_span(item)
                info = menu.addAction(trf("angle_current", value=abs(round(span))))
                info.setEnabled(False)
                menu.addSeparator()
                menu.addAction(tr("angle_plus"), lambda: self.canvas.adjust_angle_item(item, delta=5))
                menu.addAction(tr("angle_minus"), lambda: self.canvas.adjust_angle_item(item, delta=-5))
                preset = menu.addMenu(tr("angle_preset"))
                for deg in (30, 45, 60, 90, 120, 135):
                    preset.addAction(f"{deg}°", lambda d=deg: self.canvas.adjust_angle_item(item, target=d))
                menu.addSeparator()
                menu.addAction(tr("angle_bisector"), lambda: self.canvas.angle_bisector_item(item))
            else:
                ops = self.canvas.shape_op_list(item)
                if not ops:
                    if select_was_visible:
                        self.select_panel.show()
                        self.raise_floating(self.select_panel)
                    return
                for key, label in ops:
                    menu.addAction(label, lambda k=key: self.canvas.apply_shape_op(item, k))

            # 弹出期间停掉置顶心跳：这个 QMenu 刻意不挂父窗口，因而没有 owner 保护，心跳一旦
            # 因别的原因重排整条链（外来窗口冒上来、链序被打乱），画布就可能压到它上面——
            # 菜单还在，但画布上的笔迹直接压在菜单文字上，点击也穿到画布。其余模态对话框
            # （取色/校准/导入名单）早就用同一套 stop/start 处理。
            # singleShot(0)：QMenu 的原生窗口要等 exec() 弹出后才存在，此时再矫正一次 Z 序；
            # bind_owner=False 表示只排 Z 序、不改它的 owner，避免干扰 Qt 的弹窗管理。
            self.timer.stop()
            try:
                QTimer.singleShot(0, lambda: self.raise_floating(menu, bind_owner=False))
                menu.exec(QCursor.pos())
            finally:
                self.timer.start(self.HEARTBEAT_MS)

            # 菜单关闭后恢复 select_panel
            if select_was_visible:
                self.select_panel.show()
                self.raise_floating(self.select_panel)

    def position_selection_panel(self, rect, restack=True):
        """把选中面板摆到选中范围旁边。

        restack=False 是打字路径专用：文本框长高会让选中范围变化，面板必须跟着挪，
        但重排整条浮窗链是一串 Win32 调用（实测 1.9ms/键），而层级只在浮窗的显示/
        隐藏集合变化时才真的需要重算。打字不改变哪些窗口可见，所以那一串可以省掉。
        面板从隐藏变为显示时仍然无条件重排——那一次可见集合确实变了。
        """
        if not hasattr(self, "select_panel") or not self.canvas or not self.canvas.selected_ids or rect.isNull():
            if hasattr(self, "select_panel"):
                self.select_panel.hide()
            return
        if self.canvas.board_view_active:
            rect = self.canvas.board_view.transform().mapRect(QRectF(rect))
        rect = rect.translated(QPointF(self.canvas.mapToGlobal(QPoint(0, 0))))
        was_visible = self.select_panel.isVisible()
        self.select_panel.adjustSize()
        screen = self.screen_geometry(self.canvas, self) or QApplication.primaryScreen().availableGeometry()
        x = min(screen.right() - self.select_panel.width() - 8, int(rect.right()) + 12)
        y = max(screen.top() + 8, min(screen.bottom() - self.select_panel.height() - 8, int(rect.top())))
        self.select_panel.move(max(screen.left() + 8, x), y)
        self.select_panel.show()
        self.select_panel.raise_()
        # 只在「隐藏→显示」这一次矫正 Z 序：拖动选中对象时本方法每帧都被调用，
        # 每帧重排窗口会让分层窗口反复重新合成而闪烁。
        if not was_visible:
            self.raise_floating(self.select_panel)
        else:
            self._ensure_above_canvas(self.select_panel)
        # 文字/公式面板必须压在选中面板【之上】：它是当前的操作焦点，而选中面板
        # （复制/删除那一条）是辅助。顺序反了不只是观感问题——把选中面板顶上来会
        # 顺带抢走激活，文字输入控件的键盘焦点随之丢失，键盘就再也打不出字。
        if getattr(self, "text_panel", None) is not None and self.text_panel.isVisible():
            if restack or not was_visible:
                place_under_ceiling(self.text_panel.winId(), getattr(self, "_topmost_ceiling", None))
                # 选中面板刚显示出来，可见集合变了，归属链要跟着重建。
                self.chain_floating_owners()
                self.restack_floatings()
                self._refocus_input()

    def open_selection_color(self):
        with teaching_document_operation(self, "text.formatted"):
            self.timer.stop()
            try:
                d = QColorDialog(self.canvas.pen_color, self)
                d.setWindowTitle(tr("choose_object_color"))
                d.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
                if d.exec():
                    self.canvas.pen_color = d.selectedColor()
                    self.canvas.apply_selection_color(self.canvas.pen_color)
                    self.color_preview.setStyleSheet(f"background-color: {self.canvas.pen_color.name()}; border: 1px solid white;")
                    track_event("selection_color_changed", color=self.canvas.pen_color.name(), count=len(self.canvas.selected_ids))
            finally:
                self.timer.start(self.HEARTBEAT_MS)

    @teaching_text_panel_action
    def on_selection_width_changed(self, v):
        self.canvas.pen_width = v
        self.canvas.apply_selection_width(v)
        self.select_width_label.setText(trf("width_value", value=v))
        self.label_w.setText(trf("width_value", value=v))
        track_event("selection_width_changed", width=v, count=len(self.canvas.selected_ids))

    def sync_canvas_input_mode(self):
        cv = self.canvas
        if cv is None:
            return
        passthrough = not cv.is_drawing_mode and not cv.is_roaming and not (cv.whiteboard_mode and cv._page_return_pending)
        cv.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, passthrough)
        cv._mouse_passthrough = passthrough
        cv.setCursor(Qt.CursorShape.OpenHandCursor if cv.is_roaming else Qt.CursorShape.ArrowCursor)
        set_canvas_passthrough(cv.winId(), passthrough)

    def set_drawing_mode(self, enabled):
        if enabled and not self.classisland.authorize("annotation"):
            return False
        if self.image_annotation is not None and self.image_annotation.live and enabled:
            return False
        cv = self.canvas
        if not cv:
            return
        cv.cancel_page_pen_return()
        cv._cancel_teaching_roam()
        cv._end_pan_preview()
        cv._prepare_pan_frame = False
        cv._pan_point = None
        cv._board_gesture.clear()
        cv._image_touch_navigation = False
        cv._image_first_contact = None
        if cv.is_drawing_mode == enabled:
            self.sync_canvas_input_mode()
            self.sync_icon_buttons()
            return
        operation = cv._begin_teaching_operation("mode.changed")
        if not enabled:
            cv.finish_active_ink()
            if cv.editing_text_id is not None:
                cv.end_text_edit()
            self.close_text_input()
        cv.is_drawing_mode = enabled
        cv._prepare_pan_frame = cv.is_roaming and len(cv.all_segments) >= 2048
        if enabled:
            # Mouse mode retains draw_state; resuming it is still pen re-entry.
            self.apply_current_pen_default()
        if not enabled:
            # 进入穿透模式：彻底隔离交互状态——清空选择、取消未完成图形与延迟识别，
            # 收起选择面板，避免画布在穿透态残留 HUD / 拦截输入。
            cv.selected_ids.clear()
            cv.selection_rect = None
            cv.selection_start = None
            cv.drag_start = None
            cv.drag_action = None
            cv.preview_shape = None
            cv.aid_drag = None
            cv.active_aid_id = None
            cv.cancel_pending_points()
            cv._cancel_smart_recognition(drop_pending=True)
            # 激光笔淡出定时器在穿透态无意义，停掉并清轨迹，避免穿透后空转触发全量重绘
            cv.laser_trail = []
            self._laser_fade.stop()
            self.select_panel.hide()
            self.show_only_sub(None)
        # Qt 属性切换不重建顶层 HWND，比 setWindowFlag 稳定；画布句柄保持不变，
        # 白板/批注切换不会触发 Windows 分层窗口重新合成。
        cv.show()
        self.sync_canvas_input_mode()
        self.btn_mode.setText(tr("canvas_roam" if cv.whiteboard_mode and cv.board_view_active else "mouse"))
        self._apply_mode_button_theme()
        self.apply_window_opacity()
        track_event("mode_changed", drawing_mode=enabled)
        self.bind_topmost_stack()
        if enabled and cv.draw_state == "LASER":
            # 退出穿透重新进入绘图态：激光笔仍是当前工具就必须把淡出定时器重新启动，
            # 否则轨迹在鼠标停下时不再淡出/裁剪（set_tool 因 draw_state 已是 LASER 会直接 return，
            # 不会再走 _laser_fade.start() 那条路径，激光笔的定时重绘就被永久跳过了）。
            cv.laser_trail = []
            self._laser_fade.start()
        cv._emit_teaching_result(operation, "mode.changed", cv._teaching_mode_details())

    def toggle_mode(self):
        self.set_drawing_mode(not self.canvas.is_drawing_mode)

    def toggle_orientation(self):
        self.set_orientation("landscape" if self.orientation == "portrait" else "portrait")
        track_event("orientation_changed", orientation=self.orientation)

    def _floating_anchor(self, panel_width, panel_height, gap=8, anchor=None):
        """公共浮动面板锚点计算。

        - 横版：面板挂在触发它的那个功能键【正下方】；下方放不下就整体翻到工具栏上方。
        - 竖版：面板挂在工具栏右侧，并与触发键【同高】；右侧放不下就翻到左侧。

        anchor 传入触发子菜单的按钮，用来对齐；不传（缩略图等公共浮窗）时退化为对齐
        工具栏本身。返回的 (x, y) 已经 clamp 进当前屏幕可用区。

        三个必须「翻面」而不是「clamp」的场景（clamp 会把子菜单压在主面板身上）：
        主面板贴屏幕底部时横版子菜单要往上开、贴右侧时竖版子菜单要往左开、
        以及拖动主面板到边缘的过程中实时换边。
        """
        ppt = getattr(self, "ppt", None)
        if ppt is not None and ppt.active:
            return ppt.floating_anchor(panel_width, panel_height, gap, anchor)
        screen = self.screen_geometry(self) or QApplication.primaryScreen().availableGeometry()
        # 图标模式下使用toolbar_window的几何，经典模式使用主面板几何
        if self.ui_mode == "icon" and hasattr(self, "toolbar_window") and self.toolbar_window.isVisible():
            frame = self.toolbar_window.frameGeometry()
        else:
            frame = self.frameGeometry()
        if anchor is not None and anchor.isVisible():
            spot = anchor.mapToGlobal(QPoint(0, 0))
            anchor_rect = QRectF(spot.x(), spot.y(), anchor.width(), anchor.height())
        else:
            anchor_rect = QRectF(frame.x(), frame.y(), frame.width(), frame.height())

        def fit(value, low, high):
            return max(low, min(high, value))

        if self.orientation == "landscape":
            # 水平：以触发键中心对齐子菜单中心，再收进屏幕
            x = fit(anchor_rect.center().x() - panel_width / 2.0,
                    screen.left() + 8, screen.right() - panel_width - 8)
            below = frame.bottom() + gap
            above = frame.top() - gap - panel_height
            if below + panel_height <= screen.bottom() - 4:
                y = below
            elif above >= screen.top() + 4:
                y = above                      # 主面板在屏幕下方：子菜单改在主面板上方
            else:
                y = fit(below, screen.top() + 8, screen.bottom() - panel_height - 8)
        else:
            right = frame.right() + gap
            left = frame.left() - gap - panel_width
            if right + panel_width <= screen.right() - 4:
                x = right
            elif left >= screen.left() + 4:
                x = left                       # 主面板贴右边：子菜单改开在左侧
            else:
                x = fit(right, screen.left() + 8, screen.right() - panel_width - 8)
            # 垂直：与触发键顶端齐平，长面板则整体上移到屏幕内
            y = fit(anchor_rect.top() - 6, screen.top() + 8, screen.bottom() - panel_height - 8)
        return int(x), int(y)

    # 子菜单 → 触发它的主栏按钮。横版下子菜单要开在这个按钮正下方，
    # 竖版下要与它同高；缺了这张表，所有子菜单都只能对齐面板左上角
    # （表现就是「子菜单永远跑到最左边，不在当前功能键下方」）。
    SUB_ANCHORS = {
        "draw_sub": "btn_pen", "annotate_sub": "btn_pen", "marker_sub": "btn_pen",
        "laser_sub": "btn_pen", "eraser_sub": "btn_eraser", "shape_sub": "btn_shape",
        "tools_sub": "btn_tools", "aid_sub": "btn_tools", "magnifier_sub": "btn_tools",
        "file_sub": "btn_file", "timer_sub": "btn_tools",
    }

    # 经典按钮属性名 → 图标按钮键。图标 UI 下子菜单要对齐【图标】按钮，
    # 否则锚点指向的是隐藏着的经典按钮，位置全落在窗口左上角。
    ICON_ANCHOR_KEYS = {
        "btn_pen": "pen", "btn_eraser": "eraser", "btn_select": "select",
        "btn_text": "text", "btn_shape": "shape", "btn_tools": "tools", "btn_file": "folder",
        # 设置页也要贴着触发它的那颗键开，图标模式下那颗键是图标树里的 settings。
        "btn_settings": "settings",
    }

    def anchor_for(self, button_name):
        """把「经典树上的按钮名」解析成当前 UI 模式下那颗真正可见的按钮。

        图标模式下经典树整个是隐藏的，直接返回 btn_xxx 会拿到一个 isVisible() 为假的
        控件，而 _floating_anchor 遇到不可见的锚点会退化成对齐整个主面板——表现就是
        浮窗不再贴着触发它的那颗键开。设置页和子菜单都要这个解析，所以抽出来共用。
        """
        ppt = getattr(self, "ppt", None)
        if ppt is not None and ppt.active and ppt.anchor is not None:
            return ppt.anchor
        if self.ui_mode == "icon":
            key = self.ICON_ANCHOR_KEYS.get(button_name)
            icon_btn = getattr(self, "icon_buttons", {}).get(key) if key else None
            if icon_btn is not None:
                return icon_btn
        return getattr(self, button_name, None)

    def sub_anchor_button(self, target):
        ppt = getattr(self, "ppt", None)
        if ppt is not None and ppt.active and target is ppt.ui.more_menu:
            return ppt.anchor
        for name, button_name in self.SUB_ANCHORS.items():
            if getattr(self, name, None) is target:
                return self.anchor_for(button_name)
        return None

    def set_orientation(self, orientation):
        """在竖版 / 横版工具栏之间切换：分体设计中更新工具栏窗口方向。"""
        if orientation not in ("portrait", "landscape") or orientation == self.orientation:
            return
        self._stop_submenu_animations(hide_overlay=True, snap_open=True)
        self.orientation = orientation

        # 更新工具栏窗口方向
        if hasattr(self, 'toolbar_window') and self.toolbar_window:
            self.toolbar_window.set_orientation(orientation)

        # 旧的 main_frame 布局切换逻辑保留（设置页可能还需要）
        # 先把现有条目从 toolbar_layout 全部取下，保留对象本身
        items = []
        while self.toolbar_layout.count():
            item = self.toolbar_layout.takeAt(0)
            w = item.widget()
            sub = item.layout()
            if w is not None:
                items.append(("widget", w))
            elif sub is not None:
                items.append(("layout", sub))
        # 把旧布局从 main_frame 卸下（交给一个临时 QWidget 接管，避免 Qt 警告）
        temp = QWidget()
        temp.setLayout(self.toolbar_layout)
        # 新建目标方向布局
        if orientation == "landscape":
            new_layout = QHBoxLayout(self.main_frame)
        else:
            new_layout = QVBoxLayout(self.main_frame)
        new_layout.setContentsMargins(8, 8, 8, 8)
        new_layout.setSpacing(2)
        new_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter if orientation == "landscape" else Qt.AlignmentFlag.AlignTop)
        for kind, obj in items:
            if kind == "widget":
                new_layout.addWidget(obj)
            else:
                new_layout.addLayout(obj)
        self.toolbar_layout = new_layout
        self._layout_wb_box()      # 白板控制区跟着换行/换列，否则横版下文字被压掉
        # 竖版：固定宽度、高度自适应；横版：宽度自适应、高度按内容收紧。
        # 横版原来写死 setFixedHeight(70)：白板控制区一显示就要两行按钮的高度，
        # 硬压在 70px 里会把「上页/下页/新页/黑板」的字裁掉，所以改由内容决定高度。
        self.main_frame.setMinimumHeight(0)
        self.main_frame.setMaximumHeight(16777215)       # QWIDGETSIZE_MAX
        self.main_frame.setMinimumWidth(0)
        self.main_frame.setMaximumWidth(16777215)
        if orientation == "portrait":
            self.main_frame.setFixedWidth(150)
        # 图标面板不固定宽度：它的宽度由 3 列图标决定（约 110px），套用 150 会白留一截
        self.title_label.setText(f" ⠿ {tr('app')} {APP_VERSION}")
        self._resize_to_content()                        # 内部会 clamp_into_screen 收回屏幕
        if self.menu_panel.isVisible():
            self.position_menu_panel()
        # 竖版 150 宽 ↔ 横版几百宽，尺寸变化比换 UI 模式还大，开着的设置页必须重新让位
        self.reposition_settings_panel()
        if self.auto_dock_controls:
            self._dock_main_controls()
        track_event("orientation_set", orientation=orientation)
        self.heartbeat_refresh()

    def on_color_clicked(self):
        btn = self.sender()
        color = QColor(btn.property("color_val"))
        operation = (self.canvas._begin_teaching_operation("pen.color_changed")
                     if color != self.canvas.pen_color else None)
        self.canvas.pen_color = color
        self.canvas.apply_selection_color(self.canvas.pen_color)
        self.update_button_highlight(btn); self.color_preview.setStyleSheet(f"background-color: {self.canvas.pen_color.name()}; border: 1px solid white;")
        self.refresh_annotate_badge()
        track_event("color_changed", color=self.canvas.pen_color.name())
        self.canvas._emit_teaching_result(operation, "pen.color_changed", {"color": self.canvas.pen_color.name()})

    def on_nib_angle_changed(self, v):
        self.canvas.calligraphy_angle = int(v)
        self.nib_label.setText(trf("nib_angle_value", value=int(v)))
        track_event("nib_angle_changed", angle=int(v))

    def on_pen_slider_changed(self, v):
        operation = (self.canvas._begin_teaching_operation("pen.width_changed")
                     if v != self.canvas.pen_width else None)
        self.canvas.pen_width = v
        self.canvas.apply_selection_width(v)
        self.label_w.setText(trf("width_value", value=v))
        track_event("pen_width_changed", width=v)
        self.canvas._emit_teaching_result(operation, "pen.width_changed", {"width": self.canvas.pen_width})
    def on_eraser_slider_changed(self, v):
        operation = (self.canvas._begin_teaching_operation("eraser.size_changed")
                     if v != self.canvas.eraser_size else None)
        try:
            self.canvas.eraser_size = v
            self.e_label.setText(trf("sensitivity_value", value=v))
            track_event("eraser_size_changed", size=v)
            self.canvas._emit_teaching_result(operation, "eraser.size_changed", {"size": v})
        finally:
            self.canvas._discard_teaching_operation(operation)
    def set_eraser_type(self, t):
        operation = (self.canvas._begin_teaching_operation("eraser.type_changed")
                     if t != self.canvas.eraser_type and t in ("CIRCLE", "STROKE") else None)
        try:
            self.canvas.eraser_type = t
            self.btn_circ.setObjectName("ActiveTool" if t == "CIRCLE" else "")
            self.btn_stroke.setObjectName("ActiveTool" if t == "STROKE" else "")
            self.btn_circ.setStyle(self.btn_circ.style())
            self.btn_stroke.setStyle(self.btn_stroke.style())
            track_event("eraser_type_changed", eraser_type=t)
            self.canvas._emit_teaching_result(operation, "eraser.type_changed", {"eraser_type": t})
        finally:
            self.canvas._discard_teaching_operation(operation)

    def update_button_highlight(self, active_btn):
        for btn in self.color_buttons:
            c = btn.styleSheet().split("border:")[0]
            btn.setStyleSheet(c + (f"border: 2px solid {self.theme['accent']};" if btn == active_btn else "border: 1px solid #777;"))

    def open_custom_color(self):
        operation = self.canvas._begin_teaching_operation("pen.color_changed")
        before = QColor(self.canvas.pen_color)
        outcome = "cancelled"
        self.timer.stop()
        try:
            d = QColorDialog(self.canvas.pen_color, self)
            d.setWindowTitle(tr("choose_custom_color"))
            d.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
            d.setOption(QColorDialog.ColorDialogOption.ShowAlphaChannel, False)
            if d.exec():
                self.canvas.pen_color = d.selectedColor()
                self.canvas.apply_selection_color(self.canvas.pen_color)
                self.update_button_highlight(self.color_buttons[-1])
                self.color_preview.setStyleSheet(f"background-color: {self.canvas.pen_color.name()}; border: 1px solid white;")
                self.refresh_annotate_badge()
                track_event("custom_color_changed", color=self.canvas.pen_color.name())
                if self.canvas.pen_color != before:
                    outcome = "success"
        finally:
            self.timer.start(self.HEARTBEAT_MS)
        self.canvas._emit_teaching_result(operation, "pen.color_changed",
                                          {"color": self.canvas.pen_color.name()}, outcome=outcome)

    def undo(self):
        if self.classisland.authorize("annotation"):
            self.canvas.undo()

    def redo(self):
        if self.classisland.authorize("annotation"):
            self.canvas.redo()

    def update_history_ui(self):
        if not self.canvas or not hasattr(self, "btn_undo"):
            return
        self.btn_undo.setEnabled(bool(self.canvas.undo_stack))
        self.btn_redo.setEnabled(bool(self.canvas.redo_stack))
        self.sync_icon_buttons()      # 可用性变了，图标树跟上

    def remove_image_background(self):
        if not self.classisland.authorize('annotation'):
            return False
        media = self.image_annotation
        return media.remove_background() if media is not None else False

    def clear(self):
        if not self.classisland.authorize("annotation"):
            return
        if self.image_annotation is not None and self.image_annotation.live:
            return
        self.canvas.finish_active_ink()
        images = () if self.canvas.preserve_original_images else self.canvas.image_items
        count = sum(len(items) for items in (self.canvas.all_segments, self.canvas.text_items,
                                            self.canvas.shape_items, images))
        if not count:
            return
        with teaching_document_operation(self, "history.cleared") as (events, operation):
            with events.suppress() if events is not None else contextlib.nullcontext():
                self.canvas._cancel_smart_recognition(drop_pending=True)
                self.canvas.push_undo()
                self.canvas.dash_chain = None
                self.canvas.all_segments = []
                self.canvas.text_items = []
                self.canvas.shape_items = []
                if not self.canvas.preserve_original_images:
                    self.canvas.image_items = []
                self.canvas.selected_ids.clear()
                self.canvas.update()
                if self.canvas.whiteboard_mode:
                    self.canvas.save_current_page()
                self.select_panel.hide()
                track_event("clear")
            if events is not None:
                events.emit_result(operation, "history.cleared", "success", {"removed": count})

    def bind_topmost_stack(self):
        """Keep the control panel and floating tools above the fullscreen canvas.

        Canvas and panel are both topmost Tool windows. Windows only guarantees
        that an *owned* window stays above its owner, so every panel HWND is
        bound to the canvas via GWLP_HWNDPARENT. Owner rebind runs only when a
        winId changes.

        每拍心跳做的事：读一遍置顶层的真实 Z 序，对照期望顺序（见 enforce_topmost_order
        上方的说明），顺序对就一个 SetWindowPos 都不调；错了才把整条链重排到天花板
        （ClassIsland 最低的可见窗口）正下方。以前每拍无条件推一轮 SetWindowPos，
        白板模式下不透明的全屏画布每 500ms 被重合成一次，主面板跟着闪；同时画布被推到
        置顶层最顶端、压住 ClassIsland 的课表条，和它的置顶复查互相打架。

        画布和主面板永远在 ClassIsland 之下、在其他一切置顶窗口（精灵球、悬浮窗、任务
        栏）之上。ClassIsland 不在时天花板就是置顶层顶端。
        """
        if not self.canvas or getattr(self, "_grabbing", False):
            return
        # 后台状态下什么都不显示。进后台前 set_drawing_mode(False) 会排几个延迟重绑
        # （最晚 540ms），那些回调在 hide() 之后才到，下面的 self.show() 会把主面板拉回来。
        lifecycle = getattr(self, "lifecycle", None)
        if lifecycle is not None and lifecycle.state in (LifecycleState.HIDDEN, LifecycleState.QUITTING):
            return
        try:
            floatings = self.floating_stack()
            owner = int(self.canvas.winId())
            self.sync_canvas_input_mode()
            panel_hwnd = int(self.winId())
            floating_hwnds = tuple(int(w.winId()) for w in canvas_owned_windows(self, floatings))
            key = (owner, panel_hwnd) + floating_hwnds
            if key != getattr(self, "_bound_key", None):
                set_window_owner(panel_hwnd, owner)
                self.chain_floating_owners()
                # 每个句柄都按工具窗处理：Qt 的 Tool 标志在窗口重建后会丢，
                # 丢了的那扇就会自己占一个任务栏图标。
                for hwnd in (owner, panel_hwnd) + floating_hwnds:
                    mark_tool_window(hwnd)
                    disable_touch_gestures(hwnd)
                self._bound_key = key
            # ControlPanel is only an invisible state/owner host now. Showing
            # its 1x1 frameless body creates a stray startup speck and can also
            # resurrect it after a delayed owner rebind.
            # 期望顺序：floating_stack()（文字 → 选中 → 子菜单 → … → 主面板）再加画布垫底。
            # 链内彼此的高低由 chain_floating_owners 写进归属关系，这里的重排只在审计
            # 发现「画布不在天花板之下」「有外来窗口插在链和画布之间」「链序被点击打乱」
            # 时发生。
            chain = [int(w.winId()) for w in self.floating_stack()] + [owner]
            _changed, ceiling, _unreachable = enforce_topmost_order(
                chain, ignore=self._unreachable_topmost)
            self._topmost_ceiling = ceiling
            self._raise_tooltip(chain[0], ceiling)
            self._topmost_state = key
            self._topmost_error = None
        except Exception:
            self._bound_key = None  # retry cleanly on the next heartbeat
            self._topmost_state = None
            if not getattr(self, "_topmost_error", False):
                self._topmost_error = True
                LOGGER.exception("窗口层级更新失败")

    # --- 设置页 ---
    def begin_usage_session(self):
        """Called exactly once by normal startup; smoke and construction do not count."""
        if not self.runtime_context.usage_tracking:
            return
        if self._notice_session_started:
            return
        self._notice_session_started = True
        self.notice_state, self._notice_visible = begin_notice_session(self.notice_state, APP_VERSION)
        self.save_settings()

    def dismiss_release_notice(self):
        self._notice_visible = False
        if getattr(self, "release_notice", None) is not None:
            self.release_notice.hide()

    def set_pen_defaults_enabled(self, enabled):
        previous = self.pen_defaults_enabled
        operation = self.canvas._begin_teaching_operation("pen.defaults_changed") if bool(enabled) != previous else None
        try:
            self.pen_defaults_enabled = bool(enabled)
            if enabled and self.canvas.draw_state in ("PEN", "MARKER", "LASER"):
                self.canvas.finish_active_ink()
                self.apply_current_pen_default()
            self.save_settings()
            self.canvas._emit_teaching_result(operation, "pen.defaults_changed", {"enabled": self.pen_defaults_enabled})
        finally:
            self.canvas._discard_teaching_operation(operation)

    def save_pen_default(self, key, preset):
        operation = self.canvas._begin_teaching_operation("pen.default_saved")
        try:
            updated = dict(self.pen_defaults)
            updated[key] = preset
            self.pen_defaults = normalize_presets(updated, PEN_STYLES, PEN_STYLE_OPTIONS)
            self.save_settings()
            marker = getattr(self, "_last_settings_write", None)
            persisted = (marker is not None and marker[0] == CONFIG_FILE and
                         marker[1].get("pen_defaults") == self.pen_defaults and os.path.isfile(CONFIG_FILE))
            self.canvas._emit_teaching_result(operation, "pen.default_saved", {"key": key},
                                             outcome="success" if persisted else "failed")
        finally:
            self.canvas._discard_teaching_operation(operation)

    def apply_current_pen_default(self):
        cv = self.canvas
        if not self.pen_defaults_enabled or cv.draw_state not in ("PEN", "MARKER", "LASER"):
            return
        key = cv.pen_style if cv.draw_state == "PEN" else cv.draw_state.lower()
        apply_preset(cv, key, self.pen_defaults[key], pen_styles=PEN_STYLES, style_options=PEN_STYLE_OPTIONS)
        for slider, value in ((self.pen_slider, cv.pen_width), (self.nib_slider, cv.calligraphy_angle),
                              (self.marker_width_slider, cv.marker_width),
                              (self.marker_alpha_slider, round(cv.marker_alpha * 100 / 255)),
                              (self.laser_width_slider, cv.laser_width)):
            slider.blockSignals(True)
            slider.setValue(int(value))
            slider.blockSignals(False)
        self.marker_alpha_label.setText(trf("opacity_value", value=self.marker_alpha_slider.value()))
        self.marker_width_label.setText(trf("width_value", value=cv.marker_width))
        self.update_pen_style_controls()
        self.sync_settings_ui()

    def set_whiteboard_auto_pen(self, enabled):
        self.whiteboard_auto_pen = bool(enabled)
        if not enabled and self.canvas:
            self.canvas.cancel_page_pen_return()
        self.save_settings()

    def open_settings_panel(self):
        """打开设置面板（懒建）。"""
        if not self.classisland.authorize("settings"):
            return
        self.show_only_sub(None)
        self._stop_menu_close_animation(hide_overlay=True)
        if self.settings_panel is None:
            self.build_settings_panel()
        self.sync_settings_panel()
        panel = self.settings_panel
        # Keep navigation stable while switching between short and long pages.
        # 记下「不受限时想要多高」。重新摆位时不能拿 panel.height() 再算一遍：那时
        # 窗口可能已经被上一次让位压矮了，再算就只会更矮，越摆越小收不回来。
        self._settings_want_height = 760
        self.place_settings_panel()
        panel.show()
        self.apply_window_opacity()      # 新建的窗口要立刻套上当前透明度
        self.raise_floating(panel)
        self.heartbeat_refresh()
        track_event("settings_opened")
        self.maybe_show_teaching_context_hint("interface.settings")

    def place_settings_panel(self):
        """Keep a readable settings window, avoiding toolbars only at full size."""
        from popup_placement import centered_geometry
        panel = getattr(self, "settings_panel", None)
        if panel is None:
            return
        screen = self.screen_geometry(self) or QApplication.primaryScreen().availableGeometry()
        margin = min(24, max(0, min(screen.width(), screen.height()) // 20))
        area = screen.adjusted(margin, margin, -margin, -margin)
        wanted = QSize(840, int(getattr(self, "_settings_want_height", 760)))
        size = wanted.boundedTo(area.size())
        self._settings_want_width = wanted.width()
        # Decide navigation from the window's actual space, not physical pixels.
        self.settings_navigation.set_compact(size.width() < 800)
        panel.setMaximumHeight(area.height())
        panel.setFixedWidth(size.width())
        toolbar = getattr(self, "toolbar_window", None)
        obstacles = [window.frameGeometry() for window in (
            toolbar if toolbar is not None and toolbar.isVisible() else self,
            getattr(self, "logo_window", None),
        ) if window is not None and window.isVisible()]
        ppt = getattr(self, "ppt", None)
        if ppt is not None:
            obstacles.extend(window.frameGeometry() for window in ppt.layer_windows if window.isVisible())
        # Settings are already above the main panels in floating_stack(). When
        # no full-size clear slot exists, retain the reading area and that order;
        # never reduce the whole page to the old 240px submenu fallback.
        geometry = centered_geometry(size, area, obstacles, minimum=size,
            previous=panel.geometry() if panel.isVisible() else None)
        panel.setGeometry(geometry)

    def reposition_settings_panel(self):
        """Refit for display/layout changes while preserving a safe user position."""
        panel = getattr(self, "settings_panel", None)
        if panel is not None and panel.isVisible():
            self.place_settings_panel()

    def set_auto_dock_controls(self, enabled, *, persist=True):
        self.auto_dock_controls = enabled if isinstance(enabled, bool) else True
        if self.auto_dock_controls:
            self._dock_main_controls()
        if getattr(self, "auto_dock_checkbox", None) is not None:
            blocked = self.auto_dock_checkbox.blockSignals(True)
            self.auto_dock_checkbox.setChecked(self.auto_dock_controls)
            self.auto_dock_checkbox.blockSignals(blocked)
        if persist:
            self.save_settings()

    def set_auto_dock_edge(self, edge, *, persist=True):
        self.auto_dock_edge = edge if edge in ("left", "right") else "left"
        combo = getattr(self, "auto_dock_edge_combo", None)
        if combo is not None:
            blocked = combo.blockSignals(True)
            combo.setCurrentIndex(combo.findData(self.auto_dock_edge))
            combo.blockSignals(blocked)
        if self.auto_dock_controls:
            self._dock_main_controls()
        if persist:
            self.save_settings()

    def set_toolbar_layout(self, value, *, persist=True):
        from toolbar_layout import normalize_layout
        self.toolbar_button_layout = normalize_layout(value)
        self.sync_icon_buttons()
        self._sync_split_geometry()
        self.reposition_settings_panel()
        if persist:
            self.save_settings()

    def open_toolbar_editor(self):
        from toolbar_layout import ToolbarLayoutEditor
        from PyQt6.QtWidgets import QDialog
        dialog = ToolbarLayoutEditor(self.toolbar_button_layout,
                                     self.ICON_ACTIONS + self.ICON_WB_ACTIONS,
                                     self.theme, tr, self.settings_panel or self)
        self.lifecycle.register_teaching_window(dialog)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.set_toolbar_layout(dialog.value())
        finally:
            self.lifecycle.unregister_tool_window(dialog)
            dialog.deleteLater()

    def build_settings_panel(self):
        """按分类构造独立设置页；现有控件继续共用原来的状态与保存入口。"""
        from wrapping_controls import WrappingButton as QPushButton, WrappingCheckBox as QCheckBox
        from settings_navigation import SettingsNavigation
        self.settings_panel, layout = self._make_tool_window(tr("settings"))
        self.settings_panel.setObjectName('SettingsWindow')
        navigation = SettingsNavigation(tr, self.settings_panel, groups=tuple(
            tr(key) for key in ("settings_group_interface", "settings_group_writing",
                               "settings_group_classroom", "settings_group_system")))
        self.settings_navigation = navigation
        scroll, inner = navigation.scroll, navigation.content
        self.settings_scroll = scroll
        form = navigation.add_page("general", tr("settings_general"), tr("settings_group_interface"))

        def page(key, title_key, group_key):
            nonlocal form
            form = navigation.add_page(key, tr(title_key), tr(group_key))

        def hint(text):
            label = QLabel(text)
            label.setObjectName("SettingsHint")
            label.setWordWrap(True)
            form.addWidget(label)
            return label

        self.btn_feedback = QPushButton(tr("feedback"))
        self.btn_feedback.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("https://forms.cloud.microsoft/r/5i4Sj4wuH2")))
        form.addWidget(self.btn_feedback)

        self.release_notice = ReleaseNoticeCard(
            tr("release_notice_title"), tr("release_notice_message"),
            theme_name=self.theme_name, close_text=tr("close"))
        self.release_notice.dismissed.connect(self.dismiss_release_notice)
        self.release_notice.setVisible(self._notice_visible)
        form.addWidget(self.release_notice)

        # ---------- 外观 ----------
        language_label = QLabel(tr("interface_language"))
        form.addWidget(language_label)
        self.language_combo = QComboBox()
        self.language_combo.setAccessibleName(tr("interface_language"))
        self.language_combo.addItem(tr("language_system"), "auto")
        for code, name in LANGUAGE_NAMES.items():
            self.language_combo.addItem(name, code)
        self.language_combo.setCurrentIndex(self.language_combo.findData(self.language))
        language_label.setBuddy(self.language_combo)
        self.language_combo.currentIndexChanged.connect(
            lambda _index: self.set_language_preference(self.language_combo.currentData()))
        form.addWidget(self.language_combo)
        self.ui_scale_value_label = QLabel(trf("ui_scale_value", value=self.ui_scale_percent))
        form.addWidget(self.ui_scale_value_label)
        self.ui_scale_slider = QSlider(Qt.Orientation.Horizontal)
        self.ui_scale_slider.setRange(SCALE_MIN, SCALE_MAX)
        self.ui_scale_slider.setValue(self.ui_scale_percent)
        self.ui_scale_slider.setAccessibleName(self.ui_scale_value_label.text())
        self.ui_scale_value_label.setBuddy(self.ui_scale_slider)
        self.ui_scale_slider.valueChanged.connect(self.set_ui_scale)
        form.addWidget(self.ui_scale_slider)
        self.interface_restart_hint = hint(tr("interface_restart_hint"))
        page("appearance", "settings_appearance", "settings_group_interface")
        form.addWidget(self.btn_theme)          # 主题按钮从主栏搬到这里
        self.btn_theme.show()
        self.color_scheme_label = QLabel(tr("color_scheme"))
        form.addWidget(self.color_scheme_label)
        self.color_scheme_combo = QComboBox()
        self.color_scheme_combo.setAccessibleName(tr("color_scheme"))
        for scheme, label_key in self.COLOR_SCHEMES.items():
            self.color_scheme_combo.addItem(tr(label_key), scheme)
        self.color_scheme_combo.setCurrentIndex(self.color_scheme_combo.findData(self.color_scheme))
        self.color_scheme_label.setBuddy(self.color_scheme_combo)
        self.color_scheme_combo.currentIndexChanged.connect(
            lambda _index: self.set_color_scheme(self.color_scheme_combo.currentData()))
        form.addWidget(self.color_scheme_combo)
        self.btn_color_new = QPushButton(tr("custom_scheme_new"))
        self.btn_color_new.clicked.connect(lambda: self.edit_custom_color_scheme(new=True))
        form.addWidget(self.btn_color_new)
        color_row = QHBoxLayout()
        self.btn_color_edit = QPushButton(tr("custom_scheme_edit"))
        self.btn_color_edit.clicked.connect(lambda: self.edit_custom_color_scheme())
        self.btn_color_delete = QPushButton(tr("custom_scheme_delete"))
        self.btn_color_delete.clicked.connect(lambda: self.delete_custom_color_scheme(self.color_scheme))
        color_row.addWidget(self.btn_color_edit)
        color_row.addWidget(self.btn_color_delete)
        form.addLayout(color_row)

        # UI模式统一为图标式，不再提供切换选项

        self.opacity_value_label = QLabel(trf("opacity_value", value=self.ui_opacity))
        form.addWidget(self.opacity_value_label)
        self.ui_opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.ui_opacity_slider.setRange(self.OPACITY_MIN, self.OPACITY_MAX)
        self.ui_opacity_slider.setValue(self.ui_opacity)
        self.ui_opacity_slider.valueChanged.connect(self.set_ui_opacity)
        form.addWidget(self.ui_opacity_slider)

        from toolbar_materials import MaterialSettings
        self.material_settings = MaterialSettings(inner)
        self.material_settings.sync(self.toolbar_material, self.theme, self.ui_opacity/100)
        self.material_settings.changed.connect(self.set_toolbar_material)
        form.addWidget(self.material_settings)

        self.submenu_animation_checkbox = QCheckBox(tr("submenu_animations"))
        self.submenu_animation_checkbox.setChecked(self.submenu_animations_enabled)
        self.submenu_animation_checkbox.toggled.connect(self.set_submenu_animations_enabled)
        form.addWidget(self.submenu_animation_checkbox)

        self.radius_value_label = QLabel(trf("radius_value", value=self.ui_radius))
        form.addWidget(self.radius_value_label)
        self.ui_radius_slider = QSlider(Qt.Orientation.Horizontal)
        self.ui_radius_slider.setRange(self.RADIUS_MIN, self.RADIUS_MAX)
        self.ui_radius_slider.setValue(self.ui_radius)
        self.ui_radius_slider.valueChanged.connect(self.set_ui_radius)
        form.addWidget(self.ui_radius_slider)

        # ---------- 主面板 ----------
        page("toolbar", "settings_panel_group", "settings_group_interface")
        orient_row = QHBoxLayout(); orient_row.setSpacing(3)
        self.btn_orient_portrait = QPushButton(tr("orient_portrait"))
        self.btn_orient_portrait.clicked.connect(lambda: self._set_orientation_from_settings("portrait"))
        self.btn_orient_landscape = QPushButton(tr("orient_landscape"))
        self.btn_orient_landscape.clicked.connect(lambda: self._set_orientation_from_settings("landscape"))
        orient_row.addWidget(self.btn_orient_portrait)
        orient_row.addWidget(self.btn_orient_landscape)
        form.addLayout(orient_row)
        self.auto_dock_checkbox = QCheckBox(tr("auto_dock_controls"))
        self.auto_dock_checkbox.setChecked(self.auto_dock_controls)
        self.auto_dock_checkbox.toggled.connect(self.set_auto_dock_controls)
        form.addWidget(self.auto_dock_checkbox)
        dock_side_row = QHBoxLayout()
        self.auto_dock_edge_label = QLabel(tr("auto_dock_side"))
        self.auto_dock_edge_combo = QComboBox()
        self.auto_dock_edge_combo.addItem(tr("auto_dock_left"), "left")
        self.auto_dock_edge_combo.addItem(tr("auto_dock_right"), "right")
        self.auto_dock_edge_combo.setCurrentIndex(self.auto_dock_edge_combo.findData(self.auto_dock_edge))
        self.auto_dock_edge_combo.currentIndexChanged.connect(
            lambda index: self.set_auto_dock_edge(self.auto_dock_edge_combo.itemData(index)))
        dock_side_row.addWidget(self.auto_dock_edge_label)
        dock_side_row.addWidget(self.auto_dock_edge_combo, 1)
        form.addLayout(dock_side_row)
        self.btn_toolbar_editor = QPushButton(tr('toolbar_editor_title'))
        self.btn_toolbar_editor.clicked.connect(self.open_toolbar_editor)
        form.addWidget(self.btn_toolbar_editor)

        page("canvas", "canvas_navigation", "settings_group_writing")
        self.infinite_checkbox = QCheckBox(tr("canvas_infinite"))
        self.infinite_checkbox.setChecked(self.infinite_whiteboard)
        self.infinite_checkbox.toggled.connect(self.set_infinite_whiteboard)
        form.addWidget(self.infinite_checkbox)
        self.btn_view_home = QPushButton(tr("canvas_home"))
        self.btn_view_home.clicked.connect(lambda: self.canvas.reset_board_view())
        form.addWidget(self.btn_view_home)
        self.btn_view_fit = QPushButton(tr("canvas_fit_all"))
        self.btn_view_fit.clicked.connect(lambda: self.canvas.fit_board_view())
        form.addWidget(self.btn_view_fit)

        # ---------- 绘制 ----------
        page("drawing", "settings_drawing", "settings_group_writing")
        self.auto_pen_checkbox = QCheckBox(tr("page_pen_return"))
        self.auto_pen_checkbox.setChecked(self.whiteboard_auto_pen)
        self.auto_pen_checkbox.toggled.connect(self.set_whiteboard_auto_pen)
        form.addWidget(self.auto_pen_checkbox)
        self.btn_settings_smart = QPushButton(tr("smart_shapes_on"))
        self.btn_settings_smart.clicked.connect(self.toggle_smart_shapes)
        form.addWidget(self.btn_settings_smart)
        self.btn_settings_multitouch = QPushButton(tr("multitouch_on"))
        self.btn_settings_multitouch.clicked.connect(self.toggle_multitouch)
        form.addWidget(self.btn_settings_multitouch)
        self.btn_settings_speed_width = QPushButton(tr("speed_width_on"))
        self.btn_settings_speed_width.clicked.connect(self.toggle_speed_width)
        form.addWidget(self.btn_settings_speed_width)
        page("palm_eraser", "settings_palm_eraser", "settings_group_writing")
        from palm_eraser_settings import PalmEraserSettings
        self.palm_eraser_settings = PalmEraserSettings(inner)
        self.palm_eraser_settings.set_preferences(self.canvas.palm_eraser.preferences)
        self.palm_eraser_settings.apply_theme(self.theme)
        self.palm_eraser_settings.changed.connect(self.set_palm_eraser_preferences)
        form.addWidget(self.palm_eraser_settings)
        page("pens", "settings_pen_defaults", "settings_group_writing")
        self.pen_defaults_checkbox = QCheckBox(tr("pen_defaults_enabled"))
        self.pen_defaults_checkbox.setChecked(self.pen_defaults_enabled)
        self.pen_defaults_checkbox.toggled.connect(self.set_pen_defaults_enabled)
        form.addWidget(self.pen_defaults_checkbox)
        self.pen_defaults_editor = PenDefaultsEditor(
            PEN_STYLES, PEN_STYLE_OPTIONS, self.pen_defaults, self.canvas, translate=tr)
        self.pen_defaults_editor.preset_saved.connect(self.save_pen_default)
        self.pen_defaults_editor.current_captured.connect(self.save_pen_default)
        form.addWidget(self.pen_defaults_editor)

        page("storage", "data_health", "settings_group_system")
        self.data_health_label = QLabel(self.health_banner.summary())
        self.data_health_label.setWordWrap(True)
        self.data_health_label.setAccessibleName(self.health_banner.summary())
        form.addWidget(self.data_health_label)
        for key, callback in (("data_health_retry", self.retry_data_storage),
                              ("diagnostics_clear", self.clear_diagnostic_logs),
                              ("diagnostics_support", self.export_diagnostic_support),
                              ("class_profiles", self.open_classroom_profiles)):
            button = QPushButton(tr(key))
            button.setAccessibleName(tr(key))
            button.clicked.connect(callback)
            form.addWidget(button)
        hint(tr("diagnostics_policy"))

        page("protection", "settings_protection", "settings_group_system")
        form.addWidget(self.software_guard.create_widget(inner))
        page("classisland", "settings_classisland", "settings_group_classroom")
        form.addWidget(self.automation.settings_widget(inner))
        form.addWidget(self.classisland.create_widget(inner))
        page("handwriting", "settings_handwriting", "settings_group_writing")
        from handwriting_component_ui import HandwritingComponentWidget
        self.handwriting_settings_widget = HandwritingComponentWidget(self, inner)
        form.addWidget(self.handwriting_settings_widget)

        page("document", "settings_document", "settings_group_classroom")
        self.document_preferences = DocumentPreferences(self)
        form.addWidget(self.document_preferences)
        self.never_prompt_recovery_checkbox = QCheckBox(tr("never_prompt_autosave_recovery"))
        self.never_prompt_recovery_checkbox.setChecked(self.never_prompt_autosave_recovery)
        self.never_prompt_recovery_checkbox.toggled.connect(self.set_never_prompt_autosave_recovery)
        form.addWidget(self.never_prompt_recovery_checkbox)
        hint(tr("never_prompt_autosave_recovery_hint"))

        # ---------- 计算器 ----------
        page("calculator", "calculator_settings", "settings_group_writing")
        self.calculator_history_retention_label = QLabel(tr("calculator_history_retention"))
        form.addWidget(self.calculator_history_retention_label)
        self.calculator_history_retention_combo = QComboBox()
        for key, value in (("calculator_retention_session", "session"),
                           ("calculator_retention_1d", "1d"),
                           ("calculator_retention_7d", "7d"),
                           ("calculator_retention_30d", "30d"),
                           ("calculator_retention_forever", "forever")):
            self.calculator_history_retention_combo.addItem(tr(key), value)
        self.calculator_history_retention_combo.setCurrentIndex(
            self.calculator_history_retention_combo.findData(self.calculator_history_retention))
        self.calculator_history_retention_combo.currentIndexChanged.connect(
            lambda _index: self.set_calculator_history_retention(
                self.calculator_history_retention_combo.currentData()))
        form.addWidget(self.calculator_history_retention_combo)

        # ---------- 系统 ----------
        page("startup", "settings_startup", "settings_group_system")
        self.btn_autostart = QPushButton(tr("autostart_off"))
        self.btn_autostart.clicked.connect(self.toggle_autostart)
        form.addWidget(self.btn_autostart)

        page("updates", "settings_updates", "settings_group_system")
        self.btn_update_toggle = QPushButton(tr("update_check_off"))
        self.btn_update_toggle.clicked.connect(self.toggle_update_check)
        form.addWidget(self.btn_update_toggle)
        self.update_channel_combo = QComboBox()
        self.update_channel_combo.addItem(tr("update_channel_stable"), "stable")
        self.update_channel_combo.addItem(tr("update_channel_preview"), "preview")
        self.update_channel_combo.currentIndexChanged.connect(self.set_update_channel)
        form.addWidget(self.update_channel_combo)
        self.update_source_combo = QComboBox()
        self.update_source_combo.addItem(tr("update_source_github"), "github")
        self.update_source_combo.addItem(tr("update_source_gitcode"), "gitcode")
        self.update_source_combo.setAccessibleName(tr("update_source"))
        self.update_source_combo.currentIndexChanged.connect(self.set_update_source)
        form.addWidget(self.update_source_combo)
        self.btn_check_update = QPushButton(tr("check_update_now"))
        self.btn_check_update.clicked.connect(self.check_for_updates)
        form.addWidget(self.btn_check_update)
        self.btn_update_history = QPushButton(tr("update_history"))
        self.btn_update_history.clicked.connect(self.open_update_history)
        form.addWidget(self.btn_update_history)
        self.btn_download_update = QPushButton(tr("update_download"))
        self.btn_download_update.clicked.connect(self.download_pending_update)
        self.btn_download_update.setEnabled(bool(self._pending_update_release))
        form.addWidget(self.btn_download_update)
        self.update_progress_bar = QProgressBar()
        self.update_progress_bar.setRange(0, 100)
        self.update_progress_bar.setVisible(False)
        form.addWidget(self.update_progress_bar)
        self.btn_cancel_update = QPushButton(tr("update_cancel_download"))
        self.btn_cancel_update.setVisible(False)
        self.btn_cancel_update.clicked.connect(self.cancel_update_download)
        form.addWidget(self.btn_cancel_update)
        self.update_status_label = QLabel(getattr(self, "_update_status_text", ""))
        self.update_status_label.setObjectName("SettingsHint")
        self.update_status_label.setWordWrap(True)
        self.update_status_label.setTextFormat(Qt.TextFormat.PlainText)
        form.addWidget(self.update_status_label)
        self.update_notes_section = ReleaseNotesSection(self._release_notes)
        form.addWidget(self.update_notes_section)
        self._sync_release_notes()
        if getattr(self, "_update_download_active", False):
            self._on_update_progress(*getattr(self, "_update_download_progress", (0, 0)))

        # ---------- 关于 ----------
        page("about", "settings_about", "settings_group_system")
        about = QLabel(trf("about_version", value=APP_VERSION))
        about.setWordWrap(True)
        form.addWidget(about)

        # A bottom stretch keeps short pages at the top without clamping their
        # height to an unwrapped size hint when a translated label wraps.
        for settings_page in navigation.pages.values():
            settings_page.layout().addStretch(1)
        navigation.select_page("general")
        layout.addWidget(navigation)
        # A long hint/monitor/model name must wrap rather than enlarge the whole
        # settings window. Fit the reading area in logical screen coordinates.
        for label in inner.findChildren(QLabel):
            label.setWordWrap(True)
            label.setMinimumWidth(0)
        for combo in inner.findChildren(QComboBox):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(10)
            combo.setMinimumWidth(0)
        from PyQt6.QtWidgets import QLayout
        layout.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        scroll.setMinimumWidth(0)
        inner.setMinimumWidth(0)
        self._settings_want_width = 840
        self.settings_panel.setMinimumWidth(280)
        self._apply_color_scheme_controls()
        apply_theme_stylesheet(self.settings_panel, self.styleSheet())

    @interface_action('settings.orientation_changed')
    def _set_orientation_from_settings(self, orientation):
        self.set_orientation(orientation)
        self.sync_settings_panel()
        self.save_settings()

    def sync_settings_panel(self):
        """把当前真实状态投影到设置页控件上（设置页是视图，不是状态所有者）。

        用 getattr 取 settings_panel：本方法会被 set_ui_radius/set_ui_opacity 调用，
        而那两个在构造期（属性还没赋上时）也可能被调到。
        """
        if getattr(self, "settings_panel", None) is None:
            return
        cv = self.canvas

        def mark(button, active):
            want = "ActiveTool" if active else ""
            if button.objectName() != want:
                button.setObjectName(want)
                button.setStyle(button.style())

        if cv is not None:
            self.palm_eraser_settings.set_preferences(cv.palm_eraser.preferences)
        self.release_notice.set_theme(self.theme_name)
        self.release_notice.setVisible(self._notice_visible)
        blocked = self.language_combo.blockSignals(True)
        self.language_combo.setCurrentIndex(self.language_combo.findData(self.language))
        self.language_combo.blockSignals(blocked)
        blocked = self.never_prompt_recovery_checkbox.blockSignals(True)
        self.never_prompt_recovery_checkbox.setChecked(self.never_prompt_autosave_recovery)
        self.never_prompt_recovery_checkbox.blockSignals(blocked)
        blocked = self.color_scheme_combo.blockSignals(True)
        self.color_scheme_combo.clear()
        for scheme, key in self.COLOR_SCHEMES.items():
            self.color_scheme_combo.addItem(tr(key), scheme)
        for scheme, preset in self.custom_color_schemes.items():
            self.color_scheme_combo.addItem(preset["name"], scheme)
        is_custom = self.color_scheme in self.custom_color_schemes
        self.btn_color_edit.setEnabled(is_custom)
        self.btn_color_delete.setEnabled(is_custom)
        self.color_scheme_combo.setCurrentIndex(self.color_scheme_combo.findData(self.color_scheme))
        self.color_scheme_combo.blockSignals(blocked)
        self.infinite_checkbox.blockSignals(True)
        self.infinite_checkbox.setChecked(self.infinite_whiteboard)
        self.infinite_checkbox.blockSignals(False)
        self.btn_view_home.setEnabled(bool(self.canvas and self.canvas.board_view_active))
        self.btn_view_fit.setEnabled(bool(self.canvas and self.canvas.board_view_active))
        self.auto_pen_checkbox.blockSignals(True)
        self.auto_pen_checkbox.setChecked(self.whiteboard_auto_pen)
        self.auto_pen_checkbox.blockSignals(False)
        self.pen_defaults_checkbox.blockSignals(True)
        self.pen_defaults_checkbox.setChecked(self.pen_defaults_enabled)
        self.pen_defaults_checkbox.blockSignals(False)
        blocked = self.submenu_animation_checkbox.blockSignals(True)
        self.submenu_animation_checkbox.setChecked(self.submenu_animations_enabled)
        self.submenu_animation_checkbox.blockSignals(blocked)
        if hasattr(self, "calculator_history_retention_combo"):
            blocked = self.calculator_history_retention_combo.blockSignals(True)
            self.calculator_history_retention_combo.setCurrentIndex(
                self.calculator_history_retention_combo.findData(self.calculator_history_retention))
            self.calculator_history_retention_combo.blockSignals(blocked)
        # UI模式已统一为图标式，不再需要同步UI模式按钮状态
        mark(self.btn_orient_portrait, self.orientation == "portrait")
        mark(self.btn_orient_landscape, self.orientation == "landscape")
        if hasattr(self, "auto_dock_checkbox"):
            blocked = self.auto_dock_checkbox.blockSignals(True)
            self.auto_dock_checkbox.setChecked(self.auto_dock_controls)
            self.auto_dock_checkbox.blockSignals(blocked)
        if hasattr(self, "auto_dock_edge_combo"):
            blocked = self.auto_dock_edge_combo.blockSignals(True)
            self.auto_dock_edge_combo.setCurrentIndex(
                self.auto_dock_edge_combo.findData(self.auto_dock_edge))
            self.auto_dock_edge_combo.blockSignals(blocked)

        for slider, value in ((self.ui_opacity_slider, self.ui_opacity),
                              (self.ui_scale_slider, self.ui_scale_percent),
                              (self.ui_radius_slider, self.ui_radius)):
            slider.blockSignals(True)
            slider.setValue(int(value))
            slider.blockSignals(False)
        self.opacity_value_label.setText(trf("opacity_value", value=self.ui_opacity))
        if hasattr(self, "material_settings"):
            self.material_settings.sync(self.toolbar_material, self.theme, self.ui_opacity/100)
            self.sync_material_status()
        self.radius_value_label.setText(trf("radius_value", value=self.ui_radius))
        self.ui_scale_value_label.setText(trf("ui_scale_value", value=self.ui_scale_percent))
        self.ui_scale_slider.setAccessibleName(self.ui_scale_value_label.text())

        if cv is not None:
            smart = bool(cv.smart_shapes_enabled)
            self.btn_settings_smart.setText(tr("smart_shapes_on") if smart else tr("smart_shapes_off"))
            mark(self.btn_settings_smart, smart)
            multi = bool(cv.smart_multitouch_enabled)
            self.btn_settings_multitouch.setText(tr("multitouch_on") if multi else tr("multitouch_off"))
            mark(self.btn_settings_multitouch, multi)
            speed = bool(cv.speed_width_enabled)
            self.btn_settings_speed_width.setText(tr("speed_width_on") if speed else tr("speed_width_off"))
            mark(self.btn_settings_speed_width, speed)

        on = autostart_enabled()
        self.btn_autostart.setText(tr("autostart_on") if on else tr("autostart_off"))
        mark(self.btn_autostart, on)

        allowed = bool(self.update_check_enabled)
        if hasattr(self, "btn_download_update"):
            self.btn_download_update.setEnabled(bool(self._pending_update_release))
        if hasattr(self, "update_channel_combo"):
            self.update_channel_combo.setCurrentIndex(0 if self.update_channel == "stable" else 1)
        if hasattr(self, "update_source_combo"):
            self.update_source_combo.setCurrentIndex(self.update_source_combo.findData(self.update_source))
        self.btn_update_toggle.setText(tr("update_check_on") if allowed else tr("update_check_off"))
        mark(self.btn_update_toggle, allowed)
        # 更新检查关着的时候，「立即检查」不可点——避免出现「我明明关了它却联网」
        self._set_update_check_enabled(allowed)

    def set_palm_eraser_preferences(self, value):
        if self.canvas is None:
            return
        self.canvas.palm_eraser.configure(value)
        self.save_settings()
        self.sync_settings_panel()

    def toggle_multitouch(self):
        """多指书写开关。5.4.x 之前它只能从配置文件里改，界面上没有入口。"""
        if not self.canvas:
            return
        self.canvas.smart_multitouch_enabled = not self.canvas.smart_multitouch_enabled
        self.sync_settings_panel()
        self.save_settings()
        track_event("multitouch_toggled", enabled=self.canvas.smart_multitouch_enabled)

    def toggle_speed_width(self):
        """速度→粗细开关。同上，之前没有界面入口。"""
        if not self.canvas:
            return
        self.canvas.speed_width_enabled = not self.canvas.speed_width_enabled
        self.sync_settings_panel()
        self.save_settings()
        track_event("speed_width_toggled", enabled=self.canvas.speed_width_enabled)

    def toggle_autostart(self):
        """开/关开机自启（写当前用户的 Run 键）。

        先读注册表的真实状态再取反，而不是维护一个自己的布尔值：用户可能在任务管理器
        的启动项里、或用别的工具关掉了它，我们记的值就过期了。注册表是唯一真相。
        """
        want = not autostart_enabled()
        ok = set_autostart(want)
        self.sync_settings_panel()
        if not ok:
            # 设置失败要说出来。注册表可能被组策略锁住（教室机器常见），
            # 静默失败会让用户以为开了，下次开机才发现没有。
            self._set_update_status(tr("autostart_failed"))
        else:
            self._set_update_status(tr("autostart_saved") if want else "")
        track_event("autostart_toggled", enabled=want, ok=ok)

    def _release_notes_allowed(self):
        return (self.runtime_context.updates and self.update_check_enabled
                and not getattr(self, "_updates_stopping", False)
                and not update_work_is_blocked(self))

    def begin_update_history_session(self):
        """Record only a running portable app, never a check, download or smoke run."""
        if (not self.runtime_context.updates or not getattr(sys, "frozen", False)
                or getattr(self, "_update_history_started", False)):
            return
        self._update_history_started = True
        self._release_notes.history.record_running(APP_VERSION)
        if self._release_notes.history.read_error or self._release_notes.history.write_error:
            LOGGER.warning("Update history could not be persisted")

    def open_update_history(self):
        if not self.runtime_context.updates or update_work_is_blocked(self):
            return
        dialog = UpdateHistoryDialog(self._release_notes, APP_VERSION, self)
        dialog.setStyleSheet(self.styleSheet())
        dialog.setPalette(self.palette())
        self.pause_callbacks()
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
            self.resume_callbacks()

    def _sync_release_notes(self):
        section = getattr(self, "update_notes_section", None)
        if section is not None:
            release = self._pending_update_release
            section.set_tag(release.get("tag") if isinstance(release, dict) else release)

    def set_update_channel(self, index):
        channel = self.update_channel_combo.itemData(index)
        if channel not in ("stable", "preview") or channel == self.update_channel:
            return
        self.update_channel = channel
        self._teaching_deferred_update_result = None
        self._remember_available_update(None)
        self._set_update_status("")
        self.save_settings()
        track_event("update_channel_changed", channel=channel)

    def set_update_source(self, index):
        source = self.update_source_combo.itemData(index)
        if source not in UPDATE_SOURCES or source == self.update_source:
            return
        if getattr(self, "_update_download_active", False) or getattr(self, "_update_flow_busy", False):
            self.update_source_combo.blockSignals(True)
            self.update_source_combo.setCurrentIndex(self.update_source_combo.findData(self.update_source))
            self.update_source_combo.blockSignals(False)
            return
        self.update_source = source
        self._teaching_deferred_update_result = None
        self._remember_available_update(None)
        self._release_notes.set_source(source,
            lambda tag, source=source: fetch_release_notes(tag, source=source))
        self._set_update_status("")
        self.save_settings()
        track_event("update_source_changed", source=source)

    def toggle_update_check(self):
        self.update_check_enabled = not self.update_check_enabled
        if self.update_check_enabled and self.runtime_context.updates:
            self.update_check_timer.start()
        else:
            self.update_check_timer.stop()
        self.sync_settings_panel()
        self.save_settings()
        track_event("update_check_toggled", enabled=self.update_check_enabled)

    def _set_update_status(self, text):
        self._update_status_text = text
        label = getattr(self, "update_status_label", None)
        if label is not None:
            label.setText(text)

    def _set_update_check_enabled(self, enabled):
        button = getattr(self, "btn_check_update", None)
        if button is not None:
            button.setEnabled(enabled)

    def schedule_startup_update_check(self):
        """Begin the default check on the first UI turn, without duplicate requests."""
        if self._startup_update_check_scheduled:
            return
        self._startup_update_check_scheduled = True
        if (not self.runtime_context.updates or not self.update_check_enabled
                or getattr(self, '_updates_stopping', False)):
            self.update_check_timer.stop()
            return
        self.update_check_timer.start()
        QTimer.singleShot(0, self.check_for_updates)

    def _sync_update_indicators(self):
        available = bool(self._update_available_tag) and self.runtime_context.updates
        for indicator in self._update_indicators:
            indicator.set_available(available)
            indicator.parentWidget().setAccessibleDescription(
                trf('update_available', value=self._update_available_tag) if available else '')

    def _remember_available_update(self, release):
        self._pending_update_release = release
        self._update_available_tag = release.get('tag') if isinstance(release, dict) else release
        self._sync_update_indicators()
        if hasattr(self, 'btn_download_update'):
            self.btn_download_update.setEnabled(bool(release))
        self._sync_release_notes()

    def check_for_updates(self):
        """检查版本；自动检查仅提示新版，下载与安装仍须用户确认。"""
        if not application_runtime(getattr(self, "runtime_context", None)).updates:
            self.update_check_timer.stop()
            return
        if teaching_blocks_updates(self):
            return
        if (not self.update_check_enabled or getattr(self, "_updates_stopping", False)
                or getattr(self, "_update_flow_busy", False) or getattr(self, "_update_download_active", False)):
            return
        if self._update_worker is not None and self._update_worker.isRunning():
            return          # 已经在查了，别叠第二个请求
        if self._update_download_worker is not None and self._update_download_worker.isRunning():
            return
        self._set_update_check_enabled(False)
        self._set_update_status(tr("update_checking"))
        worker = UpdateCheckWorker(self.update_channel, self, source=getattr(self, "update_source", "github"))
        worker.finished_check.connect(self._on_update_result)
        # 线程对象要留着引用：局部变量出作用域被回收会导致 QThread 未结束就析构
        self._update_worker = worker
        worker.start()
        track_event("update_check_started")

    def _on_update_result(self, release, error):
        if not application_runtime(getattr(self, "runtime_context", None)).updates:
            return
        if getattr(self, '_updates_stopping', False):
            return
        sender = self.sender()
        if isinstance(sender, UpdateCheckWorker) and (sender.channel != self.update_channel
                or sender.source != self.update_source):
            if not update_work_is_blocked(self):
                self._set_update_check_enabled(bool(self.update_check_enabled))
            return
        if update_work_is_blocked(self):
            self._teaching_deferred_update_result = (release, error)
            return
        self._set_update_check_enabled(bool(self.update_check_enabled))
        if error == "rate_limited":
            self._set_update_status(tr("update_rate_limited"))
            track_event("update_check_rate_limited")
            return
        if error:
            self._set_update_status(trf("update_failed", detail=str(error)))
            track_event("update_check_failed", **error_metadata(error))
            return
        if isinstance(release, str):
            remote = parse_version(release)
            local = parse_version(APP_VERSION)
            if remote is None or local is None:
                self._set_update_status(trf("update_failed", detail="bad_version"))
            elif remote > local:
                self._remember_available_update(release)
                self._set_update_status(trf("update_available", value=release))
                if hasattr(self, "btn_download_update"):
                    self.btn_download_update.setEnabled(True)
            else:
                self._remember_available_update(None)
                self._set_update_status(tr("update_current"))
                if hasattr(self, "btn_download_update"):
                    self.btn_download_update.setEnabled(False)
            return
        if isinstance(release, dict) and release.get("source", self.update_source) != self.update_source:
            return
        if not isinstance(release, dict):
            self._set_update_status(trf("update_failed", detail="bad_release"))
            return
        tag = release.get("tag")
        remote = parse_version(tag)
        local = parse_version(APP_VERSION)
        if remote is None or local is None:
            self._set_update_status(trf("update_failed", detail="bad_version"))
            return
        if remote > local:
            self._remember_available_update(release)
            body, notes_error = release_body(release)
            self._release_notes.prime(tag, body, release.get("notes_error") or notes_error)
            self._sync_release_notes()
            self._set_update_status(trf("update_available", value=str(tag)))
            if hasattr(self, "btn_download_update"):
                self.btn_download_update.setEnabled(True)
        else:
            self._remember_available_update(None)
            self._set_update_status(tr("update_current"))
        track_event("update_check_done", remote=str(tag), newer=bool(remote > local), channel=self.update_channel)

    def stop_update_worker(self):
        """Stop cooperatively; never destroy a QThread whose run() has not returned."""
        self._updates_stopping = True
        notes = getattr(self, "_release_notes", None)
        if notes is not None:
            notes.stop()
        for attr in ("_update_worker", "_update_download_worker"):
            worker = getattr(self, attr, None)
            if worker is None:
                continue
            worker.requestInterruption()
            worker.wait()
            path = getattr(worker, "download_path", None)
            if path and not getattr(self, "_update_install_handoff", False):
                shutil.rmtree(os.path.dirname(path), ignore_errors=True)
            setattr(self, attr, None)

    def download_pending_update(self):
        """用户主动点击下载；自动检查本身不会启动下载。"""
        if (not application_runtime(getattr(self, "runtime_context", None)).updates
                or teaching_blocks_updates(self)):
            return
        release = self._pending_update_release
        if not release:
            return
        self._offer_update_page(release)

    def _offer_update_page(self, release):
        """Ask before downloading; the download stays inside the application."""
        if (not application_runtime(getattr(self, "runtime_context", None)).updates
                or teaching_blocks_updates(self)):
            return
        if (getattr(self, "_update_flow_busy", False) or getattr(self, "_updates_stopping", False)
                or getattr(self, "_update_download_active", False)):
            return
        worker = self._update_download_worker
        if worker is not None and worker.isRunning():
            return
        if isinstance(release, str):
            release = {"tag": release, "download_url": None, "asset_name": ""}
        url = release.get("download_url") if isinstance(release, dict) else None
        tag = release.get("tag", "") if isinstance(release, dict) else ""
        if not url:
            self._set_update_status(trf("update_failed", detail="missing_asset"))
            return
        box = QMessageBox(self)
        box.setWindowTitle(tr("settings"))
        box.setText(trf("update_available", value=str(tag)))
        box.setInformativeText(tr("update_download"))
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        box.setStyleSheet(self.styleSheet())
        self._update_flow_busy = True
        self.pause_callbacks()
        try:
            if box.exec() == QMessageBox.StandardButton.Yes:
                self._set_update_check_enabled(False)
                self._downloading_release = dict(release)
                self._update_download_active = True
                self._on_update_progress(0, 0)
                if hasattr(self, "btn_download_update"):
                    self.btn_download_update.setEnabled(False)
                worker = UpdateDownloadWorker(url, self, integrity=release.get("integrity"))
                worker.progress.connect(self._on_update_progress)
                worker.finished_download.connect(self._on_update_downloaded)
                self._update_download_worker = worker
                worker.start()
                track_event("update_download_started", tag=str(tag), channel=self.update_channel)
        finally:
            self._update_flow_busy = False
            self.resume_callbacks()

    def _on_update_progress(self, received, total):
        self._update_download_progress = (received, total)
        bar = getattr(self, "update_progress_bar", None)
        cancel = getattr(self, "btn_cancel_update", None)
        if bar is not None:
            bar.setVisible(True)
            bar.setRange(0, 100 if total else 0)
            if total:
                bar.setValue(min(100, received * 100 // total))
        if cancel is not None:
            cancel.setVisible(True)
            cancel.setEnabled(not getattr(self, "_update_cancel_requested", False))
        if getattr(self, "_update_cancel_requested", False):
            self._set_update_status(tr("update_cancelling"))
        elif total:
            self._set_update_status(trf("update_downloading", received=f"{received / 1048576:.1f}",
                                        total=f"{total / 1048576:.1f}", percent=min(100, received * 100 // total)))
        else:
            self._set_update_status(trf("update_downloading_unknown", received=f"{received / 1048576:.1f}"))

    def cancel_update_download(self):
        worker = getattr(self, "_update_download_worker", None)
        if worker is not None and worker.isRunning():
            self._update_cancel_requested = True
            worker.requestInterruption()
            self._set_update_status(tr("update_cancelling"))
            button = getattr(self, "btn_cancel_update", None)
            if button is not None:
                button.setEnabled(False)

    def _resume_teaching_updates(self):
        """Replay bounded update metadata only after practice/original recovery."""
        lifecycle = self.lifecycle
        if (not self.runtime_context.updates or teaching_blocks_updates(self)
                or lifecycle.is_exiting() or lifecycle._quit_dialog_showing
                or getattr(self, "_updates_stopping", False)
                or getattr(self, "_update_flow_busy", False)):
            return
        for field, callback in (
                ("_teaching_deferred_update_result", self._on_update_result),
                ("_teaching_deferred_update_download", self._on_update_downloaded)):
            pending = getattr(self, field, None)
            if pending is not None:
                setattr(self, field, None)
                selection = (getattr(self, "update_source", "github"), getattr(self, "update_channel", "stable"))
                QTimer.singleShot(0, lambda field=field, pending=pending, callback=callback, selection=selection:
                    self._deliver_teaching_update(field, pending, callback, selection))

    def _deliver_teaching_update(self, field, pending, callback, selection=None):
        current = (getattr(self, "update_source", "github"), getattr(self, "update_channel", "stable"))
        if field == "_teaching_deferred_update_result" and selection is not None and selection != current:
            return
        # Scheduling is not authority to run inside a later confirmation or lesson.
        if (not self.runtime_context.updates or update_work_is_blocked(self)
                or getattr(self, "_updates_stopping", False)
                or getattr(self, "_update_flow_busy", False)):
            if getattr(self, field, None) is None:
                setattr(self, field, pending)
            return
        callback(*pending)

    def _on_update_downloaded(self, path, error):
        if not application_runtime(getattr(self, "runtime_context", None)).updates:
            return
        if update_work_is_blocked(self):
            self._teaching_deferred_update_download = (path, error)
            return
        handed_off = False
        script = None
        if getattr(self, "_update_flow_busy", False):
            return
        self._update_flow_busy = True
        self.pause_callbacks()
        try:
            if getattr(self, "_updates_stopping", False):
                return
            if error == "download_cancelled" or getattr(self, "_update_cancel_requested", False):
                self._set_update_status(tr("update_download_cancelled"))
                return
            if error:
                raise ValueError(str(error))
            self._set_update_status(tr("update_verifying"))
            validate_update_zip(path)
            downloading = getattr(self, "_downloading_release", None)
            integrity = downloading.get("integrity") if isinstance(downloading, dict) else None
            if integrity:
                verify_downloaded_manifest(path, integrity)
            if not getattr(sys, "frozen", False) or not install_layout_supported(APP_DIR):
                self._set_update_status(tr("update_source_install_unsupported"))
                return
            box = QMessageBox(self)
            box.setWindowTitle(tr("settings"))
            box.setText(tr("update_install_prompt"))
            box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
            box.setDefaultButton(QMessageBox.StandardButton.Cancel)
            box.setStyleSheet(self.styleSheet())
            if box.exec() != QMessageBox.StandardButton.Yes:
                self._set_update_status(tr("update_install_cancelled"))
                return
            lifecycle = self.lifecycle
            if lifecycle.is_exiting() or lifecycle._quit_dialog_showing:
                return
            # Installing is never permission to discard unsaved annotations. Save's
            # file dialog may be cancelled and failures must leave the app running.
            if not self.confirm_unsaved_changes(tr("update_installing")):
                self._set_update_status(tr("update_install_cancelled"))
                return
            release = getattr(self, "_downloading_release", None) or self._pending_update_release
            tag = release.get("tag", "") if isinstance(release, dict) else str(release or "")
            if parse_version(tag) is None:
                raise ValueError("invalid_update_version")
            self.save_settings()
            script = make_update_batch(path, APP_DIR, version=tag, owner_pid=os.getpid())
            environment = os.environ.copy()
            environment["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
            self._set_update_status(tr("update_installing"))
            subprocess.Popen(["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
                              "-ExecutionPolicy", "Bypass", "-File", script], close_fds=True,
                             env=environment, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            handed_off = True
            self._update_install_handoff = True
            track_event("update_install_started", install_dir=APP_DIR)
            lifecycle._do_quit(save=True)
        except Exception as exc:
            self._set_update_status(trf("update_failed", detail=str(exc)))
        finally:
            if not handed_off:
                if path:
                    shutil.rmtree(os.path.dirname(path), ignore_errors=True)
                if script:
                    shutil.rmtree(os.path.dirname(script), ignore_errors=True)
            self._update_flow_busy = False
            self._update_download_active = False
            self._update_cancel_requested = False
            for name in ("update_progress_bar", "btn_cancel_update"):
                widget = getattr(self, name, None)
                if widget is not None:
                    widget.setVisible(False)
            button = getattr(self, "btn_download_update", None)
            if button is not None:
                button.setEnabled(bool(self._pending_update_release) and not handed_off)
            self._set_update_check_enabled(bool(self.update_check_enabled))
            self.resume_callbacks()

    def opacity_targets(self):
        """哪些窗口跟随透明度设置。

        全屏画布【必须排除】：它是墨迹本身的载体，对它设 windowOpacity 会把用户画的
        线一起淡掉——那不是「界面半透明」，那是「墨水变淡」。透明度只作用于操作界面。

        与 floating_stack() 的区别：那个按可见性过滤（用于排 Z 序），这里要连隐藏的
        窗口一起设，否则一个面板在调整透明度时正好是隐藏的，下次显示出来就是不透明的。
        """
        windows = [w for w in (
            self, getattr(self, "menu_panel", None), getattr(self, "select_panel", None),
            getattr(self, "mini_timer", None), getattr(self, "calc_panel", None),
            getattr(self, "roster_panel", None), getattr(self, "thumbnail_panel", None),
            getattr(self, "text_panel", None), getattr(self, "settings_panel", None),
            getattr(self, "toolbar_window", None), getattr(self, "logo_window", None),
        ) if w is not None]
        ppt = getattr(self, "ppt", None)
        if ppt is not None:
            windows.extend(ppt.ui.windows)
            if ppt._target_menu is not None:
                windows.append(ppt._target_menu)
        return windows

    def apply_window_opacity(self):
        """Main surfaces use background alpha, keeping icons and text opaque."""
        from toolbar_materials import attach_material
        target = max(self.OPACITY_MIN, min(self.OPACITY_MAX, int(self.ui_opacity))) / 100.0
        ppt = getattr(self, "ppt", None)
        if ppt is not None and ppt.active:
            target = min(target, 0.86)
        navigation = ppt.ui.navigation if ppt is not None and ppt.active else ()
        context = ("ppt" if ppt is not None and ppt.active else
                   "whiteboard" if self.canvas and self.canvas.whiteboard_mode else
                   "annotation" if self.canvas and self.canvas.is_drawing_mode else "mouse")
        main_surfaces = (self, getattr(self, "toolbar_window", None), getattr(self, "logo_window", None))
        for window in self.opacity_targets():
            window_target = min(target, .60) if window in navigation else target
            try:
                if window in main_surfaces or hasattr(window, "material_layer"):
                    layer = attach_material(window)
                    layer.set_canvas_source(self.canvas if context == "whiteboard" else None)
                    if not getattr(layer, "_status_connected", False):
                        layer.status_changed.connect(self.sync_material_status)
                        layer._status_connected = True
                    layer.configure(kind=self.toolbar_material, context=context, alpha=window_target,
                                    radius=self.ui_radius, theme=self.theme)
                    if window is self:
                        self.main_frame.setStyleSheet("QFrame#MainFrame { background: transparent; }")
                    window_target = 1.
                elif window is getattr(self, "settings_panel", None):
                    # The preview must demonstrate opaque icons at every alpha.
                    window_target = 1.
                # Qt 内部把 alpha 量化成 8bit；容许一个刻度误差，
                # 避免每次心跳把同一透明度重新下发。
                if abs(window.windowOpacity() - window_target) > 1 / 255:
                    window.setWindowOpacity(window_target)
            except RuntimeError:
                continue      # 窗口已被回收（懒建面板可能已经析构）
        self.sync_material_status()

    def sync_material_status(self):
        settings = getattr(self, "material_settings", None)
        if settings is None:
            return
        ppt = getattr(self, "ppt", None)
        windows = ppt.ui.toolbars if ppt is not None and ppt.active else (getattr(self, "toolbar_window", None),)
        layers = [w.material_layer for w in windows if w is not None and w.isVisible() and hasattr(w, "material_layer")]
        if any(layer.status == "unavailable" for layer in layers):
            status = "unavailable"
        elif self.toolbar_material == "liquid" and any(layer.context not in ("ppt", "annotation") for layer in layers):
            status = "frost"
        elif any(layer.status == "wallpaper" for layer in layers):
            status = "wallpaper"
        elif any(layer.status == "live" for layer in layers):
            status = "live"
        else:
            status = "idle"
        settings.set_status(status)

    def set_toolbar_material(self, value, *, persist=True):
        from toolbar_materials import normalize_material
        self.toolbar_material = normalize_material(value)
        self.apply_window_opacity()
        self.sync_settings_panel()
        if persist:
            self.save_settings()

    @interface_action('settings.opacity_changed')
    def set_ui_opacity(self, value, persist=True):
        self.ui_opacity = max(self.OPACITY_MIN, min(self.OPACITY_MAX, int(value)))
        self.apply_window_opacity()
        # 走 sync_settings_panel 而不是只改标签：滑块位置也要跟上。程序里改值的路
        # 不止「用户拖滑块」一条（load_settings、钳制到上下限都会改），只更新文字会
        # 让滑块停在旧位置，下一次拖动从那个错的位置起跳。
        # 它内部对滑块 blockSignals，不会反过来再触发本方法。
        self.sync_settings_panel()
        if persist:
            self.save_settings()

    def set_submenu_animations_enabled(self, enabled, persist=True):
        self.submenu_animations_enabled = enabled is True
        if not self.submenu_animations_enabled:
            stop = getattr(self, "_stop_submenu_animations", None)
            if stop is not None:
                stop(hide_overlay=True, snap_open=True)
        self.sync_settings_panel()
        if persist:
            self.save_settings()

    def set_calculator_history_retention(self, value, persist=True):
        self.calculator_history_retention = normalize_retention(value)
        widget = getattr(self, "calculator_widget", None)
        if widget is not None and not self.runtime_context.paths.practice and not self.runtime_context.embedded:
            widget.history.set_retention(self.calculator_history_retention)
            widget.refresh_history()
        self.sync_settings_panel()
        if persist:
            self.save_settings()

    def set_language_preference(self, value, persist=True):
        self.language = normalize_language(value)
        self.sync_settings_panel()
        if persist:
            self.save_settings()

    def set_ui_scale(self, value, persist=True):
        self.ui_scale_percent = normalize_scale(value)
        self.sync_settings_panel()
        if persist:
            self.save_settings()

    def set_never_prompt_autosave_recovery(self, value, persist=True):
        self.never_prompt_autosave_recovery = value is True
        self.sync_settings_panel()
        if persist:
            self.save_settings()

    def set_ui_radius(self, value, persist=True):
        radius = max(self.RADIUS_MIN, min(self.RADIUS_MAX, int(value)))
        if radius != self.ui_radius:
            self.ui_radius = radius
            self.apply_theme()      # 圆角是样式表的一部分，重新下发即生效
        self.sync_settings_panel()
        if persist:
            self.save_settings()

    _FLOATING_TOOL_NAMES = ('media_window', 'geometry_window', 'dual_board_window', 'settings_panel', 'calc_panel', 'roster_panel',
                            'thumbnail_panel', 'mini_timer')

    def _promote_floating_tool(self, widget):
        name = next((name for name in self._FLOATING_TOOL_NAMES
                     if getattr(self, name, None) is widget), None)
        if name is None or not widget.isVisible():
            return False
        order = getattr(self, '_floating_tool_order', ())
        if order and order[0] == name:
            return False
        self._floating_tool_order = (name,) + tuple(item for item in order if item != name)
        self._bound_key = None
        return True

    def activate_floating_tool(self, widget):
        """Remember actual tool activation without changing text/menu priority."""
        lifecycle = getattr(self, 'lifecycle', None)
        if (getattr(self, '_teaching_suspended', False)
                or not self.runtime_context.ui_active
                or lifecycle is not None and lifecycle.state in (LifecycleState.HIDDEN, LifecycleState.QUITTING)):
            return
        if not getattr(self, '_raising_floating', False) and self._promote_floating_tool(widget):
            self.raise_floating(widget)

    def floating_stack(self):
        """浮窗的期望层级，从最上到最下。

        文字/公式面板在最上：它是当前操作焦点，且被其他窗口压住时符号按钮点不到。
        选中面板（复制/删除那一条）紧随其后，主面板在浮窗之下——主面板是常驻的，
        任何临时浮窗都该盖在它上面。
        """
        recent = getattr(self, '_floating_tool_order', ())
        tools = recent + tuple(name for name in self._FLOATING_TOOL_NAMES if name not in recent)
        teaching = teaching_floating_windows(self)
        order = [
            getattr(self, "text_panel", None),
            getattr(self, "select_panel", None),
            getattr(self, "_menu_close_overlay", None),
            getattr(self, "menu_panel", None),
            *(getattr(self, name, None) for name in tools),
            getattr(self, "page_rail", None),
            *(getattr(self, "ppt", None).layer_windows if getattr(self, "ppt", None) is not None else ()),
            # 分体的工具栏和 LOGO 就是用户眼里的「主面板」：必须在链里，否则它们只是
            # 置顶层里两个和全屏画布平级的兄弟，绘图模式下一律被画布盖住、点不到。
            getattr(self, "toolbar_window", None),
            getattr(self, "logo_window", None),
            self,
        ]
        dual = getattr(self, "dual_board_window", None)
        if dual is not None and dual.isVisible():
            order = dual.floating_windows() + order
        stack = list(dict.fromkeys(w for w in teaching + order
                                   if w is not None and not sip.isdeleted(w) and w.isVisible()))
        # A reused modal may have registered before a newer modeless tool.
        # Its descendants (menus and nested dialogs) must remain above it.
        modal = QApplication.activeModalWidget()
        if modal in stack:
            def belongs_to_modal(window):
                current = window
                while current is not None:
                    if current is modal:
                        return True
                    current = current.parentWidget()
                return False
            active = [window for window in stack if belongs_to_modal(window)]
            stack = active + [window for window in stack if window not in active]
        return stack

    def restack_floatings(self):
        """把浮窗按 floating_stack() 的顺序显式排成一条链。

        只把每个窗口分别钉到画布之上是不够的：那样彼此的高低没有任何约束。必须逐对
        force_above，才能真正决定「谁在谁上面」。
        """
        try:
            stack = self.floating_stack()
            for upper, lower in zip(stack, stack[1:]):
                force_above(int(upper.winId()), int(lower.winId()))
        except Exception:
            pass

    def chain_floating_owners(self):
        """把浮窗的归属串成一条链：每个窗口归属于它下面那个。

        为什么不只靠 restack：那是【事后矫正】，而真实点击引发的重排是异步的——被激活
        的窗口会让 Windows 重排同 owner 下的其他窗口，矫正总是晚一步，那一步就是用户
        看到的「主面板闪到符号面板上面」。而 Windows 保证【被归属窗口永远在其 owner
        之上】，把顺序写进归属关系里，就不存在需要矫正的时刻。

        实测：即使显式对主面板调 SetWindowPos(HWND_TOPMOST)，文字面板依然压在它上面。
        """
        try:
            stack = canvas_owned_windows(self, self.floating_stack())
            if not stack:
                return
            # Reverse all previous owner links before building the new order.
            # Otherwise promoting a former owner can create a native cycle.
            for window in stack:
                set_window_owner(int(window.winId()), int(self.canvas.winId()))
            for upper, lower in zip(stack, stack[1:]):
                set_window_owner(int(upper.winId()), int(lower.winId()))
            # 链尾（主面板）仍归属画布，否则整条链会脱离画布、被普通窗口盖住。
            if self.canvas is not None:
                set_window_owner(int(stack[-1].winId()), int(self.canvas.winId()))
        except Exception:
            pass

    @staticmethod
    def _raise_tooltip(chain_top, ceiling):
        """把正在显示的提示气泡抬到我们整条链之上（天花板之下）。

        气泡是 Qt 自己建的顶层窗口（QTipLabel），既不在我们的 owner 链里，也没进心跳
        管理的浮窗列表，重排链的时候可能被留在全屏画布之下，只剩一角露在面板上，看起来
        就是「悬停按钮时冒出一块遮挡」。只在它确实不在链顶之上时才动它：每拍都推会让
        它反复重合成。
        """
        if not QToolTip.isVisible():
            return
        band = None
        for widget in QApplication.topLevelWidgets():
            if widget.isVisible() and widget.metaObject().className() == "QTipLabel":
                hwnd = int(widget.winId())
                if band is None:
                    band = topmost_band()
                top = band.index(int(chain_top)) if int(chain_top) in band else len(band)
                if hwnd in band and band.index(hwnd) < top:
                    continue
                place_under_ceiling(hwnd, ceiling)

    def pause_callbacks(self):
        """暂停所有会重新显示界面的心跳和定时器（进入后台隐藏时调用）"""
        self._stop_submenu_animations(hide_overlay=True, snap_open=False)
        if self.media_window is not None and not sip.isdeleted(self.media_window):
            self.media_window.stop_live()
        if hasattr(self, 'timer'):
            self.timer.stop()
        if hasattr(self, 'autosave_timer'):
            self.autosave_timer.stop()
        if hasattr(self, '_thumbnail_live_timer'):
            self._thumbnail_live_timer.stop()
        if hasattr(self, '_laser_fade'):
            self._laser_fade.stop()
        if hasattr(self, '_keyboard_watch'):
            self._keyboard_watch.stop()

    def resume_callbacks(self):
        """恢复所有心跳和定时器（从后台恢复时调用）"""
        if not self.runtime_context.ui_active or self._teaching_suspended:
            return
        if hasattr(self, 'lifecycle') and self.lifecycle.state in (LifecycleState.HIDDEN, LifecycleState.QUITTING):
            return
        if hasattr(self, 'timer'):
            self.timer.start(self.HEARTBEAT_MS)
        if hasattr(self, 'autosave_timer'):
            self.autosave_timer.start(self.autosave_interval_seconds * 1000)
        # 其他定时器（缩略图、激光笔淡出、键盘监控）按需启动，不在这里恢复

    def heartbeat_refresh(self):
        # 后台隐藏时不执行任何会显示窗口的操作
        if not self.runtime_context.ui_active or self._teaching_suspended:
            return
        if hasattr(self, 'lifecycle') and self.lifecycle.state in (LifecycleState.HIDDEN, LifecycleState.QUITTING):
            return
        if (self._teaching_deferred_update_download is not None
                or self._teaching_deferred_update_result is not None):
            self._resume_teaching_updates()
        if self.ppt is not None:
            self.ppt.sync_ui()
        self.bind_topmost_stack()
        # 图标树的状态投影在这里兜底：显式调用点覆盖了所有已知的状态变化路径，但
        # 兜一次底的代价只是每 500ms 读十几个 isEnabled/objectName，换来的是「以后
        # 有人新增了一处状态变化却忘了调 sync」时，界面最多错半秒而不是一直错。
        self.sync_icon_buttons()
        # LOGO 与工具栏的尺寸/位置一致性同样兜底（分辨率或任务栏变化后收回屏幕）
        self._sync_split_geometry()
        self.apply_window_opacity()
        # 置顶重排会把主面板重新激活，从而抢走文字输入控件的键盘焦点。心跳每 500ms
        # 跑一次，所以文字面板打开后不到半秒键盘就失效了——报告里的「键盘根本无法
        # 输入任何内容」正是这么来的。只要文字面板还开着，就把焦点还回去。
        if getattr(self, "text_panel", None) is not None and self.text_panel.isVisible():
            if getattr(self, "text_input", None) is not None and not self.text_input.hasFocus():
                self._refocus_input()

    def raise_floating(self, widget, bind_owner=True):
        """把刚显示出来的浮窗重新钉到全屏画布之上。

        bind_topmost_stack 只在 winId 组合变化时才重绑 owner；而 hide()/show() 不会改
        winId，Qt 却可能在 show 时把 GWLP_HWNDPARENT 重置回它自己的值。owner 一丢，画布
        和浮窗就成了置顶层里两个普通兄弟，谁在上全看运气——浮窗落到全屏画布之下时点击会
        穿到画布上，表现就是「子菜单不置顶、点不动」。计算器/点名浮窗一直正常，正是因为
        它们显示后会 _bound_key=None 触发重绑；这里把同一套动作补给所有浮窗。

        bind_owner=False 用于 QMenu 这类 Qt 自己管理的弹出窗口：只矫正 Z 序，不去改它的
        GWLP_HWNDPARENT，免得干扰 Qt 的弹窗/失焦关闭逻辑。
        """
        if widget is None or not self.canvas or not widget.isVisible():
            return
        try:
            hwnd = int(widget.winId())
            owner = int(self.canvas.winId())
        except Exception:
            return
        if not hwnd or not owner:
            return
        self._promote_floating_tool(widget)
        if bind_owner:
            set_window_owner(hwnd, owner)
            # show() can recreate a taskbar button even when the HWND is reused.
            mark_tool_window(hwnd)
        # 先把整条链审一遍（画布该在天花板之下、链序该对），再把这扇窗放到链顶之上。
        # 不能像以前那样 force_topmost(画布)：那会把画布推到置顶层最顶端、压住
        # ClassIsland，要等下一拍心跳才拉回来——课表条就闪一下。
        previous_raising = getattr(self, '_raising_floating', False)
        self._raising_floating = True
        try:
            if bind_owner:
                # Reverse old ownership before applying the new order. A fixed
                # settings -> calculator owner chain otherwise forces settings
                # above the calculator regardless of this explicit raise.
                self._bound_key = None
                self.bind_topmost_stack()
            chain = [int(w.winId()) for w in self.floating_stack()] + [owner]
            _changed, ceiling, _unreachable = enforce_topmost_order(
                chain, ignore=self._unreachable_topmost)
            self._topmost_ceiling = ceiling
            if hwnd not in chain:
                place_under_ceiling(hwnd, ceiling)
        except Exception:
            LOGGER.debug("raise_floating 层级校正失败", exc_info=True)
        finally:
            self._raising_floating = previous_raising
        if bind_owner:
            self._bound_key = None    # 让下一拍心跳重新校验整组窗口的 owner

    def _ensure_above_canvas(self, widget):
        """浮窗已经显示着、只是每帧都在动（拖选中对象）时的轻量校正。

        以前每帧 force_topmost(浮窗)：浮窗被推到置顶层最顶端、压过 ClassIsland，
        心跳再把整条链拉回来——白板模式下就是拖一下闪一下。现在先读真实 Z 序，浮窗
        确实在画布之上就什么都不做；真掉下去了才放回链顶。
        """
        if widget is None or not self.canvas or not widget.isVisible():
            return
        try:
            hwnd = int(widget.winId())
            owner = int(self.canvas.winId())
            band = topmost_band()
            if hwnd in band and owner in band and band.index(hwnd) < band.index(owner):
                return
            place_under_ceiling(hwnd, getattr(self, "_topmost_ceiling", None))
        except Exception:
            pass

    # --- 主面板拖动：按住空白处/标题拖动，按钮不受影响 ---
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            target = event.globalPosition().toPoint() - self._drag_offset
            # Clamp to the screen under the pointer so the panel can travel to a secondary display.
            pointer = event.globalPosition().toPoint()
            screen_obj = QGuiApplication.screenAt(pointer) or self.active_screen(self)
            screen = toolbar_windows._available_rect(self, screen=screen_obj)
            x, y = toolbar_windows.clamp_point_into(
                target.x(), target.y(), self.width(), self.height(), screen)
            self.move(x, y)
            if self.menu_panel.isVisible():
                self.position_menu_panel()   # 子菜单跟随面板
            self.reposition_settings_panel()  # 设置页照子菜单同一个规矩跟着走
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    # --- 拖拽项目文件打开 ---
    PROJECT_SUFFIXES = (".msd", ".json")

    def _dragged_project_path(self, event):
        """从拖拽事件里取第一个本地 .msd/.json 文件路径，不是则返回 None。"""
        if not event.mimeData().hasUrls():
            return None
        for url in event.mimeData().urls():
            local = url.toLocalFile()
            if not local:
                continue
            if local.lower().endswith(self.PROJECT_SUFFIXES):
                return local
        return None

    def dragEnterEvent(self, event):
        if self._dragged_project_path(event) is not None:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if self._dragged_project_path(event) is not None:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        path = self._dragged_project_path(event)
        if path is None:
            event.ignore()
            return
        event.acceptProposedAction()
        # 拖拽放下时暂停心跳，避免在打开过程中窗口被反复重排
        self.timer.stop()
        try:
            self.open_project_from_path(path)
        finally:
            self.timer.start(self.HEARTBEAT_MS)
        self.heartbeat_refresh()
        track_event("project_dropped")

    # --- 配置持久化：可自定义项退出/定时落盘，启动原样恢复 ---
    TOOL_STATES = ("PEN", "MARKER", "LASER", "ERASER", "SELECT", "TEXT", "SHAPE")
    SHAPE_TYPES = (
        "LINE", "DASHED_LINE", "TRIANGLE", "RECT", "PARALLELOGRAM", "TRAPEZOID",
        "DIAMOND", "ANGLE", "CIRCLE", "ELLIPSE", "CUBE", "CUBOID", "CYLINDER", "CONE",
    )

    def retry_data_storage(self):
        try:
            for directory in (DATA_DIR, EXPORT_DIR, AUTOSAVE_DIR):
                os.makedirs(runtime_directory_path(directory), exist_ok=True)
        except (OSError, ValueError) as exc:
            self.persistence_health.failure("directories", exc)
        else:
            self.persistence_health.success("directories")
            STARTUP_DATA_ERRORS.clear()
        self.save_settings()
        roster_error = self.persistence_health.failures.get("roster", {})
        if roster_error.get("error_type") in ("JSONDecodeError", "UnicodeDecodeError"):
            self.load_roster()  # Never replace a corrupt roster with an empty list on Retry.
        else:
            self.save_roster()
        self.auto_save()

    def clear_diagnostic_logs(self):
        if QMessageBox.question(self, tr("diagnostics_clear"), tr("diagnostics_policy")) != QMessageBox.StandardButton.Yes:
            return
        try:
            clear_diagnostics(runtime_directory_path(DATA_DIR))
        except (OSError, ValueError):
            notify_user(self, tr("diagnostics_clear"), tr("save_failed"))

    def export_diagnostic_support(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("diagnostics_support"), "support.json", "JSON (*.json)")
        if path:
            try:
                export_support(runtime_directory_path(DATA_DIR), runtime_file_path(path, write=True), APP_VERSION)
            except (OSError, ValueError):
                notify_user(self, tr("diagnostics_support"), tr("save_failed"))

    def classroom_profiles(self):
        if self._classroom_profiles is None:
            try:
                # An absent optional sidecar is valid, including a new practice root.
                path = runtime_file_path(os.path.join(DATA_DIR, "class_profiles.json"), write=True)
                self._classroom_profiles = (read_profiles(runtime_file_path(path)) if os.path.exists(path)
                                           else {"version": 1, "profiles": []})
            except (OSError, ValueError) as exc:
                self.persistence_health.failure("profiles", exc)
                return {"version": 1, "profiles": []}
        return copy.deepcopy(self._classroom_profiles)

    @profile_action('profiles.saved')
    def store_classroom_profiles(self, value):
        try:
            data = normalize_classroom_document(value)
            path = runtime_file_path(os.path.join(DATA_DIR, "class_profiles.json"), write=True)
            write_profiles(path, data)
        except (OSError, ValueError) as exc:
            self.persistence_health.failure("profiles", exc)
            return False
        self._classroom_profiles = data
        self.persistence_health.success("profiles")
        return True

    @profile_action('profiles.applied')
    def apply_classroom_profile(self, value):
        target = normalize_classroom_settings(value)
        before = self.collect_settings()
        merged = copy.deepcopy(before)
        merged.update(target)
        # Independent pen profiles take priority over legacy scalar settings.
        profiles = copy.deepcopy(before["pen_profiles"])
        for style, profile in target.get("pen_profiles", {}).items():
            profiles[style].update(profile)
        active = target.get("pen_style", before["pen_style"])
        for source, destination in (("pen_width", "width"), ("pen_color", "color"), ("speed_width", "speed_width")):
            if source in target:
                profiles[active][destination] = target[source]
        merged["pen_profiles"] = profiles
        self._profile_apply_in_progress = True
        try:
            success = self.load_settings(values=merged)
            if not success:
                self.load_settings(values=before)
                return False
            self._undo_classroom_settings = normalize_classroom_settings(before)
        finally:
            self._profile_apply_in_progress = False
        self.canvas.mark_content_changed()
        self.canvas.update()
        self.sync_icon_buttons()
        self.save_settings()
        return True

    @profile_action('profiles.undone')
    def undo_classroom_profile(self):
        before = self._undo_classroom_settings
        if before is None:
            return False
        if not self.apply_classroom_profile(before):
            return False
        self._undo_classroom_settings = None
        return True

    @lesson_dialog('profiles.saved', 'profiles.applied', 'profiles.undone', 'profiles.exported', 'profiles.imported')
    def open_classroom_profiles(self):
        from classroom_profiles_ui import ClassProfilesDialog
        dialog = ClassProfilesDialog(self, tr, trf)
        self.lifecycle.register_teaching_window(dialog)
        try:
            dialog.exec()
        finally:
            self.lifecycle.unregister_tool_window(dialog)
            dialog.deleteLater()

    def collect_settings(self):
        """汇总当前全部可自定义配置（纯 dict，便于测试/落盘）。"""
        cv = self.canvas
        if not cv:
            return {}
        ppt = getattr(self, "ppt", None)
        state = ppt.normal_tool if ppt is not None and ppt.owns_live_page else cv.draw_state
        tool = state if state in self.TOOL_STATES else "PEN"
        return {
            "software_guard": copy.deepcopy(self.software_guard.value),
            "software_guard_identities": self.software_guard.export_identities(),
            "classisland": self.classisland.preferences,
            "automation": dict(self.automation.preferences),
            "ocr_bundle_dir": self.ocr_bundle_dir,
            "handwriting": {"enabled": self.ocr_enabled, "automatic": self.ocr_auto,
                            "output_mode": self.ocr_output_mode, "delay_ms": self.ocr_pause_ms,
                            "download_source": self.ocr_download_source},
            "toolbar_layout": copy.deepcopy(self.toolbar_button_layout),
            "notice_state": normalize_notice_state(self.notice_state),
            "whiteboard_auto_pen": bool(self.whiteboard_auto_pen),
            "infinite_whiteboard": self.infinite_whiteboard,
            "auto_dock_controls": bool(self.auto_dock_controls),
            "auto_dock_edge": self.auto_dock_edge if self.auto_dock_edge in ("left", "right") else "left",
            "autosave_interval_seconds": self.autosave_interval_seconds,
            "page_copy_placement": self.page_copy_placement,
            "preserve_original_images": self.preserve_original_images,
            "timer_alarm_volume": self.timer_alarm_volume,
            "annotation_screen": self.annotation_screen,
            "pen_defaults_enabled": bool(self.pen_defaults_enabled),
            "pen_defaults": normalize_presets(self.pen_defaults, PEN_STYLES, PEN_STYLE_OPTIONS),
            "last_annotate_tool": self.last_annotate_tool,
            "theme": self.theme_name,
            "color_scheme": self.color_scheme,
            "custom_color_schemes": copy.deepcopy(self.custom_color_schemes),
            "pen_color": cv.pen_color.name(),
            "pen_width": int(cv.pen_width),
            "pen_profiles": {style: dict(cv.pen_profile(style)) for style in PEN_STYLES},
            "pen_style": cv.pen_style if cv.pen_style in PEN_STYLES else "pen",
            "calligraphy_angle": int(cv.calligraphy_angle),
            "pen_options": {style: normalize_pen_options(style, cv.pen_options.get(style)) for style in PEN_STYLE_OPTIONS},
            "eraser_type": cv.eraser_type,
            "eraser_size": int(cv.eraser_size),
            "marker_color": cv.marker_color.name(),
            "marker_alpha_pct": int(self.marker_alpha_slider.value()),
            "marker_width": int(cv.marker_width),
            "laser_color": cv.laser_color.name(),
            "laser_width": int(cv.laser_width),
            "magnifier_zoom": float(cv.magnifier_zoom),
            "magnifier_size": int(cv.magnifier_size),
            "board_style": cv.board_style,
            "smart_shapes": bool(cv.smart_shapes_enabled),
            "smart_multitouch": bool(cv.smart_multitouch_enabled),
            "palm_eraser": dict(cv.palm_eraser.preferences),
            "speed_width": bool(cv.speed_width_enabled),
            "timer_mode": self.timer_mode,
            "timer_target": int(self.timer_target),
            "panel_x": int(self.x()),
            "panel_y": int(self.y()),
            "panel_screen": self.screen().name() if self.screen() else "",
            # 分体窗口位置
            "logo_x": int(self.logo_window.x()) if hasattr(self, 'logo_window') and self.logo_window else 100,
            "logo_y": int(self.logo_window.y()) if hasattr(self, 'logo_window') and self.logo_window else 100,
            "toolbar_x": int(self.toolbar_window.x()) if hasattr(self, 'toolbar_window') and self.toolbar_window else 100,
            "toolbar_y": int(self.toolbar_window.y()) if hasattr(self, 'toolbar_window') and self.toolbar_window else 100,
            "toolbar_detached": False,  # Compatibility with older config readers.
            "orientation": self.orientation,
            "draw_state": tool,
            "shape_type": cv.shape_type if cv.shape_type in self.SHAPE_TYPES else "LINE",
            "text_font_size": int(cv.text_font_size),
            "drawing_mode": bool(ppt.normal_drawing_mode if ppt is not None and ppt.owns_live_page
                                 else cv.is_drawing_mode),
            "ruler_calibrations": normalize_calibrations(cv.ruler_calibrations),
            # 5.5.0 外观与系统设置。注意：开机自启【不在这里】——它的真相在注册表里，
            # 存一份到配置文件就会出现「两处不一致该信谁」的问题。
            "ui_mode": self.ui_mode,
            "ui_radius": int(self.ui_radius),
            "ui_opacity": int(self.ui_opacity),
            "toolbar_material": self.toolbar_material,
            "submenu_animations_enabled": bool(self.submenu_animations_enabled),
            "calculator_history_retention": normalize_retention(self.calculator_history_retention),
            "calculator_last_mode": (self.calculator_last_mode
                                     if self.calculator_last_mode in CALCULATOR_MODES else "basic"),
            "calculator_angle_mode": self.calculator_angle_mode if self.calculator_angle_mode in ("deg", "rad") else "deg",
            "calculator_x": (int(self.calc_panel.x()) if self.calc_panel is not None
                             else (int(self._calculator_saved_pos[0]) if self._calculator_saved_pos else None)),
            "calculator_y": (int(self.calc_panel.y()) if self.calc_panel is not None
                             else (int(self._calculator_saved_pos[1]) if self._calculator_saved_pos else None)),
            "calculator_screen": (self.calc_panel.screen().name() if self.calc_panel is not None and self.calc_panel.screen()
                                  else (self._calculator_saved_screen or "")),
            "language": self.language,
            "ui_scale_percent": self.ui_scale_percent,
            "never_prompt_autosave_recovery": self.never_prompt_autosave_recovery,
            "update_check_enabled": bool(self.update_check_enabled),
            "update_channel": self.update_channel if self.update_channel in ("stable", "preview") else "stable",
            "update_source": self.update_source if self.update_source in UPDATE_SOURCES else "github",
        }

    def save_settings(self):
        """写入 data/config.json；原子替换，避免写到一半崩掉把配置写坏。"""
        health = getattr(self, "persistence_health", None)
        if getattr(self, "_profile_apply_in_progress", False):
            return
        try:
            runtime_file_path(CONFIG_FILE, write=True)
        except (ValueError, OSError) as exc:
            LOGGER.warning("Practice settings write rejected: %s", exc)
            if health is not None:
                health.failure("settings", exc)
            return
        settings = self.collect_settings()
        if not settings:
            return
        if getattr(self, "_last_settings_write", None) == (CONFIG_FILE, settings) and os.path.isfile(CONFIG_FILE) and (health is None or "settings" not in health.failures):
            return
        last_error = None
        for attempt in range(5):
            try:
                # Unique temp name + atomic replace; retries cover Windows file locks
                # (antivirus / concurrent autosave / explorer preview).
                atomic_write_json(CONFIG_FILE, settings)
                self._last_settings_write = (CONFIG_FILE, copy.deepcopy(settings))
                if health is not None:
                    health.success("settings")
                track_event("settings_saved", keys=len(settings))
                return
            except PermissionError as e:
                last_error = e
                time.sleep(0.05 * (attempt + 1))
            except OSError as e:
                # WinError 32 often surfaces as OSError on some Python builds.
                if getattr(e, "winerror", None) == 32 or e.errno in (13, 11):
                    last_error = e
                    time.sleep(0.05 * (attempt + 1))
                    continue
                last_error = e
                break
            except Exception as e:
                last_error = e
                break
        if health is not None:
            health.failure("settings", last_error)
        LOGGER.error("配置保存失败: %s", last_error)
        track_event("settings_save_failed", **error_metadata(last_error))

    def highlight_color_for(self, buttons, color_name):
        """按颜色值找到对应预设按钮高亮；不在预设里则高亮自定义（最后一个）按钮。"""
        target = buttons[-1]
        for btn in buttons[:-1]:
            if str(btn.property("color_val")).lower() == color_name.lower():
                target = btn
                break
        return target

    def restore_position(self):
        """启动时恢复面板位置，并钳制到当前可用屏幕。"""
        saved = getattr(self, "_saved_pos", None)
        if not saved:
            return False
        screens = []
        for screen in QGuiApplication.screens():
            geometry = screen.availableGeometry()
            screens.append({"name": screen.name(), "geometry": (geometry.left(), geometry.top(), geometry.width(), geometry.height())})
        selected = choose_screen(saved[0], saved[1], screens, getattr(self, "_saved_screen", None))
        if not selected:
            return False
        x, y = clamp_rect(saved[0], saved[1], self.width(), self.height(), selected["geometry"])
        self.move(x, y)
        return True

    def restore_tool(self, state):
        """恢复上次工具高亮；不弹子菜单。放大镜启动时无不到冻结帧，回退批注笔。"""
        mapping = {
            "PEN": self.btn_pen,
            "MARKER": self.btn_pen,
            "LASER": self.btn_pen,
            "ERASER": self.btn_eraser,
            "SELECT": self.btn_select,
            "TEXT": self.btn_text,
            "SHAPE": self.btn_shape,
        }
        if not isinstance(state, str) or state not in mapping:
            state = "PEN"
        self.canvas.draw_state = state
        self.set_active_tool(mapping[state])
        if state == "SHAPE":
            self.update_shape_buttons()
        if state == "LASER":
            self._laser_fade.start()

    def sync_settings_ui(self):
        """把已写入 canvas/slider 的值同步到预览条、高亮、选中粗细标签等。"""
        cv = self.canvas
        if not cv:
            return
        if hasattr(self, "color_preview"):
            self.color_preview.setStyleSheet(
                f"background-color: {cv.pen_color.name()}; border: 1px solid white;"
            )
        if self.color_buttons:
            self.update_button_highlight(self.highlight_color_for(self.color_buttons, cv.pen_color.name()))
        if getattr(self, "marker_color_buttons", None):
            self.highlight_marker_color(
                self.highlight_color_for(self.marker_color_buttons, cv.marker_color.name())
            )
        if getattr(self, "laser_color_buttons", None):
            self.highlight_laser_color(
                self.highlight_color_for(self.laser_color_buttons, cv.laser_color.name())
            )
        if hasattr(self, "label_w"):
            self.label_w.setText(trf("width_value", value=cv.pen_width))
        if hasattr(self, "laser_width_label"):
            self.laser_width_label.setText(trf("laser_dot", value=cv.laser_width))
        if hasattr(self, "laser_width_slider"):
            self.laser_width_slider.blockSignals(True)
            self.laser_width_slider.setValue(max(6, min(40, int(cv.laser_width))))
            self.laser_width_slider.blockSignals(False)
        if hasattr(self, "select_width_label"):
            self.select_width_label.setText(trf("width_value", value=cv.pen_width))
        if hasattr(self, "select_width_slider"):
            self.select_width_slider.blockSignals(True)
            self.select_width_slider.setValue(max(1, min(40, int(cv.pen_width))))
            self.select_width_slider.blockSignals(False)
        self.sync_settings_panel()
        if self.handwriting_settings_widget is not None:
            self.handwriting_settings_widget.refresh()
        self.update_magnifier_ui()
        self.update_timer_ui()
        self.update_shape_buttons()
        self.refresh_ui()

    def load_settings(self, *, values=None):
        """加载配置文件，带容错处理和默认值回退。"""
        self._saved_pos = None
        self._saved_screen = None
        cv = self.canvas

        default_settings = self.collect_settings()
        from palm_eraser import normalize_preferences
        default_settings["palm_eraser"] = normalize_preferences(None)
        default_settings["toolbar_material"] = "frost"
        default_settings["automation"] = {"enabled": False}
        # Old configurations always select classic, including a reload after a new scheme.
        default_settings["color_scheme"] = "classic"
        default_settings.update(language="auto", ui_scale_percent=100,
                                preserve_original_images=True,
                                auto_dock_controls=True,
                                auto_dock_edge="left",
                                never_prompt_autosave_recovery=False,
                                submenu_animations_enabled=True,
                                calculator_history_retention="session",
                                calculator_last_mode="basic",
                                calculator_angle_mode="deg")
        default_settings.setdefault("marker_alpha_pct", 35)
        default_settings.setdefault("timer_mode", "DOWN")
        default_settings.setdefault("timer_target", 10)
        default_settings.setdefault("draw_state", "PEN")
        default_settings.setdefault("shape_type", "LINE")
        default_settings.setdefault("text_font_size", 24)
        default_settings.setdefault("drawing_mode", True)

        settings = default_settings.copy()

        try:
            if values is not None:
                settings = copy.deepcopy(values)
            elif os.path.exists(CONFIG_FILE):
                with open(runtime_file_path(CONFIG_FILE), encoding="utf-8-sig") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict):
                        settings.update(loaded)
                        if "pen_profiles" not in loaded:
                            settings.pop("pen_profiles", None)
                    else:
                        track_event("config_invalid_format")
            else:
                track_event("config_not_found", using_defaults=True)
        except json.JSONDecodeError as e:
            track_event("config_parse_error", **error_metadata(e))
        except Exception as e:
            track_event("config_load_error", **error_metadata(e))

        preferences = InterfacePreferences.from_settings(settings)
        from toolbar_materials import normalize_material
        self.toolbar_material = normalize_material(settings.get("toolbar_material"))
        from toolbar_layout import normalize_layout
        self.toolbar_button_layout = normalize_layout(settings.get('toolbar_layout'))
        self.language = preferences.language
        self.ui_scale_percent = preferences.ui_scale_percent
        self.never_prompt_autosave_recovery = preferences.never_prompt_autosave_recovery
        submenu_animations = settings.get("submenu_animations_enabled")
        self.set_submenu_animations_enabled(
            submenu_animations if isinstance(submenu_animations, bool) else True,
            persist=False,
        )
        self.calculator_history_retention = normalize_retention(
            settings.get("calculator_history_retention"))
        calculator_mode = settings.get("calculator_last_mode")
        self.calculator_last_mode = calculator_mode if calculator_mode in CALCULATOR_MODES else "basic"
        calculator_angle = settings.get("calculator_angle_mode")
        self.calculator_angle_mode = calculator_angle if calculator_angle in ("deg", "rad") else "deg"
        calculator_x, calculator_y = settings.get("calculator_x"), settings.get("calculator_y")
        valid_x = isinstance(calculator_x, int) and not isinstance(calculator_x, bool)
        valid_y = isinstance(calculator_y, int) and not isinstance(calculator_y, bool)
        self._calculator_saved_pos = ((calculator_x if valid_x else 0, calculator_y if valid_y else 0)
                                      if valid_x or valid_y else None)
        calculator_screen = settings.get("calculator_screen")
        self._calculator_saved_screen = calculator_screen if isinstance(calculator_screen, str) else None
        self.set_autosave_interval(settings.get("autosave_interval_seconds", AUTOSAVE_INTERVAL), persist=False)
        self.set_timer_alarm_volume(settings.get("timer_alarm_volume", 100), persist=False)
        self.set_page_copy_placement(settings.get("page_copy_placement", "after"), persist=False)
        self.set_preserve_original_images(settings.get("preserve_original_images", True), persist=False)
        self.set_annotation_screen(settings.get("annotation_screen", ""), persist=False, apply=False)
        self.notice_state = normalize_notice_state(settings.get("notice_state"))
        self.whiteboard_auto_pen = settings.get("whiteboard_auto_pen") if isinstance(settings.get("whiteboard_auto_pen"), bool) else True
        self.infinite_whiteboard = settings.get("infinite_whiteboard", True) is not False
        dock_enabled = settings.get("auto_dock_controls", True)
        self.auto_dock_controls = dock_enabled if isinstance(dock_enabled, bool) else True
        dock_edge = settings.get("auto_dock_edge")
        self.auto_dock_edge = dock_edge if dock_edge in ("left", "right") else "left"
        self.pen_defaults_enabled = settings.get("pen_defaults_enabled") if isinstance(settings.get("pen_defaults_enabled"), bool) else False
        self.pen_defaults = normalize_presets(settings.get("pen_defaults"), PEN_STYLES, PEN_STYLE_OPTIONS)
        remembered = settings.get("last_annotate_tool")
        self.last_annotate_tool = remembered if remembered in ("PEN", "MARKER", "LASER") else "PEN"
        try:
            mode = settings.get("theme")
            if not isinstance(mode, str) or mode not in self.THEMES:
                mode = self.theme_name
            self.custom_color_schemes = normalize_custom_schemes(settings.get("custom_color_schemes"))
            scheme = settings.get("color_scheme")
            if (not isinstance(scheme, str) or
                    scheme not in self.COLOR_SCHEMES and scheme not in self.custom_color_schemes):
                scheme = "classic"
            if (mode, scheme) != (self.theme_name, self.color_scheme):
                self.theme_name, self.color_scheme = mode, scheme
                self.theme = self.theme_for(mode, scheme, self.custom_color_schemes)
                self.apply_theme()

            # 旧配置的共享值迁移为独立副本，新配置逐笔验证，损坏的一项不影响其他笔。
            saved_profiles = settings.get("pen_profiles", {})
            if not isinstance(saved_profiles, dict):
                saved_profiles = {}
            legacy_color = QColor(str(settings.get("pen_color", "#ff4757")))
            legacy_width = _coerce_bounded_float(settings.get("pen_width", 4), 4, 1, 40)
            legacy_speed = settings.get("speed_width", True)
            for style in PEN_STYLES:
                profile = saved_profiles.get(style, {})
                if not isinstance(profile, dict):
                    profile = {}
                color = QColor(str(profile.get("color", legacy_color.name() if legacy_color.isValid() else "#ff4757")))
                speed = profile.get("speed_width", legacy_speed)
                cv.pen_profiles[style] = {
                    "color": color.name() if color.isValid() else "#ff4757",
                    "width": int(_coerce_bounded_float(profile.get("width", legacy_width), legacy_width, 1, 40)),
                    "speed_width": speed if isinstance(speed, bool) else True,
                }
            if settings.get("pen_style") in PEN_STYLES:
                cv.pen_style = settings["pen_style"]
            self.pen_slider.blockSignals(True)
            self.pen_slider.setValue(cv.pen_width)
            self.pen_slider.blockSignals(False)
            saved_options = settings.get("pen_options", {})
            if not isinstance(saved_options, dict):
                saved_options = {}
            cv.pen_options = {style: normalize_pen_options(style, saved_options.get(style)) for style in PEN_STYLE_OPTIONS}
            nib = settings.get("calligraphy_angle")
            if isinstance(nib, int) and not isinstance(nib, bool) and 0 <= nib <= 180:
                cv.calligraphy_angle = nib
            self.nib_slider.blockSignals(True)
            self.nib_slider.setValue(cv.calligraphy_angle)
            self.nib_slider.blockSignals(False)
            self.nib_label.setText(trf("nib_angle_value", value=cv.calligraphy_angle))
            self.update_pen_style_controls()
            if settings.get("eraser_type") in ("CIRCLE", "STROKE"):
                self.set_eraser_type(settings["eraser_type"])
            cv.eraser_size = int(_coerce_bounded_float(settings.get("eraser_size"), cv.eraser_size, 1, 200))
            self.e_slider.blockSignals(True)
            self.e_slider.setValue(cv.eraser_size)
            self.e_slider.blockSignals(False)

            marker_color = QColor(str(settings.get("marker_color", cv.marker_color.name())))
            if marker_color.isValid():
                cv.marker_color = marker_color
            alpha_pct = int(_coerce_bounded_float(settings.get("marker_alpha_pct"), 35, 10, 90))
            self.marker_alpha_slider.blockSignals(True)
            self.marker_alpha_slider.setValue(alpha_pct)
            self.marker_alpha_slider.blockSignals(False)
            cv.marker_alpha = max(10, min(255, round(alpha_pct * 255 / 100)))
            if hasattr(self, "marker_alpha_label"):
                self.marker_alpha_label.setText(trf("opacity_value", value=alpha_pct))
            cv.marker_width = int(_coerce_bounded_float(settings.get("marker_width"), cv.marker_width, 1, 80))
            self.marker_width_slider.blockSignals(True)
            self.marker_width_slider.setValue(cv.marker_width)
            self.marker_width_slider.blockSignals(False)
            if hasattr(self, "marker_width_label"):
                self.marker_width_label.setText(trf("width_value", value=cv.marker_width))
            if hasattr(self, "e_label"):
                self.e_label.setText(trf("sensitivity_value", value=cv.eraser_size))

            laser_color = QColor(str(settings.get("laser_color", cv.laser_color.name())))
            if laser_color.isValid():
                cv.laser_color = laser_color
            cv.laser_width = int(_coerce_bounded_float(settings.get("laser_width"), cv.laser_width, 6, 40))
            if hasattr(self, "laser_width_slider"):
                self.laser_width_slider.blockSignals(True)
                self.laser_width_slider.setValue(cv.laser_width)
                self.laser_width_slider.blockSignals(False)

            zoom = _coerce_bounded_float(settings.get("magnifier_zoom"), cv.magnifier_zoom, cv.MAGNIFIER_ZOOM_MIN, cv.MAGNIFIER_ZOOM_MAX)
            cv.magnifier_zoom = max(cv.MAGNIFIER_ZOOM_MIN, min(cv.MAGNIFIER_ZOOM_MAX, zoom))
            cv.magnifier_size = int(_coerce_bounded_float(settings.get("magnifier_size"), cv.magnifier_size, 80, 600))
            self.mag_size_slider.blockSignals(True)
            self.mag_size_slider.setValue(cv.magnifier_size)
            self.mag_size_slider.blockSignals(False)

            if settings.get("board_style") in ("WHITE", "BLACK"):
                cv.board_style = settings["board_style"]
            smart = settings.get("smart_shapes")
            if isinstance(smart, bool):
                cv.smart_shapes_enabled = smart
            # 多指书写：5.5.0 起设置页里有开关了（之前只能改配置文件）；缺省保持开启。
            multitouch = settings.get("smart_multitouch")
            if isinstance(multitouch, bool):
                cv.smart_multitouch_enabled = multitouch
            cv.palm_eraser.configure(settings.get("palm_eraser"))
            # 速度→宽度已随 pen_profiles 按笔形恢复。
            if settings.get("timer_mode") in ("UP", "DOWN"):
                self.timer_mode = settings["timer_mode"]
            target = settings.get("timer_target")
            if isinstance(target, int) and 0 < target <= 99 * 60 + 59:
                self.timer_target = target
                self.timer_left = float(target) if self.timer_mode == "DOWN" else 0.0
            if settings.get("shape_type") in self.SHAPE_TYPES:
                cv.shape_type = settings["shape_type"]
            font_size = settings.get("text_font_size")
            if isinstance(font_size, int) and 8 <= font_size <= 200:
                cv.text_font_size = font_size
            drawing_mode = settings.get("drawing_mode")
            if isinstance(drawing_mode, bool):
                self.set_drawing_mode(drawing_mode)
            cv.ruler_calibrations = normalize_calibrations(settings.get("ruler_calibrations", {}))
            legacy = settings.get("ruler_calibration")
            if not cv.ruler_calibrations and isinstance(legacy, dict) and valid_pixels_per_mm(legacy.get("px_per_mm")):
                current_key, _, _ = cv.current_screen_calibration()
                cv.ruler_calibrations[current_key] = {
                    "screen_key": current_key,
                    "px_per_mm": float(legacy["px_per_mm"]),
                    "known_length_mm": float(legacy.get("known_length_mm", 100.0)),
                    "dpr": 1.0,
                    "logical_dpi": 96.0,
                    "geometry": [],
                }
            cv.refresh_speed_scale()     # 读回校准后刷新速度映射的物理尺度
            self.update_ruler_calibration_label()
            self.restore_tool(settings.get("draw_state", "PEN"))
            # 方向要在读回位置之前恢复：横竖版尺寸不同，restore_position 得按最终尺寸钳制
            saved_orientation = settings.get("orientation")
            if saved_orientation in ("portrait", "landscape"):
                self.set_orientation(saved_orientation)
            px, py = settings.get("panel_x"), settings.get("panel_y")
            if isinstance(px, int) and isinstance(py, int):
                self._saved_pos = (px, py)
            self._saved_screen = settings.get("panel_screen") if isinstance(settings.get("panel_screen"), str) else None

            # 分体窗口位置恢复
            logo_x, logo_y = settings.get("logo_x"), settings.get("logo_y")
            if isinstance(logo_x, int) and isinstance(logo_y, int):
                if hasattr(self, 'logo_window') and self.logo_window:
                    self.logo_window.move(logo_x, logo_y)
                    self._split_position_restored = True
                    # Older versions persisted accidental touch drags as a split
                    # layout. Keep the LOGO anchor and rebuild its attached toolbar.
                    self._toolbar_detached = False
                    self._toolbar_saved_pos = None
                    self._sync_split_geometry()

            # --- 5.5.0 外观设置 ---
            # 顺序有讲究：圆角先于 UI 模式。set_ui_mode 会切换可见的那棵树并
            # _resize_to_content()，圆角在那之后再改就要多一次重排。
            radius = settings.get("ui_radius")
            if isinstance(radius, int) and not isinstance(radius, bool):
                self.set_ui_radius(radius, persist=False)
            opacity = settings.get("ui_opacity")
            if isinstance(opacity, int) and not isinstance(opacity, bool):
                self.set_ui_opacity(opacity, persist=False)
            # UI模式统一为图标式，旧配置中的classic/icon均迁移为icon
            ui_mode = settings.get("ui_mode")
            if ui_mode in ("classic", "icon"):
                self.set_ui_mode("icon", persist=False)
            else:
                self.set_ui_mode("icon", persist=False)
            update_check = settings.get("update_check_enabled")
            # 旧版的 False 表示完全禁用更新请求，尊重既有偏好；新安装默认自动检查。
            if isinstance(update_check, bool):
                self.update_check_enabled = update_check
            update_source = settings.get("update_source")
            if update_source in ("github", "gitcode"):
                self.update_source = update_source
                self._release_notes.set_source(update_source,
                    lambda tag, source=update_source: fetch_release_notes(tag, source=source))
            update_channel = settings.get("update_channel")
            if update_channel in ("stable", "preview"):
                self.update_channel = update_channel
            if self.update_check_enabled and self.runtime_context.updates:
                self.update_check_timer.start()
            else:
                self.update_check_timer.stop()

            if values is None:
                self.apply_current_pen_default()
            if getattr(self, "pen_defaults_editor", None) is not None:
                self.pen_defaults_editor.set_presets(self.pen_defaults)
            self.software_guard.load(settings)
            self.classisland.load_preferences(settings.get("classisland"))
            self.automation.load_preferences(settings.get("automation"))
            path = settings.get("ocr_bundle_dir", "")
            self.ocr_bundle_dir = path if isinstance(path, str) and len(path) <= 32768 else ""
            handwriting = settings.get("handwriting", {})
            if not isinstance(handwriting, dict):
                handwriting = {}
            self.ocr_enabled = handwriting.get("enabled") is True
            self.ocr_auto = handwriting.get("automatic") is True
            mode = handwriting.get("output_mode", "add")
            self.ocr_output_mode = mode if mode in ("add", "replace") else "add"
            pause = handwriting.get("delay_ms", 1200)
            self.ocr_pause_ms = max(500, min(5000, pause)) if type(pause) is int else 1200
            source = handwriting.get("download_source", "gitcode")
            self.ocr_download_source = source if source in ("gitcode", "github") else "gitcode"
            if self.handwriting_ocr is not None:
                self.handwriting_ocr.preferences_changed()
                self.handwriting_ocr.adapter.bundle_dir = self.ocr_bundle_dir
            self.sync_settings_ui()
            if self.annotation_screen:
                self.apply_annotation_screen()
            track_event("settings_loaded", tool=cv.draw_state, theme=self.theme_name)
            return True
        except Exception as e:
            track_event("settings_apply_failed", **error_metadata(e))
            return False

    def auto_save(self):
        """Compare revisions first, snapshot on the GUI thread, write off-thread."""
        if not self.canvas or self._autosave_stopping:
            return
        if self.image_annotation is not None and self.image_annotation.live:
            return  # Camera frames are transient; no autosave until frozen.
        self._poll_autosave()
        if self._autosave_future is not None:
            return  # One in-flight snapshot, never an unbounded queue of pages.
        self.save_settings()
        try:
            runtime_directory_path(AUTOSAVE_DIR)
            signature = (self._document_generation, self.canvas.document_signature())
            if signature == getattr(self, "_last_autosave_signature", None):
                return
            pages = self.canvas.serialized_document_pages()
            if not any(page_has_content(page) for page in pages):
                return
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filepath = os.path.join(AUTOSAVE_DIR, f"autosave_{timestamp}.json.gz")
            suffix = 1
            while os.path.exists(filepath):
                filepath = os.path.join(AUTOSAVE_DIR, f"autosave_{timestamp}_{suffix}.json.gz")
                suffix += 1
            data = make_project_data(
                pages=pages, current_page=self.canvas.document_current_page(),
                whiteboard_mode=self.canvas.whiteboard_mode,
                board_style=self.canvas.board_style, app_version=APP_VERSION,
                kind=AUTOSAVE_KIND,
            )
            data["timestamp"] = timestamp
            if self._autosave_executor is None:
                self._autosave_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="msd-autosave")
            self._autosave_error = None
            self._autosave_job = (signature, filepath, len(pages))
            # data contains only detached primitives. Neither Qt widgets nor live
            # dicts/formula trees are accessed from the worker.
            filepath = runtime_file_path(filepath, write=True)
            self._autosave_future = self._autosave_executor.submit(write_runtime_autosave, filepath, data)
            self._autosave_poll_timer.start()
        except Exception as exc:
            self._autosave_error = str(exc)
            self.persistence_health.failure("autosave", exc)
            LOGGER.exception("自动保存快照失败")
            track_event("autosave_failed", **error_metadata(exc))

    def _poll_autosave(self):
        future = self._autosave_future
        if future is None or not future.done():
            return
        signature, filepath, count = self._autosave_job
        self._autosave_future = None
        self._autosave_job = None
        self._autosave_poll_timer.stop()
        try:
            future.result()
            if signature[0] == self._document_generation:
                self._last_autosave_signature = signature
            self._autosave_error = None
            self.persistence_health.success("autosave")
            self._cleanup_autosave_files()
            track_event("autosave_success", pages=count, bytes=os.path.getsize(filepath))
        except Exception as exc:
            self._autosave_error = str(exc)
            self.persistence_health.failure("autosave", exc)
            LOGGER.exception("自动保存写入失败")
            track_event("autosave_failed", **error_metadata(exc))

    def wait_for_autosave(self, timeout=None):
        """Drain an existing job during shutdown/tests, never start another."""
        future = self._autosave_future
        if future is not None:
            try:
                future.result(timeout=timeout)
            except TimeoutError:
                return False
            except Exception:
                pass  # _poll_autosave records failure without marking it saved.
            self._poll_autosave()
        return self._autosave_error is None

    def shutdown_autosave(self):
        self._autosave_stopping = True
        self._autosave_poll_timer.stop()
        self.wait_for_autosave()
        if self._autosave_executor is not None:
            self._autosave_executor.shutdown(wait=True)
            self._autosave_executor = None

    def _list_autosave_files(self):
        """自动保存列表，新→旧。

        排序键必须与 _autosave_created_at 同源（文件名里的时间戳），不能用 mtime：
        同一秒写入的多份文件 mtime 完全相同，(mtime, path) 元组排序会退化成按路径比，
        于是「index 0」不再是最新那份——清理时那句「永远保留最新一份」实测保住的是
        【最旧】的一份，超过 72 小时的反而留了下来。
        """
        files = []
        try:
            for filename in os.listdir(runtime_directory_path(AUTOSAVE_DIR)):
                if filename.startswith("autosave_") and filename.endswith((".json", ".json.gz")):
                    filepath = runtime_file_path(os.path.join(AUTOSAVE_DIR, filename))
                    files.append((self._autosave_created_at(filepath), filepath))
        except (OSError, ValueError):
            return []
        files.sort(key=lambda item: item[0], reverse=True)
        return files

    def _latest_restorable_autosave(self):
        """找最近一份「有内容」的自动保存；坏文件/空文件跳过。"""
        for _, filepath in self._list_autosave_files():
            try:
                data = read_json_maybe_gz(filepath)
                data = normalize_project_data(data, kind=AUTOSAVE_KIND)
                pages = data.get("pages") or []
                if any(page_has_content(page) for page in pages):
                    return filepath, data
            except Exception as exc:
                LOGGER.warning("跳过无效自动保存 %s: %s", os.path.basename(filepath), exc)
        return None, None

    def apply_autosave_data(self, data):
        """把 autosave JSON 灌回画布（启动恢复用）。"""
        cv = self.canvas
        if not cv or not data:
            return False
        pages_data = data.get("pages") or []
        if not pages_data:
            return False
        data = normalize_project_data(data)
        pages = [deserialize_page(page) for page in data['pages']]
        board_style = data.get("board_style")
        if board_style in ("WHITE", "BLACK"):
            cv.board_style = board_style
        current = int(data.get("current_page", 0) or 0)
        current = max(0, min(len(pages) - 1, current))
        cv._cancel_all_pointers()
        cv._cancel_smart_recognition(drop_pending=True)
        cv.flush_pending_snapshot()
        cv.restore_document_pages(pages, current, bool(data.get('whiteboard_mode')))
        cv._serialized_page_cache.clear()
        self.project_path = None
        self.project_dirty = True
        self._saved_document_signature = None
        self._last_autosave_signature = None
        self._document_generation += 1
        cv.reset_history()
        self.update_whiteboard_ui()
        self.update_history_ui()
        self.sync_selection_controls()
        self.position_selection_panel(QRectF())
        return True

    def offer_autosave_restore(self):
        """Ordinary startup recovery never runs in a practice process."""
        if not self.runtime_context.ordinary_recovery or self.never_prompt_autosave_recovery:
            return False
        return self._restore_history_operation()


    def open_recovery_from_file_panel(self):
        """An explicit manual entry may preview only this practice's private history."""
        self.maybe_show_teaching_context_hint("file.recovery")
        if self.runtime_context.paths.practice and not self.runtime_context.ui_active:
            return False
        with teaching_document_action(self, ("recovery.previewed", "recovery.applied")):
            self.show_only_sub(None)
            return self._restore_history_operation(allow_private=True)


    def _restore_history_operation(self, *, allow_private=False):
        if not self.canvas or self._document_transition_active:
            return False
        with teaching_document_action(self, ("recovery.previewed", "recovery.applied")) as events:
            preview_operation = events.operation("recovery.previewed") if events is not None else None
            restore_operation = events.operation("recovery.applied") if events is not None else None
            ok, outcome, details, preview = self._offer_autosave_restore_result(allow_private=allow_private)
            if events is not None:
                if preview is not None:
                    preview_details = dict(preview, returned_without_restore=outcome == "cancelled")
                    events.emit_result(preview_operation, "recovery.previewed", "success", preview_details)
                events.emit_result(restore_operation, "recovery.applied", outcome, details)
            return ok


    def _offer_autosave_restore_result(self, *, allow_private=False):
        private_allowed = (allow_private and self.runtime_context.paths.practice
                           and self.runtime_context.ui_active)
        if not self.runtime_context.ordinary_recovery and not private_allowed:
            return False, "failed", {}, None
        candidates = [path for _, path in self._list_autosave_files()]
        if not candidates:
            return False, "failed", {}, None
        self._document_transition_active = True
        self.pause_callbacks()
        dialog = None
        preview_style = ["WHITE"]
        preview = [None]
        try:
            def load_data(path):
                path = runtime_file_path(path)
                data = normalize_project_data(read_json_maybe_gz(path), kind=AUTOSAVE_KIND)
                if not any(page_has_content(page) for page in data["pages"]):
                    raise ValueError("empty autosave")
                preview_style[0] = data["board_style"]
                return data

            def render_preview(page, size):
                return self.canvas.render_page_pixmap(deserialize_page(page), size,
                                                      board_style=preview_style[0])

            def record_preview(path, page, pages):
                path = runtime_file_path(path)
                preview[0] = {"version": os.path.basename(path), "page": page, "pages": pages}

            dialog = RecoveryDialog(candidates, load_data, render_preview, self)
            dialog.preview_ready.connect(record_preview)
            if dialog.preview_state is not None:
                record_preview(*dialog.preview_state)
            if dialog.selected_data is None:
                return False, "failed", {}, preview[0]
            dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
            dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
            self.raise_floating(dialog, bind_owner=False)
            if dialog.exec() != QDialog.DialogCode.Accepted or dialog.selected_data is None:
                track_event("autosave_restore_declined")
                return False, "cancelled", {}, preview[0]
            if not self.confirm_unsaved_changes(tr("restore_autosave")):
                return False, "cancelled", {}, preview[0]
            selected_path = runtime_file_path(dialog.selected_path)
            data = dialog.selected_data
            ok = self.apply_autosave_data(data)
            track_event("autosave_restored" if ok else "autosave_restore_empty", pages=len(data["pages"]))
            details = {"version": os.path.basename(selected_path), "pages": len(data["pages"])} if ok else {}
            return ok, "success" if ok else "failed", details, preview[0]
        except Exception as exc:
            track_event("autosave_restore_failed", **error_metadata(exc))
            notify_user(self, tr("restore_failed"), str(exc), level="warning", exc=exc)
            return False, "failed", {}, preview[0]
        finally:
            if dialog is not None:
                dialog.hide()
                dialog.deleteLater()
            self._document_transition_active = False
            self.resume_callbacks()

    AUTOSAVE_KEEP_HOURS = 72        # 保留最近三天的自动保存
    # 数量上限。光按 72 小时保留是不够的：每 30 秒一份，三天就是 8640 份，
    # 即使压缩后每份 0.4MB 也有 3GB 以上——比原来「只留 5 份」还糟。
    # 400 份约合 3.3 小时连续书写，最坏情况占用百来 MB。
    AUTOSAVE_KEEP_MAX = 400

    def _autosave_created_at(self, filepath):
        """取自动保存的创建时刻。

        优先解析文件名里的时间戳（autosave_20260817_140717.json.gz）——那是写盘那一刻，
        而 mtime/ctime 会被复制、备份、同步工具改写，按它清理可能误删。
        解析不出来再退回文件系统时间。
        """
        name = os.path.basename(filepath)
        stamp = name[len("autosave_"):].split(".", 1)[0]
        # 同秒冲突时文件名会带 _1/_2 序号，取前两段（日期_时间）即可
        parts = stamp.split("_")
        if len(parts) > 2:
            stamp = "_".join(parts[:2])
        try:
            return datetime.strptime(stamp, "%Y%m%d_%H%M%S").timestamp()
        except ValueError:
            pass
        for getter in (os.path.getctime, os.path.getmtime):
            try:
                return getter(filepath)
            except OSError:
                continue
        return 0.0

    def _cleanup_autosave_files(self, keep_hours=None, keep_max=None):
        """删掉超过保留窗口、或超出数量上限的自动保存。

        至少保留最新的一份：用户隔一周回来打开，也该有东西可恢复，而不是因为
        「全都超过 72 小时」被清空。
        """
        keep_hours = self.AUTOSAVE_KEEP_HOURS if keep_hours is None else keep_hours
        keep_max = self.AUTOSAVE_KEEP_MAX if keep_max is None else keep_max
        removed = 0
        try:
            files = self._list_autosave_files()      # 已按新→旧排序
            cutoff = time.time() - keep_hours * 3600
            for index, (_, filepath) in enumerate(files):
                if index == 0:
                    continue                          # 最新一份永远留着
                too_old = self._autosave_created_at(filepath) < cutoff
                too_many = index >= keep_max
                if not (too_old or too_many):
                    continue
                try:
                    os.remove(runtime_file_path(filepath))
                    removed += 1
                except OSError as exc:
                    # 原来这里的 handler 引用了未定义的 e，删除失败会抛 NameError
                    # 把整个清理带崩，反而更糟。
                    track_event("autosave_cleanup_failed", **error_metadata(exc))
            if removed:
                track_event("autosave_cleanup", removed=removed, kept=len(files) - removed)
        except Exception as exc:
            track_event("autosave_cleanup_failed", **error_metadata(exc))

    def active_screen(self, *widgets):
        """Return the QScreen under the first given widget, else panel/canvas, else primary."""
        candidates = list(widgets) + [getattr(self, "canvas", None), self]
        for widget in candidates:
            if widget is None:
                continue
            try:
                screen = widget.screen()
            except Exception:
                screen = None
            if screen is not None:
                return screen
            try:
                center = widget.frameGeometry().center()
                screen = QGuiApplication.screenAt(center)
            except Exception:
                screen = None
            if screen is not None:
                return screen
        return QApplication.primaryScreen()

    def screen_geometry(self, *widgets):
        screen = self.active_screen(*widgets)
        if screen is None:
            return None
        return screen.availableGeometry()

    def grab_screen(self):
        """抓取当前画布所在屏幕（含已画好的批注），抓取前把面板/浮窗藏起来避免入镜。"""
        self._stop_submenu_animations(hide_overlay=True, snap_open=True)
        if not self.runtime_context.desktop_capture:
            return self.canvas.render_page_pixmap(self.canvas.live_page(), self.canvas.size())
        select_visible = self.select_panel.isVisible()
        menu_visible = self.menu_panel.isVisible()
        mini_visible = self.mini_timer.isVisible()
        calc_visible = bool(self.calc_panel and self.calc_panel.isVisible())
        roster_visible = bool(self.roster_panel and self.roster_panel.isVisible())
        thumb_visible = bool(getattr(self, "thumbnail_panel", None) and self.thumbnail_panel.isVisible())
        text_visible = bool(getattr(self, "text_panel", None) and self.text_panel.isVisible())
        proj_visible = bool(self._name_projection is not None and self._name_projection.isVisible())
        try:
            # 抓屏期间 timer_clock 仍在跑，禁止它把迷你计时器拉回画面；
            # timer.stop/hide 必须在 try 内，否则一旦中间任意步骤抛异常，
            # _grabbing 会卡在 True（bind_topmost_stack 永久早退）+ 面板被隐藏
            # + 心跳停摆，面板就永久无法操作。
            self._grabbing = True
            self.timer.stop()                        # 等待期间别让心跳把面板又拉回画面
            self.hide()
            if select_visible:
                self.select_panel.hide()
            if menu_visible:
                self.menu_panel.hide()
            if mini_visible:
                self.mini_timer.hide()
            if calc_visible:
                self.calc_panel.hide()
            if roster_visible:
                self.roster_panel.hide()
            if thumb_visible:
                self.thumbnail_panel.hide()
            if text_visible:
                self.text_panel.hide()
            if proj_visible:
                self._name_projection.hide()
            QApplication.processEvents()
            loop = QEventLoop()                      # 给合成器一点时间，否则可能拍到残影
            QTimer.singleShot(120, loop.quit)
            loop.exec()
            screen = self.target_screen()
            if screen is None:
                raise RuntimeError(tr("no_screen"))
            geometry = screen.geometry()
            pixmap = QPixmap()
            # Prefer grabbing the virtual desktop once, then crop to the target
            # monitor. On Windows multi-monitor setups this is more reliable than
            # screen.grabWindow offsets, which some drivers treat inconsistently.
            primary = QApplication.primaryScreen()
            if primary is not None:
                try:
                    desktop = primary.virtualGeometry()
                    full = primary.grabWindow(
                        0,
                        desktop.x(),
                        desktop.y(),
                        desktop.width(),
                        desktop.height(),
                    )
                    if not full.isNull() and full.width() > 1:
                        left = geometry.x() - desktop.x()
                        top = geometry.y() - desktop.y()
                        cropped = full.copy(left, top, geometry.width(), geometry.height())
                        if not cropped.isNull() and cropped.width() > 1:
                            pixmap = cropped
                except Exception as exc:
                    LOGGER.warning("virtual-desktop grab failed: %s", exc)
            if pixmap.isNull():
                try:
                    pixmap = screen.grabWindow(0, 0, 0, geometry.width(), geometry.height())
                except TypeError:
                    pixmap = screen.grabWindow(0)
            if pixmap.isNull() and primary is not None and primary is not screen:
                pixmap = primary.grabWindow(0)
            if pixmap.isNull():
                raise RuntimeError(tr("no_screen"))
            track_event(
                "screen_grabbed",
                screen=screen.name(),
                width=pixmap.width(),
                height=pixmap.height(),
                geometry=[geometry.x(), geometry.y(), geometry.width(), geometry.height()],
            )
            return pixmap
        finally:
            self._grabbing = False
            self.show()
            if select_visible:
                self.select_panel.show()
            if menu_visible:
                self.menu_panel.show()
            if mini_visible:
                self.mini_timer.show()
            if calc_visible:
                self.calc_panel.show()
            if roster_visible:
                self.roster_panel.show()
            if thumb_visible:
                self.thumbnail_panel.show()
                # 抓屏隐藏缩略图期间，实时定时器的一拍会看到 panel 不可见并自停；
                # 恢复面板时必须同步复活，否则之后落墨缩略图不再更新。
                self._thumbnail_live_timer.start()
            if text_visible:
                self.text_panel.show()
            if proj_visible:
                self._name_projection.show()
                force_topmost(self._name_projection.winId())
            self.timer.start(self.HEARTBEAT_MS)
            self._bound_key = None      # 抓屏期间这些窗口被 hide/show 过，owner 需重绑
            self.heartbeat_refresh()
            # 逐个重新钉到画布之上：Qt 在 show() 时可能清掉我们设的 owner，
            # 只靠一次 heartbeat 的缓存判断会漏掉它们（见 raise_floating）。
            for restored, was_visible in (
                (self.select_panel, select_visible),
                (self.menu_panel, menu_visible),
                (self.mini_timer, mini_visible),
                (self.calc_panel, calc_visible),
                (self.roster_panel, roster_visible),
                (getattr(self, "thumbnail_panel", None), thumb_visible),
                (getattr(self, "text_panel", None), text_visible),
            ):
                if was_visible:
                    self.raise_floating(restored)

    def save_project(self, path=None):
        with teaching_document_operation(self, "project.saved") as (events, operation):
            return self._save_project_operation(path, events, operation)

    def _save_project_operation(self, path=None, events=None, operation=None):
        if not self.canvas:
            return False
        if self.media_window is not None and not sip.isdeleted(self.media_window):
            self.media_window.stop_live()
        previous_path = self.project_path
        modified_before = self.has_unsaved_changes() if operation is not None else False
        if path is None:
            path = self.project_path
        if not path:
            practice = self.runtime_context.paths.practice
            default = str(self.runtime_context.paths.data_dir / "1.msd") if practice else ""
            # The split control panel is a 1x1 shell; attach the private chooser
            # to the visible canvas so it remains above its topmost owner.
            owner = self.canvas if practice else self
            path, _ = QFileDialog.getSaveFileName(owner, tr("save_project"), default, tr("project_filter_save"))
        if not path:
            if events is not None:
                events.emit_result(operation, "project.saved", "cancelled", {})
            return False
        try:
            path = runtime_file_path(path, write=True)
            pages = self.canvas.serialized_document_pages()
            data = make_project_data(pages=pages, current_page=self.canvas.document_current_page(), whiteboard_mode=self.canvas.whiteboard_mode, board_style=self.canvas.board_style, app_version=APP_VERSION, metadata={"title": os.path.basename(path)})
            atomic_write_generated_project(path, data)
            self.project_path = path
            if getattr(self, "runtime_context", RUNTIME_CONTEXT).paths.practice:
                self._teaching_last_saved_project = path
            self.project_dirty = False
            self._saved_document_signature = self.canvas.document_signature()
            self.setWindowTitle(f"{tr('app')} - {os.path.basename(path)}")
            track_event("project_saved", pages=len(pages))
            if events is not None:
                events.emit_result(operation, "project.saved", "success",
                                   {"pages": len(pages), "path": os.path.basename(path), "action": "save",
                                    "reuse_path": previous_path is not None and Path(previous_path) == Path(path),
                                    "modified_before": modified_before})
            return True
        except (OSError, ValueError, TypeError) as exc:
            if events is not None:
                events.emit_result(operation, "project.saved", "failed", {})
            notify_user(self, tr("save_failed"), runtime_io_message(exc, path), level="warning", exc=exc)
            return False

    def open_project_from_file_panel(self):
        with teaching_document_action(self, ("project.saved", "unsaved.decision", "project.opened")):
            self.show_only_sub(None)
            return self.open_project()

    def save_project_from_file_panel(self):
        with teaching_document_action(self, ("project.saved",)):
            self.show_only_sub(None)
            presenter = getattr(self, "teaching_presenter", None)
            if self.runtime_context.paths.practice and presenter is not None and presenter.engine.phase == "running":
                step = presenter.engine.current_step
                if step is not None and step.wait is not None:
                    clause = step.wait.clauses[presenter.engine.sequence_index]
                    filename = clause.equals.get("path") if clause.event == "project.saved" else None
                    if filename and os.path.basename(self.project_path or "") != filename:
                        # A previous wrong-name save must not silently reuse that
                        # path forever while the lesson still waits for this name.
                        return self.save_project("")
            return self.save_project()

    def save_project_as_from_file_panel(self):
        with teaching_document_action(self, ("project.saved",)):
            self.show_only_sub(None)
            return self.save_project_as()

    def import_media_from_file_panel(self):
        self.maybe_show_teaching_context_hint("file.import")
        with teaching_document_action(self, ("media.imported",)):
            self.show_only_sub(None)
            return self.import_media()

    def save_project_as(self):
        """Choose a new destination without letting the old chooser credit a new step."""
        with teaching_document_operation(self, "project.saved") as (events, operation):
            previous_path = self.project_path
            context = getattr(self, "runtime_context", RUNTIME_CONTEXT)
            default = str(context.paths.data_dir) if context.paths.practice else ""
            path, _ = QFileDialog.getSaveFileName(
                self, tr("save_project_as"), default, tr("project_filter_save"))
            if not path:
                if events is not None:
                    events.emit_result(operation, "project.saved", "cancelled", {})
                return False
            # This is one save-as operation, not a fresh save begun after the chooser.
            with events.suppress() if events is not None else contextlib.nullcontext():
                ok = self.save_project(path)
            if events is not None:
                details = {"pages": len(self.canvas.pages), "action": "save_as",
                           "changed_path": previous_path is None or Path(previous_path) != Path(self.project_path)} if ok else {}
                events.emit_result(operation, "project.saved", "success" if ok else "failed", details)
            return ok

    def open_project(self):
        if not self.canvas or self._document_transition_active:
            return False
        with teaching_document_action(self, ("project.saved", "unsaved.decision", "project.opened")) as events:
            operation = events.operation("project.opened") if events is not None else None
            practice = self.runtime_context.paths.practice
            default = (getattr(self, "_teaching_file_open_path", None)
                       or getattr(self, "_teaching_last_saved_project", None)
                       or str(self.runtime_context.paths.data_dir)) if practice else ""
            owner = self.canvas if practice else self
            path, _ = QFileDialog.getOpenFileName(owner, tr("open_project"), default, tr("project_filter_open"))
            if not path:
                if events is not None:
                    events.emit_result(operation, "project.opened", "cancelled", {})
                return False
            ok, outcome, details = self._open_project_from_path_result(path)
            if events is not None:
                events.emit_result(operation, "project.opened", outcome, details)
            return ok

    def has_unsaved_changes(self):
        if not self.canvas:
            return bool(self.project_dirty)
        if self.project_dirty:
            return True
        signature = self.canvas.document_signature()
        if self._saved_document_signature is not None:
            return signature != self._saved_document_signature
        return (len(self.canvas.pages) > 1 or
                any(page_has_content(page) for page in self.canvas.pages) or
                page_has_content(self.canvas.live_page()))

    def confirm_unsaved_changes(self, action):
        """One cancel-default guard; choices count after the prompt cleanup."""
        if self._unsaved_prompt_active:
            return False
        if not self.has_unsaved_changes():
            return True
        with teaching_document_operation(self, "unsaved.decision") as (events, operation):
            self._unsaved_prompt_active = True
            self.pause_callbacks()
            box = QMessageBox(self)
            box.setWindowTitle(action)
            box.setText(tr("unsaved_changes_prompt"))
            box.setIcon(QMessageBox.Icon.Question)
            box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
            box.setStandardButtons(QMessageBox.StandardButton.Save |
                                   QMessageBox.StandardButton.Discard |
                                   QMessageBox.StandardButton.Cancel)
            box.setDefaultButton(QMessageBox.StandardButton.Cancel)
            box.setEscapeButton(QMessageBox.StandardButton.Cancel)
            try:
                self.raise_floating(box, bind_owner=False)
                choice = box.exec()
                decision = "cancel"
                proceeded = False
                if choice == QMessageBox.StandardButton.Save:
                    decision = "save"
                    proceeded = bool(self.save_project())
                elif choice == QMessageBox.StandardButton.Discard:
                    decision = "discard"
                    proceeded = True
            finally:
                box.hide()
                box.deleteLater()
                self._unsaved_prompt_active = False
                self.resume_callbacks()
            if events is not None:
                self._teaching_unsaved_choice = {"decision": decision, "saved": decision == "save" and proceeded}
                outcome = "failed" if decision == "save" and not proceeded else "success"
                events.emit_result(operation, "unsaved.decision", outcome,
                                   {"decision": decision, "proceeded": proceeded})
            return proceeded

    def open_project_from_path(self, path):
        """Validate and apply the document before delivering its captured result."""
        if not path or not self.canvas or self._document_transition_active:
            return False
        with teaching_document_action(self, ("project.saved", "unsaved.decision", "project.opened")) as events:
            operation = events.operation("project.opened") if events is not None else None
            ok, outcome, details = self._open_project_from_path_result(path)
            if events is not None:
                events.emit_result(operation, "project.opened", outcome, details)
            return ok


    def _open_project_from_path_result(self, path, *, confirm_unsaved=True):
        self._document_transition_active = True
        try:
            path = runtime_file_path(path)
            before = os.stat(path) if confirm_unsaved else None
            data = normalize_project_data(read_json_maybe_gz(path), kind=PROJECT_KIND)
            pages = [deserialize_page(page) for page in data["pages"]]
            if getattr(self, "teaching_events", None) is not None:
                self._teaching_unsaved_choice = None
            if confirm_unsaved and not self.confirm_unsaved_changes(tr("open_project")):
                return False, "cancelled", {}
            # The unsaved prompt may have just written this selected project.
            # Apply that committed version rather than the pre-prompt snapshot.
            if before is not None and self.project_path is not None and Path(path) == Path(self.project_path):
                path = runtime_file_path(path)
                after = os.stat(path)
                if (not os.path.samestat(before, after) or before.st_size != after.st_size
                        or before.st_mtime_ns != after.st_mtime_ns):
                    data = normalize_project_data(read_json_maybe_gz(path), kind=PROJECT_KIND)
                    pages = [deserialize_page(page) for page in data["pages"]]
            saved = getattr(self, "_teaching_last_saved_project", None)
            reopened_saved = saved is not None and Path(path) == Path(saved)
            cv = self.canvas
            cv._cancel_all_pointers()
            cv._cancel_smart_recognition(drop_pending=True)
            cv.flush_pending_snapshot()
            cv.board_style = data["board_style"]
            cv.restore_document_pages(pages, data['current_page'], bool(data['whiteboard_mode']))
            cv._serialized_page_cache.clear()
            self.project_path = path
            self.project_dirty = False
            self._saved_document_signature = cv.document_signature()
            self._last_autosave_signature = None
            self._document_generation += 1
            self.setWindowTitle(f"{tr('app')} - {os.path.basename(path)}")
            self.update_whiteboard_ui()
            self.update_history_ui()
            track_event("project_opened", pages=len(pages))
            choice = getattr(self, "_teaching_unsaved_choice", None) if getattr(self, "teaching_events", None) is not None else None
            return True, "success", {"pages": len(pages), "path": os.path.basename(path),
                                     "reopened_saved": reopened_saved,
                                     "unsaved_choice": choice["decision"] if choice is not None else None,
                                     "saved_before_open": bool(choice and choice["saved"]),
                                     "opened_sample": getattr(self, "_teaching_file_open_path", None) is not None
                                         and Path(path) == Path(self._teaching_file_open_path)}
        except (OSError, ValueError, TypeError, KeyError) as exc:
            notify_user(self, tr("open_failed"), runtime_io_message(exc, path), level="warning", exc=exc)
            return False, "failed", {}
        finally:
            self._document_transition_active = False

    def load_teaching_fixture(self, path):
        """Trusted chapter preparation may replace only this child document."""
        if (not self.runtime_context.paths.practice or not self.runtime_context.ui_active
                or self.teaching_presenter is None or self._document_transition_active):
            return False
        return self._open_project_from_path_result(path, confirm_unsaved=False)[0]

    def restore_from_restart(self, path):
        """托盘「重启软件」把当前工作存进临时文件再拉起新进程，新进程从这里接回。

        临时文件不是用户的项目：接回后必须清掉 project_path，否则之后「保存」会默默写回
        temp 目录；工作也仍算未保存。仅在成功接回后删除，失败时保留文件供手动恢复。
        """
        if not self.runtime_context.ordinary_recovery or not path or not os.path.isfile(path):
            return False
        ok = self.open_project_from_path(path)
        if not ok:
            track_event("restart_restore_failed")
            return False
        self.project_path = None
        self.project_dirty = True
        try:
            os.remove(path)
        except OSError:
            LOGGER.debug("重启恢复文件删除失败: %s", path, exc_info=True)
        track_event("restart_restored" if ok else "restart_restore_failed")
        return ok

    def collect_export_pages(self):
        """白板模式导出每一页（纯净渲染）；批注模式导出当前屏幕 + 批注。"""
        cv = self.canvas
        if cv is None:
            return []
        if getattr(cv, "whiteboard_mode", False):
            if hasattr(cv, "save_current_page"):
                cv.save_current_page()
            pages = list(getattr(cv, "pages", None) or [])
            if not pages and hasattr(cv, "capture_page"):
                pages = [cv.capture_page()]
            size = cv.size() if hasattr(cv, "size") else QSize(1920, 1080)
            if size.width() < 2 or size.height() < 2:
                screen = self.target_screen()
                geo = screen.geometry() if screen is not None else None
                size = QSize(geo.width(), geo.height()) if geo is not None else QSize(1920, 1080)
            rendered = []
            total = len(pages)
            for idx, page in enumerate(pages):
                try:
                    pix = cv.render_page_pixmap(page, size)
                except Exception as exc:
                    raise RuntimeError(f"Page {idx + 1}: {exc}") from exc
                if pix is not None and not pix.isNull():
                    if total > 1:
                        self._stamp_page_number(pix, idx + 1, total)
                    rendered.append(pix)
                else:
                    raise RuntimeError(f"Page {idx + 1}: null rendering")
            return rendered
        if cv.image_annotation_mode:
            return [cv.render_page_pixmap(cv.live_page(), cv.size())]
        return [self.grab_screen()]

    @staticmethod
    def _stamp_page_number(pix, index, total):
        """在导出图右下角叠加半透明页码标签（多页导出时才打）。"""
        if pix is None or pix.isNull():
            return
        painter = QPainter(pix)
        try:
            w, h = pix.width(), pix.height()
            font_px = max(14, int(min(w, h) * 0.022))
            font = QFont("Microsoft YaHei", font_px, QFont.Weight.Bold)
            painter.setFont(font)
            fm = painter.fontMetrics()
            text = f"{index} / {total}"
            tw = fm.horizontalAdvance(text)
            th = fm.height()
            pad_x, pad_y = int(font_px * 0.5), int(font_px * 0.35)
            box_w, box_h = tw + 2 * pad_x, th + 2 * pad_y
            margin = max(12, int(font_px * 0.6))
            box = QRectF(w - box_w - margin, h - box_h - margin, box_w, box_h)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 140))
            painter.drawRoundedRect(box, int(font_px * 0.35), int(font_px * 0.35))
            painter.setPen(QColor(255, 255, 255, 235))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        finally:
            painter.end()

    def target_screen(self):
        if self.annotation_screen:
            return select_monitor(QApplication.screens(), self.annotation_screen, QApplication.primaryScreen())
        return self.active_screen(getattr(self, "canvas", None), self)

    def _sync_document_preferences(self):
        preferences = getattr(self, "document_preferences", None)
        if preferences is not None:
            preferences.sync_from_panel()

    @teaching_autosave_setting
    def set_autosave_interval(self, seconds, persist=True, sync=True):
        self.autosave_interval_seconds = bounded_int(seconds, AUTOSAVE_INTERVAL, 5, 86400)
        timer = getattr(self, "autosave_timer", None)
        if timer is not None:
            timer.setInterval(self.autosave_interval_seconds * 1000)
        if sync:
            self._sync_document_preferences()
        if persist:
            self.save_settings()
        return self.autosave_interval_seconds

    def set_preserve_original_images(self, enabled, persist=True):
        self.preserve_original_images = enabled if isinstance(enabled, bool) else True
        if self.canvas is not None:
            self.canvas._exclude_preserved_images_from_selection()
            self.sync_selection_controls()
            self.position_selection_panel(self.canvas.selection_bounds())
            self.canvas.update()
        self._sync_document_preferences()
        if persist:
            self.save_settings()
        return self.preserve_original_images

    def set_page_copy_placement(self, placement, persist=True):
        normalized = placement if placement in COPY_PLACEMENTS else "after"
        operation = (self.canvas._begin_teaching_operation("page.copy_placement_changed")
                     if self.canvas is not None and persist and placement in COPY_PLACEMENTS
                     and normalized != self.page_copy_placement else None)
        try:
            self.page_copy_placement = normalized
            self._sync_document_preferences()
            if persist:
                self.save_settings()
            if operation is not None:
                marker = getattr(self, "_last_settings_write", None)
                saved = (marker is not None and marker[0] == CONFIG_FILE and os.path.isfile(CONFIG_FILE)
                         and marker[1].get("page_copy_placement") == normalized)
                self.canvas._emit_teaching_result(operation, "page.copy_placement_changed", {
                    "placement": normalized}, outcome="success" if saved else "failed")
        finally:
            if self.canvas is not None:
                self.canvas._discard_teaching_operation(operation)

    @interface_action('settings.timer_volume_changed')
    def set_timer_alarm_volume(self, value, persist=True):
        self.timer_alarm_volume = bounded_int(value, 100, 0, 100)
        self._sync_document_preferences()
        if persist:
            self.save_settings()
        return self.timer_alarm_volume

    @interface_action('settings.monitor_changed')
    def set_annotation_screen(self, preference, persist=True, apply=True):
        self.annotation_screen = preference if isinstance(preference, str) and len(preference) <= 512 else ""
        if apply and self.canvas:
            self.apply_annotation_screen()
        self._sync_document_preferences()
        if persist:
            self.save_settings()

    def _on_screens_changed(self, *_):
        if self.canvas and self.annotation_screen:
            self.apply_annotation_screen()
        self._sync_document_preferences()

    def apply_annotation_screen(self):
        """Move our windows only; never change the Windows primary monitor."""
        cv = self.canvas
        target = self.target_screen()
        if cv is None or target is None:
            return
        previous = cv.screen()
        previous_geometry = previous.geometry() if previous is not None else target.geometry()
        area = target.availableGeometry()
        state = cv.windowState()
        self.close_thumbnail_panel()
        cv.setWindowState(state & ~Qt.WindowState.WindowFullScreen)
        handle = cv.windowHandle()
        if handle is not None:
            handle.setScreen(target)
        cv.setGeometry(target.geometry())
        cv.setWindowState(state)
        for window in self.opacity_targets() + [getattr(self, "page_rail", None)]:
            if window is None:
                continue
            x = area.left() + window.x() - previous_geometry.left()
            y = area.top() + window.y() - previous_geometry.top()
            x, y = clamp_rect(x, y, window.width(), window.height(),
                             (area.x(), area.y(), area.width(), area.height()))
            window.move(x, y)
        cv.refresh_speed_scale()
        cv.update()
        self._position_page_rail()

    @staticmethod
    def write_pdf(path, pixmaps):
        """Compatibility wrapper; validate all pages and output just like the UI."""
        result = export_document("PDF", path, pixmaps, lambda pix, index, total: pix)
        if not result.success:
            raise RuntimeError("; ".join(f"{f.page}: {f.detail}" for f in result.failures)
                               or tr("export_failed"))
        return result

    def _create_document_progress(self, title, total):
        progress = QProgressDialog(title, tr("cancel"), 0, total, self)
        progress.setWindowTitle(title)
        progress.setWindowModality(Qt.WindowModality.ApplicationModal)
        progress.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        progress.setMinimumDuration(0)
        progress.setAutoClose(False)
        progress.setAutoReset(False)
        progress.setValue(0)
        progress.show()
        self.raise_floating(progress, bind_owner=False)
        return progress

    def _show_export_result(self, result, fmt):
        """Partial/cancelled output must never look like a successful full export."""
        count = len(result.exported_indices)
        location = (result.exported_paths[0] if len(result.exported_paths) == 1
                    else EXPORT_DIR)
        if result.success:
            summary = trf("export_" + fmt.lower() + "_summary", count=count, path=location)
            notify_user(self, tr("export_done"), summary, level="information")
            return
        box = QMessageBox(self)
        box.setWindowTitle(tr("export_cancelled") if result.cancelled else tr("export_failed"))
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText(trf("export_incomplete", count=count, total=result.total, path=location))
        missing = sorted(set(range(1, result.total + 1)) - set(result.exported_indices))
        box.setInformativeText(trf("export_missing_pages", pages=", ".join(map(str, missing[:100]))
                                  + (" …" if len(missing) > 100 else "")))
        box.setDetailedText("\n".join(
            f"{failure.page}: {failure.detail}" for failure in result.failures[:100]))
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        try:
            self.raise_floating(box, bind_owner=False)
            box.exec()
        finally:
            box.hide()
            box.deleteLater()

    def export_pages(self, fmt):
        if not self.canvas or self._document_transition_active:
            return None
        with teaching_document_operation(self, "export.finished") as (events, operation):
            return self._export_pages_with_result(fmt, events, operation)

    def _export_pages_with_result(self, fmt, events, operation):
        result = self._export_pages_operation(fmt)
        if result is not None and events is not None:
            outcome = "success" if result.success else "cancelled" if result.cancelled else "failed"
            details = {"format": str(fmt).upper(), "pages": len(result.exported_indices),
                       "total": result.total, "failed_pages": len(result.failures),
                       "complete": result.complete, "cancelled": result.cancelled,
                       "partial": bool(result.exported_indices and result.failures and not result.cancelled)}
            events.emit_result(operation, "export.finished", outcome, details)
        return result

    def _export_pages_operation(self, fmt):
        if not self.canvas or self._document_transition_active:
            return None
        fmt = str(fmt).upper()
        if fmt not in ("PNG", "PDF", "SVG", "EPS"):
            raise ValueError("unsupported export format")
        if fmt in ("SVG", "EPS") and not self.canvas.whiteboard_mode:
            notify_user(self, tr("export_done"), tr("export_whiteboard_only"), level="information")
            return None
        self._document_transition_active = True
        self.pause_callbacks()
        progress = None
        path = ""
        result = None
        try:
            cv = self.canvas
            # Snapshot runtime pages, not their bitmaps. The application-modal
            # progress dialog prevents editing while each page is painted.
            if cv.whiteboard_mode:
                pages = cv.snapshot_document_pages()
            elif cv.image_annotation_mode:
                pages = [cv.capture_page()]
            else:
                pages = [None]
            size = cv.size()
            if size.width() < 2 or size.height() < 2:
                screen = self.target_screen()
                size = screen.geometry().size() if screen is not None else QSize(1920, 1080)
            os.makedirs(runtime_directory_path(EXPORT_DIR), exist_ok=True)
            from teaching.export_actions import teaching_export_destination
            practice_output = teaching_export_destination(self, fmt)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = runtime_file_path(practice_output if practice_output is not None else
                                     os.path.join(EXPORT_DIR, f"Export_{stamp}.{fmt.lower()}"), write=True)
            progress = self._create_document_progress(tr("export"), len(pages))

            def update(index, total, phase):
                progress.setLabelText(trf("document_page_progress", index=index, total=total))
                progress.setValue(index - 1 if phase == "before" else index)
                QApplication.processEvents()

            def render(page, index, total):
                if page is None:
                    # The progress window is a new top-level tool; keep it out of
                    # desktop captures as well as the existing floating panels.
                    progress.hide()
                    try:
                        pix = self.grab_screen()
                    finally:
                        progress.show()
                        self.pause_callbacks()
                else:
                    pix = cv.render_page_pixmap(page, size)
                if pix is not None and not pix.isNull() and total > 1:
                    self._stamp_page_number(pix, index, total)
                return pix

            if fmt in ("SVG", "EPS"):
                result = self._export_vector_pages(fmt, path, pages, size, update, progress.wasCanceled)
            else:
                result = export_document(fmt, path, pages, render,
                                                progress=update, cancelled=progress.wasCanceled,
                                                validate_path=(lambda value: runtime_file_path(value, write=True))
                                                    if self.runtime_context.paths.practice else None)
            progress.close()
            track_event("export" if result.success else "export_incomplete", fmt=fmt,
                        pages=len(result.exported_indices), requested=result.total,
                        failed_pages=[f.page for f in result.failures], cancelled=result.cancelled)
            self._show_export_result(result, fmt)
            return result
        except (OSError, ValueError, RuntimeError, MemoryError) as exc:
            if progress is not None:
                progress.close()
            result = ExportResult(len(locals().get("pages", [])), (), (),
                                  (ExportFailure(0, runtime_io_message(exc, path)),), False, False)
            track_event("export_failed", fmt=fmt, **error_metadata(exc))
            self._show_export_result(result, fmt)
            return result
        finally:
            if progress is not None:
                progress.close()
                progress.deleteLater()
            self._document_transition_active = False
            self.resume_callbacks()
            self.heartbeat_refresh()

    def _export_vector_pages(self, fmt, destination, pages, size, progress, cancelled):
        """Stream validated, atomic SVG/EPS files with original page numbers."""
        indices, paths, failures = [], [], []
        stopped = False
        processed = 0
        total = len(pages)
        for index, page in enumerate(pages, 1):
            temporary = None
            progress(index, total, "before")
            if cancelled():
                stopped = True
                break
            try:
                stem, extension = os.path.splitext(destination)
                target = f"{stem}_p{index}{extension}" if total > 1 else destination
                target = runtime_file_path(target, write=True)
                directory = runtime_directory_path(os.path.dirname(destination))
                fd, temporary = tempfile.mkstemp(prefix=".msd-export-", suffix=extension,
                                                 dir=directory)
                os.close(fd)
                data = serialize_page(page)
                if fmt == "SVG":
                    from PyQt6.QtSvg import QSvgRenderer
                    self.canvas.write_svg_page(runtime_file_path(temporary, write=True), data, size)
                    if not QSvgRenderer(runtime_file_path(temporary)).isValid():
                        raise OSError("SVG read-back validation failed")
                else:
                    decoded = {}
                    for image in data.get("images", []):
                        pixels = decode_image_pixels(image.get("data"))
                        if pixels is None:
                            raise ValueError("EPS image decode failed")
                        decoded[image.get("id")] = pixels
                    eps_export.write_eps(runtime_file_path(temporary, write=True), data, size.width(), size.height(),
                                         board_style=self.canvas.board_style, decoded_images=decoded,
                                         content_transform=self.canvas.page_export_transform(page, size.width(), size.height()))
                    with open(runtime_file_path(temporary), "rb") as handle:
                        if not handle.read(16).startswith(b"%!PS-Adobe"):
                            raise OSError("EPS read-back validation failed")
                if cancelled():
                    stopped = True
                    break
                os.replace(runtime_file_path(temporary, write=True), runtime_file_path(target, write=True))
                temporary = None
                indices.append(index)
                paths.append(target)
            except Exception as exc:
                failures.append(ExportFailure(index, str(exc)[:2000]))
            finally:
                if temporary is not None:
                    with contextlib.suppress(OSError, ValueError):
                        os.remove(runtime_file_path(temporary, write=True))
            processed = index
            progress(index, total, "after")
            if cancelled():
                stopped = True
                break
        return ExportResult(total, tuple(indices), tuple(paths), tuple(failures), stopped, processed == total)

    # --- 计算器 ---
    def _make_tool_window(self, title_text, *, on_close=None):
        # Native owner/stacking is managed separately; Qt parenting changes text
        # focus/activation. Register before any delayed callback can show a tool.
        win = QWidget()
        win.setWindowTitle(title_text)
        self.lifecycle.register_tool_window(win)
        win.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        win.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        win.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        win.setPalette(self.palette())
        win.setStyleSheet(self.styleSheet())
        outer = QVBoxLayout(win)
        outer.setContentsMargins(0, 0, 0, 0)
        frame = QFrame(); frame.setObjectName("MainFrame")
        outer.addWidget(frame)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(4)
        title_bar = QWidget(frame)
        title_bar.setObjectName("ToolWindowTitleBar")
        title_row = QHBoxLayout(title_bar)
        title_row.setContentsMargins(0, 0, 0, 0)
        title = QLabel(title_text)
        title_row.addWidget(title, 1)
        close_btn = QPushButton("×"); close_btn.setObjectName("SquareBtn")
        close_btn.setCursor(Qt.CursorShape.ArrowCursor)
        close_btn.clicked.connect(on_close if on_close is not None else win.hide)
        title_row.addWidget(close_btn)
        layout.addWidget(title_bar)
        self.lifecycle.dialog_presentation.register_drag_handle(win, title_bar)
        return win, layout

    # --- 文字 / 公式输入面板 ---
    SYMBOL_BTN = 46             # 符号按钮边长；不小于 TOUCH_MIN_BUTTON 才点得准
    SYMBOL_COLUMNS = 12

    def open_text_input(self, item):
        """打开输入面板并调起系统触摸键盘。

        字母数字交给系统键盘（TabTip 自带输入法、8 国语言、手写、emoji，自己重做
        只会更差），这里只提供它没有的那部分：数学符号和公式结构。
        """
        if getattr(self, "text_panel", None) is None:
            self._build_text_panel()
        self._text_panel_sync()
        self.text_input.load_from(item)
        self.text_panel.adjustSize()
        self._position_text_panel(force=True)
        self.text_panel.show()
        self.raise_floating(self.text_panel)
        # 归属链随「哪些浮窗可见」变化，而 _bound_key 只在 winId 变化时才重绑，
        # 显示/隐藏不会改 winId。所以这里显式重建一次。
        self.chain_floating_owners()
        self.system_input.claim(self)
        self._keyboard_target = self.text_input
        # 先做置顶重排，最后才抓焦点：顺序反了的话重排会把刚拿到的焦点又抢走。
        self.bind_topmost_stack()
        if not self._refocus_input():
            def focus_if_current():
                if (not sip.isdeleted(self) and self.canvas is not None
                        and self.canvas.editing_text_item() is item
                        and self._keyboard_target is self.text_input):
                    self._refocus_input()
            QTimer.singleShot(0, focus_if_current)
        self._request_keyboard_for(self.text_input)
        track_event("text_editor_opened", has_formula=bool(item.get("formula")))
        self.maybe_show_teaching_context_hint("text.edit")

    def close_text_input(self):
        panel = getattr(self, "text_panel", None)
        target = getattr(self, '_keyboard_target', None)
        if target is not None and not sip.isdeleted(target) and target.window() is not panel:
            if panel is not None:
                panel.hide()
            return
        # Clean up the accepted pane while the text window still exists. The
        # ensuing Hide event sees a cleared target and cannot dismiss twice.
        self._dismiss_keyboard_session()
        if panel is not None and panel.isVisible():
            panel.hide()

    def _dismiss_keyboard_session(self):
        self._keyboard_hint('')
        self._keyboard_target = None
        self._keyboard_watch.stop()
        self._keyboard_confirm_timer.stop()
        self._keyboard_keeper = self._keyboard_initial_backend = None
        self._keyboard_was_seen = False
        attempted, self._keyboard_tried = self._keyboard_tried, ()
        if not self.system_input.is_owner(self):
            self._keyboard_dismiss_timer.stop()
            return
        touch_keyboard.cancel_pending()
        for backend in attempted:
            touch_keyboard.hide(backend)
        # The OS may still be creating the window. Only dismiss the keyboard
        # we requested, and only while this editor still owns the session.
        deadline = self._keyboard_launch_until
        if attempted and time.monotonic() < deadline:
            self._keyboard_dismiss_until = deadline
            self._keyboard_dismiss_backends = attempted
            self._keyboard_dismiss_timer.start(self.KEYBOARD_WATCH_MS)

    def _keyboard_dismiss_tick(self):
        if (not self.system_input.is_owner(self) or self._keyboard_panel_open()
                or time.monotonic() >= self._keyboard_dismiss_until):
            self._keyboard_dismiss_timer.stop()
            self._keyboard_dismiss_backends = ()
            return
        for backend in self._keyboard_dismiss_backends:
            if backend == 'osk':
                touch_keyboard.hide_owned_osk()
            else:
                touch_keyboard.hide_backend(backend, owned_only=True)

    def _build_text_panel(self):
        self.text_panel, layout = self._make_tool_window(tr("text_editor_title"), on_close=self._text_done)
        # 这个面板必须能激活并接受焦点，否则系统触摸键盘没有地方送字符——
        # 画布是 WindowDoesNotAcceptFocus（点它绘图不能抢激活），所以键盘的
        # WM_CHAR 永远到不了画布。真正的输入落在下面这个 QTextEdit 上，
        # 再由它同步进画布对象。5.3.0 漏掉这条通路，导致键盘按什么都没反应。
        self.text_panel.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        flags = self.text_panel.windowFlags()
        self.text_panel.setWindowFlags(flags & ~Qt.WindowType.WindowDoesNotAcceptFocus)

        self.text_hint_label = QLabel("")
        self.text_hint_label.setWordWrap(True)
        layout.addWidget(self.text_hint_label)

        self.text_input = _TextInputEdit(self)
        self.text_input.setObjectName("TextInputEdit")
        self.text_input.setMinimumHeight(TOUCH_MIN_BUTTON * 2)
        self.text_input.setMaximumHeight(TOUCH_MIN_BUTTON * 3)
        layout.addWidget(self.text_input)

        # 分组折叠条：一行按钮，点开在其上方展开该组的符号
        group_row = QHBoxLayout()
        group_row.setSpacing(3)
        self._symbol_group_buttons = {}
        for key in formula.group_keys():
            btn = QPushButton(tr(formula.group_label(key)))
            btn.setCheckable(True)
            btn.setMinimumHeight(TOUCH_MIN_BUTTON)
            btn.clicked.connect(lambda _=False, k=key: self._toggle_symbol_group(k))
            group_row.addWidget(btn)
            self._symbol_group_buttons[key] = btn

        # 符号网格容器：展开的组画在这里，位置在分组条【上方】，
        # 这样手指从下往上点开组、符号就出现在指尖附近，不会被手挡住。
        self.symbol_grid_host = QWidget()
        self.symbol_grid_layout = QGridLayout(self.symbol_grid_host)
        self.symbol_grid_layout.setSpacing(3)
        self.symbol_grid_layout.setContentsMargins(0, 0, 0, 0)
        self.symbol_grid_host.setVisible(False)
        layout.addWidget(self.symbol_grid_host)
        layout.addLayout(group_row)

        # 编辑操作：退格 / 换行 / 完成。字母数字由系统键盘负责。
        action_row = QHBoxLayout()
        action_row.setSpacing(3)
        self.text_action_buttons = {}
        for label_key, handler in (("text_backspace", self._text_backspace),
                                   ("text_newline", self._text_newline),
                                   ("text_keyboard", self._text_show_keyboard),
                                   ("text_done", self._text_done)):
            btn = QPushButton(tr(label_key))
            btn.setMinimumHeight(TOUCH_MIN_BUTTON)
            btn.clicked.connect(handler)
            self.text_action_buttons[label_key] = btn
            action_row.addWidget(btn)
        layout.addLayout(action_row)
        self._open_symbol_group = None
        self._make_panel_buttons_unfocusable()

    def _make_panel_buttons_unfocusable(self):
        """面板上除输入控件以外的一切都不接受键盘焦点。

        触控面板上的按钮持有键盘焦点没有任何意义，反而是害处：show() 之后 Qt 会把焦点
        给 tab 序里第一个可聚焦控件（标题栏的 × 按钮），系统触摸键盘于是把字符送给了
        按钮；按一下退格/符号，焦点又落在那个按钮上，键盘再次失效。把按钮全设成
        NoFocus，焦点就只能落在 text_input 上，这条问题从结构上消失。
        """
        panel = getattr(self, "text_panel", None)
        if panel is None:
            return
        for child in panel.findChildren(QWidget):
            if child is self.text_input:
                continue
            child.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.text_input.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def _text_panel_sync(self):
        if hasattr(self, "text_hint_label"):
            self.text_hint_label.setText("")

    def _position_text_panel(self, force=False):
        """把面板挂在主工具栏旁边，与其它子菜单同一套锚点逻辑。

        5.3.0 给这个面板发明了第三套定位（贴屏幕底 / 贴键盘上沿），一次踩了四个坑：
        贴屏幕底会压住任务栏；贴键盘上沿意味着键盘一动面板就跟着动；每次内容变化
        （切符号组、退格）都重算位置，面板就会乱跳；而且它跑到了选中面板下面。

        改成复用 _floating_anchor——所有子菜单/缩略图都走它，本来就处理任务栏避让和
        贴边翻面。位置只在打开时算一次（force=True），内容变化只重新收进屏幕，不重锚，
        面板因此不会跳。

        force=False 时保持左上角不动，只在面板长大到超出屏幕时才把它拉回来。
        """
        panel = getattr(self, "text_panel", None)
        if panel is None:
            return
        panel.adjustSize()
        width, height = panel.width(), panel.height()
        screen = self.screen_geometry(panel, self) or QApplication.primaryScreen().availableGeometry()
        bounds = (screen.left(), screen.top(), screen.width(), screen.height())
        if force or not panel.isVisible():
            x, y = self._floating_anchor(width, height, gap=6)
        else:
            spot = panel.pos()
            x, y = spot.x(), spot.y()
        # 键盘可能正好盖在这里：把面板翻到键盘上方，而不是任由它被挡住。
        keyboard = touch_keyboard.keyboard_rect()
        if keyboard:
            kx, ky, kw, kh = keyboard
            overlaps = (x < kx + kw and x + width > kx and y < ky + kh and y + height > ky)
            if overlaps:
                lifted = ky - height - 8
                if lifted >= screen.top():
                    y = lifted
                else:
                    y = min(ky + kh + 8, screen.bottom() - height)
        x, y = clamp_rect(x, y, width, height, bounds)
        presenter = getattr(self, "teaching_presenter", None)
        text_region = getattr(self, "teaching_text_region", None)
        if presenter is not None and callable(text_region):
            region = text_region()
            if not region.isEmpty():
                from teaching.widgets import controller_geometry
                obstacles = [region]
                for name in ("toolbar_window", "logo_window", "menu_panel", "select_panel", "page_rail"):
                    window = getattr(self, name, None)
                    if window is not None and window.isVisible():
                        obstacles.append(window.frameGeometry())
                if keyboard:
                    obstacles.append(QRect(*keyboard))
                if any(QRect(x, y, width, height).intersects(rect) for rect in obstacles):
                    # The controller yields to this panel, never the reverse;
                    # otherwise two independently moving windows can oscillate.
                    preferred = QRect(x - 7, y, 1, height)
                    placed = controller_geometry(preferred, panel.size(), screen, gap=6, obstacles=obstacles)
                    x, y = placed.x(), placed.y()
        panel.move(x, y)
        # 顺手把整条浮窗链排正。只 force_topmost 不行：对已在置顶层的窗口它不改变兄弟
        # 高低，主面板压上来时拉不回去。
        self.restack_floatings()

    @teaching_symbol_group
    def _toggle_symbol_group(self, key):
        """同一时间只展开一组——全铺开在触屏上是一片小按钮，必然误触。"""
        if self._open_symbol_group == key:
            self._open_symbol_group = None
        else:
            self._open_symbol_group = key
        for group_key, btn in self._symbol_group_buttons.items():
            btn.setChecked(group_key == self._open_symbol_group)
        while self.symbol_grid_layout.count():
            child = self.symbol_grid_layout.takeAt(0)
            widget = child.widget()
            if widget is not None:
                widget.deleteLater()
        if self._open_symbol_group is None:
            self.symbol_grid_host.setVisible(False)
        else:
            for index, entry in enumerate(formula.group_entries(self._open_symbol_group)):
                btn = QPushButton(formula.entry_label(entry))
                btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                btn.setFixedSize(self.SYMBOL_BTN, self.SYMBOL_BTN)
                btn.setProperty("teaching_symbol", formula.structure_kind(entry) or entry)
                btn.clicked.connect(lambda _=False, e=entry: self._symbol_pressed(e))
                self.symbol_grid_layout.addWidget(btn, index // self.SYMBOL_COLUMNS,
                                                  index % self.SYMBOL_COLUMNS)
                btn.show()
            self.symbol_grid_host.setVisible(True)
        # 不重锚：切符号组只是面板长高/变矮，重算锚点会让它跳位置
        self._position_text_panel()
        self.raise_floating(self.text_panel)
        # 立刻排链，不能等下一拍心跳：点击本身会把主面板重排上来，等 500ms 就是用户
        # 看到的那一下「闪」。
        self.restack_floatings()
        self.text_input.setFocus(Qt.FocusReason.OtherFocusReason)

    @teaching_symbol_action
    def _symbol_pressed(self, entry):
        if not self.canvas:
            return
        kind = formula.structure_kind(entry)
        if kind is not None:
            self.canvas.text_insert_structure(kind)
            track_event("formula_structure_inserted", kind=kind)
        else:
            self.canvas.text_insert(entry)
        # 插结构会换格子，插符号会改内容，两种都要让输入控件跟上当前投影
        self._sync_input_from_canvas()
        self.position_selection_panel(self.canvas.selection_bounds())
        self._position_text_panel()     # 结构插入会让公式变大，面板可能需要收回屏内
        self._refocus_input()

    def _refocus_input(self):
        """按完面板上的按钮把焦点交回输入控件。

        不交回的话，焦点留在刚按的那个 QPushButton 上，系统触摸键盘就没有可送字符
        的目标——表现为「按过退格之后键盘再也打不出字」。
        """
        panel = getattr(self, "text_panel", None)
        if getattr(self, "text_input", None) is None or panel is None or not panel.isVisible():
            return False
        target = getattr(self, '_keyboard_target', None)
        if target is not None and target is not self.text_input and not sip.isdeleted(target):
            return False
        if not self.system_input.is_owner(self):
            return False
        # 已经拿着焦点就立刻返回，绝不多做一步。原先无条件走下面那套「激活 + 跑事件
        # 循环」，即使焦点本来就在也照跑——而 activateWindow() 会发 WM_ACTIVATE，
        # Windows 收到后【取消失焦窗口正在进行的输入法组字】。文字面板打开后头 3 秒
        # 内这套动作要跑 6 次（打开、两个复查定时器、符号按钮…），正好落在用户敲第一
        # 个词的时间里，于是中日韩输入法一个字也提交不出来，实体键盘和软键盘都「打不
        # 出字」。
        if self.text_input.hasFocus():
            return True
        # 不重入。下面要跑 processEvents，那会把排队的事件（含按键、心跳、重绘）就地
        # 处理掉，于是这个函数可能在自己还没返回时被再叫一次，每层又各跑 6 次
        # processEvents——嵌套几层下去就是几十次，表现为按键卡住不动。真机上编辑时
        # 每 500ms 一拍心跳都会走到这里（重排会抢掉焦点），叠上打字的按键事件，
        # 重入是常态而不是边界情况。
        if getattr(self, "_refocusing", False):
            return self.text_input.hasFocus()
        self._refocusing = True
        try:
            return self._refocus_input_loop(panel)
        finally:
            self._refocusing = False

    def _refocus_input_loop(self, panel):
        """_refocus_input 的实际重试循环，重入保护之内。"""
        # 组字进行中就别碰焦点：抢一次激活就毁掉这次组字。焦点没丢的话上面已经返回，
        # 走到这里说明焦点确实不在，此时组字本来也已经断了，救不回来。
        for _ in range(3):
            if not panel.isActiveWindow():
                # activateWindow() 是异步的：同一帧紧接着 setFocus() 时窗口还没激活，
                # 焦点会留在【上一个活动窗口】里（实测是主面板的某个按钮），键盘于是
                # 把字符送给了那个按钮。所以「激活 → 跑一轮事件 → 聚焦」要循环几次。
                panel.raise_()
                panel.activateWindow()
                QApplication.processEvents()
            self.text_input.setFocus(Qt.FocusReason.OtherFocusReason)
            QApplication.processEvents()
            if self.text_input.hasFocus():
                return True
        return self.text_input.hasFocus()

    def _sync_input_from_canvas(self):
        """把画布对象的内容回灌进输入控件。

        退格/换行按钮改的是画布对象；不回灌的话控件里还是旧内容，用户接着打字时
        textChanged 会把旧内容整体写回画布，刚才那一下退格就白做了。

        公式模式同样要回灌：5.4.0 起输入控件会显示当前格子的投影，不再是空的。
        """
        canvas = self.canvas
        if canvas is None or getattr(self, "text_input", None) is None:
            return
        if canvas.editing_text_item() is not None:
            self.text_input.sync_from_canvas()

    @teaching_text_panel_action
    def _text_backspace(self):
        if self.canvas:
            self.canvas.text_backspace()
            self._sync_input_from_canvas()
        self._refocus_input()

    @teaching_text_panel_action
    def _text_newline(self):
        if self.canvas:
            self.canvas.text_newline()
            self._sync_input_from_canvas()
        self._refocus_input()

    def _text_show_keyboard(self):
        self.system_input.claim(self)
        self._keyboard_target = self.text_input
        self._refocus_input()
        self._request_keyboard_for(self.text_input)

    def _request_keyboard_for(self, editor):
        self.system_input.claim(self)
        self._keyboard_target = editor
        self._request_keyboard()

    def _keyboard_hint(self, text):
        target = getattr(self, '_keyboard_target', None)
        if target is not None and not sip.isdeleted(target):
            target.setProperty('systemKeyboardError', text)
            if target is not getattr(self, 'text_input', None):
                if text:
                    if target.property('systemKeyboardOriginalToolTip') is None:
                        target.setProperty('systemKeyboardOriginalToolTip', target.toolTip())
                    target.setToolTip(text)
                elif target.property('systemKeyboardOriginalToolTip') is not None:
                    target.setToolTip(target.property('systemKeyboardOriginalToolTip'))
                    target.setProperty('systemKeyboardOriginalToolTip', None)
                return
        if hasattr(self, 'text_hint_label'):
            self.text_hint_label.setText(text)

    KEYBOARD_CONFIRM_MS = 6000
    KEYBOARD_WATCH_MS = 150

    def _request_keyboard(self):
        """One Windows keyboard family per request; a deadline cannot switch it."""
        if not self._keyboard_panel_open():
            return
        self.system_input.claim(self)
        target = getattr(self, '_keyboard_target', None) or getattr(self, 'text_input', None)
        if target is not None and not sip.isdeleted(target):
            touch_keyboard.set_target_window(int(target.window().winId()))
        self._keyboard_dismiss_timer.stop()
        self._keyboard_dismiss_backends = ()
        visible = touch_keyboard.backend()
        if visible is not None:
            self._keyboard_keeper = visible
            self._keyboard_was_seen = False
            self._keyboard_watch.start(self.KEYBOARD_WATCH_MS)
            self._keyboard_watch_tick()
            return
        if self._keyboard_confirm_timer.isActive() and not getattr(self, '_keyboard_was_seen', False):
            return
        if not touch_keyboard.available():
            self._keyboard_hint(tr("text_keyboard_missing"))
            return
        self._keyboard_hint('')
        self._keyboard_initial_backend = ('tabtip' if self.system_input.touch_seen
                                          else touch_keyboard.preferred_backend())
        self._keyboard_tried = ()
        self._keyboard_was_seen = False
        self._keyboard_keeper = None
        touch_keyboard.cancel_pending()
        self._keyboard_watch.start(self.KEYBOARD_WATCH_MS)
        self._keyboard_confirm_timer.start(self.KEYBOARD_CONFIRM_MS)
        self._dispatch_keyboard_request()

    def _keyboard_target_has_focus(self):
        target = self._keyboard_target
        if target is None:
            target = getattr(self, 'text_input', None)
        return target is not None and not sip.isdeleted(target) and target.hasFocus()

    def _dispatch_keyboard_request(self):
        first = self._keyboard_initial_backend
        if first is None or not self._keyboard_target_has_focus():
            return
        self._keyboard_initial_backend = None
        requested = touch_keyboard.request(prefer=first)
        if requested is not None:
            self._keyboard_tried = (requested,)
            self._keyboard_launch_until = time.monotonic() + self.KEYBOARD_CONFIRM_MS / 1000

    def _keyboard_panel_open(self):
        target = getattr(self, '_keyboard_target', None)
        if target is not None:
            return not sip.isdeleted(target) and target.isVisible() and target.isEnabled()
        panel = getattr(self, "text_panel", None)
        return panel is not None and panel.isVisible()

    def _keyboard_watch_tick(self):
        if not self.system_input.is_owner(self):
            self._keyboard_watch.stop()
            return
        if not self._keyboard_panel_open():
            self._dismiss_keyboard_session()
            return
        backend = touch_keyboard.backend()
        if backend is None and self._keyboard_target_has_focus() and not self._keyboard_was_seen:
            if self._keyboard_initial_backend is not None:
                self._dispatch_keyboard_request()
            else:
                touch_keyboard.pump()
            backend = touch_keyboard.backend()
        if backend is None:
            return
        if backend == 'tabtip':
            # Windows can surface its own touch pane after an editor handoff.
            # Retire only a classic keyboard this process actually launched.
            touch_keyboard.hide_owned_osk()
        if self._keyboard_keeper != backend or not self._keyboard_was_seen:
            self._keyboard_keeper = backend
            self._keyboard_was_seen = True
            self._keyboard_initial_backend = None
            self._keyboard_confirm_timer.stop()
            touch_keyboard.cancel_pending()
            self._keyboard_hint('')
            if self._keyboard_target in (None, getattr(self, 'text_input', None)):
                self._position_text_panel()
        self.system_input.avoid_keyboard(self)

    def _keyboard_confirm(self):
        self._keyboard_confirm_timer.stop()
        if not self.system_input.is_owner(self) or not self._keyboard_panel_open():
            return
        self._keyboard_initial_backend = None
        touch_keyboard.cancel_pending()
        if touch_keyboard.is_visible():
            self._keyboard_watch_tick()
        elif not self._keyboard_was_seen:
            self._keyboard_hint(tr('text_keyboard_missing'))

    @teaching_text_panel_action
    def _text_done(self):
        if self.canvas:
            self.canvas.end_text_edit()

    @toolbox_action('calculator.opened')
    def open_calculator(self):
        self.show_only_sub(None)
        if self.calc_panel is None:
            self.calc_panel, layout = self._make_tool_window(tr("calculator"))
            retention = ("session" if self.runtime_context.paths.practice or self.runtime_context.embedded
                         else self.calculator_history_retention)
            history_path = runtime_file_path(
                os.path.join(DATA_DIR, "calculator-history.json"), write=True)
            history = CalculatorHistoryStore(history_path, retention=retention)
            self.calculator_widget = CalculatorPanel(
                history, translate=tr, event_callback=self._calculator_event,
                angle_mode=self.calculator_angle_mode,
                initial_mode=self.calculator_last_mode,
                decimal_separator='.',
                touch_button_size=TOUCH_MIN_BUTTON,
            )
            self.calculator_scroll = QScrollArea()
            self.calculator_scroll.setWidgetResizable(True)
            self.calculator_scroll.setFrameShape(QFrame.Shape.NoFrame)
            self.calculator_scroll.setWidget(self.calculator_widget)
            self.calculator_widget.setAutoFillBackground(False)
            self.calculator_scroll.viewport().setAutoFillBackground(False)
            layout.addWidget(self.calculator_scroll)
            self.calculator_widget.layout_changed.connect(self._schedule_calculator_fit)
            self.calculator_widget.submitted.connect(self._calculator_submitted)
            self.calculator_widget.mode_changed.connect(self._calculator_mode_changed)
            self.calculator_widget.angle_changed.connect(self._calculator_angle_changed)
            self.calculator_widget.history_visibility_changed.connect(
                self._calculator_history_visibility_changed)
            self.calculator_widget.history_recalled.connect(
                self._calculator_history_recalled)
            self.calculator_widget.settings_requested.connect(self.open_calculator_settings)
            self.calculator_widget.hide_requested.connect(self.calc_panel.hide)
            self.calculator_widget.expression_edit.textChanged.connect(
                self._calculator_expression_changed)
            self.calculator_widget.expression_edited.connect(
                self._calculator_expression_edited)
            # Compatibility for C12 teaching and existing third-party callers.
            self.calc_buttons = self.calculator_widget.basic_buttons
            for code, button in self.calc_buttons.items():
                try:
                    button.clicked.disconnect()
                except TypeError:
                    pass
                button.clicked.connect(
                    lambda _checked=False, value=code: self._calc_input(value))
            self._calc_display = self.calculator_widget.expression_edit
            self._calc_expr = self._calc_display.text()
            self._calc_just_evaluated = False
            self.calc_panel.setMinimumSize(0, 0)
            self._fit_calculator_window()
            if not self._restore_calculator_position():
                screen = self.screen_geometry(self) or QApplication.primaryScreen().availableGeometry()
                self.calc_panel.move(screen.center().x() - self.calc_panel.width() // 2,
                                     screen.center().y() - self.calc_panel.height() // 2)
        else:
            self.calculator_widget.set_mode(self.calculator_last_mode, emit=False)
        self._fit_calculator_window()
        self.calc_panel.show()
        if not getattr(self, '_calculator_screens_connected', False):
            self._calculator_screens_connected = True
            self.calc_panel.windowHandle().screenChanged.connect(self._schedule_calculator_fit)
            QGuiApplication.instance().screenRemoved.connect(self._schedule_calculator_fit)
            for screen in QGuiApplication.screens():
                screen.availableGeometryChanged.connect(self._schedule_calculator_fit)
        self.raise_floating(self.calc_panel)
        self.heartbeat_refresh()
        track_event("calculator_opened")

    def open_calculator_settings(self):
        self.open_settings_panel()
        target = getattr(self, 'calculator_history_retention_label', None)
        if target is not None:
            self.settings_scroll.ensureWidgetVisible(target)

    def _schedule_calculator_fit(self):
        if getattr(self, '_calculator_fit_pending', False):
            return
        self._calculator_fit_pending = True
        QTimer.singleShot(0, self._fit_calculator_window)

    def _fit_calculator_window(self):
        self._calculator_fit_pending = False
        window = self.calc_panel
        widget = self.calculator_widget
        if window is None or widget is None:
            return
        screen_geometry = self._calculator_available_geometry()
        if screen_geometry is None:
            return
        available = screen_geometry.adjusted(8, 8, -8, -8)
        # Hidden modes and the history drawer never enlarge the compact page.
        history_open = widget.history_toggle.isChecked()
        header_width = sum(max(52, button.fontMetrics().horizontalAdvance(button.text()) + 20)
                           for button in (*widget.mode_buttons.values(), widget.history_toggle)) + 48
        compact = max(400, header_width, widget.stack.minimumSizeHint().width() + 28)
        width = compact
        if history_open:
            width = max(760, compact + 310) if available.width() >= max(760, compact + 310) else compact
        width = min(width, available.width())
        widget.update_responsive_layout(width - 24)
        window.resize(max(1, width), window.height())
        window.layout().activate()
        widget.stack.layout().invalidate()
        widget.stack.layout().activate()
        widget.layout().invalidate()
        widget.layout().activate()
        height = widget.sizeHint().height() + 64
        window.resize(max(1, width), max(1, min(height, available.height())))
        window.layout().activate()
        x, y = clamp_rect(window.x(), window.y(), window.width(), window.height(),
                          (available.x(), available.y(), available.width(), available.height()))
        window.move(x, y)

    def _calculator_available_geometry(self):
        window = self.calc_panel
        screen = QGuiApplication.screenAt(window.frameGeometry().center()) or window.screen() or QGuiApplication.primaryScreen()
        return screen.availableGeometry() if screen is not None else None

    def _restore_calculator_position(self):
        saved = self._calculator_saved_pos
        if not saved or self.calc_panel is None:
            return False
        screens = []
        for screen in QGuiApplication.screens():
            geometry = screen.availableGeometry()
            screens.append({
                "name": screen.name(),
                "geometry": (geometry.left(), geometry.top(), geometry.width(), geometry.height()),
            })
        selected = choose_screen(saved[0], saved[1], screens, self._calculator_saved_screen)
        if not selected:
            return False
        x, y = clamp_rect(saved[0], saved[1], self.calc_panel.width(),
                          self.calc_panel.height(), selected["geometry"])
        self.calc_panel.move(x, y)
        return True

    def _calculator_event(self, name, **payload):
        track_event(name, **payload)

    def _calculator_expression_changed(self, text):
        self._calc_expr = str(text)

    def _calculator_submitted(self, mode, expression, result):
        self._calc_expr = str(result)
        self._calc_just_evaluated = mode in ("basic", "scientific")
        if mode == "scientific":
            self._emit_calculator_teaching_event("calculator.calculated", {
                "mode": mode, "expression": str(expression).replace('*', '×'), "result": str(result),
                "display": str(result),
            })

    def _calculator_mode_changed(self, mode):
        self.calculator_last_mode = mode if mode in CALCULATOR_MODES else "basic"
        self._emit_calculator_teaching_event(
            "calculator.mode_changed", {"mode": self.calculator_last_mode})
        self.save_settings()

    def _calculator_angle_changed(self, mode):
        self.calculator_angle_mode = mode if mode in ("deg", "rad") else "deg"
        self._emit_calculator_teaching_event(
            "calculator.angle_changed", {"angle": self.calculator_angle_mode})
        self.save_settings()

    def _calculator_expression_edited(self, expression, preview):
        if self.calculator_widget is None or self.calculator_widget.mode != "scientific":
            return
        self._emit_calculator_teaching_event("calculator.expression_entered", {
            # The keypad inserts '*'; the lesson shows the equivalent '×'.
            "expression": str(expression).replace('*', '×'),
            "preview": str(preview),
        })

    def _calculator_history_visibility_changed(self, visible):
        self._emit_calculator_teaching_event(
            "calculator.history_toggled", {"visible": bool(visible)})

    def _calculator_history_recalled(self, entry_id):
        if self.calculator_widget is None:
            return
        entry = next((item for item in self.calculator_widget.history.entries
                      if item.id == entry_id), None)
        if entry is None:
            return
        self._emit_calculator_teaching_event("calculator.history_recalled", {
            "mode": entry.mode, "expression": entry.input, "result": entry.result,
        })

    def _emit_calculator_teaching_event(self, name, details):
        bus = getattr(self, "teaching_events", None)
        if bus is None:
            return
        operation = bus.begin_operation(name)
        if operation is None:
            return
        try:
            bus.emit_result(operation, name, "success", details)
        finally:
            bus.discard_operation(operation)

    @toolbox_action('calculator.input')
    def _calc_input(self, code):
        if self.calc_panel is None or self.calculator_widget is None:
            self.open_calculator()
        self.calculator_widget.input_code(str(code))
        self._calc_expr = self.calculator_widget.expression_edit.text()
        self._calc_just_evaluated = (
            str(code) == "=" and not bool(self.calculator_widget.error_label.text()))

    def _calc_eval(self, expr):
        try:
            engine = (self.calculator_widget.engine if self.calculator_widget is not None
                      else CalculatorEngine(angle_mode=self.calculator_angle_mode))
            return engine.calculate(str(expr)).display
        except CalculatorError:
            return tr("calc_state_error")
        except Exception:
            LOGGER.exception("计算器执行失败")
            return tr("calc_state_error")

    @staticmethod
    def _calc_format(val):
        try:
            if isinstance(val, float) and (math.isinf(val) or math.isnan(val)):
                return tr("calc_state_overflow")
            if isinstance(val, float) and val.is_integer():
                return str(int(val))
            text = f"{val:.10g}"
            return text
        except Exception:
            return tr("calc_state_error")

    def _calc_copy(self):
        if self.calculator_widget is not None:
            self.calculator_widget.copy_result()

    # --- 随机点名 ---
    def load_roster(self):
        self.roster = []
        self.roster_drawn = set()
        try:
            if os.path.exists(ROSTER_FILE):
                with open(runtime_file_path(ROSTER_FILE), encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    names = data.get("names", [])
                    drawn = data.get("drawn", [])
                elif isinstance(data, list):
                    names, drawn = data, []
                else:
                    names, drawn = [], []
                self.roster = [str(n).strip() for n in names if str(n).strip()]
                self.roster_drawn = set(str(n) for n in drawn if str(n) in self.roster)
            self.persistence_health.success("roster")
        except Exception as e:
            self.persistence_health.failure("roster", e)
            track_event("roster_load_failed", **error_metadata(e))

    def save_roster(self):
        try:
            path = runtime_file_path(ROSTER_FILE, write=True)
            payload = {"names": self.roster, "drawn": sorted(self.roster_drawn)}
            atomic_write_json(path, payload)
            self.persistence_health.success("roster")
        except Exception as exc:
            self.persistence_health.failure("roster", exc)
            track_event("roster_save_failed", **error_metadata(exc))

    @toolbox_action('roster.opened')
    def open_roster_panel(self):
        self.show_only_sub(None)
        if self.roster_panel is None:
            self.roster_panel, layout = self._make_tool_window(tr("roster"))
            self.roster_result = QLabel(tr("roster_start_hint"))
            self.roster_result.setObjectName("TimerDisplay")
            self.roster_result.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.roster_result.setMinimumWidth(200)
            layout.addWidget(self.roster_result)
            self.roster_stats = QLabel(trf("roster_stats", total=0, drawn=0))
            layout.addWidget(self.roster_stats)
            self.roster_list = QListWidget()
            self.roster_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
            self.roster_list.setMinimumHeight(140)
            layout.addWidget(self.roster_list)
            row1 = QHBoxLayout()
            btn_draw = self.btn_roster_draw = QPushButton(tr("roster_draw"))
            btn_draw.clicked.connect(self.draw_random_name)
            row1.addWidget(btn_draw)
            btn_reset = self.btn_roster_reset = QPushButton(tr("roster_reset"))
            btn_reset.clicked.connect(self.reset_drawn_names)
            row1.addWidget(btn_reset)
            layout.addLayout(row1)
            row2 = QHBoxLayout()
            btn_import = QPushButton(tr("roster_import"))
            btn_import.clicked.connect(self.import_roster)
            row2.addWidget(btn_import)
            btn_add = QPushButton(tr("roster_add"))
            btn_add.clicked.connect(self.add_roster_name)
            row2.addWidget(btn_add)
            btn_del = QPushButton(tr("roster_delete"))
            btn_del.clicked.connect(self.delete_roster_names)
            row2.addWidget(btn_del)
            layout.addLayout(row2)
            hint = QLabel(tr("roster_file_hint"))
            layout.addWidget(hint)
        self.refresh_roster_ui()
        self.roster_panel.adjustSize()
        x, y = self._floating_anchor(self.roster_panel.width(), self.roster_panel.height(), gap=20)
        self.roster_panel.move(x, y)
        self.roster_panel.show()
        self.raise_floating(self.roster_panel)
        self.heartbeat_refresh()
        track_event("roster_opened", count=len(self.roster))

    def refresh_roster_ui(self):
        if not hasattr(self, "roster_list"):
            return
        self.roster_list.clear()
        for name in self.roster:
            mark = "✓ " if name in self.roster_drawn else ""
            self.roster_list.addItem(f"{mark}{name}")
        self.roster_stats.setText(trf("roster_stats", total=len(self.roster), drawn=len(self.roster_drawn)))

    @toolbox_action('roster.drawn')
    def draw_random_name(self):
        pool = [n for n in self.roster if n not in self.roster_drawn]
        if not pool:
            if not self.roster:
                self.roster_result.setText(tr("roster_empty"))
                return
            # 全员已点：自动重置再抽
            self.roster_drawn.clear()
            pool = list(self.roster)
        name = random.choice(pool)
        self.roster_drawn.add(name)
        self.roster_result.setText(name)
        self.save_roster()
        self.refresh_roster_ui()
        self._show_name_projection(name)
        track_event("roster_draw", left=len(self.roster) - len(self.roster_drawn))

    # --- 抽中结果大字投影 / 临时全屏展示 ---
    NAME_PROJECTION_MS = 3000      # 投影自动消失时间
    _name_projection = None
    _name_projection_label = None
    _name_projection_timer = None

    def _show_name_projection(self, name):
        """把抽中的名字以大字全屏投影展示片刻（自动消失；点击/按键可立即关闭）。"""
        if self.lifecycle.state in (LifecycleState.HIDDEN, LifecycleState.QUITTING):
            return
        if self._name_projection is None:
            win = QWidget()
            self.lifecycle.register_tool_window(win)
            win.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
            win.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
            win.setStyleSheet("background-color: #111;")
            outer = QVBoxLayout(win)
            outer.setContentsMargins(0, 0, 0, 0)
            outer.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label = QLabel(name)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet("color: #ffe600; background: transparent;")
            # 字号按屏幕尺寸自适应：取屏幕短边的 1/6，约相当于整屏显示 1 个词的名字
            screen = self.screen_geometry(self) or QApplication.primaryScreen().availableGeometry()
            font_px = max(80, int(min(screen.width(), screen.height()) / 6))
            label.setFont(QFont("Microsoft YaHei", font_px, QFont.Weight.Black))
            outer.addWidget(label)
            # 关闭桩：任意鼠标按下与按键都立即关闭投影
            win.mousePressEvent = lambda _e: self._close_name_projection()
            win.keyPressEvent = lambda _e: self._close_name_projection()
            win.setWindowState(Qt.WindowState.WindowFullScreen)
            win.showFullScreen()
            self._name_projection = win
            self._name_projection_label = label
            if self._name_projection_timer is None:
                self._name_projection_timer = QTimer(self)
                self._name_projection_timer.setSingleShot(True)
                self._name_projection_timer.timeout.connect(self._close_name_projection)
        else:
            self._name_projection_label.setText(name)
        # 重新启动自动关闭计时
        self._name_projection.show()
        self._name_projection.raise_()
        force_topmost(self._name_projection.winId())
        self._name_projection.activateWindow()
        self._name_projection_timer.start(self.NAME_PROJECTION_MS)
        track_event("name_projection_shown")

    def _close_name_projection(self):
        if self._name_projection_timer is not None:
            self._name_projection_timer.stop()
        if self._name_projection is not None and self._name_projection.isVisible():
            self._name_projection.hide()
        track_event("name_projection_closed")

    @toolbox_action('roster.reset')
    def reset_drawn_names(self):
        self.roster_drawn.clear()
        self.save_roster()
        self.refresh_roster_ui()
        if hasattr(self, "roster_result"):
            self.roster_result.setText(tr("roster_reset_done"))
        track_event("roster_reset")

    def add_roster_name(self):
        self.timer.stop()
        try:
            text, ok = QInputDialog.getText(self, tr("roster_add_title"), tr("roster_add_label"))
        finally:
            self.timer.start(self.HEARTBEAT_MS)
        if not ok:
            return
        name = text.strip()
        if not name:
            return
        if name not in self.roster:
            self.roster.append(name)
            self.save_roster()
            self.refresh_roster_ui()

    def delete_roster_names(self):
        if not hasattr(self, "roster_list"):
            return
        rows = sorted({i.row() for i in self.roster_list.selectedIndexes()}, reverse=True)
        if not rows:
            return
        for row in rows:
            if 0 <= row < len(self.roster):
                name = self.roster.pop(row)
                self.roster_drawn.discard(name)
        self.save_roster()
        self.refresh_roster_ui()

    def import_roster(self):
        self.timer.stop()
        try:
            path, _ = QFileDialog.getOpenFileName(
                self, tr("roster_import_title"), "",
                tr("roster_filter")
            )
        finally:
            self.timer.start(self.HEARTBEAT_MS)
        if not path:
            return
        names = []
        try:
            path = runtime_file_path(path)
            if os.path.getsize(path) > self.MAX_IMPORT_BYTES:
                raise ValueError(trf("err_file_too_large", path=path, limit="64 MiB"))
            if path.lower().endswith(".csv"):
                with open(path, encoding="utf-8-sig", newline="") as f:
                    reader = csv.reader(f)
                    for row in reader:
                        for cell in row:
                            cell = cell.strip()
                            if cell and cell.lower() not in ("姓名", "name", "名字"):
                                names.append(cell)
            else:
                with open(path, encoding="utf-8-sig") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        # 兼容逗号/顿号/空白分隔
                        parts = [p.strip() for p in line.replace("、", ",").replace("，", ",").replace("\t", ",").split(",")]
                        names.extend([p for p in parts if p])
        except (OSError, ValueError, csv.Error) as e:
            notify_user(self, tr("import_failed"), map_io_exception(e, path), level="warning", exc=e)
            return
        if len(names) > self.MAX_ROSTER_NAMES:
            names = names[:self.MAX_ROSTER_NAMES]
            notify_user(self, tr("import_done"),
                        trf("roster_imported", count=len(names)), level="information")
        # 去重保序
        seen = set()
        merged = []
        for n in self.roster + names:
            if n not in seen:
                seen.add(n)
                merged.append(n)
        self.roster = merged
        self.roster_drawn &= set(self.roster)
        self.save_roster()
        self.refresh_roster_ui()
        if hasattr(self, "roster_result"):
            self.roster_result.setText(trf("roster_imported", count=len(names)))
        track_event("roster_imported", added=len(names), total=len(self.roster))

    # --- 图片 / PDF 导入（图片以 PNG→base64 内嵌进项目文件，.msd 自包含） ---
    MAX_IMPORT_BYTES = 64 * 1024 * 1024   # 单文件上限，与项目文件上限一致
    MAX_IMPORT_PIXELS = 2560              # 图片最长边上限，超限在解码前等比缩图
    MAX_IMAGE_PIXELS = 8_000_000          # 单张解码像素硬上限（约 32 MiB RGBA）
    MAX_PDF_TOTAL_PIXELS = 32_000_000     # 当前页图片总驻留像素上限（约 128 MiB RGBA）
    MAX_PDF_PAGES = 50                    # PDF 最多导入前 N 页
    PDF_EXPORT_DPI = 120                  # PDF 页面渲染分辨率（dpi）
    MAX_ROSTER_NAMES = 5000               # 点名名单行数上限

    def import_media(self):
        with teaching_document_operation(self, "media.imported") as (events, operation):
            return self._import_media_operation(events, operation)

    def _import_media_operation(self, events=None, operation=None):
        self.timer.stop()
        outcome, details = "failed", {}
        try:
            options = QFileDialog.Option.DontUseNativeDialog
            context = getattr(self, "runtime_context", RUNTIME_CONTEXT)
            default = (getattr(self, "_teaching_media_source_path", None)
                       or str(context.paths.data_dir)) if context.paths.practice else ""
            path, _ = QFileDialog.getOpenFileName(
                self, tr("import_media"), default, tr("import_media_filter"), options=options)
            if not path:
                outcome, details = "cancelled", {}
                return False
            path = runtime_file_path(path)
            sample = (getattr(self, "_teaching_media_source_path", None) is not None
                      and Path(path) == Path(self._teaching_media_source_path))
            self.canvas._cancel_smart_recognition(drop_pending=True)  # 导入前放弃未触发的延迟识别
            size = os.path.getsize(path)
            if size > self.MAX_IMPORT_BYTES:
                raise ValueError(trf("err_file_too_large", path=path, limit="64 MiB"))
            if path.lower().endswith(".pdf"):
                before_ids = tuple(page["page_id"] for page in self.canvas.document_pages()) if operation is not None else None
                if operation is not None:
                    self._teaching_pdf_cancelled = False
                count = self.import_pdf(path)
                if count:
                    track_event("pdf_imported", pages=count)
                    notify_user(self, tr("import_done"),
                                trf("import_pdf_summary", count=count, name=os.path.basename(path)),
                                level="information")
                    outcome = "success"
                    if operation is not None:
                        pages = self.canvas.pages
                        separate = (tuple(page["page_id"] for page in pages[:len(before_ids)]) == before_ids
                                    and len(pages) - len(before_ids) == count
                                    and len({page["page_id"] for page in pages}) == len(pages)
                                    and all(len(page.get("images", [])) == 1 for page in pages[len(before_ids):])
                                    and self.canvas.current_page == len(before_ids) and self.canvas.whiteboard_mode)
                        outcome = "success" if separate else "failed"
                        details = {"kind": "pdf", "pages_added": len(pages) - len(before_ids), "pages": len(pages),
                                   "separate_pages": separate, "source_sample": sample}
                    return True
                if operation is not None and self._teaching_pdf_cancelled:
                    outcome = "cancelled"
                return False
            else:
                before_ids = frozenset(item["id"] for item in self.canvas.image_items) if operation is not None else None
                item = self.import_image_file(path)
                if item is None:
                    notify_user(self, tr("import_failed"),
                                trf("err_unsupported_image", path=path), level="warning")
                    return False
                track_event("image_imported")
                notify_user(self, tr("import_done"),
                            trf("import_image_summary", name=os.path.basename(path)),
                            level="information")
                outcome = "success"
                if operation is not None:
                    added = [row for row in self.canvas.image_items if row["id"] not in before_ids]
                    valid = len(added) == 1 and added[0]["id"] == item["id"] and not item["pixmap"].isNull()
                    outcome = "success" if valid else "failed"
                    details = {"kind": "image", "images": len(added), "source_sample": sample}
                    if valid:
                        self._teaching_media_original_id = item["id"]
                return True
        except (OSError, ValueError, RuntimeError, MemoryError) as exc:
            notify_user(self, tr("import_failed"), map_io_exception(exc, locals().get("path", "")),
                        level="warning", exc=exc)
            return False
        finally:
            self.timer.start(self.HEARTBEAT_MS)
            self.heartbeat_refresh()
            if events is not None:
                events.emit_result(operation, "media.imported", outcome, details)

    def import_image_file(self, path):
        """有界解码一张图片并插入画布；返回新 image item 或 None。"""
        try:
            path = runtime_file_path(path)
        except (ValueError, OSError) as exc:
            notify_user(self, tr("import_failed"), runtime_io_message(exc, path), level="information")
            return None
        reader = QImageReader(path)
        reader.setAutoTransform(True)     # 尊重 EXIF 旋转方向
        source_size = reader.size()
        if not source_size.isValid():
            return None
        target = _bounded_image_size(
            source_size.width(), source_size.height(),
            self.MAX_IMPORT_PIXELS, self.MAX_IMAGE_PIXELS,
        )
        if target.isEmpty():
            return None
        if target != source_size:
            # QImageReader 在解码器内降采样，避免先分配巨幅原图再缩小导致主线程假死/OOM。
            reader.setScaledSize(target)
        image = reader.read()
        if image.isNull():
            return None
        target = _bounded_image_size(
            image.width(), image.height(), self.MAX_IMPORT_PIXELS, self.MAX_IMAGE_PIXELS,
        )
        if target.isEmpty():
            return None
        if image.size() != target:
            # 某些插件会忽略 setScaledSize；解码后再守一次边界，绝不把超限图放进撤销栈。
            image = image.scaled(target, Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
        pixmap = QPixmap.fromImage(image)
        context = getattr(self, 'runtime_context', None)
        if (context is not None and not context.paths.practice and not context.embedded):
            return self._ensure_image_annotation().adopt(pixmap)
        return self.insert_image_pixmap(pixmap)

    def insert_image_pixmap(self, pixmap, pos=None, *, record_undo=True, finalize=True):
        """插入一张位图；批量调用可延迟撤销、页面保存和 UI 刷新。"""
        cv = self.canvas
        if cv is None or pixmap is None or pixmap.isNull():
            return None
        if len(cv.image_items) >= MAX_IMAGES_PER_PAGE:
            raise ValueError(tr("import_failed"))
        incoming_pixels = pixmap.width() * pixmap.height()
        resident_pixels = sum(
            max(0, item["pixmap"].width() * item["pixmap"].height())
            for item in cv.image_items
            if item.get("pixmap") is not None and not item["pixmap"].isNull()
        )
        if incoming_pixels <= 0 or resident_pixels + incoming_pixels > self.MAX_PDF_TOTAL_PIXELS:
            raise ValueError(tr("import_failed"))
        if pos is None:
            pos = cv.to_document(QPointF(cv.width() / 2.0, cv.height() / 2.0))
        item = {
            "id": uuid.uuid4(),
            "pos": QPointF(pos),
            "size": QSizeF(float(pixmap.width()), float(pixmap.height())),
            "rotation": 0.0,
            "pixmap": pixmap,
        }
        if record_undo:
            cv.push_undo()
        cv.image_items.append(item)
        cv.selected_ids = set() if cv.preserve_original_images else {item["id"]}
        if finalize:
            if cv.whiteboard_mode:
                cv.save_current_page()
            self.sync_selection_controls()
            self.position_selection_panel(cv.selection_bounds())
            cv.mark_content_changed()
        return item

    def import_pdf(self, path):
        """Stage bounded PDF pages, then append them as independent board pages.

        No live page/history/selection is changed until every selected PDF page
        rendered successfully. Cancellation and errors discard the whole batch.
        """
        if not self.canvas or self._document_transition_active:
            return 0
        try:
            path = runtime_file_path(path)
        except (ValueError, OSError) as exc:
            notify_user(self, tr("import_failed"), runtime_io_message(exc, path), level="information")
            return 0
        try:
            from PyQt6.QtPdf import QPdfDocument
        except ImportError:
            notify_user(self, tr("import_failed"), tr("import_pdf_unsupported"), level="warning")
            return 0
        document = QPdfDocument(None)
        progress = None
        self._document_transition_active = True
        self.pause_callbacks()
        try:
            error = document.load(path)
            if error != QPdfDocument.Error.None_:
                raise ValueError(str(error) or tr("import_failed"))
            cv = self.canvas
            if self.image_annotation is not None and self.image_annotation.page is not None:
                self.image_annotation.stash()
                if cv.whiteboard_mode:
                    cv.save_current_page()
                existing = list(cv.pages)
            else:
                existing = cv.document_pages()
            total = document.pageCount()
            count = min(total, self.MAX_PDF_PAGES, MAX_PAGES - cv.document_page_count())
            if count <= 0:
                raise ValueError(trf("page_limit", count=MAX_PAGES))
            if count < total:
                notify_user(self, tr("import_done"), trf("import_pdf_pages_limited", count=count),
                            level="information")
            resident_pixels = sum(
                image["pixmap"].width() * image["pixmap"].height()
                for page in existing for image in page.get("images", [])
                if image.get("pixmap") is not None and not image["pixmap"].isNull())
            remaining = self.MAX_PDF_TOTAL_PIXELS - resident_pixels
            staged = []
            progress = self._create_document_progress(tr("import_media"), count)
            for index in range(count):
                progress.setLabelText(trf("document_page_progress", index=index + 1, total=count))
                progress.setValue(index)
                QApplication.processEvents()
                if progress.wasCanceled():
                    if getattr(self, "teaching_events", None) is not None:
                        self._teaching_pdf_cancelled = True
                    notify_user(self, tr("import_media"), tr("import_pdf_cancelled"), level="information")
                    return 0
                try:
                    points = document.pagePointSize(index)
                    if points.width() <= 0 or points.height() <= 0:
                        raise ValueError("invalid PDF page size")
                    scale = self.PDF_EXPORT_DPI / 72.0
                    # Allocate a fair share so an early large page cannot silently
                    # consume the entire document budget and suppress later pages.
                    budget = min(self.MAX_IMAGE_PIXELS, remaining // (count - index))
                    target = _bounded_image_size(max(1, int(points.width() * scale)),
                                                 max(1, int(points.height() * scale)),
                                                 self.MAX_IMPORT_PIXELS, budget)
                    if target.isEmpty():
                        raise ValueError("PDF image memory budget exhausted")
                    image = document.render(index, target)
                    if image.isNull() or image.width() * image.height() > budget:
                        raise ValueError("invalid PDF page rendering")
                    pixmap = QPixmap.fromImage(image)
                    del image
                    if pixmap.isNull():
                        raise ValueError("null PDF bitmap")
                    remaining -= pixmap.width() * pixmap.height()
                    fit = min(1.0, max(1, cv.width()) * 0.95 / pixmap.width(),
                              max(1, cv.height()) * 0.95 / pixmap.height())
                    item = {"id": uuid.uuid4(), "pos": QPointF(cv.width() / 2, cv.height() / 2),
                            "size": QSizeF(pixmap.width() * fit, pixmap.height() * fit),
                            "rotation": 0.0, "pixmap": pixmap}
                    staged.append({"page_id": str(uuid.uuid4()),
                                   "name": f"{os.path.basename(path)[:230]} — {index + 1}",
                                   "segments": [], "texts": [], "shapes": [], "images": [item]})
                except Exception as exc:
                    raise RuntimeError(trf("import_pdf_page_error", index=index + 1,
                                           detail=str(exc)[:500])) from exc
                progress.setValue(index + 1)
                QApplication.processEvents()
                if progress.wasCanceled():
                    if getattr(self, "teaching_events", None) is not None:
                        self._teaching_pdf_cancelled = True
                    notify_user(self, tr("import_media"), tr("import_pdf_cancelled"), level="information")
                    return 0
            # Commit only after the whole bounded batch succeeds. Histories remain
            # per-page, just as with new_page/switch_page, never across PDF pages.
            cv.enter_whiteboard()
            cv.pages = existing + staged
            cv.current_page = len(existing)
            cv.load_page(staged[0])
            cv.reset_history()
            cv.mark_content_changed()
            self.update_whiteboard_ui()
            self.sync_selection_controls()
            self.position_selection_panel(QRectF())
            return len(staged)
        finally:
            document.close()
            if progress is not None:
                progress.close()
                progress.deleteLater()
            self._document_transition_active = False
            self.resume_callbacks()

if __name__ == "__main__":
    if PRACTICE_REQUEST is not None:
        from teaching.application import run_practice_application
        sys.exit(run_practice_application(PRACTICE_REQUEST, sys.modules[__name__]))
    ensure_directories()
    setup_logging()

    def _log_unhandled(exc_type, exc, tb):
        # PyQt6 在槽函数/虚函数里遇到未捕获异常时，默认直接终止整个进程——一个边角 bug
        # 就让整堂课的板书全部消失。装了自定义钩子之后 PyQt 只调用它，程序继续运行。
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc, tb)
            return
        LOGGER.error("未捕获异常", exc_info=(exc_type, exc, tb))
        with contextlib.suppress(Exception):
            track_event("unhandled_exception")

    sys.excepthook = _log_unhandled
    initialize_interface_preferences()
    from single_instance import SingleInstanceGuard
    set_windows_app_user_model_id()
    LOGGER.info("MyScreenDraw %s starting (lang=%s)", APP_VERSION, CURRENT)

    from system_input import SystemInputApplication
    app = SystemInputApplication(sys.argv)
    instance_guard = None
    if "--smoke" not in sys.argv[1:] and "--smoke-ui" not in sys.argv[1:]:
        try:
            if _INSTANCE_STARTUP is not None and _INSTANCE_STARTUP.role == "primary":
                instance_guard = SingleInstanceGuard(lease=_INSTANCE_STARTUP.lease, parent=app)
                instance_guard.start_primary_server()
            else:
                # Non-Windows keeps the existing Qt lock/server fallback.
                instance_guard = SingleInstanceGuard(parent=app)
                if not instance_guard.acquire_or_notify():
                    LOGGER.info("Existing MyScreenDraw instance activated")
                    sys.exit(0)
        except RuntimeError:
            LOGGER.exception("Unable to establish single-instance endpoint")
            sys.exit(1)
        app.aboutToQuit.connect(instance_guard.close)
    # The build pipeline uses this bounded path to verify that a frozen bundle can
    # import Qt, create its runtime directories, and exit without opening windows.
    if "--smoke" in sys.argv[1:]:
        LOGGER.info("MyScreenDraw %s smoke check passed", APP_VERSION)
        sys.exit(0)
    app.setApplicationName(tr("app"))
    app.setOrganizationName("MyScreenDraw")
    app.setWindowIcon(QIcon())
    install_qt_translations(app)
    # 窗口创建是启动时唯一的「无界面可依赖」步骤：失败就弹友好错误并退出，
    # 不裸崩。Qt 虚函数/构造异常在 PyQt6 下会终结进程，必须在这里拦下。
    try:
        pnl = ControlPanel()
        cvs = DrawingCanvas(pnl)
        pnl.canvas = cvs
    except Exception as exc:
        LOGGER.exception("窗口创建失败")
        QMessageBox.critical(None, tr("app"), trf("err_window_create", detail=str(exc)))
        sys.exit(1)
    if instance_guard is not None:
        instance_guard.activation_requested.connect(pnl.lifecycle.activate_from_external_launch)
    if "--smoke-ui" in sys.argv[1:]:
        # The release pipeline uses this bounded path to construct both production
        # windows without entering the event loop or showing recovery dialogs.
        pnl.apply_theme()
        pnl.load_settings()
        # Exercise the camera binding and the visible media entrypoint without
        # enumerating devices, opening a camera, or touching a real screen.
        if app.platformName() == 'offscreen':
            from PyQt6.QtMultimedia import QVideoFrame
            sample = QImage(48, 32, QImage.Format.Format_RGB32)
            sample.fill(QColor('white'))
            decoded = QVideoFrame(sample).toImage()
            assert not decoded.isNull()
            assert pnl._ensure_image_annotation().adopt(QPixmap.fromImage(decoded)) is not None
            assert cvs.image_annotation_mode and not cvs.whiteboard_mode
            assert cvs.undo() and not cvs.image_items
        if getattr(pnl, "listener", None) is not None:
            pnl.listener.stop()
        # close() can only hide these windows. This branch has no event loop or
        # aboutToQuit cleanup, so dispose the Qt trees while Python is still live.
        import gc
        from PyQt6 import sip
        from PyQt6.QtCore import QCoreApplication, QEvent

        pnl.pause_callbacks()
        pnl.stop_update_worker()
        pnl.shutdown_autosave()
        windows = list(app.topLevelWidgets())
        for window in windows:
            if sip.isdeleted(window):
                continue
            for timer in window.findChildren(QTimer):
                timer.stop()
            window.hide()
            window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        windows.clear()
        gc.collect()
        assert not app.topLevelWidgets(), "Smoke left live Qt windows"
        LOGGER.info("MyScreenDraw %s UI smoke check passed", APP_VERSION)
        sys.exit(0)
    pnl.apply_theme()
    pnl.begin_startup_ui()
    pnl.load_settings()
    pnl.begin_usage_session()
    app.aboutToQuit.connect(pnl.save_settings)
    # 退出必须顺带收走软键盘。挂在 aboutToQuit 上而不是某个窗口的 closeEvent：
    # 退出有多条路（F12 全局热键 → exit_requested → QApplication.quit、面板的退出
    # 按钮、任务管理器之外的正常关闭），只有 aboutToQuit 是它们共同的出口。留着
    # 不关的后果是我们已经退了，TabTip/osk 还占着屏幕，用户下一次点任何输入框它
    # 又弹出来，而能收它的程序已经不在了。
    app.aboutToQuit.connect(lambda: touch_keyboard.shutdown())
    # 检查更新的线程也挂在这条出口上。QThread 还在跑就退出主线程，Qt 会打印
    # "QThread: Destroyed while thread is still running" 并可能直接崩在析构里。
    app.aboutToQuit.connect(pnl.stop_update_worker)
    app.aboutToQuit.connect(pnl.update_check_timer.stop)
    # 自启命令自愈：绿色版被搬到别的目录后，注册表里那条命令指向的是旧路径，
    # 开机时静默失效。只在用户开着自启时才纠正，关着的情况下绝不去写注册表。
    heal_autostart()
    pnl.update_whiteboard_ui()
    pnl.update_history_ui()
    # The legacy ControlPanel host has no visible contents in the icon-only UI.
    # Showing it creates a small translucent flash before the split windows settle.
    pnl.complete_startup_ui()
    # Canvas showFullScreen may finish after panel construction; rebind once the
    # HWNDs are live, then again after the first event-loop tick.
    pnl.bind_topmost_stack()
    QTimer.singleShot(0, pnl.bind_topmost_stack)
    QTimer.singleShot(200, pnl.bind_topmost_stack)
    pnl.save_settings()
    # 托盘「重启软件」传来的恢复文件：接回它就不再问自动保存（那份更旧）。
    # Core startup is ready even if the user pauses at the recovery dialog.
    QTimer.singleShot(0, acknowledge_update_startup)
    QTimer.singleShot(0, pnl.begin_update_history_session)
    pnl.schedule_startup_update_check()
    restart_file = None
    argv = sys.argv[1:]
    if "--restore" in argv:
        idx = argv.index("--restore")
        if idx + 1 < len(argv):
            restart_file = argv[idx + 1]
    if not (restart_file and pnl.restore_from_restart(restart_file)):
        pnl.offer_autosave_restore()
    pnl._teaching_restore_finished = True
    QTimer.singleShot(0, pnl.start_ppt_service)
    app.aboutToQuit.connect(pnl.prepare_optional_workers_shutdown)
    QTimer.singleShot(0, pnl.maybe_show_teaching_welcome)
    sys.exit(app.exec())
