"""Run regression.py [path/to/0.12/FocusVoice.dll] [speech.wav] with the portable Python."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import localvoice as lv
from localvoice import C,np,params,defaults,baseline,Engine
from scipy.io.wavfile import read
from scipy.signal import resample_poly
native=lv.dll
old=None
if len(sys.argv)>1:
    old=C.CDLL(str(Path(sys.argv[1]).resolve()))
    for fn in ('createVoice','destroyVoice','progress','render','calibrate','rnState'):
        getattr(old,fn).argtypes=getattr(native,fn).argtypes
        getattr(old,fn).restype=getattr(native,fn).restype

def rms(x):return np.sqrt(np.mean(np.square(x.astype(float))))
def db(y,x):return round(float(20*np.log10(max(rms(y),1e-14)/rms(x))),2)
def run(lib,x,p,rn=False,mode='on',chunk=0):
    lv.dll=lib
    e=Engine(rate,1,rn)
    assert lv.dll.rnState(e.handle)==int(rn)
    out=[]
    try:
        for i in range(0,len(x),chunk or len(x)):
            v=defaults.copy()
            if mode=='dry':v[2]=1
            if mode=='off':v[0]=0
            if mode=='flip':v[0]=(i//(rate//3))%2
            if mode=='both':v[1]=1
            if mode=='click':v[3]=65
            out.append(e.run(x[i:i+(chunk or len(x)),None],params(v,p))[:,0])
    finally:
        e.close()
        lv.dll=native
    y=np.concatenate(out)
    assert np.isfinite(y).all()
    return y
for rate in (44100,48000):
    print('Hz',rate)
    t=np.arange(rate*22)/rate
    cal=np.random.default_rng(4).normal(0,.0015,len(t))
    cal[t>=2]+=.15*np.sin(2*np.pi*185*t[t>=2])
    e=Engine(rate,1,False)
    native.calibrate(e.handle,1)
    e.run(cal.astype('f')[:,None],params(defaults))
    arr=(C.c_double*7)()
    assert native.progress(e.handle,arr)==22
    e.close()
    tone=np.sin(t[:rate]*2*np.pi*195).astype('f')
    near=np.tile(tone*.20,2)
    far=near*.1
    motion=np.r_[near,far,near]
    fade=(.02*tone*10**(-np.maximum(t[:rate]-.7,0)*5)).astype('f')
    for p in (baseline,list(arr)):
        print('noise floor',round(p[0],1))
        quiet=tone*10**((p[0]-6)/20)
        phrase=np.r_[near,tone*0,quiet,tone*0,fade,tone*0]
        parts=[(3,3.04),(3.25,3.85),(5.8,5.9),(5.95,6)]
        seg=lambda x,a,b:x[round(rate*a):round(rate*b)]
        for lib in ([old,native] if old else [native]):
            y=run(lib,phrase,p)
            gains=[db(seg(y,a,b),seg(phrase,a,b)) for a,b in parts]
            m=run(lib,motion,p)
            gap=db(seg(m,1,2),seg(m,3,4))
            print('0.12' if lib==old else '0.13','dB onset, sustained, fade, end:',gains,'near/far gap:',gap)
            if lib==native:
                assert min(gains)>-5 and abs(gap)<10
                assert np.array_equal(m,run(lib,motion,p,mode='both'))
                assert np.max(abs(m))<=.8414
            else:previous=m
        if old:
            delta=db(m-previous,previous)
            print('movement waveform delta dB',delta)
            assert abs(gap)<10
        assert np.array_equal(y,run(native,phrase,p,chunk=257))
        for rn in ((False,True) if (Path(__file__).resolve().parent/'private'/'rnnoise_mono.dll').is_file() else (False,)):
            assert np.array_equal(phrase,run(native,phrase,p,rn,'dry',512))
            flipped=run(native,motion,p,rn,'flip',128)
            blocks=flipped[rate//10:].reshape(-1,rate//100)
            assert np.min(np.max(abs(blocks),axis=1))>1e-6
            assert np.array_equal(run(native,phrase,p,rn,'click'),run(native,phrase,p,rn,'click',256))
            if len(sys.argv)>2:
                sr,x=read(sys.argv[2])
                speech=resample_poly(x.astype('f'),rate,sr)
                speech=(speech*(10**((p[0]-3)/20)/rms(speech))).astype('f')
                q=np.r_[tone*0,speech,tone*0]
                results=[]
                for lib in ([old,native] if old else [native]):
                    w=run(lib,q,p,rn,chunk=512)
                    results.append(db(w,q))
                print('quiet TTS gain dB RNNoise',rn,results)
                assert results[-1]>-3
    print('A/B, switch, clicks, RNNoise, buffer continuity, leveling OK')


    # Syllable contrasts every 100 ms. Measure in the centre of each plateau.
    env=np.tile(np.repeat([.5,1.],rate//10),15)
    for amplitude in [.035,.13,.32,.72]:
        syllables=(np.tile(tone,3)*env*amplitude).astype('f')
        def contrast(y):
            levels=np.sqrt(np.mean(y.reshape(30,-1)[10:,rate//40:rate*8//100]**2,axis=1))
            return db(levels[1::2],levels[::2])
        rows=[]
        for lib in ([old,native] if old else [native]):
            y=run(lib,syllables,baseline)
            rows.append((contrast(y),db(y,syllables)))
            assert np.max(abs(y))<.842
        print('syllable peak',amplitude,'contrast and gain dB',rows)
        assert rows[-1][0]>4.5
    for i in range(6):
        e=Engine(rate,1,False)
        v=defaults.copy()
        v[:2]=[int(i==0),int(i!=0)]
        a=params(v,baseline,i)
        x=(np.tile(tone,2)*.34).astype('f')
        y=e.run(x[:,None],a)
        assert np.isfinite(y).all() and rms(y)>0
        e.close()
    if old:
        # Loud input with distance disabled isolates the one compressor.
        for lib in (old,native):
            lv.dll=lib
            v=defaults.copy()
            e=Engine(rate,1,False)
            y=e.run((tone*.7)[:,None],params(v,[-65,0,0,0,-7,0,0]))
            v[5]=0
            e.close()
            e=Engine(rate,1,False)
            ref=e.run((tone*.7)[:,None],params(v,[-65,0,0,0,-7,0,0]))
            print('compressor attenuation at high reference dB',db(y[rate//2:],ref[rate//2:]))
            e.close()
            lv.dll=native
    # Continuous non-zero signal, no latency-changing stages.
    e=Engine(rate,1,False)
    outputs=[]
    for i in [0,1,2,3,4,5,0]*3:
        v=defaults.copy()
        v[:2]=[int(i==0),int(i!=0)]
        outputs.append(e.run((tone[:rate//5]*.18)[:,None],params(v,baseline,i))[:,0])
    e.close()
    switched=np.concatenate(outputs)
    maxstep=np.max(np.abs(np.diff(switched)))
    assert maxstep<.015 and min(np.std(switched.reshape(-1,rate//100),axis=1))>.04
    print('21 switches max sample step',round(float(maxstep),5))
    if len(sys.argv)>2:
        sr,x=read(sys.argv[2])
        speech=resample_poly(x.astype('f'),rate,sr)
        for level in (-36,-25,-17):
            q=(speech*min(.94/max(abs(speech)),10**(level/20)/rms(speech))).astype('f')
            def spread(z):
                n=rate//100
                dbs=20*np.log10(np.maximum(np.std(z[:len(z)//n*n].reshape(-1,n),axis=1),1e-8))
                return dbs
            active=spread(q)>20*np.log10(rms(q))-16
            rows=[]
            for lib in ([old,native] if old else [native]):
                y=run(lib,q,baseline)
                f=spread(y)[active]
                rows.append((round(float(np.percentile(f,90)-np.percentile(f,10)),2),db(y,q)))
                assert np.isfinite(y).all() and max(abs(y))<.842
            print('TTS input dB',db(q,np.ones(1)),'active P90-P10 dB, gain dB',rows)
