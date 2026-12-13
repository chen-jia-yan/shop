# hook.ps1 —— Copilot CLI postToolUse hook（Windows）：从 stdin 读工具结果，长结果压缩后写回 stdout。
# 任何异常都静默放行（不输出 = 保持原结果），不会打断 Copilot。
$ErrorActionPreference = 'Stop'
try {
  $stdin = [Console]::OpenStandardInput()
  $ms = New-Object System.IO.MemoryStream
  $stdin.CopyTo($ms)
  $bytes = $ms.ToArray()
  if ($bytes.Length -lt 1000) { exit 0 }           # 快速放行：短结果不加载任何逻辑
  . (Join-Path $PSScriptRoot 'core.ps1')
  $raw = $script:TOUtf8.GetString($bytes)
  $res = Invoke-TOHook $raw
  if ($res -is [array]) { $res = $res[-1] }
  if ($res) {
    $b = $script:TOUtf8.GetBytes([string]$res)
    $out = [Console]::OpenStandardOutput()
    $out.Write($b, 0, $b.Length)
    $out.Flush()
  }
} catch { }
exit 0
