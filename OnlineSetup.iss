#define AppName "Focus Studio"
#define AppVersion "0.13"
[Setup]
AppId=FocusStudio.VAC.LocalVoice
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Focus Studio
DefaultGroupName=Focus Studio
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=src\Focus.ico
UninstallDisplayIcon={app}\FocusStudio.exe
OutputDir={#OutputDir}
OutputBaseFilename=Focus-Studio-0.13-RNNoise-Manual-Online-x64
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
InfoBeforeFile=ONLINE-INSTALL-RU.txt
CloseApplications=yes
RestartApplications=no
[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"
[Tasks]
Name: "autostart"; Description: "{cm:AutoStart}"; Flags: unchecked
[CustomMessages]
russian.AutoStart=Запускать Focus Studio при входе в Windows (свёрнутым в трей)
english.AutoStart=Start Focus Studio when signing in to Windows (in notification area)
[Files]
Source: "licenses\RNNoise.txt"; DestDir: "{app}\licenses"; Flags: ignoreversion
Source: "licenses\GPL-2.0.txt"; DestDir: "{app}\licenses"; Flags: ignoreversion
Source: "{#StageDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[InstallDelete]
Type: files; Name: "{userstartup}\Focus Studio VAC.lnk"
[Icons]
Name: "{userdesktop}\Focus Studio"; Filename: "{app}\FocusStudio.exe"; WorkingDir: "{app}"; IconFilename: "{app}\Focus.ico"
Name: "{userprograms}\Focus Studio\Focus Studio"; Filename: "{app}\FocusStudio.exe"; WorkingDir: "{app}"
Name: "{userprograms}\Focus Studio\{cm:UninstallProgram,Focus Studio}"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\FocusStudio.exe"; Parameters: "--no-audio"; Description: "{cm:LaunchProgram,Focus Studio}"; Flags: postinstall nowait skipifsilent unchecked; Check: DependenciesReady
[CustomMessages]
russian.InstallDeps=Загрузка зависимостей Focus Studio с PyPI. Требуется подключение к интернету.
english.InstallDeps=Downloading Focus Studio dependencies from PyPI. Internet connection required.
russian.DependencyFailed=Зависимости не установлены. Проверьте подключение к интернету и запустите Install-Dependencies.cmd в папке Focus Studio. Журнал: install-dependencies.log.
english.DependencyFailed=Dependencies failed to install. Check your internet connection and run Install-Dependencies.cmd in the Focus Studio folder. Log: install-dependencies.log.

[UninstallDelete]
Type: files; Name: "{userstartup}\Focus Studio VAC.lnk"

[Code]
var
  Ready: Boolean;

function DependenciesReady: Boolean;
begin
  Result := Ready;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
begin
  if CurStep = ssPostInstall then begin
    WizardForm.StatusLabel.Caption := ExpandConstant('{cm:InstallDeps}');
    Ready := Exec(ExpandConstant('{app}\runtime\python.exe'),
      '-B "' + ExpandConstant('{app}\install-dependencies.py') + '"',
      ExpandConstant('{app}'), SW_SHOW, ewWaitUntilTerminated, Code);
    Ready := Ready and (Code = 0);
    if not Ready then begin
      SuppressibleMsgBox(ExpandConstant('{cm:DependencyFailed}'), mbError, MB_OK, IDOK);
      Log('Focus dependency bootstrap failed.');
    end else if WizardIsTaskSelected('autostart') then begin
      CreateShellLink(ExpandConstant('{userstartup}\Focus Studio VAC.lnk'),
        'Focus Studio', ExpandConstant('{app}\FocusStudio.exe'), '--tray',
        ExpandConstant('{app}'), ExpandConstant('{app}\Focus.ico'), 0, SW_SHOWNORMAL);
    end;
  end;
end;