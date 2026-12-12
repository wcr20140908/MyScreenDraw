// SPDX-License-Identifier: GPL-3.0-or-later
using System.Reflection;
using System.Text.Json;

namespace MyScreenDraw.Automation;

public sealed class Choice
{
    public JsonElement Value { get; set; }
    public string Label { get; set; } = "";
    public override string ToString() => Label;
}

public sealed class Field
{
    public string Id { get; set; } = "";
    public string Name { get; set; } = "value";
    public string Label { get; set; } = "";
    public string Type { get; set; } = "string";
    public decimal? Minimum { get; set; }
    public decimal? Maximum { get; set; }
    public decimal? Step { get; set; }
    public int Decimals { get; set; } = 2;
    public JsonElement Default { get; set; }
    public List<Choice> Options { get; set; } = [];
    public override string ToString() => Label;
    public JsonElement Initial => Default.ValueKind != JsonValueKind.Undefined ? Default :
        Type == "boolean" ? JsonSerializer.SerializeToElement(true) :
        Type is "integer" or "number" ? JsonSerializer.SerializeToElement(0) : JsonSerializer.SerializeToElement("");
}

public sealed class ActionDefinition
{
    public string Id { get; set; } = "";
    public string Label { get; set; } = "";
    public string Note { get; set; } = "";
    public bool Available { get; set; } = true;
    public List<Field> Fields { get; set; } = [];
    public override string ToString() => Label + (Available ? "" : "（当前版本不可用）");
}

public sealed class CapabilityCatalog
{
    public int Protocol { get; set; }
    public List<ActionDefinition> Actions { get; set; } = [];
    public List<Field> States { get; set; } = [];
    public static readonly JsonSerializerOptions JsonOptions = new() { PropertyNameCaseInsensitive = true };
    public static CapabilityCatalog Embedded()
    {
        using var stream = typeof(CapabilityCatalog).Assembly.GetManifestResourceStream("ClassIsland.MyScreenDraw.catalog.json")
            ?? throw new InvalidOperationException("功能清单缺失，请重新安装插件。");
        return JsonSerializer.Deserialize<CapabilityCatalog>(stream, JsonOptions)!;
    }
}
