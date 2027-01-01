[Setup]
AppId=FocusStudio.LocalVoice.VAC.013.RNNoisePatch
AppName=Focus Studio • RNNoise
AppVersion=0.13
AppVerName=Focus Studio 0.13 • Встроенный RNNoise
DefaultDirName={localappdata}\Programs\Focus Studio
DisableDirPage=no
UsePreviousAppDir=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=Focus-Studio-0.13-RNNoise-Manual-Update-x64
SetupIconFile=src\Focus.ico
Compression=lzma2/fast
SolidCompression=yes
Uninstallable=no
CreateAppDir=no
AppMutex=Local\FocusStudio.VAC.013
CloseApplications=no
RestartApplications=no
WizardStyle=modern
InfoBeforeFile=RNNoise-RU.txt
[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"
[Files]
Source: "{#StageDir}\FocusVoiceFX.dll"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#StageDir}\localvoice.pyc"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#StageDir}\mixer.pyc"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#StageDir}\studio.pyc"; DestDir: "{app}"; Flags: ignoreversion
Source: "licenses\RNNoise.txt"; DestDir: "{app}\licenses"; Flags: ignoreversion
Source: "RNNoise-RU.txt"; DestDir: "{app}"; Flags: ignoreversion
[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var D,V: String;
begin
 D := AddBackslash(ExpandConstant('{app}'));
 Result := 'Выберите папку установленной Focus Studio 0.13 x64. Для чистой установки нужен полный установщик.';
 if not GetVersionNumbersString(D+'FocusStudio.exe', V) then exit;
 if Pos('0.13.',V) <> 1 then exit;
 if FileExists(D+'runtime\python311.dll') and FileExists(D+'studio.pyc') and
  FileExists(D+'FocusVoiceFX.dll') and FileExists(D+'fx_presets.pyc') and
  FileExists(D+'FocusTray.dll') and FileExists(D+'localvoice.pyc') and
  FileExists(D+'mixer.pyc') then Result := '';
end;
