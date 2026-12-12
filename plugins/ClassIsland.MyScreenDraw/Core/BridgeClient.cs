// SPDX-License-Identifier: GPL-3.0-or-later
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

namespace MyScreenDraw.Automation;

public sealed class BridgeClient : IDisposable
{
    private readonly HttpClient _http;
    public BridgeClient(HttpMessageHandler? handler = null)
    {
        _http = new HttpClient(handler ?? new HttpClientHandler { AllowAutoRedirect = false, UseProxy = false });
        _http.Timeout = TimeSpan.FromSeconds(3);
    }
    public async Task<JsonElement> Request(Pairing pairing, string route, object? body, CancellationToken cancellation)
    {
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(cancellation);
        timeout.CancelAfter(TimeSpan.FromSeconds(3));
        cancellation = timeout.Token;
        // Pairing is revalidated here as well, so callers cannot pass an unvalidated record.
        pairing = Pairing.Parse(pairing.Serialize());
        if (route is not ("/api/v1/state" or "/api/v1/catalog" or "/api/v1/action") &&
            !System.Text.RegularExpressions.Regex.IsMatch(route, @"\A/api/v1/receipts/[a-zA-Z0-9_-]{8,64}\z"))
            throw new InvalidOperationException("不支持的联动请求。");
        using var request = new HttpRequestMessage(body == null ? HttpMethod.Get : HttpMethod.Post, pairing.Endpoint + route);
        request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", pairing.Key);
        if (body != null)
        {
            var raw = JsonSerializer.Serialize(body);
            if (Encoding.UTF8.GetByteCount(raw) > 8192) throw new InvalidOperationException("操作参数过长。");
            request.Content = new StringContent(raw, Encoding.UTF8, "application/json");
        }
        using var response = await _http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, cancellation);
        if ((int)response.StatusCode is >= 300 and < 400) throw new InvalidOperationException("连接被重定向，请重新配对。");
        if (response.Content.Headers.ContentLength > 262144) throw new InvalidOperationException("软件返回的信息过长。");
        using var stream = await response.Content.ReadAsStreamAsync(cancellation);
        using var output = new MemoryStream();
        var buffer = new byte[8192];
        int read;
        while ((read = await stream.ReadAsync(buffer, cancellation)) != 0)
        {
            if (output.Length + read > 262144) throw new InvalidOperationException("软件返回的信息过长。");
            output.Write(buffer, 0, read);
        }
        using var document = JsonDocument.Parse(output.ToArray(), new JsonDocumentOptions { MaxDepth = 20 });
        if (document.RootElement.ValueKind != JsonValueKind.Object) throw new InvalidOperationException("软件返回的信息格式不正确。");
        return document.RootElement.Clone();
    }
    public async Task<string> Execute(Pairing pairing, ActionConfiguration action, CancellationToken cancellation)
    {
        var id = Guid.NewGuid().ToString("N");
        var request = new { id, action = action.Action, arguments = action.Arguments };
        JsonElement reply;
        try { reply = await Request(pairing, "/api/v1/action", request, cancellation); }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException && !cancellation.IsCancellationRequested)
        {
            // Re-use exactly the same ID. The application deduplicates any request that reached it.
            reply = await Request(pairing, "/api/v1/action", request, cancellation);
        }
        for (var i = 0; Error(reply) == "pending" && i < 16; i++)
        {
            await Task.Delay(250, cancellation);
            reply = await Request(pairing, "/api/v1/receipts/" + id, null, cancellation);
        }
        EnsureOk(reply);
        return reply.TryGetProperty("status", out var status) && status.GetString() == "queued"
            ? "已把操作交给 PPT；请以放映状态变化为准。" : "操作已完成。";
    }
    public static string Error(JsonElement reply) => reply.TryGetProperty("error", out var error) && error.ValueKind == JsonValueKind.String ? error.GetString()! : "unknown";
    public static void EnsureOk(JsonElement reply)
    {
        if (!reply.TryGetProperty("ok", out var ok) || ok.ValueKind != JsonValueKind.True)
            throw new InvalidOperationException(ErrorText(Error(reply)));
    }
    public static string ErrorText(string code) => code switch
    {
        "pairing_required" => "配对信息已失效，请重新复制并连接。",
        "disabled" => "MyScreenDraw 已关闭自动化连接。",
        "expired" => "操作等待超时，尚未执行。",
        "pending" => "操作仍在处理中，暂时无法确认结果。请查看软件状态。",
        "input_busy" => "当前正在书写或编辑，本次自动化未执行。",
        "section_shape_unavailable" => "当前几何体和尺寸没有此形状的可用切面，请选择其他截面形状。",
        "section_position_unavailable" => "当前截面不能移动。请先选择可移动的截面形状，再调整位置。",
        "cube_support_required" => "方块需要下层支撑；上方还有方块时不能移除。本次摆放未改变。",
        "app_hidden" => "主界面已隐藏，请先添加“显示主界面”行动，再折叠或展开工具栏。",
        "classroom_locked" => "课堂保护已锁定，本次自动化未执行。",
        "teaching_isolated" => "教学演示或练习正在运行，本次自动化未执行。",
        "whiteboard_required" => "此操作需要先进入普通白板。",
        "dual_board_required" => "此操作需要先开启双人白板。",
        "ppt_active" => "PPT 放映期间不能切换到普通白板。",
        "ppt_unavailable" or "ppt_command_rejected" => "未找到可控制的 PPT 放映。",
        "page_out_of_range" => "目标页面不存在。",
        "page_limit" => "已达到页面数量上限，本次没有新建或复制页面。",
        "profile_not_found" => "对应序号的课堂档案不存在。",
        "feature_unavailable" => "当前软件版本不支持此操作。",
        "unsupported_action" or "invalid_arguments" => "操作配置无效，请在行动编辑器中重新选择。",
        "receipt_capacity" => "短时间内操作过多，请稍后重试。",
        _ => "操作未完成。请检查 MyScreenDraw 的连接状态与当前界面。"
    };
    public void Dispose() => _http.Dispose();
}
