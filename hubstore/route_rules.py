"""Roles and routing without code (hub 1.149.0; docs/setup-discovery.md, "Rules for where work goes"): section 3 part 1 of the
generalization plan (docs/generalization-plan.md). An owner sets, in Settings, General, Setup and routing, rules the board keeps when it hands
out work, and sees the effect in a dry run before anything is sent.

- Rules live at two levels: the hub's own and one per project. A project can only tighten the hub: where data may go is the stricter of the
  two (anywhere, or never to a cloud service: only agents that run a model on the computer itself or a server on your own network), allowed
  computers are both lists at once (an empty list means any), and each cap is the lower of the two. Preferences are not limits: a project's
  preferred routes for a role replace the hub's. A project setting that tries to loosen the hub is kept but shown as a conflict, and the
  hub's rule wins.
- Eligibility is worked out in the plan's order: the hub's rules (computers, where data may go), then the project's, then what the route can
  run (the board's own checks), then the budget, then whether it is ready now. Preferences only order what is left. A route that breaks a
  rule is skipped with the reason, in the preview and on the board alike; work with no eligible route waits on the board with that reason
  (never sent somewhere else), so local-only work waits rather than leave the computers it is allowed on.
- Roles: delegation (the leader breaking an item down), simple work (small tasks), complex work (big tasks), review and documentation (README
  refreshes). Summaries are written by the hub itself and need no route. Each role takes an ordered list of preferred routes (roster entry
  ids, any:agent@computer, leader:main or leader:fallback) and a cap on requests a day.
- Caps a day (UTC days): requests handed out (per role and in all), tokens reported, minutes of work and spend. Tokens and spend come from the
  usage the agents report (Usage and alerts); a project's minutes from the board's own step timings. Unknown pricing is not zero cost: with a
  spend cap set, unpriced tokens stop new work for the capped period. 0 means no cap.
- A computer paused in its local AI limits (hubstore/setup_models.py) takes no board work for its local models.
- The dry run (setup_route_dry_run) reads the hub's records only: it sends nothing, tests no provider and starts nothing.

New tables only; plain SQL (SQLite and PostgreSQL)."""
import json, re, time

from hubstore.db import connect

ROLES = ('delegation', 'simple', 'complex', 'review', 'documentation')
ROLE_NAMES = dict(delegation='Delegation', simple='Simple work', complex='Complex work', review='Review', documentation='Documentation')
DATA = ('anywhere', 'no_cloud')
DATA_TEXT = dict(anywhere='may go to any agent, cloud services included', no_cloud='never goes to a cloud service: only agents that run a model '
                 'on the computer itself or a server on your own network')
CAPS = ('requests_day', 'tokens_day', 'minutes_day', 'spend_day', 'spend_month', 'reserve_usd')
CAP_TEXT = dict(requests_day='requests a day', tokens_day='tokens a day', minutes_day='minutes of work a day', spend_day='spend a day (USD)', spend_month='spend a month (USD)', reserve_usd='reserve per assignment (USD)')
ID_RE = re.compile(r'^[A-Za-z0-9._:@|*-]{1,120}$')
PROJECT_RE = re.compile(r'^[A-Za-z0-9._-]{1,120}$')
MAX_COMPUTERS = 200; MAX_PREFER = 10; CACHE_SECONDS = 2.0
LOCAL = ('local', 'network')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS route_rules(scope TEXT PRIMARY KEY,rules TEXT NOT NULL,updated REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS route_sending(task TEXT PRIMARY KEY,expires REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS route_counts(day TEXT NOT NULL,project TEXT NOT NULL,role TEXT NOT NULL,n INTEGER NOT NULL,PRIMARY KEY(day,project,role));
 ''')

_cache = {}; _ucache = {}
ENTRY_HOOKS = []   # 1.247.0: function(c, task, entry, now) -> why this entry may not have this task, or '' (hubstore/cloud_agents.py)
BLOCK_HOOKS = []   # 1.175.0: function(c, task, now) -> why a project's own automation policy keeps the board from handing it out now, or '' (hubstore/automation_control.py)
def _hooked(c, t, now):
 for h in BLOCK_HOOKS:
  try: why = h(c, t, now)
  except Exception: why = ''
  if why: return why
 return ''

def held(c, t, now=None):
 """1.307.0: what keeps all of this task's work from starting now, whoever would do it (a pause, the project's policy, a price it reached), or ''. The board asks it
 once before it looks for an agent, so that its note says it once and not for every agent in turn."""
 return '' if t is None else _hooked(c, t, now or time.time())

def _blank(): return dict(data='', computers=[], roles={}, caps={})
def _day(now): return time.strftime('%Y-%m-%d', time.gmtime(now))
def _day_start(now): return float(int(now // 86400) * 86400)
def _f(t, k, d=''):
 try: v = t[k]
 except (KeyError, IndexError, TypeError): return d
 return d if v is None else v

def _read(c, scope):
 r = c.execute('SELECT rules FROM route_rules WHERE scope=?', (scope,)).fetchone()
 if not r: return _blank()
 try: d = json.loads(r['rules'])
 except ValueError: return _blank()
 out = _blank(); out.update({k: d[k] for k in out if k in d}); return out

def _rules(c, project):
 """The (hub, project) rules, cached for a moment: the board asks for every roster entry of every task on each look."""
 key = project or ''; now = time.monotonic(); hit = _cache.get(key)
 if hit and now - hit[0] < CACHE_SECONDS: return hit[1]
 got = (_read(c, 'hub'), _read(c, 'project:' + key) if key else _blank())
 _cache[key] = (now, got); return got

def effective(hub, proj):
 """The rules that hold for a project: the stricter where-data-may-go, both computer lists at once, the lower of each cap; preferences and
 role caps from the project where it set them. Returns (rules, conflicts): each conflict is a project setting that tried to loosen the hub."""
 conflicts = []
 data = 'no_cloud' if 'no_cloud' in (hub['data'], proj['data']) else 'anywhere'
 if hub['data'] == 'no_cloud' and proj['data'] == 'anywhere':
  conflicts.append("The project allows cloud services, but the hub keeps work off them: the hub's rule holds")
 hc, pc = list(hub['computers']), list(proj['computers'])
 if hc and pc:
  comp = [x for x in pc if x in hc]
  extra = [x for x in pc if x not in hc]
  if extra: conflicts.append('The project names computers the hub does not allow (' + ', '.join(extra[:5]) + '): they are left out')
  if not comp: conflicts.append("No computer is allowed by both the hub and the project: this project's work waits")
  none = not comp
 else:
  comp = hc or pc; none = False
 caps = {}
 for k in CAPS:
  a, b = hub['caps'].get(k) or 0, proj['caps'].get(k) or 0
  if k == 'reserve_usd':
   # Each scope reserves against its own monthly pool. The hub is always checked separately.
   value = b if proj['caps'].get('spend_month') else a
   if value: caps[k] = value
   continue
  if a and b and b > a: conflicts.append(f"The project's cap on {CAP_TEXT[k]} is above the hub's: the hub's {a:g} holds")
  vals = [v for v in (a, b) if v]
  if vals: caps[k] = min(vals)
 roles = {}
 for r in ROLES:
  h, p = hub['roles'].get(r) or {}, proj['roles'].get(r) or {}
  prefer = p.get('prefer') or h.get('prefer') or []
  rc = [v for v in ((h.get('caps') or {}).get('requests_day') or 0, (p.get('caps') or {}).get('requests_day') or 0) if v]
  roles[r] = dict(prefer=list(prefer), caps=dict(requests_day=min(rc)) if rc else {})
 return dict(data=data, computers=comp, no_computer=none, caps=caps, roles=roles), conflicts

def role_of(t):
 """The role of a board task, item or step: review, delegation (an item being broken down), documentation (a README refresh), complex (a
 big task) or simple."""
 if _f(t, 'status') == 'review' or _f(t, 'stage') == 'review': return 'review'
 if _f(t, 'kind') in ('item', 'product') or _f(t, 'stage') == 'breakdown': return 'delegation'
 if str(_f(t, 'title')).lower().startswith(('readme refresh', 'refresh the readme', 'full readme')): return 'documentation'
 return 'complex' if _f(t, 'size') == 'big' else 'simple'

def _destination(agent, model, base_url=''):
 from hubstore.setup_discovery import destination
 return destination(agent, model, base_url)

def judge(rules, usage, role, route):
 """'' when the effective rules let this route take work of this role, else the reason it may not. Pure: route needs id, agent, model,
 machine (the computer it runs on, '' when not known yet), destination (local, network, cloud or none) and, optionally, paused (its
 computer is paused in its local AI limits). usage: today's counts (usage_today)."""
 dest = route.get('destination') or _destination(route.get('agent', ''), route.get('model', ''))
 if rules.get('no_computer'): return 'no computer is allowed by both the hub and the project'
 comp = rules.get('computers') or []
 if comp and route.get('machine') and route['machine'] not in comp: return 'not on a computer the rules allow'
 if rules.get('data') == 'no_cloud' and dest not in LOCAL + ('none',): return 'the rules keep this work off cloud services'
 if route.get('paused') and dest == 'local': return 'its computer is paused (local AI limits)'
 why = over_cap(rules, usage, role)
 return why

def over_cap(rules, usage, role):
 """The cap today's usage has reached, or ''."""
 caps = rules.get('caps') or {}; u = usage or {}
 if u.get('hub_limits'):
  why = over_cap(u['hub_limits'], u['hub_usage'], role)
  if why: return 'hub: ' + why
 if caps.get('spend_month'):
  if 'month_spend' not in u: return 'monthly spending is unavailable'
  if u.get('month_incomplete'): return 'monthly reports may have expired: keep usage for at least 31 days'
  if u.get('month_unpriced'): return f"{u['month_unpriced']} tokens this month have no price (set a price in Usage and alerts)"
  if u['month_spend'] >= caps['spend_month']: return f"the monthly cap of ${caps['spend_month']:g} is reached ({u['month']})"
  reserve = caps.get('reserve_usd',0)
  if reserve:
   active = u.get('active_assignments',0)
   if round(u['month_spend'] + (active+1)*reserve, 10) > caps['spend_month']:
    return f"monthly budget cannot reserve ${reserve:g} for another assignment (${active*reserve:g} held for {active} active)"
 if caps.get('requests_day') and u.get('requests', 0) >= caps['requests_day']: return f"the cap of {caps['requests_day']} requests a day is reached"
 rc = ((rules.get('roles') or {}).get(role) or {}).get('caps') or {}
 if rc.get('requests_day') and (u.get('by_role') or {}).get(role, 0) >= rc['requests_day']:
  return f"the cap of {rc['requests_day']} {ROLE_NAMES[role].lower()} requests a day is reached"
 if caps.get('tokens_day') and u.get('tokens', 0) >= caps['tokens_day']: return f"the cap of {caps['tokens_day']} tokens a day is reached"
 if caps.get('minutes_day') and u.get('minutes', 0) >= caps['minutes_day']: return f"the cap of {caps['minutes_day']} minutes of work a day is reached"
 if caps.get('spend_day'):
  if u.get('unpriced_tokens', 0): return f"{u['unpriced_tokens']} tokens today have no price, so spend can't be checked (set a price in Usage and alerts)"
  if u.get('spend', 0) >= caps['spend_day']: return f"the cap of ${caps['spend_day']:g} spend a day is reached"
 return ''

def prefer_rank(rules, role, route_id):
 """Where a route stands in the role's preferred list: its place, or the list's length when it is not in it (so the board's own order
 decides among the rest)."""
 prefer = ((rules.get('roles') or {}).get(role) or {}).get('prefer') or []
 return prefer.index(route_id) if route_id in prefer else len(prefer)

def preview_usage(c, project, now, hub, effective_rules):
 usage = usage_today(c, project, now, effective_rules['caps'].get('spend_month'))
 if project and (hub['caps'] or hub['roles']):
  usage.update(hub_limits=hub, hub_usage=usage_today(c, '', now, hub['caps'].get('spend_month')))
 return usage

def usage_today(c, project, now=None, monthly=False):
 """Today's (UTC) requests (in all and per role), tokens, minutes of work and spend, for a project or, with project '', the whole hub."""
 now = now or time.time(); day = _day(now); start = _day_start(now)
 where, args = (' AND project=?', (project,)) if project else ('', ())
 by_role = {r['role']: r['n'] for r in c.execute('SELECT role,sum(n) AS n FROM route_counts WHERE day=?' + where + ' GROUP BY role', (day,) + args)}
 from hubstore import usage_cost as uc
 prices = uc._prices(c); cache = {}; tokens = 0; spend = 0.0; unpriced = 0
 for r in uc._sums(c, start, start + 86400, (), where, args):
  tokens += r['input'] + r['output'] + r['cache_read'] + r['cache_write']
  cost, un = uc._cost_of(r, prices, cache); spend += cost; unpriced += un
 apart = _apart(c, start, start + 86400, where, args); unpriced = max(0, unpriced - apart)
 sql = ("SELECT sum(bt.seconds) AS s FROM board_timings bt JOIN board_tasks t ON t.id=bt.task WHERE bt.kind='work' AND bt.at>=?"
        + (' AND t.project=?' if project else ''))
 secs = c.execute(sql, (start,) + args).fetchone()['s'] or 0
 result = dict(day=day, requests=sum(by_role.values()), by_role=by_role, tokens=tokens, spend=round(spend, 4), unpriced_tokens=unpriced,
             minutes=round(secs / 60, 1))
 if apart: result['unpriced_apart'] = apart

 if monthly:
  conf = uc._uc_conf(c)
  tz = conf['tz_minutes']
  label = time.strftime('%Y-%m', time.gmtime(now + tz*60))
  _, first, end = uc._month(label, tz)
  total = 0.0; missing = 0
  for row in uc._sums(c, first, end, (), where, args):
   cost, un = uc._cost_of(row, prices, cache)
   total += cost; missing += un
  apart = _apart(c, first, end, where, args); missing = max(0, missing - apart)
  if apart: result['month_unpriced_apart'] = apart
  # A handoff becomes active in the transaction that removes its short send lease.
  # Terminal tasks may keep their handoff for history and must not consume a slot.
  active = c.execute("SELECT count(*) FROM board_tasks WHERE ("
                     "(status IN ('underway','review') AND handoff<>'') OR "
                     "id IN (SELECT task FROM route_sending WHERE expires>?))" + where,
                     (time.time(),) + args).fetchone()[0]
  result.update(active_assignments=active, month=label, month_spend=total, month_unpriced=missing,
                month_incomplete=now-first >= conf['keep_days']*86400)
 return result

def _usage(c, project, now, monthly=False):
 """usage_today, kept for a moment for the board's many checks; a hand-out (counted) clears it."""
 key = (project or '', bool(monthly)); hit = _ucache.get(key); m = time.monotonic()
 if hit and m - hit[0] < CACHE_SECONDS and hit[1]['day'] == _day(now): return hit[1]
 u = usage_today(c, project, now, monthly); _ucache[key] = (m, u); return u

def _paused(c, machine):
 if not machine: return False
 r = c.execute('SELECT paused FROM setup_limits WHERE computer=?', (machine,)).fetchone() if _has_limits(c) else None
 return bool(r and r['paused'])

def _has_limits(c):
 try: c.execute('SELECT 1 FROM setup_limits LIMIT 1'); return True
 except Exception: return False

def _check(c, t, route, now, role=''):
 """The board's check for one route and one task: '' or why not. Hub caps count the whole hub, project caps the project."""
 project = _f(t, 'project'); role = role or role_of(t)
 hub, proj = _rules(c, project)
 if (not any((hub['data'], hub['computers'], hub['caps'], hub['roles'], proj['data'], proj['computers'], proj['caps'], proj['roles']))
     and not _paused(c, route.get('machine'))):
  return ''
 rules, _ = effective(hub, proj)
 route = dict(route, paused=_paused(c, route.get('machine')))
 why = judge(dict(rules, caps={}, roles={}), {}, role, route)
 if why: return why
 return _caps(c, project, role, hub, proj, rules, now)

def _caps(c, project, role, hub, proj, rules, now):
 """The cap reached today for work of this role, or '': hub caps against the whole hub's usage, project caps against the project's."""
 if hub['caps'] or any((hub['roles'].get(r) or {}).get('caps') for r in ROLES):
  hub_rules = dict(caps=hub['caps'], roles={r: dict(caps=(hub['roles'].get(r) or {}).get('caps') or {}) for r in ROLES})
  why = over_cap(hub_rules, _usage(c, '', now, hub['caps'].get('spend_month')), role)
  if why: return 'hub: ' + why
 if project and (proj['caps'] or any((proj['roles'].get(r) or {}).get('caps') for r in ROLES)):
  pr = dict(caps={k: v for k, v in rules['caps'].items() if proj['caps'].get(k)}, roles={r: dict(caps=(proj['roles'].get(r) or {}).get('caps') or {}) for r in ROLES})
  why = over_cap(pr, _usage(c, project, now, pr['caps'].get('spend_month')), role)
  if why: return 'project: ' + why
 return ''

def _machine_of(c, target):
 """The computer id (as Setup and routing shows it) of a board target: a pc- id as it is, a key's computer when the key belongs to one."""
 if not target: return ''
 if target.startswith('pc-'): return target
 r = c.execute('SELECT fingerprint FROM tokens WHERE id=?', (target,)).fetchone() if target else None
 try: fp = r['fingerprint'] if r else ''
 except (KeyError, IndexError): fp = ''
 from hubstore.formats import _pc
 return _pc(fp) if fp else target

# ---- board hooks (hubstore/board.py) ----
def blocks(c, t, e, now=None):
 """For the board: '' when roster entry (or any-agent entry) e may take task t under the rules, else why not. Read-only."""
 if t is None or e is None: return ''
 why = _hooked(c, t, now or time.time())
 if why: return why
 for h in ENTRY_HOOKS:
  why = h(c, t, e, now or time.time())
  if why: return why
 return _check(c, t, dict(id=_f(e, 'id'), agent=_f(e, 'agent'), model=_f(e, 'model'), machine=_machine_of(c, _f(e, 'target'))), now or time.time())

def blocks_leader(c, t, ctl, target='', now=None, role='delegation'):
 """For the board: '' when a leader (its settings ctl) may break down or review t, else why not. An API or local-server leader is judged by
 its address, a computer leader by its agent and model on that computer."""
 why = _hooked(c, t, now or time.time()) if t is not None else ''
 if why: return why
 if ctl['backend'] in ('api', 'local'):
  route = dict(id='', agent='', model=ctl.get('model', ''), machine='', destination=_destination('', '', ctl.get('base_url', '')))
 else:
  route = dict(id='', agent=ctl.get('agent', ''), model=ctl.get('computer_model', ''), machine=_machine_of(c, target))
  for h in ENTRY_HOOKS:   # 1.257.0: a leader on a computer is an agent too
   why = h(c, t, dict(route, target=target), now or time.time()) if t is not None else ''
   if why: return why
 return _check(c, t, route, now or time.time(), role)

UNPRICED_HOOKS = []   # 1.257.0: function(c, start, end, where, args) -> tokens without a price in that time that no cap waits for (hubstore/cost_stops.py)
def _apart(c, start, end, where, args): return sum(h(c, start, end, where, args) for h in UNPRICED_HOOKS)

RANK_HOOKS = []   # 1.191.0: function(c, task, entry) -> 0 to 9, lower first, among routes of the same preference (hubstore/model_pool.py)
def rank(c, t, e):
 """For the board: the place of entry e in the preferred routes of t's role (lower comes first); RANK_HOOKS order routes of the same place."""
 extra = 0
 for h in RANK_HOOKS:
  try: extra += max(0, min(9, int(h(c, t, e))))
  except Exception: pass
 hub, proj = _rules(c, _f(t, 'project'))
 if not (hub['roles'] or proj['roles']): return extra
 rules, _ = effective(hub, proj)
 return prefer_rank(rules, role_of(t), _f(e, 'id')) * 10 + extra

def _stage_role(t, stage):
 return 'review' if stage in ('review', 'item_review') else 'delegation' if stage == 'breakdown' else role_of(t)

def cap_reached(c, t, now=None, stage=''):
 """For the board, just before it sends planned work: the cap an earlier hand-out of the same pass reached, or ''. The board plans every
 task first and sends after, so without this one pass could go past a requests cap."""
 if t is None: return ''
 why = _hooked(c, t, now or time.time())
 if why: return why
 project = _f(t, 'project')
 hub, proj = _read(c,'hub'), (_read(c,'project:'+project) if project else _blank())
 # Planning can reuse a short-lived snapshot. Dispatch must see intervening reports and rule edits.
 _ucache.clear()
 if not (hub['caps'] or proj['caps'] or hub['roles'] or proj['roles']): return ''
 rules, _ = effective(hub, proj)
 return _caps(c, project, _stage_role(t, stage), hub, proj, rules, now or time.time())

def begin_dispatch(c, t, now, stage, external):
 """Run under the board's BEGIN IMMEDIATE lock. API assignments are recorded in this same transaction.
 External sends cross two transactions, so hold their slot even before a handoff id exists."""
 wall = time.time()
 if c.execute('SELECT 1 FROM route_sending WHERE task=? AND expires>?',(t['id'],wall)).fetchone():
  return 'A handoff is already being sent'
 why = cap_reached(c,t,now,stage)
 if not why and external:
  c.execute('DELETE FROM route_sending WHERE expires<=?',(wall,))
  c.execute('INSERT INTO route_sending(task,expires) VALUES(?,?)',(t['id'],wall+300))
  _ucache.clear()
 return why

def end_dispatch(c, task):
 c.execute('DELETE FROM route_sending WHERE task=?',(task,))
 _ucache.clear()

def counted(c, t, now=None, stage=''):
 """For the board: one request of t's role handed out today (the requests caps). stage: the board's stage of the hand-out."""
 now = now or time.time()
 role = _stage_role(t, stage)
 c.execute('INSERT INTO route_counts(day,project,role,n) VALUES(?,?,?,1) ON CONFLICT(day,project,role) DO UPDATE SET n=route_counts.n+1',
           (_day(now), _f(t, 'project'), role))
 _ucache.clear()
 c.execute('DELETE FROM route_counts WHERE day<?', (_day(now - 40 * 86400),))

# ---- ops ----
def _clean(rules, project_level):
 out = _blank()
 data = rules.get('data') or ''
 if data and data not in DATA: raise ValueError('data is anywhere or no_cloud')
 if data == 'anywhere' and not project_level: data = ''
 out['data'] = data
 comp = rules.get('computers') or []
 if not isinstance(comp, list) or len(comp) > MAX_COMPUTERS or not all(isinstance(x, str) and ID_RE.match(x) for x in comp):
  raise ValueError(f'computers is a list of up to {MAX_COMPUTERS} computer ids from Setup and routing')
 out['computers'] = list(dict.fromkeys(comp))
 caps = rules.get('caps') or {}
 if not isinstance(caps, dict) or set(caps) - set(CAPS): raise ValueError('caps are ' + ', '.join(CAPS))
 for k, v in caps.items():
  try: v = float(v) if k in ('spend_day','spend_month','reserve_usd') else int(v)
  except (TypeError, ValueError): raise ValueError(f'{k} is a number (0 for no cap)')
  if not 0 <= v <= 1e9: raise ValueError(f'{k} is between 0 and 1000000000')
  if v: out['caps'][k] = v
 if out['caps'].get('reserve_usd',0) > out['caps'].get('spend_month',0):
  raise ValueError('Set a monthly spending limit at least as large as the reservation at this scope')
 roles = rules.get('roles') or {}
 if not isinstance(roles, dict) or set(roles) - set(ROLES): raise ValueError('roles are ' + ', '.join(ROLES))
 for r, v in roles.items():
  v = v or {}
  prefer = v.get('prefer') or []
  if prefer and r == 'delegation': raise ValueError("delegation follows the board's leader order (Settings, Tasks and board), not a preferred list")
  if not isinstance(prefer, list) or len(prefer) > MAX_PREFER or not all(isinstance(x, str) and ID_RE.match(x) for x in prefer):
   raise ValueError(f"a role's preferred routes are a list of up to {MAX_PREFER} route ids")
  rq = (v.get('caps') or {}).get('requests_day') or 0
  try: rq = int(rq)
  except (TypeError, ValueError): raise ValueError("a role's requests_day is a whole number")
  if rq < 0 or rq > 1e9: raise ValueError("a role's requests_day is between 0 and 1000000000")
  if prefer or rq: out['roles'][r] = dict(prefer=list(dict.fromkeys(prefer)), caps=dict(requests_day=rq) if rq else {})
 return out

def _view(c, project, now):
 hub, proj = _read(c, 'hub'), (_read(c, 'project:' + project) if project else None)
 rules, conflicts = effective(hub, proj or _blank())
 return dict(project=project, hub=hub, project_rules=proj, effective=dict(rules, data_text=DATA_TEXT[rules['data']]), conflicts=conflicts,
             today=usage_today(c, project, now, rules['caps'].get('spend_month')), hub_today=usage_today(c, '', now, hub['caps'].get('spend_month')) if project else None,
             roles=[dict(id=r, title=ROLE_NAMES[r]) for r in ROLES], caps=[dict(id=k, title=CAP_TEXT[k]) for k in CAPS],
             data_choices=[dict(id=k, text=DATA_TEXT[k]) for k in DATA],
             note="Days use UTC. Months use the Usage and alerts time offset. A project can only tighten the hub's rules; preferences only order the routes the rules allow.")

def setup_route_rules(project_id: str = ''):
 """Admin, read-only: the routing rules of the hub and, with project_id, of that project, the effective rules, any conflict and today's
 usage against the caps (Settings, General, Setup and routing, Rules)."""
 if project_id and not PROJECT_RE.match(project_id): raise ValueError('unknown project')
 with connect() as c: return _view(c, project_id, time.time())

def setup_route_rules_set(project_id: str = '', data: str = '', computers: list | None = None, roles: dict | None = None,
                          caps: dict | None = None, reset: bool = False):
 """Admin: set the routing rules of the hub (project_id '') or of one project. data: anywhere or no_cloud ('' keeps the hub's for a project);
 computers: the computer ids work may run on ([] for any); roles: {role: {prefer: [route ids], caps: {requests_day: n}}}; caps:
 {requests_day, tokens_day, minutes_day, spend_day, spend_month, reserve_usd}, 0 for none. reset: remove the rules at that level. The board keeps them from its
 next look; nothing is sent."""
 if project_id and not PROJECT_RE.match(project_id): raise ValueError('unknown project')
 scope = 'project:' + project_id if project_id else 'hub'
 now = time.time()
 with connect() as c:
  if project_id and not c.execute('SELECT 1 FROM projects WHERE id=?', (project_id,)).fetchone(): raise ValueError('unknown project')
  if reset: c.execute('DELETE FROM route_rules WHERE scope=?', (scope,))
  else:
   rules = _clean(dict(data=data, computers=computers or [], roles=roles or {}, caps=caps or {}), bool(project_id))
   c.execute('INSERT INTO route_rules(scope,rules,updated) VALUES(?,?,?) ON CONFLICT(scope) DO UPDATE SET rules=excluded.rules,updated=excluded.updated',
             (scope, json.dumps(rules, sort_keys=True), now))
  _cache.clear(); _ucache.clear()
  return _view(c, project_id, now)

def _last_success(c, project):
 """The last board work of this project that finished (PICKUP): who took it and with which model; the dry run shows it, nothing more."""
 r = c.execute("SELECT t.id,t.title,t.finished,h.model,h.claimed_by,h.to_device FROM board_tasks t LEFT JOIN prompt_handoffs h ON h.id=t.handoff "
               "WHERE t.status='done' AND t.project=? ORDER BY t.finished DESC LIMIT 1", (project or '',)).fetchone()
 if not r: return None
 from hubstore.prompt_handoffs import _target_label
 who = r['claimed_by'] or r['to_device'] or ''
 try: label = _target_label(c, who) if who else ''
 except Exception: label = ''
 return dict(task=r['title'], finished=r['finished'], model=r['model'] or '', computer=label)

def apply_to_view(view, rules, usage, conflicts=()):
 """The preview (hubstore/setup_discovery.evaluate) with the rules applied: in each role a route that breaks them moves to skipped with
 the reason, the rest are ordered by the role's preferences. Pure."""
 paused = {m['id'] for m in view.get('machines') or [] if (m.get('limits') or {}).get('paused')}
 for role in view['roles']:
  rid = role['id']
  if rid not in ROLES or role.get('off'): continue
  ok, skip = [], list(role.get('skipped') or [])
  for r in ([role['winner']] if role.get('winner') else []) + list(role.get('fallbacks') or []):
   why = judge(rules, usage, rid, dict(id=r.get('id', ''), agent=r.get('agent', ''), model=r.get('model', ''), machine=r.get('machine', ''),
               destination=r.get('destination', ''), paused=r.get('machine', '') in paused))
   if why: skip.append(dict(r, skipped='rules: ' + why, rules=why))
   else: ok.append(r)
  if rid != 'delegation': ok.sort(key=lambda r: prefer_rank(rules, rid, r.get('id', '')))   # delegation keeps the board's leader order
  role.update(winner=ok[0] if ok else None, fallbacks=ok[1:], skipped=skip, ready=bool(ok))
  if not ok and any(s.get('rules') for s in skip): role['note'] = 'No route the rules allow can take it: the work waits'
 view['rules'] = dict(effective=rules, conflicts=list(conflicts), today=usage)
 return view

def setup_route_dry_run(project_id: str = '', role: str = 'simple'):
 """Admin, read-only: a dry run of where one kind of work would go now under the rules, with each route's layers in the plan's order (hub
 rules, project rules, what it can run, budget, ready now), the allowed fallback order, where the data goes and the last work that finished
 in the project. Sends nothing and tests no provider."""
 if role not in ROLES: raise ValueError('role is ' + ', '.join(ROLES))
 if project_id and not PROJECT_RE.match(project_id): raise ValueError('unknown project')
 from hubstore import setup_discovery as sd
 view = sd.setup_discovery('', project_id)
 now = time.time()
 with connect() as c:
  hub, proj = _read(c, 'hub'), (_read(c, 'project:' + project_id) if project_id else _blank())
  last = _last_success(c, project_id)
  eff, conflicts = effective(hub, proj)
  usage = preview_usage(c, project_id, now, hub, eff)
 hub_eff, _ = effective(hub, _blank())
 r = next(x for x in view['roles'] if x['id'] == role)
 routes = []
 for x in ([r['winner']] if r.get('winner') else []) + list(r.get('fallbacks') or []) + list(r.get('skipped') or []):
  base = dict(id=x.get('id', ''), agent=x.get('agent', ''), model=x.get('model', ''), machine=x.get('machine', ''), destination=x.get('destination', ''))
  layers = []
  hub_why = judge(dict(hub_eff, caps={}, roles={}), {}, role, base)
  layers.append(dict(layer='Hub rules', ok=not hub_why, why=hub_why))
  proj_why = '' if hub_why else judge(dict(eff, caps={}, roles={}), {}, role, base)
  layers.append(dict(layer='Project rules', ok=not hub_why and not proj_why, why=proj_why))
  st = x.get('states') or {}
  can = [k for k in ('installed', 'reachable', 'authenticated', 'permitted') if (st.get(k) or {}).get('value') is False]
  layers.append(dict(layer='What it can run', ok=not can, why='; '.join((st[k].get('why') or k) for k in can)))
  cap = over_cap(eff, usage, role)
  layers.append(dict(layer='Budget', ok=not cap, why=cap))
  ready = (st.get('ready') or {})
  rules_skip = x.get('rules', '')
  layers.append(dict(layer='Ready now', ok=bool(ready.get('value')) and not x.get('skipped'), why='' if ready.get('value') and not x.get('skipped')
                     else (x.get('skipped') or ready.get('why') or 'not known')))
  routes.append(dict(id=x.get('id', ''), label=x.get('label', ''), destination=x.get('destination', ''), destination_text=x.get('destination_text', ''),
                     machine=x.get('machine', ''), wins=x is r.get('winner'), skipped=x.get('skipped', ''), rules=rules_skip, layers=layers,
                     preferred=prefer_rank(eff, role, x.get('id', '')) < len(((eff['roles'].get(role) or {}).get('prefer') or []))))
 return dict(project=project_id, role=role, title=ROLE_NAMES[role], winner=routes[0] if routes and routes[0]['wins'] else None,
             fallback_order=[x['label'] for x in routes if not x['skipped'] and not x['wins']], routes=routes, note=r.get('note', ''),
             rules=dict(eff, data_text=DATA_TEXT[eff['data']]), conflicts=conflicts, today=usage, last_success=last,
             board=(view.get('board') or {}).get(role) if role in ('simple', 'complex', 'delegation') else None,
             recommendation=_recommendation(project_id, role),   # hub 1.155.0: from comparable past work, a preview only
             sends_nothing="A dry run reads the hub's records only: it sends nothing, tests no provider and starts nothing.")


def _recommendation(project_id, role):
 try:
  from hubstore.board_recovery import rc_recommend
  with connect() as c: return rc_recommend(c, project_id, role)
 except Exception: return None
