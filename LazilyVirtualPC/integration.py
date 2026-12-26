"""Use only a temporary HOME and a fresh, sparse VM. Never install on a real guest."""
import sys,os,time,tempfile,subprocess,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent/'pkg/usr/lib/lazily-virtual-pc'))
import engine as e, main
from devices import QMP
from gi.repository import Gtk
iso=Path(sys.argv[1]).resolve(strict=True)
real_popen=subprocess.Popen
def headless(args,**kw):
    if isinstance(args,list) and args[0]==e.Q and 'gtk' in args:
        args=args.copy()
        args[args.index('gtk')]='none'
        assert 'user,model=virtio-net-pci' not in args
        print('QEMU drives',[s for s in args if s.startswith('if=none')],flush=True)
    return real_popen(args,**kw)
with tempfile.TemporaryDirectory() as root:
    base=Path(root)
    alt=base/'VM test, 日本語'
    alt.mkdir()
    e.HOME=main.HOME=base
    with patch.object(Gtk.Window,'show_all',lambda *_:None),patch.object(main.GLib,'timeout_add',return_value=1),patch.object(subprocess,'Popen',headless):
        a=main.App()
        def respond(msg,ask=False):
            if not ask:raise RuntimeError(msg)
            print('confirmed',msg.splitlines()[0])
            return True
        a.dialog=respond
        for lang in ('ja','ko','de','en'):
            a.lang=lang;a.build('new')
            assert a.choosefolder.get_sensitive() and a.size.get_value_as_int()==32
            print(lang,a.order.get_active_text(),a.capacity.get_text())
        a.lang='ja';a.build('new')
        a.set_folder(alt)
        a.build('new')
        assert a.folder.get_text()==str(alt)
        a.size.set_value(32);a.cpu.set_value(2);a.ram.set_value(2);a.net.set_active(False)
        a.sound.set_active(False)
        a.select(iso)
        def exercise(action,delay):
            a.launch(action)
            key=a.key;cfg=a.pcs[key]
            proc=a.proc
            try:
                for i in range(100):
                    if proc.poll() is not None:raise RuntimeError(a.log.read_text())
                    if a.channel.exists():break
                    time.sleep(.05)
                with QMP(a.channel) as q:
                    assert q.call('query-status')['running']
                    blocks=q.call('query-block')
                    assert any(b['device']=='osdisk' for b in blocks)
                    assert any(b['device']=='cd' and b['inserted']['ro'] for b in blocks)==(action=='install')
                    time.sleep(delay)
                    if delay>=4:
                        stats=q.call('query-blockstats')
                        reads={b.get('device'):b['stats']['rd_bytes'] for b in stats}
                        print('media read bytes',reads,flush=True)
                        assert reads.get('cd',0)>0
                        snap=base/'shot.ppm'
                        q.call('screendump',{'filename':str(snap)})
                        import base64
                        if os.path.exists('/usr/bin/convert'):
                            data=subprocess.check_output(['convert',str(snap),'-resize','440x300','-quality','68','jpg:-'])
                            print('SCREEN',base64.b64encode(data).decode(),flush=True)
                    q.call('quit')
                proc.wait(timeout=6)
                a.poll(key,cfg)
                assert proc.returncode==0
            finally:
                if proc.poll() is None:proc.terminate();proc.wait(timeout=6)
            return key
        key=exercise('install',.4)
        f=alt/key/'disk.qcow2'
        inode=f.stat().st_ino
        print('usage',a.capacity.get_text(),e.usage(f))
        assert e.usage(f)<2**28 and a.installbtn.get_sensitive()
        a.order.set_active_id('iso');a.persist();a.build(key)
        assert a.order.get_active_id()=='iso'
        assert exercise('install',12)==key
        assert a.order.get_active_id()=='disk'
        a.detach('iso'); assert not a.pcs[key]['iso']
        assert exercise('disk',.4)==key
        assert len(a.pcs)==1 and f.stat().st_ino==inode and len(list(alt.iterdir()))==1
        print('INTEGRATION OK',flush=True)
