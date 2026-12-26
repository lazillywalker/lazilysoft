"""GTK file exchange. All disk work runs off the GTK thread."""
import importlib.util
import os
import threading
from pathlib import Path
from gi.repository import Gtk as G, Gio, GLib, Gdk, Pango
import transfer
from engine import disk_path, save


def target_for(app):
    value = app.settings.get('receive_dirs', {}).get(app.key)
    return Path(value) if value else transfer.folders(app.key)


def check_target(path):
    if not path.is_absolute() or not path.is_dir() or not os.access(path, os.W_OK | os.X_OK):
        raise OSError(str(path))
    return path


def set_target(app, path):
    check_target(path)
    dirs = dict(app.settings.get('receive_dirs', {}))
    dirs[app.key] = str(path)
    save(app.prefs, dict(app.settings, receive_dirs=dirs))
    app.settings['receive_dirs'] = dirs


def line(*items):
    box = G.Box(spacing=8)
    for item in items:
        box.pack_start(item, item.get_hexpand(), True, 0)
    return box


def btn(text, callback, primary=False):
    w = G.Button(label=text)
    w.connect('clicked', lambda *_: callback())
    if primary:
        w.get_style_context().add_class('suggested-action')
    return w


def note(text, bold=False):
    w = G.Label(xalign=0, hexpand=True)
    w.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
    if bold:
        w.set_markup('<b>'+GLib.markup_escape_text(text)+'</b>')
    else:
        w.set_text(text)
    w.set_tooltip_text(text)
    return w


def panel(title, *widgets):
    frame = G.Frame()
    box = G.Box(orientation=G.Orientation.VERTICAL, spacing=8, margin=12)
    box.add(note(title, True))
    for w in widgets:
        box.add(w)
    frame.add(box)
    return frame


class Exchange(G.Window):
    def __init__(self, app):
        self.app = app
        self.t = t = app.t
        self.cfg = app.pcs[app.key]
        self.disk = disk_path(self.cfg, Path(self.cfg['folder'])/app.key)
        self.target = target_for(app)
        super().__init__(title=t('x_center'), transient_for=app, modal=True,
                         destroy_with_parent=True)
        self.set_default_size(680, -1)
        self.set_border_width(16)
        self.connect('delete-event', lambda *_: app.transferring)
        self.files = []
        self.controls = G.Box(orientation=G.Orientation.VERTICAL, spacing=12)
        self.controls.add(line(note(self.cfg['title'], True), note(t('x_offline')),
                               btn(t('x_prepare'), lambda: self.start('prepare'))))
        self.selection = note(t('x_drop'))
        self.selected = G.EventBox()
        self.selected.add(self.selection)
        self.selected.set_size_request(-1, 42)
        self.selected.get_style_context().add_class('view')
        self.send = btn(t('x_in'), lambda: self.start('in'), True)
        self.send.set_sensitive(False)
        self.clear = btn(t('x_clear'), lambda: self.select([]))
        self.clear.set_sensitive(False)
        box = panel(t('x_forward'), note(t('x_where')+'   '+transfer.INBOX), self.selected,
                    line(btn(t('x_files'), self.pick), btn(t('x_dirs'), lambda: self.pick(True)),
                         self.clear, note(''), self.send))
        self.controls.add(box)
        box.drag_dest_set(G.DestDefaults.ALL, [], Gdk.DragAction.COPY)
        box.drag_dest_add_uri_targets()
        box.connect('drag-data-received', self.drop)
        self.path = note(str(self.target))
        self.path.set_selectable(True)
        self.controls.add(panel(t('x_back'), note(t('x_collect')+'   '+transfer.OUTBOX),
                                line(note(t('x_save')), btn(t('x_change'), self.change)),
                                self.path, line(btn(t('x_open'), self.open_folder), note(''),
                                                btn(t('x_out'), lambda: self.start('out'), True))))
        self.status = note(t('x_ready'))
        self.status.set_selectable(True)
        self.bar = G.ProgressBar()
        self.close_button = btn(t('x_close'), self.close)
        body = G.Box(orientation=G.Orientation.VERTICAL, spacing=10)
        body.add(self.controls)
        body.add(self.bar)
        body.add(line(self.status, self.close_button))
        self.add(body)
        self.show_all()

    def message(self, text, ask=False, paths=()):
        d = G.MessageDialog(transient_for=self, modal=True, text=text,
                            buttons=G.ButtonsType.OK_CANCEL if ask else G.ButtonsType.OK,
                            message_type=G.MessageType.QUESTION if ask else G.MessageType.INFO)
        if paths:
            view = G.TextView(editable=False, cursor_visible=False, wrap_mode=G.WrapMode.CHAR)
            view.get_buffer().set_text('\n'.join(map(str, paths)))
            sc = G.ScrolledWindow()
            sc.set_size_request(450, 130)
            sc.add(view)
            d.get_content_area().add(sc)
        if ask:
            d.set_default_response(G.ResponseType.CANCEL)
        d.show_all()
        try:
            return d.run() == G.ResponseType.OK
        finally:
            d.destroy()

    def update(self, text):
        self.status.set_text(text)
        self.status.set_tooltip_text(text)

    def select(self, files):
        if self.app.transferring:
            return
        self.files = list(dict.fromkeys(files))
        label = '  ·  '.join(p.name for p in self.files) or self.t('x_drop')
        self.selection.set_text(label)
        self.selection.set_tooltip_text('\n'.join(map(str,self.files)) or label)
        self.send.set_sensitive(bool(files))
        self.clear.set_sensitive(bool(files))
        self.bar.set_fraction(0)
        self.update(self.t('x_pending').format(len(self.files)) if files else self.t('x_ready'))

    def pick(self, folders=False):
        files = self.app.choose_send_files(self.target, folders, self)
        if files:
            self.select(files)

    def drop(self, w, ctx, x, y, data, info, time):
        paths = [Gio.File.new_for_uri(u).get_path() for u in data.get_uris() or []]
        ok = bool(paths) and all(paths) and not self.app.transferring
        G.drag_finish(ctx, ok, False, time)
        if ok:
            self.select([Path(p) for p in paths])

    def change(self):
        d = G.FileChooserDialog(title=self.t('x_change'), transient_for=self, modal=True,
                                action=G.FileChooserAction.SELECT_FOLDER)
        d.add_buttons(G.STOCK_CANCEL, G.ResponseType.CANCEL, G.STOCK_OK, G.ResponseType.OK)
        d.set_current_folder(str(self.target))
        try:
            path = d.get_filename() if d.run() == G.ResponseType.OK else None
        finally:
            d.destroy()
        if path:
            try:
                set_target(self.app, Path(path))
            except OSError as e:
                return self.message(self.t('x_badfolder'), paths=[e])
            self.target = Path(path)
            self.path.set_text(path)
            self.path.set_tooltip_text(path)

    def open_folder(self):
        try:
            Gio.AppInfo.launch_default_for_uri(check_target(self.target).as_uri(), None)
        except (OSError, GLib.Error) as e:
            self.message(self.t('x_badfolder'), paths=[e])

    def approve(self, names):
        done = threading.Event()
        answer = [False]
        def ask():
            try:
                answer[0] = self.message(self.t('x_replace'), True, names)
            finally:
                done.set()
            return False
        GLib.idle_add(ask)
        done.wait()
        return answer[0]

    def start(self, action):
        app = self.app
        if app.proc or app.transferring or (action == 'in' and not self.files):
            return
        if not importlib.util.find_spec('guestfs'):
            return self.message(self.t('x_need')+'\nsudo apt install python3-guestfs libguestfs-tools')
        files = list(self.files) if action == 'in' else []
        try:
            if action == 'out':
                check_target(self.target)
            transfer.check_sources(self.disk, files)
        except transfer.Problem as e:
            return self.message(self.t(e.args[0]), paths=e.args[1:])
        except OSError as e:
            return self.message(self.t('x_badfolder' if action=='out' else 'x_invalid'), paths=[e])
        details = [self.cfg['title'], self.disk]
        if files:
            details += files + ['→ '+transfer.INBOX]
        if action == 'out':
            details += [transfer.OUTBOX+' → '+str(self.target)]
        if not self.message(self.t('x_'+action)+'\n'+self.t('x_help'), True, details):
            return
        self.action = action
        app.transferring = True
        app.mode(True)
        self.controls.set_sensitive(False)
        self.close_button.set_sensitive(False)
        self.update(self.t('x_busy'))
        self.bar.set_fraction(0)
        self.pulse_id = GLib.timeout_add(150, self.pulse)
        self.item = self.t('x_busy')

        def worker():
            try:
                result = transfer.transfer(self.disk, self.cfg, action, files, self.target,
                                           self.progress, self.approve, self.notify)
            except transfer.Problem as e:
                GLib.idle_add(self.finish, e.args[0], '\n'.join(e.args[1:]))
            except Exception as e:
                GLib.idle_add(self.finish, 'x_error', str(e))
            else:
                GLib.idle_add(self.finish, 'x_ok', result)
        try:
            threading.Thread(target=worker).start()
        except RuntimeError as e:
            self.finish('x_error', str(e))

    def pulse(self):
        self.bar.pulse()
        return True

    def notify(self, index, total, rel):
        self.item = f'{index}/{total}   {rel}'
        GLib.idle_add(self.update, self.item)

    def progress(self, current, total):
        GLib.idle_add(self.update, f'{self.item}   {current/1048576:.1f} / {total/1048576:.1f} MiB')

    def finish(self, code, detail):
        GLib.source_remove(self.pulse_id)
        self.app.transferring = False
        self.app.mode(False)
        self.controls.set_sensitive(True)
        self.close_button.set_sensitive(True)
        success = code == 'x_ok'
        if success and self.action == 'in':
            self.select([])
        self.bar.set_fraction(1 if success else 0)
        if success:
            msg = self.t('x_done_'+self.action)
        elif code in ('x_empty','x_cancel'):
            msg = self.t(code)
        else:
            msg = self.t('x_failed')+'  '+self.t(code)
        self.update(msg+'  '+detail)
        self.message(msg, paths=[detail] if detail else [])
        return False
