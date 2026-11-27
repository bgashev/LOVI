; Установщик LOVI. Версия передаётся из сборки: ISCC /DVersion=2.19
#ifndef Version
  #define Version "0.0"
#endif

[Setup]
AppId={{7B3E0C52-9A41-4E6F-B0D8-2C5A91F4E7A3}
AppName=LOVI
AppVersion={#Version}
AppVerName=LOVI {#Version}
AppPublisher=BGASHEV
DefaultDirName={localappdata}\Programs\LOVI
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\release
OutputBaseFilename=LOVI-Setup
SetupIconFile=..\lovi.ico
UninstallDisplayIcon={app}\LOVI.exe
UninstallDisplayName=LOVI
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; убираем файлы прошлой версии, чтобы старое не мешало новому
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\ffmpeg"

[Files]
Source: "..\dist\LOVI\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\LOVI"; Filename: "{app}\LOVI.exe"; AppUserModelID: "bgashev.lovi"
Name: "{autodesktop}\LOVI"; Filename: "{app}\LOVI.exe"; AppUserModelID: "bgashev.lovi"; Tasks: desktopicon

[Run]
; обычная установка: галочка «Запустить»
Filename: "{app}\LOVI.exe"; Description: "{cm:LaunchProgram,LOVI}"; Flags: nowait postinstall skipifsilent
; тихое обновление из самой программы: запускаем снова
Filename: "{app}\LOVI.exe"; Flags: nowait; Check: RelaunchWanted

[Code]
function RelaunchWanted: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:NORUN|0}') <> '1');
end;
