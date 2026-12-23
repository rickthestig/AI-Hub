"""Short-lived worker capability reports. A report describes one authenticated receiver key."""
import json

from hubstore.db import connect
from hubstore.environments import PROFILES, WORKER_MODELS, PLAN_MODELS
from hubstore.settings import HANDOFF_DAYS

FRESH_SECONDS = 240
REASONS = ('ready', 'missing', 'unavailable', 'denied', 'root', 'unsupported')

with connect() as c:
    c.execute("""CREATE TABLE IF NOT EXISTS worker_status(
        device TEXT PRIMARY KEY REFERENCES tokens(id) ON DELETE CASCADE,
        observed REAL NOT NULL, report TEXT NOT NULL)""")


def _validated(data, listed=()):
    """Only persist bounded, structured fields. Never forward engine output or arbitrary extras. `listed` (hub 1.216.0): the models of
    the providers on the hub's list that no client knows by itself (hubstore/worker_providers.py); a computer may report those too."""
    if not isinstance(data, dict):
        raise ValueError('Expected a worker capability report')
    ready, profiles, reason = data.get('ready'), data.get('profiles'), data.get('reason')
    cpus, memory, load = data.get('cpus'), data.get('memory_mb'), data.get('load')
    if (type(ready) is not bool or reason not in REASONS or ready != (reason == 'ready')
            or not isinstance(profiles, list) or len(profiles) > len(PROFILES)
            or any(profile not in PROFILES for profile in profiles)
            or type(cpus) is not int or not 0 <= cpus <= 4096
            or type(memory) is not int or not 0 <= memory <= 16777216
            or (load is not None and (type(load) not in (int, float) or not 0 <= load <= 100))):
        raise ValueError('Invalid worker capability report')
    counts = data.get('containers')
    result = dict(opencode_stack=data.get("opencode_stack") is True, ready=ready, reason=reason, profiles=sorted(set(profiles)) if ready else [],
                cpus=cpus, memory_mb=memory, load=load)
    if result['opencode_stack'] and data.get('required_review') is True:
        result['required_review']=True
    roles = ('build','opencode','gateway')
    if isinstance(counts, dict) and all(type(counts.get(k)) is int and 0 <= counts[k] <= 10000 for k in roles):
        result['containers'] = {k: counts[k] for k in roles}
    image = data.get('worker_image')   # hub 1.130.0 (client aihub-1.63.0): the worker image's tools version and the stack folder's
    if (result['opencode_stack'] and isinstance(image, dict) and type(image.get('up_to_date')) is bool
            and all(type(image.get(k)) is int and 0 <= image[k] <= 99 for k in ('tools', 'wanted'))):
        result['worker_image'] = {k: image[k] for k in ('tools', 'wanted', 'up_to_date')}
    models = data.get('models')   # hub 1.137.0 (client aihub-1.67.0): the models this computer's worker can run, from the fixed lists only
    if result['opencode_stack'] and isinstance(models, list) and len(models) <= 20 + len(listed):
        known = WORKER_MODELS + PLAN_MODELS + tuple(listed)
        kept = [m for m in dict.fromkeys(models) if isinstance(m, str) and m in known]
        if kept:
            result['models'] = kept
    stack = data.get('stack')   # hub 1.136.0 (client aihub-1.66.0): how the last update of the stack folder and worker image went
    if result['opencode_stack'] and isinstance(stack, dict):
        kept = _stack(stack)
        if kept:
            result['stack'] = kept
    return result


STACK_STATES = ('current', 'updated', 'kept', 'busy', 'failed', 'off')
IMAGE_STATES = ('ok', 'rebuilt', 'failed', 'skipped')


def _stack(stack):
    """The bounded part of a worker's stack report: state, the hub stack version it synced, when, a short note and the image result."""
    state, version, at = stack.get('state'), stack.get('version', ''), stack.get('at')
    if state not in STACK_STATES or not isinstance(version, str) or len(version) > 40 or type(at) not in (int, float) or not 0 <= at <= 4e9:
        return None
    out = dict(state=state, version=''.join(ch for ch in version if ch.isalnum()), at=int(at))
    note = stack.get('note')
    if isinstance(note, str) and note.strip():
        out['note'] = ' '.join(note.split())[:200]
    if stack.get('image') in IMAGE_STATES:
        out['image'] = stack['image']
    return out


def record(c, device_id, capabilities, now):
    """Refresh unchanged reports at most twice a minute. Apply changed readiness immediately."""
    from hubstore import worker_providers   # hub 1.216.0
    report = json.dumps(_validated(capabilities, worker_providers.custom_model_ids(c)))
    previous = c.execute('SELECT observed,report FROM worker_status WHERE device=?', (device_id,)).fetchone()
    if previous and previous['report'] == report and 0 <= now - previous['observed'] < 30:
        return
    c.execute("""INSERT INTO worker_status(device,observed,report) VALUES(?,?,?)
                 ON CONFLICT(device) DO UPDATE SET observed=excluded.observed,report=excluded.report
                 WHERE worker_status.observed<=excluded.observed""", (device_id, now, report))


def eligible(c, profile, now):
    """Return ready keys. Placement still enforces roster, access, model and availability rules."""
    return set(ready_reports(c, profile, now))


def ready_reports(c, profile, now):
    rows = c.execute("""SELECT w.device,w.report FROM worker_status w JOIN tokens t ON t.id=w.device
                        WHERE w.observed BETWEEN ? AND ? AND (t.expires IS NULL OR t.expires=0 OR t.expires>?)""",
                     (now - FRESH_SECONDS, now, now))
    reports = {key: json.loads(report) for key, report in rows}
    return {key: report for key, report in reports.items() if profile in report['profiles']}


def snapshot(c, now):
    """Owner dashboard. Only show key labels and validated data, even for stale reports."""
    rows = c.execute("""SELECT t.label,w.device,w.observed,w.report FROM worker_status w
                        JOIN tokens t ON t.id=w.device
                        WHERE t.expires IS NULL OR t.expires=0 OR t.expires>?
                        ORDER BY w.observed DESC,w.device LIMIT 50""", (now,)).fetchall()
    busy = dict(c.execute("""SELECT claimed_by,count(*) FROM prompt_handoffs
                              WHERE status='claimed' AND created>=? AND (lease_until=0 OR lease_until>?)
                              GROUP BY claimed_by""", (now - HANDOFF_DAYS * 86400, int(now))))   # 1.254.0: a whole number, as the column is on PostgreSQL
    out = []
    for label, key, observed, report in rows:
        data = json.loads(report)
        age = now - observed
        if not 0 <= age <= FRESH_SECONDS:
            data.update(ready=False, reason='stale')
        out.append(dict(data, label=label or 'Worker', age=max(0, int(age)), busy=busy.get(key, 0)))
    return out
