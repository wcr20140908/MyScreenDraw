// SPDX-License-Identifier: GPL-3.0-or-later
using System.Globalization;
using System.Text.Json;

namespace MyScreenDraw.Automation;

/// <summary>Presentation only: saved action IDs, argument names and values stay unchanged.</summary>
public static class EditorText
{
    private static string BaseKey(string key) => key.StartsWith("dual.left.") ? key[10..] :
        key.StartsWith("dual.right.") ? key[11..] : key.StartsWith("dual.") && key != "dual.enabled" ? key[5..] : key;

    public static string Group(string id) => id.Split('.')[0] switch
    {
        "app" => "主界面与连接", "canvas" or "page" or "history" or "ink" or "selection" or "document" => "白板与页面",
        "tool" or "pen" or "marker" or "laser" or "eraser" or "palm" or "input" => "画笔与擦除",
        "ppt" => "PPT 放映", "timer" => "计时器", "ui" => "外观",
        "dual" => "双人白板", "geometry" or "cubes" => "立体几何与小方块",
        "ocr" => "手写识别", "classroom" => "课堂设置", _ => "其他"
    };

    public static string ActionLabel(ActionDefinition action) => action.Label.Replace("一侧", "指定一侧的");

    public static string ActionHint(string id) => id switch
    {
        "timer.target" => "这里只设置时长。要立即开始，请在后面再添加“开始计时”行动。",
        "cubes.cell" => "列、排、层从 1 开始。放置需要下面有方块支撑；移除前要先拿走上面的方块。",
        _ when id.StartsWith("dual.") && id != "dual.enabled" => "先开启双人白板，再选左侧或右侧。只改变这一侧，另一位学生的白板不受影响。",
        _ when id.StartsWith("page.") => "操作的是普通白板页面。PPT 翻页请选 PPT 分类；两位学生的页面请选双人白板分类。",
        _ when id.StartsWith("ppt.") => "请先让 PowerPoint 进入放映。下一步可能播放当前页动画，不一定立即翻到下一页。",
        _ => ""
    };

    public static string SearchText(string id, string label) => label + " " + id + " " + Group(id) +
        (id.Contains("color") ? " 红笔 蓝笔 笔色 颜色" : "") +
        (id.Contains("page") || id.StartsWith("ppt.") ? " 翻页 页面" : "") +
        (id.Contains("timer") ? " 倒计时 分钟 秒 暂停 开始" : "") +
        (id.StartsWith("dual.") ? " 左侧 右侧 学生 双人" : "");

    public static (string Yes, string No) BooleanLabels(string id, string field = "value", bool action = false)
    {
        if (id == "cubes.cell" && field == "occupied") return ("放置方块", "移除方块");
        return BaseKey(id) switch
        {
            "app.visible" => ("显示主界面", "隐藏主界面"),
            "app.collapsed" => ("折叠工具栏", "展开工具栏"),
            "canvas.drawing" => ("书写模式", "鼠标模式"),
            "canvas.whiteboard" => action ? ("进入白板", "退出白板") : ("白板模式", "非白板模式"),
            "timer.running" => action ? ("开始 / 继续计时", "暂停计时") : ("正在计时", "未在计时"),
            "app.connected" => ("已连接", "未连接"), "app.busy" => ("有人正在操作", "当前空闲"),
            "classroom.locked" => ("保护已锁定", "保护未锁定"),
            "document.dirty" => ("有未保存修改", "没有未保存修改"),
            "history.can_undo" or "cubes.can_undo" => ("可以撤销", "不能撤销"),
            "history.can_redo" or "cubes.can_redo" => ("可以重做", "不能重做"),
            "ppt.active" => ("已检测到放映", "未检测到放映"), "timer.alerting" => ("正在报时", "当前未报时"),
            "ocr.ready" => ("组件可用", "组件不可用"), "geometry.visible" => ("显示几何窗口", "隐藏几何窗口"),
            "geometry.section_movable" => ("截面可以移动", "截面不能移动"),
            "cubes.show_views" => ("显示三视图", "隐藏三视图"), "cubes.show_count" => ("显示方块数量", "隐藏方块数量"),
            "document.preserve_images" => ("擦除时保留图片", "擦除时允许擦掉图片"),
            _ => ("开启", "关闭")
        };
    }

    public static string StateLabel(Field field)
    {
        var key = BaseKey(field.Id);
        var label = key switch
        {
            "app.connected" => "与 MyScreenDraw 的连接", "app.visible" => "主界面显示情况",
            "app.collapsed" => "工具栏展开情况", "canvas.drawing" => "书写 / 鼠标模式",
            "canvas.whiteboard" => "是否处于白板", "timer.running" => "计时器运行情况",
            "ppt.active" => "PPT 放映情况", "timer.alerting" => "计时器是否到时",
            _ => field.Label
        };
        if (label != field.Label && field.Id.StartsWith("dual.left.")) label = "双人白板 · 左侧 · " + label;
        if (label != field.Label && field.Id.StartsWith("dual.right.")) label = "双人白板 · 右侧 · " + label;
        return label;
    }

    public static Field StateInput(CapabilityCatalog catalog, Field field)
    {
        if (field.Type != "string") return field;
        var key = BaseKey(field.Id);
        var action = key == "tool" ? "dual.tool" : key;
        var source = catalog.Actions.FirstOrDefault(a => a.Id == action)?.Fields.FirstOrDefault(f => f.Name == "value" && f.Type == "enum");
        if (source == null) return field;
        return new Field { Id = field.Id, Label = field.Label, Name = field.Name, Type = "enum", Options = source.Options, Default = source.Initial };
    }

    public static string ValueText(Field field, JsonElement value, string id = "", bool action = false)
    {
        if (value.ValueKind is JsonValueKind.True or JsonValueKind.False)
        {
            var labels = BooleanLabels(id, field.Name, action);
            return value.GetBoolean() ? labels.Yes : labels.No;
        }
        var option = field.Options.FirstOrDefault(o => Conditions.Same(o.Value, value));
        if (option != null) return option.Label;
        if (field.Type == "color" && value.ValueKind == JsonValueKind.String)
            return value.GetString()?.ToLowerInvariant() switch { "#e53935" => "红色", "#1565c0" => "蓝色", "#2e7d32" => "绿色", "#000000" => "黑色", "#ffffff" => "白色", _ => value.GetString() ?? "" };
        if (value.ValueKind == JsonValueKind.Number) return value.GetDecimal().ToString("0.######", CultureInfo.InvariantCulture);
        return value.ValueKind == JsonValueKind.String ? value.GetString() ?? "" : "尚未设置";
    }

    public static string FieldLabel(ActionDefinition action, Field field) => action.Id == "timer.target" ? "倒计时时长" : field.Label switch
    {
        "是否开启" => "执行后变成", "放置（取消勾选为移除）" => "要做什么",
        "数值" or "选择" => action.Label.Split('·').Last().Trim(), _ => field.Label
    };

    public static string Duration(decimal seconds) => $"{(int)seconds / 60} 分 {(int)seconds % 60} 秒";

    public static string ActionSummary(ActionDefinition? definition, IReadOnlyDictionary<string, JsonElement> arguments)
    {
        if (definition == null) return "请先选择一个可用的操作。";
        if (definition.Fields.Count == 1 && definition.Fields[0].Type == "boolean")
        {
            var field = definition.Fields[0];
            var value = arguments.TryGetValue(field.Name, out var saved) ? saved : field.Initial;
            var result = ValueText(field, value, definition.Id, true);
            return result is "开启" or "关闭" ? $"执行：{ActionLabel(definition)}，设为{result}。" : $"执行：{result}。";
        }
        if (definition.Id == "timer.target" && arguments.TryGetValue("value", out var duration) && duration.ValueKind == JsonValueKind.Number && duration.TryGetInt32(out var total))
            return "执行：将倒计时时长设为 " + Duration(total) + "。";
        var values = definition.Fields.Select(field =>
        {
            var value = arguments.TryGetValue(field.Name, out var saved) ? saved : field.Initial;
            var text = ValueText(field, value, definition.Id, true);
            return field.Type == "boolean" ? text : FieldLabel(definition, field) + "：" + text;
        });
        return "执行：" + ActionLabel(definition) + (definition.Fields.Count == 0 ? "。" : "；" + string.Join("，", values) + "。");
    }

    public static string ConditionSummary(CapabilityCatalog catalog, ConditionConfiguration rule, bool trigger)
    {
        var state = catalog.States.FirstOrDefault(s => s.Id == rule.State);
        if (state == null) return "原状态已不可用，请重新选择；保存前不会替换原配置。";
        var label = StateLabel(state);
        if (trigger && rule is TriggerConfiguration { Mode: "changed" }) return $"当「{label}」发生变化时，触发一次。";
        var field = StateInput(catalog, state);
        string condition;
        if (field.Type == "boolean" && rule.Value.ValueKind is JsonValueKind.True or JsonValueKind.False && rule.Operator is "eq" or "ne")
        {
            var value = rule.Value.GetBoolean() != (rule.Operator == "ne");
            if (trigger)
            {
                if (rule is TriggerConfiguration { Mode: "leave" }) value = !value;
                var before = ValueText(field, JsonSerializer.SerializeToElement(!value), field.Id);
                var after = ValueText(field, JsonSerializer.SerializeToElement(value), field.Id);
                return $"当「{label}」从「{before}」变为「{after}」时，触发一次。";
            }
            condition = $"{label}为「{ValueText(field, JsonSerializer.SerializeToElement(value), field.Id)}」";
        }
        else
        {
            var op = rule.Operator switch { "eq" => "等于", "ne" => "不等于", "lt" => "小于", "le" => "不大于", "gt" => "大于", "ge" => "不小于", _ => "（请选择比较方式）" };
            condition = label + op + "「" + ValueText(field, rule.Value, field.Id) + "」";
        }
        if (!trigger) return $"仅在「{condition}」时，允许工作流继续执行。";
        return rule is TriggerConfiguration { Mode: "leave" } ? $"当「{condition}」从满足变为不满足时，触发一次。" :
            $"当「{condition}」从不满足变为满足时，触发一次。";
    }

    public sealed record Scenario(string Label, string State, string Mode, bool? Value)
    {
        public override string ToString() => Label;
        public void Apply(TriggerConfiguration configuration)
        {
            configuration.State = State; configuration.Mode = Mode; configuration.Operator = "eq";
            configuration.Value = JsonSerializer.SerializeToElement(Value ?? true);
        }
    }
    public static IReadOnlyList<Scenario> Scenarios { get; } = new Scenario[]
    {
        new("PPT 开始放映时", "ppt.active", "enter", true), new("PPT 结束放映时", "ppt.active", "enter", false),
        new("计时器到时", "timer.alerting", "enter", true), new("进入白板时", "canvas.whiteboard", "enter", true),
        new("白板翻页时", "page.current", "changed", null), new("PPT 翻页时", "ppt.page", "changed", null),
        new("MyScreenDraw 连接成功时", "app.connected", "enter", true), new("MyScreenDraw 断开连接时", "app.connected", "enter", false)
    };
}
