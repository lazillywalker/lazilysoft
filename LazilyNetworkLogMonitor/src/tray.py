"""Desktop status only. No access to log databases or keys."""
import gi,locale,subprocess,os
gi.require_version('Gtk','3.0')
gi.require_version('AyatanaAppIndicator3','0.1')
from gi.repository import Gtk,GLib,AyatanaAppIndicator3 as A
BASE='lazily-network-log-monitor'
APP='Lazily Network Log Monitor'
SERVICES=[BASE+'.service',BASE+'-errors.service']
labels={'ja':('通信','エラー','監視サービス','画面を開く'),'en':('Network','Errors','Monitoring services','Open'),
        'de':('Netzwerk','Fehler','Dienste','Öffnen'),'ko':('통신','오류','모니터 서비스','열기')}
words=labels.get((locale.getlocale()[0] or '')[:2],labels['en'])
def states():
    out=subprocess.run(['systemctl','--user','is-active']+SERVICES,capture_output=True,text=True,timeout=5)
    values=out.stdout.splitlines()
    return tuple(values) if len(values)==2 else ('?','?')
def main():
    icon=A.Indicator.new(BASE,'network-transmit-receive',A.IndicatorCategory.APPLICATION_STATUS)
    menu=Gtk.Menu()
    line=Gtk.MenuItem(label=APP)
    line.set_sensitive(False)
    menu.append(line)
    launch=Gtk.MenuItem(label=words[3])
    launch.connect('activate',lambda *_:subprocess.Popen(['/usr/bin/'+BASE]))
    menu.append(launch)
    menu.show_all()
    icon.set_menu(menu)
    icon.set_status(A.IndicatorStatus.ACTIVE)
    previous=None
    def update():
        nonlocal previous
        current=states()
        if previous!=current:
            status='   '.join(f'{words[i]} · {v}' for i,v in enumerate(current))
            line.set_label(status)
            icon.set_icon_full('network-transmit-receive' if 'active' in current else 'dialog-warning',status)
            subprocess.Popen(['/usr/bin/notify-send','-a',APP,APP+' — '+words[2],status])
            previous=current
        if current==('inactive','inactive') or not os.path.exists(__file__):
            Gtk.main_quit()
            return False
        return True
    def initial():
        if update(): GLib.timeout_add_seconds(20,update)
        return False
    GLib.timeout_add_seconds(2,initial)
    Gtk.main()
if __name__=='__main__':main()
