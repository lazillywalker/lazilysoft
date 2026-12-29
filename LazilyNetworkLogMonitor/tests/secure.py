import tempfile,os,sys,time,sqlite3,unittest
from pathlib import Path
temp=tempfile.TemporaryDirectory()
os.environ['HOME']=temp.name
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import isolated,vault,db,monitor,errors,report
from cryptography.exceptions import InvalidTag
class Secure(unittest.TestCase):
    def test_legacy(self):
        d=sqlite3.connect(db.DB)
        d.executescript("""CREATE TABLE connections(id INTEGER PRIMARY KEY,first,last,app,pid,tick,path,proto,local,lp,peer,port,scope,state,iface,tx,rx,closed);
        CREATE VIEW processes AS SELECT DISTINCT app,pid,tick,path FROM connections;
        CREATE TABLE settings(id INTEGER PRIMARY KEY,value TEXT);
        CREATE TABLE monitor_events(at INTEGER,msg TEXT);
        INSERT INTO monitor_events VALUES(1,'legacy-event');
        INSERT INTO connections VALUES(1,1,2,'legacy-app',3,4,'/legacy','TCP','::1',23,'legacy-peer',123,'WAN','ESTAB',0,1,2,0);""")
        d.close()
        d=db.connect()
        self.assertEqual(d.execute('SELECT app FROM connections').fetchone()[0],'legacy-app')
        ro=db.connect(True)
        self.assertEqual(ro.execute('SELECT peer FROM connections').fetchone()[0],'legacy-peer')
        ro.close()
        self.assertIn('legacy-event',report.report(d,'all','','all','md'))
        db.save(d,db.DEFAULT|dict(apps='legacy-omit'))
        d.close()
        e=sqlite3.connect(errors.FILE)
        e.executescript("""CREATE TABLE incidents(id INTEGER PRIMARY KEY,ts,kind,source,level,message,context);
        CREATE TABLE status(id INTEGER PRIMARY KEY,ts,msg);
        INSERT INTO incidents VALUES(1,2,'app','demo',3,'legacy-secret','[]');""")
        e.close()
        e=errors.open_db()
        self.assertEqual(errors.groups(e)[0]['message'],'legacy-secret')
        e.close()
        for f in db.ROOT.glob('*.sqlite3*'): self.assertNotIn(b'legacy-',f.read_bytes())
    def test_protection(self):
        blob=vault.export_bytes('hello','example12345')
        self.assertEqual(vault.restore(blob,'example12345'),b'hello')
        with self.assertRaises(InvalidTag):vault.restore(blob,'different123')
        with self.assertRaises(InvalidTag):vault.unseal('not-error',vault.seal('error',b'test'))
    def test_trail(self):
        vault.audit('verify',path='audit-hidden')
        self.assertIn('audit-hidden',vault.history())
        file=db.ROOT/'audit.sqlite3'
        self.assertNotIn(b'audit-hidden',file.read_bytes())
        d=sqlite3.connect(file)
        with d:d.execute('UPDATE trail SET body=zeroblob(50) WHERE id=1')
        d.close()
        with self.assertRaises(InvalidTag):vault.history()
if __name__=='__main__':unittest.main()
