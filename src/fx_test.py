from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test
from localvoice import *
import ctypes as c
from PIL import Image
def shot(root,name):
    root.update()
    w,h=root.winfo_width(),root.winfo_height()
    user=c.WinDLL('user32');g=c.WinDLL('gdi32')
    win=root.winfo_id()
    dc=user.GetDC(win);mem=g.CreateCompatibleDC(dc);bmp=g.CreateCompatibleBitmap(dc,w,h)
    old=g.SelectObject(mem,bmp)
    assert user.PrintWindow(win,mem,3)
    g.SelectObject(mem,old)
    info=(c.c_int*10)(40,w,-h,0x200001,0,0,0,0,0,0)
    buf=c.create_string_buffer(w*h*4)
    assert g.GetDIBits(mem,bmp,0,h,buf,info,0)
    im=Image.frombytes('RGB',(w,h),buf.raw,'raw','BGRX')
    im.save(name+'.png')
    g.DeleteObject(bmp);g.DeleteDC(mem);user.ReleaseDC(win,dc)


def dsp(v):
    for rate in (44100,48000):
        for nc in (1,2):
            x=(np.sin(np.arange(rate)*2*np.pi*14000/rate)*.05).astype('f')[:,None].repeat(nc,axis=1)
            def run(d,src=x,dry=False):
                p=params([0,0,int(dry),0,0,0,0]+defaults[7:])
                e=Engine(rate,nc,False)
                if d is not None:
                    a=v.fx.defaults.copy()
                    for i,val in d.items():a[i]=val
                    p.fx=(C.c_double*79)(*a)
                y=np.concatenate([e.run(src[i:i+127],p) for i in range(0,len(src),127)])
                e.close();assert np.isfinite(y).all()
                return y
            base=run(None)
            assert np.array_equal(base,run({}))
            assert np.array_equal(x,run({0:1,1:1,2:1},dry=True))
            def gain(d):return 20*np.log10(np.std(run(d)[-4000:])/np.std(base[-4000:]))
            eq=gain({0:1});flat=gain({1:1});solo=gain({1:1,51:1});comp=gain({1:1,66:-48,68:8})
            cap=np.max(abs(run({2:1,73:-9,78:1},x*18)))
            print(rate,nc,eq,flat,solo,comp,cap,flush=True)
            assert 4<eq<7 and abs(flat)<.01 and solo<-25 and comp<-3 and .34<cap<.356
def check(root):
    root.geometry('1250x830+30+40')
    root.update()
    v=ns['voice'];r=v.fx;e=v.editor
    dsp(v)
    ns['select_stage'](0)
    assert not ns['stream']
    v.inputMode.set('Моно');ns['voice_only']();st=ns['stream']
    assert st.active and not e.on.get()
    e.show();root.update()
    assert e.win and e.instance==v.engine and not e.live
    e.on.set(True);e.switch();assert e.live
    a=np.ones((480,1),'f')*.1
    st.callback(a,np.zeros((480,2),'f'),480,None,False)
    e.close()
    for i,name in enumerate(['eqfx','multifx','hardfx']):
        r.open(i);root.update()
        combo=r.windows[i].preset
        original=r.values()
        for index,(label,expected) in enumerate(r.factory[i].items(),1):
            combo.current(index);combo.event_generate('<<ComboboxSelected>>');root.update()
            assert r.selected[i]==label and np.allclose([r.data[j].get() for j in r.groups[i]],expected),label
            assert all(original[j]==val for j,val in enumerate(r.values()) if j not in r.groups[i])
            v.update()
            probe=params(defaults)
            probe.fx=(C.c_double*79)(*v.settings.fx)
            probe.fx[:4]=[int(i==j) for j in range(4)]
            signal=.1*np.sin(np.arange(4800)*.05).astype('f')[:,None]
            y=v.engine.run(signal,probe)
            assert np.isfinite(y).all()
        r.banks[i]['test']=list(expected)
        combo.set('Мои  /  test');combo.event_generate('<<ComboboxSelected>>')
        assert r.selected[i]=='Мои  /  test'
        combo.current([k.startswith(('Podcast Voice','Broadcast')) for k in combo['values']].index(True))
        combo.event_generate('<<ComboboxSelected>>');root.update()
        print(name,len(r.factory[i]),r.selected[i],flush=True)
        shot(r.windows[i],name+'-presets')
        r.data[i].set(1);r.enable(i);v.update()
    assert not e.live and not e.on.get() and ns['stream'] is st
    e.show();root.update();e.on.set(True);e.switch()
    assert not r.data[2].get() and e.live
    e.close();e.on.set(False);e.switch()
    r.change(7,4.7);r.change(45,-25)
    ns['toggle']();ns['finish']()
def reopen(root):
    root.update()
    v=ns['voice'];assert ns['stream'].active and ns['stream'].device==(0,1)
    assert all(v.fx.selected) and all('test' in b for b in v.fx.banks)
    assert v.fx.data[7].get()==4.7 and v.fx.data[45].get()==-25
    ns['toggle']()
    ns['stored']['mic']='missing'
    ns['start_saved']();assert ns['stream'] is None
    ns['stored']['mic']=ns['mic'].get();ns['autoStart'].set(False)
    ns['start_saved']();assert ns['stream'] is None
    ns['finish']()
    print('Saved pair auto-start, missing device, opt-out, FX settings, live LoudMax OK')
s=(home/'test.py').read_text('utf8')
s=s[:s.index('    def check(root):')]+s[s.index('    tk.Tk.mainloop=check'):]
exec(s.replace("if __name__=='__main__':","if False:").replace('        exec(program,ns)','        globals()["ns"]=ns;exec(program,ns)'))
ui()

