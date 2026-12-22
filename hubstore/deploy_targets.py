"""Deploy targets: Docker stacks that computers report, offered as places a project can deploy to (hub 1.153.0, client aihub-1.78.0;
docs/deploy-targets.md).

- A computer reports only when its own agent.json allows Docker deploys ("deploys": {"docker": true}, `aihub.py deploys docker on`). Without
  that it says only whether Docker is there, so the screen can say how to allow it; it never lists its stacks. The hub cannot turn it on.
- A computer's client asks (deploy_found_report with no report) at each check-in, about every 10 minutes; the hub tells it to look when its last
  report is 30 minutes old or an owner pressed Rescan since. The report holds stack names, their state and service names, and which hub project
  a service was deployed for (the io.aihub.project label). No paths, no environment, no image contents.
- Each computer that allows it offers "a new stack for the project" and "join" for each stack it reported. An owner picks one for a project in
  Settings, Tasks and board, Deploy targets, or in the board's Add box with "Request deployment after completion". Picking one makes that
  computer the project's home and queues a deploy_setup task: the computer makes its own copy of the project (or uses the one it has) and checks
  the project's compose file. It starts nothing. Containers start on the next sync, which goes through the deploy settings and approvals as
  every home sync does (board work with "Request deployment" waits for the work to end and the owner's yes).
- The hub sends only the stack's name. What runs is the project's own compose file, checked on the computer before each deploy: no privileged
  containers, host namespaces, added capabilities, devices, Docker socket, or files and build folders outside the project's copy (aihubclient/
  docker_deploy.py). Joining a stack refuses a service name that the stack already uses for something else.
"""
import json, re, time

from hubstore.db import connect
from hubstore.policy import Forbidden

RESCAN_META = 'deploy_rescan_at'
LOOK_EVERY = 1800        # a computer looks again when its report is this old (seconds), or sooner after Rescan
FRESH_DAYS = 1           # a report older than this cannot be picked (it shows as stale), and goes after DROP_DAYS
DROP_DAYS = 7
MAX_STACKS, MAX_SERVICES = 40, 30
STACK_RE = re.compile(r'[a-z0-9][a-z0-9_-]{0,62}')
SERVICE_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,62}')
PROJECT_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}')
MODES = ('new', 'join')

with connect() as c:
    c.execute("""CREATE TABLE IF NOT EXISTS deploy_found(
        device TEXT PRIMARY KEY REFERENCES tokens(id) ON DELETE CASCADE,
        observed REAL NOT NULL, report TEXT NOT NULL, hidden TEXT NOT NULL DEFAULT '')""")
    c.execute("""CREATE TABLE IF NOT EXISTS deploy_targets(
        project TEXT PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
        device TEXT NOT NULL REFERENCES tokens(id) ON DELETE CASCADE,
        mode TEXT NOT NULL, stack TEXT NOT NULL, chosen REAL NOT NULL, chosen_by TEXT NOT NULL DEFAULT '')""")


def _text(v, n=40):
    return ' '.join(str(v).split())[:n] if isinstance(v, str) else ''


def _validated(found):
    """Only bounded, structured fields: never paths, environment, ports or images."""
    if not isinstance(found, dict):
        raise ValueError('found: {docker, allowed, stacks}')
    docker, allowed, stacks = found.get('docker'), found.get('allowed'), found.get('stacks') or []
    if docker not in (True, False) or allowed not in (True, False):
        raise ValueError('found: docker and allowed are true or false')
    if not isinstance(stacks, list) or len(stacks) > MAX_STACKS:
        raise ValueError(f'found: at most {MAX_STACKS} stacks')
    out = dict(docker=docker, allowed=allowed and docker, stacks=[])
    if not out['allowed']:
        return out   # a computer that does not allow Docker deploys lists none of its stacks
    for s in stacks:
        if not isinstance(s, dict) or not isinstance(s.get('name'), str) or not STACK_RE.fullmatch(s['name']):
            raise ValueError('found: each stack is {name, status, services} with a Compose project name')
        services = s.get('services') or []
        if not isinstance(services, list) or len(services) > MAX_SERVICES:
            raise ValueError(f'found: at most {MAX_SERVICES} services in a stack')
        kept = []
        for v in services:
            if not isinstance(v, dict) or not isinstance(v.get('name'), str) or not SERVICE_RE.fullmatch(v['name']):
                raise ValueError('found: each service is {name, project}')
            p = v.get('project') or ''
            kept.append(dict(name=v['name'], project=p if isinstance(p, str) and PROJECT_RE.fullmatch(p) else ''))
        out['stacks'].append(dict(name=s['name'], status=_text(s.get('status')), services=kept))
    return out


def deploy_found_report(device_id, found: dict | None = None):
    """Device: without `found`, whether this key should look for Docker stacks now ({look_now, every}: when its last report is LOOK_EVERY old or
    an owner pressed Rescan since). With `found`, keeps this key's report: {docker, allowed, stacks: [{name, status, services: [{name,
    project}]}]}; a computer that does not allow Docker deploys sends allowed false and no stacks. Nothing here deploys anything."""
    if not device_id or device_id == 'web':
        raise Forbidden('deploy_found_report is for a computer key')
    now = time.time()
    with connect() as c:
        if found is None:
            row = c.execute('SELECT observed FROM deploy_found WHERE device=?', (device_id,)).fetchone()
            r = c.execute('SELECT value FROM meta WHERE key=?', (RESCAN_META,)).fetchone()
            asked = float(r[0]) if r and r[0] else 0.0
            due = not row or now - row[0] >= LOOK_EVERY or asked > row[0]
            return dict(look_now=due, every=LOOK_EVERY)
        kept = _validated(found)
        report = json.dumps(kept, sort_keys=True)
        prev = c.execute('SELECT report,hidden FROM deploy_found WHERE device=?', (device_id,)).fetchone()
        hidden = prev['hidden'] if prev and prev['report'] == report else ''   # something new shows again
        c.execute("""INSERT INTO deploy_found(device,observed,report,hidden) VALUES(?,?,?,?)
                     ON CONFLICT(device) DO UPDATE SET observed=excluded.observed,report=excluded.report,hidden=excluded.hidden""",
                  (device_id, now, report, hidden))
        c.execute('DELETE FROM deploy_found WHERE observed<?', (now - DROP_DAYS * 86400,))
    return dict(kept=True, look_now=False, every=LOOK_EVERY)


def stack_for(project_id):
    """The stack name a new stack for this project gets: the project id as Compose allows it."""
    name = re.sub(r'[^a-z0-9_-]+', '-', str(project_id).lower()).strip('-_')[:63] or 'project'
    return name if name[0].isalnum() else 'p' + name[:62]


def candidate_id(device, mode, stack=''):
    return f'{device}:new' if mode == 'new' else f'{device}:join:{stack}'


def _parse(candidate):
    if not isinstance(candidate, str) or len(candidate) > 200 or ':' not in candidate:
        raise ValueError('deploy_target: a candidate from Deploy targets (computer key:new, or computer key:join:stack)')
    device, _, rest = candidate.partition(':')
    if rest == 'new':
        return device, 'new', ''
    mode, _, stack = rest.partition(':')
    if mode != 'join' or not STACK_RE.fullmatch(stack):
        raise ValueError('deploy_target: a candidate from Deploy targets (computer key:new, or computer key:join:stack)')
    return device, 'join', stack


def _computer(c, device):
    from hubstore.formats import _info, _pc
    r = c.execute('SELECT id,label,fingerprint,info,last_seen FROM tokens WHERE id=?', (device,)).fetchone()
    if not r:
        return None
    info = _info(r['info'])
    return dict(key=r['id'], key_label=r['label'], computer=_pc(r['fingerprint']) if r['fingerprint'] else '',
                name=info.get('hostname') or r['label'], last_seen=r['last_seen'])


def _report(c, device, now):
    r = c.execute('SELECT observed,report,hidden FROM deploy_found WHERE device=?', (device,)).fetchone()
    if not r:
        return None
    try:
        d = json.loads(r['report'])
    except ValueError:
        return None
    return dict(d, observed=r['observed'], age=max(0, int(now - r['observed'])), stale=now - r['observed'] > FRESH_DAYS * 86400,
                hidden=bool(r['hidden']))


def choose(c, project_id, candidate, by='web'):
    """Record the target for a project inside an open transaction: home row, deploy_setup task. Returns the target as shown."""
    from hubstore.lookups import _device, _restricted, _granted, project
    from hubstore.tasks import _queue
    device, mode, stack = _parse(candidate)
    p = project(c, project_id); _device(c, device)
    rep = _report(c, device, time.time())
    if not rep or rep['stale']:
        raise ValueError('That computer has not reported its Docker stacks in the last day: press Rescan and wait for its next check-in')
    if not rep.get('allowed'):
        raise ValueError('That computer does not allow Docker deploys: run `aihub.py deploys docker on` there')
    if mode == 'new':
        stack = stack_for(project_id)
        taken = next((s for s in rep['stacks'] if s['name'] == stack), None)
        if taken and any(v['project'] != project_id for v in taken['services']):
            raise ValueError(f'That computer already has a stack named {stack} for something else: join it, or pick another computer')
    elif not any(s['name'] == stack for s in rep['stacks']):
        raise ValueError(f'That computer did not report a stack named {stack}')
    if _restricted(c, device) and project_id not in _granted(c, device):
        raise ValueError('That computer\'s key may not touch this project: grant it the project first (Connect devices, its key, Projects)')
    old = c.execute('SELECT device FROM deploy_targets WHERE project=?', (project_id,)).fetchone()
    if old and old['device'] != device:
        c.execute('DELETE FROM homes WHERE project=? AND device=?', (project_id, old['device']))
        c.execute("DELETE FROM tasks WHERE project=? AND target=? AND status IN ('pending','held')", (project_id, old['device']))
    c.execute("""INSERT INTO deploy_targets(project,device,mode,stack,chosen,chosen_by) VALUES(?,?,?,?,?,?)
                 ON CONFLICT(project) DO UPDATE SET device=excluded.device,mode=excluded.mode,stack=excluded.stack,chosen=excluded.chosen,
                 chosen_by=excluded.chosen_by""", (project_id, device, mode, stack, time.time(), str(by)[:64]))
    c.execute('INSERT OR IGNORE INTO homes VALUES(?,?)', (project_id, device))
    c.execute("DELETE FROM tasks WHERE project=? AND target=? AND kind='deploy_setup' AND status IN ('pending','held')", (project_id, device))
    _queue(c, project_id, device, 'deploy_setup', 'new' if mode == 'new' else 'join.' + stack, p['revision'], str(by)[:64])
    return dict(_computer(c, device) or {}, project=project_id, device=device, candidate=candidate_id(device, mode, stack), mode=mode, stack=stack)


def deploy_target_set(project_id: str, candidate: str, created_by: str = 'web'):
    """Admin: deploy a project to one of the candidates on Deploy targets: a new stack for it on a computer that allows Docker deploys
    (`KEY:new`), or join a stack that computer reported (`KEY:join:STACK`). Makes that computer the project's home and asks it to make its copy
    and check the project's compose file (deploy_setup). Nothing starts until the next sync, which the deploy settings and approvals hold as
    usual. A project has one target: picking another moves the home off the computer it replaces. Returns the target."""
    if not isinstance(project_id, str) or not project_id:
        raise ValueError('project_id: a project')
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        return choose(c, project_id, candidate, created_by)


def deploy_target_unset(project_id: str):
    """Admin: stop deploying a project to its target: forgets the target, and the computer stops being the project's home (waiting syncs are
    dropped). Containers already running there keep running: stop them on that computer."""
    with connect() as c:
        r = c.execute('SELECT device FROM deploy_targets WHERE project=?', (project_id,)).fetchone()
        if not r:
            raise ValueError('That project has no deploy target')
        c.execute('DELETE FROM deploy_targets WHERE project=?', (project_id,))
        c.execute('DELETE FROM homes WHERE project=? AND device=?', (project_id, r['device']))
        c.execute("DELETE FROM tasks WHERE project=? AND target=? AND status IN ('pending','held')", (project_id, r['device']))
    return dict(project=project_id, removed=True)


def deploy_targets_list(project_id: str = ''):
    """Admin: what computers reported and what they offer. computers: [{key, key_label, computer, name, observed, age, stale, hidden, docker,
    allowed, stacks, candidates: [{id, mode, stack, label}]}]; targets: each project's chosen target; homes: other home computers of the
    project (set up by hand with `aihub.py link`). With project_id, only that project's target and homes, and new-stack labels name its stack."""
    if not isinstance(project_id, str):
        raise ValueError('project_id must be text')
    now = time.time()
    with connect() as c:
        names = {r['id']: r['name'] for r in c.execute('SELECT id,name FROM projects')}
        computers = []
        for r in c.execute('SELECT device FROM deploy_found ORDER BY device').fetchall():
            who, rep = _computer(c, r['device']), _report(c, r['device'], now)
            if not who or not rep:
                continue
            cands = []
            if rep.get('allowed') and not rep['stale']:
                new = stack_for(project_id) if project_id else 'named after the project'
                cands.append(dict(id=candidate_id(who['key'], 'new'), mode='new', stack=stack_for(project_id) if project_id else '',
                                  label=f'{who["name"]}: a new stack ({new})'))
                for s in rep['stacks']:
                    cands.append(dict(id=candidate_id(who['key'], 'join', s['name']), mode='join', stack=s['name'],
                                      label=f'{who["name"]}: join {s["name"]} ({len(s["services"])} service{"" if len(s["services"]) == 1 else "s"})'))
            computers.append(dict(who, **{k: rep[k] for k in ('observed', 'age', 'stale', 'hidden', 'docker', 'allowed', 'stacks')},
                                  candidates=cands))
        targets = []
        for r in c.execute('SELECT * FROM deploy_targets WHERE ?=\'\' OR project=? ORDER BY project', (project_id, project_id)):
            who = _computer(c, r['device']) or {}
            last = c.execute("""SELECT kind,status,result,finished FROM tasks WHERE project=? AND target=? AND kind IN ('deploy_setup','sync')
                                ORDER BY created DESC LIMIT 1""", (r['project'], r['device'])).fetchone()
            targets.append(dict(project=r['project'], project_name=names.get(r['project'], r['project']), mode=r['mode'], stack=r['stack'],
                                candidate=candidate_id(r['device'], r['mode'], r['stack']), chosen=r['chosen'], device=r['device'],
                                name=who.get('name', ''), computer=who.get('computer', ''),
                                last=dict(kind=last['kind'], status=last['status'], finished=last['finished'],
                                          result=(last['result'] or '')[-300:]) if last else None))
        chosen = {(t['project'], t['device']) for t in targets}
        homes = [dict(project=h['project'], project_name=names.get(h['project'], h['project']), device=h['device'],
                      name=(_computer(c, h['device']) or {}).get('name', h['device']))
                 for h in c.execute('SELECT project,device FROM homes WHERE ?=\'\' OR project=? ORDER BY project', (project_id, project_id))
                 if (h['project'], h['device']) not in chosen]
    return dict(computers=sorted(computers, key=lambda x: (x['hidden'], x['name'].casefold())), targets=targets, homes=homes,
                every_minutes=LOOK_EVERY // 60)


def deploy_rescan():
    """Admin: ask every computer to look at its Docker stacks again at its next check-in (about 10 minutes). Changes nothing else."""
    with connect() as c:
        c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (RESCAN_META, repr(time.time())))
    return dict(asked=True, within_minutes=10)


def deploy_found_forget(computer: str, hide: bool = False):
    """Admin: forget what one computer (its id, pc-…, or one of its keys) reported about its Docker stacks (hide=false), or keep it off the
    list until it reports something new (hide=true). Chosen targets stay."""
    if not isinstance(computer, str) or not computer or len(computer) > 200:
        raise ValueError('computer: a computer id or key from Deploy targets')
    if not isinstance(hide, bool):
        raise ValueError('hide must be true or false')
    with connect() as c:
        from hubstore.formats import _pc
        keys = [r[0] for r in c.execute('SELECT id,fingerprint FROM tokens') if r[0] == computer or (r[1] and _pc(r[1]) == computer)]
        if not keys:
            raise ValueError('No such computer')
        marks = ','.join('?' * len(keys))
        if hide:
            n = c.execute(f"UPDATE deploy_found SET hidden='1' WHERE device IN ({marks})", keys).rowcount
        else:
            n = c.execute(f'DELETE FROM deploy_found WHERE device IN ({marks})', keys).rowcount
    return dict(computer=computer, changed=n, hidden=hide)
