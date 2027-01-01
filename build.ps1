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
& (Join-Path $root 'build-native.cmd')
if($LASTEXITCODE -ne 0){throw "Native compiler failed: $LASTEXITCODE"}
Copy-Item -LiteralPath $runtimePath -Destination (Join-Path $stage 'runtime') -Recurse
if(Test-Path -LiteralPath (Join-Path $root 'private')){Copy-Item -LiteralPath (Join-Path $root 'private') -Destination (Join-Path $stage 'private') -Recurse}
foreach($file in 'FocusStudio.exe','FocusTray.dll','FocusVoiceFX.dll','Focus.ico','Focus-0.13-RU.txt','Focus-0.13-FX-RU.txt'){
 Copy-Item -LiteralPath (Join-Path $src $file) -Destination $stage
}
$python=Join-Path $stage 'runtime\python.exe'
foreach($module in 'studio','localvoice','loud_editor','mixer','studio_fx','fx_presets'){
 & $python -B -c "import py_compile,sys; py_compile.compile(sys.argv[1],cfile=sys.argv[2],dfile=sys.argv[3],doraise=True)" (Join-Path $src "$module.py") (Join-Path $stage "$module.pyc") "$module.py"
 if($LASTEXITCODE -ne 0){throw "Python compilation failed: $module"}
}
$process=Start-Process -FilePath (Join-Path $stage 'FocusStudio.exe') -ArgumentList '--self-test' -WorkingDirectory $stage -WindowStyle Hidden -PassThru -Wait
if($process.ExitCode -ne 0){throw "Launcher smoke test failed: $($process.ExitCode)"}
Write-Output "Native process identity, Tk, simulated tray and synthetic audio smoke test passed."
New-Item -ItemType Directory -Force -Path $out | Out-Null
if(!$SkipInstaller){
 if(!(Test-Path -LiteralPath $ISCC)){throw "Inno Setup compiler not found: $ISCC"}
 & $ISCC "/DStageDir=$stage" "/DOutputDir=$out" (Join-Path $root 'FocusSetup.iss')
 if($LASTEXITCODE -ne 0){throw "Installer compiler failed: $LASTEXITCODE"}
 $exe=Join-Path $out 'Focus-Studio-0.13-Public-Setup-x64.exe'
 Get-FileHash -LiteralPath $exe -Algorithm SHA256 | Format-List
}
Write-Output "Staged application: $stage"