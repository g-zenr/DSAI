# Starts the llama.cpp RPC worker. The RPC protocol is insecure by upstream's own warning.
param(
  [Parameter(Mandatory)][string]$BindIp,
  [int]$Port = 50052,
  [string]$Gpu = 'RTX 2050',
  [switch]$IHaveWrittenAuthorization
)
$ErrorActionPreference = 'Stop'
if (-not $IHaveWrittenAuthorization) { throw 'Refusing to start: get written authorization for this device first, then pass -IHaveWrittenAuthorization.' }
$bin = Join-Path $PSScriptRoot 'bin'
if ($BindIp -notmatch '^(127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)') { throw 'BindIp must be a loopback or private address.' }
foreach ($line in Get-Content (Join-Path $PSScriptRoot 'SHA256SUMS.txt')) {
  $hash, $file = $line -split '\s+', 2
  if ((Get-FileHash (Join-Path $PSScriptRoot $file)).Hash -ne $hash) { throw "Checksum mismatch: $file" }
}
$freeMb = [int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1024)
if ($freeMb -lt 3000) { throw "Only $freeMb MB RAM free; close your own applications first (need 3000)." }
$match = @(& "$bin\llama-cli.exe" --list-devices | Select-String "^\s*(\S+):.*$([regex]::Escape($Gpu))")
if ($match.Count -ne 1) { throw "Expected exactly one device matching '$Gpu', found $($match.Count)." }
$device = $match[0].Matches[0].Groups[1].Value
New-Item -ItemType Directory -Force (Join-Path $PSScriptRoot 'logs') | Out-Null
$p = Start-Process "$bin\ggml-rpc-server.exe" -ArgumentList '-H', $BindIp, '-p', $Port, '--device', $device -PassThru -NoNewWindow `
  -RedirectStandardOutput "$PSScriptRoot\logs\worker.out.log" -RedirectStandardError "$PSScriptRoot\logs\worker.err.log"
$p.Id | Set-Content "$PSScriptRoot\worker.pid"
"Worker PID $($p.Id) on ${BindIp}:$Port using $device. Run .\stop-worker.ps1 when testing ends."
