// Своё окно установщика: half.dll. Обновление из программы (/SILENT) идёт в нём же само, без вопросов.
// Совсем тихая установка (/VERYSILENT: копия, которую запускает окно, и проверка сборки) — мимо него.
function HalfShow(Setup, Version, Dir, Data: String; Need, Test: Integer; Have, Remover: String): Integer;
  external 'HalfShow@files:half.dll stdcall delayload setuponly';
// Именно Post, не Send: окно отвечает раз в кадр, и с ожиданием ответа на каждом файле установка шла в восемь раз дольше
function TellHalf(Wnd: LongWord; Msg, WParam, LParam: LongInt): LongInt;
  external 'PostMessageW@user32.dll stdcall setuponly';

var
  ToldHalf: LongInt;

// старый обычный мастер (своё окно не открылось): перед понижением версии переспросить
function OlderAllowed(Have: String): Boolean;
var
  Mine, Theirs: Int64;
begin
  Result := True;
  if (Have <> '') and StrToVersion('{#Version}', Mine) and StrToVersion(Have, Theirs) and (ComparePackedVersion(Mine, Theirs) < 0) then
    Result := SuppressibleMsgBox('Стоит LOVI ' + Have + ', а это файл старой версии {#Version}.' + #13#10 +
      'Всё равно поставить старую?', mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDYES) = IDYES;
end;

function InitializeSetup: Boolean;
var
  Dir, Key, Have, Remover: String;
  Mode: Integer;
begin
  Result := True;
  if (Pos('/VERYSILENT', Uppercase(GetCmdTail)) > 0) or (ExpandConstant('{param:CLASSIC|0}') = '1') then
    Exit;
  Key := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#emit StringChange(SetupSetting("AppId"), "{{", "{")}_is1';
  if not RegQueryStringValue(HKCU, Key, 'InstallLocation', Dir) or (Dir = '') then
    Dir := ExpandConstant('{localappdata}\Programs\LOVI');
  Dir := RemoveBackslashUnlessRoot(Dir);
  // уже стоит? тогда окно спросит: обновить, починить, переустановить или удалить
  if not RegQueryStringValue(HKCU, Key, 'DisplayVersion', Have) then
    Have := '';
  if not RegQueryStringValue(HKCU, Key, 'UninstallString', Remover) then
    Remover := '';
  Remover := RemoveQuotes(Remover);
  if (Remover <> '') and not FileExists(Remover) then
    Remover := '';
  if (Remover = '') and not FileExists(Dir + '\LOVI.exe') then
    Have := '';
  Mode := StrToIntDef(ExpandConstant('{param:HALFTEST|0}'), 0);
  if WizardSilent and (Mode = 0) then
    Mode := -1;
  try
    // окно открылось и закрылось: установку уже сделала тихая копия, обычный мастер не нужен
    if HalfShow(ExpandConstant('{srcexe}'), '{#Version}', Dir, ExpandConstant('{userappdata}\LOVI'), {#Need}, Mode, Have, Remover) = 0 then
      Result := False;
  except
    Log('half.dll: ' + GetExceptionMessage);
  end;
  if Result and not WizardSilent then
    Result := OlderAllowed(Have);
end;

procedure CurInstallProgressChanged(CurProgress, MaxProgress: Integer);
var
  Wnd: Integer;
begin
  if (MaxProgress <= 0) or ((CurProgress < MaxProgress) and (CurProgress - ToldHalf < MaxProgress div 400)) then
    Exit;
  ToldHalf := CurProgress;
  Wnd := StrToIntDef(ExpandConstant('{param:LOVIWND|0}'), 0);
  if Wnd <> 0 then
    TellHalf(Wnd, $8001, CurProgress, MaxProgress);
end;
