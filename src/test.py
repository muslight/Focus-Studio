from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from localvoice import *
import tempfile,os
def test(rate):
    e=Engine(rate,1,False)
    t=np.arange(rate*22)/rate
    x=np.random.default_rng(42).normal(0,.0004,t.shape)
    x[t>=2]+=.15*np.sin(2*np.pi*185*t[t>=2])
    x=x.astype('f')[:,None]
    def measure(x,n):
        dll.calibrate(e.handle,1)
        e.run(x,params(defaults))
        a=(C.c_double*7)()
        assert dll.progress(e.handle,a)==n
        return list(a)
    p=measure(x,22)
    print(rate,'profile',np.round(p,2))
    measure(x*0,-5)
    measure(np.ones_like(x),-4)
    e.close()
    z=x[rate*2:rate*10].copy()
    z[rate*4:]*=.1
    e=Engine(rate,1,False)
    y=e.run(z,params(defaults,p))
    gap=20*np.log10(y[rate*3:rate*4].std()/y[-rate:].std())
    print('level difference 20 dB ->',round(float(gap),2),'dB')
    # Gain compensation is capped at +13 dB to avoid raising background noise.
    assert abs(gap)<10
    v=defaults.copy()
    v[7:10]=[1,1,1]
    v[10:]=[7,-4,2,-25,2,2,80,-10]
    y=e.run(z*5,params(v,p))
    assert abs(y).max()<.317
    e.close()
    a=np.zeros((rate,1),'f');a[rate//2]=.7
    peaks=[]
    for strength in [0,80]:
        e=Engine(rate,1,False)
        v=defaults.copy();v[3]=strength
        peaks.append(abs(e.run(a,params(v))).max())
        e.close()
    print('click peaks',peaks)
    assert peaks[1]<peaks[0]*.5
    for nc in (1,2):
        e=Engine(rate,nc,True)
        assert dll.rnState(e.handle)==nc,dll.rnText(e.handle).decode()
        a=np.repeat(x[:rate],nc,axis=1)
        y=np.concatenate([e.run(a[i:i+256],params(defaults)) for i in range(0,len(a),256)])
        print('Built-in RNNoise',nc,'noise RMS',a.std(),y.std())
        assert np.isfinite(y).all()
        assert 0<y.std()<a.std()
        v=defaults.copy();v[2]=1
        assert np.array_equal(e.run(a,params(v)),a)
        e.close()

def ui():
    import sounddevice as sd
    sd.query_devices=lambda:[dict(name='FIFINE AM8',default_samplerate=48000,hostapi=0,max_input_channels=2,max_output_channels=0),dict(name='Line 1 (Virtual Audio Cable)',default_samplerate=48000,hostapi=0,max_input_channels=0,max_output_channels=2)]
    sd.query_hostapis=lambda i:dict(name='Windows WASAPI')
    class Fake:
        def __init__(self,**kw):self.__dict__.update(kw)
        def start(self):self.active=True;self.latency=(.01,.01)
        def close(self):self.active=False
    sd.Stream=Fake
    ns=dict(__name__='__main__')
    def check(root):
        root.withdraw()
        v=ns['voice']
        assert not any('камер' in ns['tabs'].tab(t,'text').lower() for t in ns['tabs'].tabs())
        assert v.model.current()==1
        v.inputMode.set('Моно');ns['voice_only']()
        s=ns['stream']
        assert s.device==(0,1)
        v.listen()
        a=np.zeros((48000,1),'f')
        out=np.zeros((48000,2),'f')
        for k in range(22):
            if k==2:a[:,0]=.1*np.sin(np.arange(48000)*.03)
            s.callback(a,out,len(a),None,False)
            v.update()
        assert v.profile and np.array_equal(out[:,0],out[:,1])
        v.v[2].set(1);v.update()
        s.callback(a,out,len(a),None,False)
        assert np.array_equal(a[:,0],out[:,0])
        ns['toggle']()
        v.model.current(0);v.update();assert v.profile is None
        v.model.current(1);v.update();assert v.profile
        v.enabled.set(False)
        ns['toggle']()
        ns['stream'].callback(a,out,len(a),None,False)
        assert np.isfinite(out).all() and out.any()
        ns['toggle']()
        v.enabled.set(True)
        assert v.rn_mix.get()==85 and v.rn_speech.get()==0
        v.show_vad();v.vad_preset(True);assert v.vad_values()==(1,50,20,0)
        v.grace.set(12);v.retro.set(4);v.threshold.set(41)
        v.set_rn(73,51);v.rn.set(True);v.inputMode.set('Стерео');v.outputMode.set('Стерео')
        ns['gain'].set(7);ns['block'].current(2)
        ns['sliders'][3].set(-5)
        for i in range(6):
            v.choose(i)
            v.v[7].set(1);v.v[8].set(1);v.v[9].set(1)
            v.v[10].set(i-4);v.v[14].set(2+i*.5);v.v[17].set(-2-i)
            v.v[3].set(10+i)
            v.update()
            assert v.settings[25]==0 and v.settings[10]==i-4
        v.choose(2)
        v.v[2].set(1)
        ns['finish']()
    def reopen(root):
        root.withdraw()
        v=ns['voice']
        assert v.vad_values()==(1,41,12,4)
        assert (v.rn_mix.get(),v.rn_speech.get())==(73,51)
        assert v.index==2 and v.rn.get() and v.inputMode.get()=='Стерео' and v.outputMode.get()=='Стерео' and not v.v[2].get()
        assert v.profile and v.model.current()==1
        assert ns['stream'] is None and ns['gain'].get()==7
        assert ns['block'].current()==2 and ns['dest'].current()==ns['route'].current()==1
        assert ns['sliders'][3].get()==-5
        for i in reversed(range(6)):
            v.choose(i)
            assert v.v[10].get()==i-4 and v.v[14].get()==2+i*.5 and v.v[17].get()==-2-i
            assert v.v[3].get()==10+i and v.v[7].get() and v.v[8].get() and v.v[9].get()
        v.choose(2,True)
        assert v.settings[25]==1 and not v.v[8].get() and v.profile
        v.choose(4);assert v.v[10].get()==0 and v.v[3].get()==14
        v.model.current(0);v.update();assert not v.profile
        assert (v.rn_mix.get(),v.rn_speech.get())==(85,0)
        v.model.current(1);v.update();assert v.index==4 and v.profile
        assert v.vad_values()==(1,41,12,4)
        assert (v.rn_mix.get(),v.rn_speech.get())==(73,51)
        ns['toggle']()
        s=ns['stream']
        assert s.channels==(2,2) and dll.rnState(v.engine.handle)==2
        a=np.zeros((480,2),'f');out=a.copy()
        for i in range(12):
            v.choose(i%6);v.set_rn(i*9,100-i*9);v.update();assert ns["stream"] is s
            s.callback(a,out,480,None,False)
            assert np.isfinite(out).all()
        ns['toggle']()
        ns['finish']()
        print('Restart, six independent preset banks, EQ, compressor, limiter, calibration, route, buffer, built-in stereo RNNoise OK')
    tk.Tk.mainloop=check
    with tempfile.TemporaryDirectory() as tmp:
        VoicePanel.__init__.__defaults__=(Path(tmp)/'p.json',)
        ns['__file__']=str(Path(tmp)/'studio.py')
        program=compile((home/'studio.py').read_text('utf8'),'studio.py','exec')
        exec(program,ns)
        tk.Tk.mainloop=reopen
        ns=dict(__name__='__main__',__file__=str(Path(tmp)/'studio.py'))
        exec(program,ns)
    print('Focus UI, mock stream, VAC, A/B, profiles, classic chain OK')
if __name__=='__main__':
    for rate in [48000,44100]:test(rate)
    ui()


