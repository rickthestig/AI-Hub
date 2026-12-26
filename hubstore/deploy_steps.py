"""Where a deploy stands, step by step (hub 1.159.0; December 20 review, reliability item 1; docs/test-gate.md).

A save is not a release: it is saved, then its home computer pulls it, tests it and puts it live. deploy_status said live, waiting or failed;
this module says which of the four steps each home is at for a revision, and which one failed, from what the home's task printed:

- The deploy gate (deploy/home-deploy.py, 1.159.0) prints "AIHUB-STEP <step> <state> [detail]" lines (snapshot, tests, portal, image,
  staging, live). An older gate prints none, so its own lines are read instead: "Ran N tests ... OK", "FAILED (", a test run's
  TimeoutExpired, "Staging passed", "Deployed revision".
- saved: the revision exists. pulled: the home pulled it (deploy_heads.pulled, or "Pulled revision"). tested: the tests passed, failed (with
  why), were skipped for a documentation-only save, or are running. live: deploy_status's own state. While a home applies it (deploying),
  the first step that is not over is the one running, and those after it wait.
- failed_step names the first step that failed, with its detail ("tests: out of time after 600 s"), so Home can say it in one line.

deploy_pipelines (Home, Deploys) gives the latest revision of each project with a home computer, for admins. Reads only; no new tables."""
import re

from hubstore.db import connect

STEP_RE = re.compile(r'^AIHUB-STEP (\w+) (\w+)(?: (.*))?$', re.M)
TEST_STEPS = ('tests', 'portal')
AFTER_TEST = ('image', 'staging', 'live')


def _old_gate(log):
    """{tests: (state, detail), later: (step, state, detail)} read from a gate that prints no step lines."""
    tests = later = None
    if re.search(r'TimeoutExpired: Command .*unittest', log):
        m = re.search(r'timed out after (\d+) seconds', log)
        tests = ('failed', f'out of time after {m.group(1)} s' if m else 'out of time')
    elif re.search(r'^FAILED \(', log, re.M):
        m = re.findall(r'^FAILED \((.*)\)$', log, re.M)
        tests = ('failed', m[-1] if m else '')
    elif re.search(r'^Ran \d+ tests? in .*\n+OK\b', log, re.M):
        tests = ('passed', '')
    if 'Staging passed' in log: later = ('staging', 'passed', '')
    if re.search(r'^Deployed revision \d+', log, re.M): later = ('live', 'done', '')
    return tests, later


def steps_from_log(log, revision=None):
    """[(step, state, detail)] in the order printed, from the new gate's lines or, failing that, an older gate's own words. With the
    revision the log is for, only the lines after the gate's own "AIHUB-STEP snapshot done revision N" count: the gate's tests print step
    lines of their own (1.160.0)."""
    log = log or ''
    if revision:
        mark = [m.start() for m in re.finditer(rf'^AIHUB-STEP snapshot done revision {int(revision)}\b', log, re.M)]
        log = log[mark[-1]:] if mark else re.sub(r'^AIHUB-STEP .*$', '', log, flags=re.M)
    found = [(s, st, (d or '').strip()) for s, st, d in STEP_RE.findall(log)]
    if found: return found
    tests, later = _old_gate(log or '')
    out = []
    if tests: out.append(('tests',) + tests)
    if later: out.append(later)
    return out


def pipeline(revision, home, log='', log_revision=None):
    """The four steps for one home: [{step, state, detail}] and failed_step ('' when nothing failed). home is one of deploy_status's homes;
    log_revision is the revision the log's task applied (its step lines are read only from that revision's own snapshot line on)."""
    state = home.get('state')
    pulled = (home.get('pulled_revision') or 0) >= revision or (home.get('live_revision') or 0) >= revision
    printed = steps_from_log(log, log_revision)
    tested = dict(state='waiting', detail='')
    failed = ''
    for step, st, detail in printed:
        if step in TEST_STEPS:
            if st in ('failed',):
                tested = dict(state='failed', detail=detail); failed = failed or f'{step}: {detail}'.rstrip(': ')
            elif st in ('passed', 'skipped') and tested['state'] != 'failed':
                tested = dict(state=st, detail=detail)
            elif st == 'running' and tested['state'] == 'waiting':
                tested = dict(state='running', detail='')
        elif step in AFTER_TEST and st == 'failed':
            failed = failed or f'{step}: {detail}'.rstrip(': ')
            if tested['state'] in ('waiting', 'running'): tested = dict(state='passed', detail='')
        elif step in AFTER_TEST and st in ('passed', 'built', 'done') and tested['state'] in ('waiting', 'running'):
            tested = dict(state='passed', detail='')
    if state == 'live':
        if tested['state'] in ('waiting', 'running'): tested = dict(state='passed', detail='')
        live = dict(state='done', detail='')
    elif state == 'failed':
        live = dict(state='failed', detail='')
        if not failed: failed = 'tests: ' + tested['detail'] if tested['state'] == 'failed' else 'deploy: see the log'
    elif state == 'deploying':   # one step at a time: pulled, then tested, then live
        pulled = pulled or tested['state'] != 'waiting'
        if pulled and tested['state'] == 'waiting': tested = dict(state='running', detail='')
        live = dict(state='running' if tested['state'] in ('passed', 'skipped') else 'waiting', detail='')
    else:
        live = dict(state=state or 'unknown', detail='')
    rows = [dict(step='saved', state='done', detail=f'revision {revision}'),
            dict(step='pulled', state='done' if pulled else 'running' if state == 'deploying' else 'waiting', detail=''),
            dict(step='tested', **tested), dict(step='live', **live)]
    return dict(steps=rows, failed_step=failed if state == 'failed' else '')


def deploy_pipelines(limit: int = 12):
    """Admin (Home, Deploys): for each project with a home computer, newest first, its latest revision's steps on each home: saved, pulled,
    tested and live, and the step that failed. Projects a person may not read are left out by the portal's own rules (admins only)."""
    from hubstore.deploys import deploy_status
    limit = max(1, min(50, int(limit)))
    with connect() as c:
        ids = [r[0] for r in c.execute('''SELECT p.id FROM projects p WHERE EXISTS (SELECT 1 FROM homes h WHERE h.project=p.id)
                                         ORDER BY p.updated DESC LIMIT ?''', (limit,))]
        names = {r[0]: r[1] for r in c.execute('SELECT id,name FROM projects')}
    out = []
    for pid in ids:
        try: st = deploy_status(pid)
        except Exception: continue
        out.append(dict(project=pid, name=names.get(pid, pid), revision=st['revision'], state=st['state'],
                        homes=[dict(device=h['device'], label=h.get('label') or h['device'], state=h['state'], steps=h.get('steps', []),
                                    failed_step=h.get('failed_step', ''),
                                    parts=h.get('parts') if (h.get('parts') or {}).get('coming') else None) for h in st['homes']]))
    return dict(projects=out)
