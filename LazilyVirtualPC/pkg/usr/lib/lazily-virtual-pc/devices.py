"""Private per-guest QMP channel. Storage is always opened read-only."""
import socket, array, json, os, time, uuid, stat, fcntl
from pathlib import Path
from contextlib import contextmanager
from engine import scan,usb

class QMP:
    def __init__(self,path):
        self.path=str(path)
        self.seq=0
        self.deleted=set()

    def __enter__(self):
        self.sock=socket.socket(socket.AF_UNIX)
        self.sock.settimeout(3)
        try:
            self.sock.connect(self.path)
            self.stream=self.sock.makefile('rb')
            if 'QMP' not in self.read(): raise RuntimeError('QMP')
            self.call('qmp_capabilities')
            return self
        except Exception:
            self.close()
            raise

    def close(self):
        if hasattr(self,'stream'): self.stream.close()
        self.sock.close()

    def __exit__(self,*args):
        self.close()

    def read(self):
        data=self.stream.readline(4*1024*1024)
        if not data: raise ConnectionError('QMP disconnected')
        reply=json.loads(data)
        if reply.get('event')=='DEVICE_DELETED':
            self.deleted.add(reply['data'].get('device'))
        return reply

    def call(self,command,args=None,fd=None):
        self.seq+=1
        data=(json.dumps({'execute':command,'arguments':args or {},'id':self.seq})+'\n').encode()
        if fd is not None:
            n=self.sock.sendmsg([data],[(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array('i',[fd]))])
            data=data[n:]
        if data: self.sock.sendall(data)
        while True:
            msg=self.read()
            if msg.get('id')!=self.seq: continue
            if 'error' in msg: raise RuntimeError(msg['error']['desc'])
            return msg['return']

    def storage(self,fd,ident):
        if fcntl.fcntl(fd,fcntl.F_GETFL)&os.O_ACCMODE!=os.O_RDONLY:
            raise PermissionError('Read-only descriptor required')
        num=self.call('add-fd',fd=fd)['fdset-id']
        node='disk'+ident
        created=False
        try:
            driver='host_device' if stat.S_ISBLK(os.fstat(fd).st_mode) else 'file'
            self.call('blockdev-add',{'node-name':node,'driver':'raw','read-only':True,
                'file':{'driver':driver,'filename':'/dev/fdset/'+str(num),'read-only':True}})
            created=True
            self.call('device_add',dict(driver='usb-storage',id=ident,bus='xhci.0',drive=node))
        except Exception:
            if created: self.call('blockdev-del',{'node-name':node})
            raise
        finally:
            # The block backend holds its own duplicate.
            self.call('remove-fd',{'fdset-id':num})
        return node

    def detach(self,ident,node):
        self.call('device_del',{'id':ident})
        deadline=time.monotonic()+4
        while ident not in self.deleted:
            if time.monotonic()>deadline: raise TimeoutError('USB disconnect pending')
            self.read()
        if node: self.call('blockdev-del',{'node-name':node})

def peripherals():
    devices={}
    for base in Path('/sys/bus/usb/devices').glob('[0-9]*-*'):
        if ':' in base.name: continue
        def read(key): return (base/key).read_text().strip()
        try:
            bus,addr=int(read('busnum')),int(read('devnum'))
            vid,pid=read('idVendor'),read('idProduct')
            classes={int(f.read_text().strip(),16) for f in base.glob('*:*/bInterfaceClass')}
            if not classes or classes & {3,8,9} or any(base.glob('*:*/net/*')): continue
            if not (7 in classes or (vid=='0572' and pid in ('1329','1340'))): continue
            title=read('product') if (base/'product').exists() else base.name
            devices[base.name]=(title,bus,addr,vid,pid,base.stat().st_ino)
        except (OSError,ValueError): continue
    return devices

def passthrough(q,key,record,ident):
    if peripherals().get(key)!=record: raise ValueError('USB changed')
    _,bus,addr,vid,pid,_=record
    path=f'/dev/bus/usb/{bus:03d}/{addr:03d}'
    if not os.access(path,os.R_OK|os.W_OK): raise PermissionError(path)
    q.call('device_add',dict(driver='usb-host',id=ident,bus='xhci.0',
        hostbus=bus,hostaddr=addr,vendorid=int(vid,16),productid=int(pid,16)))
