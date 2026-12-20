# SPDX-License-Identifier: GPL-3.0-or-later
# Tuple order: zh, en.
# Resolve names through the same translations as the settings combo at display time.
INTERFACE_PALETTE_NAMES = {
    'teaching_interface_graphite': 'color_scheme_graphite_teal',
    'teaching_interface_slate': 'color_scheme_slate_blue',
    'teaching_interface_warm': 'color_scheme_warm_indigo',
    'teaching_interface_classic': 'color_scheme_classic',
}

INTERFACE_COPY = {
    "teaching_interface_title": (
        "界面与设置",
        "Interface and settings",
    ),
    "teaching_interface_layout_title": (
        "布局、主题与不透明度",
        "Layout, themes and opacity",
    ),
    "teaching_interface_monitor_title": (
        "显示器与计时音量",
        "Monitor and timer volume",
    ),
    "teaching_interface_lifecycle_title": (
        "暂停、托盘与退出",
        "Pause, tray and exit",
    ),
    "teaching_interface_system_title": (
        "更新与自启动说明",
        "Updates and autostart explained",
    ),
    "teaching_interface_intro": (
        "设置分为四组、16 页：左上角三横线控制导航栏，宽屏收起为图标窄栏，窄屏点击后展开菜单；教学会直达相关页。本章只改变练习设置，依次操作方向、折叠、主题、四套配色和不透明度。",
        "Settings has 16 pages in four groups. The top-left menu button collapses the sidebar to icons on wide screens and opens a drawer on narrow screens. The tutorial opens each page for you. Try changing the orientation, collapsing the toolbar, switching themes, testing four color schemes and adjusting opacity. Only practice settings change.",
    ),
    "teaching_interface_landscape": (
        "选择让工具栏水平排列的方向按钮，确认工具栏实际改为水平排列。",
        "Select the direction button that arranges the toolbar horizontally, and check that the layout changes.",
    ),
    "teaching_interface_portrait": (
        "选择让工具栏垂直排列的方向按钮，确认工具栏实际改回垂直排列。",
        "Select the direction button that arranges the toolbar vertically, and check that the layout changes back.",
    ),
    "teaching_interface_collapse": (
        "点击LOGO收起工具栏；LOGO仍保留。",
        "Click the logo to hide the toolbar. The logo stays visible.",
    ),
    "teaching_interface_expand": (
        "再次点击LOGO，重新展开工具栏。",
        "Click the logo again to show the toolbar.",
    ),
    "teaching_interface_dark": (
        "点击主题按钮，实际切换为深色主题。",
        "Click the theme button to switch to the dark theme.",
    ),
    "teaching_interface_light": (
        "再次点击主题按钮，切换回浅色主题。",
        "Click the theme button again to return to the light theme.",
    ),
    "teaching_interface_graphite": (
        "在界面配色中选择“{palette_name}”，观察按钮与面板的实际颜色。",
        "Select “{palette_name}” in UI color scheme and observe the buttons and panels.",
    ),
    "teaching_interface_slate": (
        "在界面配色中选择“{palette_name}”，确认颜色已变化。",
        "Select “{palette_name}” in UI color scheme and check that the colors change.",
    ),
    "teaching_interface_warm": (
        "在界面配色中选择“{palette_name}”，确认颜色已变化。",
        "Select “{palette_name}” in UI color scheme and check that the colors change.",
    ),
    "teaching_interface_classic": (
        "在界面配色中选择“{palette_name}”；现在四套配色都已实际选择过。",
        "Select “{palette_name}” in UI color scheme. You have now selected all four schemes.",
    ),
    "teaching_interface_opacity": (
        "调低界面不透明度，观察主面板背景变淡；图标、文字和画布墨迹保持清晰。",
        "Lower the UI opacity and watch the main panel background fade. Icons, text and canvas ink stay clear.",
    ),
    "teaching_interface_monitor_intro": (
        "显示器选项只移动本应用窗口。多屏时实际选择已连接的显示器；单屏时查看说明。",
        "Monitor selection moves only this app’s windows. Select a connected monitor on multiple displays, or read the single-display explanation.",
    ),
    "teaching_interface_single_monitor": (
        "当前只有一个显示器。本章无需切屏；以后接入第二屏后，可在显示器列表选择它。",
        "Only one monitor is connected. No display switch is needed. After connecting another, select it from the monitor list.",
    ),
    "teaching_interface_select_monitor": (
        "在显示器列表选择一个已连接的具体显示器，不选自动或不可用项。配置仅保存到私有练习。",
        "Choose a specific connected monitor, not Auto or Unavailable. Save the choice only in private practice.",
    ),
    "teaching_interface_volume": (
        "拖动计时响铃音量滑块，改变应用内音量并保存到私有配置。系统音量不会改变。",
        "Move the timer alarm volume slider to change app volume and save it in private settings. System volume stays unchanged.",
    ),
    "teaching_interface_lifecycle_intro": (
        "本章用教学控制条实际暂停和恢复练习，然后说明托盘与退出。练习中不退出应用。",
        "Pause and resume practice with the tutorial controls, then read about tray and exit. Do not quit the app during practice.",
    ),
    "teaching_interface_pause_resume": (
        "点击教学控制条的暂停，再点击继续；恢复成功后才进入下一步。",
        "Click Pause on the tutorial controls, then Resume. Continue only after practice really resumes.",
    ),
    "teaching_interface_tray": (
        "普通使用时，关闭界面或按F12会收起到托盘；托盘的显示界面可恢复窗口。本练习只阅读说明。",
        "In normal use, closing the UI or pressing F12 hides it to the tray; Show window restores it. Read this explanation during practice.",
    ),
    "teaching_interface_exit": (
        "普通模式的真正退出在托盘菜单。教学中的停止只结束练习并恢复原工作；当前步骤不要点击退出。",
        "Quit in the tray menu exits normal use. Stop tutorial ends only practice and restores your work; do not quit at this step.",
    ),
    "teaching_interface_system_intro": (
        "更新和自启动本章只讲解。练习不会检查网络、下载、安装、重启或写入系统启动设置。",
        "This chapter only explains updates and autostart. Practice does not check the network, download, install, restart or write startup settings.",
    ),
    "teaching_interface_update": (
        "普通设置页可选择更新通道、检查版本，再确认下载与安装。练习中只认识这些入口，不点击更新按钮。",
        "Normal Settings lets you choose an update channel, check versions and confirm download and installation. Identify these controls without clicking update in practice.",
    ),
    "teaching_interface_autostart": (
        "随系统启动控制下次登录时是否自动打开应用。此设置属于真实系统；本练习只解释，不修改它。",
        "Start with system controls whether the app opens at your next login. It is a real system setting; this practice explains it without changing it.",
    ),
    "teaching_interface_done": (
        "本章已完成。私有设置不会回写原工作；继续学习或结束练习。",
        "This chapter is complete. Private settings do not overwrite your work. Continue learning or end practice.",
    ),
}
