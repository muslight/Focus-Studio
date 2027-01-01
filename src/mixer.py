import tkinter as tk
from tkinter import ttk
from localvoice import presets,hints,tuning
from collections import deque
import math
bg='#292b2e'
fg='#e4e6e9'
card='#393c40'
accent='#72bcff'
dim='#a9b0ba'
green='#56d8a1'
ink='#17191b'
def label(p,t,size=9,col=fg,strong=False):
    w=tk.Label(p,text=t,bg=p['bg'],fg=col,font=('Segoe UI',size,'bold' if strong else 'normal'),anchor='w',justify='left')
    w.pack(fill='x',padx=12,pady=3)
    return w

def shell(root):
    root.geometry(f'{min(1260,root.winfo_screenwidth()-20)}x{min(830,root.winfo_screenheight()-90)}')
    root.minsize(1000,620)
    root.configure(bg=ink)
    root.option_add('*Font','{Segoe UI} 9')
    root.option_add('*Button.borderWidth',0)
    root.option_add('*Button.cursor','hand2')
    root.option_add('*Checkbutton.highlightThickness',0)
    style=ttk.Style();style.theme_use('clam')
    style.configure('.',bordercolor=ink,lightcolor=bg,darkcolor=bg,background=bg,foreground=fg,borderwidth=0,focuscolor=bg)
    style.configure('TNotebook',bordercolor=bg,lightcolor=bg,darkcolor=bg,background=ink,tabmargins=0)
    style.configure('TNotebook.Tab',bordercolor=ink,lightcolor=ink,darkcolor=ink,padding=(8,6),background='#212326',foreground=dim)
    style.map('TNotebook.Tab',background=[('selected',bg),('active',card)],foreground=[('selected',accent),('active',fg)])
    style.map('TCombobox',fieldbackground=[('readonly',ink)],foreground=[('disabled',dim),('readonly',fg)])
    style.configure('TCombobox',fieldbackground=ink,arrowcolor=fg,padding=4,lightcolor=card,darkcolor=card,bordercolor=card)
    style.configure('Vertical.TScrollbar',background=card,troughcolor=ink,arrowsize=10)
    style.configure('Horizontal.TProgressbar',troughcolor=ink,background=accent,thickness=4,bordercolor=ink,lightcolor=accent,darkcolor=accent)
    root.option_add('*TCombobox*Listbox.background',card)
    root.option_add('*TCombobox*Listbox.foreground',fg)
    header=tk.Frame(root,bg='#1c1e20');header.pack(fill='x',pady=(0,3))
    mark=tk.Canvas(header,width=32,height=32,highlightthickness=0,bg=header['bg']);mark.pack(side='left',padx=(14,4),pady=6)
    for i,h in enumerate([4,8,13,6,9,3]):mark.create_line(3+i*5,16-h,3+i*5,16+h,width=3,fill=green)
    for t,col,sz in [('FOCUS',fg,13),('STUDIO   /   0.13',dim,9)]:
        tk.Label(header,text=t,bg=header['bg'],fg=col,font=('Segoe UI',sz,'bold')).pack(side='left',padx=5)
    status=tk.Label(header,text='ЛОКАЛЬНЫЙ ЗВУК',fg=green,bg=header['bg'],font=('Segoe UI',9,'bold'));status.pack(side='right',padx=18)
    bottom=tk.Frame(root,bg='#1c1e20');bottom.pack(side='bottom',fill='x',pady=(3,0))
    route=label(bottom,'',9,dim)
    left=tk.Frame(root,bg=bg,width=223);left.pack(side='left',fill='y',padx=(3,3));left.pack_propagate(False)
    right=tk.Frame(root,bg=bg,width=204);right.pack(side='right',fill='y',padx=3);right.pack_propagate(False)
    history=tk.Canvas(root,height=150,bg=ink,highlightthickness=0)
    history.pack(fill='x',pady=(0,3))
    return left,right,history,status,route

class Mixer:
    def __init__(self,left,right,history,status,route,v,select):
        self.v=v
        self.status=status
        self.route=route
        self.scope=history
        self.select=select
        self.tail=deque(maxlen=400)
        self.pending=deque(maxlen=400)
        label(left,'СТУДИЙНЫЕ ПРЕСЕТЫ',9,dim,True).pack_configure(pady=(13,7))
        self.choices=[]
        for i,name in enumerate(presets):
            b=tk.Button(left,text=f'  {i+1:02}     {name}',anchor='w',relief='flat',pady=4,bg=bg,fg=fg,activebackground=card,activeforeground=accent,command=lambda i=i:self.choose(i))
            b.pack(fill='x',padx=7,pady=1)
            self.choices.append(b)
        self.hint=label(left,'',9,accent);self.hint.config(wraplength=196)
        tk.Frame(left,bg=ink,height=3).pack(fill='x',pady=8)
        label(left,'ЦЕПЬ ЭФФЕКТОВ',9,dim,True)
        self.rows=[]
        for i,(name,page) in enumerate([('Щелчки',1),('RNNoise',1),('Эквалайзер',2),('Расстояние',0),('Компрессор',3),('Лимитер',4)]):
            row=tk.Frame(left,bg='#232528');row.pack(fill='x',padx=9,pady=1)
            a=tk.Label(row,bg=row['bg'],text='●',fg=green);a.pack(side='left',padx=(6,0))
            b=tk.Button(row,text=name,anchor='w',relief='flat',bg=row['bg'],fg=fg,activebackground=card,activeforeground=accent,command=lambda p=page:self.select(p),pady=3)
            b.pack(side='left')
            c=tk.Label(row,bg=row['bg'],fg=dim,font=('Consolas',9));c.pack(side='right',padx=4)
            self.rows.append((a,c))
        tk.Button(left,text='Сбросить текущий пресет',command=lambda:v.choose(v.index,True),bg=card,fg=fg,relief='flat',pady=5).pack(fill='x',padx=9,pady=(10,4))
        self.ab=tk.Button(left,text='Слушать оригинал',command=lambda:v.v[2].set(1-v.v[2].get()),bg=card,fg=fg,relief='flat',pady=5)
        self.ab.pack(fill='x',padx=9,pady=2)
        self.meters=tk.Canvas(right,bg=bg,height=146,width=194,highlightthickness=0)
        self.meters.pack(before=right.winfo_children()[0],pady=(5,0))
        self.scope.bind('<Configure>',lambda event:self.plot())
    def choose(self,i):
        if not self.v.enabled.get():
            if str(self.v.mode['state'])=='disabled':
                self.select(0);return
            self.v.enabled.set(True)
        self.v.choose(i)
        self.select(0)
    def draw(self,running,muted,rate,source,sink):
        v=self.v;i=v.index
        vals=v.snapshot()
        on=v.enabled.get()
        dry=v.v[2].get()
        for j,b in enumerate(self.choices):
            b.config(bg='#1e527b' if j==i and on else bg,fg='white' if j==i and on else fg)
        self.hint.config(text=hints[i] if on else 'Активна цепочка Focus')
        self.ab.config(text='Вернуть обработку' if dry else 'Слушать оригинал',state='normal' if on else 'disabled',bg='#1e527b' if dry else card)
        eq,multi,hard=v.fx.settings[:3]
        for (led,t),state,s in zip(self.rows,[vals[3],v.rn.get() and v.rn_mix.get() and (not v.engine or v.info.cget('text').startswith('RNNoise работает')),eq or vals[4],vals[0] or vals[1],multi or vals[5],hard or vals[6] or v.editor.on.get()],
          [f'{vals[3]} %',f'{v.rn_mix.get()} %','парам.' if eq else 'ручн.' if vals[7] else 'авто','авто','4 полосы' if multi else f'{(vals[14] if vals[8] else tuning[i][4]):g}:1','жёсткий' if hard else 'LoudMax' if v.editor.on.get() else f'{(vals[17] if vals[9] else -1 if i==0 and not vals[0] else tuning[i][7]):g} dB']):
            active=on and state and not dry
            led.config(fg=green if active else '#55585c')
            t.config(text=s if active else '—')
        self.status.config(text=(f'●   {rate/1000:g} кГц    /    '+('БЕЗ ЗВУКА' if muted else 'ЗВУК ВКЛЮЧЁН')) if running else '○   ЗВУК ОСТАНОВЛЕН',fg=green if running and not muted else dim)
        self.route.config(text=f'  ВХОД     {source[:54]}       →       ВЫХОД     {sink[:54]}')
        batch=[self.pending.popleft() for _ in range(len(self.pending))]
        if not running:self.tail.clear()
        if running:self.tail.extend(batch)
        values=[max((q[j] for q in batch),default=0) for j in (0,1,2)]
        c=self.meters;c.delete('all')
        for j,(name,col) in enumerate([('ВХОД',accent),('ВЫХОД',green),('КОМПРЕССИЯ','#ffbb64')]):
            db=20*math.log10(max(values[j],1e-6)) if j<2 else values[j]
            f=(db+60)/60 if j<2 else db/12
            y=15+j*46
            c.create_text(8,y,text=name,fill=dim,anchor='w',font=('Segoe UI',9,'bold'))
            c.create_text(187,y,text=(f'{db:.1f} dB' if running and db>-100 and (j!=2 or (on and vals[5] and not dry)) else '—'),anchor='e',fill=col,font=('Consolas',10))
            for k in range(45):
                color=('#ff725f' if k>=43 else '#ffbf64') if j<2 and k>=39 else col
                c.create_rectangle(8+4*k,y+12,11+4*k,y+23,width=0,fill=color if k<45*f else ink)
        self.plot()
    def plot(self):
        c=self.scope;w=c.winfo_width();h=c.winfo_height()
        if w<100:return
        c.delete('all')
        c.create_text(12,14,text='ИСТОРИЯ ПИКОВ    /    dBFS',fill=dim,anchor='w',font=('Segoe UI',9,'bold'))
        for dx,t,col in [(162,'●  Вход',accent),(84,'●  Выход',green)]:c.create_text(w-dx,14,text=t,fill=col,anchor='w')
        for j in range(11):
            x=36+(w-48)*j/10
            c.create_line(x,30,x,h-10,fill='#303336')
        for j in range(6):
            y=30+(h-40)*j/5
            c.create_line(36,y,w-12,y,fill='#303336')
            c.create_text(29,y,text=str(-12*j),anchor='e',fill=dim,font=('Consolas',8))
        if not self.tail:c.create_text(w/2,h/2+10,text='Запустите звук для мониторинга',fill=dim)
        for j,col in enumerate((accent,green)):
            points=[]
            for k,q in enumerate(reversed(self.tail)):
                points.extend([w-12-k*(w-48)/399,30+min(1,max(0,-math.log10(max(q[j],.001))/3))*(h-40)])
            if len(points)>2:c.create_line(*points,fill=col,width=1.5)
