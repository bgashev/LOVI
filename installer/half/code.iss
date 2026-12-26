// Своё окно установщика: half.dll. Обновление из программы (/SILENT) идёт в нём же само, без вопросов.
// Совсем тихая установка (/VERYSILENT: копия, которую запускает окно, и проверка сборки) — мимо него.
function HalfShow(Setup, Version, Dir, Data: String; Need, Test: Integer): Integer;
  external 'HalfShow@files:half.dll stdcall delayload setuponly';
// Именно Post, не Send: окно отвечает раз в кадр, и с ожиданием ответа на каждом файле установка шла в восемь раз дольше
function TellHalf(Wnd: LongWord; Msg, WParam, LParam: LongInt): LongInt;
  external 'PostMessageW@user32.dll stdcall setuponly';

var
  ToldHalf: LongInt;

function InitializeSetup: Boolean;
var
  Dir: String;
  Mode: Integer;
begin
  Result := True;
  if (Pos('/VERYSILENT', Uppercase(GetCmdTail)) > 0) or (ExpandConstant('{param:CLASSIC|0}') = '1') then
    Exit;
  if not RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#emit StringChange(SetupSetting("AppId"), "{{", "{")}_is1', 'InstallLocation', Dir) or (Dir = '') then
    Dir := ExpandConstant('{localappdata}\Programs\LOVI');
  Dir := RemoveBackslashUnlessRoot(Dir);
  Mode := StrToIntDef(ExpandConstant('{param:HALFTEST|0}'), 0);
  if WizardSilent and (Mode = 0) then
    Mode := -1;
  try
    // окно открылось и закрылось: установку уже сделала тихая копия, обычный мастер не нужен
    if HalfShow(ExpandConstant('{srcexe}'), '{#Version}', Dir, ExpandConstant('{userappdata}\LOVI'), {#Need}, Mode) = 0 then
      Result := False;
  except
    Log('half.dll: ' + GetExceptionMessage);
  end;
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
