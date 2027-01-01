"""Native LoudMax VST2 editor for Focus 0.13. No audio devices are opened here."""
import ctypes as C
import json
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

P=C.c_void_p
class Editor:
    def __init__(self,parent,owner,lib,engine,path):
        self.owner,self.lib,self.factory,self.path=owner,lib,engine,path
        for n,r,a in [('attachLoud',C.c_int,[P,C.c_wchar_p]),('loudOpen',C.c_int,[P,P]),
          ('loudClose',None,[P]),('loudSize',C.c_int,[P,P]),('loudSet',None,[P,C.c_int,C.c_double]),
          ('loudGet',C.c_double,[P,C.c_int])]:
            fn=getattr(lib,n);fn.argtypes=a;fn.restype=r
        self.win=self.instance=self.task=None
        self.live=False
        self.locked=False
        self.size=None
        self.saved=None
        self.root=parent.winfo_toplevel()
        try:
            d=json.loads(path.read_text('utf8'))
            if not isinstance(d,dict):d={}
        except (ValueError,OSError):d={}
        self.file=d.get('file',r'C:\Program Files\VSTPlugins\LoudMax64.dll')
        self.values=d.get('values')
        if not isinstance(self.values,list) or len(self.values)!=5 or not all(type(v) in (float,int) and 0<=v<=1 for v in self.values):
            self.values=[.9,29/30,0.,0.,0.]
        self.on=tk.BooleanVar(value=d.get('on') is True)
        bg=parent['bg']
        self.check=tk.Checkbutton(parent,variable=self.on,text='LoudMax вместо встроенного лимитера',command=self.switch,fg='white',bg=bg,selectcolor=bg,activebackground=bg,activeforeground='white')
        self.check.pack(anchor='w',padx=14,pady=(8,2))
        self.button=tk.Button(parent,text='Открыть окно LoudMax',command=self.show,bg='#176099',fg='white',relief='flat',pady=6)
        self.button.pack(fill='x',padx=16,pady=4)
        self.note=tk.Label(parent,bg=bg,fg='#72bcff',anchor='w',justify='left',wraplength=485)
        self.note.pack(anchor='w',padx=16,pady=3)
        self.pick=tk.Button(parent,text='Выбрать LoudMax64.dll',command=self.choose,bg='#393c40',fg='white',relief='flat',pady=3)
        self.pick.pack(fill='x',padx=16,pady=3)
        self.describe()
    def choose(self):
        path=filedialog.askopenfilename(parent=self.root,title='LoudMax x64',filetypes=[('LoudMax','*.dll')])
        if path:
            self.close()
            self.file=path
            self.save()
    def describe(self):
        a,b=self.values[:2]
        mode='Обход • быстрый Focus Capture' if getattr(self.owner.engine,'capture_fast',False) else 'В цепочке' if self.live else 'Выбран' if self.on.get() else 'Предпросмотр • для обработки поставьте флажок'
        self.note.config(text=f'{mode}   /   Порог {30*a-30:.1f} дБ    Выход {30*b-30:.1f} дБ')
    def save(self):
        self.describe()
        data=dict(file=self.file,on=self.on.get(),values=self.values)
        if data==self.saved:return
        try:
            tmp=self.path.with_suffix('.tmp')
            tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')
            tmp.replace(self.path)
            self.saved=data
        except OSError:self.note.config(text='Не удалось сохранить loudmax.json')
    def attach(self,engine):
        if getattr(engine,'capture_fast',False):return False
        if getattr(engine,"hasLoud",False):return True
        if not self.lib.attachLoud(engine.handle,self.file):return False
        self.lib.loudSet(engine.handle,2,0)
        for i in (0,1,3,4,2):self.lib.loudSet(engine.handle,i,self.values[i])
        engine.hasLoud=True
        return True
    def switch(self):
        if getattr(self.owner.engine,'capture_fast',False):
            self.live=False;self.save();self.owner.update();return
        if self.on.get():
            if self.owner.engine and not self.attach(self.owner.engine):
                self.on.set(False)
                messagebox.showwarning('LoudMax','Не удалось подключить LoudMax64.dll.',parent=self.root)
            else:self.owner.fx.data[2].set(0)
        self.live=bool(self.owner.engine and self.on.get())
        if self.win:self.win.title('LoudMax  •  Focus Studio' if self.live else 'LoudMax  •  Предпросмотр')
        self.save()
        self.owner.update()
    def lock(self,running):
        self.locked=running
        fast=bool(running and getattr(self.owner.engine,'capture_fast',False))
        self.live=bool(running and self.owner.engine and self.on.get() and not fast)
        self.pick.config(state='disabled' if running else 'normal')
        self.button.config(state='disabled' if fast else 'normal')
        self.check.config(state='disabled' if fast or (running and not self.owner.engine) else 'normal')
        self.describe()
    def read(self):
        if self.instance:
            v=[self.lib.loudGet(self.instance.handle,i) for i in range(5)]
            if self.values!=v:self.values=v;self.save()
    def tick(self):
        self.task=None
        if not self.win:return
        rect=(C.c_int*2)()
        if self.lib.loudSize(self.instance.handle,rect):
            w,h=rect
            if (w,h)!=self.size:
                self.win.geometry(f'{w}x{h}')
                self.size=(w,h)
        self.read()
        self.task=self.win.after(35,self.tick)
    def close(self):
        if not self.win:return
        if self.task:self.win.after_cancel(self.task);self.task=None
        self.read()
        self.lib.loudClose(self.instance.handle)
        self.read()
        self.win.destroy()
        if self.instance is not self.owner.engine:self.instance.close()
        self.win=self.instance=self.size=None
        self.save()
    def show(self):
        if getattr(self.owner.engine,'capture_fast',False):
            messagebox.showinfo('Focus Capture','В быстром режиме LoudMax обходится. Остановите звук или выберите полный режим.',parent=self.root);return
        if self.win:
            self.win.deiconify();self.win.lift();return
        if self.owner.engine:
            if not self.attach(self.owner.engine):
                messagebox.showwarning('LoudMax','Не удалось открыть LoudMax64.dll.',parent=self.root)
                return
            self.instance=self.owner.engine
        else:
            self.instance=self.factory(48000,2,False)
            if not self.attach(self.instance):
                self.instance.close();self.instance=None
                messagebox.showwarning('LoudMax','Выберите проверенную копию LoudMax64.dll.',parent=self.root)
                return
        win=self.win=tk.Toplevel(self.root)
        win.title('LoudMax  •  Focus Studio' if self.live else 'LoudMax  •  Focus Studio  /  Настройка без звука')
        win.configure(bg='#222222')
        win.transient(self.root)
        win.resizable(False,False)
        win.protocol('WM_DELETE_WINDOW',self.close)
        win.bind('<Escape>',lambda e:self.close())
        dims=(C.c_int*2)(420,180)
        self.lib.loudSize(self.instance.handle,dims)
        w,h=dims
        x=max(0,min(self.root.winfo_screenwidth()-w,self.root.winfo_rootx()+(self.root.winfo_width()-w)//2))
        y=max(20,min(self.root.winfo_screenheight()-h-70,self.root.winfo_rooty()+100))
        win.geometry(f'{w}x{h}+{x}+{y}')
        win.update_idletasks()
        if not self.lib.loudOpen(self.instance.handle,win.winfo_id()):
            self.close()
            messagebox.showwarning('LoudMax','Плагин не открыл редактор.',parent=self.root)
            return
        self.tick()
        win.lift()
