# SPDX-FileCopyrightText: MyScreenDraw contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Startup locale selection and the complete UI string table.

设计约定
--------
1. **界面上出现的每一个字符串都必须在这里登记**，代码里不允许硬编码文案。
   界面文案的 key 完整性与 3 语言齐全性由 `tests/test_i18n_and_telemetry.py` 保证
   （各语言 key 集合一致、值非空）；「所有面向用户的字符串走 tr()」这一约定
   由代码审查保证（Qt 内建对话框按钮等系统文案由 Qt 自身翻译）。
2. `_BASE` 的每个值是一个 2 元组，顺序固定为 `_LANGS`：
   zh, en。
   模块导入时会校验长度，写少一项就会立刻抛错，而不是在界面上显示成 key。
3. 带占位符的文案用 `trf(key, **kwargs)` 取用，内部是 `str.format`，
   缺参数时回退到原始模板而不是崩溃——课堂上宁可显示得难看，也不能弹异常。
"""
from __future__ import annotations

from PyQt6.QtCore import QLocale
from zhconv import convert as _convert_chinese


def _convert_zh_tw(text):
    """Full Traditional Chinese conversion, with consistent Taiwan UI terms."""
    # 档案 denotes a profile here. zhconv otherwise merges it with 文件 (file).
    text = text.replace("配置档案", "設定檔").replace("档案", "設定檔")
    converted = _convert_chinese(text, "zh-tw")
    for source, target in (("設置", "設定"), ("界面", "介面"), ("保存", "儲存"),
                           ("文件夾", "資料夾"), ("文件", "檔案"), ("鼠標", "滑鼠"),
                           ("默認", "預設"), ("屏幕", "螢幕"), ("視頻", "視訊"),
                           ("信息", "資訊"), ("加載", "載入"), ("粘貼", "貼上"),
                           ("剪貼板", "剪貼簿"), ("撤銷", "復原"), ("打開", "開啟"),
                           ("插件", "外掛程式"), ("連接", "連線"), ("當前", "目前"),
                           ("菜單", "選單"), ("導入", "匯入"), ("導出", "匯出"),
                           ("識別", "辨識"), ("項目", "專案"), ("網絡", "網路"),
                           ("兼容", "相容"), ("組件", "元件"), ("超時", "逾時"),
                           ("實時", "即時"), ("支持", "支援"), ("隊列", "佇列"),
                           ("程序", "程式"), ("重啟", "重新啟動"), ("運行", "執行"),
                           ("輪周", "輪週"), ("本周", "本週"), ("週后", "週後"),
                           ("數據", "資料"), ("窗口", "視窗"), ("打印", "列印"),
                           ("籤名", "簽名"), ("攝像頭", "攝影機"), ("設備", "裝置"),
                           ("全屏", "全螢幕"), ("主屏", "主螢幕"), ("觸屏", "觸控螢幕"),
                           ("工具欄", "工具列"), ("文本", "文字"), ("文檔", "文件"),
                           ("字符", "字元"), ("對象", "物件"), ("用戶", "使用者"),
                           ("捕獲目前", "擷取目前設定"), ("應用預設", "套用預設"), ("坐標", "座標"),
                           ("智能", "智慧"), ("響應", "回應"), ("自定義", "自訂"), ("置信度", "信心分數"), ("「復」", "「複」")):
        converted = converted.replace(source, target)
    return converted

_LANGS = ("zh", "en")
_ALL_LANGS = ("zh", "zh_TW", "en")

SUPPORTED = {
    QLocale.Language.Chinese: "zh",
    QLocale.Language.English: "en",
}

# 通用基表保持 2 种原始语言；繁体中文在导入后由同一套术语转换生成，
# 这样不会出现某些页面有繁体、另一些页面漏翻的混合状态。
_BASE = {
    'settings_palm_eraser': ('手掌擦', 'Palm eraser'),
    'palm_enabled': ('启用手掌擦', 'Enable palm eraser'),
    'palm_hint': (
        '用手掌擦除，抬手后继续写。可识别一整块接触区域，或掌缘上紧密相邻、一起移动的多个触点。屏幕不报告面积时，仅支持后一种；普通两根手指不算。',
        'Erase with your palm, then lift to write. Use one broad contact or closely spaced points along the edge of your palm that move together. Without contact area data, only the cluster works; two fingers alone don’t count.'),
    'palm_area': ('感应面积', 'Contact area'),
    'palm_area_small': ('小', 'Small'),
    'palm_area_medium': ('中', 'Medium'),
    'palm_area_large': ('大', 'Large'),
    'palm_area_hint': ('所需接触面积：选“小”更容易触发，选“大”可减少误触。', 'Required contact size: Small triggers more easily; Large reduces accidental erasing.'),
    'palm_sensitivity': ('感应灵敏度', 'Sensitivity'),
    'palm_sensitivity_low': ('低', 'Low'),
    'palm_sensitivity_medium': ('中', 'Medium'),
    'palm_sensitivity_high': ('高', 'High'),
    'palm_sensitivity_hint': (
        '选“高”可降低掌缘识别门槛，缩短确认时间；选“低”需停留更久。',
        'High lowers the threshold for detecting the edge of your palm and shortens confirmation time. Low requires a longer hold.'),
    'palm_preview': ('试擦区', 'Test area'),
    'palm_preview_hint': ('先开启，再用手掌稍稍移动试擦。鼠标只能模拟擦除效果，不代表手掌识别成功；这里不会修改你的文档。', 'Enable first, then move your palm slightly to try. Mouse dragging only simulates erasing, not palm detection. Your document is unaffected.'),
    'palm_restore': ('恢复示例笔迹', 'Restore sample ink'),
    'palm_sparse': ('疏', 'Sparse'),
    'palm_medium': ('中', 'Medium'),
    'palm_dense': ('密', 'Dense'),
    'palm_disabled': ('手掌擦已关闭', 'Palm eraser is off'),
    'palm_ready': ('请在试擦区放下手掌并稍稍移动', 'Place your palm here and move slightly'),
    'palm_wait': ('正在确认，请稍稍移动手掌', 'Confirming: move your palm slightly'),
    'palm_erasing': ('已识别手掌，正在擦除', 'Palm detected: erasing'),
    'palm_missing_area': (
        '单点没有接触面积信息，请让更多掌缘接触屏幕，再一起轻移。',
        'No area data for this single touch. Rest more of the edge of your palm on the screen and slide gently.'),
    'palm_conflict': (
        '独立的手指触点或笔输入与手掌擦冲突，已暂停擦除。请抬手重试。',
        'Palm erasing paused due to independent finger touches or pen input. Lift your hand and try again.'),
    'palm_small_contact': ('接触面积不足或本次触摸已结束，请抬手重试', 'Contact too small or sequence ended; lift and retry'),
    'palm_simulation': ('鼠标模拟擦除（未验证手掌识别）', 'Mouse simulation (palm detection not tested)'),
    'palm_finished': ('本次试擦结束，可抬手后再次尝试', 'Test wipe complete. Lift your hand to try again.'),
    'settings_categories': ('设置分类', 'Settings categories'),
    'settings_sidebar_collapse': ('收起左侧菜单', 'Collapse sidebar'),
    'settings_sidebar_expand': ('展开左侧菜单', 'Expand sidebar'),
    'settings_group_interface': ('界面', 'Interface'),
    'settings_group_writing': ('书写与工具', 'Writing & tools'),
    'settings_group_classroom': ('课堂', 'Classroom'),
    'settings_group_system': ('系统与维护', 'System & maintenance'),
    'settings_general': ('通用', 'General'),
    'settings_pen_defaults': ('画笔预设', 'Pen presets'),
    'settings_protection': ('软件保护', 'Software protection'),
    'settings_classisland': ('ClassIsland 联动', 'ClassIsland integration'),
    'settings_startup': ('启动', 'Startup'),
    'settings_updates': ('更新', 'Updates'),
    'ppt_mouse': ('鼠标', 'Mouse'),
    'ppt_more': ('更多', 'More'),
    'ppt_end': ('结束放映', 'End show'),
    'ppt_preview': ('预览', 'Preview'),
    'ppt_slide': ('幻灯片', 'Slide'),
    'ppt_presentations': ('PPT 演示', 'PPT presentations'),
    'ppt_choose_target': ('选择放映', 'Choose show'),
    'ppt_return_board': ('返回白板', 'Return to board'),
    'ppt_retry_save': ('重试保存批注', 'Retry saving ink'),
    'ppt_ink_retry_needed': ('批注保存或恢复未完成，请重试', 'Ink saving or recovery is incomplete; retry'),
    'ppt_unavailable': ('无法连接放映，请重新选择', 'Show unavailable; select again'),
    'ppt_ink_save_failed': ('批注暂未保存，已保留可恢复副本', 'Ink not saved; a recovery copy is retained'),

    'settings_document': ('项目与教学', 'Projects & classroom'),
    'preserve_original_images': ('保留原图', 'Keep original images'),
    'preserve_original_images_hint': ('擦除和清空保留原图；关闭后可调整图片。', 'Erase or clear annotations while keeping images. Turn off to edit images.'),
    'autosave_interval': ('自动保存间隔', 'Autosave interval'),
    'seconds_value': ('{value} 秒', '{value} seconds'),
    'seconds_suffix': (' 秒', ' s'),
    'custom_interval': ('自定义…', 'Custom…'),
    'autosave_interval_hint': ('只保存修改后的内容；建议间隔至少 30 秒。', 'Saves changed content only. Use an interval of at least 30 seconds.'),
    'page_copy_placement': ('复制页面的插入位置', 'Insert duplicated page'),
    'copy_after': ('原页后面（默认）', 'After source (default)'),
    'copy_before': ('原页前面', 'Before source'),
    'copy_first': ('最前面', 'At beginning'),
    'copy_last': ('最后面', 'At end'),
    'annotation_monitor': ('批注显示器', 'Annotation display'),
    'annotation_monitor_hint': ('可直接选择批注屏幕；断开后暂用主屏。', 'Choose the annotation display. Uses the main display if disconnected.'),
    'monitor_auto': ('跟随画布（自动）', 'Follow canvas (automatic)'),
    'monitor_label': ('{index} · {name} · {width}×{height}', '{index} · {name} · {width}×{height}'),
    'monitor_unavailable': ('已选屏幕未连接（暂用主屏）', 'Selected display disconnected (primary fallback)'),
    'timer_alarm_volume': ('计时结束音量：{value}%', 'Timer alarm volume: {value}%'),
    'timer_volume_hint': ('0 为静音；仍受系统音量和静音设置影响。', '0 mutes the alarm. System volume and mute settings still apply.'),

    'copy_page': ('复制', 'Duplicate'),
    'rename_page': ('重命名', 'Rename'),
    'page_name': ('页面名称（最多256字）', 'Page name (up to 256 characters)'),
    'page_copy_name': ('{name}（副本）', '{name} (copy)'),
    'page_limit': ('最多支持 {count} 页，请先保存并新建项目。', 'A document supports up to {count} pages. Save before starting another project.'),

    "unsaved_changes_prompt": ("当前项目有未保存的修改。是否先保存？选择不保存会丢弃这些修改。", "This project has unsaved changes. Save first? Discard will lose these changes."),
    "pen_options_reset": ("重置此笔参数", "Reset pen options"),
    "pen_option_taper": ("起收锋长度: {value}%", "Taper length: {value}%"),
    "pen_option_pressure": ("压感强度: {value}%", "Pressure response: {value}%"),
    "pen_option_nib_aspect": ("扁尖宽度: {value}%", "Flat nib width: {value}%"),
    "pen_option_density": ("颗粒覆盖率: {value}%", "Grain coverage: {value}%"),
    "pen_option_opacity": ("笔迹浓度: {value}%", "Ink opacity: {value}%"),
    "pen_option_glow_size": ("光晕宽度: {value}%", "Glow width: {value}%"),
    "pen_option_glow_strength": ("光晕强度: {value}%", "Glow strength: {value}%"),
    "pen_option_dash_length": ("虚线段长 (1/10 笔宽): {value}", "Dash length (1/10 width): {value}"),
    "pen_option_dash_gap": ("虚线间隔 (1/10 笔宽): {value}", "Dash gap (1/10 width): {value}"),
    "pen_option_hue_speed": ("变色速度 (°/100px): {value}", "Hue speed (°/100px): {value}"),
    "pen_option_saturation": ("颜色饱和度: {value}%", "Saturation: {value}%"),
    "pen_option_head_size": ("箭头大小: {value}", "Arrowhead size: {value}"),
    "pen_option_head_angle": ("箭头张角 (单侧): {value}°", "Arrow half-angle: {value}°"),
    # ---------- 应用与主工具栏 ----------
    "app": ("教学批注", "Screen Annotation"),
    "pen": ("软笔", "Soft pen"),
    "marker": ("荧光笔", "Highlighter"),
    "laser": ("激光笔", "Laser"),
    "pen_fountain": ("钢笔", "Fountain pen"),
    "pen_brush": ("毛笔", "Brush"),
    "pen_calligraphy": ("书法笔", "Calligraphy"),
    "pen_pencil": ("铅笔", "Pencil"),
    "pen_crayon": ("蜡笔", "Crayon"),
    "pen_chalk": ("粉笔", "Chalk"),
    "pen_neon": ("霓虹笔", "Neon"),
    "pen_dashed": ("虚线笔", "Dashed"),
    "pen_rainbow": ("彩虹笔", "Rainbow"),
    "pen_arrow": ("箭头笔", "Arrow"),
    "nib_angle_value": ("笔尖角度: {value}°", "Nib angle: {value}°"),
    "eraser": ("橡皮", "Eraser"),
    "select": ("框选", "Select"),
    "text": ("文本框", "Text"),
    "shape": ("图形", "Shapes"),
    "tools": ("工具", "Tools"),
    "undo": ("撤销", "Undo"),
    "redo": ("重做", "Redo"),
    "clear": ("清屏", "Clear"),
    "annotate": ("批注", "Annotate"),
    "mouse": ("鼠标", "Mouse"),
    "passthrough": ("鼠标", "Mouse"),
    "drawing_mode": ("绘图模式", "Drawing Mode"),
    "exit": ("退出软件", "Exit"),
    # 「关闭软件」= 转入后台驻留（托盘图标还在）；「退出软件」= 彻底结束进程。
    # 两者必须用不同的词，否则用户点了「关闭」发现进程还在，会以为程序没退干净。
    "close_software": ("关闭软件", "Close"),
    "logo_tip": ("单击折叠/展开，按住拖动", "Click to fold, drag to move"),
    "open_settings": ("打开设置", "Settings"),
    "restart_software": ("重启软件", "Restart"),
    "restart_app": ("重启软件", "Restart"),  # 别名
    "close_app": ("关闭软件", "Close"),
    "exit_software": ("退出软件", "Quit"),
    "show_main_ui": ("显示主界面", "Show Main UI"),
    "hide_main_ui": ("隐藏主界面", "Hide Main UI"),
    "quit_app": ("退出软件", "Quit"),  # 别名
    # ---------- 退出确认 ----------
    "exit_title": ("退出软件", "Quit"),
    "exit_prompt": ("是否保存当前项目？", "Save the current project?"),
    "exit_cancel": ("不再退出", "Don't quit"),
    "exit_no_save": ("直接退出", "Quit without saving"),
    "exit_save": ("保存退出", "Save and quit"),
    "restart_failed": ("重启失败，已保留当前窗口。", "Restart failed; the current window was kept."),
    "open": ("打开", "Open"),
    "save": ("保存", "Save"),
    "ok": ("确定", "OK"),
    "cancel": ("取消", "Cancel"),
    "logo_hint": ("单击折叠/展开，按住拖动", "Click to collapse/expand, drag to move"),
    "rotate": ("旋转", "Rotate"),

    # ---------- 白板 ----------
    "first_page": ("此是第一页", "This is the first page"),
    "last_page": ("此是最后一页", "This is the last page"),
    "delete_page": ("删除", "Delete"),
    "delete_named_page_confirm": ("确定删除页面“{name}”？此操作不可撤销。", "Delete page “{name}”? This cannot be undone."),
    "delete_page_confirm": ("确定删除第 {index} 页？此操作不可撤销。", "Delete page {index}? This cannot be undone."),
    "whiteboard": ("进入白板", "Whiteboard"),
    "exit_whiteboard": ("退出白板", "Exit Whiteboard"),
    "prev": ("上页", "Previous"),
    "next": ("下页", "Next"),
    "new_page": ("新页", "New Page"),
    "board": ("黑板", "Blackboard"),
    "board_white": ("白板", "Whiteboard"),
    "page_label": ("第 {index} 页", "Page {index}"),
    "page_list": ("页面列表", "Pages"),
    "close_panel": ("关闭面板", "Close panel"),
    "page_of": ("页面 {value}", "Page {value}"),

    # ---------- 主题 ----------
    "theme": ("主题", "Theme"),
    "dark_theme": ("暗色主题", "Dark Theme"),
    "light_theme": ("亮色主题", "Light Theme"),

    # ---------- 设置页（5.5.0）----------
    "settings": ("设置", "Settings"),
    "color_scheme": ("界面配色", "UI color scheme"),
    "color_scheme_classic": ("经典", "Classic"),
    "color_scheme_graphite_teal": ("A · 石墨青绿", "A · Graphite Teal"),
    "color_scheme_slate_blue": ("B · 冷灰钢蓝", "B · Cool Gray Steel Blue"),
    "color_scheme_warm_indigo": ("C · 暖灰靛蓝", "C · Warm Gray Indigo"),
    "settings_appearance": ("外观", "Appearance"),
    "settings_panel_group": ("主面板", "Main panel"),
    "settings_drawing": ("绘制", "Drawing"),
    "settings_system": ("系统", "System"),
    "settings_about": ("关于", "About"),
    "about_version": ("MyScreenDraw {value}\n开源软件，GPL-3.0 许可证",
                      "MyScreenDraw {value}\nOpen source, GPL-3.0 license"),
    "orientation": ("工具栏方向", "Toolbar direction"),
    "orient_portrait": ("竖版", "Vertical"),
    "orient_landscape": ("横版", "Horizontal"),
    "auto_dock_controls": ("自动停靠操作控件", "Auto-dock controls"),
    "auto_dock_side": ("工具栏停靠位置", "Toolbar dock side"),
    "auto_dock_left": ("靠左侧", "Left side"),
    "auto_dock_right": ("靠右侧", "Right side"),
    "radius_value": ("圆角: {value}", "Corner radius: {value}"),
    "opacity_hint": ("只影响操作界面，不影响画好的墨迹",
                     "Affects the panels only, never your ink"),
    "submenu_animations": ("子菜单动画", "Submenu animations"),
    "submenu_animations_hint": (
        "子菜单弹出时淡入并轻微滑动。Windows 关闭界面动画时将自动停用。",
        "Submenus fade and slide slightly when opened. This is disabled automatically when Windows interface animations are off.",
    ),
    "multitouch_on": ("多指同时书写：开", "Multi-touch writing: ON"),
    "multitouch_off": ("多指同时书写：关", "Multi-touch writing: OFF"),
    "speed_width_on": ("笔速影响粗细：开", "Speed-based width: ON"),
    "speed_width_off": ("笔速影响粗细：关", "Speed-based width: OFF"),

    # ---------- 开机自启 ----------
    "autostart_on": ("开机自动启动：开", "Start with Windows: ON"),
    "autostart_off": ("开机自动启动：关", "Start with Windows: OFF"),
    "autostart_hint": ('登录 Windows 时自动启动。', 'Starts automatically when you sign in to Windows.'),
    "autostart_saved": ("已设置，下次开机自动启动", "Saved. It will start with Windows."),
    "autostart_failed": ("设置失败：注册表可能被管理员策略锁定",
                         "Could not save: the registry may be locked by policy"),

    # ---------- 检查更新（默认关闭）----------
    "update_source": ("更新线路", "Update source"),
    "update_source_github": ("国外线路（GitHub）", "International (GitHub)"),
    "update_source_gitcode": ("国内线路（GitCode）", "China (GitCode)"),
    "update_channel_stable": ("正式版", "Stable release"),
    "update_channel_preview": ("预览版", "Preview release"),
    "update_download": ("下载更新", "Download update"),
    "update_downloading": ("正在下载… {received} / {total} MiB（{percent}%）", "Downloading… {received} / {total} MiB ({percent}%)"),
    "update_downloading_unknown": ("正在下载… 已接收 {received} MiB", "Downloading… {received} MiB received"),
    "update_cancel_download": ("取消下载", "Cancel download"),
    "update_cancelling": ("正在取消… 等待网络响应", "Cancelling… waiting for network response"),
    "update_download_cancelled": ("下载已取消", "Download cancelled"),
    "update_verifying": ("正在校验更新…", "Verifying update…"),
    "update_installing": ("正在安装… 应用即将关闭并自动重启", "Installing… the app will close shortly and restart automatically"),
    "update_install_cancelled": ("安装已取消", "Installation cancelled"),
    "update_source_install_unsupported": ("当前为源码目录，无法在应用内安装。请下载便携包手动升级。", "Running from a source directory; in-app installation is unavailable. Download the portable package to update manually."),
    "update_installed": ("已更新至 {value}", "Updated to {value}"),
    "update_install_prompt": ("下载完成。现在重启应用以安装吗？设置和用户数据不会被覆盖。", "Download complete. Restart now to install? Settings and user data will be preserved."),
    "update_channel_hint": ("选择正式版或预览版；仅在你点击检查时联网。", "Choose stable or preview releases; network access occurs only when you check."),
    "update_check_on": ("允许检查更新：开", "Allow update checks: ON"),
    "update_check_off": ("允许检查更新：关", "Allow update checks: OFF"),
    "check_update_now": ("立即检查更新", "Check now"),
    "update_checking": ("正在检查…", "Checking…"),
    "update_current": ("已是最新版本", "You are up to date"),
    "update_available": ("发现新版本 {value}", "New version {value} available"),
    "update_open_page": ("准备下载新版本 {value}。确认后将在应用内下载，安装时保留设置和用户数据。", "Download version {value} inside the app? Settings and user data will be preserved during installation."),
    "update_failed": ("检查失败：{detail}", "Check failed: {detail}"),
    "update_rate_limited": ("查询次数超限，过一会儿再试（同一网络出口共用配额）",
                            "Too many checks from this network; try again later (the quota is shared per network)"),
    "update_hint": ('启动时自动检查；下载和安装均需确认。', 'Checks on startup. Downloads and installation each require confirmation.'),

    "feedback": ("反馈", "Feedback"),

    # ---------- 更新日志与 Release 说明 ----------
    "update_history": ("更新日志", "Update history"),
    "update_history_hint": ("仅记录启用此功能后成功运行的已安装版本；更早的安装历史无法恢复。", "Only installed versions that ran successfully after this feature was enabled are recorded; earlier installation history cannot be recovered."),
    "update_history_current": ("当前版本：{value}", "Current version: {value}"),
    "update_history_seen": ("首次运行：{value}", "First run: {value}"),
    "update_history_empty": ("尚无已安装版本记录，可查看当前版本的更新说明。", "No installed versions have been recorded yet. You can view the release notes for the current version."),
    "update_history_read_failed": ("读取更新日志失败：{detail}", "Failed to read update history: {detail}"),
    "update_history_write_failed": ("更新日志保存失败：{detail}", "Failed to save update history: {detail}"),
    "update_notes_title": ("本次更新内容 · {value}", "What’s new · {value}"),
    "update_notes_loading": ("正在获取更新说明…", "Fetching release notes…"),
    "update_notes_failed": ("获取更新说明失败：{detail}", "Failed to fetch release notes: {detail}"),
    "update_notes_empty": ("此版本未提供更新说明。", "No release notes were provided for this release."),
    "update_notes_retry": ("重新获取", "Fetch again"),
    "update_notes_unavailable": ("当前环境不允许联网获取更新说明。", "The current environment does not allow network access to fetch release notes."),
    "update_notes_not_found": ("未找到该版本的发布信息（HTTP 404），可能尚未发布。", "No release was found for this version (HTTP 404); it may not have been published yet."),
    "update_notes_bad_response": ("发布信息格式错误或版本不匹配。", "The release response is malformed or the version does not match."),
    "update_notes_too_large": ("更新说明超过大小限制。", "The release notes exceed the size limit."),
    "update_notes_network": ("网络连接失败或超时。", "The network connection failed or timed out."),

    # ---------- 通用参数标签 ----------
    "width": ("粗细", "Width"),
    "opacity": ("不透明度", "Opacity"),
    "sensitivity": ("感应", "Sensitivity"),
    "width_value": ("粗细: {value}", "Width: {value}"),
    "opacity_value": ("不透明度: {value}%", "Opacity: {value}%"),
    "sensitivity_value": ("感应: {value}", "Sensitivity: {value}"),

    # ---------- 批注设置 ----------
    "choose_annotate_tool": ("选择批注工具", "Choose annotation tool"),
    "annotate_hint": ("点选笔形即可打开对应设置", "Tap a pen to open its settings"),
    "smart_shapes_on": ("智能识别图形：开", "Smart shapes: ON"),
    "smart_shapes_off": ("智能识别图形：关", "Smart shapes: OFF"),
    "smart_shapes_hint": ("软笔：停笔定形\n连画 3 段共线短线可转为虚线", "Soft pen: hold still to form a shape\n3 short strokes in line form a dashed line"),

    # ---------- 激光笔 ----------
    "laser_color": ("激光笔颜色", "Laser color"),
    "laser_dot": ("光点: {value}", "Dot: {value}"),
    "laser_hint": ("仅指示·不落墨\n不触发智能图形", "Pointer only — leaves no ink\nnever triggers shape recognition"),
    "choose_laser_color": ("选择激光笔颜色", "Choose laser color"),

    # ---------- 荧光笔 ----------
    "choose_marker_color": ("选择荧光笔颜色", "Choose highlighter color"),

    # ---------- 橡皮 ----------
    "eraser_circle": ("圆形擦", "Area"),
    "eraser_stroke": ("线条擦", "Stroke"),

    # ---------- 放大镜 ----------
    "magnifier": ("放大镜", "Magnifier"),
    "zoom_value": ("倍率: {value}%", "Zoom: {value}%"),
    "zoom_step": ("每档 50%", "50% per step"),
    "lens_value": ("镜面: {value}", "Lens: {value}"),
    "refresh_frame": ("刷新画面", "Refresh frame"),
    "wheel_zoom_hint": ("滚轮也可缩放", "Mouse wheel also zooms"),
    "spotlight": ("聚光灯", "Spotlight"),

    # ---------- 图形工具 ----------
    "shape_line": ("直线", "Line"),
    "shape_dashed_line": ("虚线", "Dashed line"),
    "shape_triangle": ("三角形", "Triangle"),
    "shape_rect": ("矩形", "Rectangle"),
    "shape_parallelogram": ("平行四边形", "Parallelogram"),
    "shape_trapezoid": ("梯形", "Trapezoid"),
    "shape_diamond": ("菱形", "Rhombus"),
    "shape_angle": ("角", "Angle"),
    "shape_circle": ("圆形+圆心", "Circle + center"),
    "shape_ellipse": ("椭圆形", "Ellipse"),
    "shape_cuboid": ("长方体", "Cuboid"),
    "shape_cube": ("正方体", "Cube"),
    "shape_cylinder": ("圆柱体", "Cylinder"),
    "shape_cone": ("圆锥体", "Cone"),
    "hint_drag_draw": ("拖拽绘制", "Drag to draw"),
    "hint_two_endpoints": ("点 2 个端点·可吸附", "Tap 2 endpoints · snaps"),
    "hint_three_vertices": ("点 3 个顶点", "Tap 3 vertices"),
    "hint_two_corners": ("点对角 2 点", "Tap 2 opposite corners"),
    "hint_three_adjacent": ("点相邻 3 顶点", "Tap 3 adjacent vertices"),
    "hint_trapezoid": ("下底 2 点+上底 2 点", "2 base points + 2 top points"),
    "hint_circle": ("圆心+圆周 1 点", "Center + 1 point on the circle"),
    "hint_ellipse": ("中心+外缘 1 点", "Center + 1 edge point"),
    "hint_diamond": ("对角 2 点+侧点定宽", "2 diagonal points + 1 side point"),
    "hint_angle": ("顶点+两边端点各 1 点", "Vertex + 1 point on each arm"),
    "cancel_points": ("取消取点", "Cancel points"),
    "shape_hint_suffix": ("{hint} · 右键或「取消取点」撤销", "{hint} · right-click or “Cancel points” to undo"),
    "shape_hint_default": ("点击取点 · 右键或「取消取点」撤销", "Tap to place points · right-click or “Cancel points” to undo"),

    # ---------- 选中面板 ----------
    "selection_none": ("未选择对象", "Nothing selected"),
    "selection_count": ("已选择: {count}", "Selected: {count}"),
    "duplicate": ("复", "Copy"),
    "delete": ("删", "Del"),
    "more": ("⋯", "⋯"),
    "duplicate_tip": ("复制：副本贴在旁边并选中", "Duplicate: the copy lands beside it and stays selected"),
    "delete_tip": ("删除选中对象", "Delete the selected objects"),
    "more_tip": ("更多几何操作（平面图形）", "More geometry operations (2-D shapes)"),
    "change_color": ("改色", "Color"),
    "choose_object_color": ("选择对象颜色", "Choose object color"),
    "choose_custom_color": ("选择自定义颜色", "Choose a custom color"),

    # ---------- 几何构造 ----------
    "op_circumcircle": ("外接圆", "Circumcircle"),
    "op_incircle": ("内切圆", "Incircle"),
    "op_medians": ("三条中线", "Medians"),
    "op_altitudes": ("三条高", "Altitudes"),
    "op_midsegment": ("中位线三角形", "Midsegment triangle"),
    "op_diagonals": ("对角线", "Diagonals"),
    "op_center": ("中心点", "Center point"),
    "op_height": ("高", "Height"),
    "op_diameter": ("直径", "Diameter"),
    "op_radius": ("半径", "Radius"),
    "op_inscribed_square": ("内接正方形", "Inscribed square"),
    "op_circumscribed_square": ("外切正方形", "Circumscribed square"),
    "op_inscribed_triangle": ("内接等边三角形", "Inscribed equilateral triangle"),
    "op_axes": ("长轴与短轴", "Major and minor axes"),
    "op_foci": ("两个焦点", "Both foci"),
    "op_midpoint": ("中点标记", "Midpoint marker"),
    "op_perp_bisector": ("垂直平分线", "Perpendicular bisector"),
    "angle_current": ("当前角度：{value}°", "Current angle: {value}°"),
    "angle_plus": ("角度 +5°", "Angle +5°"),
    "angle_minus": ("角度 −5°", "Angle −5°"),
    "angle_preset": ("设为常用角", "Set to a common angle"),
    "angle_bisector": ("作角平分线", "Draw angle bisector"),

    # ---------- 教具 ----------
    "aids": ("辅助作图", "Drawing Aids"),
    "aid_ruler": ("直尺", "Ruler"),
    "aid_set_square_45": ("三角板45°", "45° set square"),
    "aid_set_square_30": ("三角板30°", "30° set square"),
    "aid_protractor": ("量角器", "Protractor"),
    "aid_clear_all": ("清除全部教具", "Remove all aids"),
    "aid_hint": (
        "直尺悬停读 mm/cm，滚轮改变量程，Ctrl+滚轮改宽度\n量角器悬停读角，Shift 吸附整度\n青绿点旋转，橙色点缩放/量程，紫色方块调宽\n红色 ✕ 移除（触屏用它；鼠标右键同样可移除）",
        "Hover the ruler for mm/cm; wheel changes length, Ctrl+wheel changes width\nHover the protractor for the angle; hold Shift to snap to whole degrees\nTeal dot rotates, orange dot scales, purple square sets width\nRed ✕ removes it (use this on touch; right-click also works)",
    ),
    "ruler_scale_dpi": ("直尺比例：DPI 估算", "Ruler scale: estimated from DPI"),
    "calibrated_source": ("已校准", "calibrated"),
    "dpi_source": ("DPI 估算", "DPI estimate"),
    "ruler_scale_value": ("直尺比例：{source} · {ratio} px/mm", "Ruler scale: {source} · {ratio} px/mm"),
    "calibrate_screen": ("校准当前屏幕", "Calibrate this screen"),
    "reset_to_dpi": ("恢复 DPI 估算", "Reset to DPI estimate"),
    "calibration_title": ("校准当前屏幕直尺", "Calibrate the on-screen ruler"),
    "calibration_reference": ("实体参考长度：", "Physical reference length:"),
    "calibration_hint": ("将实体直尺的 0 和参考长度分别对准上方两个圆点，拖动圆点后点击应用。", "Line a real ruler's 0 mark and the reference length up with the two dots above, then apply."),
    "calibration_apply": ("应用校准", "Apply calibration"),
    "calibration_guide": ("屏幕校准参考线", "Screen calibration guide"),
    "calibration_length": ("当前线长：{value} Qt 像素", "Current length: {value} Qt pixels"),
    "ruler_length_mm": ("直尺 {value} mm", "Ruler {value} mm"),
    "timer_preset_min": ("{value}分", "{value} min"),
    "calc_state_error": ("错误", "Error"),
    "calc_state_overflow": ("溢出", "Overflow"),
    "roster_import_title": ("导入人员名单", "Import a name list"),
    "calibration_invalid": ("校准无效", "Invalid calibration"),
    "calibration_invalid_msg": ("参考线长度与实体长度计算出的比例无效，请重新校准。", "The measured ratio is invalid. Please recalibrate."),

    # ---------- 计时器 ----------
    "timer": ("计时器", "Timer"),
    "timer_up": ("正计时", "Count up"),
    "timer_down": ("倒计时", "Count down"),
    "timer_start": ("开始", "Start"),
    "timer_pause": ("暂停", "Pause"),
    "timer_reset": ("重置", "Reset"),

    # ---------- 点名 ----------
    "roster": ("随机点名", "Random Name"),
    "roster_draw": ("点名", "Draw"),
    "roster_reset": ("重置已点", "Reset drawn"),
    "roster_import": ("导入名单", "Import list"),
    "roster_add": ("添加", "Add"),
    "roster_delete": ("删除", "Delete"),
    "roster_start_hint": ("点击「点名」开始", "Tap “Draw” to start"),
    "roster_stats": ("名单 {total} 人 · 已点 {drawn}", "{total} names · {drawn} drawn"),
    "roster_empty": ("请先导入名单", "Import a list first"),
    "roster_reset_done": ("已重置", "Reset"),
    "roster_file_hint": ("支持 txt/csv\n一行一个姓名", "txt / csv supported\none name per line"),
    "roster_add_title": ("添加姓名", "Add a name"),
    "roster_add_label": ("姓名：", "Name:"),
    "roster_imported": ("已导入 {count} 人", "Imported {count} names"),

    # ---------- 计算器 ----------
    "calculator": ("计算器", "Calculator"),
    "copy_result": ("复制结果", "Copy result"),
    "calc_invalid": ("表达式无效", "Invalid expression"),
    "calc_too_long": ("表达式过长", "Expression too long"),
    "calc_overflow": ("结果溢出", "Result out of range"),
    "calc_error": ("计算错误", "Calculation error"),
    "calc_unsupported": ("不支持的表达式", "Unsupported expression"),
    "calc_too_large": ("数值过大", "Number too large"),
    "calc_invalid_number": ("数值无效", "Invalid number"),
    "calc_arithmetic": ("计算错误", "Calculation error"),
    "calc_domain": ("数值超出函数定义域", "Value outside the function domain"),
    "calc_arity": ("函数参数数量错误", "Wrong number of function arguments"),
    "calc_invalid_mode": ("计算模式无效", "Invalid calculator mode"),
    "calc_empty": ("请输入内容", "Enter a value"),
    "calc_too_many_values": ("统计数据过多", "Too many statistics values"),
    "calc_invalid_item": ("统计数据中有无效项", "Statistics data contains an invalid item"),
    "calc_invalid_unit": ("单位无效", "Invalid unit"),
    "calc_invalid_base": ("进制无效", "Invalid number base"),
    "calc_invalid_digit": ("数字与所选进制不匹配", "Digit does not match the selected base"),

    "calculator_mode_basic": ("基础", "Basic"),
    "calculator_mode_scientific": ("科学", "Scientific"),
    "calculator_mode_unit": ("单位", "Units"),
    "calculator_mode_statistics": ("统计", "Statistics"),
    "calculator_mode_base": ("进制", "Bases"),
    "calculator_history": ("历史", "History"),
    "calculator_unit_use_source": ("用所选单位继续换算", "Use selected as source"),
    "calculator_invalid_item": ("第 {index} 项数据无效", "Invalid data item {index}"),
    "calculator_copy_input": ("复制输入", "Copy input"),
    "calculator_copy_equation": ("复制算式与结果", "Copy equation and result"),
    "calculator_save_result": ("保存结果", "Save result"),
    "calculator_calculate": ("计算", "Calculate"),
    "calculator_statistics_placeholder": ("输入数字；可用空格、换行、分号或逗号分隔", "Enter numbers separated by spaces, lines, semicolons, or commas"),
    "calculator_unit_length": ("长度", "Length"),
    "calculator_unit_area": ("面积", "Area"),
    "calculator_unit_volume": ("体积", "Volume"),
    "calculator_unit_mass": ("质量", "Mass"),
    "calculator_unit_temperature": ("温度", "Temperature"),
    "calculator_unit_time": ("时间", "Time"),
    "calculator_unit_speed": ("速度", "Speed"),
    "calculator_unit_angle": ("角度", "Angle"),
    "calculator_stat_count": ("数量", "Count"),
    "calculator_stat_sum": ("总和", "Sum"),
    "calculator_stat_mean": ("均值", "Mean"),
    "calculator_stat_median": ("中位数", "Median"),
    "calculator_stat_minimum": ("最小值", "Minimum"),
    "calculator_stat_maximum": ("最大值", "Maximum"),
    "calculator_stat_range": ("极差", "Range"),
    "calculator_stat_variance": ("总体方差", "Population variance"),
    "calculator_stat_stddev": ("总体标准差", "Population standard deviation"),
    "calculator_history_search": ("搜索历史", "Search history"),
    "calculator_history_all": ("全部模式", "All modes"),
    "calculator_history_restore": ("恢复", "Restore"),
    "calculator_history_delete": ("删除", "Delete"),
    "calculator_history_clear": ("清空历史", "Clear history"),
    "calculator_history_read_error": ("历史文件损坏；在明确清空前不会覆盖", "History file is damaged and will not be overwritten until you clear it"),
    "calculator_history_write_error": ("无法保存计算历史", "Could not save calculator history"),
    "calculator_settings": ("计算器设置", "Calculator settings"),
    "calculator_history_retention": ("历史保存周期", "History retention"),
    "calculator_history_retention_hint": ('默认仅保留本次会话历史。', 'Keeps this session’s history by default.'),
    "calculator_retention_session": ("本次会话", "This session"),
    "calculator_retention_1d": ("1 天", "1 day"),
    "calculator_retention_7d": ("7 天", "7 days"),
    "calculator_retention_30d": ("30 天", "30 days"),
    "calculator_retention_forever": ("永久", "Forever"),

    # ---------- 文本 ----------
    "text_input_title": ("输入文字", "Enter text"),
    "text_input_label": ("文字内容：", "Text:"),
    "text_editor_title": ("文字 / 公式", "Text / formula"),
    "text_done": ("完成", "Done"),
    "text_newline": ("换行", "New line"),
    "text_backspace": ("退格", "Backspace"),
    "text_keyboard": ("键盘", "Keyboard"),
    "text_keyboard_missing": ("Windows 屏幕键盘没有出现，可以重试。", "The Windows on-screen keyboard did not appear. Try again."),
    "text_keyboard_no_touch": ("本机无触摸屏，系统不弹出触摸键盘；已尝试屏幕键盘",
                               "No touch screen: Windows withholds the touch keyboard. Tried the On-Screen Keyboard instead."),
    "sym_group_greek": ("希腊字母", "Greek"),
    "sym_group_operator": ("运算符", "Operators"),
    "sym_group_relation": ("集合与逻辑", "Sets & logic"),
    "sym_group_calculus": ("微积分", "Calculus"),
    "sym_group_structure": ("公式结构", "Structures"),

    # ---------- 文件 ----------
    "file": ("文件", "File"),
    "project_group": ("项目", "Project"),
    "import_group": ("导入", "Import"),
    "export_group": ("导出", "Export"),
    "save_project_as": ("另存为", "Save As"),

    # ---------- 导入 / 导出 ----------
    "export": ("导出", "Export"),
    "export_format": ("选择导出格式", "Choose export format"),
    "export_png": ("PNG 图片", "PNG Image"),
    "export_pdf": ("PDF 文档", "PDF Document"),
    "export_svg": ("SVG 矢量图", "SVG Vector"),
    "export_eps": ("EPS 矢量图", "EPS Vector"),
    "export_done": ("导出完成", "Export complete"),
    "export_failed": ("导出失败", "Export failed"),
    "export_png_summary": ("已导出 {count} 张 PNG\n{path}", "Exported {count} PNG file(s)\n{path}"),
    "export_pdf_summary": ("已导出 {count} 页 PDF\n{path}", "Exported {count}-page PDF\n{path}"),
    "export_svg_summary": ("已导出 {count} 个 SVG\n{path}", "Exported {count} SVG file(s)\n{path}"),
    "export_eps_summary": ("已导出 {count} 个 EPS\n{path}", "Exported {count} EPS file(s)\n{path}"),
    "export_hint": ("白板：逐页导出（含页码）\n批注：截取屏幕\nSVG/EPS 为矢量，可再编辑", "Whiteboard: page by page (with numbers)\nAnnotate: screen capture\nSVG/EPS are vector and stay editable"),
    "export_whiteboard_only": (
        "SVG/EPS 矢量导出仅支持白板模式（逐页）。\n批注模式请使用 PNG / PDF（屏幕截屏导出）。",
        "SVG/EPS vector export is only available in whiteboard mode (page by page).\nFor annotation mode use PNG / PDF (screen capture).",
    ),
    "import_media": ("导入图片/PDF", "Import image / PDF"),
    "import_media_filter": ("图片与 PDF (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.pdf);;图片 (*.png *.jpg *.jpeg *.bmp *.gif *.webp);;PDF 文档 (*.pdf);;所有文件 (*.*)", "Images and PDF (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.pdf);;Images (*.png *.jpg *.jpeg *.bmp *.gif *.webp);;PDF (*.pdf);;All files (*.*)"),
    "import_done": ("导入完成", "Import complete"),
    "import_failed": ("导入失败", "Import failed"),
    "import_image_summary": ("已插入图片：{name}", "Inserted image: {name}"),
    "import_pdf_summary": ("已导入 PDF {count} 页：{name}", "Imported {count} PDF page(s): {name}"),
    "import_pdf_unsupported": ("当前环境缺少 PyQt6 的 QtPdf 模块，无法导入 PDF。可改为先把 PDF 导出成图片再导入。", "This build has no QtPdf module, so PDF import is unavailable. Export the PDF to images first."),
    "import_pdf_pages_limited": ("PDF 页数较多，仅导入前 {count} 页。", "The PDF is long; only the first {count} pages were imported."),

    # ---------- 项目文件 ----------
    "save_project": ("保存项目", "Save project"),
    "open_project": ("打开项目", "Open project"),
    "project_filter_save": ("MyScreenDraw 项目 (*.msd);;JSON 文件 (*.json)", "MyScreenDraw project (*.msd);;JSON file (*.json)"),
    "project_filter_open": ("MyScreenDraw 项目 (*.msd *.json)", "MyScreenDraw project (*.msd *.json)"),
    "roster_filter": ("文本/CSV (*.txt *.csv);;所有文件 (*.*)", "Text / CSV (*.txt *.csv);;All files (*.*)"),

    # ---------- 错误与提示 ----------
    "save_failed": ("保存失败", "Save failed"),
    "open_failed": ("打开失败", "Open failed"),
    "restore_failed": ("恢复失败", "Restore failed"),
    "restore_autosave": ("恢复自动保存", "Restore autosave"),
    "no_screen": ("没有可用的屏幕用于截图", "No screen available for capture"),

    # 具体错误原因：给用户可执行的下一步，而不是抛 Python 异常文本
    "err_file_missing": ("找不到文件：\n{path}\n\n它可能已被移动、重命名或删除。", "File not found:\n{path}\n\nIt may have been moved, renamed or deleted."),
    "err_permission": ("没有权限访问：\n{path}\n\n请把程序或文件放到有写入权限的位置（例如桌面或 D 盘），\n避免使用 C:\\Program Files。", "Permission denied:\n{path}\n\nPut the program or file somewhere writable (Desktop or another drive)\nrather than C:\\Program Files."),
    "err_disk_full": ("磁盘空间不足，无法写入：\n{path}", "Not enough disk space to write:\n{path}"),
    "err_io": ("读写文件时出错：\n{path}\n\n{detail}", "Error while reading or writing:\n{path}\n\n{detail}"),
    "err_bad_json": ("文件格式不正确，无法解析：\n{path}\n\n它可能不是 MyScreenDraw 项目文件，或已损坏。", "This file is not valid and cannot be parsed:\n{path}\n\nIt may not be a MyScreenDraw project, or it is damaged."),
    "err_invalid_project": ("项目内容不合法：\n{detail}\n\n为避免载入损坏的数据，本次打开已取消。", "The project contents are invalid:\n{detail}\n\nOpening was cancelled so no damaged data is loaded."),
    "err_file_too_large": ("文件过大，已拒绝打开：\n{path}\n\n上限为 {limit}。", "File too large, refused:\n{path}\n\nThe limit is {limit}."),
    "err_unsupported_image": ("无法识别这张图片：\n{path}\n\n请改用 PNG、JPG、BMP、GIF 或 WEBP。", "This image could not be read:\n{path}\n\nTry PNG, JPG, BMP, GIF or WEBP."),
    "err_window_create": ("窗口创建失败：{detail}\n\n请尝试重启程序；若反复出现，请附上 data/app.log 反馈。", "Could not create the window: {detail}\n\nRestart the program; if it keeps happening, report it with data/app.log."),
}


# Classroom preferences added in 6.0.0.
_BASE.update({'release_notice_title': ('欢迎使用 MyScreenDraw', 'Welcome to MyScreenDraw'), 'release_notice_message': ('MyScreenDraw 是开源免费软件。项目地址：\nhttps://github.com/wcr20140908/MyScreenDraw\n若您通过付费代装或有偿协助获得本软件，相关服务由提供方负责。遇到问题请优先联系该服务提供方；请勿将第三方收费视为本项目官方收费。', 'MyScreenDraw is free and open source. Project:\nhttps://github.com/wcr20140908/MyScreenDraw\nIf you paid for installation or assistance, that service is the responsibility of its provider. Contact that provider for service issues; third-party charges are not official project fees.'), 'page_pen_return': ('换页后落笔恢复批注笔', 'Restore pen after page turn'), 'page_pen_return_hint': ('白板换页后首次落笔恢复上次批注笔；主动选工具后不切换。', 'First contact after a whiteboard page turn restores your last pen. Choosing a tool cancels this.'), 'pen_defaults_enabled': ('使用自定义画笔预设', 'Use custom pen presets'), 'pen_defaults_hint': ('切回某支笔时会重新载入它的预设。临时调整不会覆盖预设。', 'Switching back to a pen reloads its preset. Temporary changes do not overwrite it.')})

# Independent pen-default editor labels. Style/parameter wording is reused
# from the existing translation entries; values live in spin boxes.
_BASE.update({
    'pen_defaults_tool': ('笔形', 'Pen style'),
    'pen_defaults_color': ('颜色', 'Color'),
    'pen_defaults_width': ('粗细', 'Width'),
    'pen_defaults_speed_width': ('笔速影响粗细', 'Speed-based width'),
    'pen_defaults_calligraphy_angle': ('笔尖角度 (°)', 'Nib angle (°)'),
    'pen_defaults_alpha_pct': tuple(f'{label} (%)' for label in _BASE['opacity']),
    'pen_defaults_save': ('保存预设', 'Save preset'),
    'pen_defaults_capture': ('捕获当前', 'Capture current'),
    'pen_defaults_choose_color': ('选择颜色…', 'Choose color…'),
    'pen_defaults_color_hint': ('点击色块选择颜色；色号只能查看和复制。', 'Click the swatch to pick a color. You can copy the color code but not edit it.'),
    'pen_defaults_invalid_color': ('请先选择有效的颜色再保存。', 'Choose a valid color before saving.'),
    'pen_defaults_style_pen': ('软笔', 'Soft pen'),
    'pen_defaults_style_fountain': ('钢笔', 'Fountain pen'),
    'pen_defaults_style_brush': ('毛笔', 'Brush'),
    'pen_defaults_style_calligraphy': ('书法笔', 'Calligraphy'),
    'pen_defaults_style_pencil': ('铅笔', 'Pencil'),
    'pen_defaults_style_crayon': ('蜡笔', 'Crayon'),
    'pen_defaults_style_chalk': ('粉笔', 'Chalk'),
    'pen_defaults_style_neon': ('霓虹笔', 'Neon'),
    'pen_defaults_style_dashed': ('虚线笔', 'Dashed'),
    'pen_defaults_style_rainbow': ('彩虹笔', 'Rainbow'),
    'pen_defaults_style_arrow': ('箭头笔', 'Arrow'),
    'pen_defaults_style_marker': ('荧光笔', 'Highlighter'),
    'pen_defaults_style_laser': ('激光笔', 'Laser'),
    'pen_defaults_option_taper': ('起收锋长度 (%)', 'Taper length (%)'),
    'pen_defaults_option_pressure': ('压感强度 (%)', 'Pressure response (%)'),
    'pen_defaults_option_nib_aspect': ('扁尖宽度 (%)', 'Flat nib width (%)'),
    'pen_defaults_option_density': ('颗粒覆盖率 (%)', 'Grain coverage (%)'),
    'pen_defaults_option_opacity': ('笔迹浓度 (%)', 'Ink opacity (%)'),
    'pen_defaults_option_glow_size': ('光晕宽度 (%)', 'Glow width (%)'),
    'pen_defaults_option_glow_strength': ('光晕强度 (%)', 'Glow strength (%)'),
    'pen_defaults_option_dash_length': ('虚线段长 (1/10 笔宽)', 'Dash length (1/10 width)'),
    'pen_defaults_option_dash_gap': ('虚线间隔 (1/10 笔宽)', 'Dash gap (1/10 width)'),
    'pen_defaults_option_hue_speed': ('变色速度 (°/100px)', 'Hue speed (°/100px)'),
    'pen_defaults_option_saturation': ('颜色饱和度 (%)', 'Saturation (%)'),
    'pen_defaults_option_head_size': ('箭头大小', 'Arrowhead size'),
    'pen_defaults_option_head_angle': ('箭头张角 (单侧) (°)', 'Arrow half-angle (°)'),
})

# 6.1.0 explicit document-operation outcomes
_BASE.update({
    'document_page_progress': ('正在处理第 {index} / {total} 页', 'Processing page {index} / {total}'),
    'export_cancelled': ('导出已取消', 'Export cancelled'),
    'export_incomplete': ('未完整导出：已写入 {count} / {total} 页。\n已生成的文件：{path}', 'Incomplete export: wrote {count} / {total} pages.\nOutput location: {path}'),
    'export_missing_pages': ('未写入的原始页码：{pages}', 'Original pages not written: {pages}'),
    'import_pdf_page_error': ('PDF 第 {index} 页导入失败：{detail}。文档未更改。', 'PDF page {index} failed: {detail}. Document unchanged.'),
    'import_pdf_cancelled': ('PDF 导入已取消，原有文档未更改。', 'PDF import cancelled. Original document unchanged.'),
})

_BASE.update({
    'recovery_title': ('恢复自动保存', 'Recover autosave'),
    'recovery_intro': ('发现自动保存。可恢复所选版本，或暂不恢复。', 'An autosave is available. Restore a version or continue without restoring.'),
    'recovery_restore': ('恢复', 'Restore'),
    'recovery_not_now': ('暂不恢复', 'Not now'),
    'recovery_advanced': ('高级选项：较早版本', 'Advanced: older versions'),
    'recovery_saved_pages': ('保存时间：{timestamp} · {count} 页', 'Saved: {timestamp} · {count} pages'),
    'recovery_page': ('第 {number} 页', 'Page {number}'),
    'recovery_no_valid': ('没有可恢复的有效自动保存。', 'No valid autosave is available.'),
    'recovery_invalid_version': ('此版本无法打开，请选择其他版本。', 'This version could not be opened. Choose another version.'),
    'recovery_preview_unavailable': ('预览不可用', 'Preview unavailable'),
})

# Fixed software tutorial UI and session messages; course content is separate.
_BASE.update({
    'teaching_center_title': ('软件使用教学', 'Software tutorials'),
    'teaching_catalog': ('教程目录', 'Tutorial catalog'),
    'teaching_status': ('学习状态', 'Learning status'),
    'teaching_search': ('搜索课程或章节', 'Search courses or chapters'),
    'teaching_filter_all': ('所有', 'All'),
    'teaching_filter_completed': ('已完成', 'Completed'),
    'teaching_filter_unfinished': ('未完成', 'Unfinished'),
    'teaching_course_progress': ('已完成章节 {completed}/{total}', 'Chapters completed {completed}/{total}'),
    'teaching_chapter_switch_confirm': (
        '切换章节将重新建立练习素材，当前练习中的未保存修改会被丢弃。是否切换？原工作不受影响。',
        'Switching chapters reloads the practice material and discards unsaved practice changes. Switch chapters? Your original work is unaffected.',
    ),
    'teaching_context_hint_title': (
        '这个功能有使用教学', 'A tutorial is available for this feature',
    ),
    'teaching_context_hint_body': (
        '可以通过「{chapter}」练习这个功能。点击“开始学习”后进入独立练习；结束时回到当前工作。此提示不会自动开始教学。',
        'Practice this feature in “{chapter}”. Choose Start tutorial to enter a separate practice session, then return to your current work when you finish. This hint does not start the tutorial automatically.',
    ),
    'teaching_context_hint_later': (
        '暂时不用', 'Not now',
    ),
    'teaching_context_hints': (
        '首次使用功能时显示教学提示',
        'Show tutorial hints when using a feature for the first time',
    ),
    'teaching_reset_progress': ('清除学习进度', 'Clear learning progress'),
    'teaching_reset_confirm': (
        '清除所有章节进度和已显示的功能提示记录。此操作不会修改你的板书、文件或软件设置。',
        'Clear progress for all chapters and the record of feature hints already shown. This will not change your board content, files, or software settings.',
    ),
    'teaching_reset_welcome': (
        '下次启动时再次显示欢迎教学',
        'Show the welcome tutorial again on next launch',
    ),
    'teaching_reset_accept': ('确认清除', 'Confirm and clear'),
    'teaching_cancel': ('取消', 'Cancel'),
    'teaching_start': ('开始学习', 'Start tutorial'),
    'teaching_replay': ('重新学习', 'Replay tutorial'),
    'teaching_resume': ('继续学习', 'Resume tutorial'),
    'teaching_close': ('关闭', 'Close'),
    'teaching_status_not_started': ('未开始', 'Not started'),
    'teaching_status_in_progress': ('学习中', 'In progress'),
    'teaching_status_completed': ('已完成', 'Completed'),
    'teaching_status_skipped': ('已跳过', 'Skipped'),
    'teaching_status_needs_review': ('需要复习', 'Review needed'),
    'teaching_controller_title': ('教学步骤', 'Tutorial steps'),
    'teaching_previous': ('上一步', 'Previous step'),
    'teaching_next': ('下一步', 'Next step'),
    'teaching_pause': ('暂停', 'Pause'),
    'teaching_skip': ('跳过', 'Skip'),
    'teaching_retry': ('重试', 'Retry'),
    'teaching_exit': ('退出教学', 'Exit tutorial'),
    'teaching_progress': ('步骤 {current}/{total}', 'Step {current}/{total}'),
    'teaching_paused': ('教学已暂停', 'Tutorial paused'),
    'teaching_target_missing': (
        '找不到本步骤的操作目标，请重试。',
        'The control for this step could not be found. Please retry.',
    ),
    'teaching_waiting_operation': (
        '请按说明完成本步骤的操作。',
        'Complete the action described in this step.',
    ),
    'teaching_practice_badge': ('独立练习', 'Independent practice'),
    'teaching_entry': ('软件使用教学', 'Software tutorials'),
    'teaching_welcome_title': ('学习使用 MyScreenDraw', 'Learn to use MyScreenDraw'),
    'teaching_welcome_body': (
        '通过分步教程了解软件的使用方法。您可以跳过本教程，之后随时从“工具”→“软件使用教学”重新学习。练习在独立环境中进行，不会修改原文档。',
        'Learn the software step by step. You can skip this tutorial and replay it anytime from Tools → Software tutorials. Practice takes place in a separate environment and does not change your original document.',
    ),
    'teaching_welcome_start': ('开始学习', 'Start tutorial'),
    'teaching_welcome_later': ('稍后再说', 'Maybe later'),
    'teaching_practice_notice': (
        '练习结束后会丢弃练习文件，不影响您原来的工作。',
        'Practice files are discarded when the practice session ends. Your original work is not affected.',
    ),
    'teaching_private_path_rejected': (
        '练习路径未通过安全检查，已拒绝访问。',
        'The practice path failed the safety check. Access was denied.',
    ),
    'teaching_unavailable': (
        '软件使用教学暂时不可用。',
        'Software tutorials are currently unavailable.',
    ),
    'teaching_progress_save_failed': ('无法将学习进度写入磁盘。本次显示的进度可能不会保留到下次启动。', 'Learning progress could not be written to disk. Progress shown in this session may not be kept after restarting.'),
    'teaching_return_to_work': ('本次练习只影响教学副本。点击“退出教学”结束练习，回到原工作。', 'This practice only changes the tutorial copy. Select “Exit tutorial” to end practice and return to your original work.'),
    'teaching_session_starting': ('正在启动教学…', 'Starting tutorial…'),
    'teaching_session_stopping': ('正在结束教学…', 'Ending tutorial…'),
    'teaching_session_start_failed': ('无法启动教学，请重试。', 'Could not start the tutorial. Please try again.'),
    'teaching_session_connection_lost': ('与教学练习的连接已中断。', 'The connection to the practice session was lost.'),
    'teaching_session_restore_failed': (
        '无法恢复教学前的工作界面。',
        'Could not restore the workspace from before the tutorial.',
    ),
})

from teaching.core_copy import CORE_COPY
_BASE.update(CORE_COPY)
from teaching.writing_copy import WRITING_COPY
_BASE.update(WRITING_COPY)
from teaching.selection_copy import SELECTION_COPY
_BASE.update(SELECTION_COPY)
from teaching.pages_copy import PAGES_COPY
_BASE.update(PAGES_COPY)
from teaching.geometry_copy import GEOMETRY_COPY
_BASE.update(GEOMETRY_COPY)
from teaching.text_copy import TEXT_COPY
_BASE.update(TEXT_COPY)
from teaching.file_copy import FILE_COPY
_BASE.update(FILE_COPY)
from teaching.media_copy import MEDIA_COPY
_BASE.update(MEDIA_COPY)
from teaching.toolbox_copy import TOOLBOX_COPY
_BASE.update(TOOLBOX_COPY)
from teaching.interface_copy import INTERFACE_COPY, INTERFACE_PALETTE_NAMES
_BASE.update(INTERFACE_COPY)
from teaching.measurement_copy import MEASUREMENT_COPY
_BASE.update(MEASUREMENT_COPY)
from teaching.export_copy import EXPORT_COPY
_BASE.update(EXPORT_COPY)
from teaching.feature_copy import FEATURE_COPY as TEACHING_FEATURE_COPY
_BASE.update(TEACHING_FEATURE_COPY)

from appearance_copy import APPEARANCE_COPY
_BASE.update(APPEARANCE_COPY)

_BASE.update({
    "interface_language": ("界面语言", "Interface language"),
    "language_system": ("跟随系统", "Follow system"),
    "ui_scale_value": ("界面缩放：{value}%", "Interface scale: {value}%"),
    "interface_restart_hint": ('语言和缩放在重启后生效。', 'Language and scale take effect after restart.'),
    "never_prompt_autosave_recovery": ("启动时永不提示恢复自动保存", "Never prompt to restore autosave at startup"),
    "never_prompt_autosave_recovery_hint": (
        '自动保存仍开启；可从“文件 → 恢复自动保存”手动恢复。',
        'Autosave stays on. To restore manually, choose File → Restore autosave.'),
    "ci_title": ("ClassIsland 档案 / 课间保护", "ClassIsland profile / break protection"),
    "ci_short_hint": ("手动读取档案；不实时同步，不执行动作。课表不确定时不保护。", "Read a profile manually; no live sync or actions. Protection stays off when the timetable is uncertain."),
    "ci_import_profile": ("手动导入档案", "Import profile"),
    "ci_preflight": ("课前自检（提前35秒准备，显示30秒）", "Pre-class check (prepare 35s early, show for 30s)"),
    "ci_require_annotation": ("课间需密码才能批注", "Require a password to annotate during breaks"),
    "ci_require_settings": ("课间需密码才能打开设置", "Require a password to open settings during breaks"),
    "ci_set_password": ("设置 / 更改密码", "Set / change password"),
    "ci_clear_password": ("清除密码", "Clear password"),
    "ci_protection_hint": ("保护默认关闭；未设置有效密码时不会生效。上课期间不锁。", "Protection is off by default and needs a valid password. It never locks during class."),
    "ci_password_set": ("已设置密码", "Password set"),
    "ci_password_unset": ("未设置密码；保护不会生效", "No password; protection is inactive"),
    "ci_profile_none": ("尚未导入档案", "No profile imported"),
    "ci_rotation_hint": ("轮周需要手动确认；只在本周有效。", "Cycle weeks need manual confirmation; it applies this week only."),
    "ci_import_failed": ("档案导入失败，原档案未改动。", "Profile import failed; the existing profile was kept."),
    "ci_clear_password_title": ("清除课间保护密码", "Clear break-protection password"),
    "ci_clear_password_prompt": ("清除密码也会关闭两个课间保护选项。是否继续？", "Clearing the password also turns off both break-protection options. Continue?"),
    "ci_plugin_install": ("一键安装 / 更新 ClassIsland 配套插件", "Install / update the ClassIsland companion"),
    "ci_plugin_hint": ("使用软件附带的离线插件包。准备安装后，重启 ClassIsland 生效。", "Uses the bundled offline plugin. Restart ClassIsland after staging the installation."),
    "ci_choose_instance": ("选择 ClassIsland", "Choose ClassIsland"),
    "ci_choose_instance_hint": ("发现多个实例，选择要安装插件的实例：", "Choose the instance to install into:"),
    "ci_choose_folder": ("选择 ClassIsland 安装目录", "Choose the ClassIsland installation folder"),
    "ci_plugin_staged": ("插件已准备安装，请重启 ClassIsland；随后开启联动并复制配对信息完成连接。", "Plugin staged. Restart ClassIsland, enable automation, then copy pairing information to connect."),
    "ci_plugin_pending": ("此插件已在安装队列中，请重启 ClassIsland。", "This plugin is already queued. Restart ClassIsland."),
    "ci_plugin_installed": ("已安装相同版本。如未连接，请在 ClassIsland 中确认插件已启用并完成配对。", "The same version is installed. Check that it is enabled in ClassIsland and complete pairing."),
    "ci_plugin_newer_installed": ("ClassIsland 已安装更新版本，已保留。", "ClassIsland already has a newer version; it was kept."),
    "ci_plugin_newer_pending": ("安装队列中已有更新版本，已保留；请重启 ClassIsland。", "A newer version is already queued; it was kept. Restart ClassIsland."),
    "ci_plugin_host_not_found": ("未找到有效的 ClassIsland，请选择包含程序的安装目录，并先运行一次 ClassIsland。", "Choose a valid ClassIsland installation folder and run ClassIsland once first."),
    "ci_plugin_unsupported": ("此插件需要 ClassIsland 2.1.0.1 或更新的 2.x 版本，请先更新 ClassIsland。", "Update ClassIsland to version 2.1.0.1 or a newer 2.x version first."),
    "ci_plugin_stale": ("配套插件与当前源码不一致，请重新构建插件包。", "Rebuild the companion: its bundled package does not match the current sources."),
    "ci_plugin_missing": ("软件附带的插件包缺失，请重新解压完整的 MyScreenDraw 安装包。", "The bundled plugin is missing. Extract a complete MyScreenDraw package."),
    "ci_plugin_conflict": ("安装队列中存在冲突或损坏的插件包，请先在 ClassIsland 中处理后重试。", "Resolve the conflicting or damaged pending package in ClassIsland, then retry."),
    "ci_plugin_failed": ("无法安装：插件包或安装目录校验未通过，请检查后重试。", "Installation failed validation. Check the plugin package and installation folder."),
    "ci_plugin_write_failed": ("安装未完成，请检查 ClassIsland 目录的写入权限和剩余空间后重试。", "Installation did not complete. Check folder permissions and free space, then retry."),
    "automation_enabled": ("允许 ClassIsland 自动化联动", "Allow ClassIsland automation"),
    "automation_hint_schedule": ("在 ClassIsland 中按上课、下课、时间或软件状态安排操作。关闭后立即停止接收指令。", "Use ClassIsland schedules and conditions to control drawing tools. Turning this off stops accepting commands."),
    "automation_hint_pairing": ("先安装 MyScreenDraw 联动插件，再复制配对信息，到 ClassIsland 插件设置中粘贴并连接。配对信息只给你信任的本机插件。", "Install the MyScreenDraw plugin, copy pairing information, then paste it in ClassIsland settings. Share it only with trusted local plugins."),
    "automation_off": ("联动已关闭", "Automation is off"),
    "automation_connected": ("插件已连接", "Plugin connected"),
    "automation_waiting": ("已开启，等待插件连接", "Enabled; waiting for plugin"),
    "automation_copied": ("已复制。请到 ClassIsland 的 MyScreenDraw 插件设置中粘贴。", "Copied. Paste in the MyScreenDraw plugin settings in ClassIsland."),
})

from feature_copy import FEATURE_COPY
_BASE.update(FEATURE_COPY)
from classisland_capture_copy import CAPTURE_COPY
_BASE.update(CAPTURE_COPY)

from interface_layout_copy import INTERFACE_LAYOUT_COPY
_BASE.update(INTERFACE_LAYOUT_COPY)

from feature_650_copy import COPY as FEATURE_650_COPY
_BASE.update(FEATURE_650_COPY)
from media_copy import MEDIA_COPY as IMAGE_MEDIA_COPY
_BASE.update(IMAGE_MEDIA_COPY)

from localization_guard_copy import COPY as GUARD_COPY
_BASE.update(GUARD_COPY)
from localization_copy import COPY as LOCALIZATION_COPY
_BASE.update(LOCALIZATION_COPY)
from localization_ocr_copy import COPY as OCR_LOCALIZATION_COPY
_BASE.update(OCR_LOCALIZATION_COPY)
_BASE['settings_handwriting'] = _BASE['ocr_title']

# 每个条目都必须给全 2 种原始语言；繁体中文由统一术语转换生成。
for _key, _values in _BASE.items():
    if len(_values) != len(_LANGS):
        raise ValueError(f"i18n key {_key!r} has {len(_values)} translations, expected {len(_LANGS)}")

TEXT = {lang: {key: values[idx] for key, values in _BASE.items()} for idx, lang in enumerate(_LANGS)}
TEXT["zh_TW"] = {key: _convert_zh_tw(value) for key, value in TEXT["zh"].items()}
TEXT["zh_TW"].update(orient_portrait="直向", orient_landscape="橫向",
                     ci_plugin_install="安裝或更新 ClassIsland 外掛程式",
                     duplicate="複", ci_preflight="課前自動檢查（提前 35 秒準備，顯示 30 秒）",
                     ci_require_annotation="下課時需輸入密碼才能批註",
                     ci_require_settings="下課時需輸入密碼才能開啟設定",
                     ci_title="ClassIsland 設定檔與下課保護",
                     ci_import_profile="手動匯入設定檔", ci_profile_none="尚未匯入設定檔",
                     ci_preflight_no_profile="請先讀取或匯入 ClassIsland 設定檔。",
                     ci_capture_current="讀取目前的 ClassIsland 設定檔")


def system_language() -> str:
    locale = QLocale.system()
    if locale.language() == QLocale.Language.Chinese:
        if locale.territory() in (QLocale.Country.Taiwan, QLocale.Country.HongKong, QLocale.Country.Macao):
            return "zh_TW"
        return "zh"
    return SUPPORTED.get(locale.language(), "en")


CURRENT = system_language()


def set_language(lang: str) -> str:
    """切换界面语言（需重建界面文案才会全部生效）。返回实际生效的语言码。"""
    global CURRENT
    if lang == "zh-TW":
        lang = "zh_TW"
    if lang in TEXT:
        CURRENT = lang
    return CURRENT


def tr(key: str) -> str:
    text = TEXT.get(CURRENT, TEXT["en"]).get(key, TEXT["en"].get(key, key))
    # Only these four tutorial bodies embed another translated UI label. Other
    # templates keep their placeholders for trf / the caller to supply as before.
    palette_key = INTERFACE_PALETTE_NAMES.get(key)
    return text.format(palette_name=tr(palette_key)) if palette_key is not None else text


def trf(key: str, **kwargs) -> str:
    """带占位符的文案。缺参数时回退到模板本身，绝不因为翻译写错而抛异常。"""
    template = tr(key)
    try:
        return template.format(**kwargs)
    except (KeyError, IndexError, ValueError):
        return template
