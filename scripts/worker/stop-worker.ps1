$pidFile = Join-Path $PSScriptRoot 'worker.pid'
if (-not (Test-Path $pidFile)) { 'No worker.pid; nothing to stop.'; return }
$p = Get-Process -Id (Get-Content $pidFile) -ErrorAction SilentlyContinue
if ($p -and $p.ProcessName -eq 'ggml-rpc-server') { Stop-Process -Id $p.Id; "Stopped worker $($p.Id)." } else { 'Worker was not running.' }
Remove-Item $pidFile
