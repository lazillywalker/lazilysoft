"""Check the tray lifecycle without touching the user's session."""
from pathlib import Path
import os, subprocess, sys, unittest
from unittest.mock import MagicMock, patch
src = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(src))

class TrayTests(unittest.TestCase):
    def test_no_display(self):
        result = subprocess.run([sys.executable, '-EsB', str(src/'tray.py')],
                                env={'PATH':'/usr/bin','GDK_BACKEND':'x11'})
        self.assertEqual(result.returncode, 75)

    def test_quit_tray_only(self):
        import tray
        gtk, indicator = MagicMock(), MagicMock()
        gtk.init_check.return_value = (True, [])
        quit_item = MagicMock()
        gtk.MenuItem.side_effect = [MagicMock(),MagicMock(),quit_item]
        def click():
            quit_item.connect.call_args.args[1](quit_item)
        gtk.main.side_effect = click
        with patch.object(tray,'Gtk',gtk), patch.object(tray,'GLib'), \
             patch.object(tray.gi,'require_version'), \
             patch.object(tray.gi.repository,'AyatanaAppIndicator3',indicator,create=True), \
             patch.object(tray,'subprocess') as proc:
            self.assertEqual(tray.main(),0)
            gtk.main_quit.assert_called_once()
            indicator.Indicator.new.return_value.set_status.assert_called_with(indicator.IndicatorStatus.PASSIVE)
            self.assertFalse(proc.mock_calls)

if __name__ == '__main__':
    unittest.main()
