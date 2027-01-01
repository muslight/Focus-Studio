param(
 [Parameter(Mandatory=$true)][string]$Runtime,
 [Parameter(Mandatory=$true)][string]$OutputDir,
 [string]$ISCC="C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
 [switch]$SkipInstaller
)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$src=Join-Path $root 'src'
$runtimePath=(Resolve-Path -LiteralPath $Runtime).Path
$out=[IO.Path]::GetFullPath($OutputDir)
if(!(Test-Path -LiteralPath (Join-Path $runtimePath 'python.exe'))){throw "Missing Python runtime: $runtimePath"}
$stage=Join-Path $root ('stage-'+(Get-Date -Format 'yyyyMMdd-HHmmssfff'))
New-Item -ItemType Directory -Path $stage | Out-Null
& (Join-Path $root 'build-aec.cmd')
if($LASTEXITCODE -ne 0){throw 'AEC compiler failed'}
& (Join-Path $root 'build-devices.cmd') | Out-Null
if($LASTEXITCODE -ne 0){throw 'Device selector compiler failed'}
& (Join-Path $root 'experimental\focus-capture\build.cmd')
if($LASTEXITCODE -ne 0){throw 'APO compiler or tests failed'}
& (Join-Path $root 'build-native.cmd')
if($LASTEXITCODE -ne 0){throw "Native compiler failed: $LASTEXITCODE"}
Copy-Item -LiteralPath $runtimePath -Destination (Join-Path $stage 'runtime') -Recurse

foreach($file in 'FocusStudio.exe','FocusDevices.exe','FocusAEC.dll','FocusTray.dll','FocusVoiceFX.dll','Focus.ico','Focus-0.13-RU.txt','Focus-0.13-FX-RU.txt'){
 Copy-Item -LiteralPath (Join-Path $src $file) -Destination $stage
}
$python=Join-Path $stage 'runtime\python.exe'
foreach($module in 'studio','localvoice','loud_editor','mixer','studio_fx','fx_presets','capture_monitor','device_selector','aec'){
 & $python -B -c "import py_compile,sys; py_compile.compile(sys.argv[1],cfile=sys.argv[2],dfile=sys.argv[3],doraise=True)" (Join-Path $src "$module.py") (Join-Path $stage "$module.pyc") "$module.py"
 if($LASTEXITCODE -ne 0){throw "Python compilation failed: $module"}
}
$process=Start-Process -FilePath (Join-Path $stage 'FocusStudio.exe') -ArgumentList '--self-test' -WorkingDirectory $stage -WindowStyle Hidden -PassThru -Wait
if($process.ExitCode -ne 0){throw "Launcher smoke test failed: $($process.ExitCode)"}
$apo=Join-Path $stage 'apo-package'
New-Item -ItemType Directory -Force -Path $apo | Out-Null
Copy-Item -LiteralPath (Join-Path $root 'experimental\focus-capture\FocusCapture.dll'),(Join-Path $root 'experimental\focus-capture\FocusCapture.inf') -Destination $apo
$infverif='C:\Program Files (x86)\Windows Kits\10\Tools\10.0.26100.0\x64\infverif.exe'
$inf2cat='C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x86\Inf2Cat.exe'
& $infverif /w (Join-Path $apo 'FocusCapture.inf')
if($LASTEXITCODE -ne 0){throw 'APO INF validation failed'}
& $inf2cat "/driver:$apo" /os:10_NI_X64,10_GE_X64
if($LASTEXITCODE -ne 0){throw 'APO catalog generation failed'}

Write-Output "Native process identity, Tk, simulated tray and synthetic audio smoke test passed."
New-Item -ItemType Directory -Force -Path $out | Out-Null
if(!$SkipInstaller){
 if(!(Test-Path -LiteralPath $ISCC)){throw "Inno Setup compiler not found: $ISCC"}
 & $ISCC "/DStageDir=$stage" "/DOutputDir=$out" (Join-Path $root 'FocusSetup.iss')
 if($LASTEXITCODE -ne 0){throw "Installer compiler failed: $LASTEXITCODE"}
 $exe=Join-Path $out 'Focus-Studio-Setup-x64.exe'
 Get-FileHash -LiteralPath $exe -Algorithm SHA256 | Format-List
}
Write-Output "Staged application: $stage"
