"""Run in a disposable GTK session. Only systemd and notifications are faked."""
from pathlib import Path
import sys
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import tray
from tray import Gtk, GLib
tray.gi.require_version('AyatanaAppIndicator3', '0.1')
from gi.repository import AyatanaAppIndicator3 as Indicator

net, errors = tray.SERVICES
state = {net: 'inactive', errors: 'active'}
actions = []
partial = False


def command(action, *units):
    actions.append((action, *units))
    if action == 'enable':
        assert units == ('--now', tray.TIMER)
        return
    for unit in units:
        if not (partial and unit == errors):
            state[unit] = 'active' if action == 'start' else 'inactive'


def wait_complete():
    end = time.monotonic() + 4
    while icon.busy or icon.polling:
        assert time.monotonic() < end, 'GTK action timed out'
        GLib.MainContext.default().iteration(False)
        time.sleep(.01)


def respond(answer):
    for win in Gtk.Window.list_toplevels():
        if isinstance(win, Gtk.MessageDialog) and win.get_visible():
            win.response(answer)
            return False
    return True


with patch.object(tray, 'systemctl', command), \
        patch.object(tray, 'states', lambda: tuple(state.values())), \
        patch.object(tray.Notifications, 'send'), patch.object(Gtk, 'main_quit') as quit_loop:
    icon = tray.Tray(Indicator, 'ja')
    icon.poll()
    wait_complete()
    items = {i.get_label(): i for i in icon.menu.get_children()}
    assert items['通信監視を開始'].get_sensitive()
    assert not items['通信監視を停止'].get_sensitive()
    assert items['エラー監視を停止'].get_sensitive()
    assert not items['エラー監視を開始'].get_sensitive()
    items['通信監視を開始'].activate()
    assert icon.quit.get_sensitive() and icon.stop_all.get_sensitive()
    assert not respond(Gtk.ResponseType.NO)
    assert not actions and not icon.busy and icon.prompt is None
    for unit, name in [(errors, 'エラー'), (net, '通信')]:
        if state[unit] == 'active':
            items[name + '監視を停止'].activate()
            wait_complete()
            assert state[unit] == 'inactive' and not icon.closed
        items[name + '監視を開始'].activate()
        assert not respond(Gtk.ResponseType.YES)
        wait_complete()
        assert state[unit] == 'active'
    items['通信監視を停止'].activate()
    wait_complete()
    assert icon.current == ('inactive', 'active')
    partial = True
    items['全監視を停止して終了'].activate()
    wait_complete()
    assert not icon.closed and not quit_loop.called and icon.stop_all.get_sensitive()
    assert not respond(Gtk.ResponseType.CLOSE)
    partial = False
    items['全監視を停止して終了'].activate()
    wait_complete()
    assert icon.closed and icon.current == tray.STOPPED
    quit_loop.assert_called_once()
    assert icon.icon.get_status() == Indicator.IndicatorStatus.PASSIVE
    del icon
    other = tray.Tray(Indicator, 'ja')
    actions.clear()
    other.render(tray.STOPPED)
    other.controls['start', net].activate()
    assert other.prompt is not None
    other.quit.activate()
    assert other.prompt is None
    assert other.closed and not actions
    print('GTK + Ayatana tray OK')
