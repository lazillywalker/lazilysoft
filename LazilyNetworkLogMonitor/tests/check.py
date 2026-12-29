import tempfile,os,sys,socket,time,json,unittest,contextlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
temp=tempfile.TemporaryDirectory()
os.environ['HOME']=temp.name
import isolated
import db,network,monitor,report

class Test(unittest.TestCase):
    def setUp(self):
        self.d=db.connect()
        with self.d: self.d.execute('DELETE FROM sealed_connections')
        self.c=db.DEFAULT|dict(loop=True)
        self.r=monitor.Recorder(self.d)
        self.row=('a','TCP','127.0.0.1',1280,'127.0.0.1',5555,'ESTAB',0,0,0,0)
    def tearDown(self): self.d.close()
    def read(self): return report.rows(self.d,'7d','','all')
    def test_bytes(self):
        self.r.record([self.row],self.c)
        self.r.record([self.row[:-2]+(40,2)],self.c)
        self.r.record([self.row[:-2]+(50,3)],self.c,True)
        self.assertEqual((self.read()[0]['tx'],self.read()[0]['closed']),(50,1))
        self.assertEqual(len(report.rows(self.d,'7d','TCP LO >40','all')),1)
    def test_expire(self):
        self.r.record([self.row],self.c)
        with self.d:self.d.execute('UPDATE sealed_connections SET last=1')
        db.maintain(self.d,self.c|dict(auto=False))
        self.assertEqual(self.d.execute('SELECT count(*) FROM connections').fetchone()[0],1)
        db.maintain(self.d,self.c)
        self.assertEqual(self.d.execute('SELECT count(*) FROM connections').fetchone()[0],0)
    def test_cap(self):
        self.r.record([self.row],self.c)
        with self.d:self.d.execute("UPDATE sealed_connections SET body=zeroblob(11000000)")
        self.assertEqual(db.maintain(self.d,self.c|dict(mb=10,auto=False)),'LIMIT')
        self.assertEqual(self.d.execute('SELECT count(*) FROM sealed_connections').fetchone()[0],1)
        db.maintain(self.d,self.c|dict(mb=10))
        self.assertFalse(self.read())
    def test_mask(self):
        self.r.record([self.row],self.c)
        with self.d:self.d.execute("UPDATE sealed_connections SET body=wrap('connections',1,'=foo','1','2','/home/test','TCP','127.0.0.1',1,'127.0.0.1',2,'LO','ESTAB',0,0,0,0)")
        for fmt in ['md','json','csv','txt']:
            data=report.report(self.d,'7d','','all',fmt)
            self.assertTrue(data)
            for term in ['127.0.0.1','=foo','/home/test']: self.assertNotIn(term,data)
        self.assertIn("'=foo",report.report(self.d,'7d','','all','csv',False))
    def test_exclude(self):
        for cfg in [db.DEFAULT,self.c|dict(ips='127.0.0.0/8')]:
            self.r.record([self.row],cfg)
            self.assertFalse(self.read())
    def test_validation(self):
        with self.assertRaises(ValueError): db.save(self.d,self.c|dict(days=-1))
        with self.assertRaises(ValueError): db.save(self.d,self.c|dict(ips='INVALID'))
        db.save(self.d,self.c)
        self.assertEqual(db.settings(self.d),self.c)
    def test_live(self):
        with contextlib.ExitStack() as stack:
            def sock(*args):return stack.enter_context(socket.socket(*args))
            try:
                events=stack.enter_context(network.diag(15))
                list(network.snapshot())
                source=network.snapshot
            except OSError:
                source=network.fallback
            print('backend',source.__name__)
            a=sock();a.bind(('127.0.0.1',0));a.listen()
            c=sock();c.connect(a.getsockname())
            b=stack.enter_context(a.accept()[0])
            u=sock(2,2);u.connect(a.getsockname())
            v=sock(10,2);v.connect(('::1',a.getsockname()[1]))
            def sample():
                self.r.record([r for r in source() if r[5]==a.getsockname()[1] and r[4] in ('127.0.0.1','::1')],self.c)
            sample();self.r.flush()
            c.sendall(b'test')
            self.assertEqual(b.recv(4),b'test')
            sample();self.r.flush()
            self.assertEqual(len(self.read()),3)
            for item in self.read(): self.assertEqual(item['pid'],str(os.getpid()))
            if source==network.snapshot:
                self.assertEqual(next(x['tx'] for x in self.read() if x['proto']=='TCP'),4)
                b.close();c.close()
                for _ in range(20):
                    self.r.record([x for t,d in network.messages(events) if t==20 and (x:=network.decode(d,closing=True))],self.c,True)
                    if any(x['closed'] for x in self.read()): break
                self.assertTrue(any(x['closed'] for x in self.read()))
if __name__=='__main__':unittest.main()
