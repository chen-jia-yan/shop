# mcp-server.ps1 —— 本地 MCP 服务器（stdio，Windows）：提供 retrieve_spill 工具，按 SPILL_ID 精确取回被压缩前的原文。
# stdout 只输出 JSON-RPC 消息；所有其它输出都被丢弃或写 stderr。
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'core.ps1')
try { $null = Invoke-TOPrune } catch { }

$script:StdOut = [Console]::OpenStandardOutput()
function Send-Json([string]$json) {
  $b = $script:TOUtf8.GetBytes($json + "`n")
  $script:StdOut.Write($b, 0, $b.Length)
  $script:StdOut.Flush()
}
function Get-IdJson($id) {
  if ($id -is [string]) { return '"' + (ConvertTo-TOJsonString $id) + '"' }
  return [Convert]::ToString($id, [Globalization.CultureInfo]::InvariantCulture)
}

$Tools = '{"name":"retrieve_spill","description":"Retrieve the complete original text of a tool result that was trimmed by token-optimizer. Use the spillId from a [SPILL_ID: ...] marker. Returns an exact window of characters; call again with nextOffset while hasMore is true. Prefer small windows around what you need.","inputSchema":{"type":"object","properties":{"spillId":{"type":"string","description":"The id from the marker, e.g. \"sha256:<64 hex>\""},"offset":{"type":"integer","minimum":0,"default":0,"description":"Start position in characters"},"limit":{"type":"integer","minimum":1,"maximum":65536,"default":8192,"description":"Number of characters to return"}},"required":["spillId"]}}'

function Invoke-Message($m) {
  $idProp = $m.PSObject.Properties['id']
  if ($null -eq $idProp -or $null -eq $idProp.Value) { return }     # 通知消息不需要回复
  $id = Get-IdJson $idProp.Value
  $method = [string]$m.method
  $p = $m.params
  switch -CaseSensitive ($method) {
    'initialize' {
      $pv = if ($p -and $p.protocolVersion) { [string]$p.protocolVersion } else { '2025-06-18' }
      Send-Json ('{"jsonrpc":"2.0","id":' + $id + ',"result":{"protocolVersion":"' + (ConvertTo-TOJsonString $pv) + '","capabilities":{"tools":{}},"serverInfo":{"name":"token-optimizer","version":"' + $script:TO_VERSION + '"}}}')
    }
    'ping' { Send-Json ('{"jsonrpc":"2.0","id":' + $id + ',"result":{}}') }
    'tools/list' { Send-Json ('{"jsonrpc":"2.0","id":' + $id + ',"result":{"tools":[' + $Tools + ']}}') }
    'tools/call' {
      if (-not $p -or [string]$p.name -cne 'retrieve_spill') {
        Send-Json ('{"jsonrpc":"2.0","id":' + $id + ',"error":{"code":-32602,"message":"Unknown tool"}}'); return
      }
      $a = $p.arguments
      try {
        $r = Get-TOSpill $(if ($a) { $a.spillId }) $(if ($a) { $a.offset }) $(if ($a) { $a.limit })
        $next = if ($null -eq $r.NextOffset) { 'null' } else { [string]$r.NextOffset }
        $meta = '{"spillId":"' + $r.SpillId + '","offset":' + $r.Offset + ',"returnedChars":' + $r.ReturnedChars + ',"totalChars":' + $r.TotalChars + ',"hasMore":' + $(if ($r.HasMore) { 'true' } else { 'false' }) + ',"nextOffset":' + $next + '}'
        $text = ConvertTo-TOJsonString ($meta + "`n" + $r.Content)
        Send-Json ('{"jsonrpc":"2.0","id":' + $id + ',"result":{"content":[{"type":"text","text":"' + $text + '"}]}}')
      } catch {
        $msg = ConvertTo-TOJsonString ([string]$_.Exception.Message)
        Send-Json ('{"jsonrpc":"2.0","id":' + $id + ',"result":{"content":[{"type":"text","text":"' + $msg + '"}],"isError":true}}')
      }
    }
    default { Send-Json ('{"jsonrpc":"2.0","id":' + $id + ',"error":{"code":-32601,"message":"Method not found"}}') }
  }
}

$reader = New-Object System.IO.StreamReader ([Console]::OpenStandardInput()), $script:TOUtf8
while ($null -ne ($line = $reader.ReadLine())) {
  $line = $line.Trim()
  if (-not $line) { continue }
  try { $msg = $line | ConvertFrom-Json } catch { continue }
  try { $null = Invoke-Message $msg } catch { [Console]::Error.WriteLine('token-optimizer: ' + $_.Exception.Message) }
}
exit 0
