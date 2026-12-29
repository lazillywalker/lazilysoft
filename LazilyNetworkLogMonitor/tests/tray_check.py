"""Isolated tray tests. No live services, keyring, notifications or logs."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch, call

src = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(src))
import tray

NET, ERR = tray.SERVICES
MIXED = ('inactive', 'active')


class TrayTests(unittest.TestCase):
    def test_no_display(self):
        result = subprocess.run([sys.executable, '-EsB', str(src / 'tray.py')],
                                env={'PATH': '/usr/bin', 'GDK_BACKEND': 'x11'})
        self.assertEqual(result.returncode, 75)

    def test_status_inactive_and_no_bus(self):
        with patch.object(tray.subprocess, 'run') as run:
            run.return_value = subprocess.CompletedProcess([], 3, 'inactive\ninactive\n')
            self.assertEqual(tray.states(), tray.STOPPED)
            self.assertEqual(run.call_args.args[0], ['/usr/bin/systemctl', '--user',
                                                    'is-active', NET, ERR])
            run.return_value = subprocess.CompletedProcess([], 1, '')
            self.assertEqual(tray.states(), tray.UNKNOWN)
            run.side_effect = subprocess.TimeoutExpired(['systemctl'], 5)
            self.assertEqual(tray.states(), tray.UNKNOWN)

    def test_independent_actions_preserve_login_options(self):
        for unit in tray.SERVICES:
            with self.subTest(unit=unit), patch.object(tray, 'systemctl') as ctl, \
                    patch.object(tray, 'states', return_value=('active', 'active')) as states:
                self.assertTrue(tray.change('start', (unit,))[1])
                self.assertEqual(ctl.call_args_list, [call('enable', '--now', tray.TIMER),
                                                     call('start', unit)])
                states.return_value = tray.STOPPED
                self.assertTrue(tray.change('stop', (unit,))[1])
                self.assertEqual(ctl.call_args_list[2:], [call('stop', unit)])

    def test_failed_timer_does_not_start_collector(self):
        with patch.object(tray, 'systemctl', side_effect=OSError) as ctl, \
                patch.object(tray, 'states', return_value=MIXED):
            self.assertEqual(tray.change('start', (NET,)), (MIXED, False))
            ctl.assert_called_once_with('enable', '--now', tray.TIMER)

    def test_partial_and_timed_out_stop(self):
        with patch.object(tray, 'systemctl') as ctl, patch.object(tray, 'states') as states:
            states.return_value = MIXED
            self.assertEqual(tray.change('stop', tray.SERVICES), (MIXED, False))
            ctl.assert_called_once_with('stop', NET, ERR)
            states.return_value = tray.STOPPED
            self.assertEqual(tray.change('stop', tray.SERVICES), (tray.STOPPED, True))
            ctl.side_effect = subprocess.TimeoutExpired(['systemctl'], 15)
            self.assertEqual(tray.change('stop', tray.SERVICES), (tray.STOPPED, False))

    def test_notification_dedup_across_restarts(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, XDG_RUNTIME_DIR=folder), \
                patch.object(tray.subprocess, 'Popen') as send:
            first = tray.Notifications()
            first.send(MIXED, 'test', 'one')
            first.send(MIXED, 'test', 'one')
            self.assertEqual(first.path.read_text(), 'inactive active')
            self.assertEqual(first.path.stat().st_mode & 0o077, 0)
            second = tray.Notifications()
            for status in (tray.UNKNOWN, ('activating', 'active'), MIXED):
                second.send(status, 'new language', 'one')
            self.assertEqual(send.call_count, 1)
            second.send(tray.STOPPED, 'test', 'two')
            second.send(MIXED, 'test', 'three')
            self.assertEqual(send.call_count, 3)

    def test_no_runtime_directory(self):
        with patch.dict(os.environ, XDG_RUNTIME_DIR=''), patch.object(tray.subprocess, 'Popen') as send:
            notice = tray.Notifications()
            send.side_effect = OSError
            notice.send(MIXED, 'test', 'text')
            send.side_effect = None
            notice.send(MIXED, 'test', 'text')
            notice.send(MIXED, 'test', 'text')
            self.assertEqual(send.call_count, 2)

    def test_locales(self):
        for lang in ('ja', 'en', 'de', 'ko'):
            words = tray.translations(lang)
            for action in ('tray_start', 'tray_stop'):
                self.assertIn(words['tray_errors'], words[action].format(words['tray_errors']))

    def test_quit_tray_only(self):
        with patch.object(tray, 'Gtk') as gtk, patch.object(tray, 'subprocess') as proc:
            indicator = MagicMock()
            menu = tray.Tray(indicator, 'ja')
            menu.close()
            gtk.main_quit.assert_called_once()
            menu.icon.set_status.assert_called_with(indicator.IndicatorStatus.PASSIVE)
            self.assertFalse(proc.mock_calls)

    def test_stale_read_dropped(self):
        with patch.object(tray, 'Gtk'):
            menu = tray.Tray(MagicMock(), 'ja')
            menu.revision = 1
            with patch.object(menu, 'render') as render:
                menu.polled(0, MIXED)
                render.assert_not_called()
                menu.polled(1, tray.STOPPED)
                render.assert_called_once_with(tray.STOPPED)


if __name__ == '__main__':
    unittest.main()
