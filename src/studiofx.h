// Focus Studio. Optional processors, configured once per block, no callback allocations.
struct Section {
 double b0=1,b1=0,b2=0,a1=0,a2=0,z[2][2]{};
 void set(int kind,double f,double d,double q,int sr){
  double w=6.283185307179586*clamp(f,15.,sr*.47)/sr,c=cos(w),s=sin(w),A=gain(d*.5);
  double alpha=s/(2*clamp(q,.15,18.)),a=1;
  if(kind==0||kind==8){
   double sign=kind==0?1.:-1.;
   b0=b2=(1+sign*c)*.5;b1=-2*sign*b0;
   a=1+alpha;a1=-2*c;a2=1-alpha;
  }else if(kind==1||kind==7){
   double sign=kind==1?1.:-1.,u=A+1,v=A-1,t=2*sqrt(A)*alpha;
   b0=A*(u-sign*v*c+t);b1=2*A*(sign*v-u*c);b2=A*(u-sign*v*c-t);
   a=u+sign*v*c+t;a1=-2*(sign*v+u*c);a2=u+sign*v*c-t;
  }else{
   b0=1+alpha*A;b1=-2*c;b2=1-alpha*A;a=1+alpha/A;a1=-2*c;a2=1-alpha/A;
  }
  b0/=a;b1/=a;b2/=a;a1/=a;a2/=a;
 }
 double run(double x,int i){
  double y=x*b0+z[i][0];
  z[i][0]=x*b1-a1*y+z[i][1];z[i][1]=x*b2-a2*y;return y;
 }
};
struct Band {
 double th=1,mg=1,power=0,att=0,rel=0,env=0,ratio=1;
 bool bypass=false,solo=false;
 void set(const double* p,int sr){
  th=gain(p[0]);mg=gain(p[1]);power=1-1/p[2];
  att=1-exp(-1000/(sr*p[3]));rel=1-exp(-1000/(sr*p[4]));
  bypass=p[5]!=0;solo=p[6]!=0;
 }
 double calc(double peak,bool any){
  env+=(peak-env)*(peak>env?att:rel);
  ratio=(!bypass&&env>th)?pow(th/env,power):1;
  return any&&!solo?0:bypass?1:mg*ratio;
 }
};
struct PeakGuard {
 double delay[2][1024]{},hist[2][4]{},amp[2]{1,1};
 int pos=0,hold[2]{},look=0;double cap=1,boost=1,release=0;
 bool link=true,isp=false;
 void set(const double* p,int sr){
  cap=gain(p[0]);boost=gain(p[1]);look=min(1023,int(round(sr*.001*p[2])));
  release=1-exp(-1000/(sr*p[3]));link=p[4]!=0;isp=p[5]!=0;
 }
 void run(double* x,int nc){
  double pk[2]{};
  for(int c=0;c<nc;c++){
   auto h=hist[c];h[0]=h[1];h[1]=h[2];h[2]=h[3];h[3]=x[c]*boost;
   pk[c]=abs(h[3]);
   if(isp)for(double t:{.25,.5,.75}){
    double p=h[1]+.5*t*((h[2]-h[0])+t*((2*h[0]-5*h[1]+4*h[2]-h[3])+t*(3*(h[1]-h[2])+h[3]-h[0])));
    pk[c]=max(pk[c],abs(p));
   }
   delay[c][pos]=h[3];
  }
  if(link)pk[0]=pk[1]=max(pk[0],pk[1]);
  for(int c=0;c<nc;c++){
   double want=min(1.,cap/max(1e-12,pk[c]));
   if(want<amp[c]){amp[c]=want;hold[c]=look+2;}
   else if(hold[c]>0)--hold[c];
   else amp[c]+=release*(want-amp[c]);
   x[c]=clamp(delay[c][(pos+1024-look)%1024]*amp[c],-cap,cap);
  }
  pos=(pos+1)%1024;
 }
};
struct StudioFX {
 bool eq=false,mb=false,hard=false,enabled[9]{},any=false;
 double inputGain=1,outputGain=1,pole[3]{},memory[2][3]{};
 Section filters[9],extra[2];
 bool steep[2]{};
 Band band[4];
 PeakGuard limiter;
 atomic<double> gr[4]{},meters[4]{},limitGR{};
 void set(const double* p,int sr,bool external){
  if(hard&&(!p||!p[2]||external))limiter=PeakGuard{};
  if(eq&&(!p||!p[0])){for(auto &f:filters)f=Section{};for(auto &f:extra)f=Section{};}
  if(mb&&(!p||!p[1])){for(auto &row:memory)for(auto &x:row)x=0;for(auto &b:band)b=Band{};}
  eq=p&&p[0];mb=p&&p[1];hard=p&&p[2]&&!external;
  if(!p)return;
  inputGain=gain(p[4]);
  for(int i=0;i<9;i++){
   auto r=p+5+4*i;
   if(!r[0]&&enabled[i]){filters[i]=Section{};if(i==0||i==8)extra[i/8]=Section{};}
   enabled[i]=r[0]!=0;
   if(!enabled[i])continue;
   if(i==0||i==8){
    int j=i/8;steep[j]=r[3]>1;
    filters[i].set(i,r[1],0,steep[j]?.5411961:.7071068,sr);
    if(steep[j])extra[j].set(i,r[1],0,1.30656296,sr);
   }else filters[i].set(i,r[1],r[2],r[3],sr);
  }
  for(int i=0;i<3;i++){double k=tan(3.141592653589793*p[41+i]/sr);pole[i]=k/(1+k);}
  outputGain=gain(p[44]);any=false;
  for(int j=0;j<4;j++){band[j].set(p+45+7*j,sr);any|=band[j].solo;}
  limiter.set(p+73,sr);
 }
 double equalize(double x,int c){
  if(!eq)return x;
  x*=inputGain;
  for(int i=0;i<9;i++)if(enabled[i]){
   x=filters[i].run(x,c);
   if((i==0||i==8)&&steep[i/8])x=extra[i/8].run(x,c);
  }
  return x;
 }
 void compress(double* x,int nc){
  double bins[2][4]{};
  for(int c=0;c<nc;c++){
   double r=x[c];
   // Complementary splits sum to the original sample at unity.
   for(int i=0;i<3;i++){
    auto &m=memory[c][i];double d=pole[i]*(r-m);
    bins[c][i]=m+d;m+=2*d;r-=bins[c][i];
   }
   bins[c][3]=r;x[c]=0;
  }
  for(int j=0;j<4;j++){
   double pk=max(abs(bins[0][j]),abs(bins[1][j]));
   double a=band[j].calc(pk,any)*outputGain;
   for(int c=0;c<nc;c++)x[c]+=bins[c][j]*a;
  }
 }
 void publish(){
  for(int j=0;j<4;j++){
   gr[j]=mb?-20*log10(max(1e-8,band[j].ratio)):0;
   meters[j]=mb?db(band[j].env*band[j].env):-100;
  }
  limitGR=hard?-20*log10(max(1e-8,min(limiter.amp[0],limiter.amp[1]))):0;
 }
};
