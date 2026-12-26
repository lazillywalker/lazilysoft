from gi.repository import Gtk as G
import uuid
from engine import scan,usb
from devices import QMP,peripherals,passthrough

def manage(app):
    t=app.t
    proc=app.proc
    channel=app.channel
    active=app.active_usb
    def alive():
        return proc is not None and proc is app.proc and proc.poll() is None
    if not alive():return
    dlg=G.Dialog(title=t('devices'),transient_for=app,modal=True)
    dlg.add_buttons(t('close'),G.ResponseType.CLOSE)
    scroll=G.ScrolledWindow()
    scroll.set_policy(G.PolicyType.AUTOMATIC,G.PolicyType.AUTOMATIC)
    dlg.set_default_size(680,460)
    dlg.get_content_area().pack_start(scroll,True,True,0)
    area=G.Box(orientation=G.Orientation.VERTICAL)
    scroll.add(area)
    area.set_border_width(16)
    area.set_spacing(8)
    def message(s,ask=False):
        m=G.MessageDialog(transient_for=dlg,modal=True,text=str(s),
            buttons=G.ButtonsType.OK_CANCEL if ask else G.ButtonsType.OK)
        ok=m.run()==G.ResponseType.OK
        m.destroy()
        return ok
    def add(text,fn=None):
        w=G.Button(label=text) if fn else G.Label(label=text,xalign=0)
        if fn:w.connect('clicked',lambda *_:fn())
        else:w.set_line_wrap(True)
        area.add(w)
    def detach(ident):
        if not alive():return dlg.response(G.ResponseType.CLOSE)
        title,node,token=active[ident]
        if not message(t('eject')+'\n'+title,True) or not alive():return
        try:
            with QMP(channel) as q:q.detach(ident,node)
            del active[ident]
        except Exception as e: message(str(e))
        refresh()
    def connect(kind,key,rec,title):
        if not alive():return dlg.response(G.ResponseType.CLOSE)
        if not message(t('directusb' if kind=='host' else 'readwarn')+'\n'+title,True) or not alive():return
        ident='hot'+uuid.uuid4().hex[:12]
        try:
            if kind=='host':
                with QMP(channel) as q:passthrough(q,key,rec,ident)
                node=None
            else:
                with usb(key,rec,internal=kind=='internal',
                         confirm=lambda items:message(t('unmount')+'\n'+'\n'.join(i[1] for i in items),True),
                         protected=getattr(app,'in_use',())) as fd:
                    if not alive():return
                    with QMP(channel) as q:node=q.storage(fd,ident)
            active[ident]=(title,node,(kind,key))
        except InterruptedError:return
        except PermissionError as e:message(t('denied')+'\n'+str(e))
        except Exception as e:message(str(e))
        refresh()
    def refresh():
        for w in area.get_children():w.destroy()
        if not alive():return dlg.response(G.ResponseType.CLOSE)
        add(t('scan'),refresh)
        used={v[2] for v in active.values()}
        if active:add(t('connected'))
        for ident,(title,node,token) in active.items():
            if ident=='boot':add(title+' · '+t('bootlock'))
            else:add(t('disconnect')+'  '+title,lambda i=ident:detach(i))
        for kind in ('usb','internal','host'):
            add(t(kind))
            count=0
            try:
                records=peripherals() if kind=='host' else scan(internal=kind=='internal')
                for key,rec in records.items():
                    if (kind,key) in used:continue
                    title=(f'{rec[0]}  {rec[3]}:{rec[4]} · {key}' if kind=='host' else
                           f'{rec[0]}  {rec[2]/2**30:.1f} GiB · /dev/{key} · {rec[1]}')
                    add(t('connect')+'  '+title,lambda a=kind,b=key,c=rec,d=title:connect(a,b,c,d))
                    count+=1
            except Exception as e:add(str(e))
            if not count:add('—')
        dlg.show_all()
    app.usb_dialog=dlg
    try:
        refresh()
        if alive():dlg.run()
    finally:
        app.usb_dialog=None
        dlg.destroy()
