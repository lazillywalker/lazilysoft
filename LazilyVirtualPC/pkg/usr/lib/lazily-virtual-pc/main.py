#!/usr/bin/python3
import gi
gi.require_version('Gtk','3.0')
gi.require_version('Gdk','3.0')
from gi.repository import Gtk as G,Gdk,Pango
import tempfile, uuid, locale, traceback, sys, fcntl
from contextlib import nullcontext
from engine import *
from panel import manage
import importlib.util
from exchange_ui import Exchange, target_for

def row(*items,vertical=False):
    b=G.Box(orientation=G.Orientation.VERTICAL if vertical else G.Orientation.HORIZONTAL,spacing=10)
    for w in items: b.pack_start(w,w.get_hexpand() if not vertical else w.get_vexpand(),True,0)
    return b

def label(text):
    return G.Label(label=text,xalign=0)

def button(title,fn,style=None):
    b=G.Button(label=title)
    b.connect('clicked',lambda *_:fn())
    if style: b.get_style_context().add_class(style)
    return b

def spin(lo,hi,value):
    s=G.SpinButton.new_with_range(lo,hi,1)
    s.set_value(value)
    return s

def combo(items,active):
    c=G.ComboBoxText()
    for key,title in items: c.append(key,title)
    c.set_active_id(active)
    return c

def get(path):
    return json.loads(path.read_text()) if path.exists() else {}

def description(rec):
    return f'{rec[0]}  ·  {rec[2]/2**30:.1f} GiB  ·  {rec[1]}'

class App(G.Window):
    __gtype_name__="LazilyVirtualPcWindow"
    transferring=False
    proc=None
    temp=None
    copying=False
    def __init__(self):
        super().__init__(title='Lazily Virtual PC')
        self.set_default_size(960,620)
        self.set_border_width(18)
        self.connect('delete-event',self.closing)
        self.prefs=HOME/'settings.json'
        self.settings=get(self.prefs)
        self.langs={}
        for folder in (Path(__file__).parent/'locales',HOME/'locales'):
            for file in folder.glob('*.json'):
                data=get(file)
                if 'name' in data: self.langs[file.stem]={**self.langs.get(file.stem,{}),**data}
        lang=self.settings.get('lang',(locale.getlocale()[0] or 'en').split('_')[0])
        self.lang=lang if lang in self.langs else 'en'
        self.db=HOME/'pcs.json'
        self.pcs=get(self.db)
        self.build(self.settings.get('pc','new'))
        GLib.timeout_add_seconds(4,self.timer)
        self.show_all()
        if missing() or not (CODE.is_file() and VARS.is_file()): self.diag()

    def t(self,k):
        return self.langs[self.lang].get(k,self.langs['en'][k])

    def build(self,key):
        if self.get_child(): self.remove(self.get_child())
        t=self.t
        if key not in self.pcs: key='new'
        self.pc=combo([('new','＋  '+t('new'))]+[(i,d['title']) for i,d in self.pcs.items()],key)
        self.pc.set_hexpand(True)
        self.pc.connect('changed',lambda c:self.load(c.get_active_id()))
        lang=combo([(i,d['name']) for i,d in self.langs.items()],self.lang)
        lang.connect('changed',self.translate)
        heading=label('')
        heading.set_markup('<span size="x-large" weight="bold">Lazily Virtual PC</span>')
        heading.set_hexpand(True)
        self.titlebox=G.Entry(hexpand=True)
        self.cpu=spin(1,os.cpu_count() or 4,4)
        self.ram=spin(1,256,8)
        self.size=spin(1,4096,32)
        self.net=G.CheckButton(label=t('net'))
        self.fw=combo([('uefi','UEFI'),('bios','Legacy BIOS')],'uefi')
        self.folder=G.Entry(hexpand=True,editable=False)
        self.choosefolder=button(t('browse'),self.choose_folder)
        self.capacity=label('')
        self.order=combo([('disk',t('disk')),('iso','ISO → '+t('disk')),('usb','USB → '+t('disk'))],'disk')
        self.size.connect('value-changed',lambda *_:self.show_space())
        self.removebtn=button(t('delete'),self.trash)
        self.savebtn=button(t('save'),self.persist)
        self.importbtn=button(t('import'),lambda:self.browse(True))
        self.iso=G.Entry(placeholder_text=t('iso'),hexpand=True)
        self.iso.drag_dest_unset()
        self.iselect=G.RadioButton.new_with_label_from_widget(None,'ISO')
        self.uselect=G.RadioButton.new_with_label_from_widget(self.iselect,t('usb'))
        self.usbs=G.ComboBoxText(hexpand=True)
        self.usbs.connect('changed',self.usb_changed)
        self.devices=None
        self.usbs.set_tooltip_text(t("choose"))
        self.auto=G.CheckButton(label=t('auto'))
        self.auto.set_active(self.settings.get('auto',True))
        self.auto.connect('toggled',self.autoscan)
        self.previous=label('')
        self.previous.set_ellipsize(Pango.EllipsizeMode.END)
        self.sound=G.CheckButton(label=t('sound'))
        self.mic=G.CheckButton(label=t('mic'))
        self.sound.connect('toggled',lambda w:self.mic.set_sensitive(w.get_active()))
        self.devicebtn=button(t('devices'),lambda:manage(self))
        self.status=label(t('done'))
        self.status.set_hexpand(True)
        self.stopbtn=button(t('stop'),self.shutdown)
        self.killbtn=button(t('force'),self.force)
        self.startbtn=button(t('start'),self.start_selected,'suggested-action')
        self.attachbtn=button(t('attach'),lambda:self.run('attach'))
        self.installbtn=button(t('install'),lambda:self.run('install'),'suggested-action')
        self.center=button(t('x_center'),self.exchange)
        self.xopen=button(t('x_short'),self.open_exchange)
        self.form=row(
            row(heading,button(t('check'),self.diag),lang),
            G.Separator(),row(label(t('list')),self.pc,button(t('search'),self.search),button(t('link'),lambda:self.browse(True,True)),self.removebtn),
            row(label(t('title')),self.titlebox,self.fw,self.net),
            row(self.sound,self.mic,self.center),
            row(label('CPU'),self.cpu,label(t('ram')),self.ram,label(t('size')),self.size),
            row(label(t('folder')),self.folder,self.choosefolder,self.importbtn),
            row(self.capacity),
            G.Separator(),row(label(t('media')),self.auto,self.previous),
            row(self.iselect,self.iso,button(t('browse'),self.browse),button(t('detach'),lambda:self.detach('iso'))),
            row(self.uselect,self.usbs,button(t('scan'),lambda:self.refresh(True)),button(t('detach'),lambda:self.detach('usb'))),
            row(label(t('order')),self.order,self.startbtn,self.attachbtn),
            row(self.savebtn,button(t('live'),lambda:self.run('live')),self.installbtn),
            G.Label(label=t('hint'),xalign=0,wrap=True),vertical=True)
        self.form.drag_dest_set(G.DestDefaults.ALL,[],Gdk.DragAction.COPY)
        self.form.drag_dest_add_uri_targets()
        self.form.connect('drag-data-received',self.drop)
        self.add(row(self.form,G.Separator(),row(self.status,self.xopen,self.devicebtn,self.stopbtn,self.killbtn),vertical=True))
        self.load(key)
        self.mode(False)
        self.show_all()
        if self.auto.get_active(): self.refresh()

    def load(self,key):
        self.loading=True
        self.key=key
        self.settings['pc']=key
        save(self.prefs,self.settings)
        d=self.pcs.get(key,self.settings.get('draft',{}))
        new=key=='new'
        for w in (self.size,self.choosefolder,self.fw,self.importbtn): w.set_sensitive(new)
        for w in (self.startbtn,self.attachbtn,self.removebtn,self.xopen,self.center): w.set_sensitive(not new)
        self.installbtn.set_label(self.t('install' if new else 'repair'))
        self.order.set_sensitive(not new)
        self.order.set_active_id(d.get('order','disk') if not new else 'disk')
        self.titlebox.set_text(d.get('title','Linux'))
        self.cpu.set_value(d.get('cpu',4))
        self.ram.set_value(d.get('ram',8))
        self.size.set_value(d.get('size',32))
        self.net.set_active(d.get('net',True))
        self.sound.set_active(d.get('sound',True))
        self.mic.set_active(d.get('mic',False))
        self.mic.set_sensitive(self.sound.get_active())
        self.fw.set_active_id('uefi' if d.get('uefi',True) else 'bios')
        location=str(Path(d['external']).parent) if d.get('external') else d.get('folder',str(HOME))
        self.folder.set_text(location)
        self.folder.set_tooltip_text(location)
        self.iso.set_text(d.get('iso',''))
        (self.uselect if d.get('usb') else self.iselect).set_active(True)
        if self.usbs.get_model() is not None and len(self.usbs.get_model()): self.usbs.set_active(0)
        self.removebtn.set_label(self.t('unlink' if d.get('external') else 'delete'))
        self.pc.set_tooltip_text(d.get('external'))
        self.previous.set_text(self.t('prev')+'  '+d['last'] if d.get('last') else '')

        self.saved_usb=d.get('usb_token')
        self.restore_usb()
        self.loading=False
        self.show_space()

    def restore_usb(self):
        for name,record in (self.devices or {}).items():
            if usb_token(name,record)==self.saved_usb:
                iso=self.iselect.get_active()
                self.usbs.set_active_id(name)
                if iso:self.iselect.set_active(True)
                break

    def choose_folder(self):
        if self.key!='new':return
        box=G.FileChooserDialog(title=self.t('folder'),transient_for=self,action=G.FileChooserAction.SELECT_FOLDER)
        box.add_buttons(self.t('cancel'),G.ResponseType.CANCEL,'OK',G.ResponseType.OK)
        box.set_create_folders(True)
        old=Path(self.folder.get_text())
        box.set_current_folder(str(old if old.is_dir() else Path.home()))
        chosen=box.get_filename() if box.run()==G.ResponseType.OK else None
        box.destroy()
        if chosen:self.set_folder(Path(chosen))

    def set_folder(self,folder):
        if self.key!='new':return
        try: available(folder)
        except OSError:return self.dialog(self.t('folder_error')+'\n'+str(folder))
        self.folder.set_text(str(folder))
        self.folder.set_tooltip_text(str(folder))
        self.persist()
        self.show_space()

    def show_space(self):
        if getattr(self,'loading',True) or not hasattr(self,'key'):return
        location=Path(self.folder.get_text())
        try:
            free=available(location)
            info=[self.t('maximum')+f' {self.size.get_value_as_int()} GiB']
            if self.key!='new':
                d=self.pcs[self.key]
                size=usage(disk_path(d,Path(d['folder'])/self.key))
                allocated=f'{size/2**30:.2f} GiB' if size>=2**30 else f'{size/2**20:.2f} MiB'
                info.append(self.t('actual')+' '+allocated)
            info.append(self.t('free')+f' {free/2**30:.1f} GiB')
            self.capacity.set_text('   ·   '.join(info))
        except OSError:self.capacity.set_text(self.t('folder_error'))

    def detach(self,kind):
        if kind=='iso':self.iso.set_text('')
        else:
            self.usbs.set_active(0)
            self.saved_usb=None
            self.previous.set_text('')
        if self.order.get_active_id()==kind:self.order.set_active_id('disk')
        self.persist()

    def start_selected(self):
        selected=self.order.get_active_id()
        if selected in ('iso','usb'):
            (self.iselect if selected=='iso' else self.uselect).set_active(True)
            self.run('install')
        else:self.run('disk')

    def translate(self,c):
        self.persist()
        self.lang=c.get_active_id()
        self.settings['lang']=self.lang
        save(self.prefs,self.settings)
        self.build(self.key)

    def persist(self):
        d=dict(self.pcs.get(self.key,self.settings.get('draft',{})))
        d.update(title=self.titlebox.get_text().strip() or 'Linux',cpu=self.cpu.get_value_as_int(),
            ram=self.ram.get_value_as_int(),size=self.size.get_value_as_int(),net=self.net.get_active(),
            sound=self.sound.get_active(),mic=self.sound.get_active() and self.mic.get_active(),
            uefi=self.fw.get_active_id()=='uefi',iso=self.iso.get_text(),usb=self.uselect.get_active())
        name=self.usbs.get_active_id()
        d['order']=self.order.get_active_id() or 'disk'
        if name:
            d['last']=description(self.devices[name])
            self.saved_usb=usb_token(name,self.devices[name])
        if self.saved_usb:d['usb_token']=self.saved_usb
        else:
            d.pop('usb_token',None)
            d.pop('last',None)
        if self.key=='new':
            d['folder']=self.folder.get_text()
            self.settings['draft']=d
            save(self.prefs,self.settings)
        else:
            self.pcs[self.key]=d
            save(self.db,self.pcs)
            if self.pc.get_active_text()!=d['title']:
                self.pc.get_model().set_value(self.pc.get_active_iter(),0,d['title'])
        self.status.set_text('✓  '+self.t('save'))
        return d

    def dialog(self,text,ask=False):
        box=G.MessageDialog(transient_for=self,modal=True,message_type=G.MessageType.QUESTION if ask else G.MessageType.INFO,
            buttons=G.ButtonsType.OK_CANCEL if ask else G.ButtonsType.OK,text=str(text)[:1000])
        ans=box.run()
        box.destroy()
        return ans==G.ResponseType.OK

    def diag(self):
        bad=missing()
        if not importlib.util.find_spec("guestfs"): bad.append(self.t("x_need"))
        if not (CODE.is_file() and VARS.is_file()): bad.append('ovmf')
        self.dialog(os.uname().machine+'  •  '+str(shutil.disk_usage(HOME).free//2**30)+' GiB free  •  '+str(HOME)+'\n'+('KVM ✓' if kvm() else 'KVM ✗  /  TCG')+'\n'+(self.t('missing')+'\n'+', '.join(bad) if bad else 'QEMU GTK / qemu-img / OVMF / lsblk ✓'))

    def autoscan(self,w):
        self.settings['auto']=w.get_active()
        save(self.prefs,self.settings)
        if w.get_active(): self.refresh(True)

    def usb_changed(self,w):
        if w.get_active_id():
            self.uselect.set_active(True)
            self.saved_usb=usb_token(w.get_active_id(),self.devices[w.get_active_id()])

    def refresh(self,manual=False):
        rejected=[]
        try:
            devices=scan(rejected)
            message=self.t('choose' if devices else ('excluded' if rejected else 'empty'))
            unavailable=[f'{m} /dev/{n}' for n,m,empty in rejected if empty]
            if unavailable:message=self.t('zero')+' · '+', '.join(unavailable)
        except Exception as e:
            devices={}
            message=self.t('failed')
            self.status.set_text(str(e))
        old=self.usbs.get_active_id()
        if devices==self.devices and not manual and message==self.usb_message: return
        keep=old in devices and devices[old]==(self.devices or {}).get(old)
        self.devices=devices
        self.usb_message=message
        self.usbs.remove_all()
        if len(devices)==1:
            message_label=message+' · '+next(iter(devices.values()))[0]
        else:
            message_label=f"{message} ({len(devices)})" if devices else message
        self.usbs.append_text(message_label)
        for k,v in devices.items(): self.usbs.append(k,description(v)+'  /dev/'+k)
        if keep:
            was_usb=self.uselect.get_active()
            self.usbs.set_active_id(old)
            if not was_usb: self.iselect.set_active(True)
        else:
            self.usbs.set_active(0)
            self.restore_usb()

    def search(self):
        box=G.FileChooserDialog(title=self.t('search'),transient_for=self,action=G.FileChooserAction.SELECT_FOLDER)
        box.add_buttons(self.t('cancel'),G.ResponseType.CANCEL,self.t('search'),G.ResponseType.OK)
        box.set_current_folder(str(Path.home()))
        root=box.get_filename() if box.run()==G.ResponseType.OK else None
        box.destroy()
        if not root: return
        paths=sorted(search_disks(root))
        if not paths: return self.dialog(self.t('none'))
        dialog=G.Dialog(title=self.t('search'),transient_for=self,modal=True)
        dialog.add_buttons(self.t('cancel'),G.ResponseType.CANCEL,self.t('link'),G.ResponseType.OK)
        choices=combo([(str(i),str(p)) for i,p in enumerate(paths)],'0')
        dialog.get_content_area().pack_start(choices,True,True,12)
        dialog.show_all()
        ok=dialog.run()==G.ResponseType.OK
        index=choices.get_active()
        dialog.destroy()
        if ok and index>=0: self.link(paths[index])

    def link(self,path):
        self.persist()
        cfg=dict(self.settings.get('draft',{}))
        cfg.setdefault('cpu',4)
        cfg.setdefault('ram',8)
        cfg.setdefault('net',True)
        cfg['title']=path.stem
        try:
            cfg=existing_vm(path,self.pcs,cfg)
        except FileExistsError:
            return self.dialog(self.t('duplicate'))
        except (ValueError,OSError,sp.SubprocessError) as exc:
            return self.dialog(self.t('invalid')+'\n'+str(exc))
        fw=firmware_candidate(path)
        dialog=G.Dialog(title=self.t('link'),transient_for=self,modal=True)
        dialog.add_buttons(self.t('cancel'),G.ResponseType.CANCEL,self.t('link'),G.ResponseType.OK)
        name=G.Entry(text=cfg['title'])
        uefi=G.CheckButton(label='UEFI')
        uefi.set_active(bool(fw) or cfg.get('uefi',True))
        content=dialog.get_content_area()
        content.set_border_width(16)
        content.set_spacing(10)
        for item in (label(str(path)),name,uefi,label(self.t('direct'))): content.add(item)
        if fw:
            use_fw=G.CheckButton(label=self.t('variables')+' '+fw.name)
            use_fw.set_active(True)
            uefi.connect('toggled',lambda w:use_fw.set_sensitive(w.get_active()))
            content.add(use_fw)
        dialog.show_all()
        ok=dialog.run()==G.ResponseType.OK
        cfg.update(title=name.get_text().strip() or path.stem,uefi=uefi.get_active())
        copy_fw=fw if fw and cfg['uefi'] and use_fw.get_active() else None
        dialog.destroy()
        if ok: self.build(link_vm(self.db,self.pcs,cfg,copy_fw))

    def timer(self):
        if self.auto.get_active() and self.form.get_sensitive(): self.refresh()
        return True

    def drop(self,w,ctx,x,y,data,info,time):
        uris=data.get_uris()
        p=Gio.File.new_for_uri(uris[0]).get_path() if len(uris)==1 else None
        G.drag_finish(ctx,bool(p),False,time)
        if p: self.select(Path(p))
        else: self.dialog(self.t('invalid'))

    def browse(self,disk=False,direct=False):
        box=G.FileChooserDialog(title=self.t('browse'),transient_for=self,action=G.FileChooserAction.OPEN)
        box.add_buttons(self.t('cancel'),G.ResponseType.CANCEL,'OK',G.ResponseType.OK)
        f=G.FileFilter()
        for ext in (['qcow2','vdi','vmdk'] if direct else ['qcow2','vdi','vmdk','img'] if disk else ['iso']):
            f.add_pattern('*.'+ext)
            f.add_pattern('*.'+ext.upper())
        box.add_filter(f)
        p=box.get_filename() if box.run()==G.ResponseType.OK else None
        box.destroy()
        if p: (self.link if direct else self.select)(Path(p))

    def select(self,p):
        if not p.is_file(): return self.dialog(self.t('invalid'))
        if p.suffix.lower()=='.iso':
            self.iso.set_text(str(p))
            self.iselect.set_active(True)
            self.persist()
        elif self.key=='new' and p.suffix.lower() in ('.qcow2','.img','.vdi','.vmdk'):
            self.run('import',p)
        else: self.dialog(self.t('invalid'))

    def trash(self):
        d=self.pcs[self.key]
        if d.get('external'):
            if self.dialog(self.t('unlink')+'?\n'+d['external']+'\n'+self.t('retain'),True):
                saved={k:v for k,v in self.pcs.items() if k!=self.key}
                save(self.db,saved)
                self.pcs=saved
                self.build('new')
            return
        path=Path(d['folder'])/self.key
        if not re.fullmatch('[a-f0-9]{32}',self.key) or path.is_symlink() or not (path/'disk.qcow2').is_file(): raise ValueError(path)
        if self.dialog(self.t('delete')+'?\n'+d['title']+'\n'+str(path),True):
            Gio.File.new_for_path(str(path)).trash(None)
            del self.pcs[self.key]
            save(self.db,self.pcs)
            self.build('new')

    def open_exchange(self):
        try:
            folder=target_for(self)
            Gio.AppInfo.launch_default_for_uri(folder.as_uri(),None)
        except Exception as exc:
            self.dialog(exc)

    def choose_send_files(self,target,folders=False,parent=None):
        chooser=G.FileChooserDialog(title=self.t('x_dirs' if folders else 'x_files'),transient_for=parent or self,modal=True,
                                    action=G.FileChooserAction.SELECT_FOLDER if folders else G.FileChooserAction.OPEN)
        try:
            chooser.add_buttons(G.STOCK_CANCEL,G.ResponseType.CANCEL,G.STOCK_OPEN,G.ResponseType.OK)
            chooser.set_select_multiple(True)
            chooser.set_current_folder(str(target))
            if chooser.run()!=G.ResponseType.OK:
                return []
            files=[Path(f) for f in chooser.get_filenames()]
        finally:
            chooser.destroy()
        return files

    def exchange(self):
        if self.proc or self.transferring or self.key not in self.pcs:
            return
        try:
            self.exchange_window=Exchange(self)
        except OSError as exc:
            self.dialog(exc)

    def mode(self,busy):
        self.form.set_sensitive(not busy)
        for b in (self.devicebtn,self.stopbtn,self.killbtn): b.set_sensitive(busy and not self.copying and not self.transferring)

    def run(self,action,path=None):
        if self.proc or self.transferring:return
        try:self.launch(action,path)
        except InterruptedError:return
        except (GLib.Error,OSError,ValueError,sp.SubprocessError) as exc:
            if self.temp and not self.proc:self.temp.cleanup(); self.temp=None
            if getattr(self,'control',None) and not self.proc:self.control.cleanup(); self.control=None
            error='busyusb' if busy_error(exc) else ('changed' if str(exc)=='USB changed' else
                  'sameusb' if str(exc)=='USB destination' else 'failed' if isinstance(exc,GLib.Error) else 'launch_error')
            self.dialog(self.t(error)+'\n'+str(exc))

    def launch(self,action,path=None):
        if self.transferring:return
        cfg=self.persist()
        fast=kvm()
        install=action=='install'
        kind=('usb' if cfg['usb'] else 'iso') if action in ('install','live') else action
        name=self.usbs.get_active_id()
        identity=(self.devices or {}).get(name)
        physical=kind in ('usb','attach')
        if physical and not identity: return self.dialog(getattr(self,'usb_message',self.t('choose')))
        if kind=='iso' and (not cfg['iso'].lower().endswith('.iso') or not Path(cfg['iso']).is_file()): return self.dialog(self.t('iso'))
        if kind!='import':
            if missing() or (cfg['uefi'] and not (CODE.is_file() and VARS.is_file())): return self.diag()
            if not fast and not self.dialog(self.t('slow'),True): return
        if physical and not self.dialog(self.t('usb')+'\n'+description(identity)+'\n/dev/'+name,True): return
        key=self.key
        folder=Path(cfg['folder'])
        work=folder/key
        new=(install and key=='new') or kind=='import'
        if install and not new:
            disk=disk_path(cfg,work)
            if not disk.is_file() or not os.access(disk,os.R_OK|os.W_OK):return self.dialog(self.t('folder_error')+'\n'+str(disk))
            if not self.dialog(self.t('retrywarn')+'\n'+cfg['title']+'\n'+str(disk),True):return
        if new:
            key=uuid.uuid4().hex
            work=folder/key
            if path:
                fmt={'.img':'raw','.qcow2':'qcow2','.vdi':'vdi','.vmdk':'vmdk'}[path.suffix.lower()]
                if not self.dialog(self.t('import')+'?\n'+str(path)+'\n→ '+str(work),True): return
                info=json.loads(sp.check_output(['qemu-img','info','-f',fmt,'--output=json',str(path)],timeout=15))
                if info.get('backing-filename') or info.get('format-specific',{}).get('data',{}).get('data-file'):
                    return self.dialog(self.t('invalid'))
                cfg['size']=(info['virtual-size']+2**30-1)//2**30
            try: free=available(folder)
            except OSError:return self.dialog(self.t('folder_error')+'\n'+str(folder))
            if free<2**20:return self.dialog(self.t('space')+'\n'+str(folder))
            if free<cfg['size']*2**30:
                if not self.dialog(self.t('space')+'\n'+str(folder)+'\n'+self.t('confirm'),True): return
        driver=audio_driver() if not path and cfg.get('sound',True) else None
        if not path and cfg.get('sound',True) and not driver:
            if not self.dialog(self.t('nosound'),True):return
        self.in_use=[HOME,folder,disk_path(cfg,work)] if action!='live' else [HOME]
        if kind=='iso':self.in_use.append(Path(cfg['iso']))
        confirm=lambda items:self.dialog(self.t('unmount')+'\n'+'\n'.join(i[1] for i in items),True)
        with usb(name,identity,confirm=confirm,protected=self.in_use) if physical else nullcontext() as fd:
            if action=='live':
                self.temp=tempfile.TemporaryDirectory(dir=HOME)
                work=Path(self.temp.name)
            if new:
                if path:
                    work.mkdir(mode=0o700,exist_ok=False)
                    target=str(work/'disk.qcow2')
                    cmd=['qemu-img','convert','-f',fmt,'-O','qcow2',str(path),target]
                else:
                    new_disk(work,cfg['size'])
                    self.register(key,cfg)
            self.active_usb={}
            if not path:
                cmd=command(dict(cfg,audio_driver=driver),work,kind,cfg['iso'],fd,install,fast)
                self.control=tempfile.TemporaryDirectory(prefix='lvp-')
                self.channel=Path(self.control.name)/'control'
                cmd+=['-qmp','unix:'+quote(self.channel)+',server=on,wait=off']
                if physical:
                    token='initial' if kind=='attach' else 'boot'
                    self.active_usb[token]=(description(identity),None,('usb',name))
            self.log=HOME/'last.log'
            with self.log.open('wb') as log:
                self.proc=sp.Popen(cmd,pass_fds=(fd,) if physical else (),stdin=sp.PIPE,stdout=log,stderr=log)
        if install and self.order.get_active_id()!='disk':
            self.order.set_active_id('disk')
            self.persist()
        self.copying=bool(path)
        self.mode(True)
        self.status.set_text(self.t('copy' if path else 'running')+'  ·  '+cfg['title'])
        GLib.timeout_add(600,self.poll,key,cfg)

    def register(self,key,cfg):
        self.pcs[key]=dict(cfg)
        save(self.db,self.pcs)
        self.build(key)

    def poll(self,key,cfg):
        code=self.proc.poll()
        if code is None: return True
        if getattr(self,'usb_dialog',None): self.usb_dialog.response(G.ResponseType.CLOSE)
        if getattr(self,'control',None): self.control.cleanup(); self.control=None
        self.proc.stdin.close()
        self.proc=None
        if self.temp: self.temp.cleanup(); self.temp=None
        if self.copying and not code: self.register(key,cfg)
        self.copying=False
        self.mode(False)
        self.status.set_text(self.t('done'))
        self.show_space()
        if code: self.dialog(str(self.log)+'\n'+self.log.read_text(errors='replace')[-850:])
        return False

    def shutdown(self):
        self.proc.stdin.write(b'system_powerdown\n')
        self.proc.stdin.flush()
        self.status.set_text(self.t('stop')+'…')

    def force(self):
        if self.dialog(self.t('warn')+'\n'+self.t('confirm'),True) and self.proc: self.proc.terminate()

    def closing(self,*args):
        if self.proc or self.transferring: self.dialog(self.t('busy')); return True
        self.persist()
        G.main_quit()
        return False

if __name__=='__main__':
    os.umask(0o077)
    HOME.mkdir(parents=True,exist_ok=True)
    lock=(HOME/'lock').open('a')
    try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        G.MessageDialog(buttons=G.ButtonsType.OK,text='Lazily Virtual PC • Already running').run()
        sys.exit()
    app=App()
    def error(cls,e,tb):
        traceback.print_exception(cls,e,tb)
        app.dialog(str(e))
    sys.excepthook=error
    G.main()
