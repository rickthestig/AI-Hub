"""Not saved yet (client aihub-1.99.0, hub 1.277.0; docs/not-saved-yet.md): how many files in the project folders here a save would still send.

Work an agent saves at the end of its turn is on the hub. What is changed by hand, or left by a save that did not work, is only here, and nobody sees it
from another computer. So the receiver looks at the folders this computer knows and tells the hub counts and times: never a file's name, and of the folder
only its last name.

- A look is the scan of `push` (projects.py scan and folder_plan) through a stand-in for the program (_Eyes) that reads only files whose size or times differ
  from the last look (.aihub/looked.json, which never leaves this computer) and stops after BUDGET seconds. So what counts is what a save would send: a
  file that .gitignore or .aihubignore leaves out does not. git gets GIT_WAIT seconds for its list. A look that had no time for everything says so and goes on from there the next time.
- When: a folder's save, pull or end of a turn changed one of WATCHED; else every EVERY seconds. Never while a save or sync is at work there.
- `since` is when a file was first seen changed, not before the last look or the last save. It travels as an age, so a clock that is wrong does not matter.
- agent.json "report_unsaved": false: nothing is looked at, and the hub forgets what it had. The hub can switch it off too.
- Save it now (task): a person's press in the portal becomes a `save_here` task. It is the save at the end of a turn (push_merging) with its checks, never by
  force, and not while an agent is in the middle of a turn unless the person said so. agent.json "remote_save": false refuses it.

Every function takes `hub`, the running aihub program. A fault in here never stops the receiver."""
import contextlib
import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path

from . import projects, save_problems, undo

BUDGET = 2.0            # seconds one round of looks may take
GIT_WAIT = 5.0          # seconds git may take to list a folder's files (a slow or a network disk): the receiver waits for it
EVERY = 1800            # seconds between two looks at a folder where nothing happened
SOON = 120              # seconds until a look that had no time for everything goes on
AGAIN = 86400           # seconds after which the hub is told the same once more
OFF_ASK = 600           # seconds between two questions while the hub wants no counts
OLD_HUB = 3600          # seconds a hub that does not know this is left alone
LARGE = 256 << 20       # bytes: a larger file that changed is not read
FOLDERS = 60
WATCHED = ('state.json', 'agent-status.json', save_problems.FILE)
LOOKED = 'looked.json'
MESSAGE = 'Saved from the portal'
_STATE = {}             # what this receiver knows between its rounds: {path: {seen, next, row}}, and 'ask': when the hub may be asked again


class Late(Exception):
    """The time for looking is over."""


class _Eyes:
    """`hub` for projects.scan and folder_plan: the same rules, with files read only where they changed, a deadline, and nothing written into the program."""
    MAX_FILES = 10 ** 9

    def __init__(self, hub, root, known, deadline):
        self._hub, self._cut, self.known, self.deadline = hub, len(os.path.join(str(root), '')), known, deadline   # a drive's top ends in its slash already
        self.SAVE_LEFT_OUT, self.files, self.seen, self.part = {}, {}, {}, False

    def __getattr__(self, name):
        return getattr(self._hub, name)

    @property
    def GIT_WAIT(self):
        return GIT_WAIT

    def late(self):
        if time.monotonic() > self.deadline:
            raise Late()

    @property
    def SKIP(self):   # asked for each folder and each name: the place where a walk through a very large folder can stop
        self.late()
        return self._hub.SKIP

    def safe_name(self, name):
        return projects.safe_name(self, name)

    def local_path(self, root, name):   # scan has looked for links on the way already, and nothing is written here
        return root / name

    def log(self, *_):
        pass

    def sha256_file(self, path):
        st = os.stat(path)
        now, name = undo.sig(st), str(path)[self._cut:].replace(os.sep, '/')
        old = self.known.get(name)
        if old and old[0] == now:
            digest = old[1]
        else:
            if st.st_size > LARGE:
                self.part = True
                raise PermissionError('too large to look at')   # scan leaves it out by name, so it counts neither as changed nor as deleted
            h = hashlib.sha256()
            with open(path, 'rb') as f:
                while block := f.read(1 << 20):
                    self.late()
                    h.update(block)
            digest = h.hexdigest()
        if not st.st_mtime > time.time() - undo.FRESH:   # one that changed a moment ago may change again within the clock's step
            self.files[name] = [now, digest]
        self.seen[name] = (digest, st.st_mtime)
        return digest


def settings(hub):
    """(look, save): what this computer's agent.json allows. One that nobody can read may say no."""
    try:
        conf = hub.agent_config()
    except RuntimeError:
        return False, False
    return conf.get('report_unsaved') is not False, conf.get('remote_save') is not False


def folder_id(root):
    """What the hub calls a folder: no path in it."""
    return hashlib.sha256(b'aihub-unsaved-folder:' + os.fsencode(str(root))).hexdigest()[:12]


def folders(hub):
    """The project folders this computer knows: where a hook ran, those in agent.json, and those Undo keeps moments of (a second folder of one project)."""
    found = list(save_problems.folders(hub))
    with contextlib.suppress(Exception):
        if undo.usable(hub) and (undo.box(hub) / 'undo.sqlite3').exists():
            with undo.opened(hub, 0.5) as db:
                found += [Path(os.fsdecode(r[0])) for r in db.execute('SELECT path FROM folders ORDER BY id').fetchall()]
    out = []
    for f in found:
        with contextlib.suppress(OSError, ValueError, RuntimeError):
            root = Path(os.path.realpath(f))
            if root not in out and (root / '.aihub' / 'state.json').is_file():
                out.append(root)
    return out[:FOLDERS]


def _stamp(root):
    """What changes when something was saved or pulled here, or an agent's turn began or ended."""
    out = []
    for name in WATCHED:
        try:
            out.append(os.stat(root / '.aihub' / name).st_mtime_ns)
        except OSError:
            out.append(0)
    return out


def _syncing(hub, root):
    """Whether a save, pull or sync is at work in the folder."""
    path = root / '.aihub' / 'sync.lock'
    return path.exists() and not hub.lock_left(path)


def _read(hub, path):
    try:
        got = hub.load(path)
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def look(hub, root, deadline):
    """The row of one folder, or None when it is no project folder (any more) or changed hands while it was looked at. Never writes outside .aihub."""
    place, now = root / '.aihub', time.time()
    before = _stamp(root)
    try:
        state = projects.folder_state(hub, root, False)
        project, revision = state['project'], int(state['revision'])
        base = state['manifest']
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        return None
    if not isinstance(project, str) or not isinstance(base, dict):
        return None
    kept = _read(hub, place / LOOKED)
    known = {k: v for k, v in (kept.get('files') or {}).items() if isinstance(v, list) and len(v) == 2} if isinstance(kept.get('files'), dict) else {}
    first = kept.get('first') if isinstance(kept.get('first'), dict) else {}
    eyes = _Eyes(hub, root, known, deadline)
    held, more, slow = state.get('conflicts') or {}, False, False
    try:
        local = projects.scan(eyes, root, True, {})
        eyes.late()
        new_state, _, _, changed, deleted = projects.folder_plan(eyes, root, state, local)
        base = new_state['manifest']
    except Late:
        eyes.part = True
        more = len(eyes.files) > len([k for k in eyes.files if k in known])   # it came further than the last time
        names = {n: h for n, (h, _) in eyes.seen.items()}
        ignored = state.get('ignored') or {}
        changed = sorted(n for n, h in names.items() if n not in held and n not in ignored and base.get(n) != h)
        deleted = [n for n in first if n in base and n not in names and not os.path.lexists(root / n)]
    except subprocess.TimeoutExpired:   # git did not come to an end: nothing is known, and what was said before stands (one())
        eyes.part = slow = True
        changed = deleted = []
    except RuntimeError:   # the folder lies inside another git repository, .aihubignore cannot be read: a save says so, and no count is true
        return None
    if _stamp(root)[0] != before[0]:
        return None   # a save or pull went through meanwhile: what was compared is over
    last = kept.get('at') if isinstance(kept.get('at'), (int, float)) and 0 < kept['at'] <= now else None
    floor = last if last is not None else min(now, _mtime(place / 'state.json', now))   # not before the last look; the first time not before the last save
    dates = {}
    for name in [*changed, *deleted]:
        at = first.get(name)
        if not isinstance(at, (int, float)) or not 0 < at <= now:
            got = eyes.seen.get(name)
            at = min(now, max(floor, got[1])) if got else now
        dates[name] = at
    files = {**known, **eyes.files} if eyes.part else eyes.files   # what this look had no time for stays known
    fresh = dict(files=files, first=dates, at=now)
    if not slow and ((files, dates) != (kept.get('files'), first) or last is None or now - last > EVERY / 2):
        with contextlib.suppress(OSError):
            hub.save(place / LOOKED, fresh)
    row = dict(id=folder_id(root), name=root.name[:120], project=project, revision=revision, changed=sum(n in base for n in changed), added=sum(n not in base for n in changed),
               deleted=len(deleted), clash=len(held), since=min(dates.values(), default=None), busy=save_problems._at_work(hub, root), part=eyes.part)
    row['_more'], row['_slow'] = more, slow
    return row


def _mtime(path, other):
    try:
        return path.stat().st_mtime
    except OSError:
        return other


# ---- the receiver's round -----------------------------------------------------------------------------------------------------------------------
def tick(hub):
    """In the receiver's loop: look where something happened, for BUDGET seconds at most, and tell the hub what is new. Returns what was sent, or None."""
    if not hub.CONFIG.exists():
        return None
    now, ask = time.time(), _STATE.get('ask') or 0
    if now < ask <= now + OLD_HUB:
        return None
    on, save = settings(hub)
    mark = _read(hub, hub.CONFIG.with_name('unsaved-told.json'))
    if not on or mark.get('off') is True:   # nothing is looked at: an empty word, which also asks whether the hub wants to hear again
        if not on and mark.get('told') == _digest(hub, on, save, []) and 0 <= now - (mark.get('when') or 0) < AGAIN:
            return None
        _STATE['ask'] = now + OFF_ASK
        _STATE.pop('at', None)
        return tell(hub, on, save, [], mark, force=True)
    known = _STATE.setdefault('at', {})
    roots = folders(hub)
    for gone in [p for p in known if Path(p) not in roots]:
        known.pop(gone)
    end = time.monotonic() + BUDGET
    due = [r for r in roots if _due(known.get(str(r)), r, now)]
    for root in sorted(due, key=lambda r: (known.get(str(r)) or {}).get('next', 0)):
        if time.monotonic() > end - BUDGET / 4:
            break   # the rest in the next round
        one(hub, root, end)
    if any(str(r) not in known for r in roots):
        return None   # the first round is not through: a list that leaves folders out would say that they are gone
    return tell(hub, on, save, [known[str(r)]['row'] for r in roots if known[str(r)]['row']], mark)


def _due(k, root, now):
    return not k or k['seen'] != _stamp(root) or not 0 <= k['next'] - now <= EVERY + 1


def one(hub, root, end):
    """Look at one folder now, if nobody saves there, and remember it for the next word to the hub."""
    known, now = _STATE.setdefault('at', {}), time.time()
    old = known.get(str(root))
    seen = _stamp(root)
    if _syncing(hub, root):
        return None   # its next look comes when that is over: state.json is another one then
    try:
        row = look(hub, root, end)
    except Exception as e:
        row = None
        hub.log(f'Not saved yet: {root.name} could not be looked at: ' + (str(e) or repr(e))[:200])
    more, slow, before = bool(row and row.pop('_more')), bool(row and row.pop('_slow')), old and old['row']
    if row is None and before and _stamp(root) != seen:
        row = before   # a save or a turn's end came in between: the next round looks again, and until then the folder is not gone
    elif slow and before and (before['project'], before['revision']) == (row['project'], row['revision']):
        row = dict(before, part=True)
    known[str(root)] = dict(seen=seen, next=now + (SOON if more else EVERY), row=row)
    return row


def _digest(hub, on, save, rows):
    """What is told, without the moment it is told at."""
    text = json.dumps([on, save, rows, str(_read(hub, hub.CONFIG).get('url'))], sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()


def tell(hub, on, save, rows, mark=None, force=False):
    """One word to the hub, when something changed or once a day. The times go as ages."""
    now, path = time.time(), hub.CONFIG.with_name('unsaved-told.json')
    mark = _read(hub, path) if mark is None else mark
    told = _digest(hub, on, save, rows)
    if not force and mark.get('told') == told and 0 <= now - (mark.get('when') or 0) < AGAIN:
        return None
    data = dict(on=on, save=save, folders=[dict({k: v for k, v in r.items() if k != 'since'}, age=None if r['since'] is None else max(0, round(now - r['since']))) for r in rows])
    try:
        got = hub.api('unsaved_report', _retries=False, _timeout=20, data=data)
    except RuntimeError as e:
        _STATE['ask'] = now + (OLD_HUB if 'Unknown operation' in str(e) else 60)   # a hub before 1.277.0; or one that is away
        if 'Unknown operation' in str(e):
            return None
        raise
    hub.save(path, dict(told=told, when=now, off=isinstance(got, dict) and got.get('want') is False))
    return data


def unsaved_tick(hub):
    """tick(), for the receiver."""
    try:
        return tick(hub)
    except Exception as e:
        hub.log('Not saved yet: ' + (str(e) or repr(e))[:200])
        return None


# ---- Save it now --------------------------------------------------------------------------------------------------------------------------------
def n_files(n):
    return f"{n} file{'' if n == 1 else 's'}"


def task(hub, task, conf):
    """A `save_here` task: its name is the hub's id of a person's request. Answers a sentence and a line of numbers."""
    if conf.get('remote_save') is False:
        return 'skipped', 'This computer saves only by itself (agent.json "remote_save": false)'
    want = hub.api('unsaved_request', id=str(task.get('name') or ''))
    root = next((r for r in folders(hub) if folder_id(r) == want.get('folder')), None)
    if root is None or _read(hub, root / '.aihub' / 'state.json').get('project') != want.get('project'):
        return 'failed', 'That folder is not there any more, or belongs to another project now'
    if want.get('anyway') is not True and save_problems._at_work(hub, root):
        return 'failed', 'An agent is still working there, so nothing was saved.\n' + json.dumps(dict(busy=1))
    before, waiting, saved = _revision(hub, root), 0, 0
    try:
        hub.SAVE_LEFT_OUT = {}
        saved = hub.push_merging(root, MESSAGE) or 0
        ok, text = 'done', ''
    except hub.SyncBusy:
        return 'failed', 'Another save or sync is at work in that folder. Try again in a minute'
    except projects.SyncConflict as e:
        waiting, saved = len(getattr(e, 'files', None) or ()), getattr(e, 'saved', 0) or 0
        ok, text = 'done', f"{n_files(waiting)} changed there and on the hub too, and {'waits' if waiting == 1 else 'wait'} for a choice on that computer: aihub.py sync"
    except (RuntimeError, OSError, ValueError, KeyError) as e:
        ok, text = 'failed', save_problems.why(root, e)
    after = _revision(hub, root)
    if ok == 'done':
        left = [n for n in hub.SAVE_LEFT_OUT if not n.endswith('/')]
        said = [f'Saved as revision {saved}' if saved else 'There was nothing left to save' + (f': the hub has it already. The folder stands at revision {after} now' if after != before else '')]
        said = [*said, text] if saved and text else ['Nothing was saved: ' + text] if text else said
        said += [f"{n_files(len(left))} could not be sent (too large, or not readable): aihub.py status there names {'it' if len(left) == 1 else 'them'}"] if left else []
        text = '. '.join(said)
        with contextlib.suppress(Exception):
            save_problems.worked(hub, root)
    with contextlib.suppress(Exception):   # this process looks and tells at once; the receiver's own look follows by itself (state.json changed)
        _retell(hub, root)
    return ok, text.rstrip('.') + '.\n' + json.dumps(dict(revision=saved, waiting=waiting))


def _revision(hub, root):
    r = _read(hub, root / '.aihub' / 'state.json').get('revision')
    return r if isinstance(r, int) else 0


def _retell(hub, root):
    """The one folder that was just saved, told by itself: {only: true} leaves the hub's other rows as they are."""
    row = look(hub, root, time.monotonic() + 10)
    if not row:
        return
    if row.pop('_slow'):
        return
    row.pop('_more')
    since = row.pop('since')
    hub.api('unsaved_report', _retries=False, _timeout=20, data=dict(on=True, save=True, only=True, folders=[dict(row, age=None if since is None else max(0, round(time.time() - since)))]))


def main(hub, argv):
    """`aihub.py unsaved`: what the hub hears of this computer, and `on` or `off` for that."""
    if argv in (['on'], ['off']):
        conf = hub.agent_config()
        conf['report_unsaved'] = argv == ['on']
        hub.save(hub.AGENT_CONFIG, conf)
        print('The hub hears how many files are not saved here.' if argv == ['on'] else 'The hub hears nothing more of what is not saved here.')
        return
    if argv:
        raise RuntimeError('Use: aihub.py unsaved, aihub.py unsaved on, or aihub.py unsaved off')
    on, save = settings(hub)
    print('Told to the hub: ' + ('counts and times of these folders, no names of files' if on else 'nothing (aihub.py unsaved on)') + ('' if save else '. The hub cannot ask this computer to save'))
    for root in folders(hub):
        row = look(hub, root, time.monotonic() + 60)
        if not row:
            print(f'{root}: cannot be looked at (aihub.py status there says why)')
            continue
        if row['_slow']:
            print(f'{root}: git takes too long to list its files, so it was not looked at')
            continue
        n = [f'{row[k]} {w}' for k, w in (('changed', 'changed'), ('added', 'new'), ('deleted', 'deleted')) if row[k]]
        print(f"{root} ({row['project']}), revision {row['revision']}: " + ((', '.join(n) + ' not saved since ' + time.strftime('%Y-%m-%d %H:%M', time.localtime(row['since']))) if n else 'all saved')
              + (f"; {n_files(row['clash'])} waiting for a choice" if row['clash'] else '') + ('; not all looked at' if row['part'] else ''))
