# 图片导入后界面无响应修复

2026-12-11，当前本地 `6.5.0-beta.1`。用户报告导入图片后整个软件无法操作。本轮定位并修复了一条可造成此现象的路径：**导入结果的模态提示没有纳入画布上方的窗口管理链，提示被全屏画布遮挡时，软件仍等待其确认，从用户视角表现为全部卡死。**

## 证据与修复范围

原 `main.notify_user` 使用 `QMessageBox.information/warning/critical` 静态调用。导入过程停止主面板心跳，图片插入后等待消息框关闭；该消息框没有 `WindowStaysOnTopHint`，也不在 `lifecycle.teaching_windows()` / `floating_stack()` 中。已有对话框外观初始化只改变无边框和位置，并不把窗口注册到管理链。

在 Qt offscreen 中使用真实画布、真实图片解码和真实模态消息框复现：图片已成功插入、Qt 定时器仍触发，但消息框缺少置顶和受管理的层级。首次两项测试因窗口未登记失败；扩大后 11 项检查全部失败。本轮没有用户原始图片，也没有进行 Windows 实屏操作，因此不把这项层级缺陷当作已经排除了所有文件特定解码或显卡问题。

修复集中在共用 `notify_user`：

- 显式构造消息框，在进入 `exec()` 前设置置顶并注册到既有生命周期/浮窗管理链，沿用现有窗口层级规则。
- 保留信息、警告、错误三个等级，明确设置“确定”及 Escape 退出。
- 正常关闭和异常退出均隐藏、撤销注册并释放消息框，不留下模态等待或窗口登记。
- 消息正文按纯文本显示，文件名中的尖括号不被解释为 HTML。

图片解码、尺寸与像素上限、原图保护、保存格式和撤销机制未改动。该共用路径同时覆盖导入成功、损坏文件、文件不存在等提示；其他使用 `notify_user` 的保存/导出提示也得到相同层级保护。没有改写应用其他静态对话框或重做解码架构。

## 新增回归

`tests/test_image_import_responsiveness.py` 已加入 `scripts/ci_quick_tests.py`：

- 普通 PNG、4200×3000 JPEG、损坏文件与不存在文件，分别在白板和桌面批注状态导入。
- 消息框显示期间检查实际注册状态、置顶标志和多次重排的顺序；原生层级调用被测试替换，不操作真实桌面。
- 使用 Qt 合成鼠标点击“确定”或合成 Escape 关闭，确认模态状态解除、主面板心跳恢复；成功导入后验证撤销/重做及图片尺寸边界。
- 信息、警告、错误三种消息均在 `exec` 前登记，模拟消息框异常时清理仍完成。

已用独立 Python 进程将 `main.notify_user` 临时替换为保存的修复前函数，最终 11 项新增测试再次 **11 项失败、0 错误**；没有将旧代码写回工作树。该校准用于确认测试会阻止缺陷重新出现，不计入正常通过数。

## 验证环境与证据

保持 `QT_QPA_PLATFORM=offscreen`、`PYNPUT_BACKEND=dummy`、`MYSCREENDRAW_NO_KEYBOARD=1`，另设 `PYTHONUTF8=1` 与 `PYTHONDONTWRITEBYTECODE=1`。在 Windows 10 build 19045 上使用项目本地 Python 3.11.9 / pytest 9.1.1 / PyQt 6.11.0 / Qt 6.11.0；配置与文档数据使用隔离临时目录。未启动真实系统键盘、PPT、ClassIsland 或桌面输入脚本。

先运行 11 项图片导入专项，全部通过。最终 18 文件离屏回归包含上述专项的最终版本，另覆盖图片保存和重开、原图保护、PDF 分页导入、文档安全、导出、弹窗层级与生命周期、双人白板、粉笔和主题切换。结果为 **318 项测试、16 项子测试通过，0 失败、0 错误、0 跳过**；pytest 耗时 334.93 秒，退出码 0。两轮范围重叠，不相加。执行会话中断后测试子进程正常跑完，已核对完整日志、XML 与退出码，而不是用中间进度推断结果。

被测工作树基于 `main` / HEAD `2a0c411525f24ae6584a3cc82ff7ee61625f661c`，包含已有未提交改动。共记录 477 个源码、测试、依赖与 CI 输入的 SHA-256；测试结束和接续收尾复核时均无变化。关键文件 SHA-256：

- [`main.py`](../main.py#L551)：`0a52e4ed9d9462d1b2b2495e1675443aca1d39469278fbd4e9eb1e4d64ef10d4`
- [`tests/test_image_import_responsiveness.py`](../tests/test_image_import_responsiveness.py)：`aa4fbd586f94f2693ad23c870c7177ec6e4fec1b0f795fc59d4bc3cb89320293`
- [`scripts/ci_quick_tests.py`](../scripts/ci_quick_tests.py)：`73e5c95257500b9c3e5e9a4873036ed5ac82179415bb69672235c05813d4349d`

本机证据独立保存在 `.git/code-validation/image-import-freeze-20261211/`：修复前 `main-before.py` 与哈希、`red.xml` / `red-expanded.xml`、初轮 `green.xml`、最终旧实现校准 `mutation.xml`、关联回归 `regression.log` / `regression.xml`、`regression-manifest.json` 和记录完整命令及退出码的 `regression-result.json`。最终 XML 的 334 个结果条目包含 16 项子测试，SHA-256 为 `02c6502d6aa3b868bfeb46dcb8de30c1542ae2ec9c8aa69f2dd27bb4dce3f78a`。旧证据没有覆盖，`.git/` 内容不会随普通提交迁移。

## 未覆盖与交付边界

这是当时的本地源码修复，未用于已发布二进制。原轮次没有用户原始故障图片或实屏复验；随后 [Beta 1 实屏](beta1-validation-2026-12-12.md) 用合成 PNG 确认了提示可读、可关闭，且能恢复操作。仍不代表已经验证全部图片格式、网络/云盘下载、异常解码插件或不同显卡表现。全程保留既有 6.5.0 未提交改动。
