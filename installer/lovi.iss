; Установщик LOVI. Версия передаётся из сборки: ISCC /DVersion=2.19
#ifndef Version
  #define Version "0.0"
#endif
; сколько мегабайт займёт программа: сборка считает по настоящей папке
#ifndef Need
  #define Need "1536"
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
LZMAUseSeparateProcess=yes
LZMANumBlockThreads=4
WizardStyle=modern
ShowLanguageDialog=no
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
Type: filesandordirs; Name: "{app}\llm"

[Files]
Source: "half\half.dll"; Flags: dontcopy
Source: "..\dist\LOVI\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\LOVI"; Filename: "{app}\LOVI.exe"; AppUserModelID: "bgashev.lovi"
Name: "{autodesktop}\LOVI"; Filename: "{app}\LOVI.exe"; AppUserModelID: "bgashev.lovi"; Tasks: desktopicon
; чинит LOVI, даже если она не открывается
Name: "{autoprograms}\Восстановить LOVI"; Filename: "{app}\LOVI-Update.exe"; Parameters: "--repair"

[Registry]
; LOVI Camera пишется в реестр из самой программы, здесь только уборка при удалении
Root: HKCU; Subkey: "Software\Classes\CLSID\{{7C1E5B0A-3C0E-4D5B-9E57-1A0B7F2C9D41}"; ValueType: none; Flags: dontcreatekey uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\CLSID\{{860BB310-5D01-11d0-BD3B-00A0C911CE86}\Instance\{{7C1E5B0A-3C0E-4D5B-9E57-1A0B7F2C9D41}"; ValueType: none; Flags: dontcreatekey uninsdeletekey
Root: HKCU32; Subkey: "Software\Classes\CLSID\{{7C1E5B0A-3C0E-4D5B-9E57-1A0B7F2C9D41}"; ValueType: none; Flags: dontcreatekey uninsdeletekey
Root: HKCU32; Subkey: "Software\Classes\CLSID\{{860BB310-5D01-11d0-BD3B-00A0C911CE86}\Instance\{{7C1E5B0A-3C0E-4D5B-9E57-1A0B7F2C9D41}"; ValueType: none; Flags: dontcreatekey uninsdeletekey
; отдельный обновлятор: после входа в систему проверяет, запускается ли LOVI (installer/rescue.cs)
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "LOVI-Update"; ValueData: """{app}\LOVI-Update.exe"" --auto"; Flags: uninsdeletevalue
; автозапуск включают в самой программе: при удалении убираем и его
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "LOVI"; Flags: dontcreatekey uninsdeletevalue
; меню по правой кнопке и «Открыть с помощью»; строки собирает lovi/shellmenu.py (registry_lines)
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.3gp\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI\shell\3extract"; ValueType: string; ValueData: "Распаковать здесь"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI\shell\3extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.7z\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aac\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avif\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI\shell\3extract"; ValueType: string; ValueData: "Распаковать здесь"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI\shell\3extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bz2\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI\shell\3extract"; ValueType: string; ValueData: "Распаковать здесь"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI\shell\3extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cab\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI\shell\3extract"; ValueType: string; ValueData: "Распаковать здесь"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI\shell\3extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbr\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI\shell\3extract"; ValueType: string; ValueData: "Распаковать здесь"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI\shell\3extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.cbz\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.flv\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI\shell\3extract"; ValueType: string; ValueData: "Распаковать здесь"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI\shell\3extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gz\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI\shell\3extract"; ValueType: string; ValueData: "Распаковать здесь"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI\shell\3extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.iso\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jfif\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m2ts\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mts\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.opus\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI\shell\3extract"; ValueType: string; ValueData: "Распаковать здесь"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI\shell\3extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.rar\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI\shell\3extract"; ValueType: string; ValueData: "Распаковать здесь"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI\shell\3extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tar\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI\shell\3extract"; ValueType: string; ValueData: "Распаковать здесь"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI\shell\3extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tbz2\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI\shell\3extract"; ValueType: string; ValueData: "Распаковать здесь"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI\shell\3extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tgz\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ts\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI\shell\3extract"; ValueType: string; ValueData: "Распаковать здесь"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI\shell\3extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.txz\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wma\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI\shell\1convert"; ValueType: string; ValueData: "Конвертировать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI\shell\1convert"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI\shell\1convert\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --convert ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI\shell\2compress"; ValueType: string; ValueData: "Сжать"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI\shell\2compress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI\shell\2compress\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --compress ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI\shell\3extract"; ValueType: string; ValueData: "Распаковать здесь"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI\shell\3extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.xz\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI\shell\3extract"; ValueType: string; ValueData: "Распаковать здесь"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI\shell\3extract"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI\shell\3extract\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --extract ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\*\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI.Convert"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI.Compress"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI.Extract"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI.Pack"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI.Phone"; ValueType: none; Flags: deletekey
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI"; ValueType: string; ValueName: "MUIVerb"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI"; ValueType: string; ValueName: "SubCommands"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI\shell\4pack"; ValueType: string; ValueData: "В архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI\shell\4pack"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI\shell\4pack\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --pack ""%1"""
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI\shell\5phone"; ValueType: string; ValueData: "LOVI Drop"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI\shell\5phone"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"
Root: HKCU; Subkey: "Software\Classes\Directory\shell\LOVI\shell\5phone\command"; ValueType: string; ValueData: """{app}\LOVI.exe"" --phone ""%1"""
Root: HKCU; Subkey: "Software\LOVI\Capabilities"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\LOVI\Capabilities"; ValueType: string; ValueName: "ApplicationDescription"; ValueData: "Фото, видео, музыка, PDF, макеты CorelDRAW, архивы и торренты"
Root: HKCU; Subkey: "Software\RegisteredApplications"; ValueType: string; ValueName: "LOVI"; ValueData: "Software\LOVI\Capabilities"; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.jpg"; ValueType: string; ValueData: "LOVI Фото"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.jpg\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\jpg-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.jpg\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Фото"
Root: HKCU; Subkey: "Software\Classes\LOVI.jpg\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.jpg\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Photo.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.jpg\OpenWithProgids"; ValueType: string; ValueName: "LOVI.jpg"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".jpg"; ValueData: "LOVI.jpg"
Root: HKCU; Subkey: "Software\Classes\.jpg\OpenWithProgids"; ValueType: none; ValueName: "LOVI.photo"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.jpeg"; ValueType: string; ValueData: "LOVI Фото"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.jpeg\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\jpeg-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.jpeg\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Фото"
Root: HKCU; Subkey: "Software\Classes\LOVI.jpeg\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.jpeg\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Photo.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.jpeg\OpenWithProgids"; ValueType: string; ValueName: "LOVI.jpeg"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".jpeg"; ValueData: "LOVI.jpeg"
Root: HKCU; Subkey: "Software\Classes\.jpeg\OpenWithProgids"; ValueType: none; ValueName: "LOVI.photo"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.jfif"; ValueType: string; ValueData: "LOVI Фото"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.jfif\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\jfif-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.jfif\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Фото"
Root: HKCU; Subkey: "Software\Classes\LOVI.jfif\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.jfif\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Photo.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.jfif\OpenWithProgids"; ValueType: string; ValueName: "LOVI.jfif"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".jfif"; ValueData: "LOVI.jfif"
Root: HKCU; Subkey: "Software\Classes\.jfif\OpenWithProgids"; ValueType: none; ValueName: "LOVI.photo"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.png"; ValueType: string; ValueData: "LOVI Фото"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.png\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\png-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.png\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Фото"
Root: HKCU; Subkey: "Software\Classes\LOVI.png\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.png\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Photo.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.png\OpenWithProgids"; ValueType: string; ValueName: "LOVI.png"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".png"; ValueData: "LOVI.png"
Root: HKCU; Subkey: "Software\Classes\.png\OpenWithProgids"; ValueType: none; ValueName: "LOVI.photo"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.webp"; ValueType: string; ValueData: "LOVI Фото"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.webp\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\webp-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.webp\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Фото"
Root: HKCU; Subkey: "Software\Classes\LOVI.webp\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.webp\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Photo.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.webp\OpenWithProgids"; ValueType: string; ValueName: "LOVI.webp"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".webp"; ValueData: "LOVI.webp"
Root: HKCU; Subkey: "Software\Classes\.webp\OpenWithProgids"; ValueType: none; ValueName: "LOVI.photo"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.gif"; ValueType: string; ValueData: "LOVI Фото"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.gif\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\gif-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.gif\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Фото"
Root: HKCU; Subkey: "Software\Classes\LOVI.gif\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.gif\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Photo.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.gif\OpenWithProgids"; ValueType: string; ValueName: "LOVI.gif"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".gif"; ValueData: "LOVI.gif"
Root: HKCU; Subkey: "Software\Classes\.gif\OpenWithProgids"; ValueType: none; ValueName: "LOVI.photo"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.bmp"; ValueType: string; ValueData: "LOVI Фото"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.bmp\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\bmp-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.bmp\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Фото"
Root: HKCU; Subkey: "Software\Classes\LOVI.bmp\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.bmp\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Photo.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.bmp\OpenWithProgids"; ValueType: string; ValueName: "LOVI.bmp"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".bmp"; ValueData: "LOVI.bmp"
Root: HKCU; Subkey: "Software\Classes\.bmp\OpenWithProgids"; ValueType: none; ValueName: "LOVI.photo"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.tif"; ValueType: string; ValueData: "LOVI Фото"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.tif\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\tif-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.tif\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Фото"
Root: HKCU; Subkey: "Software\Classes\LOVI.tif\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.tif\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Photo.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.tif\OpenWithProgids"; ValueType: string; ValueName: "LOVI.tif"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".tif"; ValueData: "LOVI.tif"
Root: HKCU; Subkey: "Software\Classes\.tif\OpenWithProgids"; ValueType: none; ValueName: "LOVI.photo"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.tiff"; ValueType: string; ValueData: "LOVI Фото"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.tiff\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\tiff-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.tiff\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Фото"
Root: HKCU; Subkey: "Software\Classes\LOVI.tiff\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.tiff\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Photo.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.tiff\OpenWithProgids"; ValueType: string; ValueName: "LOVI.tiff"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".tiff"; ValueData: "LOVI.tiff"
Root: HKCU; Subkey: "Software\Classes\.tiff\OpenWithProgids"; ValueType: none; ValueName: "LOVI.photo"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.heic"; ValueType: string; ValueData: "LOVI Фото"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.heic\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\heic-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.heic\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Фото"
Root: HKCU; Subkey: "Software\Classes\LOVI.heic\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.heic\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Photo.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.heic\OpenWithProgids"; ValueType: string; ValueName: "LOVI.heic"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".heic"; ValueData: "LOVI.heic"
Root: HKCU; Subkey: "Software\Classes\.heic\OpenWithProgids"; ValueType: none; ValueName: "LOVI.photo"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.heif"; ValueType: string; ValueData: "LOVI Фото"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.heif\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\heif-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.heif\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Фото"
Root: HKCU; Subkey: "Software\Classes\LOVI.heif\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.heif\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Photo.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.heif\OpenWithProgids"; ValueType: string; ValueName: "LOVI.heif"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".heif"; ValueData: "LOVI.heif"
Root: HKCU; Subkey: "Software\Classes\.heif\OpenWithProgids"; ValueType: none; ValueName: "LOVI.photo"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.avif"; ValueType: string; ValueData: "LOVI Фото"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.avif\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\avif-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.avif\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Фото"
Root: HKCU; Subkey: "Software\Classes\LOVI.avif\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.avif\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Photo.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.avif\OpenWithProgids"; ValueType: string; ValueName: "LOVI.avif"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".avif"; ValueData: "LOVI.avif"
Root: HKCU; Subkey: "Software\Classes\.avif\OpenWithProgids"; ValueType: none; ValueName: "LOVI.photo"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.ico"; ValueType: string; ValueData: "LOVI Фото"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.ico\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\ico-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.ico\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Фото"
Root: HKCU; Subkey: "Software\Classes\LOVI.ico\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.ico\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Photo.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.ico\OpenWithProgids"; ValueType: string; ValueName: "LOVI.ico"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".ico"; ValueData: "LOVI.ico"
Root: HKCU; Subkey: "Software\Classes\.ico\OpenWithProgids"; ValueType: none; ValueName: "LOVI.photo"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.svg"; ValueType: string; ValueData: "LOVI Фото"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.svg\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\svg-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.svg\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Фото"
Root: HKCU; Subkey: "Software\Classes\LOVI.svg\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.svg\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Photo.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.svg\OpenWithProgids"; ValueType: string; ValueName: "LOVI.svg"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".svg"; ValueData: "LOVI.svg"
Root: HKCU; Subkey: "Software\Classes\.svg\OpenWithProgids"; ValueType: none; ValueName: "LOVI.photo"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.mp4"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.mp4\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\mp4-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.mp4\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.mp4\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.mp4\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.mp4\OpenWithProgids"; ValueType: string; ValueName: "LOVI.mp4"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mp4"; ValueData: "LOVI.mp4"
Root: HKCU; Subkey: "Software\Classes\.mp4\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.mp4\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.mov"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.mov\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\mov-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.mov\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.mov\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.mov\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.mov\OpenWithProgids"; ValueType: string; ValueName: "LOVI.mov"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mov"; ValueData: "LOVI.mov"
Root: HKCU; Subkey: "Software\Classes\.mov\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.mov\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.m4v"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.m4v\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\m4v-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.m4v\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.m4v\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.m4v\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.m4v\OpenWithProgids"; ValueType: string; ValueName: "LOVI.m4v"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".m4v"; ValueData: "LOVI.m4v"
Root: HKCU; Subkey: "Software\Classes\.m4v\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.m4v\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.mkv"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.mkv\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\mkv-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.mkv\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.mkv\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.mkv\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.mkv\OpenWithProgids"; ValueType: string; ValueName: "LOVI.mkv"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mkv"; ValueData: "LOVI.mkv"
Root: HKCU; Subkey: "Software\Classes\.mkv\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.mkv\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.avi"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.avi\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\avi-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.avi\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.avi\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.avi\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.avi\OpenWithProgids"; ValueType: string; ValueName: "LOVI.avi"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".avi"; ValueData: "LOVI.avi"
Root: HKCU; Subkey: "Software\Classes\.avi\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.avi\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.webm"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.webm\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\webm-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.webm\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.webm\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.webm\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.webm\OpenWithProgids"; ValueType: string; ValueName: "LOVI.webm"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".webm"; ValueData: "LOVI.webm"
Root: HKCU; Subkey: "Software\Classes\.webm\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.webm\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.wmv"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.wmv\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\wmv-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.wmv\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.wmv\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.wmv\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.wmv\OpenWithProgids"; ValueType: string; ValueName: "LOVI.wmv"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".wmv"; ValueData: "LOVI.wmv"
Root: HKCU; Subkey: "Software\Classes\.wmv\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.wmv\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.flv"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.flv\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\flv-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.flv\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.flv\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.flv\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.flv\OpenWithProgids"; ValueType: string; ValueName: "LOVI.flv"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".flv"; ValueData: "LOVI.flv"
Root: HKCU; Subkey: "Software\Classes\.flv\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.flv\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.mpg"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.mpg\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\mpg-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.mpg\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.mpg\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.mpg\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.mpg\OpenWithProgids"; ValueType: string; ValueName: "LOVI.mpg"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mpg"; ValueData: "LOVI.mpg"
Root: HKCU; Subkey: "Software\Classes\.mpg\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.mpg\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.mpeg"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.mpeg\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\mpeg-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.mpeg\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.mpeg\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.mpeg\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.mpeg\OpenWithProgids"; ValueType: string; ValueName: "LOVI.mpeg"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mpeg"; ValueData: "LOVI.mpeg"
Root: HKCU; Subkey: "Software\Classes\.mpeg\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.mpeg\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.m2ts"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.m2ts\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\m2ts-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.m2ts\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.m2ts\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.m2ts\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.m2ts\OpenWithProgids"; ValueType: string; ValueName: "LOVI.m2ts"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".m2ts"; ValueData: "LOVI.m2ts"
Root: HKCU; Subkey: "Software\Classes\.m2ts\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.m2ts\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.mts"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.mts\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\mts-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.mts\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.mts\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.mts\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.mts\OpenWithProgids"; ValueType: string; ValueName: "LOVI.mts"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mts"; ValueData: "LOVI.mts"
Root: HKCU; Subkey: "Software\Classes\.mts\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.mts\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.3gp"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.3gp\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\3gp-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.3gp\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.3gp\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.3gp\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.3gp\OpenWithProgids"; ValueType: string; ValueName: "LOVI.3gp"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".3gp"; ValueData: "LOVI.3gp"
Root: HKCU; Subkey: "Software\Classes\.3gp\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.3gp\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.mp3"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.mp3\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\mp3-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.mp3\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.mp3\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.mp3\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.mp3\OpenWithProgids"; ValueType: string; ValueName: "LOVI.mp3"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mp3"; ValueData: "LOVI.mp3"
Root: HKCU; Subkey: "Software\Classes\.mp3\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.mp3\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.wav"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.wav\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\wav-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.wav\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.wav\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.wav\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.wav\OpenWithProgids"; ValueType: string; ValueName: "LOVI.wav"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".wav"; ValueData: "LOVI.wav"
Root: HKCU; Subkey: "Software\Classes\.wav\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.wav\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.flac"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.flac\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\flac-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.flac\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.flac\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.flac\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.flac\OpenWithProgids"; ValueType: string; ValueName: "LOVI.flac"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".flac"; ValueData: "LOVI.flac"
Root: HKCU; Subkey: "Software\Classes\.flac\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.flac\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.aac"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.aac\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\aac-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.aac\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.aac\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.aac\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.aac\OpenWithProgids"; ValueType: string; ValueName: "LOVI.aac"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".aac"; ValueData: "LOVI.aac"
Root: HKCU; Subkey: "Software\Classes\.aac\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.aac\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.m4a"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.m4a\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\m4a-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.m4a\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.m4a\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.m4a\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.m4a\OpenWithProgids"; ValueType: string; ValueName: "LOVI.m4a"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".m4a"; ValueData: "LOVI.m4a"
Root: HKCU; Subkey: "Software\Classes\.m4a\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.m4a\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.ogg"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.ogg\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\ogg-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.ogg\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.ogg\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.ogg\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.ogg\OpenWithProgids"; ValueType: string; ValueName: "LOVI.ogg"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".ogg"; ValueData: "LOVI.ogg"
Root: HKCU; Subkey: "Software\Classes\.ogg\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.ogg\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.opus"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.opus\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\opus-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.opus\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.opus\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.opus\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.opus\OpenWithProgids"; ValueType: string; ValueName: "LOVI.opus"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".opus"; ValueData: "LOVI.opus"
Root: HKCU; Subkey: "Software\Classes\.opus\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.opus\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.wma"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.wma\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\wma-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.wma\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.wma\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.wma\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.wma\OpenWithProgids"; ValueType: string; ValueName: "LOVI.wma"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".wma"; ValueData: "LOVI.wma"
Root: HKCU; Subkey: "Software\Classes\.wma\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.wma\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.aif"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.aif\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\aif-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.aif\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.aif\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.aif\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.aif\OpenWithProgids"; ValueType: string; ValueName: "LOVI.aif"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".aif"; ValueData: "LOVI.aif"
Root: HKCU; Subkey: "Software\Classes\.aif\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.aif\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.aiff"; ValueType: string; ValueData: "LOVI Плеер"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.aiff\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\aiff-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.aiff\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Плеер"
Root: HKCU; Subkey: "Software\Classes\LOVI.aiff\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.aiff\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Player.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.aiff\OpenWithProgids"; ValueType: string; ValueName: "LOVI.aiff"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".aiff"; ValueData: "LOVI.aiff"
Root: HKCU; Subkey: "Software\Classes\.aiff\OpenWithProgids"; ValueType: none; ValueName: "LOVI.player"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\.aiff\OpenWithProgids"; ValueType: none; ValueName: "LOVI.music"; Flags: deletevalue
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
Root: HKCU; Subkey: "Software\Classes\LOVI.cdt"; ValueType: string; ValueData: "LOVI CDR"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.cdt\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\cdt-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.cdt\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI CDR"
Root: HKCU; Subkey: "Software\Classes\LOVI.cdt\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.cdt\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-CDR.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.cdt\OpenWithProgids"; ValueType: string; ValueName: "LOVI.cdt"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".cdt"; ValueData: "LOVI.cdt"
Root: HKCU; Subkey: "Software\Classes\.cdt\OpenWithProgids"; ValueType: none; ValueName: "LOVI.cdr"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.cmx"; ValueType: string; ValueData: "LOVI CDR"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.cmx\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\cmx-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.cmx\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI CDR"
Root: HKCU; Subkey: "Software\Classes\LOVI.cmx\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.cmx\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-CDR.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.cmx\OpenWithProgids"; ValueType: string; ValueName: "LOVI.cmx"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".cmx"; ValueData: "LOVI.cmx"
Root: HKCU; Subkey: "Software\Classes\.cmx\OpenWithProgids"; ValueType: none; ValueName: "LOVI.cdr"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.zip"; ValueType: string; ValueData: "LOVI Архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.zip\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\zip-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.zip\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Архив"
Root: HKCU; Subkey: "Software\Classes\LOVI.zip\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.zip\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Archive.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.zip\OpenWithProgids"; ValueType: string; ValueName: "LOVI.zip"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".zip"; ValueData: "LOVI.zip"
Root: HKCU; Subkey: "Software\Classes\.zip\OpenWithProgids"; ValueType: none; ValueName: "LOVI.archive"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.rar"; ValueType: string; ValueData: "LOVI Архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.rar\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\rar-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.rar\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Архив"
Root: HKCU; Subkey: "Software\Classes\LOVI.rar\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.rar\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Archive.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.rar\OpenWithProgids"; ValueType: string; ValueName: "LOVI.rar"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".rar"; ValueData: "LOVI.rar"
Root: HKCU; Subkey: "Software\Classes\.rar\OpenWithProgids"; ValueType: none; ValueName: "LOVI.archive"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.7z"; ValueType: string; ValueData: "LOVI Архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.7z\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\7z-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.7z\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Архив"
Root: HKCU; Subkey: "Software\Classes\LOVI.7z\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.7z\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Archive.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.7z\OpenWithProgids"; ValueType: string; ValueName: "LOVI.7z"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".7z"; ValueData: "LOVI.7z"
Root: HKCU; Subkey: "Software\Classes\.7z\OpenWithProgids"; ValueType: none; ValueName: "LOVI.archive"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.tar"; ValueType: string; ValueData: "LOVI Архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.tar\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\tar-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.tar\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Архив"
Root: HKCU; Subkey: "Software\Classes\LOVI.tar\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.tar\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Archive.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.tar\OpenWithProgids"; ValueType: string; ValueName: "LOVI.tar"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".tar"; ValueData: "LOVI.tar"
Root: HKCU; Subkey: "Software\Classes\.tar\OpenWithProgids"; ValueType: none; ValueName: "LOVI.archive"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.gz"; ValueType: string; ValueData: "LOVI Архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.gz\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\gz-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.gz\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Архив"
Root: HKCU; Subkey: "Software\Classes\LOVI.gz\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.gz\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Archive.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.gz\OpenWithProgids"; ValueType: string; ValueName: "LOVI.gz"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".gz"; ValueData: "LOVI.gz"
Root: HKCU; Subkey: "Software\Classes\.gz\OpenWithProgids"; ValueType: none; ValueName: "LOVI.archive"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.tgz"; ValueType: string; ValueData: "LOVI Архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.tgz\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\tgz-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.tgz\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Архив"
Root: HKCU; Subkey: "Software\Classes\LOVI.tgz\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.tgz\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Archive.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.tgz\OpenWithProgids"; ValueType: string; ValueName: "LOVI.tgz"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".tgz"; ValueData: "LOVI.tgz"
Root: HKCU; Subkey: "Software\Classes\.tgz\OpenWithProgids"; ValueType: none; ValueName: "LOVI.archive"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.bz2"; ValueType: string; ValueData: "LOVI Архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.bz2\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\bz2-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.bz2\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Архив"
Root: HKCU; Subkey: "Software\Classes\LOVI.bz2\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.bz2\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Archive.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.bz2\OpenWithProgids"; ValueType: string; ValueName: "LOVI.bz2"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".bz2"; ValueData: "LOVI.bz2"
Root: HKCU; Subkey: "Software\Classes\.bz2\OpenWithProgids"; ValueType: none; ValueName: "LOVI.archive"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.tbz2"; ValueType: string; ValueData: "LOVI Архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.tbz2\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\tbz2-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.tbz2\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Архив"
Root: HKCU; Subkey: "Software\Classes\LOVI.tbz2\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.tbz2\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Archive.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.tbz2\OpenWithProgids"; ValueType: string; ValueName: "LOVI.tbz2"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".tbz2"; ValueData: "LOVI.tbz2"
Root: HKCU; Subkey: "Software\Classes\.tbz2\OpenWithProgids"; ValueType: none; ValueName: "LOVI.archive"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.xz"; ValueType: string; ValueData: "LOVI Архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.xz\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\xz-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.xz\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Архив"
Root: HKCU; Subkey: "Software\Classes\LOVI.xz\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.xz\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Archive.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.xz\OpenWithProgids"; ValueType: string; ValueName: "LOVI.xz"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".xz"; ValueData: "LOVI.xz"
Root: HKCU; Subkey: "Software\Classes\.xz\OpenWithProgids"; ValueType: none; ValueName: "LOVI.archive"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.txz"; ValueType: string; ValueData: "LOVI Архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.txz\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\txz-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.txz\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Архив"
Root: HKCU; Subkey: "Software\Classes\LOVI.txz\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.txz\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Archive.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.txz\OpenWithProgids"; ValueType: string; ValueName: "LOVI.txz"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".txz"; ValueData: "LOVI.txz"
Root: HKCU; Subkey: "Software\Classes\.txz\OpenWithProgids"; ValueType: none; ValueName: "LOVI.archive"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.cbz"; ValueType: string; ValueData: "LOVI Архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.cbz\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\cbz-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.cbz\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Архив"
Root: HKCU; Subkey: "Software\Classes\LOVI.cbz\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.cbz\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Archive.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.cbz\OpenWithProgids"; ValueType: string; ValueName: "LOVI.cbz"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".cbz"; ValueData: "LOVI.cbz"
Root: HKCU; Subkey: "Software\Classes\.cbz\OpenWithProgids"; ValueType: none; ValueName: "LOVI.archive"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.cbr"; ValueType: string; ValueData: "LOVI Архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.cbr\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\cbr-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.cbr\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Архив"
Root: HKCU; Subkey: "Software\Classes\LOVI.cbr\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.cbr\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Archive.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.cbr\OpenWithProgids"; ValueType: string; ValueName: "LOVI.cbr"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".cbr"; ValueData: "LOVI.cbr"
Root: HKCU; Subkey: "Software\Classes\.cbr\OpenWithProgids"; ValueType: none; ValueName: "LOVI.archive"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.iso"; ValueType: string; ValueData: "LOVI Архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.iso\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\iso-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.iso\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Архив"
Root: HKCU; Subkey: "Software\Classes\LOVI.iso\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.iso\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Archive.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.iso\OpenWithProgids"; ValueType: string; ValueName: "LOVI.iso"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".iso"; ValueData: "LOVI.iso"
Root: HKCU; Subkey: "Software\Classes\.iso\OpenWithProgids"; ValueType: none; ValueName: "LOVI.archive"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.cab"; ValueType: string; ValueData: "LOVI Архив"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.cab\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\cab-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.cab\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Архив"
Root: HKCU; Subkey: "Software\Classes\LOVI.cab\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.cab\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Archive.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.cab\OpenWithProgids"; ValueType: string; ValueName: "LOVI.cab"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".cab"; ValueData: "LOVI.cab"
Root: HKCU; Subkey: "Software\Classes\.cab\OpenWithProgids"; ValueType: none; ValueName: "LOVI.archive"; Flags: deletevalue
Root: HKCU; Subkey: "Software\Classes\LOVI.torrent"; ValueType: string; ValueData: "LOVI Торрент"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LOVI.torrent\DefaultIcon"; ValueType: string; ValueData: "{app}\icons\torrent-dark.ico,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.torrent\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "LOVI Торрент"
Root: HKCU; Subkey: "Software\Classes\LOVI.torrent\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\LOVI.exe,0"
Root: HKCU; Subkey: "Software\Classes\LOVI.torrent\shell\open\command"; ValueType: string; ValueData: """{app}\LOVI-Torrent.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.torrent\OpenWithProgids"; ValueType: string; ValueName: "LOVI.torrent"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\LOVI\Capabilities\FileAssociations"; ValueType: string; ValueName: ".torrent"; ValueData: "LOVI.torrent"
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

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/f /im LOVI-Update.exe"; Flags: runhidden waituntilterminated; RunOnceId: "rescue"
; то, что работает без окна LOVI (Dock, виджеты), закрываем и возвращаем панель задач
Filename: "{app}\LOVI.exe"; Parameters: "--alone-stop"; Flags: runhidden waituntilterminated; RunOnceId: "alone"
; открытое окно LOVI тоже: иначе часть файлов останется на диске
Filename: "{sys}\taskkill.exe"; Parameters: "/f /im LOVI.exe /im LOVI-Background.exe"; Flags: runhidden waituntilterminated; RunOnceId: "main"

[Run]
; обычная установка: галочка «Запустить»
Filename: "{app}\LOVI.exe"; Description: "{cm:LaunchProgram,LOVI}"; Flags: nowait postinstall skipifsilent
; тихое обновление из самой программы: запускаем снова
Filename: "{app}\LOVI.exe"; Parameters: "{code:RelaunchArgs}"; Flags: nowait; Check: RelaunchWanted

[Code]
#include "half\code.iss"

// автообновление возвращает всё как было: в трей или в фон, без окна
function RelaunchArgs(Param: String): String;
var
  How: String;
begin
  How := Lowercase(ExpandConstant('{param:RELAUNCH|}'));
  if How = 'tray' then
    Result := '--tray'
  else if How = 'light' then
    Result := '--relight'
  else
    Result := '';
end;

function RelaunchWanted: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:NORUN|0}') <> '1');
end;
