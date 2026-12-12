# SPDX-License-Identifier: GPL-3.0-or-later
"""The public automation allowlist. No user-selected Python members or code."""
from copy import deepcopy
import math
import re


def boolean(name="value", label="是否开启"):
    return {"name": name, "label": label, "type": "boolean", "default": True}


def integer(low, high, default, name="value", label="数值"):
    return {"name": name, "label": label, "type": "integer", "minimum": low,
            "maximum": high, "default": default}


def number(low, high, default, name="value", label="数值", step=.1, decimals=2):
    return {"name": name, "label": label, "type": "number", "minimum": low,
            "maximum": high, "default": default, "step": step, "decimals": decimals}


def choices(items, name="value", label="选择"):
    options = [{"value": key, "label": text} for key, text in items]
    return {"name": name, "label": label, "type": "enum", "options": options, "default": options[0]["value"]}


def color():
    return {"name": "value", "label": "颜色", "type": "color", "default": "#e53935"}


TOOLS = [("PEN", "画笔"), ("MARKER", "荧光笔"), ("ERASER", "橡皮"), ("SELECT", "选择"),
         ("TEXT", "文字"), ("SHAPE", "图形"), ("LASER", "激光笔")]
STYLES = list(zip("pen fountain brush calligraphy pencil crayon chalk neon dashed rainbow arrow".split(),
                  "圆珠笔 钢笔 毛笔 书法笔 铅笔 蜡笔 粉笔 霓虹笔 虚线笔 彩虹笔 箭头笔".split()))
SIDES = [("left", "左侧"), ("right", "右侧")]
MATERIALS = [("frost", "毛玻璃"), ("mica", "云母"), ("liquid", "液态玻璃")]
BACKGROUNDS = list(zip("none horizontal vertical four_line pinyin basketball football staff".split(),
                       "无背景 横线 竖线 四线三格 拼音格 篮球场 足球场 五线谱".split()))
SOLIDS = [("prism", "棱柱（四边可作长方体）"), ("pyramid", "棱锥"),
          ("cylinder", "圆柱"), ("cone", "圆锥")]


def action(key, label, *fields, state=None, note=""):
    return {"id": key, "label": label, "fields": list(fields), "state": state, "note": note}


ACTIONS = [
    action("app.visible", "主界面 · 显示或隐藏", boolean(), state="app.visible"),
    action("app.collapsed", "主界面 · 折叠或展开", boolean(), state="app.collapsed"),
    action("canvas.drawing", "画布 · 书写或鼠标模式", boolean(), state="canvas.drawing"),
    action("canvas.whiteboard", "画布 · 进入或退出白板", boolean(), state="canvas.whiteboard"),
    action("canvas.infinite", "白板 · 无限画布", boolean(), state="canvas.infinite"),
    action("canvas.background", "白板 · 背景模板", choices(BACKGROUNDS), state="canvas.background"),
    action("canvas.board_style", "白板 · 黑板或白板", choices([("WHITE", "白板"), ("BLACK", "黑板")]), state="canvas.board_style"),
    action("tool.select", "工具 · 切换工具", choices(TOOLS), state="tool.current"),
    action("pen.style", "画笔 · 笔形", choices(STYLES), state="pen.style"),
    action("pen.color", "画笔 · 颜色", color(), state="pen.color"),
    action("pen.width", "画笔 · 粗细", integer(1, 40, 4), state="pen.width"),
    action("pen.speed_width", "画笔 · 随速度改变粗细", boolean(), state="pen.speed_width"),
    action("pen.calligraphy_angle", "画笔 · 书法笔角度", integer(0, 180, 45), state="pen.calligraphy_angle"),
    action("marker.color", "荧光笔 · 颜色", color(), state="marker.color"),
    action("marker.width", "荧光笔 · 粗细", integer(1, 80, 20), state="marker.width"),
    action("marker.opacity", "荧光笔 · 不透明度", integer(10, 90, 40), state="marker.opacity"),
    action("laser.color", "激光笔 · 颜色", color(), state="laser.color"),
    action("laser.width", "激光笔 · 粗细", integer(6, 40, 10), state="laser.width"),
    action("eraser.type", "橡皮 · 擦除方式", choices([("CIRCLE", "按区域擦除"), ("STROKE", "整笔擦除")]), state="eraser.type"),
    action("eraser.size", "橡皮 · 大小", integer(1, 200, 40), state="eraser.size"),
    action("palm.enabled", "手掌擦 · 开关", boolean(), state="palm.enabled"),
    action("palm.area", "手掌擦 · 感应面积", choices([("small", "小"), ("medium", "中"), ("large", "大")]), state="palm.area"),
    action("palm.sensitivity", "手掌擦 · 灵敏度", choices([("low", "低"), ("medium", "中"), ("high", "高")]), state="palm.sensitivity"),
    action("input.multitouch", "书写 · 多指书写", boolean(), state="input.multitouch"),
    action("input.smart_shapes", "书写 · 智能图形", boolean(), state="input.smart_shapes"),
    action("history.undo", "笔迹 · 撤销"), action("history.redo", "笔迹 · 重做"),
    action("page.new", "白板 · 新建页面"), action("page.copy", "白板 · 复制当前页"),
    action("page.previous", "白板 · 上一页"), action("page.next", "白板 · 下一页"),
    action("page.go", "白板 · 跳到指定页", integer(1, 10000, 1, label="页码")),
    action("ppt.next", "PPT · 下一步或下一页", note="发送到当前已连接的放映，执行结果以状态变化为准。"),
    action("ppt.previous", "PPT · 上一步或上一页", note="发送到当前已连接的放映，执行结果以状态变化为准。"),
    action("timer.running", "计时器 · 开始或暂停", boolean(), state="timer.running"),
    action("timer.mode", "计时器 · 计时方式", choices([("UP", "正计时"), ("DOWN", "倒计时")]), state="timer.mode"),
    action("timer.target", "计时器 · 设置倒计时", integer(1, 5999, 300, label="秒数"), state="timer.target"),
    action("timer.reset", "计时器 · 复位"),
    action("timer.volume", "计时器 · 提示音音量", integer(0, 100, 60), state="timer.volume"),
    action("ui.theme", "外观 · 明暗主题", choices([("light", "浅色"), ("dark", "深色")]), state="ui.theme"),
    action("ui.color_scheme", "外观 · 配色", choices([("classic", "经典"), ("graphite_teal", "石墨青"), ("slate_blue", "岩蓝"), ("warm_indigo", "暖靛")]), state="ui.color_scheme"),
    action("ui.orientation", "外观 · 主面板方向", choices([("portrait", "竖向"), ("landscape", "横向")]), state="ui.orientation"),
    action("ui.opacity", "外观 · 主面板不透明度", integer(20, 100, 90), state="ui.opacity"),
    action("ui.radius", "外观 · 圆角", integer(0, 24, 12), state="ui.radius"),
    action("ui.scale", "外观 · 界面缩放", choices([(100, "100%"), (125, "125%"), (150, "150%"), (175, "175%"), (200, "200%")]), state="ui.scale"),
    action("ui.animations", "外观 · 子菜单动画", boolean(), state="ui.animations"),
    action("ui.material", "外观 · 背景材质", choices(MATERIALS), state="ui.material"),
    action("classroom.apply", "课堂 · 应用配置档案", integer(1, 3, 1, label="档案序号")),
    action("classroom.undo", "课堂 · 恢复应用档案前的设置"),
    action("document.autosave", "文档 · 自动保存间隔", integer(5, 86400, 60, label="秒数"), state="document.autosave"),
    action("document.preserve_images", "文档 · 擦除时保留原图", boolean(), state="document.preserve_images"),
    action("document.auto_pen", "白板 · 翻页后自动回到画笔", boolean(), state="document.auto_pen"),
    action("document.copy_placement", "白板 · 复制页面插入位置", choices([("after", "当前页之后"), ("before", "当前页之前"), ("first", "第一页"), ("last", "最后一页")]), state="document.copy_placement"),
    action("ocr.enabled", "手写识别 · 开关", boolean(), state="ocr.enabled", note="开启前须先安装并验证识别组件。"),
    action("ocr.automatic", "手写识别 · 停笔后自动识别", boolean(), state="ocr.automatic"),
    action("ocr.output", "手写识别 · 笔迹处理", choices([("add", "保留笔迹并添加文字"), ("replace", "替换识别到的笔迹")]), state="ocr.output"),
    action("ocr.delay", "手写识别 · 停笔等待", integer(500, 5000, 1200, label="毫秒"), state="ocr.delay"),
    action("dual.enabled", "双人白板 · 开启或关闭", boolean(), state="dual.enabled"),
    action("dual.tool", "双人白板 · 一侧工具", choices(SIDES, "side", "哪一侧"), choices([(key.lower(), label) for key, label in TOOLS])),
    action("dual.color", "双人白板 · 一侧笔色", choices(SIDES, "side", "哪一侧"), color()),
    action("dual.width", "双人白板 · 一侧笔宽", choices(SIDES, "side", "哪一侧"), integer(1, 40, 4)),
    action("dual.undo", "双人白板 · 一侧撤销", choices(SIDES, "side", "哪一侧")),
    action("dual.redo", "双人白板 · 一侧重做", choices(SIDES, "side", "哪一侧")),
    action("geometry.open", "立体几何 · 打开"),
    action("geometry.solid", "立体几何 · 切换几何体", choices(SOLIDS), integer(3, 12, 4, "sides", "棱柱或棱锥边数")),
    action("geometry.highlight", "立体几何 · 高亮部分", choices([("none", "无"), ("edges", "棱"), ("vertices", "顶点"), ("faces", "面")])),
    action("geometry.section", "立体几何 · 目标截面形状", choices(
        [("none", "不切割"), ("triangle", "三角形（不限类型）"),
         ("triangle_equilateral", "等边三角形"), ("triangle_isosceles", "等腰三角形"),
         ("triangle_right", "直角三角形"), ("triangle_isosceles_right", "等腰直角三角形"),
         ("triangle_acute", "锐角三角形"), ("triangle_obtuse", "钝角三角形"),
         ("square", "正方形"), ("rectangle", "长方形"),
         ("trapezoid", "梯形"), ("parallelogram", "平行四边形"), ("rhombus", "菱形")]+
        [("polygon_"+str(n), str(n)+"边形") for n in range(4,15)]+
        [("circle", "圆"), ("ellipse", "完整椭圆"), ("curved_region", "曲边图形")], label="目标形状"),
        note="按当前几何体和尺寸验证切面；不可切出的形状会返回不可用。"),
    action("geometry.reset", "立体几何 · 重置视角"),
    action("geometry.visible", "立体几何 · 显示或隐藏", boolean()),
    action("geometry.tab", "立体几何 · 几何体或小方块", choices([("solid", "几何体"), ("cubes", "小方块")]), state="geometry.tab"),
    action("geometry.dimensions", "立体几何 · 尺寸", number(.3, 5, 2, "width", "宽度 / 直径"),
           number(.3, 5, 2, "depth", "深度（圆柱、圆锥不使用）"), number(.3, 5, 2, "height", "高度")),
    action("geometry.section_position", "立体几何 · 保持形状移动截面", number(0, 100, 50, label="可移动范围内的位置（%）", decimals=1),
           state="geometry.section_position", note="先选择目标截面形状。不能移动的切面会明确提示未执行。"),
    action("geometry.view", "立体几何 · 正视、右视或俯视", choices([("front", "正视"), ("side", "右视"), ("top", "俯视")])),
    action("geometry.zoom", "立体几何 · 缩放", integer(25, 400, 100, label="缩放（%）"), state="geometry.zoom"),
    action("geometry.rotation", "立体几何 · 旋转角度", number(-360, 360, -32, "yaw", "水平角度"), number(-85, 85, 24, "elevation", "俯仰角度")),
    action("geometry.pan", "立体几何 · 平移", number(-8, 8, 0, "x", "水平位置"), number(-8, 8, 0, "y", "垂直位置")),
    action("geometry.drag_mode", "立体几何 · 拖动方式", choices([("rotate", "旋转"), ("move", "移动")]), state="geometry.drag_mode"),
    action("cubes.generate", "小方块 · 按数量重新摆放", integer(1, 216, 10, label="数量"), note="替换当前摆放，可用“小方块 · 撤销摆放”恢复。"),
    action("cubes.cell", "小方块 · 放置或移除一个方块", integer(1, 6, 1, "x", "第几列"),
           integer(1, 6, 1, "y", "第几排"), integer(1, 6, 1, "z", "第几层"), boolean("occupied", "放置（取消勾选为移除）"),
           note="方块必须有下层支撑，上方有方块时不能移除。同一位置重复放置不会移除。"),
    action("cubes.layer", "小方块 · 编辑层", integer(1, 6, 1, label="层数"), state="cubes.layer"),
    action("cubes.show_views", "小方块 · 显示三视图", boolean(), state="cubes.show_views"),
    action("cubes.show_count", "小方块 · 揭示数量", boolean(), state="cubes.show_count"),
    action("cubes.undo", "小方块 · 撤销摆放"), action("cubes.redo", "小方块 · 重做摆放"),
]

# Explicit per-side subset: shared appearance, global integrations and file I/O
# cannot accidentally become per-student actions when their catalog grows.
SIDE_ACTIONS = (
    "pen.style", "pen.speed_width", "pen.calligraphy_angle", "marker.color", "marker.width", "marker.opacity",
    "laser.color", "laser.width", "eraser.type", "eraser.size", "canvas.board_style", "canvas.background",
    "canvas.infinite", "input.multitouch", "input.smart_shapes", "document.auto_pen", "document.copy_placement",
)
for source in tuple(ACTIONS):
    if source["id"] in SIDE_ACTIONS or source["id"].startswith("page."):
        ACTIONS.append(action("dual." + source["id"], "双人白板 · 一侧" + source["label"],
                              choices(SIDES, "side", "哪一侧"), *deepcopy(source["fields"])))

STATES = []
for item in ACTIONS:
    if item["state"]:
        field = deepcopy(item["fields"][-1])
        field.update(id=item["state"], label=item["label"])
        field.pop("name", None)
        STATES.append(field)
for key, label, kind in [
    ("app.connected", "软件已连接", "boolean"), ("app.busy", "正在书写或操作", "boolean"),
    ("classroom.locked", "课堂保护已锁定", "boolean"), ("document.dirty", "文档有未保存修改", "boolean"),
    ("page.current", "当前白板页码", "integer"), ("page.count", "白板页数", "integer"),
    ("history.can_undo", "可以撤销", "boolean"), ("history.can_redo", "可以重做", "boolean"),
    ("ink.segments", "当前页面笔迹段数", "integer"), ("ink.shapes", "当前页面图形数", "integer"),
    ("ink.texts", "当前页面文字块数", "integer"), ("ink.images", "当前页面图片数", "integer"),
    ("selection.count", "选中对象数", "integer"), ("ppt.active", "PPT 放映已连接", "boolean"),
    ("ppt.page", "PPT 当前页码", "integer"), ("ppt.pages", "PPT 总页数", "integer"),
    ("ppt.click", "PPT 当前动画步数", "integer"), ("ppt.clicks", "PPT 总动画步数", "integer"),
    ("timer.seconds", "计时器当前秒数", "integer"), ("timer.alerting", "计时器已到时", "boolean"),
    ("ocr.ready", "手写识别组件可用", "boolean"), ("geometry.visible", "立体几何窗口已显示", "boolean"),
    ("geometry.solid", "立体几何当前几何体", "string"), ("geometry.highlight", "立体几何当前高亮", "string"),
    ("geometry.section", "立体几何当前截面形状", "string"), ("geometry.cubes", "立体几何小方块数", "integer"),
    ("geometry.sides", "立体几何底面边数", "integer"),
    ("geometry.width", "立体几何宽度 / 直径", "number"), ("geometry.depth", "立体几何深度", "number"),
    ("geometry.height", "立体几何高度", "number"), ("geometry.edges", "立体几何棱数", "integer"),
    ("geometry.vertices", "立体几何顶点数", "integer"), ("geometry.faces", "立体几何面数", "integer"),
    ("geometry.section_movable", "立体几何截面可移动", "boolean"),
    ("geometry.yaw", "立体几何水平角度", "number"), ("geometry.elevation", "立体几何俯仰角度", "number"),
    ("geometry.pan_x", "立体几何水平位置", "number"), ("geometry.pan_y", "立体几何垂直位置", "number"),
    ("cubes.can_undo", "小方块可撤销摆放", "boolean"), ("cubes.can_redo", "小方块可重做摆放", "boolean"),
    ("cubes.front_cells", "小方块正视图格数", "integer"), ("cubes.side_cells", "小方块右视图格数", "integer"),
    ("cubes.top_cells", "小方块俯视图格数", "integer"),
]:
    STATES.append({"id": key, "label": label, "type": kind})
for side, text in SIDES:
    for key, label, kind in [("tool", "工具", "string"), ("color", "颜色", "color"),
                             ("width", "笔宽", "integer"), ("strokes", "笔迹数", "integer")]:
        STATES.append({"id": "dual." + side + "." + key, "label": "双人白板 · " + text + label, "type": kind})
    for source in tuple(STATES):
        if source["id"] in SIDE_ACTIONS or source["id"] in (
            "page.current", "page.count", "history.can_undo", "history.can_redo", "ink.segments", "ink.shapes",
            "ink.texts", "ink.images", "selection.count", "document.dirty", "app.busy"):
            item = deepcopy(source)
            item.update(id="dual." + side + "." + source["id"], label="双人白板 · " + text + source["label"])
            STATES.append(item)

ACTION_BY_ID = {item["id"]: item for item in ACTIONS}
STATE_BY_ID = {item["id"]: item for item in STATES}


def validate_arguments(action_id, arguments):
    definition = ACTION_BY_ID.get(action_id)
    if definition is None or not isinstance(arguments, dict):
        raise ValueError("unsupported_action")
    if set(arguments) != {field["name"] for field in definition["fields"]}:
        raise ValueError("invalid_arguments")
    result = {}
    for field in definition["fields"]:
        value, kind = arguments[field["name"]], field["type"]
        valid = False
        if kind == "boolean":
            valid = type(value) is bool
        elif kind == "integer":
            valid = type(value) is int and field["minimum"] <= value <= field["maximum"]
        elif kind == "number":
            valid = type(value) in (int, float) and field["minimum"] <= value <= field["maximum"] and math.isfinite(value)
            if valid:
                rounded = round(value, field["decimals"])
                valid = abs(value - rounded) < 1e-9
                value = rounded
        elif kind == "enum":
            valid = any(type(value) is type(option["value"]) and value == option["value"] for option in field["options"])
        elif kind == "color":
            valid = isinstance(value, str) and re.fullmatch(r"#[a-fA-F0-9]{6}", value) is not None
            value = value.lower() if valid else value
        if not valid:
            raise ValueError("invalid_arguments")
        result[field["name"]] = value
    return result


def catalog():
    return {"protocol": 1, "actions": deepcopy(ACTIONS), "states": deepcopy(STATES),
        "excluded": ["任意代码、命令和属性写入", "删除页面、清空文档和覆盖文件", "退出应用和结束第三方进程",
                     "读取笔迹内容、文件路径、名单、密码和配对密钥", "绕过课堂保护或教学隔离"]}
