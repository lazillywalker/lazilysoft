import os,sys,tempfile,unittest,time,json,subprocess
from pathlib import Path
temp=tempfile.TemporaryDirectory()
os.environ['HOME']=temp.name
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import isolated
import errors as e

class ErrorTest(unittest.TestCase):
    def setUp(self):
        self.d=e.open_db()
        with self.d:self.d.execute('DELETE FROM sealed_incidents')
        e.configure(self.d,30,False,True)
        self.c=e.Collector(self.d)
        self.now=int(time.time())
    def feed(self,dt,msg,l=6,**kw):
        row=dict(_COMM='demo',_PID='21',_UID=e.UID,MESSAGE=msg,PRIORITY=str(l),__REALTIME_TIMESTAMP=str((self.now+dt)*1000000))
        with self.d:self.c.feed(row|kw)
    def tearDown(self):self.d.close()
    def test_context(self):
        self.feed(-31,'before')
        self.feed(-30,'first')
        self.feed(-1,'other',_PID='22')
        self.feed(0,'DNS failed')
        self.feed(30,'last')
        self.feed(31,'after')
        r=e.groups(self.d)[0]
        self.assertEqual(r['kind'],'dns')
        self.assertEqual(e.detail(self.d,r['id']),[[-30,'first'],[30,'last']])
    def test_groups(self):
        for i in range(5):self.feed(i,'Connection refused')
        self.assertEqual(e.groups(self.d,'network')[0]['n'],5)
        self.assertFalse(e.groups(self.d,'device'))
    def test_system(self):
        self.feed(0,'crash',3,_UID='0')
        self.feed(0,'usb',3,_UID='0',_TRANSPORT='kernel')
        self.assertFalse(e.groups(self.d))
        e.configure(self.d,10,True,False)
        self.c=e.Collector(self.d)
        self.feed(0,'usb',3,_UID='0',_TRANSPORT='kernel')
        self.feed(1,'other',3,_UID='7001')
        self.feed(2,'ignored',3,_SYSTEMD_USER_UNIT=e.UNIT)
        self.assertEqual(len(e.groups(self.d)),1)
        self.assertEqual(e.groups(self.d)[0]['kind'],'device')
    def test_sensitive(self):
        self.feed(-1,'Authorization: XYZ')
        self.feed(0,'Error /home/private/file a@test.jp 192.168.1.2')
        self.feed(1,'token=testkey')
        text=e.output(self.d,include=True)
        for key in ['XYZ','testkey','private','test.jp','192.168']:self.assertNotIn(key,text)
        summary=e.output(self.d)
        self.assertNotIn('demo',summary)
        self.assertNotIn('message',summary)
    def test_expiry(self):
        self.feed(0,'error')
        with self.d:self.d.execute('UPDATE sealed_incidents SET ts=ts-86401')
        e.clean(self.d)
        self.assertEqual(len(e.groups(self.d)),1)
        e.configure(self.d,1,False,False)
        e.clean(self.d)
        self.assertFalse(e.groups(self.d))
        with self.assertRaises(ValueError):e.configure(self.d,0,False,False)
    def test_pipe(self):
        data=dict(_COMM='demo',_UID=e.UID,MESSAGE='fake failure',PRIORITY='3',__REALTIME_TIMESTAMP=str(self.now*1000000))
        p=subprocess.Popen([sys.executable,'-c',"""import sys;sys.path.insert(0,'tests');import isolated,errors
errors.command=lambda _: [sys.executable,'-c','import sys,time;print(sys.argv[1],flush=True);time.sleep(.5)',sys.argv[1]]
errors.run()""",json.dumps(data)],env=os.environ|dict(PYTHONPATH=sys.path[0]))
        try:
            for _ in range(40):
                if e.groups(self.d):break
                time.sleep(.01)
            self.assertEqual(e.groups(self.d)[0]['message'],'fake failure')
        finally:
            p.terminate()
            p.wait(timeout=5)
        self.assertEqual(p.returncode,0)
if __name__=='__main__':unittest.main()
