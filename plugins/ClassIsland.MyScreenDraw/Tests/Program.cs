// SPDX-License-Identifier: GPL-3.0-or-later
using System.Net;
using System.Text;
using System.Text.Json;
using MyScreenDraw.Automation;

if (args.SequenceEqual(["--gui-scenario"]))
{
    using var scenario = JsonDocument.Parse(Console.ReadLine() ?? "");
    var pairing = Pairing.Parse(scenario.RootElement.GetProperty("pairing").GetRawText());
    using var client = new BridgeClient();
    foreach (var request in scenario.RootElement.GetProperty("actions").EnumerateArray())
    {
        var configuration = request.Deserialize<ActionConfiguration>(CapabilityCatalog.JsonOptions)!;
        var result = await client.Execute(pairing, configuration, default);
        if (result != "操作已完成。") throw new Exception("GUI action did not complete: " + configuration.Action);
        Console.WriteLine("PASS action " + configuration.Action);
    }
    var state = await client.Request(pairing, "/api/v1/state", null, default);
    BridgeClient.EnsureOk(state);
    Console.WriteLine("PASS: .NET/Python/Qt real control scenario");
    return;
}

if (args.SequenceEqual(["--bridge-smoke"]))
{
    var pairing = Pairing.Parse(Console.ReadLine() ?? "");
    using var client = new BridgeClient();
    var state = await client.Request(pairing, "/api/v1/state", null, default);
    BridgeClient.EnsureOk(state);
    var capabilities = await client.Request(pairing, "/api/v1/catalog", null, default);
    BridgeClient.EnsureOk(capabilities);
    var result = await client.Execute(pairing, new ActionConfiguration { Action = "timer.target",
        Arguments = new() { ["value"] = JsonSerializer.SerializeToElement(45) } }, default);
    if (result != "操作已完成。") throw new Exception("Action did not complete");
    Console.WriteLine("PASS: Python/.NET live loopback protocol");
    return;
}

var passed = 0;
void Check(bool value, string name) { if (!value) throw new Exception("FAILED: " + name); passed++; }
void Reject(Action action, string name) { try { action(); } catch { passed++; return; } throw new Exception("FAILED rejection: " + name); }
async Task RejectAsync(Func<Task> action, string name) { try { await action(); } catch { passed++; return; } throw new Exception("FAILED rejection: " + name); }
JsonElement J(object? value) => JsonSerializer.SerializeToElement(value);
StateSnapshot State(object? value, string key = "page.current", bool connected = true, int age = 0) =>
    new(connected, DateTimeOffset.UtcNow.AddSeconds(-age), new Dictionary<string, JsonElement> { [key] = J(value) });
var valid = new Pairing("http://127.0.0.1:45678", new string('a', 43));
Check(Pairing.Parse(valid.Serialize()) == valid, "valid pairing");
foreach (var endpoint in new[] { "https://127.0.0.1:45678", "http://localhost:45678", "http://127.0.0.1:45678/", "http://127.0.0.1:0", "http://127.0.0.1:65536", "http://evil.test:443", "http://127.0.0.1:123@evil.test", "http://127.0.0.1:45678?x=1", "http://127.0.0.2:45678", "http://2130706433:45678" })
    Reject(() => Pairing.Parse(new Pairing(endpoint, valid.Key).Serialize()), "endpoint " + endpoint);
foreach (var key in new[] { "", new string('a', 31), new string('a', 129), valid.Key + "\r\nheader", valid.Key + "=" })
    Reject(() => Pairing.Parse(new Pairing(valid.Endpoint, key).Serialize()), "invalid key");
Reject(() => Pairing.Parse(valid.Serialize().Replace("\"protocol\":1", "\"protocol\":2")), "unknown protocol");
Reject(() => Pairing.Parse(valid.Serialize().Replace("\"protocol\":1", "\"protocol\":1,\"protocol\":1")), "duplicate keys");
Reject(() => Pairing.Parse(valid.Serialize().Replace("\"protocol\":1", "\"protocol\":1,\"extra\":true")), "extra keys");
Reject(() => Pairing.Parse("[]"), "array pairing");
Check(!valid.ToString().Contains(valid.Key), "redacted pairing display");

var rule = new ConditionConfiguration { State = "page.current", Operator = "ge", Value = J(2) };
Check(Conditions.Matches(State(3), rule), "numeric comparison");
Check(!Conditions.Matches(State("3"), rule), "no implicit numeric coercion");
Check(!Conditions.Matches(State(3, connected: false), rule), "disconnected rule false");
Check(!Conditions.Matches(State(3, age: 20), rule), "stale rule false");
rule.Operator = "ne";
Check(!Conditions.Matches(State(null), rule), "null not unequal");
Check(!Conditions.Matches(State(3, connected: false), rule), "disconnected not unequal");
Check(!Conditions.Matches(State("3"), rule), "type mismatch not unequal");
Check(Conditions.Matches(State(3), rule), "same type unequal");
foreach (var (op, expected) in new[] { ("eq", false), ("ne", true), ("lt", false), ("le", false), ("gt", true), ("ge", true), ("invalid", false) })
{ rule.Operator = op; Check(Conditions.Matches(State(3), rule) == expected, op); }
var trigger = new TriggerConfiguration { State = "page.current", Operator = "ge", Value = J(2), Mode = "enter" };
Check(Conditions.Fires(State(1), State(2), trigger), "threshold enters");
Check(!Conditions.Fires(State(2), State(3), trigger), "no repeated threshold trigger");
Check(!Conditions.Fires(StateSnapshot.Disconnected, State(3), trigger), "initial baseline is silent");
Check(!Conditions.Fires(State(3), StateSnapshot.Disconnected, trigger), "disconnect is not value change");
trigger.Mode = "leave";
Check(Conditions.Fires(State(3), State(1), trigger), "threshold leaves");
trigger.Mode = "changed";
Check(Conditions.Fires(State(1), State(2), trigger), "changed");
Check(!Conditions.Fires(State(2), State(2), trigger), "unchanged");
trigger.State = "app.connected";
Check(Conditions.Fires(StateSnapshot.Disconnected, State(1), trigger), "connection gained");
Check(Conditions.Fires(State(1), StateSnapshot.Disconnected, trigger), "connection lost");
Check(Conditions.Fires(State(1, age: 20), StateSnapshot.Disconnected, trigger), "delayed connection loss still triggers");

var catalog = CapabilityCatalog.Embedded();
Check(catalog.Protocol == 1 && catalog.Actions.Count >= 60 && catalog.States.Count >= 70, "complete catalog");
Check(catalog.Actions.Select(a => a.Id).Distinct().Count() == catalog.Actions.Count, "unique actions");
Check(catalog.States.Select(s => s.Id).Distinct().Count() == catalog.States.Count, "unique states");
Check(catalog.Actions.All(a => a.Fields.All(f => f.Initial.ValueKind != JsonValueKind.Undefined)), "all editor defaults");
Check(catalog.Actions.Count == 106 && catalog.States.Count == 160, "6.5 expanded capability counts");
var dimensions = catalog.Actions.Single(a => a.Id == "geometry.dimensions");
Check(dimensions.Fields.Count == 3 && dimensions.Fields.All(f => f.Type == "number" && f.Minimum == .3m && f.Maximum == 5 && f.Decimals == 2), "fractional geometry dimensions");
var position = catalog.Actions.Single(a => a.Id == "geometry.section_position").Fields.Single();
Check(position.Decimals == 1 && position.Step == .1m && position.Maximum == 100, "section position precision");
Check(catalog.Actions.Single(a => a.Id == "dual.tool").Fields.Last().Options.Count == 7, "all normal tools on either side");
foreach (var side in new[] { "left", "right" })
    foreach (var state in new[] { "page.current", "page.count", "marker.color", "eraser.size", "history.can_undo", "app.busy" })
        Check(catalog.States.Any(s => s.Id == $"dual.{side}.{state}"), "side state " + side + state);
foreach (var key in new[] { "cubes.cell", "cubes.generate", "cubes.show_count", "cubes.show_views", "geometry.rotation", "geometry.pan" })
    Check(catalog.Actions.Any(a => a.Id == key), "added action " + key);
var decimalRule = new ConditionConfiguration { State = "geometry.width", Operator = "ge", Value = J(1.25m) };
foreach (var action in catalog.Actions)
{
    var parameters = action.Fields.ToDictionary(f => f.Name, f => f.Initial);
    Check(EditorText.ActionSummary(action, parameters).StartsWith("执行："), "readable action summary " + action.Id);
    Check(!string.IsNullOrWhiteSpace(EditorText.Group(action.Id)), "action category " + action.Id);
}
var visibleAction = catalog.Actions.Single(a => a.Id == "app.visible");
Check(EditorText.ActionSummary(visibleAction, new Dictionary<string, JsonElement> { ["value"] = J(false) }) == "执行：隐藏主界面。", "hide means hide, not an unchecked yes");
var targetAction = catalog.Actions.Single(a => a.Id == "timer.target");
Check(EditorText.ActionSummary(targetAction, new Dictionary<string, JsonElement> { ["value"] = J(125) }).Contains("2 分 5 秒"), "human duration");
foreach (var scenario in EditorText.Scenarios)
{
    var configured = new TriggerConfiguration(); scenario.Apply(configured);
    var first = scenario.Value.HasValue ? J(!scenario.Value.Value) : J(1);
    var next = scenario.Value.HasValue ? J(scenario.Value.Value) : J(2);
    if (scenario.State == "app.connected")
        Check(Conditions.Fires(State(0, connected: !scenario.Value!.Value), State(0, connected: scenario.Value.Value), configured), "connection preset " + scenario.Label);
    else
        Check(Conditions.Fires(State(first, scenario.State), State(next, scenario.State), configured), "trigger preset " + scenario.Label);
}
var negativeBoolean = new ConditionConfiguration { State = "ppt.active", Operator = "ne", Value = J(true) };
Check(EditorText.ConditionSummary(catalog, negativeBoolean, false).Contains("未检测到放映"), "legacy not-true summary retains meaning");
Check(Conditions.Matches(State(false, "ppt.active"), negativeBoolean), "boolean not true accepts false");
Check(!Conditions.Matches(State(true, "ppt.active"), negativeBoolean), "boolean not true rejects true");
Check(!Conditions.Matches(State("false", "ppt.active"), negativeBoolean), "boolean not true rejects text");
foreach (var key in new[] { "geometry.solid", "geometry.highlight", "geometry.section", "dual.left.tool", "dual.right.tool" })
    Check(EditorText.StateInput(catalog, catalog.States.Single(s => s.Id == key)).Type == "enum", "state uses readable choices " + key);
Check(Conditions.Matches(State(1.3m, "geometry.width"), decimalRule), "decimal state numeric comparison");
Check(!Conditions.Matches(State(1.2m, "geometry.width"), decimalRule), "decimal comparison below threshold");
var decimalTrigger = new TriggerConfiguration { State = "geometry.width", Operator = "ge", Value = J(1.25m), Mode = "enter" };
Check(Conditions.Fires(State(1.2m, "geometry.width"), State(1.3m, "geometry.width"), decimalTrigger), "decimal threshold transition");
foreach (var code in new[] { "section_position_unavailable", "cube_support_required", "page_limit" })
    Check(BridgeClient.ErrorText(code) != BridgeClient.ErrorText("unknown"), "specific feedback " + code);

var seen = new List<string>();
using (var client = new BridgeClient(new FakeHandler(async request =>
{
    Check(request.RequestUri!.Host == "127.0.0.1", "numeric loopback only");
    Check(request.Headers.Authorization?.Parameter == valid.Key, "authenticated request");
    seen.Add(await request.Content!.ReadAsStringAsync());
    if (seen.Count == 1) throw new HttpRequestException("simulated dropped reply");
    return Response("{\"ok\":true,\"status\":\"completed\"}");
})))
{
    Check(await client.Execute(valid, new(), default) == "操作已完成。", "retry recovery");
    Check(seen.Count == 2 && seen[0] == seen[1], "retry keeps same ID and arguments");
}
var routes = new List<string>();
using (var client = new BridgeClient(new FakeHandler(request =>
{
    routes.Add(request.RequestUri!.AbsolutePath);
    return Task.FromResult(Response(routes.Count == 1 ? "{\"ok\":false,\"error\":\"pending\"}" : "{\"ok\":true,\"status\":\"queued\"}"));
})))
{
    Check((await client.Execute(valid, new(), default)).Contains("PPT"), "queued result not claimed completed");
    Check(routes.Count == 2 && routes[1].StartsWith("/api/v1/receipts/"), "pending uses receipt");
}
using (var client = new BridgeClient(new FakeHandler(_ => Task.FromResult(new HttpResponseMessage(HttpStatusCode.Redirect)))))
    await RejectAsync(() => client.Request(valid, "/api/v1/state", null, default), "redirect rejected");
using (var client = new BridgeClient(new FakeHandler(_ => Task.FromResult(Response(new string('x', 262145))))))
    await RejectAsync(() => client.Request(valid, "/api/v1/state", null, default), "oversized response rejected");
using (var client = new BridgeClient(new FakeHandler(_ => Task.FromResult(Response("[]")))))
    await RejectAsync(() => client.Request(valid, "/api/v1/state", null, default), "nonobject response rejected");
using (var client = new BridgeClient(new FakeHandler(_ => throw new Exception("must not reach network"))))
{
    await RejectAsync(() => client.Request(new("http://evil.test:80", valid.Key), "/api/v1/state", null, default), "revalidate constructed pairing");
    await RejectAsync(() => client.Request(valid, "/api/v1/../../evil", null, default), "unrecognized route");
    await RejectAsync(() => client.Request(valid, "/api/v1/action", new { value = new string('x', 10000) }, default), "oversized request");
}
if (OperatingSystem.IsWindows())
{
    var directory = Path.Combine(Path.GetTempPath(), "myscreendraw-plugin-test-" + Guid.NewGuid().ToString("N"));
    var store = new PairingStore(directory);
    try
    {
        store.Save(valid); Check(store.Load() == valid, "encrypted pairing round trip");
        Check(!Encoding.UTF8.GetString(File.ReadAllBytes(Path.Combine(directory, "pairing.dpapi"))).Contains(valid.Key), "no plaintext key");
        store.Clear(); Check(store.Load() == null, "unpair removes stored key");
    }
    finally { if (Directory.Exists(directory)) Directory.Delete(directory, false); }

    var delayedDirectory = Path.Combine(Path.GetTempPath(), "myscreendraw-delayed-pair-" + Guid.NewGuid().ToString("N"));
    var delayedStore = new PairingStore(delayedDirectory);
    var response = new TaskCompletionSource<HttpResponseMessage>(TaskCreationOptions.RunContinuationsAsynchronously);
    using var delayedBridge = new BridgeService(delayedStore, new BridgeClient(new FakeHandler(_ => response.Task)));
    try
    {
        var pendingPair = delayedBridge.Pair(valid.Serialize());
        delayedBridge.Disconnect();
        response.SetResult(Response("{\"ok\":true,\"state\":{\"app.connected\":true}}"));
        await RejectAsync(async () => await pendingPair, "cancel pairing while connection is in flight");
        Check(delayedStore.Load() == null && !delayedBridge.Current.Connected, "canceled pairing never reconnects or persists");
    }
    finally
    {
        delayedStore.Clear();
        if (Directory.Exists(delayedDirectory)) Directory.Delete(delayedDirectory, false);
    }

    var replaceDirectory = Path.Combine(Path.GetTempPath(), "myscreendraw-replace-pair-" + Guid.NewGuid().ToString("N"));
    var replaceStore = new PairingStore(replaceDirectory);
    var oldResponse = new TaskCompletionSource<HttpResponseMessage>(TaskCreationOptions.RunContinuationsAsynchronously);
    var newer = new Pairing("http://127.0.0.1:45679", new string('b', 43));
    using var replacementBridge = new BridgeService(replaceStore, new BridgeClient(new FakeHandler(request =>
        request.RequestUri!.Port == 45678 ? oldResponse.Task :
        Task.FromResult(Response("{\"ok\":true,\"state\":{\"app.connected\":true,\"page.current\":2}}")))));
    try
    {
        var olderPair = replacementBridge.Pair(valid.Serialize());
        await replacementBridge.Pair(newer.Serialize());
        oldResponse.SetResult(Response("{\"ok\":true,\"state\":{\"page.current\":1}}"));
        await RejectAsync(async () => await olderPair, "older connection cannot overwrite newer pairing");
        Check(replaceStore.Load() == newer && replacementBridge.Current.Values["page.current"].GetInt32() == 2, "newer pairing and snapshot preserved");
    }
    finally
    {
        replaceStore.Clear();
        if (Directory.Exists(replaceDirectory)) Directory.Delete(replaceDirectory, false);
    }
}
Console.WriteLine($"PASS: {passed} plugin contract assertions");
return;

static HttpResponseMessage Response(string body) => new(HttpStatusCode.OK) { Content = new StringContent(body, Encoding.UTF8, "application/json") };
sealed class FakeHandler(Func<HttpRequestMessage, Task<HttpResponseMessage>> handler) : HttpMessageHandler
{
    protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken) => handler(request);
}
