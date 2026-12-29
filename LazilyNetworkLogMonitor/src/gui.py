import vault
import gi,locale,subprocess,datetime,os
gi.require_version('Gtk','3.0')
from gi.repository import Gtk as G,GLib
from db import ROOT,connect,settings,save,size
from report import stamp,report,rows,period
from pathlib import Path
UNIT='lazily-network-log-monitor'
LANG=['ja','en','de','ko']
BASE=Path(__file__).parent

def ctl(*args,check=True):
    p=subprocess.run(['/usr/bin/systemctl','--user',*args,UNIT+'.service'],capture_output=True,text=True,timeout=12)
    if check and p.returncode: raise RuntimeError(p.stderr or p.stdout)
    return p.stdout.strip()

def combo(items,selected,editable=False):
    w=G.ComboBoxText.new_with_entry() if editable else G.ComboBoxText()
    for key,title in items: w.append(key,title)
    w.set_active_id(selected)
    return w

def box(vertical=False):
    return G.Box(orientation=G.Orientation.VERTICAL if vertical else G.Orientation.HORIZONTAL,spacing=8)

class Main(G.Window):
    def __init__(self):
        super().__init__(title='Lazily Network Log Monitor   ·   0.1.3')
        self.set_default_size(1100,620)
        self.set_border_width(16)
        self.db=connect()
        if (ROOT/'errors.sqlite3').exists():
            import errors
            errors.open_db().close()
        c=settings(self.db)
        lang=c['lang'] if c['lang']!='auto' else (locale.getlocale()[0] or 'en')[:2]
        idx=1+LANG.index(lang if lang in LANG else 'en')
        strings=[line.split('\t') for line in (BASE/'lang.tsv').read_text().splitlines()]
        self.tr={v[0]:v[idx] for v in strings}
        t=self.t
        root=box(True)
        self.add(root)
        def bar():
            b=box()
            root.pack_start(b,False,False,0)
            return b
        head=bar()
        self.status=G.Label(xalign=0,selectable=True)
        head.pack_start(self.status,True,True,0)
        self.button(head,'start',self.start,'suggested-action')
        self.button(head,'stop',lambda:(ctl('stop'),vault.audit('network.stop'),self.refresh()))
        self.button(head,'errors',self.errors)
        self.button(head,'audit',self.audit_view)
        self.button(head,'settings',self.config)
        self.button(head,'help',lambda:self.message((BASE/('help_'+(lang if lang in LANG else 'en'))).read_text()))
        self.info=G.Label(xalign=0,selectable=True)
        bar().add(self.info)
        filters=bar()
        self.span=combo([(k,self.t(k) if k in ('today','yesterday','all') else k) for k in ['today','yesterday','1d','3d','7d','14d','30d','all']],'7d',True)
        filters.add(self.span)
        self.q=G.Entry(placeholder_text=t('query'))
        self.q.connect('activate',lambda *_:self.safe(self.search))
        filters.pack_start(self.q,True,True,0)
        self.focus=combo([(k,t(k)) for k in ['all','night','new','syn','tx','rx']],'all')
        filters.add(self.focus)
        self.button(filters,'search',self.search,'suggested-action')
        self.keys='last app peer port proto tx rx scope state first local lp pid path iface'.split()
        self.model=G.ListStore(*([str]*len(self.keys)))
        tree=G.TreeView(model=self.model)
        for i,key in enumerate(self.keys):
            col=G.TreeViewColumn(t(key),G.CellRendererText(),text=i)
            col.set_resizable(True)
            col.set_max_width(360)
            col.set_clickable(True)
            col.connect('clicked',lambda _,k=key:self.safe(lambda:self.order(k)))
            tree.append_column(col)
        sw=G.ScrolledWindow()
        sw.add(tree)
        root.pack_start(sw,True,True,0)
        foot=bar()
        self.button(foot,'‹',lambda:self.load(-200))
        self.page=G.Label()
        foot.add(self.page)
        self.button(foot,'›',lambda:self.load(200))
        self.button(foot,'history',self.history)
        self.button(foot,'open',lambda:subprocess.Popen(['xdg-open',str(ROOT)]))
        self.button(foot,'delete',self.delete,'destructive-action')
        foot.pack_start(G.Label(),True,True,0)
        self.mask=G.CheckButton(label=t('mask'),active=True)
        foot.add(self.mask)
        self.fmt=combo([(x,x.upper()) for x in ['md','json','txt','csv']],'md')
        foot.add(self.fmt)
        self.button(foot,'export',self.export,'suggested-action')
        self.search()
        self.refresh()
        GLib.timeout_add_seconds(5,self.refresh)

    def t(self,key): return self.tr.get(key,key.upper())
    def safe(self,fn):
        try: fn()
        except Exception as e: self.message(str(e))
    def button(self,b,key,fn,style=None):
        w=G.Button(label=self.t(key))
        if style: w.get_style_context().add_class(style)
        w.connect('clicked',lambda *_:self.safe(fn))
        b.add(w)
    def message(self,msg,ask=False):
        d=G.MessageDialog(transient_for=self,modal=True,text=msg,buttons=G.ButtonsType.YES_NO if ask else G.ButtonsType.OK)
        result=d.run()
        d.destroy()
        return result==G.ResponseType.YES
    def start(self):
        if self.message(self.t('consent'),True):
            ctl('start')
            vault.audit('network.start')
            subprocess.run(['systemctl','--user','enable','--now',UNIT+'-cleanup.timer'],check=True)
        self.refresh()
    def refresh(self):
        try:
            c=settings(self.db)
            active=ctl('is-active',check=False)=='active'
            e=self.db.execute("SELECT at,field('event',msg,0) FROM monitor_events ORDER BY rowid DESC LIMIT 1").fetchone()
            a,b=self.db.execute('SELECT min(last),max(last) FROM connections').fetchone()
            if GLib.get_monotonic_time()>=getattr(self,'next_totals',0):
                self.totals=self.db.execute('SELECT count(*),sum(tx),sum(rx) FROM connections WHERE last>=?',(period('today')[0],)).fetchone()
                self.next_totals=GLib.get_monotonic_time()+30000000
            n,x,y=self.totals
            self.status.set_text('AES-GCM  ·  '+self.t('on' if active else 'off')+'    '+(stamp(e[0])+'  '+e[1] if e else ''))
            self.info.set_text(f"{self.t('today')}  {n}    ↑ {x if x!=None else '—'} B    ↓ {y if y!=None else '—'} B      {size()/1e6:.1f} / {c['mb']} MB     {c['days'] or '∞'} d    {stamp(a)}  –  {stamp(b)}")
        except Exception as e: self.status.set_text(str(e))
        return True
    def filters(self): return self.span.get_active_id() or self.span.get_child().get_text().strip(),self.q.get_text(),self.focus.get_active_id()
    def search(self):
        self.offset=0
        self.sort=self.focus.get_active_id()
        if self.sort not in ('tx','rx'): self.sort='last'
        self.desc=True
        self.load()
    def order(self,key):
        self.desc=not self.desc if self.sort==key else True
        self.sort=key
        self.offset=0
        self.load()
    def load(self,delta=0):
        pos=max(0,self.offset+delta)
        items=rows(self.db,*self.filters(),offset=pos,sort=self.sort,desc=self.desc)
        if delta>0 and not items: return
        self.offset=pos
        vault.audit('network.view',rows=len(items),offset=pos)
        self.model.clear()
        for r in items:
            self.model.append([stamp(r[k]) if k in ('first','last') else '—' if r[k] is None else str(r[k]) for k in self.keys])
        self.page.set_text(f'{pos+1 if items else 0}–{pos+len(items)}')
    def audit_view(self):
        d=G.Dialog(title=self.t('audit'),transient_for=self,modal=True)
        d.add_button('×',G.ResponseType.CLOSE)
        d.set_default_size(820,500)
        sw=G.ScrolledWindow()
        w=G.TextView(editable=False,monospace=True,wrap_mode=G.WrapMode.CHAR)
        w.get_buffer().set_text(vault.history())
        sw.add(w)
        d.get_content_area().pack_start(sw,True,True,0)
        d.show_all()
        d.run()
        d.destroy()
    def history(self):
        vault.audit('monitor.view')
        events=[stamp(t)+'  '+msg for t,msg in self.db.execute("SELECT at,field('event',msg,0) FROM monitor_events ORDER BY rowid DESC LIMIT 12")]
        jobs=[stamp(t)+'  −'+str(n) for t,n in self.db.execute('SELECT at,removed FROM maintenance_log ORDER BY rowid DESC LIMIT 5')]
        timer=subprocess.run(['systemctl','--user','show',UNIT+'-cleanup.timer','-p','NextElapseUSecRealtime'],capture_output=True,text=True,timeout=4)
        self.message('\n'.join(events+jobs+[timer.stdout.strip()]))
    def delete(self):
        if self.message(self.t('confirm'),True):
            vault.audit('network.delete.request')
            with self.db: n=self.db.execute('DELETE FROM sealed_connections').rowcount
            vault.audit('network.delete',rows=n)
            self.db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            self.next_totals=0
            self.search()
            self.refresh()
    def dialog(self,key,action):
        d=G.Dialog(title=self.t(key),transient_for=self,modal=True)
        d.add_button('×',G.ResponseType.CANCEL)
        d.add_button(self.t(action),G.ResponseType.OK)
        d.get_content_area().set_border_width(14)
        return d
    def config(self):
        d=self.dialog('settings','apply')
        c=settings(self.db)
        grid=G.Grid(column_spacing=12,row_spacing=8)
        d.get_content_area().add(grid)
        boot=ctl('is-enabled',check=False)=='enabled'
        fields={}
        for i,(k,v) in enumerate((c|{'boot':boot}).items()):
            if isinstance(v,bool):
                w=G.CheckButton(label=self.t(k),active=v)
                grid.attach(w,0,i,2,1)
            else:
                grid.attach(G.Label(label=self.t(k),xalign=0),0,i,1,1)
                if k=='lang': w=combo(list(zip(['auto']+LANG,['Auto','日本語','English','Deutsch','한국어'])),v)
                else: w=G.Entry(text=str(v))
                grid.attach(w,1,i,1,1)
            fields[k]=w
        d.show_all()
        try:
            if d.run()!=G.ResponseType.OK: return
            for k,v in c.items():
                w=fields[k]
                c[k]=w.get_active_id() if k=='lang' else w.get_active() if isinstance(v,bool) else type(v)(w.get_text())
            enabled=fields['boot'].get_active()
        finally: d.destroy()
        if c['auto'] and not self.message(self.t('warning'),True): return
        if enabled and not boot and not self.message(self.t('consent'),True): return
        old=settings(self.db)
        save(self.db,c)
        vault.audit('network.settings',changed=[k for k in c if c[k]!=old[k]],login=enabled)
        if enabled!=boot: ctl('enable' if enabled else 'disable')
        if enabled or c['auto']:
            subprocess.run(['systemctl','--user','enable','--now',UNIT+'-cleanup.timer'],check=True)
        self.refresh()
    def errors(self):
        from error_ui import ErrorPanel
        panel=ErrorPanel(self)
        panel.show_all()
        try: panel.run()
        finally:
            panel.destroy()
            panel.d.close()
    def export(self):
        fmt=self.fmt.get_active_id()
        data=report(self.db,*self.filters(),fmt,self.mask.get_active())
        self.preview(data,fmt,'network-',self)
    def preview(self,data,fmt,prefix,owner):
        vault.audit(prefix+'preview',format=fmt)
        d=self.dialog('export','save')
        d.set_transient_for(owner)
        d.set_default_size(820,530)
        protect=G.CheckButton(label=self.t('encrypt'),active=True)
        pw=G.Entry(visibility=False,placeholder_text=self.t('password'))
        confirm=G.Entry(visibility=False,placeholder_text=self.t('repeat'))
        for item in (protect,pw,confirm): d.get_content_area().pack_start(item,False,False,2)
        protect.connect('toggled',lambda b:[w.set_sensitive(b.get_active()) for w in (pw,confirm)])
        sw=G.ScrolledWindow()
        w=G.TextView(editable=False,monospace=True,wrap_mode=G.WrapMode.CHAR)
        w.get_buffer().set_text(data)
        sw.add(w)
        d.get_content_area().pack_start(sw,True,True,0)
        d.show_all()
        while d.run()==G.ResponseType.OK:
            if not protect.get_active():
                password=''
                break
            if len(pw.get_text())>=12 and pw.get_text()==confirm.get_text():
                password=pw.get_text()
                break
            pw.set_icon_from_icon_name(G.EntryIconPosition.SECONDARY,'dialog-warning')
            pw.grab_focus()
        else:
            d.destroy()
            return
        d.destroy()
        if not password and not self.message(self.t('plain'),True): return
        folder=ROOT/'exports'
        folder.mkdir(exist_ok=True,mode=0o700)
        chooser=G.FileChooserDialog(title=self.t('save'),transient_for=owner,action=G.FileChooserAction.SAVE)
        chooser.add_buttons('×',G.ResponseType.CANCEL,self.t('save'),G.ResponseType.OK)
        chooser.set_current_folder(str(folder))
        chooser.set_current_name(prefix+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.'+fmt+('.lnl' if password else ''))
        result=chooser.run()
        path=chooser.get_filename()
        chooser.destroy()
        if result==G.ResponseType.OK:
            payload=vault.export_bytes(data,password)
            meta=dict(format=fmt,encrypted=bool(password),path=path,bytes=len(payload))
            vault.audit(prefix+'export.request',**meta)
            try:
                with open(path,'xb') as f: f.write(payload)
            except OSError:
                vault.audit(prefix+'export.failed',**meta)
                raise
            vault.audit(prefix+'export.saved',**meta)
            self.message(path)

if __name__=='__main__':
    if os.getuid()==0: raise SystemExit('Run as desktop user')
    try: win=Main()
    except Exception as exc:
        msg='起動できません。旧版を閉じてキーリングと空き容量を確認してください。鍵を削除しないでください。\nCheck keyring, free space and old sessions.\n'+(str(exc) or type(exc).__name__)
        G.MessageDialog(text=msg,buttons=G.ButtonsType.CLOSE).run()
        raise SystemExit(1)
    win.connect('destroy',G.main_quit)
    win.show_all()
    G.main()
