param([string]$PythonExe="", [string]$Runtime=(Join-Path $PSScriptRoot "runtime"))
$ErrorActionPreference='Stop'
if(!$PythonExe){
 $PythonExe=(& py -3.11 -c "import sys;print(sys.executable)").Trim()
 if($LASTEXITCODE -ne 0){throw 'Install official CPython 3.11 x64 including pip and Tcl/Tk.'}
}
$base=(& $PythonExe -c "import sys,struct;assert sys.version_info[:2]==(3,11) and struct.calcsize('P')==8;print(sys.base_prefix)").Trim()
if($LASTEXITCODE -ne 0){throw 'Python 3.11 x64 is required.'}
$Runtime=[IO.Path]::GetFullPath($Runtime)
if(Test-Path -LiteralPath $Runtime){throw "Refusing to overwrite an existing runtime: $Runtime"}
New-Item -ItemType Directory -Path $Runtime,(Join-Path $Runtime 'Lib'),(Join-Path $Runtime 'Lib\site-packages') | Out-Null
foreach($name in 'python.exe','pythonw.exe','python311.dll','python3.dll','LICENSE.txt'){
 $p=Join-Path $base $name
 if(!(Test-Path -LiteralPath $p)){throw "Missing $p"}
 Copy-Item -LiteralPath $p -Destination $Runtime
}
Get-ChildItem -LiteralPath $base -File | Where-Object Name -like 'vcruntime*.dll' | Copy-Item -Destination $Runtime
foreach($dir in 'DLLs','tcl'){Copy-Item -LiteralPath (Join-Path $base $dir) -Destination $Runtime -Recurse}
Get-ChildItem -LiteralPath (Join-Path $base 'Lib') -Force | Where-Object Name -notin 'site-packages','__pycache__' | Copy-Item -Destination (Join-Path $Runtime 'Lib') -Recurse
@('..','DLLs','Lib','Lib\site-packages','import site') | Set-Content -LiteralPath (Join-Path $Runtime 'python311._pth') -Encoding ascii
& $PythonExe -m pip install --target (Join-Path $Runtime 'Lib\site-packages') -r (Join-Path $PSScriptRoot 'src\requirements.txt')
if($LASTEXITCODE -ne 0){throw 'Dependency installation failed'}
& (Join-Path $Runtime 'python.exe') -c "import tkinter,numpy,scipy,sounddevice,cv2,mediapipe,pyvirtualcam,pedalboard; print('Runtime imports OK')"
if($LASTEXITCODE -ne 0){throw 'Runtime validation failed'}
Write-Output "Runtime ready: $Runtime"