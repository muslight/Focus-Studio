// Playback reference for local echo cancellation; excludes Focus Studio's own process tree.
#define NOMINMAX
#include <windows.h>
#include <mmdeviceapi.h>
#include <audioclient.h>
#include <audioclientactivationparams.h>
#include <wrl/client.h>
#include <wrl/implements.h>
#include <atomic>
#include <thread>
#include <algorithm>
#include <memory>
#include <cstdint>
using namespace Microsoft::WRL;
struct Handler: RuntimeClass<RuntimeClassFlags<ClassicCom>,IActivateAudioInterfaceCompletionHandler,FtmBase> {
 HANDLE event=CreateEventW(nullptr,TRUE,FALSE,nullptr);
 HRESULT hr=E_FAIL;ComPtr<IAudioClient> client;
 ~Handler(){if(event)CloseHandle(event);}
 HRESULT STDMETHODCALLTYPE ActivateCompleted(IActivateAudioInterfaceAsyncOperation* op) override{
  HRESULT status=E_FAIL;ComPtr<IUnknown> obj;
  hr=op->GetActivateResult(&status,&obj);
  if(SUCCEEDED(hr))hr=status;
  if(SUCCEEDED(hr))hr=obj.As(&client);
  SetEvent(event);return S_OK;
 }
};
struct Capture {
 static constexpr size_t N=16384;
 float ring[N]{};
 std::atomic<uint64_t> head{0},tail{0};
 std::atomic<int> state{0};std::atomic<bool> stop{false};
 std::thread worker;
 Capture():worker([this]{run();}){}
 ~Capture(){stop=true;if(worker.joinable())worker.join();}
 void push(float v) noexcept {
  auto h=head.load(std::memory_order_relaxed),t=tail.load(std::memory_order_acquire);
  if(h-t<N){ring[h%N]=v;head.store(h+1,std::memory_order_release);}
 }
 unsigned read(float* dst,unsigned n) noexcept{
  uint64_t t=tail.load(std::memory_order_relaxed),h=head.load(std::memory_order_acquire);
  // Keep the most recent 20 ms of reference to limit drift and stale playback.
  if(h-t>2*n)t=h-2*n;
  unsigned count=static_cast<unsigned>(std::min<uint64_t>(n,h-t));
  for(unsigned i=0;i<count;++i)dst[i]=ring[(t+i)%N];
  std::fill(dst+count,dst+n,0.f);tail.store(t+count,std::memory_order_release);return count;
 }
 void run() noexcept{
  HRESULT hr=CoInitializeEx(nullptr,COINIT_MULTITHREADED);if(FAILED(hr)){state=-1;return;}
  {
   ComPtr<IAudioClient> audio;HRESULT result=E_FAIL;
   auto handler=Make<Handler>();ComPtr<IActivateAudioInterfaceAsyncOperation> op;
   AUDIOCLIENT_ACTIVATION_PARAMS params{};params.ActivationType=AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK;
   params.ProcessLoopbackParams.TargetProcessId=GetCurrentProcessId();
   params.ProcessLoopbackParams.ProcessLoopbackMode=PROCESS_LOOPBACK_MODE_EXCLUDE_TARGET_PROCESS_TREE;
   PROPVARIANT a{};a.vt=VT_BLOB;a.blob.cbSize=sizeof(params);a.blob.pBlobData=reinterpret_cast<BYTE*>(&params);
   if(handler&&handler->event&&SUCCEEDED(ActivateAudioInterfaceAsync(VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK,__uuidof(IAudioClient),&a,handler.Get(),&op))){
    if(WaitForSingleObject(handler->event,4000)==WAIT_OBJECT_0&&SUCCEEDED(handler->hr)){audio=handler->client;result=S_OK;}
   }
   HANDLE event=CreateEventW(nullptr,FALSE,FALSE,nullptr);
   ComPtr<IAudioCaptureClient> cap;
   WAVEFORMATEX fmt{};fmt.wFormatTag=WAVE_FORMAT_PCM;fmt.nChannels=2;fmt.nSamplesPerSec=48000;
   fmt.wBitsPerSample=16;fmt.nBlockAlign=4;fmt.nAvgBytesPerSec=192000;
   if(SUCCEEDED(result)&&event)result=audio->Initialize(AUDCLNT_SHAREMODE_SHARED,AUDCLNT_STREAMFLAGS_LOOPBACK|AUDCLNT_STREAMFLAGS_EVENTCALLBACK|AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM,0,0,&fmt,nullptr);
   if(SUCCEEDED(result))result=audio->SetEventHandle(event);
   if(SUCCEEDED(result))result=audio->GetService(IID_PPV_ARGS(&cap));
   if(SUCCEEDED(result))result=audio->Start();
   if(SUCCEEDED(result)){
    state=1;
    while(!stop.load()){
     WaitForSingleObject(event,20);UINT32 next=0;
     if(FAILED(cap->GetNextPacketSize(&next)))break;
     while(next && !stop.load()){
      BYTE* data=nullptr;UINT32 frames=0;DWORD flags=0;
      if(FAILED(cap->GetBuffer(&data,&frames,&flags,nullptr,nullptr)))break;
      auto p=reinterpret_cast<int16_t*>(data);
      for(UINT32 i=0;i<frames;++i)push((flags&AUDCLNT_BUFFERFLAGS_SILENT)||!p?0.f:(float(p[2*i])+float(p[2*i+1]))/65536.f);
      cap->ReleaseBuffer(frames);
      if(FAILED(cap->GetNextPacketSize(&next)))break;
     }
    }
    audio->Stop();
   }
   state=stop?0:-1;if(event)CloseHandle(event);
  }
  CoUninitialize();
 }
};
extern "C" __declspec(dllexport) void* __cdecl aecRefCreate(){try{return new Capture;}catch(...){return nullptr;}}
extern "C" __declspec(dllexport) void __cdecl aecRefClose(void* p){delete static_cast<Capture*>(p);}
extern "C" __declspec(dllexport) int __cdecl aecRefStatus(void* p){return p?static_cast<Capture*>(p)->state.load():-1;}
extern "C" __declspec(dllexport) unsigned __cdecl aecRefRead(void* p,float* dst,unsigned frames){if(!p||!dst||frames>2048)return 0;return static_cast<Capture*>(p)->read(dst,frames);}
