import sys,ctypes as C
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent.resolve()))
from localvoice import *
def check(rate,nc):
    n=rate*3
    t=np.arange(n)/rate
    sig=np.random.default_rng(42).normal(0,.0004,n)
    sig[rate:2*rate]+=.065*np.sin(2*np.pi*180*t[:rate])
    x=np.repeat(sig.astype('f')[:,None],nc,axis=1)
    def run(mix,protect=0):
        e=Engine(rate,nc,True)
        y=[]
        if mix is not None:dll.rnSetMix(e.handle,mix,protect)
        for i in range(0,n,257):
            if mix==-1:dll.rnSetMix(e.handle,(i//257)%101,50)
            y.append(e.run(x[i:i+257],params(defaults)))
        e.close()
        z=np.concatenate(y)
        assert np.isfinite(z).all() and np.max(np.abs(z))<1
        if nc==2:assert np.array_equal(z[:,0],z[:,1])
        return z[:,0]
    a,b,c,d=[run(m) for m in [0,50,85,100]]
    assert np.array_equal(run(None),c)
    assert np.array_equal(run(120),d)
    assert np.array_equal(run(-20),a)
    rms=[s[:rate].std() for s in (a,b,c,d)]
    assert rms[0]>rms[1]>rms[2]>rms[3]
    assert np.max(abs(run(85,100)-c))>1.e-5
    run(-1)
    print(rate,nc,'dB at 0/50/85/100',np.round(20*np.log10(np.array(rms)/rms[0]),2))
for r in (44100,48000):
 for ch in (1,2):check(r,ch)
