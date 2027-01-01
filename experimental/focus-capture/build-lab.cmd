@echo off
setlocal
cd /d "%~dp0"
if not defined VSCMD_VER call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
call build.cmd
if errorlevel 1 exit /b 1
rc /nologo /fo CaptureLab.res CaptureLab.rc || exit /b 1
cl /nologo /std:c++17 /utf-8 /EHsc /O2 /MD CaptureLab.cpp CaptureLab.res propsys.lib audiomediatypecrt.lib ole32.lib uuid.lib ksuser.lib winmm.lib user32.lib gdi32.lib shell32.lib /link /subsystem:windows /out:FocusCaptureLab.exe || exit /b 1
exit /b 0