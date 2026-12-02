#ifndef AppVersion
  #error Set AppVersion using build-replay-house.ps1
#endif
#ifndef UpstreamSetup
  #error Set UpstreamSetup using build-replay-house.ps1
#endif

[Setup]
AppId=ReplayHouse.ReplayWatcher
AppName=Replay House
AppVersion={#AppVersion}
AppPublisher=Replay House
DefaultDirName={code:HearthstoneDir}
AppendDefaultDirName=no
UsePreviousAppDir=no
DirExistsWarning=no
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=no
Uninstallable=no
CreateUninstallRegKey=no
OutputDir=out
OutputBaseFilename=ReplayHouse-Setup-{#AppVersion}
Compression=lzma2
WizardStyle=modern

[Messages]
SelectDirLabel3=Choose the Hearthstone folder containing Hearthstone.exe.
ReadyLabel1=Replay House publishes completed Battlegrounds board timelines automatically. Visitors can view and share these timelines. To turn uploads off, set [Cloud] Enabled = false in the Replay Watcher configuration.
FinishedLabel=Replay House is installed. Start Hearthstone through Battle.net. Completed Battlegrounds games will sync automatically when the service is reachable.

[Tasks]
Name: "training"; Description: "Upload complete replay data (verified decisions from existing and future local recordings) to Replay House for training"

[Files]
Source: "{#UpstreamSetup}"; DestName: "UpstreamReplayWatcher.exe"; Flags: dontcopy nocompression
Source: "..\plugin\bin\Release\com.testhsserver.puzzlebridge.dll"; DestDir: "{app}\BepInEx\plugins"; Flags: ignoreversion
Source: "..\hsserver\cloud_sync.py"; DestDir: "{app}\BepInEx\HSReplayWatcher\server\hsserver"; Flags: ignoreversion
Source: "..\hsserver\training.py"; DestDir: "{app}\BepInEx\HSReplayWatcher\server\hsserver"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}\BepInEx\HSReplayWatcher\licenses"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "..\NOTICE"; DestDir: "{app}\BepInEx\HSReplayWatcher\licenses"; DestName: "NOTICE.txt"; Flags: ignoreversion

[Code]
function HearthstoneDir(Param: string): string;
begin
  if not RegQueryStringValue(HKLM32, 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Hearthstone',
    'InstallLocation', Result) or (Result = '') then
    Result := ExpandConstant('{commonpf32}\Hearthstone');
end;

function TargetRunning(const GameExe: string): Boolean;
var
  Locator, Wmi, Processes, Entry: Variant;
  RunningPath: string;
  I: Integer;
begin
  Result := False;
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Wmi := Locator.ConnectServer('.', 'root\CIMV2');
    Processes := Wmi.ExecQuery('SELECT ExecutablePath FROM Win32_Process WHERE Name = ''Hearthstone.exe''');
    for I := 0 to Processes.Count - 1 do
    begin
      Entry := Processes.ItemIndex(I);
      RunningPath := '';
      if not VarIsNull(Entry.ExecutablePath) then RunningPath := Entry.ExecutablePath;
      if (RunningPath = '') or (CompareText(RunningPath, GameExe) = 0) then
      begin
        Result := True;
        Exit;
      end;
    end;
  except
    Result := True;
  end;
end;

function RuntimePresent(const GameDir: string): Boolean;
begin
  Result := FileExists(GameDir + 'BepInEx\HSReplayWatcher\python\python.exe') and
    FileExists(GameDir + 'BepInEx\HSReplayWatcher\server\hsserver\catalog.py') and
    FileExists(GameDir + 'BepInEx\plugins\com.testhsserver.puzzlebridge.dll');
end;

function PrepareToInstall(var NeedsRestart: Boolean): string;
var
  GameDir, Upstream: string;
  ExitCode: Integer;
begin
  Result := '';
  GameDir := AddBackslash(WizardDirValue);
  if not FileExists(GameDir + 'Hearthstone.exe') then
  begin
    Result := 'Select the directory that contains Hearthstone.exe.';
    Exit;
  end;
  if TargetRunning(GameDir + 'Hearthstone.exe') then
  begin
    Result := 'Close Hearthstone before installing Replay House.';
    Exit;
  end;
  if RuntimePresent(GameDir) then Exit;

  ExtractTemporaryFile('UpstreamReplayWatcher.exe');
  Upstream := ExpandConstant('{tmp}\UpstreamReplayWatcher.exe');
  ExitCode := -1;
  if not Exec(Upstream, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="' + WizardDirValue + '"',
    '', SW_HIDE, ewWaitUntilTerminated, ExitCode) or (ExitCode <> 0) or not RuntimePresent(GameDir) then
    Result := 'Replay Watcher could not be installed (exit code ' + IntToStr(ExitCode) + ').';
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Selection: string;
begin
  if CurStep <> ssPostInstall then Exit;
  if WizardIsTaskSelected('training') then
    Selection := 'true'
  else
    Selection := 'false';
  if not SaveStringToFile(ExpandConstant('{app}\BepInEx\HSReplayWatcher\training-selection'), Selection, False) then
    Log('Could not save the training upload selection. Check TrainingEnabled in the plugin configuration.');
end;
