"""Run from source with /usr/bin/python3 tests/bench.py [path-to-0.1.1-src]."""
import sys,time,resource,tempfile,os,json
from pathlib import Path
temp=tempfile.TemporaryDirectory()
os.environ['HOME']=temp.name
sys.path.insert(0,sys.argv[1] if len(sys.argv)>1 else 'src')
if len(sys.argv)==1: import isolated
import monitor,db
d=db.connect()
r=monitor.Recorder(d)
d.execute('PRAGMA wal_checkpoint(TRUNCATE)')
def written():
    return int(next(x.split()[1] for x in Path('/proc/self/io').read_text().splitlines() if x.startswith('write_bytes:')))
base=written()
cpu=time.process_time()
t=time.monotonic()
orig=time.time()
commits=0
def trace(sql):
    global commits
    if sql=='COMMIT': commits+=1
d.set_trace_callback(trace)
for i in range(120):
    monitor.time.monotonic=lambda:t+i
    monitor.time.time=lambda:orig+i
    rows=[(str(n),'TCP','192.168.1.1',1500+n,'192.0.2.1',443,'ESTAB',0,0,1000*i,500*i) for n in range(100)]
    r.record(rows,db.DEFAULT)
if hasattr(r,'flush'):r.flush()
assert tuple(d.execute('SELECT count(*),sum(tx),sum(rx) FROM connections').fetchone())==(100,11900000,5950000)
print('commits',commits,'CPU ms',round(1000*(time.process_time()-cpu),1),'peak RSS KiB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'write_bytes',written()-base,'WAL',Path(str(db.DB)+'-wal').stat().st_size)
d.close()
