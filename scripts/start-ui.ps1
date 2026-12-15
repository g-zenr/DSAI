# Starts the dashboard and the model server. -RogOnly runs without any worker.
# -Workers takes one or more "ip:port" entries, in the order they appear in -Split.
param([switch]$RogOnly, [string[]]$Workers = @('192.168.0.149:50052'), [string]$Split = '80,20', [string]$Model = 'Qwen3-8B-Q4_K_M.gguf', [int]$MaxTokens = 2048, [int]$Context = 4096, [int]$CpuMoe = 0)
$root = Split-Path $PSScriptRoot
$env:COORDINATOR_PORT = '8081'
$env:MODEL_PATH = "$env:USERPROFILE\distributed-ai-data\models\$Model"
$env:MAX_GENERATION_TOKENS = "$MaxTokens"
$env:CONTEXT_SIZE = "$Context"
# A page left over from an earlier start would keep answering on the same port.
Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object CommandLine -like '*coordinator.main*' |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
$dashboard = Start-Process "$root\.venv\Scripts\python.exe" -ArgumentList '-m', 'coordinator.main' -WorkingDirectory $root -PassThru -WindowStyle Hidden
try {
  Start-Process 'http://127.0.0.1:8765'
  $wslRoot = '/mnt/' + $root.Substring(0, 1).ToLower() + $root.Substring(2).Replace('\', '/')
  $target = if ($RogOnly) { 'local' } else { $Workers -join ',' }
  wsl.exe -d Ubuntu-24.04 -u root -- bash "$wslRoot/scripts/wsl/serve.sh" $target $Split $Model $Context $CpuMoe
} finally {
  # The venv launcher starts a child interpreter, so stop the whole tree.
  taskkill.exe /PID $dashboard.Id /T /F | Out-Null
}
