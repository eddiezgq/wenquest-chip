#!/bin/bash
# 在 Linux 机器上开一台全新的 Windows 11 虚拟机，走一遍“打开 WSL2 → 管理员同意 → 重启 → 装版图层 → 出版图”。
# 用法：drive.sh 共享文件夹（里面有 setup.exe、wqlayer.tar.gz、accept_wsl.py）截图文件夹
S=$1; P=$2; mkdir -p "$P"; N=0
shot() { docker exec win sh -c "echo 'screendump /shared/s.ppm' | nc -U -w2 /run/shm/monitor.sock >/dev/null"; sleep 1; convert "$S/s.ppm" -resize 1280x "$P/$(printf %02d $((++K)))-$1.png"; }
key() { docker exec win sh -c "echo 'sendkey $1' | nc -U -w2 /run/shm/monitor.sock >/dev/null"; }
post() { N=$((N + 1)); B="$S/$1-$(printf %02d $N)"; printf '\xef\xbb\xbf%s\n' "$2" > "$B.tmp"; mv "$B.tmp" "$B.ps1"; }
await() { for _ in $(seq 1 "$1"); do [ -e "$B.done" ] && break; sleep 2; done; [ -e "$B.done" ] || echo "（等了 $(($1 * 2)) 秒没做完）"; sed 's/^\xef\xbb\xbf//' "$B.out" 2>/dev/null; }
run() { echo "== $1: ${3:-$2}"; post "$1" "$2"; await "${4:-300}"; }
up() { for _ in $(seq 1 "$1"); do [ -e "$S/up-user.txt" ] && [ -e "$S/up-admin.txt" ] && break; sleep 5; done; [ -e "$S/up-admin.txt" ] || { echo "没起来"; shot 没起来; docker logs win | tail -30; exit 1; }; }
T='& "C:\Program Files\WenQuestChip\python\python.exe" \\host.lan\Data\accept_wsl.py "C:\Program Files\WenQuestChip" "$env:LOCALAPPDATA\WQ" '
W='Test-Path "C:\Program Files\WSL\wsl.exe"; (reg query HKLM\SYSTEM\CurrentControlSet\Services\vmcompute 2>&1 | Select-Object -First 2 | Out-String); (reg query HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Lxss\MSI 2>&1 | Out-String)'
open_() { run user 'Start-Process "C:\Program Files\WenQuestChip\python\pythonw.exe" -ArgumentList "-m","wqchip.desktop" -WorkingDirectory "C:\Program Files\WenQuestChip"; Start-Sleep 25' "开窗口看"; shot "$1"; run user 'Get-Process pythonw, msedge -ErrorAction SilentlyContinue | Stop-Process -Force' 关窗口; }
up 900; sleep 40; shot 新系统
run admin '[Environment]::OSVersion.VersionString; (Get-CimInstance Win32_OperatingSystem).Caption; (Get-CimInstance Win32_ComputerSystem).HypervisorPresent; (Get-CimInstance Win32_Processor | Select-Object Name, VirtualizationFirmwareEnabled, SecondLevelAddressTranslationExtensions, VMMonitorModeExtensions | Format-List | Out-String); (Get-WindowsOptionalFeature -Online | Where-Object FeatureName -match "Linux|VirtualMachinePlatform" | Out-String)' 系统
run admin 'Copy-Item \\host.lan\Data\setup.exe C:\OEM\; Copy-Item \\host.lan\Data\wqlayer.tar.gz C:\OEM\; Start-Process C:\OEM\setup.exe -ArgumentList "/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART","/ALLUSERS" -Wait; Remove-Item "C:\Program Files\WenQuestChip\RELEASE"; Test-Path "C:\Program Files\WenQuestChip\python\python.exe"' 装软件
run user 'whoami /groups | Select-String "Mandatory Level"; $t=Get-Date; wsl.exe --version 2>&1 | Out-String; "退出码 $LASTEXITCODE，$([int]((Get-Date)-$t).TotalSeconds) 秒"' 普通用户叫wsl
run user "$T look" 开之前; run user "$W" 开之前的痕迹; open_ 开之前的窗口
dark() { docker exec win sh -c "echo 'screendump /shared/d.ppm' | nc -U -w2 /run/shm/monitor.sock >/dev/null"; sleep 1; L=$(convert "$S/d.ppm" -colorspace Gray -format '%[fx:int(100*mean)]' info:); [ "$L" -gt 8 ] && [ "$L" -lt 42 ]; }  # 桌面 56，确认窗口 30
for try in 1 2 3 4 5 6; do
  echo "== 第 $try 次点“打开 WSL2”，管理员确认里选“是”"; post user "$T enable look install look --layer C:\\OEM\\wqlayer.tar.gz"
  for _ in $(seq 1 40); do dark && { sleep 2; shot 管理员确认; key alt-y; sleep 4; shot 点了是; break; }; sleep 3; done
  await 900; grep -q restart "$B.out" && break; sleep 900  # 下载被限流（403）就等一等
done; shot 打开以后
run user "$W" 打开以后的痕迹; open_ 打开以后的窗口
run admin 'if (-not (Test-Path "C:\Program Files\WSL\wsl.exe")) { "**界面里没点成，用管理员直接装**"; wsl.exe --install --no-distribution | Out-String }' 兜底 600
run admin 'rm \\host.lan\Data\up-*.txt; shutdown /r /t 3' 重启; sleep 30; up 200; sleep 30; shot 重启以后
run user "$W" 重启以后的痕迹; open_ 重启以后的窗口
run user "$T look install look layout --layer C:\\OEM\\wqlayer.tar.gz" 重启以后 1800; shot 最后
run user 'wsl.exe --version; wsl.exe -l -v; wsl.exe --status' wsl
