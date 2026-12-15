# Read-only inventory. Changes nothing. Runs on either laptop.
$os = Get-CimInstance Win32_OperatingSystem
$sac = (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy' -ErrorAction SilentlyContinue).VerifiedAndReputablePolicyState
[ordered]@{
  os                = "$($os.Caption) $($os.Version)"
  cpu               = (Get-CimInstance Win32_Processor).Name
  total_ram_mb      = [int]($os.TotalVisibleMemorySize / 1024)
  free_ram_mb       = [int]($os.FreePhysicalMemory / 1024)
  free_disk_gb      = [math]::Round((Get-PSDrive C).Free / 1GB, 1)
  gpus              = @(nvidia-smi --query-gpu=name,driver_version,memory.total,memory.free,temperature.gpu --format=csv,noheader)
  # 0 = off, 1 = enforcing (unsigned programs are blocked), 2 = evaluation
  smart_app_control = $sac
  ipv4              = @(Get-NetIPAddress -AddressFamily IPv4 | Where-Object InterfaceAlias -in 'Wi-Fi','Ethernet' | ForEach-Object IPAddress)
  network_profile   = @(Get-NetConnectionProfile | ForEach-Object { "$($_.InterfaceAlias): $($_.NetworkCategory)" })
} | ConvertTo-Json
