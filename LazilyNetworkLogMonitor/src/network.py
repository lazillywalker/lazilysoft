"""INET_DIAG v2 snapshots and socket destruction notifications."""
import os, socket, struct, ipaddress as ip
from pathlib import Path

STATES='? ESTAB SYN_SENT SYN_RECV FIN_WAIT1 FIN_WAIT2 TIME_WAIT CLOSE CLOSE_WAIT LAST_ACK LISTEN CLOSING NEW_SYN_RECV'.split()
UID=os.getuid()

def endpoint(family,raw):
    a=ip.ip_address(raw[:4 if family==2 else 16])
    return str(getattr(a,'ipv4_mapped',None) or a)

def decode(data, proto=None, closing=False):
    if len(data)<72 or (not closing and struct.unpack_from('I',data,64)[0]!=UID):
        return
    family,state=data[:2]
    lp,rp=struct.unpack_from('!HH',data,4)
    if not rp or family not in (2,10): return
    tx=rx=None
    pos=72
    while pos+4<=len(data):
        size,kind=struct.unpack_from('HH',data,pos)
        if size<4 or pos+size>len(data): break
        if kind==10 and size>=5: proto=data[pos+4]
        if kind==2 and size>=212:
            rx=struct.unpack_from('Q',data,pos+132)[0]
            tx=struct.unpack_from('Q',data,pos+204)[0]
        pos+=(size+3)&~3
    if proto not in (6,17): return
    return (data[44:52].hex(), 'TCP' if proto==6 else 'UDP',
            endpoint(family,data[8:24]),lp,endpoint(family,data[24:40]),rp,
            STATES[state] if state<len(STATES) else '?',struct.unpack_from('I',data,68)[0],
            struct.unpack_from('I',data,40)[0],tx,rx)

def diag(groups=0):
    s=socket.socket(socket.AF_NETLINK,socket.SOCK_RAW,4)
    try:
        s.bind((0,groups))
        s.settimeout(2)
        return s
    except Exception:
        s.close()
        raise

def messages(s):
    buf,_,flags,src=s.recvmsg(1<<18)
    if src[0] or flags & socket.MSG_TRUNC: raise OSError('netlink truncated')
    p=0
    while p+16<=len(buf):
        n,t,f=struct.unpack_from('IHH',buf,p)
        if n<16 or p+n>len(buf) or f&16 or t in (2,4): raise OSError('netlink interrupted')
        yield t,buf[p+16:p+n]
        p+=(n+3)&~3

def snapshot():
    with diag() as s:
        for af in (2,10):
            for proto in (6,17):
                req=struct.pack('BBBBI',af,proto,2,0,0xffffffff)+bytes(48)
                s.sendto(struct.pack('IHHII',72,20,769,1,0)+req,(0,0))
                done=False
                while not done:
                    for t,data in messages(s):
                        if t==3: done=True
                        elif t==20 and (row:=decode(data,proto)): yield row

def fallback():
    def addr(val):
        h,p=val.split(':')
        raw=b''.join(bytes.fromhex(h[i:i+8])[::-1] for i in range(0,len(h),8))
        return endpoint(2 if len(raw)==4 else 10,raw),int(p,16)
    for name in ('tcp','tcp6','udp','udp6'):
        path=Path('/proc/net',name)
        if not path.exists(): continue
        with path.open() as stream:
            next(stream)
            for line in stream:
                a=line.split()
                if int(a[7])!=UID or a[2].endswith(':0000') or a[9]=='0': continue
                yield ('i'+a[9],name[:3].upper(),*addr(a[1]),*addr(a[2]),STATES[int(a[3],16)],int(a[9]),0,None,None)

def owners(wanted):
    found={}
    for proc in Path('/proc').glob('[0-9]*'):
        try:
            if proc.stat().st_uid!=UID: continue
            for fd in (proc/'fd').iterdir():
                try:
                    link=os.readlink(fd)
                    if link not in wanted: continue
                    def start(): return (proc/'stat').read_bytes().rsplit(b')',1)[1].split()[19].decode()
                    tick=start()
                    path=os.readlink(proc/'exe').encode(errors='replace').decode()
                    if os.readlink(fd)==link and start()==tick:
                        found[link]=(proc.name,tick,os.path.basename(path),path)
                except OSError: continue
        except OSError: continue
    return found
