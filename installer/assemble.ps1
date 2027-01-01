# 拼安装内容：程序 + 自带的 Python + 第三方库 + Icarus Verilog
#   pwsh assemble.ps1 -Out C:\pkg -Version 0.1.0 [-Edition cn] -Layer layer.json
param([Parameter(Mandatory)][string]$Out, [Parameter(Mandatory)][string]$Version, [ValidateSet("intl", "cn")][string]$Edition = "intl", [Parameter(Mandatory)][string]$Layer)
$ErrorActionPreference = "Stop"; $ProgressPreference = "SilentlyContinue"; $env:PYTHONUTF8 = "1"
$repo = (Resolve-Path "$PSScriptRoot\..").Path
python "$repo\installer\bundle.py" $Out $Version --edition $Edition --layer $Layer; if ($LASTEXITCODE -ne 0) { throw "收程序" }
# Python 官方的嵌入版：核对 Python 基金会的签名
$v = "3.12.10"; $zip = "$env:TEMP\py.zip"
Invoke-WebRequest -UseBasicParsing "https://www.python.org/ftp/python/$v/python-$v-embed-amd64.zip" -OutFile $zip
Expand-Archive $zip "$Out\python" -Force
$sig = Get-AuthenticodeSignature "$Out\python\python.exe"
if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch "Python Software Foundation") { throw "Python 的签名不对" }
Set-Content "$Out\python\python312._pth" "python312.zip`n.`n..`n..\lib" -Encoding ascii
python -m pip install -q --no-warn-script-location --only-binary=:all: --platform win_amd64 --python-version 3.12 --target "$Out\lib" yowasp-yosys==0.72.0.0.post1310 z3-solver==5.5.0.0 PyYAML==6.0.3
if ($LASTEXITCODE -ne 0) { throw "装第三方库" }
if (-not (Test-Path "$Out\lib\bin\z3.exe")) { throw "没有 z3.exe" }
Get-ChildItem "$Out\lib\bin" -Exclude z3.exe | Remove-Item -Force
# Icarus Verilog（GPL 2，单独程序）
choco install iverilog -y --no-progress | Select-Object -Last 2
$exe = Get-ChildItem "C:\iverilog", "C:\Program Files\iverilog", "C:\Program Files (x86)\iverilog", "C:\ProgramData\chocolatey\lib\iverilog" -Recurse -Filter ivl.exe -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $exe) { Get-ChildItem C:\ProgramData\chocolatey\lib\iverilog -Recurse -ErrorAction SilentlyContinue | Select-Object -First 30 FullName; throw "没有 iverilog" }
$iv = $exe.Directory; while ($iv -and -not (Test-Path "$($iv.FullName)\bin\iverilog.exe")) { $iv = $iv.Parent }   # bin、lib 的上一层
if (-not $iv) { throw "iverilog 的文件夹认不出来：$($exe.FullName)" }
$iv = $iv.FullName; "Icarus Verilog 在 $iv"
New-Item -ItemType Directory -Force "$Out\tools\iverilog" | Out-Null
foreach ($d in "bin", "lib") { Copy-Item "$iv\$d" "$Out\tools\iverilog" -Recurse }
Get-ChildItem $iv -File | Where-Object Name -Match "licen|copying|readme" | Copy-Item -Destination "$Out\tools\iverilog"
$ver = (& "$Out\tools\iverilog\bin\iverilog.exe" -V | Select-Object -First 1)
Set-Content "$Out\licenses\iverilog.md" "# Icarus Verilog`n`n$ver`n`nGPL-2.0-or-later. 未经修改 Unmodified.`n源码 Source: https://github.com/steveicarus/iverilog , Windows build: https://bleyer.org/icarus/" -Encoding utf8
Copy-Item "$PSScriptRoot\icon.ico" $Out
& "$Out\python\python.exe" -m compileall -q --invalidation-mode unchecked-hash "$Out\lib" "$Out\wqchip" | Out-Null   # 装好后不用往安装文件夹里写
if ($Edition -eq "cn") { python -c "import sys; sys.path.insert(0, r'$repo\installer'); import bundle; left = bundle.scan(r'$Out'); print(left); sys.exit(bool(left))"; if ($LASTEXITCODE -ne 0) { throw "国内版里有不该有的字样" } }
"{0:n0} MB" -f ((Get-ChildItem $Out -Recurse -File | Measure-Object Length -Sum).Sum / 1MB)
Get-ChildItem $Out -Directory | ForEach-Object { "{0,6:n0} MB  {1}" -f ((Get-ChildItem $_.FullName -Recurse -File | Measure-Object Length -Sum).Sum / 1MB), $_.Name }
exit 0
