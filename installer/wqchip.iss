; 问渠芯片安装向导（Inno Setup 6）。ISCC /DSrc=<拼好的文件夹> /DAppVersion=<版本> /O<输出文件夹> wqchip.iss
#ifndef Suffix
  #define Suffix ""
#endif
[Setup]
AppId={{6E0C2B7A-41D3-4F8B-9C15-7A3E90D2F4C6}
AppName=问渠芯片 WenQuest Chip
AppVerName=问渠芯片 WenQuest Chip {#AppVersion} beta
UninstallDisplayName={cm:Title} {#AppVersion}
AppVersion={#AppVersion}
AppPublisher=WenQuest 问渠
AppPublisherURL=https://wenquestrobotics.com/download
DefaultDirName={autopf}\WenQuestChip
DefaultGroupName={cm:Title}
DisableProgramGroupPage=yes
OutputBaseFilename=WenQuestChip-{#AppVersion}{#Suffix}-Setup
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19041
PrivilegesRequiredOverridesAllowed=dialog
WizardStyle=modern
ShowLanguageDialog=yes
CloseApplications=yes
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\icon.ico
[Languages]
Name: "zh"; MessagesFile: "ChineseSimplified.isl"; LicenseFile: "license-zh.txt"
Name: "en"; MessagesFile: "compiler:Default.isl"; LicenseFile: "license-en.txt"
[CustomMessages]
zh.Title=问渠芯片
en.Title=WenQuest Chip
zh.Remove=卸载问渠芯片
en.Remove=Uninstall WenQuest Chip
zh.Launch=启动问渠芯片
en.Launch=Launch WenQuest Chip
[Files]
Source: "{#Src}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "license-zh.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "license-en.txt"; DestDir: "{app}"; Flags: ignoreversion
[InstallDelete]
; 装新版前先清掉旧程序；用户的设计、设置、版图层都不在这里
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\lib"
Type: filesandordirs; Name: "{app}\wqchip"
Type: filesandordirs; Name: "{app}\layout"
Type: filesandordirs; Name: "{app}\designs"
Type: filesandordirs; Name: "{app}\tools"
[UninstallRun]
; 直接叫装好的那个：没装 WSL 的电脑上，系统自带的 wsl.exe 会干等 60 秒
; 版图层是我们装的，一起卸；只认这一个名字，用户自己的 Linux 不动。设计留在用户的文件夹里
Filename: "{commonpf64}\WSL\wsl.exe"; Parameters: "--unregister wqchip"; Flags: runhidden skipifdoesntexist; RunOnceId: "layer"
[UninstallDelete]
Type: filesandordirs; Name: "{commonappdata}\wqchip-tmp-*"
Type: filesandordirs; Name: "{app}"
[Icons]
Name: "{group}\{cm:Title}"; Filename: "{app}\python\pythonw.exe"; Parameters: "-m wqchip.desktop"; WorkingDir: "{app}"; IconFilename: "{app}\icon.ico"
Name: "{autodesktop}\{cm:Title}"; Filename: "{app}\python\pythonw.exe"; Parameters: "-m wqchip.desktop"; WorkingDir: "{app}"; IconFilename: "{app}\icon.ico"
Name: "{group}\{cm:Remove}"; Filename: "{uninstallexe}"
[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "-m wqchip.desktop"; WorkingDir: "{app}"; Description: "{cm:Launch}"; Flags: postinstall nowait skipifsilent
