# 九语言文案审校与离屏回归（2026-12-15）

本机开发工作树，非发布件。以 `i18n.TEXT` 装配结果为准，保留原 8 语元组，繁中由简中转换及定向覆盖产生。9 种语言各 1,897 键，共 17,073 条；简中有 110 个含格式字段的键。**全键自动排查不等于逐句母语者验收。**

## 排查与修订

- `tests/test_i18n_and_telemetry.py`、`tests/test_localized_controls.py` 复核各语言键集、非空、格式字段名、转换、格式说明及控件。`tests/test_localization_semantics.py` 按键检查脚本混入、乱码、原样显示键名、文件筛选符和顺序、特定组件名与格式标记、法西语 ON/OFF 残留及含至少四段拉丁字母的整句英文照抄。脚本检查不判断语法、同文字系统的错译或所有简繁异体字。
- 另按简中及英文对照排查纯数字差异、异常短译和英文同文项。大小写折叠并去除首尾空白后，与英文一致的有 zh 3、zh_TW 3、fr 38、es 17、de 37、ru 6、ko 6、ja 5，含格式模板、单位、公式和同形词，如 `Laser`、`Rectangle`、`Zoom`。未把它们一概判成漏译。数量词可用文字表达；PDF 等重复次数可以不同，筛选符则不能丢失。
- 重点对照图片/展台 27 键（含 `camera_entry`）、`ocr_` 87 键、`settings_` 21 键、`palm_` 27 键、`pen_` 63 键以及相关教学、ClassIsland 和繁中结果；按功能逐句比对高风险提示与控件。未逐句审定全部教学正文、所有语体或地区偏好，未做所有页面和缩放比例的人工视觉审校。
- 图片/展台：区分单击清批注与长按只删底图、保留笔迹及可撤销；补足 8 秒无画面时已停止采集、重新查看、加载时可取消/换图、无画面不能拍照、保存前等待和超限先导出 PNG。取消旧 `media_hint` 中的鼠标移动模式拖动指示。部分旧预览键目前不在主界面调用；修词表不代表增加了控件。
- 设置和笔：数值越大越不透明，修正简繁中、俄语和韩语的界面及荧光笔标签；统一工具栏和预设页的笔速、压感、密度、光晕及笔尖术语。同步法西语开关及教学中的引用。英法西德四语的自动保存恢复提示改用文件菜单实际按钮名。OCR 入口与设置路径、白底预览、离线环境、低置信保留笔迹及不抓取桌面等提示按功能核对。
- 繁中：区分 `設定檔` 与 `檔案`，例如导入课堂设置不会被描述成替换所有文件。复制简称 `複` 与复原 `復原` 分开；保留既有 `簽名`。课前检查补齐 35 秒准备、30 秒显示。校对 `文字`、`字元` 和设备术语。
- 掌擦：可为单块接触或紧密相邻且共同移动的多点掌缘；无面积信息时只采用后一种，普通双指不算。单点缺面积建议增加掌缘接触，独立手指或笔冲突提示暂停，高档降低掌缘识别门槛并缩短确认时间。鼠标试擦仍只表示模拟。教学开场不再要求所有触屏都上报面积。
- 教学文案只在原键维护：`teaching/feature_copy.py` 的掌擦开场、启用路径及 OCR 开场，`teaching/interface_copy.py` 的不透明度标题和说明，`teaching/geometry_copy.py` 的智能图形开关说明。移除 `localization_copy.py` 中的重复教学内容及 `i18n.py` 中改写共享字典的代码。导入 `i18n` 不再改变这三个词典。

## 教学原键迁移核验

迁移前，独立读取教学词典再导入 `i18n` 会改变 6 个键；迁移后，3 个教学词典的 198 行在导入前后完全相同，并与 `_BASE` 对应行相符。以排序后的 UTF-8 JSON 计算，迁移前后整个 `i18n.TEXT` 的 SHA-256 都为 `69eeb6136e54c8e7c6a79e88e0ca3a95668ef885ce2172da53bfe2b753d1996f`。这是此次迁移的对照值，不是以后增改译文的固定门禁。

```powershell
@'
import hashlib, json, sys
from teaching.feature_copy import FEATURE_COPY
from teaching.geometry_copy import GEOMETRY_COPY
from teaching.interface_copy import INTERFACE_COPY
assert 'i18n' not in sys.modules
catalogs = (FEATURE_COPY, GEOMETRY_COPY, INTERFACE_COPY)
before = [table.copy() for table in catalogs]
import i18n
assert before == list(catalogs)
assert all(i18n._BASE[k] == row for table in catalogs for k, row in table.items())
print(hashlib.sha256(json.dumps(i18n.TEXT, ensure_ascii=False, sort_keys=True).encode()).hexdigest())
'@ | python -B -X utf8 -
```

## 复跑方式

项目根目录 PowerShell。每组使用新 Python 进程，测试夹具隔离数据目录；下列封装额外收集未被用例自行接管的 `sys.excepthook` 回调。未连接真实摄像头、触控设备或外部服务；模拟下载和安装使用测试夹具，与正式组件和发行流程无关。

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:MYSCREENDRAW_NO_KEYBOARD='1'
$env:PYNPUT_BACKEND='dummy'
$env:PYTHONDONTWRITEBYTECODE='1'
function Test-CopyGroup([string] $names) {
    $paths = $names.Trim() -split '\s+' | ForEach-Object { "tests/test_$_.py" }
    @'
import sys, traceback, pytest
errors = []
def hook(*exc):
    errors.append(''.join(traceback.format_exception(*exc)))
sys.excepthook = hook
result = pytest.main(['-q', '-rs', '-p', 'no:cacheprovider', '--tb=short', *sys.argv[1:]])
print('pytest_exit:', int(result), 'uncaught_callbacks:', len(errors), *errors[:3])
sys.exit(result or bool(errors))
'@ | python -B -X utf8 - @paths
    if ($LASTEXITCODE -ne 0) { throw "pytest failed: $LASTEXITCODE" }
}

# H 教学原键迁移后复跑
Test-CopyGroup 'teaching_i18n i18n_and_telemetry qt_dialog_i18n localized_controls localization_semantics teaching_features teaching_geometry_courses teaching_toolbox_interface teaching_board_lessons'
# 以下为迁移前分组，A 是交接 §8 明列的五个文件
Test-CopyGroup 'dialog_stack_regressions dual_whiteboard_regressions toolbar_auto_dock handwriting_optional_workflow localized_controls'
# B 本地化、设置偏好、OCR 和笔预设
Test-CopyGroup 'i18n_and_telemetry qt_dialog_i18n teaching_i18n localized_controls localization_semantics palm_eraser_settings handwriting_ocr handwriting_ocr_ui handwriting_ocr_host handwriting_ocr_scaling handwriting_ocr_integration pen_defaults board_backgrounds board_backgrounds_ui board_background_integration ui_icons classisland_ui startup_preferences interface_preferences'
# C 双人、媒体、教学、弹窗和后台
Test-CopyGroup 'dual_whiteboard media_workspace teaching_window_layers background_windows classisland_background_preflight classroom_dialog_layers teaching_board_lessons teaching_features teaching_toolbox_interface teaching_geometry_courses teaching_media_courses teaching_writing_courses teaching_pages_courses teaching_project_courses teaching_layout lifecycle lifecycle_regressions'
# D 模拟下载/安装/通信及托盘跳过原因核验
Test-CopyGroup 'lifecycle lifecycle_regressions handwriting_download handwriting_components handwriting_component_ipc'
# E 单独验证全局样式切换
Test-CopyGroup 'settings_native_findings'
# G 共享工作树掌擦更新及最后一处菜单文案修订后，九语合成触点、交接重点和恢复对话框复跑
Test-CopyGroup 'localization_semantics palm_eraser_settings palm_eraser_workflows teaching_board_lessons dialog_stack_regressions dual_whiteboard_regressions toolbar_auto_dock handwriting_optional_workflow localized_controls recovery_dialog_610'
# F 设置与主界面扩展组合
Test-CopyGroup 'settings_navigation settings_and_ui_modes settings_feedback settings_typography settings_collapse whiteboard_bottom_geometry whiteboard_pages logo_geometry logo_drag_regressions upgrade_settings interface_scaling classroom_preferences toolbar_layout_profiles toolbar_editor_drag text_workflow submenu_theme final_ui_integration palm_eraser_workflows'
```

## 观察结果

交接没有给出历史 796 项等组合的完整命令，A 为原文明确清单，其他为本轮选择的扩展范围。H 是迁移到教学原键后的复核，A 至 G 为先前分组。分组有重叠，不能相加为独立用例数，也不是全仓库验收。运行期间共享工作树还有其他改动，不是同一冻结快照。

| 组 | 通过 | 子测试通过 | 跳过 | 说明 |
|---|---:|---:|---:|---|
| H | 139 | 1943 | 0 | 教学原键迁移后；退出码 0，未捕获回调 0 |
| A | 91 | 0 | 0 | 退出码 0，未捕获回调 0 |
| B | 488 | 2317 | 0 | 退出码 0，未捕获回调 0 |
| C | 305 | 12 | 2 | 最后一处菜单修订后复跑，退出码 0，未捕获回调 0；离屏无系统托盘 |
| D | 54 | 12 | 2 | 退出码 0，未捕获回调 0；与 C 相同的两个离屏无系统托盘用例 |
| E | 6 | 0 | 0 | 独立进程，退出码 0，未捕获回调 0 |
| G | 188 | 0 | 0 | 包含 A 全部文件及九语单点、双指、三点试擦状态检查，退出码 0，未捕获回调 0 |

校准筛选规则后，新测试的初版在修订前有 29 项失败、17 项通过；修订后 46 项通过。后续增加的菜单路径断言在旧实现下恰好英法西德 4 项失败、其余 5 项通过，修订后全部通过。B、G 均已在最后一处菜单修订后包含合成触点检查复跑。

### 同进程离屏复核

- 白板删除确认框已调整为保留 Qt 父窗口，取消和确认删除的回归均通过。
- 设置滚动条回归改用局部原生样式，不再切换应用全局样式。该用例与其他设置和窗口测试同进程复核通过。

本轮在上述调整后，以同一进程离屏复核以下 11 个测试文件：**246 项通过，17 个子测试通过，未捕获回调异常 0**。

```powershell
Test-CopyGroup 'settings_navigation settings_and_ui_modes settings_feedback settings_native_findings settings_typography settings_collapse whiteboard_bottom_geometry whiteboard_pages dialog_stack_regressions teaching_window_layers taskbar_windows'
```

以上不是此前 F 组的完整结果，不能据此确定原来全局切换样式时 Windows 访问冲突的根因，也不表示已在真实桌面或设备上验收。

### 验证边界

- G 用无面积合成帧检查真实试擦区的九语状态：单点提示增加掌缘接触，普通双指为冲突，三点紧凑共同移动从待确认变为正在擦除，抬手显示结束。检查了提示文本、状态绑定和窄屏最小宽度，未把这条测试当作实际擦除像素或物理设备识别率验收。未做真实触控、摄像头、Windows 桌面、真实手写准确率、打包或发布验收。
