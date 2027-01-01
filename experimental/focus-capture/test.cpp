#define NOMINMAX
#include <windows.h>
#include <mmreg.h>
#include <ks.h>
#include <ksmedia.h>
#include <audioenginebaseapo.h>
#include <cstdio>
#include <propsys.h>
#include <fstream>
#include <cmath>
#include <cstdlib>
#include <algorithm>
static const CLSID id={0x7d80b236,0x535f,0x468f,{0xa5,0xfb,0xa9,0xc0,0x77,0x03,0x86,0xe9}};
#define CHECK(x) do{HRESULT result=(x);if(FAILED(result)){printf("line %d %s: %08lx\n",__LINE__,#x,result);exit(1);}}while(0)
#define EXPECT(x) do{if(!(x)){printf("line %d %s\n",__LINE__,#x);exit(2);}}while(0)
int main(int argc,char** argv){
 CHECK(CoInitializeEx(nullptr,COINIT_MULTITHREADED));
 auto mod=LoadLibraryW(L".\\FocusCapture.dll");EXPECT(mod);
 auto get=(decltype(&DllGetClassObject))GetProcAddress(mod,"DllGetClassObject");EXPECT(get);
 auto can=(decltype(&DllCanUnloadNow))GetProcAddress(mod,"DllCanUnloadNow");EXPECT(can);
 IClassFactory* f=nullptr;CHECK(get(id,IID_PPV_ARGS(&f)));
 double cfg[35]={1301,1,1,75,35,0,50,20,0,1,0,0,100,1,1,1,0,0,0,0,0,0,-14,3,6,122,-1,-65,0,0,0,-19,0,-100,0};
 if(argc>1){std::ifstream file(argv[1],std::ios::binary);EXPECT(file.read((char*)cfg,sizeof cfg));}
 for(unsigned full:{0,1})for(unsigned sr:{44100,48000,96000})for(unsigned c:{1,2}){
  IAudioProcessingObject* obj=nullptr;
  CHECK(f->CreateInstance(nullptr,IID_PPV_ARGS(&obj)));
  IAudioProcessingObjectRT* rt=nullptr;CHECK(obj->QueryInterface(IID_PPV_ARGS(&rt)));
  IAudioProcessingObjectConfiguration* conf=nullptr;CHECK(obj->QueryInterface(IID_PPV_ARGS(&conf)));
  IAudioSystemEffects* fx=nullptr;CHECK(obj->QueryInterface(IID_PPV_ARGS(&fx)));fx->Release();
  IPropertyStore* store=nullptr;CHECK(PSCreateMemoryPropertyStore(IID_PPV_ARGS(&store)));
  PROPVARIANT value{};value.vt=VT_BLOB;value.blob={sizeof cfg,(BYTE*)cfg};
  CHECK(store->SetValue(PROPERTYKEY{id,1},value));
  value.vt=VT_UI4;value.ulVal=full;CHECK(store->SetValue(PROPERTYKEY{id,2},value));
  APOInitSystemEffects2 setup{};setup.APOInit={sizeof setup,id};setup.pAPOSystemEffectsProperties=store;
  CHECK(obj->Initialize(sizeof setup,(BYTE*)&setup));store->Release();
  UNCOMPRESSEDAUDIOFORMAT fmt{KSDATAFORMAT_SUBTYPE_IEEE_FLOAT,c,4,32,(float)sr,c==1?4u:3u};
  IAudioMediaType* type=nullptr;CHECK(CreateAudioMediaTypeFromUncompressedAudioFormat(&fmt,&type));
  alignas(16) float x[2048]{},y[2048]{};
  APO_CONNECTION_DESCRIPTOR a{APO_CONNECTION_BUFFER_TYPE_EXTERNAL,(UINT_PTR)x,1024,type,APO_CONNECTION_DESCRIPTOR_SIGNATURE},b=a;b.pBuffer=(UINT_PTR)y;
  auto pa=&a,pb=&b;
  CHECK(conf->LockForProcess(1,&pa,1,&pb));
  APO_CONNECTION_PROPERTY input{},output{};input.u32Signature=output.u32Signature=APO_CONNECTION_PROPERTY_SIGNATURE;
  input.pBuffer=(UINT_PTR)x;output.pBuffer=(UINT_PTR)y;
  auto pi=&input,po=&output;double diff=0,pk=0;
  HNSTIME latency=0;CHECK(obj->GetLatency(&latency));
  if(!full||sr==96000)EXPECT(latency==0);
  else if(cfg[2]&&cfg[3])EXPECT(latency>=200000);
  input.u32BufferFlags=BUFFER_VALID;input.u32ValidFrameCount=1024;
  x[0]=.4f;if(c==2)x[1]=.4f;
  rt->APOProcess(1,&pi,1,&po);
  if(!full||sr==96000)EXPECT(std::abs(y[0])>0.0001);
  printf("%s %u Hz %u ch reported %.3f ms impulse[0] %.6f ",full?"profile":"fast",sr,c,latency/10000.,y[0]);
  double maximum=0;unsigned offset=0;
  for(unsigned block=0;block<5;block++){
   if(block){std::fill_n(x,2048,0.f);rt->APOProcess(1,&pi,1,&po);}
   for(unsigned j=0;j<1024;j++)if(abs(y[j*c])>maximum){maximum=abs(y[j*c]);offset=block*1024+j;}
  }
  printf("peak %u samples (%.3f ms) ",offset,1000.*offset/sr);
  if(!full||sr==96000)EXPECT(offset==0);
  CHECK(obj->Reset());
  for(unsigned n:{1,127,256,480,512,999,1024}){
   input.u32BufferFlags=BUFFER_VALID;input.u32ValidFrameCount=n;
   for(unsigned j=0;j<n*c;j++)x[j]=(j%c==0?.4f:.2f)*sin(.07f*(j/c));
   rt->APOProcess(1,&pi,1,&po);
   if(sr!=96000&&c==2&&cfg[1])for(unsigned j=0;j<n;j++)EXPECT(y[2*j]==y[2*j+1]);
   EXPECT(output.u32BufferFlags==BUFFER_VALID&&output.u32ValidFrameCount==n);
   for(unsigned j=0;j<n*c;j++){EXPECT(std::isfinite(y[j]));diff+=abs(y[j]-x[j]);pk=std::max(pk,abs(double(y[j])));}
  }
  EXPECT(pk>0&&pk<=1);EXPECT(sr==96000?diff==0:diff>1);
  input.u32BufferFlags=BUFFER_SILENT;rt->APOProcess(1,&pi,1,&po);
  for(int i=0;i<60&&output.u32BufferFlags!=BUFFER_SILENT;i++)rt->APOProcess(1,&pi,1,&po);
  EXPECT(output.u32BufferFlags==BUFFER_SILENT);for(unsigned j=0;j<1024*c;j++)EXPECT(y[j]==0);
  CHECK(conf->UnlockForProcess());CHECK(obj->Reset());
  printf("%u Hz %u ch peak %.5f %s OK\n",sr,c,pk,diff==0?"bypass":"processed");
  type->Release();conf->Release();rt->Release();obj->Release();
 }
 f->Release();EXPECT(can()==S_OK);FreeLibrary(mod);CoUninitialize();
}
