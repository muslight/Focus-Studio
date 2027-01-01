// SPDX-License-Identifier: GPL-2.0-or-later
struct Audio {float* data[2]; unsigned frames;};
#include "rn.h"
#include <atomic>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include "declick.h"
#include "loud.h"
using namespace std;
double db(double energy){return 10*log10(max(energy,1e-10));}
double gain(double d){return pow(10.,d/20);}
double bound(double v,double lo,double hi){return isfinite(v)?clamp(v,lo,hi):0;}
#include "distance.h"
#include "studiofx.h"
struct Channel {double dc=0,bass=0,body=0,z1=0,z2=0;};
struct Voice {
 int sr=0,nc=0;
 RnControl rn;
 unique_ptr<Loud> loud;
 StudioFX studio;
 atomic<bool> loudReady{false};

 Declick dc;
 atomic<bool> eqOn{true},compOn{true},limOn{true},eqHand{},compHand{},limHand{};
 atomic<double> bass{},mid{},treble{},threshold{-14},ratioSet{3},attack{6},release{122},ceiling{-1};
 double calDC[8]{},calL[8]{},calM[8]{};
 int skip=0;
 Distance adapt;
 atomic<double> refLevel{-19},snr{},peakIn{};
 int histogram[101]{},clips=0;
 double maxIn=0;


 atomic<bool> distance{};
 atomic<int> clicks{};
 atomic<bool> warm{};
 bool wasOn=false;
 atomic<bool> dry{},ready{};
 atomic<double> noise{-65},trim{},low{},high{};
 atomic<int> status{-1},command{};
 // Audio-thread state. Pending measurements are published by status.store(22).
 double result[7]{},bg=0,speech=0,bands[3]{},sum=0,en[3]{};
 int rate=0,frames=0,windows=0,active=0;
 bool measuring=false;
 Channel ch[8]{};
 double env=0,comp=1,limit=1;
 double L=1,M=1,H=1,HP=0,level=1,presence=0,blend=0;
 bool first=true;
 atomic<double> reduction{};
 double bell=0;
 void announce(int n){status=n;}
 void window(){
  double e=sum/frames;
  if(windows<200)bg+=e/200;
  else if(e>max(1e-8,bg*6.31)){
   histogram[clamp(int(round(db(e)))+100,0,100)]++;
   speech+=e; active++;
   for(int i=0;i<3;i++)bands[i]+=en[i]/frames;
  }
  frames=0;sum=0;for(auto &x:en)x=0;
  if(++windows%100)return;
  if(windows<2200){announce(windows/100);return;}
  measuring=false;
  if(clips>max(3,rate/2000)){announce(-4);return;}
  if(maxIn<.001){announce(-5);return;}
  if(active<300 && db(bg)>-42){announce(-3);return;}
  if(active<300){announce(-2);return;}
  double level=db(speech/active);
  if(level-db(bg)<11){announce(-3);return;}
  int count=0;
  for(int k=0;k<=100;k++){
   count+=histogram[k];
   if(count*4>=active*3){result[4]=clamp(double(k-100),-75.,-.01);break;}
  }
  result[5]=level-db(bg);
  result[6]=db(maxIn*maxIn);
  result[0]=clamp(db(bg),-90.,-20.);
  result[1]=clamp(-19-level,-18.,18.);
  result[2]=clamp((-3-(db(bands[0])-db(bands[1])))*.4,-5.,4.);
  result[3]=clamp((-10-(db(bands[2])-db(bands[1])))*.4,-4.,5.);
  announce(22);
 }
 Audio* process(Audio* a){
  unique_lock<mutex> lock(rn.guard,try_to_lock);
  auto stage=lock.owns_lock() && rn.state>0?rn.active.get():nullptr;
  if(stage && (stage->frames*100!=sr || stage->host.channels!=nc)){
   stage=nullptr;rn.state=-5;announce(status.load());
  }
  if(stage){
   int settings=rn.manual.load(std::memory_order_relaxed);
   stage->vad=rn.vad.load();stage->mix=settings&255;stage->protection=settings>>8;
  }
  int cmd=command.exchange(0);
  if(cmd==2){measuring=false;announce(-1);}
  if(cmd==1 || (rate!=sr && measuring)){
   maxIn=0;clips=0;
   for(auto &x:histogram)x=0;
   for(auto &x:calDC)x=0;
   for(auto &x:calL)x=0;
   for(auto &x:calM)x=0;
   measuring=true;windows=frames=active=0;sum=bg=speech=0;
   for(auto &x:bands)x=0;
   for(auto &x:en)x=0;
  }
  double strength=clicks.load()*.01;
  if(strength>0 && (!wasOn || sr!=rate)){dc.reset(sr); skip=11*dc.length;}
  if(strength==0)skip=0;
  bool preset=warm;
  bool leveling=preset || distance.load();
  double reference=refLevel.load();
  if(!leveling)adapt=Distance{};
  wasOn=strength>0;
  rate=sr;
  auto pole=[this](double f){return 1-exp(-6.283185307*f/sr);};
  bool style=preset,eq=eqOn,cm=compOn,lm=limOn;
  bool eManual=eqHand,cManual=compHand,lManual=limHand;
  bool tone=style&&eq&&!eManual;
  double hp=pole(tone?88:75),lp=pole(250),mp=pole(3200),calHp=pole(75);
  double keep=pole(390),slew=pole(.92),bgLevel=noise,makeup=trim;
  double lg=eq?gain(eManual?bass.load():(tone?min(3.,low.load()+1.5):low.load())):1;
  double mg=eq?gain(eManual?mid.load():(tone?.45:0)):1;
  double hg=eq?gain(eManual?treble.load():high.load()-(tone?2.45:0)):1;
  double g=gain(makeup-(tone?.55:0));
  // One RMS detector followed by one attack/release envelope.
  double detect=pole(14),rel=pole(2.2),fade=pole(10);
  double ca=1-exp(-1000/(sr*(cManual?attack.load():22.)));
  double cr=1-exp(-1000/(sr*(cManual?release.load():155.)));
  double th=gain(cManual?threshold.load():-11.);
  double exponent=1-1/(cManual?ratioSet.load():1.38);
  double cap=lManual?gain(ceiling):(style?.841395:.89125);
  // Fixed-frequency peaking filter for the podcast preset (2.8 kHz, Q 0.85).
  double w=6.283185307*2800/sr,A=gain(.8),alpha=sin(w)/1.7,a0=1+alpha/A;
  double b0=(1+alpha*A)/a0,b1=-2*cos(w)/a0,b2=(1-alpha*A)/a0,a2=(1-alpha/A)/a0;
  if(first){L=lg*g;M=mg*g;H=hg*g;HP=hp;presence=bell;blend=cm;first=false;}
  double worst=1.;
  bool bypass=dry;
  for(unsigned j=0;j<a->frames;j++){
   double y[8]{},peak=0,raw=0,b[3]{};
   double input[8]{};
   for(int i=0;i<nc;i++)if(a->data[i])input[i]=bound(a->data[i][j],-16,16);
   if(measuring){
    double inputPeak=0;
    for(int i=0;i<nc;i++)inputPeak=max(inputPeak,abs(input[i]));
    maxIn=max(maxIn,inputPeak);
    if(inputPeak>=.995)clips++;
   }
   if(wasOn)dc.process(input,nc,strength,keep);
   if(skip>0){
    --skip;
    if(!bypass)for(int i=0;i<nc;i++)if(a->data[i])a->data[i][j]=0;
    continue;
   }
   if(measuring){
    double measure=0;
    for(int i=0;i<nc;i++){
     double x=input[i];calDC[i]+=calHp*(x-calDC[i]);x-=calDC[i];
     calL[i]+=lp*(x-calL[i]);calM[i]+=mp*(x-calM[i]);
     double l=calL[i],m=calM[i]-l,h=x-calM[i];
     measure=max(measure,abs(x));
     b[0]=max(b[0],l*l);b[1]=max(b[1],m*m);b[2]=max(b[2],h*h);
    }
    sum+=measure*measure;
    for(int k=0;k<3;k++)en[k]+=b[k];
   }
   if(measuring && ++frames>=sr/100)window();
   if(stage && !stage->sample(input)){
    stage=nullptr;rn.state=-5;announce(status.load());
   }
   L+=fade*(lg*g-L);M+=fade*(mg*g-M);H+=fade*(hg*g-H);
   HP+=fade*(hp-HP);presence+=fade*(bell-presence);blend+=fade*(double(cm)-blend);
   for(int i=0;i<nc;i++)if(a->data[i]){
    auto &c=ch[i]; double x=input[i];
    c.dc+=HP*(x-c.dc); x-=c.dc;
    c.bass+=lp*(x-c.bass);c.body+=mp*(x-c.body);
    double l=c.bass,m=c.body-l,h=x-c.body;
    raw=max(raw,abs(x));
    double base=l*L+m*M+h*H;
    double shaped=b0*base+c.z1;
    c.z1=b1*(base-shaped)+c.z2;c.z2=b2*base-a2*shaped;
    y[i]=studio.equalize(base+presence*(shaped-base),i);
    peak=max(peak,abs(y[i]));
   }
   double levelGain=leveling?adapt.process(raw,sr,bgLevel,reference,slew):1;
   level+=fade*(levelGain-level);
   double detected=peak*level;
   env+=(detected*detected-env)*detect;
   // Calibration noise is a confidence estimate for distance only.
   // Never gate the audio or multiply the RNNoise residual by an expander.
   double p=sqrt(env);
   double ratio=p>th?pow(th/p,exponent):1;
   comp+=(ratio-comp)*(ratio<comp?ca:cr);
   double compression=studio.mb?1.:1+blend*(comp-1);
   worst=min(worst,compression);
   double amp=compression*level;
   limit=min(limit+rel*(1-limit),lm&&!studio.mb?cap/max(peak*amp,1e-12):1.);
   if(studio.mb||studio.hard){
    for(int i=0;i<nc;i++)y[i]*=amp;
    if(studio.mb)studio.compress(y,nc);
    if(studio.hard)studio.limiter.run(y,nc);
    if(studio.mb&&lm){
     double pk=0;for(int i=0;i<nc;i++)pk=max(pk,abs(y[i]));
     limit=min(limit,cap/max(pk,1e-12));
    }
    if(!bypass)for(int i=0;i<nc;i++)a->data[i][j]=float(y[i]*(lm?limit:1));
   }else if(!bypass)for(int i=0;i<nc;i++)if(a->data[i])a->data[i][j]=float(y[i]*amp*limit);
  }
  studio.publish();
  rn.stats.store(stage?stage->stats:0);
  reduction=bypass?0.:-20*log10(max(worst,1e-8));
  return a;
 }
};
#define API extern "C" __declspec(dllexport)
API Voice* createVoice(int rate,int channels,int rn){
 if((rate!=48000 && rate!=44100)||(channels!=1 && channels!=2))return nullptr;
 try{
  auto v=make_unique<Voice>();
  v->sr=rate;v->nc=channels;
  v->rn.configure(rn!=0,rate,channels);
  return v.release();
 }catch(...){return nullptr;}
}
API double reduction(Voice* v){return v->reduction.load();}
API int attachLoud(Voice* v,const wchar_t* path){
 try{
  auto plug=make_unique<Loud>();
  if(!plug->open(path,v->sr))return 0;
  plug->start();
  v->loud=move(plug);v->loudReady=true;return 1;
 }catch(...){return 0;}
}
API void destroyVoice(Voice* v){delete v;}
API const char* rnText(Voice* v){return v->rn.text();}
API void rnSetMix(Voice* v,int amount,int speech){
 if(v)v->rn.manual.store(clamp(amount,0,100)|(clamp(speech,0,100)<<8),std::memory_order_relaxed);
}
API void rnSetVad(Voice* v,int enabled,int t,int hold,int pre){
 if(v)v->rn.vad.store(enabled?(1<<24)|(clamp(t,0,100)<<16)|(clamp(hold,0,100)<<8)|clamp(pre,0,50):0);
}
API int rnVadStats(Voice* v){return v->rn.stats.load();}
API int rnState(Voice* v){return v->rn.state;}
API void calibrate(Voice* v,int cmd){v->status=cmd==1?0:-1;v->command=cmd;}
API int progress(Voice* v,double* values){
 int n=v->status;
 if(n==22)copy_n(v->result,7,values);
 return n;
}
// Single audio writer. Parameters arrive as an immutable block from Tk.
API void renderStudio(Voice* v,float* left,float* right,unsigned n,const double* p,const double* fx){
 bool external=(!fx||fx[3]!=0)&&v->loudReady.load();
 auto &s=v->studio;s.set(fx,v->sr,external);

 v->warm=p[0]!=0;v->distance=p[1]!=0;v->dry=p[2]!=0;v->clicks=int(p[3]);
 v->eqOn=!s.eq&&p[4]!=0;v->compOn=!s.mb&&p[5]!=0;v->limOn=!external&&!s.hard&&p[6]!=0;
 v->eqHand=p[7]!=0;v->compHand=p[8]!=0;v->limHand=p[9]!=0;
 v->bass=p[10];v->mid=p[11];v->treble=p[12];v->threshold=p[13];
 v->ratioSet=p[14];v->attack=p[15];v->release=p[16];v->ceiling=p[17];
 v->noise=p[18];v->trim=p[19];v->low=p[20];v->high=p[21];v->refLevel=p[22];
 v->bell=s.eq?0:p[25];
 Audio a{{left,right},n};
 v->process(&a);
 if(external&&!v->dry)v->loud->process(&a,v->nc,-3,-1);
}

// All editor calls run on the Windows message thread. The live instance is
// also the instance processing samples, with no second limiter in the graph.
API int loudOpen(Voice* v,HWND parent){return v->loud && v->loud->openEditor(parent);}
API void loudClose(Voice* v){if(v->loud)v->loud->closeEditor();}
API int loudSize(Voice* v,int* dims){return v->loud && v->loud->size(dims);}
API void loudSet(Voice* v,int i,double value){
 if(!v->loud || i<0 || i>=5)return;
 auto& l=*v->loud;Loud::current=l.sr;
 if(!l.managed)l.managed=true;
 l.e->set(l.e,i,float(bound(value,0.,1.)));
}
API double loudGet(Voice* v,int i){
 if(!v->loud || i<0 || i>=5)return 0;
 auto& l=*v->loud;Loud::current=l.sr;
 return bound(l.e->get(l.e,i),0.,1.);
}


API void render(Voice* v,float* left,float* right,unsigned n,const double* p){renderStudio(v,left,right,n,p,nullptr);}
API void fxStats(Voice* v,double* out){
 for(int i=0;i<4;i++){out[i]=v->studio.gr[i];out[4+i]=v->studio.meters[i];}
 out[8]=v->studio.limitGR;
}
API void eqCoeffs(int kind,double f,double gainDB,double q,int sr,double* out){
 Section a;a.set(kind,f,gainDB,q,sr);
 out[0]=a.b0;out[1]=a.b1;out[2]=a.b2;out[3]=a.a1;out[4]=a.a2;
}
#include "direct.h"
