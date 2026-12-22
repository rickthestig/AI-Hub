"""Recovery objectives by project (hub 1.190.0; CONTINUITY of the roadmap's longer-term features, docs/orchestration-roadmap.md;
docs/continuity.md).

An owner sets, per project, how long a recovery may take (recovery time, RTO, in minutes) and how much recent work may be lost (acceptable
data loss, RPO, in minutes). The hub then shows which projects would miss them if the hub's host were lost now:

- Data loss. A lost host is recovered from the newest kept backup (hubstore/backups.py; every project, revision and stored file is in it).
  Saves made after that backup would be lost: the project's last recoverable save is its newest revision at or before the backup. If it saved
  since, the work at risk spans from the backup to now. A target shorter than the time between backups is flagged as one that cannot be met
  on that schedule. With a standby hub (hubstore/ha.py) on one PostgreSQL database, a lost host loses no saves.
- Recovery time comes from a rehearsal (continuity_rehearse): the newest backup is opened in a folder of its own (decrypted first when it is
  encrypted), in a separate Python process on the code this hub runs, never touching the live hub. It measures how long the restored hub
  takes to open and check its storage, and then the time to the first verified task: a new computer key gets a sync of the most recently
  saved project, claims it, reads a file of that revision back and checks its SHA-256, and reports it done. The rehearsal also sends a save
  the lost controller could still hold, built on a revision the restored hub never got, and checks that it is refused rather than merged.
  The folder is deleted afterwards; production is never touched. Without a rehearsal, recovery time is unknown and the project is listed as
  at risk.

New tables only; plain SQL."""
import base64, hashlib, json, os, secrets, shutil, sqlite3, subprocess, sys, tempfile, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import project

CN_RTO = (1, 10080)       # minutes: up to a week
CN_RPO = (1, 43200)       # minutes: up to 30 days
CN_STALE_DAYS = 30        # a rehearsal older than this is shown as stale
STEPS = ('restore', 'integrity', 'projects', 'first_task', 'verified', 'stale_refused')

with connect() as c:
    c.executescript('''
 CREATE TABLE IF NOT EXISTS cn_objectives(project TEXT PRIMARY KEY,rto_minutes INTEGER NOT NULL,rpo_minutes INTEGER NOT NULL,by TEXT NOT NULL DEFAULT '',at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS cn_rehearsals(id TEXT PRIMARY KEY,started REAL NOT NULL,finished REAL,ok INTEGER NOT NULL DEFAULT 0,backup TEXT NOT NULL DEFAULT '',
  backup_created REAL,restore_seconds REAL,first_task_seconds REAL,stale_refused INTEGER NOT NULL DEFAULT 0,steps TEXT NOT NULL DEFAULT '[]',
  projects TEXT NOT NULL DEFAULT '{}',by TEXT NOT NULL DEFAULT '');
 ''')


def _by(_actor):
    from hubstore.admins import admin_name
    return admin_name(_actor) if _actor else 'you'


def _owner(c, _actor, what):
    from hubstore.lookups import _multi_user
    if _multi_user(c) and _actor and (_actor.get('role') or '') != 'owner':
        raise PermissionError('Only an owner ' + what)


def _minutes(v, rng, what):
    if type(v) is not int or not rng[0] <= v <= rng[1]: raise ValueError(f'{what} is {rng[0]} to {rng[1]} minutes')
    return v


def continuity_set(project_id: str, rto_minutes: int, rpo_minutes: int, _actor=None):
    """Admin (owner): a project's recovery objectives: recovery time (RTO) and acceptable data loss (RPO), in minutes."""
    rto = _minutes(rto_minutes, CN_RTO, 'rto_minutes'); rpo = _minutes(rpo_minutes, CN_RPO, 'rpo_minutes')
    with connect() as c:
        _owner(c, _actor, 'sets recovery objectives'); project(c, project_id)
        c.execute('INSERT OR REPLACE INTO cn_objectives(project,rto_minutes,rpo_minutes,by,at) VALUES(?,?,?,?,?)', (project_id, rto, rpo, _by(_actor), time.time()))
    return dict(project=project_id, rto_minutes=rto, rpo_minutes=rpo)


def continuity_clear(project_id: str, _actor=None):
    """Admin (owner): remove a project's recovery objectives."""
    with connect() as c:
        _owner(c, _actor, 'removes recovery objectives')
        if not c.execute('DELETE FROM cn_objectives WHERE project=?', (project_id,)).rowcount: raise ValueError('That project has no recovery objectives')
    return dict(project=project_id, cleared=True)


def _rehearsal(r):
    if not r: return None
    return dict(id=r['id'], started=r['started'], finished=r['finished'], ok=bool(r['ok']), backup=r['backup'], backup_created=r['backup_created'],
                restore_seconds=r['restore_seconds'], first_task_seconds=r['first_task_seconds'], stale_refused=bool(r['stale_refused']),
                steps=json.loads(r['steps']), by=r['by'])


def continuity_status():
    """Admin: each project with objectives, what the hub measures against them now and which would miss (or cannot tell)."""
    from hubstore.backups import backups_list
    from hubstore import ha, settings
    now = time.time(); kept = backups_list(); newest = kept[0] if kept else None
    standby = ha.enabled()
    with connect() as c:
        last = c.execute('SELECT * FROM cn_rehearsals WHERE finished IS NOT NULL ORDER BY started DESC LIMIT 1').fetchone()
        rows = c.execute('SELECT o.*,p.name,p.revision FROM cn_objectives o JOIN projects p ON p.id=o.project ORDER BY p.name').fetchall()
        out = []
        for r in rows:
            misses, notes = [], []
            pid = r['project']
            latest_at = c.execute('SELECT created FROM checkpoints WHERE project=? AND revision=?', (pid, r['revision'])).fetchone()
            m = dict(revision=r['revision'], saved_at=latest_at['created'] if latest_at else None)
            if standby:
                m.update(loss_minutes=0, recoverable_revision=r['revision']); notes.append('a standby hub shares the database: no saves are lost with a host')
            elif not newest:
                m.update(loss_minutes=None, recoverable_revision=None); misses.append('no backup is kept, so every save would be lost')
            else:
                b = c.execute('SELECT max(revision) AS rev FROM checkpoints WHERE project=? AND created<=?', (pid, newest['created'])).fetchone()
                rec = b['rev'] if b and b['rev'] is not None else 0
                at_risk = max(0, r['revision'] - rec)
                loss = round((now - newest['created']) / 60, 1) if at_risk else 0
                m.update(recoverable_revision=rec, revisions_at_risk=at_risk, loss_minutes=loss, backup=newest['name'])
                if loss > r['rpo_minutes']: misses.append(f"{at_risk} saved revision(s) since the last backup, {loss:g} minutes of work at risk (target {r['rpo_minutes']})")
                if settings.BACKUP_HOURS > 0 and settings.BACKUP_HOURS * 60 > r['rpo_minutes']:
                    misses.append(f"backups run every {settings.BACKUP_HOURS:g} h, longer than the {r['rpo_minutes']} minute target")
                elif settings.BACKUP_HOURS <= 0:
                    misses.append('scheduled backups are off')
            if not last:
                m['recovery_minutes'] = None; notes.append('not rehearsed yet: recovery time is unknown')
            elif not last['ok']:
                m['recovery_minutes'] = None; misses.append('the last rehearsal failed')
            else:
                m['recovery_minutes'] = round(last['first_task_seconds'] / 60, 2)
                if m['recovery_minutes'] > r['rto_minutes']: misses.append(f"recovery took {m['recovery_minutes']:g} minutes in rehearsal (target {r['rto_minutes']})")
                if now - last['started'] > CN_STALE_DAYS * 86400: notes.append(f'the last rehearsal is over {CN_STALE_DAYS} days old')
            state = 'misses' if misses else ('unknown' if m.get('recovery_minutes') is None else 'meets')
            out.append(dict(project=pid, name=r['name'], rto_minutes=r['rto_minutes'], rpo_minutes=r['rpo_minutes'], measured=m, misses=misses, notes=notes, state=state))
        recent = [_rehearsal(x) for x in c.execute('SELECT * FROM cn_rehearsals ORDER BY started DESC LIMIT 10')]
    return dict(projects=out, at_risk=[p['name'] for p in out if p['state'] != 'meets'], newest_backup=newest, standby=standby,
                backup_hours=settings.BACKUP_HOURS, rehearsals=recent)


def continuity_rehearse(timeout: int = 300, _actor=None):
    """Admin (owner): rehearse losing the hub's host, in isolation. The newest backup is opened in a folder of its own by a separate process;
    the time to a checked restore and to the first verified task are measured, and a stale controller's save is checked to be refused.
    Nothing on this hub changes but the record of the rehearsal."""
    if isinstance(timeout, bool) or not isinstance(timeout, int) or not 30 <= timeout <= 1800: raise ValueError('timeout is 30 to 1800 seconds')
    from hubstore.backups import backups_list
    from hubstore.settings import BACKUP_DIR, DATA
    kept = backups_list()
    if not kept: raise ValueError('There is no backup to rehearse with yet (Settings, Data, Back up now)')
    newest = kept[0]; source = BACKUP_DIR / newest['name']
    with connect() as c: _owner(c, _actor, 'runs a recovery rehearsal')
    rid = 'cnr_' + secrets.token_hex(6); began = time.time(); by = _by(_actor)
    with connect() as c:
        c.execute('INSERT INTO cn_rehearsals(id,started,backup,backup_created,by) VALUES(?,?,?,?,?)', (rid, began, newest['name'], newest['created'], by))
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    got = None
    try:
        with tempfile.TemporaryDirectory(prefix='aihub-rehearse-') as tmp:
            if shutil.disk_usage(tmp).free < 2 * source.stat().st_size: raise OSError('not enough free disk space to open the backup')
            target = os.path.join(tmp, 'hub.sqlite3')
            if newest['name'].endswith('.aihb'):
                from hubstore.atrest import AtRestLocked, recovery_key
                from hubstore.offsite_crypt import decrypt_file
                try:
                    with connect() as c: key = recovery_key(c)
                except AtRestLocked: key = None
                if not key: raise ValueError('the hub has no recovery key to open its encrypted backup')
                decrypt_file(source, target, key)
            else:
                shutil.copyfile(source, target)
            env = {k: v for k, v in os.environ.items() if not k.startswith(('AI_DB', 'AI_PG', 'DATABASE_URL', 'AI_FAILOVER'))}
            env.update(AI_DATA=tmp, AI_BACKGROUND='0', WEB_TOKEN_FILE=os.path.join(tmp, 'web-token'), AI_SETUP_CODE_FILE=os.path.join(tmp, 'no-setup-code'),
                       AIHUB_CONFIG=os.path.join(tmp, 'client.json'), AI_BACKUP_DIR=os.path.join(tmp, 'backups'), PYTHONDONTWRITEBYTECODE='1', CN_T0=repr(began))
            with open(env['WEB_TOKEN_FILE'], 'w') as f: f.write(os.urandom(16).hex())
            try:
                r = subprocess.run([sys.executable, '-m', 'hubstore.continuity'], cwd=root, env=env, capture_output=True, text=True, timeout=timeout)
                lines = [l for l in r.stdout.splitlines() if l.startswith('{')]
                got = json.loads(lines[-1]) if lines else dict(ok=False, steps=[dict(step='error', ok=False, detail=_cut((r.stderr or r.stdout)[-300:], 300))])
            except subprocess.TimeoutExpired:
                got = dict(ok=False, steps=[dict(step='timeout', ok=False, detail=f'the rehearsal did not finish in {timeout} s')])
    except (OSError, ValueError, sqlite3.Error) as e:
        got = dict(ok=False, steps=[dict(step='restore', ok=False, detail=_cut(str(e) or type(e).__name__, 300))])
    with connect() as c:
        c.execute('UPDATE cn_rehearsals SET finished=?,ok=?,restore_seconds=?,first_task_seconds=?,stale_refused=?,steps=?,projects=? WHERE id=?',
                  (time.time(), int(bool(got.get('ok'))), got.get('restore_seconds'), got.get('first_task_seconds'), int(bool(got.get('stale_refused'))),
                   json.dumps(got.get('steps', [])), json.dumps(got.get('projects', {})), rid))
        row = c.execute('SELECT * FROM cn_rehearsals WHERE id=?', (rid,)).fetchone()
    return dict(_rehearsal(row), status=continuity_status())


def _check(out, step, ok, detail=''):
    out.append(dict(step=step, ok=bool(ok), detail=_cut(str(detail), 300)))
    if not ok: raise AssertionError(f'{step}: {detail}')


def rehearse():
    """In the restored copy (run by continuity_rehearse in a process of its own): open, check, and do one verified task."""
    t0 = float(os.environ.get('CN_T0') or time.time()); out = []; res = dict(ok=False, steps=out)
    try:
        import store
        from hubstore.lookups import _manifest
        from hubstore.tasks import _queue
        with store.connect() as c: ok = c.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        res['restore_seconds'] = round(time.time() - t0, 2)
        _check(out, 'restore', True, f"the restored hub opened in {res['restore_seconds']} s")
        _check(out, 'integrity', ok, 'storage integrity check')
        with store.connect() as c:
            rows = c.execute('SELECT p.id,p.revision,(SELECT created FROM checkpoints k WHERE k.project=p.id AND k.revision=p.revision) AS at FROM projects p').fetchall()
        res['projects'] = {r['id']: dict(revision=r['revision'], saved_at=r['at']) for r in rows}
        _check(out, 'projects', True, f'{len(rows)} project(s) back')
        saved = sorted((r for r in rows if r['revision'] >= 1 and r['at']), key=lambda r: r['at'], reverse=True)
        if not saved:
            res['first_task_seconds'] = round(time.time() - t0, 2)
            out.append(dict(step='first_task', ok=True, detail='no saved project to hand out: the hub itself is back'))
            res['ok'] = True; return res
        pid, rev = saved[0]['id'], saved[0]['revision']
        key = store.tokens_create('Recovery rehearsal computer')['id']
        with store.connect() as c:
            c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)', (pid, key))
            _queue(c, pid, key, 'sync', '', rev, 'Recovery rehearsal')
        task = next((t for t in store.tasks_claim(key) if t['project'] == pid), None)
        _check(out, 'first_task', task, f'a new computer took a sync of revision {rev}')
        with store.connect() as c: man = _manifest(c, pid, rev)
        path = sorted(man)[0] if man else ''
        good = False
        if path:
            f = store.read_file(pid, path, revision=rev, include_text=False)
            data = base64.b64decode(f.get('content_base64') or '')
            good = hashlib.sha256(data).hexdigest() == f.get('hash') == man[path]
        store.tasks_report(key, task['id'], 'done', 'Recovery rehearsal: revision read back and checked')
        res['first_task_seconds'] = round(time.time() - t0, 2)
        _check(out, 'verified', good, f"a file of revision {rev} read back with its SHA-256 matching, {res['first_task_seconds']} s after the restore began")
        refused = False
        try: store.patch_files(pid, rev + 1, 'A save the lost controller still held', [dict(path=path or 'x.txt', content='late\n')], merge=True)
        except ValueError as e: refused = 'is not a revision of this project' in str(e)
        res['stale_refused'] = refused
        _check(out, 'stale_refused', refused, 'a save built on a revision the restored hub never got is refused, not merged')
        res['ok'] = True
    except AssertionError: res['ok'] = False
    except Exception as e:
        out.append(dict(step='error', ok=False, detail=_cut(f'{type(e).__name__}: {e}', 300))); res['ok'] = False
    return res


if __name__ == '__main__':
    if not os.environ.get('AI_DATA') or not os.environ.get('CN_T0'): raise SystemExit('Run by continuity_rehearse: it needs a restored copy in AI_DATA.')
    import io, contextlib
    with contextlib.redirect_stdout(io.StringIO()): got = rehearse()
    print(json.dumps(got))
