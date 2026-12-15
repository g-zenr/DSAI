param([string]$Worker = '192.168.0.149', [int]$Port = 50052, [int]$Count = 100, [switch]$Tcp)
$p = New-Object System.Net.NetworkInformation.Ping
$times = @(); $lost = 0
1..$Count | ForEach-Object {
  try { $r = $p.Send($Worker, 2000) } catch { $r = $null }
  if ($r -and $r.Status -eq 'Success') { $times += $r.RoundtripTime } else { $lost++ }
  Start-Sleep -Milliseconds 200
}
$s = @($times | Sort-Object)
$out = [ordered]@{
  timestamp = (Get-Date).ToString('o'); target = $Worker; sent = $Count; lost = $lost
  min_ms = $s[0]; median_ms = $s[[int]($s.Count / 2)]; p95_ms = $s[[int]($s.Count * 0.95) - 1]; max_ms = $s[-1]
  avg_ms = [math]::Round(($s | Measure-Object -Average).Average, 1)
}
# TCP check only once an authorized worker is listening.
if ($Tcp) { $out.tcp_open = (Test-NetConnection $Worker -Port $Port).TcpTestSucceeded }
$out | ConvertTo-Json | Tee-Object -FilePath (Join-Path $PSScriptRoot '..\results\network.json')
