import vault
import os,time,sqlite3,shutil,json,ipaddress
from pathlib import Path
os.umask(0o077)
ROOT=Path.home()/'.local/share/lazily-network-log-monitor'
ROOT.mkdir(parents=True,exist_ok=True,mode=0o700)
DB=ROOT/'network.sqlite3'
DEFAULT=dict(days=7,auto=True,mb=500,rotate=True,lan=True,loop=False,process=True,volume=True,apps='',ips='',lang='auto')
def connect(read=False):
    db=sqlite3.connect(DB.as_uri()+('?mode=ro' if read else ''),uri=True,timeout=4)
    db.row_factory=sqlite3.Row
    if read:
        if db.execute('PRAGMA user_version').fetchone()[0]!=12: raise RuntimeError('Open GUI to upgrade')
        vault.install(db,'connections')
    else:
        vault.install(db,'connections')
        db.executescript("""
        PRAGMA auto_vacuum=INCREMENTAL;
        PRAGMA journal_mode=WAL;
        PRAGMA wal_autocheckpoint=256;
        CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY,value TEXT);
        CREATE TABLE IF NOT EXISTS monitor_events(at INTEGER,msg TEXT);
        CREATE TABLE IF NOT EXISTS maintenance_log(at INTEGER,removed INTEGER);
        CREATE VIEW IF NOT EXISTS processes AS SELECT DISTINCT app,pid,tick,path FROM connections;
        CREATE VIEW IF NOT EXISTS daily_summary AS SELECT date(last,'unixepoch','localtime') day,count(*) n,sum(tx) tx,sum(rx) rx FROM connections GROUP BY day;
        CREATE VIEW IF NOT EXISTS app_summary AS SELECT app,count(*) n,sum(tx) tx,sum(rx) rx FROM connections GROUP BY app;
        """)
    return db

def settings(db):
    row=db.execute("SELECT field('settings',value,0) FROM settings WHERE id=1").fetchone()
    return DEFAULT|json.loads(row[0]) if row else DEFAULT.copy()

def save(db,c):
    if not 0<=c['days']<=36500 or not 10<=c['mb']<=1000000: raise ValueError('days 0–36500 / MB 10–1000000')
    for x in c['ips'].split(): ipaddress.ip_network(x,strict=False)
    with db: db.execute('REPLACE INTO settings VALUES(1,?)',(vault.pack('settings',json.dumps(c)),))

def event(db,msg):
    if msg.startswith(("GAP","LIMIT","LOW DISK")):
        import sys
        print("<3>"+msg,file=sys.stderr,flush=True)
    with db:
        db.execute('INSERT INTO monitor_events VALUES(?,?)',(int(time.time()),vault.pack('event',msg)))
        db.execute('DELETE FROM monitor_events WHERE rowid <= (SELECT max(rowid)-250 FROM monitor_events)')

def size():
    total=0
    for p in ROOT.glob('network.sqlite3*'):
        try: total+=p.stat().st_size
        except FileNotFoundError: pass
    return total

def maintain(db,c):
    cap=c['mb']*1000000
    if shutil.disk_usage(ROOT).free<128*1024**2: return 'LOW DISK'
    now=int(time.time())
    cutoff=now-c['days']*86400 if c['days'] and c['auto'] else 0
    total=0
    for _ in range(100):
        with db:
            n=db.execute('DELETE FROM sealed_connections WHERE id IN (SELECT id FROM sealed_connections WHERE last<? ORDER BY last LIMIT 500)',(cutoff,)).rowcount
        total+=n
        if n<500: break
    def reclaim():
        db.execute('PRAGMA incremental_vacuum(512)').fetchall()
        return db.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0]==0
    if (total or size()>=cap) and not reclaim(): return 'LIMIT' if size()>=cap else ''
    if size()>=cap and c['auto'] and c['rotate']:
        for _ in range(40):
            with db:
                n=db.execute('DELETE FROM sealed_connections WHERE id IN (SELECT id FROM sealed_connections ORDER BY last LIMIT 500)').rowcount
            total+=n
            if not reclaim(): break
            if size()<cap*.95 or not n: break
    if total:
        vault.audit("network.rotate",rows=total)
        with db:
            db.execute('INSERT INTO maintenance_log VALUES(?,?)',(now,total))
            db.execute('DELETE FROM maintenance_log WHERE rowid<=(SELECT max(rowid)-100 FROM maintenance_log)')
    return 'LIMIT' if size()>=cap else ''

if __name__=='__main__' and DB.exists():
    db=connect()
    maintain(db,settings(db))
    import errors
    if errors.FILE.exists(): errors.clean(errors.open_db())
