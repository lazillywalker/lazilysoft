"""Boot an ISO file as a read-only USB drive using the same fdset as physical media."""
import sys,os,time,tempfile,subprocess as sp
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'pkg/usr/lib/lazily-virtual-pc'))
import engine as e
from devices import QMP
with tempfile.TemporaryDirectory() as tmp,Path(sys.argv[1]).open('rb') as file:
    root=Path(tmp)
    cfg=dict(cpu=2,ram=2,net=False,uefi=True)
    e.new_disk(root/'pc',1)
    cmd=e.command(cfg,root/'pc','usb',fd=file.fileno(),install=True,fast=e.kvm())
    cmd[cmd.index('gtk')]='none'
    sock=root/'control'
    cmd+=['-qmp','unix:'+str(sock)+',server=on,wait=off']
    p=sp.Popen(cmd,pass_fds=(file.fileno(),),stdin=sp.PIPE,stdout=sp.DEVNULL)
    try:
        for i in range(150):
            if p.poll() is not None:raise RuntimeError('QEMU exited')
            if sock.exists():break
            time.sleep(.05)
        with QMP(sock) as q:
            blocks=q.call('query-block')
            assert any(b['device']=='stick' and b['inserted']['ro'] for b in blocks)
            assert any(b['device']=='osdisk' for b in blocks)
            for i in range(45):
                stats=q.call('query-blockstats')
                reads={b.get('device'):b['stats']['rd_bytes'] for b in stats}
                if reads.get('stick',0)>2**20:break
                time.sleep(.5)
            print('USB read bytes',reads,flush=True)
            assert reads.get('stick',0)>0
            q.call('quit')
            p.wait(timeout=5)
    finally:
        if p.poll() is None:p.terminate();p.wait(timeout=5)
