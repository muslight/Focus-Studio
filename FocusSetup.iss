#define AppName "Focus Studio"
#define AppVersion "0.13"
[Setup]
AppId=FocusStudio.APOPreview.013
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Focus Studio APO Preview
DefaultGroupName=Focus Studio APO Preview
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
UsePreviousAppDir=no
AppMutex=Local\FocusStudio.APOPreview.013
InfoBeforeFile=CAPTURE-PREVIEW-RU.txt
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=src\Focus.ico
UninstallDisplayIcon={app}\FocusStudio.exe
OutputDir={#OutputDir}
OutputBaseFilename=Focus-Studio-Setup-x64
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
Name: "{userdesktop}\Focus Studio (APO test)"; Filename: "{app}\FocusStudio.exe"; WorkingDir: "{app}"; IconFilename: "{app}\Focus.ico"
Name: "{userprograms}\Focus Studio APO Preview\Focus Studio"; Filename: "{app}\FocusStudio.exe"; WorkingDir: "{app}"
Name: "{userprograms}\Focus Studio APO Preview\{cm:UninstallProgram,Focus Studio}"; Filename: "{uninstallexe}"
[Run]
Filename: "{app}\FocusStudio.exe"; Parameters: "--no-audio"; Description: "{cm:LaunchProgram,Focus Studio}"; Flags: postinstall nowait skipifsilent unchecked
