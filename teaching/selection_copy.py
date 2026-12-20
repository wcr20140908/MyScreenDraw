# SPDX-License-Identifier: GPL-3.0-or-later
"""C04 text only, tuple order: zh, en."""

SELECTION_COPY = {
    'teaching_group_editing': ('编辑与页面', 'Editing and pages'),
    'teaching_c04_title': ('选择与编辑', 'Selection and editing'),
    'teaching_c04_select_move_title': ('选取并移动对象', 'Select and move objects'),
    'teaching_c04_transform_title': ('缩放与旋转控制柄', 'Scale and rotate handles'),
    'teaching_c04_copy_delete_title': ('框选、复制与删除', 'Box select, copy and delete'),
}

_STEP_TEXT = {
    'intro': (
        ('开始独立编辑练习', 'Start independent editing practice'),
        ('本章使用独立样例练习选择与编辑，原工作不会改变。点击“下一步”开始；跳过不计完成，退出教学可回到原工作。',
         'Practice selection and editing with separate samples; your original work stays protected. Select “Next step” to begin; skipping is not completion, and “Exit tutorial” returns to your work.')),
    'tool': (
        ('切到框选工具', 'Switch to Select'),
        ('点击工具栏“框选”，实际切换到选择工具。这里只选择工具，选中样例要在下一步单独操作。',
         'Select “Select” on the toolbar to change the active tool. This chooses the tool; selecting a sample is a separate next action.')),
    'select': (
        ('单击选中样例', 'Click to select the sample'),
        ('在样例笔迹上单击并抬起，出现选中框后才算完成。此步先不要拖动；点击空白或已选对象不会完成新的选择。',
         'Click the sample stroke and release to show its selection box. Do not drag yet; blank clicks or selecting the same object again do not complete a new selection.')),
    'move': (
        ('拖动并提交移动', 'Drag and commit a move'),
        ('按住选中框内部，把样例拖到新位置，再抬起。原地点击或拖回原位不会完成移动。',
         'Press inside the selection box, drag the sample to a new location and release. A click without movement or dragging back to the starting point does not complete the move.')),
    'handles': (
        ('认识两个控制柄', 'Find the two handles'),
        ('右下角控制柄用于缩放，选中框上方控制柄用于旋转。先观察位置，点击“下一步”后再分别拖动。',
         'The lower right handle scales; the handle above the box rotates. Find both, then select “Next step” before dragging each one.')),
    'scale': (
        ('拖动右下角缩放柄', 'Drag the lower right scale handle'),
        ('按住右下角控制柄，改变样例大小后抬起。需要实际大小变化；点击不动或拖回原大小不会完成。',
         'Press the lower right handle, change the sample size and release. The size must actually change; no movement or returning to the original size does not complete this step.')),
    'rotate': (
        ('拖动上方旋转柄', 'Drag the upper rotation handle'),
        ('按住选中框上方控制柄，绕对象中心转动，再抬起。最终方向需要改变；转回原方向不会完成。',
         'Press the handle above the selection box, turn around the object center and release. The final direction must change; returning to the original angle does not complete this step.')),
    'box': (
        ('从空白框选两个样例', 'Box select both samples'),
        ('从样例左上方空白开始，拖出包含两个矩形的选框，再抬起。必须框选到两个样例；单击一个或空框不算完成。当前矩形框选支持笔迹、文字、图形和图片；本步只需框选两个矩形。',
         'Start in blank space above and left, draw a selection box around both rectangles and release. Both must be box selected; one click or an empty box is not enough. Box selection supports strokes, text, shapes and images; this step requires only the two rectangles.')),
    'copy': (
        ('复制选中的两个样例', 'Copy both selected samples'),
        ('点击选中面板的“复”（复制），生成两个新副本。软件会自动选中副本；原件仍保留，位置会按可用空间安排。',
         'Select “Copy” on the selection panel to create two new copies. The copies become selected, the originals stay, and their placement follows the available space.')),
    'delete': (
        ('删除自动选中的副本', 'Delete the selected copies'),
        ('保持副本选中，点击“删”（删除），实际移除两个副本。两个原图形应继续保留；这次删除可以撤销。',
         'Keep the copies selected and select “Del” to remove both. The two original shapes stay, and this deletion can be undone.')),
    'undo': (
        ('撤销删除并恢复副本', 'Undo deletion to restore copies'),
        ('点击“撤销”，恢复刚删除的两个副本。这里只恢复内容，不要求重新选中副本；空历史或没有内容变化不算完成。',
         'Select “Undo” to restore the two deleted copies. Restoring content is enough; no reselection is required, and empty history or unchanged content does not complete this step.')),
    'done': (
        ('确认本章完成', 'Confirm chapter completion'),
        ('完成本章必做操作后，点击“下一步”确认。可在教学中心换章，或点击“退出教学”回原工作；跳过不计完成。',
         'After the required actions, select “Next step” to confirm. Change chapters in the tutorial center or select “Exit tutorial” to return to your work; skipping is not completion.')),
}

for _chapter, _steps in {
    'select_move': ('intro', 'tool', 'select', 'move', 'done'),
    'transform': ('intro', 'tool', 'select', 'handles', 'scale', 'rotate', 'done'),
    'copy_delete': ('intro', 'tool', 'box', 'copy', 'delete', 'undo', 'done'),
}.items():
    for _step in _steps:
        _title, _body = _STEP_TEXT[_step]
        SELECTION_COPY['teaching_c04_' + _chapter + '_' + _step + '_title'] = _title
        SELECTION_COPY['teaching_c04_' + _chapter + '_' + _step + '_body'] = _body

del _chapter, _steps, _step, _title, _body
