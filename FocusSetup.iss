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
OutputBaseFilename=Focus-Studio-0.13-Public-Setup-x64
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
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
Name: "{userstartup}\Focus Studio VAC"; Filename: "{app}\FocusStudio.exe"; Parameters: "--tray"; WorkingDir: "{app}"; Tasks: autostart
[Run]
Filename: "{app}\FocusStudio.exe"; Parameters: "--no-audio"; Description: "{cm:LaunchProgram,Focus Studio}"; Flags: postinstall nowait skipifsilent unchecked