"""Authenticated record storage. No key material in files, logs or argv."""
import base64,fcntl,json,os,sqlite3,subprocess,time,functools,hashlib,getpass
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

os.umask(0o077)
ROOT=Path.home()/'.local/share/lazily-network-log-monitor'
ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
TOOL='/usr/bin/secret-tool'
def secret(args,data=None):
    p=subprocess.run([TOOL]+args,input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=45)
    if p.returncode: raise RuntimeError('Keyring locked or unavailable / キーリングを解除してください')
    return p.stdout.strip()

@functools.lru_cache(maxsize=1)
def key():
    ref=ROOT/'key.id'
    with (ROOT/'key.lock').open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        init=not ref.exists()
        if init and ((ROOT/'audit.sqlite3').exists() or (ROOT/'encrypted.flag').exists()):
            raise RuntimeError('Missing key.id; restore it from backup')
        ident=os.urandom(16).hex() if init else ref.read_text().strip()
        attrs=['application','lazily-network-log-monitor','instance',ident]
        if init:
            encoded=base64.b64encode(os.urandom(32))
            secret(['store','--label=Lazily Network Log Monitor']+attrs,encoded)
        stored=secret(['lookup']+attrs)
        raw=base64.b64decode(stored,validate=True)
        if len(raw)!=32 or (init and encoded!=stored): raise RuntimeError('Key mismatch')
        if init:
            temp=ref.with_suffix('.new')
            temp.write_text(ident)
            os.replace(temp,ref)
        if not (ROOT/'encrypted.flag').exists(): (ROOT/'encrypted.flag').touch(mode=0o600)
        return raw

def seal(tag,data):
    nonce=os.urandom(12)
    return nonce+AESGCM(key()).encrypt(nonce,data,tag.encode())

def unseal(tag,data):
    return AESGCM(key()).decrypt(data[:12],data[12:],tag.encode())

def pack(tag,*values):
    return seal(tag,json.dumps(values,ensure_ascii=False,separators=(',',':')).encode())

@functools.lru_cache(maxsize=16)
def unpack(tag,blob):
    return json.loads(unseal(tag,blob))

def audit(action,**info):
    key()
    d=sqlite3.connect(ROOT/'audit.sqlite3',timeout=5)
    try:
        d.execute('CREATE TABLE IF NOT EXISTS trail(id INTEGER PRIMARY KEY, body BLOB NOT NULL)')
        with d:
            d.execute('BEGIN IMMEDIATE')
            last=d.execute('SELECT id,body FROM trail ORDER BY id DESC LIMIT 1').fetchone()
            i=last[0]+1 if last else 1
            prev=hashlib.sha256(last[1]).hexdigest() if last else ''
            blob=pack('audit/'+str(i),int(time.time()),os.getuid(),action,info,prev)
            d.execute('INSERT INTO trail VALUES(?,?)',(i,blob))
            if i%100==0: d.execute('DELETE FROM trail WHERE id<=?',(i-5000,))
    finally: d.close()

def history():
    audit('audit.view')
    d=sqlite3.connect(ROOT/'audit.sqlite3')
    prev=None
    lines=[]
    try:
        for i,b in d.execute('SELECT id,body FROM trail ORDER BY id'):
            ts,uid,action,info,link=unpack('audit/'+str(i),b)
            if prev is not None and prev!=link: raise ValueError('Audit chain mismatch')
            prev=hashlib.sha256(b).hexdigest()
            lines.append(f"{i}  {time.strftime('%Y-%m-%d %H:%M:%S',time.localtime(ts))}  uid={uid}  {action}  {json.dumps(info,ensure_ascii=False)}")
    finally:d.close()
    return '\n'.join(reversed(lines))

COLUMNS={'connections':'first app pid tick path proto local lp peer port scope state iface tx rx closed',
         'incidents':'kind source level message context'}
def install(d,name):
    """Migrate in one transaction. Existing readers must be closed before conversion."""
    key()
    fields=COLUMNS[name].split()
    stamp='last' if name=='connections' else 'ts'
    table='sealed_'+name
    d.execute('PRAGMA temp_store=MEMORY')
    d.create_function('field',3,lambda tag,b,i:unpack(tag,b)[i])
    d.create_function('wrap',-1,pack)
    d.execute('PRAGMA secure_delete=ON')
    version=d.execute('PRAGMA user_version').fetchone()[0]
    if version==12:
        if unseal(name,d.execute('SELECT proof FROM identity_check').fetchone()[0])!=b'v12':
            raise ValueError('Wrong key')
        return
    if version: raise ValueError('Unknown database version')
    with (ROOT/'migrate.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if d.execute('PRAGMA user_version').fetchone()[0]==12: return install(d,name)
        legacy=d.execute("SELECT 1 FROM sqlite_master WHERE name=? AND type='table'",(name,)).fetchone()
        if legacy:
            if d.execute('PRAGMA journal_mode=DELETE').fetchone()[0]!='delete':
                raise RuntimeError('Close 0.1.1 and stop its services first')
        d.execute('PRAGMA auto_vacuum=INCREMENTAL')
        with d:
            d.execute('BEGIN EXCLUSIVE')
            d.execute('CREATE TABLE identity_check(proof BLOB)')
            d.execute('INSERT INTO identity_check VALUES(?)',(seal(name,b'v12'),))
            d.execute(f'CREATE TABLE {table}(id INTEGER PRIMARY KEY AUTOINCREMENT,{stamp} INTEGER,body BLOB NOT NULL)')
            d.execute(f'CREATE INDEX sealed_time ON {table}({stamp})')
            if legacy:
                n=d.execute('SELECT count(*) FROM '+name).fetchone()[0]
                d.execute(f"INSERT INTO {table} SELECT id,{stamp},wrap('{name}',{','.join(fields)}) FROM {name}")
                if d.execute('SELECT count(*) FROM '+table).fetchone()[0]!=n: raise ValueError('Migration incomplete')
                for row in d.execute(f'SELECT body FROM {table}'): unpack(name,row[0])
                d.execute('DROP TABLE '+name)
                if name=='connections':
                    d.execute("UPDATE settings SET value=wrap('settings',value)")
                    d.execute("UPDATE monitor_events SET msg=wrap('event',msg)")
                else: d.execute("UPDATE status SET msg=wrap('status',msg)")
            cols=','.join(f"field('{name}',body,{i}) AS {k}" for i,k in enumerate(fields))
            d.execute(f'CREATE VIEW {name} AS SELECT id,{stamp},{cols} FROM {table}')
            d.execute('PRAGMA user_version=12')
        if legacy:
            audit('migrate',table=name,rows=n)
            d.execute('VACUUM')

def export_bytes(data,password):
    if not password:return data.encode()
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    salt=os.urandom(16)
    nonce=os.urandom(12)
    header=b'LNL1'+salt+nonce
    k=Scrypt(salt=salt,length=32,n=65536,r=8,p=1).derive(password.encode())
    return header+AESGCM(k).encrypt(nonce,data.encode(),header)

def restore(data,password):
    if data[:4]!=b'LNL1': raise ValueError('Invalid LNL')
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    k=Scrypt(salt=data[4:20],length=32,n=65536,r=8,p=1).derive(password.encode())
    return AESGCM(k).decrypt(data[20:32],data[32:],data[:32])

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description='Decrypt a Lazily .lnl report to a new private file')
    p.add_argument('source',type=Path)
    p.add_argument('destination',type=Path)
    args=p.parse_args()
    plain=restore(args.source.read_bytes(),getpass.getpass())
    with args.destination.open('xb') as f: f.write(plain)
