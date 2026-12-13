# test.ps1 —— Windows 版自测。推荐双击 test.cmd 运行。
# 在临时目录里运行，不会碰你真实的 %USERPROFILE%\.copilot，也不会改环境变量。
$ErrorActionPreference = 'Stop'
$Here = $PSScriptRoot
$Tmp = Join-Path ([IO.Path]::GetTempPath()) ("cto-test-" + [guid]::NewGuid().ToString('N').Substring(0, 8))
[void][IO.Directory]::CreateDirectory($Tmp)
$env:COPILOT_HOME = Join-Path $Tmp 'copilot home'          # 故意带空格
$env:TOKEN_OPTIMIZER_HOME = Join-Path $env:COPILOT_HOME 'token-optimizer'
$env:TOKEN_OPTIMIZER_SKIP_ENV = '1'
. (Join-Path $Here 'core.ps1')
$cfg = Get-TOConfig
$PsExe = (Get-Process -Id $PID).Path
$PsArgs = @('-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File')
$Utf8 = New-Object System.Text.UTF8Encoding $false

$script:pass = 0; $script:fail = 0
function T([string]$name, [scriptblock]$body) {
  try { & $body; $script:pass++; Write-Host "PASS $name" }
  catch { $script:fail++; Write-Host "FAIL $name`n     $($_.Exception.Message)" -ForegroundColor Red }
}
function Ok($cond, [string]$msg = 'assertion failed') { if (-not $cond) { throw $msg } }
function J([string]$s) { return ConvertTo-TOJsonString $s }
function HookInput([string]$text, [string]$tool = 'powershell', [string]$argsJson = '{"command":"npm test"}', [string]$type = 'success') {
  return '{"sessionId":"sess-1","timestamp":1,"cwd":"C:\\x","toolName":"' + $tool + '","toolArgs":' + $argsJson + ',"toolResult":{"resultType":"' + $type + '","textResultForLlm":"' + (J $text) + '"}}'
}
function OutText([string]$json) { return (ConvertFrom-TOJson $json)['modifiedResult']['textResultForLlm'] }
function IdOf([string]$s) { if ($s -cmatch 'SPILL_ID: (sha256:[0-9a-f]{64})') { return $Matches[1] }; throw '没有 SPILL_ID' }
function Invoke-Proc([string]$exe, [string[]]$argList, [string]$inputText) {
  $psi = New-Object System.Diagnostics.ProcessStartInfo
  $psi.FileName = $exe
  $psi.Arguments = (($argList | ForEach-Object { '"' + $_ + '"' }) -join ' ')
  $psi.UseShellExecute = $false
  $psi.RedirectStandardInput = $true; $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
  $psi.StandardOutputEncoding = $Utf8; $psi.StandardErrorEncoding = $Utf8
  $p = [Diagnostics.Process]::Start($psi)
  $b = $Utf8.GetBytes($inputText); $p.StandardInput.BaseStream.Write($b, 0, $b.Length); $p.StandardInput.Close()
  $o = $p.StandardOutput.ReadToEnd(); $e = $p.StandardError.ReadToEnd(); $p.WaitForExit()
  return [pscustomobject]@{ Code = $p.ExitCode; Out = $o; Err = $e }
}

# 测试数据：颜色码、进度条、重复行、只差数字的行、中文、emoji、引号和反斜杠
$esc = [char]27
$sb = New-Object System.Text.StringBuilder
[void]$sb.Append("$esc[32m> npm test$esc[0m`n")
for ($i = 0; $i -lt 300; $i++) { [void]$sb.Append("Downloading $i%`r") }
[void]$sb.Append("Downloaded`n")
for ($i = 0; $i -lt 2000; $i++) { [void]$sb.Append("PASS src/mod$i.test.ts ($($i)ms)`n") }
for ($i = 0; $i -lt 50; $i++) { [void]$sb.Append("npm warn deprecated pkg`n") }
[void]$sb.Append("FAIL src/auth.test.ts`n  Expected: `"ok`" path C:\tmp\new " + [string][char]0x4E2D + [string][char]0x6587 + [char]0x62A5 + [char]0x9519 + ' ' + [char]::ConvertFromUtf32(0x1F680) + "`n`tat login (auth.ts:42)`n")
for ($i = 0; $i -lt 150; $i++) { [void]$sb.Append("info line $i " + ('x' * ($i % 7)) + "`n") }
[void]$sb.Append('Tests: 1 failed, 2000 passed')
$Big = $sb.ToString()

T '短结果原样放行' { Ok ($null -eq (Invoke-TOHook (HookInput 'hello'))); Ok ($null -eq (Invoke-TOHook (HookInput ('x' * 1199)))) }

T 'medium：去颜色码、合并重复行、进度条、保留头尾' {
  $text = "$esc[32mstart$esc[0m`n" + ("same line`n" * 200) + "Downloading 10%`rDownloading 100%`n" + "end of output`n"
  $s = OutText (Invoke-TOHook (HookInput $text))
  Ok (-not $s.Contains([string]$esc)) '颜色码未去掉'
  Ok $s.Contains('[line repeated x200]') '重复行未合并'
  Ok ($s.Contains('Downloading 100%') -and -not $s.Contains('Downloading 10%')) '进度条未处理'
  Ok $s.Contains('mode=medium') '模式不对'
  Ok $s.Contains('end of output') '结尾丢了'
}

T 'large：首尾预览 + 中间报错行 + saved 准确' {
  $s = OutText (Invoke-TOHook (HookInput $Big))
  Ok $s.Contains('mode=large') '模式不对'
  Ok $s.Contains('FAIL src/auth.test.ts') '报错行丢了'
  Ok $s.Contains('Tests: 1 failed') '结尾丢了'
  Ok $s.Contains('similar lines') '相似行未合并'
  $saved = [int]([regex]::Match($s, 'saved=(\d+)').Groups[1].Value)
  Ok ($saved -eq (Get-TOCpLen $Big) - (Get-TOCpLen $s)) "saved=$saved 不准确"
}

T '取回：分页拼回完整原文（含中文、emoji）' {
  $id = IdOf (OutText (Invoke-TOHook (HookInput $Big)))
  $off = 0; $all = New-Object System.Text.StringBuilder; $guard = 0
  while ($true) {
    $r = Get-TOSpill $id $off 7000
    [void]$all.Append($r.Content)
    if (-not $r.HasMore) { break }
    $off = $r.NextOffset
    if (++$guard -gt 100) { throw '死循环' }
  }
  Ok ($all.ToString() -ceq $Big) '拼回内容和原文不一致'
}

T '确定性：相同输入相同输出' { Ok ((Invoke-TOHook (HookInput $Big)) -ceq (Invoke-TOHook (HookInput $Big))) }

T '存档损坏时拒绝取回，再次出现时自动修复' {
  $text = "corrupt test line`n" * 400
  $id = IdOf (OutText (Invoke-TOHook (HookInput $text)))
  $file = Join-Path (Join-Path $cfg.archiveRoot 'artifacts') ($id.Substring(7) + '.txt')
  [IO.File]::WriteAllText($file, 'tampered')
  $threw = $false; try { Get-TOSpill $id 0 10 | Out-Null } catch { $threw = $_.Exception.Message -match 'corrupted' }
  Ok $threw '应该报 corrupted'
  [void](Invoke-TOHook (HookInput $text))
  Ok ((Get-TOSpill $id 0 10).Content -ceq $text.Substring(0, 10)) '没有自动修复'
}

T '跳过：编辑类工具、取回工具、读存档、失败结果、非法输入' {
  $big = "y`n" * 5000
  Ok ($null -eq (Invoke-TOHook (HookInput $big 'edit'))) 'edit'
  Ok ($null -eq (Invoke-TOHook (HookInput $big 'token-optimizer-retrieve_spill'))) 'retrieve_spill'
  $p = J (Join-Path (Join-Path $cfg.archiveRoot 'artifacts') 'a.txt')
  Ok ($null -eq (Invoke-TOHook (HookInput $big 'view' ('{"path":"' + $p + '"}')))) '读存档'
  Ok ($null -eq (Invoke-TOHook (HookInput $big 'powershell' '{}' 'failure'))) 'failure'
  Ok ($null -eq (Invoke-TOHook 'not json')) '非法 JSON'
  Ok ($null -eq (Invoke-TOHook '{}')) '空对象'
}

T '非法 spillId 报错' { $threw = $false; try { Get-TOSpill '..\..\x' 0 10 } catch { $threw = $true }; Ok $threw }

T 'VS Code 格式（snake_case）输入' {
  $j = '{"hook_event_name":"PostToolUse","session_id":"","tool_name":"bash","tool_input":{},"tool_result":{"result_type":"success","text_result_for_llm":"' + (J ("z`n" * 3000)) + '"}}'
  Ok ((OutText (Invoke-TOHook $j)) -match 'SPILL_ID')
}

T 'hook.ps1 进程端到端（真实 powershell 进程，测量耗时）' {
  $sw = [Diagnostics.Stopwatch]::StartNew()
  $r = Invoke-Proc $PsExe ($PsArgs + @((Join-Path $Here 'hook.ps1'))) (HookInput $Big)
  $sw.Stop()
  Ok ($r.Code -eq 0) "exit $($r.Code) $($r.Err)"
  Ok ((OutText $r.Out) -match 'SPILL_ID') ('输出不对：' + $r.Out.Substring(0, [Math]::Min(200, $r.Out.Length)) + $r.Err)
  Write-Host "     （长结果处理耗时 $([int]$sw.Elapsed.TotalMilliseconds) ms）"
  $sw = [Diagnostics.Stopwatch]::StartNew()
  $r2 = Invoke-Proc $PsExe ($PsArgs + @((Join-Path $Here 'hook.ps1'))) (HookInput 'short')
  $sw.Stop()
  Ok ($r2.Code -eq 0 -and $r2.Out -eq '') '短结果应静默放行'
  Write-Host "     （短结果放行耗时 $([int]$sw.Elapsed.TotalMilliseconds) ms，这是每次工具调用的额外开销）"
  $r3 = Invoke-Proc $PsExe ($PsArgs + @((Join-Path $Here 'hook.ps1'))) ('garbage ' * 300)
  Ok ($r3.Code -eq 0 -and $r3.Out -eq '') '非法输入应静默放行'
}

T 'hook.exe：编译、输出与 PowerShell 版逐字节一致、耗时' {
  $csc = @((Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'), (Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe')) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
  Ok $csc '找不到 csc.exe（会自动退回 PowerShell 版，不影响使用）'
  $exe = Join-Path $Tmp 'hook.exe'
  $c = Invoke-Proc $csc @('/nologo', '/target:exe', '/optimize+', '/utf8output', ('/out:' + $exe), '/r:System.Web.Extensions.dll', (Join-Path $Here 'hook.cs')) ''
  Ok ($c.Code -eq 0) ('编译失败：' + $c.Out + $c.Err)
  $expected = Invoke-TOHook (HookInput $Big)
  $sw = [Diagnostics.Stopwatch]::StartNew()
  $r = Invoke-Proc $exe @() (HookInput $Big)
  $sw.Stop()
  Ok ($r.Out -ceq $expected) ('hook.exe 输出与 PowerShell 版不一致。前 300 字符：' + $r.Out.Substring(0, [Math]::Min(300, $r.Out.Length)) + $r.Err)
  Write-Host "     （hook.exe 长结果耗时 $([int]$sw.Elapsed.TotalMilliseconds) ms）"
  foreach ($case in @(("y`n" * 5000), ("中文测试行`n" * 800), ('x' * 20000), ("a`r`nb`r`n" * 2000))) {
    $exp = Invoke-TOHook (HookInput $case)
    $got = (Invoke-Proc $exe @() (HookInput $case)).Out
    if ($null -eq $exp) { $exp = '' }
    Ok ($got -ceq $exp) ('与 PowerShell 版不一致：' + $case.Substring(0, 20))
  }
  $sw = [Diagnostics.Stopwatch]::StartNew()
  $r2 = Invoke-Proc $exe @() (HookInput 'short')
  $sw.Stop()
  Ok ($r2.Out -eq '') '短结果应静默放行'
  Write-Host "     （hook.exe 短结果放行耗时 $([int]$sw.Elapsed.TotalMilliseconds) ms，这是每次工具调用的额外开销）"
  Ok ((Invoke-Proc $exe @() ('garbage ' * 300)).Out -eq '') '非法输入应静默放行'
  $p = J (Join-Path (Join-Path $cfg.archiveRoot 'artifacts') 'a.txt')
  Ok ((Invoke-Proc $exe @() (HookInput ("y`n" * 5000) 'view' ('{"path":"' + $p + '"}'))).Out -eq '') '读存档时不应压缩'
}

T 'mcp-server.ps1：initialize / tools/list / tools/call' {
  $id = IdOf (OutText (Invoke-TOHook (HookInput ("mcp line`n" * 1000))))
  $msgs = @(
    '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"t","version":"1"}}}',
    '{"jsonrpc":"2.0","method":"notifications/initialized"}',
    '{"jsonrpc":"2.0","id":2,"method":"tools/list"}',
    ('{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"retrieve_spill","arguments":{"spillId":"' + $id + '","offset":0,"limit":9}}}'),
    '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"retrieve_spill","arguments":{"spillId":"bad"}}}',
    '{"jsonrpc":"2.0","id":"s5","method":"nope"}'
  ) -join "`n"
  $r = Invoke-Proc $PsExe ($PsArgs + @((Join-Path $Here 'mcp-server.ps1'))) ($msgs + "`n")
  $lines = @($r.Out.Trim().Split("`n") | Where-Object { $_.Trim() })
  Ok ($lines.Count -eq 5) "应收到 5 条回复，实际 $($lines.Count)：$($r.Out) $($r.Err)"
  $o = $lines | ForEach-Object { ConvertFrom-TOJson $_ }
  Ok ($o[0]['result']['serverInfo']['name'] -eq 'token-optimizer') 'initialize'
  Ok ($o[1]['result']['tools'][0]['name'] -eq 'retrieve_spill') 'tools/list'
  Ok ($o[2]['result']['content'][0]['text'].EndsWith("`nmcp line`n")) 'tools/call 内容不对'
  Ok ($o[3]['result']['isError'] -eq $true) '非法 id 应返回 isError'
  Ok ($o[4]['id'] -eq 's5' -and $o[4]['error']['code'] -eq -32601) '未知方法'
}

T 'cto.ps1 install（两次）/ uninstall：配置正确、原有内容保留' {
  $fh = Join-Path $Tmp 'fake home\.copilot'
  [void][IO.Directory]::CreateDirectory($fh)
  [IO.File]::WriteAllText((Join-Path $fh 'copilot-instructions.md'), "# my rules`n- use pnpm`n", $Utf8)
  [IO.File]::WriteAllText((Join-Path $fh 'mcp-config.json'), '{"mcpServers":{"other":{"type":"local","command":"x","args":["a"],"tools":["*"]}}}', $Utf8)
  $saveCH = $env:COPILOT_HOME; $saveTO = $env:TOKEN_OPTIMIZER_HOME
  $env:COPILOT_HOME = $fh; $env:TOKEN_OPTIMIZER_HOME = Join-Path $fh 'token-optimizer'
  try {
    $cto = $PsArgs + @((Join-Path $Here 'cto.ps1'))
    $r1 = Invoke-Proc $PsExe ($cto + @('install')) ''; Ok ($r1.Code -eq 0) ($r1.Out + $r1.Err)
    $r2 = Invoke-Proc $PsExe ($cto + @('install')) ''; Ok ($r2.Code -eq 0) ($r2.Out + $r2.Err)
    $ins = [IO.File]::ReadAllText((Join-Path $fh 'copilot-instructions.md'), $Utf8)
    Ok ($ins.Contains('use pnpm') -and ([regex]::Matches($ins, 'token-optimizer:start').Count -eq 1)) '说明文件重复或丢失原内容'
    $mcp = ConvertFrom-TOJson ([IO.File]::ReadAllText((Join-Path $fh 'mcp-config.json'), $Utf8))
    Ok ($mcp['mcpServers'].ContainsKey('other') -and $mcp['mcpServers'].ContainsKey('token-optimizer')) 'MCP 配置合并失败'
    Ok ($mcp['mcpServers']['other']['args'].Count -eq 1) '原有 MCP 配置的数组被改坏了'
    Ok ($mcp['mcpServers']['token-optimizer']['tools'][0] -eq '*') 'tools 字段不对'
    $hookRaw = [IO.File]::ReadAllText((Join-Path $fh 'hooks\token-optimizer.json'), $Utf8)
    Ok ($hookRaw[0] -ne [char]0xFEFF) 'hook 配置不能带 BOM'
    $hook = ConvertFrom-TOJson $hookRaw
    $hexec = $hook['hooks']['postToolUse'][0]['exec']
    Ok ($hexec -eq $PsExe -or $hexec.EndsWith('hook.exe')) "hook 配置不对：$hexec"
    Ok ($hook['hooks']['postToolUse'][0]['matcher'] -like '(?!*') 'matcher 没写入'
    Write-Host "     （安装选择的 hook：$hexec）"
    $r3 = Invoke-Proc $PsExe ($cto + @('uninstall', '-Purge')) ''; Ok ($r3.Code -eq 0) ($r3.Out + $r3.Err)
    Ok (([IO.File]::ReadAllText((Join-Path $fh 'copilot-instructions.md'), $Utf8)).Trim() -ceq "# my rules`n- use pnpm") '卸载后说明文件不对'
    $mcp2 = ConvertFrom-TOJson ([IO.File]::ReadAllText((Join-Path $fh 'mcp-config.json'), $Utf8))
    Ok ($mcp2['mcpServers'].ContainsKey('other') -and -not $mcp2['mcpServers'].ContainsKey('token-optimizer')) '卸载后 MCP 配置不对'
    Ok (-not (Test-Path -LiteralPath (Join-Path $fh 'hooks\token-optimizer.json'))) 'hook 配置未删除'
  } finally { $env:COPILOT_HOME = $saveCH; $env:TOKEN_OPTIMIZER_HOME = $saveTO }
}

Remove-Item -LiteralPath $Tmp -Recurse -Force -ErrorAction SilentlyContinue
Write-Host ''
Write-Host "$($script:pass) passed, $($script:fail) failed"
if ($script:fail -gt 0) { exit 1 }
