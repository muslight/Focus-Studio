"""Capture monitoring regression: all audio devices/streams are mocked."""
import sys,tempfile,tkinter as tk,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent.resolve()))
import sounddevice as sd,numpy as np
from localvoice import VoicePanel,dll,home
from capture_monitor import MODES,effective_settings
devices=[
 dict(name='Physical microphone',hostapi=0,max_input_channels=1,max_output_channels=0,default_samplerate=48000),
 dict(name='CABLE Input (VB-Audio Virtual Cable)',hostapi=0,max_input_channels=0,max_output_channels=2,default_samplerate=48000),
 dict(name='Headphones Test',hostapi=0,max_input_channels=0,max_output_channels=2,default_samplerate=48000),
 dict(name='Stereo Mix',hostapi=0,max_input_channels=2,max_output_channels=0,default_samplerate=48000),
]
sd.query_devices=lambda:devices
sd.query_hostapis=lambda i:dict(name='Windows WASAPI')
opened=[]
class Fake:
    def __init__(self,**kw):
        self.__dict__.update(kw);assert self.device[0]==0
        opened.append(self.device)
    def start(self):self.active=True;self.latency=(.005,.005)
    def close(self):self.active=False
sd.Stream=Fake
def tick():
    ns['voice'].update()
    ns['update']()
def choose_output():
    combo=ns['capture_output'];assert 'Headphones Test' in combo['values'][1] and len(combo['values'])==2
    combo.current(1)
def check(root):
    root.withdraw();root.update();ns['enable_aec'].set(False)
    v=ns['voice']
    assert ns['capture_mode'].current()==1 and ns['stream'] is None and not opened
    ns['start_saved'](); assert ns['stream'] is None
    ns['toggle']();assert ns['stream'] is None
    choose_output()
    v.rn.set(True);v.v[3].set(80);v.fx.data[2].set(1);v.editor.on.set(False)
    v.update()
    assert v.settings[3]==80 and v.settings.fx[2]==1
    ns['voice_only']()
    s=ns['stream'];assert s and s.active and s.device==(0,2) and dll.rnState(v.engine.handle)==0
    assert v.engine.capture_fast
    assert str(v.editor.button['state'])=='disabled'
    assert v.v[3].get()==80 and v.fx.data[2].get()==1 and v.rn.get()
    effective=effective_settings(v.settings,True)
    assert effective[3]==0 and effective.fx[2]==0 and v.settings[3]==80 and v.settings.fx[2]==1
    x=np.zeros((4800,1),'f');x[0]=.4;y=np.zeros((len(x),2),'f')
    s.callback(x,y,len(x),None,False)
    assert np.isfinite(y).all() and abs(y[0,0])>1e-5 and np.array_equal(y[:,0],y[:,1])
    v.v[2].set(1);ns['monitor_volume'].set(25);tick()
    ns['remaining']=480
    x=np.full((480,1),.2,'f');y=np.zeros((len(x),2),'f')
    s.callback(x,y,len(x),None,False)
    assert np.allclose(y,.05)
    dry,wet=ns['samples'].get_nowait()
    assert np.allclose(dry,.2) and np.allclose(wet,.2)
    ns['silence']();s.callback(x,y,len(x),None,False);assert not np.any(y)
    ns['silence']();ns['toggle']();assert ns['stream'] is None
    # Full mode uses the original saved processing policy and native RNNoise.
    v.v[2].set(0);ns['capture_mode'].current(2);tick()
    ns['voice_only']();s=ns['stream'];assert s.device==(0,2) and dll.rnState(v.engine.handle)>0
    assert not v.engine.capture_fast and v.settings[3]==80 and v.settings.fx[2]==1
    y=np.zeros((len(x),2),'f');s.callback(x,y,len(x),None,False);assert np.isfinite(y).all()
    ns['toggle']()
    # System mode opens device selector without opening a sound stream.
    import device_selector as ds
    ds.devices=lambda:[dict(id='physical',name='Physical microphone',device='USB audio',capture=True,state=1,default=True,bound=False,virtual=False),
                        dict(id='virtual',name='Virtual endpoint',device='virtual',capture=True,state=1,default=False,bound=False,virtual=True),
                        dict(id='headphone',name='Headphones Test',device='USB audio',capture=False,state=1,default=True,bound=False,virtual=False)]
    ns['capture_mode'].current(0);tick()
    assert ns['stream'] is None and all('CABLE' not in x for x in ns['dest']['values']) and all('Stereo Mix' not in x for x in ns['mic']['values'])
    ns['voice_only']();root.update()
    w=ns['selector'];assert w.window.winfo_exists() and ns['stream'] is None
    row=next(row for row,d in w.rows.items() if d['id']=='physical')
    w.tree.selection_set(row);w.toggle();assert w.selected=={'physical'}
    w.save();assert 'НЕ включена' in w.msg.get()
    assert json.loads(w.path.read_text('utf8'))==['physical']
    row=next(row for row,d in w.rows.items() if d['id']=='virtual')
    w.tree.selection_set(row);w.toggle();assert w.selected=={'physical'}
    w.window.destroy()
    ns['capture_mode'].current(1);choose_output();ns['save_workspace']()
    saved=json.loads(ns['pref'].read_text('utf8'))
    assert saved['captureMode']==MODES[1] and 'Headphones Test' in saved['captureOutput'] and 'dest' not in saved
    ns['finish']()
    print('PASS: Focus APO device selector, no virtual route, local direct DSP, no auto-start, safe unbound selection, profile preserved')
tk.Tk.mainloop=check
with tempfile.TemporaryDirectory() as tmp:
    tmp=Path(tmp)
    (tmp/'workspace.json').write_text(json.dumps(dict(autoStart=True,mic='Windows WASAPI • '+devices[0]['name'],dest='Windows WASAPI • '+devices[1]['name'],captureMode=MODES[1])),'utf8')
    (tmp/'localvoice.json').write_text(json.dumps(dict(enabled=True,profiles={},rn=True)),'utf8')
    VoicePanel.__init__.__defaults__=(tmp/'localvoice.json',)
    ns=dict(__file__=str(tmp/'studio.py'),__name__='__main__')
    exec(compile((home/'studio.py').read_text('utf8'),'studio.py','exec'),ns)