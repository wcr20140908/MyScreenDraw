// SPDX-License-Identifier: GPL-3.0-or-later
using System.Reflection;
using System.Net;
using System.Text;
using System.Text.Json;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Primitives;
using Avalonia.Interactivity;
using Avalonia.Headless;
using Avalonia.Media;
using Avalonia.LogicalTree;
using Avalonia.Threading;
using ClassIsland.Core.Abstractions.Controls;
using Microsoft.Extensions.DependencyInjection;
using MyScreenDraw.Automation;

static class UsabilityTests
{
    public static int Run(IServiceProvider services, BridgeService bridge, string output)
    {
        var count = 0;
        void Check(bool value, string description) { if (!value) throw new Exception("USABILITY: " + description); count++; }
        JsonElement J(object value) => JsonSerializer.SerializeToElement(value);
        T Find<T>(Control root, string name) where T : Control => root.GetLogicalDescendants().OfType<T>().Single(c => c.Name == name);
        void Set(object editor, Type type, object settings) => type.GetProperty("SettingsInternal", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance)!.SetValue(editor, settings);
        Window Mount(Control editor, double width = 380)
        {
            var window = new Window { Content = editor, Width = width, Height = 640, FontFamily = new FontFamily("Microsoft YaHei UI") };
            window.Show(); Dispatcher.UIThread.RunJobs(); return window;
        }
        void Snapshot(Window target, string name)
        {
            Dispatcher.UIThread.RunJobs();
            using var bitmap = target.CaptureRenderedFrame();
            Check(bitmap != null, "headless frame " + name);
            bitmap!.Save(Path.Combine(output, name + ".png"));
        }
        var original = new ActionConfiguration { Action = "app.visible", Arguments = new() { ["value"] = J(false) } };
        var action = services.GetRequiredKeyedService<ActionSettingsControlBase>("myscreendraw.action");
        Set(action, typeof(ActionSettingsControlBase), original);
        var window = Mount(action);
        var search = Find<TextBox>(action, "CapabilitySearch");
        var choice = Find<ComboBox>(action, "CapabilityChoice");
        var category = Find<ComboBox>(action, "CapabilityGroup");
        var summary = Find<TextBlock>(action, "ActionSummary");
        Check(summary.Text == "执行：隐藏主界面。", "false action has explicit result");
        Snapshot(window, "hide-interface-action");
        category.SelectedItem = "计时器";
        Check(choice.ItemCount > 0 && choice.ItemCount < 10, "category reduces long list");
        Check(original.Action == "app.visible" && !original.Arguments["value"].GetBoolean(), "browsing does not alter saved action");
        search.Text = "根本不存在的功能"; Dispatcher.UIThread.RunJobs();
        Check(choice.ItemCount == 0 && !choice.IsEnabled, "no results is explicit");
        Check(original.Action == "app.visible" && summary.Text == "执行：隐藏主界面。", "empty search preserves configuration and preview");
        search.Text = "红笔"; Dispatcher.UIThread.RunJobs();
        Check(choice.ItemCount > 0, "common keyword searches all categories");
        Check(choice.Items.Cast<object>().Any(i => i.ToString()!.Contains("颜色")), "readable search results");
        choice.SelectedIndex = 0;
        Check(original.Action.EndsWith("color"), "only deliberate selection changes action");
        var red = action.GetLogicalDescendants().OfType<Button>().Single(b => (string?)b.Content == "红");
        red.RaiseEvent(new RoutedEventArgs(Button.ClickEvent)); Dispatcher.UIThread.RunJobs();
        Check(original.Arguments["value"].GetString() == "#e53935", "color shortcut writes real color");
        Check(summary.Text!.Contains("红色"), "color summary speaks color name");
        Snapshot(window, "color-action");
        window.Close();

        var timer = new ActionConfiguration { Action = "timer.target", Arguments = new() { ["value"] = J(300) } };
        action = services.GetRequiredKeyedService<ActionSettingsControlBase>("myscreendraw.action");
        Set(action, typeof(ActionSettingsControlBase), timer); window = Mount(action);
        var minutes = Find<NumericUpDown>(action, "DurationMinutes"); var seconds = Find<NumericUpDown>(action, "DurationSeconds");
        Check(minutes.Value == 5 && seconds.Value == 0, "existing seconds display as minutes and seconds");
        minutes.Value = 2; seconds.Value = 15;
        Check(timer.Arguments["value"].GetInt32() == 135, "duration persists original seconds protocol");
        Snapshot(window, "timer-action");
        minutes.Value = 0; seconds.Value = 0;
        Check(timer.Arguments["value"].GetInt32() == 1, "zero duration cannot create invalid action");
        minutes.Value = 99; seconds.Value = 59;
        Check(timer.Arguments["value"].GetInt32() == 5999, "max duration preserved");
        Check(((ScrollViewer)action.Content!).Extent.Width <= ((ScrollViewer)action.Content!).Viewport.Width + 1, "narrow action has no horizontal overflow");
        window.Close();

        var configuration = new TriggerConfiguration { State = "ppt.active", Mode = "leave", Operator = "ne", Value = J(false) };
        var trigger = services.GetRequiredKeyedService<TriggerSettingsControlBase>("myscreendraw.state");
        Set(trigger, typeof(TriggerSettingsControlBase), configuration); window = Mount(trigger);
        Check(configuration.Operator == "ne" && configuration.Mode == "leave" && !configuration.Value.GetBoolean(), "opening preserves legacy negative condition");
        var scenarios = Find<ComboBox>(trigger, "TriggerScenarios");
        scenarios.SelectedItem = EditorText.Scenarios.Single(s => s.Label == "PPT 结束放映时"); Dispatcher.UIThread.RunJobs();
        Check(configuration.State == "ppt.active" && configuration.Mode == "enter" && configuration.Operator == "eq" && !configuration.Value.GetBoolean(), "preset writes exact stopped condition");
        Check(Find<TextBlock>(trigger, "ConditionSummary").Text!.Contains("未检测到放映"), "preset summary matches saved value");
        Snapshot(window, "ppt-trigger");
        scenarios.SelectedItem = EditorText.Scenarios.Single(s => s.Label == "白板翻页时"); Dispatcher.UIThread.RunJobs();
        Check(configuration.State == "page.current" && configuration.Mode == "changed", "page preset ignores target values");
        Check(!trigger.GetLogicalDescendants().OfType<NumericUpDown>().Any(), "changed mode hides irrelevant numeric target");
        Check(((ScrollViewer)trigger.Content!).Extent.Width <= ((ScrollViewer)trigger.Content!).Viewport.Width + 1, "narrow trigger has no horizontal overflow");
        window.Close();

        var unavailable = new ActionConfiguration { Action = "future.action", Arguments = new() { ["untouched"] = J(42) } };
        action = services.GetRequiredKeyedService<ActionSettingsControlBase>("myscreendraw.action");
        Set(action, typeof(ActionSettingsControlBase), unavailable); window = Mount(action);
        Find<TextBox>(action, "CapabilitySearch").Text = "PPT"; Dispatcher.UIThread.RunJobs();
        Check(unavailable.Action == "future.action" && unavailable.Arguments["untouched"].GetInt32() == 42, "unknown imported action not silently replaced");
        window.Close();

        var page = new ConnectionSettingsPage(bridge); window = Mount(page, 420);
        var pairingInput = Find<TextBox>(page, "PairingInput");
        Check(pairingInput.PasswordChar == '●', "pairing remains masked");
        Check(!Find<Button>(page, "ConnectButton").IsEnabled, "empty connection input has clear disabled action");
        Check(!Find<Button>(page, "CancelConnectionButton").IsVisible, "cancel only appears while connecting");
        Check(Find<TextBlock>(page, "ConnectionStatus").Text!.Contains("已连接"), "connection status separates paired and connected");
        Snapshot(window, "connection-guide");
        window.Close(); Dispatcher.UIThread.RunJobs();

        var pendingReply = new TaskCompletionSource<HttpResponseMessage>(TaskCreationOptions.RunContinuationsAsynchronously);
        var store = new PairingStore(Path.Combine(output, "connection-ui-pairing"));
        using (var connection = new BridgeService(store, new BridgeClient(new DelayedHandler(request =>
            request.RequestUri!.Port == 45678 ? Task.FromResult(Reply()) : pendingReply.Task))))
        {
            var oldPairing = new Pairing("http://127.0.0.1:45678", new string('b', 43));
            connection.Pair(oldPairing.Serialize()).GetAwaiter().GetResult();
            page = new ConnectionSettingsPage(connection); window = Mount(page, 420);
            Find<TextBox>(page, "PairingInput").Text = new Pairing("http://127.0.0.1:45679", new string('c', 43)).Serialize();
            var connect = Find<Button>(page, "ConnectButton");
            connect.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            Check(!connect.IsEnabled && Find<Button>(page, "CancelConnectionButton").IsVisible, "connecting exposes only relevant cancel button");
            Find<Button>(page, "CancelConnectionButton").RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            pendingReply.SetResult(Reply());
            var deadline = DateTime.UtcNow.AddSeconds(5);
            while (!connect.IsEnabled && DateTime.UtcNow < deadline) { Dispatcher.UIThread.RunJobs(); Thread.Sleep(5); }
            Check(connect.IsEnabled && !Find<Button>(page, "CancelConnectionButton").IsVisible, "cancel restores connection editor");
            Check(store.Load() == oldPairing && connection.HasPairing, "cancelling new attempt retains old encrypted pairing");
            Check(Find<TextBlock>(page, "ConnectionResult").Text!.Contains("原连接仍然保留"), "cancel explains retained connection");
            window.Close(); connection.Disconnect();
        }
        File.WriteAllText(Path.Combine(output, "usability-results.json"), JsonSerializer.Serialize(new { assertions = count, headless = true, runs_inside_classisland_process = false }));
        return count;
    }
    private static HttpResponseMessage Reply() => new(HttpStatusCode.OK)
    { Content = new StringContent("{\"ok\":true,\"state\":{\"app.connected\":true}}", Encoding.UTF8, "application/json") };
    private sealed class DelayedHandler(Func<HttpRequestMessage, Task<HttpResponseMessage>> response) : HttpMessageHandler
    {
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken token) => response(request);
    }
}
