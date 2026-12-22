"""Models a computer's own Ollama keeps, and limits on local AI work there (hub 1.147.0, client aihub-1.75.0; docs/setup-discovery.md).
Section 2 part 2 of the generalization plan (docs/generalization-plan.md): the hardware-aware assistant.

- The hub never installs a model service, a driver or anything else: it works only with an Ollama the computer already runs and reported
  (hubstore/setup_found.py), and only while the owner lets computers look for AI on themselves.
- Get a model takes three presses by the owner, each audited: Details (the computer reads the model's size, license, size class and number
  format from the Ollama library, nothing else), then Download with confirm=true after the portal showed those details next to the
  computer's memory and free disk, then the computer asks its own Ollama to pull it in the background. Ollama checks each part's digest and
  picks up an interrupted download where it stopped. A download over the computer's limit (20 GB unless the owner set another) or that would
  leave less than 10 GB free is refused before it is asked.
- Remove (confirm=true) deletes only a model the hub downloaded there; models the person pulled themselves are never touched.
- Limits per computer: Pause (no tests, details, downloads or removals are handed out), quiet hours in the computer's own clock, how long
  Ollama keeps a model loaded after a test (idle unload) and the largest download. The board does not read these limits yet (plan section 3).
- A computer refuses all of it with "manage_local_models": false in its agent.json, whatever the hub asks. On a hub for more than one person
  an owner manages only their own computers.
"""
import json, re, secrets, time

from hubstore.db import connect
from hubstore.policy import Forbidden

MODEL_RE = re.compile(r'^[a-z0-9][a-z0-9._-]{0,63}(/[a-z0-9][a-z0-9._-]{0,63})?(:[A-Za-z0-9][A-Za-z0-9._-]{0,63})?$')
ACTIONS = ('details', 'pull', 'remove')
DETAILS_DAYS = 1         # Download needs details read within a day
JOB_DAYS = 1             # a job no computer started within a day is dropped
STALE_RUNNING = 7200     # a download the computer said nothing about for two hours is marked stopped
DISK_MARGIN_GB = 10      # room left free after a download
DEFAULT_MAX_GB = 20      # the largest download when the owner set no limit
MAX_JOBS = 3             # jobs waiting for one computer
KEEP_JOBS = 20

with connect() as c:
    c.execute("""CREATE TABLE IF NOT EXISTS setup_limits(
        computer TEXT PRIMARY KEY, paused INTEGER NOT NULL DEFAULT 0, quiet_start INTEGER, quiet_end INTEGER,
        keep_alive_minutes INTEGER NOT NULL DEFAULT 0, max_download_gb INTEGER NOT NULL DEFAULT 0, updated REAL NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS setup_jobs(
        id TEXT PRIMARY KEY, device TEXT NOT NULL REFERENCES tokens(id) ON DELETE CASCADE, action TEXT NOT NULL, model TEXT NOT NULL,
        asked REAL NOT NULL, started REAL, updated REAL, done REAL, state TEXT NOT NULL DEFAULT 'asked', result TEXT NOT NULL DEFAULT '')""")
    c.execute("""CREATE TABLE IF NOT EXISTS setup_managed(
        device TEXT NOT NULL REFERENCES tokens(id) ON DELETE CASCADE, model TEXT NOT NULL, pulled REAL NOT NULL, size_bytes INTEGER,
        PRIMARY KEY(device, model))""")


def _text(v, n=80):
    return ' '.join(str(v).split())[:n] if isinstance(v, str) else ''


def _keys(c, computer):
    from hubstore.formats import _pc
    return [r[0] for r in c.execute('SELECT id,fingerprint FROM tokens') if r[0] == computer or (r[1] and _pc(r[1]) == computer)]


def _computer_of(c, device_id):
    from hubstore.formats import _pc
    r = c.execute('SELECT fingerprint FROM tokens WHERE id=?', (device_id,)).fetchone()
    return (_pc(r[0]) if r and r[0] else '') or device_id


def _own(c, computer):
    from hubstore import board
    if not board._owners(c, computer):
        raise Forbidden('On a hub for more than one person, an owner manages local models only on their own computers')


def _computer_arg(computer):
    if not isinstance(computer, str) or not computer or len(computer) > 200:
        raise ValueError('computer: a computer id from Setup and routing')


def _hhmm(v, name):
    if v in ('', None):
        return None
    m = re.fullmatch(r'([01]?\d|2[0-3]):([0-5]\d)', v) if isinstance(v, str) else None
    if not m:
        raise ValueError(f'{name}: a time like 22:00, or empty')
    return int(m.group(1)) * 60 + int(m.group(2))


def _limits_row(c, computer):
    r = c.execute('SELECT paused,quiet_start,quiet_end,keep_alive_minutes,max_download_gb FROM setup_limits WHERE computer=?',
                  (computer,)).fetchone()
    if not r:
        return dict(paused=False, quiet_start=None, quiet_end=None, keep_alive_minutes=0, max_download_gb=DEFAULT_MAX_GB, set=False)
    return dict(paused=bool(r[0]), quiet_start=r[1], quiet_end=r[2], keep_alive_minutes=r[3] or 0, max_download_gb=r[4] or DEFAULT_MAX_GB, set=True)


def limits_for_device(c, device_id):
    """The limits a computer key gets with its check-in answer: {paused, quiet_start, quiet_end (minutes after midnight in the computer's own
    clock, or None), keep_alive_minutes (0: the service's own default), max_download_gb}."""
    d = _limits_row(c, _computer_of(c, device_id))
    d.pop('set')
    return d


def limits_by_computer(c):
    return {r[0]: _limits_row(c, r[0]) for r in c.execute('SELECT computer FROM setup_limits')}


def setup_limits_set(computer: str, paused: bool = False, quiet_start: str = '', quiet_end: str = '', keep_alive_minutes: int = 0,
                     max_download_gb: int = 0):
    """Admin (owner): limits on local AI work for one computer (its id from Setup and routing). paused: hand it no tests, details, downloads
    or removals. quiet_start, quiet_end: times like 22:00 and 07:00 in the computer's own clock when it starts none of them (both or
    neither). keep_alive_minutes: how long Ollama keeps a model loaded after a test (0: Ollama's own default, at most 1440).
    max_download_gb: the largest model it may download (0: 20 GB, at most 2000). The board keeps paused for local models (1.149.0,
    hubstore/route_rules.py); it does not read the other limits yet."""
    _computer_arg(computer)
    if not isinstance(paused, bool):
        raise ValueError('paused must be true or false')
    qs, qe = _hhmm(quiet_start, 'quiet_start'), _hhmm(quiet_end, 'quiet_end')
    if (qs is None) != (qe is None) or (qs is not None and qs == qe):
        raise ValueError('quiet hours need a start and a different end, or neither')
    for name, v, top in (('keep_alive_minutes', keep_alive_minutes, 1440), ('max_download_gb', max_download_gb, 2000)):
        if type(v) is not int or not 0 <= v <= top:
            raise ValueError(f'{name}: a whole number from 0 to {top}')
    with connect() as c:
        if not _keys(c, computer):
            raise ValueError('No such computer')
        _own(c, computer)
        c.execute("""INSERT INTO setup_limits(computer,paused,quiet_start,quiet_end,keep_alive_minutes,max_download_gb,updated)
                     VALUES(?,?,?,?,?,?,?) ON CONFLICT(computer) DO UPDATE SET paused=excluded.paused,quiet_start=excluded.quiet_start,
                     quiet_end=excluded.quiet_end,keep_alive_minutes=excluded.keep_alive_minutes,max_download_gb=excluded.max_download_gb,
                     updated=excluded.updated""",
                  (computer, int(paused), qs, qe, keep_alive_minutes, max_download_gb, time.time()))
        return dict(_limits_row(c, computer), computer=computer)


def _latest_report(c, keys):
    for dev, rep in c.execute('SELECT device,report FROM setup_found ORDER BY observed DESC'):
        if dev in keys:
            try:
                return dev, json.loads(rep)
            except ValueError:
                continue
    return None, None


def _ollama(report):
    return next((s for s in (report or {}).get('services') or [] if s.get('kind') == 'ollama'), None)


def _result(row):
    try:
        return json.loads(row) if row else {}
    except ValueError:
        return {}


def _new_job(c, dev, action, model, result=None):
    if c.execute("SELECT COUNT(*) FROM setup_jobs WHERE device=? AND state='asked'", (dev,)).fetchone()[0] >= MAX_JOBS:
        raise ValueError(f'That computer already has {MAX_JOBS} model jobs waiting')
    jid = 'sj_' + secrets.token_hex(8)
    c.execute('INSERT INTO setup_jobs(id,device,action,model,asked,result) VALUES(?,?,?,?,?,?)',
              (jid, dev, action, model, time.time(), json.dumps(result or {}, sort_keys=True)))
    c.execute('DELETE FROM setup_jobs WHERE device=? AND id NOT IN (SELECT id FROM setup_jobs WHERE device=? ORDER BY asked DESC LIMIT ?)',
              (dev, dev, KEEP_JOBS))
    return jid


def setup_model_job(computer: str = '', action: str = '', model: str = '', confirm: bool = False, job: str = ''):
    """Admin (owner): manage models in one computer's own Ollama (its id from Setup and routing). action details: the computer reads the
    model's size, license, size class and number format from the Ollama library at its next check-in, nothing is downloaded. action pull
    (confirm=true, job=the finished details job): the computer asks its own Ollama to download that model, once the portal showed its license,
    size and memory need; refused over the computer's download limit or when it would leave less than 10 GB free. action remove
    (confirm=true): deletes a model the hub downloaded there, never one the person pulled. action cancel (job): takes back a job no computer
    started. Looking for AI on computers must be on and the computer's local AI not paused."""
    from hubstore.setup_found import _look_on
    if action not in ACTIONS + ('cancel',):
        raise ValueError('action: details, pull, remove or cancel')
    if not isinstance(confirm, bool):
        raise ValueError('confirm must be true or false')
    with connect() as c:
        if action == 'cancel':
            if not isinstance(job, str) or not job:
                raise ValueError('job: the id of a job that has not started')
            r = c.execute("SELECT device FROM setup_jobs WHERE id=? AND state='asked'", (job,)).fetchone()
            if not r:
                raise ValueError('No such waiting job: it may have started already')
            _own(c, _computer_of(c, r[0]))
            c.execute('DELETE FROM setup_jobs WHERE id=?', (job,))
            return dict(job=job, cancelled=True)
        if not _look_on(c):
            raise ValueError('Looking for AI on computers is off: turn it on first')
        if action == 'pull':
            if not isinstance(job, str) or not job:
                raise ValueError('job: the details job for this model (press Details first)')
            r = c.execute("SELECT device,model,done,result FROM setup_jobs WHERE id=? AND action='details' AND state='done'", (job,)).fetchone()
            if not r or time.time() - (r[2] or 0) > DETAILS_DAYS * 86400:
                raise ValueError('Press Details again: a download needs details read within a day')
            dev, model, det = r[0], r[1], _result(r[3])
            computer = _computer_of(c, dev)
        else:
            _computer_arg(computer)
            if not isinstance(model, str) or not MODEL_RE.match(model):
                raise ValueError('model: an Ollama library name like llama3.2:3b')
            dev = None
        _own(c, computer)
        lim = _limits_row(c, computer)
        if lim['paused']:
            raise ValueError("That computer's local AI is paused: resume it first")
        if action == 'details':
            keys = _keys(c, computer)
            dev, rep = _latest_report(c, keys)
            if not dev or not _ollama(rep):
                raise ValueError('That computer has not reported an Ollama: install it there yourself, then Rescan')
            old = c.execute("SELECT id FROM setup_jobs WHERE device=? AND action='details' AND model=? AND state IN ('asked','running')",
                            (dev, model)).fetchone()
            if old:
                return dict(job=old[0], asked=True, within_minutes=10, already=True)
            return dict(job=_new_job(c, dev, 'details', model), asked=True, within_minutes=10)
        if not confirm:
            raise ValueError('confirm: true, after the owner saw what this changes on that computer')
        if action == 'pull':
            if det.get('error') or not isinstance(det.get('size_bytes'), int):
                raise ValueError('The details did not give a download size: press Details again')
            gb = det['size_bytes'] / 1024 ** 3
            if gb > lim['max_download_gb']:
                raise ValueError(f"{model} is {gb:.1f} GB, over this computer's {lim['max_download_gb']} GB download limit")
            _, rep = _latest_report(c, _keys(c, computer))
            free = (rep or {}).get('disk_free_gb')
            if not isinstance(free, int):
                raise ValueError('That computer has not reported its free disk: Rescan, then try again')
            if gb + DISK_MARGIN_GB > free:
                raise ValueError(f'{model} is {gb:.1f} GB and that computer has {free} GB free: it needs {DISK_MARGIN_GB} GB to spare')
            if model in ((_ollama(rep) or {}).get('models') or []):
                raise ValueError(f'{model} is already in Ollama on that computer')
            old = c.execute("SELECT id FROM setup_jobs WHERE device=? AND action='pull' AND model=? AND state IN ('asked','running')",
                            (dev, model)).fetchone()
            if old:
                return dict(job=old[0], asked=True, within_minutes=10, already=True)
            jid = _new_job(c, dev, 'pull', model, dict(size_bytes=det['size_bytes']))
            return dict(job=jid, asked=True, within_minutes=10, size_gb=round(gb, 1))
        keys = _keys(c, computer)
        marks = ','.join('?' * len(keys)) or "''"
        r = c.execute(f'SELECT device FROM setup_managed WHERE model=? AND device IN ({marks})', (model, *keys)).fetchone()
        if not r:
            raise ValueError('Only a model the hub downloaded on that computer can be removed here')
        if c.execute("SELECT 1 FROM setup_jobs WHERE device=? AND model=? AND state IN ('asked','running') AND action IN ('pull','remove')",
                     (r[0], model)).fetchone():
            raise ValueError('That model already has a download or removal under way')
        return dict(job=_new_job(c, r[0], 'remove', model), asked=True, within_minutes=10)


def jobs_for_device(c, device_id, now):
    """The jobs a computer key gets with its check-in answer: [{id, action, model}]; drops old waiting jobs and marks silent downloads."""
    c.execute("DELETE FROM setup_jobs WHERE state='asked' AND asked<?", (now - JOB_DAYS * 86400,))
    c.execute("UPDATE setup_jobs SET state='failed',done=?,result=? WHERE state='running' AND COALESCE(updated,started,asked)<?",
              (now, json.dumps(dict(error='no word from the computer for two hours: press Download again to pick up where it stopped')), now - STALE_RUNNING))
    return [dict(id=j[0], action=j[1], model=j[2]) for j in c.execute(
        "SELECT id,action,model FROM setup_jobs WHERE device=? AND state='asked' ORDER BY asked", (device_id,))]


def _int(v, top):
    return v if type(v) is int and 0 <= v <= top else None


def record_jobs(c, device_id, done, now):
    """Device: [{id, state: running|done|failed, error, completed, total, details: {size_bytes, license, parameters, quantization, family}}],
    only for this key's own jobs that are not finished."""
    if not isinstance(done, list) or len(done) > MAX_JOBS * 2:
        raise ValueError(f'jobs_done: at most {MAX_JOBS * 2} results')
    for j in done:
        if not isinstance(j, dict) or not isinstance(j.get('id'), str) or j.get('state') not in ('running', 'done', 'failed'):
            raise ValueError('jobs_done: each result is {id, state, error, completed, total, details}')
        row = c.execute("SELECT action,model,result FROM setup_jobs WHERE id=? AND device=? AND state IN ('asked','running')",
                        (j['id'], device_id)).fetchone()
        if not row:
            continue
        action, model, res = row[0], row[1], _result(row[2])
        res['error'] = _text(j.get('error'), 200)
        if action == 'pull':
            res['completed'], res['total'] = _int(j.get('completed'), 2 ** 50), _int(j.get('total'), 2 ** 50)
        if action == 'details' and j['state'] == 'done':
            d = j.get('details') if isinstance(j.get('details'), dict) else {}
            res.update(size_bytes=_int(d.get('size_bytes'), 2 ** 50), license=_text(d.get('license'), 600),
                       license_name=_text(d.get('license_name'), 60), parameters=_text(d.get('parameters'), 20),
                       quantization=_text(d.get('quantization'), 20), family=_text(d.get('family'), 40))
            if res['size_bytes'] is None and not res['error']:
                res['error'] = 'the library gave no size'
        state = j['state']
        if state == 'done' and res.get('error'):
            state = 'failed'
        if state == 'running':
            c.execute("UPDATE setup_jobs SET state='running',started=COALESCE(started,?),updated=?,result=? WHERE id=?",
                      (now, now, json.dumps(res, sort_keys=True), j['id']))
            continue
        c.execute('UPDATE setup_jobs SET state=?,started=COALESCE(started,?),updated=?,done=?,result=? WHERE id=?',
                  (state, now, now, now, json.dumps(res, sort_keys=True), j['id']))
        if state == 'done' and action == 'pull':
            c.execute("""INSERT INTO setup_managed(device,model,pulled,size_bytes) VALUES(?,?,?,?)
                         ON CONFLICT(device,model) DO UPDATE SET pulled=excluded.pulled,size_bytes=excluded.size_bytes""",
                      (device_id, model, now, res.get('size_bytes')))
        if state == 'done' and action == 'remove':
            c.execute('DELETE FROM setup_managed WHERE device=? AND model=?', (device_id, model))


def memory_need_mb(size_bytes):
    """About how much memory a model needs to run: its file plus a fifth for its context and working room."""
    return int(size_bytes * 1.2 / 1048576) + 512 if isinstance(size_bytes, int) else None


def jobs_by_key(c, now):
    """{key id: [{id, action, model, state, asked_ago, done_ago, error, progress, details...}]}, newest first, for the collector."""
    out = {}
    for jid, dev, action, model, asked, done, state, result in c.execute(
            'SELECT id,device,action,model,asked,done,state,result FROM setup_jobs ORDER BY asked DESC'):
        r = _result(result)
        pct = round(100 * r['completed'] / r['total']) if r.get('total') and r.get('completed') is not None else None
        item = dict(id=jid, action=action, model=model, state=state, asked_ago=max(0, int(now - asked)),
                    done_ago=max(0, int(now - done)) if done else None, error=r.get('error', ''), percent=pct)
        if action in ('details', 'pull'):
            item.update(size_bytes=r.get('size_bytes'), memory_mb=memory_need_mb(r.get('size_bytes')))
        if action == 'details':
            item.update({k: r.get(k, '') for k in ('license', 'license_name', 'parameters', 'quantization', 'family')})
        out.setdefault(dev, []).append(item)
    return out


def managed_by_key(c):
    out = {}
    for dev, model, pulled, size in c.execute('SELECT device,model,pulled,size_bytes FROM setup_managed ORDER BY model'):
        out.setdefault(dev, []).append(dict(model=model, size_bytes=size, pulled=pulled))
    return out


def forget(c, keys):
    marks = ','.join('?' * len(keys))
    c.execute(f'DELETE FROM setup_jobs WHERE device IN ({marks})', keys)


def forget_all(c):
    c.execute('DELETE FROM setup_jobs')
