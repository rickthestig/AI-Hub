"""What computers found when they looked for AI on themselves (hub 1.144.0, client aihub-1.72.0; docs/setup-discovery.md). Section 1 of the
generalization plan (docs/generalization-plan.md): guided setup and discovery.

- Off until an owner turns on "Let computers look for AI on themselves" in Settings, General, Setup and routing. A computer whose agent.json
  says "look_for_ai": false never looks, whatever the hub says.
- A computer's client asks (setup_found_report with no report) at each check-in, about every 10 minutes; the hub tells it to look when its
  last report is 30 minutes old or an owner pressed Rescan since. When the owner allows it, the client looks only at its
  own machine: GPUs its own tools list (nvidia-smi, rocm-smi; Apple silicon from the platform), whether Docker can hand a GPU to a container,
  and the model services that answer on its own loopback address at their usual ports (Ollama, LM Studio, llama.cpp, vLLM). It sends no key,
  scans no network, downloads nothing, installs nothing and starts nothing (client/aihubclient/local_ai.py).
- The hub keeps one bounded report per computer key, shows it for a day (FOUND_DAYS), and never uses it to route work by itself: finding a
  service turns nothing on. Forget removes a computer's report; Hide keeps it out of the screen until that computer reports something new.
- Hub 1.145.0 (client aihub-1.73.0, plan section 2): the report also carries the computer's CPUs, memory and free disk. An owner can press
  Test on a found service and model: the computer, at its next check-in, sends that service one tiny fixed prompt on its own loopback address
  and reports only whether an answer came, how long it took and how many tokens; never the prompt's answer. A model the service does not list
  is never tested (so a test never downloads one), and a computer refuses tests with "test_local_ai": false in its agent.json.
- Hub 1.147.0 (client aihub-1.75.0, plan section 2 part 2): the answer also carries the computer's limits and the model jobs an owner
  confirmed (details, download, remove in its own Ollama; hubstore/setup_models.py). A paused computer gets no tests and no jobs.
"""
import json, secrets, time

from hubstore.db import connect
from hubstore.policy import Forbidden

LOOK_META = 'setup_look_for_ai'
RESCAN_META = 'setup_rescan_at'
LOOK_EVERY = 1800        # a computer looks again when its report is this old (seconds), or sooner after Rescan
FOUND_DAYS = 1           # a report older than this is shown as stale, then dropped after a week
DROP_DAYS = 7
SERVICE_KINDS = ('ollama', 'lm-studio', 'llama.cpp', 'vllm')
GPU_VENDORS = ('nvidia', 'amd', 'apple', 'intel')
MAX_GPUS, MAX_SERVICES, MAX_MODELS = 8, 8, 30
TEST_DAYS = 1            # a test nobody ran within a day is dropped
MAX_PENDING = 3          # tests waiting for one computer

with connect() as c:
    c.execute("""CREATE TABLE IF NOT EXISTS setup_found(
        device TEXT PRIMARY KEY REFERENCES tokens(id) ON DELETE CASCADE,
        observed REAL NOT NULL, report TEXT NOT NULL, hidden TEXT NOT NULL DEFAULT '')""")
    c.execute("""CREATE TABLE IF NOT EXISTS setup_tests(
        id TEXT PRIMARY KEY, device TEXT NOT NULL REFERENCES tokens(id) ON DELETE CASCADE, kind TEXT NOT NULL, port INTEGER NOT NULL,
        model TEXT NOT NULL, asked REAL NOT NULL, done REAL, result TEXT NOT NULL DEFAULT '')""")


def _text(v, n=80):
    return ' '.join(str(v).split())[:n] if isinstance(v, str) else ''


def _validated(found):
    """Only bounded, structured fields: never output, paths, addresses beyond the loopback port, or keys."""
    if not isinstance(found, dict):
        raise ValueError('found: {gpus, gpu_containers, services, os, arch}')
    gpus = found.get('gpus') or []
    services = found.get('services') or []
    if not isinstance(gpus, list) or len(gpus) > MAX_GPUS or not isinstance(services, list) or len(services) > MAX_SERVICES:
        raise ValueError(f'found: at most {MAX_GPUS} GPUs and {MAX_SERVICES} services')
    out = dict(gpus=[], services=[], gpu_containers=found.get('gpu_containers') if found.get('gpu_containers') in (True, False) else None,
               os=_text(found.get('os'), 20), arch=_text(found.get('arch'), 20))
    for k, top in (('cpus', 4096), ('memory_mb', 67108864), ('disk_free_gb', 1048576)):   # 1.145.0: the computer's own size, for advice
        v = found.get(k)
        if v is not None and (type(v) is not int or not 0 <= v <= top):
            raise ValueError(f'found: {k} is a whole number')
        out[k] = v
    for g in gpus:
        if not isinstance(g, dict) or g.get('vendor') not in GPU_VENDORS:
            raise ValueError('found: each GPU is {vendor, name, memory_mb}')
        mem = g.get('memory_mb')
        if mem is not None and (type(mem) is not int or not 0 <= mem <= 4194304):
            raise ValueError('found: a GPU memory_mb is a whole number of MB')
        out['gpus'].append(dict(vendor=g['vendor'], name=_text(g.get('name')) or g['vendor'], memory_mb=mem, shared=g.get('shared') is True))
    for s in services:
        if not isinstance(s, dict) or s.get('kind') not in SERVICE_KINDS:
            raise ValueError('found: each service is {kind, port, models}')
        port, models = s.get('port'), s.get('models') or []
        if type(port) is not int or not 1 <= port <= 65535 or not isinstance(models, list):
            raise ValueError('found: a service port is a number and models a list')
        kept = [_text(m, 120) for m in models[:MAX_MODELS] if isinstance(m, str) and _text(m, 120)]
        out['services'].append(dict(kind=s['kind'], port=port, models=list(dict.fromkeys(kept))))
    return out


def _look_on(c):
    r = c.execute('SELECT value FROM meta WHERE key=?', (LOOK_META,)).fetchone()
    return bool(r and r[0] == '1')


def setup_found_report(device_id, found: dict | None = None, tested: list | None = None, jobs_done: list | None = None):
    """Device: without `found`, says whether the owner lets computers look for AI on themselves and whether this key should look now
    ({look, look_now, every, tests}: look_now when its last report is LOOK_EVERY old or an owner pressed Rescan since; tests: the tests an
    owner asked this key to run, [{id, kind, port, model}]). With `found`, keeps this key's report (only when allowed): {gpus: [{vendor, name,
    memory_mb, shared}], gpu_containers, services: [{kind, port, models}], os, arch, cpus, memory_mb, disk_free_gb}. With `tested`, records
    results of this key's own tests: [{id, ok, seconds, tokens, error}]. 1.147.0: the answer also has limits ({paused, quiet_start,
    quiet_end, keep_alive_minutes, max_download_gb}) and jobs ([{id, action: details|pull|remove, model}]); jobs_done reports them
    (hubstore/setup_models.py). Nothing here routes work: the Setup and routing screen shows it and the owner decides."""
    if not device_id or device_id == 'web':
        raise Forbidden('setup_found_report is for a computer key')
    with connect() as c:
        look = _look_on(c)
        now = time.time()
        if tested is not None:
            _record_tests(c, device_id, tested, now)
        if jobs_done is not None:
            from hubstore import setup_models
            setup_models.record_jobs(c, device_id, jobs_done, now)
        if found is None:
            row = c.execute('SELECT observed FROM setup_found WHERE device=?', (device_id,)).fetchone()
            r = c.execute('SELECT value FROM meta WHERE key=?', (RESCAN_META,)).fetchone()
            asked = float(r[0]) if r and r[0] else 0.0
            due = not row or now - row[0] >= LOOK_EVERY or asked > row[0]
            c.execute('DELETE FROM setup_tests WHERE done IS NULL AND asked<?', (now - TEST_DAYS * 86400,))
            from hubstore import setup_models
            limits = setup_models.limits_for_device(c, device_id)
            busy = not look or limits['paused']   # 1.147.0: a paused computer gets no tests and no model jobs
            tests = [] if busy else [dict(id=t[0], kind=t[1], port=t[2], model=t[3]) for t in c.execute(
                'SELECT id,kind,port,model FROM setup_tests WHERE device=? AND done IS NULL ORDER BY asked', (device_id,))]
            jobs = [] if busy else setup_models.jobs_for_device(c, device_id, now)
            return dict(look=look, look_now=look and due, every=LOOK_EVERY, tests=tests, jobs=jobs, limits=limits)
        if not look:
            return dict(look=False, look_now=False, every=LOOK_EVERY, kept=False)
        kept = _validated(found)
        report = json.dumps(kept, sort_keys=True)
        shape = json.dumps({k: v for k, v in kept.items() if k != 'disk_free_gb'}, sort_keys=True)   # free disk moves all the time
        prev = c.execute('SELECT report,hidden FROM setup_found WHERE device=?', (device_id,)).fetchone()
        same = False
        if prev:
            try:
                same = json.dumps({k: v for k, v in json.loads(prev['report']).items() if k != 'disk_free_gb'}, sort_keys=True) == shape
            except ValueError:
                same = False
        hidden = prev['hidden'] if same else ''   # something new shows again
        c.execute("""INSERT INTO setup_found(device,observed,report,hidden) VALUES(?,?,?,?)
                     ON CONFLICT(device) DO UPDATE SET observed=excluded.observed,report=excluded.report,hidden=excluded.hidden""",
                  (device_id, now, report, hidden))
        c.execute('DELETE FROM setup_found WHERE observed<?', (now - DROP_DAYS * 86400,))
    return dict(look=True, look_now=False, every=LOOK_EVERY, kept=True)


def _record_tests(c, device_id, tested, now):
    if not isinstance(tested, list) or len(tested) > MAX_PENDING:
        raise ValueError(f'tested: at most {MAX_PENDING} results')
    for t in tested:
        if not isinstance(t, dict) or not isinstance(t.get('id'), str):
            raise ValueError('tested: each result is {id, ok, seconds, tokens, error}')
        secs, toks = t.get('seconds'), t.get('tokens')
        res = dict(ok=t.get('ok') is True,
                   seconds=round(float(secs), 2) if isinstance(secs, (int, float)) and not isinstance(secs, bool) and 0 <= secs <= 3600 else None,
                   tokens=toks if type(toks) is int and 0 <= toks <= 100000 else None, error=_text(t.get('error'), 160))
        c.execute('UPDATE setup_tests SET done=?,result=? WHERE id=? AND device=? AND done IS NULL',
                  (now, json.dumps(res, sort_keys=True), t['id'], device_id))   # only this key's own, still open tests


def tests_by_key(c, now):
    """{key id: [{id, kind, model, asked, done, ok, seconds, tokens, tokens_per_second, error}]}, newest first, for the collector."""
    out = {}
    for tid, dev, kind, model, asked, done, result in c.execute(
            'SELECT id,device,kind,model,asked,done,result FROM setup_tests ORDER BY asked DESC'):
        try:
            r = json.loads(result) if result else {}
        except ValueError:
            r = {}
        rate = round(r['tokens'] / r['seconds'], 1) if r.get('tokens') and r.get('seconds') else None
        out.setdefault(dev, []).append(dict(id=tid, kind=kind, model=model, asked_ago=max(0, int(now - asked)),
            done_ago=max(0, int(now - done)) if done else None, ok=r.get('ok'), seconds=r.get('seconds'), tokens=r.get('tokens'),
            tokens_per_second=rate, error=r.get('error', '')))
    return out


def setup_test_request(computer: str, kind: str, model: str):
    """Admin (owner): ask one computer to test one model on a model service it found (its id from Setup and routing, the service kind and one
    of the models it listed). At its next check-in (about 10 minutes) it sends that service one tiny fixed prompt on its own loopback address
    and reports whether an answer came, how long it took and how many tokens; the answer itself is not kept. Looking must be on."""
    if not isinstance(computer, str) or not computer or len(computer) > 200:
        raise ValueError('computer: a computer id from Setup and routing')
    if kind not in SERVICE_KINDS or not isinstance(model, str) or not model or len(model) > 120:
        raise ValueError('kind: a found service kind; model: one of the models it listed')
    with connect() as c:
        if not _look_on(c):
            raise ValueError('Looking for AI on computers is off: turn it on first')
        from hubstore.formats import _pc
        keys = [r[0] for r in c.execute('SELECT id,fingerprint FROM tokens') if r[0] == computer or (r[1] and _pc(r[1]) == computer)]
        hit = None
        for dev, rep in c.execute('SELECT device,report FROM setup_found ORDER BY observed DESC'):
            if dev not in keys:
                continue
            try:
                services = json.loads(rep).get('services') or []
            except ValueError:
                continue
            for sv in services:
                if sv.get('kind') == kind and model in (sv.get('models') or []):
                    hit = (dev, sv['port'])
                    break
            if hit:
                break
        if not hit:
            raise ValueError('That computer has not reported that model on that service: Rescan, then try again')
        dev, port = hit
        old = c.execute('SELECT id FROM setup_tests WHERE device=? AND kind=? AND model=? AND done IS NULL', (dev, kind, model)).fetchone()
        if old:
            return dict(id=old[0], asked=True, within_minutes=10, already=True)
        if c.execute('SELECT COUNT(*) FROM setup_tests WHERE device=? AND done IS NULL', (dev,)).fetchone()[0] >= MAX_PENDING:
            raise ValueError(f'That computer already has {MAX_PENDING} tests waiting')
        tid = 'st_' + secrets.token_hex(8)
        c.execute('INSERT INTO setup_tests(id,device,kind,port,model,asked) VALUES(?,?,?,?,?,?)', (tid, dev, kind, port, model, time.time()))
        c.execute('DELETE FROM setup_tests WHERE device=? AND id NOT IN (SELECT id FROM setup_tests WHERE device=? ORDER BY asked DESC LIMIT 20)',
                  (dev, dev))
    return dict(id=tid, asked=True, within_minutes=10)


def found_by_key(c, now):
    """{key id: report with observed, age and stale}: for the collector (hubstore/setup_discovery.py). Hidden reports are left out."""
    out = {}
    for dev, observed, rep, hidden in c.execute('SELECT device,observed,report,hidden FROM setup_found'):
        if hidden:
            continue
        try:
            d = json.loads(rep)
        except ValueError:
            continue
        out[dev] = dict(d, observed=observed, age=max(0, int(now - observed)), stale=now - observed > FOUND_DAYS * 86400)
    return out


def setup_look_set(on: bool):
    """Admin (owner): let computers look for AI on themselves (GPUs, Docker GPU access, model services on their own loopback address) and
    report it here, or stop them (false, the default). Turning it off also forgets every report."""
    if not isinstance(on, bool):
        raise ValueError('on must be true or false')
    with connect() as c:
        c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (LOOK_META, '1' if on else '0'))
        if not on:
            c.execute('DELETE FROM setup_found')
            c.execute('DELETE FROM setup_tests')
            from hubstore import setup_models
            setup_models.forget_all(c)   # 1.147.0: waiting model jobs go too; models already downloaded stay where they are
    return dict(look=on)


def setup_rescan():
    """Admin: ask every computer to look again at its next check-in (about 10 minutes), when looking is on. Changes nothing else."""
    with connect() as c:
        if not _look_on(c):
            raise ValueError('Looking for AI on computers is off: turn it on first')
        c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (RESCAN_META, repr(time.time())))
    return dict(asked=True, within_minutes=10)


def setup_found_forget(computer: str, hide: bool = False):
    """Admin: forget what one computer (its id from Setup and routing) or one of its keys reported (hide=false), or keep it off the screen
    until that computer reports something new (hide=true). Changes no setting and nothing on the computer."""
    if not isinstance(computer, str) or not computer or len(computer) > 200:
        raise ValueError('computer: a computer id from Setup and routing')
    if not isinstance(hide, bool):
        raise ValueError('hide must be true or false')
    with connect() as c:
        from hubstore.formats import _pc
        keys = [r[0] for r in c.execute('SELECT id,fingerprint FROM tokens') if r[0] == computer or (r[1] and _pc(r[1]) == computer)]
        if not keys:
            raise ValueError('No such computer')
        marks = ','.join('?' * len(keys))
        if hide:
            n = c.execute(f"UPDATE setup_found SET hidden='1' WHERE device IN ({marks})", keys).rowcount
        else:
            n = c.execute(f'DELETE FROM setup_found WHERE device IN ({marks})', keys).rowcount
            c.execute(f'DELETE FROM setup_tests WHERE device IN ({marks})', keys)
            from hubstore import setup_models
            setup_models.forget(c, keys)
    return dict(computer=computer, changed=n, hidden=hide)


def look_on():
    with connect() as c:
        return _look_on(c)
