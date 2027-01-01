// Xiph RNNoise built in. VST2 declarations retained for optional LoudMax.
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
#include "rnnoise/include/rnnoise.h"
#include <mutex>
struct RnHost {
 DenoiseState* state[2]{};
 int channels=0;
 int open(int n){
  if(n<1||n>2||rnnoise_get_frame_size()!=480)return -1;
  static std::mutex setup;
  std::lock_guard<std::mutex> serial(setup);
  channels=n;
  for(int c=0;c<n;c++){
   state[c]=rnnoise_create(nullptr);
   if(!state[c])return -4;
   // Initialize shared FFT tables outside the real-time thread.
   float silent[480]{},tmp[480]{};
   rnnoise_process_frame(state[c],tmp,silent);
  }
  return n;
 }
 ~RnHost(){for(auto s:state)if(s)rnnoise_destroy(s);}
};
// 10 ms packets, with a causal windowed-sinc converter for 44.1 kHz.
// Native RNNoise runs at 48 kHz.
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
 float original[2][480]{};
 float current=-1,confidence=0;
 int mix=85,protection=0,vad=0,stats=0;
 float queue[51][2][480]{},env=0;
 bool pass[51]{};
 int write=0,fill=0,delay=-1,hold=0;
 void gate(float speech){
  stats=int(speech*1000+.5f);
  if(!vad || !mix){delay=-1;return;}
  int pre=vad&255;
  if(pre!=delay){delay=pre;fill=write=hold=0;env=0;}
  bool hit=speech>=((vad>>16)&255)*.01f;
  if(hit){
   hold=(vad>>8)&255;
   for(int k=1;k<=pre && k<=fill;k++)pass[(write+51-k)%51]=true;
  }
  pass[write]=hit||hold>0;
  if(!hit && hold>0)--hold;
  for(int c=0;c<host.channels;c++)memcpy(queue[write][c],wet[c],sizeof wet[c]);
  int read=(write+51-pre)%51;
  bool ready=fill>=pre,open=ready && pass[read];
  stats|=4096|(open?1024:0)|(hit?2048:0)|(hold<<16);
  for(int i=0;i<480;i++){
   env=open?std::min(1.f,env+1.f/96):std::max(0.f,env-1.f/240);
   for(int c=0;c<host.channels;c++)wet[c][i]=ready?queue[read][c][i]*env:0.f;
  }
  write=(write+1)%51;if(fill<51)++fill;
 }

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
  float speech=0;
  for(int c=0;c<host.channels;c++){
   float pcm[480];
   for(int i=0;i<480;i++)pcm[i]=32768.f*in48[c][i];
   float detected=rnnoise_process_frame(host.state[c],wet[c],pcm);
   if(std::isfinite(detected)&&detected>speech)speech=detected;
  }
  // Linked control: reduce suppression only during likely speech. No gate.
  confidence+=(speech-confidence)*(speech>confidence?.48f:.055f);
  float target=(mix/100.f)*(1.f-.6f*(protection/100.f)*confidence);
  if(current<0)current=target;
  float next=current+.35f*(target-current);
  if(fabs(target-next)<.0001f)next=target;
  for(int c=0;c<host.channels;c++){
   for(int i=0;i<480;i++){
    float y=wet[c][i]/32768.f;
    if(!std::isfinite(y)||fabs(y)>32)return false;
    // One hop of analysis delay. Retain weak consonants without a VAD gate.
    float a=current+(next-current)*((i+1)/480.f);
    wet[c][i]=a*y+(a==.85f?.15f:1.f-a)*original[c][i];
    original[c][i]=in48[c][i];
   }
  }
  current=next;gate(speech);
  if(host.channels==1)memcpy(wet[1],wet[0],sizeof wet[0]);
  if(frames==441)down.run(wet,output);else memcpy(output,wet,sizeof output);
  return true;
 }
};
struct RnControl{
 std::atomic<int> manual{85},vad{0},stats{0};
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
   case 1:return "RNNoise работает · моно · встроен · около 20 мс";
   case 2:return "RNNoise работает · стерео · встроен · около 20 мс";
   case -1:return "Обход RNNoise. Выберите моно или стерео, 44,1 или 48 кГц, затем включите заново.";
   case -4:return "RNNoise • не удалось создать встроенный фильтр.";
   case -5:return "Обход RNNoise. Изменился формат или получен неверный сигнал. Включите заново.";
   default:return "Встроенный RNNoise выключен.";
  }
 }
};
