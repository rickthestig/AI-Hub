"""Docker workers keep themselves up to date (hub 1.136.0, client aihub-1.66.0; docs/worker-updates.md).

Before this, a new hub version reached a Docker worker computer only by hand: `aihub.py update` on it, deploy/opencode copied into its
stack folder, and `provision.py --build`. Now:

- The hub carries the stack files (deploy/opencode, as it was deployed) and hands them to a computer's own key (worker_stack_files), with
  their SHA-256, so a computer fetches only what changed. `version` names the whole set; `image` names the files the worker image is built
  from (Dockerfile, start.mjs, aihub-shot, .dockerignore), so the computer rebuilds only when those changed.
- When a computer that runs Docker workers (its receiver reports an OpenCode stack) checks in with an older client than the hub carries,
  the hub queues the same 'update' task the portal's Update all computers button does, for that computer alone. Not while board work runs
  on any client of that computer, not for a client pinned to its version or a restricted key, at most once an hour and 24 times per
  version. The receiver refuses it where agent.json says "remote_update": false.
- The client (client/aihubclient/worker_stack.py) then syncs the stack files into its stack folder, keeping changes made there (the same
  three-way merge as client updates), and rebuilds the worker image with the checked build (worker_images.rebuild: the old image stays in
  use if the new one fails), only when no worker container runs. It reports how that went (`stack` in its worker report).

Since hub 1.265.0 a computer whose owner switched on Update by themselves takes part in that round instead (hubstore/client_rounds.py): one
computer first, then the others.

Owners turn it off in Settings, Infrastructure, Docker worker updates (worker_updates_set). Off, computers still get the files when someone
runs `aihub.py worker-stack update` there, and nothing is queued by itself."""
import hashlib, json, time
from pathlib import Path

from hubstore.db import connect
from hubstore.formats import _info
from hubstore.policy import Forbidden
from hubstore.settings import HANDOFF_DAYS
from hubstore.tasks import _queue

WORKER_STACK_DIR = Path('deploy') / 'opencode'   # relative to the hub's folder (tests point it at a temporary copy)
STACK_IMAGE_FILES = ('Dockerfile', 'start.mjs', 'aihub-shot', '.dockerignore')   # the worker image's build context (deploy/opencode/.dockerignore)
STACK_RUNNABLE = ('aihub-shot', 'provision.py')   # written executable on the computer
STACK_SKIP_PARTS = ('__pycache__', '.client-base', '.aihub-stack-versions')
STACK_FILE_MAX = 512 * 1024; STACK_FILES_MAX = 60
STACK_RETRY_SECONDS = 3600; STACK_TRIES_MAX = 24
STACK_REPORT_DAYS = 1   # a worker report this recent counts: the computer runs Docker workers
STACK_UPDATE_BY = 'auto-worker-update'
STACK_META = 'worker_updates'

with connect() as c:
    c.execute("""CREATE TABLE IF NOT EXISTS worker_autodeploy(device TEXT NOT NULL REFERENCES tokens(id) ON DELETE CASCADE,
        version TEXT NOT NULL, at REAL NOT NULL, tries INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(device, version))""")


def _stack_on(c):
    r = c.execute('SELECT value FROM meta WHERE key=?', (STACK_META,)).fetchone()
    return not r or r[0] != '0'


def _stack_files():
    """{name: bytes} for every file of deploy/opencode the hub carries (text files only, bounded)."""
    out = {}
    if not WORKER_STACK_DIR.is_dir():
        return out
    for path in sorted(WORKER_STACK_DIR.rglob('*')):
        rel = path.relative_to(WORKER_STACK_DIR)
        if not path.is_file() or any(p in STACK_SKIP_PARTS for p in rel.parts) or path.suffix in ('.pyc',):
            continue
        data = path.read_bytes()
        if len(data) > STACK_FILE_MAX or b'\0' in data:
            continue
        out[rel.as_posix()] = data
        if len(out) >= STACK_FILES_MAX:
            break
    return out


def _stack_digest(files, names=None):
    h = hashlib.sha256()
    for name in sorted(files):
        if names is None or name in names:
            h.update(name.encode() + b'\0' + hashlib.sha256(files[name]).hexdigest().encode() + b'\n')
    return h.hexdigest()[:12]


def worker_stack_version():
    files = _stack_files()
    return dict(version=_stack_digest(files) if files else '', image=_stack_digest(files, STACK_IMAGE_FILES) if files else '')


def worker_stack_files(device_id, have: dict | None = None):
    """Device: the OpenCode stack files this hub carries (deploy/opencode), for `aihub.py worker-stack update`. `have` maps names to the
    SHA-256 the computer already has; those come back without text. Returns {version, image, auto (whether the owner lets computers update
    by themselves), files: {name: {sha256, mode, text?}}}. The files are the hub's own, as it was deployed; never anything a person typed."""
    if not device_id or device_id == 'web':
        raise Forbidden('worker_stack_files is for a computer key')
    if have is not None and (not isinstance(have, dict) or len(have) > STACK_FILES_MAX * 2):
        raise ValueError('have: a map of file names to SHA-256')
    files = _stack_files()
    with connect() as c:
        auto = _stack_on(c)
    out = {}
    for name, data in files.items():
        digest = hashlib.sha256(data).hexdigest()
        row = dict(sha256=digest, mode=0o755 if name in STACK_RUNNABLE else 0o644)
        if not (isinstance(have, dict) and have.get(name) == digest):
            row['text'] = data.decode('utf-8')
        out[name] = row
    return dict(version=_stack_digest(files) if files else '', image=_stack_digest(files, STACK_IMAGE_FILES) if files else '', auto=auto, files=out)


def _stack_busy(c, device_id, now):
    """Board work runs on this computer: a claimed hand-off held by any client of the same computer."""
    r = c.execute('SELECT fingerprint FROM tokens WHERE id=?', (device_id,)).fetchone()
    keys = [device_id]
    if r and r['fingerprint']:
        keys = [x[0] for x in c.execute('SELECT id FROM tokens WHERE fingerprint=?', (r['fingerprint'],))]
    marks = ','.join('?' * len(keys))
    return bool(c.execute(f"""SELECT 1 FROM prompt_handoffs WHERE status='claimed' AND claimed_by IN ({marks}) AND created>=?
                               AND (lease_until=0 OR lease_until>?) LIMIT 1""", (*keys, now - HANDOFF_DAYS * 86400, int(now))).fetchone())   # lease_until is a whole number: PostgreSQL takes nothing else


def worker_after_checkin(device_id, info):
    """Called after a computer registers (server.py, device_register). Queues the client update for a Docker worker computer whose client
    is older than the hub's, when nothing runs there. Returns 'queued', or why not (for the tests); never raises into the caller."""
    try:
        return _worker_after_checkin(device_id, info)
    except Exception:   # noqa: BLE001  (a check-in must never fail because of this)
        return 'error'


def _worker_after_checkin(device_id, info):
    from hubweb.clients import _version, client_version   # hubweb imports store; here, not at the top
    if not device_id or device_id == 'web' or not isinstance(info, dict):
        return 'no device'
    from hubstore.client_rounds import _cr_said, cr_after_checkin
    latest, mine = client_version(), str(info.get('client', ''))
    if not latest or not mine or _version(mine) >= _version(latest):
        cr_after_checkin(device_id)   # 1.265.0: it may be the others' turn now
        return 'current'
    if cr_after_checkin(device_id):   # 1.265.0: with Update by themselves on, this computer is in the round like the others
        return 'in the round'
    if info.get('client_pin'):
        return 'pinned'
    went = _cr_said(info)
    if went and went['state'] == 'back' and went['version'] == latest:
        return 'went back'   # 1.265.0: that version did not work there: a press in the portal tries it again, the hub by itself does not
    now = time.time()
    with connect() as c:
        if not _stack_on(c):
            return 'off'
        tok = c.execute('SELECT restricted,enrolled,fingerprint FROM tokens WHERE id=?', (device_id,)).fetchone()
        if not tok or tok['restricted'] is not None or not tok['enrolled'] or not tok['fingerprint']:
            return 'not eligible'
        rep = c.execute('SELECT observed,report FROM worker_status WHERE device=?', (device_id,)).fetchone()
        if not rep or now - rep['observed'] > STACK_REPORT_DAYS * 86400 or not json.loads(rep['report']).get('opencode_stack'):
            return 'not a worker'
        c.execute('BEGIN IMMEDIATE')
        if c.execute("SELECT 1 FROM tasks WHERE target=? AND kind='update' AND status IN ('pending','held','running')", (device_id,)).fetchone():
            return 'already queued'
        if _stack_busy(c, device_id, now):
            return 'busy'
        row = c.execute('SELECT at,tries FROM worker_autodeploy WHERE device=? AND version=?', (device_id, latest)).fetchone()
        if row and (row['tries'] >= STACK_TRIES_MAX or now - row['at'] < STACK_RETRY_SECONDS):
            return 'waiting'
        _queue(c, '', device_id, 'update', '', None, STACK_UPDATE_BY)
        c.execute("""INSERT INTO worker_autodeploy(device,version,at,tries) VALUES(?,?,?,1)
                     ON CONFLICT(device,version) DO UPDATE SET at=excluded.at,tries=worker_autodeploy.tries+1""", (device_id, latest, now))
        return 'queued'


def worker_updates_get():
    """Admin: whether Docker workers update by themselves, the stack version this hub carries, and each worker computer's client and stack
    as its last report says (key label, client, stack state and version, when, its note, the image). Labels and validated reports only."""
    from hubweb.clients import _version, client_version
    latest, ver = client_version(), worker_stack_version()
    now = time.time()
    with connect() as c:
        on = _stack_on(c)
        rows = c.execute("""SELECT t.id,t.label,t.info,w.observed,w.report FROM worker_status w JOIN tokens t ON t.id=w.device
                            WHERE t.expires IS NULL OR t.expires=0 OR t.expires>? ORDER BY w.observed DESC LIMIT 50""", (now,)).fetchall()
        queued = {r[0] for r in c.execute("SELECT target FROM tasks WHERE kind='update' AND status IN ('pending','held','running')")}
    workers = []
    for r in rows:
        report = json.loads(r['report'])
        if not report.get('opencode_stack'):
            continue
        client = str(_info(r['info']).get('client', ''))
        stack = report.get('stack') or {}
        workers.append(dict(label=r['label'] or 'Worker', client=client, client_current=bool(latest) and bool(client) and _version(client) >= _version(latest),
                            update_queued=r['id'] in queued, stack=stack, stack_current=bool(ver['version']) and stack.get('version') == ver['version'],
                            worker_image=report.get('worker_image'), age=max(0, int(now - r['observed']))))
    return dict(on=on, client=latest, version=ver['version'], image=ver['image'], workers=workers)


def worker_updates_set(on: bool):
    """Admin (owner): let Docker worker computers update their client, stack files and worker image by themselves (true, the default) or not."""
    if not isinstance(on, bool):
        raise ValueError('on must be true or false')
    with connect() as c:
        c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (STACK_META, '1' if on else '0'))
    return worker_updates_get()
