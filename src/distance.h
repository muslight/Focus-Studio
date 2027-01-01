// SPDX-License-Identifier: GPL-2.0-or-later
// Phrase-level gain stage, separate from the downstream peak compressor.
// Estimate the same 75th percentile used by the per-source calibration.
struct Distance {
 double energy=0,desired=1,scale=1,previous=-100;
 double recent[34]{};
 int pos=0,frames=0,quiet=0,falling=0;
 void measure(double level,double background,double reference){
  double floor=max(-76.,background+7);
  recent[pos]=level;
  pos=(pos+1)%34;
  double sorted[34];
  int n=0;
  for(double x:recent)if(x<0 && x>floor)sorted[n++]=x;
  falling=level<previous-.45?min(20,falling+1):0;
  previous=level;
  if(level<=floor){
   quiet=min(100,quiet+1);
   // Release attenuation promptly after a loud phrase. Hold a boost across
   // consonants, then ease back to unity instead of cutting the tail.
   if(quiet>=3 && desired<1.)desired=1.;
   if(quiet==10){for(auto &x:recent)x=0;}
   if(quiet>=18)desired=1.;
   return;
  }
  quiet=0;
  if(n<3)return;
  sort(sorted,sorted+n);
  double typical=sorted[(n*3)/4]; if(n<15)typical=max(typical,sorted[n-1]-1.5);
  // Do not chase individual syllables. Leave a 3 dB zone around the reference.
  double diff=reference-typical;
  double correction=copysign(max(0.,abs(diff)-3.)*.84,diff);
  double confidence=clamp((typical-background-8.)/10.,0.,1.);
  if(correction>0){
   if(n<5 || falling>=3 || level<typical-14){
    // A declining envelope alone is not evidence that the speaker moved closer.
    return;
   }
   correction*=confidence;
  }
  desired=gain(clamp(correction,-11.,12.));
 }
 double process(double x,int sr,double background,double reference,double slew){
  energy+=x*x;
  if(++frames>=sr/100){
   measure(min(-.001,db(energy/frames)),background,reference);
   frames=0;energy=0;
  }
  double speed=desired<scale?(quiet>=18?.65:2.1):1.;
  scale+=(desired-scale)*speed*slew;
  return scale;
 }
};


