"""Short-lived worker capability reports. A report describes one authenticated receiver key."""
import json

from hubstore.db import connect
from hubstore.environments import PROFILES
from hubstore.settings import HANDOFF_DAYS

FRESH_SECONDS = 240
REASONS = ('ready', 'missing', 'unavailable', 'denied', 'root', 'unsupported')

with connect() as c:
    c.execute("""CREATE TABLE IF NOT EXISTS worker_status(
        device TEXT PRIMARY KEY REFERENCES tokens(id) ON DELETE CASCADE,
        observed REAL NOT NULL, report TEXT NOT NULL)""")


def _validated(data):
    """Only persist bounded, structured fields. Never forward engine output or arbitrary extras."""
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
    roles = ('build','opencode','gateway')
    if isinstance(counts, dict) and all(type(counts.get(k)) is int and 0 <= counts[k] <= 10000 for k in roles):
        result['containers'] = {k: counts[k] for k in roles}
    return result


def record(c, device_id, capabilities, now):
    """Refresh unchanged reports at most twice a minute. Apply changed readiness immediately."""
    report = json.dumps(_validated(capabilities))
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
                              GROUP BY claimed_by""", (now - HANDOFF_DAYS * 86400, now)))
    out = []
    for label, key, observed, report in rows:
        data = json.loads(report)
        age = now - observed
        if not 0 <= age <= FRESH_SECONDS:
            data.update(ready=False, reason='stale')
        out.append(dict(data, label=label or 'Worker', age=max(0, int(age)), busy=busy.get(key, 0)))
    return out
