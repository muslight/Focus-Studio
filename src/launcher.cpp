#define UNICODE
#include <windows.h>
#include <shellapi.h>
#include <string>
#include <vector>
#include <cwchar>

using PythonMain = int (__cdecl *)(int,wchar_t**);

int WINAPI wWinMain(HINSTANCE,HINSTANCE,LPWSTR,int){
    wchar_t file[32768];
    const DWORD n=GetModuleFileNameW(nullptr,file,32768);
    if(!n||n>=32768)return 1;
    std::wstring dir(file,n);
    dir.resize(dir.find_last_of(L"\\/"));
    const std::wstring runtime=dir+L"\\runtime";
    std::vector<std::wstring> args{runtime+L"\\pythonw.exe",L"-B",dir+L"\\studio.pyc"};
    bool selfTest=false;
    int argc=0;
    LPWSTR* argv=CommandLineToArgvW(GetCommandLineW(),&argc);
    for(int i=1;argv&&i<argc;++i){
        if(!wcscmp(argv[i],L"--tray") || !wcscmp(argv[i],L"--no-audio") || !wcscmp(argv[i],L"--simulate-tray")){
            args.emplace_back(argv[i]);
        }else if(!wcscmp(argv[i],L"--self-test")){
            selfTest=true;
            args.emplace_back(argv[i]);
        }
    }
    if(argv)LocalFree(argv);
    if(!SetCurrentDirectoryW(dir.c_str()))return 1;
    std::wstring pythonDll=runtime+L"\\python311.dll";
    HMODULE python=LoadLibraryExW(pythonDll.c_str(),nullptr,LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
    auto mainFn=python?reinterpret_cast<PythonMain>(GetProcAddress(python,"Py_Main")):nullptr;
    if(!mainFn){
        if(!selfTest)MessageBoxW(nullptr,L"Не удалось загрузить встроенный Python. Переустановите Focus Studio.",L"Focus Studio",MB_ICONERROR);
        return 2;
    }
    std::vector<wchar_t*> pyArgv;
    for(auto& arg:args)pyArgv.push_back(arg.data());
    pyArgv.push_back(nullptr);
    // Execute Python in this real FocusStudio.exe process, not in a child pythonw.exe process.
    int result=mainFn(static_cast<int>(args.size()),pyArgv.data());
    // Leave the DLL loaded until process exit, allowing native modules to finish cleanup.
    if(result!=0&&!selfTest)MessageBoxW(nullptr,L"Focus Studio завершилась с ошибкой.",L"Focus Studio",MB_ICONERROR);
    return result;
}