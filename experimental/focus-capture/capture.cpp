#define NOMINMAX
#include <windows.h>
#include <mmreg.h>
#include <ks.h>
#include <ksmedia.h>
#include <audioenginebaseapo.h>
#include <baseaudioprocessingobject.h>
#include <propsys.h>
#include <mmdeviceapi.h>
#include <propvarutil.h>
#include <wrl/client.h>
#include "voice_core.h"
static const CLSID id={0x7d80b236,0x535f,0x468f,{0xa5,0xfb,0xa9,0xc0,0x77,0x03,0x86,0xe9}};
static CRegAPOProperties<1> props(id,L"Focus Studio Capture",L"Focus Studio",0,13,__uuidof(IAudioProcessingObject),APO_FLAG_DEFAULT);
static atomic<long> objects{0};
class Capture final: public CBaseAudioProcessingObject,public IAudioSystemEffects2 {
 atomic<ULONG> refs{1};
 unique_ptr<Voice> v;
 UINT32 channels=0,rate=0,frames=0;
 double params[26]={1,0,0,0,1,1,1,0,0,0,0,0,0,-14,3,6,122,-1,-65,0,0,0,-19,0,-100,0};
 int source=0,amount=100,protect=0,vad=0;
 bool noise=false, profileValid=false;
 HNSTIME latency=0;
 void readProfile(IPropertyStore* store){
  // Property 1 is the Focus Direct v1 snapshot. Property 2 enables full DSP.
  if(!store)return;
  PROPVARIANT a{};
  bool full=SUCCEEDED(store->GetValue(PROPERTYKEY{id,2},&a))&&a.vt==VT_UI4&&a.ulVal==1;
  PropVariantClear(&a);
  if(SUCCEEDED(store->GetValue(PROPERTYKEY{id,1},&a))&&a.vt==VT_BLOB&&a.blob.cbSize==280&&a.blob.pBlobData){
   double cfg[35];memcpy(cfg,a.blob.pBlobData,sizeof cfg);
   bool valid=cfg[0]==1301;
   double lo[]={0,0,0,0,0,0,0,0,0,0,-9,-9,-9,-40,1,1,30,-12,-90,-18,-10,-10,-75,0,-100,0};
   double hi[]={1,1,0,100,1,1,1,1,1,1,9,9,9,0,10,100,800,0,-20,18,10,10,0,130,30,1};
   int limits[]={3,1,100,100,1,100,100,50};
   for(int i=1;i<=8;i++)valid&=isfinite(cfg[i])&&cfg[i]>=0&&cfg[i]<=limits[i-1]&&floor(cfg[i])==cfg[i];
   for(int i=0;i<26;i++)valid&=isfinite(cfg[9+i])&&cfg[9+i]>=lo[i]&&cfg[9+i]<=hi[i];
   if(valid){
    profileValid=true;
    copy_n(cfg+9,26,params);source=int(cfg[1]);
    if(!full)params[3]=0;
    noise=full&&cfg[2]&&cfg[3];
    amount=int(cfg[3]);protect=int(cfg[4]);
    if(noise&&cfg[5])vad=(1<<24)|(int(cfg[6])<<16)|(int(cfg[7])<<8)|int(cfg[8]);
   }
  }
  PropVariantClear(&a);
 }
 HRESULT prepare(){
  v.reset();latency=0;
  if(!profileValid||(channels!=1&&channels!=2)||(rate!=44100&&rate!=48000))return S_OK;
  try{
   auto next=make_unique<Voice>();
   next->sr=rate;next->nc=source?1:channels;
   if(noise){
    next->rn.configure(true,rate,next->nc);
    if(next->rn.state<=0)return E_OUTOFMEMORY;
    next->rn.manual=amount|(protect<<8);next->rn.vad=vad;
    latency=100000*(2+(vad&255));
    if(rate==44100)latency+=3600;
   }
   if(params[3]>0)latency+=10000000LL*11*((rate+500)/1000)/rate;
   v=move(next);return S_OK;
  }catch(...){return E_OUTOFMEMORY;}
 }
 float scratch[2][512]{};
public:
 Capture():CBaseAudioProcessingObject(props){++objects;}
 ~Capture(){--objects;}
 ULONG STDMETHODCALLTYPE AddRef() override {return ++refs;}
 ULONG STDMETHODCALLTYPE Release() override {auto n=--refs;if(!n)delete this;return n;}
 HRESULT STDMETHODCALLTYPE QueryInterface(REFIID i,void** p) override{
  if(!p)return E_POINTER;
  if(i==IID_IUnknown || i==__uuidof(IAudioProcessingObject))*p=static_cast<IAudioProcessingObject*>(this);
  else if(i==__uuidof(IAudioProcessingObjectRT))*p=static_cast<IAudioProcessingObjectRT*>(this);
  else if(i==__uuidof(IAudioProcessingObjectConfiguration))*p=static_cast<IAudioProcessingObjectConfiguration*>(this);
  else if(i==__uuidof(IAudioSystemEffects))*p=static_cast<IAudioSystemEffects*>(this);
  else if(i==__uuidof(IAudioSystemEffects2))*p=static_cast<IAudioSystemEffects2*>(this);
  else {*p=nullptr;return E_NOINTERFACE;}
  AddRef();return S_OK;
 }
 HRESULT STDMETHODCALLTYPE GetEffectsList(LPGUID* effects,UINT* count,HANDLE) override {
  if(!effects||!count)return E_POINTER;*effects=nullptr;*count=0;
  if(!profileValid)return S_OK;
  auto p=static_cast<LPGUID>(CoTaskMemAlloc(sizeof(GUID)));if(!p)return E_OUTOFMEMORY;
  *p=id;*effects=p;*count=1;return S_OK;
 }
 HRESULT STDMETHODCALLTYPE Initialize(UINT32 n,BYTE* data) override {
  if(m_bIsInitialized)return APOERR_ALREADY_INITIALIZED;
  if((n!=0)!=(data!=nullptr))return E_INVALIDARG;
  if(n==sizeof(APOInitSystemEffects)||n==sizeof(APOInitSystemEffects2)){
   auto a=reinterpret_cast<APOInitSystemEffects*>(data);
   if(a->APOInit.cbSize!=n||a->APOInit.clsid!=id)return E_INVALIDARG;
   readProfile(a->pAPOSystemEffectsProperties);
   if(n==sizeof(APOInitSystemEffects2)){
    auto a2=reinterpret_cast<APOInitSystemEffects2*>(data);
    using Microsoft::WRL::ComPtr;
    UINT count=0;ComPtr<IMMDevice> endpoint;
    if(a2->pDeviceCollection&&SUCCEEDED(a2->pDeviceCollection->GetCount(&count))&&count&&
       SUCCEEDED(a2->pDeviceCollection->Item(count-1,&endpoint))){
     ComPtr<IMMEndpoint> ep;EDataFlow flow=eRender;
     if(SUCCEEDED(endpoint.As(&ep))&&SUCCEEDED(ep->GetDataFlow(&flow))&&flow==eCapture){
      PROPVARIANT activation{};ComPtr<IAudioSystemEffectsPropertyStore> effects;ComPtr<IPropertyStore> user;
      if(SUCCEEDED(InitPropVariantFromCLSID(id,&activation))&&
         SUCCEEDED(endpoint->Activate(__uuidof(IAudioSystemEffectsPropertyStore),CLSCTX_INPROC_SERVER,&activation,reinterpret_cast<void**>(effects.GetAddressOf())))&&
         SUCCEEDED(effects->OpenUserPropertyStore(STGM_READ,&user))) readProfile(user.Get());
      PropVariantClear(&activation);
     }else profileValid=false;
    }
   }
  }else if(n)return E_INVALIDARG;
  m_bIsInitialized=true;return S_OK;
 }
 HRESULT STDMETHODCALLTYPE LockForProcess(UINT32 ni,APO_CONNECTION_DESCRIPTOR** in,UINT32 no,APO_CONNECTION_DESCRIPTOR** out) override {
  if(ni!=1||no!=1||!in||!out||!in[0]||!out[0]||!in[0]->pFormat||!out[0]->pFormat)return E_INVALIDARG;
  for(auto p:{in[0],out[0]}){
   UNCOMPRESSEDAUDIOFORMAT f{};
   if(FAILED(p->pFormat->GetUncompressedAudioFormat(&f))||f.guidFormatType!=KSDATAFORMAT_SUBTYPE_IEEE_FLOAT||f.dwBytesPerSampleContainer!=4||f.dwValidBitsPerSample!=32)return APOERR_FORMAT_NOT_SUPPORTED;
  }
  HRESULT h=CBaseAudioProcessingObject::LockForProcess(ni,in,no,out);
  if(FAILED(h))return h;
  channels=GetSamplesPerFrame();rate=UINT32(GetFramesPerSecond());frames=min(in[0]->u32MaxFrameCount,out[0]->u32MaxFrameCount);
  h=prepare();if(FAILED(h))UnlockForProcess();return h;
 }
 HRESULT STDMETHODCALLTYPE GetLatency(HNSTIME* value) override{
  if(!value)return E_POINTER;*value=latency;return S_OK;
 }
 HRESULT STDMETHODCALLTYPE UnlockForProcess() override{
  auto hr=CBaseAudioProcessingObject::UnlockForProcess();
  if(SUCCEEDED(hr)){v.reset();latency=0;}
  return hr;
 }
 HRESULT STDMETHODCALLTYPE Reset() override{
  if(v)return prepare();
  return S_OK;
 }
 void STDMETHODCALLTYPE APOProcess(UINT32 ni,APO_CONNECTION_PROPERTY** in,UINT32 no,APO_CONNECTION_PROPERTY** out) override {
  if(no!=1||!out||!out[0])return;
  auto dst=out[0];auto src=ni==1&&in?in[0]:nullptr;
  if(!m_bIsLocked||!src||src->u32ValidFrameCount>frames||src->u32BufferFlags==BUFFER_INVALID){dst->u32ValidFrameCount=0;dst->u32BufferFlags=BUFFER_INVALID;return;}
  auto n=src->u32ValidFrameCount;dst->u32ValidFrameCount=n;dst->u32BufferFlags=src->u32BufferFlags;
  auto x=(float*)src->pBuffer;auto y=(float*)dst->pBuffer;
  if(!n)return;
  if(!y||(!x&&src->u32BufferFlags==BUFFER_VALID)){dst->u32ValidFrameCount=0;dst->u32BufferFlags=BUFFER_INVALID;return;}
  bool silent=src->u32BufferFlags==BUFFER_SILENT;
  if(silent&&!v){memset(y,0,n*channels*sizeof(float));return;}
  bool audible=false;
  if(!v){if(x!=y)memmove(y,x,n*channels*sizeof(float));return;}
  for(UINT32 i=0;i<n;i+=512){
   auto count=min(512u,n-i);
   for(UINT32 j=0;j<count;j++)for(UINT32 c=0;c<channels;c++){
    auto a=silent?0.f:x[(i+j)*channels+c];scratch[c][j]=isfinite(a)?a:0;
   }
   if(source>=2&&channels==2)for(UINT32 j=0;j<count;j++)
    scratch[0][j]=source==2?scratch[1][j]:.5f*(scratch[0][j]+scratch[1][j]);
   renderStudio(v.get(),scratch[0],v->nc==2?scratch[1]:nullptr,count,params,nullptr);
   for(UINT32 j=0;j<count;j++)for(UINT32 c=0;c<channels;c++){
    auto a=scratch[source?0:c][j];audible|=abs(a)>1e-8f;y[(i+j)*channels+c]=isfinite(a)?clamp(a,-1.f,1.f):0.f;
   }
  }
  if(silent){if(audible)dst->u32BufferFlags=BUFFER_VALID;else memset(y,0,n*channels*sizeof(float));}
 }
};
class Factory final: public IClassFactory {
 atomic<ULONG> refs{1};
public:
 Factory(){++objects;}~Factory(){--objects;}
 ULONG STDMETHODCALLTYPE AddRef() override{return ++refs;}
 ULONG STDMETHODCALLTYPE Release() override{auto n=--refs;if(!n)delete this;return n;}
 HRESULT STDMETHODCALLTYPE QueryInterface(REFIID i,void** p) override{
  if(!p)return E_POINTER;*p=nullptr;
  if(i!=IID_IUnknown&&i!=IID_IClassFactory)return E_NOINTERFACE;
  *p=static_cast<IClassFactory*>(this);AddRef();return S_OK;
 }
 HRESULT STDMETHODCALLTYPE CreateInstance(IUnknown* outer,REFIID i,void** p) override{
  if(!p)return E_POINTER;*p=nullptr;
  if(outer)return CLASS_E_NOAGGREGATION;
  auto c=new(nothrow) Capture();if(!c)return E_OUTOFMEMORY;
  auto h=c->QueryInterface(i,p);c->Release();return h;
 }
 HRESULT STDMETHODCALLTYPE LockServer(BOOL on) override {objects+=on?1:-1;return S_OK;}
};
STDAPI DllGetClassObject(REFCLSID c,REFIID i,void** p){
 if(!p)return E_POINTER;*p=nullptr;
 if(c!=id)return CLASS_E_CLASSNOTAVAILABLE;
 auto f=new(nothrow)Factory();if(!f)return E_OUTOFMEMORY;
 auto h=f->QueryInterface(i,p);f->Release();return h;
}
STDAPI DllCanUnloadNow(){return objects?S_FALSE:S_OK;}

