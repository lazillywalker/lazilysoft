"""Desktop controls for user services. No access to log databases or keys."""
import locale
import os
from pathlib import Path
import subprocess
import tempfile
import threading

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GLib

BASE = 'lazily-network-log-monitor'
APP = 'Lazily Network Log Monitor'
SERVICES = (BASE + '.service', BASE + '-errors.service')
TIMER = BASE + '-cleanup.timer'
UNKNOWN = ('?', '?')
STOPPED = ('inactive', 'inactive')
STATES = {'active': 'tray_active', 'inactive': 'tray_inactive', 'failed': 'tray_problem'}


def translations(lang):
    column = {'ja': 1, 'en': 2, 'de': 3, 'ko': 4}.get(lang, 2)
    rows = Path(__file__).with_name('lang.tsv').read_text(encoding='utf-8').splitlines()
    return {row[0]: row[column] for row in (line.split('\t') for line in rows if line)}


def systemctl(*args, timeout=15, check=True):
    return subprocess.run(['/usr/bin/systemctl', '--user', *args], check=check,
                          capture_output=True, text=True, timeout=timeout)


def states():
    # is-active returns a nonzero code when neither unit is active.
    try:
        result = systemctl('is-active', *SERVICES, check=False, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return UNKNOWN
    values = tuple(result.stdout.splitlines())
    return values if len(values) == len(SERVICES) else UNKNOWN


def change(action, units):
    """Re-read both services even if a command times out or partly succeeds."""
    try:
        if action == 'start':
            systemctl('enable', '--now', TIMER)
        systemctl(action, *units)
    except (OSError, subprocess.SubprocessError):
        return states(), False
    current = states()
    expected = 'active' if action == 'start' else 'inactive'
    return current, all(current[SERVICES.index(unit)] == expected for unit in units)


class Notifications:
    """Remember only the last stable state pair within the user's runtime dir."""
    def __init__(self):
        runtime = os.getenv('XDG_RUNTIME_DIR')
        self.path = Path(runtime) / (BASE + '.last-status') if runtime else None
        self.last = None
        if self.path:
            try:
                self.last = self.path.read_bytes()
            except OSError:
                pass

    def send(self, current, title, status):
        if not all(value in STATES for value in current):
            return
        key = ' '.join(current).encode('ascii')
        if key == self.last:
            return
        try:
            subprocess.Popen(['/usr/bin/notify-send', '-a', APP, title, status])
        except OSError:
            return
        self.last = key
        if self.path:
            try:
                with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as f:
                    f.write(key)
                os.replace(f.name, self.path)
            except OSError:
                pass


class Tray:
    def __init__(self, indicator, lang):
        self.t = translations(lang)
        self.indicator = indicator
        self.icon = indicator.Indicator.new(BASE, 'network-transmit-receive',
                                            indicator.IndicatorCategory.APPLICATION_STATUS)
        self.notifications = Notifications()
        self.busy = False
        self.polling = False
        self.closed = False
        self.prompt = None
        self.revision = 0
        self.current = UNKNOWN
        self.menu = Gtk.Menu()
        self.line = self.item(APP)
        self.item(self.t['tray_open'], lambda *_: subprocess.Popen(['/usr/bin/' + BASE]))
        self.controls = {}
        for unit, key in zip(SERVICES, ('tray_net', 'tray_errors')):
            self.menu.append(Gtk.SeparatorMenuItem())
            for action in ('start', 'stop'):
                label = self.t['tray_' + action].format(self.t[key])
                self.controls[action, unit] = self.item(label, self.request, action, (unit,))
        self.menu.append(Gtk.SeparatorMenuItem())
        self.stop_all = self.item(self.t['tray_all'], self.request, 'stop', SERVICES)
        self.quit = self.item(self.t['tray_quit'], self.close)
        self.sensitivity()
        self.menu.show_all()
        self.icon.set_menu(self.menu)
        self.icon.set_status(indicator.IndicatorStatus.ACTIVE)

    def item(self, label, callback=None, *args):
        item = Gtk.MenuItem(label=label)
        if callback:
            item.connect('activate', callback, *args)
        else:
            item.set_sensitive(False)
        self.menu.append(item)
        return item

    def sensitivity(self):
        for (action, unit), item in self.controls.items():
            state = self.current[SERVICES.index(unit)]
            can_start = state in ('inactive', 'failed')
            allowed = can_start if action == 'start' else state != 'inactive'
            item.set_sensitive(not self.busy and self.prompt is None and allowed)
        self.stop_all.set_sensitive(not self.busy)
        self.quit.set_sensitive(not self.busy)

    def close(self, *_):
        if self.closed or self.busy:
            return
        self.closed = True
        self.dismiss_prompt()
        self.icon.set_status(self.indicator.IndicatorStatus.PASSIVE)
        Gtk.main_quit()

    def poll(self):
        if self.closed:
            return False
        if not self.busy and not self.polling:
            self.polling = True
            version = self.revision

            def worker():
                GLib.idle_add(self.polled, version, states())

            threading.Thread(target=worker, daemon=True).start()
        return True

    def polled(self, version, current):
        self.polling = False
        # A slow read started before a button press must not undo its result.
        if not self.closed and self.revision == version:
            self.render(current)
        return False

    def render(self, current):
        self.current = current
        self.sensitivity()
        if not Path(__file__).exists():
            self.close()
            return
        names = (self.t['network'], self.t['tray_err_short'])
        status = '   '.join(name + ' · ' + self.t[STATES.get(value, 'tray_unknown')]
                            for name, value in zip(names, current))
        self.line.set_label(status)
        icon = 'network-transmit-receive' if 'active' in current else 'network-offline'
        if any(v not in ('active', 'inactive') for v in current):
            icon = 'dialog-warning'
        self.icon.set_icon_full(icon, status)
        self.notifications.send(current, APP + ' — ' + self.t['monitor'], status)

    def request(self, item, action, units):
        if self.busy or self.closed or not item.get_sensitive():
            return
        self.dismiss_prompt()
        if action == 'start':
            prompt = self.t['consent' if units[0] == SERVICES[0] else 'tray_error_consent']
            dialog = Gtk.MessageDialog(text=prompt, buttons=Gtk.ButtonsType.YES_NO,
                                       message_type=Gtk.MessageType.QUESTION)
            dialog.set_title(APP)
            dialog.format_secondary_text(self.t['tray_scope'])
            dialog.set_default_response(Gtk.ResponseType.NO)
            self.prompt = dialog
            self.sensitivity()
            dialog.connect('response', self.confirm_start, units)
            dialog.present()
            return
        self.run_command(action, units)

    def dismiss_prompt(self):
        if self.prompt is not None:
            prompt, self.prompt = self.prompt, None
            prompt.destroy()

    def confirm_start(self, dialog, response, units):
        if self.prompt is not dialog:
            return
        self.dismiss_prompt()
        if response == Gtk.ResponseType.YES:
            self.run_command('start', units)
        else:
            self.sensitivity()

    def run_command(self, action, units):
        self.revision += 1
        self.busy = True
        self.sensitivity()
        self.line.set_label(self.t['tray_busy'])

        def worker():
            current, ok = change(action, units)
            GLib.idle_add(self.completed, current, ok, action == 'stop' and units == SERVICES)

        threading.Thread(target=worker, daemon=True).start()

    def completed(self, current, ok, exit_requested):
        self.busy = False
        self.render(current)
        if not ok:
            dialog = Gtk.MessageDialog(text=self.t['tray_failed'], buttons=Gtk.ButtonsType.CLOSE,
                                       message_type=Gtk.MessageType.WARNING)
            dialog.set_title(APP)
            dialog.connect('response', lambda d, *_: d.destroy())
            dialog.show_all()
        elif exit_requested and current == STOPPED:
            self.close()
        return False


def main():
    if not Gtk.init_check(None)[0]:
        return 75
    gi.require_version('AyatanaAppIndicator3', '0.1')
    from gi.repository import AyatanaAppIndicator3
    tray = Tray(AyatanaAppIndicator3, (locale.getlocale()[0] or '')[:2])
    def begin():
        tray.poll()
        GLib.timeout_add_seconds(20, tray.poll)
        return False

    GLib.timeout_add_seconds(2, begin)
    Gtk.main()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
