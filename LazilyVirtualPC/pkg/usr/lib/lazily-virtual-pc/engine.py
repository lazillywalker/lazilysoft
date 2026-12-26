import errno, fcntl, os, stat, json, re, shutil, subprocess as sp
from pathlib import Path
from contextlib import contextmanager
from gi.repository import Gio, GLib

Q='qemu-system-x86_64'
FW=Path('/usr/share/OVMF')
CODE=FW/'OVMF_CODE_4M.fd'
VARS=FW/'OVMF_VARS_4M.fd'
HOME=Path.home()/'.local/share/lazily-virtual-pc'
def kvm():
    try:
        os.close(os.open('/dev/kvm',os.O_RDWR))
        return True
    except OSError:
        return False

def missing():
    bad=[s for s in (Q,'qemu-img','lsblk') if not shutil.which(s)]
    if Q not in bad:
        data=sp.check_output([Q,'-display','help'],stderr=sp.STDOUT,timeout=5)
        if b'gtk' not in data: bad.append('qemu-system-gui')
    return bad

def save(path,data):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2))
    tmp.replace(path)

def eligible(d,internal=False):
    if d['type']!='disk' or d['tran'] not in (('sata','ata','nvme') if internal else ('usb',)) or not re.fullmatch(r'sd[a-z]+|nvme[0-9]+n[0-9]+',d['name']):
        return False
    if not d["size"] or d.get('ro') is None: return False
    for p in [d]+d.get('children',[]):
        if p is not d and (p['type'] != 'part' or p.get('children')): return False
        for m in p.get('mountpoints') or []:
            if m and (internal or not m.startswith(('/media/','/run/media/'))): return False
    return True

def block_inventory():
    data=sp.check_output(['lsblk','-Jb','-o','NAME,TYPE,TRAN,SIZE,MODEL,SERIAL,RO,MAJ:MIN,MOUNTPOINTS'],timeout=6)
    return json.loads(data)['blockdevices']

def scan(rejected=None,internal=False):
    out={}
    for d in block_inventory():
        if not eligible(d,internal):
            if rejected is not None and d.get('tran')=='usb' and d.get('type')=='disk':
                rejected.append((d['name'],d.get('model') or 'USB',not d['size']))
            continue
        name=d['name']
        if any(any(Path('/sys/class/block',part['name'],'holders').glob('*'))
               for part in [d]+d.get('children',[])): continue
        try: seq=Path('/sys/class/block',name,'diskseq').read_text().strip()
        except OSError: continue
        out[name]=(d.get('model') or 'USB',d['serial'] or '',d['size'],d['maj:min'],seq)
    return out

def usb_token(name,identity):
    return [Path('/proc/sys/kernel/random/boot_id').read_text().strip(),name,*identity]

def check_device(name,identity,internal=False):
    if not identity or scan(internal=internal).get(name)!=identity:
        raise ValueError('USB changed')

def mounts_for(name,identity):
    check_device(name,identity)
    disk=next((d for d in block_inventory() if d['name']==name),None)
    if not disk or not eligible(disk) or disk['maj:min']!=identity[3]:
        raise ValueError('USB changed')
    items=[]
    for p in [disk]+disk.get('children',[]):
        for mount in p.get('mountpoints') or []:
            if not mount: continue
            flags=os.statvfs(mount).f_flag
            items.append((p['name'],mount,bool(flags & os.ST_RDONLY)))
    check_device(name,identity)
    return items

def unmount_media(name,identity,items,confirm):
    if not items or not confirm(items): raise InterruptedError('cancel')
    for part,mount,ro in items:
        if (part,mount,ro) not in mounts_for(name,identity): raise ValueError('USB changed')
        bus=Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
        bus.call_sync('org.freedesktop.UDisks2','/org/freedesktop/UDisks2/block_devices/'+part,
            'org.freedesktop.UDisks2.Filesystem','Unmount',GLib.Variant('(a{sv})',({},)),
            None,Gio.DBusCallFlags.NONE,90000,None)
    if mounts_for(name,identity): raise OSError(errno.EBUSY,'USB busy')

def read_device(name,exclusive=False):
    flags=os.O_EXCL if exclusive else 0
    try:
        return os.open('/dev/'+name,os.O_RDONLY|os.O_NOFOLLOW|flags)
    except PermissionError:
        bus=Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
        method='OpenForBackup' if exclusive else 'OpenDevice'
        params=GLib.Variant('(a{sv})',({},)) if exclusive else GLib.Variant('(sa{sv})',('r',{}))
        reply,fds=bus.call_with_unix_fd_list_sync('org.freedesktop.UDisks2',
            '/org/freedesktop/UDisks2/block_devices/'+name,'org.freedesktop.UDisks2.Block',
            method,params,GLib.VariantType.new('(h)'),Gio.DBusCallFlags.NONE,90000,None,None)
        return fds.get(reply.unpack()[0])

def busy_error(exc):
    return getattr(exc,'errno',None)==errno.EBUSY or any(s in str(exc).lower() for s in
        ('resource busy','devicebusy','使用中','リソースがビジー','belegt','사용 중'))

@contextmanager
def usb(name,identity,internal=False,confirm=None,protected=()):
    check_device(name,identity,internal)
    items=[] if internal else mounts_for(name,identity)
    for _,mount,_ in items:
        if any(Path(p).resolve().is_relative_to(Path(mount).resolve()) for p in protected):
            raise ValueError('USB destination')
    if any(not ro for _,_,ro in items):
        if not confirm: raise OSError(errno.EBUSY,'USB busy')
        unmount_media(name,identity,items,confirm)
        items=[]
    try:
        fd=read_device(name,exclusive=internal)
    except (GLib.Error,OSError) as exc:
        if not (confirm and items and busy_error(exc)): raise
        unmount_media(name,identity,items,confirm)
        fd=read_device(name)
    try:
        s=os.fstat(fd)
        if (fcntl.fcntl(fd,fcntl.F_GETFL)&os.O_ACCMODE)!=os.O_RDONLY:
            raise PermissionError('Read-only descriptor required')
        if not stat.S_ISBLK(s.st_mode) or f'{os.major(s.st_rdev)}:{os.minor(s.st_rdev)}'!=identity[3]:
            raise ValueError('USB changed')
        check_device(name,identity,internal)
        if not internal and any(not ro for _,_,ro in mounts_for(name,identity)):
            raise OSError(errno.EBUSY,'USB busy')
        yield fd
    finally: os.close(fd)

def available(folder):
    folder=Path(folder)
    if not folder.is_absolute() or not folder.is_dir() or not os.access(folder,os.W_OK|os.X_OK):
        raise PermissionError(str(folder))
    if os.statvfs(folder).f_flag & os.ST_RDONLY: raise PermissionError(str(folder))
    return shutil.disk_usage(folder).free

def new_disk(work,size):
    work.mkdir(mode=0o700,exist_ok=False)
    target=work/'disk.qcow2'
    if os.path.lexists(target): raise FileExistsError(str(target))
    sp.run(['qemu-img','create','-f','qcow2','-o','preallocation=off',str(target),str(size)+'G'],check=True)

def usage(path):
    return Path(path).stat().st_blocks*512

def quote(p):
    p=Path(p).absolute()
    return str(p).replace(',',',,')

def audio_driver():
    runtime=Path(os.environ.get('XDG_RUNTIME_DIR','/run/user/'+str(os.getuid())))
    try:
        helptext=sp.run([Q,'-audiodev','help'],stdout=sp.PIPE,stderr=sp.STDOUT,timeout=4,text=True).stdout.split()
        for driver,path in [('pipewire','pipewire-0'),('pa','pulse/native')]:
            if driver in helptext and (runtime/path).is_socket(): return driver
    except (OSError,sp.SubprocessError): pass
    return None

def command(cfg,work,kind='disk',iso=None,fd=None,install=False,fast=True):
    cmd=[Q,'-name','Lazily Virtual PC','-machine','q35','-accel','kvm' if fast else 'tcg',
        '-cpu','host' if fast else 'max','-smp',str(cfg['cpu']),'-m',str(cfg['ram']*1024),
        '-display','gtk','-vga','std','-nic','user,model=virtio-net-pci' if cfg['net'] else 'none',
        '-monitor','stdio','-serial','none']
    cmd+=['-device','qemu-xhci,id=xhci','-device','usb-tablet,bus=xhci.0,id=tablet']
    if cfg.get('audio_driver') in ('pipewire','pa'):
        codec='hda-duplex' if cfg.get('mic') else 'hda-output'
        cmd+=['-audiodev',cfg['audio_driver']+',id=snd','-device','ich9-intel-hda,id=hda',
              '-device',codec+',bus=hda.0,audiodev=snd']
    if cfg['uefi']:
        nv=work/'uefi.fd'
        if not nv.exists(): shutil.copyfile(VARS,nv)
        cmd+=['-drive','if=pflash,format=raw,readonly=on,file='+quote(CODE),
              '-drive','if=pflash,format=raw,file='+quote(nv)]
    if kind in ('disk','attach') or install:
        disk=disk_path(cfg,work)
        fmt='qcow2'
        if cfg.get('external'):
            fmt,_=inspect_disk(disk)
            if fmt != cfg['format'] or file_id(disk)!=cfg['file_id']:
                raise ValueError('Disk changed: '+str(disk))
        if not disk.is_file(): raise FileNotFoundError(disk)
        cmd+=['-drive','if=none,id=osdisk,format='+fmt+',file='+quote(disk),
              '-device','virtio-blk-pci,drive=osdisk,bootindex='+('2' if install else '1')]
    if kind=='iso':
        if not iso or not Path(iso).is_file(): raise ValueError('ISO')
        cmd+=['-drive','if=none,media=cdrom,id=cd,format=raw,readonly=on,file='+quote(iso),
              '-device','ide-cd,bus=ide.0,drive=cd,bootindex=1']
    if kind in ('usb','attach'):
        if fd is None: raise ValueError('USB')
        # A /dev/fdset path hides the type from QEMU's protocol detection.
        # Select the block-device backend explicitly for real disks.
        backend='host_device' if stat.S_ISBLK(os.fstat(fd).st_mode) else 'file'
        cmd+=['-add-fd',f'fd={fd},set=4',
              '-drive',f'if=none,id=stick,file.driver={backend},file.filename=/dev/fdset/4,format=raw,readonly=on',
              '-device','usb-storage,bus=xhci.0,id=initial,drive=stick,bootindex='+('2' if kind=='attach' else '1')]
    if install: cmd+=['-no-reboot']
    return cmd

FORMATS={'.qcow2':'qcow2','.vdi':'vdi','.vmdk':'vmdk'}

def disk_path(cfg,work):
    return Path(cfg['external']) if cfg.get('external') else work/'disk.qcow2'

def file_id(path):
    # Stable across reboots for an unchanged local file, unlike st_dev.
    return path.stat().st_ino

def inspect_disk(path):
    fmt=FORMATS.get(path.suffix.lower())
    if not fmt or not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError(str(path))
    if fmt=='vmdk':
        with path.open('rb') as f:
            if f.read(4)!=b'KDMV': raise ValueError('Standalone sparse VMDK required')
    info=json.loads(sp.check_output(['qemu-img','info','--output=json','-f',fmt,str(path)],timeout=15))
    details=info.get('format-specific',{}).get('data',{})
    if (info.get('format')!=fmt or info.get('backing-filename') or details.get('data-file')
        or details.get('corrupt') or info.get('encrypted') or info.get('virtual-size',0)<=0):
        raise ValueError('Standalone disk required: '+str(path))
    if fmt=='vmdk':
        extents=details.get('extents',[])
        if (details.get('create-type')!='monolithicSparse' or len(extents)!=1
            or Path(extents[0].get('filename','')).resolve()!=path.resolve()):
            raise ValueError('Standalone monolithicSparse VMDK required')
    return fmt,(info['virtual-size']+2**30-1)//2**30

def search_disks(root):
    root=Path(root)
    for base,dirs,files in os.walk(root):
        here=Path(base)
        dirs[:]=[d for d in dirs if not d.startswith('.') and not (here/d).is_symlink()
                 and not os.path.ismount(here/d) and len(here.relative_to(root).parts)<2]
        for name in files:
            path=here/name
            if path.suffix.lower() in FORMATS and not path.is_symlink() and path.is_file():
                yield path

def existing_vm(path,pcs,cfg):
    path=Path(path).resolve(strict=True)
    for key,other in pcs.items():
        prior=disk_path(other,Path(other['folder'])/key)
        if prior==path or (prior.exists() and prior.samefile(path)):
            raise FileExistsError(str(path))
    fmt,size=inspect_disk(path)
    result=dict(cfg,external=str(path),format=fmt,file_id=file_id(path),size=size,
                iso='',usb=False,folder=str(HOME))
    result.pop('last',None)
    return result

def firmware_candidate(path):
    for name in ('OVMF_VARS_4M.fd','uefi.fd'):
        f=path.parent/name
        if f.is_file() and not f.is_symlink() and f.stat().st_size==VARS.stat().st_size:
            return f
    return None

def link_vm(db,pcs,cfg,firmware=None):
    import uuid
    key=uuid.uuid4().hex
    work=Path(cfg['folder'])/key
    work.mkdir(mode=0o700)
    try:
        if firmware:
            shutil.copyfile(firmware,work/'uefi.fd')
        save(db,{**pcs,key:cfg})
    except Exception:
        (work/'uefi.fd').unlink(missing_ok=True)
        work.rmdir()
        raise
    pcs[key]=cfg
    return key
