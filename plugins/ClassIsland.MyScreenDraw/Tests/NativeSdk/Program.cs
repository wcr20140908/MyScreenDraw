// SPDX-License-Identifier: GPL-3.0-or-later
using System.Collections.ObjectModel;
using System.Net;
using System.Reflection;
using System.Text;
using System.Text.Json;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Primitives;
using Avalonia.Headless;
using Avalonia.LogicalTree;
using Avalonia.Threading;
using ClassIsland.Core.Abstractions.Automation;
using ClassIsland.Core.Abstractions.Controls;
using ClassIsland.Core.Abstractions.Services;
using ClassIsland.Core.Extensions.Registry;
using ClassIsland.Core.Models.Automation;
using ClassIsland.Core.Models.Ruleset;
using ClassIsland.Shared.Models.Automation;
using Microsoft.Extensions.DependencyInjection;
using MyScreenDraw.Automation;

if (args.FirstOrDefault() == "--execute")
{
    LiveScenario.Run(args.Skip(1).ToArray()).GetAwaiter().GetResult();
    return;
}
if (args.FirstOrDefault() == "--execute-stdin")
{
    LiveScenario.RunIsolated(args.Skip(1).ToArray()).GetAwaiter().GetResult();
    return;
}
if (args.FirstOrDefault() == "--save-pairing-stdin")
{
    if (args.Length != 2) throw new ArgumentException("--save-pairing-stdin <test-plugin-config-folder>");
    var savedPairing = Pairing.Parse(Console.ReadLine() ?? "");
    new PairingStore(Path.GetFullPath(args[1])).Save(savedPairing);
    Console.WriteLine("Saved encrypted pairing for the current Windows user; no key printed. Restart the test ClassIsland instance to load it.");
    return;
}

AppBuilder.Configure<Application>().UseSkia().UseHeadless(new AvaloniaHeadlessPlatformOptions { UseHeadlessDrawing = false }).SetupWithoutStarting();
Application.Current!.Styles.Add(new Avalonia.Themes.Fluent.FluentTheme());
var output = Path.GetFullPath(args.ElementAtOrDefault(0) ?? "native-sdk-results");
Directory.CreateDirectory(output);
var rows = new List<object>();
var assertions = 0;
void Check(bool value, string name) { if (!value) throw new Exception("FAILED: " + name); assertions++; }
JsonElement J(object? value) => JsonSerializer.SerializeToElement(value);
void Internal(object target, Type type, string name, object value) =>
    type.GetProperty(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic)!.SetValue(target, value);
var current = new Dictionary<string, JsonElement> { ["app.connected"] = J(true) };
var sent = new List<string>();
using var bridge = new BridgeService(new PairingStore(Path.Combine(output, "isolated-pairing")),
    new BridgeClient(new Handler(async request =>
    {
        if (request.RequestUri!.AbsolutePath == "/api/v1/action")
        {
            using var body = JsonDocument.Parse(await request.Content!.ReadAsStringAsync());
            sent.Add(body.RootElement.GetProperty("action").GetString()!);
            return Reply(new { ok = true, status = "completed" });
        }
        return Reply(new { ok = true, state = current });
    })));
var pairing = new Pairing("http://127.0.0.1:45678", new string('a', 43));
bridge.Pair(pairing.Serialize()).GetAwaiter().GetResult();
var services = new ServiceCollection();
services.AddSingleton(bridge);
services.AddAction<MyScreenDrawAction, ActionEditor>();
services.AddTrigger<MyScreenDrawTrigger, TriggerEditor>();
services.AddRule<ConditionConfiguration, ConditionEditor>("myscreendraw.condition", "MyScreenDraw 状态",
    onHandle: settings => settings is ConditionConfiguration rule && Conditions.Matches(bridge.Current, rule));
using var provider = services.BuildServiceProvider();
Check(IActionService.ActionInfos.ContainsKey("myscreendraw.action"), "native action registry");
Check(IAutomationService.RegisteredTriggers.Any(t => t.Id == "myscreendraw.state"), "native trigger registry");
Check(IRulesetService.Rules["myscreendraw.condition"].SettingsType == typeof(ConditionConfiguration), "native rule registry");
var catalog = CapabilityCatalog.Embedded();
using var interrupt = new CancellationTokenSource();
var actionSet = new ActionSet { Name = "MyScreenDraw native SDK contracts", IsRevertEnabled = false };
typeof(ActionSet).GetField("InterruptCts", BindingFlags.Instance | BindingFlags.NonPublic)!.SetValue(actionSet, interrupt);

foreach (var definition in catalog.Actions)
{
    var configuration = new ActionConfiguration { Action = definition.Id,
        Arguments = definition.Fields.ToDictionary(f => f.Name, f => f.Initial) };
    var action = provider.GetRequiredKeyedService<ActionBase>("myscreendraw.action");
    var editor = provider.GetRequiredKeyedService<ActionSettingsControlBase>("myscreendraw.action");
    Internal(editor, typeof(ActionSettingsControlBase), "SettingsInternal", configuration);
    var window = new Window { Content = editor, Width = 900, Height = 700 };
    window.Show(); Dispatcher.UIThread.RunJobs();
    Check(editor.Content is ScrollViewer, "scrollable action editor attached " + definition.Id);
    foreach (var field in definition.Fields)
    {
        JsonElement changed = default;
        var control = EditorControls.Value(field, field.Initial, next => changed = next);
        if (field.Type is "integer" or "number")
        {
            var number = (NumericUpDown)control;
            foreach (var candidate in new[] { number.Minimum, number.Maximum, number.Minimum - 1, number.Maximum + 1 })
            {
                number.Value = candidate;
                Check(number.Value >= number.Minimum && number.Value <= number.Maximum, "numeric editor bounds " + definition.Id + "/" + field.Name);
                if (changed.ValueKind == JsonValueKind.Number)
                    Check(changed.GetDecimal() >= number.Minimum && changed.GetDecimal() <= number.Maximum, "serialized numeric bound");
            }
            number.Value = number.Minimum + .1234567m;
            var rounded = decimal.Round(number.Minimum + .1234567m, field.Type == "integer" ? 0 : field.Decimals);
            Check(number.Value == rounded && changed.GetDecimal() == rounded, "numeric editor precision " + definition.Id);
            JsonElement restored = default;
            var imported = (NumericUpDown)EditorControls.Value(field, J(number.Maximum + 1), value => restored = value);
            Check(imported.Value == number.Maximum && restored.ValueKind == JsonValueKind.Number && restored.GetDecimal() == number.Maximum,
                "imported numeric setting corrected with displayed value " + definition.Id);
        }
        else if (field.Type == "boolean")
        {
            var choices = (ComboBox)control;
            choices.SelectedIndex = 1; choices.SelectedIndex = 0;
            Check(changed.ValueKind == JsonValueKind.True, "boolean editor " + definition.Id);
        }
        else if (field.Type == "enum")
        {
            var combo = (ComboBox)control;
            foreach (var option in field.Options) combo.SelectedItem = option;
            Check(combo.SelectedItem == field.Options.Last(), "enum editor " + definition.Id);
        }
        else
        {
            ((TextBox)control).Text = "#123456";
            Dispatcher.UIThread.RunJobs();
            Check(changed.GetString() == "#123456", "color editor " + definition.Id);
        }
    }
    var item = new ActionItem { Id = "myscreendraw.action", Settings = configuration };
    action.InvokeAsync(item, actionSet, false).GetAwaiter().GetResult();
    Check(sent.Last() == definition.Id && item.IsCompleted && !item.IsWorking, "native action lifecycle " + definition.Id);
    rows.Add(new { kind = "action", id = definition.Id, editor = true, invoke_lifecycle = true, transport = "controlled-handler" });
    window.Close(); Dispatcher.UIThread.RunJobs();
}

foreach (var field in catalog.States)
{
    var initial = field.Type == "enum" ? field.Options[0].Value : field.Initial;
    if (field.Type is "integer" or "number") initial = J(Math.Clamp(2m, field.Minimum ?? -1000000, field.Maximum ?? 1000000));
    else if (field.Type is "string" or "color") initial = J("sample");
    current = new() { [field.Id] = initial };
    bridge.Pair(pairing.Serialize()).GetAwaiter().GetResult();
    var rule = new ConditionConfiguration { State = field.Id, Operator = "eq", Value = initial };
    var editor = provider.GetRequiredKeyedService<RuleSettingsControlBase>("myscreendraw.condition");
    Internal(editor, typeof(RuleSettingsControlBase), "SettingsInternal", rule);
    var window = new Window { Content = editor, Width = 900, Height = 700 };
    window.Show(); Dispatcher.UIThread.RunJobs();
    Check(editor.Content is ScrollViewer, "scrollable rule editor " + field.Id);
    Check(IRulesetService.Rules["myscreendraw.condition"].Handle!(rule), "registered rule handler " + field.Id);
    rule.Operator = "ne";
    Check(!IRulesetService.Rules["myscreendraw.condition"].Handle!(rule), "registered unequal rule " + field.Id);
    rule.Operator = "invalid";
    Check(!IRulesetService.Rules["myscreendraw.condition"].Handle!(rule), "invalid rule operator " + field.Id);
    if (field.Type is "integer" or "number")
    {
        rule.Value = J(1.25m); rule.Operator = "gt";
        Check(IRulesetService.Rules["myscreendraw.condition"].Handle!(rule), "numeric native rule " + field.Id);
        rule.Value = J("1.25");
        Check(!IRulesetService.Rules["myscreendraw.condition"].Handle!(rule), "invalid numeric rule type " + field.Id);
    }
    window.Close();
    var triggerConfiguration = new TriggerConfiguration { State = field.Id, Mode = "changed", Operator = "eq", Value = initial };
    var triggerEditor = provider.GetRequiredKeyedService<TriggerSettingsControlBase>("myscreendraw.state");
    Internal(triggerEditor, typeof(TriggerSettingsControlBase), "SettingsInternal", triggerConfiguration);
    window = new Window { Content = triggerEditor, Width = 900, Height = 700 };
    window.Show(); Dispatcher.UIThread.RunJobs();
    Check(triggerEditor.Content is ScrollViewer, "scrollable trigger editor " + field.Id);
    var trigger = provider.GetRequiredKeyedService<TriggerBase>("myscreendraw.state");
    Internal(trigger, typeof(TriggerBase), "SettingsInternal", triggerConfiguration);
    var fired = 0;
    EventHandler callback = (_, _) => fired++;
    var triggered = typeof(TriggerBase).GetEvent("Triggered", BindingFlags.Instance | BindingFlags.NonPublic)!;
    triggered.GetAddMethod(true)!.Invoke(trigger, [callback]);
    trigger.Loaded(); trigger.Loaded();
    if (field.Id == "app.connected") bridge.Disconnect();
    else
    {
        current[field.Id] = field.Type switch
        {
            "boolean" => J(!initial.GetBoolean()), "integer" or "number" => J(initial.GetDecimal() + 1), _ => J("changed")
        };
        bridge.Pair(pairing.Serialize()).GetAwaiter().GetResult();
    }
    Dispatcher.UIThread.RunJobs();
    Check(fired == 1, "native trigger event exactly once " + field.Id);
    trigger.UnLoaded();
    current[field.Id] = initial;
    bridge.Pair(pairing.Serialize()).GetAwaiter().GetResult();
    Dispatcher.UIThread.RunJobs();
    Check(fired == 1, "unloaded trigger no callbacks " + field.Id);
    rows.Add(new { kind = "state", id = field.Id, rule_editor = true, trigger_editor = true, registered_rule = true, trigger_lifecycle = true });
    window.Close(); Dispatcher.UIThread.RunJobs();
}

var workflows = new ObservableCollection<Workflow>();
assertions += UsabilityTests.Run(provider, bridge, output);
foreach (var definition in catalog.Actions)
{
    workflows.Add(new Workflow { ActionSet = new ActionSet { Name = "[6.5验证] " + definition.Label,
        IsEnabled = false, IsRevertEnabled = false,
        ActionItems = [new ActionItem { Id = "myscreendraw.action", IsRevertEnabled = false,
            Settings = new ActionConfiguration { Action = definition.Id,
                Arguments = definition.Fields.ToDictionary(f => f.Name, f => f.Initial) } }] } });
}
var json = JsonSerializer.Serialize(workflows, new JsonSerializerOptions { WriteIndented = true });
File.WriteAllText(Path.Combine(output, "ClassIsland-MyScreenDraw-106-disabled-workflows.json"), json);
Check(JsonSerializer.Deserialize<ObservableCollection<Workflow>>(json)!.Count == 106, "native Workflow JSON roundtrip");
foreach (var workflow in workflows)
{
    var configuration = (ActionConfiguration)workflow.ActionSet.ActionItems.Single().Settings!;
    workflow.ActionSet.IsEnabled = true;
    workflow.Triggers.Add(new TriggerSettings { Id = "classisland.uri",
        Settings = new { UriSuffix = "myscreendraw-650-test/" + configuration.Action } });
}
File.WriteAllText(Path.Combine(output, "ClassIsland-MyScreenDraw-106-uri-workflows.json"),
    JsonSerializer.Serialize(workflows, new JsonSerializerOptions { WriteIndented = true }));
var scenarioPath = Path.Combine(output, "all-actions-isolated-scenario.json");
if (File.Exists(scenarioPath))
{
    using var scenario = JsonDocument.Parse(File.ReadAllText(scenarioPath));
    var ordered = new ObservableCollection<Workflow>();
    var index = 0;
    foreach (var step in scenario.RootElement.GetProperty("actions").EnumerateArray())
    {
        var configuration = step.Deserialize<ActionConfiguration>(CapabilityCatalog.JsonOptions)!;
        var label = catalog.Actions.Single(item => item.Id == configuration.Action).Label;
        var suffix = "myscreendraw-650-test/step/" + (++index).ToString("000");
        ordered.Add(new Workflow { ActionSet = new ActionSet { Name = $"[6.5验证 {index:000}] {label}",
            IsEnabled = true, IsRevertEnabled = false,
            ActionItems = [new ActionItem { Id = "myscreendraw.action", IsRevertEnabled = false, Settings = configuration }] },
            Triggers = [new TriggerSettings { Id = "classisland.uri", Settings = new { UriSuffix = suffix } }] });
    }
    File.WriteAllText(Path.Combine(output, "ClassIsland-MyScreenDraw-ordered-uri-workflows.json"),
        JsonSerializer.Serialize(ordered, new JsonSerializerOptions { WriteIndented = true }));
    Check(ordered.Count == scenario.RootElement.GetProperty("actions").GetArrayLength(), "ordered native workflows preserve every scenario step");
}
File.WriteAllText(Path.Combine(output, "sdk-contract-results.json"), JsonSerializer.Serialize(new { assertions,
    action_count = catalog.Actions.Count, state_count = catalog.States.Count, headless = true,
    real_classisland_process = false, rows }, new JsonSerializerOptions { WriteIndented = true }));
bridge.Disconnect();
Console.WriteLine($"PASS: {assertions} native SDK assertions; {catalog.Actions.Count} action editors/lifecycles; {catalog.States.Count} rule/trigger editors/lifecycles");

static HttpResponseMessage Reply(object value) => new(HttpStatusCode.OK) { Content = new StringContent(JsonSerializer.Serialize(value), Encoding.UTF8, "application/json") };
sealed class Handler(Func<HttpRequestMessage, Task<HttpResponseMessage>> action) : HttpMessageHandler
{
    protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellation) => action(request);
}
