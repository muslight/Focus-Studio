import json
neutral=[True,0,-60,True,0]
catalog={}
for row in """FIFINE|AM8:3:-57:2|K688:2:-58:2|K669B:0:-54:0|A6V:0:-56:1
Shure|SM7B:4:-62:2|MV7:2:-58:0|SM58:3:-60:2
HyperX|QuadCast:0:-55:0|SoloCast:0:-56:1
Blue|Yeti:0:-54:0|Snowball:1:-56:1
RØDE|NT-USB:0:-56:0|PodMic:3:-60:2
Audio-Technica|AT2020:0:-58:0|ATR2100x:2:-58:2
Elgato|Wave 3:0:-56:0
Sennheiser|e835:3:-60:2
Samson|Q2U:2:-58:2
Maono|PD200X:2:-58:2
Razer|Seiren Mini:0:-55:1
Logitech|Yeti GX:2:-58:2
AKG|P120:0:-57:0
Behringer|XM8500:3:-60:2""".splitlines():
    b,*entries=row.split('|')
    catalog[b]={}
    for item in entries:
        name,g,t,v=item.split(':')
        catalog[b][name]=[True,int(g),int(t),True,int(v)]
for b in 'Austrian Audio|Beyerdynamic|BOYA|Corsair|Creative|DPA|DJI|Electro-Voice|Hollyland|JBL|Kingston|MXL|Neumann|NZXT|PreSonus|Saramonic|Sony|SteelSeries|Tascam|Trust|Yamaha|Zoom'.split('|'):
    catalog[b]={}
def canonical(value,items):
    value=value.strip()
    return next((x for x in items if x.casefold()==value.casefold()),value)
def validate(d):
    for group in d.values():
        for a,g,t,c,v,*extra in group.values():
            if extra and (len(extra)!=2 or type(extra[0])!=bool or len(extra[1])!=10 or not all(type(x)==int and -9<=x<=9 for x in extra[1])):raise ValueError('Неверные полосы')
            if not (type(a)==type(c)==bool and type(g)==type(t)==type(v)==int and -15<=g<=18 and -80<=t<=-25 and 0<=v<=3):raise ValueError('Неверные параметры')
def save_db(db,d):
    validate(d)
    tmp=db.with_suffix('.tmp')
    tmp.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8')
    tmp.replace(db)
import tkinter as tk, threading, queue, time
from tkinter import ttk
import numpy as np
import sounddevice as sd
from scipy.signal import butter,sosfilt

def combine(person,green,chair):
    return np.maximum(np.maximum(person,1-green.astype('float32')/255),chair.astype('float32')/255)

class Noise:
    def __init__(self,plugin):
        self.plugin=plugin
    def run(self,x):
        audio=self.plugin.process(np.ascontiguousarray(x,dtype=np.float32),48000,buffer_size=512,reset=False)
        y=np.asarray(audio).reshape(-1)
        if len(y)>len(x) or not np.isfinite(y).all():
            raise ValueError('Неверный сигнал VST3')
        return np.pad(y,(len(x)-len(y),0)) if len(y)<len(x) else y

def audio_state(rate):
    from scipy.signal import iirpeak,tf2sos
    warmth=tf2sos(*iirpeak(210,1.05,fs=rate))
    hiss=butter(2,[4900,9600],fs=rate,btype='bandpass',output='sos')
    return [butter(2,75,fs=rate,btype='high',output='sos'),np.zeros((1,2)),1.,butter(2,240,fs=rate,output='sos'),np.zeros((1,2)),warmth,np.zeros((1,2)),hiss,np.zeros((2,2)),0.,rate,np.zeros((10,2)),None]

bands=(63,125,250,500,1000,2000,3000,4000,6000,10000)
from functools import lru_cache
@lru_cache(maxsize=32)
def filters(rate,levels):
    rows=[]
    for f,g in zip(bands,levels):
        a=10**(g/40)
        w=2*np.pi*min(f,.45*rate)/rate
        h=np.sin(w)/(2*1.35)
        c=-2*np.cos(w)
        rows.append(np.array([1+h*a,c,1-h*a,1+h/a,c,1-h/a])/(1+h/a))
    return np.array(rows)
def process(x,state,settings):
    enabled,gain,gate,compress,tone,levels=settings
    if not enabled:return x
    y,state[1]=sosfilt(state[0],x,zi=state[1])
    low,state[4]=sosfilt(state[3],y,zi=state[4])
    if tone==1:y=y+.6*low
    if tone==2:y=1.25*y-.65*low
    if tone==3:
        warm,state[6]=sosfilt(state[5],y,zi=state[6])
        sharp,state[8]=sosfilt(state[7],y,zi=state[8])
        ratio=np.sqrt(np.mean(sharp*sharp)/(np.mean(y*y)+1e-8))
        demand=min(.42,max(0.,(ratio-.26)*.8))
        old=state[9]
        state[9]=demand+(old-demand)*np.exp(-len(y)/(state[10]*(.003 if demand>old else .065)))
        y=y+.16*warm-sharp*np.linspace(old,state[9],len(y))
    if levels!=state[12]:
        state[11].fill(0)
        state[12]=levels
    if levels and any(levels):
        y,state[11]=sosfilt(filters(state[10],levels),y,zi=state[11])
    level=np.sqrt(np.mean(y*y))
    target=min(1.,level/10**(gate/20)) if gate>-80 else 1.
    target*=10**(gain/20)
    if compress:target*=max(1.,level/.15)**(-.65)
    last=state[2]
    state[2]=last+(.65 if target>last or level>.15 else .12)*(target-last)
    return np.tanh(y*np.linspace(last,state[2],len(x)))

def capture_loop(cap,queue_out,halt,clock=time.perf_counter):
    start=clock();num=0;rate=0.
    while not halt.is_set():
        try:ok,image=cap.read()
        except Exception:ok=False;image=None
        now=clock();num+=1
        if now-start>=1:
            rate=num/(now-start);num=0;start=now
        if queue_out.full():
            try:queue_out.get_nowait()
            except queue.Empty:pass
        queue_out.put_nowait((image if ok else None,rate))
        if not ok:return

def negotiate(cv,cap,h,target,auto):
    choices=[(int(h*16/9),h,target)]
    if auto:
        if target>30:choices.append((1280,720,30))
        choices.append((640,480,30))
    best=0;winner=None
    def configure(mode):
        w,hz,f=mode
        cap.set(6,cv.VideoWriter_fourcc(*'MJPG'))
        cap.set(3,w);cap.set(4,hz);cap.set(5,f)
    for mode in choices:
        configure(mode)
        if not auto:return
        cap.read()
        t=time.perf_counter();count=0
        while time.perf_counter()-t<.8:
            ok,_=cap.read()
            if not ok:break
            count+=1
        hz=count/max(.001,time.perf_counter()-t)
        if hz>best:best=hz;winner=mode
        if hz>=min(target*.85,25):break
    if winner and winner!=mode:configure(winner)

if __name__=='__main__':
    import ctypes,sys,atexit
    from pathlib import Path
    if '--self-test' in sys.argv:
        from ctypes import wintypes
        image=ctypes.create_unicode_buffer(32768)
        assert ctypes.windll.kernel32.GetModuleFileNameW(None,image,len(image))>0
        assert Path(image.value).name.casefold()=='focusstudio.exe',image.value
        probe=tk.Tk()
        probe.withdraw()
        probe.update()
        probe.destroy()
        import localvoice, studio_fx, mixer, loud_editor
        import cv2, mediapipe, pyvirtualcam, pedalboard
        tr=ctypes.WinDLL(str(Path(__file__).with_name('FocusTray.dll').resolve()))
        tr.trayOpen.argtypes=[ctypes.c_int,ctypes.c_int]
        tr.trayOpen.restype=ctypes.c_int
        tr.trayPoll.argtypes=[ctypes.c_int]
        tr.trayPoll.restype=ctypes.c_int
        tr.trayClose.argtypes=[]
        tr.trayClose.restype=None
        assert tr.trayOpen(1,1)==1
        try:
            msg=wintypes.MSG()
            user=ctypes.windll.user32
            user.PeekMessageW.argtypes=[ctypes.POINTER(wintypes.MSG),wintypes.HWND,wintypes.UINT,wintypes.UINT,wintypes.UINT]
            user.DispatchMessageW.argtypes=[ctypes.POINTER(wintypes.MSG)]
            while user.PeekMessageW(ctypes.byref(msg),None,0,0,1):
                user.TranslateMessage(ctypes.byref(msg))
                user.DispatchMessageW(ctypes.byref(msg))
            assert tr.trayPoll(0)==1
        finally:
            tr.trayClose()
        engine=localvoice.Engine(48000,1,True)
        try:
            expected=1
            assert localvoice.dll.rnState(engine.handle)==expected
            signal=np.zeros((4800,1),dtype=np.float32)
            sample=engine.run(signal,localvoice.params(localvoice.defaults))
            assert np.isfinite(sample).all()
        finally:
            engine.close()
        raise SystemExit(0)
    tray=None
    hidden_start='--tray' in sys.argv
    tray_ok=False
    if Path(__file__).with_name('FocusTray.dll').is_file():
        try:
            tray=ctypes.CDLL(str(Path(__file__).with_name('FocusTray.dll').resolve()))
            tray.trayOpen.argtypes=[ctypes.c_int,ctypes.c_int]
            tray.trayOpen.restype=ctypes.c_int
            tray.trayPoll.argtypes=[ctypes.c_int]
            tray.trayPoll.restype=ctypes.c_int
            tray.trayClose.argtypes=[]
            tray.trayClose.restype=None
            status_tray=tray.trayOpen(int(hidden_start),int('--simulate-tray' in sys.argv))
            if status_tray<0:sys.exit(0)
            tray_ok=bool(status_tray)
            atexit.register(tray.trayClose)
        except OSError:
            tray=None
    root=tk.Tk()
    if hidden_start and tray_ok:root.withdraw()
    try:root.iconbitmap("Focus.ico")
    except tk.TclError:pass
    root.title('FOCUS   /   Stream Studio    0.13 VAC  •  LocalVoice 2.0')
    from mixer import shell,Mixer,bg,fg,accent,card
    from localvoice import dll
    left,side,history,headline,footer=shell(root)
    root.bind('<Configure>',lambda e:history.config(height=95 if e.height<735 else 150) if e.widget==root else None)
    def tag(text,size=10,color=fg):
        w=tk.Label(side,text=text,bg=bg,fg=color,font=('Segoe UI',size,'bold'),wraplength=182,justify='left')
        w.pack(anchor='w',padx=10,pady=2);return w
    def action(text,fn,color=card):
        w=tk.Button(side,text=text,command=fn,bg=color,fg=fg,activebackground='#245580',activeforeground='white',relief='flat',pady=4,cursor='hand2')
        w.pack(fill='x',padx=10,pady=2);return w
    muted=False;peak=0.;epoch=None;marks=None;count=0
    def silence():
        global muted
        muted=not muted
        mute.config(text='Вернуть голос    F8' if muted else 'Заглушить голос    F8',bg='#bc365d' if muted else card)
    signal=tag('Микрофон выключен')
    transport=action('Запустить звук',lambda:toggle(),'#16639f')
    mute=action('Заглушить голос    F8',silence)
    tag('КАМЕРА',9,'#a9b0ba')
    stats=tag('Нет видеопотока')
    livecam=action('Запустить камеру',lambda:camera())
    tag('ТАЙМЕР ЗАПИСИ',9,'#a9b0ba')
    clock=tag('00:00:00',17)
    def stamp():
        n=int(time.monotonic()-epoch)
        return f'{n//3600:02}:{n//60%60:02}:{n%60:02}'
    def timer():
        global epoch,count,marks
        if epoch is None:
            epoch=time.monotonic();count=0
            marks=Path('markers-'+time.strftime('%Y%m%d-%H%M%S')+'.txt')
            timerbtn.config(text='Остановить таймер');markinfo.config(text='Метки • 0')
        else:epoch=None;timerbtn.config(text='Новый таймер')
    def marker():
        global count
        if epoch is None:markinfo.config(text='Сначала запустите таймер');return
        with marks.open('a',encoding='utf8') as f:f.write(stamp()+'  Момент '+str(count+1)+'\n')
        count+=1;markinfo.config(text=f'Метка {count}  /  {stamp()}')
    timerbtn=action('Запустить таймер',timer)
    action('Отметить момент    F9',marker)
    markinfo=tag('F8 и F9 • в окне Focus',9,accent)
    import os
    action('Записи и метки',lambda:os.startfile(str(Path(__file__).parent)))
    root.bind('<F8>',lambda e:silence());root.bind('<F9>',lambda e:marker())
    area=tk.Canvas(root,bg=bg,highlightthickness=0,width=650,height=min(710,root.winfo_screenheight()-110))
    scroll=ttk.Scrollbar(root,command=area.yview)
    scroll.pack(side='right',fill='y');area.configure(yscrollcommand=scroll.set);area.pack(fill='both',expand=True)
    tabs=ttk.Notebook(area)
    holder=area.create_window(0,0,anchor='nw',window=tabs)
    tabs.bind('<Configure>',lambda e:area.configure(scrollregion=area.bbox('all')))
    area.bind('<Configure>',lambda e:area.itemconfigure(holder,width=e.width))
    tabs.bind('<<NotebookTabChanged>>',lambda e:area.yview_moveto(0))
    panel=tk.Frame(tabs,bg=bg)
    tabs.add(panel,text='Микрофон')
    root.bind_all('<MouseWheel>',lambda e:area.yview_scroll(-int(e.delta/120),'units') if e.widget.winfo_class() not in ('Scale','TCombobox') else None)
    def label(t,color=fg):
        w=tk.Label(panel,text=t,bg=bg,fg=color,wraplength=550,justify='left')
        w.pack(anchor='w',padx=20,pady=4)
        return w
    def select(items):
        w=ttk.Combobox(panel,values=items,state='readonly',width=68)
        if items:w.current(0)
        w.pack(padx=20,pady=3)
        return w
    def check(t,on=True):
        v=tk.BooleanVar(value=on)
        tk.Checkbutton(panel,text=t,variable=v,bg=bg,fg=fg,selectcolor=bg,activebackground=bg,activeforeground=accent).pack(anchor='w',padx=18)
        return v
    def slider(t,a,b,value):
        w=tk.Scale(panel,label=t,from_=a,to=b,orient='horizontal',bg=bg,fg=fg,troughcolor='#17191b',highlightthickness=0,length=540)
        w.set(value);w.pack()
        return w
    def button(t,fn):
        w=tk.Button(panel,text=t,command=fn,bg='#24557b',fg=fg,activebackground='#296491',activeforeground=fg,relief='flat',pady=5)
        w.pack(fill='x',padx=20,pady=6);return w
    devices=sd.query_devices()
    def choices(kind,preferred):
        ids=[i for i,d in enumerate(devices) if d['max_'+kind+'_channels']]
        return sorted(ids,key=lambda i:(preferred not in devices[i]['name'].lower(),'WASAPI' not in sd.query_hostapis(devices[i]['hostapi'])['name']))
    def names(ids):
        return [sd.query_hostapis(devices[i]['hostapi'])['name']+' • '+devices[i]['name'] for i in ids]
    ins=choices('input','am8');outs=choices('output','cable input')
    label('01    МИКРОФОН    /    Вход',accent)
    mic=select(names(ins))
    label('Выход • VAC Line, VB-CABLE или наушники. Колонки могут вызвать свист.')
    dest=select(['Выберите выход']+names(outs))
    block=select(['Авто • буфер драйвера','128 отсчётов','256 отсчётов','512 отсчётов'])
    stream=None;errors=0;settings=(True,3,-57,True,0,None)
    samples=queue.SimpleQueue()
    remaining=0
    def record():
        global remaining
        if stream is None:
            status.config(text='Сначала включите звук');return
        test.config(state='disabled',text='Идёт запись…')
        remaining=int(stream.samplerate*5)
        root.after(100,save_test)
    def save_test():
        global remaining
        if remaining and stream is not None and stream.active:
            root.after(100,save_test);return
        remaining=0
        chunks=[]
        while not samples.empty():chunks.append(samples.get())
        if chunks:
            from scipy.io.wavfile import write
            import datetime
            stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
            for name,data in zip(['Original','Focus'],zip(*chunks)):
                write(name+'-'+stamp+'.wav',test_rate,(np.clip(np.concatenate(data),-1,1)*32767).astype('int16'))
        test.config(state='normal',text='Записать ещё • WAV рядом с программой')
    autoStart=check('Включать микрофон при открытии Focus • только VAC')
    badge=label('LocalVoice',accent)
    def toggle():
        global stream,errors,test_rate
        if stream is not None:
            stream.close();stream=None;voice.stop();start.config(text='Включить звук');status.config(text='Остановлено');return
        if not ins or mic.current()<0 or dest.current()<1:
            tabs.select(0)
            status.config(text='Выберите микрофон и выход');return
        i,j=ins[mic.current()],outs[dest.current()-1]
        if devices[i]['hostapi']!=devices[j]['hostapi']:
            status.config(text='Выберите одинаковый интерфейс для обоих устройств, например WASAPI');return
        reopen=bool(voice.editor.win)
        voice.editor.close()
        errors=0
        global active_noise,noise_error
        noise_error=''
        active_noise=None
        voice.update()
        local=voice.enabled.get()
        want_in,want_out,summary=route_channels(i,j)
        source=voice.inputMode.get()
        inputs=[want_in];outputs=[want_out]
        if devices[i]['max_input_channels']>=2:inputs.append(3-want_in)
        if devices[j]['max_output_channels']>=2:outputs.append(3-want_out)
        if not local and noise.get():
            if not vst_path:
                status.config(text='Выберите VST3 в «Эффекты → Шум».');return
            try:
                from pedalboard import load_plugin
                active_noise=Noise(load_plugin(vst_path))
                active_noise.run(np.zeros(480,dtype=np.float32))
            except Exception as exc:
                active_noise=None
                status.config(text='Ошибка VST3 • '+str(exc));return
        rates=([48000] if active_noise else [48000,44100] if local else dict.fromkeys([48000,44100,int(devices[i]['default_samplerate'])]))
        for nc,physical,rate in ((a,b,r) for a in inputs for b in outputs for r in rates):
            no=min(physical,want_out)
            centered=source in ('Левый → оба','Правый → оба','Оба → центр','Моно') or not local
            engine_nc=1 if centered else nc
            state=audio_state(rate)
            def callback(data,out,n,clock,flags):
                global errors,remaining,peak
                if flags:errors+=1
                global noise_error
                audio=data
                if nc==1 or source in ('Моно','Левый → оба'):audio=data[:,:1]
                elif source=='Правый → оба':audio=data[:,1:2]
                elif source=='Оба → центр':audio=.5*(data[:,:1]+data[:,1:2])
                x=audio[:,0]
                if active_noise:
                    try:x=active_noise.run(x)
                    except Exception as exc:
                        out.fill(0)
                        noise_error='VST3 • '+str(exc)
                        raise sd.CallbackAbort
                if local:
                    processed=voice.engine.run(audio,voice.settings)
                    if engine_nc==2 and no==1:
                        mono=.5*(processed[:,0]+processed[:,1])
                        out[:]=mono[:,None]
                    else:out[:]=processed
                else:
                    out[:]=process(x,state,settings)[:,None]
                if muted:out.fill(0)
                mixer.pending.append((float(np.max(np.abs(data))),float(np.max(np.abs(out))),dll.reduction(voice.engine.handle) if local else 0.))
                if remaining>0:
                    count=min(n,remaining)
                    raw=data[:count] if nc==2 else data[:count,0]
                    wet=out[:count] if no==2 else out[:count,0]
                    samples.put((np.zeros_like(raw) if muted else raw.copy(),wet.copy()))
                    remaining-=count
            try:
                if local:
                    voice.engine=Engine(rate,engine_nc,voice.rn.get())
                    voice.apply_rn()
                if local and voice.editor.on.get() and not voice.editor.attach(voice.engine):
                    voice.stop();select_stage(4)
                    from tkinter import messagebox
                    messagebox.showwarning('LoudMax','Проверьте LoudMax64.dll или отключите внешний лимитер.')
                    return
                test_rate=rate
                def open_stream(channels):
                    candidate=sd.Stream(device=(i,j),channels=(nc,channels),samplerate=rate,blocksize=[0,128,256,512][block.current()],latency='low',dtype='float32',callback=callback)
                    try:candidate.start()
                    except Exception:
                        candidate.close()
                        raise
                    return candidate
                stream=open_stream(physical)
                real=summary if nc==want_in and physical==want_out else (
                    f'Драйвер • вход {nc} кан. → выход {physical} кан. • '+
                    ('моно в оба' if physical==2 and (engine_nc==1 or no==1) else 'моно' if no==1 else 'стерео'))
                voice.routeText.set(real+f' • {rate} Гц')
                voice.lock(True)
                if reopen:root.after_idle(voice.editor.show)
                start.config(text='Остановить звук');return
            except Exception as e:
                if stream is not None:stream.close();stream=None
                voice.stop()
                status.config(text=str(e))
                if not isinstance(e,sd.PortAudioError):return
    start=button('Включить звук',toggle)
    status=label('Для начала выберите WASAPI и режим «Авто».')
    test=button('Записать 5 секунд • оригинал и результат в WAV',record)
    panel=tk.Frame(tabs,bg=bg)
    tabs.add(panel,text=' Эффекты ')
    rack=ttk.Notebook(panel)
    from localvoice import VoicePanel,Engine
    voice=VoicePanel(rack,mic,bg,fg,accent,card)
    voice.channels(tabs.nametowidget(tabs.tabs()[0]))
    def route_channels(i,j):
        im,om=voice.inputMode.get(),voice.outputMode.get()
        ic=devices[i]['max_input_channels']
        oc=devices[j]['max_output_channels']
        nc=2 if (voice.enabled.get() or im in ('Левый → оба','Правый → оба','Оба → центр')) and im!='Моно' and ic>=2 else 1
        no=2 if om!='Моно' and oc>=2 else 1
        text=('Моно' if nc==1 else 'Стерео')+' → '+('моно' if no==1 else 'стерео')
        if nc==1 and no==2:text+=' • голос слева и справа'
        if nc==2 and no==1:text+=' • сумма левого и правого каналов'
        if im=='Стерео' and nc==1:text+=' • вход работает в моно'
        if om=='Стерео' and no==1:text+=' • выход работает в моно'
        if im in ('Левый → оба','Правый → оба','Оба → центр'):
            if nc==2:text=im.split(' →')[0]+(' → оба канала' if no==2 else ' → моно')
            else:text+=' • доступен один вход'
        return nc,no,text
    def select_stage(n):
        tabs.select(1);rack.select(0);voice.pages.select(n);area.yview_moveto(0)
    mixer=Mixer(left,side,history,headline,footer,voice,select_stage)
    rack.pack(fill='both',expand=True)
    panel=tk.Frame(rack,bg=bg)
    rack.add(panel,text='Голос')
    label('Для этой цепочки отключите LocalVoice на его вкладке.',accent)
    fx=check('Обработка • срез низких частот и мягкий ограничитель')
    tone=select(['Голос • исходный тембр','Бархатный бас','Речь • больше ясности','Студийный • мягкий голос'])
    comp=check('Компрессия голоса')
    gain=slider('Усиление, дБ',-15,18,3)
    gate=slider('Порог подавления тихих звуков, дБ • −80 выключает эффект',-80,-25,-57)
    label('Студийный тембр смягчает свистящие звуки. Обработка голоса включает эквалайзер. Шумоподавление работает отдельно.')
    panel=tk.Frame(rack,bg=bg)
    rack.add(panel,text='Эквалайзер')
    label('Эквалайзер Focus работает при отключённом LocalVoice.',accent)
    eqon=check('Эквалайзер • ±9 дБ')
    label('Частоты в Гц • двойной щелчок возвращает полосу к нулю',accent)
    grid=tk.Frame(panel,bg=bg);grid.pack()
    sliders=[]
    for i,f in enumerate(bands):
        scale=tk.Scale(grid,from_=9,to=-9,length=195,width=14,bg=bg,fg=fg,troughcolor='#17191b',highlightthickness=0)
        scale.grid(row=0,column=i,padx=3)
        scale.bind('<Double-Button-1>',lambda e,w=scale:(w.set(0),'break')[1])
        tk.Label(grid,text=str(f),bg=bg,fg=accent).grid(row=1,column=i)
        sliders.append(scale)
    def curve(values):
        for w,g in zip(sliders,values):w.set(g)
        eqon.set(True)
    def eq_values():return [w.get() for w in sliders]
    button('Ровно • сбросить полосы',lambda:curve([0]*10))
    button('AM8 • мягкая речь',lambda:curve([-3,-1,1,-1,0,1,1,0,-1,0]))
    button('Разборчивость',lambda:curve([-3,-2,-1,-1,0,1,2,1,0,0]))
    button('Выбрать модель и сохранить',lambda:tabs.select(2))
    label('Включите обработку на странице «Голос». Для сравнения снимите галочку эквалайзера. При перегрузке уменьшите усиление.')
    panel=tk.Frame(rack,bg=bg)
    rack.add(panel,text='Шум')
    label('Внешний VST3 • только обычная цепочка Focus',accent)
    label('Для встроенного RNNoise откройте LocalVoice → Шум и щелчки. Для внешнего VST3 отключите LocalVoice. Скачайте Windows x64, распакуйте ZIP и выберите VST3 из официального выпуска.')
    import webbrowser
    from tkinter import filedialog
    url='https://github.com/werman/noise-suppression-for-voice/releases'
    button('Открыть выпуски на GitHub',lambda:webbrowser.open(url))
    vst_path=''
    def pick(folder=False):
        global vst_path
        if stream is not None:
            hint.config(text='Сначала остановите звук на вкладке микрофона.');return
        path=filedialog.askdirectory() if folder else filedialog.askopenfilename(filetypes=[('VST3','*.vst3')])
        if path and path.lower().endswith('.vst3'):
            vst_path=path
            hint.config(text=path)
            noise.set(True)
        elif path:hint.config(text='Выберите саму папку с расширением .vst3')
    button('Выбрать файл .vst3',pick)
    button('Выбрать пакет-папку .vst3',lambda:pick(True))
    label('VST3 работает при отключённом LocalVoice.',accent)
    noise=check('Подавлять шум перед обработкой голоса',False)
    hint=label('Плагин не выбран')
    label('Изменения вступят в силу при следующем запуске звука. Используйте 48 кГц. Задержка плагина от 30 мс сверх оценки драйвера. Выбирайте только доверенный файл.')
    label('Тест • запишите паузу с щелчками и фразу с печатью. Для сравнения отключите шумоподавление и перезапустите звук.')
    panel=tk.Frame(tabs,bg=bg)
    tabs.add(panel,text='Модели')
    label('Профиль обработки • текущий вход',accent)
    label('Введите первые буквы или выберите из списка. Можно добавить свою марку и модель.')
    brand=select([])
    brand.configure(state='normal')
    label('Модель')
    modelbox=select([])
    variant=select(['Стартовый','Студийный • запись и стримы'])
    variant.current(1)
    modelbox.configure(state='normal')
    from pathlib import Path
    import json
    db=Path(__file__).with_name('profiles.json')
    profiles={}
    label('Эти пресеты работают при отключённом LocalVoice.',accent)
    model_notice=label('Стартовые настройки ориентировочные. Выбор профиля не переключает устройство.')
    try:
        if db.exists():
            profiles=json.loads(db.read_text(encoding='utf8'))
            validate(profiles)
    except Exception:
        profiles={}
        model_notice.config(text='Ошибка profiles.json. Перед сохранением сделайте резервную копию.')
    second=db.with_name('studio_profiles.json')
    studio={}
    try:
        if second.exists():
            studio=json.loads(second.read_text(encoding='utf8'))
            validate(studio)
    except Exception:
        studio={}
        model_notice.config(text='Не удалось прочитать studio_profiles.json')
    def brands(e=None):
        items=sorted(set(catalog)|set(profiles)|set(studio),key=str.casefold)
        brand['values']=[x for x in items if brand.get().strip().casefold() in x.casefold()]
        modelbox.set('')
        models()
    def models(e=None):
        b=canonical(brand.get(),list(catalog)+list(profiles)+list(studio))
        items=sorted(set(catalog.get(b,{}))|set(profiles.get(b,{}))|set(studio.get(b,{})))
        modelbox['values']=[x for x in items if modelbox.get().strip().casefold() in x.casefold()]
    def selected():
        b=canonical(brand.get(),list(catalog)+list(profiles)+list(studio))
        m=canonical(modelbox.get(),list(catalog.get(b,{}))+list(profiles.get(b,{}))+list(studio.get(b,{})))
        return b,m
    def apply_profile(default=False):
        b,m=selected()
        if not b or not m:
            model_notice.config(text='Укажите марку и модель.')
            return
        pro=variant.current()==1
        saved=(studio if pro else profiles).get(b,{}).get(m)
        values=saved if saved and not default else catalog.get(b,{}).get(m,neutral)
        if pro and (default or not saved):
            values=[True,min(3,values[1]),min(-60,values[2]),True,3]
        enabled,g,t,c,v,*extra=values
        curve(extra[1] if extra else [0]*10)
        eqon.set(extra[0] if extra else True)
        fx.set(enabled);gain.set(g);gate.set(t);comp.set(c);tone.current(v)
        kind='Личный' if saved and not default else ('Стартовый' if m in catalog.get(b,{}) else 'Универсальный')
        if pro:kind='Студийный • личный' if saved and not default else 'Студийный'
        model_notice.config(text=f'{kind} профиль • {b} {m} • {g} дБ • порог {t} дБ')
    def store_profile():
        b,m=selected()
        if not b or not m:
            model_notice.config(text='Укажите марку и модель.')
            return
        group=studio if variant.current()==1 else profiles
        new={**group,b:{**group.get(b,{}),m:[fx.get(),gain.get(),gate.get(),comp.get(),tone.current(),eqon.get(),eq_values()]}}
        try:
            save_db(second if variant.current()==1 else db,new)
        except Exception as exc:
            model_notice.config(text=str(exc));return
        group.update(new)
        brand.set('');brands();brand.set(b);models();modelbox.set(m)
        model_notice.config(text=f'Сохранено • {b} {m}')
    def show_all():
        brand.set('');brands();brand.focus_set()
    brand.bind('<KeyRelease>',brands)
    brand.bind('<<ComboboxSelected>>',brands)
    modelbox.bind('<KeyRelease>',models)
    brands();brand.set('FIFINE');models();modelbox.set('AM8')
    button('Применить профиль',apply_profile)
    button('Настроить эффекты',lambda:tabs.select(1))
    button('Сохранить текущие настройки для этой модели',store_profile)
    button('Вернуть базовые параметры выбранного профиля',lambda:apply_profile(True))
    button('Очистить поиск и показать все марки',show_all)
    label('Сохраняются усиление, порог, тембр, эквалайзер, компрессия и включение обработки. Изменения слышны сразу после применения.')
    panel=tk.Frame(tabs,bg=bg)
    tabs.add(panel,text='Камера')
    label('02    КАМЕРА    /    Предпросмотр в отдельном окне',accent)
    cam=select(['Камера '+str(i) for i in range(10)])
    mode=select(['Авто • 720p → 360p при перегрузке','Экономичный • 360p','Сбалансированный • 540p','Студийный • до 1080p'])
    key=select(['Без замены фона','Зелёный фон','ИИ • отделение человека','Человек и кресло • кисть + ИИ','ИИ • размытие фона'])
    key.current(0)
    speed=slider('Цель FPS • перезапустите камеру после изменения',30,120,30)
    mirror=check('Зеркальное отражение',False)
    panelcam=panel
    panel=tk.Frame(tabs,bg=bg)
    tabs.add(panel,text=' Цвет ')
    label('КОРРЕКЦИЯ КАМЕРЫ',accent)
    offset=slider('Яркость',-60,60,0)
    contrast=slider('Контраст, %',60,140,100)
    saturation=slider('Насыщенность, %',0,160,100)
    warmth=slider('Баланс • холоднее / теплее',-30,30,0)
    button('Сбросить цвет',lambda:[w.set(v) for w,v in zip((offset,contrast,saturation,warmth),(0,100,100,0))])
    panel=panelcam
    sharp=check('Лёгкая резкость',False)
    smooth=check('Смягчить цифровой шум',False)
    telemetry='Нет видеопотока'
    radius=slider('Радиус кисти для кресла',2,45,12)
    track=check('Следить за смещением кресла • эксперимент',False)
    label('Слева закрасьте кресло левой кнопкой. Правая стирает. В окне видео S — запомнить, L — загрузить, C — очистить. Английская раскладка.')
    light=check('Осветлять тёмные кадры')
    virtual=check('Вывод в OBS Virtual Camera',False)
    stop=threading.Event();messages=queue.Queue();worker=None
    def video(index,quality,send,target):
        global telemetry
        cap=vc=model=reader=None
        halt=threading.Event()
        frames_in=queue.Queue(1)
        telemetry='Проверка камеры…' 
        try:
            import cv2 as cv
            cv.setNumThreads(1)
            cap=cv.VideoCapture(index,cv.CAP_DSHOW)
            if not cap.isOpened():cap.release();cap=cv.VideoCapture(index)
            if not cap.isOpened():raise RuntimeError('Камера недоступна')
            h=[720,360,540,1080][quality]
            negotiate(cv,cap,h,target,quality==0)
            reported=cap.get(cv.CAP_PROP_FPS)
            output_rate=min(target,reported) if 1<=reported<=240 else target
            tick=time.perf_counter();frames=0;lastpreview=0;avg=0;cached=None;step=2;exposure=1.
            slow=0
            name='Before | After   -   Esc'
            cv.namedWindow(name)
            import os
            path='chair-'+str(index)+'.png'
            chair=None
            previous=None
            last=None
            def paint(event,x,y,flags,param):
                nonlocal last
                if chair is None or options[0]!=3:return
                if not 0<=x<500 or not flags&3:
                    last=None
                    return
                point=(x,y)
                cv.line(chair,last or point,point,255 if flags&1 else 0,2*options[2])
                last=point
            cv.setMouseCallback(name,paint)
            reader=threading.Thread(target=capture_loop,args=(cap,frames_in,halt),daemon=True)
            reader.start()
            deadline=0
            while not stop.is_set():
                try:raw,input_fps=frames_in.get(timeout=3)
                except queue.Empty:raise RuntimeError('Камера не отвечает')
                if raw is None:raise RuntimeError('Нет кадра')
                begin=time.perf_counter()
                if begin<deadline-.001:continue
                deadline=max(begin,deadline)+1/target
                height=min(h,raw.shape[0]);w=2*round(height*raw.shape[1]/raw.shape[0]/2)
                src=raw if raw.shape[:2]==(height,w) else cv.resize(raw,(w,height));img=src
                k,bright,brush,follow,detail,denoise,flip,lightness,c,sat,temp=options
                if flip:src=img=cv.flip(src,1)
                small=cv.resize(src,(500,int(500*height/w)))
                if chair is None or chair.shape!=small.shape[:2]:
                    chair=np.zeros(small.shape[:2],np.uint8)
                    previous=None
                gray=cv.cvtColor(small,cv.COLOR_BGR2GRAY)
                if k==3 and follow and previous is not None and last is None:
                    points=cv.goodFeaturesToTrack(previous,80,.01,6,mask=chair)
                    if points is not None and len(points)>=5:
                        nxt,ok,err=cv.calcOpticalFlowPyrLK(previous,gray,points,None)
                        shift=(nxt-points).reshape(-1,2)[(ok.ravel()==1)&(err.ravel()<20)]
                        if len(shift)>=5:
                            dx,dy=np.median(shift,axis=0)
                            if abs(dx)+abs(dy)<40:
                                chair=cv.warpAffine(chair,np.float32([[1,0,round(float(dx))],[0,1,round(float(dy))]]),(500,len(gray)),flags=cv.INTER_NEAREST)
                previous=gray
                if bright:
                    mean=cv.mean(gray)[0]
                    exposure=.92*exposure+.08*min(1.8,max(1,105/max(mean,1)))
                    img=cv.convertScaleAbs(img,alpha=exposure)
                if (lightness,c,temp)!=(0,100,0):
                    lut=(np.arange(256,dtype=np.float32)-128)*(c/100)+128+lightness
                    img=cv.LUT(img,np.clip(lut[:,None]+np.array([-temp,0,temp]),0,255).astype('uint8').reshape(256,1,3))
                if sat!=100:
                    mono=cv.cvtColor(cv.cvtColor(img,cv.COLOR_BGR2GRAY),cv.COLOR_GRAY2BGR)
                    img=cv.addWeighted(img,sat/100,mono,1-sat/100,0)
                if denoise:img=cv.GaussianBlur(img,(3,3),.65)
                if detail:img=cv.addWeighted(img,1.32,cv.GaussianBlur(img,(3,3),1),-.32,0)
                if k:
                    if k==1:
                        mask=1-cv.inRange(cv.cvtColor(img,cv.COLOR_BGR2HSV),(35,50,25),(90,255,255)).astype('float32')/255
                    else:
                        if model is None:
                            import mediapipe as mp
                            model=mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=1)
                        if cached is None or frames%step==0:
                            cached=model.process(cv.cvtColor(small,cv.COLOR_BGR2RGB)).segmentation_mask.copy()
                        mask=cv.resize(cached,(w,height))
                    if k==3:
                        green=cv.inRange(cv.cvtColor(img,cv.COLOR_BGR2HSV),(35,50,25),(90,255,255))
                        protected=cv.resize(chair,(w,height))
                        mask=combine(mask,green,protected)
                    a=cv.GaussianBlur(mask,(5,5),0)
                    back=cv.resize(cv.GaussianBlur(cv.resize(img,(96,54)),(11,11),3),(w,height)) if k==4 else np.full_like(img,(49,32,25))
                    img=cv.blendLinear(img,back,a,1-a)
                if send:
                    import pyvirtualcam as pv
                    if vc is None:vc=pv.Camera(width=w,height=height,fps=output_rate,fmt=pv.PixelFormat.BGR,backend='obs')
                    vc.send(img if (vc.width,vc.height)==(w,height) else cv.resize(img,(vc.width,vc.height)))
                    sending.set()
                if k==3:
                    pixels=chair>0
                    small[pixels]=small[pixels]*.5+np.array([120,50,110])
                if begin-lastpreview>=1/25:
                    lastpreview=begin
                    cv.imshow(name,np.hstack((small,cv.resize(img,(500,len(small))))))
                action=cv.waitKey(1)&255
                if action==27 or cv.getWindowProperty(name,cv.WND_PROP_VISIBLE)<1:break
                if k==3:
                    if action==99:chair.fill(0)
                    if action==115:messages.put('Маска сохранена' if cv.imwrite(path,chair) else 'Ошибка записи')
                    if action==108:
                        saved=cv.imread(path,0) if os.path.exists(path) else None
                        if saved is not None:chair=cv.resize(saved,(500,len(small)))
                        else:messages.put('Нет маски для этой камеры')
                now=time.perf_counter();frames+=1
                avg=.93*avg+.07*(now-begin)
                if now-tick>=1:
                    telemetry=f'Вход {input_fps:.1f} FPS\nОбработка {frames/(now-tick):.1f} FPS\n{w} × {height}'
                    if quality==0 and avg>.82/target:
                        if k>=2 and step<4:step+=1
                        elif h>360:h=540 if h>540 else 360
                    tick=now;frames=0

            messages.put('Камера выключена')
        except Exception as e:messages.put(str(e))
        finally:
            sending.clear()
            halt.set()
            if reader is not None:reader.join(timeout=1)
            if cap is not None and (reader is None or not reader.is_alive()):cap.release()
            if vc:vc.close()
            if model:model.close()
            if cap is not None:cv.destroyAllWindows()
    def camera():
        global worker
        if worker and worker.is_alive():stop.set();return
        stop.clear();worker=threading.Thread(target=video,args=(cam.current(),mode.current(),virtual.get(),speed.get()),daemon=True);worker.start()
        info.config(text='Для остановки нажмите Esc в окне видео.')
    button('Включить / остановить камеру',camera)
    info=label('Слева оригинал, справа результат.')
    panel=tk.Frame(tabs,bg=bg)
    tabs.add(panel,text=' Эфир ')
    tabs.select(1)
    label('FOCUS    /    OBS + Discord',accent)
    label('Выберите физический микрофон и камеру на их вкладках. Перед запуском выключите отдельные потоки.')
    sources=label('')
    button('LocalVoice   /   Настроить по голосу',lambda:(tabs.select(1),rack.select(0)))
    label('Выход обработанного микрофона • Virtual Audio Cable / VB-CABLE',accent)
    route=select(['Выберите выход']+names(outs))
    def sync_route(source,target):
        target.current(source.current())
    route.bind('<<ComboboxSelected>>',lambda e:sync_route(route,dest))
    dest.bind('<<ComboboxSelected>>',lambda e:sync_route(dest,route))
    label('В OBS и Discord выберите ту же линию VAC (например Line 1). Для CABLE Input выберите CABLE Output. Камера — OBS Virtual Camera.')
    noise_error=''
    sending=threading.Event()
    def is_cable(name):
        s=name.casefold()
        return 'virtual audio cable' in s or 'virtual audio cab' in s or ('cable' in s and ('input' in s or 'vb-audio' in s))
    def cable_for(i):
        matches=[n for n,j in enumerate(outs,1) if devices[j]['hostapi']==devices[i]['hostapi'] and is_cable(devices[j]['name'])]
        if dest.current()>0:
            return dest.current() if dest.current() in matches else None
        return matches[0] if len(matches)==1 else None
    def voice_only():
        if stream is not None:
            toggle();notice.config(text='Звук остановлен');return
        broadcast(False)
    def broadcast(with_video=True):
        if stream is not None or (with_video and worker and worker.is_alive()):
            notice.config(text='Сначала остановите активные потоки.');return
        if mic.current()<0 or is_cable(devices[ins[mic.current()]]['name']):
            notice.config(text='Выберите физический микрофон.');return
        n=cable_for(ins[mic.current()])
        if not n:
            notice.config(text='Выберите линию VAC или VB-CABLE с тем же интерфейсом, что у микрофона (например WASAPI). После установки кабеля перезапустите Focus.');return
        dest.current(n);route.current(n)
        toggle()
        if stream is None:
            notice.config(text=status.cget('text'));return
        if not with_video:
            notice.config(text='Передача звука включена.');return
        virtual.set(True)
        notice.config(text='Если видео не запустилось, звук продолжает передаваться. Для остановки обоих потоков нажмите «Остановить всё».')
        camera()
    def end_all():
        stop.set()
        if stream is not None:toggle()
        notice.config(text='Остановка потоков…')
    voice_button=button('Включить звук',voice_only)
    button('Запустить звук и видео',broadcast)
    button('Остановить всё',end_all)
    state_label=label('',accent)
    notice=label('')
    video_note=label('')
    stored={}
    pref=Path(__file__).with_name('workspace.json')
    combos=dict(mic=mic,dest=dest,block=block,tone=tone,cam=cam,mode=mode,key=key)
    controls=dict(autoStart=autoStart,fx=fx,gain=gain,gate=gate,comp=comp,eqon=eqon,speed=speed,mirror=mirror,
        offset=offset,contrast=contrast,saturation=saturation,warmth=warmth,sharp=sharp,
        smooth=smooth,radius=radius,track=track,light=light,virtual=virtual)
    controls.update({'band'+str(i):w for i,w in enumerate(sliders)})
    try:
        stored=json.loads(pref.read_text('utf8'))
        if not isinstance(stored,dict):stored={}
        for k,w in combos.items():
            if stored.get(k) in w['values']:w.set(stored[k])
        route.current(dest.current())
        for k,w in controls.items():
            if type(stored.get(k)) in (int,float,bool):w.set(stored[k])
        if isinstance(stored.get('vst'),str) and stored['vst'].lower().endswith('.vst3'):
            vst_path=stored['vst'];hint.config(text=vst_path)
            noise.set(stored.get('useVst') is True)
    except (ValueError,OSError,AttributeError,tk.TclError):pass
    initial_pair=(mic.get(),dest.get())
    def start_saved():
        if not autoStart.get() or stream is not None or not stored:return
        if (mic.current()>=0 and dest.current()>0 and mic.get()==stored.get('mic') and dest.get()==stored.get('dest')
            and names(ins).count(mic.get())==names(outs).count(dest.get())==1
            and not is_cable(devices[ins[mic.current()]]['name']) and is_cable(devices[outs[dest.current()-1]]['name'])):
            toggle()
        else:status.config(text='Автостарт пропущен. Проверьте сохранённый микрофон и выход VAC.')
    def save_workspace():
        data={k:w.get() for k,w in {**combos,**controls}.items()}
        if stream is None and (mic.get(),dest.get())==initial_pair:
            for k in ('mic','dest'):
                if stored.get(k) and stored[k] not in combos[k]['values']:data[k]=stored[k]
        data.update(vst=vst_path,useVst=noise.get())
        try:
            tmp=pref.with_suffix('.tmp')
            tmp.write_text(json.dumps(data,ensure_ascii=False),'utf8')
            tmp.replace(pref)
        except OSError:
            from tkinter import messagebox
            messagebox.showwarning('Focus','Не удалось записать workspace.json')
    def restore_window():
        root.deiconify()
        root.lift()
        root.focus_force()
    def hide_minimized(event):
        if event.widget==root and root.state()=='iconic' and tray_ok:root.withdraw()
    if tray_ok:root.bind('<Unmap>',hide_minimized,add='+')
    def update():
        global settings,options,peak
        if tray:
            cmd=tray.trayPoll(0 if stream is None or not stream.active else 2 if muted else 1)
            if cmd==1:restore_window()
            elif cmd==2 and stream is not None:silence()
            elif cmd==4 and stream is not None:toggle()
            elif cmd==3:
                root.after_idle(finish)

        voice.update()
        badge.config(text=('Эффекты → LocalVoice   •   '+('До' if voice.v[2].get() else 'После')+'   /   '+voice.info.cget('text') if voice.enabled.get() else 'Обычные эффекты Focus'))
        settings=(fx.get(),gain.get(),gate.get(),comp.get(),tone.current(),tuple(eq_values()) if eqon.get() else None);options=(key.current(),light.get(),radius.get(),track.get(),sharp.get(),smooth.get(),mirror.get(),offset.get(),contrast.get(),saturation.get(),warmth.get())
        if stream is None:
            hint_channels=route_channels(ins[mic.current()],outs[dest.current()-1])[2] if mic.current()>=0 and dest.current()>0 else 'Выберите вход и выход'
            if voice.routeText.get()!=hint_channels:voice.routeText.set(hint_channels)
        running=stream is not None and stream.active
        mixer.draw(running,muted,test_rate if running else 0,mic.get(),dest.get())
        signal.config(text='Голос заглушён' if muted else ('Мониторинг' if running else 'Микрофон выключен'))
        voice_button.config(text=start.cget("text"))
        route.config(state="disabled" if stream is not None else "readonly")
        dest.config(state="disabled" if stream is not None else "readonly")
        transport.config(text=start.cget('text'))
        moving=worker and worker.is_alive()
        stats.config(text=telemetry if moving else 'Нет видеопотока')
        livecam.config(text='Остановить камеру' if moving else 'Запустить камеру')
        if epoch is not None:clock.config(text=stamp())
        if stream is not None:status.config(text=noise_error or ('VST3 включён • ' if active_noise else '')+f'Драйвер {sum(stream.latency)*1000:.1f} мс • События буфера {errors}')
        while not messages.empty():info.config(text=messages.get())
        sources.config(text=mic.get()+'  /  '+cam.get())
        audio_text=('Заглушён' if muted else devices[stream.device[1]]['name']) if running else 'Выключен'
        state_label.config(text='Звук • '+audio_text+'\nВидео • '+('OBS Virtual Camera' if sending.is_set() else 'Нет виртуального потока'))
        video_note.config(text=noise_error or info.cget('text'))
        root.focus_timer=root.after(100,update)
    def finish():
        root.after_cancel(root.focus_timer)
        voice.editor.close()
        save_workspace()
        voice.update()
        if tray:tray.trayClose()
        root.destroy()
    root.protocol('WM_DELETE_WINDOW',finish)
    import sys
    def show_loud():
        select_stage(4)
        voice.editor.show()
    if '--loudmax' in sys.argv:root.after(300,show_loud)
    if '--effects' in sys.argv:root.after(300,lambda:(select_stage(0),voice.fx.open(0)))
    if '--no-audio' not in sys.argv and stored:root.after_idle(start_saved)
    if hidden_start and tray_ok:root.withdraw()
    update();root.mainloop();stop.set()
    if stream is not None:stream.close()

    if voice.engine:voice.engine.close()
