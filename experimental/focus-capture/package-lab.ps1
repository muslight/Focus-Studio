param(
 [Parameter(Mandatory=$true)][string]$OutputDir,
 [string]$RedistDir="C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Redist\MSVC\14.44.35112\x64\Microsoft.VC143.CRT",
 [string]$ISCC="C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$out=[IO.Path]::GetFullPath($OutputDir)
$stage=Join-Path $root ('payload-'+(Get-Date -Format 'yyyyMMdd-HHmmssfff'))
New-Item -ItemType Directory -Path $stage | Out-Null
foreach($n in 'FocusCapture.dll','TestCapture.exe','FocusCaptureLab.exe','README.md','Focus.ico'){Copy-Item -LiteralPath (Join-Path $root $n) -Destination $stage}
Copy-Item -LiteralPath (Join-Path $root 'licenses') -Destination $stage -Recurse
foreach($n in 'concrt140.dll','msvcp140_1.dll','msvcp140_2.dll','msvcp140_atomic_wait.dll','msvcp140_codecvt_ids.dll','msvcp140.dll','vccorlib140.dll','vcruntime140_1.dll','vcruntime140_threads.dll','vcruntime140.dll'){
 $p=Join-Path $RedistDir $n
 if(Test-Path -LiteralPath $p){Copy-Item -LiteralPath $p -Destination $stage}
}
if(!(Test-Path -LiteralPath (Join-Path $stage 'vcruntime140.dll'))){throw 'Visual C++ x64 redistributable runtime missing'}
$p=Start-Process -FilePath (Join-Path $stage 'FocusCaptureLab.exe') -ArgumentList '--self-test' -WorkingDirectory $stage -WindowStyle Hidden -PassThru -Wait
if($p.ExitCode -ne 0){throw "Staged self-test failed: $($p.ExitCode)"}
New-Item -ItemType Directory -Force -Path $out | Out-Null
& $ISCC /Qp "/DStageDir=$stage" "/DOutputDir=$out" (Join-Path $root 'LabSetup.iss')
if($LASTEXITCODE -ne 0){throw "Installer compile failed: $LASTEXITCODE"}
Write-Output "Verified lab payload: $stage"