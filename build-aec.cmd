@echo off
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
cd /d "%~dp0src"
cl /nologo /std:c++17 /EHsc /O2 /MT /utf-8 /LD aec_reference.cpp ole32.lib mmdevapi.lib /link /out:FocusAEC.dll
exit /b %errorlevel%
