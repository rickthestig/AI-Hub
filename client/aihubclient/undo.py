"""Undo on this computer (client aihub-1.98.0, hub 1.266.0; docs/undo-on-a-computer.md): before an agent works in a hub folder this computer keeps a copy
of that moment, so work that was never saved to the hub can be had back. undo_back.py brings back; this module keeps.

Where: <config folder>/undo, readable by this user only. The copies hold whatever the folder holds, .env files too, so they stay here: never sent to the
hub, never in a push (projects.py scan leaves the folder out). The hub hears projects, times, counts and sizes, and no names.

- undo.sqlite3: `files` has a row for each version of a file, from the moment `since` up to the moment `until` that has another one (NULL: still so). A
  moment is thus only what changed. `contents` are the stored files, objects/ab/<sha256>, each once.
- keep() looks at every file's size, times and number and reads only those that differ from the last look. Contents first, then one transaction: a keep
  that is killed half way leaves the older moments as they were.
- A hook waits HOOK seconds at most. The rest is done by a process of its own (finish), which takes only what did not change after the moment began: what
  did is counted as missed and stands there without a content, and the moment says that it is not complete.
- One keep at a time in a folder (a lock of the system's own, which ends with its process); a second one leaves it.
- prune(): by age and size, the rows in one transaction, then contents that no row names any more in another. Both hold the database's write lock, and so
  does the last step of a keep, which looks that what it names is there, and the moment it goes on from too: a content another moment needs cannot go.
- tidy(), at check-in: the same limits where nobody keeps anything (switched off, a nearly full disk, no agent at work).

Every function takes `hub`, the running aihub program (aihub.py client_part). A fault in here never stops an agent or a command."""
import contextlib
import errno
import hashlib
import os
import secrets
import shutil
import stat
import sys
import time
from pathlib import Path
try:
    import sqlite3
except ImportError:   # a Python built without it: no undo here, and nothing else is the worse for it
    sqlite3 = None

DAYS, GB = 7, 2
HOOK = 2.0                 # seconds a hook may wait
COMMAND = 15.0             # seconds a command that is about to write over files may
TOOL_EVERY = 120           # seconds between two looks while a turn goes on
LARGE = 20 << 20           # bytes: a larger file is only named
FREE_BYTES, FREE_SHARE, FREE_MOST = 5 << 30, 0.05, 20 << 30   # nothing is kept with less disk space free than 5 GB, nor than 5 percent of it or 20 GB, whichever is less
TIDY_EVERY = 3600          # seconds between two looks at the limits while nothing is kept
FRESH = 2                  # seconds: a file changed this shortly before it was read may change again within the clock's step, so it is read again next time
ALWAYS = frozenset(('.git', '.hg', '.svn', '.aihub', '.ssh', '.aws', '.gnupg', 'node_modules', '__pycache__', '.venv', 'venv', '.tox', '.nox', '.mypy_cache',
                    '.pytest_cache', '.ruff_cache', '.gradle', '.next', '.nuxt', '.turbo', '.parcel-cache', '.cache', '.vs'))
# Folders a tool fills, by what stands beside them: `build` in a project without a build file may be somebody's own.
JS = ('package.json',)
MADE = {'dist': (*JS, 'setup.py', 'pyproject.toml'), 'build': (*JS, 'setup.py', 'pyproject.toml', 'CMakeLists.txt', 'build.gradle', 'build.gradle.kts', 'pubspec.yaml'),
        'target': ('Cargo.toml', 'pom.xml', 'build.sbt'), 'bin': ('.csproj', '.fsproj', '.vbproj'), 'obj': ('.csproj', '.fsproj', '.vbproj')}
MARKS = ('pyvenv.cfg', 'CACHEDIR.TAG')   # a folder that says itself that it is a virtual environment or a cache
TEMP = '.aihub-undo-'
SCHEMA = '''
CREATE TABLE IF NOT EXISTS folders(id INTEGER PRIMARY KEY,path BLOB NOT NULL UNIQUE,project TEXT NOT NULL DEFAULT '',n INTEGER NOT NULL DEFAULT 0,took REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS moments(folder INTEGER NOT NULL,n INTEGER NOT NULL,at REAL NOT NULL,seen REAL NOT NULL,agent TEXT NOT NULL,why TEXT NOT NULL,state TEXT NOT NULL,
 files INTEGER NOT NULL DEFAULT 0,bytes INTEGER NOT NULL DEFAULT 0,missed INTEGER NOT NULL DEFAULT 0,unkept INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(folder,n));
CREATE TABLE IF NOT EXISTS files(folder INTEGER NOT NULL,path BLOB NOT NULL,since INTEGER NOT NULL,until INTEGER,kind TEXT NOT NULL,hash TEXT NOT NULL,size INTEGER NOT NULL,
 mode INTEGER NOT NULL,sig TEXT NOT NULL,link BLOB NOT NULL,note TEXT NOT NULL,PRIMARY KEY(folder,path,since));
CREATE UNIQUE INDEX IF NOT EXISTS files_now ON files(folder,path) WHERE until IS NULL;
CREATE INDEX IF NOT EXISTS files_until ON files(folder,until) WHERE until IS NOT NULL;
CREATE INDEX IF NOT EXISTS files_hash ON files(hash);
CREATE TABLE IF NOT EXISTS contents(hash TEXT PRIMARY KEY,size INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS dead(hash TEXT PRIMARY KEY);
PRAGMA user_version=1;
'''


class Late(Exception):
    """The time a keep may take is over."""


class Row(tuple):
    """What a file was: (since, kind, hash, size, mode, sig, link, note). kind: f a file, l a link, x a file that is only named (note says why)."""
    __slots__ = ()
    since, kind, hash, size, mode, sig, link, note = (property(lambda self, i=i: self[i]) for i in range(8))

    def same(self, other):
        """Whether both would be the same on disk. A file that was only named is never known to be."""
        return other is not None and self.kind == other.kind and (
            self.link == other.link if self.kind == 'l' else self.kind == 'f' and (self.hash, self.mode) == (other.hash, other.mode))


# ---- settings and place ------------------------------------------------------------------------------------------------------------------------
def settings(hub):
    """{on, days, gb} from agent.json "undo": false, or {"days": 7, "gb": 2}. On as installed. An agent.json nobody can read may say false: off."""
    out = dict(on=True, days=DAYS, gb=GB)
    try:
        conf = hub.agent_config().get('undo')
    except RuntimeError:
        return dict(out, on=False)
    if conf is False:
        out['on'] = False
    if isinstance(conf, dict):
        out['on'] = conf.get('on') is not False
        for k, most in (('days', 365), ('gb', 10000)):
            v = conf.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v <= most:
                out[k] = v
    return out


def box(hub):
    return Path(os.path.abspath(hub.CONFIG)).with_name('undo')


def usable(hub):
    """Only on a computer that is set up, and with a Python that has sqlite3."""
    return sqlite3 is not None and hub.CONFIG.exists()


def low(place):
    """Whether the disk is too full to keep anything."""
    try:
        d = shutil.disk_usage(place if os.path.isdir(place) else place.parent)
    except OSError:
        return True
    return d.free < max(FREE_BYTES, min(d.total * FREE_SHARE, FREE_MOST))


def room(place, extra):
    """Whether `extra` more bytes leave some of the disk free."""
    try:
        return shutil.disk_usage(place).free >= extra + (64 << 20)
    except OSError:
        return False


def _folder_for_us(p):
    p.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != 'nt' and p.stat().st_mode & 0o077:
        p.chmod(0o700)


def connect(hub, wait=5.0):
    """The database, made on first use. A damaged one is put aside: what it knew is lost, what comes from now on is kept."""
    place = box(hub)
    _folder_for_us(place)
    _folder_for_us(place / 'objects')
    path = place / 'undo.sqlite3'
    for again in (False, True):
        if not path.exists():
            with contextlib.suppress(FileExistsError):
                os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
            with contextlib.suppress(OSError):   # says to a backup program that this is no place to look for work
                (place / 'CACHEDIR.TAG').write_text('Signature: 8a477f597d28d172789f06886806bc55\n# Undo copies of the AI Hub client: this computer only, a few days\n', encoding='utf-8')
        if not (place / '.gitignore').exists():   # a client before aihub-1.98.0 (update --rollback) knows nothing of this folder, but leaves out what a .gitignore names
            with contextlib.suppress(OSError):
                fd = os.open(place / '.gitignore', os.O_WRONLY | os.O_CREAT, 0o600)
                with os.fdopen(fd, 'w', encoding='utf-8') as f:
                    f.write('*\n')
        db = sqlite3.connect(path, timeout=wait, isolation_level=None)
        try:
            version = db.execute('PRAGMA user_version').fetchone()[0]
            if version > 1:
                raise RuntimeError('The undo copies here were made by a newer AI Hub client')
            if not version:
                db.executescript(SCHEMA)
            db.execute('PRAGMA synchronous=NORMAL')
            return db
        except sqlite3.DatabaseError as e:
            db.close()
            if again or not put_aside(hub, e):
                raise
        except BaseException:
            db.close()
            raise


def put_aside(hub, e):
    """Whether this fault says that the database itself is damaged (not busy, no space or no rights): it is put aside then, and keeping starts anew."""
    if sqlite3 is None or not isinstance(e, sqlite3.DatabaseError) or not ('malformed' in str(e) or 'not a database' in str(e)):
        return False
    path = box(hub) / 'undo.sqlite3'
    with contextlib.suppress(OSError):
        os.replace(path, path.with_name('undo.sqlite3.damaged'))
        path.with_name('undo.sqlite3-journal').unlink(missing_ok=True)
        hub.log('Undo: the list of kept moments was damaged and is set aside; keeping starts anew')
    return True


@contextlib.contextmanager
def opened(hub, wait=5.0):
    db = connect(hub, wait)
    try:
        yield db
    finally:
        db.close()


@contextlib.contextmanager
def writing(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        yield db
        db.execute('COMMIT')
    except BaseException:
        with contextlib.suppress(sqlite3.Error):
            db.execute('ROLLBACK')
        raise


def _lock_path(hub, root):
    return box(hub) / 'locks' / (hashlib.sha256(os.fsencode(str(root))).hexdigest()[:24] + '.lock')


@contextlib.contextmanager
def locked(hub, root, wait=0.0):
    """True inside while this process has the folder to itself, False when another one does. The system lets go of it when the process ends."""
    path = _lock_path(hub, root)
    _folder_for_us(box(hub))
    _folder_for_us(path.parent)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    got, until = False, time.monotonic() + wait
    try:
        while True:
            try:
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                got = True
                break
            except OSError:
                if time.monotonic() >= until:
                    break
                time.sleep(0.1)
        yield got
    finally:
        if got and os.name == 'nt':
            with contextlib.suppress(OSError):
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        os.close(fd)


# ---- looking at a folder -----------------------------------------------------------------------------------------------------------------------
def inside(hub, root):
    """This client's own folder as a name in the project, when somebody enrolled a folder above it (a whole home folder): never kept, never brought back."""
    out = set()
    for p in (box(hub), hub.CONFIG.parent):
        with contextlib.suppress(OSError, ValueError):
            name = Path(os.path.realpath(p)).relative_to(root).as_posix()
            if name != '.':
                out.add(name)
    return out


def _left_out(name, beside):
    lo = name.lower()
    if lo in ALWAYS:
        return True
    signs = MADE.get(lo)
    return bool(signs) and any(b == s or s[0] == '.' and b.endswith(s) for s in signs for b in beside)


def walk(root, skip, late=None):
    """(name, what, its stat) of everything in the folder that counts: what is 'file', 'link', 'unread' (a folder's name then ends in a /) or 'away' (a file
    that is only in somebody's cloud). Links are never followed."""
    stack, n = [''], 0
    while stack:
        here = stack.pop()
        try:
            with os.scandir(os.path.join(root, here) if here else root) as it:
                entries = list(it)
        except OSError as e:
            if not here:
                raise
            if not isinstance(e, (FileNotFoundError, NotADirectoryError)):
                yield here + '/', 'unread', None
            continue
        beside = {e.name for e in entries}
        if here and any(m in beside for m in MARKS):
            continue
        for e in entries:
            n += 1
            if late and not n % 64:
                late()
            name = here + '/' + e.name if here else e.name
            if e.name == '.git' or e.name.startswith(TEMP) or name in skip:
                continue
            try:
                if e.is_symlink():
                    yield name, 'link', e.stat(follow_symlinks=False)
                elif e.is_dir(follow_symlinks=False):
                    if os.name == 'nt' and e.stat(follow_symlinks=False).st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT:
                        continue   # a junction leads out of the folder as a link does
                    if not _left_out(e.name, beside):
                        stack.append(name)
                elif e.is_file(follow_symlinks=False):
                    st = e.stat(follow_symlinks=False)
                    yield name, 'away' if getattr(st, 'st_file_attributes', 0) & 0x400000 else 'file', st   # FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS
            except FileNotFoundError:
                continue
            except OSError:
                yield name, 'unread', None


def sig(st):
    """What tells without reading that a file is the one from last time."""
    return f'{st.st_size}:{st.st_mtime_ns}:{st.st_ctime_ns}:{0 if os.name == "nt" else st.st_ino}'


def touched(st):
    """When a file last changed, as well as the disk knows. On Windows st_ctime is when it was made."""
    return st.st_mtime if os.name == 'nt' else max(st.st_mtime, st.st_ctime)


def read(path):
    """(bytes or None when it is too large, whole): whole is False for a file that changed while it was read, twice in a row."""
    for again in (False, True):
        fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0))
        with os.fdopen(fd, 'rb') as f:
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode):
                raise OSError(errno.EINVAL, 'not a file')
            if before.st_size > LARGE:
                return None, True
            data = f.read(LARGE + 1)
            after = os.fstat(fd)
        if len(data) > LARGE:
            return None, True
        if len(data) == after.st_size and (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns):
            return data, True
    return data, False


def object_path(place, h):
    return place / 'objects' / h[:2] / h


def put(place, h, data):
    """Store a content, once. Whole or not at all under its name."""
    path = object_path(place, h)
    try:
        if path.stat().st_size == len(data):
            return
    except OSError:
        pass
    path.parent.mkdir(mode=0o700, exist_ok=True)
    part = place / 'objects' / f'part-{os.getpid()}-{secrets.token_hex(6)}'
    try:
        fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
        os.replace(part, path)
    except BaseException:
        with contextlib.suppress(OSError):
            part.unlink()
        raise


class Look:
    """One look at a folder against its last rows. changes: {name: its new Row, or None when it is gone}. sigs: files that are the same although their times
    differ. present: everything as it is now."""

    def __init__(self, hub, root, rows, conf, store=True, deadline=None, after=None, floor=True):
        self.root, self.rows, self.store, self.deadline, self.after, self.floor = str(root), rows, store, deadline, after, floor
        self.place, self.skip = box(hub), inside(hub, root)
        self.most = conf['gb'] * (1 << 30) - sum(r.size for r in rows.values() if r.kind == 'f')   # a folder larger than the limit is kept up to it, and not written anew each time
        self.changes, self.sigs, self.present, self.seen, self.shut = {}, {}, {}, set(), []
        self.files = self.bytes = self.missed = self.unkept = self.stored = self.written = self.looked = 0
        self.full = self.done = False
        self.reading, self.moment = 0.0, 0   # moment: the one that is being finished
        self.base = None   # the newest moment when `rows` were read: they stand as long as it does

    def late(self):
        if self.deadline is not None and time.monotonic() > self.deadline:
            raise Late()

    def run(self, first=()):
        try:
            for name in first:   # what is about to be written over
                self.one(name)
            for name, what, st in walk(self.root, self.skip, self.late):
                if name not in self.seen:
                    self.take(name, what, st)
            self.gone()
            self.done = True
        except Late:
            pass
        return self

    def one(self, name):
        """A single name, by itself, if it is a file or a link in the folder and not behind a link."""
        parts = name.split('/')
        if name in self.seen or any('/'.join(parts[:i]) in self.skip for i in range(1, len(parts) + 1)):
            return
        try:
            for i in range(1, len(parts)):
                if not stat.S_ISDIR(os.lstat(os.path.join(self.root, *parts[:i])).st_mode):
                    return
            st = os.lstat(os.path.join(self.root, name))
        except (OSError, ValueError):
            return
        if stat.S_ISLNK(st.st_mode) or stat.S_ISREG(st.st_mode):
            self.take(name, 'link' if stat.S_ISLNK(st.st_mode) else 'file', st)

    def take(self, name, what, st):
        old, path = self.rows.get(name), os.path.join(self.root, name)
        self.seen.add(name)
        if what == 'unread':
            if name.endswith('/'):
                self.shut.append(name)
            return self.named(name, old, 0, 'unread')
        if self.after is not None and touched(st) > self.after:   # it changed after the moment began: what it was then cannot be had any more
            self.files += 1
            if old is not None and old.since == self.moment:   # kept in the first half
                self.present[name] = old
                return
            self.missed += 1   # what an earlier moment had is not what it was: it may have been edited since
            self.changes[name] = self.present[name] = Row((0, 'x', '', st.st_size, 0, '', b'', 'late'))
            return
        if what == 'link':
            try:
                target = os.fsencode(os.readlink(path))
            except OSError:
                return
            self.files += 1
            return self.found(name, old, Row((0, 'l', '', 0, 0o777, '', target, '')))
        self.files += 1
        self.bytes += st.st_size
        now = sig(st)
        if old is not None and old.sig and old.sig == now and old.note != 'room':
            self.unkept += old.kind == 'x'
            self.present[name] = old
            return
        if what == 'away' or st.st_size > LARGE:
            return self.named(name, old, st.st_size, 'away' if what == 'away' else 'large', now)
        was = old.size if old is not None and old.kind == 'f' else 0   # what this content takes the place of
        if self.store and old is not None and old.note == 'room' and not self.space(st.st_size):
            return self.named(name, old, st.st_size, 'room')   # still none: not read again for that
        self.late()
        began = time.monotonic()
        try:
            try:
                data, whole = read(path)
            except FileNotFoundError:   # gone since it was listed: the next look says so
                self.missed += 1
                return
            except OSError:
                return self.named(name, old, st.st_size, 'unread')
            if data is None:
                return self.named(name, old, st.st_size, 'large')
            h = hashlib.sha256(data).hexdigest()
            fresh = not whole or st.st_mtime > time.time() - FRESH   # read again next time, whatever its times say
            new = Row((0, 'f', h, len(data), stat.S_IMODE(st.st_mode) & 0o777, '' if fresh else now, b'', '' if whole else 'torn'))
            if self.store and not (old is not None and old.kind == 'f' and old.hash == h):
                if not self.space(len(data) - was):
                    return self.named(name, old, st.st_size, 'room')
                put(self.place, h, data)
                self.stored += len(data) - was
                self.written += len(data)
            self.missed += not whole
        finally:
            self.reading += time.monotonic() - began
        self.found(name, old, new)

    def space(self, more):
        """Whether one more file may be stored: not over the most this computer keeps in one go, nor on a disk that ran nearly full meanwhile."""
        if self.full or self.stored + more > self.most:
            return False
        if self.written - self.looked > (64 << 20):
            self.looked = self.written
            if self.floor and low(self.place):
                self.full = True
                return False
        return True

    def named(self, name, old, size, why, now=''):
        """A file (or a folder nobody can look into) that is not kept, only its name."""
        self.unkept += 1
        if why == 'unread' and old is not None and old.kind == 'f':
            self.missed += 1   # what it was the last time stays known, and may no longer be true
            self.present[name] = Row((0, 'x', '', size, 0, now, b'', why))
            return
        new = Row((0, 'x', '', size, 0, now, b'', why))
        self.present[name] = new
        if old is not None and old.kind == 'x' and old.note == why:
            if old.sig != now:
                self.sigs[name] = new
        else:
            self.changes[name] = new

    def found(self, name, old, new):
        self.present[name] = new
        if old is not None and old.same(new) and old.note == new.note:
            if old.sig != new.sig:
                self.sigs[name] = new
        else:
            self.changes[name] = new

    def gone(self):
        for name, old in self.rows.items():
            if name in self.seen or name in self.changes:
                continue
            if any(name.startswith(s) for s in self.shut):
                self.present[name] = Row((*old[:7], 'unread'))
                continue
            if self.after is not None and self._emptied(name):   # nothing stands there now, so its last version may come back, and says what it is
                self.missed += old.since != self.moment
                if old.since != self.moment and old.kind != 'x':
                    old = self.changes[name] = Row((*old[:5], '', old.link, 'late'))
                self.present[name] = old
                continue
            self.changes[name] = None

    def _emptied(self, name):
        """In the second half of a keep: whether a file may have been deleted only after the moment began (its folder changed since)."""
        up = os.path.dirname(os.path.join(self.root, name.rstrip('/')))
        while len(up) >= len(self.root):
            try:
                return touched(os.lstat(up)) > self.after
            except OSError:
                up = os.path.dirname(up)
        return True


# ---- keeping -----------------------------------------------------------------------------------------------------------------------------------
def _db_name(name):
    return os.fsencode(name)


def rows_now(db, fid):
    return {os.fsdecode(r[0]): Row(r[1:]) for r in
            db.execute('SELECT path,since,kind,hash,size,mode,sig,link,note FROM files WHERE folder=? AND until IS NULL', (fid,))}


def rows_at(db, fid, n):
    """{name: Row} of the folder at moment n."""
    return {os.fsdecode(r[0]): Row(r[1:]) for r in
            db.execute('SELECT path,since,kind,hash,size,mode,sig,link,note FROM files WHERE folder=? AND since<=? AND (until IS NULL OR until>?)', (fid, n, n))}


def folder_row(db, root, project='', make=False):
    """(id, last number, seconds a look takes) of a folder, or None."""
    path = os.fsencode(str(root))
    r = db.execute('SELECT id,n,took,project FROM folders WHERE path=?', (path,)).fetchone()
    if not r and make:
        with writing(db):
            db.execute('INSERT OR IGNORE INTO folders(path,project) VALUES(?,?)', (path, project))
        r = db.execute('SELECT id,n,took,project FROM folders WHERE path=?', (path,)).fetchone()
    if r and project and r[3] != project:
        with writing(db):
            db.execute('UPDATE folders SET project=? WHERE id=?', (project, r[0]))
    return r and r[:3]


def _stands(db, fid, look):
    """Inside a transaction: whether the rows this look went on from are there still. They go when their moment does: another folder's keep makes room, or
    a person deletes all moments."""
    return look.base is None or bool(db.execute('SELECT 1 FROM moments WHERE folder=? AND n=?', (fid, look.base)).fetchone())


def _write(db, place, fid, n, look, **moment):
    """The last step of a keep, in one transaction: the rows, and the moment itself (moment: its columns). `seen` alone when nothing changed."""
    missed = look.missed
    with writing(db):
        stands = _stands(db, fid, look)
        if look.moment and not stands:
            return ''   # the moment that was being finished is deleted: it stays so
        rows = look.changes if stands else look.present   # all of it: a list of what changed says nothing by itself
        for name, new in rows.items():
            path = _db_name(name)
            if new is not None and new.kind == 'f':
                if not object_path(place, new.hash).exists() and not _again(look, place, name, new):
                    missed += 1
                    continue
                db.execute('INSERT OR IGNORE INTO contents(hash,size) VALUES(?,?)', (new.hash, new.size))
                db.execute('DELETE FROM dead WHERE hash=?', (new.hash,))
            db.execute('DELETE FROM files WHERE folder=? AND path=? AND since=?', (fid, path, n))
            db.execute('UPDATE files SET until=? WHERE folder=? AND path=? AND until IS NULL', (n, fid, path))
            if new is not None:
                db.execute('INSERT INTO files(folder,path,since,until,kind,hash,size,mode,sig,link,note) VALUES(?,?,?,NULL,?,?,?,?,?,?,?)', (fid, path, n, *new[1:]))
        db.executemany('UPDATE files SET sig=?,size=? WHERE folder=? AND path=? AND until IS NULL', [(r.sig, r.size, fid, _db_name(name)) for name, r in look.sigs.items()])
        state = 'going' if not look.done else 'part' if missed else 'whole'
        db.execute('''INSERT INTO moments(folder,n,at,seen,agent,why,state,files,bytes,missed,unkept) VALUES(?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(folder,n) DO UPDATE SET state=excluded.state,files=excluded.files,bytes=excluded.bytes,missed=excluded.missed,unkept=excluded.unkept''',
                   (fid, n, moment['at'], moment['at'], moment['agent'], moment['why'], state, look.files, look.bytes, missed, look.unkept))
        db.execute('UPDATE folders SET n=? WHERE id=?', (n, fid))
    return state


def _again(look, place, name, new):
    """A content that was there when it was looked at, and that another folder's tidying took away since: stored once more, if the file is still so. While
    this transaction is open nobody tidies."""
    with contextlib.suppress(OSError):
        data, _ = read(os.path.join(look.root, name))
        if data is not None and hashlib.sha256(data).hexdigest() == new.hash:
            put(place, new.hash, data)
            return True
    return False


def _still(db, fid, n, at, look, going=0):
    """Nothing changed since the last moment: it is still so, and a moment begun for nothing (going) goes. False when that last moment went meanwhile."""
    with writing(db):
        if not _stands(db, fid, look):
            return False
        db.executemany('UPDATE files SET sig=?,size=? WHERE folder=? AND path=? AND until IS NULL', [(r.sig, r.size, fid, _db_name(name)) for name, r in look.sigs.items()])
        db.execute('UPDATE moments SET seen=? WHERE folder=? AND n=?', (at, fid, n))
        if going:
            db.execute('DELETE FROM moments WHERE folder=? AND n=?', (fid, going))
            db.execute('UPDATE folders SET n=? WHERE id=?', (going - 1, fid))
    return True


def keep(hub, root, agent='', why='prompt', budget=HOOK, first=(), force=False, held=False, stay=()):
    """Keep the folder as it is now. Returns {n, state, same} (same: nothing had changed since moment n), or None where nothing is kept: switched off, a
    nearly full disk, another keep at work. budget: seconds, None for as long as it takes. first: names to take before all others. force: a person brings
    something back, so the present is kept whatever the settings say, while there is space at all; held: under a lock() that is held already; stay: (folder,
    moment) pairs that making room must leave."""
    began, at = time.monotonic(), time.time()
    if not usable(hub):
        return None
    conf = settings(hub)
    if not (conf['on'] or force):
        return None
    root = str(root)
    wait = 0.0 if not first else budget / 2 if budget else 60.0   # these are about to be written over: the keep at work now may have looked at them before their last change
    with contextlib.nullcontext(True) if held else locked(hub, root, wait) as mine:
        if not mine:
            return None
        with contextlib.suppress(OSError):
            os.utime(_lock_path(hub, root))   # when this folder was last looked at (soon())
        if not force and low(box(hub)):
            return None
        with opened(hub, 1.0 if budget else 20.0) as db:
            project = ''
            with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
                project = str(hub.load(Path(root) / '.aihub' / 'state.json')['project'])
            fid, last, took = folder_row(db, root, project, True)
            prior = db.execute('SELECT n FROM moments WHERE folder=? ORDER BY n DESC LIMIT 1', (fid,)).fetchone()
            tell = dict(at=at, agent=str(agent)[:64], why=str(why)[:40])
            if budget and took > budget * 0.7 and not first:   # a very large folder: all of it beside the agent
                look = Look(hub, root, {}, conf)
                _write(db, box(hub), fid, last + 1, look, **tell)
                _spawn(hub, root, last + 1)
                return dict(n=last + 1, state='going', same=False)
            look = Look(hub, root, rows_now(db, fid), conf, deadline=began + budget * 0.75 if budget else None, floor=not force)   # the rest of the time is for writing it down
            look.base = prior and prior[0]
            look.run(first)
            if look.done:
                spent = time.monotonic() - began - look.reading
                if abs(spent - took) > 0.2:
                    with writing(db):
                        db.execute('UPDATE folders SET took=? WHERE id=?', (spent, fid))
            if look.done and not look.changes and not prior and not look.files:
                return None   # an empty folder
            if look.done and not look.changes and prior and _still(db, fid, prior[0], at, look):
                n, state, same = prior[0], 'whole' if not look.missed else 'part', True
            else:
                n, same = last + 1, False
                state = _write(db, box(hub), fid, n, look, **tell)
                if state == 'going':
                    _spawn(hub, root, n)
            prune(hub, db, conf, [(fid, n), *stay], began + budget if budget else None)
            return dict(n=n, state=state, same=same)


def _spawn(hub, root, n):
    """The rest, in a process of its own that outlives the hook. One that cannot start leaves the moment not complete."""
    with contextlib.suppress(Exception):
        hub.receiver_spawn(hub.receiver_argv('undo', 'finish', '--folder', str(root), '--moment', str(n)))


def finish(hub, root, n):
    """The second half of keep() for a folder it had no time for. Files that changed after the moment began are not taken for what they were."""
    if not usable(hub):
        return None
    with locked(hub, root, 60) as mine:
        if not mine:
            return None
        with opened(hub, 30) as db:
            conf, f = settings(hub), folder_row(db, root)
            m = f and db.execute("SELECT at,agent,why FROM moments WHERE folder=? AND n=? AND state='going'", (f[0], n)).fetchone()
            if not m or f[1] != n:
                return None   # a newer moment has gone over it
            fid, began = f[0], time.monotonic()
            look = Look(hub, root, rows_now(db, fid), conf, after=m[0])
            look.moment = n
            look.run()
            new = look.changes or db.execute('SELECT 1 FROM files WHERE folder=? AND (since=? OR until=?) LIMIT 1', (fid, n, n)).fetchone()
            look.base = db.execute('SELECT max(n) FROM moments WHERE folder=? AND n<?', (fid, n)).fetchone()[0]
            if not new and look.base and not look.missed and _still(db, fid, look.base, m[0], look, n):
                n, state = look.base, 'whole'
            else:
                look.base = n
                state = _write(db, box(hub), fid, n, look, at=m[0], agent=m[1], why=m[2])
                if not state:
                    return None
            with writing(db):
                db.execute('UPDATE folders SET took=? WHERE id=?', (max(0.0, time.monotonic() - began - look.reading), fid))
            prune(hub, db, conf, [(fid, n)])
            sweep(hub, db)
            return dict(n=n, state=state)


# ---- where the client calls it ----------------------------------------------------------------------------------------------------------------
def soon(hub, root):
    """While a turn goes on: whether this folder was looked at within TOOL_EVERY seconds. A clock set back does not count as within."""
    try:
        return 0 <= time.time() - _lock_path(hub, root).stat().st_mtime < TOOL_EVERY
    except OSError:
        return False


def quietly(hub, root, agent='', why='prompt', budget=HOOK, first=()):
    """keep(), for a hook or a command that goes on whatever happens here."""
    try:
        if why == 'tool' and soon(hub, root):
            return None
        return keep(hub, root, agent, why, budget, first)
    except Exception as e:
        put_aside(hub, e)
        with contextlib.suppress(Exception):
            hub.log('Undo: this moment was not kept: ' + (str(e) or repr(e))[:200])
        return None


# ---- making room ------------------------------------------------------------------------------------------------------------------------------
def total(db):
    return db.execute('SELECT COALESCE(sum(size),0) FROM contents WHERE hash NOT IN (SELECT hash FROM dead)').fetchone()[0]


def _forget(db, fid, n):
    """Inside a transaction: the oldest moment of a folder goes, with the versions only it had."""
    db.execute('DELETE FROM moments WHERE folder=? AND n=?', (fid, n))
    left = db.execute('SELECT min(n) FROM moments WHERE folder=?', (fid,)).fetchone()[0]
    where, args = ('folder=?', (fid,)) if left is None else ('folder=? AND until IS NOT NULL AND until<=?', (fid, left))
    hashes = [r[0] for r in db.execute(f"SELECT DISTINCT hash FROM files WHERE {where} AND kind='f'", args)]
    db.execute(f'DELETE FROM files WHERE {where}', args)
    db.executemany('INSERT OR IGNORE INTO dead(hash) SELECT ? WHERE NOT EXISTS(SELECT 1 FROM files WHERE hash=?)', [(h, h) for h in hashes])


def _bury(hub, db, deadline=None):
    """Delete the contents that nothing names any more. Killed half way, the rest goes the next time."""
    place = box(hub)
    while deadline is None or time.monotonic() < deadline:
        with writing(db):
            some = [r[0] for r in db.execute('SELECT hash FROM dead LIMIT 200')]
            for h in some:
                if not db.execute('SELECT 1 FROM files WHERE hash=? LIMIT 1', (h,)).fetchone():
                    with contextlib.suppress(FileNotFoundError):
                        object_path(place, h).unlink()
                    db.execute('DELETE FROM contents WHERE hash=?', (h,))
                db.execute('DELETE FROM dead WHERE hash=?', (h,))
        if len(some) < 200:
            return


def prune(hub, db, conf, stay=(), deadline=None):
    """Let go of moments older than conf['days'], then of the oldest while they take more than conf['gb']: every folder's newest one last. stay: the
    (folder, moment) pairs that are needed now."""
    now = time.time()
    with writing(db):
        db.execute('UPDATE moments SET seen=? WHERE seen>?', (now, now + 3600))   # kept while the clock was ahead: their days count from now
        for fid, n in db.execute('SELECT folder,n FROM moments WHERE seen<? ORDER BY folder,n', (now - conf['days'] * 86400,)).fetchall():
            if (fid, n) not in stay and n == db.execute('SELECT min(n) FROM moments WHERE folder=?', (fid,)).fetchone()[0]:
                _forget(db, fid, n)
        while total(db) > conf['gb'] * (1 << 30) and (deadline is None or time.monotonic() < deadline):
            old = [r for r in db.execute('SELECT folder,min(n),at,count(*) FROM moments GROUP BY folder').fetchall() if (r[0], r[1]) not in stay]
            if not old:
                break
            fid, n, _, _ = min(old, key=lambda r: (r[3] == 1, r[2]))
            _forget(db, fid, n)
    _bury(hub, db, deadline)


def _due(hub, what, every):
    """Whether this was last done `every` seconds ago or longer. It counts as done from now on."""
    mark = box(hub) / 'locks' / what
    with contextlib.suppress(OSError):
        if 0 <= time.time() - mark.stat().st_mtime < every:
            return False
    with contextlib.suppress(OSError):
        _folder_for_us(mark.parent)
        mark.touch(0o600)
    return True


def tidy(hub):
    """At check-in, whatever the settings and the disk say: the limits hold also where nobody keeps anything any more. A fault is logged, never raised."""
    try:
        if not usable(hub) or not box(hub).exists() or not _due(hub, 'tidied', TIDY_EVERY):
            return
        hub.agent_config()   # one nobody can read may say more days than are installed: nothing goes then
        with opened(hub) as db:
            for (path,) in db.execute('SELECT path FROM folders WHERE id IN (SELECT folder FROM moments)').fetchall():
                with locked(hub, os.fsdecode(path)) as free:
                    if not free:   # somebody keeps or brings back there, and may need the oldest: the next time
                        return
            prune(hub, db, settings(hub))
            sweep(hub, db)
    except Exception as e:
        put_aside(hub, e)
        with contextlib.suppress(Exception):
            hub.log('Undo: old moments were not deleted: ' + (str(e) or repr(e))[:200])


def sweep(hub, db):
    """Once a day: files a killed keep left behind, which no list names."""
    place = box(hub) / 'objects'
    if not _due(hub, 'swept', 86400):
        return
    before = time.time() - 86400
    for sub in list(place.iterdir()):
        for p in [sub] if sub.is_file() else list(sub.iterdir()):
            with contextlib.suppress(OSError):
                if p.stat().st_mtime < before:
                    with writing(db):   # no keep can be between its look and its last step now
                        if not db.execute('SELECT 1 FROM contents WHERE hash=?', (p.name,)).fetchone():
                            p.unlink()


def clear(hub):
    """Everything kept here goes, also what no list names. Returns how many moments there were."""
    if not usable(hub) or not box(hub).exists():
        return 0
    with opened(hub, 30) as db:
        n = db.execute('SELECT count(*) FROM moments').fetchone()[0]
        with writing(db):
            for t in ('moments', 'files'):
                db.execute(f'DELETE FROM {t}')
            db.execute('INSERT OR IGNORE INTO dead(hash) SELECT hash FROM contents')
        _bury(hub, db)
        with writing(db):   # what a keep at work stored a moment ago goes too: its last step looks, and stores it again (_again)
            named = {r[0] for r in db.execute('SELECT hash FROM contents')}
            for sub in list((box(hub) / 'objects').iterdir()):
                for p in [sub] if sub.is_file() else list(sub.iterdir()):
                    with contextlib.suppress(OSError):
                        if p.name not in named and (p != sub or p.stat().st_mtime < time.time() - 60):   # a file right in here is one that is being written
                            p.unlink()
        with contextlib.suppress(sqlite3.Error):
            db.execute('VACUUM')   # the names go from the file too
    with contextlib.suppress(OSError):
        (box(hub) / 'undo.sqlite3.damaged').unlink()
    return n
