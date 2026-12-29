"""Desktop status only. No access to log databases or keys."""
import gi,locale,subprocess,os,threading
gi.require_version('Gtk','3.0')
from gi.repository import Gtk,GLib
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
    if not Gtk.init_check(None)[0]:
        return 75
    gi.require_version('AyatanaAppIndicator3','0.1')
    from gi.repository import AyatanaAppIndicator3 as A
    icon=A.Indicator.new(BASE,'network-transmit-receive',A.IndicatorCategory.APPLICATION_STATUS)
    menu=Gtk.Menu()
    line=Gtk.MenuItem(label=APP)
    line.set_sensitive(False)
    menu.append(line)
    launch=Gtk.MenuItem(label=words[3])
    launch.connect('activate',lambda *_:subprocess.Popen(['/usr/bin/'+BASE]))
    menu.append(launch)
    def close_tray(*_):
        icon.set_status(A.IndicatorStatus.PASSIVE)
        Gtk.main_quit()
    quit_labels={'ja':'トレイを終了（監視は継続）','de':'Symbol schließen (Überwachung läuft weiter)',
                 'ko':'트레이 종료 (모니터링 계속)'}
    menu.append(Gtk.SeparatorMenuItem())
    quit_item=Gtk.MenuItem(label=quit_labels.get((locale.getlocale()[0] or '')[:2],
                                               'Quit tray (keep monitoring)'))
    quit_item.connect('activate',close_tray)
    menu.append(quit_item)
    menu.show_all()
    icon.set_menu(menu)
    icon.set_status(A.IndicatorStatus.ACTIVE)
    previous=None
    def poll():
        try:
            current=states()
        except (OSError,subprocess.TimeoutExpired):
            current=('?','?')
        GLib.idle_add(update,current)
    def schedule():
        threading.Thread(target=poll,daemon=True).start()
        return False
    def update(current):
        nonlocal previous
        if previous!=current:
            status='   '.join(f'{words[i]} · {v}' for i,v in enumerate(current))
            line.set_label(status)
            icon.set_icon_full('network-transmit-receive' if 'active' in current else 'dialog-warning',status)
            try:
                subprocess.Popen(['/usr/bin/notify-send','-a',APP,APP+' — '+words[2],status])
            except OSError:
                pass
            previous=current
        if current==('inactive','inactive') or not os.path.exists(__file__):
            close_tray()
        else:
            GLib.timeout_add_seconds(20,schedule)
        return False
    GLib.timeout_add_seconds(2,schedule)
    Gtk.main()
    return 0
if __name__=='__main__':raise SystemExit(main())
