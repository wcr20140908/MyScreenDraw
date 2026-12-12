// SPDX-License-Identifier: GPL-3.0-or-later
using System.Text.Json;

namespace MyScreenDraw.Automation;

public sealed record StateSnapshot(bool Connected, DateTimeOffset ReceivedAt, IReadOnlyDictionary<string, JsonElement> Values)
{
    public static StateSnapshot Disconnected => new(false, DateTimeOffset.UtcNow, new Dictionary<string, JsonElement>());
    public bool Fresh => Connected && DateTimeOffset.UtcNow - ReceivedAt < TimeSpan.FromSeconds(4);
    public bool TryRead(string key, out JsonElement value)
    {
        if (key == "app.connected") { value = JsonSerializer.SerializeToElement(Fresh); return true; }
        value = default;
        return Fresh && Values.TryGetValue(key, out value) && value.ValueKind is not (JsonValueKind.Null or JsonValueKind.Undefined);
    }
}

public sealed class ActionConfiguration
{
    public string Action { get; set; } = "canvas.whiteboard";
    public Dictionary<string, JsonElement> Arguments { get; set; } = new() { ["value"] = JsonSerializer.SerializeToElement(true) };
}

public class ConditionConfiguration
{
    public string State { get; set; } = "app.connected";
    public string Operator { get; set; } = "eq";
    public JsonElement Value { get; set; } = JsonSerializer.SerializeToElement(true);
}

public sealed class TriggerConfiguration : ConditionConfiguration
{
    // enter = condition becomes true, leave = becomes false, changed = value changed.
    public string Mode { get; set; } = "enter";
}

public static class Conditions
{
    public static bool Same(JsonElement left, JsonElement right)
    {
        if (left.ValueKind != right.ValueKind) return false;
        return left.ValueKind switch
        {
            JsonValueKind.Number => left.TryGetDecimal(out var a) && right.TryGetDecimal(out var b) && a == b,
            JsonValueKind.String => left.GetString() == right.GetString(),
            JsonValueKind.True or JsonValueKind.False => true,
            _ => false
        };
    }
    public static bool Matches(StateSnapshot state, ConditionConfiguration rule)
    {
        if (!state.TryRead(rule.State, out var value)) return false;
        if (rule.Operator == "eq") return Same(value, rule.Value);
        if (rule.Operator == "ne") return (value.ValueKind == rule.Value.ValueKind ||
            value.ValueKind is JsonValueKind.True or JsonValueKind.False && rule.Value.ValueKind is JsonValueKind.True or JsonValueKind.False) && !Same(value, rule.Value);
        if (value.ValueKind != JsonValueKind.Number || rule.Value.ValueKind != JsonValueKind.Number ||
            !value.TryGetDecimal(out var a) || !rule.Value.TryGetDecimal(out var b)) return false;
        return rule.Operator switch { "lt" => a < b, "le" => a <= b, "gt" => a > b, "ge" => a >= b, _ => false };
    }
    public static bool Fires(StateSnapshot previous, StateSnapshot current, TriggerConfiguration rule)
    {
        // Connection edges describe observed connectivity, even when the previous sample has aged.
        if (rule.State == "app.connected")
        {
            var before = new StateSnapshot(true, DateTimeOffset.UtcNow, new Dictionary<string, JsonElement> { ["connection"] = JsonSerializer.SerializeToElement(previous.Connected) });
            var after = new StateSnapshot(true, DateTimeOffset.UtcNow, new Dictionary<string, JsonElement> { ["connection"] = JsonSerializer.SerializeToElement(current.Connected) });
            return Fires(before, after, new TriggerConfiguration { State = "connection", Operator = rule.Operator, Value = rule.Value, Mode = rule.Mode });
        }
        // Loss/recovery of other state values is not a measured value transition.
        if (!previous.TryRead(rule.State, out var a) || !current.TryRead(rule.State, out var b)) return false;
        return rule.Mode switch
        {
            "changed" => !Same(a, b),
            "enter" => !Matches(previous, rule) && Matches(current, rule),
            "leave" => Matches(previous, rule) && !Matches(current, rule),
            _ => false
        };
    }
}
