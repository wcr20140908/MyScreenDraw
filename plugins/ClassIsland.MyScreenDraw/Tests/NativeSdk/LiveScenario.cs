// SPDX-License-Identifier: GPL-3.0-or-later
using System.Reflection;
using System.Text.Json;
using ClassIsland.Core.Abstractions.Automation;
using ClassIsland.Core.Extensions.Registry;
using ClassIsland.Shared.Models.Automation;
using Microsoft.Extensions.DependencyInjection;
using MyScreenDraw.Automation;

internal static class LiveScenario
{
    public static async Task RunIsolated(string[] args)
    {
        if (args.Length != 2) throw new ArgumentException("--execute-stdin <isolated-scenario.json> <report.json>");
        var pairing = Pairing.Parse(await Console.In.ReadLineAsync() ?? "");
        var directory = Path.Combine(Path.GetTempPath(), "MyScreenDraw-native-sdk-" + Guid.NewGuid().ToString("N"));
        var store = new PairingStore(directory);
        try
        {
            store.Save(pairing);
            await Run([directory, args[0], args[1]]);
        }
        finally
        {
            store.Clear();
            if (Directory.Exists(directory)) Directory.Delete(directory);
        }
    }

    public static async Task Run(string[] args)
    {
        if (args.Length != 3) throw new ArgumentException("--execute <existing-plugin-pairing-folder> <scenario.json> <report.json>");
        var store = new PairingStore(Path.GetFullPath(args[0]));
        var pairing = store.Load() ?? throw new InvalidOperationException("Existing paired plugin configuration required; helper never changes pairing.");
        using var bridge = new BridgeService(store);
        using var client = new BridgeClient();
        var services = new ServiceCollection();
        services.AddSingleton(bridge);
        services.AddAction<MyScreenDrawAction, ActionEditor>();
        using var provider = services.BuildServiceProvider();
        using var document = JsonDocument.Parse(await File.ReadAllTextAsync(args[1]));
        var results = new List<object>();
        var failures = 0;
        foreach (var step in document.RootElement.GetProperty("actions").EnumerateArray())
        {
            var configuration = step.Deserialize<ActionConfiguration>(CapabilityCatalog.JsonOptions)!;
            var action = provider.GetRequiredKeyedService<ActionBase>("myscreendraw.action");
            var item = new ActionItem { Id = "myscreendraw.action", Settings = configuration };
            using var cancel = new CancellationTokenSource(TimeSpan.FromSeconds(15));
            var set = new ActionSet { Name = "MyScreenDraw 6.5 verification", IsRevertEnabled = false };
            typeof(ActionSet).GetField("InterruptCts", BindingFlags.Instance | BindingFlags.NonPublic)!.SetValue(set, cancel);
            string result, message;
            try
            {
                await action.InvokeAsync(item, set, false);
                result = "completed"; message = bridge.LastActionResult;
                var response = await client.Request(pairing, "/api/v1/state", null, cancel.Token);
                BridgeClient.EnsureOk(response);
                if (step.TryGetProperty("expect", out var expected))
                    foreach (var property in expected.EnumerateObject())
                        if (!response.GetProperty("state").TryGetProperty(property.Name, out var actual) || !Conditions.Same(actual, property.Value))
                            throw new InvalidOperationException("State assertion failed: " + property.Name);
                if (step.TryGetProperty("expectedError", out _)) throw new InvalidOperationException("Expected rejection did not occur.");
            }
            catch (Exception error)
            {
                if (step.TryGetProperty("expectedError", out var code) && error.Message == BridgeClient.ErrorText(code.GetString()!))
                { result = "expected-rejection"; message = error.Message; }
                else { result = "failed"; message = error.Message; failures++; }
            }
            results.Add(new { action = configuration.Action, result, message, item.IsCompleted, item.IsWorking });
            Console.WriteLine(result + " " + configuration.Action);
        }
        await File.WriteAllTextAsync(args[2], JsonSerializer.Serialize(new { native_actionbase = true,
            runs_inside_classisland_process = false, total = results.Count, failures, results }, new JsonSerializerOptions { WriteIndented = true }));
        if (failures > 0) throw new InvalidOperationException($"{failures} verification steps failed; see report.");
    }
}
