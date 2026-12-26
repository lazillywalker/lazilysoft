"""Offline exchange with a standalone disk. No host mounts or archive extraction."""
import re
import stat
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from engine import inspect_disk, file_id

BASE = '/LazilyTransfer'
INBOX = BASE + '/IN'
OUTBOX = BASE + '/OUT'


class Problem(Exception):
    pass


def folders(key):
    if not re.fullmatch('[0-9a-f]{32}', key):
        raise ValueError(key)
    root = Path.home()
    for name in ('LazilyVirtualPC', 'Transfer', key):
        root = root / name
        root.mkdir(mode=0o700, exist_ok=True)
        if root.is_symlink() or not root.is_dir():
            raise ValueError(root)
    return root


def validate(name):
    if (not name or name in ('.', '..') or name.endswith((' ', '.'))
            or re.search(r'[\\/:*?"<>|\x00-\x1f]', name)
            or re.match(r'(?i)^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|$)', name)):
        raise Problem('x_invalid', name)


def directory(g, linux, path, create, mode):
    if g.is_symlink(path):
        raise Problem('x_invalid', path)
    if g.is_dir(path):
        return
    if not create:
        raise Problem('x_missing', path)
    g.mkdir(path)
    if linux:
        g.chmod(mode, path)


def check_sources(disk, files):
    for src in files:
        if disk is not None and disk.samefile(src):
            raise Problem('x_self', str(src))
        mode = src.lstat().st_mode
        if not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
            raise Problem('x_invalid', str(src))


def host_tree(files, disk, prefix=''):
    seen = set()
    for src in files:
        check_sources(disk, [src])
        validate(src.name)
        rel = prefix + src.name
        if src.name.casefold() in seen:
            raise Problem('x_duplicate', rel)
        seen.add(src.name.casefold())
        folder = src.is_dir()
        yield src, rel, folder
        if folder:
            if src.is_mount():
                raise Problem('x_invalid', str(src))
            yield from host_tree(sorted(src.iterdir()), disk, rel + '/')


def send(g, linux, files, disk, confirm, notify):
    entries = list(host_tree(files, disk))
    conflicts = []
    for src, rel, folder in entries:
        dest = INBOX + '/' + rel
        if g.is_symlink(dest):
            raise Problem('x_invalid', dest)
        if g.exists(dest):
            if folder and g.is_dir(dest):
                continue
            if folder or not g.is_file(dest):
                raise Problem('x_invalid', dest)
            conflicts.append(rel)
    space = g.statvfs(INBOX)
    free = space['bavail'] * space['frsize']
    if sum(src.stat().st_size for src, _, folder in entries if not folder) + 64*1024**2 > free:
        raise Problem('x_space', f'{free / 1024**2:.0f} MiB')
    if conflicts:
        if confirm is None:
            raise Problem('x_duplicate', conflicts[0])
        if not confirm(conflicts):
            raise Problem('x_cancel')
    approved = set(conflicts)
    for index, (src, rel, folder) in enumerate(entries, 1):
        if notify:
            notify(index, len(entries), rel)
        check_sources(disk, [src])
        dest = INBOX + '/' + rel
        if folder:
            directory(g, linux, dest, True, 0o755)
            continue
        if g.is_symlink(dest) or (g.exists(dest) and rel not in approved):
            raise Problem('x_duplicate', rel)
        tmp = INBOX + '/.part-' + uuid.uuid4().hex
        if g.is_symlink(tmp) or g.exists(tmp):
            raise Problem('x_duplicate', tmp)
        try:
            g.upload(str(src), tmp)
            if linux:
                g.chmod(0o644, tmp)
            g.mv(tmp, dest)
        except Exception:
            g.rm_f(tmp)
            raise
    return INBOX


def guest_tree(g, base, prefix=''):
    for name in g.ls(base):
        validate(name)
        path = base + '/' + name
        rel = prefix + name
        if g.is_symlink(path):
            raise Problem('x_invalid', path)
        if g.is_file(path):
            yield path, rel, False
        elif g.is_dir(path):
            yield path, rel, True
            yield from guest_tree(g, path, rel + '/')
        else:
            raise Problem('x_invalid', path)


def exchange(g, linux, action, files, target, disk=None, confirm=None, notify=None):
    write = action != 'out'
    directory(g, linux, BASE, write, 0o755)
    directory(g, linux, OUTBOX, write, 0o1777)
    if write:
        directory(g, linux, INBOX, True, 0o755)
        if action == 'prepare':
            return BASE
        return send(g, linux, files, disk, confirm, notify)
    entries = list(guest_tree(g, OUTBOX))
    if not entries:
        raise Problem('x_empty', OUTBOX)
    batch = Path(tempfile.mkdtemp(prefix=datetime.now().strftime('%Y%m%d-%H%M%S-'), dir=target))
    try:
        for index, (path, rel, folder) in enumerate(entries, 1):
            if notify:
                notify(index, len(entries), rel)
            f = batch / rel
            if folder:
                f.mkdir(mode=0o700)
            else:
                f.touch(mode=0o600, exist_ok=False)
                g.download(path, str(f))
                f.chmod(0o600)
    except Exception:
        import shutil
        shutil.rmtree(batch, ignore_errors=True)
        raise
    return str(batch)


def transfer(path, cfg, action, files, target, progress=None, confirm=None, notify=None):
    if action not in ('in', 'out', 'prepare'):
        raise ValueError(action)
    if action == 'in':
        check_sources(path,files)
    fmt, _ = inspect_disk(path)
    if cfg.get('external') and (cfg.get('file_id') != file_id(path) or cfg.get('format') != fmt):
        raise Problem('x_invalid', str(path))
    import guestfs
    g = guestfs.GuestFS(python_return_dict=True)
    try:
        readonly = action == 'out'
        g.set_network(False)
        g.add_drive_opts(str(path), format=fmt, readonly=readonly)
        g.launch()
        roots = g.inspect_os()
        if len(roots) != 1 or g.inspect_get_type(roots[0]) not in ('linux', 'windows'):
            raise Problem('x_os')
        root = roots[0]
        linux = g.inspect_get_type(root) == 'linux'
        g.umount_all()
        if readonly:
            g.mount_ro(root, '/')
        elif linux:
            g.mount(root, '/')
        else:
            g.mount_options('norecover', root, '/')
        if progress and action in ('in','out'):
            def report(event, handle, buf, args):
                if len(args)==4 and args[3]>0:
                    progress(args[2],args[3])
            g.set_event_callback(report,guestfs.EVENT_PROGRESS)
        result = exchange(g, linux, action, files, target, path, confirm, notify)
        g.umount_all()
        g.shutdown()
        return result
    finally:
        g.close()
