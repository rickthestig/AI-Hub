"""Desired and actual environments (hub 1.189.0; DRIFT of the roadmap's longer-term features, docs/orchestration-roadmap.md;
docs/drift.md).

What is declared, against what runs:

- Projects. An owner records a project's desired environment (drift_baseline_set): its Docker profile choice and its internet allow list
  (on or off, the presets ticked and the sites added). A later change to either is drift: the sites now allowed that were not, the ones
  taken away, a profile swapped.
- Computers. The hub carries the desired versions itself: the client it hands out (client/aihub.py), the worker stack files and the worker
  image they build (deploy/opencode, hubstore/worker_deploy.py). A computer whose client is older, whose stack folder synced another set or
  whose worker image reports older tools than wanted is drift.

Only bounded fields are compared and shown: versions, profile names, host names. Secret values never are: a project's secrets stay on its
computers (the hub has their names only), keys and OpenCode settings are not read, and free text a computer reports (its stack note) is left
out.

drift_check compares and keeps findings. A finding stays open until a check no longer sees it; a computer's finding is then marked verified
only when that computer reported after the finding was last seen (the corrected state was observed, as after a rebuild), else it waits for a
fresh report. An owner can add a temporary exception (up to 30 days, with a reason) for one finding's kind and subject; it is shown, not
counted, and once it expires the finding counts again.

drift_plan proposes a reconciliation: per finding, restore the baseline or accept what is there as the new baseline (projects), or queue
the client update that also syncs the stack and rebuilds the worker image (computers; the same task the portal's Update all computers button
queues), or leave it. Nothing is changed until the owner approves the plan with a fresh sign-in (drift_plan_decide), with their choice per
step. New tables only; plain SQL."""
import hashlib, json, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut, _info
from hubstore.lookups import project

DR_REPORT_DAYS = 7
DR_EXCEPTION_DAYS = 30
KINDS = ('network', 'profile', 'client', 'worker_stack', 'worker_image')
OPTIONS = dict(network=('restore', 'accept', 'leave'), profile=('restore', 'accept', 'leave'),
               client=('update', 'leave'), worker_stack=('update', 'leave'), worker_image=('update', 'leave'))

with connect() as c:
    c.executescript('''
 CREATE TABLE IF NOT EXISTS dr_baselines(project TEXT PRIMARY KEY,at REAL NOT NULL,by TEXT NOT NULL DEFAULT '',body TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS dr_exceptions(id TEXT PRIMARY KEY,kind TEXT NOT NULL,subject TEXT NOT NULL,reason TEXT NOT NULL,until REAL NOT NULL,
  by TEXT NOT NULL DEFAULT '',created REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS dr_findings(id TEXT PRIMARY KEY,kind TEXT NOT NULL,subject TEXT NOT NULL,name TEXT NOT NULL DEFAULT '',device TEXT NOT NULL DEFAULT '',
  detail TEXT NOT NULL,state TEXT NOT NULL,first REAL NOT NULL,last REAL NOT NULL,closed REAL);
 CREATE TABLE IF NOT EXISTS dr_plans(id TEXT PRIMARY KEY,created REAL NOT NULL,by TEXT NOT NULL DEFAULT '',steps TEXT NOT NULL,state TEXT NOT NULL,
  decided REAL,decided_by TEXT NOT NULL DEFAULT '',result TEXT NOT NULL DEFAULT '');
 ''')


def _by(_actor):
    from hubstore.admins import admin_name
    return admin_name(_actor) if _actor else 'you'


def _owner(c, _actor, what):
    from hubstore.lookups import _multi_user
    if _multi_user(c) and _actor and (_actor.get('role') or '') != 'owner':
        raise PermissionError('Only an owner ' + what)


def _declared(c, pid):
    from hubstore import environments as env
    row = c.execute('SELECT profile FROM dev_projects WHERE project=?', (pid,)).fetchone()
    e = env.project_egress(c, pid)
    return dict(profile=(row['profile'] if row else '') or 'auto', network=dict(enabled=e['enabled'], presets=e['presets'], hosts=e['hosts'], allow=e['allow']))


def drift_baseline_set(project_id: str, _actor=None):
    """Admin (owner): record what the project has now (Docker profile and internet allow list) as its desired environment."""
    with connect() as c:
        _owner(c, _actor, 'sets a desired environment')
        project(c, project_id)
        body = _declared(c, project_id)
        c.execute('INSERT OR REPLACE INTO dr_baselines(project,at,by,body) VALUES(?,?,?,?)', (project_id, time.time(), _by(_actor), json.dumps(body)))
    return dict(project=project_id, baseline=body)


def _project_findings(c):
    out = []
    for r in c.execute('SELECT b.project,b.body,p.name FROM dr_baselines b JOIN projects p ON p.id=b.project').fetchall():
        want, now = json.loads(r['body']), _declared(c, r['project'])
        wn, nn = want['network'], now['network']
        if (wn['enabled'], sorted(wn['allow'])) != (nn['enabled'], sorted(nn['allow'])):
            added = sorted(set(nn['allow']) - set(wn['allow'])); removed = sorted(set(wn['allow']) - set(nn['allow']))
            words = []
            if wn['enabled'] != nn['enabled']: words.append('internet turned ' + ('on' if nn['enabled'] else 'off'))
            if added: words.append('now allows ' + ', '.join(added))
            if removed: words.append('no longer allows ' + ', '.join(removed))
            out.append(dict(kind='network', subject=r['project'], name=r['name'], device='', text='; '.join(words),
                            want=dict(enabled=wn['enabled'], allow=wn['allow']), have=dict(enabled=nn['enabled'], allow=nn['allow'])))
        if want['profile'] != now['profile']:
            out.append(dict(kind='profile', subject=r['project'], name=r['name'], device='', text=f"Docker profile {now['profile']}, desired {want['profile']}",
                            want=want['profile'], have=now['profile']))
    return out


def _computer_findings(c, now):
    from hubweb.clients import _version, client_version
    from hubstore.worker_deploy import worker_stack_version
    latest, stack = client_version(), worker_stack_version()
    out, seen = [], {}
    rows = c.execute("""SELECT t.id,t.label,t.info,t.last_seen,w.observed,w.report FROM tokens t LEFT JOIN worker_status w ON w.device=t.id
                        WHERE t.last_seen>=? AND (t.expires IS NULL OR t.expires=0 OR t.expires>?)""", (now - DR_REPORT_DAYS * 86400, now)).fetchall()
    for r in rows:
        info = _info(r['info']); name = info.get('hostname') or r['label'] or 'computer'
        seen[r['id']] = max(r['last_seen'] or 0, r['observed'] or 0)
        mine = str(info.get('client', ''))
        if latest and mine and _version(mine) < _version(latest) and not info.get('client_pin'):
            out.append(dict(kind='client', subject=name, name=name, device=r['id'], text=f'client {mine}, the hub hands out {latest}', want=latest, have=mine))
        if not r['report'] or now - (r['observed'] or 0) > DR_REPORT_DAYS * 86400: continue
        rep = json.loads(r['report'])
        if not rep.get('opencode_stack'): continue
        img = rep.get('worker_image')
        if isinstance(img, dict) and img.get('up_to_date') is False:
            out.append(dict(kind='worker_image', subject=name, name=name, device=r['id'], text=f"worker image tools {img.get('tools')}, wanted {img.get('wanted')}",
                            want=img.get('wanted'), have=img.get('tools')))
        st = rep.get('stack')
        if stack['version'] and isinstance(st, dict) and st.get('state') != 'off' and st.get('version') and st['version'] != stack['version']:
            out.append(dict(kind='worker_stack', subject=name, name=name, device=r['id'], text=f"worker stack {st['version']}, the hub carries {stack['version']}"
                            + (' (its last update failed)' if st.get('state') == 'failed' else ''), want=stack['version'], have=st['version']))
    return out, seen


def _fid(kind, subject): return 'drf_' + hashlib.sha256(f'{kind}|{subject}'.encode()).hexdigest()[:16]


def _exceptions(c, now):
    return {(r['kind'], r['subject']): dict(r) for r in c.execute('SELECT * FROM dr_exceptions WHERE until>?', (now,))}


def drift_check():
    """Admin: compare desired and actual environments now. Keeps the findings, marks those no longer seen (verified when the computer
    reported after it was last seen), and returns the view drift_get gives."""
    now = time.time()
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        found = _project_findings(c)
        more, seen = _computer_findings(c, now); found += more
        ids = set()
        for f in found:
            fid = _fid(f['kind'], f['subject']); ids.add(fid)
            detail = json.dumps({k: f[k] for k in ('text', 'want', 'have')})
            if c.execute("SELECT 1 FROM dr_findings WHERE id=? AND state='open'", (fid,)).fetchone():
                c.execute('UPDATE dr_findings SET detail=?,last=?,name=?,device=? WHERE id=?', (detail, now, f['name'], f['device'], fid))
            else:
                c.execute('DELETE FROM dr_findings WHERE id=?', (fid,))
                c.execute("INSERT INTO dr_findings(id,kind,subject,name,device,detail,state,first,last) VALUES(?,?,?,?,?,?,'open',?,?)",
                          (fid, f['kind'], f['subject'], f['name'], f['device'], detail, now, now))
        for r in c.execute("SELECT * FROM dr_findings WHERE state IN ('open','waiting')").fetchall():
            if r['id'] in ids: continue
            if r['device']:
                if seen.get(r['device'], 0) > r['last']:
                    c.execute("UPDATE dr_findings SET state='verified',closed=? WHERE id=?", (now, r['id']))
                else:
                    c.execute("UPDATE dr_findings SET state='waiting' WHERE id=?", (r['id'],))
            else:
                c.execute("UPDATE dr_findings SET state='verified',closed=? WHERE id=?", (now, r['id']))
    return drift_get()


def _finding(r, exc):
    d = json.loads(r['detail'])
    out = dict(id=r['id'], kind=r['kind'], subject=r['subject'], name=r['name'], state=r['state'], text=d['text'], want=d['want'], have=d['have'],
               first=r['first'], last=r['last'], closed=r['closed'])
    e = exc.get((r['kind'], r['subject']))
    if e: out['exception'] = dict(id=e['id'], reason=e['reason'], until=e['until'], by=e['by'])
    return out


def drift_get():
    """Admin: the findings (open ones that count, open ones under an exception, ones waiting for a fresh report, recently verified), the
    projects with a desired environment, the exceptions and the plans."""
    now = time.time()
    with connect() as c:
        exc = _exceptions(c, now)
        rows = [_finding(r, exc) for r in c.execute("SELECT * FROM dr_findings WHERE state IN ('open','waiting') OR closed>? ORDER BY kind,subject",
                                                      (now - 7 * 86400,))]
        base = [dict(project=r['project'], name=r['name'], at=r['at'], by=r['by'], baseline=json.loads(r['body']))
                for r in c.execute('SELECT b.*,p.name FROM dr_baselines b JOIN projects p ON p.id=b.project ORDER BY p.name')]
        plans = [dict(r, steps=json.loads(r['steps'])) for r in c.execute('SELECT * FROM dr_plans ORDER BY created DESC LIMIT 10')]
    return dict(open=[f for f in rows if f['state'] == 'open' and 'exception' not in f],
                excepted=[f for f in rows if f['state'] == 'open' and 'exception' in f],
                waiting=[f for f in rows if f['state'] == 'waiting'], verified=[f for f in rows if f['state'] == 'verified'],
                baselines=base, exceptions=sorted(exc.values(), key=lambda e: e['until']), plans=plans)


def drift_exception_add(kind: str, subject: str, reason: str, days: int = 7, _actor=None):
    """Admin (owner): accept one kind of drift for one project id or computer name for a while (1 to 30 days), with a reason."""
    if kind not in KINDS: raise ValueError('kind is one of: ' + ', '.join(KINDS))
    if not isinstance(subject, str) or not subject.strip(): raise ValueError('subject is the project id or the computer name')
    if not isinstance(reason, str) or len(reason.strip()) < 5: raise ValueError('Give a reason for the exception')
    if type(days) is not int or not 1 <= days <= DR_EXCEPTION_DAYS: raise ValueError(f'days is 1 to {DR_EXCEPTION_DAYS}')
    eid = 'dre_' + secrets.token_hex(6); now = time.time()
    with connect() as c:
        _owner(c, _actor, 'adds an exception')
        c.execute('INSERT INTO dr_exceptions(id,kind,subject,reason,until,by,created) VALUES(?,?,?,?,?,?,?)',
                  (eid, kind, _cut(subject.strip(), 200), _cut(reason.strip(), 300), now + days * 86400, _by(_actor), now))
    return dict(id=eid, until=now + days * 86400)


def drift_exception_remove(id: str, _actor=None):
    """Admin (owner): end an exception now."""
    with connect() as c:
        _owner(c, _actor, 'removes an exception')
        if not c.execute('DELETE FROM dr_exceptions WHERE id=?', (id,)).rowcount: raise ValueError('No such exception')
    return dict(id=id, removed=True)


def drift_plan(_actor=None):
    """Admin: propose a reconciliation plan for the open findings that count (not those under an exception). Each step has its choices and
    a suggested one; nothing changes until the owner decides the plan."""
    view = drift_get()
    steps = []
    for n, f in enumerate(view['open'], 1):
        steps.append(dict(id=f's{n}', finding=f['id'], kind=f['kind'], subject=f['subject'], name=f['name'], text=f['text'],
                          options=list(OPTIONS[f['kind']]), suggested='restore' if f['kind'] in ('network', 'profile') else 'update'))
    if not steps: raise ValueError('Nothing to reconcile: no open drift outside exceptions')
    pid = 'drp_' + secrets.token_hex(6)
    with connect() as c:
        c.execute("UPDATE dr_plans SET state='replaced' WHERE state='proposed'")
        c.execute("INSERT INTO dr_plans(id,created,by,steps,state) VALUES(?,?,?,?,'proposed')", (pid, time.time(), _by(_actor), json.dumps(steps)))
    return dict(id=pid, steps=steps, state='proposed')


def _apply(s, choice, by):
    from hubstore import environments as env
    if choice == 'leave': return 'left as it is'
    if s['kind'] in ('network', 'profile'):
        with connect() as c:
            r = c.execute('SELECT body FROM dr_baselines WHERE project=?', (s['subject'],)).fetchone()
        if not r: return 'no desired environment any more'
        want = json.loads(r['body'])
        if choice == 'accept':
            with connect() as c:
                body = _declared(c, s['subject']); c.execute('UPDATE dr_baselines SET body=?,at=?,by=? WHERE project=?', (json.dumps(body), time.time(), by, s['subject']))
            return 'accepted as the desired environment'
        if s['kind'] == 'network':
            n = want['network']; env.project_egress_set(s['subject'], n['enabled'], n['presets'], n['hosts'])
            return 'internet allow list put back'
        env.project_environment_set(s['subject'], want['profile'])
        return f"Docker profile put back to {want['profile']}"
    from hubstore.tasks import _queue
    from hubstore.worker_deploy import _stack_busy
    with connect() as c:
        r = c.execute('SELECT device FROM dr_findings WHERE id=?', (s['finding'],)).fetchone()
        dev = r['device'] if r else ''
        if not dev or not c.execute('SELECT 1 FROM tokens WHERE id=?', (dev,)).fetchone(): return 'the computer is gone'
        if _stack_busy(c, dev, time.time()): return 'board work runs there: try again later'
        if c.execute("SELECT 1 FROM tasks WHERE target=? AND kind='update' AND status IN ('pending','held','running')", (dev,)).fetchone():
            return 'an update is already queued'
        _queue(c, '', dev, 'update', '', None, 'Drift plan')
    return 'update queued (client, stack files and worker image); verified at a check after it reports'


def drift_plan_decide(id: str, approve: bool = True, choices: dict | None = None, _actor=None):
    """Admin (the owner's, with a fresh sign-in): carry out a proposed plan with a choice per step (choices: {step id: option}; a step left
    out takes its suggested option), or decline it (approve=false)."""
    if not isinstance(approve, bool): raise ValueError('approve is true or false')
    if choices is not None and not isinstance(choices, dict): raise ValueError('choices is {step id: option}')
    by = _by(_actor); now = time.time()
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        _owner(c, _actor, 'decides a reconciliation plan')
        r = c.execute('SELECT * FROM dr_plans WHERE id=?', (id,)).fetchone()
        if not r: raise ValueError('No such plan')
        if r['state'] != 'proposed': raise ValueError('That plan was already decided or replaced')
        steps = json.loads(r['steps'])
        for k, v in (choices or {}).items():
            s = next((x for x in steps if x['id'] == k), None)
            if not s: raise ValueError(f'No step {k}')
            if v not in s['options']: raise ValueError(f'{k}: choose one of ' + ', '.join(s['options']))
        if not approve:
            c.execute("UPDATE dr_plans SET state='declined',decided=?,decided_by=?,result='declined' WHERE id=?", (now, by, id))
            return dict(id=id, state='declined')
        c.execute("UPDATE dr_plans SET state='applying',decided=?,decided_by=? WHERE id=?", (now, by, id))
    for s in steps:
        choice = (choices or {}).get(s['id'], s['suggested']); s['chosen'] = choice
        try: s['result'] = _apply(s, choice, by)
        except Exception as e: s['result'] = _cut(f'failed: {e}', 300)
    with connect() as c:
        c.execute("UPDATE dr_plans SET state='done',steps=?,result=? WHERE id=?", (json.dumps(steps), f'{len(steps)} steps', id))
    return dict(id=id, state='done', steps=steps)
