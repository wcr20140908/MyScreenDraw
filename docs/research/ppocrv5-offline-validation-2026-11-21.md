# PP-OCRv5 离线接入与验证（2026-11-21）

本次仅运行无界面测试，不操作桌面，不使用子代理。主程序新增“PP-OCRv5 手写识别”和“手写识别模型设置”入口；模型和可选依赖需单独准备，没有自动安装或后台下载。

## 已实现

- 仅渲染选中的笔迹，统一为白底黑墨；不读取桌面截图、背景模板、导入图片或印刷文字对象。
- 本地 CPU 推理后打开人工校正，确认后插入纯文本，保留原笔迹；文字插入可独立撤销/重做。
- 页面、文档、内容、选择变化或课间保护重新生效时，拒绝旧结果插入。
- 取消是协作式的；退出等待原生推理完成，避免销毁运行中的 QThread。
- 官方版本指定为 PP-OCRv5；RapidOCR 3.10.0 的默认模型版本不能代替显式 v5 配置。

## 准备方法（源码环境）

在独立 Python 3.11 环境中安装主程序依赖和 `requirements-ocr.lock`，再显式准备一个新的本地目录：

```powershell
python -m pip install -r requirements.lock -r requirements-ocr.lock
python scripts/setup_handwriting_ocr.py --target D:\MyScreenDraw-models\ppocrv5
python scripts/setup_handwriting_ocr.py --target D:\MyScreenDraw-models\ppocrv5 --verify
```

目标的父目录必须已经存在，目标本身不得存在；脚本不覆盖已有模型目录。随后在程序“工具 → 手写识别模型设置”选择该目录。必须用安装了这些依赖的同一 Python 环境启动源码程序；给已冻结 EXE 的外部 Python 安装依赖不能改变 EXE 内的运行时。

脚本固定模型 URL/大小/SHA256，下载并校验后才读取 ONNX 元数据；字典由已验证识别模型提取并核对固定摘要。拒绝网络目录、路径穿越、设备名、重解析点和校验不一致，manifest 最后发布，失败清理本次新建目录。软件不会调用该脚本或 pip。

## 固定来源与摘要

模型来源：RapidAI/RapidOCR 的 ModelScope `v3.10.0/onnx/PP-OCRv5/`；下载脚本中保存固定资源地址。模型许可资料另查阅 PaddlePaddle 官方 PP-OCRv5 mobile det/rec 模型卡，均标注 Apache-2.0；准备脚本同时附带 PaddleOCR v3.0.0 和 RapidOCR v3.10.0 许可证。

| 资源 | 字节数 | SHA256 |
| --- | ---: | --- |
| mobile det | 4819576 | `4d97c44a20d30a81aad087d6a396b08f786c4635742afc391f6621f5c6ae78ae` |
| mobile rec | 16631306 | `5825fc7ebf84ae7a412be049820b4d86d77620f204a041697b0494669b1742c5` |
| 字典，18383个字符 | 74012 | `d1979e9f794c464c0d2e0b70a7fe14dd978e9dc644c0e71f14158cdf8342af1b` |

没有将模型、私有测试环境或临时下载重定向地址加入仓库。

## 真实推理结果

在隔离环境中使用 RapidOCR 3.10.0、ONNX Runtime 1.32.0、CPUExecutionProvider，运行已验证 v5 模型。输入全部由测试脚本生成，不含实际课堂数据；执行推理时禁止 socket/requests/urllib 网络调用。

| 输入 | 实际输出 | 平均置信度 | 耗时 |
| --- | --- | ---: | ---: |
| 合成中文字体图 | 人工智能 123 | 0.94465 | 1.721秒，含首次建引擎 |
| 手工绘制的数字笔划图 | 123 | 0.99591 | 0.186秒，复用引擎 |

首次中文图生成时无界面 Qt 没有加载字体，实际输入是方框，模型返回 no_text；显式加载本机字体后重新生成并识别成功。没有把方框测试当作中文识别通过，也没有修改识别结果。

环境 `pip check` 通过。这里的置信度是模型输出，不是手写准确率；两个合成样本不能证明任意中文手写或真实课堂笔迹准确率。实际手写语料评估与完整发行验收仍待完成；后续可选运行时冻结验证见下节，模型仍由用户独立准备。

## 自动化验证

模型准备29项测试通过，覆盖固定v5来源、大小与SHA256、损坏/路径/覆盖拒绝、失败回收。主程序流程测试覆盖选中墨迹渲染、人工校正、原墨迹保留、文字撤销/重做、页面/内容/选择/文档失效和密码边界复核。

包含其他界面/画布/ClassIsland功能在内的本轮组合回归为505项通过；不包含原生桌面操作或冻结包发布验收。

后续补充了可选冻结规则：构建环境安装RapidOCR时才收集本地YAML配置、必要隐藏导入和RapidOCR/ONNX Runtime/NumPy发行元数据，未安装时不引入可选依赖。规则与教学资源/Qt来源组合81项通过。该结果是spec层检查，不能代替真实冻结EXE的离线推理或许可分发验收；模型仍独立准备。

## 后续：实际主程序 EXE 与许可证收集

2026-11-21在独立环境安装 `requirements.lock`、`requirements-build.lock`、`requirements-ocr.lock`，`pip check`通过。主程序Qt版本与锁文件保持一致：PyQt6/Qt 6.11.0。使用同一 `MyScreenDraw.spec` 构建真实主程序，产物仅在 `.git/codex-validation/`，没有调用会清理既有build/dist的发布脚本，也没有签名、修改版本或发布。

新增检测入口 `--smoke-ocr`，在普通运行时路径、单实例预检、日志和输入钩子之前退出到独立探针。探针强制offscreen，只使用代码绘制的数字笔迹，无字体依赖、不读桌面、用户笔迹或设置。Python审计钩子拒绝socket连接/DNS/发送与urllib请求，尝试联网即使被后端吞掉也使检测失败。结果文件独占创建，不覆盖旧文件。

最终 `scripts/ci_ocr_smoke.py` 在无外部Python环境变量、PATH仅System32及独立工作目录运行实际EXE：

| 场景 | 进程退出码 | 结果 | 置信度 | 含引擎创建耗时 | 网络尝试 |
| --- | ---: | --- | ---: | ---: | ---: |
| 已验证PP-OCRv5包，合成数字笔迹 | 0 | `ok` / `123` | 0.99591 | 2.103秒 | 0 |
| 模型目录不存在 | 1 | `invalid_bundle` / 无文本 | 无 | 0.039秒 | 0 |

两次均确认 `frozen=true`、`qt_platform=offscreen`、RapidOCR3.10.0、ONNX Runtime1.32.0。另运行真实主程序 `--smoke-ui`，离屏构造启动通过。最初仅含三项元数据的旧规则已经能通过该合成推理；本轮没有把“可能缺动态导入”伪写为实际复现失败。新规则显式列出动态入口并补齐全部锁定依赖的元数据/声明。

`ocr_packaging.py`从20个锁定可选发行包收集49份原始许可与第三方声明（共1318774字节），随包清单逐文件记录版本/字节数/SHA256。包含ONNX Runtime/OpenCV第三方声明、NumPy子组件、Shapely/GEOS等原始文件；FlatBuffers wheel没有独立文件时保留ONNX Runtime里明确标识 `google/flatbuffers` 的完整声明，并记录来源。版本不符、依赖或许可缺失直接阻止构建；冻结目录中49份文件均与源摘要一致。这是文件完整性验证，不是完整发行合规审计。

复现需使用新输出目录，先按前文准备本地模型：

```powershell
python -m pip install -r requirements.lock -r requirements-build.lock -r requirements-ocr.lock
python -m PyInstaller --distpath artifacts/ocr-check/portable --workpath artifacts/ocr-check/build MyScreenDraw.spec
python scripts/ci_ocr_smoke.py --executable artifacts/ocr-check/portable/MyScreenDraw/MyScreenDraw.exe --bundle D:\MyScreenDraw-models\ppocrv5 --output artifacts/ocr-check/verification
```

模型未内置，也没有随包带上RapidOCR默认分类模型。用户仍需在模型设置里选择独立准备的目录；给旧EXE外部Python安装包不会改变旧EXE运行时。验证器不执行正式签名、发布、任意桌面操作或自动模型下载。

## 模型设置弹窗遮挡修复

模型设置曾只登记工具所有权，没有加入画布原生归属/心跳队列；识别进度和校正窗口同样遗漏。现由适配器在显示前登记到现有浮窗层级，结束时注销。目录选择改为同样受管理的Qt选择器，排在模型设置之上，关闭父设置同步关闭。

白板/普通批注的原生归属与连续心跳顺序使用接口替身验证，相关OCR/生命周期/布局扩大回归198项及12子测试通过；构建规则与检测入口109项通过。未做实屏验收，未用这些合成结果宣称真实中文手写准确率。

## 后续修复：未框选笔迹提示阻塞操作

上节未覆盖选区校验失败时的静态 `QMessageBox.information`。用户反馈该提示弹出后软件无法操作，新增离屏测试在白板和普通批注两种模式均复现：提示处于应用模态，且没有加入画布浮窗层级。

宿主现持有单个非模态提示，通过 `show()` 显示并在首次显示前加入现有层级，允许继续点击框选工具；重复调用复用，确定/Esc/关闭注销并延迟删除。选区无效同时取消旧识别和清理上下文，重试有效选区自动收起提示，再进入进度和人工校正；取消及退出清理同一提示。

最终相关组合 **157项、28子测试通过（18.71秒）**，包含宿主25项。新增13项覆盖非模态与画布顺序、内部控件点击、关闭与重复打开、有效重试、旧请求失效、非法范围、销毁及后台/教学暂停。修复前2项失败和最终结果分别保存在 `.git/codex-validation/ocr-selection-notice-before-20261121.xml`、`ocr-selection-notice-final-20261121.xml`。测试只使用隔离Qt offscreen、合成笔迹和接口替身，未执行真实桌面输入。

本节只验证源码修复。前文已验证EXE没有重建，`ocr-frozen-source-20261121.json`仍对应此前源码，不能用来宣称本次提示修复已打入冻结产物。真实手写语料与完整发布验收仍待完成。

## 用户实际启动环境补齐

后续截图仍报告运行依赖缺失。核对确认运行中的 `main.py` 由 `py.exe` 调用默认Python3.11，而此前OCR依赖装在独立验证环境；模型配置已指向正确且含manifest的目录。仅有另一解释器能推理，并不代表当前程序能推理。

保存默认环境55个已装发行包版本并作为安装约束，按OCR锁文件版本补装12个缺失包，原有版本变化为0，安装前后 `pip check`均通过。既有PyYAML、requests及传递依赖被保留，本次验证属于用户源码运行环境，不替代前文按完整锁文件进行的冻结构建验证。

默认解释器运行 `python main.py --smoke-ocr`，使用既有模型目录得到 `ok` / `123`，置信度0.99591、1.313秒、网络尝试0；相关56项offscreen回归通过（4.38秒）。安装前后清单、安装报告及验证结果仅保留在 `.git/codex-validation/ocr-system-python-*-20261121.*`。没有重启或强制结束用户程序、变更其模型配置、操作桌面或重新打包。用户保存内容并完全退出旧程序后，按原方式启动即可使用已补齐的依赖。
