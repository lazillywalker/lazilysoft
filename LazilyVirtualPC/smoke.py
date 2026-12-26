from devices import QMP,peripherals
import engine as e
import tempfile,subprocess as sp,time,os
from pathlib import Path
print('audio',e.audio_driver(),'USB',list(e.scan()),'internal',list(e.scan(internal=True)),'peripherals',list(peripherals().values()),flush=True)
with tempfile.TemporaryDirectory() as d:
    work=Path(d)
    img=work/'disk.qcow2'
    sp.run(['qemu-img','create','-f','qcow2',str(img),'32M'],check=True)
    media=work/'sample.img'
    with media.open('wb') as h:h.truncate(1024*1024)
    sock=work/'qmp'
    cfg=dict(cpu=1,ram=1,net=False,uefi=False,audio_driver=e.audio_driver())
    cmd=e.command(cfg,work,fast=e.kvm())
    cmd[cmd.index('gtk')]='none'
    cmd+=['-qmp','unix:'+str(sock)+',server=on,wait=off']
    proc=sp.Popen(cmd,stdin=sp.PIPE,stdout=sp.DEVNULL)
    try:
        for i in range(100):
            if proc.poll() is not None:raise RuntimeError('QEMU exited')
            if sock.exists():break
            time.sleep(.03)
        with QMP(sock) as q:
            print(q.call('human-monitor-command',{'command-line':'info usb'}))
            print([dev['class_info'].get('desc','') for bus in q.call('query-pci') for dev in bus['devices']])
        for i in range(2):
            ident='hot'+str(i)
            with QMP(sock) as q,media.open('rb') as f:
                node=q.storage(f.fileno(),ident)
                assert any(x['node-name']==node and x['ro'] for x in q.call('query-named-block-nodes'))
                print('joined',q.call('human-monitor-command',{'command-line':'info usb'}))
            with QMP(sock) as q:
                q.detach(ident,node)
                assert not any(x['node-name']==node for x in q.call('query-named-block-nodes'))
                print('removed',ident)
        with QMP(sock) as q:q.call('quit')
        proc.wait(timeout=3)
        print('SMOKE OK')
    finally:
        if proc.poll() is None:proc.terminate();proc.wait(timeout=5)
