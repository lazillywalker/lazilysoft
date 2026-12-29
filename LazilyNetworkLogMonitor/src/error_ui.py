import subprocess
from gi.repository import Gtk as G,GLib
import vault
import errors
from report import stamp


def system(*args,check=True):
    p=subprocess.run(['systemctl','--user',*args],capture_output=True,text=True,timeout=15)
    if check and p.returncode: raise RuntimeError(p.stderr or p.stdout)
    return p.stdout.strip()

class ErrorPanel(G.Dialog):
    def __init__(self,parent):
        from gui import combo,box
        t=parent.t
        super().__init__(title=t('errors'),transient_for=parent,modal=True)
        self.p=parent
        self.d=errors.open_db()
        self.set_default_size(940,680)
        self.set_border_width(12)
        area=self.get_content_area()
        area.set_spacing(8)
        def line():
            b=box()
            area.pack_start(b,False,False,0)
            return b
        top=line()
        self.state=G.Label(xalign=0)
        top.pack_start(self.state,True,True,0)
        parent.button(top,'start',self.start,'suggested-action')
        parent.button(top,'stop',self.stop)
        parent.button(top,'clear',self.clear,'destructive-action')
        line().add(G.Label(label=t('notice'),xalign=0))
        days,sys,ctx=errors.config(self.d)
        opts=line()
        opts.add(G.Label(label=t('edays')))
        self.days=G.SpinButton.new_with_range(1,3650,1)
        self.days.set_value(days)
        opts.add(self.days)
        self.ctx=G.CheckButton(label=t('context'),active=bool(ctx))
        opts.add(self.ctx)
        parent.button(opts,'apply',self.apply)
        self.sys=G.CheckButton(label=t('system'),active=bool(sys))
        line().add(self.sys)
        filters=line()
        self.kind=combo([(k,t('syscat' if k=='system' else k)) for k in ['all','network','dns','device','crash','monitor','app','system']],'all')
        filters.add(self.kind)
        self.offset=0
        parent.button(filters,'search',lambda:self.load(0))
        parent.button(filters,'‹',lambda:self.load(max(self.offset-100,0)))
        self.page=G.Label()
        filters.add(self.page)
        parent.button(filters,'›',lambda:self.load(self.offset+100))
        filters.pack_start(G.Label(),True,True,0)
        self.model=G.ListStore(str,str,str,str,str)
        tree=G.TreeView(model=self.model)
        for i,k in enumerate(['last','kind','source','n','message']):
            col=G.TreeViewColumn(t(k),G.CellRendererText(),text=i)
            col.set_resizable(True)
            col.set_max_width(390)
            tree.append_column(col)
        tree.get_selection().connect('changed',lambda s:parent.safe(lambda:self.select(s)))
        self.text=G.TextView(editable=False,wrap_mode=G.WrapMode.WORD_CHAR)
        for w,h in [(tree,165),(self.text,110)]:
            sw=G.ScrolledWindow(min_content_height=h)
            sw.add(w)
            area.pack_start(sw,True,True,0)
        foot=line()
        self.details=G.CheckButton(label=t('details'))
        foot.add(self.details)
        foot.pack_start(G.Label(),True,True,0)
        parent.button(foot,'export',self.export,'suggested-action')
        self.add_button('×',G.ResponseType.CLOSE)
        self.kind.connect('changed',lambda *_:parent.safe(lambda:self.load(0)))
        self.load(0)
        self.timer=GLib.timeout_add_seconds(5,self.refresh)
        self.connect('destroy',lambda *_:GLib.source_remove(self.timer))
    def refresh(self):
        self.p.safe(self.state_update)
        return True
    def load(self,offset):
        items=errors.groups(self.d,self.kind.get_active_id(),offset)
        if offset and not items: return
        self.offset=offset
        self.model.clear()
        self.text.get_buffer().set_text('')
        vault.audit('errors.view',groups=len(items))
        self.items=items
        for r in items:
            self.model.append([stamp(r['latest']),self.p.t('syscat' if r['kind']=='system' else r['kind']),r['source'],str(r['n']),r['message']])
        self.page.set_text(f'{offset+1 if items else 0}–{offset+len(items)}')
        self.state_update()
    def state_update(self):
        status=self.d.execute("SELECT field('status',msg,0) FROM status").fetchone()
        state=system('is-active',errors.UNIT,check=False)
        self.state.set_text(state+'   '+(status[0] if status and state=='active' else '')+'   '+f'{errors.FILE.stat().st_size/1e6:.1f} / 100 MB')
    def select(self,s):
        model,it=s.get_selected()
        if it is None: return
        row=self.items[model.get_path(it).get_indices()[0]]
        vault.audit('errors.detail',record=row['id'])
        data=errors.detail(self.d,row['id'])
        lines=[f"{stamp(row['latest'])}  {row['source']}   PRIORITY={row['severity']}  {row['message']}"]
        lines.extend(f'{dt:+d}s   {txt}' for dt,txt in data)
        self.text.get_buffer().set_text('\n'.join(lines))
    def start(self):
        saved=errors.config(self.d)
        if saved!=(self.days.get_value_as_int(),self.sys.get_active(),self.ctx.get_active()):
            self.p.message(self.p.t('savefirst'))
            return
        if self.p.message(self.p.t('errorconsent'),True):
            vault.audit('errors.start.request')
            system('enable','--now','lazily-network-log-monitor-cleanup.timer',errors.UNIT)
            self.load(0)
    def stop(self):
        vault.audit('errors.stop.request')
        system('disable','--now',errors.UNIT)
        self.load(0)
    def apply(self):
        if self.p.message(self.p.t('warning'),True):
            was_active=system('is-active',errors.UNIT,check=False)=='active'
            if was_active: system('stop',errors.UNIT)
            try:
                errors.configure(self.d,self.days.get_value_as_int(),self.sys.get_active(),self.ctx.get_active())
                vault.audit('errors.settings',values=errors.config(self.d))
                errors.clean(self.d)
            finally:
                if was_active: system('start',errors.UNIT)
            self.load(0)
    def clear(self):
        if self.p.message(self.p.t('econfirm'),True):
            active=system('is-active',errors.UNIT,check=False)=='active'
            if active: system('stop',errors.UNIT)
            try:
                vault.audit('errors.delete.request')
                with self.d: n=self.d.execute('DELETE FROM sealed_incidents').rowcount
                vault.audit('errors.delete',rows=n)
                self.d.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            finally:
                if active: system('start',errors.UNIT)
            self.load(0)
    def export(self):
        self.p.preview(errors.output(self.d,self.kind.get_active_id(),self.details.get_active()),'json','errors-',self)
