"""What this computer knows about its agents' usage limits, and telling the hub when one ran out (client aihub-1.34.0, hub 1.81.0).

modelswitch keeps these in its state folder (~/.local/state/ai-hub):
  usage-left.json   Claude Code's meters as its status line last read them (five_hour, seven_day, spend_limit: percent left and reset time)
  low/*.json        a watched meter that ran low in a session (what was left and when it resets)
  switch-state.json each switch: which agent stopped, why, and when switching back is offered
`modelswitch.py usage` shows them per agent and says whether an agent is out now and until when; with --report it tells the hub (usage_limit_hit),
so the board and task routing hand that agent no work until it resets. On a hub for one person that counts on every computer (one plan: the
others are most likely out too); on a hub for more than one person, on that person's computers and apps only. An agent that takes over work
because the previous one ran out is asked to run it (switch_back.continuation_prompt); the switch itself reports too (switch_back.switch).
"""
import contextlib
import json
import time

METERS = ('five_hour', 'seven_day', 'spend_limit')
LABELS = {'five_hour': '5-hour', 'seven_day': '7-day', 'spend_limit': 'spend', 'credits': 'credits'}
FRESH = 3600          # meters read longer ago than this say nothing about now
RECENT = 3 * 86400    # switches and low flags older than this are left out
NO_RESET_HOURS = 5    # a switch for running out with no known reset counts this long (the hub's usage_hours default)
EMPTY = 1.0           # a meter at or under this percent left is out


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _load(ms, path):
    try:
        d = ms.aihub.load(path)
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _when(t):
    return time.strftime('%Y-%m-%d %H:%M', time.localtime(t)) if t else 'unknown'


def stats(ms, agent='', now=None):
    """{agent: {'meters', 'meters_at', 'low', 'switches', 'out', 'resets_at', 'why'}} from this computer's state folder; with agent, that one only
    (empty when nothing was seen for it)."""
    now = time.time() if now is None else now
    out = {}

    def entry(name):
        return out.setdefault(name, {'meters': {}, 'meters_at': None, 'low': [], 'switches': [], 'out': False, 'resets_at': None, 'why': ''})

    left = _load(ms, ms.STATE_DIR / 'usage-left.json')
    at = _num(left.get('at'))
    if isinstance(left.get('meters'), dict):  # what the status line read (client aihub-1.34.0 keeps it)
        meters = left['meters']
    elif isinstance(left.get('sent'), dict):  # an older client kept only the percent left
        meters = {k: {'left': v, 'resets_at': None} for k, v in left['sent'].items()}
    else:
        meters = {}
    meters = {k: {'left': _num(m.get('left')), 'resets_at': _num(m.get('resets_at'))} for k, m in meters.items()
              if k in METERS and isinstance(m, dict) and _num(m.get('left')) is not None}
    if at and meters and now - at < RECENT:
        e = entry('claude')  # only Claude Code's status line reports meters
        e['meters'], e['meters_at'] = meters, at
    with contextlib.suppress(OSError):
        for path in sorted(ms.LOW_DIR.glob('*.json')) if ms.LOW_DIR.exists() else []:
            rec = _load(ms, path)
            if rec.get('kind') in METERS and _num(rec.get('at')) and now - rec['at'] < RECENT:
                entry('claude')['low'].append({'kind': rec['kind'], 'left': _num(rec.get('left')), 'resets_at': _num(rec.get('resets_at')),
                                               'at': rec['at']})
    conf = {}
    with contextlib.suppress(Exception):
        conf = ms.load_config()
    for rec in _load(ms, ms.STATE_FILE).values():
        if not isinstance(rec, dict) or not isinstance(rec.get('from'), str) or not rec['from'] or not _num(rec.get('at')):
            continue
        if now - rec['at'] >= RECENT:
            continue
        origin = rec.get('origin') if isinstance(rec.get('origin'), dict) else {}
        reason = str(rec.get('reason') or '')
        ran_out = False
        with contextlib.suppress(Exception):
            ran_out = bool(conf) and ms.out_of_usage(conf, reason)
        entry(rec['from'])['switches'].append({'at': rec['at'], 'reason': reason, 'ran_out': ran_out,
                                               'back_at': _num(origin.get('back_at')) if origin.get('agent') == rec['from'] else None})
    for name, e in out.items():
        until, why = [], []
        if e['meters_at'] and now - e['meters_at'] < FRESH:
            for k, m in e['meters'].items():
                if m['left'] <= EMPTY and (m['resets_at'] is None or m['resets_at'] > now):
                    until.append(m['resets_at'])
                    why.append(f"its {LABELS[k]} limit is used up")
        for f in e['low']:
            if f['left'] is not None and f['left'] <= EMPTY and f['resets_at'] and f['resets_at'] > now:
                until.append(f['resets_at'])
                why.append(f"its {LABELS[f['kind']]} limit ran out")
        for s in e['switches']:
            if not s['ran_out']:
                continue
            if s['back_at'] and s['back_at'] > now:
                until.append(s['back_at'])
                why.append(f"it ran out at {_when(s['at'])} ({s['reason']})")
            elif not s['back_at'] and now - s['at'] < NO_RESET_HOURS * 3600:
                until.append(None)
                why.append(f"it ran out at {_when(s['at'])} ({s['reason']}), reset time unknown")
        if until:
            known = [u for u in until if u]
            e['out'], e['resets_at'], e['why'] = True, (max(known) if known else None), '; '.join(dict.fromkeys(why))
    if agent:
        return {agent: out[agent]} if agent in out else {}
    return out


def report(ms, agent, resets_at=None, meters=None, timeout=10):
    """Tell the hub that `agent` ran out of usage here. Returns a line saying where it counts (from the hub)."""
    if not ms.aihub.CONFIG.exists():
        return 'This computer is not set up with an AI Hub (aihub.py setup), so nothing was reported'
    args = {'agent': agent, 'resets_at': float(resets_at) if resets_at else 0}
    clean = {k: {'left': round(max(0.0, min(100.0, m['left'])), 1), 'resets_at': m.get('resets_at')} for k, m in (meters or {}).items()
             if k in METERS and isinstance(m, dict) and _num(m.get('left')) is not None}
    if clean:
        args['meters'] = clean
    try:
        r = ms.aihub.api('usage_limit_hit', _retries=False, _timeout=timeout, **args)
    except RuntimeError as e:
        if 'Unknown operation' not in str(e):
            raise
        ms.aihub.api('usage_report', _retries=False, _timeout=timeout, agent=agent, resets=float(resets_at) if resets_at else None)
        return f'Told the hub that {agent} ran out (the hub is older than 1.81.0: the report counts for this computer only)'
    return (r or {}).get('counts') or (r or {}).get('note') or f'Told the hub that {agent} ran out'


def describe(name, e, now=None):
    """Lines about one agent for `modelswitch.py usage`."""
    now = time.time() if now is None else now
    lines = [f"{name}: " + (f"out of usage until {_when(e['resets_at'])}" if e['out'] and e['resets_at'] else
                            'out of usage, reset time unknown' if e['out'] else 'not out of usage, as far as this computer knows')]
    if e['out']:
        lines.append('  why: ' + e['why'])
    if e['meters']:
        age = '' if not e['meters_at'] else f" (read {_when(e['meters_at'])}{', stale' if now - e['meters_at'] >= FRESH else ''})"
        lines.append('  meters' + age + ': ' + ', '.join(f"{LABELS[k]} {m['left']:.0f}% left" + (f", resets {_when(m['resets_at'])}" if m['resets_at'] else '')
                                                       for k, m in e['meters'].items()))
    for f in e['low'][-3:]:
        lines.append(f"  ran low at {_when(f['at'])}: {LABELS[f['kind']]} {f['left'] if f['left'] is not None else '?'}% left" +
                     (f", resets {_when(f['resets_at'])}" if f['resets_at'] else ''))
    for s in e['switches'][-3:]:
        lines.append(f"  switched away at {_when(s['at'])} ({s['reason']})" + (f", switching back offered at {_when(s['back_at'])}" if s['back_at'] else ''))
    return lines


def cmd_usage(ms, args):
    """modelswitch.py usage [--agent NAME] [--report] [--json]."""
    agent = (getattr(args, 'agent', '') or '').strip()
    found = stats(ms, agent)
    if getattr(args, 'json', False):
        print(json.dumps(found, indent=2))
    elif not found:
        print(f'Nothing on this computer says {agent} ran out of usage or ran low recently.' if agent else
              'No usage limits seen on this computer recently.')
    else:
        for name, e in sorted(found.items()):
            print('\n'.join(describe(name, e)))
    if not getattr(args, 'report', False):
        return 0
    outs = {n: e for n, e in found.items() if e['out']}
    if not outs:
        print('Nothing reported to the hub: no agent here is out of usage now.')
        return 0
    code = 0
    for name, e in sorted(outs.items()):
        try:
            print(report(ms, name, e['resets_at'], e['meters'] if e['meters_at'] and time.time() - e['meters_at'] < FRESH else None))
        except Exception as err:  # offline, or the hub refused it
            print(f'Could not tell the hub about {name}: {err}')
            code = 1
    return code
