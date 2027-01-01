import sys,tempfile,tkinter as tk,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent.resolve()))
import sounddevice as sd,numpy as np
from localvoice import VoicePanel,dll,home
reject=False
only=None
class Stream:
    def __init__(self,**kw):
        self.__dict__.update(kw)
        if only and self.channels!=only:raise sd.PortAudioError('unsupported layout')
        if reject and self.channels[1]==1:raise sd.PortAudioError('mono rejected')
        assert self.channels[0]<=dev[0]['max_input_channels']
        assert self.device==(0,1)
    def start(self):self.active=True;self.latency=(.01,.01)
    def close(self):self.active=False
sd.Stream=Stream
sd.query_hostapis=lambda i:dict(name='Windows WASAPI')
sd.query_devices=lambda:dev
dev=[dict(name='Analogue 1 + 2 (Focusrite USB Audio)',hostapi=0,max_input_channels=1,max_output_channels=0,default_samplerate=48000),
     dict(name='CABLE Input (VB-Audio Virtual Cable)',hostapi=0,max_input_channels=0,max_output_channels=2,default_samplerate=48000),
     dict(name='CABLE In 16ch (VB-Audio Virtual Cable)',hostapi=0,max_input_channels=0,max_output_channels=2,default_samplerate=48000)]
old='--old' in sys.argv
def check(root):
    global reject,only
    root.withdraw();root.update()
    v=ns['voice']
    if old:
        assert ns['stream'] is None
        print('Old start:',ns['status']['text'])
        ns['voice_only']()
        assert ns['stream'] is None
        print('Old manual:',ns['status']['text'])
    else:
        def verify():
            s=ns['stream'];assert s and s.active,ns['status']['text']
            assert s.channels==(nc,2) and dll.rnState(v.engine.handle)==nc
            assert v.inputMode.get()=='Стерео' and v.outputMode.get()=='Стерео'
            x=np.repeat((.1*np.sin(np.arange(4800)*.021)).astype('f')[:,None],nc,axis=1)
            y=np.empty((4800,2),'f')
            s.callback(x,y,len(x),None,False)
            assert np.isfinite(y).all() and np.any(y) and np.array_equal(y[:,0],y[:,1])
            ns['toggle']();assert ns['stream'] is None
        verify()
        ns['voice_only']()
        verify()
        for im in ('Авто','Моно','Стерео'):
            for om in ('Авто','Моно','Стерео'):
                for reject in ([True,False] if om=='Моно' else [False]):
                    v.inputMode.set(im);v.outputMode.set(om)
                    ns['toggle']();s=ns['stream'];assert s,ns['status']['text']
                    assert s.channels==(1 if im=='Моно' else nc,1 if om=='Моно' and not reject else 2)
                    x=np.random.default_rng(42).normal(0,.01,(4800,s.channels[0])).astype('f')
                    y=np.empty((len(x),s.channels[1]),'f')
                    s.callback(x,y,len(x),None,False)
                    assert np.isfinite(y).all() and np.any(y)
                    if reject or s.channels[0]==1:assert np.array_equal(y[:,0],y[:,-1])
                    ns['toggle']()
        for im,idx in [('Левый → оба',0),('Правый → оба',1),('Оба → центр',1)]:
            v.inputMode.set(im);v.outputMode.set('Стерео');v.v[2].set(1)
            ns['toggle']();s=ns['stream'];assert s.channels==(nc,2)
            x=np.zeros((4800,nc),'f');x[:,min(idx,nc-1)]=.12
            y=np.empty((len(x),2),'f');s.callback(x,y,len(x),None,False)
            assert np.allclose(y,.06 if idx==1 and nc==2 and im=='Оба → центр' else .12)
            v.v[2].set(0);v.update();s.callback(x,y,len(x),None,False)
            assert np.array_equal(y[:,0],y[:,1]) and np.any(y)
            ns['toggle']()
        if nc==2:
            for only in [(1,1),(1,2),(2,1),(2,2)]:
                v.inputMode.set('Моно' if only[0]==2 else 'Стерео')
                v.outputMode.set('Моно' if only[1]==2 else 'Стерео')
                ns['toggle']();s=ns['stream'];assert s.channels==only
                x=np.random.default_rng(42).normal(0,.01,(4800,only[0])).astype('f')
                y=np.empty((len(x),only[1]),'f');s.callback(x,y,len(x),None,False)
                assert np.any(y) and np.array_equal(y[:,0],y[:,-1])
                ns['toggle']()
            only=None
        ns['stored']['mic']='missing'
        ns['start_saved']();assert ns['stream'] is None
        print('PASS: auto, manual, RNNoise, dual output, preference retained, missing input blocked',nc)
    ns['finish']()
tk.Tk.mainloop=check
for nc in ([1] if old else [1,2]):
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp);dev[0]['max_input_channels']=nc
        (tmp/'workspace.json').write_text(json.dumps(dict(autoStart=True,mic='Windows WASAPI • '+dev[0]['name'],dest='Windows WASAPI • '+dev[1]['name'],block='128 отсчётов')),'utf8')
        (tmp/'localvoice.json').write_text(json.dumps(dict(enabled=True,profiles={},rn=True,stereo=True)),'utf8')
        VoicePanel.__init__.__defaults__=(tmp/'localvoice.json',)
        ns=dict(__file__=str(tmp/'studio.py'),__name__='__main__')
        exec(compile((home/'studio.py').read_text('utf8'),'studio.py','exec'),ns)
