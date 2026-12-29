import tempfile,os,sys,subprocess,time,socket
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
with tempfile.TemporaryDirectory() as root:
    os.environ['HOME']=root
    import isolated
    import db
    d=db.connect()
    db.save(d,db.DEFAULT|dict(loop=True,ips='0.0.0.0/1 128.0.0.0/1 ::/0'))
    # Limit the integration test to a single local peer.
    import ipaddress as ip
    skip=list(ip.ip_network('0.0.0.0/0').address_exclude(ip.ip_network('127.0.0.1/32')))
    db.save(d,db.DEFAULT|dict(loop=True,ips='::/0 '+' '.join(map(str,skip))))
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        s.listen()
        with socket.create_connection(s.getsockname()) as client:
            proc=subprocess.Popen([sys.executable,'-B','-c',"import sys;sys.path[:0]=['tests','src'];import isolated,monitor;monitor.run()"])
            try:
                for i in range(40):
                    if d.execute('SELECT 1 FROM connections WHERE port=?',(s.getsockname()[1],)).fetchone(): break
                    time.sleep(.05)
                else: raise AssertionError('Missing local socket')
            finally:
                proc.terminate()
                assert proc.wait(timeout=6)==0
    assert d.execute("SELECT field('event',msg,0) FROM monitor_events ORDER BY rowid DESC LIMIT 1").fetchone()[0]=='STOP'
    print('session OK')
