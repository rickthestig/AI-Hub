"""Shared local inference (hub 1.191.0; MODEL-POOL of the roadmap's longer-term features, docs/orchestration-roadmap.md;
docs/model-pool.md).

Computers with a GPU (or enough memory) and a local model service already found by local discovery (hubstore/setup_found.py) can share
their models with the hub's local work, and the pool decides where each request runs:

- Only consenting hosts. The pool is off until an owner turns it on, and a computer takes part only after an owner consents for it
  (model_pool_host_set; on a hub for more than one person, an owner consents only for their own computers). A host is online while its
  discovery report is fresh, and it takes nothing while it is paused in its local AI limits (hubstore/setup_models.py).
- Placement (model_pool_request) prefers a host where the same model is already loaded, so two compatible requests reuse one loaded model.
  Otherwise it picks a host whose Ollama lists the model and that has room: the host's GPU memory (or half its memory without a GPU) minus
  the models the pool knows are loaded there. A model's need comes from its size when the hub downloaded it or read its details (else it
  only goes to a host with nothing else loaded). The pool never downloads a model.
- Idle unloading: a model counts as loaded until it has been idle for the host's idle-unload time (keep_alive_minutes in the local AI
  limits; Ollama's own default of 5 minutes when unset).
- Privacy and routing rules: the project's routing rules (hubstore/route_rules.py) decide which computers may run it. Every pool host is
  the computer itself or your own network, so work that must stay off cloud services can run here; the pool never sends anything to a cloud
  service and has no fallback to one.
- Competing interactive work: a host running interactive work (a pool request a person is waiting on, or board work handed to that
  computer) takes no maintenance requests; interactive requests go to the least busy host.
- When a host disappears (its report goes stale) or is paused, model_pool_tick moves its placed requests to another allowed host, or they
  wait with the reason. Waiting requests are placed as room appears.
- The board's ordering of routes (route_rules.rank) prefers, among routes of the same preference, a local route on a computer where the pool
  knows the task's model is loaded.

New tables only; plain SQL."""
import json, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import project

MP_FRESH = 45 * 60          # a host whose discovery report is older is gone
MP_KEEP_ALIVE = 5           # minutes a model stays loaded when the host set no idle-unload time (Ollama's default)
MP_REQUEST_DAYS = 2         # waiting requests older than this are dropped
STATES = ('waiting', 'placed', 'done', 'failed', 'cancelled')

with connect() as c:
    c.executescript('''
 CREATE TABLE IF NOT EXISTS mp_hosts(computer TEXT PRIMARY KEY,consent INTEGER NOT NULL,by TEXT NOT NULL DEFAULT '',at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS mp_loaded(computer TEXT NOT NULL,model TEXT NOT NULL,memory_mb INTEGER,last REAL NOT NULL,PRIMARY KEY(computer,model));
 CREATE TABLE IF NOT EXISTS mp_requests(id TEXT PRIMARY KEY,project TEXT NOT NULL,model TEXT NOT NULL,interactive INTEGER NOT NULL,private INTEGER NOT NULL,
  state TEXT NOT NULL,host TEXT NOT NULL DEFAULT '',reason TEXT NOT NULL DEFAULT '',moved INTEGER NOT NULL DEFAULT 0,by TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL,placed REAL,finished REAL);
 ''')


def _meta(c):
    r = c.execute("SELECT value FROM meta WHERE key='model_pool'").fetchone()
    try: return dict(dict(on=False), **json.loads(r[0])) if r else dict(on=False)
    except ValueError: return dict(on=False)


def model_pool_settings():
    """Admin: whether the shared local inference pool is on."""
    with connect() as c: return _meta(c)


def model_pool_settings_set(on: bool):
    """Admin: turn the pool on or off. Off, requests wait and the board's ordering ignores it."""
    if type(on) is not bool: raise ValueError('on is true or false')
    with connect() as c:
        c.execute("INSERT INTO meta VALUES('model_pool',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (json.dumps(dict(on=on)),))
    return dict(on=on)


def model_pool_host_set(computer: str, consent: bool, _actor=None):
    """Admin: let a computer share its local models with the pool (consent true) or take it out (false). On a hub for more than one person,
    an owner decides only for their own computers."""
    if type(consent) is not bool: raise ValueError('consent is true or false')
    if not isinstance(computer, str) or not computer.strip(): raise ValueError('computer is its id (as Setup and routing shows it)')
    from hubstore.admins import admin_name
    from hubstore.setup_models import _own
    with connect() as c:
        _own(c, computer)
        c.execute('INSERT OR REPLACE INTO mp_hosts(computer,consent,by,at) VALUES(?,?,?,?)', (computer, int(consent), admin_name(_actor) if _actor else 'you', time.time()))
        if not consent:
            c.execute("UPDATE mp_requests SET state='waiting',host='',reason='its host was taken out of the pool' WHERE host=? AND state='placed'", (computer,))
    return dict(computer=computer, consent=consent)


def _keep_alive(c, computer):
    from hubstore.setup_models import _limits_row
    return (_limits_row(c, computer)['keep_alive_minutes'] or MP_KEEP_ALIVE) * 60


def _hosts(c, now):
    """Each consenting computer: online, paused, models listed, capacity (MB), loaded {model: MB}, busy (interactive work running)."""
    from hubstore.setup_models import _computer_of, _limits_row
    consent = {r['computer']: bool(r['consent']) for r in c.execute('SELECT computer,consent FROM mp_hosts')}
    out = {}
    for dev, observed, rep in c.execute('SELECT device,observed,report FROM setup_found ORDER BY observed DESC').fetchall():
        comp = _computer_of(c, dev)
        if comp in out or comp not in consent: continue
        try: r = json.loads(rep)
        except ValueError: continue
        gpus = [g for g in r.get('gpus') or [] if isinstance(g, dict)]
        cap = sum(int(g.get('memory_mb') or 0) for g in gpus if not g.get('shared'))
        if not cap: cap = int((r.get('memory_mb') or 0) * (0.75 if any(g.get('shared') for g in gpus) else 0.5))
        models = sorted({m for s in r.get('services') or [] if s.get('kind') == 'ollama' for m in s.get('models') or []})
        out[comp] = dict(computer=comp, consent=consent[comp], online=now - observed <= MP_FRESH, seen=observed, paused=_limits_row(c, comp)['paused'],
                         models=models, capacity_mb=cap, loaded={}, busy=0, keys=[])
    for comp in consent:
        out.setdefault(comp, dict(computer=comp, consent=consent[comp], online=False, seen=None, paused=False, models=[], capacity_mb=0, loaded={}, busy=0, keys=[]))
    for r in c.execute('SELECT * FROM mp_loaded').fetchall():
        h = out.get(r['computer'])
        if h and (now - r['last'] <= _keep_alive(c, r['computer']) or c.execute(
                "SELECT 1 FROM mp_requests WHERE host=? AND model=? AND state='placed'", (r['computer'], r['model'])).fetchone()):
            h['loaded'][r['model']] = r['memory_mb']
    for r in c.execute("SELECT host,count(*) AS n FROM mp_requests WHERE state='placed' AND interactive=1 GROUP BY host"):
        if r['host'] in out: out[r['host']]['busy'] += r['n']
    from hubstore.setup_models import _keys
    for comp, h in out.items():
        keys = _keys(c, comp); h['keys'] = keys
        if keys:
            marks = ','.join('?' * len(keys))
            h['busy'] += c.execute(f"SELECT count(*) FROM prompt_handoffs WHERE status='claimed' AND claimed_by IN ({marks}) AND (lease_until=0 OR lease_until>?)",
                                   (*keys, now)).fetchone()[0]
    return out


def _need_mb(c, keys, model):
    from hubstore.setup_models import memory_need_mb
    if keys:
        marks = ','.join('?' * len(keys))
        r = c.execute(f'SELECT size_bytes FROM setup_managed WHERE model=? AND device IN ({marks}) AND size_bytes IS NOT NULL LIMIT 1', (model, *keys)).fetchone()
        if r: return memory_need_mb(r[0])
    for (res,) in c.execute("SELECT result FROM setup_jobs WHERE action='details' AND model=? AND state='done' ORDER BY done DESC", (model,)):
        try: size = json.loads(res).get('size_bytes')
        except ValueError: size = None
        if isinstance(size, int): return memory_need_mb(size)
    return None


def _allowed(c, project_id):
    from hubstore import route_rules as rr
    hub, proj = rr._rules(c, project_id)
    rules, _ = rr.effective(hub, proj)
    return rules


def _place(c, r, now, hosts):
    """Place one request: (host, reason). Never a cloud service."""
    rules = _allowed(c, r['project'])
    if rules.get('no_computer'): return '', 'no computer is allowed by both the hub and the project'
    allowed = rules.get('computers') or []
    fit, why = [], []
    for h in hosts.values():
        if not h['consent']: continue
        if allowed and h['computer'] not in allowed: why.append('not allowed'); continue
        if not h['online']: why.append('offline'); continue
        if h['paused']: why.append('paused'); continue
        if r['model'] not in h['models']: why.append('model not there'); continue
        if not r['interactive'] and h['busy']: why.append('busy with interactive work'); continue
        if r['model'] in h['loaded']:
            fit.append((0, h['busy'], h['computer'])); continue
        need = _need_mb(c, h['keys'], r['model'])
        used = sum(v or 0 for v in h['loaded'].values())
        if need is None:
            if h['loaded']: why.append('no room known'); continue
        elif need > h['capacity_mb'] - used: why.append('no room'); continue
        fit.append((1, h['busy'], h['computer']))
    if fit:
        return sorted(fit)[0][2], ''
    if not why: return '', 'no computer shares its local models with the pool yet (the pool never sends work to a cloud service)'
    counts = {w: why.count(w) for w in dict.fromkeys(why)}
    return '', 'waiting for an allowed local host: ' + ', '.join(f'{n} {w}' for w, n in counts.items()) + ' (never sent to a cloud service)'


def _load(c, host, model, now, hosts):
    keys = hosts[host]['keys'] if host in hosts else []
    c.execute('INSERT INTO mp_loaded(computer,model,memory_mb,last) VALUES(?,?,?,?) ON CONFLICT(computer,model) DO UPDATE SET last=excluded.last',
              (host, model, _need_mb(c, keys, model), now))
    hosts[host]['loaded'][model] = _need_mb(c, keys, model)


def model_pool_request(project_id: str, model: str, interactive: bool = True, by: str = 'web'):
    """Admin: ask the pool to run a model for a project's work: it is placed on an allowed local host now, or waits with the reason.
    interactive: a person is waiting on it (maintenance work gives way to it)."""
    if not isinstance(model, str) or not model.strip() or len(model) > 120: raise ValueError('model is the name its Ollama lists')
    if type(interactive) is not bool: raise ValueError('interactive is true or false')
    now = time.time(); rid = 'mpr_' + secrets.token_hex(6)
    with connect() as c:
        c.execute('BEGIN IMMEDIATE'); project(c, project_id)
        private = int(_allowed(c, project_id).get('data') == 'no_cloud')
        c.execute("INSERT INTO mp_requests(id,project,model,interactive,private,state,by,created) VALUES(?,?,?,?,?,'waiting',?,?)",
                  (rid, project_id, model.strip(), int(interactive), private, _cut(str(by), 80), now))
        if _meta(c)['on']:
            hosts = _hosts(c, now)
            r = c.execute('SELECT * FROM mp_requests WHERE id=?', (rid,)).fetchone()
            host, why = _place(c, r, now, hosts)
            if host:
                c.execute("UPDATE mp_requests SET state='placed',host=?,reason='',placed=? WHERE id=?", (host, now, rid)); _load(c, host, r['model'], now, hosts)
            else:
                c.execute('UPDATE mp_requests SET reason=? WHERE id=?', (why, rid))
        else:
            c.execute("UPDATE mp_requests SET reason='the pool is off' WHERE id=?", (rid,))
        return _req(c.execute('SELECT * FROM mp_requests WHERE id=?', (rid,)).fetchone())


def _req(r): return dict(id=r['id'], project=r['project'], model=r['model'], interactive=bool(r['interactive']), private=bool(r['private']), state=r['state'],
                         host=r['host'], reason=r['reason'], moved=r['moved'], created=r['created'], placed=r['placed'], finished=r['finished'])


def model_pool_done(id: str, ok: bool = True):
    """Admin: a placed request finished (ok) or failed; its model stays loaded on the host until it has been idle for the idle-unload time."""
    if type(ok) is not bool: raise ValueError('ok is true or false')
    now = time.time()
    with connect() as c:
        r = c.execute("SELECT * FROM mp_requests WHERE id=? AND state IN ('placed','waiting')", (id,)).fetchone()
        if not r: raise ValueError('No such open request')
        c.execute('UPDATE mp_requests SET state=?,finished=? WHERE id=?', ('done' if ok else 'failed', now, id))
        if r['host']: c.execute('UPDATE mp_loaded SET last=? WHERE computer=? AND model=?', (now, r['host'], r['model']))
        return _req(c.execute('SELECT * FROM mp_requests WHERE id=?', (id,)).fetchone())


def model_pool_cancel(id: str):
    """Admin: drop a waiting or placed request."""
    with connect() as c:
        if not c.execute("UPDATE mp_requests SET state='cancelled',finished=? WHERE id=? AND state IN ('waiting','placed')", (time.time(), id)).rowcount:
            raise ValueError('No such open request')
    return dict(id=id, state='cancelled')


def model_pool_tick(now=None):
    """Move requests off hosts that went away or were paused, place waiting ones (interactive first, oldest first), forget models idle past
    their unload time and drop requests that waited too long. Run by the hub's maintenance pass."""
    now = now or time.time(); moved = placed = 0
    with connect() as c:
        if not _meta(c)['on']: return dict(moved=0, placed=0)
        c.execute('BEGIN IMMEDIATE')
        hosts = _hosts(c, now)
        for r in c.execute("SELECT * FROM mp_requests WHERE state='placed'").fetchall():
            h = hosts.get(r['host'])
            if h and h['online'] and not h['paused'] and h['consent']: continue
            gone = 'went offline' if h and not h['online'] else 'was paused' if h and h['paused'] else 'left the pool'
            c.execute("UPDATE mp_requests SET state='waiting',host='',moved=moved+1,reason=? WHERE id=?", (f"its host {r['host']} {gone}", r['id']))
            if h: h['loaded'].pop(r['model'], None)
            c.execute('DELETE FROM mp_loaded WHERE computer=? AND model=?', (r['host'], r['model']))
            moved += 1
        for r in c.execute("SELECT * FROM mp_requests WHERE state='waiting' ORDER BY interactive DESC,created").fetchall():
            if now - r['created'] > MP_REQUEST_DAYS * 86400:
                c.execute("UPDATE mp_requests SET state='cancelled',finished=?,reason='waited too long' WHERE id=?", (now, r['id'])); continue
            host, why = _place(c, r, now, hosts)
            if host:
                c.execute("UPDATE mp_requests SET state='placed',host=?,placed=?,reason=? WHERE id=?",
                          (host, now, f"moved from another host" if r['moved'] else '', r['id']))
                _load(c, host, r['model'], now, hosts)
                if r['interactive']: hosts[host]['busy'] += 1
                placed += 1
            else:
                c.execute('UPDATE mp_requests SET reason=? WHERE id=?', (why if not r['moved'] else _cut(r['reason'].split(';')[0] + '; ' + why, 400), r['id']))
        for r in c.execute('SELECT computer,model,last FROM mp_loaded').fetchall():
            if now - r['last'] > _keep_alive(c, r['computer']) and not c.execute(
                    "SELECT 1 FROM mp_requests WHERE host=? AND model=? AND state='placed'", (r['computer'], r['model'])).fetchone():
                c.execute('DELETE FROM mp_loaded WHERE computer=? AND model=?', (r['computer'], r['model']))
    return dict(moved=moved, placed=placed)


def mp_sweep(now=None):
    try: return model_pool_tick(now)
    except Exception: return dict(moved=0, placed=0)


def model_pool_view():
    """Admin: the pool's hosts (online, paused, models, capacity, what is loaded, interactive load) and its recent requests."""
    now = time.time()
    from hubstore.lookups import _pc_clients, _pc_name
    with connect() as c:
        hosts = _hosts(c, now)
        for h in hosts.values():
            h['name'] = _pc_name(_pc_clients(c, h['computer']), h['computer']) if h['computer'].startswith('pc-') else h['computer']
            h.pop('keys', None)
        reqs = [_req(r) for r in c.execute("SELECT * FROM mp_requests WHERE state IN ('waiting','placed') OR finished>? ORDER BY created DESC LIMIT 100", (now - 86400,))]
        return dict(_meta(c), hosts=sorted(hosts.values(), key=lambda h: h['computer']), requests=reqs)


def board_rank(c, t, e):
    """For route_rules.rank: 0 when entry e runs t's model locally on a computer where the pool knows that model is loaded, else 1."""
    try:
        if not _meta(c)['on']: return 1
        from hubstore.route_rules import _f, _machine_of, _destination
        model = _f(e, 'model')
        if not model or _destination(_f(e, 'agent'), model) != 'local': return 1
        machine = _machine_of(c, _f(e, 'target'))
        r = c.execute('SELECT last FROM mp_loaded WHERE computer=? AND model=?', (machine, model)).fetchone()
        return 0 if r and time.time() - r['last'] <= _keep_alive(c, machine) else 1
    except Exception:
        return 1


from hubstore import route_rules as _rr   # noqa: E402  (route_rules loads first in store.py MODULES)
_rr.RANK_HOOKS.append(board_rank)
