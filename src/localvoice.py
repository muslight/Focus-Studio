import ctypes as C
import json
from pathlib import Path
import tkinter as tk
from tkinter import ttk
import numpy as np

home=Path(__file__).resolve().parent
def data_folder(app):
    """Portable copies retain their original file layout."""
    if not (app/'machine-install.txt').is_file():return app
    import os
    base=Path(os.environ['LOCALAPPDATA'])
    folder=base/'Focus Studio'
    folder.mkdir(exist_ok=True,parents=True)
    old=base/'Programs'/'Focus Studio'
    marker=folder/'imported-013.flag'
    if old.is_dir() and not marker.exists() and old!=app:
        files=['workspace.json','localvoice.json','profiles.json','studio_profiles.json','studio_fx.json','loudmax.json']
        for name in files:
            src=old/name
            dest=folder/name
            if dest.exists() or not src.is_file():continue
            try:
                content=src.read_bytes()
                with dest.open('xb') as f:f.write(content)
            except FileExistsError:continue
            except OSError:break
        else:marker.touch()
    return folder

dll=C.CDLL(str(home/'FocusVoiceFX.dll'))
ptr=C.c_void_p
for name,res,args in [
 ('reduction',C.c_double,[ptr]),('createVoice',ptr,[C.c_int]*3),('destroyVoice',None,[ptr]),
 ('rnSetVad',None,[ptr]+[C.c_int]*4),('rnVadStats',C.c_int,[ptr]),
 ('rnSetMix',None,[ptr,C.c_int,C.c_int]),
 ('rnText',C.c_char_p,[ptr]),('rnState',C.c_int,[ptr]),
 ('progress',C.c_int,[ptr,ptr]),('calibrate',None,[ptr,C.c_int]),
 ('render',None,[ptr,ptr,ptr,C.c_uint,ptr])]:
    fn=getattr(dll,name)
    fn.restype=res
    fn.argtypes=args

models=['Любой микрофон • USB / XLR','FIFINE AM8','Shure MV7','RØDE PodMic','Audio-Technica AT2020','Гарнитура','Встроенный микрофон']
tips=['Оставьте привычное расстояние до микрофона.']+['Говорите в торец с 8–15 см, немного под углом.']*3+['Говорите в переднюю сторону с 15–25 см.','Разместите капсюль сбоку от рта.','Не закрывайте микрофон у экрана.']
errors={-2:'Мало речи. Говорите не менее трёх секунд.',-3:'Сильный фон. Подойдите ближе и повторите.',-4:'Перегрузка. Уменьшите усиление на входе.',-5:'Сигнал слишком слабый. Проверьте вход.'}
baseline=[-65,0,0,0,-19,0,-100]
defaults=[1,0,0,0,1,1,1,0,0,0,0,0,0,-14,3,6,122,-1]
ranges=[(0,1)]*3+[(0,100)]+[(0,1)]*6+[(-9,9)]*3+[(-40,0),(1,10),(1,100),(30,800),(-12,0)]
presets=['В стиле SM7B','Естественная речь','Подкаст','Радио • диктор','Ясная речь','Тёплый рассказ']
hints=['Мягкий верх и плотный низ','Минимальная компрессия','Присутствие на 2,8 кГц','Плотная подача для эфира','Акцент на согласных','Мягкая подача для чтения']
# EQ offsets, threshold, ratio, attack, release, ceiling
tuning=[(0,0,0,-11,1.38,22,155,-1.5),(0,0,0,-8,1.16,28,165,-1),
 (.6,.2,-.6,-14,1.55,18,145,-1.5),(1.6,.6,.35,-15,1.8,14,145,-1.5),
 (-1.6,.7,1.2,-11,1.3,18,130,-1), (1.7,.1,-1.5,-12,1.35,25,180,-1.5)]
def params(values,profile=baseline,index=0):
    v=list(values)
    p=list(profile)
    if index:
        bass,mid,high,th,ratio,attack,release,cap=tuning[index]
        if not v[7]:
            p[2]+=bass;p[3]+=high
            v[7]=1;v[10:13]=[p[2],mid,p[3]]
        if not v[8]:v[8]=1;v[13:17]=[th,ratio,attack,release]
        if not v[9]:v[9]=1;v[17]=cap
    return (C.c_double*26)(*v,*p,int(index==2 and values[4] and not values[7]))


class Engine:
    def __init__(self,rate,nc,rn):
        self.rate=rate;self.nc=nc
        self.handle=dll.createVoice(rate,nc,int(rn))
        if not self.handle:raise ValueError('Нужны 44,1 или 48 кГц')
    def run(self,data,settings):
        if data.ndim!=2 or data.shape[1]!=self.nc or data.dtype!=np.float32:raise ValueError('Неверный формат входного буфера')
        y=data.T.copy(order='C')
        render=dll.renderStudio if hasattr(settings,"fx") else dll.render
        render(self.handle,y.ctypes.data,y[1].ctypes.data if len(y)==2 else None,len(data),settings,*([settings.fx] if hasattr(settings,"fx") else []))
        return y.T
    def close(self):
        if self.handle:dll.destroyVoice(self.handle);self.handle=None

class VoicePanel:
    def __init__(self,rack,mic,bg,fg,accent,card,path=home/'localvoice.json'):
        self.mic,self.path=mic,path
        self.engine=None
        self.busy=False
        self.profiles={}
        self.key=None
        self.saved=None
        self.index=0
        self.bank={}
        self.preset=tk.StringVar(value=presets[0])
        try:
            d=json.loads(path.read_text('utf8'))
            if isinstance(d,dict) and isinstance(d.get('profiles'),dict):self.profiles=d['profiles']
            else:d={}
        except (OSError,ValueError):d={}
        self.enabled=tk.BooleanVar(value=d.get('enabled',True))
        self.rn=tk.BooleanVar(value=d.get('rn',False))
        self.rn_mix=tk.IntVar(value=85)
        self.rn_speech=tk.IntVar(value=0)
        self.vad=tk.BooleanVar(value=False)
        self.threshold=tk.IntVar(value=50)
        self.grace=tk.IntVar(value=20)
        self.retro=tk.IntVar(value=0)
        self.vadInfo=tk.StringVar()
        self.vadwin=None
        modes=('Авто','Моно','Стерео')
        inputs=modes+('Левый → оба','Правый → оба','Оба → центр')
        def mode(key,old):
            value=d.get(key,old)
            return tk.StringVar(value=value if value in (inputs if key=="inputMode" else modes) else 'Авто')
        self.inputMode=mode('inputMode','Стерео' if d.get('stereo') else 'Моно' if 'stereo' in d else 'Авто')
        self.outputMode=mode('outputMode','Стерео' if d.get('stereo') else 'Авто')
        self.channelBoxes=[]
        self.routeText=tk.StringVar()
        def channels(parent):
            bar=tk.Frame(parent,bg=bg);bar.pack(fill='x',padx=16,pady=4)
            for name,var in [('Вход',self.inputMode),('Выход',self.outputMode)]:
                tk.Label(bar,bg=bg,fg=fg,text=name).pack(side='left',padx=(0,6))
                combo=ttk.Combobox(bar,state='readonly',values=inputs if var is self.inputMode else modes,textvariable=var,width=16 if var is self.inputMode else 10)
                combo.pack(side='left',padx=(0,14))
                self.channelBoxes.append(combo)
            line(parent,'',accent).configure(textvariable=self.routeText)
        self.channels=channels
        self.v=[(tk.IntVar if i<10 else tk.DoubleVar)(value=x) for i,x in enumerate(defaults)]
        box=tk.Frame(rack,bg=bg)
        rack.add(box,text='LocalVoice')
        def line(parent,text,color=fg):
            w=tk.Label(parent,text=text,wraplength=550,justify='left',bg=bg,fg=color)
            w.pack(anchor='w',padx=16,pady=3)
            return w
        def check(parent,text,var):
            w=tk.Checkbutton(parent,text=text,variable=var,bg=bg,fg=fg,activebackground=card,activeforeground=accent,disabledforeground='#adb7c1',selectcolor=bg)
            w.pack(anchor='w',padx=13,pady=1)
            return w
        self.mode=check(box,'Обработка LocalVoice',self.enabled)
        self.note=line(box,'',accent)
        pages=self.pages=ttk.Notebook(box)
        pages.pack(fill='both',expand=True,padx=8)
        def page(title):
            f=tk.Frame(pages,bg=bg)
            pages.add(f,text=title)
            return f
        main=page('Профиль')
        self.model=ttk.Combobox(main,values=models,state='readonly',width=52)
        self.model.pack(anchor='w',padx=16,pady=6,fill='x')
        self.model.current(0)
        self.tip=line(main,'')
        self.start=tk.Button(main,text='Настроить по голосу  •  22 с',command=self.listen,bg='#176099',fg=fg,relief='flat',pady=6)
        self.start.pack(fill='x',padx=16,pady=5)
        self.bar=ttk.Progressbar(main,maximum=22,style='Horizontal.TProgressbar')
        self.bar.pack(fill='x',padx=16)
        self.msg=line(main,'Сначала 2 с тишины, затем 20 с обычной речи.',accent)
        self.result=line(main,'')
        self.warm=check(main,'Тембр SM7B и выравнивание расстояния',self.v[0])
        self.level=check(main,'Выравнивание расстояния',self.v[1])
        check(main,'До  •  исходный сигнал без лимитера',self.v[2])
        strip=tk.Frame(main,bg='#202225')
        strip.pack(fill='x',padx=16,pady=(14,4))
        self.readouts=[]
        for i,name in enumerate(['Порог','Сжатие','Атака','Возврат','Потолок']):
            strip.columnconfigure(i,weight=1,uniform='dynamics')
            tk.Label(strip,text=name,fg='#adb7c1',bg=strip['bg']).grid(row=0,column=i,pady=(8,0))
            value=tk.Label(strip,text='',fg=accent,bg=strip['bg'],font=('Consolas',11))
            value.grid(row=1,column=i,pady=(0,8))
            self.readouts.append(value)
        self.detail=line(main,'')
        noise=page('Шум и щелчки')
        self.rnb=check(noise,'RNNoise  •  встроенное подавление шума',self.rn)
        tk.Button(noise,text='Настроить RNNoise  •  детектор речи VAD…',command=self.show_vad,bg=card,fg=accent,relief='flat',pady=5).pack(fill='x',padx=16,pady=2)
        for var,caption in [(self.rn_mix,'Сила шумоподавления, %'),(self.rn_speech,'Сохранение голоса, %')]:
            slider=tk.Scale(noise,variable=var,label=caption,from_=0,to=100,resolution=1,orient='horizontal',bg=card,fg=fg,troughcolor='#17191b',highlightthickness=0,bd=0,sliderrelief='flat',activebackground=accent,sliderlength=16,width=12,length=510,command=lambda _:self.apply_rn())
            slider.pack(anchor='w',padx=16,pady=3,fill='x')
        row=tk.Frame(noise,bg=bg);row.pack(fill='x',padx=16,pady=4)
        for label,a,b in [('Мягко',55,65),('Баланс',75,35),('Сильнее',95,15),('Сброс • 85 / 0',85,0)]:
            tk.Button(row,text=label,command=lambda a=a,b=b:self.set_rn(a,b),bg=card,fg=fg,relief='flat',activebackground=accent,pady=4).pack(side='left',fill='x',expand=True,padx=2)
        line(noise,'Сила 0 % оставляет исходный звук с той же задержкой. Сохранение голоса ослабляет фильтр во время речи. Настройки сохраняются для этого микрофона.')
        self.channels(noise)
        tk.Button(noise,text='Сохранить профиль для Focus Direct  •  VST2',command=self.export_direct,bg=card,fg=fg,relief='flat',pady=4).pack(fill='x',padx=16,pady=2)
        self.info=line(noise,'',accent)
        def scale(parent,i,label,step=1):
            a,b=ranges[i]
            w=tk.Scale(parent,variable=self.v[i],label=label,resolution=step,from_=a,to=b,orient='horizontal',bg=card,fg=fg,troughcolor='#17191b',highlightthickness=0,bd=0,sliderrelief="flat",activebackground=accent,sliderlength=16,width=12,length=510)
            w.pack(anchor='w',padx=16,pady=4,fill='x')
        scale(noise,3,'Щелчки клавиатуры и мыши, %')
        line(noise,'0 % выключает фильтр. Попробуйте 65 %. Задержка около 11 мс. RNNoise добавляет ещё около 20 мс.')
        for j,(title,items) in enumerate([
          ('EQ',[(10,'Низ, дБ',.5),(11,'Середина, дБ',.5),(12,'Верх, дБ',.5)]),
          ('Компрессор',[(13,'Порог, дБFS',.5),(14,'Коэффициент',.01),(15,'Атака, мс',1),(16,'Восстановление, мс',1)]),
          ('Лимитер',[(17,'Потолок, дБFS',.1)])]):
            f=page(title)
            tk.Button(f,text=['Открыть параметрический EQ','Открыть многополосный компрессор','Открыть жёсткий лимитер'][j],command=lambda j=j:self.fx.open(j),bg='#176099',fg='white',relief='flat',pady=5).pack(fill='x',padx=16,pady=4)
            check(f,title+' включён',self.v[4+j])
            check(f,'Ручная настройка',self.v[7+j])
            line(f,'В автоматическом режиме ползунки не влияют на звук.',accent)
            for args in items:scale(f,*args)
        from loud_editor import Editor
        self.editor=Editor(f,self,dll,Engine,self.path.with_name('loudmax.json'))
        from studio_fx import Rack
        self.fx=Rack(self,dll,self.path.with_name('studio_fx.json'),main)
        self.update()
    def export_direct(self):
        import os,struct
        from tkinter import messagebox
        self.update()
        source={'Левый → оба':1,'Моно':1,'Правый → оба':2,'Оба → центр':3}.get(self.inputMode.get(),0)
        if self.outputMode.get()=='Моно' and not source:source=3
        config=[1301,source,int(self.rn.get()),self.rn_mix.get(),self.rn_speech.get(),*self.vad_values(),*self.settings]
        config[11]=0
        try:
            path=Path(os.environ['LOCALAPPDATA'])/'Focus Studio'/'Direct-v1.bin'
            path.parent.mkdir(exist_ok=True)
            tmp=path.with_suffix('.tmp')
            tmp.write_bytes(struct.pack('<35d',*config));tmp.replace(path)
        except (KeyError,OSError) as exc:
            messagebox.showerror('Focus Direct',str(exc));return
        messagebox.showinfo('Focus Direct','Сохранены основные эффекты LocalVoice, калибровка и RNNoise. Внешние плагины и три расширенных эффекта не экспортируются. Добавьте или перезагрузите Focus Direct в VST2-хосте на физическом микрофоне. Не дублируйте обработку через VAC.')
    def apply_rn(self):
        if self.engine:
            dll.rnSetMix(self.engine.handle,self.rn_mix.get(),self.rn_speech.get())
            dll.rnSetVad(self.engine.handle,*self.vad_values())
    def vad_values(self):
        return (int(self.vad.get()),self.threshold.get(),self.grace.get(),self.retro.get())
    def vad_preset(self,on):
        if not self.engine:self.rn.set(True)
        self.vad.set(on)
        if on:self.threshold.set(50);self.grace.set(20);self.retro.set(0)
        self.set_rn(100,0)
    def show_vad(self):
        if self.vadwin and self.vadwin.winfo_exists():
            self.vadwin.deiconify();self.vadwin.lift();return
        w=self.vadwin=tk.Toplevel(self.rnb)
        bg='#191c20';fg='#f1f3f5';blue='#58c5ed';card='#293039'
        w.title('Focus Studio  /  RNNoise');w.configure(bg=bg)
        w.transient(self.rnb.winfo_toplevel())
        def label(t,color=fg,font=('Segoe UI',10)):
            a=tk.Label(w,text=t,font=font,fg=color,bg=bg,anchor='w',justify='left')
            a.pack(fill='x',padx=20,pady=4);return a
        label('RNNoise   /   Детектор речи',fg,('Segoe UI',15,'bold'))
        row=tk.Frame(w,bg=bg);row.pack(fill='x',padx=18,pady=6)
        for name,on in [('Только RNNoise',False),('RNNoise + VAD',True)]:
            tk.Button(row,text=name,command=lambda x=on:self.vad_preset(x),relief='flat',bg=card,fg=blue,pady=5).pack(side='left',expand=True,fill='x',padx=2)
        label('Оба режима задают силу 100 % и сохранение голоса 0 %.', '#bac5cf')
        tk.Checkbutton(w,text='Приглушать паузы по вероятности речи',variable=self.vad,command=self.apply_rn,bg=bg,fg=fg,activebackground=bg,activeforeground=blue,selectcolor=card).pack(anchor='w',padx=16,pady=5)
        self.vad_labels=[]
        for t,var,limit in [('Порог речи  /  VAD Threshold',self.threshold,100),('Удержание после речи  /  Grace Period',self.grace,100),('Захват начала  /  Retroactive Grace',self.retro,50)]:
            label(t)
            row=tk.Frame(w,bg=bg);row.pack(fill='x',padx=20,pady=3)
            a=tk.Label(row,width=15,bg=card,fg=blue,font=('Segoe UI',10))
            a.pack(side='left');self.vad_labels.append(a)
            tk.Scale(row,variable=var,from_=0,to=limit,orient='horizontal',resolution=1,showvalue=False,bg=blue,troughcolor=card,bd=0,highlightthickness=0,sliderrelief='flat',sliderlength=16,width=12,activebackground=blue,command=lambda _:self.apply_rn()).pack(side='left',padx=8,fill='x',expand=True)
        label('Если пропадают тихие слова, снизьте порог.\nЗахват начала добавляет задержку. Шаг времени — 10 мс.', '#bac5cf')
        label('',blue).configure(textvariable=self.vadInfo)
        self.vad_display(False)
    def vad_display(self,bypass):
        if not self.vadwin or not self.vadwin.winfo_exists():return
        on,t,h,r=self.vad_values()
        for a,b in zip(self.vad_labels,[f'{t/100:.2f}',f'{h}  /  {h*10} мс',f'{r}  /  {r*10} мс']):a.config(text=b)
        if not self.engine:msg='Запустите звук для измерения речи.' if self.rn.get() else 'Включите RNNoise на вкладке «Шум и щелчки».'
        elif dll.rnState(self.engine.handle)<=0:msg='Остановите звук и включите RNNoise.'
        elif bypass:msg='Режим «До»  •  обработка отключена'
        else:
            z=dll.rnVadStats(self.engine.handle)
            state=('Речь' if z&2048 else 'Удержание' if z>>16 else 'Пауза') if z&4096 else ('Ожидание сигнала' if on and self.rn_mix.get() else 'VAD отключён')
            msg=f'Речь {(z&1023)/10:.1f} %   •   {state}'
            if z&4096:msg+='   •   '+('открыто' if z&1024 else 'закрыто')
        self.vadInfo.set(msg+f'\nЗадержка фильтра при работе ≈ {20+(10*r if on and self.rn_mix.get() else 0)} мс')
    def set_rn(self,a,b):
        self.rn_mix.set(a);self.rn_speech.set(b);self.apply_rn()
    def snapshot(self):
        vals=[v.get() for v in self.v]
        vals[2]=0
        return vals
    def load_preset(self,i,reset=False):
        self.index=i
        self.preset.set(presets[i])
        vals=defaults.copy()
        vals[:2]=[int(i==0),int(i!=0)]
        vals[10:]=tuning[i]
        saved=self.bank.get(str(i))
        if not reset and isinstance(saved,list) and len(saved)==18 and all(type(x) in (float,int) and a<=x<=b for x,(a,b) in zip(saved,ranges)):vals=saved
        for v,x in zip(self.v,vals):v.set(int(x) if isinstance(v,tk.IntVar) else x)
        self.v[2].set(0)
        if i:self.warm.pack_forget();self.v[0].set(0)
        else:self.warm.pack(before=self.level,anchor='w',padx=13,pady=1)
    def choose(self,i,reset=False):
        self.bank[str(self.index)]=self.snapshot()
        self.load_preset(i,reset)
        self.update()
    def change(self):
        key=(self.mic.get(),self.model.current())
        if self.key==key:return
        if self.key is not None:
            self.bank[str(self.index)]=self.snapshot()
            self.profiles[self.id]=dict(bank=self.bank,index=self.index,profile=self.profile,rnMix=self.rn_mix.get(),rnSpeech=self.rn_speech.get(),vad=self.vad_values())
        if self.key is None or self.key[0]!=key[0]:
            self.model.current(next((i for i,m in enumerate(models[1:5],1) if m.split()[-1].lower() in key[0].lower()),0))
            try:self.model.current(models.index(self.profiles.get(key[0],{}).get('model')))
            except (ValueError,AttributeError):pass
        self.key=(key[0],self.model.current())
        self.tip.config(text=tips[self.key[1]])
        self.id=json.dumps(self.key,ensure_ascii=False)
        self.msg.config(text='Сначала 2 с тишины, затем 20 с обычной речи.')
        self.bar['value']=0
        record=self.profiles.get(self.id,{})
        if not isinstance(record,dict):record={}
        def valid(arr,limits):
            return isinstance(arr,list) and len(arr)==len(limits) and all(type(x) in (float,int) and a<=x<=b for x,(a,b) in zip(arr,limits))
        for var,k,default in [(self.rn_mix,'rnMix',85),(self.rn_speech,'rnSpeech',0)]:
            x=record.get(k,default)
            var.set(x if type(x)==int and 0<=x<=100 else default)
        vad=record.get('vad')
        if not isinstance(vad,list) and not isinstance(vad,tuple) or len(vad)!=4 or not all(type(a)==int and 0<=a<=b for a,b in zip(vad,[1,100,100,50])):vad=(0,50,20,0)
        for var,x in zip((self.vad,self.threshold,self.grace,self.retro),vad):var.set(x)
        self.bank=record.get('bank',{'0':record.get('values')})
        if not isinstance(self.bank,dict):self.bank={}
        i=record.get('index',0)
        self.load_preset(i if type(i)==int and 0<=i<len(presets) else 0)
        p=record.get('profile')
        self.profile=p if valid(p,[(-90,-20),(-18,18),(-5,4),(-4,5),(-75,0),(0,130),(-100,30)]) else None
        self.describe()
    def describe(self):
        p=self.profile
        if p:
            hint='Уменьшите вход.' if p[6]>-1 else 'Тихий вход.' if p[4]<-39 else 'Заметный фон.' if p[5]<18 else 'Хороший сигнал.'
            text=f'{hint} Фон {p[0]:.0f} дБFS • усиление {p[1]:+.1f} дБ • сигнал/шум {p[5]:.0f} дБ'
        else:text='Пока без индивидуальной калибровки'
        self.result.config(text=text)
    def listen(self):
        if not self.engine:
            self.msg.config(text='Включите LocalVoice и запустите звук на вкладке «Микрофон».');return
        self.busy=not self.busy
        dll.calibrate(self.engine.handle,1 if self.busy else 2)
        self.bar['value']=0
        self.msg.config(text='Тишина • 2 с' if self.busy else 'Отменено')
    def stop(self):
        self.editor.close()
        if self.engine:
            if self.busy:self.update()
            self.engine.close()
            self.engine=None
        if self.busy:self.msg.config(text='Калибровка прервана')
        self.busy=False
        self.lock(False)
    def lock(self,on):
        self.editor.lock(on)
        for w in self.channelBoxes:w.config(state='disabled' if on else 'readonly')
        for w in (self.mode,self.rnb):w.config(state='disabled' if on else 'normal')
        for w in (self.mic,self.model):w.config(state='disabled' if on else 'readonly')
    def update(self):
        self.change()
        if self.busy:
            arr=(C.c_double*7)()
            n=dll.progress(self.engine.handle,arr)
            self.bar['value']=max(n,0)
            if n==22:
                self.profile=list(arr)
                self.describe()
                self.msg.config(text='Готово • профиль применён')
                self.busy=False
            elif n<0:
                self.busy=False
                self.msg.config(text=errors.get(n,'Отменено'))
            else:self.msg.config(text=f'Тишина • ещё {2-n} с' if n<2 else f'Говорите как обычно • ещё {22-n} с')
        self.level.config(state='disabled' if self.v[0].get() else 'normal',text='Выравнивать и без SM7B' if self.v[0].get() else 'Выравнивать близкую и далёкую речь')
        self.start.config(text='Отменить' if self.busy else 'Настроить по голосу  •  22 с')
        vals=[v.get() for v in self.v]
        self.fx.sync()
        next_settings=params(vals,self.profile or baseline,self.index)
        next_settings.fx=self.fx.settings
        self.settings=next_settings
        _,multi,hard=next_settings.fx[:3]
        self.note.config(text=(presets[self.index]+'  •  '+('До' if vals[2] else 'После') if self.enabled.get() else 'Обычные эффекты Focus')+('   /   Для смены цепочки остановите звук' if self.engine or not self.enabled.get() else '   /   Выключите для классической цепочки Focus'))
        self.apply_rn()
        status=dll.rnText(self.engine.handle).decode() if self.engine else 'Выбор каналов и включение RNNoise — до запуска звука.'
        if self.engine and dll.rnState(self.engine.handle)>0:
            if vals[2]:status='RNNoise • обход в режиме «До»'
            elif not self.rn_mix.get():status='RNNoise • 0 % • без подавления, задержка около 20 мс'
            else:status=f'RNNoise работает · {self.rn_mix.get()} % · защита {self.rn_speech.get()} % · встроен · '+('стерео' if dll.rnState(self.engine.handle)==2 else 'моно')
        self.vad_display(vals[2])
        self.info.config(text=status)
        th,ratio,attack,release=vals[13:17] if vals[8] else tuning[self.index][3:7]
        cap=vals[17] if vals[9] else tuning[self.index][7]
        if self.index==0 and not vals[0] and not vals[9]:cap=-1
        if hard:cap=next_settings.fx[73]
        if self.editor.on.get():cap=self.editor.values[1]*30-30
        for j,(w,text) in enumerate(zip(self.readouts,[f'{th:g} dB',f'{ratio:g}:1',f'{attack:g} мс',f'{release:g} мс',f'{cap:g} dB'])):
            w.config(text=text if ((vals[5] and not multi) if j<4 else (vals[6] or hard or self.editor.on.get())) and not vals[2] and self.enabled.get() else '—')
        self.detail.config(text=('Компрессор  /  '+('4 полосы' if multi else 'ручной' if vals[8] else 'авто')+'      Лимитер  /  '+('жёсткий' if hard else 'LoudMax' if self.editor.on.get() else 'ручной' if vals[9] else 'авто')) if not vals[2] and self.enabled.get() else 'Цепочка LocalVoice отключена')
        vals[2]=0
        state=(self.key,vals,self.profile,self.enabled.get(),self.rn.get(),(self.inputMode.get(),self.outputMode.get()),self.index,self.rn_mix.get(),self.rn_speech.get(),self.vad_values())
        if self.saved!=state and self.key[0]:
            self.bank[str(self.index)]=vals
            self.profiles[self.id]=dict(bank=self.bank,index=self.index,profile=self.profile,rnMix=self.rn_mix.get(),rnSpeech=self.rn_speech.get(),vad=self.vad_values())
            self.profiles[self.key[0]]=dict(model=self.model.get())
            try:
                tmp=self.path.with_suffix('.tmp')
                tmp.write_text(json.dumps(dict(profiles=self.profiles,enabled=state[3],rn=state[4],stereo=state[5][0]=='Стерео',inputMode=state[5][0],outputMode=state[5][1]),ensure_ascii=False,indent=2),'utf8')
                tmp.replace(self.path)
                self.saved=state
            except OSError:self.result.config(text='Не удалось сохранить профиль. Проверьте доступ к папке.')
