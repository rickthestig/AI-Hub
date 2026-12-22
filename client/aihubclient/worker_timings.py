"""How long each Docker worker attempt spends in each step (client aihub-1.71.0, Docker plan "Measure first").

Each board attempt run in a Docker worker (project_worker._run) is timed step by step: prepare (model, key file and stack checks), workspace
(network, verified checkout, task file), start (`docker compose up --wait` until the three containers are on the task network), work (the
agent's own run), stop (`docker compose down`) and result (reading the report and patch). The Docker commands the attempt ran are counted
too. One line per attempt goes to worker-timings.jsonl beside the client's config: when, work or review, the model, how it ended, the
seconds for each step, the Docker command count, the worker image's id and whether this computer had run that image before (a cold start
pays for the first use of a new image). No prompt, answer, path, key or sign-in is kept, so the file is safe to share.

Client aihub-1.76.0 adds, inside start: the wait for free memory and for a start slot (worker_budget.py, both off unless agent.json sets
them), the OpenCode container's seconds from starting to its first passing health check (to_ready) and from that check to Compose returning
(probe_lag); attempts that used the opt-in fast startup probe are summed apart, so the two probes can be compared.

`aihub.py worker-timings` prints the median and the 95th percentile of each step, warm and cold runs apart, so a change can be compared
before and after on the same computer (the plan asks for 30 warm runs per case). `--json` prints the raw lines, `--clear` empties the file.
"""
import contextlib
import json
import os
from pathlib import Path
import threading
import time

FILE = 'worker-timings.jsonl'
KEEP = 2000   # lines kept; older ones are dropped
STEPS = ('prepare', 'workspace', 'start', 'work', 'stop', 'result')
# aihub-1.76.0 (Docker plan priorities 4 and 6): inside start, the wait for free memory and for a start slot (worker_budget.py), the
# OpenCode container's time from starting to its first passing health check, and from that check to Compose returning (the probe's lag).
EXTRA = ('memory_wait', 'start_queue', 'to_ready', 'probe_lag')
_local = threading.local()
_file_lock = threading.Lock()
_where = {'path': None}


def attach(hub):
    """Keep the file beside the client's config (only when the hub object has a real config path)."""
    config = getattr(hub, 'CONFIG', None)
    if isinstance(config, Path):
        _where['path'] = config.with_name(FILE)


def counted():
    """Called by development.docker and the attempt's Compose runs: one more Docker command for the attempt on this thread."""
    timer = getattr(_local, 'timer', None)
    if timer is not None:
        timer.docker += 1


class Timer:
    def __init__(self, role, model):
        self.role, self.model = role, model
        self.started = time.monotonic()
        self.last = self.started
        self.steps = {}
        self.docker = 0
        self.image = ''
        self.extra = {}   # aihub-1.76.0: EXTRA figures, and probe ('default' or 'fast')

    def mark(self, step):
        now = time.monotonic()
        self.steps[step] = round(self.steps.get(step, 0) + now - self.last, 2)
        self.last = now


@contextlib.contextmanager
def attempt(hub, role, model):
    """Time one attempt on this thread. Yields the Timer; the line is written however the attempt ends."""
    attach(hub)
    timer = Timer(role, model)
    before = getattr(_local, 'timer', None)
    _local.timer = timer
    outcome = 'ok'
    try:
        yield timer
    except BaseException as error:
        outcome = type(error).__name__
        raise
    finally:
        _local.timer = before
        with contextlib.suppress(OSError, ValueError, TypeError):
            _write(timer, outcome)


def current():
    return getattr(_local, 'timer', None)


def mark(step):
    timer = current()
    if timer is not None:
        timer.mark(step)


def _lines(path):
    try:
        text = path.read_text(encoding='utf-8')
    except (OSError, UnicodeError):
        return []
    out = []
    for line in text.splitlines():
        with contextlib.suppress(ValueError):
            row = json.loads(line)
            if isinstance(row, dict):
                out.append(row)
    return out


def _write(timer, outcome):
    path = _where['path']
    if path is None:
        return
    with _file_lock:
        rows = _lines(path)
        seen = {r.get('image') for r in rows if r.get('image')}
        row = dict(at=int(time.time()), role=timer.role, model=timer.model, outcome=outcome, steps=timer.steps,
                   total=round(time.monotonic() - timer.started, 2), docker=timer.docker, image=timer.image[:80],
                   cold=bool(timer.image) and timer.image not in seen)
        row.update({k: v for k, v in timer.extra.items() if k in EXTRA and isinstance(v, (int, float))})
        if timer.extra.get('probe') in ('default', 'fast'):
            row['probe'] = timer.extra['probe']
        rows = (rows + [row])[-KEEP:]
        tmp = path.with_name(path.name + '.tmp')
        tmp.write_text(''.join(json.dumps(r, sort_keys=True) + '\n' for r in rows), encoding='utf-8')
        with contextlib.suppress(OSError):
            os.chmod(tmp, 0o600)
        os.replace(tmp, path)


def _pct(values, p):
    values = sorted(values)
    if not values:
        return None
    k = (len(values) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(values) - 1)
    return round(values[lo] + (values[hi] - values[lo]) * (k - lo), 2)


def summary(rows):
    """{(role, 'warm' or 'cold'): {'runs': n, step: (median, p95), 'docker': (median, p95)}} over the attempts that ended ok."""
    groups = {}
    for r in rows:
        if r.get('outcome') != 'ok':
            continue
        kind = ('cold' if r.get('cold') else 'warm') + (', fast probe' if r.get('probe') == 'fast' else '')   # aihub-1.76.0: compared apart
        groups.setdefault((r.get('role', 'work'), kind), []).append(r)
    out = {}
    for key, group in sorted(groups.items()):
        entry = {'runs': len(group)}
        for step in (*STEPS, 'total'):
            values = [r['total'] if step == 'total' else (r.get('steps') or {}).get(step) for r in group]
            values = [v for v in values if isinstance(v, (int, float))]
            if values:
                entry[step] = (_pct(values, 0.5), _pct(values, 0.95))
        for extra in EXTRA:
            values = [r.get(extra) for r in group if isinstance(r.get(extra), (int, float))]
            if values:
                entry[extra] = (_pct(values, 0.5), _pct(values, 0.95))
        values = [r.get('docker') for r in group if isinstance(r.get('docker'), int)]
        if values:
            entry['docker'] = (_pct(values, 0.5), _pct(values, 0.95))
        out[key] = entry
    return out


def main(hub, argv):
    import argparse
    parser = argparse.ArgumentParser(prog='aihub.py worker-timings',
                                     description='How long Docker worker attempts on this computer spent in each step (median and 95th percentile).')
    parser.add_argument('--json', action='store_true', help='print the raw lines')
    parser.add_argument('--clear', action='store_true', help='empty the file, to start a new measurement')
    args = parser.parse_args(argv)
    attach(hub)
    path = _where['path']
    if path is None:
        print('No client config here.')
        return 1
    if args.clear:
        with _file_lock, contextlib.suppress(FileNotFoundError):
            path.unlink()
        print('Cleared', path.name)
        return 0
    rows = _lines(path)
    if args.json:
        for r in rows:
            print(json.dumps(r, sort_keys=True))
        return 0
    failed = sum(1 for r in rows if r.get('outcome') != 'ok')
    print(f'{len(rows)} attempts in {path.name} ({failed} that did not finish are left out of the figures).')
    for (role, kind), entry in summary(rows).items():
        print(f"\n{role}, {kind}: {entry['runs']} runs (seconds: median / 95th percentile)")
        for step in (*STEPS, *EXTRA, 'total', 'docker'):
            if step in entry:
                med, p95 = entry[step]
                print(f"  {step + (' commands' if step == 'docker' else ''):16} {med} / {p95}")
    return 0
