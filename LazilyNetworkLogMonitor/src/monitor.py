import vault,functools
import signal,select,time,os,ipaddress,sqlite3,fcntl
import network as net
from db import ROOT,connect,event,settings,maintain,size

@functools.lru_cache(maxsize=2048)
def scope(addr):
    a=ipaddress.ip_address(addr)
    return 'LO' if a.is_loopback else 'LAN' if not a.is_global or a.is_multicast else 'WAN'

class Recorder:
    def __init__(self,db):
        self.db=db
        self.active={}
        self.fresh=True
        self.dirty={}
        self.next_flush=time.monotonic()+15

    def flush(self,keys=None):
        chosen=list(self.dirty) if keys is None else [k for k in keys if k in self.dirty]
        if not chosen: return
        with self.db:
            self.db.executemany("UPDATE sealed_connections SET last=?,body=? WHERE id=?",
                ((at,vault.pack('connections',*fields),idx) for at,fields,idx in (self.dirty[k] for k in chosen)))
        for k in chosen: self.dirty.pop(k,None)


    def record(self,rows,c,closing=False):
        now=int(time.time())
        omit=[ipaddress.ip_network(s,strict=False) for s in c['ips'].split()]
        pending={}
        for row in rows:
            key=row[:6]
            if closing and key not in self.active: continue
            zone=scope(row[4])
            if zone=='LO' and not c['loop'] or zone=='LAN' and not c['lan']: continue
            if any(ipaddress.ip_address(row[4]) in n for n in omit): continue
            pending[key]=row
        names=net.owners({'socket:[%s]'%r[7] for k,r in pending.items() if k not in self.active and r[7]}) if (c['process'] or c['apps']) and any(k not in self.active for k in pending) else {}
        new=self.active.copy() if closing else {}
        if not closing: self.flush(self.active.keys()-pending.keys())
        with self.db:
            for key,r in pending.items():
                cookie,proto,local,lp,peer,port,state,inode,iface,tx,rx=r
                if not c['volume'] or proto!='TCP': tx=rx=None
                if key in self.active:
                    idx,x,y,fields=self.active[key]
                    fields[11]=state
                    if tx is not None and x is not None: fields[13]=max(0,tx-x)
                    if rx is not None and y is not None: fields[14]=max(0,rx-y)
                    fields[15]=int(closing)
                    self.dirty[key]=(now,fields,idx)
                    if closing: new.pop(key,None)
                    else: new[key]=(idx,x,y,fields)
                else:
                    pid,tick,app,path=names.get('socket:[%s]'%inode,(None,)*4)
                    if c['apps'] and (not app or app in c['apps'].split()): continue
                    if not c['process']: pid=tick=app=path=None
                    x,y=(tx,rx) if self.fresh else (0,0)
                    fields=[now,app,pid,tick,path,proto,local,lp,peer,port,scope(peer),state,iface,
                            None if tx is None else tx-x,None if rx is None else rx-y,0]
                    idx=self.db.execute('INSERT INTO sealed_connections(last,body) VALUES(?,?)',
                        (now,vault.pack('connections',*fields))).lastrowid
                    new[key]=(idx,x,y,fields)
        if closing: self.flush(pending)
        elif time.monotonic()>=self.next_flush:
            self.flush()
            self.next_flush=time.monotonic()+15
        self.active=new
        if not closing: self.fresh=False

def run():
    if not os.getuid(): raise SystemExit('Run as desktop user')
    lock=(ROOT/'lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    db=connect()
    running=True
    def stop(*args):
        nonlocal running
        running=False
    signal.signal(signal.SIGTERM,stop)
    signal.signal(signal.SIGINT,stop)
    try:
        list(net.snapshot())
        source=net.snapshot
        try: sock=net.diag(15)
        except OSError: sock=None
    except OSError:
        source=net.fallback
        sock=None
    mode='INET_DIAG + events' if sock else source.__name__
    event(db,'START '+mode)
    rec=Recorder(db)
    old=None
    next_scan=next_check=next_size=0
    last=time.time()
    status=''
    while running and os.path.exists(__file__):
        try:
            now=time.monotonic()
            if time.time()-last>15: event(db,'GAP >15s')
            last=time.time()
            if now>=next_scan:
                rev=db.execute('PRAGMA data_version').fetchone()[0]
                if old is None or version!=rev:
                    version=rev
                    cfg=settings(db)
                    if old is not None and not db.execute('SELECT 1 FROM sealed_connections LIMIT 1').fetchone():
                        rec=Recorder(db)
                if cfg!=old:
                    rec.flush()
                    old=cfg
                    rec=Recorder(db)
                    next_check=0
                over=False
                if now>=next_size:
                    over=size()>=cfg['mb']*1000000
                    next_size=now+5
                if status or now>=next_check or over:
                    state=maintain(db,cfg)
                    if state!=status: event(db,state or 'RESUME '+mode)
                    status=state
                    next_check=now+60
                if status:
                    time.sleep(4)
                    continue
                rec.record(source(),cfg)
                next_scan=now+1
            wait=max(0,next_scan-time.monotonic())
            if sock is None: time.sleep(wait)
            elif select.select([sock],[],[],wait)[0]:
                rows=[r for t,d in net.messages(sock) if t==20 and (r:=net.decode(d,closing=True)) and r[:6] in rec.active]
                if rows: rec.record(rows,cfg,True)
        except (OSError,sqlite3.Error) as exc:
            event(db,'GAP '+type(exc).__name__)
            time.sleep(2)
    rec.flush()
    event(db,'STOP')
    db.close()

if __name__=='__main__': run()
