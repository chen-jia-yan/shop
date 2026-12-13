# cto.ps1 —— copilot-token-optimizer（Windows）管理脚本。推荐通过 cto.cmd 运行，免去执行策略的麻烦：
#   cto.cmd install [-Threshold 0.625] [-NoCompaction]   安装 / 更新
#   cto.cmd uninstall [-Purge]                           卸载（-Purge 同时删除存档）
#   cto.cmd doctor                                       检查是否生效
#   cto.cmd stats                                        查看节省统计
param(
  [Parameter(Position = 0)][string]$Action = 'help',
  [double]$Threshold = 0.625,
  [switch]$NoCompaction,
  [switch]$Purge
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'core.ps1')

$CH = $script:CopilotHome
$ROOT = $script:TORoot
$HookFile = Join-Path (Join-Path $CH 'hooks') 'token-optimizer.json'
$OldHook = Join-Path (Join-Path $CH 'hooks') 'token-saver.json'
$McpFile = Join-Path $CH 'mcp-config.json'
$InsFile = Join-Path $CH 'copilot-instructions.md'
$EnvName = 'COPILOT_BACKGROUND_COMPACTION_THRESHOLD'
$Files = @('core.ps1', 'hook.ps1', 'hook.cs', 'mcp-server.ps1', 'cto.ps1', 'cto.cmd', 'instructions.md', 'test.ps1', 'test.cmd', 'README.md')
$PsExe = (Get-Process -Id $PID).Path
$PsArgs = @('-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File')
$SkipEnv = $env:TOKEN_OPTIMIZER_SKIP_ENV -eq '1'      # 自测用：不改真实的用户环境变量
$HookExe = Join-Path $ROOT 'hook.exe'
# 编辑文件、问用户等工具的结果不会很长，用 matcher 直接不触发 hook，省掉进程启动
$HookMatcher = '(?!(?:view|grep|glob|edit|create|write|str_replace_editor|apply_patch|ask_user|update_todo|task|report_intent)$).*'
$LiteFile = Join-Path (Join-Path $CH 'instructions') 'token-optimizer.instructions.md'

function Write-Utf8([string]$path, [string]$text) {
  [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($path))
  [IO.File]::WriteAllText($path, $text, $script:TOUtf8)      # 不带 BOM，Copilot 才能正常解析 JSON
}
function Read-Utf8([string]$path) {
  if ([IO.File]::Exists($path)) { return [IO.File]::ReadAllText($path, $script:TOUtf8) }
  return $null
}
function Remove-Block([string]$text, [string]$start, [string]$end) {
  if (-not $text) { return '' }
  $re = '(\r?\n)?' + [regex]::Escape($start) + '[\s\S]*?' + [regex]::Escape($end) + '(\r?\n)?'
  $out = [regex]::Replace($text, $re, "`n")
  if ($out -ceq $text) { return $text }
  return [regex]::Replace($out, '(\r?\n){3,}', "`n`n")
}
function J([string]$s) { return '"' + (ConvertTo-TOJsonString $s) + '"' }
function JArr([string[]]$a) { return '[' + (($a | ForEach-Object { J $_ }) -join ', ') + ']' }

function Invoke-Proc([string]$exe, [string[]]$argList, [string]$inputText) {
  $psi = New-Object System.Diagnostics.ProcessStartInfo
  $psi.FileName = $exe
  $psi.Arguments = (($argList | ForEach-Object { '"' + $_.Replace('"', '\"') + '"' }) -join ' ')
  $psi.UseShellExecute = $false
  $psi.RedirectStandardInput = $true
  $psi.RedirectStandardOutput = $true
  $psi.RedirectStandardError = $true
  $psi.StandardOutputEncoding = $script:TOUtf8
  $psi.StandardErrorEncoding = $script:TOUtf8
  $p = [Diagnostics.Process]::Start($psi)
  $b = $script:TOUtf8.GetBytes($inputText)
  $p.StandardInput.BaseStream.Write($b, 0, $b.Length)
  $p.StandardInput.Close()
  $o = $p.StandardOutput.ReadToEnd()
  $e = $p.StandardError.ReadToEnd()
  $p.WaitForExit()
  return [pscustomobject]@{ Code = $p.ExitCode; Out = $o; Err = $e }
}

function Get-McpConfig {
  $raw = Read-Utf8 $McpFile
  if ($null -eq $raw -or -not $raw.Trim()) { return [pscustomobject]@{ Ok = $true; Raw = $raw; Cfg = [pscustomobject]@{ mcpServers = [pscustomobject]@{} } } }
  try { $cfg = $raw | ConvertFrom-Json } catch { return [pscustomobject]@{ Ok = $false; Raw = $raw; Cfg = $null } }
  if ($null -eq $cfg.PSObject.Properties['mcpServers'] -or $null -eq $cfg.mcpServers) {
    $cfg | Add-Member -NotePropertyName mcpServers -NotePropertyValue ([pscustomobject]@{}) -Force
  }
  return [pscustomobject]@{ Ok = $true; Raw = $raw; Cfg = $cfg }
}

function Get-SampleInput {
  $sb = New-Object System.Text.StringBuilder
  for ($i = 0; $i -lt 3000; $i++) { [void]$sb.Append("line $i\n") }
  return '{"sessionId":"selftest","toolName":"powershell","toolArgs":{},"toolResult":{"resultType":"success","textResultForLlm":"' + $sb.ToString() + 'Error: sample failure"}}'
}

# 在临时目录里试跑一个 hook 命令：返回是否正常输出、耗时（毫秒）、错误信息
function Test-HookCommand([string]$exe, [string[]]$argList) {
  $saveTO = $env:TOKEN_OPTIMIZER_HOME
  $tmp = Join-Path ([IO.Path]::GetTempPath()) ('cto-check-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
  $env:TOKEN_OPTIMIZER_HOME = $tmp
  try {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $r = Invoke-Proc $exe $argList (Get-SampleInput)
    $sw.Stop()
    return [pscustomobject]@{ Ok = ($r.Out -match 'SPILL_ID'); Ms = [int]$sw.Elapsed.TotalMilliseconds; Err = ($r.Err + ' ' + $r.Out).Trim() }
  } catch {
    return [pscustomobject]@{ Ok = $false; Ms = 0; Err = $_.Exception.Message }
  } finally {
    $env:TOKEN_OPTIMIZER_HOME = $saveTO
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
  }
}

# 用 Windows 自带的 .NET Framework 编译器把 hook.cs 编译成 hook.exe（不需要管理员，不需要安装任何东西）
function Build-HookExe {
  $csc = @(
    (Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'),
    (Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe')
  ) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
  if (-not $csc) { return '找不到 .NET Framework 自带的 csc.exe' }
  if (Test-Path -LiteralPath $HookExe) { Remove-Item -LiteralPath $HookExe -Force -ErrorAction SilentlyContinue }
  $r = Invoke-Proc $csc @('/nologo', '/target:exe', '/optimize+', '/utf8output', ('/out:' + $HookExe), '/r:System.Web.Extensions.dll', (Join-Path $ROOT 'hook.cs')) ''
  if ($r.Code -ne 0 -or -not (Test-Path -LiteralPath $HookExe)) { return ('编译失败：' + ($r.Out + $r.Err).Trim()) }
  return $null
}

function Install-TO {
  if ($PSVersionTable.PSVersion.Major -lt 5) { Write-Host "需要 PowerShell 5 或更高版本，当前 $($PSVersionTable.PSVersion)"; exit 1 }
  [void][IO.Directory]::CreateDirectory($ROOT)
  $src = (Resolve-Path $PSScriptRoot).Path.TrimEnd('\')
  $dst = [IO.Path]::GetFullPath($ROOT).TrimEnd('\')
  if ($src -ne $dst) {
    foreach ($f in $Files) { $s = Join-Path $src $f; if (Test-Path -LiteralPath $s) { Copy-Item -LiteralPath $s -Destination (Join-Path $dst $f) -Force } }
  }
  $cfgFile = Join-Path $ROOT 'config.json'
  if (-not (Test-Path -LiteralPath $cfgFile)) {
    $d = [ordered]@{}; foreach ($k in $script:TODefaults.Keys) { $d[$k] = $script:TODefaults[$k] }
    Write-Utf8 $cfgFile (($d | ConvertTo-Json -Depth 5) + "`n")
  }

  # 1. hook：优先用编译好的 hook.exe（几十毫秒）；编译失败或公司不允许运行时退回 PowerShell 版
  $hookMode = ''
  $buildErr = if ($env:TOKEN_OPTIMIZER_NO_EXE -eq '1') { '已按要求跳过' } else { Build-HookExe }
  $exeCheck = $null
  if (-not $buildErr) { $exeCheck = Test-HookCommand $HookExe @() }
  if ($exeCheck -and $exeCheck.Ok) {
    $hookExec = $HookExe; $hookArgs = @()
    $hookMode = "hook.exe（试跑 $($exeCheck.Ms) ms）"
  } else {
    $hookExec = $PsExe; $hookArgs = $PsArgs + @((Join-Path $ROOT 'hook.ps1'))
    $why = if ($buildErr) { $buildErr } else { "hook.exe 无法运行，可能被公司安全策略拦截：$($exeCheck.Err)" }
    $psCheck = Test-HookCommand $hookExec $hookArgs
    $hookMode = "PowerShell 版（试跑 $($psCheck.Ms) ms）。没有用 hook.exe：$why"
  }
  $hookJson = "{`n  `"version`": 1,`n  `"hooks`": {`n    `"postToolUse`": [`n      {`n        `"type`": `"command`",`n        `"matcher`": " + (J $HookMatcher) + ",`n        `"exec`": " + (J $hookExec) + ",`n        `"args`": " + (JArr $hookArgs) + ",`n        `"timeoutSec`": 30`n      }`n    ]`n  }`n}`n"
  Write-Utf8 $HookFile $hookJson
  if (Test-Path -LiteralPath $OldHook) { Move-Item -LiteralPath $OldHook -Destination "$OldHook.disabled" -Force }
  if (Test-Path -LiteralPath $LiteFile) { Remove-Item -LiteralPath $LiteFile -Force }   # 完整版已包含免脚本版的说明，避免重复

  # 2. MCP：提供 retrieve_spill
  $mc = Get-McpConfig
  if ($mc.Ok) {
    if ($mc.Raw -and $mc.Raw.Trim() -and -not (Test-Path -LiteralPath "$McpFile.bak")) { Write-Utf8 "$McpFile.bak" $mc.Raw }
    $entry = [pscustomobject]@{ type = 'local'; command = $PsExe; args = @($PsArgs + @((Join-Path $ROOT 'mcp-server.ps1'))); env = @{}; tools = @('*') }
    $mc.Cfg.mcpServers | Add-Member -NotePropertyName 'token-optimizer' -NotePropertyValue $entry -Force
    Write-Utf8 $McpFile (($mc.Cfg | ConvertTo-Json -Depth 50) + "`n")
    $mcpMsg = $McpFile
  } else {
    $mcpMsg = "跳过：$McpFile 不是合法 JSON，没有改动它。压缩照常工作，模型会按标记里的文件路径读取原文。"
  }

  # 3. 说明文件：只替换标记之间的一段
  $ins = Read-Utf8 $InsFile
  $ins = Remove-Block $ins '<!-- token-saver:start -->' '<!-- token-saver:end -->'
  $ins = (Remove-Block $ins '<!-- token-optimizer:start -->' '<!-- token-optimizer:end -->').TrimEnd()
  $block = (Read-Utf8 (Join-Path $ROOT 'instructions.md')).Trim()
  Write-Utf8 $InsFile ($(if ($ins) { $ins + "`n`n" } else { '' }) + $block + "`n")

  # 4. 提前自动压缩对话（用户环境变量）
  $envMsg = '未设置（-NoCompaction）'
  if (-not $NoCompaction) {
    if (-not ($Threshold -gt 0 -and $Threshold -lt 1)) { Write-Host '-Threshold 必须在 0 和 1 之间'; exit 1 }
    $v = $Threshold.ToString([Globalization.CultureInfo]::InvariantCulture)
    if (-not $SkipEnv) { [Environment]::SetEnvironmentVariable($EnvName, $v, 'User') }
    $envMsg = "$EnvName=$v（用户环境变量）"
  } elseif (-not $SkipEnv) {
    [Environment]::SetEnvironmentVariable($EnvName, $null, 'User')
  }

  Write-Host '安装完成：'
  Write-Host "  工具结果压缩 hook : $HookFile"
  Write-Host "  hook 运行方式     : $hookMode"
  Write-Host "  取回原文 MCP 工具 : $mcpMsg"
  Write-Host "  省 token 说明     : $InsFile（只改动标记之间的一段）"
  Write-Host "  提前压缩对话       : $envMsg"
  Write-Host "  配置 / 存档 / 统计 : $ROOT"
  Write-Host '请关闭并重新打开终端，再启动 copilot。检查是否生效：'
  Write-Host "  `"$(Join-Path $ROOT 'cto.cmd')`" doctor"
}

function Uninstall-TO {
  if (Test-Path -LiteralPath $HookFile) { Remove-Item -LiteralPath $HookFile -Force }
  $mc = Get-McpConfig
  if ($mc.Ok -and $mc.Raw -and $mc.Cfg.mcpServers.PSObject.Properties['token-optimizer']) {
    $mc.Cfg.mcpServers.PSObject.Properties.Remove('token-optimizer')
    Write-Utf8 $McpFile (($mc.Cfg | ConvertTo-Json -Depth 50) + "`n")
  } elseif (-not $mc.Ok) { Write-Host "$McpFile 不是合法 JSON，请手动删除 token-optimizer 一项" }
  $ins = Read-Utf8 $InsFile
  if ($null -ne $ins) { Write-Utf8 $InsFile ((Remove-Block $ins '<!-- token-optimizer:start -->' '<!-- token-optimizer:end -->').Trim() + "`n") }
  if (-not $SkipEnv) { [Environment]::SetEnvironmentVariable($EnvName, $null, 'User') }
  if ($Purge) { Remove-Item -LiteralPath $ROOT -Recurse -Force -ErrorAction SilentlyContinue; Write-Host "已卸载，并删除了 $ROOT" }
  else { Write-Host "已卸载。存档和统计保留在 $ROOT，加 -Purge 可一并删除。" }
}

function Invoke-Doctor {
  $script:bad = 0
  function Check([bool]$ok, [string]$msg, [string]$fix) {
    if ($ok) { Write-Host "[OK] $msg" } else { Write-Host "[X]  $msg"; if ($fix) { Write-Host "     -> $fix" }; $script:bad++ }
  }
  Check ($PSVersionTable.PSVersion.Major -ge 5) "PowerShell $($PSVersionTable.PSVersion)（$PsExe）" '需要 PowerShell 5+'
  $pol = Get-ExecutionPolicy -List
  $gpo = $pol | Where-Object { $_.Scope -in 'MachinePolicy', 'UserPolicy' -and $_.ExecutionPolicy -in 'Restricted', 'AllSigned' }
  Check (-not $gpo) '执行策略没有被组策略锁死' '公司组策略禁止运行未签名脚本，-ExecutionPolicy Bypass 不生效，需要找 IT 放行'
  $cp = Get-Command copilot -ErrorAction SilentlyContinue
  Check ($null -ne $cp) "copilot 命令：$(if ($cp) { $cp.Source } else { '找不到' })" '确认终端里能运行 copilot'
  Check (Test-Path -LiteralPath $HookFile) "hook 配置：$HookFile" '运行 cto.cmd install'
  $mc = Get-McpConfig
  Check ($mc.Ok -and $null -ne $mc.Cfg.mcpServers.PSObject.Properties['token-optimizer']) "MCP 配置：$McpFile" '压缩仍可用，只是改用文件路径取回原文'
  $ins = Read-Utf8 $InsFile
  Check ($ins -and $ins.Contains('token-optimizer:start')) "说明文件：$InsFile" '运行 cto.cmd install'
  $ev = $env:COPILOT_BACKGROUND_COMPACTION_THRESHOLD
  Check ([bool]$ev) "$EnvName=$(if ($ev) { $ev } else { '（当前终端未生效）' })" '重新打开终端；或用 install -NoCompaction 跳过此项'
  $hookCfg = $null
  try { $hookCfg = (Read-Utf8 $HookFile | ConvertFrom-Json).hooks.postToolUse[0] } catch { }
  if ($hookCfg) {
    $ha = @(); if ($hookCfg.args) { $ha = @($hookCfg.args) }
    $isExe = ([string]$hookCfg.exec).ToLowerInvariant().EndsWith('hook.exe')
    $t = Test-HookCommand ([string]$hookCfg.exec) $ha
    Check $t.Ok "hook 试运行（$(if ($isExe) { 'hook.exe 快速版' } else { 'PowerShell 版' })）：用时 $($t.Ms) ms" "hook 没有正常输出：$($t.Err)"
    if ($t.Ok -and -not $isExe) { Write-Host '     提示：当前是 PowerShell 版，每次工具调用会慢一些。重新运行 cto.cmd install 会再尝试编译 hook.exe。' }
  }
  Write-Host ''
  if ($script:bad -eq 0) { Write-Host '全部正常。在 copilot 里跑一条输出很长的命令，结果末尾出现 [SPILL_ID: ...] 就说明在生效。' }
  else { Write-Host "有 $($script:bad) 项需要处理。" }
  Write-Host '如果都正常但真实会话里没有生效，可能是公司策略禁用了用户级 hook 或 MCP，需要找 IT 确认。'
  Write-Host 'IT 不放行时，可以改用 lite 文件夹里的免脚本版（install-lite.cmd）。'
}

function Show-Stats {
  $f = Join-Path $ROOT 'ledger.tsv'
  if (-not (Test-Path -LiteralPath $f)) { Write-Host '还没有压缩记录。'; return }
  $now = [DateTimeOffset]::Now.ToUnixTimeSeconds()
  $all = 0; $sv = 0; $md = 0; $lg = 0; $td = 0; $tsv = 0; $by = @{}
  foreach ($l in [IO.File]::ReadAllLines($f, $script:TOUtf8)) {
    $x = $l.Split("`t"); if ($x.Length -lt 6) { continue }
    $s = [long]$x[5]; $all++; $sv += $s
    if ($x[2] -eq 'large') { $lg++ } else { $md++ }
    if ([long]$x[0] -ge $now - 86400) { $td++; $tsv += $s }
    if (-not $by.ContainsKey($x[1])) { $by[$x[1]] = @(0, 0) }
    $by[$x[1]] = @(($by[$x[1]][0] + 1), ($by[$x[1]][1] + $s))
  }
  Write-Host ("最近 24 小时：{0} 次压缩，节省 {1:N0} 字符 ≈ {2:N0} tokens（粗估）" -f $td, $tsv, [int]($tsv / 3))
  Write-Host ("累计：{0} 次压缩（medium {1} / large {2}），节省 {3:N0} 字符 ≈ {4:N0} tokens（粗估）" -f $all, $md, $lg, $sv, [int]($sv / 3))
  Write-Host '按工具：'
  foreach ($k in $by.Keys) { Write-Host ("  {0}: {1} 次，节省 {2:N0} 字符" -f $k, $by[$k][0], $by[$k][1]) }
  Write-Host '缓存命中和上下文占用请在 copilot 里用 /context 查看。'
}

switch ($Action.ToLowerInvariant()) {
  'install'   { Install-TO }
  'uninstall' { Uninstall-TO }
  'doctor'    { Invoke-Doctor }
  'stats'     { Show-Stats }
  default     { Write-Host '用法: cto.cmd install | uninstall [-Purge] | doctor | stats' }
}
