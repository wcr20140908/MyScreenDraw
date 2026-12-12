// SPDX-License-Identifier: GPL-3.0-or-later
using System.Text.Json;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Primitives;
using Avalonia.Controls.Templates;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Threading;
using ClassIsland.Core.Abstractions.Controls;
using ClassIsland.Core.Attributes;

namespace MyScreenDraw.Automation;

internal static class EditorControls
{
    public static TextBlock Text(string text) => new() { Text = text, TextWrapping = TextWrapping.Wrap };
    public static StackPanel Panel() => new() { Spacing = 10, Margin = new Thickness(8) };
    public static ComboBox Select<T>(IEnumerable<T> choices, T? selected, Action<T> changed) where T : class
    {
        var box = new ComboBox { ItemsSource = choices, SelectedItem = selected, HorizontalAlignment = HorizontalAlignment.Stretch };
        box.ItemTemplate = new FuncDataTemplate<T>((item, _) => Text(item?.ToString() ?? ""));
        box.SelectionChanged += (_, _) => { if (box.SelectedItem is T item) changed(item); };
        return box;
    }
    public static Control Value(Field field, JsonElement value, Action<JsonElement> changed, string id = "", bool action = false)
    {
        if (value.ValueKind == JsonValueKind.Undefined) value = field.Initial;
        if (field.Type == "boolean")
        {
            var labels = EditorText.BooleanLabels(id, field.Name, action);
            var options = new[] { new Choice { Value = JsonSerializer.SerializeToElement(true), Label = labels.Yes },
                new Choice { Value = JsonSerializer.SerializeToElement(false), Label = labels.No } };
            return Select(options, options.FirstOrDefault(o => Conditions.Same(o.Value, value)), o => changed(o.Value));
        }
        if (field.Type == "enum")
            return Select(field.Options, field.Options.FirstOrDefault(o => Conditions.Same(o.Value, value)), o => changed(o.Value));
        if (field.Type is "integer" or "number")
        {
            var integral = field.Type == "integer";
            var number = new NumericUpDown { Minimum = field.Minimum ?? -1000000, Maximum = field.Maximum ?? 1000000,
                ClipValueToMinMax = true,
                Increment = field.Step ?? (integral ? 1 : .1m),
                FormatString = integral ? "0" : "0." + new string('#', Math.Clamp(field.Decimals, 1, 6)), HorizontalAlignment = HorizontalAlignment.Stretch };
            var initial = value.ValueKind == JsonValueKind.Number && value.TryGetDecimal(out var n)
                ? Math.Clamp(n, number.Minimum, number.Maximum) : number.Minimum;
            initial = decimal.Round(initial, integral ? 0 : Math.Clamp(field.Decimals, 1, 6));
            number.Value = initial;
            number.ValueChanged += (_, _) =>
            {
                var safe = Math.Clamp(number.Value ?? number.Minimum, number.Minimum, number.Maximum);
                safe = decimal.Round(safe, integral ? 0 : Math.Clamp(field.Decimals, 1, 6));
                if (number.Value != safe) { number.Value = safe; return; }
                changed(integral ? JsonSerializer.SerializeToElement((long)safe) : JsonSerializer.SerializeToElement(safe));
            };
            // Imported configurations must match the bounded/rounded value the
            // editor displays, even when the user never touches this control.
            changed(integral ? JsonSerializer.SerializeToElement((long)initial) : JsonSerializer.SerializeToElement(initial));
            return number;
        }
        var text = new TextBox { Text = value.ValueKind == JsonValueKind.String ? value.GetString() : "", MaxLength = 100,
            Watermark = field.Type == "color" ? "例如 #e53935" : "填写要比较的值" };
        text.TextChanged += (_, _) => changed(JsonSerializer.SerializeToElement(text.Text ?? "")); return text;
    }
    public sealed record Named(string Id, string Label) { public override string ToString() => Label; }

    public static Control Duration(JsonElement value, Action<JsonElement> changed)
    {
        var total = value.ValueKind == JsonValueKind.Number && value.TryGetInt32(out var seconds) ? Math.Clamp(seconds, 1, 5999) : 300;
        var panel = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8 };
        var minutes = new NumericUpDown { Name = "DurationMinutes", Minimum = 0, Maximum = 99, Value = total / 60, FormatString = "0", Increment = 1, Width = 100, ClipValueToMinMax = true };
        var remainder = new NumericUpDown { Name = "DurationSeconds", Minimum = 0, Maximum = 59, Value = total % 60, FormatString = "0", Increment = 1, Width = 100, ClipValueToMinMax = true };
        panel.Children.Add(minutes); panel.Children.Add(Text("分")); panel.Children.Add(remainder); panel.Children.Add(Text("秒"));
        bool updating = false;
        void Update()
        {
            if (updating) return;
            updating = true;
            var m = decimal.Truncate(Math.Clamp(minutes.Value ?? 0, 0, 99));
            var s = decimal.Truncate(Math.Clamp(remainder.Value ?? 0, 0, 59));
            if (m == 0 && s == 0) s = 1;
            minutes.Value = m; remainder.Value = s;
            updating = false;
            changed(JsonSerializer.SerializeToElement((int)(m * 60 + s)));
        }
        minutes.ValueChanged += (_, _) => Update(); remainder.ValueChanged += (_, _) => Update();
        Update(); return panel;
    }

    public static TextBlock Summary(string name) => new() { Name = name, TextWrapping = TextWrapping.Wrap,
        FontWeight = FontWeight.SemiBold, Margin = new Thickness(0, 8) };

    public static Control Condition(CapabilityCatalog catalog, ConditionConfiguration rule, bool trigger)
    {
        var panel = Panel(); var parameters = Panel();
        var summary = Summary("ConditionSummary");
        var state = catalog.States.FirstOrDefault(f => f.Id == rule.State);
        var modes = new[] { new Named("enter", "变成下面这样时"), new Named("leave", "不再是下面这样时"), new Named("changed", "每次发生变化时") };
        ComboBox? modeBox = null;
        CapabilityPicker<Field>? picker = null;
        panel.Children.Add(Text(trigger ? "触发器决定什么时候开始运行。选好后可在下方检查完整含义。" : "规则只负责判断是否允许执行，不会单独启动工作流。"));
        if (trigger && rule is TriggerConfiguration configuration)
        {
            panel.Children.Add(Text("常用情景（可选，选中后填入下方）"));
            var scenarios = new ComboBox { Name = "TriggerScenarios", ItemsSource = EditorText.Scenarios, PlaceholderText = "例如：PPT 开始放映时", HorizontalAlignment = HorizontalAlignment.Stretch };
            bool applying = false;
            scenarios.SelectionChanged += (_, _) =>
            {
                if (applying || scenarios.SelectedItem is not EditorText.Scenario scenario) return;
                applying = true; scenario.Apply(configuration);
                picker!.Choose(configuration.State);
                modeBox!.SelectedItem = modes.First(m => m.Id == configuration.Mode);
                Build(catalog.States.FirstOrDefault(f => f.Id == rule.State));
                scenarios.SelectedItem = null; applying = false;
            };
            panel.Children.Add(scenarios);
        }
        panel.Children.Add(Text("1. 选择要观察的内容"));
        picker = new CapabilityPicker<Field>(catalog.States, rule.State, f => f.Id, EditorText.StateLabel,
            field => { rule.State = field.Id; rule.Value = EditorText.StateInput(catalog, field).Initial; rule.Operator = "eq"; Build(field); });
        panel.Children.Add(picker);
        if (trigger && rule is TriggerConfiguration triggerConfiguration)
        {
            panel.Children.Add(Text("2. 什么时候运行"));
            modeBox = Select(modes, modes.FirstOrDefault(m => m.Id == triggerConfiguration.Mode), mode =>
            { triggerConfiguration.Mode = mode.Id; Build(catalog.States.FirstOrDefault(f => f.Id == rule.State)); });
            modeBox.Name = "TriggerMode"; panel.Children.Add(modeBox);
        }
        panel.Children.Add(parameters);
        panel.Children.Add(summary);
        panel.Children.Add(Text(trigger ? "同一状态保持不变时不会重复运行。首次连接先记住当前状态；要检测连接或断开，请选“与 MyScreenDraw 的连接”。" : "MyScreenDraw 未连接或无法读取此项时，规则不通过。要判断断线，请选“与 MyScreenDraw 的连接”。"));
        Build(state); return panel;
        void Preview() => summary.Text = EditorText.ConditionSummary(catalog, rule, trigger);
        void Build(Field? field)
        {
            parameters.Children.Clear();
            Preview();
            if (field == null) { parameters.Children.Add(Text("原状态已不可用，请重新选择。")); return; }
            if (rule is TriggerConfiguration { Mode: "changed" }) { parameters.Children.Add(Text("任意两次读取的值不同就运行，无需再填目标值。")); return; }
            field = EditorText.StateInput(catalog, field);
            parameters.Children.Add(Text(trigger ? "3. 目标状态" : "2. 满足什么条件才执行"));
            if (field.Type == "boolean" && rule.Operator is "eq" or "ne" && rule.Value.ValueKind is JsonValueKind.True or JsonValueKind.False)
            {
                var effective = JsonSerializer.SerializeToElement(rule.Value.GetBoolean() != (rule.Operator == "ne"));
                parameters.Children.Add(Value(field, effective, value => { rule.Operator = "eq"; rule.Value = value; Preview(); }, field.Id));
                return;
            }
            var operators = new List<Named> { new("eq", "等于"), new("ne", "不等于") };
            if (field.Type is "integer" or "number") operators.AddRange([new("lt", "小于"), new("le", "小于或等于"), new("gt", "大于"), new("ge", "大于或等于")]);
            parameters.Children.Add(Select(operators, operators.FirstOrDefault(o => o.Id == rule.Operator), option => { rule.Operator = option.Id; Preview(); }));
            parameters.Children.Add(Value(field, rule.Value, value => { rule.Value = value; Preview(); }, field.Id));
        }
    }
}

internal sealed class CapabilityPicker<T> : StackPanel where T : class
{
    private sealed record Item(T Value, string Label) { public override string ToString() => Label; }
    private readonly List<T> _items;
    private readonly Func<T, string> _id;
    private readonly Func<T, string> _label;
    private readonly Action<T> _changed;
    private readonly ComboBox _groups, _choices;
    private readonly TextBox _search;
    private readonly TextBlock _count;
    private string _selected;
    private bool _updating;
    public CapabilityPicker(IEnumerable<T> items, string selected, Func<T, string> id, Func<T, string> label, Action<T> changed)
    {
        Spacing = 8; _items = items.ToList(); _id = id; _label = label; _changed = changed; _selected = selected;
        var groups = new[] { "全部分类" }.Concat(_items.Select(i => EditorText.Group(id(i))).Distinct()).ToArray();
        _groups = new ComboBox { Name = "CapabilityGroup", ItemsSource = groups, SelectedItem = _items.Any(i => id(i) == selected) ? EditorText.Group(selected) : groups[0], HorizontalAlignment = HorizontalAlignment.Stretch };
        _search = new TextBox { Name = "CapabilitySearch", Watermark = "搜索全部功能，例如：红笔、计时、PPT、右侧", MaxLength = 80 };
        _choices = new ComboBox { Name = "CapabilityChoice", HorizontalAlignment = HorizontalAlignment.Stretch, PlaceholderText = "请选择一项", MaxDropDownHeight = 300 };
        _choices.ItemTemplate = new FuncDataTemplate<Item>((item, _) => EditorControls.Text(item?.Label ?? ""));
        _count = EditorControls.Text(""); _count.Name = "CapabilityCount";
        Children.Add(_groups); Children.Add(_search); Children.Add(_choices); Children.Add(_count);
        _groups.SelectionChanged += (_, _) => { if (!_updating) { _search.Text = ""; Reload(); } };
        _search.TextChanged += (_, _) => Reload();
        _choices.SelectionChanged += (_, _) =>
        {
            if (_updating || _choices.SelectedItem is not Item item) return;
            _selected = _id(item.Value); _changed(item.Value); CountText();
        };
        Reload();
    }
    public void Choose(string id)
    {
        _selected = id; _search.Text = ""; _groups.SelectedItem = EditorText.Group(id); Reload();
    }
    private void CountText()
    {
        var selected = _items.FirstOrDefault(i => _id(i) == _selected);
        _count.Text = (!string.IsNullOrWhiteSpace(_search.Text) ? "在全部分类中" : "") + $"找到 {_choices.ItemCount} 项" + (_choices.ItemCount == 0 ? "，请换一个关键词。" : "。") +
            (selected == null ? "原配置暂不可用，请重新选择。" : "当前选择：" + _label(selected));
    }
    private void Reload()
    {
        if (_updating) return;
        _updating = true;
        var search = (_search.Text ?? "").Trim();
        var group = _groups.SelectedItem as string;
        var filtered = _items.Where(i => search.Length > 0 ?
            search.Split(' ', StringSplitOptions.RemoveEmptyEntries).All(term => EditorText.SearchText(_id(i), _label(i)).Contains(term, StringComparison.OrdinalIgnoreCase)) :
            group == "全部分类" || EditorText.Group(_id(i)) == group).Select(i => new Item(i, _label(i))).ToList();
        _choices.ItemsSource = filtered; _choices.SelectedItem = filtered.FirstOrDefault(i => _id(i.Value) == _selected);
        _choices.IsEnabled = filtered.Count > 0; _updating = false; CountText();
    }
}

public sealed class ActionEditor(BridgeService bridge) : ActionSettingsControlBase<ActionConfiguration>
{
    protected override void OnAttachedToVisualTree(VisualTreeAttachmentEventArgs e)
    {
        base.OnAttachedToVisualTree(e);
        Settings.Arguments ??= new();
        var panel = EditorControls.Panel(); var arguments = EditorControls.Panel();
        var summary = EditorControls.Summary("ActionSummary");
        var definitions = bridge.Catalog.Actions;
        var selected = definitions.FirstOrDefault(a => a.Id == Settings.Action);
        panel.Children.Add(EditorControls.Text("行动决定工作流运行后做什么。先选操作，再设置结果。"));
        panel.Children.Add(EditorControls.Text("1. 要做什么"));
        panel.Children.Add(new CapabilityPicker<ActionDefinition>(definitions, Settings.Action, a => a.Id, EditorText.ActionLabel, definition =>
        {
            Settings.Action = definition.Id;
            Settings.Arguments = definition.Fields.ToDictionary(f => f.Name, f => f.Initial);
            Build(definition);
        }));
        panel.Children.Add(arguments);
        panel.Children.Add(summary);
        panel.Children.Add(EditorControls.Text("要在上课或下课时执行，请在工作流中添加 ClassIsland 的上课 / 下课触发器。想改回来时，请再添加一个行动。"));
        Content = new ScrollViewer { Content = panel, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled }; Build(selected);
        void Build(ActionDefinition? definition)
        {
            arguments.Children.Clear();
            summary.Text = EditorText.ActionSummary(definition, Settings.Arguments);
            if (definition == null) { arguments.Children.Add(EditorControls.Text("原操作已不可用，请重新选择。")); return; }
            if (!definition.Available) arguments.Children.Add(EditorControls.Text("当前连接的软件暂不支持此操作。"));
            arguments.Children.Add(EditorControls.Text(definition.Fields.Count == 0 ? "这个操作无需额外设置。" : "2. 设置执行结果"));
            foreach (var field in definition.Fields)
            {
                if (!Settings.Arguments.TryGetValue(field.Name, out var value)) Settings.Arguments[field.Name] = value = field.Initial;
                arguments.Children.Add(EditorControls.Text(EditorText.FieldLabel(definition, field)));
                void Changed(JsonElement next)
                {
                    Settings.Arguments[field.Name] = next;
                    summary.Text = EditorText.ActionSummary(definition, Settings.Arguments);
                    ChangeActionName(summary.Text);
                }
                if (definition.Id == "timer.target") arguments.Children.Add(EditorControls.Duration(value, Changed));
                else
                {
                    var control = EditorControls.Value(field, value, Changed, definition.Id, true);
                    arguments.Children.Add(control);
                    if (field.Type == "color" && control is TextBox input)
                    {
                        var colors = new WrapPanel { Orientation = Orientation.Horizontal };
                        foreach (var (name, hex) in new[] { ("红", "#e53935"), ("蓝", "#1565c0"), ("绿", "#2e7d32"), ("黑", "#000000"), ("白", "#ffffff") })
                        {
                            var button = new Button { Content = name, Margin = new Thickness(0, 0, 6, 6) };
                            button.Click += (_, _) => input.Text = hex; colors.Children.Add(button);
                        }
                        arguments.Children.Add(colors);
                    }
                }
            }
            if (!string.IsNullOrWhiteSpace(definition.Note)) arguments.Children.Add(EditorControls.Text(definition.Note));
            var hint = EditorText.ActionHint(definition.Id);
            if (hint.Length > 0) arguments.Children.Add(EditorControls.Text(hint));
            summary.Text = EditorText.ActionSummary(definition, Settings.Arguments);
            ChangeActionName(summary.Text);
        }
    }
}

public sealed class ConditionEditor(BridgeService bridge) : RuleSettingsControlBase<ConditionConfiguration>
{
    protected override void OnAttachedToVisualTree(VisualTreeAttachmentEventArgs e)
    {
        base.OnAttachedToVisualTree(e); Content = new ScrollViewer { Content = EditorControls.Condition(bridge.Catalog, Settings, false), HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled };
    }
}

public sealed class TriggerEditor(BridgeService bridge) : TriggerSettingsControlBase<TriggerConfiguration>
{
    protected override void OnAttachedToVisualTree(VisualTreeAttachmentEventArgs e)
    {
        base.OnAttachedToVisualTree(e); Content = new ScrollViewer { Content = EditorControls.Condition(bridge.Catalog, Settings, true), HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled };
    }
}

[SettingsPageInfo("myscreendraw.settings", "MyScreenDraw 联动", "\ue995", "\ue995")]
public sealed class ConnectionSettingsPage : SettingsPageBase
{
    private readonly BridgeService _bridge;
    private readonly TextBlock _status = EditorControls.Text("");
    private readonly TextBlock _result = EditorControls.Text("");
    private readonly TextBox _pairing = new() { Watermark = "粘贴从 MyScreenDraw 复制的配对信息", PasswordChar = '●', MaxLength = 4096 };
    private readonly Button _connect = new() { Content = "连接 MyScreenDraw" };
    private readonly Button _cancel = new() { Content = "取消本次连接", IsVisible = false };
    private readonly Button _forget = new() { Content = "忘记已保存的连接" };
    private CancellationTokenSource? _pending;
    public ConnectionSettingsPage(BridgeService bridge)
    {
        _bridge = bridge;
        var panel = EditorControls.Panel(); panel.MaxWidth = 800; panel.Margin = new Thickness(20);
        panel.Children.Add(new TextBlock { Text = "连接 MyScreenDraw", FontSize = 22, FontWeight = FontWeight.SemiBold });
        _status.FontWeight = FontWeight.SemiBold; _status.Name = "ConnectionStatus";
        _result.Name = "ConnectionResult";
        panel.Children.Add(_status);
        panel.Children.Add(EditorControls.Text("1. 打开 MyScreenDraw → 设置 → 自动化联动，开启“允许 ClassIsland 自动化联动”。"));
        panel.Children.Add(EditorControls.Text("2. 在 MyScreenDraw 点击“复制配对信息”，粘贴到这里，然后点击连接。只需连接一次，以后会自动重连。"));
        _pairing.Name = "PairingInput"; _connect.Name = "ConnectButton"; _cancel.Name = "CancelConnectionButton"; _forget.Name = "ForgetConnectionButton";
        _pairing.TextChanged += (_, _) => Refresh();
        panel.Children.Add(_pairing);
        _connect.Click += async (_, _) =>
        {
            if (_pending != null) return;
            using var pending = new CancellationTokenSource(); _pending = pending;
            _result.Text = "正在检查连接，请稍候…"; Refresh();
            try { await bridge.Pair(_pairing.Text ?? "", pending.Token); _pairing.Text = ""; _result.Text = "连接成功。下一步：到 ClassIsland 的“自动化”页面创建工作流。"; }
            catch (OperationCanceledException) { _result.Text = bridge.HasPairing ? "本次连接已取消，原连接仍然保留。" : "本次连接已取消。"; }
            catch (FormatException e) { _result.Text = e.Message; }
            catch { _result.Text = "连接失败。请确认 MyScreenDraw 已打开、联动已开启，并重新复制配对信息。"; }
            finally { _pending = null; Refresh(); }
        };
        _cancel.Click += (_, _) => _pending?.Cancel();
        var buttons = new WrapPanel { Orientation = Orientation.Horizontal };
        _connect.Margin = new Thickness(0, 0, 8, 8); _cancel.Margin = new Thickness(0, 0, 8, 8);
        buttons.Children.Add(_connect); buttons.Children.Add(_cancel);
        panel.Children.Add(buttons); panel.Children.Add(_result);
        panel.Children.Add(EditorControls.Text("3. 去 ClassIsland 的“自动化”页面，按这个顺序安排："));
        panel.Children.Add(EditorControls.Text("什么时候做 → 添加触发器。上课、下课选 ClassIsland 自带的；PPT 开始、计时到时选“MyScreenDraw 状态变化”。"));
        panel.Children.Add(EditorControls.Text("要做什么 → 添加“操作 MyScreenDraw”行动，例如进入白板、改成红笔、开始计时。"));
        panel.Children.Add(EditorControls.Text("什么情况下才做（可选）→ 添加“MyScreenDraw 状态”规则，例如只在白板模式下执行。规则本身不会启动工作流。"));
        var help = EditorControls.Panel();
        help.Children.Add(EditorControls.Text("示例：上课触发 → 进入白板 → 选择画笔。下课触发 → 隐藏主界面。\n正在写字、课堂保护锁定或教学练习期间，不会强行操作；可查看上面的最近结果。\n约每 0.75 秒检查状态，极短变化可能漏检。\n连接信息会隐藏并加密保存，连接成功后清空输入框。换电脑或 Windows 用户后需重新连接。"));
        _forget.Click += (_, _) =>
        {
            try { bridge.Disconnect(); _pairing.Text = ""; _result.Text = "已忘记连接。需要再次使用时，重新复制配对信息。"; }
            catch { _result.Text = "无法移除连接信息，请检查配置目录的写入权限。"; }
            Refresh();
        };
        help.Children.Add(_forget);
        panel.Children.Add(new Expander { Header = "使用说明与连接管理", Content = help, HorizontalAlignment = HorizontalAlignment.Stretch });
        Content = new ScrollViewer { Content = panel, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled };
        Refresh();
    }
    protected override void OnAttachedToVisualTree(VisualTreeAttachmentEventArgs e) { base.OnAttachedToVisualTree(e); _bridge.StatusChanged += Changed; Refresh(); }
    protected override void OnDetachedFromVisualTree(VisualTreeAttachmentEventArgs e) { _pending?.Cancel(); _bridge.StatusChanged -= Changed; base.OnDetachedFromVisualTree(e); }
    private void Changed() => Dispatcher.UIThread.Post(Refresh);
    private void Refresh()
    {
        _status.Text = _bridge.Current.Fresh ? "已连接，可以安排自动化。" :
            _bridge.HasPairing ? "已保存连接，正在等待 MyScreenDraw。请打开软件并开启自动化联动。" : "尚未连接，请完成下面两步。";
        if (!string.IsNullOrEmpty(_bridge.LastActionResult)) _status.Text += "\n最近执行结果：" + _bridge.LastActionResult;
        _connect.IsEnabled = _pending == null && !string.IsNullOrWhiteSpace(_pairing.Text);
        _connect.Content = _pending == null ? "连接 MyScreenDraw" : "正在连接…";
        _pairing.IsEnabled = _pending == null; _cancel.IsVisible = _pending != null;
        _forget.IsEnabled = _pending == null && _bridge.HasPairing;
    }
}
