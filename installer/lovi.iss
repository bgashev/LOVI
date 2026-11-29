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
; меню по правой кнопке; строки собирает lovi/shellmenu.py (registry_lines)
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
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI.Phone"; ValueType: string; ValueData: "Отправить на телефон (LOVI Studio)"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI.Phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI.Phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI.Phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""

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
