// SPDX-License-Identifier: GPL-3.0-or-later
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace MyScreenDraw.Automation;

public sealed record Pairing(string Endpoint, string Key)
{
    public static Pairing Parse(string text)
    {
        if (text.Length > 4096) throw new FormatException("配对信息过长，请重新复制。");
        try
        {
            using var document = JsonDocument.Parse(text, new JsonDocumentOptions { MaxDepth = 4 });
            var root = document.RootElement;
            if (root.ValueKind != JsonValueKind.Object) throw new FormatException();
            var names = root.EnumerateObject().Select(p => p.Name).ToArray();
            if (names.Length != 3 || names.Distinct().Count() != 3 ||
                !names.ToHashSet().SetEquals(["protocol", "endpoint", "key"]) || root.GetProperty("protocol").GetInt32() != 1)
                throw new FormatException();
            var endpoint = root.GetProperty("endpoint").GetString() ?? "";
            var key = root.GetProperty("key").GetString() ?? "";
            var match = Regex.Match(endpoint, @"\Ahttp://127\.0\.0\.1:([1-9][0-9]{0,4})\z");
            if (!match.Success || !int.TryParse(match.Groups[1].Value, out var port) || port > 65535 ||
                !Regex.IsMatch(key, @"\A[A-Za-z0-9_-]{32,128}\z")) throw new FormatException();
            return new(endpoint, key);
        }
        catch (Exception e) when (e is JsonException or InvalidOperationException or KeyNotFoundException or FormatException)
        { throw new FormatException("配对信息无效。请在 MyScreenDraw 的自动化设置中重新复制。"); }
    }
    public string Serialize() => JsonSerializer.Serialize(new { protocol = 1, endpoint = Endpoint, key = Key });
    public override string ToString() => "本机 MyScreenDraw 配对（密钥已隐藏）";
}

public sealed class PairingStore(string directory)
{
    private readonly string _path = Path.Combine(directory, "pairing.dpapi");
    public Pairing? Load()
    {
        if (!File.Exists(_path)) return null;
        if (new FileInfo(_path).Length > 8192) throw new IOException("配对文件异常，请重新配对。");
        return Pairing.Parse(Encoding.UTF8.GetString(Protect(File.ReadAllBytes(_path), false)));
    }
    public void Save(Pairing pairing)
    {
        var encrypted = Protect(Encoding.UTF8.GetBytes(pairing.Serialize()), true);
        Directory.CreateDirectory(Path.GetDirectoryName(_path)!);
        var temporary = _path + ".tmp";
        try { File.WriteAllBytes(temporary, encrypted); File.Move(temporary, _path, true); }
        finally { if (File.Exists(temporary)) File.Delete(temporary); }
    }
    public void Clear() { if (File.Exists(_path)) File.Delete(_path); }
    [StructLayout(LayoutKind.Sequential)] private struct Blob { public int Size; public IntPtr Data; }
    [DllImport("crypt32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool CryptProtectData(ref Blob input, string? description, IntPtr entropy, IntPtr reserved, IntPtr prompt, uint flags, out Blob output);
    [DllImport("crypt32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool CryptUnprotectData(ref Blob input, IntPtr description, IntPtr entropy, IntPtr reserved, IntPtr prompt, uint flags, out Blob output);
    [DllImport("kernel32.dll")] private static extern IntPtr LocalFree(IntPtr value);
    private static byte[] Protect(byte[] bytes, bool encrypt)
    {
        if (!OperatingSystem.IsWindows()) throw new PlatformNotSupportedException("本插件的安全配对保存目前支持 Windows。");
        var input = new Blob { Size = bytes.Length, Data = Marshal.AllocHGlobal(bytes.Length) };
        Blob output = default;
        try
        {
            Marshal.Copy(bytes, 0, input.Data, bytes.Length);
            var ok = encrypt ? CryptProtectData(ref input, null, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, 1, out output)
                             : CryptUnprotectData(ref input, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, 1, out output);
            if (!ok) throw new IOException("无法读写当前 Windows 用户的加密配对文件。");
            var result = new byte[output.Size]; Marshal.Copy(output.Data, result, 0, result.Length); return result;
        }
        finally
        {
            for (var i = 0; i < input.Size; i++) Marshal.WriteByte(input.Data, i, 0);
            Marshal.FreeHGlobal(input.Data);
            if (output.Data != IntPtr.Zero)
            {
                if (!encrypt) for (var i = 0; i < output.Size; i++) Marshal.WriteByte(output.Data, i, 0);
                LocalFree(output.Data);
            }
            Array.Clear(bytes);
        }
    }
}
