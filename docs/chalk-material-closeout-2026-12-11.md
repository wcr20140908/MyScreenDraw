# 粉笔材质接续收尾与离屏验收

2026-12-11。按当时的本地交接，核对工作树、12 月 6 日材料及粉笔调用路径并重新验证。**粉笔实现与新旧兼容、存取、编辑、导出回归已通过；未做用户或物理设备视觉验收，6.5.0 尚未打包发布。** 本轮没有修改产品实现或测试，仅同步文档并保存当前离屏样张。

## 工作树与历史证据核对

- 当前分支 `main`，HEAD 为 `2a0c411525f24ae6584a3cc82ff7ee61625f661c`，源码 `version.py` 为 `6.5.0-beta.1`。验收开始时有 **65 个已跟踪文件修改、104 个未跟踪文件，暂存区为空**；这些是已有工作，本轮没有重置、暂存或覆盖它们。
- 本地 `refs/remotes/origin/main` 与 HEAD 相同；**未 fetch、未实时核验远端状态**，不据此称与远端同步。当前工作树未发现 6.5.0 主程序 EXE/ZIP；插件 CIPX 不代表应用候选包。正式版仍按已保存发布记录为 6.4.0，本轮未查询或替换其附件。
- 两份开发状态文档原称“算法尚未修改”，与当前实现不符，本轮已修正。12 月 6 日的[对标调研](research/pai6-chalk-design-2026-12-06.md)仍保留当时只调研、未修改算法的结论，不倒改历史。
- 历史 `.git/codex-validation/chalk-material-20261206/acceptance.xml` 摘要为 **778 个结果条目、0 失败、0 错误、0 跳过**，起始时间 `2026-12-06T16:46:51+08:00`。它对应 363 项普通测试与 415 项子测试，不是 778 项独立普通测试。SHA-256 为 `312f1e9930f2ec937ddd185ec6e36aa4781db0dc841f3bb824c792eae68bde64`。
- 早期 `before.xml` 有 6 项失败，涉及新笔版本缺失、细线透明断点、往返和缓存；`material-final.xml` 仍有 1 项失败，原因是测试调用 `_eps_lines` 时漏传参数。最终 `acceptance.xml` 已通过。所有早期记录保留，不因文件名含 final 就视为最终成功。
- 历史目录没有完整的最终源码哈希清单，不能逐文件证明整个当前工作树就是当时快照。本轮重新绑定被测源码并验证，不用历史通过数代替本轮结果。

## 核对后的实现与兼容契约

1. [chalk_texture.py](../chalk_texture.py) 保留默认版本 1 的旧沉积路径；显式版本 2 使用连续沉积与细孔隙，减少大片透明区切断细线。两种遮罩独立有界缓存，返回图像独立可变，随机状态不影响全局。
2. [main.py](../main.py) 的 `normalize_pen_options` 只保留整数 `texture_version=2`；缺失、非法或未知版本走旧路径。`style_texture` 的缓存键区分版本，新笔起笔时记录版本 2，不给旧文档批量补版本。
3. 新材质画刷按笔宽缩放，比例限制为 `max(0.5, min(1.5, width / 12))`，再随画布变换。默认密度 **58** 与不透明度 **94** 不变，二者独立；RGB 保持输入颜色，不混白。
4. 版本随保存、重开、克隆、撤销、重做、移动、旋转、缩放、调宽、复制和页面重载保留。旧新笔迹混排不串纹理缓存，局部重绘与非缓存绘制一致，书写扩展和抬笔不改动已完成区域。
5. PNG/PDF 走栅格纹理，保留彩色颗粒及浓淡；SVG/EPS 保持既有纯色矢量降级，不把纹理输出成黑块或空白。擦除后的断口在存取和重绘后保持。

本轮审阅了两份粉笔测试的完整内容及实际调用路径，未发现需要再次修改算法的缺陷；以上判断由下方当前源码回归支持，不代表真人书写体验已经接受。

## 本轮验证结果

环境：Windows 10 build 19045、Python **3.11.9**、pytest **9.1.1**、PyQt **6.11.0** / Qt **6.11.0**。使用已检查的本地解释器 `.git/codex-validation/component-closeout-20261124/core-runtime/Scripts/python.exe`。启动 Python 前设置 `QT_QPA_PLATFORM=offscreen`、`PYNPUT_BACKEND=dummy`、`MYSCREENDRAW_NO_KEYBOARD=1`，另设 `PYTHONUTF8=1`、`PYTHONDONTWRITEBYTECODE=1`；环境只作用于子进程，没有改用户持久环境。

| 检查 | 本轮实际结果 |
| --- | --- |
| 两份粉笔专项测试 | **51 项通过**；0 子测试、0 失败、0 错误、0 跳过；pytest 耗时 13.34 秒，退出码 0 |
| 原 14 文件关联回归 | **363 项普通测试、415 项子测试通过**；0 失败、0 错误、0 跳过；pytest 耗时 261.19 秒，退出码 0 |
| 旧材质字节对照 | **36/36 组通过**，同时匹配保存的 `chalk-before.py` 输出与历史 `legacy-byte-check.json` 哈希 |
| 已知坏输入校准 | 独立进程强制版本 1 后，2 像素连续性用例因 `min(coverage)=0` 按预期失败；pytest 退出码 1，校准包装脚本退出码 0；无 setup error |
| 源码绑定 | 验收前记录 476 个 Python、依赖及 CI 输入的哈希，验收后 **0 个输入变化** |

粉笔专项是 14 文件回归的子集，**两轮不相加**。旧材质对照与已知坏输入校准不计入 363 项普通测试。校准只在独立 Python 进程替换材质生成调用，没有把旧源码写回工作树。

14 文件范围：`test_chalk_texture.py`、`test_chalk_rendering.py`、`test_pen_styles.py`、`test_pen_profiles.py`、`test_pen_defaults.py`、`test_realtime_ink.py`、`test_project_roundtrip.py`、`test_eps_export.py`、`test_export_pipeline_610.py`、`test_stroke_cache_610.py`、`test_stroke_spatial_index.py`、`test_multitouch.py`、`test_dual_whiteboard.py`、`test_ci_workflows.py`，均在 `tests/`。已先审阅输入路径：本轮 `test_multitouch.py` 使用鸭子类型的合成触点，双人白板键盘请求由测试替换，不调用原生输入。**未运行** `test_touch_injection.py`、`test_multitouch_injection.py`、`run_touch_injection.py` 或原生窗口层级/桌面输入脚本；这些不是本轮跳过项，而是在范围外。

### 当前离屏样张

![当前粉笔材质：左为旧材质、右为新材质，五种笔宽与两种背景](images/chalk-material-comparison-20261211.png)

使用当前真实 `_draw_styled_path` 重绘，覆盖笔宽 2/4/8/16/32、浅底红色与深底白色、弯曲、转角及回描。新材质在样张中保持连续主体和细颗粒；这是静态 QPainter 路径，不是桌面截图或设备延迟验收。

保存的历史 `compare.py` 用当前源码重绘时，输出与 12 月 6 日 PNG **不逐像素一致**，仅调整端点/连接参数也不能完全复现。没有当时完整生成快照，不臆测原因，也不拿旧图为当前结果背书。本轮保留旧图，另存当前样张；旧材质兼容性使用独立的 36 组字节对照与文档往返回归判断。当前样张 SHA-256 为 `50f557311de514776c1049c7f7406811156c044a221f4301a5286fa4c737581a`。

重绘脚本另生成 200 次预热单路径绘制计时，范围不含输入、几何更新、屏幕刷新或设备延迟；与关联回归可能同时运行，不比较本轮与历史耗时来承诺性能或触屏帧率。

## 源码绑定与本机证据

本轮目录 `.git/code-validation/chalk-closeout-20261211/` 与历史目录独立。保留 `source-manifest.json`、`initial-status.txt`、`source-verification.json`、`historical-evidence.json`、`focused/related.log` 与 XML、对应 `*-result.json`、36 组 `legacy-byte-check.json`、`legacy-control.log/xml` 与校准结果、当前对照图及生成脚本。`.git/` 不随普通提交迁移；以下关键哈希、命令和脱敏结论随本报告保存，不复制凭据或整个 `.git`。

| 被测文件 | SHA-256 |
| --- | --- |
| `main.py` | `eb4dca3d677ca482e474542660f3b89070706f2b2828aaa65210dae56cbc72d9` |
| `chalk_texture.py` | `9c9d4663c2dc6945bf831437aa269bc7a85e346b6ee93717a6d64c04878ff091` |
| `tests/test_chalk_texture.py` | `06138acf615bf72736a0ea9b9935e24ea3a7412a4d6c34a8b2c5ea41683aa446` |
| `tests/test_chalk_rendering.py` | `7832f3d4f7253fff7b0c6b5ccc53d09180ebf5863b6b92b89c17684c5ae08f38` |
| `stroke_cache.py` | `266e45c103800ea64ec6aa9f21adc3465aa8969c81112d914663b958f366bc64` |
| `persistence.py` | `c1a7e991d0fa1a31b05079368a2bec4bc902acc6edd48c1c428fb5e3bad89119` |
| `eps_export.py` | `b20d6458697af1c131c24ce412ae85c67413f824d7c5bd805f73d5696a3e6d51` |
| `export_pipeline.py` | `88c63d06df10cfbb14a5c1ea811ad560dfeeae0f35a367e453e7efc044402242` |
| `scripts/ci_quick_tests.py` | `58af18dd23083a60466ca954ee0c149a4fcc0e62ac5a2a01a370f701fad91873` |

本轮 `focused.xml` SHA-256：`21911b287d4e7ff5f3de563f024dd9e683f92d7de0617a78dc4b1b3e142818c3`；`related.xml` SHA-256：`99cc2c2e34fec5e0b86073d7f8761dbcf9b2d4a5f0d4a85b638fe20c9c9527ae`。关联 XML 为 778 个结果条目，起始 `2026-12-11T20:03:43+08:00`；结束后源码核对时间为 `2026-12-11T20:08:04+08:00`。

### 可复现的关联回归

在项目根目录执行。输出使用新目录，不覆盖本轮或历史 XML。换机时本地解释器目录不会迁移，应先核验自己的 Python、PyQt、Qt、pytest 与依赖；输入测试后续有改动时先重新审阅原生操作边界。粉笔专项使用下方命令的前两个测试文件，输出另一份 XML。

```powershell
$python = '.git/codex-validation/component-closeout-20261124/core-runtime/Scripts/python.exe'
$out = '.git/code-validation/chalk-recheck-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
[IO.Directory]::CreateDirectory($out) | Out-Null
$oldQt = $env:QT_QPA_PLATFORM
$oldPynput = $env:PYNPUT_BACKEND
$oldKeyboard = $env:MYSCREENDRAW_NO_KEYBOARD
$oldUtf8 = $env:PYTHONUTF8
$oldBytecode = $env:PYTHONDONTWRITEBYTECODE
try {
    $env:QT_QPA_PLATFORM = 'offscreen'
    $env:PYNPUT_BACKEND = 'dummy'
    $env:MYSCREENDRAW_NO_KEYBOARD = '1'
    $env:PYTHONUTF8 = '1'
    $env:PYTHONDONTWRITEBYTECODE = '1'
    & $python -B -m pytest -q -rs `
        tests/test_chalk_texture.py tests/test_chalk_rendering.py `
        tests/test_pen_styles.py tests/test_pen_profiles.py tests/test_pen_defaults.py `
        tests/test_realtime_ink.py tests/test_project_roundtrip.py tests/test_eps_export.py `
        tests/test_export_pipeline_610.py tests/test_stroke_cache_610.py `
        tests/test_stroke_spatial_index.py tests/test_multitouch.py `
        tests/test_dual_whiteboard.py tests/test_ci_workflows.py `
        "--junitxml=$out/related.xml"
    if ($LASTEXITCODE -ne 0) { throw "Regression failed: $LASTEXITCODE" }
} finally {
    $env:QT_QPA_PLATFORM = $oldQt
    $env:PYNPUT_BACKEND = $oldPynput
    $env:MYSCREENDRAW_NO_KEYBOARD = $oldKeyboard
    $env:PYTHONUTF8 = $oldUtf8
    $env:PYTHONDONTWRITEBYTECODE = $oldBytecode
}
```

精确的本轮子进程参数另存 `focused-result.json` 与 `related-result.json`；离屏数据由 `tests/conftest.py` 重定向到仓库外临时目录并清理。测试进程与绘图进程已退出，没有留下应用窗口或原生输入会话。

## 未覆盖与发行边界

本次完成的是粉笔源码/证据/文档收尾，不是 6.5.0 发行验收。仍未覆盖真人视觉接受、物理双人多指触控、手掌误触率、多屏混合 DPI、不同显卡、完整真实系统键盘生命周期和持续课堂负载。未启动真实 PPT、ClassIsland、系统键盘或桌面输入测试，也未读取桌面。

候选包前仍需按当前授权明确提交与发布范围、整理整个已有工作树、执行发行级完整离屏回归与所需设备验收；之后才是构建、EXE/ZIP 验证、收据/签名与双平台附件核验。本轮没有提交、推送、构建或发布，没有移动 6.4.0 标签、覆盖旧附件或读取签名私钥；未查询 GitHub 工单或在线 CI，不把历史 `gh` 阻碍当作当前凭据结论。
