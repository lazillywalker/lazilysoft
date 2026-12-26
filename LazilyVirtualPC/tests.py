import sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent/'pkg/usr/lib/lazily-virtual-pc'))
import engine as e, main
from gi.repository import Gtk
import json
class Tests(unittest.TestCase):
    def setUp(self):
        self.disk=dict(type='disk',tran='usb',name='sdf',size=100,ro=False)
        self.part=dict(type='part',mountpoints=['/run/media/osk/Mint'])
        self.disk['children']=[self.part,dict(type='part',mountpoints=[])]
    def test_partition(self): self.assertTrue(e.eligible(self.disk))
    def test_root(self):
        self.part['mountpoints']=['/'];self.assertFalse(e.eligible(self.disk))
    def test_nested(self):
        self.part['children']=[dict(type='crypt')];self.assertFalse(e.eligible(self.disk))
    def test_dm(self):
        self.part['type']='lvm';self.assertFalse(e.eligible(self.disk))
    def test_sata(self):
        self.disk['tran']='sata';self.assertFalse(e.eligible(self.disk))
    def test_no_part(self):
        del self.disk['children'];self.assertTrue(e.eligible(self.disk))
    @patch('engine.os.fstat',return_value=e.os.stat_result((e.stat.S_IFBLK,)*10))
    def test_usb_only(self,statmock):
        cmd=e.command(dict(cpu=2,ram=2,net=False,uefi=False),Path('.'),'usb',fd=6)
        self.assertTrue(any('id=stick' in x and 'readonly=on' in x for x in cmd))
        self.assertFalse(any('osdisk' in x for x in cmd))
        self.assertTrue(any('file.driver=host_device' in x for x in cmd))
    def test_changed(self):
        with patch.object(e,'scan',return_value={'sdf':('new',)}),self.assertRaises(ValueError):
            with e.usb('sdf',('old',)): pass
    def test_lang(self):
        files=list((Path(main.__file__).parent/'locales').glob('*.json'))
        self.assertEqual(len(files),4)
        self.assertEqual(len({frozenset(json.loads(f.read_text())) for f in files}),1)
    def test_internal(self):
        self.disk['tran']='sata'
        self.assertFalse(e.eligible(self.disk,True))
        self.part['mountpoints']=[]
        self.assertTrue(e.eligible(self.disk,True))
        self.assertFalse(e.eligible(self.disk))
        self.part['mountpoints']=['/boot/efi']
        self.assertFalse(e.eligible(self.disk,True))
    def test_normal(self):
        with tempfile.TemporaryDirectory() as td:
            work=Path(td)
            (work/'disk.qcow2').touch()
            cfg=dict(cpu=1,ram=1,net=False,uefi=False,audio_driver='pipewire')
            cmd=' '.join(e.command(cfg,work))
            self.assertIn('qemu-xhci',cmd)
            self.assertIn('usb-tablet',cmd)
            self.assertIn('hda-output',cmd)
            self.assertNotIn('hda-duplex',cmd)
            self.assertNotIn('usb-storage',cmd)
            cfg['mic']=True
            self.assertIn('hda-duplex',' '.join(e.command(cfg,work)))
            cfg['audio_driver']=None
            self.assertNotIn('-audiodev',e.command(cfg,work))
    def test_reject_rw(self):
        from devices import QMP
        with tempfile.TemporaryFile() as f,self.assertRaises(PermissionError):
            QMP('unused').storage(f.fileno(),'test')
    def test_disk(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(e,'HOME',Path(tmp)):
            disk=Path(tmp)/'a.qcow2';disk.write_bytes(b'test')
            self.assertIn(disk,list(e.search_disks(tmp)))
            with patch.object(e,'inspect_disk',return_value=('qcow2',40)):
                cfg=e.existing_vm(disk,{},dict(cpu=2,ram=2,net=False,uefi=True))
                fw=Path(tmp)/'test.fd';fw.write_bytes(b'vars')
                pcs={};key=e.link_vm(Path(tmp)/'db.json',pcs,cfg,fw)
                work=Path(tmp)/key
                self.assertEqual((work/'uefi.fd').read_bytes(),b'vars')
                self.assertFalse((work/'disk.qcow2').exists())
                self.assertIn(str(disk),' '.join(e.command(cfg,work)))
                with self.assertRaises(FileExistsError):e.existing_vm(disk,pcs,cfg)
                self.assertEqual(disk.read_bytes(),b'test')
    def test_unmounted(self):
        self.part['mountpoints']=[None]
        self.assertTrue(e.eligible(self.disk))
    def test_empty_media(self):
        self.disk['size']=0
        with patch.object(e,'block_inventory',return_value=[self.disk]):
            rejected=[]
            self.assertFalse(e.scan(rejected))
            self.assertTrue(rejected[0][2])
    def test_swap(self):
        identity=('DT','serial',322,'8:80','33')
        self.assertNotEqual(e.usb_token('sdf',identity),e.usb_token('sdf',(*identity[:-1],'34')))
    def test_cancel_unmount(self):
        with patch.object(e.Gio,'bus_get_sync') as bus,self.assertRaises(InterruptedError):
            e.unmount_media('sdf',(),[('sdf1','/media/usb',False)],lambda x:False)
        bus.assert_not_called()
    def test_mount_mismatch(self):
        with patch.object(e,'mounts_for',return_value=[]),patch.object(e.Gio,'bus_get_sync') as bus,self.assertRaises(ValueError):
            e.unmount_media('sdf',(),[('sdf1','/media/usb',False)],lambda x:True)
        bus.assert_not_called()
    def test_protected(self):
        with patch.object(e,'check_device'),patch.object(e,'mounts_for',return_value=[('sdf1','/media/usb',False)]),self.assertRaisesRegex(ValueError,'destination'):
            with e.usb('sdf',(),protected=['/media/usb/vms']):pass
    def test_opendevice_readonly(self):
        from unittest.mock import MagicMock
        bus=MagicMock()
        v,f=MagicMock(),MagicMock()
        v.unpack.return_value=(0,)
        bus.call_with_unix_fd_list_sync.return_value=(v,f)
        with patch.object(e.os,'open',side_effect=PermissionError),patch.object(e.Gio,'bus_get_sync',return_value=bus):
            e.read_device('sdf')
        args=bus.call_with_unix_fd_list_sync.call_args.args
        self.assertEqual(args[3],'OpenDevice')
        self.assertEqual(args[4].unpack(),('r',{}))
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'disk.qcow2'
            p.write_bytes(b'keep')
            with self.assertRaises(FileExistsError):e.new_disk(p.parent,32)
            self.assertEqual(p.read_bytes(),b'keep')
    def test_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertGreater(e.available(tmp),0)
            with self.assertRaises(PermissionError):e.available(Path(tmp)/'not found')
            with patch.object(e.os,'access',return_value=False),self.assertRaises(PermissionError):e.available(tmp)
    def test_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            disk=root/'disk.qcow2'
            disk.touch()
            iso=root/'m.iso'
            iso.touch()
            cfg=dict(cpu=2,ram=1,net=False,uefi=False)
            for kind in ('iso','usb'):
                with iso.open('rb') as f:args=e.command(cfg,root,kind,str(iso),f.fileno(),True)
                self.assertIn('virtio-blk-pci,drive=osdisk,bootindex=2',args)
                self.assertTrue(any(i.endswith('bootindex=1') for i in args))
                self.assertTrue(any('readonly=on' in i for i in args))
                self.assertIn('-no-reboot',args)
            self.assertNotIn(str(iso),' '.join(e.command(cfg,root)))
if __name__=='__main__':unittest.main()
