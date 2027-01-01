[Setup]
AppId=muslight.FocusCaptureLab.013
AppName=Focus Capture Lab
AppVersion=0.13
AppPublisher=Focus Studio
DefaultDirName={localappdata}\Programs\Focus Capture Lab
DefaultGroupName=Focus Capture Lab
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=Focus.ico
UninstallDisplayIcon={app}\FocusCaptureLab.exe
OutputDir={#OutputDir}
OutputBaseFilename=Focus-Capture-Lab-0.13-Setup-x64
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
InfoBeforeFile=README.md
[Languages]
Name:"russian"; MessagesFile:"compiler:Languages\Russian.isl"
Name:"english"; MessagesFile:"compiler:Default.isl"
[Files]
Source:"{#StageDir}\*"; DestDir:"{app}"; Flags:ignoreversion recursesubdirs createallsubdirs
[Icons]
Name:"{userdesktop}\Focus Capture Lab"; Filename:"{app}\FocusCaptureLab.exe"; WorkingDir:"{app}"
Name:"{userprograms}\Focus Capture Lab\Focus Capture Lab"; Filename:"{app}\FocusCaptureLab.exe"; WorkingDir:"{app}"
Name:"{userprograms}\Focus Capture Lab\{cm:UninstallProgram,Focus Capture Lab}"; Filename:"{uninstallexe}"
[Run]
Filename:"{app}\FocusCaptureLab.exe"; Description:"{cm:LaunchProgram,Focus Capture Lab}"; Flags:postinstall nowait skipifsilent unchecked