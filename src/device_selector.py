"""Windows endpoint selector. No changes to Windows audio routing or driver registration."""
import tkinter as tk
from tkinter import ttk,messagebox
from pathlib import Path
import subprocess,json,tempfile,struct,os
HOME=Path(__file__).resolve().parent
def devices():
    result=subprocess.run([str(HOME/'FocusDevices.exe'),'--list'],capture_output=True,encoding='utf-8',timeout=10,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),check=True)
    data=json.loads(result.stdout)
    if not isinstance(data,list): raise ValueError('Некорректный список устройств')
    return data
def eligible(d):
    return d.get('capture') and d.get('state')==1 and not d.get('virtual')
def description(d):
    state={1:'Подключено',2:'Отключено',4:'Отсутствует',8:'Не подключено'}.get(d.get('state'),'Неизвестно')
    if not d.get('capture'): status='Воспроизведение — только просмотр'
    elif d.get('virtual'):status='Виртуальное устройство — исключено'
    elif d.get('bound'):status='Пакет APO привязан; поток не проверен'
    elif d.get('state')==1:status='Требуется подписанный пакет APO'
    else:status=state
    return status+(' • По умолчанию' if d.get('default') else '')
def profile(voice):
    voice.update()
    source={'Левый → центр':1,'Моно':1,'Правый → центр':2,'Оба → центр':3}.get(voice.inputMode.get(),0)
    # Use the same input mapping as Focus Studio's native snapshot.
    val=voice.inputMode.get().casefold()
    if 'лев' in val:source=1
    elif 'прав' in val:source=2
    elif 'оба' in val or 'центр' in val: source=3
    elif 'моно' in val:source=1
    if voice.outputMode.get().casefold()=='моно' and not source:source=3
    cfg=[1301,source,int(voice.rn.get()),voice.rn_mix.get(),voice.rn_speech.get(),*voice.vad_values(),*voice.settings]
    cfg[11]=0
    return struct.pack('<35d',*cfg)
def load_choices(path):
    try:
        pool=json.loads(path.read_text('utf8'))
        return set(x for x in pool if isinstance(x,str)) if isinstance(pool,list) else set()
    except (OSError,ValueError):return set()
def apply_profile(d,blob):
    if not eligible(d) or not d.get('bound'):return 12
    with tempfile.TemporaryDirectory(prefix='FocusAPO-') as tmp:
        f=Path(tmp)/'profile.bin';f.write_bytes(blob)
        return subprocess.run([str(HOME/'FocusDevices.exe'),'--apply',d['id'],str(f)],capture_output=True,timeout=10,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).returncode
class DeviceSelector:
    def __init__(self,parent,storage,voice,on_update):
        self.parent,self.voice,self.on_update=parent,voice,on_update
        self.path=storage/'apo-selection.json'
        self.selected=load_choices(self.path)
        self.window=tk.Toplevel(parent);w=self.window
        w.title('Focus Studio • Выбор аудиоустройств');w.geometry('980x540');w.minsize(690,400);w.configure(bg='#181c22')
        style=ttk.Style(w);style.configure('FocusSelect.Treeview',background='#252a31',fieldbackground='#252a31',foreground='#e5e9ef',rowheight=25)
        style.map('FocusSelect.Treeview',background=[('selected','#285b80')],foreground=[('selected','white')])
        style.configure('FocusSelect.Treeview.Heading',font=('Segoe UI',10,'bold'))
        tk.Label(w,text='Выбери физический микрофон для Focus APO',font=('Segoe UI',15,'bold'),fg='#e8edf2',bg='#181c22').pack(anchor='w',padx=16,pady=(15,5))
        tk.Label(w,text='Обработка на исходном устройстве Windows. Никакого виртуального кабеля.',fg='#b9c3cf',bg='#181c22').pack(anchor='w',padx=16)
        f=tk.Frame(w,bg='#181c22');f.pack(fill='both',expand=True,padx=16,pady=12)
        self.tree=ttk.Treeview(f,columns=('device','status'),show='tree headings',style='FocusSelect.Treeview',selectmode='browse')
        self.tree.heading('#0',text='Устройство / разъём');self.tree.heading('device',text='Аудиоустройство');self.tree.heading('status',text='Статус')
        self.tree.column('#0',width=360,minwidth=200);self.tree.column('device',width=210,minwidth=120);self.tree.column('status',width=390,minwidth=210)
        sc=ttk.Scrollbar(f,command=self.tree.yview);self.tree.configure(yscrollcommand=sc.set);sc.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True)
        self.tree.tag_configure('disabled',foreground='#9097a1')
        self.tree.bind('<Double-1>',self.toggle);self.tree.bind('<space>',self.toggle)
        self.tree.bind('<Button-1>',self.click)
        self.absent=tk.BooleanVar(value=False)
        self.msg=tk.StringVar(value='')
        tk.Label(w,textvariable=self.msg,wraplength=900,fg='#a0c9d8',bg='#181c22',justify='left').pack(anchor='w',padx=16)
        bar=tk.Frame(w,bg='#181c22');bar.pack(fill='x',padx=16,pady=12)
        ttk.Checkbutton(bar,text='Показывать отсутствующие устройства',variable=self.absent,command=self.refresh).pack(side='left')
        ttk.Button(bar,text='Обновить',command=self.refresh).pack(side='left',padx=6)
        ttk.Button(bar,text='Закрыть',command=w.destroy).pack(side='right')
        ttk.Button(bar,text='Сохранить выбор / профиль',command=self.save).pack(side='right',padx=6)
        self.rows={};self.refresh()
    def refresh(self):
        try: data=devices()
        except Exception as e:self.msg.set('Не удалось получить устройства: '+str(e));return
        self.tree.delete(*self.tree.get_children())
        self.rows={}
        for capture,title in ((False,'Устройства воспроизведения'),(True,'Устройства записи')):
            parent=self.tree.insert('','end',text=title,open=True)
            for d in data:
                if d.get('capture')!=capture or (d.get('state')==4 and not self.absent.get()):continue
                allowed=eligible(d)
                label=('☑ ' if d['id'] in self.selected and allowed else '☐ ' if allowed else '    ')+d['name']
                row=self.tree.insert(parent,'end',text=label,values=(d['device'],description(d)),tags=() if allowed else ('disabled',))
                self.rows[row]=d
        self.msg.set('Доступные физические микрофоны можно выбрать галочкой. Серые строки не изменяются.')
    def click(self,event):
        if self.tree.identify_region(event.x,event.y)=='tree':
            row=self.tree.identify_row(event.y)
            if row in self.rows and self.tree.identify_element(event.x,event.y)!='Treeitem.indicator':
                # single click toggles only the checkbox area, not arbitrary status text
                box=self.tree.bbox(row,'#0')
                if box and event.x<box[0]+45:
                    self.tree.selection_set(row);self.toggle();return 'break'
    def toggle(self,event=None):
        sel=self.tree.selection()
        d=self.rows.get(sel[0]) if sel else None
        if not d or not eligible(d):return
        if d['id'] in self.selected:self.selected.remove(d['id'])
        else:self.selected.add(d['id'])
        self.tree.item(sel[0],text=('☑ ' if d['id'] in self.selected else '☐ ')+d['name'])
        return 'break'
    def save(self):
        rows=[d for d in self.rows.values() if eligible(d) and d['id'] in self.selected]
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            tmp=self.path.with_suffix('.tmp');tmp.write_text(json.dumps(sorted(self.selected),ensure_ascii=False),'utf8');tmp.replace(self.path)
            blob=profile(self.voice)
            applied=0;pending=0
            for d in rows:
                if not d.get('bound'):pending+=1;continue
                if apply_profile(d,blob)==0:applied+=1
                else:pending+=1
            if applied:
                self.msg.set(f'Профиль передан: {applied}. Перезапусти приложение, использующее микрофон, для нового потока. Ожидают пакета: {pending}.')
            elif pending:
                self.msg.set(f'Выбор сохранён ({pending}). Windows APO пока не привязан; системная обработка НЕ включена.')
            else:self.msg.set('Устройства не выбраны; системные настройки не менялись.')
            self.on_update(self.msg.get())
        except Exception as exc:messagebox.showerror('Focus Studio',str(exc),parent=self.window)
