#define UNICODE
#define NOMINMAX
#include <windows.h>
#include <mmsystem.h>
#include <mmreg.h>
#include <ks.h>
#include <ksmedia.h>
#include <audioenginebaseapo.h>
#include <propsys.h>
#include <shellapi.h>
#include <wrl/client.h>
#include <array>
#include <vector>
#include <string>
#include <filesystem>
#include <fstream>
#include <algorithm>
#include <cmath>
#include <atomic>
#include <thread>
#include <memory>
#include <stdexcept>
using Microsoft::WRL::ComPtr;
namespace fs=std::filesystem;
static const CLSID id={0x7d80b236,0x535f,0x468f,{0xa5,0xfb,0xa9,0xc0,0x77,0x03,0x86,0xe9}};
static const std::array<double,35> defaults={1301,1,1,75,35,0,50,20,0,1,0,0,100,1,1,1,0,0,0,0,0,0,-14,3,6,122,-1,-65,0,0,0,-19,0,-100,0};
static fs::path appDir;
static HWND window,deviceBox,profileBox,recordBtn,syntheticBtn,dryBtn,fastBtn,fullBtn,stopBtn,folderBtn,statusBox;
static std::vector<UINT> devices;
static std::thread worker;
static std::atomic<bool> cancel{false};
static bool busy=false,closing=false;
static fs::path recordings;
static constexpr UINT WorkDone=WM_APP+10;
enum {Device=101,Profile,Record,Synthetic,Dry,Fast,Full,StopPlay,Folder};
struct Result{std::wstring message;fs::path folder;};
static void check(HRESULT h){if(FAILED(h))throw std::runtime_error("APO operation failed");}
static fs::path userDir(){
    wchar_t p[32768];DWORD n=GetEnvironmentVariableW(L"LOCALAPPDATA",p,32768);
    if(!n||n>=32768)throw std::runtime_error("LOCALAPPDATA unavailable");
    return fs::path(p);
}
static bool validProfile(const std::array<double,35>& a){
    if(a[0]!=1301)return false;
    const int limits[]={3,1,100,100,1,100,100,50};
    const double lo[]={0,0,0,0,0,0,0,0,0,0,-9,-9,-9,-40,1,1,30,-12,-90,-18,-10,-10,-75,0,-100,0};
    const double hi[]={1,1,0,100,1,1,1,1,1,1,9,9,9,0,10,100,800,0,-20,18,10,10,0,130,30,1};
    for(int i=1;i<=8;i++)if(!std::isfinite(a[i])||a[i]<0||a[i]>limits[i-1]||floor(a[i])!=a[i])return false;
    for(int i=0;i<26;i++)if(!std::isfinite(a[9+i])||a[9+i]<lo[i]||a[9+i]>hi[i])return false;
    return true;
}
static std::array<double,35> profile(bool local){
    if(!local)return defaults;
    auto p=userDir()/L"Focus Studio"/L"Direct-v1.bin";
    std::array<double,35> a{};
    std::ifstream in(p,std::ios::binary);
    if(!in.read(reinterpret_cast<char*>(a.data()),sizeof(a))||in.peek()!=EOF||!validProfile(a))
        throw std::runtime_error("No valid exported Focus Direct profile");
    return a;
}
struct ComScope{ComScope(){check(CoInitializeEx(nullptr,COINIT_MULTITHREADED));}~ComScope(){CoUninitialize();}};
struct Module {
    HMODULE h=nullptr;
    Module(){h=LoadLibraryExW((appDir/L"FocusCapture.dll").c_str(),nullptr,LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);if(!h)throw std::runtime_error("Cannot load FocusCapture.dll");}
    ~Module(){if(h)FreeLibrary(h);}
};
static std::vector<float> effect(const std::vector<float>& data,unsigned sr,unsigned ch,bool full,const std::array<double,35>& cfg,double& latency){
    ComScope com;
    Module module;
    auto get=reinterpret_cast<decltype(&DllGetClassObject)>(GetProcAddress(module.h,"DllGetClassObject"));
    if(!get)throw std::runtime_error("APO factory missing");
    ComPtr<IClassFactory> f;check(get(id,IID_PPV_ARGS(&f)));
    ComPtr<IAudioProcessingObject> obj;check(f->CreateInstance(nullptr,IID_PPV_ARGS(&obj)));
    ComPtr<IAudioProcessingObjectRT> rt;check(obj.As(&rt));
    ComPtr<IAudioProcessingObjectConfiguration> conf;check(obj.As(&conf));
    ComPtr<IPropertyStore> store;check(PSCreateMemoryPropertyStore(IID_PPV_ARGS(&store)));
    PROPVARIANT value{};value.vt=VT_BLOB;value.blob={static_cast<ULONG>(sizeof(cfg)),reinterpret_cast<BYTE*>(const_cast<double*>(cfg.data()))};
    check(store->SetValue(PROPERTYKEY{id,1},value));
    value.vt=VT_UI4;value.ulVal=full?1:0;check(store->SetValue(PROPERTYKEY{id,2},value));
    APOInitSystemEffects2 setup{};setup.APOInit={sizeof setup,id};setup.pAPOSystemEffectsProperties=store.Get();
    check(obj->Initialize(sizeof setup,reinterpret_cast<BYTE*>(&setup)));
    UNCOMPRESSEDAUDIOFORMAT fmt{KSDATAFORMAT_SUBTYPE_IEEE_FLOAT,ch,4,32,static_cast<float>(sr),ch==1?4u:3u};
    ComPtr<IAudioMediaType> type;check(CreateAudioMediaTypeFromUncompressedAudioFormat(&fmt,&type));
    alignas(16) float x[2048]{},y[2048]{};
    APO_CONNECTION_DESCRIPTOR a{APO_CONNECTION_BUFFER_TYPE_EXTERNAL,reinterpret_cast<UINT_PTR>(x),1024,type.Get(),APO_CONNECTION_DESCRIPTOR_SIGNATURE},b=a;b.pBuffer=reinterpret_cast<UINT_PTR>(y);
    auto pa=&a,pb=&b;check(conf->LockForProcess(1,&pa,1,&pb));
    HNSTIME ns=0;check(obj->GetLatency(&ns));latency=static_cast<double>(ns)/10000.;
    APO_CONNECTION_PROPERTY input{},output{};input.u32Signature=output.u32Signature=APO_CONNECTION_PROPERTY_SIGNATURE;
    input.pBuffer=reinterpret_cast<UINT_PTR>(x);output.pBuffer=reinterpret_cast<UINT_PTR>(y);
    auto pi=&input,po=&output;std::vector<float> result(data.size());
    size_t frames=data.size()/ch;
    for(size_t pos=0;pos<frames;pos+=1024){
        auto n=static_cast<UINT32>(std::min<size_t>(1024,frames-pos));
        std::copy_n(data.data()+pos*ch,n*ch,x);
        input.u32BufferFlags=BUFFER_VALID;input.u32ValidFrameCount=n;
        rt->APOProcess(1,&pi,1,&po);
        if(output.u32ValidFrameCount!=n||output.u32BufferFlags==BUFFER_INVALID){conf->UnlockForProcess();throw std::runtime_error("APO returned invalid frames");}
        if(output.u32BufferFlags==BUFFER_SILENT)std::fill_n(result.data()+pos*ch,n*ch,0.f);
        else for(unsigned j=0;j<n*ch;j++){if(!std::isfinite(y[j])){conf->UnlockForProcess();throw std::runtime_error("Non-finite samples");}result[pos*ch+j]=y[j];}
    }
    check(conf->UnlockForProcess());check(obj->Reset());
    return result;
}
struct Recording{std::vector<float> data;unsigned sr=0,ch=0;};
static Recording record(UINT device){
    // This function is called only after the user presses the Record button.
    HWAVEIN h=nullptr;HANDLE evt=CreateEventW(nullptr,FALSE,FALSE,nullptr);
    if(!evt)throw std::runtime_error("Cannot create capture event");
    WAVEFORMATEX fmt{};fmt.wFormatTag=WAVE_FORMAT_PCM;fmt.wBitsPerSample=16;
    bool opened=false;
    for(auto rate:{48000u,44100u}){for(auto ch:{2u,1u}){
        fmt.nSamplesPerSec=rate;fmt.nChannels=static_cast<WORD>(ch);
        fmt.nBlockAlign=fmt.nChannels*2;fmt.nAvgBytesPerSec=rate*fmt.nBlockAlign;
        if(waveInOpen(&h,device,&fmt,reinterpret_cast<DWORD_PTR>(evt),0,CALLBACK_EVENT)==MMSYSERR_NOERROR){opened=true;break;}
    }if(opened)break;}
    if(!opened){CloseHandle(evt);throw std::runtime_error("Microphone cannot be opened (try another device or check permissions)");}
    const unsigned seconds=5;
    std::vector<int16_t> pcm(fmt.nSamplesPerSec*fmt.nChannels*seconds);
    WAVEHDR hdr{};hdr.lpData=reinterpret_cast<LPSTR>(pcm.data());hdr.dwBufferLength=static_cast<DWORD>(pcm.size()*sizeof(int16_t));
    bool prepared=waveInPrepareHeader(h,&hdr,sizeof hdr)==MMSYSERR_NOERROR;
    bool running=prepared&&waveInAddBuffer(h,&hdr,sizeof hdr)==MMSYSERR_NOERROR&&waveInStart(h)==MMSYSERR_NOERROR;
    ULONGLONG limit=GetTickCount64()+12000;
    while(running&&!(hdr.dwFlags&WHDR_DONE)&&!cancel&&GetTickCount64()<limit)WaitForSingleObject(evt,100);
    waveInStop(h);waveInReset(h);
    bool ok=running&&!cancel&&hdr.dwBytesRecorded==hdr.dwBufferLength;
    if(prepared)waveInUnprepareHeader(h,&hdr,sizeof hdr);
    waveInClose(h);CloseHandle(evt);
    if(!ok)throw std::runtime_error(cancel?"Recording cancelled":"Capture incomplete");
    Recording result;result.sr=fmt.nSamplesPerSec;result.ch=fmt.nChannels;
    result.data.resize(pcm.size());for(size_t i=0;i<pcm.size();i++)result.data[i]=pcm[i]/32768.f;
    return result;
}
static void wav(const fs::path& path,const std::vector<float>& samples,unsigned rate,unsigned channels){
    std::ofstream out(path,std::ios::binary);if(!out)throw std::runtime_error("Cannot write WAV");
    auto u16=[&](uint16_t v){out.write(reinterpret_cast<const char*>(&v),2);};
    auto u32=[&](uint32_t v){out.write(reinterpret_cast<const char*>(&v),4);};
    uint32_t n=static_cast<uint32_t>(samples.size()*2);
    out.write("RIFF",4);u32(n+36);out.write("WAVEfmt ",8);u32(16);u16(1);u16(static_cast<uint16_t>(channels));
    u32(rate);u32(rate*channels*2);u16(static_cast<uint16_t>(channels*2));u16(16);out.write("data",4);u32(n);
    for(float a:samples){int16_t q=static_cast<int16_t>(std::lround(std::clamp(a,-1.f,1.f)*32767.f));out.write(reinterpret_cast<const char*>(&q),2);}
    if(!out)throw std::runtime_error("WAV write error");
}
static unsigned peak(const std::vector<float>& x){
    return static_cast<unsigned>(std::max_element(x.begin(),x.end(),[](float a,float b){return std::abs(a)<std::abs(b);})-x.begin());
}
static std::wstring synthetic(){
    for(unsigned sr:{44100u,48000u}){
        std::vector<float> x(sr/10,0.f);x[0]=.4f;double f=0,p=0;
        auto y=effect(x,sr,1,false,defaults,f);auto z=effect(x,sr,1,true,defaults,p);
        if(f!=0||peak(y)!=0||std::abs(y[0])<0.0001f||p<20||peak(z)==0)throw std::runtime_error("Synthetic latency check failed");
    }
    return L"Самопроверка APO прошла. Быстрый режим: 0 отсчётов добавленной буферной задержки. Полный: около 31 мс. Это задержка алгоритма, не устройства.";
}
static std::wstring trans(const char* x){
    std::string s(x);return std::wstring(s.begin(),s.end());
}
static void setBusy(bool v){
    busy=v;for(HWND h:{deviceBox,profileBox,recordBtn,syntheticBtn})EnableWindow(h,!v);
    for(HWND h:{dryBtn,fastBtn,fullBtn,folderBtn})EnableWindow(h,!v&&!recordings.empty());
    EnableWindow(stopBtn,!v);
}
static void work(bool audio){
    if(busy)return;
    PlaySoundW(nullptr,nullptr,0);
    UINT selected=static_cast<UINT>(SendMessageW(deviceBox,CB_GETCURSEL,0,0));
    UINT dev=selected<devices.size()?devices[selected]:WAVE_MAPPER;
    bool use=SendMessageW(profileBox,BM_GETCHECK,0,0)==BST_CHECKED;
    setBusy(true);cancel=false;
    SetWindowTextW(statusBox,audio?L"Запись 5 секунд... Говорите в микрофон.":L"Проверяю APO на синтетическом импульсе...");
    worker=std::thread([audio,dev,use]{
        auto result=std::make_unique<Result>();
        try{
            if(!audio)result->message=synthetic();
            else{
                auto cfg=profile(use);
                Recording rec=record(dev);
                // Add a short tail so the full mode can flush its delayed samples.
                rec.data.resize(rec.data.size()+(rec.sr/10)*rec.ch,0.f);
                double fast=0,full=0;
                auto a=effect(rec.data,rec.sr,rec.ch,false,cfg,fast);
                auto b=effect(rec.data,rec.sr,rec.ch,true,cfg,full);
                SYSTEMTIME t;GetLocalTime(&t);wchar_t name[80];
                swprintf_s(name,L"%04d-%02d-%02d_%02d-%02d-%02d-%03d",t.wYear,t.wMonth,t.wDay,t.wHour,t.wMinute,t.wSecond,t.wMilliseconds);
                auto path=userDir()/L"Focus Capture Lab"/L"Recordings"/name;
                fs::create_directories(path);
                wav(path/L"01-original.wav",rec.data,rec.sr,rec.ch);
                wav(path/L"02-fast.wav",a,rec.sr,rec.ch);
                wav(path/L"03-full.wav",b,rec.sr,rec.ch);
                wchar_t msg[400];
                swprintf_s(msg,L"Готово: %u Гц, %u канал(а). Задержка алгоритма: быстрый %.2f мс / полный %.2f мс. %s Профиль: %s.",rec.sr,rec.ch,fast,full,L"Сравните WAV кнопками ниже.",use?L"Focus Direct":L"тестовый");
                result->message=msg;result->folder=path;
            }
        }catch(const std::exception& e){result->message=L"Не удалось выполнить тест. "+trans(e.what())+L". Экспортируйте профиль Focus Direct или отключите этот флажок; проверьте доступ к микрофону.";}
        PostMessageW(window,WorkDone,0,reinterpret_cast<LPARAM>(result.release()));
    });
}
static HWND control(const wchar_t* type,const wchar_t* title,DWORD style,int x,int y,int w,int h,int index){
    HWND c=CreateWindowExW(0,type,title,WS_CHILD|WS_VISIBLE|style,x,y,w,h,window,reinterpret_cast<HMENU>(static_cast<INT_PTR>(index)),GetModuleHandleW(nullptr),nullptr);
    SendMessageW(c,WM_SETFONT,reinterpret_cast<WPARAM>(GetStockObject(DEFAULT_GUI_FONT)),TRUE);return c;
}
static void play(const wchar_t* name){
    if(!busy&&!recordings.empty())PlaySoundW((recordings/name).c_str(),nullptr,SND_FILENAME|SND_ASYNC|SND_NODEFAULT);
}
static LRESULT CALLBACK wndProc(HWND h,UINT m,WPARAM w,LPARAM l){
    switch(m){
    case WM_CREATE:
        window=h;
        control(L"STATIC",L"FOCUS CAPTURE LAB  |  0.13",SS_LEFT,20,16,600,26,0);
        control(L"STATIC",L"Тест обработки APO в отдельном приложении. Не меняет системный микрофон, Discord или игры.",SS_LEFT,20,46,630,38,0);
        control(L"STATIC",L"Микрофон:",SS_LEFT,20,95,100,22,0);
        deviceBox=control(L"COMBOBOX",L"",CBS_DROPDOWNLIST|WS_VSCROLL,130,92,510,200,Device);
        devices.push_back(WAVE_MAPPER);SendMessageW(deviceBox,CB_ADDSTRING,0,reinterpret_cast<LPARAM>(L"Системный микрофон по умолчанию"));
        for(UINT i=0;i<waveInGetNumDevs();i++){WAVEINCAPSW cap{};if(waveInGetDevCapsW(i,&cap,sizeof cap)==MMSYSERR_NOERROR){devices.push_back(i);SendMessageW(deviceBox,CB_ADDSTRING,0,reinterpret_cast<LPARAM>(cap.szPname));}}
        SendMessageW(deviceBox,CB_SETCURSEL,0,0);
        profileBox=control(L"BUTTON",L"Использовать локальный профиль Focus Direct (если экспортирован)",BS_AUTOCHECKBOX,20,128,620,26,Profile);
        recordBtn=control(L"BUTTON",L"Записать 5 секунд",BS_DEFPUSHBUTTON,20,167,210,36,Record);
        syntheticBtn=control(L"BUTTON",L"Самопроверка без микрофона",BS_PUSHBUTTON,245,167,395,36,Synthetic);
        statusBox=control(L"STATIC",L"Микрофон выключен. Для записи нажмите кнопку. Записи хранятся только на этом компьютере.",SS_LEFT,20,215,620,70,0);
        dryBtn=control(L"BUTTON",L"Исходный звук",BS_PUSHBUTTON,20,295,190,35,Dry);
        fastBtn=control(L"BUTTON",L"Быстрый режим",BS_PUSHBUTTON,235,295,190,35,Fast);
        fullBtn=control(L"BUTTON",L"Полный режим",BS_PUSHBUTTON,450,295,190,35,Full);
        stopBtn=control(L"BUTTON",L"Остановить звук",BS_PUSHBUTTON,20,340,190,32,StopPlay);
        folderBtn=control(L"BUTTON",L"Открыть папку WAV",BS_PUSHBUTTON,235,340,405,32,Folder);
        control(L"STATIC",L"Сравнивайте после записи в наушниках на небольшой громкости. Тест не измеряет полную задержку Windows.",SS_LEFT,20,386,620,45,0);
        setBusy(false);return 0;
    case WM_COMMAND:
        switch(LOWORD(w)){case Record:work(true);break;case Synthetic:work(false);break;case Dry:play(L"01-original.wav");break;case Fast:play(L"02-fast.wav");break;case Full:play(L"03-full.wav");break;case StopPlay:PlaySoundW(nullptr,nullptr,0);break;case Folder:if(!recordings.empty())ShellExecuteW(h,L"open",recordings.c_str(),nullptr,nullptr,SW_SHOW);break;}return 0;
    case WorkDone:{
        std::unique_ptr<Result> r(reinterpret_cast<Result*>(l));
        if(worker.joinable())worker.join();
        if(!r->folder.empty())recordings=r->folder;
        SetWindowTextW(statusBox,r->message.c_str());setBusy(false);
        if(closing)DestroyWindow(h);return 0;}
    case WM_CLOSE:
        PlaySoundW(nullptr,nullptr,0);
        if(busy){closing=true;cancel=true;SetWindowTextW(statusBox,L"Останавливаю тест...");return 0;}
        DestroyWindow(h);return 0;
    case WM_DESTROY:PostQuitMessage(0);return 0;
    }
    return DefWindowProcW(h,m,w,l);
}
int WINAPI wWinMain(HINSTANCE instance,HINSTANCE,LPWSTR,int show){
    wchar_t name[32768];DWORD n=GetModuleFileNameW(nullptr,name,32768);
    if(!n||n>=32768)return 1;
    appDir=fs::path(name).parent_path();
    if(wcsstr(GetCommandLineW(),L"--self-test")){
        try{synthetic();return 0;}catch(...){return 1;}
    }
    WNDCLASSW cls{};cls.hInstance=instance;cls.lpfnWndProc=wndProc;cls.lpszClassName=L"Focus.Capture.Lab.013";
    cls.hCursor=LoadCursorW(nullptr,IDC_ARROW);cls.hIcon=LoadIconW(instance,MAKEINTRESOURCEW(1));
    if(!cls.hIcon)cls.hIcon=LoadIconW(nullptr,IDI_APPLICATION);
    cls.hbrBackground=reinterpret_cast<HBRUSH>(COLOR_WINDOW+1);
    if(!RegisterClassW(&cls))return 1;
    HWND h=CreateWindowExW(0,cls.lpszClassName,L"Focus Capture Lab",WS_OVERLAPPED|WS_CAPTION|WS_SYSMENU|WS_MINIMIZEBOX,CW_USEDEFAULT,CW_USEDEFAULT,680,480,nullptr,nullptr,instance,nullptr);
    if(!h)return 1;ShowWindow(h,show);UpdateWindow(h);
    MSG msg{};while(GetMessageW(&msg,nullptr,0,0)>0){TranslateMessage(&msg);DispatchMessageW(&msg);}return 0;
}