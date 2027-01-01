// LocalVoice 2.0. Minimal x64 VST2 effects host for two pinned user files.
#define NOMINMAX
#include <windows.h>
#include <bcrypt.h>
#include <cstdint>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <atomic>
#pragma comment(lib,"bcrypt.lib")
struct Effect;
using Dispatch=intptr_t(*)(Effect*,int,int,intptr_t,void*,float);
struct Effect{
 int magic;
 Dispatch dispatch;
 void *legacy;
 void (*set)(Effect*,int,float);
 float (*get)(Effect*,int);
 int programs,params,in,out,flags;
 void *r1,*r2;
 int latency,quality1,quality2;float ratio;
 void *object,*user;
 int id,version;
 void (*replace)(Effect*,float**,float**,int);
};
static_assert(offsetof(Effect,replace)==120);
static intptr_t host(Effect*,int op,int,intptr_t,void* ptr,float){
 switch(op){
 case 1:return 2400;
 case 16:return 48000;
 case 17:return 480;
 case 23:return 2;
 case 32:case 33:if(ptr)memcpy(ptr,"LocalVoice",11);return 1;
 case 34:return 2000;
 case 37:return 1;
 default:return 0;
 }
}
static bool verified(HANDLE f,const char* expected){
 BCRYPT_ALG_HANDLE alg=nullptr;
 BCRYPT_HASH_HANDLE hash=nullptr;
 BYTE buf[16384],digest[32];
 bool ok=BCryptOpenAlgorithmProvider(&alg,BCRYPT_SHA256_ALGORITHM,nullptr,0)==0 &&
   BCryptCreateHash(alg,&hash,nullptr,0,nullptr,0,0)==0;
 DWORD n=0;
 while(ok){
  if(!ReadFile(f,buf,sizeof buf,&n,nullptr)){ok=false;break;}
  if(!n)break;
  ok=BCryptHashData(hash,buf,n,0)==0;
 }
 if(ok)ok=BCryptFinishHash(hash,digest,sizeof digest,0)==0;
 if(hash)BCryptDestroyHash(hash);
 if(alg)BCryptCloseAlgorithmProvider(alg,0);
 if(!ok)return false;
 char hex[65]{};
 for(int i=0;i<32;i++)sprintf_s(hex+2*i,3,"%02X",unsigned(digest[i]));
 return strcmp(hex,expected)==0;
}
struct RnHost{
 HMODULE dll=nullptr;
 Effect* e=nullptr;
 bool started=false;
 int channels=0;
 int open(int count){
  if(count!=1 && count!=2)return -1;
  channels=count;
  static const char* digests[]={"7DEBDFC4843461C47B23AC7A736B4663FE581643563AE764CDE395E006004080","B2CD23B388BD95CC7A1A3A084B0BD9873992C54F379EED8935E1DC1C3AD07BFE"};
  HMODULE self=nullptr;
  wchar_t path[2048]{};
  if(!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
      reinterpret_cast<LPCWSTR>(&host),&self))return -2;
  DWORD size=GetModuleFileNameW(self,path,2000);
  if(!size || size>=2000 || !wcsrchr(path,L'\\'))return -2;
  wcsrchr(path,L'\\')[1]=0;
  wcscat_s(path,count==1?L"private\\rnnoise_mono.dll":L"private\\rnnoise_stereo.dll");
  if(GetFileAttributesW(path)&FILE_ATTRIBUTE_REPARSE_POINT)return -2;
  HANDLE file=CreateFileW(path,GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
  if(file==INVALID_HANDLE_VALUE)return -2;
  bool ok=verified(file,digests[count-1]);
  if(ok)dll=LoadLibraryExW(path,nullptr,LOAD_LIBRARY_SEARCH_SYSTEM32);
  CloseHandle(file);
  if(!ok)return -3;
  if(!dll)return -4;
  using Create=Effect*(*)(Dispatch);
  auto entry=reinterpret_cast<Create>(GetProcAddress(dll,"VSTPluginMain"));
  if(!entry)return -4;
  auto plug=entry(host);
  if(!plug || plug->magic!=0x56737450 || !plug->dispatch)return -4;
  e=plug;
  call(0);
  if(e->in!=2 || e->out!=2 || e->params!=3 || !e->set || !e->replace || !(e->flags&16))return -4;
  call(10,0,0,nullptr,48000);
  call(11,0,480);
  e->set(e,0,0.f); // disable the extra VAD cut; keep RNNoise suppression
  call(12,0,1);call(71);
  started=true;
  return count;
 }
 intptr_t call(int op,int i=0,intptr_t n=0,void* ptr=nullptr,float v=0){
  return e->dispatch(e,op,i,n,ptr,v);
 }
 ~RnHost(){
  if(e){if(started){call(72);call(12);}call(1);}
  if(dll)FreeLibrary(dll);
 }
};

// 10 ms packets, with a causal windowed-sinc converter for 44.1 kHz.
// A fixed 48 kHz host keeps both supplied builds at their native frame rate.
#include <memory>
#include <mutex>
struct Convert {
 struct Row{int end;float w[17];};
 Row weights[480]{};
 float past[2][17]{};
 int src=0,dst=0;
 void prepare(int from,int to){
  src=from;dst=to;
  double cutoff=from>to?.89:.96;
  for(int j=0;j<to;j++){
   auto &r=weights[j];
   double u=double(j)*from/to; r.end=int(u);
   double total=0;
   for(int k=0;k<17;k++){
    double d=3.141592653589793*(k-8-(u-r.end));
    double w=(fabs(d)<1e-10?cutoff:sin(d*cutoff)/d)*(.5+.5*cos(d/9));
    r.w[k]=float(w);total+=w;
   }
   for(float &v:r.w)v=float(v/total);
  }
 }
 void run(float input[][480],float output[][480]){
  for(int c=0;c<2;c++){
   for(int j=0;j<dst;j++){
    const auto &r=weights[j];
    float s=0;
    for(int k=0;k<17;k++){
     int i=r.end+k-16;
     s+=r.w[k]*(i<0?past[c][17+i]:input[c][i]);
    }
    output[c][j]=s;
   }
   memcpy(past[c],input[c]+src-17,17*sizeof(float));
  }
 }
};
struct RnStage{
 RnHost host;
 Convert up,down;
 int pos=0,frames=480;
 float packet[2][480]{},output[2][480]{},in48[2][480]{},wet[2][480]{};
 float original[2][960]{};
 int slot=0;
 int init(int sr,int channels){
  if(sr!=44100 && sr!=48000)return -1;
  frames=sr/100;
  if(frames==441){up.prepare(441,480);down.prepare(480,441);}
  return host.open(channels);
 }
 bool sample(double* x){
  for(int c=0;c<2;c++)packet[c][pos]=float(x[host.channels==1?0:c]);
  for(int c=0;c<host.channels;c++)x[c]=output[c][pos];
  if(++pos<frames)return true;
  pos=0;
  if(frames==441)up.run(packet,in48);else memcpy(in48,packet,sizeof packet);
  float *input[2]={in48[0],in48[1]}, *out[2]={wet[0],wet[1]};
  host.e->replace(host.e,input,out,480);
  // Measured delay of the pinned VST builds is two blocks even though latency=0.
  // Align a quiet direct path to preserve weak phonemes.
  for(int c=0;c<2;c++)for(int i=0;i<480;i++){
   float &old=original[c][slot*480+i];
   if(!std::isfinite(wet[c][i]) || fabs(wet[c][i])>32)return false;
   wet[c][i]=.85f*wet[c][i]+.15f*old;
   old=in48[c][i];
  }
  slot^=1;
  if(frames==441)down.run(wet,output);else memcpy(output,wet,sizeof output);
  return true;
 }
};
struct RnControl{
 std::mutex guard;
 std::unique_ptr<RnStage> active;
 std::atomic<int> state{},configuredRate{};
 void configure(bool on,int sr,int nc){
  if(!on && !state.load())return;
  if(on && nc>0 && state.load()==nc && configuredRate.load()==sr)return;
  std::lock_guard<std::mutex> lock(guard);
  if(on && state==nc && active && active->frames*100==sr)return;
  state=0;active.reset();
  if(!on)return;
  auto next=std::make_unique<RnStage>();
  int code=next->init(sr,nc);
  if(code>0)active=std::move(next);
  configuredRate=sr;state=code;
 }
 const char* text()const{
  switch(state.load()){
   case 1:return "RNNoise работает · моно · около 30 мс";
   case 2:return "RNNoise работает · стерео · около 30 мс";
   case -1:return "Обход RNNoise. Выберите моно или стерео, 44,1 или 48 кГц, затем включите заново.";
   case -2:return "Обход RNNoise. Нет файла в private. Проверьте личный комплект.";
   case -3:return "Обход RNNoise. Контрольная сумма DLL не совпала.";
   case -4:return "Обход RNNoise. Не удалось загрузить VST2. Проверьте Visual C++ x64.";
   case -5:return "Обход RNNoise. Изменился формат или получен неверный сигнал. Включите заново.";
   default:return "RNNoise выключен. Для работы нужны личные DLL.";
  }
 }
};
