// hook.cs —— copilot-token-optimizer 的快速 hook（Windows）。安装时用系统自带的 csc.exe 编译成 hook.exe，
// 每次工具调用不用再启动 PowerShell。算法与 core.ps1 逐行对应，输出完全一致（test.ps1 会逐字节比对）。
// 只用 C# 5 语法，兼容 .NET Framework 4.x 自带的编译器。
using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

public static class TokenOptimizerHook
{
    static readonly UTF8Encoding Utf8 = new UTF8Encoding(false);
    static readonly Regex AnsiRe = new Regex(@"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]");
    static readonly Regex DigitRe = new Regex(@"\d+");
    static readonly Regex ErrRe = new Regex(@"\b(errors?|exception|fail|failed|failure|failing|panic|traceback|fatal|assert|assertion|denied|cannot|undefined|not found|warn|warning)\b|\u9519\u8bef|\u5931\u8d25|\u5f02\u5e38|\u8b66\u544a", RegexOptions.IgnoreCase);
    const string DefaultSkip = @"^(view|grep|glob|edit|create|write|str_replace_editor|apply_patch|ask_user|update_todo|task|report_intent)$|retrieve_spill|token[-_]optimizer";

    public static int Main(string[] args)
    {
        try { Run(); } catch { }   // 任何异常都静默放行
        return 0;
    }

    static string Env(string name)
    {
        string v = Environment.GetEnvironmentVariable(name);
        return string.IsNullOrEmpty(v) ? null : v;
    }

    static void Run()
    {
        byte[] input;
        using (Stream stdin = Console.OpenStandardInput())
        using (MemoryStream ms = new MemoryStream())
        {
            stdin.CopyTo(ms);
            input = ms.ToArray();
        }
        if (input.Length < 1000) return;                      // 快速放行

        string home = Env("COPILOT_HOME") ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".copilot");
        string root = Env("TOKEN_OPTIMIZER_HOME") ?? Path.Combine(home, "token-optimizer");
        JavaScriptSerializer ser = new JavaScriptSerializer();
        ser.MaxJsonLength = int.MaxValue;
        ser.RecursionLimit = 1000;
        Dictionary<string, object> cfg = LoadConfig(root, ser);
        if (!GetBool(cfg, "enabled", true)) return;

        Dictionary<string, object> j = ser.DeserializeObject(Utf8.GetString(input)) as Dictionary<string, object>;
        if (j == null) return;
        string tool = Str(Field(j, "toolName", "tool_name")) ?? "";
        Dictionary<string, object> res = Field(j, "toolResult", "tool_result") as Dictionary<string, object>;
        if (res == null) return;
        string text = Field(res, "textResultForLlm", "text_result_for_llm") as string;
        string type = (Field(res, "resultType", "result_type") as string) ?? "success";
        if (string.IsNullOrEmpty(type)) type = "success";
        if (text == null || type != "success") return;
        string skip = GetStr(cfg, "skipTools", DefaultSkip);
        if (!string.IsNullOrEmpty(skip) && Regex.IsMatch(tool, skip, RegexOptions.IgnoreCase)) return;
        string archive = GetStr(cfg, "archiveRoot", "");
        if (archive == "") archive = Path.Combine(root, "spill");
        object a = Field(j, "toolArgs", "tool_input");
        if (a != null)
        {
            string argStr = (a as string) ?? ser.Serialize(a);
            if (Norm(argStr).Contains(Norm(archive))) return;   // 模型在读存档原文
        }
        string sid = Str(Field(j, "sessionId", "session_id"));

        string mode, outText, id;
        int n, fin;
        if (!Compress(text, cfg, archive, sid, out outText, out mode, out n, out fin, out id)) return;

        try
        {
            Directory.CreateDirectory(root);
            long now = (long)(DateTime.UtcNow - new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc)).TotalSeconds;
            string line = now + "\t" + tool + "\t" + mode + "\t" + n + "\t" + fin + "\t" + (n - fin) + "\n";
            File.AppendAllText(Path.Combine(root, "ledger.tsv"), line, Utf8);
        }
        catch { }

        string json = "{\"modifiedResult\":{\"resultType\":\"success\",\"textResultForLlm\":\"" + JsonEscape(outText) + "\"}}";
        byte[] b = Utf8.GetBytes(json);
        using (Stream stdout = Console.OpenStandardOutput())
        {
            stdout.Write(b, 0, b.Length);
            stdout.Flush();
        }
    }

    // ---------- 配置与 JSON 辅助 ----------
    static Dictionary<string, object> LoadConfig(string root, JavaScriptSerializer ser)
    {
        string file = Path.Combine(root, "config.json");
        try
        {
            if (File.Exists(file))
            {
                Dictionary<string, object> d = ser.DeserializeObject(File.ReadAllText(file, Utf8)) as Dictionary<string, object>;
                if (d != null) return d;
            }
        }
        catch { }
        return new Dictionary<string, object>();
    }
    static object Field(Dictionary<string, object> d, string a, string b)
    {
        object v;
        if (d.TryGetValue(a, out v)) return v;
        if (d.TryGetValue(b, out v)) return v;
        return null;
    }
    static string Str(object o) { return o == null ? null : Convert.ToString(o, CultureInfo.InvariantCulture); }
    static string GetStr(Dictionary<string, object> c, string k, string def)
    {
        object v; return (c.TryGetValue(k, out v) && v != null) ? Convert.ToString(v, CultureInfo.InvariantCulture) : def;
    }
    static int GetInt(Dictionary<string, object> c, string k, int def)
    {
        object v;
        if (c.TryGetValue(k, out v) && v != null) { try { return Convert.ToInt32(v, CultureInfo.InvariantCulture); } catch { } }
        return def;
    }
    static bool GetBool(Dictionary<string, object> c, string k, bool def)
    {
        object v;
        if (c.TryGetValue(k, out v) && v != null) { try { return Convert.ToBoolean(v, CultureInfo.InvariantCulture); } catch { } }
        return def;
    }
    static string Norm(string x) { return x.Replace("\\\\", "/").Replace("\\", "/").ToLowerInvariant(); }

    static string JsonEscape(string s)
    {
        StringBuilder sb = new StringBuilder(s.Length + 64);
        foreach (char ch in s)
        {
            switch (ch)
            {
                case '\\': sb.Append("\\\\"); break;
                case '"': sb.Append("\\\""); break;
                case '\n': sb.Append("\\n"); break;
                case '\r': sb.Append("\\r"); break;
                case '\t': sb.Append("\\t"); break;
                default:
                    if (ch < 0x20 || ch == (char)0x2028 || ch == (char)0x2029) sb.Append("\\u").Append(((int)ch).ToString("x4"));
                    else sb.Append(ch);
                    break;
            }
        }
        return sb.ToString();
    }

    static string Sha256(string s)
    {
        using (SHA256 sha = SHA256.Create())
        {
            byte[] h = sha.ComputeHash(Utf8.GetBytes(s));
            StringBuilder sb = new StringBuilder(64);
            foreach (byte x in h) sb.Append(x.ToString("x2"));
            return sb.ToString();
        }
    }
    static int CpLen(string s) { return Encoding.UTF32.GetByteCount(s) / 4; }
    static string Head(string s, int k)
    {
        if (s.Length <= k) return s;
        int i = k; if (char.IsLowSurrogate(s[i])) i--;
        return s.Substring(0, i);
    }
    static string Tail(string s, int k)
    {
        if (s.Length <= k) return s;
        int i = s.Length - k; if (char.IsLowSurrogate(s[i])) i++;
        return s.Substring(i);
    }

    // ---------- 规范化与合并 ----------
    static List<string> NormLines(string text)
    {
        string t = AnsiRe.Replace(text, "").Replace("\r\n", "\n");
        string[] parts = t.Split('\n');
        List<string> list = new List<string>(parts.Length);
        char[] ws = new char[] { ' ', '\t' };
        foreach (string p in parts)
        {
            string l = p;
            int k = l.LastIndexOf('\r');
            if (k >= 0) l = l.Substring(k + 1);
            list.Add(l.TrimEnd(ws));
        }
        return list;
    }

    static List<string> Merge(List<string> lines, bool similar)
    {
        List<string> o = new List<string>();
        int n = lines.Count, i = 0;
        while (i < n)
        {
            string li = lines[i];
            string key = similar ? DigitRe.Replace(li, "#") : li;
            int j = i + 1;
            while (j < n)
            {
                string kj = similar ? DigitRe.Replace(lines[j], "#") : lines[j];
                if (!string.Equals(kj, key, StringComparison.Ordinal)) break;
                j++;
            }
            int cnt = j - i;
            if (li.Length == 0) o.Add("");
            else if (cnt >= 3)
            {
                bool same = true;
                for (int k = i + 1; k < j; k++) if (!string.Equals(lines[k], li, StringComparison.Ordinal)) { same = false; break; }
                o.Add(li);
                if (same) o.Add("[line repeated x" + cnt + "]");
                else { o.Add("[... " + (cnt - 2) + " similar lines]"); o.Add(lines[j - 1]); }
            }
            else for (int k = i; k < j; k++) o.Add(lines[k]);
            i = j;
        }
        while (o.Count > 0 && o[0].Length == 0) o.RemoveAt(0);
        while (o.Count > 0 && o[o.Count - 1].Length == 0) o.RemoveAt(o.Count - 1);
        return o;
    }

    static string Body(List<string> L, int H, int T, int keep)
    {
        int c = L.Count;
        if (c == 0) return "";
        int[] lens = new int[c];
        int total = 0;
        for (int i = 0; i < c; i++) { lens[i] = CpLen(L[i]); total += lens[i] + 1; }
        total--;
        if (total <= H + T) return string.Join("\n", L);
        if (c == 1) return Head(L[0], H) + "\n[... 1 lines (" + (lens[0] - H - T) + " chars) omitted ...]\n" + Tail(L[0], T);
        int acc = 0, hi = 0;
        string head, tail;
        while (hi < c && acc + lens[hi] + 1 <= H) { acc += lens[hi] + 1; hi++; }
        if (hi == 0) { head = Head(L[0], H); hi = 1; }
        else head = string.Join("\n", L.GetRange(0, hi));
        acc = 0; int ti = c;
        while (ti - 1 >= hi && acc + lens[ti - 1] + 1 <= T) { ti--; acc += lens[ti] + 1; }
        if (ti == c) { tail = Tail(L[c - 1], T); ti = c - 1; }
        else tail = string.Join("\n", L.GetRange(ti, c - ti));
        int omc = total - CpLen(head) - CpLen(tail); if (omc < 0) omc = 0;
        int oml = ti - hi > 0 ? ti - hi : 1;
        string note = "[... " + oml + " lines (" + omc + " chars) omitted ...]";
        List<string> keys = new List<string>();
        string last = null;
        for (int i = hi; i < ti && keys.Count < keep; i++)
        {
            if (!ErrRe.IsMatch(L[i])) continue;
            string x = lens[i] > 300 ? Head(L[i], 300) + " \u2026" : L[i];
            if (x == last) continue;
            keys.Add(x); last = x;
        }
        string body = head + "\n" + note;
        if (keys.Count > 0) body += "\n[key lines from the omitted part]\n" + string.Join("\n", keys);
        return body + "\n" + tail;
    }

    // ---------- 压缩 + 存档 ----------
    static bool Compress(string text, Dictionary<string, object> cfg, string archive, string sid,
                         out string outText, out string mode, out int n, out int fin, out string id)
    {
        outText = null; mode = null; fin = 0; id = null;
        n = CpLen(text);
        if (n < GetInt(cfg, "smallResultChars", 1200)) return false;
        List<string> L = Merge(NormLines(text), GetBool(cfg, "collapseSimilar", true));
        int H, T, keep;
        if (n >= GetInt(cfg, "largeResultChars", 12000))
        {
            mode = "large";
            int pv = GetInt(cfg, "previewChars", 2000);
            H = (int)Math.Round(pv * 0.6); T = pv - H; keep = GetInt(cfg, "keepErrorLines", 60);
        }
        else
        {
            mode = "medium"; H = GetInt(cfg, "mediumHeadChars", 6000); T = GetInt(cfg, "mediumTailChars", 2000); keep = 0;
        }
        string body = Body(L, H, T, keep);
        id = Sha256(text);
        string file = Path.Combine(Path.Combine(archive, "artifacts"), id + ".txt");
        int bl = CpLen(body), saved = 0;
        string mk = "";
        for (int k = 0; k < 6; k++)
        {
            mk = "[SPILL_ID: sha256:" + id + "; mode=" + mode + "; original=" + n + "; saved=" + saved + "] Content was trimmed, not lost. Retrieve the complete original with retrieve_spill(spillId=\"sha256:" + id + "\") (supports offset/limit). If that tool is unavailable, view or grep this file instead: " + file;
            fin = bl + 2 + CpLen(mk);
            int ns = n - fin;
            if (ns == saved) break;
            saved = ns;
        }
        if (fin >= n) return false;
        outText = body + "\n\n" + mk;
        SaveArchive(archive, id, text, sid, file);   // 失败会抛异常 -> Main 吞掉 -> 原样放行
        return true;
    }

    static void SaveArchive(string archive, string id, string text, string sid, string file)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(file));
        bool ok = false;
        if (File.Exists(file)) { try { ok = Sha256(File.ReadAllText(file, Utf8)) == id; } catch { ok = false; } }
        if (!ok)
        {
            string tmp = file + "." + System.Diagnostics.Process.GetCurrentProcess().Id + "." + Guid.NewGuid().ToString("N").Substring(0, 8) + ".tmp";
            File.WriteAllText(tmp, text, Utf8);
            try
            {
                if (File.Exists(file)) File.Delete(file);
                File.Move(tmp, file);
            }
            catch
            {
                try { File.Delete(tmp); } catch { }
                if (!File.Exists(file)) throw;
            }
            if (Sha256(File.ReadAllText(file, Utf8)) != id) throw new IOException("archive verify failed");
        }
        else
        {
            try { File.SetLastWriteTime(file, DateTime.Now); } catch { }
        }
        if (!string.IsNullOrEmpty(sid))
        {
            string sdir = Path.Combine(Path.Combine(archive, "sessions"), Sha256(sid));
            Directory.CreateDirectory(sdir);
            File.AppendAllText(Path.Combine(sdir, "index.txt"), "sha256:" + id + "\n", Utf8);
        }
    }
}
