# core.ps1 —— copilot-token-optimizer 核心逻辑（Windows PowerShell 5.1 / PowerShell 7 通用，零依赖）
# 工具结果分级压缩 + 可恢复存档 + 取回 + 统计。参考 dsh-token-optimizer 的设计。
# 注意：本文件必须保存为 UTF-8 with BOM，否则 Windows PowerShell 5.1 会把中文读乱。

$script:TO_VERSION = '1.0.0'
$script:TOUtf8 = New-Object System.Text.UTF8Encoding $false
$script:TOHome = if ($env:USERPROFILE) { $env:USERPROFILE } else { [Environment]::GetFolderPath('UserProfile') }
$script:CopilotHome = if ($env:COPILOT_HOME) { $env:COPILOT_HOME } else { Join-Path $script:TOHome '.copilot' }
$script:TORoot = if ($env:TOKEN_OPTIMIZER_HOME) { $env:TOKEN_OPTIMIZER_HOME } else { Join-Path $script:CopilotHome 'token-optimizer' }

$script:TODefaults = [ordered]@{
  enabled             = $true
  smallResultChars    = 1200     # 短于此字符数：原样放行，不影响前缀缓存
  largeResultChars    = 12000    # 达到此字符数：large 模式，只留首尾预览
  mediumHeadChars     = 6000     # medium 模式保留开头字符数
  mediumTailChars     = 2000     # medium 模式保留结尾字符数
  previewChars        = 2000     # large 模式首尾预览总字符数
  keepErrorLines      = 60       # large 模式额外保留被省略部分的报错行（0 关闭）
  collapseSimilar     = $true    # 合并只差数字的连续行
  retentionDays       = 14       # 存档保留天数（0 = 永久）
  compactionThreshold = 0.625    # 提前自动压缩对话的阈值
  archiveRoot         = ''       # 留空 = <COPILOT_HOME>\token-optimizer\spill
  skipTools           = '^(view|grep|glob|edit|create|write|str_replace_editor|apply_patch|ask_user|update_todo|task|report_intent)$|retrieve_spill|token[-_]optimizer'
}

$script:AnsiRe  = New-Object System.Text.RegularExpressions.Regex '\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]'
$script:DigitRe = New-Object System.Text.RegularExpressions.Regex '\d+'
$script:ErrRe   = New-Object System.Text.RegularExpressions.Regex ('\b(errors?|exception|fail|failed|failure|failing|panic|traceback|fatal|assert|assertion|denied|cannot|undefined|not found|warn|warning)\b|\u9519\u8bef|\u5931\u8d25|\u5f02\u5e38|\u8b66\u544a'), 'IgnoreCase'
$script:CtrlRe  = New-Object System.Text.RegularExpressions.Regex '[\x00-\x1f\u2028\u2029]'

function Get-TOConfig {
  $cfg = @{}
  foreach ($k in $script:TODefaults.Keys) { $cfg[$k] = $script:TODefaults[$k] }
  $file = Join-Path $script:TORoot 'config.json'
  if (Test-Path -LiteralPath $file) {
    try {
      $u = [IO.File]::ReadAllText($file, $script:TOUtf8) | ConvertFrom-Json
      foreach ($p in $u.PSObject.Properties) { $cfg[$p.Name] = $p.Value }
    } catch { }
  }
  if (-not $cfg.archiveRoot) { $cfg.archiveRoot = Join-Path $script:TORoot 'spill' }
  return $cfg
}

function Get-TOSha256([string]$s) {
  $sha = [Security.Cryptography.SHA256]::Create()
  try { $b = $sha.ComputeHash($script:TOUtf8.GetBytes($s)) } finally { $sha.Dispose() }
  return ([BitConverter]::ToString($b) -replace '-', '').ToLowerInvariant()
}

# 按 Unicode 字符（code point）计数，和 Mac 版、原插件一致
function Get-TOCpLen([string]$s) { return [int]([Text.Encoding]::UTF32.GetByteCount($s) / 4) }

function Get-TOHead([string]$s, [int]$k) {
  if ($s.Length -le $k) { return $s }
  $i = $k
  if ([char]::IsLowSurrogate($s[$i])) { $i-- }
  return $s.Substring(0, $i)
}
function Get-TOTail([string]$s, [int]$k) {
  if ($s.Length -le $k) { return $s }
  $i = $s.Length - $k
  if ([char]::IsLowSurrogate($s[$i])) { $i++ }
  return $s.Substring($i)
}

function ConvertTo-TOJsonString([string]$s) {
  $s = $s.Replace('\', '\\').Replace('"', '\"').Replace("`n", '\n').Replace("`r", '\r').Replace("`t", '\t')
  return $script:CtrlRe.Replace($s, { param($m) '\u{0:x4}' -f [int][char]$m.Value })
}

function ConvertFrom-TOJson([string]$s) {
  if ($PSVersionTable.PSVersion.Major -ge 6) { return ,($s | ConvertFrom-Json -AsHashtable -Depth 100) }
  Add-Type -AssemblyName System.Web.Extensions
  $ser = New-Object System.Web.Script.Serialization.JavaScriptSerializer
  $ser.MaxJsonLength = [int]::MaxValue
  $ser.RecursionLimit = 1000
  return ,$ser.DeserializeObject($s)
}
function ConvertTo-TOCompactJson($o) {
  if ($null -eq $o) { return '' }
  if ($o -is [string]) { return $o }
  if ($PSVersionTable.PSVersion.Major -ge 6) { return ($o | ConvertTo-Json -Compress -Depth 50) }
  Add-Type -AssemblyName System.Web.Extensions
  $ser = New-Object System.Web.Script.Serialization.JavaScriptSerializer
  $ser.MaxJsonLength = [int]::MaxValue
  return $ser.Serialize($o)
}
function Get-TOField($d, [string[]]$names) {
  if ($null -eq $d -or -not ($d -is [System.Collections.IDictionary])) { return $null }
  foreach ($n in $names) { if ($d.ContainsKey($n)) { return $d[$n] } }
  return $null
}

# ---------- 规范化与合并 ----------
function Get-TONormLines([string]$text) {
  $t = $script:AnsiRe.Replace($text, '').Replace("`r`n", "`n")
  $parts = $t.Split([char]10)
  $list = New-Object 'System.Collections.Generic.List[string]' ($parts.Length)
  $ws = [char[]](32, 9)
  foreach ($l in $parts) {
    $k = $l.LastIndexOf([char]13)          # 进度条：只保留最后一次刷新
    if ($k -ge 0) { $l = $l.Substring($k + 1) }
    $list.Add($l.TrimEnd($ws))
  }
  return ,$list
}

function Merge-TOLines($lines, [bool]$similar) {
  $out = New-Object 'System.Collections.Generic.List[string]'
  $n = $lines.Count; $i = 0
  while ($i -lt $n) {
    $li = $lines[$i]
    $key = if ($similar) { $script:DigitRe.Replace($li, '#') } else { $li }
    $j = $i + 1
    while ($j -lt $n) {
      $kj = if ($similar) { $script:DigitRe.Replace($lines[$j], '#') } else { $lines[$j] }
      if (-not [string]::Equals($kj, $key, [StringComparison]::Ordinal)) { break }
      $j++
    }
    $cnt = $j - $i
    if ($li.Length -eq 0) {
      $out.Add('')
    } elseif ($cnt -ge 3) {
      $same = $true
      for ($k = $i + 1; $k -lt $j; $k++) { if (-not [string]::Equals($lines[$k], $li, [StringComparison]::Ordinal)) { $same = $false; break } }
      $out.Add($li)
      if ($same) { $out.Add("[line repeated x$cnt]") }
      else { $out.Add("[... $($cnt - 2) similar lines]"); $out.Add($lines[$j - 1]) }
    } else {
      for ($k = $i; $k -lt $j; $k++) { $out.Add($lines[$k]) }
    }
    $i = $j
  }
  while ($out.Count -gt 0 -and $out[0].Length -eq 0) { $out.RemoveAt(0) }
  while ($out.Count -gt 0 -and $out[$out.Count - 1].Length -eq 0) { $out.RemoveAt($out.Count - 1) }
  return ,$out
}

# 按行保留头尾（与 Mac 版同一算法）
function Get-TOBody($L, [int]$H, [int]$T, [int]$keep) {
  $c = $L.Count
  if ($c -eq 0) { return '' }
  $lens = New-Object 'int[]' $c
  $total = 0
  for ($i = 0; $i -lt $c; $i++) { $lens[$i] = Get-TOCpLen $L[$i]; $total += $lens[$i] + 1 }
  $total--
  if ($total -le $H + $T) { return ($L -join "`n") }
  if ($c -eq 1) {
    return (Get-TOHead $L[0] $H) + "`n[... 1 lines ($($lens[0] - $H - $T) chars) omitted ...]`n" + (Get-TOTail $L[0] $T)
  }
  $acc = 0; $hi = 0
  while ($hi -lt $c -and ($acc + $lens[$hi] + 1) -le $H) { $acc += $lens[$hi] + 1; $hi++ }
  if ($hi -eq 0) { $head = Get-TOHead $L[0] $H; $hi = 1 }
  else { $head = ($L.GetRange(0, $hi) -join "`n") }
  $acc = 0; $ti = $c
  while (($ti - 1) -ge $hi -and ($acc + $lens[$ti - 1] + 1) -le $T) { $ti--; $acc += $lens[$ti] + 1 }
  if ($ti -eq $c) { $tail = Get-TOTail $L[$c - 1] $T; $ti = $c - 1 }
  else { $tail = ($L.GetRange($ti, $c - $ti) -join "`n") }
  $omc = $total - (Get-TOCpLen $head) - (Get-TOCpLen $tail); if ($omc -lt 0) { $omc = 0 }
  $oml = if ($ti - $hi -gt 0) { $ti - $hi } else { 1 }
  $note = "[... $oml lines ($omc chars) omitted ...]"
  $keys = New-Object 'System.Collections.Generic.List[string]'
  $last = $null
  for ($i = $hi; $i -lt $ti -and $keys.Count -lt $keep; $i++) {
    if (-not $script:ErrRe.IsMatch($L[$i])) { continue }
    $x = if ($lens[$i] -gt 300) { (Get-TOHead $L[$i] 300) + ' …' } else { $L[$i] }
    if ($x -ceq $last) { continue }
    $keys.Add($x); $last = $x
  }
  $body = $head + "`n" + $note
  if ($keys.Count -gt 0) { $body += "`n[key lines from the omitted part]`n" + ($keys -join "`n") }
  return $body + "`n" + $tail
}

# ---------- 存档 ----------
function Save-TOArchive($cfg, [string]$id, [string]$text, [string]$sessionId) {
  $dir = Join-Path $cfg.archiveRoot 'artifacts'
  [void][IO.Directory]::CreateDirectory($dir)
  $file = Join-Path $dir "$id.txt"
  $ok = $false
  if ([IO.File]::Exists($file)) { try { $ok = ((Get-TOSha256 ([IO.File]::ReadAllText($file, $script:TOUtf8))) -ceq $id) } catch { $ok = $false } }
  if (-not $ok) {
    $tmp = "$file.$PID.$(Get-Random).tmp"
    [IO.File]::WriteAllText($tmp, $text, $script:TOUtf8)
    try {
      if ([IO.File]::Exists($file)) { [IO.File]::Delete($file) }
      [IO.File]::Move($tmp, $file)
    } catch {
      try { [IO.File]::Delete($tmp) } catch { }
      if (-not [IO.File]::Exists($file)) { throw }
    }
    if ((Get-TOSha256 ([IO.File]::ReadAllText($file, $script:TOUtf8))) -cne $id) { throw 'archive verify failed' }
  } else {
    try { [IO.File]::SetLastWriteTime($file, [DateTime]::Now) } catch { }   # 刷新时间，避免被清理
  }
  if ($sessionId) {
    $sdir = Join-Path (Join-Path $cfg.archiveRoot 'sessions') (Get-TOSha256 $sessionId)
    [void][IO.Directory]::CreateDirectory($sdir)
    [IO.File]::AppendAllText((Join-Path $sdir 'index.txt'), "sha256:$id`n", $script:TOUtf8)
  }
  return $file
}

# ---------- 压缩 ----------
function Compress-TOText([string]$text, $cfg, [string]$sessionId) {
  $n = Get-TOCpLen $text
  if ($n -lt [int]$cfg.smallResultChars) { return $null }
  $L = Merge-TOLines (Get-TONormLines $text) ([bool]$cfg.collapseSimilar)
  if ($n -ge [int]$cfg.largeResultChars) {
    $mode = 'large'
    $H = [int][Math]::Round([int]$cfg.previewChars * 0.6); $T = [int]$cfg.previewChars - $H; $keep = [int]$cfg.keepErrorLines
  } else {
    $mode = 'medium'; $H = [int]$cfg.mediumHeadChars; $T = [int]$cfg.mediumTailChars; $keep = 0
  }
  $body = Get-TOBody $L $H $T $keep
  $id = Get-TOSha256 $text
  $file = Join-Path (Join-Path $cfg.archiveRoot 'artifacts') "$id.txt"
  $bl = Get-TOCpLen $body
  $saved = 0; $out = ''; $fin = 0
  for ($k = 0; $k -lt 6; $k++) {      # 让 marker 里的 saved 等于真实节省量
    $mk = "[SPILL_ID: sha256:$id; mode=$mode; original=$n; saved=$saved] Content was trimmed, not lost. Retrieve the complete original with retrieve_spill(spillId=`"sha256:$id`") (supports offset/limit). If that tool is unavailable, view or grep this file instead: $file"
    $fin = $bl + 2 + (Get-TOCpLen $mk)
    $ns = $n - $fin
    if ($ns -eq $saved) { break }
    $saved = $ns
  }
  if ($fin -ge $n) { return $null }
  $out = $body + "`n`n" + $mk
  [void](Save-TOArchive $cfg $id $text $sessionId)   # 存档失败会抛错 -> 原样放行，绝不丢信息
  return [pscustomobject]@{ Text = $out; Mode = $mode; Original = $n; Final = $fin; Saved = $n - $fin; Id = $id }
}

function Test-TORefersToArchive([string]$s, [string]$root) {
  $norm = { param($x) $x.Replace('\\', '/').Replace('\', '/').ToLowerInvariant() }
  return (& $norm $s).Contains((& $norm $root))
}

function Add-TOLedger($e) {
  try {
    [void][IO.Directory]::CreateDirectory($script:TORoot)
    $line = (@([DateTimeOffset]::Now.ToUnixTimeSeconds(), $e.Tool, $e.Mode, $e.Original, $e.Final, $e.Saved) -join "`t")
    [IO.File]::AppendAllText((Join-Path $script:TORoot 'ledger.tsv'), $line + "`n", $script:TOUtf8)
  } catch { }
}

# postToolUse hook 入口：返回要写到 stdout 的 JSON 字符串，或 $null（不改动）
function Invoke-TOHook([string]$raw) {
  $cfg = Get-TOConfig
  if (-not $cfg.enabled) { return $null }
  try { $j = ConvertFrom-TOJson $raw } catch { return $null }
  $tool = [string](Get-TOField $j @('toolName', 'tool_name'))
  $res = Get-TOField $j @('toolResult', 'tool_result')
  $text = Get-TOField $res @('textResultForLlm', 'text_result_for_llm')
  $type = Get-TOField $res @('resultType', 'result_type'); if (-not $type) { $type = 'success' }
  if (-not ($text -is [string]) -or $type -cne 'success') { return $null }
  if ($cfg.skipTools -and [regex]::IsMatch($tool, $cfg.skipTools, 'IgnoreCase')) { return $null }
  $args0 = Get-TOField $j @('toolArgs', 'tool_input')
  try { $argStr = ConvertTo-TOCompactJson $args0 } catch { $argStr = '' }
  if ($argStr -and (Test-TORefersToArchive $argStr $cfg.archiveRoot)) { return $null }   # 模型在读存档原文
  $sid = [string](Get-TOField $j @('sessionId', 'session_id'))
  try { $r = Compress-TOText $text $cfg $sid } catch { return $null }
  if ($null -eq $r) { return $null }
  Add-TOLedger @{ Tool = $tool; Mode = $r.Mode; Original = $r.Original; Final = $r.Final; Saved = $r.Saved }
  return '{"modifiedResult":{"resultType":"success","textResultForLlm":"' + (ConvertTo-TOJsonString $r.Text) + '"}}'
}

# ---------- 取回 ----------
function Get-TOSpill([string]$spillId, $offset, $limit) {
  $cfg = Get-TOConfig
  if (-not (([string]$spillId).Trim() -cmatch '^sha256:([0-9a-f]{64})$')) { throw 'Invalid spillId; expected "sha256:<64 hex>"' }
  $hex = $Matches[1]
  $file = Join-Path (Join-Path $cfg.archiveRoot 'artifacts') "$hex.txt"
  if (-not [IO.File]::Exists($file)) { throw "Spill not found (it may have expired): sha256:$hex" }
  $text = [IO.File]::ReadAllText($file, $script:TOUtf8)
  if ((Get-TOSha256 $text) -cne $hex) { throw "Spill artifact is corrupted (hash mismatch): sha256:$hex" }
  $bytes = [Text.Encoding]::UTF32.GetBytes($text)
  $total = [int]($bytes.Length / 4)
  $off = 0; if ($null -ne $offset) { $off = [Math]::Max(0, [int][Math]::Floor([double]$offset)) }
  $lim = 8192; if ($null -ne $limit -and [double]$limit -ge 1) { $lim = [int][Math]::Floor([double]$limit) }
  if ($lim -gt 65536) { $lim = 65536 }
  $ret = $total - $off; if ($ret -lt 0) { $ret = 0 }; if ($ret -gt $lim) { $ret = $lim }
  $content = if ($ret -gt 0) { [Text.Encoding]::UTF32.GetString($bytes, $off * 4, $ret * 4) } else { '' }
  $more = ($off + $ret) -lt $total
  return [pscustomobject]@{
    SpillId = "sha256:$hex"; Offset = $off; ReturnedChars = $ret; TotalChars = $total
    HasMore = $more; NextOffset = $(if ($more) { $off + $ret } else { $null }); Content = $content
  }
}

function Invoke-TOPrune {
  $cfg = Get-TOConfig
  if (-not $cfg.retentionDays -or [int]$cfg.retentionDays -le 0) { return 0 }
  $cutoff = [DateTime]::Now.AddDays(-[int]$cfg.retentionDays)
  $removed = 0
  foreach ($sub in @('artifacts', 'sessions')) {
    $dir = Join-Path $cfg.archiveRoot $sub
    if (-not (Test-Path -LiteralPath $dir)) { continue }
    foreach ($item in Get-ChildItem -LiteralPath $dir -Force -ErrorAction SilentlyContinue) {
      if ($item.LastWriteTime -lt $cutoff) {
        try { Remove-Item -LiteralPath $item.FullName -Recurse -Force -ErrorAction Stop; $removed++ } catch { }
      }
    }
  }
  return $removed
}
