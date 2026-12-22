"""Project templates (hub 1.158.0; Work Log P3, "reusable templates for web apps, APIs, mobile, research and infrastructure"; docs/project-templates.md).

A template is how a kind of project is set up, as one JSON text: its checks before going live (hubstore/live_checks.py), its routing rules
(hubstore/route_rules.py) and its Docker environment with the internet allow list (hubstore/environments.py). Five starters come with the
hub (web app, API, mobile, research, infrastructure); a project's own setup can be kept as a template of its own, exported, and loaded on
another hub.

The steps. project_template_preview says what a template would change in one project, section by section, with what each change loosens
and why anything is skipped; project_template_apply makes exactly those changes (the preview's sha256 must match), each through the
setting's own operation, and puts everything back if one fails. Each apply keeps the project's settings from before it, so
project_template_rollback puts them back (itself kept, so it can be rolled back too).

What a template never holds or does:
- no secrets: a template whose text looks like it holds a key or password is refused, and so is any field that is not a check, a routing
  rule or an environment setting (no environment values, keys, tokens, hosts of this hub's computers);
- no ids of this hub: computer checks run on the project's home computer; routing keeps the project's own allowed computers and preferred
  routes (they name this hub's computers), and a captured template leaves them out with a warning;
- it never loosens routing: a project that keeps its data off cloud services keeps it, and a daily cap is only lowered or added, never
  raised or removed. Turning on the internet for a project's Docker workers is shown in the preview as loosening, and happens only with
  that preview's sha256;
- checks are merged by name: a template's check replaces the project's check of the same name, and the project's other checks stay.
Plain SQL (SQLite and PostgreSQL); new tables only."""
import hashlib, json, re, secrets as _secrets, time
from hubstore.db import connect
from hubstore.lookups import project

TP_FORMAT = 'aihub-project-template'
TP_SCHEMA = 1
TP_TEXT_MAX = 64 * 1024
TP_NAME_MAX = 80
TP_NOTE_MAX = 300
TP_SAVED_MAX = 200
TP_APPLIES_KEPT = 50   # per project
TP_KINDS = ('web_app', 'api', 'mobile', 'research', 'infrastructure', 'custom')
TP_SECTIONS = ('checks', 'routing', 'environment')
TP_ID_RE = re.compile(r'^(starter:[a-z_]{1,40}|tpl-[0-9a-f]{12})$')
TP_REFUSED = "a template holds only checks, routing rules and environment settings; never secrets, keys, tokens or environment values"

with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS project_templates(id TEXT PRIMARY KEY,name TEXT NOT NULL,kind TEXT NOT NULL,text TEXT NOT NULL,'
  'at REAL NOT NULL,by TEXT NOT NULL DEFAULT \'\',from_project TEXT NOT NULL DEFAULT \'\')')
 c.execute('CREATE TABLE IF NOT EXISTS project_template_applies(id INTEGER PRIMARY KEY,project TEXT NOT NULL,at REAL NOT NULL,'
  'by TEXT NOT NULL DEFAULT \'\',kind TEXT NOT NULL DEFAULT \'apply\',template TEXT NOT NULL DEFAULT \'\',sha256 TEXT NOT NULL DEFAULT \'\','
  'note TEXT NOT NULL DEFAULT \'\',changes TEXT NOT NULL DEFAULT \'[]\',before TEXT NOT NULL DEFAULT \'{}\')')
 c.execute('CREATE INDEX IF NOT EXISTS project_template_applies_project ON project_template_applies(project,id)')

# ---- the starters ---------------------------------------------------------------------------------------------------------------------------
def _tp_ck(name, kind, **kw): return dict(name=name, kind=kind, **kw)
_tp_NO_SECRETS = _tp_ck('No keys or passwords', 'no_secrets', on_fail='refuse')
TP_STARTERS = dict(
 web_app=dict(name='Web app', kind='web_app', text='A site or web app built with Node: no keys or env files saved, JSON that parses, '
  'files under 5 MB, no known high security issues, Node workers with the npm registry and its offline tests.',
  settings=dict(checks=[_tp_NO_SECRETS, _tp_ck('No env files or private keys', 'files_absent', patterns=['.env', '.env.*', '*.pem', '*.key']),
   _tp_ck('JSON parses', 'syntax', formats=['json']), _tp_ck('Files under 5 MB', 'size_limit', max_file_kb=5120),
   _tp_ck('No high security issues', 'deps_clean', severity='high')],
   environment=dict(profile='node', check_preset='node', check_repair=True, internet=dict(enabled=True, presets=['npm'], hosts=[])))),
 api=dict(name='API', kind='api', text='A service with an API in Python: no keys or env files saved, Python, JSON, TOML and YAML that '
  'parse, no known high security issues, Python workers with PyPI and the offline tests.',
  settings=dict(checks=[_tp_NO_SECRETS, _tp_ck('No env files or private keys', 'files_absent', patterns=['.env', '.env.*', '*.pem', '*.key']),
   _tp_ck('Code and config parse', 'syntax', formats=['json', 'python', 'toml', 'yaml']), _tp_ck('No high security issues', 'deps_clean', severity='high')],
   environment=dict(profile='python', check_preset='python', check_repair=True, internet=dict(enabled=True, presets=['pypi'], hosts=[])))),
 mobile=dict(name='Mobile app', kind='mobile', text='A phone app built with Node tools: no keys, signing files or service files saved, '
  'files under 20 MB, JSON that parses, no known high security issues, Node workers with the npm registry.',
  settings=dict(checks=[_tp_NO_SECRETS, _tp_ck('No signing or service files', 'files_absent', patterns=['*.keystore', '*.jks', '*.p12',
   '*.mobileprovision', 'google-services.json', 'GoogleService-Info.plist', '.env']), _tp_ck('JSON parses', 'syntax', formats=['json']),
   _tp_ck('Files under 20 MB', 'size_limit', max_file_kb=20480), _tp_ck('No high security issues', 'deps_clean', severity='high')],
   environment=dict(profile='node', check_preset='node', check_repair=True, internet=dict(enabled=True, presets=['npm'], hosts=[])))),
 research=dict(name='Research', kind='research', text='Reading, writing and analysis: keys or passwords hold a deploy instead of refusing '
  'the save, a README, data files up to 50 MB and 2 GB in all, JSON and Python that parse, Python workers with PyPI and no tests to run.',
  settings=dict(checks=[_tp_ck('No keys or passwords', 'no_secrets', on_fail='hold'), _tp_ck('Has a README', 'files_present', patterns=['README*']),
   _tp_ck('Data within limits', 'size_limit', max_file_kb=51200, max_total_mb=2048), _tp_ck('JSON and Python parse', 'syntax', formats=['json', 'python'])],
   environment=dict(profile='python', check_preset='', check_repair=False, internet=dict(enabled=True, presets=['pypi'], hosts=[])))),
 infrastructure=dict(name='Infrastructure', kind='infrastructure', text='Servers, networks and deploy files: data stays off cloud '
  'services, no keys, state files or kubeconfigs saved, YAML, JSON and TOML that parse, files under 1 MB, base workers with no internet.',
  settings=dict(checks=[_tp_NO_SECRETS, _tp_ck('No state files, keys or kubeconfigs', 'files_absent', patterns=['*.tfstate', '*.tfstate.backup',
   '.env', '*.pem', '*.key', 'kubeconfig', '*.kubeconfig']), _tp_ck('Config parses', 'syntax', formats=['yaml', 'json', 'toml']),
   _tp_ck('Files under 1 MB', 'size_limit', max_file_kb=1024)],
   routing=dict(data='no_cloud'),
   environment=dict(profile='base', check_preset='', check_repair=False, internet=dict(enabled=False)))),
)

# ---- reading a template --------------------------------------------------------------------------------------------------------------------
def _tp_canon(v): return json.dumps(v, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
def _tp_sha(v): return hashlib.sha256(_tp_canon(v).encode()).hexdigest()
def _tp_starter_doc(key):
 s = TP_STARTERS[key]
 return dict(format=TP_FORMAT, schema=TP_SCHEMA, name=s['name'], kind=s['kind'], text=s['text'], settings=json.loads(json.dumps(s['settings'])))
def _tp_no_secrets(text):
 from hubstore.secret_checks import find
 got = find(text, prose=True)
 if got: raise ValueError(f'This template looks like it holds a key or password (line {got[0][1]}): take it out. ' + TP_REFUSED[0].upper() + TP_REFUSED[1:])
def _tp_short(v, what, limit, empty=True):
 if v is None: v = ''
 if not isinstance(v, str) or len(v) > limit or (not empty and not v.strip()): raise ValueError(f'{what} is text of at most {limit} characters')
 return ' '.join(v.split())

def _tp_clean_checks(v):
 from hubstore import live_checks as lc
 if not isinstance(v, list) or len(v) > lc.LC_MAX: raise ValueError(f'checks is a list of up to {lc.LC_MAX} checks')
 out, names = [], set()
 for x in v:
  if not isinstance(x, dict): raise ValueError('checks: each check is an object with a name and a kind')
  x = {k: y for k, y in x.items() if k != 'id'}
  if x.get('kind') == 'computer':
   if (x.get('computer') or 'home') != 'home': raise ValueError("checks: a template's check on a computer runs on the project's home computer (computer: home)")
   x['computer'] = 'home'
  with connect() as c: got = lc._clean_check(c, x, set(), 'project')   # the checks' own validation
  got.pop('id', None)
  if got['name'].lower() in names: raise ValueError(f"checks: two checks are named {got['name']!r}")
  names.add(got['name'].lower()); out.append(got)
 return out
def _tp_clean_routing(v):
 from hubstore import route_rules as rr
 if not isinstance(v, dict): raise ValueError('routing is an object: data, caps, roles')
 extra = set(v) - {'data', 'caps', 'roles'}
 if extra:
  k = sorted(extra)[0]
  if k in ('computers',): raise ValueError("routing: a template does not name this hub's computers (the project keeps its own allowed computers)")
  raise ValueError(f'routing: unknown field {k!r} (data, caps, roles)')
 roles = v.get('roles') or {}
 if not isinstance(roles, dict): raise ValueError('routing: roles is an object')
 for r, x in roles.items():
  if isinstance(x, dict) and x.get('prefer'): raise ValueError("routing: a template has no preferred routes (they name this hub's computers); give requests_day caps only")
 got = rr._clean(dict(data=v.get('data') or '', computers=[], roles=roles, caps=v.get('caps') or {}), True)
 return {k: got[k] for k in ('data', 'caps', 'roles') if got[k]}
def _tp_clean_env(v):
 from hubstore import environments as env
 if not isinstance(v, dict): raise ValueError('environment is an object: profile, check_preset, check_repair, internet')
 extra = set(v) - {'profile', 'check_preset', 'check_repair', 'internet'}
 if extra: raise ValueError(f'environment: unknown field {sorted(extra)[0]!r} (profile, check_preset, check_repair, internet). ' + TP_REFUSED)
 out = {}
 if 'profile' in v:
  if v['profile'] not in (*env.PROFILES, 'scratch', 'auto'): raise ValueError('environment: profile is one of ' + ', '.join((*env.PROFILES, 'scratch', 'auto')))
  out['profile'] = v['profile']
 if 'check_preset' in v:
  if v['check_preset'] not in ('', 'python', 'node', 'go'): raise ValueError('environment: check_preset is python, node, go or empty')
  if v['check_preset'] and v['check_preset'] != out.get('profile'): raise ValueError('environment: a check_preset needs the matching profile')
  out['check_preset'] = v['check_preset']
  r = v.get('check_repair', False)
  if type(r) is not bool: raise ValueError('environment: check_repair is true or false')
  out['check_repair'] = r and bool(v['check_preset'])
 if 'internet' in v:
  i = v['internet']
  if not isinstance(i, dict) or set(i) - {'enabled', 'presets', 'hosts'} or type(i.get('enabled')) is not bool:
   raise ValueError('environment: internet is {enabled: true or false, presets, hosts}')
  pre = i.get('presets') if i.get('presets') is not None else list(env.EGRESS_DEFAULT)
  if not isinstance(pre, list) or any(p not in env.EGRESS_PRESETS for p in pre): raise ValueError('environment: internet presets are some of ' + ', '.join(env.EGRESS_PRESETS))
  hosts = i.get('hosts') or []
  if not isinstance(hosts, list): raise ValueError('environment: internet hosts is a list of host names')
  hosts = sorted({env.egress_host(h) for h in hosts})
  if len(hosts) > env.EGRESS_HOSTS_MAX: raise ValueError(f'environment: at most {env.EGRESS_HOSTS_MAX} added sites')
  out['internet'] = dict(enabled=i['enabled'], presets=[p for p in env.EGRESS_PRESETS if p in pre], hosts=hosts)
 return out

def tp_parse(text):
 """A template's text (JSON) checked and cleaned: {format, schema, name, kind, text, settings}. ValueError with why for anything else."""
 if not isinstance(text, str) or not text.strip(): raise ValueError('Paste a template, or pick one')
 if len(text) > TP_TEXT_MAX: raise ValueError(f'A template is at most {TP_TEXT_MAX // 1024} KB')
 _tp_no_secrets(text)
 try: d = json.loads(text)
 except ValueError: raise ValueError('A template is JSON text (Export gives one)') from None
 if not isinstance(d, dict) or d.get('format') != TP_FORMAT: raise ValueError(f'This is not a project template (its format is not {TP_FORMAT})')
 if d.get('schema') != TP_SCHEMA: raise ValueError(f'This template is schema {d.get("schema")!r}; this hub reads schema {TP_SCHEMA}')
 extra = set(d) - {'format', 'schema', 'name', 'kind', 'text', 'settings'}
 if extra: raise ValueError(f'Unknown field {sorted(extra)[0]!r}: ' + TP_REFUSED)
 s = d.get('settings')
 if not isinstance(s, dict): raise ValueError('settings is an object: checks, routing, environment')
 extra = set(s) - set(TP_SECTIONS)
 if extra: raise ValueError(f'settings: unknown section {sorted(extra)[0]!r}: ' + TP_REFUSED)
 kind = d.get('kind') or 'custom'
 if kind not in TP_KINDS: raise ValueError('kind is one of ' + ', '.join(TP_KINDS))
 out = dict(format=TP_FORMAT, schema=TP_SCHEMA, name=_tp_short(d.get('name'), 'name', TP_NAME_MAX, False), kind=kind,
            text=_tp_short(d.get('text'), 'text', TP_NOTE_MAX), settings={})
 if 'checks' in s: out['settings']['checks'] = _tp_clean_checks(s['checks'])
 if 'routing' in s: out['settings']['routing'] = _tp_clean_routing(s['routing'])
 if 'environment' in s: out['settings']['environment'] = _tp_clean_env(s['environment'])
 return out

def _tp_source(template='', text=''):
 """(doc, where it came from) for a saved or starter template id, or pasted text."""
 if template and text: raise ValueError('Give a template or pasted text, not both')
 if text: return tp_parse(text), 'pasted'
 if not isinstance(template, str) or not TP_ID_RE.match(template or ''): raise ValueError('Pick a template')
 if template.startswith('starter:'):
  key = template[8:]
  if key not in TP_STARTERS: raise ValueError('No such starter template')
  return tp_parse(json.dumps(_tp_starter_doc(key))), template
 with connect() as c: r = c.execute('SELECT text FROM project_templates WHERE id=?', (template,)).fetchone()
 if not r: raise ValueError('No such template')
 return tp_parse(r['text']), template

# ---- the project's settings now, and putting them back ----------------------------------------------------------------------------------
def _tp_snap(c, pid):
 rows = lambda sql, *a: [dict(x) for x in c.execute(sql, a).fetchall()]
 return dict(live_checks=rows('SELECT * FROM live_checks WHERE project=?', pid), route_rules=rows('SELECT * FROM route_rules WHERE scope=?', 'project:' + pid),
             dev_projects=rows('SELECT * FROM dev_projects WHERE project=?', pid), dev_checks=rows('SELECT * FROM dev_checks WHERE project=?', pid),
             dev_egress=rows('SELECT * FROM dev_egress WHERE project=?', pid))
_tp_SNAP_WHERE = dict(live_checks='project=?', route_rules='scope=?', dev_projects='project=?', dev_checks='project=?', dev_egress='project=?')
def _tp_put_back(pid, snap, why='project template rolled back'):
 from hubstore import route_rules as rr, live_checks as lc, environments as env
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  project(c, pid)
  for t, where in _tp_SNAP_WHERE.items():
   key = 'project:' + pid if t == 'route_rules' else pid
   c.execute(f'DELETE FROM {t} WHERE {where}', (key,))
   for row in snap.get(t) or []:
    c.execute(f"INSERT INTO {t}({','.join(row)}) VALUES({','.join('?' * len(row))})", tuple(row.values()))
  c.execute("INSERT OR IGNORE INTO live_check_runs(project,revision,state,started) SELECT id,revision,'queued',? FROM projects WHERE id=? AND revision>0", (time.time(), pid))
  c.execute("UPDATE live_check_runs SET state='queued' WHERE project=? AND state IN ('passed','failed','running','replaced') "
            "AND revision=(SELECT max(u.revision) FROM live_check_runs u WHERE u.project=live_check_runs.project)", (pid,))
  env._changed(c, pid, why)
 rr._cache.clear(); rr._ucache.clear(); lc.LC_WAKE.set()

def _tp_now(c, pid):
 from hubstore import live_checks as lc, route_rules as rr, environments as env
 d = env.describe(c, pid)
 return dict(checks=lc._lc_settings(lc._lc_row(c, pid))['checks'], routing=rr._read(c, 'project:' + pid), hub_routing=rr._read(c, 'hub'),
             env=d, docker=bool(d.get('enabled')))

# ---- the plan --------------------------------------------------------------------------------------------------------------------------------
def _tp_check_text(x):
 from hubstore import live_checks as lc
 bits = [x['kind'].replace('_', ' ')]
 if x.get('patterns'): bits.append(', '.join(x['patterns'][:4]) + (' ...' if len(x['patterns']) > 4 else ''))
 if x.get('formats'): bits.append(', '.join(x['formats']))
 for k, unit in (('max_file_kb', 'KB a file'), ('max_total_mb', 'MB in all'), ('max_files', 'files')):
  if x.get(k): bits.append(f'{x[k]} {unit}')
 if x.get('severity'): bits.append(x['severity'] + ' and above')
 if x.get('text'): bits.append(repr(x['text']))
 if x['kind'] == 'computer': bits.append(f"{x.get('check')} on the home computer")
 bits.append('refuses the save' if x.get('on_fail') == 'refuse' else 'holds the deploy')
 return '; '.join(bits) + ('' if x.get('on', True) else ' (off)')

def tp_plan(c, pid, doc):
 """What the template would change in this project: (steps, warnings, target). Each step: section, what, before, after, loosens."""
 now = _tp_now(c, pid); s = doc['settings']; steps, warns, target = [], [], {}
 # checks: merged by name
 if 'checks' in s:
  have = {x['name'].lower(): x for x in now['checks']}; merged = []
  tnames = {x['name'].lower() for x in s['checks']}
  for x in now['checks']:
   if x['name'].lower() not in tnames: merged.append(x)
  for x in s['checks']:
   old = have.get(x['name'].lower())
   strip = lambda y: {k: v for k, v in y.items() if k != 'id'}
   if old and strip(old) == x: merged.append(old); continue
   merged.append(x)
   loosens = bool(old) and (old.get('on_fail') == 'refuse' and x.get('on_fail') != 'refuse' or old.get('on', True) and not x.get('on', True))
   steps.append(dict(section='checks', what=('Replace the check ' if old else 'Add the check ') + x['name'],
                     before=_tp_check_text(old) if old else None, after=_tp_check_text(x), loosens=loosens))
  if any(x['kind'] == 'deps_clean' for x in s['checks']):
   if not _tp_has_deps(c, pid):
    warns.append('A "no security issues" check passes until this project lists its dependencies (Settings, Dependencies).')
  if any(x['kind'] == 'computer' for x in s['checks']): warns.append("A check on a computer needs that check named in the home computer's agent.json.")
  target['checks'] = merged
 # routing: only ever tightened
 if 'routing' in s:
  r = s['routing']; cur = now['routing']; new = dict(data=cur['data'], computers=cur['computers'], roles=json.loads(json.dumps(cur['roles'])), caps=dict(cur['caps']))
  if r.get('data') and r['data'] != cur['data']:
   if cur['data'] == 'no_cloud' and r['data'] == 'anywhere':
    warns.append("Routing: this project keeps its data off cloud services; a template never loosens that (change it in Setup and routing).")
   elif r['data'] == 'anywhere' and now['hub_routing'].get('data') == 'no_cloud':
    warns.append("Routing: the hub keeps all data off cloud services, so 'anywhere' would change nothing.")
   else:
    new['data'] = r['data']
    steps.append(dict(section='routing', what='Where data may go', before=cur['data'] or "the hub's rule", after=r['data'], loosens=False))
  for k, v in (r.get('caps') or {}).items():
   old = cur['caps'].get(k)
   if old and v > old: warns.append(f'Routing: {k} stays at {old} a day; a template only lowers a cap.'); continue
   if old == v: continue
   new['caps'][k] = v
   steps.append(dict(section='routing', what=f'Daily cap {k}', before=old, after=v, loosens=False))
  for role, x in (r.get('roles') or {}).items():
   v = (x.get('caps') or {}).get('requests_day')
   if not v: continue
   old = ((cur['roles'].get(role) or {}).get('caps') or {}).get('requests_day')
   if old and v > old: warns.append(f'Routing: {role} requests stay at {old} a day; a template only lowers a cap.'); continue
   if old == v: continue
   new['roles'].setdefault(role, dict(prefer=[], caps={}))
   new['roles'][role]['caps'] = dict(requests_day=v)
   steps.append(dict(section='routing', what=f'Daily requests for {role} work', before=old, after=v, loosens=False))
  target['routing'] = new
 # environment
 if 'environment' in s:
  e = s['environment']; d = now['env']; tgt = {}
  if not now['docker'] and ('profile' in e or 'check_preset' in e):
   warns.append('Docker work is off on this hub (Settings, Infrastructure): the profile and tests apply once it is on.')
  if ('profile' in e or 'check_preset' in e) and d.get('require_review'):
   warns.append('This project requires a review with its own offline tests: its Docker profile and tests stay as they are.')
  else:
   cur_profile = d.get('choice') if d.get('source') != 'default' else 'auto'
   cur_profile = cur_profile or 'auto'
   want_profile = e.get('profile', cur_profile)
   want_preset = e.get('check_preset', d.get('check_preset') or '')
   want_repair = e.get('check_repair', bool(d.get('check_repair')))
   if want_preset and want_profile != want_preset: want_preset, want_repair = '', False
   if want_profile != cur_profile:
    steps.append(dict(section='environment', what='Docker profile', before=cur_profile, after=want_profile, loosens=False))
   if (want_preset, want_repair) != (d.get('check_preset') or '', bool(d.get('check_repair'))):
    steps.append(dict(section='environment', what='Offline tests', before=(d.get('check_preset') or 'none') + (' with fixes' if d.get('check_repair') else ''),
                      after=(want_preset or 'none') + (' with fixes' if want_repair else ''), loosens=False))
   if want_profile != cur_profile or (want_preset, want_repair) != (d.get('check_preset') or '', bool(d.get('check_repair'))):
    tgt['profile'] = dict(profile=want_profile, check_preset=want_preset, check_repair=want_repair)
  if 'internet' in e:
   i = e['internet']; eg = d['egress']
   from hubstore import environments as env
   allow = sorted({h for p in i['presets'] for h in env.EGRESS_PRESETS[p][1]} | set(i['hosts'])) if i['enabled'] else []
   if (i['enabled'], allow) != (eg['enabled'], eg['allow']) or (i['presets'], i['hosts']) != (eg['presets'], eg['hosts']):
    loosens = i['enabled'] and (not eg['enabled'] or bool(set(allow) - set(eg['allow'])))
    steps.append(dict(section='environment', what='Internet for Docker workers',
                      before=('on: ' + ', '.join(eg['allow'])) if eg['enabled'] else 'off', after=('on: ' + ', '.join(allow)) if i['enabled'] else 'off', loosens=loosens))
    if loosens: warns.append('Internet for Docker workers: the template lets them reach ' + ', '.join(sorted(set(allow) - set(eg['allow'] if eg['enabled'] else []))) + '.')
    tgt['internet'] = i
  target['environment'] = tgt
 return steps, warns, target

def _tp_has_deps(c, pid):
 from hubstore import deps   # noqa: F401  (its tables)
 return bool(c.execute('SELECT 1 FROM dep_entries WHERE project=? LIMIT 1', (pid,)).fetchone())

def _tp_runs(pid, target, steps):
 """The setter calls that make the plan's changes, in order."""
 from hubstore import live_checks as lc, route_rules as rr, environments as env
 sections = {s['section'] for s in steps}; out = []
 e = target.get('environment') or {}
 if 'environment' in sections and e.get('profile'):
  p = e['profile']; out.append(lambda: env.project_environment_set(pid, p['profile'], check_preset=p['check_preset'], check_repair=p['check_repair']))
 if 'environment' in sections and e.get('internet'):
  i = e['internet']; out.append(lambda: env.project_egress_set(pid, i['enabled'], presets=i['presets'], hosts=i['hosts']))
 if 'routing' in sections:
  r = target['routing']; out.append(lambda: rr.setup_route_rules_set(pid, data=r['data'], computers=r['computers'], roles=r['roles'], caps=r['caps']))
 if 'checks' in sections:
  ch = target['checks']; out.append(lambda: lc._set(pid, dict(checks=ch), 'project template'))
 return out

def _tp_view_steps(steps): return [dict(s) for s in steps]

# ---- operations -----------------------------------------------------------------------------------------------------------------------------
def _tp_by(actor):
 if not actor: return 'portal'
 from hubstore.admins import admin_name
 return admin_name(actor)
def _tp_owner(c, actor, what):
 from hubstore.lookups import _multi_user
 if _multi_user(c) and actor and (actor.get('role') or '') != 'owner': raise PermissionError(f'Only an owner {what}')

def project_templates():
 """Admin (portal): the templates to pick from: the starters (web app, API, mobile, research, infrastructure) and the ones kept on this
 hub, each with what it sets."""
 out = []
 for k in TP_STARTERS:
  d = _tp_starter_doc(k); out.append(dict(id='starter:' + k, name=d['name'], kind=d['kind'], text=d['text'], starter=True, sections=sorted(d['settings'])))
 with connect() as c:
  for r in c.execute('SELECT id,name,kind,text,at,by,from_project FROM project_templates ORDER BY name').fetchall():
   try: d = json.loads(r['text'])
   except ValueError: continue
   out.append(dict(id=r['id'], name=r['name'], kind=r['kind'], text=d.get('text') or '', starter=False, sections=sorted(d.get('settings') or {}),
                   at=r['at'], by=r['by'], from_project=r['from_project']))
 return dict(templates=out, kinds=list(TP_KINDS))

def project_template_export(template: str = '', project_id: str = ''):
 """Admin (portal): a template's text, to keep or load on another hub: a kept or starter template (template), or this project's own
 setup as a template (project_id). A project's setup leaves out what names this hub's computers, with warnings."""
 if project_id:
  doc, warns = _tp_capture(project_id)
  return dict(text=json.dumps(doc, indent=1, ensure_ascii=False), warnings=warns, sha256=_tp_sha(doc))
 doc, _ = _tp_source(template)
 return dict(text=json.dumps(doc, indent=1, ensure_ascii=False), warnings=[], sha256=_tp_sha(doc))

def _tp_capture(pid):
 from hubstore import environments as env
 warns = []
 with connect() as c:
  p = project(c, pid); now = _tp_now(c, pid)
 checks = []
 for x in now['checks']:
  x = {k: v for k, v in x.items() if k != 'id'}
  if x['kind'] == 'computer' and x.get('computer') != 'home':
   warns.append(f"The check {x['name']} runs on one of this hub's computers: left out (a template's computer checks run on the home computer)."); continue
  checks.append(x)
 r = now['routing']; routing = {}
 if r['data']: routing['data'] = r['data']
 if r['caps']: routing['caps'] = r['caps']
 roles = {k: dict(caps=v['caps']) for k, v in r['roles'].items() if (v.get('caps') or {}).get('requests_day')}
 if roles: routing['roles'] = roles
 if r['computers']: warns.append("Routing: the computers this project may use are left out (they are this hub's own).")
 if any(v.get('prefer') for v in r['roles'].values()): warns.append("Routing: preferred routes are left out (they name this hub's computers).")
 d = now['env']; e = {}
 if d.get('source') == 'default': e['profile'] = 'auto'
 elif d.get('choice'): e['profile'] = d['choice']
 else: e['profile'] = 'auto'
 if d.get('check_preset') and e['profile'] == d['check_preset']: e['check_preset'] = d['check_preset']; e['check_repair'] = bool(d.get('check_repair'))
 else: e['check_preset'] = ''; e['check_repair'] = False
 eg = d['egress']; e['internet'] = dict(enabled=eg['enabled'], presets=eg['presets'], hosts=eg['hosts'])
 settings = dict(checks=checks, environment=e)
 if routing: settings['routing'] = routing
 doc = dict(format=TP_FORMAT, schema=TP_SCHEMA, name=('Like ' + p['name'])[:TP_NAME_MAX], kind='custom', text=f"How {p['name']} is set up."[:TP_NOTE_MAX], settings=settings)
 doc = tp_parse(json.dumps(doc))   # the same checks as a pasted template (secrets included)
 return doc, warns

def project_template_save(name: str = '', text: str = '', project_id: str = '', kind: str = 'custom', _actor=None):
 """Admin (portal): keep a template on this hub, from pasted text (one exported here or on another hub) or from a project's own setup
 (project_id: its checks, routing rules and Docker environment; what names this hub's computers is left out). Refused when the text holds
 what looks like a key or password, or anything but checks, routing and environment settings. Returns the template and warnings."""
 if bool(text) == bool(project_id): raise ValueError('Paste a template, or name the project to take it from')
 if kind not in TP_KINDS: raise ValueError('kind is one of ' + ', '.join(TP_KINDS))
 if text: doc, warns = tp_parse(text), []
 else: doc, warns = _tp_capture(project_id)
 if name: doc['name'] = _tp_short(name, 'name', TP_NAME_MAX, False)
 if kind != 'custom': doc['kind'] = kind
 with connect() as c:
  _tp_owner(c, _actor, 'keeps a template')
  if c.execute('SELECT count(*) FROM project_templates').fetchone()[0] >= TP_SAVED_MAX: raise ValueError(f'At most {TP_SAVED_MAX} templates: remove one first')
  tid = 'tpl-' + _secrets.token_hex(6)
  c.execute('INSERT INTO project_templates(id,name,kind,text,at,by,from_project) VALUES(?,?,?,?,?,?,?)',
            (tid, doc['name'], doc['kind'], json.dumps(doc, ensure_ascii=False), time.time(), _tp_by(_actor), project_id or ''))
 return dict(id=tid, name=doc['name'], kind=doc['kind'], sections=sorted(doc['settings']), warnings=warns)

def project_template_remove(template: str, _actor=None):
 """Admin (portal): remove a kept template (starters stay). Projects it was applied to keep their settings and can still roll back."""
 if not isinstance(template, str) or not template.startswith('tpl-'): raise ValueError('Only a kept template can be removed')
 with connect() as c:
  _tp_owner(c, _actor, 'removes a template')
  if not c.execute('DELETE FROM project_templates WHERE id=?', (template,)).rowcount: raise ValueError('No such template')
 return dict(removed=template)

def project_template_preview(project_id: str, template: str = '', text: str = ''):
 """Admin (portal): what applying a template (a kept or starter one, or pasted text) would change in this project, without changing
 anything: sha256 (give it to project_template_apply), changes (section, what, before, after, loosens) and warnings (what is skipped and
 why, and what to know). Nothing in it is sent anywhere."""
 doc, source = _tp_source(template, text)
 with connect() as c:
  project(c, project_id)
  steps, warns, _ = tp_plan(c, project_id, doc)
 return dict(project=project_id, template=doc['name'], kind=doc['kind'], source=source, sha256=_tp_plan_sha(doc, steps), changes=_tp_view_steps(steps),
             warnings=warns, loosens=any(s['loosens'] for s in steps), unchanged=not steps)

def _tp_plan_sha(doc, steps): return _tp_sha(dict(doc=doc, steps=steps))

def project_template_apply(project_id: str, template: str = '', text: str = '', expect_sha256: str = '', note: str = '', _actor=None):
 """Admin (portal, owner, fresh sign-in): make the changes project_template_preview showed (expect_sha256 must match it, so a template
 or a project that changed since is refused). Each change goes through the setting's own operation; if one fails, the project's settings
 are put back and nothing changes. The settings from before are kept for project_template_rollback."""
 note = _tp_short(note, 'note', TP_NOTE_MAX)
 if not isinstance(expect_sha256, str) or not re.fullmatch(r'[0-9a-f]{64}', expect_sha256 or ''): raise ValueError('Preview the template first (expect_sha256)')
 doc, source = _tp_source(template, text)
 with connect() as c:
  _tp_owner(c, _actor, 'applies a template')
  project(c, project_id)
  steps, warns, target = tp_plan(c, project_id, doc)
  if _tp_plan_sha(doc, steps) != expect_sha256: raise ValueError('This is not what you previewed (the template or the project changed since): preview it again')
  snap = _tp_snap(c, project_id)
 if not steps: return dict(apply=None, changes=[], warnings=warns, unchanged=True)
 for run in _tp_runs(project_id, target, steps):
  try: run()
  except Exception as e:
   _tp_put_back(project_id, snap, 'project template not applied')
   raise ValueError(f'Nothing was applied: {e}. Every setting is back as it was') from None
 aid = _tp_record(project_id, 'apply', _tp_by(_actor), doc['name'] + (f' ({source})' if source != 'pasted' else ' (pasted)'), expect_sha256, note, steps, snap)
 _tp_audit('project_template_apply', project_id, dict(template=doc['name'], changes=[s['what'] for s in steps][:30]))
 return dict(apply=aid, changes=_tp_view_steps(steps), warnings=warns, unchanged=False)

def _tp_record(pid, kind, by, name, sha, note, steps, before):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  aid = (c.execute('SELECT MAX(id) FROM project_template_applies').fetchone()[0] or 0) + 1   # counted here, as on PostgreSQL
  c.execute('INSERT INTO project_template_applies(id,project,at,by,kind,template,sha256,note,changes,before) VALUES(?,?,?,?,?,?,?,?,?,?)',
            (aid, pid, time.time(), by, kind, name, sha, note, json.dumps(steps, default=str), json.dumps(before, default=str)))
  old = [r[0] for r in c.execute('SELECT id FROM project_template_applies WHERE project=? ORDER BY id DESC', (pid,)).fetchall()[TP_APPLIES_KEPT:]]
  for i in old: c.execute('DELETE FROM project_template_applies WHERE id=?', (i,))
 return aid
def _tp_audit(op, pid, detail):
 try:
  from hubstore.audit_trail import audit_trail_record
  audit_trail_record(op, key='web', target=pid, project=pid, via='portal', detail=detail)
 except Exception: pass

def project_template_history(project_id: str):
 """Admin (portal): the templates applied to this project and the rollbacks, newest first: when, by whom, which template, the note and
 what each changed."""
 with connect() as c:
  project(c, project_id)
  rows = c.execute('SELECT id,at,by,kind,template,note,changes FROM project_template_applies WHERE project=? ORDER BY id DESC', (project_id,)).fetchall()
 out = []
 for r in rows:
  try: ch = json.loads(r['changes'])
  except ValueError: ch = []
  out.append(dict(id=r['id'], at=r['at'], by=r['by'], kind=r['kind'], template=r['template'], note=r['note'], changes=[x.get('what', '') for x in ch][:30]))
 return dict(project=project_id, history=out)

def project_template_rollback(project_id: str, apply_id: int, note: str = '', _actor=None):
 """Admin (portal, owner, fresh sign-in): put this project's checks, routing rules and Docker environment back as they were just before
 that apply (or rollback). Kept as a rollback, which can itself be rolled back."""
 note = _tp_short(note, 'note', TP_NOTE_MAX)
 if isinstance(apply_id, bool) or not isinstance(apply_id, int) or apply_id < 1: raise ValueError('apply_id is a number from the history')
 with connect() as c:
  _tp_owner(c, _actor, 'rolls a template back')
  project(c, project_id)
  r = c.execute('SELECT before,template FROM project_template_applies WHERE id=? AND project=?', (apply_id, project_id)).fetchone()
  if not r: raise ValueError('No such apply in this project (only the newest are kept)')
  try: target = json.loads(r['before'])
  except ValueError: target = None
  if not isinstance(target, dict) or set(target) != set(_tp_SNAP_WHERE): raise ValueError('That apply did not keep the settings before it')
  now = _tp_snap(c, project_id)
 _tp_put_back(project_id, target)
 steps = [dict(section='all', what=f"Checks, routing and Docker environment as before {r['template']}", before=None, after=None, loosens=False)]
 aid = _tp_record(project_id, 'rollback', _tp_by(_actor), f"rollback of #{apply_id}", '', note, steps, now)
 _tp_audit('project_template_rollback', project_id, dict(rolled_back=apply_id))
 return dict(apply=aid, rolled_back=apply_id)
