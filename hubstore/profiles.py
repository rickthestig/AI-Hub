"""Portable profiles (hub 1.151.0, GENERALIZE section 5, docs/profiles.md, static/js/profiles.js): how a hub is set up to work, as one JSON
file that moves to another hub and loads with a preview, all at once, and can be rolled back.

What a profile holds. Three sections, each loaded through the setting's own operation, so every check those make still applies:
- board: how board work runs (review, fixes, check-ins, parallel work, how agents are picked, uptime levels, failover, UI review and
  screenshots, alerts for work nobody took). Never the leaders (hosts, models and keys belong to this hub), who may add work and whether
  people need a yes (multi-user controls stay with this hub's owner), or whether the board runs at all;
- routing: the hub's and each project's routing rules (hubstore/route_rules.py): where data may go, allowed computers, preferred routes per
  role and daily caps;
- local_ai: each computer's limits on local AI work (hubstore/setup_models.py): paused, quiet hours, idle unload, largest download.
Personal appearance (theme, colours, layout) is each person's own and is never in a profile.

No secrets, device ids or private paths. A computer is written as "host:<its hostname>" (route ids keep their shape, with the computer part
written the same way). Loading finds each computer by hostname on this hub; `map` renames hosts first ({"old-name": "new-name"}), so a
profile made on a Linux server loads on a Windows desktop. A computer this hub does not have is dropped with a warning; an allowed-computers
list that would end up empty is refused, because an empty list means any computer. Projects are named by id and name, found by id, then by
a name only one project has.

A profile never loosens a limit this hub set: a routing level that keeps data off cloud services keeps it, a list of allowed computers is
not widened to any computer, and board changes that land without review are not turned back on (merge_reviewed). Each is skipped with a
warning; the owner changes it in its own place. Leader, multi-user and unknown settings are refused with why.

The steps. profile_export writes the file; profile_starters lists starter profiles (personal, development team, research, offline);
profile_check reads a file or a starter and says what it would change; profile_apply loads it (owners, fresh sign-in): every change is
checked first, then set one by one, and if one fails everything the load touched is put back. Each load keeps what the settings were before,
so profile_rollback puts any earlier state back from the portal (also kept as a version). Plain SQL for SQLite and PostgreSQL."""
import hashlib, json, re, time
from hubstore.db import connect
from hubstore.lookups import _multi_user, _pc_clients, _pc_name

PF_FORMAT = 'aihub-profile'
PF_SCHEMA = 1
PF_SECTIONS = ('board', 'routing', 'local_ai')
PF_TEXT_MAX = 256 * 1024
PF_NOTE_MAX = 300
PF_VERSIONS_KEPT = 200
PF_MAP_MAX = 200
BOARD_KEYS = ('review', 'max_fixes', 'checkin_minutes', 'lease_minutes', 'worker_attempts', 'min_left', 'parallel', 'leader_order', 'pick_by',
              'usually_on', 'mostly_online', 'ask_first', 'any_agent', 'use_tools', 'merge_reviewed', 'opencode_stacks', 'ui_review',
              'skill_hints', 'failover', 'ui_shots', 'unclaimed_alert_minutes', 'stalled_alert_minutes', 'quiet_alert_minutes', 'retry_budget')
BOARD_REFUSED = dict(controller="the leader's host, model and key belong to this hub (Settings, Tasks and board)",
                     fallback="the fallback leader's host, model and key belong to this hub (Settings, Tasks and board)",
                     add_by="who may add work is a multi-user control this hub's owner sets", people_need_yes="whether people need a yes is a "
                     "multi-user control this hub's owner sets", running="whether the board runs is this hub's own switch", ask_tools='no longer used')
LIMIT_KEYS = ('paused', 'quiet_start', 'quiet_end', 'keep_alive_minutes', 'max_download_gb')
PC_RE = re.compile(r'pc-[0-9a-f]{12}')
HOST_RE = re.compile(r'host:([A-Za-z0-9._-]{1,120})')
NAME_RE = re.compile(r'^[A-Za-z0-9._-]{1,120}$')

with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS profile_versions(version INTEGER PRIMARY KEY,at REAL NOT NULL,loaded_by TEXT NOT NULL DEFAULT \'\','
  'kind TEXT NOT NULL DEFAULT \'load\',sha256 TEXT NOT NULL DEFAULT \'\',text TEXT NOT NULL DEFAULT \'\',note TEXT NOT NULL DEFAULT \'\','
  'source TEXT NOT NULL DEFAULT \'\',changes TEXT NOT NULL DEFAULT \'[]\',before TEXT NOT NULL DEFAULT \'{}\')')

# ---- starter profiles --------------------------------------------------------------------------------------------------------------------------
STARTERS = dict(
 personal=dict(title='Personal use', text='One person on a few computers: the leader reviews finished work together, two pieces of work at a '
  'time, work runs in the background and another agent takes over when one is out of usage.',
  settings=dict(board=dict(review='leader', parallel=2, ask_first=False, failover=True, any_agent=True, pick_by='preference'))),
 dev_team=dict(title='Development team', text='A team building software: the leader reviews the code and the UI with screenshots, skills are '
  'suggested for each task, four pieces of work at a time and alerts when work waits 10 minutes.',
  settings=dict(board=dict(review='leader', parallel=4, ui_review=True, ui_shots=True, skill_hints=True, failover=True,
   unclaimed_alert_minutes=10, stalled_alert_minutes=10, quiet_alert_minutes=30))),
 research=dict(title='Research', text='Reading, writing and analysis: each task is reviewed by the stronger agent, up to three fixes, no UI '
  'review or screenshots, and work prefers agents with the most usage left.',
  settings=dict(board=dict(review='strong', max_fixes=3, parallel=3, ui_review=False, ui_shots=False, pick_by='usage'))),
 offline=dict(title='Offline', text='Nothing leaves your own computers: routing keeps all data off cloud services, so only agents that run a '
  'model on your computers or network take work, and the board never falls back to any agent.',
  settings=dict(board=dict(review='leader', any_agent=False, failover=True, parallel=2), routing=dict(hub=dict(data='no_cloud')))),
)

def profile_starters():
 """Admin (owner): the starter profiles: id, title, what it sets up (text) and its file (text_file), to preview with profile_check
 starter=<id> and load with profile_apply."""
 return dict(starters=[dict(id=k, title=v['title'], text=v['text'], sections=sorted(v['settings']), text_file=_text(_doc_of(v['settings'])))
                       for k, v in STARTERS.items()])

# ---- names for computers -----------------------------------------------------------------------------------------------------------------------
def _hosts(c):
 """{pc id: hostname} and {hostname: [pc ids]} for every computer this hub knows (a computer is named by the hostname its newest client
 reported)."""
 by_id, by_host = {}, {}
 for (pc,) in c.execute("SELECT DISTINCT 'pc-'||substr(fingerprint,1,12) FROM tokens WHERE fingerprint IS NOT NULL AND fingerprint<>''").fetchall():
  name = _pc_name(_pc_clients(c, pc), pc)
  if name == pc or not NAME_RE.match(name): continue
  by_id[pc] = name; by_host.setdefault(name.lower(), []).append(pc)
 return by_id, by_host
def _portable(s, by_id):
 """A setting's text with computer ids written as host:<hostname>; None when a computer has no hostname (the entry is left out)."""
 missing = []
 def sub(m):
  h = by_id.get(m.group(0))
  if not h: missing.append(m.group(0)); return m.group(0)
  return 'host:' + h
 out = PC_RE.sub(sub, s)
 return None if missing else out
def _local(s, by_host, mapping):
 """A profile's text with host:<name> written as this hub's computer id; (text, None) or (None, the host that is not here)."""
 lost = []
 def sub(m):
  name = mapping.get(m.group(1).lower(), m.group(1))
  if PC_RE.fullmatch(name): return name
  ids = by_host.get(name.lower()) or []
  if len(ids) != 1: lost.append(m.group(1) if name == m.group(1) else f'{m.group(1)} (as {name})'); return m.group(0)
  return ids[0]
 out = HOST_RE.sub(sub, s)
 return (None, lost[0]) if lost else (out, None)

# ---- the hub's settings now, in the file's shape --------------------------------------------------------------------------------------------
def _projects(c): return {r['id']: r['name'] for r in c.execute('SELECT id,name FROM projects')}
def _board_now(c):
 from hubstore.board import _settings
 s = _settings(c)
 return {k: s[k] for k in BOARD_KEYS}
def _routing_now(c):
 from hubstore.route_rules import _read
 return dict(hub=_read(c, 'hub'), projects={r[0][8:]: _read(c, r[0]) for r in c.execute("SELECT scope FROM route_rules WHERE scope LIKE 'project:%'")})
def _limits_now(c):
 from hubstore.setup_models import _limits_row
 out = {}
 for (comp,) in c.execute('SELECT computer FROM setup_limits').fetchall():
  d = _limits_row(c, comp); d.pop('set', None); out[comp] = d
 return out
def _device_pcs(c):
 """{device id: its computer's id, or None} for every key of this hub (hub 1.213.1). A routing rule may name a computer by one of its
 device ids; a profile must never carry one (it is this hub's own id and means nothing on another hub), so it is written as the
 computer it belongs to, or left out when that computer has no name."""
 return {r['id']: ('pc-' + r['fingerprint'][:12] if r['fingerprint'] else None) for r in c.execute('SELECT id,fingerprint FROM tokens')}
def _no_device_ids(x, devices):
 """x with a device id written as its computer's id; None when it names a device that has no computer id."""
 if not isinstance(x, str): return x
 if x in devices: return devices[x]
 for d, pc in devices.items():
  if len(d) >= 8 and d in x:
   if not pc: return None
   x = x.replace(d, pc)
 return x
def _rules_to_file(rules, by_id, warn, where, devices=None):
 out = dict(rules, computers=[], roles={})
 devices = devices or {}
 for x in rules.get('computers') or []:
  x = _no_device_ids(x, devices)
  p = None if x is None else _portable(x, by_id)
  if p is None: warn(f'{where}: a computer with no hostname was left out of the allowed computers')
  else: out['computers'].append(p)
 for role, v in (rules.get('roles') or {}).items():
  prefer = []
  for x in v.get('prefer') or []:
   x = _no_device_ids(x, devices)
   p = None if x is None else _portable(x, by_id)
   if p is None: warn(f'{where}: a preferred route on a computer with no hostname was left out ({role})')
   else: prefer.append(p)
  out['roles'][role] = dict(v, prefer=prefer)
 return {k: v for k, v in out.items() if v not in ('', [], {})}
def _export_settings(c, sections, warn):
 by_id, _ = _hosts(c); names = _projects(c); out = {}; devices = _device_pcs(c)
 if 'board' in sections: out['board'] = _board_now(c)
 if 'routing' in sections:
  r = _routing_now(c)
  out['routing'] = dict(hub=_rules_to_file(r['hub'], by_id, warn, 'hub routing', devices),
                        projects=[dict(project=dict(id=p, name=names.get(p, p)), rules=_rules_to_file(v, by_id, warn, f'routing for {names.get(p, p)}', devices))
                                  for p, v in sorted(r['projects'].items()) if p in names])
 if 'local_ai' in sections:
  out['local_ai'] = []
  for comp, d in sorted(_limits_now(c).items()):
   p = _portable(comp, by_id)
   if p is None or not p.startswith('host:'): warn('local AI limits: a computer with no hostname was left out'); continue
   out['local_ai'].append(dict(d, computer=p))
 return out

def _canon(v): return json.dumps(v, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
def _sha(v): return hashlib.sha256(_canon(v).encode()).hexdigest()
def _hub_version():
 try:
  import server
  return getattr(server, 'VERSION', '')
 except Exception: return ''
def _doc_of(settings):
 return dict(format=PF_FORMAT, schema=PF_SCHEMA, hub_version=_hub_version(), settings_sha256=_sha(settings), settings=settings)
def _text(doc): return json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + '\n'
def _sections_arg(sections):
 if sections in (None, '', []): return list(PF_SECTIONS)
 if isinstance(sections, str): sections = [s.strip() for s in sections.split(',') if s.strip()]
 if not isinstance(sections, list) or any(s not in PF_SECTIONS for s in sections): raise ValueError('sections are some of: ' + ', '.join(PF_SECTIONS))
 return sections

def profile_export(sections: list | None = None):
 """Admin (owner): this hub's setup as a portable profile: JSON with format aihub-profile, schema 1 and settings (board, routing,
 local_ai; sections: only these). Computers are written as host:<hostname>; no keys, device ids or private paths. Returns {text, name,
 sha256, sections, warnings (anything left out)}."""
 sections = _sections_arg(sections); warnings = []
 with connect() as c: settings = _export_settings(c, sections, warnings.append)
 doc = _doc_of(settings); doc['exported_at'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
 return dict(text=_text(doc), name='aihub-profile-' + time.strftime('%Y%m%d-%H%M%S', time.gmtime()) + '.json', sha256=doc['settings_sha256'],
             sections=sorted(settings), warnings=warnings)

# ---- reading a profile -------------------------------------------------------------------------------------------------------------------------
def _source(text, starter):
 if starter:
  if text: raise ValueError('Give a profile file or a starter, not both')
  if starter not in STARTERS: raise ValueError('starter is one of: ' + ', '.join(STARTERS))
  return _text(_doc_of(STARTERS[starter]['settings'])), 'starter:' + starter
 if not isinstance(text, str) or not text.strip(): raise ValueError('Paste a profile file, or pick a starter profile')
 return text, 'file'
def _parse(text):
 if len(text.encode()) > PF_TEXT_MAX: raise ValueError(f'A profile is at most {PF_TEXT_MAX // 1024} KiB')
 try: doc = json.loads(text)
 except ValueError as e: raise ValueError(f'The profile is not valid JSON: {e}') from None
 if not isinstance(doc, dict) or doc.get('format') != PF_FORMAT:
  hint = ' (that is a policy file: load it in Settings, Security, Policy as code)' if isinstance(doc, dict) and doc.get('format') == 'aihub-policy' else ''
  raise ValueError('Not a profile: format must be "aihub-profile"' + hint)
 if doc.get('schema') != PF_SCHEMA: raise ValueError(f'This hub reads profile schema {PF_SCHEMA}; the file says {doc.get("schema")!r}')
 settings = doc.get('settings')
 if not isinstance(settings, dict): raise ValueError('settings must be an object of sections')
 bad = sorted(set(settings) - set(PF_SECTIONS))
 if bad: raise ValueError('Unknown section: ' + ', '.join(bad) + ' (sections are ' + ', '.join(PF_SECTIONS) + '; rules about access, approvals and '
                          'secrets belong in a policy file)')
 return settings
def _map_arg(mapping):
 if mapping in (None, '', {}): return {}
 if not isinstance(mapping, dict) or len(mapping) > PF_MAP_MAX: raise ValueError(f'map is an object of up to {PF_MAP_MAX} "old host": "new host" pairs')
 out = {}
 for k, v in mapping.items():
  if not (isinstance(k, str) and isinstance(v, str) and NAME_RE.match(k) and (NAME_RE.match(v) or PC_RE.fullmatch(v))):
   raise ValueError('map: each host is a hostname of letters, digits, dots, dashes and underscores')
  out[k.lower()] = v
 return out

class _Plan:
 def __init__(self): self.steps = []; self.warnings = []; self.lost = []; self.refused = []
 def add(self, section, what, before, after, run): self.steps.append(dict(section=section, what=what, before=before, after=after, run=run))
 def warn(self, section, text): self.warnings.append(dict(section=section, text=text))

def _plan_board(c, p, want):
 from hubstore import board
 if not isinstance(want, dict): raise ValueError('board must be an object')
 for k in want:
  if k in BOARD_REFUSED: raise ValueError(f'board {k} cannot be in a profile: {BOARD_REFUSED[k]}')
  if k not in BOARD_KEYS: raise ValueError(f'board: unknown setting {k}')
 now = _board_now(c); change = {}
 for k, v in want.items():
  d = board.DEFAULTS[k]
  if type(v) is not type(d): raise ValueError(f'board {k} is ' + ('true or false' if isinstance(d, bool) else 'a whole number' if isinstance(d, int) else 'text'))
  if k in board.CHOICES and v not in board.CHOICES[k]: raise ValueError(f"board {k} is one of: {', '.join(board.CHOICES[k])}")
  if k in board.RANGES:
   lo, hi = board.RANGES[k]
   if not lo <= v <= hi: raise ValueError(f'board {k} is a whole number from {lo} to {hi}')
  if v == now[k]: continue
  if k == 'merge_reviewed' and v and not now[k]:
   p.warn('board', 'Kept: board changes still stop in Approvals after review here (turn merge_reviewed on in Settings, Tasks and board if you want it)'); continue
  change[k] = v
 for k, v in change.items(): p.add('board', f'Board: {k}', now[k], v, None)
 if change: p.steps[-1]['run'] = lambda change=change: board.board_settings_set(**change)

def _routing_rules_in(c, p, raw, where, by_host, mapping, cur):
 """A profile's routing rules for one level, in this hub's ids, or None when they must be refused."""
 from hubstore import route_rules as rr
 if not isinstance(raw, dict): raise ValueError(f'{where}: rules are an object')
 bad = set(raw) - {'data', 'computers', 'roles', 'caps'}
 if bad: raise ValueError(f'{where}: unknown rule ' + ', '.join(sorted(bad)))
 rules = json.loads(_canon(raw)); comps = []
 for x in rules.get('computers') or []:
  if not isinstance(x, str): raise ValueError(f'{where}: computers are names like host:my-server')
  loc, lost = _local(x, by_host, mapping)
  if lost: p.warn('routing', f'{where}: {lost} is not a computer on this hub, so it was left out of the allowed computers'); p.lost.append(lost)
  else: comps.append(loc)
 if rules.get('computers') and not comps:
  p.refused.append(f'{where}: none of the allowed computers is on this hub, and an empty list means any computer: map them to your computers')   # 1.329.0: the check still answers, so its page can ask which computer is meant
  return cur
 rules['computers'] = comps
 for role, v in (rules.get('roles') or {}).items():
  if not isinstance(v, dict): raise ValueError(f'{where}: role {role} is an object')
  prefer = []
  for x in v.get('prefer') or []:
   if not isinstance(x, str): raise ValueError(f'{where}: preferred routes are route ids')
   loc, lost = _local(x, by_host, mapping)
   if lost: p.warn('routing', f'{where}: a preferred route on {lost} was left out ({role}), since that computer is not on this hub'); p.lost.append(lost)
   else: prefer.append(loc)
  v['prefer'] = prefer
 clean = rr._clean(rules, where != 'hub routing')
 if cur['data'] == 'no_cloud' and clean['data'] != 'no_cloud':
  p.warn('routing', f'{where}: kept data off cloud services, as this hub has it (a profile does not loosen that)'); clean['data'] = 'no_cloud'
 if cur['computers'] and not clean['computers']:
  p.warn('routing', f'{where}: kept the allowed computers, since the profile allows any computer'); clean['computers'] = list(cur['computers'])
 return clean

def _plan_routing(c, p, want, by_host, mapping):
 from hubstore import route_rules as rr
 if not isinstance(want, dict) or set(want) - {'hub', 'projects'}: raise ValueError('routing has hub and projects')
 now = _routing_now(c)
 if 'hub' in want:
  new = _routing_rules_in(c, p, want['hub'], 'hub routing', by_host, mapping, now['hub'])
  if _canon(new) != _canon(now['hub']):
   p.add('routing', 'Routing: the whole hub', now['hub'], new, lambda new=new: rr.setup_route_rules_set('', new['data'], new['computers'], new['roles'], new['caps']))
 projs = want.get('projects') or []
 if not isinstance(projs, list): raise ValueError('routing projects is a list of {project, rules}')
 for e in projs:
  if not isinstance(e, dict) or 'rules' not in e: raise ValueError('routing projects is a list of {project, rules}')
  pid = _find_project(c, e.get('project'))
  label = _refname(e.get('project'))
  if not pid: p.warn('routing', f'routing for {label}: no such project on this hub, skipped'); continue
  cur = now['projects'].get(pid) or rr._blank()
  new = _routing_rules_in(c, p, e['rules'], f'routing for {label}', by_host, mapping, cur)
  if _canon(new) != _canon(cur):
   p.add('routing', f'Routing: {label}', cur, new,
         lambda pid=pid, new=new: rr.setup_route_rules_set(pid, new['data'], new['computers'], new['roles'], new['caps']))

def _plan_local(c, p, want, by_host, mapping):
 from hubstore import setup_models as sm
 if not isinstance(want, list): raise ValueError('local_ai is a list of {computer, limits}')
 now = _limits_now(c)
 for e in want:
  if not isinstance(e, dict) or not isinstance(e.get('computer'), str): raise ValueError('each local_ai entry names its computer, like host:my-server')
  bad = set(e) - set(LIMIT_KEYS) - {'computer'}
  if bad: raise ValueError('local_ai: unknown setting ' + ', '.join(sorted(bad)))
  comp, lost = _local(e['computer'], by_host, mapping)
  if lost: p.warn('local_ai', f'local AI limits for {lost}: not a computer on this hub, skipped'); p.lost.append(lost); continue
  d = dict(paused=bool(e.get('paused', False)), quiet_start=e.get('quiet_start') or '', quiet_end=e.get('quiet_end') or '',
           keep_alive_minutes=e.get('keep_alive_minutes', 0), max_download_gb=e.get('max_download_gb', 0))
  for k in ('quiet_start', 'quiet_end'):
   if isinstance(d[k], int): d[k] = '%02d:%02d' % divmod(d[k], 60)   # an exported value: minutes after midnight
   if d[k]: sm._hhmm(d[k], k)
  for k, top in (('keep_alive_minutes', 1440), ('max_download_gb', 2000)):
   if type(d[k]) is not int or not 0 <= d[k] <= top: raise ValueError(f'local_ai {k}: a whole number from 0 to {top}')
  cur = now.get(comp)
  shown = dict(d, quiet_start=sm._hhmm(d['quiet_start'], 'quiet_start') if d['quiet_start'] else None,
               quiet_end=sm._hhmm(d['quiet_end'], 'quiet_end') if d['quiet_end'] else None, max_download_gb=d['max_download_gb'] or sm.DEFAULT_MAX_GB)
  if cur and _canon(cur) == _canon(shown): continue
  name = e['computer'][5:] if e['computer'].startswith('host:') else e['computer']
  p.add('local_ai', f'Local AI limits: {name}', cur, shown, lambda comp=comp, d=d: sm.setup_limits_set(comp, **d))

def _refname(ref): return (ref.get('name') or ref.get('id') or '?') if isinstance(ref, dict) else str(ref)
def _find_project(c, ref):
 if isinstance(ref, str): ref = dict(id=ref, name=ref)
 if not isinstance(ref, dict): raise ValueError('A project is named by {"id": ..., "name": ...}')
 i, n = ref.get('id'), ref.get('name')
 if isinstance(i, str) and i and c.execute('SELECT 1 FROM projects WHERE id=?', (i,)).fetchone(): return i
 if isinstance(n, str) and n:
  rows = c.execute('SELECT id FROM projects WHERE name=?', (n,)).fetchall()
  if len(rows) == 1: return rows[0][0]
 return None

def _plan(c, settings, mapping):
 p = _Plan(); _, by_host = _hosts(c)
 if 'board' in settings: _plan_board(c, p, settings['board'])
 if 'routing' in settings: _plan_routing(c, p, settings['routing'], by_host, mapping)
 if 'local_ai' in settings: _plan_local(c, p, settings['local_ai'], by_host, mapping)
 return p
def _steps_view(p): return [{k: v for k, v in s.items() if k != 'run'} for s in p.steps]

def profile_check(text: str = '', starter: str = '', map: dict | None = None):
 """Admin (owner): read a profile (pasted text, or starter: one of profile_starters) without loading it. map: {"old host": "new host"} to
 name this hub's computers for the profile's. Returns sha256, sections, changes (section, what, before, after), warnings (what is skipped
 and why), missing_hosts (computers named in the profile that this hub does not have: map them), hosts (this hub's computer names, to map
 to), unchanged, and refused (why it cannot be loaded until its computers are mapped). A profile that is not valid, or holds a setting a profile may not set, is refused with why."""
 mapping = _map_arg(map); text, source = _source(text, starter); settings = _parse(text)
 with connect() as c:
  p = _plan(c, settings, mapping)
  by_id, _ = _hosts(c)
 return dict(source=source, sha256=_sha(settings), sections=sorted(settings), changes=_steps_view(p), warnings=p.warnings,
             missing_hosts=sorted(set(p.lost)), hosts=sorted(set(by_id.values()), key=str.lower), unchanged=not p.steps and not p.refused, refused=p.refused)

# ---- loading and rolling back ----------------------------------------------------------------------------------------------------------------
def _snapshot(c):
 r = c.execute("SELECT value FROM meta WHERE key='board'").fetchone()
 return dict(board=r[0] if r else None, route_rules=[dict(x) for x in c.execute('SELECT * FROM route_rules').fetchall()],
             setup_limits=[dict(x) for x in c.execute('SELECT * FROM setup_limits').fetchall()])
def _restore(snap):
 from hubstore import route_rules as rr
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute("DELETE FROM meta WHERE key='board'")
  if snap.get('board') is not None: c.execute("INSERT INTO meta(key,value) VALUES('board',?)", (snap['board'],))
  for t in ('route_rules', 'setup_limits'):
   c.execute(f'DELETE FROM {t}')
   for row in snap.get(t) or []: c.execute(f"INSERT INTO {t}({','.join(row)}) VALUES({','.join('?' * len(row))})", tuple(row.values()))
 rr._cache.clear(); rr._ucache.clear()
def _by(actor):
 from hubstore.admins import admin_name
 return admin_name(actor)
def _record(kind, by, sha, text, note, source, steps, before):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  v = (c.execute('SELECT MAX(version) FROM profile_versions').fetchone()[0] or 0) + 1
  c.execute('INSERT INTO profile_versions(version,at,loaded_by,kind,sha256,text,note,source,changes,before) VALUES(?,?,?,?,?,?,?,?,?,?)',
            (v, time.time(), by, kind, sha, text, ' '.join(note.split()), source, json.dumps(steps, default=str), json.dumps(before, default=str)))
  c.execute('DELETE FROM profile_versions WHERE version<=?', (v - PF_VERSIONS_KEPT,))
 return v
def _note_arg(note):
 if not isinstance(note, str) or len(note) > PF_NOTE_MAX: raise ValueError(f'note is text of at most {PF_NOTE_MAX} characters')
 return note

def profile_apply(text: str = '', starter: str = '', map: dict | None = None, expect_sha256: str = '', note: str = '', _actor=None):
 """Admin (owner), fresh sign-in: load a profile (text, or a starter) with the same map as its check. Every change is checked first,
 then set through its own operation; if one fails, every setting the load touched is put back and nothing changes. expect_sha256: the
 sha256 profile_check showed (refused when it differs). Kept as a new version with what the settings were before, for profile_rollback.
 Returns {version, changes, warnings, sections}."""
 note = _note_arg(note); mapping = _map_arg(map); text, source = _source(text, starter); settings = _parse(text); sha = _sha(settings)
 if expect_sha256 and expect_sha256 != sha: raise ValueError('This is not the profile you checked (its SHA-256 differs): check it again before loading')
 with connect() as c:
  if _multi_user(c) and _actor and (_actor.get('role') or '') != 'owner': raise PermissionError('Only an owner loads a profile')
  p = _plan(c, settings, mapping); snap = _snapshot(c)
 if p.refused: raise ValueError(p.refused[0])
 if not p.steps: return dict(version=None, changes=[], warnings=p.warnings, sections=[], unchanged=True)
 for s in p.steps:
  if not s['run']: continue
  try: s['run']()
  except Exception as e:
   _restore(snap)
   raise ValueError(f"Nothing was loaded: {s['what']} failed ({e}); every setting is back as it was") from None
 steps = _steps_view(p)
 v = _record('load', _by(_actor), sha, text, note, source, steps, snap)
 return dict(version=v, changes=steps, warnings=p.warnings, sections=sorted({s['section'] for s in steps}), unchanged=False)

def profile_versions(limit: int = 50):
 """Admin (owner): the profiles loaded and the rollbacks on this hub, newest first: version, when, by whom, kind (load or rollback),
 where it came from, the note and how many settings it changed."""
 if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= PF_VERSIONS_KEPT: raise ValueError(f'limit is 1 to {PF_VERSIONS_KEPT}')
 with connect() as c:
  rows = c.execute('SELECT version,at,loaded_by,kind,sha256,note,source,changes FROM profile_versions ORDER BY version DESC LIMIT ?', (limit,)).fetchall()
 out = []
 for r in rows:
  try: ch = json.loads(r['changes'])
  except ValueError: ch = []
  out.append(dict(version=r['version'], at=r['at'], by=r['loaded_by'], kind=r['kind'], sha256=r['sha256'], note=r['note'], source=r['source'],
                  changes=len(ch), sections=sorted({x.get('section', '') for x in ch}), what=[x.get('what', '') for x in ch][:20]))
 return dict(versions=out)

def profile_rollback(version: int, note: str = '', _actor=None):
 """Admin (owner), fresh sign-in: put the board, routing and local AI settings back as they were just before that version was loaded
 (all at once). Kept as a new version of kind rollback, which can itself be rolled back."""
 note = _note_arg(note)
 if isinstance(version, bool) or not isinstance(version, int) or version < 1: raise ValueError('version is a version number from the list')
 with connect() as c:
  if _multi_user(c) and _actor and (_actor.get('role') or '') != 'owner': raise PermissionError('Only an owner rolls a profile back')
  r = c.execute('SELECT before FROM profile_versions WHERE version=?', (version,)).fetchone()
  if not r: raise ValueError('No such profile version (only the newest ones are kept)')
  try: target = json.loads(r[0])
  except ValueError: raise ValueError('That version did not keep the settings before it') from None
  if not isinstance(target, dict) or 'route_rules' not in target: raise ValueError('That version did not keep the settings before it')
  now = _snapshot(c)
 _restore(target)
 v = _record('rollback', _by(_actor), '', '', note, f'rollback of version {version}',
             [dict(section='all', what=f'Board, routing and local AI settings as before version {version}', before=None, after=None)], now)
 return dict(version=v, rolled_back=version)
