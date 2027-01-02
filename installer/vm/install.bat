@echo off
rem Runs once, as administrator, at the end of Windows setup in the throw-away test machine.
reg add HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System /v EnableLUA /t REG_DWORD /d 1 /f
reg add HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System /v ConsentPromptBehaviorAdmin /t REG_DWORD /d 5 /f
reg add HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System /v PromptOnSecureDesktop /t REG_DWORD /d 1 /f
reg add HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run /v agent /t REG_SZ /d "powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Minimized -File C:\OEM\agent.ps1 user" /f
schtasks /create /f /tn agentadmin /sc onlogon /rl highest /tr "powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Minimized -File C:\OEM\agent.ps1 admin"
powercfg /change standby-timeout-ac 0
powercfg /change monitor-timeout-ac 0
shutdown /r /t 10
