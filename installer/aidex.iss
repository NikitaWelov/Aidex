; Установщик AIDEX (Inno Setup). Версию передаёт сборка: /DAppVersion=x.y.z
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppGuid "{7C1E9A52-3B4D-4E8F-A6C0-91D2F5B8E347}"

[Setup]
AppId={{7C1E9A52-3B4D-4E8F-A6C0-91D2F5B8E347}
AppName=AIDEX
AppVersion={#AppVersion}
AppVerName=AIDEX {#AppVersion}
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\AIDEX
DisableDirPage=auto
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
CloseApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\aidex.ico
SetupIconFile=..\assets\aidex.ico
OutputDir=..\Output
OutputBaseFilename=AIDEX-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "Ярлык на рабочем столе"

[InstallDelete]
; библиотеки прошлой версии удаляются, папка data не трогается
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\AIDEX\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\assets\aidex.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\AIDEX"; Filename: "{app}\AIDEX.exe"; IconFilename: "{app}\aidex.ico"
Name: "{autodesktop}\AIDEX"; Filename: "{app}\AIDEX.exe"; IconFilename: "{app}\aidex.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\AIDEX.exe"; Description: "Запустить AIDEX"; Flags: postinstall nowait skipifsilent

[Code]
const
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#AppGuid}_is1';
  RunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';

procedure StopAidex();
var
  Code: Integer;
begin
  // вместе с дочерним процессом движка моделей
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T /IM AIDEX.exe', '', SW_HIDE,
    ewWaitUntilTerminated, Code);
  Sleep(1000);
end;

function InitializeSetup(): Boolean;
var
  Installed, Uninstaller, Title: String;
  OldVersion, NewVersion: Int64;
  Order, Choice, Code: Integer;
begin
  Result := True;
  if WizardSilent() then
    exit;
  if not RegQueryStringValue(HKCU, UninstallKey, 'DisplayVersion', Installed) then
    exit;
  if not StrToVersion(Installed, OldVersion) or not StrToVersion('{#AppVersion}', NewVersion) then
    exit;
  Order := ComparePackedVersion(OldVersion, NewVersion);
  if Order < 0 then
  begin
    MsgBox('Найден AIDEX ' + Installed + '. Он будет обновлён до {#AppVersion}.' + #13#10 +
      'Скачанные модели и настройки сохранятся.', mbInformation, MB_OK);
    exit;
  end;
  if Order = 0 then
    Title := 'AIDEX ' + Installed + ' уже установлен'
  else
    Title := 'Установлена более новая версия: ' + Installed;
  Choice := TaskDialogMsgBox(Title,
    'Что сделать? Версия этого установщика: {#AppVersion}.', mbConfirmation,
    MB_YESNOCANCEL, ['Переустановить', 'Удалить AIDEX'], 0);
  if Choice = IDYES then
    exit;
  Result := False;
  if (Choice = IDNO) and RegQueryStringValue(HKCU, UninstallKey, 'UninstallString', Uninstaller) then
    Exec(RemoveQuotes(Uninstaller), '', '', SW_SHOW, ewNoWait, Code);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopAidex();
  Result := '';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  // автозапуск, включённый старой версией, переводим на установленную
  if (CurStep = ssPostInstall) and RegValueExists(HKCU, RunKey, 'AIDEX') then
    RegWriteStringValue(HKCU, RunKey, 'AIDEX', '"' + ExpandConstant('{app}\AIDEX.exe') + '"');
end;

function InitializeUninstall(): Boolean;
begin
  StopAidex();
  Result := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep <> usPostUninstall then
    exit;
  RegDeleteValue(HKCU, RunKey, 'AIDEX');
  if SuppressibleMsgBox('Удалить также скачанные модели и настройки?' + #13#10 +
    'Если оставить их, при новой установке ничего не придётся качать заново.',
    mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
  begin
    DelTree(ExpandConstant('{app}\data'), True, True, True);
    DelTree(ExpandConstant('{localappdata}\AIDEX'), True, True, True);
    RemoveDir(ExpandConstant('{app}'));
  end;
end;
