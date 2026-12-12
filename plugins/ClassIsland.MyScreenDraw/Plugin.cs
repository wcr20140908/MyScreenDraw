// SPDX-License-Identifier: GPL-3.0-or-later
using Avalonia.Threading;
using ClassIsland.Core.Abstractions;
using ClassIsland.Core.Abstractions.Automation;
using ClassIsland.Core.Attributes;
using ClassIsland.Core.Extensions.Registry;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

namespace MyScreenDraw.Automation;

[PluginEntrance]
public sealed class Plugin : PluginBase
{
    public override void Initialize(HostBuilderContext context, IServiceCollection services)
    {
        var bridge = new BridgeService(new PairingStore(PluginConfigFolder));
        services.AddSingleton(bridge);
        services.AddHostedService(sp => sp.GetRequiredService<BridgeService>());
        services.AddSettingsPage<ConnectionSettingsPage>();
        services.AddAction<MyScreenDrawAction, ActionEditor>();
        services.AddTrigger<MyScreenDrawTrigger, TriggerEditor>();
        services.AddRule<ConditionConfiguration, ConditionEditor>("myscreendraw.condition", "MyScreenDraw 状态", "\uef27",
            onHandle: settings => settings is ConditionConfiguration rule && Conditions.Matches(bridge.Current, rule));
    }
}

[ActionInfo("myscreendraw.action", "操作 MyScreenDraw", "\ue70f", true, "MyScreenDraw")]
public sealed class MyScreenDrawAction(BridgeService bridge) : ActionBase<ActionConfiguration>
{
    protected override async Task OnInvoke()
    {
        await base.OnInvoke();
        await bridge.Execute(Settings, InterruptCancellationToken);
    }
}

[TriggerInfo("myscreendraw.state", "MyScreenDraw 状态变化", "\uED55")]
public sealed class MyScreenDrawTrigger(BridgeService bridge) : TriggerBase<TriggerConfiguration>
{
    private int _generation;
    private bool _loaded;
    public override void Loaded()
    {
        if (_loaded) return;
        _loaded = true; _generation++; bridge.StateChanged += Changed;
    }
    public override void UnLoaded()
    {
        _loaded = false; _generation++; bridge.StateChanged -= Changed;
    }
    private void Changed(StateSnapshot previous, StateSnapshot current)
    {
        var generation = _generation;
        // ClassIsland automation callbacks run on its UI dispatcher, never the HTTP polling thread.
        Dispatcher.UIThread.Post(() =>
        {
            if (_loaded && generation == _generation && Conditions.Fires(previous, current, Settings)) Trigger();
        });
    }
}
