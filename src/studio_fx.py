"""Three optional editors. The original Focus chain remains the default."""
import ctypes as C
import tkinter as tk
from tkinter import ttk,simpledialog,messagebox
import math,json
import numpy as np
BG='#25272a'; PANEL='#191b1e'; FG='#e3e7ec'; BLUE='#72bcff'; DIM='#acb4bf'; GREEN='#54d8ac'
COLORS=['#6ed3e4','#f2bf57','#91d56f','#d399e5']
TITLES=['Параметрический эквалайзер','Многополосный компрессор','Жёсткое ограничение']
def caption(parent,text,fg=FG,**kw):
    return tk.Label(parent,text=text,bg=parent['bg'],fg=fg,**kw)
def button(parent,text,fn,bg='#394049'):
    return tk.Button(parent,text=text,command=fn,bg=bg,fg=FG,relief='flat',bd=0,padx=10,pady=5,activebackground='#285d86',activeforeground='white')
def toggle(parent,text,v,fn=None):
    return tk.Checkbutton(parent,text=text,variable=v,command=fn,bg=parent['bg'],fg=FG,selectcolor=PANEL,activebackground=BG,activeforeground=BLUE,highlightthickness=0)
def box(parent,bg=BG):return tk.Frame(parent,bg=bg)
class Rack:
    def __init__(self,owner,lib,path,parent):
        self.v=owner;self.lib=lib;self.path=path;self.root=parent.winfo_toplevel()
        P=C.c_void_p;D=C.c_double;I=C.c_int
        for n,args in [('renderStudio',[P,P,P,C.c_uint,P,P]),('eqCoeffs',[I,D,D,D,I,P]),('fxStats',[P,P])]:
            fn=getattr(lib,n);fn.argtypes=args;fn.restype=None
        self.windows=[None]*3;self.data=[];self.bounds=[];self.saved=None
        self.banks=[{} for _ in range(3)]
        self.stats=(D*9)();self.plots={};self.readings=[];self.dirty=True
        def add(d,lo=0,hi=1,step=1):
            self.data.append(tk.DoubleVar(value=d) if step!=1 else tk.IntVar(value=d))
            self.bounds.append((lo,hi,step))
        for _ in range(4):add(0)
        add(0,-24,24,.1)
        for i,f in enumerate([38,120,50,200,800,3200,12800,6000,16538]):
            add(int(i in (1,7)));add(f,20,20000);add(3 if i==1 else 6 if i==7 else 0,-24,24,.1)
            if i in (0,8):add(2,1,2)
            else:add(.707 if i in (1,7) else 2,.15,18,.01)
        for f in [120,2000,10000]:add(f,30,19000)
        add(0,-24,18,.1)
        for j in range(4):
            add(0,-60,0,.1);add(0,-24,24,.1);add(2,1,30,.1);add(10,.1,250,.1);add(100,5,2000)
            add(0);add(0)
        add(-.1,-40,0,.1);add(2,-12,24,.1);add(7,0,20,.1);add(100,5,1000);add(1);add(0)
        self.groups=[range(4,41),range(41,73),range(73,79)]
        self.defaults=self.values()
        from fx_presets import factory
        self.factory=factory(self.defaults)
        self.selected=['']*3
        try:
            d=json.loads(path.read_text('utf8'))
            saved=d.get('selected',[])
            if isinstance(saved,list) and len(saved)==3 and all(isinstance(z,str) for z in saved):self.selected=saved
            vals=d.get('values',[])
            if len(vals)==len(self.data):
                for i,x in enumerate(vals):
                    if i!=3:self.write(i,x)
            for i,bank in enumerate(d.get('presets',[])[:3]):
                if isinstance(bank,dict):self.banks[i]=bank
        except (ValueError,TypeError,OSError,AttributeError):pass
        self.link=tk.IntVar()
        self.rate=None
        self.status=caption(parent,'',BLUE)
        self.status.pack(anchor='w',padx=15,pady=2)
        row=box(parent,parent['bg']);row.pack(fill='x',padx=16,pady=3)
        self.buttons=[]
        for i,t in enumerate(['Параметрический EQ','Мультикомпрессор','Жёсткий лимитер']):
            b=button(row,t,lambda i=i:self.open(i));b.pack(side='left',expand=True,fill='x',padx=2)
            self.buttons.append(b)
        for v in self.data:v.trace_add('write',lambda *a:setattr(self,'dirty',True))
    def write(self,i,x):
        lo,hi,step=self.bounds[i]
        try:
            x=float(x)
            if not math.isfinite(x):return
            x=min(hi,max(lo,x))
            self.data[i].set(round(x) if step==1 else round(x,3))
        except (ValueError,TypeError):pass
    def values(self):return [v.get() for v in self.data]
    def enable(self,i):
        if i==2 and self.data[2].get() and self.v.editor.on.get():
            self.v.editor.on.set(False);self.v.editor.switch()
        self.sync()
    def sync(self):
        rate=getattr(self.v.engine,'rate',48000)
        if rate!=self.rate:self.rate=rate;self.dirty=True
        loud=self.v.editor.on.get()
        if loud and self.data[2].get():self.data[2].set(0)
        vals=self.values();vals[3]=int(loud)
        vals[41:44]=sorted(vals[41:44])
        for i in [42,43]:vals[i]=max(vals[i],vals[i-1]+1)
        self.settings=(C.c_double*79)(*vals)
        if self.v.engine:self.lib.fxStats(self.v.engine.handle,self.stats)
        else:self.stats=(C.c_double*9)()
        for i,b in enumerate(self.buttons):b.config(bg='#176099' if vals[i] else '#394049')
        self.status.config(text='Студийные эффекты   /   '+('оригинал' if self.v.v[2].get() else 'LocalVoice выключен' if not self.v.enabled.get() else 'включено: '+str(sum(vals[:3]))+' из 3'))
        if self.dirty:
            for fn in list(self.plots.values()):fn()
            self.dirty=False
        for w,fn in self.readings:
            if w.winfo_exists():w.config(text=fn())
        record=json.dumps(dict(values=vals,presets=self.banks,selected=self.selected),ensure_ascii=False,indent=2)
        if record!=self.saved:
            try:
                tmp=self.path.with_suffix('.tmp');tmp.write_text(record,'utf8');tmp.replace(self.path);self.saved=record
            except OSError:self.status.config(text='Не удалось сохранить studio_fx.json')
    def field(self,p,i,row,col,width=8):
        lo,hi,step=self.bounds[i]
        text=tk.StringVar()
        def refresh(*a):text.set(f'{self.data[i].get():g}')
        refresh()
        widget=tk.Spinbox(p,from_=lo,to=hi,increment=step,width=width,format='%.2f' if step!=1 else '%.0f',textvariable=text,bg='#111417',fg=BLUE,insertbackground=FG,buttonbackground='#40454b',justify='right',bd=0,relief='flat',highlightthickness=1,highlightbackground='#42474d')
        refresh()
        def commit(*a):
            self.change(i,text.get().replace(',','.'));refresh()
        widget.config(command=commit);widget.bind('<Return>',commit);widget.bind('<FocusOut>',commit)
        trace=self.data[i].trace_add('write',refresh)
        widget.bind('<Destroy>',lambda e:self.data[i].trace_remove('write',trace))
        widget.grid(row=row,column=col,padx=3,pady=4,sticky='ew',ipady=4)
    def change(self,i,x):
        self.write(i,x)
        if i in (41,42,43):
            v=self.data
            self.write(i,min(v[i+1].get()-1 if i<43 else 19000,max(v[i-1].get()+1 if i>41 else 30,v[i].get())))
        if 45<=i<73 and (i-45)%7<5 and self.link.get():
            for j in range(4):self.write(45+j*7+(i-45)%7,self.data[i].get())
    def open(self,i):
        if self.windows[i]:
            self.windows[i].deiconify();self.windows[i].lift();return
        w=self.windows[i]=tk.Toplevel(self.root,bg=BG)
        w.title('Focus   /   '+TITLES[i])
        w.transient(self.root);w.minsize(*[(820,480),(830,500),(610,370)][i])
        def close():
            field=w.focus_get()
            if isinstance(field,tk.Spinbox):field.event_generate('<FocusOut>')
            w.focus_set();w.update_idletasks()
            self.plots.pop(i,None);self.windows[i]=None;w.destroy()
            self.readings=[x for x in self.readings if x[0].winfo_exists()]
            self.sync()
        w.protocol('WM_DELETE_WINDOW',close);w.bind('<Escape>',lambda e:close())
        top=box(w);top.pack(fill='x',padx=12,pady=10)
        toggle(top,'Включить',self.data[i],lambda:self.enable(i)).pack(side='left')
        def options():
            return ['Со скриншота',*self.factory[i],*['Мои  /  '+k for k in self.banks[i]]]
        current=self.selected[i]
        key=tk.StringVar(value=current if current in options() else 'Выбрать пресет…')
        combo=ttk.Combobox(top,state='readonly',textvariable=key,width=34 if i!=2 else 29,height=16,values=options())
        combo.pack(side='left',padx=8)
        self.windows[i].preset=combo
        def apply(e=None):
            name=key.get() if e else 'Со скриншота'
            data=self.banks[i].get(name[len('Мои  /  '):]) if name.startswith('Мои  /  ') else self.factory[i].get(name)
            if not isinstance(data,list) or len(data)!=len(self.groups[i]):
                data=[self.defaults[j] for j in self.groups[i]];name='Со скриншота'
            for j,x in zip(self.groups[i],data):self.write(j,x)
            key.set(name);self.selected[i]=name
            self.sync()
        def save():
            name=simpledialog.askstring('Настройки Focus','Название пресета',parent=w)
            if not name or not name.strip():return
            name=name.strip()[:48]
            self.banks[i][name]=[self.data[j].get() for j in self.groups[i]]
            self.selected[i]='Мои  /  '+name
            combo.config(values=options());key.set(self.selected[i]);self.sync()
        combo.bind('<<ComboboxSelected>>',apply)
        button(top,'Сохранить как…',save).pack(side='left')
        button(top,'Сбросить',apply).pack(side='right')
        caption(w,'Из цепочки — адаптация сохранённых настроек Audition. Focus — собственный вариант.',DIM).pack(anchor='w',padx=14,pady=(0,5))
        footer=box(w,PANEL);footer.pack(side='bottom',fill='x')
        caption(footer,'Ввод числа — Enter   •   Автосохранение',DIM).pack(side='left',padx=12,pady=6)
        button(footer,'Готово',close,'#176099').pack(side='right',padx=8,pady=6)
        (self.eq,self.multi,self.hard)[i](w)
        self.sync();w.update_idletasks()
        x=max(0,min(self.root.winfo_screenwidth()-w.winfo_reqwidth(),self.root.winfo_rootx()+45+24*i))
        y=max(22,min(self.root.winfo_screenheight()-w.winfo_reqheight()-70,self.root.winfo_rooty()+35+20*i))
        w.geometry(f'+{x}+{y}');w.lift()
    def eq(self,w):
        cs=tk.Canvas(w,bg='#101214',height=208,width=890,highlightthickness=0)
        cs.pack(fill='both',expand=True,padx=14)
        names=['HP','L','1','2','3','4','5','H','LP']
        pts={}
        def paint(e=None):
            W=cs.winfo_width()-26;H=cs.winfo_height()-24
            if W<80:return
            cs.delete('all');pts.clear()
            x=lambda f:36+(W-36)*math.log10(f/20)/3
            y=lambda d:10+(H-10)*(24-d)/48
            for d in range(-24,25,6):
                cs.create_line(36,y(d),W,y(d),fill='#606970' if not d else '#303539')
                cs.create_text(29,y(d),text=str(d),anchor='e',fill=DIM)
            for f in (20,40,80,120,200,400,800,1000,2000,4000,6000,10000,16000,20000):
                cs.create_line(x(f),10,x(f),H,fill='#34383c')
                cs.create_text(x(f),H+12,text=str(f) if f<1000 else f'{f//1000}k',fill=DIM)
            vals=self.values()
            rate=getattr(self.v.engine,'rate',48000)
            z=np.exp(-2j*np.pi*np.geomspace(20,20000,450)/rate);resp=np.ones_like(z)
            for j in range(9):
                on,f,d,q=vals[5+4*j:9+4*j]
                if not on:continue
                for quality in ((.5411961,1.30656296) if q==2 and j in (0,8) else (.7071068,) if j in (0,8) else (q,)):
                    a=(C.c_double*5)();self.lib.eqCoeffs(j,f,d,quality,rate,a)
                    resp*=(a[0]+a[1]*z+a[2]*z*z)/(1+a[3]*z+a[4]*z*z)
                pts[j]=(x(f),y(d))
            curve=np.clip(20*np.log10(abs(resp)+1e-10)+vals[4],-24,24)
            cs.create_line(*np.column_stack((np.linspace(36,W,len(curve)),y(curve))).ravel(),fill=BLUE,width=2)
            for j,(u,v) in pts.items():
                cs.create_oval(u-5,v-5,u+5,v+5,fill=GREEN,outline=PANEL)
                cs.create_text(u,v+13 if v<24 else v-13,text=names[j],fill=FG)
        drag=[None]
        def press(e):
            drag[0]=next((j for j,(x,y) in pts.items() if abs(e.x-x)<12 and abs(e.y-y)<12),None)
        def move(e):
            j=drag[0]
            if j is None:return
            self.write(6+4*j,20*10**(3*max(0,min(1,(e.x-36)/(cs.winfo_width()-62)))))
            if j not in (0,8):self.write(7+4*j,round(24-48*(e.y-10)/(cs.winfo_height()-34),1))
            paint()
        self.plots[0]=paint;cs.bind('<Configure>',paint);cs.bind('<Button-1>',press);cs.bind('<B1-Motion>',move)
        grid=box(w);grid.pack(fill='x',padx=12,pady=6)
        for k,t in enumerate(['Полоса','Частота, Гц','Усиление, дБ','Q / дБ на октаву']):caption(grid,t,DIM).grid(row=k,column=0,sticky='w')
        for j,t in enumerate(names):
            n=5+4*j;grid.columnconfigure(j+1,weight=1)
            toggle(grid,t,self.data[n]).grid(row=0,column=j+1)
            self.field(grid,n+1,1,j+1,7)
            if j in (0,8):
                mode=ttk.Combobox(grid,values=['12','24'],width=5,state='readonly')
                mode.current(self.data[n+3].get()-1)
                mode.grid(row=3,column=j+1)
                mode.bind('<<ComboboxSelected>>',lambda e,n=n:self.write(n+3,e.widget.current()+1))
                def update_mode(*a,n=n,m=mode):
                    if m.winfo_exists():m.current(self.data[n+3].get()-1)
                trace=self.data[n+3].trace_add('write',update_mode)
                mode.bind('<Destroy>',lambda e,v=self.data[n+3],t=trace:v.trace_remove('write',t))
            else:
                self.field(grid,n+2,2,j+1,7);self.field(grid,n+3,3,j+1,7)
        caption(grid,'Выход, дБ').grid(row=4,column=0,sticky='w');self.field(grid,4,4,1)
        caption(grid,'Перетаскивайте точки на графике. Включённый эффект заменяет EQ профиля.',DIM).grid(row=4,column=2,columnspan=8)
    def multi(self,w):
        cross=box(w);cross.pack(fill='x',padx=14,pady=4)
        for j,t in enumerate(['Низ, Гц','Середина, Гц','Верх, Гц','Выход, дБ']):
            caption(cross,t,DIM).grid(row=0,column=j*2,padx=6)
            self.field(cross,41+j,0,2*j+1)
        block=box(w);block.pack(fill='both',expand=True,padx=10,pady=7)
        for i,col in enumerate(COLORS):
            block.columnconfigure(i,weight=1,uniform='band')
            f=box(block,PANEL);f.grid(row=0,column=i,sticky='nsew',padx=3)
            f.columnconfigure(1,weight=1)
            tk.Frame(f,height=4,bg=col).grid(row=0,column=0,columnspan=2,sticky='ew')
            heading=caption(f,'',col,font=('Segoe UI',11,'bold'));heading.grid(row=1,column=0,columnspan=2,pady=7)
            self.readings.append((heading,lambda i=i:f'{([20]+self.values()[41:44]+[20000])[i]} – {(self.values()[41:44]+[20000])[i]} Гц'))
            offset=45+i*7
            toggle(f,'Соло',self.data[offset+6]).grid(row=2,column=0)
            toggle(f,'Обход',self.data[offset+5]).grid(row=2,column=1)
            for j,t in enumerate(['Порог, дБ','Усиление, дБ','Отношение','Атака, мс','Возврат, мс']):
                caption(f,t,DIM).grid(row=3+j,column=0,sticky='w',padx=5,pady=5)
                self.field(f,offset+j,3+j,1)
            lab=caption(f,'',col,font=('Consolas',10));lab.grid(row=8,column=0,columnspan=2,pady=8)
            self.readings.append((lab,lambda i=i:f'Вход {self.stats[4+i]:.0f} dB   GR {self.stats[i]:.1f}'))
        toggle(w,'Связать параметры четырёх полос',self.link).pack(anchor='w',padx=12)
        caption(w,'Заменяет компрессор профиля. GR показывает ослабление. Ограничение пиков настраивается в «Лимитер».',DIM).pack(anchor='w',padx=14,pady=8)
    def hard(self,w):
        toggle(w,'Оценивать межсэмпловые пики • интерполяция 4×',self.data[78]).pack(anchor='w',padx=18)
        grid=box(w);grid.pack(fill='both',expand=True,padx=18,pady=6)
        grid.columnconfigure(1,weight=1)
        for j,t in enumerate(['Потолок, дБFS','Повышение входа, дБ','Упреждение, мс','Восстановление, мс']):
            i=73+j;a,b,step=self.bounds[i]
            caption(grid,t).grid(row=j,column=0,sticky='w')
            tk.Scale(grid,variable=self.data[i],from_=a,to=b,resolution=step,showvalue=False,bg=BG,troughcolor=PANEL,activebackground=BLUE,orient='horizontal',highlightthickness=0,length=295).grid(row=j,column=1,sticky='ew',padx=10,pady=9)
            self.field(grid,i,j,2)
        toggle(w,'Связать каналы',self.data[77]).pack(anchor='w',padx=18)
        lab=caption(w,'',GREEN);lab.pack(anchor='w',padx=18,pady=7)
        self.readings.append((lab,lambda:f'Ослабление {self.stats[8]:.1f} дБ    /    При включении заменяет LoudMax и обычный лимитер.'))
