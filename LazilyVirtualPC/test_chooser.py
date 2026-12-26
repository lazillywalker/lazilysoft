from test_transfer import main,Path,Mock,patch,tempfile,unittest
import transfer

class Chooser(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home=Path(temp.name)
        self.down=self.home/'マイ DL'
        self.down.mkdir()
        self.src=self.home/'書類'
        self.src.mkdir()
        self.app=Mock(settings={'lang':'ja'},prefs=self.home/'prefs.json')
        self.box=Mock()
        self.box.run.return_value=main.G.ResponseType.OK
        self.box.get_filenames.return_value=[str(self.src/'文書.pdf'),str(self.src/'2.pdf')]
    def choose(self):
        with patch.object(main.G,'FileChooserDialog',return_value=self.box):
            return main.App.choose_send_files(self.app,self.down)
    def test_root(self):
        self.assertEqual(len(self.choose()),2)
        self.box.set_current_folder.assert_called_once_with(str(self.down))
    def test_cancel(self):
        self.box.run.return_value=main.G.ResponseType.CANCEL
        self.assertEqual(self.choose(),[])
        self.box.destroy.assert_called_once()
    def test_ignore_old(self):
        self.app.settings['send_folder']=str(self.src)
        self.choose()
        self.box.set_current_folder.assert_called_once_with(str(self.down))
    def test_self(self):
        with self.assertRaisesRegex(transfer.Problem,'x_self'):
            transfer.transfer(self.src,{},'in',[self.src],self.down)
    def test_alias(self):
        disk=self.home/'disk.qcow2'
        disk.touch()
        link=self.home/'alias'
        link.hardlink_to(disk)
        with self.assertRaisesRegex(transfer.Problem,'x_self'):
            transfer.check_sources(disk,[link])
    def test_space(self):
        g=Mock()
        g.is_symlink.return_value=g.exists.return_value=False
        g.statvfs.return_value={'bavail':1,'frsize':4096}
        src=self.home/'big'
        src.touch()
        with self.assertRaisesRegex(transfer.Problem,'x_space'):
            transfer.exchange(g,True,'in',[src],self.down)
        g.upload.assert_not_called()
