# Runs commands left in the shared folder, as the normal user or as administrator.
param([string]$role)
$d = "\\host.lan\Data"
$env:PYTHONUTF8 = "1"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
while (-not (Test-Path $d)) { Start-Sleep 2 }
"$(Get-Date -Format o)" | Out-File "$d\up-$role.txt" -Encoding utf8
while ($true) {
  Get-ChildItem "$d\$role-*.ps1" -ErrorAction SilentlyContinue | Sort-Object Name | ForEach-Object {
    $b = $_.FullName -replace '\.ps1$', ''
    if (-not (Test-Path "$b.taken")) {
      "x" | Out-File "$b.taken"
      Copy-Item $_.FullName "$env:TEMP\now-$role.ps1" -Force
      & powershell -NoProfile -ExecutionPolicy Bypass -File "$env:TEMP\now-$role.ps1" 2>&1 | Out-File "$b.out" -Encoding utf8
      "x" | Out-File "$b.done"
    }
  }
  Start-Sleep 1
}
