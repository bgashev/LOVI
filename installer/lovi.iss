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
ChangesAssociations=yes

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

[Registry]
; меню по правой кнопке и «Открыть с помощью»; строки собирает lovi/shellmenu.py (registry_lines)
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI.Convert"; ValueType: string; ValueData: "Конвертировать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI.Convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI.Convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI.Convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI.Compress"; ValueType: string; ValueData: "Сжать в LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI.Compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI.Compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI.Compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI.Phone"; ValueType: string; ValueData: "Отправить через LOVI Studio"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI.Phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI.Phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI.Phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI.Extract"; ValueType: string; ValueData: "Распаковать здесь (LOVI)"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI.Extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI.Extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI.Extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI.Extract"; ValueType: string; ValueData: "Распаковать здесь (LOVI)"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI.Extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI.Extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI.Extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI.Extract"; ValueType: string; ValueData: "Распаковать здесь (LOVI)"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI.Extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI.Extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI.Extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI.Extract"; ValueType: string; ValueData: "Распаковать здесь (LOVI)"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI.Extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI.Extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI.Extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI.Extract"; ValueType: string; ValueData: "Распаковать здесь (LOVI)"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI.Extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI.Extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI.Extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI.Extract"; ValueType: string; ValueData: "Распаковать здесь (LOVI)"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI.Extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI.Extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI.Extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI.Extract"; ValueType: string; ValueData: "Распаковать здесь (LOVI)"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI.Extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI.Extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI.Extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI.Extract"; ValueType: string; ValueData: "Распаковать здесь (LOVI)"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI.Extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI.Extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI.Extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI.Extract"; ValueType: string; ValueData: "Распаковать здесь (LOVI)"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI.Extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI.Extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI.Extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI.Extract"; ValueType: string; ValueData: "Распаковать здесь (LOVI)"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI.Extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI.Extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI.Extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI.Extract"; ValueType: string; ValueData: "Распаковать здесь (LOVI)"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI.Extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI.Extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI.Extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI.Extract"; ValueType: string; ValueData: "Распаковать здесь (LOVI)"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI.Extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI.Extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI.Extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI.Extract"; ValueType: string; ValueData: "Распаковать здесь (LOVI)"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI.Extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI.Extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI.Extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI.Extract"; ValueType: string; ValueData: "Распаковать здесь (LOVI)"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI.Extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI.Extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI.Extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI.Pack"; ValueType: string; ValueData: "В архив (LOVI)"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI.Pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI.Pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI.Pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI.Pack"; ValueType: string; ValueData: "В архив (LOVI)"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI.Pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI.Pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI.Pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\LOVI\Capabilities"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\LOVI\Capabilities"; ValueType: string; ValueName: "ApplicationDescription"; ValueData: "Фото, видео, музыка, PDF, макеты CorelDRAW, архивы и торренты"
Root: HKCU; Subkey: "Software\RegisteredApplications"; ValueType: string; ValueName: "LOVI"; ValueData: "Software\LOVI\Capabilities"; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.photo"; ValueType: string; ValueData: "LOVI Фото"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.photo\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\photo-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.photo\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Фото"
Root: HKCU; Subkey: "Software\Classes\LOVI.photo\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.photo\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Photo.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.jpg\OpenWithProgids"; ValueType: string; ValueName: "LOVI.photo"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".jpg"; ValueData: "LOVI.photo"
Root: HKCU; Subkey: "Software\Classes\.jpeg\OpenWithProgids"; ValueType: string; ValueName: "LOVI.photo"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".jpeg"; ValueData: "LOVI.photo"
Root: HKCU; Subkey: "Software\Classes\.jfif\OpenWithProgids"; ValueType: string; ValueName: "LOVI.photo"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".jfif"; ValueData: "LOVI.photo"
Root: HKCU; Subkey: "Software\Classes\.png\OpenWithProgids"; ValueType: string; ValueName: "LOVI.photo"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".png"; ValueData: "LOVI.photo"
Root: HKCU; Subkey: "Software\Classes\.webp\OpenWithProgids"; ValueType: string; ValueName: "LOVI.photo"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".webp"; ValueData: "LOVI.photo"
Root: HKCU; Subkey: "Software\Classes\.gif\OpenWithProgids"; ValueType: string; ValueName: "LOVI.photo"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".gif"; ValueData: "LOVI.photo"
Root: HKCU; Subkey: "Software\Classes\.bmp\OpenWithProgids"; ValueType: string; ValueName: "LOVI.photo"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".bmp"; ValueData: "LOVI.photo"
Root: HKCU; Subkey: "Software\Classes\.tif\OpenWithProgids"; ValueType: string; ValueName: "LOVI.photo"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".tif"; ValueData: "LOVI.photo"
Root: HKCU; Subkey: "Software\Classes\.tiff\OpenWithProgids"; ValueType: string; ValueName: "LOVI.photo"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".tiff"; ValueData: "LOVI.photo"
Root: HKCU; Subkey: "Software\Classes\.heic\OpenWithProgids"; ValueType: string; ValueName: "LOVI.photo"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".heic"; ValueData: "LOVI.photo"
Root: HKCU; Subkey: "Software\Classes\.heif\OpenWithProgids"; ValueType: string; ValueName: "LOVI.photo"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".heif"; ValueData: "LOVI.photo"
Root: HKCU; Subkey: "Software\Classes\.avif\OpenWithProgids"; ValueType: string; ValueName: "LOVI.photo"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".avif"; ValueData: "LOVI.photo"
Root: HKCU; Subkey: "Software\Classes\.ico\OpenWithProgids"; ValueType: string; ValueName: "LOVI.photo"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".ico"; ValueData: "LOVI.photo"
Root: HKCU; Subkey: "Software\Classes\.svg\OpenWithProgids"; ValueType: string; ValueName: "LOVI.photo"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".svg"; ValueData: "LOVI.photo"
Root: HKCU; Subkey: "Software\Classes\LOVI.player"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.player\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\video-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.player\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.player\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.player\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.mp4\OpenWithProgids"; ValueType: string; ValueName: "LOVI.player"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mp4"; ValueData: "LOVI.player"
Root: HKCU; Subkey: "Software\Classes\.mov\OpenWithProgids"; ValueType: string; ValueName: "LOVI.player"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mov"; ValueData: "LOVI.player"
Root: HKCU; Subkey: "Software\Classes\.m4v\OpenWithProgids"; ValueType: string; ValueName: "LOVI.player"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".m4v"; ValueData: "LOVI.player"
Root: HKCU; Subkey: "Software\Classes\.mkv\OpenWithProgids"; ValueType: string; ValueName: "LOVI.player"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mkv"; ValueData: "LOVI.player"
Root: HKCU; Subkey: "Software\Classes\.avi\OpenWithProgids"; ValueType: string; ValueName: "LOVI.player"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".avi"; ValueData: "LOVI.player"
Root: HKCU; Subkey: "Software\Classes\.webm\OpenWithProgids"; ValueType: string; ValueName: "LOVI.player"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".webm"; ValueData: "LOVI.player"
Root: HKCU; Subkey: "Software\Classes\.wmv\OpenWithProgids"; ValueType: string; ValueName: "LOVI.player"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".wmv"; ValueData: "LOVI.player"
Root: HKCU; Subkey: "Software\Classes\.flv\OpenWithProgids"; ValueType: string; ValueName: "LOVI.player"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".flv"; ValueData: "LOVI.player"
Root: HKCU; Subkey: "Software\Classes\.mpg\OpenWithProgids"; ValueType: string; ValueName: "LOVI.player"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mpg"; ValueData: "LOVI.player"
Root: HKCU; Subkey: "Software\Classes\.mpeg\OpenWithProgids"; ValueType: string; ValueName: "LOVI.player"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mpeg"; ValueData: "LOVI.player"
Root: HKCU; Subkey: "Software\Classes\.m2ts\OpenWithProgids"; ValueType: string; ValueName: "LOVI.player"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".m2ts"; ValueData: "LOVI.player"
Root: HKCU; Subkey: "Software\Classes\.mts\OpenWithProgids"; ValueType: string; ValueName: "LOVI.player"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mts"; ValueData: "LOVI.player"
Root: HKCU; Subkey: "Software\Classes\.3gp\OpenWithProgids"; ValueType: string; ValueName: "LOVI.player"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".3gp"; ValueData: "LOVI.player"
Root: HKCU; Subkey: "Software\Classes\LOVI.pdf"; ValueType: string; ValueData: "LOVI PDF"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.pdf\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\pdf-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.pdf\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI PDF"
Root: HKCU; Subkey: "Software\Classes\LOVI.pdf\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.pdf\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-PDF.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.pdf\OpenWithProgids"; ValueType: string; ValueName: "LOVI.pdf"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".pdf"; ValueData: "LOVI.pdf"
Root: HKCU; Subkey: "Software\Classes\LOVI.cdr"; ValueType: string; ValueData: "LOVI CDR"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.cdr\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\cdr-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.cdr\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI CDR"
Root: HKCU; Subkey: "Software\Classes\LOVI.cdr\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.cdr\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-CDR.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.cdr\OpenWithProgids"; ValueType: string; ValueName: "LOVI.cdr"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".cdr"; ValueData: "LOVI.cdr"
Root: HKCU; Subkey: "Software\Classes\.cdt\OpenWithProgids"; ValueType: string; ValueName: "LOVI.cdr"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".cdt"; ValueData: "LOVI.cdr"
Root: HKCU; Subkey: "Software\Classes\.cmx\OpenWithProgids"; ValueType: string; ValueName: "LOVI.cdr"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".cmx"; ValueData: "LOVI.cdr"
Root: HKCU; Subkey: "Software\Classes\LOVI.archive"; ValueType: string; ValueData: "LOVI Архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.archive\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\archive-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.archive\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Архив"
Root: HKCU; Subkey: "Software\Classes\LOVI.archive\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.archive\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Archive.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.zip\OpenWithProgids"; ValueType: string; ValueName: "LOVI.archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".zip"; ValueData: "LOVI.archive"
Root: HKCU; Subkey: "Software\Classes\.rar\OpenWithProgids"; ValueType: string; ValueName: "LOVI.archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".rar"; ValueData: "LOVI.archive"
Root: HKCU; Subkey: "Software\Classes\.7z\OpenWithProgids"; ValueType: string; ValueName: "LOVI.archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".7z"; ValueData: "LOVI.archive"
Root: HKCU; Subkey: "Software\Classes\.tar\OpenWithProgids"; ValueType: string; ValueName: "LOVI.archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".tar"; ValueData: "LOVI.archive"
Root: HKCU; Subkey: "Software\Classes\.gz\OpenWithProgids"; ValueType: string; ValueName: "LOVI.archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".gz"; ValueData: "LOVI.archive"
Root: HKCU; Subkey: "Software\Classes\.tgz\OpenWithProgids"; ValueType: string; ValueName: "LOVI.archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".tgz"; ValueData: "LOVI.archive"
Root: HKCU; Subkey: "Software\Classes\.bz2\OpenWithProgids"; ValueType: string; ValueName: "LOVI.archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".bz2"; ValueData: "LOVI.archive"
Root: HKCU; Subkey: "Software\Classes\.tbz2\OpenWithProgids"; ValueType: string; ValueName: "LOVI.archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".tbz2"; ValueData: "LOVI.archive"
Root: HKCU; Subkey: "Software\Classes\.xz\OpenWithProgids"; ValueType: string; ValueName: "LOVI.archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".xz"; ValueData: "LOVI.archive"
Root: HKCU; Subkey: "Software\Classes\.txz\OpenWithProgids"; ValueType: string; ValueName: "LOVI.archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".txz"; ValueData: "LOVI.archive"
Root: HKCU; Subkey: "Software\Classes\.cbz\OpenWithProgids"; ValueType: string; ValueName: "LOVI.archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".cbz"; ValueData: "LOVI.archive"
Root: HKCU; Subkey: "Software\Classes\.cbr\OpenWithProgids"; ValueType: string; ValueName: "LOVI.archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".cbr"; ValueData: "LOVI.archive"
Root: HKCU; Subkey: "Software\Classes\.iso\OpenWithProgids"; ValueType: string; ValueName: "LOVI.archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".iso"; ValueData: "LOVI.archive"
Root: HKCU; Subkey: "Software\Classes\.cab\OpenWithProgids"; ValueType: string; ValueName: "LOVI.archive"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".cab"; ValueData: "LOVI.archive"
Root: HKCU; Subkey: "Software\Classes\LOVI.torrent"; ValueType: string; ValueData: "LOVI Торрент"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.torrent\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\torrent-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.torrent\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Торрент"
Root: HKCU; Subkey: "Software\Classes\LOVI.torrent\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.torrent\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Torrent.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.torrent\OpenWithProgids"; ValueType: string; ValueName: "LOVI.torrent"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".torrent"; ValueData: "LOVI.torrent"
Root: HKCU; Subkey: "Software\Classes\LOVI.music"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.music\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\music-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.music\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.music\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.music\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.mp3\OpenWithProgids"; ValueType: string; ValueName: "LOVI.music"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mp3"; ValueData: "LOVI.music"
Root: HKCU; Subkey: "Software\Classes\.wav\OpenWithProgids"; ValueType: string; ValueName: "LOVI.music"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".wav"; ValueData: "LOVI.music"
Root: HKCU; Subkey: "Software\Classes\.flac\OpenWithProgids"; ValueType: string; ValueName: "LOVI.music"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".flac"; ValueData: "LOVI.music"
Root: HKCU; Subkey: "Software\Classes\.aac\OpenWithProgids"; ValueType: string; ValueName: "LOVI.music"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".aac"; ValueData: "LOVI.music"
Root: HKCU; Subkey: "Software\Classes\.m4a\OpenWithProgids"; ValueType: string; ValueName: "LOVI.music"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".m4a"; ValueData: "LOVI.music"
Root: HKCU; Subkey: "Software\Classes\.ogg\OpenWithProgids"; ValueType: string; ValueName: "LOVI.music"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".ogg"; ValueData: "LOVI.music"
Root: HKCU; Subkey: "Software\Classes\.opus\OpenWithProgids"; ValueType: string; ValueName: "LOVI.music"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".opus"; ValueData: "LOVI.music"
Root: HKCU; Subkey: "Software\Classes\.wma\OpenWithProgids"; ValueType: string; ValueName: "LOVI.music"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".wma"; ValueData: "LOVI.music"
Root: HKCU; Subkey: "Software\Classes\.aif\OpenWithProgids"; ValueType: string; ValueName: "LOVI.music"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".aif"; ValueData: "LOVI.music"
Root: HKCU; Subkey: "Software\Classes\.aiff\OpenWithProgids"; ValueType: string; ValueName: "LOVI.music"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".aiff"; ValueData: "LOVI.music"
Root: HKCU; Subkey: "Software\Classes\.mp3\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.wav\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.flac\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.aac\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.m4a\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.ogg\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.opus\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.wma\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.aif\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.aiff\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.magnet"; ValueType: string; ValueData: "LOVI Торрент: magnet-ссылка"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.magnet\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\torrent-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.magnet\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Торрент"
Root: HKCU; Subkey: "Software\Classes\LOVI.magnet\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.magnet\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Torrent.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\LOVI.magnet"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKCU; Subkey: "Software\LOVI\Capabilities\URLAssociations"; ValueType: string; ValueName: "magnet"; ValueData: "LOVI.magnet"
Root: HKCU; Subkey: "Software\Classes\Applications\LOVI.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "LOVI Studio"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Applications\LOVI.exe"; ValueType: string; ValueName: "NoOpenWith"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\Applications\LOVI-Photo.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "LOVI Фото"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Applications\LOVI-Player.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Applications\LOVI-PDF.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "LOVI PDF"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Applications\LOVI-CDR.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "LOVI CDR"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Applications\LOVI-Archive.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "LOVI Архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Applications\LOVI-Torrent.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "LOVI Торрент"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\MuiCache"; ValueType: none; ValueName: "{app}\LOVI.exe.FriendlyAppName"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\MuiCache"; ValueType: none; ValueName: "{app}\LOVI.exe.ApplicationCompany"; Flags: deletevalue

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
