import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent.resolve()))
from localvoice import *
for rate in (44100,48000):
 for nc in (1,2):
  t=np.arange(rate*6)/rate
  a=np.random.default_rng(42).normal(0,.002,(nc,len(t))).T.copy().astype('f')
  a[4*rate:5*rate,0]+=.09*np.sin(2*np.pi*182*t[:rate])
  if nc==2:a[:,1]=0
  def run(rn):
   eng=Engine(rate,nc,rn)
   assert dll.rnState(eng.handle)==(nc if rn else 0)
   v=defaults.copy();v[0]=0
   y=np.concatenate([eng.run(a[i:i+127],params(v)) for i in range(0,len(a),127)])
   eng.close()
   assert np.isfinite(y).all()
   if nc==2:assert np.max(np.abs(y[:,1]))<1e-7
   return y[:,0]
  dry,wet=run(False),run(True)
  sl=slice(rate*3,rate*4)
  gain=20*np.log10(wet[sl].std()/dry[sl].std())
  print(rate,nc,'Noise change dB',round(float(gain),2),'tone RMS',round(float(wet[4*rate:5*rate].std()),4))
  assert gain<-4 and wet[4*rate:5*rate].std()>.004


