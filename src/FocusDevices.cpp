#define NOMINMAX
#include <windows.h>
#include <mmdeviceapi.h>
#include <functiondiscoverykeys_devpkey.h>
#include <propvarutil.h>
#include <wrl/client.h>
#include <iostream>
#include <fstream>
#include <string>
#include <filesystem>
#include <cmath>
using Microsoft::WRL::ComPtr;
static const GUID ctx={0x7d80b236,0x535f,0x468f,{0xa5,0xfb,0xa9,0xc0,0x77,0x03,0xA6,0xe9}};
static const GUID apo={0x7d80b236,0x535f,0x468f,{0xa5,0xfb,0xa9,0xc0,0x77,0x03,0xa6,0xe9}};
static std::string utf(const std::wstring&s){
 int n=WideCharToMultiByte(CP_UTF8,0,s.data(),(int)s.size(),nullptr,0,nullptr,nullptr);
 std::string out(n,'\0');if(n)WideCharToMultiByte(CP_UTF8,0,s.data(),(int)s.size(),out.data(),n,nullptr,nullptr);return out;
}
static std::string json(const std::wstring&s){
 std::string out="\"";for(unsigned char c:utf(s)){if(c=='"'||c=='\\'){out+='\\';out+=char(c);}else if(c<32)out+=' ';else out+=char(c);}return out+'"';
}
static std::wstring str(IPropertyStore* store,REFPROPERTYKEY key){
 PROPVARIANT v{};std::wstring s;
 if(store&&SUCCEEDED(store->GetValue(key,&v))&&v.vt==VT_LPWSTR&&v.pwszVal)s=v.pwszVal;
 PropVariantClear(&v);return s;
}
static std::wstring devId(IMMDevice* d){LPWSTR p=nullptr;std::wstring s;if(d&&SUCCEEDED(d->GetId(&p))&&p){s=p;CoTaskMemFree(p);}return s;}
static HRESULT effectStore(IMMDevice* d,ComPtr<IAudioSystemEffectsPropertyStore>& e){
 PROPVARIANT a{};HRESULT hr=InitPropVariantFromCLSID(ctx,&a);
 if(SUCCEEDED(hr))hr=d->Activate(__uuidof(IAudioSystemEffectsPropertyStore),CLSCTX_INPROC_SERVER,&a,reinterpret_cast<void**>(e.GetAddressOf()));
 PropVariantClear(&a);return hr;
}
static bool bound(IMMDevice* d){
 ComPtr<IAudioSystemEffectsPropertyStore> e;ComPtr<IPropertyStore> p;
 if(FAILED(effectStore(d,e))||FAILED(e->OpenDefaultPropertyStore(STGM_READ,&p)))return false;
 PROPVARIANT v{};bool yes=SUCCEEDED(p->GetValue(PROPERTYKEY{apo,3},&v))&&v.vt==VT_UI4&&v.ulVal==1;
 PropVariantClear(&v);return yes;
}
static bool virt(std::wstring s){
 for(auto& c:s)c=(wchar_t)towlower(c);
 return s.find(L"virtual audio")!=std::wstring::npos||s.find(L"vb-audio")!=std::wstring::npos||
 s.find(L"focus capture")!=std::wstring::npos||s.find(L"nvidia broadcast")!=std::wstring::npos||s.find(L"cable output")!=std::wstring::npos||s.find(L"stereo mix")!=std::wstring::npos||s.find(L"Стерео микшер")!=std::wstring::npos||s.find(L"стерео микшер")!=std::wstring::npos||s.find(L"loopback")!=std::wstring::npos||s.find(L"what u hear")!=std::wstring::npos||s.find(L"microphone oracle")!=std::wstring::npos;
}
static int list(IMMDeviceEnumerator* en){
 bool first=true;std::cout<<"[";
 for(auto flow:{eRender,eCapture}){
  ComPtr<IMMDevice> def;en->GetDefaultAudioEndpoint(flow,eConsole,&def);auto defaultId=devId(def.Get());
  ComPtr<IMMDeviceCollection> c;if(FAILED(en->EnumAudioEndpoints(flow,DEVICE_STATEMASK_ALL,&c)))continue;
  UINT n=0;c->GetCount(&n);
  for(UINT i=0;i<n;++i){
   ComPtr<IMMDevice>d;if(FAILED(c->Item(i,&d)))continue;
   DWORD state=0;d->GetState(&state);auto id=devId(d.Get());ComPtr<IPropertyStore>p;d->OpenPropertyStore(STGM_READ,&p);
   auto name=str(p.Get(),PKEY_Device_FriendlyName), iface=str(p.Get(),PKEY_DeviceInterface_FriendlyName),desc=str(p.Get(),PKEY_Device_DeviceDesc);
   if(name.empty())name=desc.empty()?L"Audio endpoint":desc;
   if(!first)std::cout<<",";first=false;
   std::cout<<"{\"id\":"<<json(id)<<",\"name\":"<<json(name)<<",\"device\":"<<json(iface.empty()?desc:iface)
   <<",\"capture\":"<<(flow==eCapture?"true":"false")<<",\"state\":"<<state<<",\"default\":"<<(id==defaultId?"true":"false")
   <<",\"bound\":"<<(flow==eCapture&&state==DEVICE_STATE_ACTIVE&&bound(d.Get())?"true":"false")
   <<",\"virtual\":"<<(virt(name+L" "+iface)?"true":"false")<<"}";
  }
 }
 std::cout<<"]\n";return 0;
}
static int apply(IMMDeviceEnumerator* en,const wchar_t* id,const wchar_t* path){
 ComPtr<IMMDevice>d;if(FAILED(en->GetDevice(id,&d)))return 10;
 DWORD state=0;d->GetState(&state);ComPtr<IMMEndpoint>ep;EDataFlow flow=eRender;
 if(state!=DEVICE_STATE_ACTIVE||FAILED(d.As(&ep))||FAILED(ep->GetDataFlow(&flow))||flow!=eCapture)return 11;
 ComPtr<IPropertyStore> properties;d->OpenPropertyStore(STGM_READ,&properties);
 if(virt(str(properties.Get(),PKEY_Device_FriendlyName)+L" "+str(properties.Get(),PKEY_DeviceInterface_FriendlyName)))return 11;
 if(!bound(d.Get()))return 12;
 double cfg[35]{};std::ifstream f(std::filesystem::path(path),std::ios::binary);
 if(!f.read(reinterpret_cast<char*>(cfg),sizeof(cfg))||f.peek()!=EOF||cfg[0]!=1301)return 13;
 for(double x:cfg)if(!std::isfinite(x))return 13;
 ComPtr<IAudioSystemEffectsPropertyStore> e;ComPtr<IPropertyStore>p;
 if(FAILED(effectStore(d.Get(),e))||FAILED(e->OpenUserPropertyStore(STGM_READWRITE,&p)))return 14;
 PROPVARIANT v{};v.vt=VT_BLOB;v.blob.cbSize=sizeof(cfg);v.blob.pBlobData=reinterpret_cast<BYTE*>(cfg);
 if(FAILED(p->SetValue(PROPERTYKEY{apo,1},v)))return 15;
 v.vt=VT_UI4;v.ulVal=1;if(FAILED(p->SetValue(PROPERTYKEY{apo,2},v))||FAILED(p->Commit()))return 15;
 return 0;
}
int wmain(int argc,wchar_t**argv){
 HRESULT h=CoInitializeEx(nullptr,COINIT_MULTITHREADED);if(FAILED(h))return 2;
 int result=2;{ComPtr<IMMDeviceEnumerator> en;if(SUCCEEDED(CoCreateInstance(__uuidof(MMDeviceEnumerator),nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&en)))){
 if(argc==2&&std::wstring(argv[1])==L"--list") result=list(en.Get());
 else if(argc==4&&std::wstring(argv[1])==L"--apply") result=apply(en.Get(),argv[2],argv[3]);}}
 CoUninitialize();return result;
}
