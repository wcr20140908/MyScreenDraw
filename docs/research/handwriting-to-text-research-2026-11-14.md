# 可靠准确的手写字识别转文字：只读选型研究

**研究日期：2026-11-14（Asia/Shanghai）**
**对象：D:\MyScreenDraw 当前工作区；中文优先，兼顾常见英文字母、英文单词、数字和标点。**
**性质：调研，不是实施、模型试跑、性能验收或发布结论。**

## 0. 边界、基线与结论速读

### 0.1 本次做了什么／没有做什么

- 先读取根目录 AGENTS.md、docs/agents/domain.md 和 11-02 研究报告（L01、L02、L20）；GLOSSARY.md 与 docs/adr/ 当前不存在，没有为此补建文件。
- 读取当前笔迹采集／保存／撤销、文字与公式、Qt 输入、页面渲染和打包依赖的源码；只通过公开 HTTP GET 读取官方文档、许可证及小型模型文件元数据。
- 不操作工单，因此没有读取、创建或更新 GitHub Issues；没有创建其他代理、切换到新聊天、commit 或修改已有工作区改动。
- 没有运行应用或实屏截图，没有读取教师／学生笔迹数据，没有向任何识别服务发送图片或 ink，没有安装依赖／模型、下载权重或多 GB 资源、产生付费 API 调用，也没有运行测试或写生产／测试／配置文件。
- 研究时 HEAD 为 8332921790d44ee642cf60040300198ca818a8b4，分支 main。工作区原有大量未提交改动；下面的源码证据属于**当前工作区**，不自动代表 HEAD 或已发布版本。行号以本次读取内容为准。
- “模型大小”是上游文档或文件元数据，不是本项目安装包增量；“支持手写／中文”是官方能力声明，不是本项目测得准确率。**本次没有任何 CER、WER、延迟、内存或打包体积实测数据。**

> 唯一允许写入的文件为本报告。默认目标不存在，采用 handwriting-to-text-research-2026-11-14.md；若写入前已存在，则只使用用户指定的 -supplement 目标，不覆盖原报告。

### 0.2 推荐结论【建议，尚未验证】

**不要从“整屏截取＋一键自动覆盖笔迹”起步。**推荐 MVP 是：

1. 用户选择**自己画的单行／短语笔迹**，识别前确认所选范围、文本类型和是否完全离线。
2. 只从选中线段生成**无背景、无课件、无既有文字的规范化 ink-only 图像**，本地识别。
3. 首轮离线候选采用 **PP-OCRv5_server_rec**：官方模型卡明确标注 Apache-2.0，文档有中文／英文及手写能力说明，识别模型标称存储 81 MB；单行已经裁好时不默认捆绑检测、方向分类、文档解析或 VLM。**这只是可审计的候选，不意味着准确率已足够。**
4. 展示原笔迹与候选文字，允许逐字／整行校正；只有第二次“插入文字”确认才创建现有纯文本对象。**默认保留原笔迹，不自动替换、不自动润色。**
5. 对缺模型、无结果、超时、离线失败、潦草不可辨、公式或布局复杂情形，回到原笔迹＋人工录入／系统手写面板，不自动转云。

**最重要的备选：Windows 系统 Ink 识别器。**优先做独立、获准的兼容性验证：若在目标 Windows 10／11、语言包与便携冻结环境中均能可靠桥接，且同一评估集 CER／修正成本不劣于本地图像 OCR，可把它提升为“可用机器上的首选后端”，减轻模型分发负担。当前没有原始时间／压力序列，且 WinRT 桥接未验证，不能写成无条件开箱即用。

轻量备选为 PP-OCRv5_mobile_rec（标称 16 MB），但本次其独立官方权重模型卡访问失败，须补齐许可证证据并 A/B 测试后才能批准分发。预算允许且限定已验证 Windows 11 机型时，可评估 MyScript 专业 ink SDK。云端只作为另行授权、隐私及采购审核通过后的显式增强，不是断网降级的反方向。

### 0.3 与 11-02 报告的关系【事实与解释分开】

旧报告是全面改进审计，不是手写转文字模型评测。它描述本地优先产品定位、推荐压力校准，并明确暂缓云账号／自动上传及大规模重写（L01）。本报告沿用这些边界，深入补充识别选型；没有借旧报告测试通过数证明新功能可用，也没有复述旧工单状态作为当前结论。领域规则要求保持一致术语、显式说明架构冲突；当前增量维护规则要求保持序列化／撤销语义、诊断白名单和版本事实分层（L02、L14）。任何新增持久 ink schema 或云信任边界都应另行批准，本报告没有作出已落地 ADR。

## 1. 当前项目能交给识别器的到底是什么【源码事实】

### 1.1 笔画与样本

| 维度 | 当前源码证据 | 能力与限制 |
|---|---|---|
| 笔画身份 | 每次 _begin_stroke 创建 UUID；current_stroke_points 从落点开始（L03） | 一次落笔到结束通常形成一个 stroke id；不是一个汉字／单词。停笔图形识别后继续移动可能另起笔，不能假定硬件一次接触永远只对应一个 UUID。 |
| 输入点序 | 鼠标／多指移动追加 QPointF，再调用 add_smooth_segments（L04） | 有运行期按收到事件排列的 x/y 点列表，但不是已长期保存的原始传感器包。未见用 Qt 事件时间戳形成持久点序。 |
| 渲染线段 | 按距离插值，以 QLineF＋QPen＋id＋marker 存入 all_segments，附可选 style／options／nib（L05） | 一个输入事件能生成多段；线段数不能当传感器采样数，不能按线段数量反算书写速度。 |
| 时间 | _track_stroke_speed 使用 perf_counter 维护锚点／速度状态；多指还维护接触序列时刻（L06、L11） | 是速度／长按／输入仲裁的瞬态计时，不是可回放的逐点真实时间与全局落笔顺序。 |
| 压力 | event_pressure 从 event.points() 取第一个 pressure，失败返回 1.0；多指读 QEventPoint.pressure；普通笔开启速度宽度时将压力和速度合成线宽（L05、L07、L11） | 有部分压力读取路径，但可能为缺省值，且不保存独立逐点压力。关闭速度影响时普通笔宽不叠加压力；荧光笔恒宽。线宽不是压力原值。 |
| 持久化 | serialize_page 保存 id、p1、p2、color、width、marker 及可选风格；没有 time／pressure／原始点数组（L08） | 老项目可提供可视几何 ink，不能恢复丢失的真实时间／压力。验证器允许同笔多线段共用 id（L09），没有“字符分组”的保存字段。 |
| 擦除／撤销后的顺序 | delta 重做／形状回退会将线段追加回 all_segments；圆擦除可以删除部分段（L10、L15） | 数组顺序不能作为可靠跨笔全局时间。残存一笔可能有断裂；须保持断裂，不能跨缺口自动连成假轨迹。 |

**关键区分：**

- **原始 online ink**：真实 x/y＋笔起落＋收到的样本顺序，可选真实时间／压力／倾角及输入来源。
- **当前项目几何 ink**：按 UUID 分组的插值线段及样式。可用、可重渲染，但不是完整原始 online ink。
- **重建 ink**：顺序读取同 id 的 p1／p2，检查端点连续性并拆分断裂；只能得到近似轨迹。不要按 UUID 字典序排序，不要把人为均匀时间写成真实采集时间，不要把笔宽当压力。
- **ink-only 渲染图**：只画所选笔迹的离屏位图。适合图像模型，与实屏截图完全不同。
- **完整页面渲染／桌面截图**：可能含已有文本、公式、图片和课件内容，会产生“把原有印刷字识别出来”的虚假高分及隐私风险。

### 1.2 撤销不是字符分组

一笔结束提交 stroke_add 增量；空线段不占撤销步。当前形状识别把“原笔迹添加”和“笔迹换图形”分作两个撤销条目；撤销形状可恢复原笔迹（L10）。push_undo 的 coalesce_key 合并连续同类操作，但不是天然的多笔文字转换事务（L10）。

因此“识别一行的多个 UUID”必须另有显式请求分组。不要把汉字每个笔画分别变成文字，也不要对每个候选刷新都压撤销栈。直接异步调用 create_text_item 也不自动形成正确撤销：该函数注释说明现有创建依赖鼠标流程事先 capture_page／pending_undo（L12）。未来接受识别结果时需要明确一次原子事务；这不是现有函数已经具备的能力。

### 1.3 文字对象与公式

- 纯文字对象已有 id、text、pos、color、width、size、scale、rotation 和可选 box；可再次编辑、序列化，适合承接确认后的普通识别文字（L08、L12）。
- _TextInputEdit 是 QTextEdit；inputMethodEvent 跟踪组字，在公式模式把 commitString 送入当前槽。普通文本在插入点插入，公式则插入节点槽；不能异步抢占中文 IME 正在组字的编辑会话（L12、L13）。
- formula.py 使用受限结构树：文字 run、分数、上／下标、根式等，有布局与 hit-testing。它刻意不是通用 LaTeX 字符串解析器，未知节点 normalize 会丢弃（L13）。OCR 返回 LaTeX／MathML，**不能直接塞进 formula 字段**，也不能假定显示成普通 text 就保留了结构。
- 当前“smart recognition”是几何形状识别，不是中文手写转文字；代码中未发现 InkRecognizerContainer、OcrEngine、PaddleOCR、TrOCR 等已接入的生产路径。本次结论来自静态检索，未运行识别。
- touch_keyboard.py 提及系统 TabTip 已有 IME／手写面板，且有 osk 后备（L16）。这允许用户在系统面板重新手写输入文字，**不等于能自动识别画布上已有笔迹**；是否有中文手写面板仍依赖系统功能和语言资源。

### 1.4 Qt 触控与截图边界

当前画布 event 接管 TouchBegin／Update／End／Cancel；只有 PEN／MARKER 多指路径直接处理接触点，单指通常回到 Qt 合成鼠标事件，其他工具也依赖主接触点。程序还防止 Windows 合成鼠标导致重复笔迹（L11）。生产画布未见 tabletEvent 或 QTabletEvent 压力／倾角专用采集实现；教学控件出现 Tablet 事件枚举，不等于画布完成手写笔原始数据采集。

Qt 6.11 系列官方文档提供 QTabletEvent 的位置、压力、倾角、旋转等，以及 QEventPoint 的位置、压力、时间戳等（S01、S02）。**API 存在不证明某大屏驱动会提供真实压力、无丢点或稳定采样。**项目锁定 PyQt6／Qt 6.11.0、Python 3.11.9 的 Windows 10 x64 环境，而访问的归档文档标注 6.11.3；同系列参考不是补丁级实机验收（L17）。

项目 draw_content 会同时绘制图片、笔迹、图形、文字；完整页面渲染也读取全部对象，并按导出变换适配（L18）。屏幕导出代码还有 grabWindow 路径（L18）。研究期间没有调用这些函数。未来识别必须明确只给选中 segments、排除 shapes／texts／images，不直接拿完整页面 PNG，更不抓桌面；这样背景课件、学生姓名、窗口和通知不会被误带入识别输入。

## 2. Windows 系统方案【官方事实；项目可用性未验证】

### 2.1 Windows Ink 不是 Windows OCR，也不是系统手写输入面板

- InkRecognizerContainer 用已安装的 handwriting recognizers 对 InkStrokeContainer 执行 RecognizeAsync；GetRecognizers 可枚举识别器、SetDefaultRecognizer 选择引擎。API 标注 Windows 10 10.0.10240.0 起、UniversalApiContract v1；文档明确识别引擎不可用时容器可能为空（S03）。
- 官方 InkRecognizer.Name 表列简体中文、繁体中文和英语识别器。简体的表中标签为 zh，而不是可直接假定识别器 Name 等于 zh-CN；Name 是本地化显示名，须根据真实枚举结果映射（S05）。中文引擎对英文／数字混写的实际表现仍需评估，不能以“安装中文”代替混写测试。
- 官方指南把基本 handwriting recognition 定位为单行输入；更复杂的文档结构、列表、文字／图形分析属于 InkAnalyzer 等 ink analysis API（S04、S12）。整块白板识别阅读顺序不是免费附带的能力。
- Windows.Media.Ocr.OcrEngine 接收图像而非笔画。桌面支持限制文档把 Windows.Media.Ocr 各类明确列在要求 package identity 的 API 清单中（S11）。便携 exe／PyInstaller onedir **不能假定直接可用**；即使增加 MSIX 身份，系统图像 OCR 也不因此变成已经验证的中文潦草字引擎。与 InkRecognizerContainer 不要混为一谈。
- 系统 TabTip 手写面板把用户重新书写转换成焦点文本输入，是交互降级入口，不是批量转换历史笔迹接口。

### 2.2 语言组件与无网络部署

Windows FOD 文档区分 Basic、OCR、Handwriting 等功能；Handwriting 和 OCR 依赖相同语言的 Basic，且并非所有语言都提供所有 FOD（S06）。装显示语言、中文输入法、中文界面或英文 OCR 包，均不能证明简体中文手写识别器已就绪。

**建议：**能力探测至少区分 API 存在、可激活、已枚举引擎、中文引擎可选、识别调用成功。缺组件时解释原因并允许用户手动录入；由管理员／用户通过系统设置及适配该 Windows 版本的官方 FOD 来源配置，程序不自动下载语言包或修改系统。学校 WSUS、禁用 Windows Update、离线镜像与权限不同，都可能使安装阻塞。不要给出“绿色版内置系统语言包”的未经许可分发方案。

系统 ink 是本地安装识别器路线，没有文档中的逐次云 API 费用；语言包安装／维护另有成本。**本次没有抓包证明整机绝无网络流量**；实际发布还应断网验证、区分 Windows 自身更新／遥测与应用识别路径。

### 2.3 把 Qt 笔迹送入 WinRT 的接口边界

InkPoint 可表示位置和压力，复杂构造还含倾角／Timestamp；位置使用 DIP，部分扩展成员标注 Windows 10 1703 引入。InkStrokeBuilder.CreateStrokeFromInkPoints 接收 ink 点及变换，存在带起始时间／持续时间的重载（S07、S08）。仅 x/y 路线可以研究，不应为缺失字段伪造“真实压力／时间”。

InkRecognitionResult 公开 BoundingRect、GetStrokes、GetTextCandidates，用于显示分词范围、关联输入笔画和替代候选；该类公开成员没有可直接使用的数值 Confidence（S09）。**候选排序不是“正确概率 99%”**，没有可用数值时 UI 应标注“未提供置信度”，不能合成百分比。

Microsoft 官方桌面指南允许桌面应用调用一部分 WinRT API，并说明 .NET／C++ 项目配置和 API 限制（S10、S11）。但：

1. 文档主要是 C#／C++／UWP 示例；不是现有 Python／PyQt6 的即插即用绑定。
2. 不应把 UWP 的 XAML InkCanvas 嵌进 QWidget 当作必要前提，也不应把 InkPresenter／CoreWindow 依赖的 UI 路径与纯数据构造路径混用。
3. 本次在桌面不支持／需身份清单未检到 InkRecognizerContainer、InkAnalyzer 的明确条目；清单自称可能不完备。**“未列出”不是便携程序已验收的证据。**
4. 独立 helper 仍需验证 COM／WinRT apartment 初始化、异步生命周期、线程切换、SDK contract、普通用户权限、位数、冻结包 DLL 和进程退出／取消；不是简单 pip 安装一个名字叫 winrt 的包即可完成。
5. 原始采集点用文档坐标统一归一化；不要在屏幕物理像素、Qt 逻辑坐标、白板缩放后的文档坐标与 InkPoint DIP 间重复缩放。

**建议的桥接试验顺序：**先在获准的外部实验环境，以人工合成单行轨迹验证无包身份 C++/WinRT 数据路径；再测语言缺失／切换、冻结包、并发取消和安全退出；最后才比较真实合法评估数据。当前调研没有编写或运行 helper。

### 2.4 传统 Tablet PC COM 的后备价值

Microsoft 仍有 IInkRecognizerContext 等 Win32 COM 官方参考，可设置 Strokes、RecognitionFlags／Guide 并执行同步或后台识别（S13）。它是实际存在的 Windows 技术路线，可能比要求 UWP UI 的方案更适合老桌面环境；但是老式系统组件、COM 注册、识别器语言、位数和 Python 桥接均未验证。**仅作为系统 WinRT 方案阻塞时的技术后备，不因为文档写最低支持旧 Windows 就宣称本项目 Windows 10／11 冻结包必然可用。**

## 3. 本地图像 OCR 与手写专用模型【官方事实】

### 3.1 PP-OCRv5：中文优先、体量可控的图像候选

PP-OCRv5 官方介绍明确支持简体／繁体中文、拼音、英语、日语，并加强复杂中英文手写、竖排和生僻字场景（S14）。它是通用图像文字识别方案，不是利用笔画时间序列的模型。官方内部 benchmark 与“比上一代提升”等数字**不能用于预测本项目教师潦草字 CER**。

| 官方模型 | 文档模型存储（MB） | 对本项目的用途 |
|---|---:|---|
| PP-OCRv5_mobile_rec | 16 | 裁好的单行识别；较小体积备选，独立权重许可本次未补齐。 |
| PP-OCRv5_server_rec | 81 | 单行识别；已取得官方权重卡 Apache-2.0 声明，推荐首轮候选。 |
| PP-OCRv5_mobile_det | 4.7 | 多行／块图像的文字检测；单行 MVP 不默认需要。 |
| PP-OCRv5_server_det | 84.3 | 多行检测的大模型备选；不默认捆绑。 |

数值来自模型识别／检测模块表（S15、S16）。只作模型存储量级参考；**不是下载压缩包字节、运行 RSS、磁盘安装总量或最终 ZIP 增量**。检测与识别型号也不应按名称强行绑定，组合可单独评估。

官方识别输出有 rec_text、rec_score；rec_score 是预测行的 confidence score，不是每个汉字可校准的错误概率，也不是开箱即用 N-best 字符候选（S15）。默认 top-1 输出下，人工编辑仍必要。若自行做 CTC beam／多后端／多渲染候选，那是新增工程、额外延迟与评估任务，不是现有 API 已给出。

**许可与依赖事实：**

- PaddleOCR 代码 LICENSE 为 Apache-2.0（S17）；官方 PaddlePaddle/PP-OCRv5_server_rec 权重模型卡也独立标注 Apache-2.0（S18）。分发仍应按实际文件保留许可／NOTICE、来源、版本及转换说明；代码许可不能自动替其他 checkpoint 背书。
- 官方有 Windows pip 安装与 CPU 版路线（S19），不等于已验证项目锁定的 Python／Qt、教室低端 CPU、Windows 10／11 或 PyInstaller 冻结包。不能把 Linux Xeon／Tesla T4 的上游时延表当课堂大屏数据。
- 当前识别模块文档有 paddle_static、onnxruntime 等推理引擎入口，默认推荐 paddle_static；并提示官方模型默认从 Hugging Face 下载（S15）。**未来必须配置已经审计的本地模型路径，禁止首用悄悄联网下载。**不可照抄文档中读远程示例图片／自动下载模型的代码。
- ONNX Runtime 的代码是 MIT（S20），但模型转换／算子兼容／预后处理一致性、字符字典和量化精度必须另验。轻运行库不等于零依赖；比较 Paddle 原生与 ONNX CPU 包的实际体积、VC runtime、线程数、CPU 指令要求及内存。
- ONNX Runtime 官方隐私文档明确有依构建／平台而异的遥测及禁用选项，且仅运行期 API 关闭可能晚于初始化事件（S21）。**离线模型不等于自动无遥测**；应在初始化前禁用或使用无遥测构建，再做断网及出站观测。选定版本是否支持文档中的开关必须单独核实，不写全局配置来绕过。

文档版本复现：S15–S17 已用官方仓库提交 dab3fe35379033fdcb2d0e9572fac0b36c9a9ebf 固定并重新读取，与 main 内容一致。该快照的模块表也有 PP-OCRv6 条目；本报告明确只选 PP-OCRv5 子项，不把“当前表中存在”当 v6 已适配本项目，更不自动追最新模型。

### 3.2 TrOCR：真正手写专用，但现成 checkpoint 不是中文保证

Microsoft 官方 unilm/trocr 发布 Transformer 图像编码＋文字解码识别方案，包含 IAM 手写基准 checkpoint；官方仓库许可 MIT（S22、S23）。Microsoft 命名空间的 trocr-base-handwritten 模型卡标注 MIT、IAM 微调、单行图像输入，并明确模型卡由 Hugging Face 团队撰写，不是微软团队的原始卡（S24）。不能隐去这一出处差异。

它可作为**英文单行手写专项对照**，但现成 IAM checkpoint 没有本报告可验证的中文部署能力证据；“Transformer／手写专用”不能推出中文连笔识别准确。需要中文 tokenizer、标签体系与有许可的中文训练／微调数据时，已超出 MVP 的纯部署范围。

本次只读模型元数据：model.safetensors 为 1,333,384,464 字节，pytorch_model.bin 为 1,333,508,485 字节，约 1.33 GB／种格式；两者是替代格式，并非必须同时捆绑（S25）。另有 PyTorch／Transformers、tokenizer、推理解码及内存依赖。没有下载任何权重。对本项目绿色包，首版不推荐这个 base 级手写模型；small 变体／量化只能列作后续另验，不能沿用 base 的大小或宣称量化无损。

### 3.3 其他候选的排除理由

- **Tesseract**：官方 FAQ 明确说用于手写“won’t work very well”，因为设计面向印刷文本（S26）。可作打印字对照，不推荐作为中文潦草字主后端；安装 chi_sim 数据不能改变这个定位。
- **PaddleOCR-VL-0.9B**：官方文档是多语文档解析 VLM，涵盖文字／表格／公式等（S45），不等于中文单行连笔专用模型。参数规模、生成式依赖和布局处理增加资源／幻觉／维护面；本次不下载，不把 0.9B 当 0.9 MB，也不把它替换 formula.py 的结构树。
- **HunyuanOCR**：官方 README 当前介绍 1.5 和 CPU／llama.cpp 等路线，但根 LICENSE 实际为 Tencent Hunyuan Community License，有适用地域和使用条件（S46、S47），**不能写成 Apache-2.0 或宽松 OSI 开源**。模型、runtime、GGUF 转换、GPL 项目的分发关系和适用地区未审定，不推荐首版捆绑。通过独立进程调用不自动免除许可义务。

**建议：**没有找到可以凭本次一手证据无条件批准的“零依赖、通用中文潦草／连笔、已校准置信度的小型纯开源笔迹序列模型”。这不代表市场不存在，只代表不能在缺权重许可／部署证据时给项目承诺。

## 4. 真正的笔迹序列识别与专业 SDK

### 4.1 序列有什么优势与代价【技术解释／建议】

笔起落、笔画归属与真实顺序可帮助区分重叠笔画、连笔和符号；图像已经失去这些信息。但“有序列就一定更准确”没有普适保证：不同人笔顺、回补笔画、并发多人书写、橡皮删除和断裂都会改变输入分布。只有同一合法语料、同一选区和相同人工确认流程的 A/B 结果能支持判断。

老项目仅适合几何重建 ink；原始序列与重建序列要分开标注、分开计分。新采集若要保留点序／时间，需另行批准 schema、容量、旧项目兼容和匿名化规则；不是本次顺手修改笔迹格式。多触点应先按输入会话／stroke id 隔离，不把两个书写者的同时笔画按时间混成一句话。

### 4.2 MyScript iink SDK【官方事实】

- 官方支持简体中文、繁体中文、英语等语言，有文字／数学／Raw Content 等识别器，以及候选和校正接口（S28–S32）。JIIX 定义 ink 几何、点序及力等可交换信息；并非只有屏幕图片。
- 候选可用于修正识别结果；不同语言／资源／识别器支持项需检查。Java 候选文档只是候选机制证据，不是 Windows C++ 的可直接粘贴 API；文档还指出 mul_Latn 资源不支持该页候选能力（S29）。
- **重要兼容事实：SDK 4.5 平台验证表中，Windows Desktop 与 UWP 的 min／max 均为 Windows 11 build 26100；Desktop x64 有 C++／.NET Framework 4.8.1 路线（S27）。**这不是对 Windows 10 的官方验证承诺，也不能反向证明 Windows 10 一定无法运行。旧版可否使用、授权期限、SDK 支持和目标硬件须书面确认；不能拿旧博客覆盖当前表。
- 定价页区分 on-device 按设备许可与 cloud 按请求；免费 25 个设备许可和 2,000 次 cloud 请求**仅测试／开发**，生产需要联系签约（S31）。本次没有申请许可证或消耗免费额度。

**建议定位：**专业中文连笔／数学体验的商业备选，不是无成本离线开源方案。识别资源、许可证激活／绑定、更换教室大屏、断网长期使用和 SDK DLL／runtime 体积均待供应商与实包确认；不能编造精确大小。当前 GPL-3.0-or-later／PyQt GPL 项目必须单独审查专有 SDK 的链接与再分发条件（L19），不能认定购买开发许可就允许公开分发整个绿色包。

### 4.3 Google ML Kit Digital Ink【官方事实与排除】

Google 官方明确 Digital Ink 输入是 Ink 向量而非相机图像，下载语言模型后设备端离线识别，支持 300+ 语言／多书写系统；官方平台只有 Android、iOS（S33）。Android 文档讨论点顺序、writing area、上下文及候选；writing area 假定单行，不是任意白板布局（S34）。

因此它是有价值的序列识别参考，**不是现有 Windows PyQt 桌面的官方可部署 SDK**。不建议首版套 Android 模拟器、非官方权重移植或额外手机端；这会增加依赖、许可和维护而改变项目范围。不得用“Google 模型支持中文”证明 Windows 版能使用。

## 5. 受控云端识别【官方事实；隐私与采购另设门禁】

### 5.1 百度手写文字识别

百度官方 handwriting 接口文档明确面向中英文等手写，默认 language_type=CHN_ENG；recognize_granularity=small 可返回单字符位置、候选及置信度，probability=true 可返回行置信度；还有 eng_granularity 和涂改检测选项（S35）。它接收图片／文档，不接收原始笔画时间序列。

这比只返回 top-1 的 OCR 更适合候选校正研究，但文档可用不代表账号有权限／额度，也不证明本项目准确或连笔稳定。涂改检测会以约定符号输出，不应把符号当作老师原本写的字。不要用文档在线调试器发送真实学生／教师内容。

官方价格计算器页面可访问，但本次静态内容没有得到可核验的“当前手写接口人民币／千次单价”（S36）；另一个猜测的文档 URL 不是可靠计费证据，未用于报价。**单价、免费额度、包有效期、失败请求／重试计费和账号权限均待采购确认。**本次未核到该接口完整数据留存、训练使用及删除条款，所以不批准实际课堂数据上传；“HTTPS”“国内厂商”“有置信度”都不是隐私许可。

### 5.2 Azure Document Intelligence Read

官方 prebuilt-read v4.0、2024-11-30 GA 支持扫描图片／文档的印刷及手写、文字行／单词、坐标和 confidence。手写语言表明确含简体中文与英语，不应把印刷文字的数百语言表搬作手写覆盖证明（S37、S38）。异步流程、轮询结果和按页计费需要计入端到端延迟和费用。

Azure Vision 旧 OCR、Read 与 Image Analysis／Document Intelligence 的命名和版本不同；官方 OCR 总览区分图像与文档 Read、提示避免旧 OCR API（S42），不能把某版 Read 中文支持表当成所有 Azure OCR 版本通用承诺。作为新备选应锁定具体 API 与模型，不含糊地写“Azure OCR”。

官方隐私页面说明同资源区域处理、临时加密保存；**输入和结果在分析完成后保存 24 小时，之后自动删除，也可用 Delete Analyze Result 提前删除**（S39）。这不是零留存。区域选择、学校同意、DPA、删除失败、代理日志和跨境路径仍要审核。

还存在 Windows 10 兼容细节：该隐私文档当前写客户端需 TLS 1.3；Windows Schannel 官方说明 TLS 1.3 从 Windows 11／Server 2022 起支持，不建议在更旧系统强开（S39、S41）。现有 Python／OpenSSL HTTPS 路径可能不同于 Schannel，但本次没有端点握手或冻结包测试，**不能宣称 Windows 10 默认系统 TLS 路线已兼容，更不能改注册表降低安全要求**。

官方价格页静态文本能确认按页、Read 按千页分层和 F0 500 页／月，但价格金额为动态占位符“$-”（S40）。没有当前区域／币种的已验证单价；免费层也不是无需账号或永久免费生产承诺。本次没有开户、调用或消耗额度。

### 5.3 腾讯 GeneralHandwritingOCR：存在 API，不代表新客户可采购

腾讯官方 GeneralHandwritingOCR 文档有中英文手写图片接口、行级 TextDetections、置信度、位置和图片大小限制（S44）。**2026-11-14 访问时，它被明确归在“文字识别 仅老客户续费相关接口”**。这不是网络错误，而是实际产品／采购边界：不能推荐新用户据此默认开通。已有授权客户仍需核验续费、期限与支持；若供应商建议新产品，应重新核对新 API 的输入、中文手写、候选、费用与隐私，不凭旧接口文档替代。

### 5.4 受控云的定义【建议，不是本次已实现】

- 默认关闭，无后台扫描、静默上传、自动 cloud fallback 或断网后排队重传。
- 每次先展示准备发送的 **ink-only 选区预览**、服务／区域、收费与留存提示，用户再次同意才提交；只有经过数据许可审核的匿名／合成材料能用于获准评估。**本任务及其评估设计禁止上传真实教师／学生笔迹；去姓名不解除该禁令。**
- 单次裁剪有大小／像素／请求数上限；超限提示缩小选区，不自动把整页拆成收费请求。没有任意图片 URL，尽量不建可公开访问的临时图像链接。
- 凭据由用户自有服务账号或另行设计的短期授权获得，最小权限、可撤销、有月／日硬预算；不放进 exe、日志、公开配置、报告、仓库或临时 URL。不借用其他平台凭据。
- 超时／取消／重复点击必须避免重复计费；先区分请求是否已被服务受理，重试预算有限且需用户知情。失败不写原笔迹、不开 cloud 自动重试。
- 上传及响应内容均只作数据，不执行识别返回的脚本、HTML、路径或命令；生成式模型不得“合理补全”姓名、数字或算式。
- 日志只记录版本、后端枚举、状态、时长、数量等白名单，不记录选区图片、文字、候选、设备 ID、学生姓名／完整路径。既有文本事件主要记录长度，新的识别日志不能扩大隐私面（L12、L14）。
- “云可能更准确”只能作为实验假设。字符候选／置信度让校正更容易，并不证明云在该白板分布上优于本地。

## 6. 选型比较与风险矩阵【事实来源见前述；优先级是建议】

| 路线 | 输入／中文手写证据 | 布局、连笔与校正 | 离线／隐私／费用 | Windows 与打包 | 建议 |
|---|---|---|---|---|---|
| Windows InkRecognizerContainer | strokes；简／繁中文、英语识别器官方列出 | 基础单行；候选、范围、stroke 关联；无公开数值 Confidence；潦草需测 | 安装识别器后走本地；语言安装可能需系统联网；无逐次云 API 费用 | Win10 10240 起的 API 契约；Qt／Python／冻结包、语言包仍未验；不捆绑可再分发系统模型 | 优先做独立能力验证，成功后可升级为可用机型首选 |
| Windows.Media.Ocr | 图像；不能从名字推出手写专用 | 图像行／词结构；中文潦草无本项目证据 | 系统本地 OCR 与 Ink 非同一资源 | 官方需 package identity；现有便携包不是默认可用 | 不作为开箱主路径 |
| PP-OCRv5 server/mobile rec | ink-only 图像；官方明确中英文手写改进 | 单行比较容易限域；复杂布局要检测／排序；行级分数，非天然 N-best；连笔需实测 | 本地，无按次识别费；需阻断隐式下载／遥测 | server 81 MB，mobile 16 MB，仅模型；加 CPU runtime、字典／DLL；Windows 安装文档非冻结包验收 | 规范化单行 server 候选作为 MVP，mobile 补权重许可后 A/B |
| TrOCR IAM checkpoint | 单行图像；手写专项，中文能力无可核验保证 | 解码／切行、候选及分数需适配；非整页布局 | 本地；MIT 证据；原始数据许可另审 | base 单格式约 1.33 GB，另有 DL 栈；CPU 延迟／内存未测 | 英文研究对照，不进首版绿色包 |
| MyScript native | 真正 ink；中文、文字／数学、候选官方支持 | 专业候选与交互，复杂内容按 recognizer 分流；准确率未测 | on-device 但专有按设备许可；激活／资源、GPL 分发另审 | 4.5 官方仅验证 Win11 build26100；C++／.NET 和 SDK／语言资源体积待定 | 有预算且 Win11 限定部署时备选 |
| ML Kit Digital Ink | ink；官方多语言离线 | 序列／writing area／候选；单行约束 | 模型先下载，后设备离线；移植权重不可擅自假定获准 | 官方 Android／iOS，不是 Windows SDK | 设计参考，不进本项目 MVP |
| 百度 handwriting | 图像，中英手写和单字候选 | 单字候选／置信度、涂改；布局与连笔需测 | 上传；费用与完整留存条款待核 | REST 可减本地模型体积；TLS／代理／凭据／网断另验 | 仅许可／隐私／预算门禁通过后的显式研究候选 |
| Azure prebuilt-read v4 | 图像／文档；手写简中／英 | 行词／坐标／confidence，异步；不把字候选能力想当然 | 上传；24 小时留存，可提前删除；按页收费 | REST；Win10 Schannel 与文档 TLS1.3 要求存在核验点 | 学校已有合规云资源时的显式备选 |
| 腾讯旧 GeneralHandwritingOCR | 图像、中英手写 | 行级 confidence／位置；新产品不得套旧证据 | 上传、计费与权限需核；官方仅老客户续费分类 | REST，无本地模型；旧客户授权限制 | 不作为新客户默认方案 |

所有路线都可能把“未／末、己／已／巳、土／士”及“0／O、1／l／I、5／S、8／B、x／×、-／−”误判；这只是设计需覆盖的混淆例，不是已经测得这些错误。中文潦草、跨字连笔、回补笔画、挤写、竖排、箭头穿字、涂改、坐标缩放和多指并发须独立分层。置信度跨引擎不可直接相加／平均，也不能用高分替代确认。未来仅在校准集建立行级 score 与整行正确性的可靠性曲线／ECE 等校准指标；不同语言、难度与候选来源分别报告，阈值不得用盲测集调优。

### 6.1 费用与包体计算【建议】

费用估算须冻结“计费单位”而不是只比单价：

- 云预算 = 有效请求／页数 × 所选区域单价 + 重试／轮询中实际收费部分 + 代理／存储／流量；一行一图与一整页图可能采用不同计费数量，不能未经账单确认等同。
- 商业 native 成本 = 教室设备数 × 设备许可 + 资源／升级／维护／换机及工程费用；测试许可不抵生产许可。
- 本地开放模型没有供应商按次识别费，但有安装包、磁盘／内存、电力和维护成本。包增量 = 权重 + 字典／预后处理 + runtime／DLL + 许可文件；不能用 16 MB 权重宣称“整个功能只增加 16 MB”。
- 实包需分别记录未压缩新增字节、ZIP 新增字节、冷启动工作集／峰值 RSS、后台线程和退出后资源；单行 MVP 不自动加入所有 PaddleOCR extras／训练栈／CUDA／文档 VLM。

## 7. 推荐 MVP 的可验收交互与数据契约【建议，不是实施清单已执行】

### 7.1 最小范围

- 横排、中文短语／单行、中英混写、常见数字／标点；不承诺整页、多栏、竖排、极潦草、题图或手写公式。
- 用户显式选择 stroke ids；只接受笔迹集合，不把既有文字／公式／导入图像自动加入。如果选区混杂，先提示重新选择。
- 两阶段确认：第一次“识别此选区”批准输入／后端；第二次“插入已校正文字”批准写入。第一阶段不改变文档、撤销或当前编辑对象。
- 结果与原笔迹并排；有真实候选则显示来源，有 score 则标明行／字级与未校准状态；没有 confidence 则不显示虚假百分比。编辑框本地可用，取消立即回原状。

### 7.2 规范化 ink-only 图像

仅使用所选几何；计算文档坐标包围盒并增加可控留白，等比例缩放到模型期望高度／宽度，保持点、标点、字间空白，不拉伸宽高比。图像采用干净高对比背景／笔色与统一笔宽选项，排除荧光透明度、纹理和花笔效果造成的污染。原始样式图与规范化图应 A/B，不能默认强滤波有益；不要侵蚀丢掉“点”，也不要膨胀把两个字粘连。

记录从文档坐标到图像坐标的可逆变换，便于把候选／位置映回选区；多行检测／阅读顺序另验。取图全程只读取数据，在获准实施后才做离屏渲染；**本次没有生成截图或调用渲染器**。

### 7.3 请求、并发与原笔迹不丢失

未来请求至少携带 request id、page id、内容 revision、所选 stroke ids 的摘要、输入来源（真实序列／几何重建／位图）、后端／模型版本、预处理版本和语言模式。工作线程只接收不可变数据；Qt 对象不越线程传递，完成后在 GUI 线程校验 revision、页面与所选集合。

等待期间继续书写／撤销／删选区／换页／关窗／切工具时，原请求失效或取消；迟到结果不能“复活”已删笔迹、写到别页、抢 IME 或清空 redo。禁止每次落笔自动整页识别及把两个触点合并成一句。

默认接受结果为**同一行的一次文字插入事务**：原 strokes 完全保留；一次 undo 仅撤掉该次新文字，redo 恢复同一文字，不重新调用识别服务。候选刷新、等待、取消、失败均不新增撤销步。

如果以后另行批准“替换原笔迹”，一个事务必须保存并关联**全部选中 stroke ids／完整线段与文字对象**；一次 undo 恢复全部笔迹并移除该结果，redo 只恢复已确认结果。不能直接套目前仅单个 stroke 的 shape_swap，不能遇错误先删原笔迹再等远端返回。恢复项目前后要核对原笔迹序列化摘要一致。

### 7.4 公式分流

用户先选“文字／公式／不确定”。文字模式可保留普通字符，但分数、上下标、根号、矩阵布局不能降维成普通字符串后自动当正确公式。数学检测只能提示，并允许用户纠正模式；x／×、0／O 等不能擅自解释。

MVP 公式转到现有公式编辑器，保留原笔迹作参照。若后续使用 MyScript Math 或其他数学 OCR，先定义允许的结构树映射、深度／节点上限、未知结构拒绝、符号原样保留与人工确认。LaTeX／MathML 仅作为数据待解析，不运行任意 TeX、命令或远端脚本；无法忠实映射时保留原笔迹，不通过 normalize 静默丢节点。

### 7.5 断网／缺组件降级

| 情形 | 应有行为 |
|---|---|
| 无中文系统手写引擎 | 显示缺组件，用户可自行配置或选已审计的本地 OCR；不自动安装语言包。 |
| 无本地模型或许可过期 | 人工录入／TabTip 可用时使用系统面板；不联网下载或尝试盗用许可。 |
| 超时、崩溃、内存不足、无候选 | 保留选区与原笔迹，明确失败，可取消／重试；没有文档修改。 |
| 云不可达、代理错误、限流／额度不足 | 明确提示，回已就绪的离线后端或人工校正；不放宽 TLS，不背景排队上传。 |
| 模型低置信度或无 confidence | 必须人工校正／确认，可保持为笔迹；不以“失败”为由自动选择更昂贵后端。 |
| 选择变动或结果已过期 | 丢弃结果或提示重新识别，不覆盖新笔迹，不恢复旧页面。 |

## 8. 可复现评估设计【未来实验建议；本次零实验数据】

### 8.1 合法语料与真正匿名化

本次不采集／下载任何笔迹数据。建议未来分三组独立评估，**不要把合成分数当真实课堂准确率**：

1. **合成与许可字体组**：用明确允许生成／再分发的字体或自行构造轨迹，文本为无个人信息的中文短语、英文和数字。记录字体／轨迹作者、许可、生成参数和固定随机种子（例如 20261114）。字体渲染偏印刷体，不能替代潦草／连笔评测；字形坐标不能标成真实笔顺。任何模拟时间／压力都带 synthetic 标记。
2. **有明确授权的真实手写组**：未来经另行同意，可由非教师／非学生的成年志愿者抄写无个人信息题库；仅本地使用、独立审批保存／删除期限。示例 pilot：40 位书写者 × 30 行 = 1,200 行；10 位（300 行）用于预处理／阈值校准，另 30 位（900 行）冻结盲测。不同后端用同一选区。此规模不是统计充分性的保证。
3. **有许可的公开数据组**：先确认版本、下载来源、研究／商业／再分发／云上传许可与 writer split 再用。CASIA-HWDB／OLHWDB 适合研究中文图像／序列任务、IAM 适合英文研究方向，但本次其官网页面访问失败，**没有核到当前条款、没有获授权、没有下载**（S48、S49）。不能由论文可下载、模型为 MIT 或数据库“学术开放”推出训练集可商用／上传云端。

对真实志愿者材料，去掉姓名仍可能留下书写风格和生物特征；称为去标识化／限制访问更准确，不承诺不可重识别。文件名、路径、设备 ID、时间、音视频和原项目上下文也需处理。**任何真实教师／学生笔迹即使声称匿名，本任务仍禁止上传。**云端实验只使用确认允许外传的合成或许可材料，并须另获付费／数据处理授权；不能先测再补同意。

### 8.2 分层与配对消融

- 中文规范／自然／潦草／跨字连笔；常用字与相近字；英文大小写／词间空格；数字串、日期、小数／负号；中英混写与标点。
- 横排单行作为主任务；多行、竖排、斜写、挤写、多栏、箭头／涂改、公式作为范围外／拒绝能力测试，不混入主分数掩盖问题。
- 鼠标、手指、主动笔；单触点与多指并发；普通笔／荧光／花笔；不同 DPI、白板缩放、移动旋转、擦除后断裂、重做后顺序变化。
- 同一输入配对比较：①合法真实原始 ink（若未来采到），②现有线段重建 ink，③仅选中笔迹的原样式位图，④规范化 ink-only 位图，⑤有授权的合成背景混杂图作为污染负对照。**不捕获真实桌面，也不把页面已有印刷字作为正确答案。**
- 同时测试 Windows Ink（含中文／英文引擎选项）、PP-OCRv5 server／mobile、允许的英文手写专项；native 或 cloud 的可用性先过许可／兼容门禁。不得只选后端能认出的样本；不强行把不同输入能力的后端放在同一“原始序列”列。
- 预处理、检测、行分割、候选生成、阈值、量化、字典／语言策略逐项消融；测试集在选型期间封存，防止反复调参泄漏。

### 8.3 标注与指标定义

每条样本记录 sample_id、writer 的随机分组 ID、来源／许可摘要、语言与难度层、真实答案、stroke／图像类别、预处理／模型／API版本、坐标变换及文件内容摘要。两名标注者独立转写，分歧仲裁；无法可靠读出的样本单列 illegible，不能强造答案。原始标注和规范化版本都保留，所有后端采用相同评估规则。

| 指标 | 可复现计算／报告方式 |
|---|---|
| CER（主指标） | Unicode NFC 后按字符计算 Levenshtein 对齐，CER=(S+D+I)/N；S 替换、D 删除、I 插入、N 为真实字符总数。空格／标点是否计入在跑测前冻结；主分数保留中文、大小写、数字、标点。不得简繁互转、大小写折叠或“智能纠错”后才计分。插入很多时 CER 可超过 100%。 |
| WER（辅助） | 英文按预先固定的空白／标点分词规则计算 (S+D+I)/N_words；中文若需要 WER，必须固定分词器／词典／版本，并单独报告，不能跨分词规则比高低；中文首要仍用 CER。 |
| 不拒绝的原始准确性 | 所有应识别文本请求的端到端 CER；超时／无结果若输出为空，其字符按删除计，同时独立记失败率。不能只报告成功请求。空白／画图负样本不用零分母 CER，单报误识别率。 |
| 选择性正确性 | 已接受结果 CER＋coverage、拒绝率、错接受率和 coverage–risk 曲线。拒绝不是“正确 100%”；低覆盖的漂亮 CER 不能掩盖不可用。 |
| 候选质量 | 原始 top-1 CER、候选含正确答案的 top-k 命中／oracle CER（确有候选时）；人工修正后的 CER 单列，不冒充模型准确率。无候选后端不伪造 top-k。 |
| 易混／关键数字 | 中文相近字、O/0、I/l/1、乘号／减号等混淆矩阵；数字串全串 exact match、漏字与顺序错位率；公式单列，不用普通文字 CER 包装结构正确。 |
| 校正成本 | 首个可编辑结果到用户确认的时间、编辑字符数／点击数、保持笔迹／取消比例；结果整体正确仍需用户确认。 |
| 延迟 | 从点击识别／冻结输入到第一个完整可校正结果；分解采样准备、渲染／预处理、排队、加载、推理／网络、后处理和 GUI 展示。分别报 cold／warm 的 P50/P90/P95/P99 和失败／超时率，按设备与难度分层。 |
| 资源／费用 | 峰值 RSS、初始化内存、CPU／线程、磁盘／ZIP 增量；云请求／页数、有限重试次数与账单金额，采用真实账单而非宣传免费额度。 |
| 数据安全 | 识别失败／取消／迟到响应后原笔迹摘要不变，撤销／重做分组正确；未经确认的网络请求和文档修改计数为零。 |

CER 主指标采用汇总字符数的 micro 值，同时给书写者／难度分层值，不能仅平均不等长的每行百分比。比较后端用配对样本；置信区间以书写者为聚类单位 bootstrap（例如固定种子、10,000 次），防止把同一书写者多行当独立观测。性能分位数固定算法，例如排序后 nearest-rank 的 ceil(q×n) 项；小样本 P99 要注明不稳定。

### 8.4 环境与运行协议

至少设 Windows 10 22H2 x64（学校仍使用时注明补丁／支持状态）、Windows 11 23H2／24H2 或实际目标版本；不把 SDK/API“最低版本”当验收矩阵。包含普通用户／无管理员、中文 Handwriting 已安装／缺失、英文引擎、仅输入法、学校代理、完全断网、低内存和无 GPU。低端教室 CPU 与较新 PC 单独报；配置记录真实型号、RAM、OS build、Qt／Python／runtime／model checksum、语言组件和电源模式，不记录设备唯一 ID。

建议 warm：同一冻结测试集逐条运行，顺序使用固定种子随机化，各后端每台机器至少重复 3 轮（若 900 条为 2,700 次）；cold：50 次独立重新启动识别环境并另报加载耗时。重复用于延迟，不增加书写者统计样本量。后台负载／缓存／线程数固定，分别记录不受控因素。若云测试未获授权或受权限／费用阻碍，记录 not run 及原因，不填估算时延；模型加载失败／语言缺包不删样本。

可复现产物应有许可清单、冻结样本 manifest、参考标注、候选原始结果、本地指标计算版本及环境说明；这些都是未来获准实验的产物。**本次没有创建这些文件或测试脚本，全部写限制仍只有本报告。**不要直接导入 main.py 或运行文档示例来“快速测”，以免触发 Qt、默认数据目录、下载、网络或真实用户内容。

### 8.5 暂定上线门槛【明确是建议，不是已达到数字】

以下数字供产品方在 pilot 前讨论、固定；没有任何后端已通过：

- 数据安全硬门槛：失败／取消／未确认／迟到结果导致原笔迹损坏、覆盖、错页写入、非法联网的案例数为 **0**；一次接受的多笔分组一次 undo／redo 正确，不重新计费。
- 限域清晰文字可考虑盲测 micro CER≤5%，中英混写≤8%；同时公布样本规模、置信区间、coverage 和失败率。未达门槛就收窄支持范围或只保留人工校正，不改广告为“准确识别”。
- 数字串可考虑 exact match≥99% 作为研究目标，但仍不允许自动确认关键数字；无法稳定达到时醒目标记，不能靠字级平均分掩盖整串错误。
- 潦草／连笔不设未经证据支持的“通杀率”；采用可读性标注、分层 CER 和拒绝／校正成本决定是否纳入支持范围。
- 在先指定的低端目标机器，warm P95≤1.5 秒、P99≤3 秒、cold P95≤5 秒可作初始交互预算；若超出，提供取消和进度，不阻塞画笔。**预算不是本项目测得速度，也不是厂商保证。**
- 离线包在无网络／无缓存账号／标准用户环境完成“已审计模型或系统引擎存在时可识别，否则安全降级”；体积与内存门槛待目标硬件基线确定，不能拍脑袋承诺最终包大小。

## 9. 未解决项、访问失败与明确不作的承诺

### 9.1 需要下一次另行批准工作的决策

1. 目标 Windows 10／11 机型、系统语言组件配置是否统一？这决定 Windows Ink 能否升为默认。
2. 选区以单行限域能否满足产品需求？要整页、公式、多人连笔时，应独立定义范围与指标。
3. 是否接受附加约 81 MB 的 server 识别权重及 runtime，或要求先补 mobile 许可、再进行质量／资源取舍？
4. 新笔迹是否需要长期保存真实时间／压力？这是持久格式、容量与隐私决策，不只是更换识别后端。
5. 是否允许未来任何云研究？若允许，只用已许可可外传材料并独立授权费用；真实教师／学生笔迹上传仍不在本任务允许范围。
6. MyScript 的 Windows 10 支持／旧版策略、生产设备许可、离线激活和 GPL 分发；不得先嵌入再补法务。

这些是调研后的建议问题，不是本次阻塞调研完成，也没有因此创建工单。

### 9.2 实际访问状态

| 官方入口／动作 | 本次真实结果与处理 |
|---|---|
| Microsoft 旧 ink-recognition 路径 | HTTP 404；改用官方 convert-ink-to-text，其重定向到 UWP 正文可读（S04）。 |
| 旧桌面 WinRT 指南路径 | desktop-to-uwp-enhance／supported-api 为 200 并重定向到新的桌面指南（S10、S11）；一个 consume-apis-desktop 猜测路径为 404，未据此认定 WinRT 不可用。 |
| MyScript 旧 interactive-ink/4.0/overview/platforms | HTTP 404；从官方首页找到 SDK 4.5 平台／语言／定价正文（S27–S32），没有沿用旧版本承诺。 |
| Paddle 高性能部署猜测路径（en.md／md） | HTTP 404；不伪称部署已验证，采用实际可读的模块文档和 Windows pip 文档（S15、S19）。 |
| PP-OCRv5_mobile_rec 官方 Hugging Face 模型卡 | 两次 fetch failed，未拿到独立权重条款；server 卡 200 且声明 Apache-2.0（S18、S50）。没有借代码许可替 mobile 权重背书。 |
| CASIA 官网 Download 页面 | HTTPS fetch failed；HTTP 尝试超时。没有读到当前授权文本、没有登录／下载数据（S48）。 |
| IAM handwriting／online 官网 | fetch failed；模型卡／上游 README 可读，但不能代替数据库许可（S24、S49）。 |
| 百度手写 API 文档 | HTTP 200，能读参数／候选正文；没有发出识别请求。价格计算器 200 但静态页面未提供可确认手写单价（S35、S36）。 |
| Azure 隐私旧路径 | 两个猜测路径 404；官方 legal 路径 200 重定向到 Foundry 隐私正文，取得留存／删除信息（S39）。 |
| Azure 价格页 | HTTP 200，Read 金额是 $- 占位符；未登录补价、未产生调用（S40）。 |
| 腾讯接口文档 | HTTP 200，但栏目为仅老客户续费；API 存在不等于新客户权限（S44）。 |
| Google Android 文档 | 初次重定向到其他语言，显式 hl=en 后 200；只读说明，不安装 SDK／下载语言模型（S34）。 |
| Context7／MCP 文档资源 | 当前资源与模板列表为空，没有可调用的 Context7 文档工具；使用公开官方 HTTP 文档，没有声称执行了不存在的工具。 |

Microsoft Learn 多页 HTML 带通用“Access requires authorization”提示，但上述列作 200 可读的页面确实包含 API／正文内容；没有登录或绕过权限。**可读文档不证明云资源账号有调用权限。**所有失败都只记录观察结果，不推断真实服务整体停机、模型不存在或许可证无效。

### 9.3 当前能承诺与不能承诺

可以承诺的是：本报告识别了代码数据边界，找到了真实的官方候选、许可与兼容风险，并给出可复现评估与不丢笔迹的 MVP 契约。

不能承诺的是：任何模型已经达到课堂准确率／速度，中文潦草字可靠全覆盖，Windows 10／11 全设备兼容，系统语言包开箱即有，云账号已开通，模型已离线部署，最终包增量已测，专业 SDK 可直接 GPL 分发或公式 OCR 可无损接入。**这些结论必须来自之后获准的实验、兼容／许可证审核和实际账单，而不是本文。**

## 10. 证据索引

### 10.1 本地文件与行号

路径为绝对工作区路径；正文 L 编号对应以下范围。带另见项的行号也属于当前工作区。

| 编号 | 文件／行号 | 用途 |
|---|---|---|
| L01 | [D:/MyScreenDraw/docs/research/myscreendraw-improvement-research-2026-11-02.md:27-76、78-110、471-479、644-652](D:/MyScreenDraw/docs/research/myscreendraw-improvement-research-2026-11-02.md#L27) | 旧研究的方法／本地定位／压力校准／暂缓云与重写 |
| L02 | [D:/MyScreenDraw/docs/agents/domain.md:3-21](D:/MyScreenDraw/docs/agents/domain.md#L3) | single-context、术语／ADR 读取、缺失可继续、显式决策冲突 |
| L03 | [D:/MyScreenDraw/main.py:5860-5888、5931-5968](D:/MyScreenDraw/main.py#L5860) | 新笔 UUID、运行期点列、笔画完成与瞬态 |
| L04 | [D:/MyScreenDraw/main.py:8847-8855、9277-9307](D:/MyScreenDraw/main.py#L8847) | 鼠标／多指输入点追加后插值 |
| L05 | [D:/MyScreenDraw/main.py:6981-7027](D:/MyScreenDraw/main.py#L6981) | 压力／速度与线宽、逐事件插值、线段字段 |
| L06 | [D:/MyScreenDraw/main.py:6922-6957](D:/MyScreenDraw/main.py#L6922) | perf_counter 速度锚点，不是持久逐点时间 |
| L07 | [D:/MyScreenDraw/main.py:3896-3904、8628、8789](D:/MyScreenDraw/main.py#L3896) | event_pressure 和鼠标路径压力读取 |
| L08 | [D:/MyScreenDraw/main.py:891-936、972-1018](D:/MyScreenDraw/main.py#L891) | 持久线段／文字／公式字段与读回 |
| L09 | [D:/MyScreenDraw/persistence.py:219-266](D:/MyScreenDraw/persistence.py#L219) | 页面对象数组校验，同 stroke 多段合法 |
| L10 | [D:/MyScreenDraw/main.py:4235-4249、4284-4334、5931-5959、6038-6055](D:/MyScreenDraw/main.py#L4235) | 快照／合并、按笔增量、两步形状识别、重做追加 |
| L11 | [D:/MyScreenDraw/main.py:5621-5689、9048-9075、9128-9164、9261-9293](D:/MyScreenDraw/main.py#L5621) | per-pointer 隔离、Touch／合成鼠标、多指压力 |
| L12 | [D:/MyScreenDraw/main.py:4807-4858、4914-4942、5265-5284](D:/MyScreenDraw/main.py#L4807) | 文字创建字段、编辑和 pending_undo 前提 |
| L13 | [D:/MyScreenDraw/formula.py:3-25、166-204、349-382](D:/MyScreenDraw/formula.py#L3) | 公式树而非 LaTeX、节点正规化与布局；另见 D:/MyScreenDraw/main.py:9398-9423、9589-9606 的 QTextEdit／IME |
| L14 | [D:/MyScreenDraw/docs/architecture.md:120-127](D:/MyScreenDraw/docs/architecture.md#L120) | 增量维护、格式迁移、输入／DPI 适配、诊断与发布边界 |
| L15 | [D:/MyScreenDraw/main.py:8870-8895、4288-4312](D:/MyScreenDraw/main.py#L8870) | 圆擦除删除线段、撤销／重做改变数组追加顺序 |
| L16 | [D:/MyScreenDraw/touch_keyboard.py:3-16](D:/MyScreenDraw/touch_keyboard.py#L3) | TabTip／osk 后备与系统手写面板定位 |
| L17 | [D:/MyScreenDraw/requirements.lock:11-29](D:/MyScreenDraw/requirements.lock#L11) | Python／PyQt／Qt／pywin32 锁定；另见 D:/MyScreenDraw/MyScreenDraw.spec:31-70 的分析与 onedir 收集 |
| L18 | [D:/MyScreenDraw/main.py:7331-7356、7844-7898、16105、16149-16175](D:/MyScreenDraw/main.py#L7331) | 页面全对象渲染与屏幕 grabWindow 路径，研究未调用 |
| L20 | [D:/MyScreenDraw/AGENTS.md:1-13](D:/MyScreenDraw/AGENTS.md#L1) | 工单读取条件与领域文档前置要求；未引用凭据行。 |
| L19 | [D:/MyScreenDraw/THIRD_PARTY_LICENSES.txt:10-34](D:/MyScreenDraw/THIRD_PARTY_LICENSES.txt#L10) | 本项目 GPL-3.0-or-later 和 PyQt GPL／商业许可说明 |

### 10.2 官方 API／模型／许可证 URL

访问日期统一为 2026-11-14；除明确标为失败的入口外，已通过官方 HTML／raw 文本或重定向后的正文读取。GitHub 链接对应读取的官方 raw 内容；没有下载二进制模型。API 文档 view 参数是参考视图，不是本项目已使用该 Windows SDK 的证据。

- **S01** — [Qt 6.11 QTabletEvent；读取页面为 6.11.3](https://doc.qt.io/qt-6.11/qtabletevent.html)
- **S02** — [Qt 6.11 QEventPoint；压力／时间戳／坐标](https://doc.qt.io/qt-6.11/qeventpoint.html)
- **S03** — [InkRecognizerContainer 类、版本及可用性](https://learn.microsoft.com/en-us/uwp/api/windows.ui.input.inking.inkrecognizercontainer?view=winrt-26100)
- **S04** — [Windows Ink 转文字指南；单行与 Ink Analysis](https://learn.microsoft.com/en-us/windows/uwp/ui-input/convert-ink-to-text)
- **S05** — [InkRecognizer.Name 语言列表](https://learn.microsoft.com/en-us/uwp/api/windows.ui.input.inking.inkrecognizer.name?view=winrt-26100)
- **S06** — [Windows Language／Region FOD、Basic／Handwriting／OCR 依赖](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/features-on-demand-language-fod?view=windows-11)
- **S07** — [InkPoint、DIP／Pressure／Timestamp 与版本](https://learn.microsoft.com/en-us/uwp/api/windows.ui.input.inking.inkpoint?view=winrt-26100)
- **S08** — [CreateStrokeFromInkPoints 重载](https://learn.microsoft.com/en-us/uwp/api/windows.ui.input.inking.inkstrokebuilder.createstrokefrominkpoints?view=winrt-26100)
- **S09** — [InkRecognitionResult；范围／笔画／候选](https://learn.microsoft.com/en-us/uwp/api/windows.ui.input.inking.inkrecognitionresult?view=winrt-26100)
- **S10** — [桌面调用 WinRT 的官方配置指南](https://learn.microsoft.com/en-us/windows/apps/desktop/modernize/winrt-apis-desktop-apps)
- **S11** — [桌面不支持／需身份的 WinRT API 清单（含 OcrEngine）](https://learn.microsoft.com/en-us/windows/apps/desktop/modernize/winrt-api-desktop-app-support)
- **S12** — [InkAnalyzer API](https://learn.microsoft.com/en-us/uwp/api/windows.ui.input.inking.analysis.inkanalyzer?view=winrt-26100)
- **S13** — [Win32 IInkRecognizerContext 官方 COM 参考](https://learn.microsoft.com/en-us/windows/win32/api/msinkaut/nn-msinkaut-iinkrecognizercontext)
- **S14** — [PaddleOCR 官方 PP-OCRv5 介绍；手写／中文能力声明非实测](https://github.com/PaddlePaddle/PaddleOCR/blob/dab3fe35379033fdcb2d0e9572fac0b36c9a9ebf/docs/version3.x/algorithm/PP-OCRv5/PP-OCRv5.en.md)
- **S15** — [官方文字识别模块；模型 MB、rec_score、推理引擎及自动下载](https://github.com/PaddlePaddle/PaddleOCR/blob/dab3fe35379033fdcb2d0e9572fac0b36c9a9ebf/docs/version3.x/module_usage/text_recognition.en.md)
- **S16** — [官方文字检测模块；模型 MB 与上游环境](https://github.com/PaddlePaddle/PaddleOCR/blob/dab3fe35379033fdcb2d0e9572fac0b36c9a9ebf/docs/version3.x/module_usage/text_detection.en.md)
- **S17** — [PaddleOCR 官方代码 Apache-2.0 LICENSE](https://github.com/PaddlePaddle/PaddleOCR/blob/dab3fe35379033fdcb2d0e9572fac0b36c9a9ebf/LICENSE)
- **S18** — [PaddlePaddle 官方 server_rec 权重模型卡，Apache-2.0](https://huggingface.co/PaddlePaddle/PP-OCRv5_server_rec/blob/main/README.md)
- **S19** — [PaddlePaddle 官方 Windows pip／CPU 安装说明](https://www.paddlepaddle.org.cn/documentation/docs/en/install/pip/windows-pip_en.html)
- **S20** — [ONNX Runtime MIT LICENSE](https://github.com/microsoft/onnxruntime/blob/main/LICENSE)
- **S21** — [ONNX Runtime 官方隐私／遥测禁用说明；注意具体版本](https://github.com/microsoft/onnxruntime/blob/main/docs/Privacy.md)
- **S22** — [Microsoft unilm/trocr 官方 README](https://github.com/microsoft/unilm/blob/31c5b904ca1bf2afb4c234a6675c683a4e5fc7cd/trocr/README.md)
- **S23** — [Microsoft unilm 官方 MIT LICENSE](https://github.com/microsoft/unilm/blob/31c5b904ca1bf2afb4c234a6675c683a4e5fc7cd/LICENSE)
- **S24** — [Microsoft 名空间 TrOCR 模型卡；卡由 Hugging Face 团队撰写](https://huggingface.co/microsoft/trocr-base-handwritten/blob/main/README.md)
- **S25** — [TrOCR 文件元数据 API，只有尺寸／版本，未取权重](https://huggingface.co/api/models/microsoft/trocr-base-handwritten?blobs=true)
- **S26** — [Tesseract 官方 FAQ：手写非其擅长目标](https://tesseract-ocr.github.io/tessdoc/FAQ.html#can-i-use-tesseract-for-handwriting-recognition)
- **S27** — [MyScript SDK 4.5 支持／验证平台](https://developer.myscript.com/docs/sdk/4.5/integration/platforms/)
- **S28** — [MyScript 文字语言与功能](https://developer.myscript.com/docs/sdk/4.5/recognition-capabilities/text-languages/)
- **S29** — [MyScript 候选机制；Java 示例并非 Windows API 适配](https://developer.myscript.com/docs/sdk/4.5/java/text-recognition-candidates/)
- **S30** — [MyScript JIIX 格式；ink 点序及属性](https://developer.myscript.com/docs/sdk/4.5/reference/jiix/)
- **S31** — [MyScript 官方定价／开发免费额度与生产合同](https://developer.myscript.com/pricing/)
- **S32** — [MyScript Text／Math／Raw Content 识别器](https://developer.myscript.com/docs/sdk/4.5/recognition-capabilities/recognizers/)
- **S33** — [Google ML Kit Digital Ink：Ink、离线、Android／iOS](https://developers.google.com/ml-kit/vision/digital-ink-recognition)
- **S34** — [Google Digital Ink Android：点序、writing area、候选](https://developers.google.com/ml-kit/vision/digital-ink-recognition/android?hl=en)
- **S35** — [百度官方 handwriting API；单字候选／置信度／中英混写参数](https://ai.baidu.com/ai-doc/OCR/hk3h7y2qq)
- **S36** — [百度官方价格计算器（静态响应未核到手写单价）](https://cloud.baidu.com/calculator.html#/ocr/price)
- **S37** — [Azure prebuilt-read v4.0、2024-11-30 GA](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/prebuilt/read?view=doc-intel-4.0.0)
- **S38** — [Azure Document Intelligence OCR 分开的印刷／手写语言表](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/language-support/ocr?view=doc-intel-4.0.0)
- **S39** — [Azure Document Intelligence 官方数据／隐私／留存与删除](https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/document-intelligence/data-privacy-security)
- **S40** — [Azure Document Intelligence 官方价格（金额动态占位）](https://azure.microsoft.com/en-us/pricing/details/document-intelligence/)
- **S41** — [Microsoft Schannel TLS 协议支持与 TLS1.3 最低系统](https://learn.microsoft.com/en-us/windows/win32/secauthn/protocols-in-tls-ssl--schannel-ssp-)
- **S42** — [Azure OCR／Read 版本选择与旧 API 提示](https://learn.microsoft.com/en-us/azure/ai-services/computer-vision/overview-ocr)
- **S43** — [Azure Vision Read 分开的手写／印刷语言列表，不能跨 API 套用](https://learn.microsoft.com/en-us/azure/ai-services/computer-vision/language-support)
- **S44** — [腾讯 GeneralHandwritingOCR；仅老客户续费分类](https://cloud.tencent.com/document/api/866/36212)
- **S45** — [PaddleOCR-VL 官方文档；文档解析 VLM，不是小型序列模型](https://github.com/PaddlePaddle/PaddleOCR/blob/main/docs/version3.x/algorithm/PaddleOCR-VL/PaddleOCR-VL.en.md)
- **S46** — [HunyuanOCR 官方 README；读取当前为 1.5](https://github.com/Tencent-Hunyuan/HunyuanOCR/blob/main/README.md)
- **S47** — [HunyuanOCR 官方 Community License，非 Apache-2.0](https://github.com/Tencent-Hunyuan/HunyuanOCR/blob/main/LICENSE)
- **S48** — [CASIA 官方数据入口；本次访问失败，条款未核实](https://www.nlpr.ia.ac.cn/databases/handwriting/Download.html)
- **S49** — [IAM 官方数据入口；本次访问失败，条款未核实](https://fki.tic.heia-fr.ch/databases/iam-handwriting-database)
- **S50** — [Paddle mobile_rec 官方权重模型卡入口；本次访问失败](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_rec/raw/main/README.md)

### 10.3 可追溯但非本项目实测的元数据

- PaddleOCR 文档提交：dab3fe35379033fdcb2d0e9572fac0b36c9a9ebf；API 元数据提交时间 2026-09-16。识别／检测模块与 LICENSE 的固定提交 raw 已重新取读。
- Microsoft unilm 文档提交：31c5b904ca1bf2afb4c234a6675c683a4e5fc7cd；API 元数据提交时间 2026-09-21。
- TrOCR HF 仓库版本：eaacaf452b06415df8f10bb6fad3a4c11e609406。文件尺寸来自元数据，并非已下载的权重 hash 验收。
- 固定模型文件、字典、许可证、runtime 和预处理版本的完整评估收据尚未产生；不能把文档提交当模型已验收收据。

## 11. 写入范围与研究自检

- 本任务没有执行生产／测试／配置写入、工单操作、commit、模型安装、权重下载、应用／实屏运行或识别 API 调用。
- 在本任务第一次落盘之前，观察到既有工作区内容及 HEAD 已发生并行变化：初读 HEAD 为 8332921790d44ee642cf60040300198ca818a8b4，写入前 HEAD 为 38700379eeae331b47e1ef31f4ef15f2e62f994b。本任务没有执行产生该提交的命令，不把这些变化归于本研究。
- 已逐文件复核本次缓存读取的 main.py、persistence.py、formula.py、touch_keyboard.py、requirements.lock 和 docs/architecture.md，与写入前当前内容一致；正文核心代码行号没有因这些并行变化漂移。
- 报告的源码引用、事实／建议分层、官方来源与失败边界、输入隐私、CER/WER／延迟／候选、公式分流、撤销与断网降级已作静态覆盖检查。报告未含访问凭据、私钥内容或私钥位置。
- 整个工作区本来且期间都有其他修改，不能用总 git diff 声称“整个工作区仅此报告有差异”。本任务自身只写用户指定研究报告；写入后再比较紧邻写入前的内容指纹并读取报告校验。

**写入后验证结果：**报告回读与预期文本一致；紧邻写入前后 HEAD 与已跟踪 binary diff 指纹一致，既有未跟踪文件内容指纹未变化，仅新增本报告。证据编号无悬空引用，敏感信息模式检查未发现凭据或私钥。本结果只描述本任务写入窗口，不否认调研期间已经发生的其他并行改动。

**本任务唯一写入路径：** D:/MyScreenDraw/docs/research/handwriting-to-text-research-2026-11-14.md
