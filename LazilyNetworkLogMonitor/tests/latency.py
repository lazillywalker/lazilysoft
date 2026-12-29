import tempfile,os,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
with tempfile.TemporaryDirectory() as tmp:
    os.environ['HOME']=tmp
    import isolated,db,monitor
    d=db.connect()
    r=monitor.Recorder(d)
    now=time.monotonic()
    monitor.time.monotonic=lambda:now
    row=('a','TCP','192.168.1.5',1500,'192.0.2.1',443,'ESTAB',0,0,0,0)
    r.record([row],db.DEFAULT)
    for i in range(1,16):
        now+=1
        r.record([row[:-2]+(i,0)],db.DEFAULT)
        assert d.execute('select tx from connections').fetchone()[0]==(0 if i<15 else 15)
    r.record([row[:-2]+(20,0)],db.DEFAULT)
    r.record([],db.DEFAULT)
    assert d.execute('select tx from connections').fetchone()[0]==20
    print('15s and disappearance flush OK')
    d.close()
