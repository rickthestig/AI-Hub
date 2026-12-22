"""Disconnected review and planning (hub 1.194.0; OFFLINE of the roadmap's longer-term features, docs/orchestration-roadmap.md;
docs/offline.md).

An owner opts a desktop (the desktop app or a browser) in for offline work and picks which projects it may keep (offline_device_add). The
portal then keeps an offline pack (offline_pack) in that desktop's own storage: per project its name, its latest revision and summary, and
its board tasks (title, detail, status, size, priority and each task's version). Only summaries: never files, secrets, keys, memories or
anything an agent answered, and text passes through redaction.

While the connection is gone, the person can queue drafts: a comment on a project, an edit to a task's title, detail, size or priority, or
a plan (an idea for the board). When the desktop is back, offline_sync sends the queue. The hub stays the authority:

- Each draft has its own id and is taken once. Sending the queue again (a second reconnect) answers the same results and changes nothing.
- Access is checked again for every draft: a desktop whose offline access was revoked, or a project taken off its list (or gone), has its
  drafts discarded without being applied, with the reason.
- A task edit made on a version the hub has since changed is not applied: it becomes one conflict, the same one however often the queue is
  sent, until a person resolves it once (offline_resolve: keep mine, or keep the hub's).
- Execution and approvals stay on the hub: a plan waits on the hub until someone adds it to the board there; a comment becomes a note on the
  project's scratchpad; anything else, an approval above all, is never replayed: it is refused with the reason.

New tables only; plain SQL."""
import json, re, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.redact import redact

OD_KINDS = ('comment', 'task_edit', 'plan')
OD_FIELDS = ('title', 'detail', 'size', 'priority')
OD_PROJECTS_MAX = 20
OD_DRAFTS_MAX = 200
DRAFT_RE = re.compile(r'^[A-Za-z0-9_-]{8,64}$')

with connect() as c:
    c.executescript('''
 CREATE TABLE IF NOT EXISTS od_devices(id TEXT PRIMARY KEY,label TEXT NOT NULL,projects TEXT NOT NULL,created REAL NOT NULL,by TEXT NOT NULL DEFAULT '',revoked REAL,last_sync REAL);
 CREATE TABLE IF NOT EXISTS od_drafts(id TEXT PRIMARY KEY,device TEXT NOT NULL,kind TEXT NOT NULL,project TEXT NOT NULL DEFAULT '',target TEXT NOT NULL DEFAULT '',
  outcome TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '',at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS od_conflicts(id TEXT PRIMARY KEY,draft TEXT NOT NULL UNIQUE,device TEXT NOT NULL,task TEXT NOT NULL,mine TEXT NOT NULL,theirs TEXT NOT NULL,
  state TEXT NOT NULL,created REAL NOT NULL,resolved REAL,resolved_by TEXT NOT NULL DEFAULT '',kept TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS od_plans(id TEXT PRIMARY KEY,device TEXT NOT NULL,project TEXT NOT NULL,title TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL,state TEXT NOT NULL DEFAULT 'waiting',task TEXT NOT NULL DEFAULT '');
 ''')


def _by(_actor):
    from hubstore.admins import admin_name
    return admin_name(_actor) if _actor else 'you'


def _owner(c, _actor, what):
    from hubstore.lookups import _multi_user
    if _multi_user(c) and _actor and (_actor.get('role') or '') != 'owner': raise PermissionError('Only an owner ' + what)


def offline_device_add(label: str, projects: list, _actor=None):
    """Admin (owner): let one desktop keep summaries of these projects for offline review and planning. Answers its id, which the portal keeps
    on that desktop."""
    if not isinstance(label, str) or not label.strip() or len(label) > 80: raise ValueError('label: a name for this desktop, up to 80 characters')
    if not isinstance(projects, list) or not 1 <= len(projects) <= OD_PROJECTS_MAX: raise ValueError(f'projects: 1 to {OD_PROJECTS_MAX} project ids')
    from hubstore.lookups import project
    with connect() as c:
        _owner(c, _actor, 'turns on offline work')
        for p in projects: project(c, p)
        did = 'od_' + secrets.token_hex(8)
        c.execute('INSERT INTO od_devices(id,label,projects,created,by) VALUES(?,?,?,?,?)', (did, label.strip(), json.dumps(list(dict.fromkeys(projects))), time.time(), _by(_actor)))
    return dict(id=did, label=label.strip(), projects=list(dict.fromkeys(projects)))


def offline_device_set(id: str, projects: list | None = None, revoke: bool = False, _actor=None):
    """Admin (owner): change the projects a desktop may keep, or revoke its offline access (its waiting drafts are then discarded unsent)."""
    from hubstore.lookups import project
    with connect() as c:
        _owner(c, _actor, 'changes offline work')
        r = c.execute('SELECT * FROM od_devices WHERE id=?', (id,)).fetchone()
        if not r: raise ValueError('No such offline desktop')
        if revoke:
            c.execute('UPDATE od_devices SET revoked=? WHERE id=?', (time.time(), id)); return dict(id=id, revoked=True)
        if projects is not None:
            if not isinstance(projects, list) or not 1 <= len(projects) <= OD_PROJECTS_MAX: raise ValueError(f'projects: 1 to {OD_PROJECTS_MAX} project ids')
            for p in projects: project(c, p)
            c.execute('UPDATE od_devices SET projects=? WHERE id=?', (json.dumps(list(dict.fromkeys(projects))), id))
    return dict(id=id, projects=projects)


def offline_devices():
    """Admin: the desktops opted in for offline work, their projects, last sync, open conflicts and waiting plans."""
    with connect() as c:
        devs = [dict(id=r['id'], label=r['label'], projects=json.loads(r['projects']), created=r['created'], by=r['by'], revoked=r['revoked'], last_sync=r['last_sync'])
                for r in c.execute('SELECT * FROM od_devices ORDER BY created DESC')]
        conflicts = [_conflict(r, c) for r in c.execute("SELECT * FROM od_conflicts WHERE state='open' ORDER BY created").fetchall()]
        plans = [dict(r) for r in c.execute("SELECT * FROM od_plans WHERE state='waiting' ORDER BY created")]
    return dict(devices=devs, conflicts=conflicts, plans=plans)


def _device(c, id):
    r = c.execute('SELECT * FROM od_devices WHERE id=?', (id,)).fetchone()
    if not r: raise ValueError('This desktop is not opted in for offline work')
    return r


def _text(v, n): return _cut(redact(v or ''), n)


def offline_pack(device: str):
    """Admin: the offline pack for an opted-in desktop: summaries of its projects and their board tasks with each task's version."""
    with connect() as c:
        d = _device(c, device)
        if d['revoked']: raise ValueError('Offline work was turned off for this desktop')
        out = []
        for pid in json.loads(d['projects']):
            p = c.execute('SELECT id,name,revision FROM projects WHERE id=?', (pid,)).fetchone()
            if not p: continue
            k = c.execute('SELECT metadata,created FROM checkpoints WHERE project=? AND revision=?', (pid, p['revision'])).fetchone()
            try: summary = json.loads(k['metadata']).get('summary', '') if k else ''
            except ValueError: summary = ''
            tasks = [dict(id=t['id'], kind=t['kind'], title=_text(t['title'], 200), detail=_text(t['detail'], 1000), status=t['status'], size=t['size'],
                          priority=t['priority'], version=t['updated'])
                     for t in c.execute("SELECT * FROM board_tasks WHERE project=? AND status NOT IN ('done','cancelled') ORDER BY priority,created LIMIT 200", (pid,))]
            out.append(dict(id=pid, name=p['name'], revision=p['revision'], summary=_text(summary, 300), saved=k['created'] if k else None, tasks=tasks))
    return dict(device=device, made=time.time(), projects=out, kinds=list(OD_KINDS), fields=list(OD_FIELDS))


def _conflict(r, c=None):
    out = dict(id=r['id'], draft=r['draft'], device=r['device'], task=r['task'], mine=json.loads(r['mine']), theirs=json.loads(r['theirs']), state=r['state'],
               created=r['created'], resolved=r['resolved'], kept=r['kept'])
    if c is not None: out['fields'] = _field_rows(c, r, out)
    return out


# hub 1.209.0 (UX-23): a conflict field by field. The draft may carry base_fields, the task's values when it was saved for offline; each
# field you changed is then: yours_only (the hub still has the saved value: nothing to settle), same (the hub already has your value) or
# conflict (both changed it differently), with the saved, your and the hub's current value. Without base_fields every field is a conflict.
with connect() as _c:
    _c.execute('CREATE TABLE IF NOT EXISTS od_conflict_base(id TEXT PRIMARY KEY,base TEXT NOT NULL)')
def _field_rows(c, r, view):
    b = c.execute('SELECT base FROM od_conflict_base WHERE id=?', (r['id'],)).fetchone()
    base = json.loads(b['base']) if b else None
    t = c.execute('SELECT * FROM board_tasks WHERE id=?', (r['task'],)).fetchone()
    now = {k: t[k] for k in OD_FIELDS} if t else {}
    rows = []
    for k, mine in view['mine'].items():
        hub = now.get(k)
        if hub == mine: kind = 'same'
        elif base is not None and k in base and base[k] == hub: kind = 'yours_only'
        else: kind = 'conflict'
        rows.append(dict(field=k, base=(base or {}).get(k) if base is not None else None, base_known=base is not None and k in base, mine=mine, hub=hub, kind=kind))
    return rows


def _record(c, draft, device, kind, project, target, outcome, detail):
    c.execute('INSERT INTO od_drafts(id,device,kind,project,target,outcome,detail,at) VALUES(?,?,?,?,?,?,?,?)',
              (draft, device, kind, project, target, outcome, _cut(json.dumps(detail) if not isinstance(detail, str) else detail, 2000), time.time()))
    return dict(draft=draft, outcome=outcome, detail=detail)


def offline_sync(device: str, drafts: list, _actor=None):
    """Admin: send the drafts a desktop queued while offline. Each draft: {id, kind (comment, task_edit or plan), project, task (a task edit),
    base_version (the task's version when it was edited), fields (a task edit: title, detail, size, priority), text (a comment), title and
    detail (a plan)}. Answers one result per draft: applied, conflict, discarded or refused, with why. Sending the same drafts again changes
    nothing."""
    if not isinstance(drafts, list) or len(drafts) > OD_DRAFTS_MAX: raise ValueError(f'drafts: a list of at most {OD_DRAFTS_MAX}')
    out = []
    with connect() as c:
        d = _device(c, device)
        allowed = set(json.loads(d['projects']))
        c.execute('UPDATE od_devices SET last_sync=? WHERE id=?', (time.time(), device))
    for x in drafts:
        if not isinstance(x, dict) or not isinstance(x.get('id'), str) or not DRAFT_RE.fullmatch(x['id']):
            out.append(dict(draft=str((x or {}).get('id') if isinstance(x, dict) else '')[:64], outcome='refused', detail='a draft needs an id of 8 to 64 letters, digits, - or _')); continue
        with connect() as c:
            seen = c.execute('SELECT * FROM od_drafts WHERE id=?', (x['id'],)).fetchone()
            if seen:
                if seen['device'] != device: out.append(dict(draft=x['id'], outcome='refused', detail='that draft belongs to another desktop')); continue
                try: det = json.loads(seen['detail'])
                except ValueError: det = seen['detail']
                out.append(dict(draft=x['id'], outcome=seen['outcome'], detail=det, again=True)); continue
        out.append(_one(device, d, allowed, x, _actor))
    return dict(device=device, results=out)


def _one(device, d, allowed, x, _actor):
    kind, pid = x.get('kind'), x.get('project') or ''
    later = None
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT 1 FROM od_drafts WHERE id=?', (x['id'],)).fetchone(): return dict(draft=x['id'], outcome='refused', detail='sent twice at once')
        if kind not in OD_KINDS:
            return _record(c, x['id'], device, str(kind)[:20], pid, '', 'refused',
                           'approvals and every other step happen only on the hub, live: this draft is not replayed')
        if d['revoked']: return _record(c, x['id'], device, kind, pid, '', 'discarded', 'offline work was turned off for this desktop: the draft was not sent')
        if pid not in allowed or not c.execute('SELECT 1 FROM projects WHERE id=?', (pid,)).fetchone():
            return _record(c, x['id'], device, kind, pid, '', 'discarded', 'this desktop may no longer work on that project offline: the draft was not sent')
        if kind == 'comment':
            text = x.get('text')
            if not isinstance(text, str) or not text.strip(): return _record(c, x['id'], device, kind, pid, '', 'refused', 'a comment needs text')
            later = ('comment', text.strip())
        elif kind == 'plan':
            title = x.get('title')
            if not isinstance(title, str) or not title.strip(): return _record(c, x['id'], device, kind, pid, '', 'refused', 'a plan needs a title')
            plan = 'odp_' + secrets.token_hex(6)
            c.execute('INSERT INTO od_plans(id,device,project,title,detail,created) VALUES(?,?,?,?,?,?)',
                      (plan, device, pid, _cut(title.strip(), 200), _cut(str(x.get('detail') or ''), 4000), time.time()))
            return _record(c, x['id'], device, kind, pid, plan, 'applied', 'waits on the hub until someone adds it to the board')
        else:
            tid, fields, base = x.get('task'), x.get('fields'), x.get('base_version')
            t = c.execute('SELECT * FROM board_tasks WHERE id=? AND project=?', (tid, pid)).fetchone() if isinstance(tid, str) else None
            if not t: return _record(c, x['id'], device, kind, pid, str(tid)[:40], 'discarded', 'the task is gone or not in that project')
            if not isinstance(fields, dict) or not fields or set(fields) - set(OD_FIELDS):
                return _record(c, x['id'], device, kind, pid, tid, 'refused', 'a task edit changes only ' + ', '.join(OD_FIELDS))
            if not isinstance(base, (int, float)) or abs(t['updated'] - base) > 1e-6:
                cid = 'odc_' + secrets.token_hex(6)
                c.execute("INSERT INTO od_conflicts(id,draft,device,task,mine,theirs,state,created) VALUES(?,?,?,?,?,?,'open',?)",
                          (cid, x['id'], device, tid, json.dumps(fields), json.dumps({k: t[k] for k in OD_FIELDS}), time.time()))
                bf = x.get('base_fields')
                if isinstance(bf, dict) and not set(bf) - set(OD_FIELDS):   # 1.209.0: the saved values, to tell your change from theirs
                    c.execute('INSERT INTO od_conflict_base(id,base) VALUES(?,?)', (cid, json.dumps({k: bf[k] for k in bf})))
                return _record(c, x['id'], device, kind, pid, tid, 'conflict', dict(conflict=cid, why='the task changed on the hub after it was saved for offline'))
            later = ('task_edit', tid, fields)
        _record(c, x['id'], device, kind, pid, '', 'sending', '')   # holds the draft id while it is applied below
    try:
        if later[0] == 'comment':
            from hubstore.scratch import scratchpad_post
            got = scratchpad_post(pid, 'note', _cut('Written offline on ' + d['label'] + ': ' + later[1], 4000), agent='offline')
            outcome, target, detail = 'applied', got['entry']['id'], "a note on the project's scratchpad"
        else:
            from hubstore.board import board_task_set
            board_task_set(later[1], **later[2])
            outcome, target, detail = 'applied', later[1], 'the task was changed'
    except (ValueError, TypeError) as e:
        outcome, target, detail = 'refused', '', _cut(str(e), 300)
    with connect() as c:
        c.execute('UPDATE od_drafts SET outcome=?,target=?,detail=? WHERE id=?', (outcome, target, json.dumps(detail), x['id']))
    return dict(draft=x['id'], outcome=outcome, detail=detail)


def offline_resolve(id: str, keep: str, fields: list | None = None, _actor=None):
    """Admin: settle a conflict once: keep 'mine' (the offline edit goes in now) or 'theirs' (the hub's version stays). With keep 'mine',
    fields (hub 1.209.0) puts in only those of your changed fields; the rest stay as the hub has them."""
    if keep not in ('mine', 'theirs'): raise ValueError('keep is mine or theirs')
    if fields is not None and (not isinstance(fields, list) or not fields or not all(isinstance(f, str) for f in fields)): raise ValueError('fields is a list of field names')
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        r = c.execute('SELECT * FROM od_conflicts WHERE id=?', (id,)).fetchone()
        if not r: raise ValueError('No such conflict')
        if r['state'] != 'open': raise ValueError('That conflict was already resolved')
        d = c.execute('SELECT revoked,projects FROM od_devices WHERE id=?', (r['device'],)).fetchone()
        t = c.execute('SELECT project FROM board_tasks WHERE id=?', (r['task'],)).fetchone()
        if keep == 'mine' and (not d or d['revoked'] or not t or t['project'] not in json.loads(d['projects'])):
            raise ValueError('That desktop may no longer work on the project offline: keep the hub\'s version')
        mine = json.loads(r['mine'])
        if keep == 'mine' and fields is not None:
            bad = sorted(set(fields) - set(mine))
            if bad: raise ValueError('Not a field you changed offline: ' + ', '.join(bad))
            mine = {k: v for k, v in mine.items() if k in fields}
        c.execute("UPDATE od_conflicts SET state='resolved',resolved=?,resolved_by=?,kept=? WHERE id=?", (time.time(), _by(_actor), keep, id))
    if keep == 'mine':
        from hubstore.board import board_task_set
        board_task_set(r['task'], **mine)
    return dict(id=id, state='resolved', kept=keep, fields=sorted(mine) if keep == 'mine' else [])


def offline_plan_start(id: str, start: bool = True, _actor=None):
    """Admin: add a plan written offline to the board (start true), or drop it. The board then runs it as any other item."""
    with connect() as c:
        r = c.execute("SELECT * FROM od_plans WHERE id=? AND state='waiting'", (id,)).fetchone()
        if not r: raise ValueError('No such waiting plan')
        if not start:
            c.execute("UPDATE od_plans SET state='dropped' WHERE id=?", (id,)); return dict(id=id, state='dropped')
    from hubstore.board import board_task_add
    t = board_task_add(r['title'], r['detail'], project_id=r['project'])
    with connect() as c: c.execute("UPDATE od_plans SET state='added',task=? WHERE id=?", (t['id'], id))
    return dict(id=id, state='added', task=t['id'])
