#define AppName "Focus Studio Capture Preview"
#define AppVersion "0.13"
[Setup]
AppId=FocusStudio.CapturePreview.013
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Focus Studio Capture Preview
DefaultGroupName=Focus Studio Capture Preview
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
UsePreviousAppDir=no
AppMutex=Local\FocusStudio.CapturePreview.013
InfoBeforeFile=CAPTURE-PREVIEW-RU.txt
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=src\Focus.ico
UninstallDisplayIcon={app}\FocusStudio.exe
OutputDir={#OutputDir}
OutputBaseFilename=Focus-Studio-0.13-Capture-Preview-Setup-x64
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
RestartApplications=no
[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"
[Files]
Source: "CAPTURE-PREVIEW-RU.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "licenses\RNNoise.txt"; DestDir: "{app}\licenses"; Flags: ignoreversion
Source: "licenses\GPL-2.0.txt"; DestDir: "{app}\licenses"; Flags: ignoreversion
Source: "{#StageDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{userdesktop}\Focus Studio Capture Preview"; Filename: "{app}\FocusStudio.exe"; WorkingDir: "{app}"; IconFilename: "{app}\Focus.ico"
Name: "{userprograms}\Focus Studio Capture Preview\Focus Studio Capture Preview"; Filename: "{app}\FocusStudio.exe"; WorkingDir: "{app}"
Name: "{userprograms}\Focus Studio Capture Preview\{cm:UninstallProgram,Focus Studio Capture Preview}"; Filename: "{uninstallexe}"
[Run]
Filename: "{app}\FocusStudio.exe"; Parameters: "--no-audio"; Description: "{cm:LaunchProgram,Focus Studio Capture Preview}"; Flags: postinstall nowait skipifsilent unchecked
