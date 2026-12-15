# Assembles artifacts\acer-worker.zip from the hash-verified official release.
param([string]$Build = 'b12977')
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$zip = "$env:USERPROFILE\distributed-ai-data\downloads\llama-$Build-bin-win-vulkan-x64.zip"
$expected = '7eb25d19b6279242eadcd6bca45a1ffb2660b7de7fe074014ae6e2dc739c511f'
if ((Get-FileHash $zip).Hash -ne $expected) { throw 'Release zip hash does not match the recorded digest.' }
$stage = "$root\artifacts\acer-worker"
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Force "$stage\bin" | Out-Null
Expand-Archive $zip "$stage\bin"
Copy-Item "$PSScriptRoot\worker\*", "$PSScriptRoot\preflight.ps1" $stage
# App-local Visual C++ runtime, so a laptop without the redistributable needs no install.
foreach ($dll in 'msvcp140.dll', 'msvcp140_1.dll', 'msvcp140_2.dll', 'msvcp140_atomic_wait.dll', 'msvcp140_codecvt_ids.dll', 'vcruntime140.dll', 'vcruntime140_1.dll') {
  $src = "$env:SystemRoot\System32\$dll"
  if ((Get-AuthenticodeSignature $src).Status -ne 'Valid') { throw "Not validly signed: $src" }
  Copy-Item $src "$stage\bin"
}
Get-ChildItem $stage -Recurse -File | ForEach-Object { "$((Get-FileHash $_.FullName).Hash.ToLower())  $($_.FullName.Substring($stage.Length + 1))" } |
  Set-Content "$stage\SHA256SUMS.txt" -Encoding ascii
Compress-Archive "$stage\*" "$root\artifacts\acer-worker.zip" -Force
Get-FileHash "$root\artifacts\acer-worker.zip" | ForEach-Object { "$($_.Hash.ToLower())  acer-worker.zip" }
