param(
 [Parameter(Mandatory=$true)][string]$Stage,
 [Parameter(Mandatory=$true)][string]$OutputDir,
 [string]$ISCC="C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$stage=(Resolve-Path -LiteralPath $Stage).Path
$out=[IO.Path]::GetFullPath($OutputDir)
$sourceRuntime=Join-Path $stage 'runtime'
$payload=Join-Path $root ('online-payload-'+(Get-Date -Format 'yyyyMMdd-HHmmssfff'))
$runtime=Join-Path $payload 'runtime'
New-Item -ItemType Directory -Path $payload,$runtime,(Join-Path $runtime 'Lib'),(Join-Path $runtime 'Lib\site-packages') | Out-Null
foreach($file in 'FocusStudio.exe','FocusTray.dll','FocusVoiceFX.dll','Focus.ico','studio.pyc','localvoice.pyc','loud_editor.pyc','mixer.pyc','studio_fx.pyc','fx_presets.pyc'){
 Copy-Item -LiteralPath (Join-Path $stage $file) -Destination $payload
}
foreach($doc in 'Focus-0.13-RU.txt','Focus-0.13-FX-RU.txt'){Copy-Item -LiteralPath (Join-Path $root ('src\'+$doc)) -Destination $payload}
foreach($file in 'install-dependencies.py','Install-Dependencies.cmd','ONLINE-INSTALL-RU.txt'){
 Copy-Item -LiteralPath (Join-Path $root $file) -Destination $payload
}
Copy-Item -LiteralPath (Join-Path $root 'src\requirements.txt') -Destination $payload
foreach($file in 'python.exe','pythonw.exe','python311.dll','python3.dll','python311._pth','LICENSE.txt'){
 Copy-Item -LiteralPath (Join-Path $sourceRuntime $file) -Destination $runtime
}
# Application-local redistributable binaries from the Visual Studio VC143 CRT redistributable list.
foreach($file in 'concrt140.dll','msvcp140_1.dll','msvcp140_2.dll','msvcp140_atomic_wait.dll','msvcp140_codecvt_ids.dll','msvcp140.dll','vccorlib140.dll','vcruntime140_1.dll','vcruntime140_threads.dll','vcruntime140.dll'){
 $p=Join-Path $sourceRuntime $file
 if(Test-Path -LiteralPath $p){Copy-Item -LiteralPath $p -Destination $runtime}
}
foreach($dir in 'DLLs','tcl'){Copy-Item -LiteralPath (Join-Path $sourceRuntime $dir) -Destination $runtime -Recurse}
Get-ChildItem -LiteralPath (Join-Path $sourceRuntime 'Lib') -Force | Where-Object Name -notin 'site-packages','__pycache__' | Copy-Item -Destination (Join-Path $runtime 'Lib') -Recurse
if((Get-ChildItem -LiteralPath (Join-Path $runtime 'Lib\site-packages') -Force) -or (Test-Path -LiteralPath (Join-Path $payload 'private'))){throw 'Private or external package contents found in payload'}
& (Join-Path $runtime 'python.exe') -B -c "import tkinter,ssl,ensurepip; print('Clean Python bootstrap OK')"
if($LASTEXITCODE -ne 0){throw 'Clean runtime validation failed'}
New-Item -ItemType Directory -Force -Path $out | Out-Null
& $ISCC /Qp "/DStageDir=$payload" "/DOutputDir=$out" (Join-Path $root 'OnlineSetup.iss')
if($LASTEXITCODE -ne 0){throw "Installer compiler failed: $LASTEXITCODE"}
Write-Output "Online payload: $payload"