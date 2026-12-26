"""Test real libguestfs with a disposable ext4 filesystem only, without an OS."""
import sys,tempfile,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'pkg/usr/lib/lazily-virtual-pc'))
import guestfs,transfer

with tempfile.TemporaryDirectory() as temp:
    folder=Path(temp)
    disk=folder/'test.qcow2'
    src=folder/'テスト 01.txt'
    src.write_bytes(b'Lazily Virtual PC\n')
    sub=folder/"資料"/"内側"
    sub.mkdir(parents=True)
    (sub/"空").mkdir()
    (sub/"1.txt").write_text("初版")
    subprocess.run(['qemu-img','create','-f','qcow2',str(disk),'256M'],check=True)
    transfer.inspect_disk(disk)
    for readonly in (False,True):
        g=guestfs.GuestFS(python_return_dict=True)
        try:
            g.set_network(False)
            g.add_drive_opts(str(disk),format='qcow2',readonly=readonly)
            g.launch()
            dev,=g.list_devices()
            if not readonly:
                g.mkfs('ext4',dev)
                g.mount(dev,'/')
                transfer.exchange(g,True,'in',[src],folder)
                transfer.exchange(g,True,'in',[sub.parent],folder)
                (sub/'1.txt').write_text('更新')
                transfer.exchange(g,True,'in',[sub.parent],folder,confirm=lambda paths:paths==['資料/内側/1.txt'])
                g.cp_a(transfer.INBOX+'/資料',transfer.OUTBOX+'/資料')
                g.cp(transfer.INBOX+'/'+src.name,transfer.OUTBOX+'/'+src.name)
            else:
                g.mount_ro(dev,'/')
                output=Path(transfer.exchange(g,True,'out',[],folder))
                assert (output/"資料/内側/1.txt").read_text()=="更新"
                assert (output/"資料/内側/空").is_dir()
                if (output/src.name).read_bytes()!=src.read_bytes():
                    raise RuntimeError('Content mismatch')
            g.umount_all()
            g.shutdown()
        finally:
            g.close()
    print('libguestfs ext4 transfer OK')
