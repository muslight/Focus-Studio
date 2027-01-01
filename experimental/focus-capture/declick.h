// SPDX-License-Identifier: GPL-2.0-or-later
// One millisecond frames, linked across channels. A candidate transient
// needs a sharp onset AND a return to the local high-frequency floor.
// The 11-frame delay lets us examine the tail before touching the attack.
struct Declick {
 static constexpr int count=32;
 struct Frame {float x[8][192]; double edge,energy,mask;};
 Frame ring[count]{};
 double prev[8]{},diff[8]{},bass[8]{};
 int pos=0,offset=0,length=0;
 Frame& at(int n){return ring[(pos+n+count)%count];}
 void reset(int sr){
  length=std::min(192,(sr+500)/1000);
  pos=offset=0;
  for(auto &f:ring)f=Frame{};
  for(int i=0;i<8;i++)prev[i]=diff[i]=bass[i]=0;
 }
 void detect(double strength){
  auto &hit=at(-8);
  double left=0,right=0;
  for(int k=0;k<4;k++){
   left+=at(-15+k).edge*.25;
   right+=at(-3+k).edge*.25;
  }
  double baseline=std::max(left,right)+length*1e-8;
  // Lower the required contrast gradually. Reject slow low-frequency attacks.
  double contrast=hit.edge/baseline;
  double threshold=28-20*strength;
  if(contrast<=threshold || hit.edge<hit.energy*.00018)return;
  double depth=strength*std::min(1.,(contrast/threshold-1)*.65);
  constexpr double shape[]={0,.65,1,1,1,.85,.58,.32,.12,0};
  for(int k=0;k<10;k++){
   auto &m=at(-10+k).mask;
   m=std::max(m,depth*shape[k]);
  }
 }
 void process(double* samples,int nc,double strength,double pole){
  auto &now=at(0);
  auto &out=at(-11);
  double t=double(offset)/length;
  double depth=out.mask+(at(-10).mask-out.mask)*t*t*(3-2*t);
  double edge=0,energy=0;
  for(int i=0;i<nc;i++){
   double x=samples[i],d=x-prev[i],high=d-diff[i];
   prev[i]=x; diff[i]=d;
   edge=std::max(edge,high*high);
   energy=std::max(energy,x*x);
   now.x[i][offset]=float(x);
   double y=out.x[i][offset];
   bass[i]+=pole*(y-bass[i]);
   // Keep most of the vowel fundamental during a click.
   samples[i]=y-depth*(.98*y-.78*bass[i]);
  }
  now.edge+=edge; now.energy+=energy;
  if(++offset==length){
   detect(strength);
   offset=0; pos=(pos+1)%count;
   auto &next=at(0);next.edge=next.energy=next.mask=0;
  }
 }
};
