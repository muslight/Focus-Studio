// SPDX-License-Identifier: GPL-2.0-or-later
// Stereo VST2 wrapper for hosts accepting audio effects. No I/O on the audio thread.
struct Direct {
 Effect e{};
 void* reserved[10]{};
 Voice* v=nullptr;
 int rate=48000,source=0;
 double p[26]={1,0,0,0,1,1,1,0,0,0,0,0,0,-14,3,6,122,-1,-65,0,0,0,-19,0,-100,0};
 ~Direct(){destroyVoice(v);}
 void prepare(){
  destroyVoice(v);v=nullptr;
  double cfg[35]{};
  wchar_t file[32768];
  DWORD len=GetEnvironmentVariableW(L"LOCALAPPDATA",file,32768);
  bool ok=false;
  if(len && len<32700){
   wcscat_s(file,L"\\Focus Studio\\Direct-v1.bin");
   HANDLE f=CreateFileW(file,GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
   if(f!=INVALID_HANDLE_VALUE){
    DWORD n=0;ok=ReadFile(f,cfg,sizeof cfg,&n,nullptr)&&n==sizeof cfg&&cfg[0]==1301;
    CloseHandle(f);
   }
  }
  for(int i=1;i<35;i++)if(!isfinite(cfg[i])||abs(cfg[i])>1000)ok=false;
  if(!ok){memset(cfg,0,sizeof cfg);source=0;}
  if(ok){
   double lo[]={0,0,0,0,0,0,0,0,0,0,-9,-9,-9,-40,1,1,30,-12,-90,-18,-10,-10,-75,0,-100,0};
   double hi[]={1,1,0,100,1,1,1,1,1,1,9,9,9,0,10,100,800,0,-20,18,10,10,0,130,30,1};
   for(int i=0;i<26;i++)p[i]=clamp(cfg[9+i],lo[i],hi[i]);
   source=clamp(int(cfg[1]),0,3);
  }
  bool nr=ok?cfg[2]!=0:true;
  v=createVoice(rate,source?1:2,nr);
  if(!v)return;
  rnSetMix(v,ok?int(cfg[3]):100,int(cfg[4]));
  rnSetVad(v,int(cfg[5]),int(cfg[6]),int(cfg[7]),int(cfg[8]));
  e.latency=rate*(int(p[3]>0)*11+(nr?20+(cfg[5]&&cfg[3]?10*clamp(int(cfg[8]),0,50):0):0))/1000;
 }
 static void run(Effect* e,float** x,float** y,int n){
  auto& a=*static_cast<Direct*>(e->object);
  if(!x||!y||!x[0]||!y[0]||!y[1]||n<=0)return;
  auto l=x[0],r=x[1]?x[1]:l;
  if(a.source){
   for(int i=0;i<n;i++)y[0][i]=a.source==1?l[i]:a.source==2?r[i]:.5f*(l[i]+r[i]);
  }else{
   memmove(y[0],l,n*sizeof(float));memmove(y[1],r,n*sizeof(float));
  }
  if(a.v)render(a.v,y[0],a.source?nullptr:y[1],n,a.p);
  if(a.source)memmove(y[1],y[0],n*sizeof(float));
 }
 static intptr_t call(Effect* e,int op,int,intptr_t n,void* ptr,float f){
  auto a=static_cast<Direct*>(e->object);
  switch(op){
   case 0:return 1;
   case 1:delete a;return 1;
   case 5:if(ptr)strcpy_s((char*)ptr,24,"Focus");return 1;
   case 10:a->rate=f==44100?44100:f==48000?48000:0;a->prepare();return 1;
   case 12:if(n)a->prepare();return 1;
   case 35:return 1;
   case 45:case 47:case 48:if(ptr)strcpy_s((char*)ptr,32,"Focus Studio");return 1;
   case 49:return 13;
   case 58:return 2400;
  }
  return 0;
 }
};
API Effect* VSTPluginMain(Dispatch hostCallback){
 if(!hostCallback)return nullptr;
 auto d=new(nothrow) Direct();
 if(!d)return nullptr;
 auto& e=d->e;
 e.object=d;e.magic=0x56737450;e.dispatch=Direct::call;e.replace=Direct::run;
 e.legacy=reinterpret_cast<void*>(Direct::run);
 e.set=[](Effect*,int,float){};e.get=[](Effect*,int){return 0.f;};
 e.programs=1;e.in=e.out=2;e.flags=16;e.id=0x46635331;e.version=13;
 d->prepare();return &e;
}
