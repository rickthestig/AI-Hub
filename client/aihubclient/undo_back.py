"""Bringing files back from a kept moment (client aihub-1.98.0, hub 1.266.0; docs/undo-on-a-computer.md): `aihub.py undo`, what this computer tells the
hub about its moments, and the requests a person makes in the portal. undo.py keeps the moments.

Bringing back in place, in this order, all under the folder's lock and the lock push and sync take:
1. the folder as it is now is kept first, so this can be undone too;
2. only what differs is written: a temporary file beside the place, then replaced; the permissions come with it;
3. nothing goes through a link or out of the folder: every folder on the way is looked at right before. A link, a file or a folder that stands where
   another belongs goes only when it was kept a moment ago;
4. what is there now and could not be kept (too large, no reading it, changed this very moment) is left as it is, and said.
Files made since stay, unless --exact. A moment that is not complete says so wherever it is brought back, and takes no --exact.

The hub hears projects, times, counts and sizes. A request (a `undo` task whose name is the request's id) says a folder's id, a moment and what to do; this
computer looks up the rest itself, refuses all of them with agent.json "undo_remote": false, and in place it does only what it counted out before."""
import argparse
import contextlib
import errno
import hashlib
import json
import os
import secrets
import stat
import sys
import time
from pathlib import Path

from . import undo
from .undo import Row

NAMES = {'claude': 'Claude Code', 'codex': 'Codex', 'opencode': 'OpenCode', 'agy': 'Antigravity'}
WHY = {'prompt': 'before {0} worked', 'tool': 'while {0} worked', 'turn': 'after {0} worked', 'pull': 'before a pull', 'sync': 'before a sync', 'push': 'before a push',
       'handoff': 'before {0} took over a handoff', 'task': 'before {0} worked on a quick task', 'run': 'before an action', 'undo': 'before an undo'}
UNKEPT = {'large': 'larger than 20 MB, so never kept', 'unread': 'could not be read', 'room': 'no room for it', 'away': 'only in the cloud', 'torn': 'was being written to',
          'late': 'changed or made before it could be kept'}
OLDER = 'in an older version'   # a file deleted before its turn came: nothing stands there now, so the last version there is comes back
SAVED = 'The next save from this folder sends them to the hub, also over work that was fetched since then.'
REPORT_AGAIN, REPORT_FOLDERS, REPORT_MOMENTS = 86400, 40, 60


def n_files(n):
    return '1 file' if n == 1 else f'{n} files'


def shown(name):
    """A name for a terminal: no line breaks, no control characters, no bytes that are no text."""
    return ''.join(c if c.isprintable() else c.encode('unicode_escape', 'surrogatepass').decode() for c in name)


# ---- what differs ----------------------------------------------------------------------------------------------------------------------------
class Plan:
    """What bringing back moment n would do. write: names to write; over: those of them that are there now; way: what stands where a folder or a file
    belongs; extra: names to remove (--exact); new: files made since; cannot: {name: why}; older: names of `write` that come in an older version."""

    def __init__(self, want, now, picks=None, exact=False):
        chosen = (lambda name: True) if not picks else (lambda name: any(name == p or name.startswith(p + '/') for p in picks))
        self.want, self.now, self.write, self.over, self.way, self.cannot = want, now, [], [], set(), {}
        below = {}
        for name in now:   # every folder there is, by what is in it
            at = name.find('/')
            while at > 0 and at < len(name) - 1:
                below.setdefault(name[:at], []).append(name)
                at = name.find('/', at + 1)
        for name, row in sorted(want.items()):
            if not chosen(name):
                continue
            here = now.get(name)
            if row.kind == 'x':
                if name.endswith('/'):
                    continue
                if here is None or here.sig != row.sig or not row.sig:
                    self.cannot[name] = UNKEPT.get(row.note, 'was not kept')
                continue
            if row.same(here):
                continue
            parts, way = name.split('/'), []
            for i in range(1, len(parts)):
                up = '/'.join(parts[:i])
                if up in now:
                    way.append(up)
            way += below.get(name, ())
            if row.note == 'late' and (here is not None or way):   # that version is older than the moment: never over something
                self.cannot[name] = UNKEPT['late']
                continue
            lost = [x for x in ([name] if here is not None else []) + way if now[x].kind == 'x' or now[x].note == 'torn']
            if lost:
                self.cannot[name] = ('what is there now ' if lost[0] == name else 'in its place now is a file that ') + {
                    'large': 'is larger than 20 MB and was not kept', 'torn': 'is being written to'}.get(now[lost[0]].note, 'could not be kept')
                continue
            self.way.update(way)
            self.write.append(name)
            if here is not None:
                self.over.append(name)
        self.new = sorted(name for name in now if name not in want and name not in self.way and chosen(name) and not name.endswith('/'))
        shut = tuple(name for name in want if name.endswith('/'))   # nobody could look in there then
        self.extra = [name for name in self.new if now[name].kind != 'x' and now[name].note != 'torn' and not name.startswith(shut)] if exact else []
        self.older = [name for name in self.write if want[name].note == 'late']

    def mark(self):
        """The same for the same plan on the same files, and for nothing else: what a yes was given to."""
        h = hashlib.sha256()
        for word, names in (('w', self.write), ('r', sorted(self.way)), ('e', self.extra)):
            for name in names:
                h.update(repr((word, name, tuple(self.now.get(name) or ())[1:5], tuple(self.want.get(name) or ())[1:5])).encode('utf-8', 'surrogatepass'))
        return h.hexdigest()[:16]

    def counts(self):
        return dict(change=len(self.over), back=len(self.write) - len(self.over), way=len(self.way), new=len(self.new) - len(self.extra), extra=len(self.extra), cannot=len(self.cannot), older=len(self.older))


def _older(n):
    return f' ({n} of them {OLDER})' if n else ''


def words(c):
    """The counts of a plan as a sentence's parts."""
    out = [f"{n_files(c['change'])} {'goes' if c['change'] == 1 else 'go'} back to how {'it was' if c['change'] == 1 else 'they were'}"] if c['change'] else []
    if c['back']:
        out.append(f"{n_files(c['back'])} deleted since {'comes' if c['back'] == 1 else 'come'} back{_older(c['older'])}")
    if c['way']:
        out.append(f"{n_files(c['way'])} that {'stands' if c['way'] == 1 else 'stand'} in their place now {'goes' if c['way'] == 1 else 'go'}")
    if c['extra']:
        out.append(f"{n_files(c['extra'])} made since {'goes' if c['extra'] == 1 else 'go'}")
    if c['new']:
        out.append(f"{n_files(c['new'])} made since {'stays' if c['new'] == 1 else 'stay'}")
    if c['cannot']:
        out.append(f"{n_files(c['cannot'])} cannot be brought back")
    return ', '.join(out)


def unsure(m):
    """What a moment that is not complete says of itself, else ''."""
    if m['state'] == 'whole':
        return ''
    if m['state'] == 'going' or not m['missed']:
        return 'This moment is not complete: it was cut off or is still being kept, so files may come back ' + OLDER + '.'
    return f"This moment is not complete: {n_files(m['missed'])} changed before {'it' if m['missed'] == 1 else 'they'} could be kept."


def can_be_exact(m):
    if m['state'] != 'whole':
        raise RuntimeError(unsure(m) + ' So nobody knows which files were made since: bring it back without --exact')


def present(hub, db, fid, root):
    """{name: Row} of the folder as it is now. Reads what changed since the last look, stores nothing."""
    if not os.path.isdir(root):
        return {}
    look = undo.Look(hub, root, undo.rows_now(db, fid), undo.settings(hub), store=False).run()
    return look.present


# ---- writing ---------------------------------------------------------------------------------------------------------------------------------
class Skip(Exception):
    """One name that is left as it is, and why."""


def _content(hub, row):
    try:
        data = undo.object_path(undo.box(hub), row.hash).read_bytes()
    except OSError:
        raise Skip('its copy is gone') from None
    if hashlib.sha256(data).hexdigest() != row.hash:
        raise Skip('its copy is damaged')
    return data


def _as_kept(path, row):
    """Whether what stands here is still what was kept a moment ago."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if row.kind == 'l':
        return stat.S_ISLNK(st.st_mode) and os.fsencode(os.readlink(path)) == row.link
    if not stat.S_ISREG(st.st_mode):
        return False
    if row.sig:
        return undo.sig(st) == row.sig
    data, whole = undo.read(path)
    return bool(whole and data is not None) and hashlib.sha256(data).hexdigest() == row.hash


def _remove(path):
    try:
        os.unlink(path)
    except PermissionError:   # Windows does not delete a file that is read-only
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        os.unlink(path)


def _write_one(hub, root, name, row, plan):
    """Put one file or link in its place under root. plan: the Plan whose `way` may go and whose `now` was kept, or None in a folder of its own."""
    if os.path.isabs(name) or any(p in ('', '.', '..') for p in name.split('/')):
        raise Skip('not a place in the folder')
    data = _content(hub, row) if row.kind == 'f' else b''
    now, way, parts = (plan.now, plan.way, name.split('/')) if plan else ({}, set(), name.split('/'))

    def let_go(rel):
        path = os.path.join(root, rel)
        if rel not in now or not _as_kept(path, now[rel]):
            raise Skip('what is there now changed this very moment, or was not kept')
        _remove(path)
    here = root
    for i in range(1, len(parts)):
        here, rel = os.path.join(here, parts[i - 1]), '/'.join(parts[:i])
        try:
            st = os.lstat(here)
        except FileNotFoundError:
            os.mkdir(here)
            continue
        if not stat.S_ISDIR(st.st_mode):
            if rel not in way:
                raise Skip('a link or a file stands where its folder was')
            let_go(rel)
            os.mkdir(here)
        elif os.name == 'nt' and st.st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT:
            raise Skip('a link stands where its folder was')
    path = os.path.join(root, name)
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        st = None
    if st is not None and stat.S_ISDIR(st.st_mode):
        inside = [x for x in way if x.startswith(name + '/')]
        held = _others(path, {x[len(name) + 1:] for x in inside})
        if held:
            raise Skip('a folder stands in its place, with things in it that are not kept')
        for rel in inside:
            let_go(rel)
        for folder, _, _ in os.walk(path, topdown=False):
            os.rmdir(folder)
    elif st is not None:
        rel = name
        if name not in now:   # a disk that ignores case: the same file under another spelling
            rel = next((x for x in now if x.casefold() == name.casefold()), '')
        if not rel or not _as_kept(path, now[rel]):
            raise Skip('what is there now changed this very moment, or was not kept')
        if rel != name:
            _respell(root, rel, name)
    part = os.path.join(os.path.dirname(path), undo.TEMP + secrets.token_hex(6))
    try:
        if row.kind == 'l':
            os.symlink(os.fsdecode(row.link), part)
        else:
            fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o600)
            with os.fdopen(fd, 'wb') as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.chmod(part, row.mode)
        try:
            os.replace(part, path)
        except PermissionError:
            if os.name != 'nt' or not os.path.lexists(path):
                raise
            _remove(path)
            os.replace(part, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(part)
        raise


def _others(path, known):
    """Whether a folder holds anything but these files: a .git, a cache, something nobody could keep."""
    shut = []
    for folder, dirs, files in os.walk(path, onerror=shut.append):
        for f in [*files, *(d for d in dirs if os.path.islink(os.path.join(folder, d)))]:
            if os.path.relpath(os.path.join(folder, f), path).replace(os.sep, '/') not in known:
                return True
    return bool(shut)


def _respell(root, old, new):
    """readme.md becomes README.md again, folder by folder, where the disk takes both for the same."""
    a, b = old.split('/'), new.split('/')
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            up = os.path.join(root, *b[:i])
            between = os.path.join(up, undo.TEMP + secrets.token_hex(6))
            os.rename(os.path.join(up, x), between)
            os.rename(between, os.path.join(up, y))


def _why(e):
    return str(e) if isinstance(e, Skip) else 'this disk does not take its name' if isinstance(e, (ValueError, UnicodeError)) else os.strerror(e.errno).lower() if getattr(e, 'errno', None) else str(e) or repr(e)


def _put_all(hub, root, want, names, plan):
    """Write these names. Returns (written, {name: why not}). A full disk stops it: every file is either as it was or as it is to be."""
    done, left = [], {}
    for i, name in enumerate(names):
        try:
            _write_one(hub, root, name, want[name], plan)
            done.append(name)
        except (Skip, OSError, ValueError) as e:
            left[name] = _why(e)
            if isinstance(e, OSError) and e.errno in (errno.ENOSPC, getattr(errno, 'EDQUOT', -1)):
                left.update({x: 'the disk is full' for x in names[i:]})
                break
    return done, left


def _sizes(want, names):
    return sum(want[x].size for x in names)


# ---- bringing back ---------------------------------------------------------------------------------------------------------------------------
def moment_row(db, fid, n):
    m = db.execute('SELECT n,at,seen,agent,why,state,files,bytes,missed,unkept FROM moments WHERE folder=? AND n=?', (fid, n)).fetchone()
    if not m:
        have = db.execute('SELECT min(n),max(n) FROM moments WHERE folder=?', (fid,)).fetchone()
        raise RuntimeError(f'There is no moment {n} here' + (f': they go from {have[0]} to {have[1]}' if have[0] else ''))
    return dict(zip(('n', 'at', 'seen', 'agent', 'why', 'state', 'files', 'bytes', 'missed', 'unkept'), m))


def look_first(hub, root, n, picks=None, exact=False):
    """(the moment, its Plan) against the folder as it is now. Changes nothing."""
    with undo.opened(hub) as db:
        f = undo.folder_row(db, root)
        if not f:
            raise RuntimeError('Nothing was kept of this folder yet')
        want = undo.rows_at(db, f[0], n)
        m = moment_row(db, f[0], n)   # after its rows: one that goes meanwhile takes some of them along
        return m, Plan(want, present(hub, db, f[0], root), picks, exact)


def in_place(hub, root, n, picks=None, exact=False, expect=None):
    """Bring moment n back in the folder itself. expect: the mark of the plan somebody said yes to; another one stops it before anything is written.
    Returns {counts..., before: the moment that has the folder as it was, left: {name: why}}."""
    root = str(root)
    os.makedirs(root, exist_ok=True)   # a folder that was deleted whole
    with undo.locked(hub, root, 60) as mine:
        if not mine:
            raise RuntimeError('This folder is being kept just now, and that takes long. Try again in a few minutes')
        with hub.Lock(Path(root)) if os.path.isdir(os.path.join(root, '.aihub')) else contextlib.nullcontext():
            with undo.opened(hub, 20) as db:
                f = undo.folder_row(db, root)
                if not f:
                    raise RuntimeError('Nothing was kept of this folder yet')
                m = moment_row(db, f[0], n)
                if exact:
                    can_be_exact(m)
            try:
                kept = undo.keep(hub, root, '', 'undo', None, force=True, held=True, stay=[(f[0], n)])
            except OSError as e:
                raise RuntimeError(f'The folder as it is now could not be kept first ({_why(e)}), so nothing was changed') from e
            with undo.opened(hub, 20) as db:
                want, now, safe = undo.rows_at(db, f[0], n), present(hub, db, f[0], root), undo.rows_now(db, f[0])
                moment_row(db, f[0], n)   # it did not go before its rows were read
            for name, row in now.items():   # what changed since it was kept a second ago is not safe to write over
                if row.kind != 'x' and not row.same(safe.get(name)):
                    now[name] = Row((*row[:7], 'torn'))
            plan = Plan(want, now, picks, exact)
            if expect is not None and plan.mark() != expect:
                raise RuntimeError('Files in the folder changed since you looked, so nothing was brought back. Look again')
            if not undo.room(root, _sizes(want, plan.write)):
                raise RuntimeError('The disk has no room for these files, so nothing was brought back')
            done, left = _put_all(hub, root, want, plan.write, plan)
            removed = 0
            for name in plan.extra:
                path = os.path.join(root, name)
                try:
                    if not _as_kept(path, now[name]):
                        raise Skip('it changed this very moment')
                    _remove(path)
                    removed += 1
                    up = os.path.dirname(path)
                    while len(up) > len(root):
                        os.rmdir(up)   # only an empty one goes
                        up = os.path.dirname(up)
                except (Skip, OSError) as e:
                    if os.path.lexists(path):
                        left[name] = _why(e)
    over = set(plan.over)
    return dict(change=sum(x in over for x in done), back=sum(x not in over for x in done), extra=removed, new=len(plan.new) - removed, cannot=len(plan.cannot) + len(left), older=sum(want[x].note == 'late' for x in done),
                left={**plan.cannot, **left}, before=kept['n'] if kept else None)


def beside(hub, root, n, picks=None):
    """Bring moment n back into a new folder next to this one: <folder>-undo-<time of the moment>. Nothing that is there is touched."""
    with undo.opened(hub) as db:
        f = undo.folder_row(db, root)
        if not f:
            raise RuntimeError('Nothing was kept of this folder yet')
        want = undo.rows_at(db, f[0], n)
        m = moment_row(db, f[0], n)
    names = sorted(x for x, r in want.items() if r.kind != 'x' and (not picks or any(x == p or x.startswith(p + '/') for p in picks)))
    if not names:
        raise RuntimeError('That moment has no such file')
    base = str(root).rstrip('/\\') + '-undo-' + time.strftime('%Y%m%d-%H%M', time.localtime(m['at']))
    if not undo.room(os.path.dirname(base), _sizes(want, names)):
        raise RuntimeError('The disk has no room for these files, so nothing was brought back')
    for more in ('', *(f'-{i}' for i in range(2, 100))):
        to = base + more
        try:
            os.mkdir(to, 0o700)   # it may hold an .env
            break
        except FileExistsError:
            continue
    else:
        raise RuntimeError('There are too many folders like it beside this one already')
    done, left = _put_all(hub, to, want, names, None)
    left.update({x: UNKEPT.get(r.note, 'was not kept') for x, r in want.items() if r.kind == 'x' and not x.endswith('/') and not picks})
    return dict(to=to, back=len(done), change=0, cannot=len(left), left=left, older=sum(want[x].note == 'late' for x in done), unsure=unsure(m))


# ---- aihub.py undo ---------------------------------------------------------------------------------------------------------------------------
def when(t):
    return time.strftime('%a %d %b %H:%M', time.localtime(t))


def who(m):
    return WHY.get(m['why'], m['why']).format(NAMES.get(m['agent'], m['agent'] or 'an agent'))


def size(n):
    return f'{n / (1 << 30):.1f} GB' if n >= 1 << 30 else f'{max(1, round(n / (1 << 20)))} MB' if n >= 1 << 20 else f'{max(1, n >> 10)} KB' if n else '0 KB'


def find_folder(hub, db, start=None):
    """The kept folder this one is, or is in: also one whose .aihub is gone with everything else, which root_at cannot find."""
    p = Path(start or os.getcwd()).expanduser()
    p = Path(os.path.realpath(p))
    for root in (p, *p.parents):
        if undo.folder_row(db, root):
            return str(root)
    if (p / '.aihub' / 'state.json').exists():
        return str(p)
    have = [os.fsdecode(r[0]) for r in db.execute('SELECT path FROM folders WHERE id IN (SELECT folder FROM moments) ORDER BY path')]
    raise RuntimeError('No moments were kept of this folder.' + (' There are some of: ' + ', '.join(shown(x) for x in have[:20]) + '. Go there, or name one: aihub.py undo --folder PATH' if have else ' One is kept when an agent starts to work in a hub folder.'))


def since_then(db, fid, now):
    """{moment: [changed since, deleted since, new since]}, in one pass over the rows."""
    ns = [r[0] for r in db.execute('SELECT n FROM moments WHERE folder=? ORDER BY n', (fid,))]
    out = {n: [0, 0, 0] for n in ns}
    had = {n: 0 for n in ns}
    from bisect import bisect_left
    for path, since, until, *row in db.execute('SELECT path,since,until,since,kind,hash,size,mode,sig,link,note FROM files WHERE folder=?', (fid,)):
        name, row = os.fsdecode(path), Row(row)
        if name.endswith('/'):
            continue
        here = now.get(name)
        same = row.same(here) or (here is not None and row.kind == here.kind == 'x')
        for n in ns[bisect_left(ns, since):bisect_left(ns, until) if until is not None else len(ns)]:
            had[n] += here is not None
            if here is None:
                out[n][1] += 1
            elif not same:
                out[n][0] += 1
    all_now = sum(not x.endswith('/') for x in now)
    for n in ns:
        out[n][2] = all_now - had[n]
    return out


def say_state(hub):
    conf = undo.settings(hub)
    if undo.sqlite3 is None:
        return 'Undo does not work here: this Python has no sqlite3.'
    if not conf['on']:
        return 'Undo is off on this computer. On again: aihub.py undo on'
    if undo.low(undo.box(hub)):
        return 'The disk is nearly full, so no moments are kept now. That goes on by itself once more than 5 GB and 5 percent are free (20 GB is always enough).'
    return f"Undo is on: this computer keeps {conf['days']:g} days and at most {conf['gb']:g} GB, for itself alone. Off: aihub.py undo off"


def cmd_list(hub, folder):
    if not undo.usable(hub) or not (undo.box(hub) / 'undo.sqlite3').exists():
        print('No moment was kept on this computer yet. One is kept when an agent starts to work in a hub folder.\n' + say_state(hub))
        return
    with undo.opened(hub) as db:
        root = find_folder(hub, db, folder)
        fid = (undo.folder_row(db, root) or (0,))[0]
        rows = [moment_row(db, fid, r[0]) for r in db.execute('SELECT n FROM moments WHERE folder=? ORDER BY n DESC', (fid,)).fetchall()]
        if not rows:
            print('No moment was kept of this folder yet.\n' + say_state(hub))
            return
        diff = since_then(db, fid, present(hub, db, fid, root))
    print(shown(root) + '\n')
    for m in rows:
        c, d, a = diff[m['n']]
        what = ', '.join(x for x in (f'{n_files(c)} changed since' if c else '', f'{d} deleted since' if d else '', f'{a} new since' if a else '') if x) or 'as it is now'
        print(f"{m['n']:>4}  {when(m['at'])}  {who(m)}: {what}" + ('' if m['state'] == 'whole' else ' (not complete)'))
    print('\nWhat differs: aihub.py undo show N    Bring back: aihub.py undo N [files]    Into a folder beside this one: aihub.py undo N --beside\n' + say_state(hub))


def cmd_show(hub, folder, n):
    with undo.opened(hub) as db:
        root = find_folder(hub, db, folder)
    m, plan = look_first(hub, root, n)
    print(f"{shown(root)}, moment {n}: {when(m['at'])}, {who(m)}\n")
    over = set(plan.over)
    for name in plan.write:
        print(('changed  ' if name in over else 'deleted  ') + shown(name) + (f' (comes back {OLDER})' if name in plan.older else ''))
    for name in plan.new:
        print('new      ' + shown(name))
    for name, why in plan.cannot.items():
        print(f'not kept {shown(name)} ({why})')
    if not plan.write and not plan.new and not plan.cannot:
        print('The folder is as it was then.')
    if unsure(m):
        print('\n' + unsure(m))


def _yes(text):
    if not (sys.stdin and sys.stdin.isatty()):
        raise RuntimeError(text + '\nNothing was changed. Say yes with --yes')
    return input(text + ' [y/N] ').strip().lower() in ('y', 'yes')


def cmd_back(hub, folder, n, picks, args):
    with undo.opened(hub) as db:
        root = find_folder(hub, db, folder)
    picks = _picked(root, picks, folder)
    if args.beside:
        got = beside(hub, root, n, picks)
        print(f"Brought {n_files(got['back'])} back into {shown(got['to'])}{_older(got['older'])}. The project's own folder was not touched." + (' ' + got['unsure'] if got['unsure'] else ''))
    else:
        m, plan = look_first(hub, root, n, picks, args.exact)
        if args.exact:
            can_be_exact(m)
        c, but = plan.counts(), ' ' + unsure(m) if unsure(m) else ''
        if picks and not plan.write and not plan.cannot and not plan.extra and not any(x == p or x.startswith(p + '/') for x in plan.want for p in picks):
            raise RuntimeError('That moment has no such file: ' + ', '.join(shown(p) for p in picks))
        if not plan.write and not plan.extra:
            print('Nothing to bring back: ' + (words(c) or 'the folder is as it was then') + '.' + but)
            for name, why in plan.cannot.items():
                print(f'  {shown(name)}: {why}')
            return
        if not args.yes and not _yes(f"{shown(root)}, as it was {when(m['at'])}: {words(c)}.{but} Your files as they are now are kept first, so this can be undone. {SAVED} Bring back?"):
            print('Nothing was changed.')
            return
        got = in_place(hub, root, n, picks, args.exact, plan.mark())
        print(said(got) + but)
        if not os.path.isfile(os.path.join(root, '.aihub', 'state.json')):
            print('The folder is not connected to its hub project any more: run aihub.py init PROJECT_ID in it, then aihub.py sync.')
    for name, why in list(got['left'].items())[:50]:
        print(f'  not {shown(name)}: {why}')


def _picked(root, picks, folder):
    """Names in the project for what was typed: seen from where the person is, as with any command."""
    out = []
    for p in picks:
        full = os.path.normpath(os.path.join(os.path.realpath(folder or os.getcwd()), p))
        if full != root and not full.startswith(root.rstrip(os.sep) + os.sep):
            raise RuntimeError(shown(p) + ' is not in this folder')
        out.append(os.path.relpath(full, root).replace(os.sep, '/'))
    return None if '.' in out else out or None


def said(got):
    did = [f"{n_files(got['change'])} back to how {'it was' if got['change'] == 1 else 'they were'}"] if got['change'] else []
    if got['back']:
        did.append(f"{n_files(got['back'])} brought back that {'was' if got['back'] == 1 else 'were'} deleted{_older(got.get('older'))}")
    if got.get('extra'):
        did.append(f"{n_files(got['extra'])} made since removed")
    text = (', '.join(did) or 'nothing had to change') + '.'
    text = text[0].upper() + text[1:]
    if got['cannot']:
        text += f" {n_files(got['cannot'])} could not be brought back."
    if got.get('before'):
        text += f" The folder as it was before is moment {got['before']}."
    return text


def switch(hub, on, days=None, gb=None):
    """Write "undo" in agent.json. Days and gigabytes that were chosen stay."""
    conf = hub.agent_config()
    was = {k: v for k, v in conf['undo'].items() if k in ('days', 'gb')} if isinstance(conf.get('undo'), dict) else {}
    was.update({k: v for k, v in (('days', days), ('gb', gb)) if v})
    if on and not was:
        conf.pop('undo', None)
    else:
        conf['undo'] = {**({} if on else {'on': False}), **was} if was else False
    hub.save(hub.AGENT_CONFIG, conf)


def main(hub, argv):
    if argv[:1] == ['finish']:   # the client's own: the rest of a keep a hook had no time for
        p = argparse.ArgumentParser(prog='aihub.py undo finish')
        p.add_argument('--folder', required=True)
        p.add_argument('--moment', type=int, required=True)
        a = p.parse_args(argv[1:])
        with contextlib.suppress(Exception):
            os.nice(10)   # a process of its own: the agent goes first
        undo.finish(hub, a.folder, a.moment)
        return
    p = argparse.ArgumentParser(prog='aihub.py undo', description='Files back as they were before an agent worked here. This computer keeps such moments by itself, for 7 days and for itself alone.',
                                epilog='aihub.py undo: the moments of this folder. undo show N: what differs. undo N [files]: bring them back in place, or only these files and folders. '
                                       'undo on, off, status: whether moments are kept. undo clear: delete all moments of this computer.')
    p.add_argument('what', nargs='?', default='list', metavar='N | show N | on | off | status | clear')
    p.add_argument('more', nargs='*', metavar='FILE')
    p.add_argument('--beside', action='store_true', help='into a new folder beside this one: nothing here is touched')
    p.add_argument('--exact', action='store_true', help='also remove files made since that moment')
    p.add_argument('--yes', '-y', action='store_true', help='do not ask')
    p.add_argument('--folder', help='another folder than this one')
    p.add_argument('--days', type=float, help='with on: how many days to keep (7)')
    p.add_argument('--gb', type=float, help='with on: how many gigabytes at most (2)')
    a = p.parse_intermixed_args(argv)
    if undo.sqlite3 is None:
        raise RuntimeError(say_state(hub))
    if a.what in ('list', 'status'):
        if a.what == 'status':
            t = told(hub)
            print(say_state(hub))
            print(f"{sum(len(f['moments']) for f in t['folders'])} moments of {len(t['folders'])} folder(s), {size(t['bytes'])}, in {undo.box(hub)}")
        else:
            cmd_list(hub, a.folder)
    elif a.what == 'show' and len(a.more) == 1 and a.more[0].isdigit():
        cmd_show(hub, a.folder, int(a.more[0]))
    elif a.what in ('on', 'off') and not a.more:
        if any(v is not None and not v > 0 for v in (a.days, a.gb)):
            raise RuntimeError('--days and --gb are numbers above 0')
        switch(hub, a.what == 'on', a.days, a.gb)
        print(say_state(hub) + ('' if a.what == 'on' else '. What was kept so far stays its days; delete it: aihub.py undo clear'))
        report_undo(hub)
    elif a.what == 'clear' and not a.more:
        if a.yes or _yes('Delete all moments kept on this computer? Your projects stay as they are.'):
            print(f'Deleted {undo.clear(hub)} moments.')
            report_undo(hub)
    elif a.what.isdigit():
        cmd_back(hub, a.folder, int(a.what), a.more, a)
    else:
        p.error('say a moment\'s number, show N, on, off, status or clear')


# ---- the hub ---------------------------------------------------------------------------------------------------------------------------------
def folder_id(root):
    """What the hub calls a folder: no path and no name in it."""
    return hashlib.sha256(b'aihub-undo-folder:' + os.fsencode(str(root))).hexdigest()[:12]


def told(hub):
    """All the hub hears of undo here. Not one name of a file or folder."""
    conf = undo.settings(hub)
    remote = True
    with contextlib.suppress(RuntimeError):
        remote = hub.agent_config().get('undo_remote') is not False
    out = dict(on=conf['on'], days=conf['days'], gb=conf['gb'], remote=remote, stopped='python' if undo.sqlite3 is None else 'disk' if conf['on'] and undo.low(undo.box(hub)) else '', bytes=0, folders=[])
    if undo.usable(hub) and (undo.box(hub) / 'undo.sqlite3').exists():
        with undo.opened(hub) as db:
            out['bytes'] = undo.total(db)
            for fid, path, project in db.execute('SELECT id,path,project FROM folders ORDER BY id').fetchall():
                ms = db.execute('SELECT n,at,seen,files,bytes,state FROM moments WHERE folder=? ORDER BY n DESC LIMIT ?', (fid, REPORT_MOMENTS)).fetchall()
                if ms and project:
                    out['folders'].append(dict(id=folder_id(os.fsdecode(path)), project=project, moments=[dict(n=m[0], at=round(m[1], 3), seen=round(m[2]), files=m[3], bytes=m[4], whole=m[5] == 'whole') for m in ms]))
        out['folders'] = sorted(out['folders'], key=lambda f: -f['moments'][0]['seen'])[:REPORT_FOLDERS]
    return out


def report(hub, force=False):
    """Tell the hub, when something changed or once a day."""
    if not hub.CONFIG.exists():
        return None
    data, mark = told(hub), hub.CONFIG.with_name('undo-told.json')
    at = hashlib.sha256((json.dumps(data, sort_keys=True) + str(hub.load(hub.CONFIG).get('url'))).encode()).hexdigest()
    last = {}
    with contextlib.suppress(OSError, ValueError):
        last = hub.load(mark)
    if not force and last.get('told') == at and 0 <= time.time() - (last.get('when') or 0) < REPORT_AGAIN:
        return None
    try:
        hub.api('undo_report', _retries=False, _timeout=20, data=data)
    except RuntimeError as e:
        if 'Unknown operation' in str(e):
            return False   # a hub before 1.266.0
        raise
    hub.save(mark, {'told': at, 'when': time.time()})
    return True


def report_undo(hub):
    """At check-in: old moments go, and the hub hears how it stands. A fault here is logged, never fatal."""
    undo.tidy(hub)
    try:
        return report(hub)
    except Exception as e:
        hub.log('Undo: ' + (str(e) or repr(e))[:200])


TICK = {'files': None, 'at': 0.0}   # what undo_tick saw last, and when it told the hub


def undo_tick(hub):
    """aihub-1.106.0: a new moment is told within about a minute, not at the next check-in ten minutes on: whoever just lost files looks for the newest one."""
    if not hub.CONFIG.exists():
        return
    seen = []
    for name in ('undo.sqlite3', 'undo.sqlite3-wal'):
        with contextlib.suppress(OSError):
            st = (undo.box(hub) / name).stat()
            seen.append((name, st.st_mtime_ns, st.st_size))
    if TICK['files'] is None:   # just started: its check-in has told it
        TICK['files'] = seen
    if seen == TICK['files'] or 0 <= time.time() - TICK['at'] < 60:
        return
    TICK.update(files=seen, at=time.time())
    try:
        report(hub)
    except Exception as e:
        hub.log('Undo: ' + (str(e) or repr(e))[:200])


def _root_of(hub, folder):
    with undo.opened(hub) as db:
        for (path,) in db.execute('SELECT path FROM folders').fetchall():
            if folder_id(os.fsdecode(path)) == folder:
                return os.fsdecode(path)
    raise RuntimeError('This computer keeps no moments of that folder any more')


def task(hub, task, conf):
    """An `undo` task: its name is the hub's id of a person's request. The answer is a sentence and a line of numbers, without a name."""
    if conf.get('undo_remote') is False:
        return 'skipped', 'This computer takes no undo requests from the hub (agent.json "undo_remote": false)'
    if undo.sqlite3 is None:
        return 'failed', 'The Python on this computer has no sqlite3, so undo does not work there'
    try:
        return 'done', _answer(hub, task)
    except hub.SyncBusy:
        why = 'Another sync is at work in that folder. Try again in a minute'
    except OSError as e:
        why = 'The computer said: ' + (os.strerror(e.errno).lower() if e.errno else 'a file could not be read or written')   # without the name it says it of
    return 'failed', why


def _answer(hub, task):
    want = hub.api('undo_request', id=str(task.get('name') or ''))
    how, got = want.get('how'), {}
    if how in ('on', 'off'):
        switch(hub, how == 'on')
        text = 'Undo is on there now' if how == 'on' else 'Undo is off there now'
    elif how == 'clear':
        n = undo.clear(hub)
        text = f"{n} moment{'' if n == 1 else 's'} deleted"
    elif how in ('count', 'beside', 'place'):
        root, n = _root_of(hub, want.get('folder')), int(want.get('moment') or 0)
        with undo.opened(hub) as db:
            m = moment_row(db, undo.folder_row(db, root)[0], n)
        if abs(m['at'] - float(want.get('at') or 0)) > 0.01:
            raise RuntimeError('That moment is not there any more')
        if how == 'count':
            m, plan = look_first(hub, root, n)
            got = dict(plan.counts(), mark=plan.mark())
            text = (words(got) or 'Nothing differs from that moment')
        elif how == 'beside':
            got = beside(hub, root, n)
            text = f"{n_files(got['back'])} brought back into a new folder beside the project's own{_older(got['older'])}. Its name ends in {got['to'][len(str(root)):]}" + (f". {n_files(got['cannot'])} could not be brought back" if got['cannot'] else '')
        else:
            if not isinstance(want.get('expect'), str) or not want['expect']:
                raise RuntimeError('Nobody said yes to what would change')
            got = in_place(hub, root, n, expect=want['expect'])
            text = said(got)
        if unsure(m):
            text = text.rstrip('.') + '. ' + unsure(m)
    else:
        raise RuntimeError('The AI Hub client there does not know that request yet: update it')
    with contextlib.suppress(Exception):
        report(hub, True)
    return text.rstrip('.') + '.\n' + json.dumps({k: v for k, v in got.items() if k in ('change', 'back', 'way', 'new', 'extra', 'cannot', 'mark', 'before')})
