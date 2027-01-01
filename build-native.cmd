@echo off
setlocal
cd /d "%~dp0src"
if not defined VSCMD_VER (
  call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
  if errorlevel 1 exit /b 1
)
cl /nologo /std:c++17 /EHsc /utf-8 /O2 /MT /LD voice.cpp user32.lib /link /out:FocusVoiceFX.dll || exit /b 1
cl /nologo /std:c++17 /EHsc /utf-8 /O2 /MT /LD tray.cpp user32.lib shell32.lib /link /out:FocusTray.dll || exit /b 1
rc /nologo /fo Focus.res Focus.rc || exit /b 1
cl /nologo /std:c++17 /EHsc /utf-8 /O2 /MT launcher.cpp Focus.res user32.lib shell32.lib /link /subsystem:windows /out:FocusStudio.exe || exit /b 1
exit /b 0