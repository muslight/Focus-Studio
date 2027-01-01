@echo off
cd /d "%~dp0"
if not defined VSCMD_VER call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
cl /nologo /c /O2 /MD /D_USE_MATH_DEFINES /D_CRT_SECURE_NO_WARNINGS /I rnnoise\include /I rnnoise\src rnnoise\src\denoise.c rnnoise\src\rnn.c rnnoise\src\rnn_data.c rnnoise\src\rnn_reader.c rnnoise\src\pitch.c rnnoise\src\kiss_fft.c rnnoise\src\celt_lpc.c || exit /b 1
cl /nologo /std:c++17 /utf-8 /EHsc /O2 /MD /LD capture.cpp denoise.obj rnn.obj rnn_data.obj rnn_reader.obj pitch.obj kiss_fft.obj celt_lpc.obj AudioBaseProcessingObjectV140.lib audiomediatypecrt.lib propsys.lib ole32.lib uuid.lib ksuser.lib /link /out:FocusCapture.dll /def:capture.def || exit /b 1


cl /nologo /std:c++17 /utf-8 /EHsc /O2 /MD test.cpp propsys.lib audiomediatypecrt.lib ole32.lib uuid.lib ksuser.lib /link /out:TestCapture.exe || exit /b 1
TestCapture.exe
