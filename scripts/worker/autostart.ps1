# Optional auto-start: runs the RPC worker after sign-in, only on the network it was installed on.
# The RPC protocol has no password, so the worker is stopped as soon as the laptop leaves that network.
#   Install: .\autostart.ps1 -Install -IHaveWrittenAuthorization
#   Remove:  .\autostart.ps1 -Remove
param(
  [switch]$Install,
  [switch]$Remove,
  [string]$BindIp = '192.168.0.149',
  [int]$Port = 50052,
  [switch]$IHaveWrittenAuthorization
)
$ErrorActionPreference = 'Stop'
$launcher = Join-Path ([Environment]::GetFolderPath('Startup')) 'acer-rpc-worker.cmd'
$settings = Join-Path $PSScriptRoot 'autostart.json'

# The router's hardware address identifies the network; ranges like 192.168.0.x are used everywhere.
function Get-RouterMac([string]$Ip) {
  $own = Get-NetIPAddress -IPAddress $Ip -ErrorAction SilentlyContinue
  if (-not $own) { return }
  $route = Get-NetRoute -InterfaceIndex $own.InterfaceIndex -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue | Select-Object -First 1
  if (-not $route) { return }
  $null = Test-Connection $route.NextHop -Count 1 -Quiet
  $router = Get-NetNeighbor -InterfaceIndex $own.InterfaceIndex -IPAddress $route.NextHop -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($router -and $router.LinkLayerAddress -notmatch '^[0:-]*$') { $router.LinkLayerAddress }
}

if ($Remove) {
  Remove-Item $launcher, $settings -ErrorAction SilentlyContinue
  & (Join-Path $PSScriptRoot 'stop-worker.ps1')
  'Auto-start removed.'
  return
}

if ($Install) {
  if (-not $IHaveWrittenAuthorization) { throw 'Refusing to install: get written authorization for this device first, then pass -IHaveWrittenAuthorization.' }
  $mac = Get-RouterMac $BindIp
  if (-not $mac) { throw "Could not identify the router. Check that this laptop has the address $BindIp and is connected to your home network." }
  @{ BindIp = $BindIp; Port = $Port; RouterMac = $mac } | ConvertTo-Json | Set-Content $settings -Encoding utf8
  "@start `"RPC worker`" /min powershell.exe -NoProfile -File `"$PSCommandPath`"" | Set-Content $launcher -Encoding Default
  "Auto-start installed: $launcher"
  'It takes effect at your next sign-in. Remove it with .\autostart.ps1 -Remove'
  return
}

if (-not (Test-Path $settings)) { throw 'Not installed. Run .\autostart.ps1 -Install -IHaveWrittenAuthorization' }
$s = Get-Content $settings -Raw | ConvertFrom-Json

while ($true) {
  if (Get-NetTCPConnection -LocalPort $s.Port -State Listen -ErrorAction SilentlyContinue) { "Port $($s.Port) is already in use; nothing to do."; return }
  if ((Get-RouterMac $s.BindIp) -ne $s.RouterMac) { 'Not on the home network; waiting.'; Start-Sleep 30; continue }
  try {
    & (Join-Path $PSScriptRoot 'start-worker.ps1') -BindIp $s.BindIp -Port $s.Port -IHaveWrittenAuthorization
  } catch {
    "Not started: $_ Trying again in 30 seconds."
    Start-Sleep 30
    continue
  }
  # Keep this window open (closing it stops the worker) and watch the network.
  $worker = Get-Process -Id (Get-Content (Join-Path $PSScriptRoot 'worker.pid'))
  $misses = 0
  while (-not $worker.HasExited -and $misses -lt 3) {
    Start-Sleep 10
    if ((Get-RouterMac $s.BindIp) -eq $s.RouterMac) { $misses = 0 } else { $misses++ }
  }
  if ($worker.HasExited) { 'Worker stopped.'; return }
  'Left the home network; stopping the worker.'
  & (Join-Path $PSScriptRoot 'stop-worker.ps1')
}
