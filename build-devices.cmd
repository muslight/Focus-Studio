@echo off
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
cd /d "%~dp0src"
cl /nologo /std:c++17 /EHsc /O2 /MT /utf-8 FocusDevices.cpp ole32.lib propsys.lib uuid.lib /FeFocusDevices.exe
if errorlevel 1 exit /b 1
FocusDevices.exe --list
exit /b %errorlevel%
