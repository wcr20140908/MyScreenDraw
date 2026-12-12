// SPDX-License-Identifier: GPL-3.0-or-later
using System.Text.Json;
using Microsoft.Extensions.Hosting;

namespace MyScreenDraw.Automation;

public sealed class BridgeService : BackgroundService
{
    private readonly PairingStore _store;
    private readonly BridgeClient _client;
    private readonly object _pairingGate = new();
    private long _pairingGeneration;
    private volatile Pairing? _pairing;
    private volatile StateSnapshot _current = StateSnapshot.Disconnected;
    private volatile CapabilityCatalog _catalog = CapabilityCatalog.Embedded();
    private volatile bool _catalogLoaded;
    private static readonly HashSet<string> AllowedStates = CapabilityCatalog.Embedded().States.Select(s => s.Id).ToHashSet();
    public StateSnapshot Current => _current;
    public bool HasPairing => _pairing is not null;
    public CapabilityCatalog Catalog => _catalog;
    public string Feedback { get; private set; } = "尚未连接。请先在 MyScreenDraw 中启用自动化，再复制配对信息。";
    public string LastActionResult { get; private set; } = "";
    public event Action<StateSnapshot, StateSnapshot>? StateChanged;
    public event Action? StatusChanged;
    public BridgeService(PairingStore store, BridgeClient? client = null)
    {
        _store = store;
        _client = client ?? new BridgeClient();
        try { _pairing = store.Load(); }
        catch { Feedback = "已保存的配对信息不可用，请重新配对。"; }
    }
    public async Task Pair(string text, CancellationToken cancellation = default)
    {
        var pairing = Pairing.Parse(text);
        long generation;
        lock (_pairingGate) generation = ++_pairingGeneration;
        var reply = await _client.Request(pairing, "/api/v1/state", null, cancellation);
        BridgeClient.EnsureOk(reply);
        var snapshot = ReadState(reply);
        lock (_pairingGate)
        {
            if (generation != _pairingGeneration) throw new OperationCanceledException("配对已取消。");
            cancellation.ThrowIfCancellationRequested();
            _store.Save(pairing);
            _pairing = pairing;
            _catalogLoaded = false;
            SetSnapshot(snapshot);
            Feedback = "连接成功。配对信息已为当前 Windows 用户加密保存。";
        }
        StatusChanged?.Invoke();
    }
    public void Disconnect()
    {
        lock (_pairingGate)
        {
            _pairingGeneration++;
            _pairing = null; _catalogLoaded = false;
            SetSnapshot(StateSnapshot.Disconnected); Feedback = "已取消配对。";
            _store.Clear();
        }
        StatusChanged?.Invoke();
    }
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        while (!stoppingToken.IsCancellationRequested)
        {
            var pairing = _pairing;
            if (pairing != null)
            {
                try
                {
                    var reply = await _client.Request(pairing, "/api/v1/state", null, stoppingToken);
                    BridgeClient.EnsureOk(reply);
                    ApplyIfPaired(pairing, () => SetSnapshot(ReadState(reply)));
                    if (!_catalogLoaded)
                    {
                        var data = await _client.Request(pairing, "/api/v1/catalog", null, stoppingToken);
                        BridgeClient.EnsureOk(data);
                        var catalog = data.GetProperty("catalog").Deserialize<CapabilityCatalog>(CapabilityCatalog.JsonOptions)!;
                        if (catalog.Protocol != 1 || catalog.Actions.Count > 300 || catalog.States.Count > 300)
                            throw new InvalidOperationException("软件版本与插件不兼容。");
                        ApplyIfPaired(pairing, () => { _catalog = catalog; _catalogLoaded = true; });
                    }
                    ApplyIfPaired(pairing, () => Feedback = "已连接 MyScreenDraw。");
                }
                catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested) { break; }
                catch
                {
                    ApplyIfPaired(pairing, () =>
                    {
                        SetSnapshot(StateSnapshot.Disconnected); _catalogLoaded = false;
                        Feedback = "连接中断。请确认 MyScreenDraw 已打开且允许自动化；更改配对后需重新连接。";
                    });
                }
                StatusChanged?.Invoke();
            }
            try { await Task.Delay(750, stoppingToken); } catch (OperationCanceledException) { break; }
        }
        SetSnapshot(StateSnapshot.Disconnected);
    }
    private static StateSnapshot ReadState(JsonElement reply)
    {
        var state = reply.GetProperty("state");
        if (state.ValueKind != JsonValueKind.Object) throw new InvalidOperationException();
        var values = state.EnumerateObject().Where(p => AllowedStates.Contains(p.Name) && p.Value.ValueKind is
            JsonValueKind.String or JsonValueKind.Number or JsonValueKind.True or JsonValueKind.False or JsonValueKind.Null)
            .ToDictionary(p => p.Name, p => p.Value.Clone());
        return new(true, DateTimeOffset.UtcNow, values);
    }
    private void SetSnapshot(StateSnapshot value)
    {
        var previous = _current; _current = value; StateChanged?.Invoke(previous, value);
    }
    private void ApplyIfPaired(Pairing pairing, Action update)
    {
        lock (_pairingGate)
            if (ReferenceEquals(_pairing, pairing)) update();
    }
    public async Task Execute(ActionConfiguration action, CancellationToken cancellation)
    {
        var pairing = _pairing ?? throw new InvalidOperationException("请先连接 MyScreenDraw。");
        if (!_catalog.Actions.Any(a => a.Id == action.Action && a.Available)) throw new InvalidOperationException("当前版本不支持此操作。");
        try { LastActionResult = await _client.Execute(pairing, action, cancellation); }
        catch (OperationCanceledException) { LastActionResult = "操作等待已取消；已送达的操作请以软件状态为准。"; throw; }
        catch (InvalidOperationException e) { LastActionResult = e.Message; throw; }
        catch { LastActionResult = "连接中断，无法确认操作结果。请检查 MyScreenDraw。"; throw new InvalidOperationException(LastActionResult); }
        finally { StatusChanged?.Invoke(); }
    }
    public override void Dispose()
    {
        lock (_pairingGate) { _pairingGeneration++; _pairing = null; _current = StateSnapshot.Disconnected; }
        base.Dispose(); _client.Dispose();
    }
}
