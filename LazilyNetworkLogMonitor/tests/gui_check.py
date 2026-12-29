import tempfile,os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
temp=tempfile.TemporaryDirectory()
os.environ['HOME']=temp.name
import isolated
import gui
win=gui.Main()
assert win.filters()==('7d','','all')
def close():
    for d in gui.G.Window.list_toplevels():
        if isinstance(d,gui.G.Dialog):d.response(gui.G.ResponseType.CANCEL)
    return False
for fn in (win.config,win.export,win.history,win.audit_view):
    gui.GLib.timeout_add(100,close)
    fn()
win.span.set_active_id('today')
assert win.filters()[0]=='today'
win.span.get_child().set_text('2026-12-01/2026-12-07')
win.search()
assert win.filters()[0]=='2026-12-01/2026-12-07'
print('GTK OK')
from error_ui import ErrorPanel
import time,errors
panel=ErrorPanel(win)
with panel.d:
    errors.Collector(panel.d).feed(dict(_UID=errors.UID,_PID='20',_COMM='test',PRIORITY='3',MESSAGE='DNS failed',__REALTIME_TIMESTAMP=int(time.time()*1e6)))
panel.load(0)
assert len(panel.model)==1
panel.kind.set_active_id('dns')
assert len(panel.model)==1
gui.GLib.timeout_add(100,close)
panel.export()
panel.destroy()
gui.GLib.timeout_add(100,close)
win.errors()
print('Error GTK OK')
