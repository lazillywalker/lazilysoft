import tempfile,sys,unittest,shutil,json
from pathlib import Path
from unittest.mock import Mock,patch
LIB=Path(__file__).resolve().parent/'pkg/usr/lib/lazily-virtual-pc'
sys.path.insert(0,str(LIB))
import transfer as t,main

class Transfers(unittest.TestCase):
    def test_nested(self):
        folder=self.host/'資料'
        inner=folder/'内側'
        inner.mkdir(parents=True)
        (inner/'空').mkdir()
        shutil.copy(self.src,inner)
        self.go('in',folder)
        shutil.copytree(self.dest/'資料',self.out/'資料')
        batch=Path(self.go('out'))
        self.assertTrue((batch/'資料/内側/空').is_dir())
        self.assertEqual((batch/'資料/内側'/self.src.name).read_bytes(),self.src.read_bytes())

    def test_nested_disk(self):
        folder=self.host/'資料'
        folder.mkdir()
        (folder/'disk').hardlink_to(self.src)
        with self.assertRaisesRegex(t.Problem,'x_self'):
            t.exchange(self.g,True,'in',[folder],self.host,self.src)
        self.g.upload.assert_not_called()

    def test_nested_link(self):
        folder=self.host/'資料'
        folder.mkdir()
        (folder/'link').symlink_to(self.src)
        with self.assertRaisesRegex(t.Problem,'x_invalid'):
            self.go('in',folder)
        self.g.upload.assert_not_called()

    def test_confirm(self):
        self.go('in',self.src)
        self.src.write_text('changed')
        with self.assertRaisesRegex(t.Problem,'x_cancel'):
            t.exchange(self.g,True,'in',[self.src],self.host,confirm=lambda names:False)
        self.assertEqual((self.dest/self.src.name).read_bytes(),b'abc\x00')
        t.exchange(self.g,True,'in',[self.src],self.host,confirm=lambda names:names==[self.src.name])
        self.assertEqual((self.dest/self.src.name).read_text(),'changed')

    def test_target(self):
        from exchange_ui import set_target,target_for
        a=Mock(settings={'lang':'ja'},key='a'*32,prefs=self.host/'settings.json')
        set_target(a,self.host)
        a.settings=main.get(a.prefs)
        self.assertEqual(target_for(a),self.host)
        with self.assertRaises(OSError):
            set_target(a,self.host/'absent')
        self.assertEqual(target_for(a),self.host)
        self.assertEqual(a.settings['lang'],'ja')

    def test_nested_guest_link(self):
        self.go('prepare')
        (self.out/'test').mkdir()
        (self.out/'test/link').symlink_to(self.src)
        with self.assertRaisesRegex(t.Problem,'x_invalid'):
            self.go('out')
        self.g.download.assert_not_called()
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.host=Path(tmp.name)
        self.root=self.host/'guest'
        self.root.mkdir()
        path=lambda s:self.root/s.lstrip('/')
        self.out=path(t.OUTBOX)
        self.dest=path(t.INBOX)
        g=self.g=Mock()
        g.statvfs.return_value=dict(bavail=1000000,frsize=4096)
        g.inspect_os.return_value=['/dev/sda1']
        g.inspect_get_type.return_value='linux'
        g.is_symlink.side_effect=lambda s:path(s).is_symlink()
        g.is_file.side_effect=lambda s:path(s).is_file()
        g.is_dir.side_effect=lambda s:path(s).is_dir()
        g.exists.side_effect=lambda s:path(s).exists()
        g.mkdir.side_effect=lambda s:path(s).mkdir()
        g.chmod.side_effect=lambda m,s:path(s).chmod(m)
        g.mv.side_effect=lambda a,b:path(a).rename(path(b))
        g.ls.side_effect=lambda s:[p.name for p in path(s).iterdir()]
        g.upload.side_effect=lambda a,b:shutil.copyfile(a,path(b))
        g.download.side_effect=lambda a,b:shutil.copyfile(path(a),b)
        self.src=self.host/'日本 語.pdf'
        self.src.write_bytes(b'abc\x00')
    def go(self,action,*files):
        with patch.dict(sys.modules,guestfs=Mock(GuestFS=Mock(return_value=self.g))),patch.object(t,'inspect_disk',return_value=('qcow2',1)):
            return t.transfer(self.root,{},action,files,self.host)
    def test_roundtrip(self):
        self.go('in',self.src)
        self.assertEqual((self.dest/self.src.name).read_bytes(),self.src.read_bytes())
        self.assertEqual(self.out.stat().st_mode&0o7777,0o1777)
        shutil.copy(self.dest/self.src.name,self.out)
        a,b=Path(self.go('out')),Path(self.go('out'))
        self.assertNotEqual(a,b)
        for d in (a,b,self.out):
            self.assertEqual((d/self.src.name).read_bytes(),self.src.read_bytes())
        self.g.mount_ro.assert_called_with('/dev/sda1','/')
        self.assertTrue(self.g.add_drive_opts.call_args.kwargs['readonly'])
    def test_duplicate(self):
        self.go('in',self.src)
        other=self.host/'other'
        other.touch()
        with self.assertRaisesRegex(t.Problem,'x_duplicate'):self.go('in',other,self.src)
        self.assertFalse((self.dest/'other').exists())
    def test_missing(self):
        with self.assertRaisesRegex(t.Problem,'x_missing'):self.go('out')
        self.g.mkdir.assert_not_called()
    def test_empty(self):
        self.go('prepare')
        with self.assertRaisesRegex(t.Problem,'x_empty'):self.go('out')
    def test_symlink(self):
        self.go('prepare')
        (self.out/'bad').symlink_to(self.src)
        with self.assertRaises(t.Problem):self.go('out')
        self.g.download.assert_not_called()
    def test_folder_link(self):
        (self.root/'LazilyTransfer').symlink_to(self.host)
        with self.assertRaises(t.Problem):self.go('prepare')
    def test_invalid(self):
        for name in ('../bad','CON.txt','file:ads','..','a/b'):
            with self.assertRaises(t.Problem):t.validate(name)
    def test_windows(self):
        self.g.inspect_get_type.return_value='windows'
        self.go('prepare')
        self.g.mount_options.assert_called_once_with('norecover','/dev/sda1','/')
        self.g.chmod.assert_not_called()
    def test_two_roots(self):
        self.g.inspect_os.return_value=['a','b']
        with self.assertRaises(t.Problem):self.go('prepare')
        self.g.close.assert_called_once()
        self.g.mount.assert_not_called()
    def test_download_failure(self):
        self.go('prepare')
        shutil.copy(self.src,self.out)
        before=set(self.host.iterdir())
        self.g.download.side_effect=RuntimeError('full')
        with self.assertRaises(RuntimeError):self.go('out')
        self.assertEqual(before,set(self.host.iterdir()))
    def test_interlock(self):
        a=Mock(transferring=True,proc=None,copying=False)
        main.App.run(a,'disk')
        a.launch.assert_not_called()
        self.assertTrue(main.App.closing(a))
        main.App.mode(a,True)
        a.form.set_sensitive.assert_called_with(False)
        a.stopbtn.set_sensitive.assert_called_with(False)
        a.proc=Mock()
        a.transferring=False
        main.App.exchange(a)
        a.mode.assert_not_called()
    def test_locales(self):
        keys=[set(json.loads(p.read_text())) for p in (LIB/'locales').glob('*.json')]
        self.assertEqual(len(keys),4)
        self.assertTrue(all(k==keys[0] for k in keys))
    def test_separate(self):
        with patch.object(Path,'home',return_value=self.host):
            self.assertNotEqual(t.folders('a'*32),t.folders('b'*32))
            with self.assertRaises(ValueError):t.folders('../bad')
if __name__=='__main__':unittest.main()
