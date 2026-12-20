# SPDX-License-Identifier: GPL-3.0-or-later
"""Display copy only. Product identifiers and user-specified filenames stay intact."""
COPY = {
    'close': ('关闭', 'Close'),
    'guard_icon': ('教学软件图标', 'Teaching app icon'),
    'guard_enable': ('启用', 'Enable'),
    'guard_conflict': ('启用冲突处理', 'Handle conflicts'),
    'guard_auto': ('自动结束对应进程', 'Automatically end matching processes'),
    'guard_title': ('进程查杀', 'End conflicting processes'),
    'guard_hint': ('勾选后自动结束对应进程，并打开本软件白板。全部默认关闭。', 'Selected processes are ended automatically and the whiteboard opens. All options are off by default.'),
    'guard_custom': ('自定义进程名', 'Custom process names'),
    'guard_warning': (
        '警告：启用后会强制结束当前用户会话中所有同名进程，未保存的内容可能丢失。请核对任务管理器中的 .exe 名称；系统进程、本程序和 PowerPoint 不允许添加。新增项默认关闭。',
        'Warning: All processes with this name in your session will be forced to close. Unsaved work may be lost. Check the .exe name in Task Manager. System processes, this app and PowerPoint are excluded. New entries are off by default.'),
    'guard_example': ('例如 ClassroomBoard.exe', 'e.g. ClassroomBoard.exe'),
    'guard_filename': ('自定义进程名（含 .exe）', 'Process name including .exe'),
    'guard_add': ('添加', 'Add'),
    'guard_annotation': ('鸿合屏幕书写结束后改为批注', 'Switch to annotation when HiteAnnotation closes'),
    'guard_mode': ('鸿合屏幕书写处理后模式', 'Mode after HiteAnnotation closes'),
    'guard_confirm': ('启用自定义进程查杀', 'Enable automatic process termination'),
    'guard_scope': ('将持续强制结束当前用户会话中所有同名进程：', 'All processes with this name in your session will be forcibly closed whenever they run:'),
    'guard_loss': ('这些程序未保存的内容可能永久丢失，也可能影响其他软件。确认名称无误后再启用；取消可保持关闭。', 'Unsaved work may be lost permanently. Other apps may be affected. Check the name before enabling, or cancel to leave it off.'),
    'guard_accept': ('确认风险并启用', 'Accept risk and enable'),
    'guard_remove': ('移除', 'Remove'),
    'guard_remove_custom': ('移除自定义进程', 'Remove custom entry'),
    'guard_added': ('已添加，当前关闭。核对名称后勾选启用。', 'Added but off. Check the name before enabling.'),
    'guard_invalid': ('请输入单个完整 .exe 名称，不要填写路径、通配符或命令参数。', 'Enter one .exe filename without a path, wildcards or arguments.'),
    'guard_protected': ('此名称受保护，不能添加：系统进程、本程序、Python 或 PowerPoint。', 'Protected names cannot be added: system processes, this app, Python or PowerPoint.'),
    'guard_builtin': ('此进程已包含在内置列表中，请使用对应开关。', 'Use the existing switch for this built-in entry.'),
    'guard_duplicate': ('此进程名已经添加。', 'Process name already added.'),
    'guard_limit': ('最多添加 32 个自定义进程，请先移除不再使用的条目。', 'Limit: 32 entries. Remove an unused entry first.'),
}

SOURCE_KEYS = {row[0]: key for key, row in COPY.items()}
SOURCE_KEYS['取消'] = 'cancel'
