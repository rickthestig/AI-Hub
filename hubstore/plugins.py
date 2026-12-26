"""Plugins (hub 1.100.0; docs/plugins.md): widgets, agents and board jobs others write, added to a hub without touching its code.

- A plugin is one plugin.json (a manifest), alone or in a ZIP. No plugin code ever runs on the hub (its screens
  run in a locked frame of the browser, see below). It may bring widgets (the same kinds people build: live data read with the viewer's own rights, links or a note; hubstore/widgets.py),
  agents (a named set of instructions an owner sends board work with) and board jobs (an item or task added to the agent board on a schedule,
  in the projects the owner picks; hubstore/board.py). A plugin that ships with the hub (bundled, builtin/plugins/<id>/plugin.json) may also
  put files on computers and run its installer there (computer): the Agent Kit is the first one. A plugin uploaded or fetched from GitHub may
  not, so nothing a third party writes runs on anyone's computer through a plugin.
- Permissions follow from what a plugin brings (PL_PERMS): widgets, agents, board and computers. A plugin is installed off. An owner turns it
  on and, in the same step, approves each permission it needs; nothing works without its permission. A bundled plugin the release turns on
  (default on) starts on with its permissions approved, because it came with the hub the owner installed; the owner may turn it off (not
  remove it).
- Who: owners (the hub's own account and co-owners) install, turn on, set up, update and remove. Security admins may turn a plugin off and turn
  every plugin off (the hub-wide switch); auditors and security admins read the list. On a hub for more than one person, owners also choose who
  may place a plugin's widgets (everyone or some groups); updates there always wait for an owner's OK.
- Updates: a plugin with a GitHub source (source.github, owner/repo) is checked against that repository's latest release (its asset plugin.zip,
  <id>.zip, <id>-plugin.zip or plugin.json). A newer version waits as pending. It goes in by itself only when the owner allowed safe updates
  (single-person hubs, the default), it asks for no new permission and its agent, job, link and note text is unchanged; otherwise it waits for
  the owner's OK while the version in use keeps running. An update never touches the owner's settings, people's layouts or the widget ids
  (p_<plugin>_<key>), so what someone arranged stays.
- Data collectors (1.113.0; hubstore/plugin_data.py): a plugin may also ask to read what happens on the hub (collect: agents, board,
  responses, needs_you, handoffs). Each is its own read-only permission (read_...), approved like the others. Still no plugin code runs on the
  hub: an owner makes the plugin a read key, and whatever program the plugin's author ships (or the owner's own script) reads with it over
  GET /remote/plugin-data, only the kinds approved and only in the projects the owner picked (data_projects).
- Screens of its own (1.310.0; hubstore/plugin_app.py, plugin_calls.py, plugin_store.py; docs/plugin-api.md): a plugin that comes as a ZIP may
  bring web pages (app), shown in a locked frame of the browser. Their code never runs on the hub, and each thing they may do is a permission
  of its own that an owner approves. A version with other files never goes in by itself.
- Records: installs, turning on and off, approvals, updates and removals are kept in plugin_log (and, as portal operations, in the audit
  trail). New tables only; plain SQL that runs on SQLite and PostgreSQL."""
import base64, datetime, hashlib, io, json, re, threading, time, zipfile
from pathlib import Path
from urllib.parse import urlsplit
from hubstore.db import connect
from hubstore.policy import Forbidden
from hubstore.teamwork import hub_mode
from hubstore.admins import _owner_actor
from hubstore.formats import _pc
from hubstore.routines import _parse as _pl_parse, _next as _pl_next, _zone as _pl_zone, _canon as _pl_canon
from hubstore.widgets import _wg_spec, _wg_forget
from hubstore import board as _pl_board
from hubstore.planted_marks import planted_holds_update, planted_plugin, planted_plugin_ready
from hubstore import plugin_app as _pl_app, plugin_store as _pl_items

PL_ROOT=Path(__file__).resolve().parent.parent
PL_BUNDLED_DIR=PL_ROOT/'builtin'/'plugins'   # one folder per bundled plugin, each with its plugin.json
PL_ID_RE=re.compile(r'[a-z0-9][a-z0-9-]{1,31}')
PL_KEY_RE=re.compile(r'[a-z0-9][a-z0-9-]{0,23}')
PL_VERSION_RE=re.compile(r'\d{1,6}(?:\.\d{1,6}){1,3}')
PL_REPO_RE=re.compile(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}')
PL_KEYS=frozenset({'format','id','name','version','description','author','homepage','hub','source','default','widgets','agents','jobs','computer','collect','app'})
PL_PERMS=dict(widgets='Show widgets people may put on their pages (each person reads them with their own rights)',
 agents='Add agent profiles an owner can send board work with',
 board='Add items or tasks to the agent board on a schedule, in the projects you pick',
 computers='Put files on computers and run its installer there (plugins that come with the hub only)',
 read_agents='Read which agents are working: their names, computers, projects, state and what each says it is doing',
 read_board='Read board items and tasks at each stage: titles, status, and which agent works on and reviews each',
 read_responses='Read what agents and reviewers answered on board tasks, and what agents reported when they finished',
 read_needs_you='Read what waits on people: board tasks in Needs you, agents asking a question and approvals waiting',
 read_handoffs='Read hand-offs between computers and agents: who sent what to whom, the start of each prompt and its state')
PL_READS=('agents','board','responses','needs_you','handoffs')   # what a data collector may read (collect.reads), each the permission read_<kind>
PL_WHY_MAX=600
PL_ORIGINS=('bundled','upload','github')
PL_MAX=10                      # widgets, agents or jobs one plugin brings
PL_INSTALLED_MAX=50            # plugins on one hub
PL_MANIFEST_MAX=256*1024       # characters of plugin.json
PL_ZIP_MAX=8*1024*1024         # bytes of a plugin ZIP (also what the hub downloads)
PL_FILES_MAX=4*1024*1024       # bytes a computer contribution hands out
PL_NAME_MAX=80; PL_TEXT_MAX=300; PL_INSTR_MAX=6000; PL_DETAIL_MAX=8000; PL_LOG_KEPT=200
PL_EVERY_MIN=60                # a plugin's board job runs at most once an hour
PL_HUB_DEFAULTS=dict(on=True,upload=True,github=True,check_hours=24,updates='safe')
PL_UPDATES=('safe','ask')
PL_GITHUB_HOSTS=('api.github.com','github.com','objects.githubusercontent.com','release-assets.githubusercontent.com','codeload.github.com')
PL_TIMEOUT=20
PL_KIT_NAME='AI Hub Agent Kit'   # the project an Agent Kit came from before it was a plugin (client/aihubclient/kit.py)
_PL_TICK=threading.Lock()

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS plugins(id TEXT PRIMARY KEY,origin TEXT NOT NULL,manifest TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'off',approved TEXT NOT NULL DEFAULT '[]',
  settings TEXT NOT NULL DEFAULT '{}',installed REAL NOT NULL,updated REAL NOT NULL,by TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS plugin_pending(plugin TEXT PRIMARY KEY,manifest TEXT NOT NULL DEFAULT '',found REAL NOT NULL,source TEXT NOT NULL DEFAULT '',
  error TEXT NOT NULL DEFAULT '',checked REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS plugin_runs(plugin TEXT NOT NULL,job TEXT NOT NULL,project TEXT NOT NULL,next REAL,last REAL,task TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT '',PRIMARY KEY(plugin,job,project));
 CREATE TABLE IF NOT EXISTS plugin_log(id INTEGER PRIMARY KEY AUTOINCREMENT,plugin TEXT NOT NULL,at REAL NOT NULL,event TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '',
  by TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS plugin_log_plugin ON plugin_log(plugin,id);
 ''')

# ---- the hub's version -------------------------------------------------------------------------------------------------------------------------
_PL_VERSION=[]
def _pl_hub_version():
 if not _PL_VERSION:
  try: m=re.search(r"^VERSION='([^']+)'",(PL_ROOT/'server.py').read_text(encoding='utf-8'),re.M)
  except OSError: m=None
  _PL_VERSION.append(m.group(1) if m else '0.0.0')
 return _PL_VERSION[0]
def _pl_vkey(v):
 try: return tuple(int(x) for x in str(v).split('.'))+(0,)*(4-len(str(v).split('.')))
 except ValueError: return (0,)

# ---- reading a manifest -----------------------------------------------------------------------------------------------------------------------
def _pl_text(v,name,most,need=False,lines=False):
 if v is None: v=''
 if not isinstance(v,str): raise ValueError(f'{name} must be text')
 v=v.replace('\r\n','\n').strip() if lines else ' '.join(v.split())
 if need and not v: raise ValueError(f'The plugin needs {name}')
 if len(v)>most: raise ValueError(f'{name[0].upper()+name[1:]} is longer than {most} characters')
 if any((ord(ch)<32 and not (lines and ch in '\n\t')) or ord(ch)==127 for ch in v): raise ValueError(f'{name[0].upper()+name[1:]} is plain text')
 return v
def _pl_list(m,name):
 v=m.get(name) or []
 if not isinstance(v,list) or len(v)>PL_MAX: raise ValueError(f'{name} is a list of up to {PL_MAX}')
 seen=set()
 for x in v:
  if not isinstance(x,dict): raise ValueError(f'Each entry of {name} is an object')
  k=x.get('key')
  if not isinstance(k,str) or not PL_KEY_RE.fullmatch(k): raise ValueError(f'Each entry of {name} has a key: lowercase letters, digits and dashes, up to 24')
  if k in seen: raise ValueError(f'Two entries of {name} share the key {k}')
  seen.add(k)
 return v
def _pl_manifest(m,bundled=False,code=''):
 """A plugin.json as the hub keeps it, or ValueError saying what is wrong. code: the digest of its files, for a manifest the hub kept itself."""
 if not isinstance(m,dict): raise ValueError('plugin.json must hold one object')
 bad=sorted(set(m)-PL_KEYS)
 if bad: raise ValueError(f'plugin.json has an unknown setting: {bad[0][:40]}')
 if m.get('format',1)!=1: raise ValueError('This hub reads plugin format 1')
 pid=m.get('id')
 if not isinstance(pid,str) or not PL_ID_RE.fullmatch(pid): raise ValueError('id: lowercase letters, digits and dashes, 2 to 32')
 ver=m.get('version')
 if not isinstance(ver,str) or not PL_VERSION_RE.fullmatch(ver): raise ValueError('version looks like 1.0 or 1.2.3')
 out=dict(format=1,id=pid,name=_pl_text(m.get('name'),'a name',PL_NAME_MAX,True),version=ver,description=_pl_text(m.get('description'),'description',PL_TEXT_MAX),
  author=_pl_text(m.get('author'),'author',PL_NAME_MAX),homepage='',hub='',source={},default='off',widgets=[],agents=[],jobs=[],computer=None)
 home=m.get('homepage') or ''
 if home:
  u=urlsplit(home) if isinstance(home,str) and len(home)<=300 and not any(ch.isspace() for ch in home) else None
  if not u or u.scheme!='https' or not u.hostname or '@' in u.netloc: raise ValueError('homepage is an https:// address')
  out['homepage']=home
 need=m.get('hub') or ''
 if need:
  mm=re.fullmatch(r'>=\s*(\d{1,6}(?:\.\d{1,6}){1,3})',need) if isinstance(need,str) else None
  if not mm: raise ValueError('hub names the oldest hub it runs on, such as ">=1.100.0"')
  out['hub']='>='+mm.group(1)
 src=m.get('source') or {}
 if not isinstance(src,dict) or set(src)-{'github'}: raise ValueError('source is {"github": "owner/repository"}')
 if src.get('github'):
  if not isinstance(src['github'],str) or not PL_REPO_RE.fullmatch(src['github']): raise ValueError('source.github is owner/repository')
  out['source']={'github':src['github']}
 default=m.get('default') or 'off'
 if default not in ('on','off'): raise ValueError('default is on or off')
 out['default']=default if bundled else 'off'
 for w in _pl_list(m,'widgets'):
  if set(w)-{'key','spec'}: raise ValueError('Each widget is a key and a spec')
  try: spec=_wg_spec(w.get('spec'))
  except ValueError as e: raise ValueError(f"Widget {w['key']}: {e}") from None
  out['widgets'].append(dict(key=w['key'],spec=spec))
 for a in _pl_list(m,'agents'):
  if set(a)-{'key','name','description','instructions'}: raise ValueError('Each agent is a key, name, description and instructions')
  out['agents'].append(dict(key=a['key'],name=_pl_text(a.get('name'),'an agent name',PL_NAME_MAX,True),description=_pl_text(a.get('description'),'an agent description',PL_TEXT_MAX),
   instructions=_pl_text(a.get('instructions'),'agent instructions',PL_INSTR_MAX,True,lines=True)))
 agents={a['key'] for a in out['agents']}
 for j in _pl_list(m,'jobs'):
  if set(j)-{'key','title','detail','schedule','kind','size','agent','use_tools','project'}: raise ValueError(f"Job {j['key']} has an unknown setting")
  sched=_pl_schedule(j.get('schedule') or '')
  kind=j.get('kind') or 'item'
  if kind not in ('item','task'): raise ValueError(f"Job {j['key']}: kind is item (the leader breaks it into tasks) or task")
  size=j.get('size') or 'small'
  if size not in ('small','big'): raise ValueError(f"Job {j['key']}: size is small or big")
  agent=j.get('agent') or ''
  if agent and agent not in agents: raise ValueError(f"Job {j['key']} names the agent {str(agent)[:24]}, which the plugin does not bring")
  use=j.get('use_tools')
  if use is not None and not isinstance(use,bool): raise ValueError(f"Job {j['key']}: use_tools is true or false")
  where=j.get('project') or 'each'
  if where not in ('each','none'): raise ValueError(f"Job {j['key']}: project is each (once in each project you pick) or none (once, in no project)")
  out['jobs'].append(dict(key=j['key'],title=_pl_text(j.get('title'),'a job title',_pl_board.TITLE_MAX,True),detail=_pl_text(j.get('detail'),'job detail',PL_DETAIL_MAX,lines=True),
   schedule=sched,kind=kind,size=size,agent=agent,use_tools=use,project=where))
 comp=m.get('computer')
 if comp is not None:
  if not bundled: raise ValueError('Only plugins that come with the hub put files on computers: this plugin asks to (computer), so the hub refuses it')
  if not isinstance(comp,dict) or set(comp)-{'dir','run'}: raise ValueError('computer is {"dir": a folder of the hub, "run": its installer}')
  d=comp.get('dir'); run=comp.get('run')
  if not isinstance(d,str) or not re.fullmatch(r'builtin/[A-Za-z0-9._/-]{1,100}',d) or '..' in d.split('/'): raise ValueError('computer.dir is a folder under builtin/')
  if not isinstance(run,str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,60}\.py',run): raise ValueError('computer.run is the installer, a .py file in that folder')
  out['computer']=dict(dir=d.rstrip('/'),run=run)
 col=m.get('collect')
 if col is not None:   # 1.113.0: a data collector (hubstore/plugin_data.py); the key appears only when given, so older manifests compare equal
  if not isinstance(col,dict) or set(col)-{'reads','why'}: raise ValueError('collect is {"reads": [what it reads], "why": what it does with it}')
  reads=col.get('reads')
  if not isinstance(reads,list) or not reads or not all(isinstance(x,str) for x in reads): raise ValueError('collect.reads lists what it reads: '+', '.join(PL_READS))
  bad=[x for x in reads if x not in PL_READS]
  if bad: raise ValueError(f'collect.reads: {bad[0][:24]} is not something a plugin may read ('+', '.join(PL_READS)+')')
  out['collect']=dict(reads=[x for x in PL_READS if x in reads],why=_pl_text(col.get('why'),'collect.why (what it does with what it reads)',PL_WHY_MAX,True,lines=True))
 if m.get('app') is not None: out['app']=_pl_app.pa_manifest(m['app'],code)   # 1.310.0: screens of its own; like collect, there only when given
 if not (out['widgets'] or out['agents'] or out['jobs'] or out['computer'] or out.get('collect') or out.get('app')): raise ValueError('The plugin brings nothing: no widgets, agents, jobs, screens, computer files or data it collects')
 return out
def _pl_schedule(text):
 try: p=_pl_parse(text)
 except ValueError as e: raise ValueError(f'A job schedule: {e}') from None
 if p[0]=='every' and p[1]<PL_EVERY_MIN: raise ValueError(f'A plugin job runs at most once every {PL_EVERY_MIN} minutes')
 return _pl_canon(p)
def _pl_perms(m):
 reads=(m.get('collect') or {}).get('reads') or []
 return [k for k,on in (('widgets',m['widgets']),('agents',m['agents']),('board',m['jobs']),('computers',m['computer'])) if on]+['read_'+x for x in PL_READS if x in reads]+_pl_app.pa_perms(m)
def _pl_perm_text(k,m=None): return PL_PERMS.get(k) or _pl_app.pa_perm_text(k,m)
def _pl_code(m): return (m.get('app') or {}).get('code','')
def _pl_runs(m): return [_pl_code(m)]+sorted(p['sha256'] for p in (m.get('app') or {}).get('parts',[]))   # everything of it that a browser runs
def _pl_mark(m): return hashlib.sha256(json.dumps(m,sort_keys=True).encode()).hexdigest()[:24]   # one version, so that a yes is for the version that was shown
def _pl_text_sig(m):
 """What an update may not change by itself: the agents' and jobs' text and every link and note."""
 words=dict(agents=m['agents'],jobs=m['jobs'],widgets=[w for w in m['widgets'] if w['spec'].get('kind')!='data'])
 if m.get('collect'): words['collect_why']=m['collect']['why']   # 1.113.0: what it says it does with the data
 if m.get('app'): words['app']=m['app']   # 1.310.0: its code, and what its screens may do
 return hashlib.sha256(json.dumps(words,sort_keys=True).encode()).hexdigest()
def _pl_needs_hub(m):
 if m['hub'] and _pl_vkey(m['hub'][2:])>_pl_vkey(_pl_hub_version()): return f"{m['name']} needs hub {m['hub'][2:]} or newer; this hub is {_pl_hub_version()}"
 return ''

def _pl_read(manifest=None,zip_b64=''):
 """A manifest from a dict, JSON text or a base64 ZIP (plugin.json at its top or in its one top folder)."""
 if zip_b64:
  if not isinstance(zip_b64,str): raise ValueError('zip_b64 is the ZIP, base64')
  try: raw=base64.b64decode(zip_b64,validate=True)
  except ValueError: raise ValueError('zip_b64 is not base64') from None
  return _pl_from_zip(raw)
 if isinstance(manifest,str):
  if len(manifest)>PL_MANIFEST_MAX: raise ValueError(f'plugin.json is longer than {PL_MANIFEST_MAX} characters')
  try: manifest=json.loads(manifest)
  except ValueError: raise ValueError('plugin.json is not JSON') from None
 if manifest is None: raise ValueError('Send plugin.json (manifest), a ZIP (zip_b64) or a GitHub repository (github)')
 if len(json.dumps(manifest))>PL_MANIFEST_MAX: raise ValueError(f'plugin.json is longer than {PL_MANIFEST_MAX} characters')
 return manifest
def _pl_from_zip(raw): return _pl_unzip(raw)[0]
def _pl_unzip(raw):
 """(manifest, its other files {path: bytes} or None when it has no screens) from a ZIP."""
 if len(raw)>PL_ZIP_MAX: raise ValueError(f'A plugin ZIP is up to {PL_ZIP_MAX//1024//1024} MiB')
 if raw[:1]=='{'.encode(): return _pl_read(raw.decode('utf-8','replace')),None   # a release asset that is plugin.json itself
 try: z=zipfile.ZipFile(io.BytesIO(raw))
 except _pl_app.PA_BROKEN: raise ValueError('That is not a ZIP') from None
 names=[n for n in z.namelist() if not n.endswith('/')]
 hits=[n for n in names if n=='plugin.json' or (n.count('/')==1 and n.endswith('/plugin.json'))]
 if len(hits)!=1: raise ValueError('The ZIP holds no plugin.json at its top or in its one top folder' if not hits else 'The ZIP holds more than one plugin.json')
 info=z.getinfo(hits[0])
 if info.file_size>PL_MANIFEST_MAX: raise ValueError(f'plugin.json is longer than {PL_MANIFEST_MAX} characters')
 try: m=_pl_read(z.read(hits[0]).decode('utf-8'))
 except UnicodeDecodeError: raise ValueError('plugin.json is not UTF-8 text') from None
 except _pl_app.PA_BROKEN as e: raise ValueError(f'The ZIP could not be read: {e.__class__.__name__}') from None
 return m,_pl_app.pa_unzip(raw,hits[0][:-len('plugin.json')]) if isinstance(m,dict) and m.get('app') else None
def _pl_checked(raw,files):
 """A checked manifest, with the digest of its files when it has screens."""
 return _pl_app.pa_finish(_pl_manifest(raw),files)

# ---- GitHub releases --------------------------------------------------------------------------------------------------------------------------
def _pl_http_get(url):
 """One GET to GitHub, to the address that was checked, following up to three redirects to GitHub's own hosts. Returns (status, bytes).
 The tests replace PL_FETCH."""
 from hubstore.webhooks import _PinnedHTTPS, _wh_address
 for _ in range(4):
  u=urlsplit(url)
  if u.scheme!='https' or u.hostname not in PL_GITHUB_HOSTS: raise ValueError('The hub fetches plugins from GitHub only')
  ip=_wh_address(u.hostname,u.port or 443,False)
  conn=_PinnedHTTPS(u.hostname,ip,u.port or 443,PL_TIMEOUT)
  try:
   conn.request('GET',(u.path or '/')+('?'+u.query if u.query else ''),headers={'User-Agent':'AI-Hub-Plugins/1','Accept':'application/vnd.github+json, application/octet-stream, */*'})
   r=conn.getresponse()
   if r.status in (301,302,303,307,308) and r.getheader('Location'):
    url=r.getheader('Location'); r.read(1024); continue
   data=r.read(PL_ZIP_MAX+1)
   if len(data)>PL_ZIP_MAX: raise ValueError('GitHub answered with more than a plugin may hold')
   return r.status,data
  except OSError as e: raise ValueError(f'Could not reach {u.hostname}: {e.__class__.__name__}') from None
  finally: conn.close()
 raise ValueError('GitHub sent the hub round too many redirects')
PL_FETCH=_pl_http_get
def _pl_github(repo,pid=''):
 """(manifest dict, its files or None, where it came from) from a repository's latest release."""
 if not isinstance(repo,str) or not PL_REPO_RE.fullmatch(repo.strip().strip('/')): raise ValueError('github is owner/repository')
 repo=repo.strip().strip('/')
 status,data=PL_FETCH(f'https://api.github.com/repos/{repo}/releases/latest')
 if status==404: raise ValueError(f'{repo} has no release on GitHub (or is private)')
 if status>=400: raise ValueError(f'GitHub answered {status} for {repo}')
 try: rel=json.loads(data)
 except ValueError: raise ValueError('GitHub answered with something that is not JSON') from None
 assets={a.get('name'):a for a in (rel.get('assets') or []) if isinstance(a,dict)}
 names=['plugin.zip']+([f'{pid}.zip',f'{pid}-plugin.zip'] if pid else sorted(n for n in assets if isinstance(n,str) and n.endswith('.zip')))+['plugin.json']
 for name in dict.fromkeys(names):
  a=assets.get(name)
  if not a or not isinstance(a.get('browser_download_url'),str): continue
  if (a.get('size') or 0)>PL_ZIP_MAX: raise ValueError(f'{name} in {repo} is larger than a plugin may be')
  status,raw=PL_FETCH(a['browser_download_url'])
  if status>=400: raise ValueError(f'GitHub answered {status} for {name}')
  return *_pl_unzip(raw),f"{repo} {rel.get('tag_name') or ''}".strip()
 raise ValueError(f"The latest release of {repo} has no plugin.zip, <id>.zip or plugin.json")

# ---- stored plugins ---------------------------------------------------------------------------------------------------------------------------
def _pl_hub(c):
 r=c.execute("SELECT value FROM meta WHERE key='plugins'").fetchone()
 try: v=json.loads(r[0]) if r else {}
 except (TypeError,ValueError): v={}
 out=dict(PL_HUB_DEFAULTS)
 if isinstance(v,dict): out.update({k:v[k] for k in PL_HUB_DEFAULTS if k in v})
 if hub_mode(c)=='multi': out['updates']='ask'
 return out
def _pl_hub_save(c,h):
 c.execute("INSERT INTO meta(key,value) VALUES('plugins',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(json.dumps({k:h[k] for k in PL_HUB_DEFAULTS}),))
def _pl_j(text,default):
 try: v=json.loads(text)
 except (TypeError,ValueError): return default
 return v if isinstance(v,type(default)) else default
def _pl_row(c,pid):
 r=c.execute('SELECT * FROM plugins WHERE id=?',(pid,)).fetchone() if isinstance(pid,str) else None
 if not r: raise ValueError('No such plugin')
 return r
def _pl_load(r):
 return dict(id=r['id'],origin=r['origin'],m=_pl_j(r['manifest'],{}),state=r['state'],approved=_pl_j(r['approved'],[]),settings=_pl_j(r['settings'],{}),
  installed=r['installed'],updated=r['updated'],by=r['by'])
def _pl_settings(p):
 s=dict(projects=[],widgets_for='everyone',computers='all',jobs={},tz='UTC',kit_source='bundled',data_projects=[],
  app_projects=[],app_for='everyone',sites=[],data_mb=_pl_items.PX_MB)   # data_projects (1.113.0): 'all' or project ids a collector reads; 1.310.0: where its screens work, who opens them, the optional sites that are on, the most MB it keeps in a project
 s.update({k:v for k,v in (p.get('settings') or {}).items() if k in s})
 return s
def _pl_log(c,pid,event,detail='',by=''):
 c.execute('INSERT INTO plugin_log(plugin,at,event,detail,by) VALUES(?,?,?,?,?)',(pid,time.time(),event,str(detail)[:500],by[:120]))
 c.execute('DELETE FROM plugin_log WHERE plugin=? AND id NOT IN (SELECT id FROM plugin_log WHERE plugin=? ORDER BY id DESC LIMIT ?)',(pid,pid,PL_LOG_KEPT))
def _pl_by(actor):
 if not actor: return 'the hub account'
 return f"{actor.get('name') or actor.get('user') or 'an admin'}"
def _pl_active(c,p,perm,h=None):
 """Whether this plugin's perm works now: the hub-wide switch on, the plugin on and the permission approved."""
 h=h or _pl_hub(c)
 return bool(h['on'] and p['state']=='on' and perm in p['approved'] and perm in _pl_perms(p['m']))
def _pl_wid(pid,key): return f'p_{pid}_{key}'
def _pl_job_id(pid,key): return f'pl-{pid}-{key}'[:40].rstrip('-')

# ---- bundled plugins ----------------------------------------------------------------------------------------------------------------------------
def _pl_kit_project(c):
 """The one protected project named like the Agent Kit, so a hub that used it keeps using it (existing installs keep working)."""
 rows=c.execute('SELECT p.id FROM projects p JOIN protected x ON x.project=p.id WHERE p.name=?',(PL_KIT_NAME,)).fetchall()
 return rows[0][0] if len(rows)==1 else ''
_PL_FOLDERS={}
def _pl_bundled(d):
 """The manifest of a plugin that comes with the hub, with the digest of its files (worked out again only when a file changed)."""
 look=tuple(sorted((str(f),f.stat().st_mtime_ns,f.stat().st_size) for f in d.rglob('*') if f.is_file()))
 if _PL_FOLDERS.get(str(d),('',))[0]!=look:
  m=_pl_manifest(json.loads((d/'plugin.json').read_text(encoding='utf-8')),bundled=True)
  if m.get('app'): _pl_app.pa_finish(m,_pl_app.pa_folder(d))
  _PL_FOLDERS[str(d)]=(look,json.dumps(m))
 return json.loads(_PL_FOLDERS[str(d)][1])
def plugins_sync_bundled():
 """Bring the plugins that ship with this hub (PL_BUNDLED_DIR) into the list: a new one starts on (with its permissions approved) when its
 manifest says default on, else off; a newer one replaces the manifest, keeps the owner's settings and choice, and leaves any new permission
 unapproved until the owner approves it. Returns the ids seen."""
 seen=[]
 try: dirs=sorted(d for d in PL_BUNDLED_DIR.iterdir() if d.is_dir() and not d.is_symlink())
 except OSError: return seen
 for d in dirs:
  try: m=_pl_bundled(d)
  except (OSError,ValueError): continue
  if m['id']!=d.name: continue
  seen.append(m['id'])
  with connect() as c:
   c.execute('BEGIN IMMEDIATE'); now=time.time()
   r=c.execute('SELECT * FROM plugins WHERE id=?',(m['id'],)).fetchone()
   if not r:
    settings={}
    if m['computer'] and m['id']=='agent-kit':
     kit=_pl_kit_project(c)
     if kit: settings['kit_source']=kit
    on=m['default']=='on'
    c.execute('INSERT INTO plugins(id,origin,manifest,state,approved,settings,installed,updated,by) VALUES(?,?,?,?,?,?,?,?,?)',
     (m['id'],'bundled',json.dumps(m),'on' if on else 'off',json.dumps(_pl_perms(m) if on else []),json.dumps(settings),now,now,'the hub release'))
    _pl_log(c,m['id'],'installed',f"version {m['version']}, came with the hub"+('; on' if on else ''),'the hub release')
    continue
   if r['origin']!='bundled': continue   # an uploaded plugin of the same id stays as the owner installed it
   old=_pl_j(r['manifest'],{})
   if old==m: continue
   c.execute('UPDATE plugins SET manifest=?,updated=? WHERE id=?',(json.dumps(m),now,m['id'])); _pl_app.pa_tidy(c,m['id'],m)
   new=[x for x in _pl_perms(m) if x not in _pl_j(r['approved'],[])]
   _pl_log(c,m['id'],'updated',f"version {old.get('version','?')} to {m['version']} with the hub"+(f"; waits for your OK on: {', '.join(new)}" if new and r['state']=='on' else ''),'the hub release')
 return seen
try: plugins_sync_bundled()
except Exception: pass   # a busy or read-only database at start: plugins_list syncs again

# ---- what the portal shows --------------------------------------------------------------------------------------------------------------------------
def _pl_choices(c):
 projects=[dict(id=r[0],name=r[1]) for r in c.execute('SELECT id,name FROM projects ORDER BY name')]
 groups=[dict(id=r[0],name=r[1]) for r in c.execute('SELECT id,name FROM hub_groups ORDER BY name')]
 from hubstore.computers import computers_list
 comps=[dict(id=x['id'],name=x['name']) for x in computers_list() if x['id']]
 return dict(projects=projects,groups=groups,computers=comps)
def _pl_view(c,p,h,full=True):
 m=p['m']; s=_pl_settings(p); needs=_pl_perms(m); missing=[x for x in needs if x not in p['approved']]
 out=dict(id=p['id'],name=m.get('name',p['id']),version=m.get('version',''),description=m.get('description',''),author=m.get('author',''),homepage=m.get('homepage',''),
  origin=p['origin'],state=p['state'],needs=needs,approved=[x for x in p['approved'] if x in needs],missing=missing,active=h['on'] and p['state']=='on',
  source=m.get('source') or {},settings=s,installed=p['installed'],updated=p['updated'],by=p['by'],removable=p['origin']!='bundled',
  widgets=[dict(id=_pl_wid(p['id'],w['key']),title=w['spec'].get('title',''),kind=w['spec'].get('kind','data'),size=w['spec'].get('size','small')) for w in m.get('widgets',[])],
  agents=[dict(key=a['key'],name=a['name'],description=a['description']) for a in m.get('agents',[])],
  computer=bool(m.get('computer')),hub_needed=m.get('hub',''),too_old=_pl_needs_hub(m) if m else '')
 if m.get('collect'):
  from hubstore.plugin_data import _pd_view
  out['collect']=dict(reads=m['collect']['reads'],why=m['collect']['why'],**_pd_view(c,p['id']))
 if m.get('app'):   # 1.310.0
  out['app']=_pl_app_view(c,p); out['perm_text']={k:_pl_perm_text(k,m) for k in needs}
 runs={(r['job'],r['project']):r for r in c.execute('SELECT * FROM plugin_runs WHERE plugin=?',(p['id'],))}
 jobs=[]
 for j in m.get('jobs',[]):
  js=(s['jobs'] or {}).get(j['key']) or {}
  sched=js.get('schedule',j['schedule']) if isinstance(js,dict) else j['schedule']
  targets=_pl_targets(c,s,j)
  jobs.append(dict(key=j['key'],title=j['title'],kind=j['kind'],project=j['project'],schedule=sched,default_schedule=j['schedule'],off=bool(isinstance(js,dict) and js.get('off')),
   agent=j['agent'],runs=[dict(project=t,next=runs[(j['key'],t)]['next'] if (j['key'],t) in runs else None,last=runs[(j['key'],t)]['last'] if (j['key'],t) in runs else None,
    task=runs[(j['key'],t)]['task'] if (j['key'],t) in runs else '',note=runs[(j['key'],t)]['note'] if (j['key'],t) in runs else '') for t in targets]))
 out['jobs']=jobs
 pend=c.execute('SELECT * FROM plugin_pending WHERE plugin=?',(p['id'],)).fetchone()
 if pend:
  pm=_pl_j(pend['manifest'],{})
  out['pending']=dict(version=pm.get('version',''),needs=_pl_perms(pm) if pm else [],new_perms=[x for x in (_pl_perms(pm) if pm else []) if x not in p['approved']],perm_text={k:_pl_perm_text(k,pm) for k in _pl_perms(pm)} if pm else {},
   code_changed=bool(pm) and _pl_runs(pm)!=_pl_runs(m),mark=_pl_mark(pm) if pm else '',
   text_changed=bool(pm) and _pl_text_sig(pm)!=_pl_text_sig(m),found=pend['found'],source=pend['source'],error=pend['error'],checked=pend['checked'],planted=planted_plugin(c,pm,True) if pm else []) if pm or pend['error'] else None
 else: out['pending']=None
 out['planted']=planted_plugin(c,m) if p['origin']!='bundled' else []   # 1.234.0: signs of planted instructions in its texts (hubstore/planted_marks.py)
 if full: out['log']=[dict(at=r['at'],event=r['event'],detail=r['detail'],by=r['by']) for r in c.execute('SELECT * FROM plugin_log WHERE plugin=? ORDER BY id DESC LIMIT 10',(p['id'],))]
 return out
def _pl_app_view(c,p):
 a=p['m']['app']; parts=_pl_app.pa_parts(c,p); kept,size=_pl_items.px_usage(c,p['id'])
 return dict({k:a[k] for k in ('screens','opens','files','data','board','previews','sites')},parts=parts,ready=all(x['ready'] for x in parts),bytes_kept=size,items_kept=kept)
def _pl_answer(c,actor=None):
 h=_pl_hub(c); role='owner' if not actor else (actor.get('role') or '')
 rows=[_pl_load(r) for r in c.execute('SELECT * FROM plugins ORDER BY origin,id')]
 return dict(hub=h,mode=hub_mode(c),version=_pl_hub_version(),perms=PL_PERMS,may=dict(manage=role=='owner',turn_off=role in ('owner','security')),
  plugins=[_pl_view(c,p,h) for p in rows],choices=_pl_choices(c) if role=='owner' else dict(projects=[],groups=[],computers=[]),max=PL_INSTALLED_MAX)
def _pl_preview(m,c=None,origin='upload',where=''):
 out=dict(id=m['id'],name=m['name'],version=m['version'],description=m['description'],author=m['author'],homepage=m['homepage'],origin=origin,source=m['source'],
  needs=_pl_perms(m),perm_text={k:_pl_perm_text(k,m) for k in _pl_perms(m)},widgets=[dict(key=w['key'],title=w['spec']['title'],kind=w['spec']['kind']) for w in m['widgets']],
  agents=[dict(key=a['key'],name=a['name'],description=a['description'],instructions=a['instructions']) for a in m['agents']],
  jobs=[dict(key=j['key'],title=j['title'],detail=j['detail'],schedule=j['schedule'] or 'by hand only',kind=j['kind'],project=j['project'],agent=j['agent']) for j in m['jobs']],
  too_old=_pl_needs_hub(m),fetched_from=where,collect=m.get('collect'),app={k:m['app'][k] for k in m['app'] if k!='code'} if m.get('app') else None)
 if c is not None:
  r=c.execute('SELECT origin,manifest FROM plugins WHERE id=?',(m['id'],)).fetchone()
  if r: out['installed']=dict(origin=r[0],version=_pl_j(r[1],{}).get('version',''))
 with connect() as c2: out['planted']=planted_plugin(c2,m,True)   # 1.234.0: signs of planted instructions, to read before installing
 return out

# ---- the portal's operations (server.py passes _actor: None is the hub's own account) ------------------------------------------------------------
def plugins_list(_actor=None):
 """Admin (portal): Settings, Plugins. The hub-wide switches, every plugin (bundled, uploaded or from GitHub) with what it brings, the
 permissions it needs and which are approved, its settings, its board jobs' next and last runs, an update waiting, and its recent log.
 Owners, security admins and auditors read it."""
 plugins_sync_bundled()
 with connect() as c: return _pl_answer(c,_actor)
def _pl_source(c,h,manifest,zip_b64,github):
 """(checked manifest, origin, where from, its files or None)."""
 given=[x for x in (manifest is not None and manifest!='',bool(zip_b64),bool(github)) if x]
 if len(given)!=1: raise ValueError('Send one of: plugin.json (manifest), a ZIP (zip_b64) or a GitHub repository (github: owner/repository)')
 if github:
  if not h['github']: raise Forbidden("The hub's owners turned off plugins from GitHub (Settings, Plugins)")
  raw,files,where=_pl_github(github); m=_pl_checked(raw,files); origin='github'
  if not m['source']: m['source']={'github':github.strip().strip('/')}
  return m,origin,where,files
 if not h['upload']: raise Forbidden("The hub's owners turned off uploading plugins (Settings, Plugins)")
 files=None
 if zip_b64:
  if not isinstance(zip_b64,str) or len(zip_b64)>PL_ZIP_MAX*4//3+8: raise ValueError(f'A plugin ZIP is up to {PL_ZIP_MAX//1024//1024} MiB, sent as base64')
  try: raw,files=_pl_unzip(base64.b64decode(zip_b64,validate=True))
  except ValueError as e: raise ValueError('zip_b64 is not base64' if 'base64' in str(e).lower() or 'padding' in str(e).lower() else str(e)) from None
 else: raw=_pl_read(manifest)
 return _pl_checked(raw,files),'upload','',files
def plugin_check(manifest: dict | str | None=None,zip_b64: str='',github: str='',_actor=None):
 """Admin (portal), owners: read a plugin without installing it: plugin.json (manifest), a ZIP (zip_b64, base64) or the latest release of a
 GitHub repository (github: owner/repository). Answers what it brings (its agents' and jobs' whole text), the permissions it would need, and
 whether this hub is new enough. Nothing is kept."""
 _owner_actor(_actor)
 with connect() as c: h=_pl_hub(c)
 m,origin,where,files=_pl_source(None,h,manifest,zip_b64,github)
 with connect() as c: return _pl_preview(m,c,origin,where)
def plugin_install(manifest: dict | str | None=None,zip_b64: str='',github: str='',_actor=None):
 """Admin (portal), owners: install a plugin (plugin.json, a ZIP or a GitHub repository's latest release). It is installed off: turn it on with
 plugin_turn_on, approving the permissions it needs. A plugin that asks to put files on computers is refused (only bundled ones may)."""
 _owner_actor(_actor)
 with connect() as c: h=_pl_hub(c)
 m,origin,where,files=_pl_source(None,h,manifest,zip_b64,github)
 why=_pl_needs_hub(m)
 if why: raise ValueError(why)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT origin FROM plugins WHERE id=?',(m['id'],)).fetchone()
  if r: raise ValueError(f"A plugin {m['id']} is already installed"+(' with the hub' if r[0]=='bundled' else ': update it from its row in Settings, Plugins, or remove it first'))
  if c.execute('SELECT COUNT(*) FROM plugins').fetchone()[0]>=PL_INSTALLED_MAX: raise ValueError(f'A hub keeps up to {PL_INSTALLED_MAX} plugins')
  now=time.time(); by=_pl_by(_actor)
  c.execute('INSERT INTO plugins(id,origin,manifest,state,approved,settings,installed,updated,by) VALUES(?,?,?,?,?,?,?,?,?)',
   (m['id'],origin,json.dumps(m),'off','[]','{}',now,now,by))
  _pl_app.pa_store(c,m['id'],m,files)
  _pl_log(c,m['id'],'installed',f"version {m['version']}"+(f' from {where}' if where else ' (uploaded)')+'; off until an owner turns it on',by)
  return dict(_pl_answer(c,_actor),id=m['id'])
def plugin_turn_on(id: str,approve: list | None=None,_actor=None):
 """Admin (portal), owners: turn a plugin on. approve: the permissions it needs (widgets, agents, board, computers), each named, as the owner's
 yes to each; one missing is refused. Its widgets can then be placed, its agents used and its jobs run (in the projects picked in its settings)."""
 _owner_actor(_actor)
 if approve is not None and (not isinstance(approve,list) or not all(isinstance(x,str) for x in approve)): raise ValueError('approve is a list of permissions')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=_pl_load(_pl_row(c,id)); needs=_pl_perms(p['m'])
  why=_pl_needs_hub(p['m'])
  if why: raise ValueError(why)
  missing=[x for x in needs if x not in (approve or [])]
  if missing: raise ValueError('Approve every permission the plugin needs to turn it on: '+'; '.join(_pl_perm_text(x,p['m']) for x in missing))
  c.execute("UPDATE plugins SET state='on',approved=?,updated=? WHERE id=?",(json.dumps(needs),time.time(),id))
  _pl_log(c,id,'turned on','approved: '+', '.join(needs),_pl_by(_actor)); out=_pl_answer(c,_actor)
 _pl_app.pa_forget_address(); return out
def plugin_turn_off(id: str,_actor=None):
 """Admin (portal), owners and security admins: turn a plugin off. Its widgets leave every page (until it is on again), its agents and jobs
 stop, and its screens close; board tasks it already added stay on the board. Its settings and what it kept stay."""
 if _actor and (_actor.get('role') or '') not in ('owner','security'): raise Forbidden('Owners and security admins turn plugins off')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _pl_row(c,id)
  c.execute("UPDATE plugins SET state='off',updated=? WHERE id=?",(time.time(),id))
  _pl_log(c,id,'turned off','',_pl_by(_actor)); out=_pl_answer(c,_actor)
 _pl_app.pa_forget_address(); return out
def plugin_remove(id: str,_actor=None):
 """Admin (portal), owners: remove a plugin that did not come with the hub (bundled ones are turned off instead). Its widgets leave the
 hub-wide layouts and locks, and what its screens kept is deleted (plugin_data_export downloads it first); board tasks it added stay. Its log is kept."""
 _owner_actor(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=_pl_load(_pl_row(c,id))
  if p['origin']=='bundled': raise ValueError(f"{p['m'].get('name',id)} came with the hub: turn it off instead")
  for w in p['m'].get('widgets',[]): _wg_forget(c,_pl_wid(id,w['key']))
  for t in ('plugin_runs','plugin_pending'): c.execute(f'DELETE FROM {t} WHERE plugin=?',(id,))
  if p['m'].get('collect'):
   from hubstore.plugin_data import _pd_forget
   _pd_forget(c,id)   # 1.113.0: its read key stops working
  _pl_items.px_forget(c,'plugin=?',(id,)); c.execute('DELETE FROM plugin_asks WHERE plugin=?',(id,))   # 1.310.0: what its screens kept (a legal hold keeps copies, hubstore/data_rules.py)
  c.execute('DELETE FROM plugin_code WHERE plugin=?',(id,))
  c.execute('DELETE FROM plugins WHERE id=?',(id,))
  _pl_log(c,id,'removed',f"version {p['m'].get('version','?')}",_pl_by(_actor)); out=_pl_answer(c,_actor)
 _pl_app.pa_forget_address(); return out
def plugin_settings_set(id: str,projects: list | None=None,widgets_for: list | str | None=None,computers: list | str | None=None,jobs: dict | None=None,
                        tz: str | None=None,kit_source: str | None=None,data_projects: list | str | None=None,
                        app_projects: list | str | None=None,app_for: list | str | None=None,sites: list | None=None,data_mb: int | None=None,_actor=None):
 """Admin (portal), owners: a plugin's settings. projects: the projects its board jobs run in (none: they run nowhere). widgets_for (hubs for
 more than one person): 'everyone' or a list of group ids who may place its widgets (owners always may). computers (computer plugins): 'all'
 or a list of computer ids (pc-…) that get its files. jobs: {job key: {off: true or false, schedule: '' (by hand only), 'every 6h', 'daily
 02:00', ...}}. tz: the time zone its job times follow. kit_source (the Agent Kit): 'bundled' (the files that came with this hub) or a
 project id (the kit project computers pulled before, kept for hubs that change their kit). data_projects (data collectors, 1.113.0): 'all'
 (every project, now and later, and what belongs to no project) or a list of project ids whose data its read key may read (none: nothing
 that belongs to a project). Plugins with screens (1.310.0): app_projects, 'all' or the project ids its screens work in; app_for (hubs for more
 than one person), 'everyone' or the group ids who may open them; sites, the optional sites its screens may talk to; data_mb, the most MB it may
 keep in one project (1 to 500)."""
 _owner_actor(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=_pl_load(_pl_row(c,id)); s=_pl_settings(p); m=p['m']; said=[]
  if projects is not None:
   if not isinstance(projects,list) or len(projects)>200 or not all(isinstance(x,str) for x in projects): raise ValueError('projects is a list of project ids')
   for x in projects:
    if not c.execute('SELECT 1 FROM projects WHERE id=?',(x,)).fetchone(): raise ValueError(f'No project {x[:60]}')
   s['projects']=list(dict.fromkeys(projects)); said.append('projects')
  if widgets_for is not None:
   if widgets_for!='everyone':
    if not isinstance(widgets_for,list) or not all(isinstance(x,str) for x in widgets_for): raise ValueError("widgets_for is 'everyone' or a list of group ids")
    for g in widgets_for:
     if not c.execute('SELECT 1 FROM hub_groups WHERE id=?',(g,)).fetchone(): raise ValueError(f'No group {g[:60]}')
    widgets_for=list(dict.fromkeys(widgets_for))
   s['widgets_for']=widgets_for; said.append('who places its widgets')
  if computers is not None:
   if not m.get('computer'): raise ValueError('This plugin puts nothing on computers')
   if computers!='all' and (not isinstance(computers,list) or len(computers)>500 or not all(isinstance(x,str) and len(x)<=60 for x in computers)): raise ValueError("computers is 'all' or a list of computer ids (pc-…)")
   s['computers']=computers if computers=='all' else list(dict.fromkeys(computers)); said.append('computers')
  if jobs is not None:
   if not isinstance(jobs,dict): raise ValueError('jobs is {job key: {off, schedule}}')
   keys={j['key'] for j in m.get('jobs',[])}; cur=dict(s['jobs'] or {})
   for k,v in jobs.items():
    if k not in keys: raise ValueError(f'The plugin has no job {str(k)[:24]}')
    if not isinstance(v,dict) or set(v)-{'off','schedule'}: raise ValueError('Each job takes off and schedule')
    one=dict(cur.get(k) or {})
    if 'off' in v:
     if not isinstance(v['off'],bool): raise ValueError('off is true or false')
     one['off']=v['off']
    if 'schedule' in v: one['schedule']=_pl_schedule(v['schedule'] or '')
    cur[k]=one
    c.execute('UPDATE plugin_runs SET next=NULL WHERE plugin=? AND job=?',(id,k))   # planned again from the new schedule
   s['jobs']=cur; said.append('jobs')
  if tz is not None:
   if not isinstance(tz,str) or not re.fullmatch(r'[A-Za-z0-9_+\-/]{1,64}',tz): raise ValueError('tz is a time zone such as Europe/Berlin or America/New_York, or UTC')
   s['tz']=tz; c.execute('UPDATE plugin_runs SET next=NULL WHERE plugin=?',(id,)); said.append('time zone')
  if kit_source is not None:
   if not m.get('computer'): raise ValueError('This plugin has no kit source')
   if kit_source!='bundled' and not c.execute('SELECT 1 FROM projects WHERE id=?',(kit_source,)).fetchone(): raise ValueError("kit_source is 'bundled' or a project id")
   s['kit_source']=kit_source; said.append('where computers get its files')
  if data_projects is not None:
   if not m.get('collect'): raise ValueError('This plugin collects no data')
   if data_projects!='all':
    if not isinstance(data_projects,list) or len(data_projects)>500 or not all(isinstance(x,str) for x in data_projects): raise ValueError("data_projects is 'all' or a list of project ids")
    for x in data_projects:
     if not c.execute('SELECT 1 FROM projects WHERE id=?',(x,)).fetchone(): raise ValueError(f'No project {x[:60]}')
    data_projects=list(dict.fromkeys(data_projects))
   s['data_projects']=data_projects; said.append('projects it reads'+(': all' if data_projects=='all' else f': {len(data_projects)}'))
  if any(v is not None for v in (app_projects,app_for,sites,data_mb)):
   if not m.get('app'): raise ValueError('This plugin has no screens')
   if app_projects is not None: s['app_projects']=_pl_picked(c,app_projects,'all','app_projects','projects','project'); said.append('projects its screens work in'+(': all' if app_projects=='all' else f": {len(s['app_projects'])}"))
   if app_for is not None: s['app_for']=_pl_picked(c,app_for,'everyone','app_for','hub_groups','group'); said.append('who opens its screens'+(': everyone' if app_for=='everyone' else f": {len(s['app_for'])} groups"))
   if sites is not None:
    known=[x['host'] for x in m['app']['sites'] if x['optional']]
    if not isinstance(sites,list) or any(x not in known for x in sites): raise ValueError('sites is a list of the optional sites the plugin names')
    s['sites']=[x for x in known if x in sites]; said.append('sites it may talk to: '+(', '.join(s['sites']) or 'none'))
   if data_mb is not None:
    if isinstance(data_mb,bool) or not isinstance(data_mb,int) or not _pl_items.PX_MB_LIMITS[0]<=data_mb<=_pl_items.PX_MB_LIMITS[1]: raise ValueError('data_mb is %d to %d'%_pl_items.PX_MB_LIMITS)
    s['data_mb']=data_mb; said.append(f'keeps up to {data_mb} MB a project')
  c.execute('UPDATE plugins SET settings=?,updated=? WHERE id=?',(json.dumps(s),time.time(),id))
  if said: _pl_log(c,id,'settings',', '.join(said),_pl_by(_actor))
  out=_pl_answer(c,_actor)
 _pl_app.pa_forget_address(); return out
def _pl_picked(c,v,every,name,table,one):
 if v==every: return v
 if not isinstance(v,list) or len(v)>500 or not all(isinstance(x,str) for x in v): raise ValueError(f"{name} is '{every}' or a list of {one} ids")
 for x in v:
  if not c.execute(f'SELECT 1 FROM {table} WHERE id=?',(x,)).fetchone(): raise ValueError(f'No {one} {x[:60]}')
 return list(dict.fromkeys(v))
def plugins_hub_set(on: bool | None=None,upload: bool | None=None,github: bool | None=None,updates: str | None=None,check_hours: int | None=None,_actor=None):
 """Admin (portal): the hub-wide plugin switches. on: every plugin works (false stops them all; security admins may only turn it off). upload
 and github: whether owners may install plugins from a file or from GitHub. updates: safe (a newer version with no new permission and no new
 agent, job, link or note text goes in by itself; single-person hubs only) or ask. check_hours: how often GitHub is checked (0: never)."""
 role='owner' if not _actor else (_actor.get('role') or '')
 if role!='owner':
  if role!='security' or on is not False or any(v is not None for v in (upload,github,updates,check_hours)): raise Forbidden('Owners set the plugin switches; security admins may only turn every plugin off')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); h=_pl_hub(c); said=[]
  for name,v in (('on',on),('upload',upload),('github',github)):
   if v is None: continue
   if not isinstance(v,bool): raise ValueError(f'{name} is true or false')
   h[name]=v; said.append(f"{name} {'on' if v else 'off'}")
  if updates is not None:
   if updates not in PL_UPDATES: raise ValueError('updates is safe or ask')
   if updates=='safe' and hub_mode(c)=='multi': raise ValueError('On a hub for more than one person, plugin updates always wait for an owner')
   h['updates']=updates; said.append(f'updates {updates}')
  if check_hours is not None:
   if isinstance(check_hours,bool) or not isinstance(check_hours,int) or not 0<=check_hours<=168: raise ValueError('check_hours is 0 (never) to 168')
   h['check_hours']=check_hours; said.append(f'checks every {check_hours} h' if check_hours else 'checks off')
  _pl_hub_save(c,h)
  if said: _pl_log(c,'*','hub switches',', '.join(said),_pl_by(_actor))
  out=_pl_answer(c,_actor)
 _pl_app.pa_forget_address(); return out

# ---- updates --------------------------------------------------------------------------------------------------------------------------------
def _pl_check_one(c_unused,p):
 """Look for a newer release of one plugin with a GitHub source. Returns (manifest or None, where, error, its files or None)."""
 repo=(p['m'].get('source') or {}).get('github')
 if not repo: return None,'','This plugin names no GitHub source',None
 try:
  raw,files,where=_pl_github(repo,p['id']); m=_pl_checked(raw,files)
 except ValueError as e: return None,repo,str(e),None
 if m['id']!=p['id']: return None,where,f"The release holds the plugin {m['id']}, not {p['id']}",None
 return m,where,'',files
def _pl_store_pending(c,p,m,where,err,now,files=None,by_hand=False):
 if m is not None and not by_hand and _pl_vkey(m['version'])<=_pl_vkey(p['m'].get('version','0')): m=None   # not newer: nothing waits
 if m is None and not err: c.execute('DELETE FROM plugin_pending WHERE plugin=?',(p['id'],)); _pl_app.pa_tidy(c,p['id'],p['m']); return False
 old=c.execute('SELECT manifest,found FROM plugin_pending WHERE plugin=?',(p['id'],)).fetchone()
 found=old['found'] if old and m is not None and _pl_j(old['manifest'],{})==m else now
 c.execute('INSERT INTO plugin_pending(plugin,manifest,found,source,error,checked) VALUES(?,?,?,?,?,?) ON CONFLICT(plugin) DO UPDATE SET '
  'manifest=excluded.manifest,found=excluded.found,source=excluded.source,error=excluded.error,checked=excluded.checked',
  (p['id'],json.dumps(m) if m is not None else (old['manifest'] if old and err else ''),found,where,err,now))
 if m is not None: _pl_app.pa_store(c,p['id'],m,files); _pl_app.pa_tidy(c,p['id'],p['m'],m)
 return m is not None
def _pl_safe(p,m):
 return all(x in p['approved'] for x in _pl_perms(m)) and _pl_text_sig(m)==_pl_text_sig(p['m']) and not _pl_needs_hub(m)
def _pl_apply(c,p,m,by,now):
 c.execute('UPDATE plugins SET manifest=?,updated=? WHERE id=?',(json.dumps(m),now,p['id']))
 c.execute('DELETE FROM plugin_pending WHERE plugin=?',(p['id'],))
 keys={j['key'] for j in m['jobs']}
 for (k,) in c.execute('SELECT DISTINCT job FROM plugin_runs WHERE plugin=?',(p['id'],)).fetchall():
  if k not in keys: c.execute('DELETE FROM plugin_runs WHERE plugin=? AND job=?',(p['id'],k))
 _pl_app.pa_tidy(c,p['id'],m)
 gone={_pl_wid(p['id'],w['key']) for w in p['m'].get('widgets',[])}-{_pl_wid(p['id'],w['key']) for w in m['widgets']}
 for wid in gone: _wg_forget(c,wid)
 _pl_log(c,p['id'],'updated',f"version {p['m'].get('version','?')} to {m['version']}",by)
def plugin_update_check(id: str='',_actor=None):
 """Admin (portal), owners: look on GitHub now for a newer release of one plugin (id) or of every plugin with a GitHub source. A newer version
 waits on its row; with safe updates on (single-person hubs) one that asks for nothing new goes in by itself."""
 _owner_actor(_actor)
 with connect() as c:
  h=_pl_hub(c)
  if not h['github']: raise Forbidden("The hub's owners turned off plugins from GitHub (Settings, Plugins)")
  rows=[_pl_load(r) for r in (c.execute('SELECT * FROM plugins WHERE id=?',(id,)) if id else c.execute("SELECT * FROM plugins WHERE origin!='bundled'"))]
 if id and not rows: raise ValueError('No such plugin')
 _pl_check_many(rows,h,_pl_by(_actor))
 with connect() as c: return _pl_answer(c,_actor)
def _pl_check_many(rows,h,by):
 found=[(p,)+_pl_check_one(None,p) for p in rows if (p['m'].get('source') or {}).get('github') and p['origin']!='bundled']
 for _p,m,_where,_err,_files in found: planted_plugin_ready(m)   # 1.234.0: before the write lock is taken
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); now=time.time()
  for p,m,where,err,files in found:
   cur=c.execute('SELECT * FROM plugins WHERE id=?',(p['id'],)).fetchone()
   if not cur: continue
   p=_pl_load(cur)
   newer=_pl_store_pending(c,p,m,where,err,now,files)
   if newer and h['updates']=='safe' and _pl_safe(p,m) and not planted_holds_update(c,p['m'],m): _pl_apply(c,p,m,by+' (a safe update, by itself)',now)
   elif newer: _pl_log(c,p['id'],'update waits',f"version {m['version']} found at {where}",'the hub')
def plugin_update_apply(id: str,approve: list | None=None,mark: str='',_actor=None):
 """Admin (portal), owners: put in the newer version waiting for a plugin. approve: any new permission it needs, each named (one missing is
 refused while the plugin is on). mark: the pending version's mark, as plugins_list gave it: another version found meanwhile is refused. The owner's settings and people's layouts stay."""
 _owner_actor(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=_pl_load(_pl_row(c,id))
  pend=c.execute('SELECT manifest FROM plugin_pending WHERE plugin=?',(id,)).fetchone()
  m=_pl_j(pend[0],{}) if pend else {}
  if not m: raise ValueError('No newer version waits for this plugin: check for updates first')
  if mark and mark!=_pl_mark(m): raise ValueError('Another version was found meanwhile. Look at it before you put it in')
  m=_pl_manifest(m,code=_pl_code(m))
  why=_pl_needs_hub(m)
  if why: raise ValueError(why)
  new=[x for x in _pl_perms(m) if x not in p['approved']]
  if new and p['state']=='on':
   if not isinstance(approve,list) or any(x not in approve for x in new): raise ValueError('Approve the new permissions this version needs: '+'; '.join(_pl_perm_text(x,m) for x in new))
   c.execute('UPDATE plugins SET approved=? WHERE id=?',(json.dumps(_pl_sorted(set(p['approved'])|set(new))),id))
  _pl_apply(c,p,m,_pl_by(_actor),time.time())
  out=_pl_answer(c,_actor)
 _pl_app.pa_forget_address(); return out
def _pl_sorted(perms): order=list(PL_PERMS); return sorted(perms,key=lambda k: (order.index(k) if k in PL_PERMS else len(order),k))
def plugin_update_put(id: str,manifest: dict | str | None=None,zip_b64: str='',_actor=None):
 """Admin (portal), owners (1.310.0): a version of an installed plugin from a file, for the one who writes it: it waits on the plugin's row like one
 from GitHub, and plugin_update_apply puts it in. It may have the same version number as the one in use, so that a plugin can be tried again and again."""
 _owner_actor(_actor)
 with connect() as c: h=_pl_hub(c); p=_pl_load(_pl_row(c,id))
 if p['origin']=='bundled': raise ValueError(f"{p['m'].get('name',id)} came with the hub and changes with it")
 m,_,_,files=_pl_source(None,h,manifest,zip_b64,'')
 if m['id']!=id: raise ValueError(f"The file holds the plugin {m['id']}, not {id}")
 if m==p['m']: raise ValueError('That is the version in use')
 planted_plugin_ready(m)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=_pl_load(_pl_row(c,id)); _pl_store_pending(c,p,m,'a file',"",time.time(),files,True)
  _pl_log(c,id,'update waits',f"version {m['version']} from a file",_pl_by(_actor)); return _pl_answer(c,_actor)
def _pl_with_app(c,id):
 p=_pl_load(_pl_row(c,id))
 if not p['m'].get('app'): raise ValueError('This plugin has no screens')
 return p
def plugin_parts_get(id: str,_actor=None):
 """Admin (portal), owners (1.310.0): download the parts a plugin still needs: files others made, each from the address its plugin.json names
 (registry.npmjs.org or a GitHub release) and kept only when its SHA-256 is the one named there. The plugin must be on, with that approved."""
 _owner_actor(_actor)
 with connect() as c:
  p=_pl_with_app(c,id); missing={x['key'] for x in _pl_app.pa_parts(c,p) if not x['ready']}
  if not all(_pl_active(c,p,k) for k in _pl_perms(p['m']) if k.startswith('parts[')): raise ValueError('Turn the plugin on first: that is where you allow the download')
 for part in p['m']['app']['parts']:
  if part['key'] in missing: _pl_part_put(id,part,_pl_app.PA_FETCH(part['url']),'downloaded',_actor)
 with connect() as c: return _pl_answer(c,_actor)
def plugin_part_put(id: str,key: str,data_b64: str,_actor=None):
 """Admin (portal), owners (1.310.0): add one part of a plugin by hand, for a hub that reaches no internet: the very file its plugin.json names, base64."""
 _owner_actor(_actor)
 with connect() as c: part=next((x for x in _pl_with_app(c,id)['m']['app']['parts'] if x['key']==key),None)
 if not part: raise ValueError('The plugin has no such part')
 if not isinstance(data_b64,str) or len(data_b64)>_pl_app.PA_PART_MAX*4//3+8: raise ValueError(f'A part is up to {_pl_app.PA_PART_MAX>>20} MiB')
 try: raw=base64.b64decode(data_b64,validate=True)
 except ValueError: raise ValueError('data_b64 is not base64') from None
 _pl_part_put(id,part,raw,'added by hand',_actor)
 with connect() as c: return _pl_answer(c,_actor)
def _pl_part_put(id,part,raw,how,actor):
 files=_pl_app.pa_unpack(part,raw)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=_pl_with_app(c,id)
  if part not in p['m']['app']['parts']: raise ValueError('The plugin changed meanwhile. Try again')
  _pl_app.pa_part_keep(c,id,part,files); _pl_log(c,id,'files of others',f"{part['name']} ({part['license']}) {how}, SHA-256 {part['sha256'][:16]}…",_pl_by(actor))
def plugin_data_export(id: str,_actor=None):
 """Admin (portal), owners (1.310.0): everything a plugin's screens keep, in every project: {name, json}."""
 _owner_actor(_actor)
 with connect() as c:
  p=_pl_with_app(c,id); n,size=_pl_items.px_usage(c,id)
  if size>200*1024*1024: raise ValueError('It keeps more than one download holds (200 MB). The project exports hold it, one project at a time')
  items=[dict(_pl_items._px_view(r,True),project=r['project'],collection=r['coll']) for r in c.execute('SELECT * FROM plugin_items WHERE plugin=? ORDER BY project,coll,id',(id,))]
 return dict(name=f'{id}-data.json',json=json.dumps(dict(plugin=id,version=p['m']['version'],at=time.time(),items=items),ensure_ascii=False))
def plugins_update_tick(now=None):
 """Maintenance (every few minutes): check GitHub for plugins whose last look is older than the hub's check_hours."""
 now=now or time.time()
 with connect() as c:
  h=_pl_hub(c)
  if not (h['github'] and h['check_hours']): return 0
  last={r[0]:r[1] for r in c.execute('SELECT plugin,checked FROM plugin_pending')}
  rows=[p for p in (_pl_load(r) for r in c.execute("SELECT * FROM plugins WHERE origin!='bundled'")) if (p['m'].get('source') or {}).get('github')
   and now-max(last.get(p['id'],0),p['updated'] if p['id'] not in last else 0)>=h['check_hours']*3600]
 if rows: _pl_check_many(rows[:5],h,'the hub')
 return len(rows[:5])

# ---- board jobs -----------------------------------------------------------------------------------------------------------------------------
def _pl_targets(c,s,j):
 if j['project']=='none': return ['']
 have={r[0] for r in c.execute('SELECT id FROM projects')}
 return [x for x in s['projects'] if x in have]
def _pl_job_sched(s,j):
 js=(s['jobs'] or {}).get(j['key']) or {}
 if isinstance(js,dict) and js.get('off'): return None
 return _pl_parse(js.get('schedule',j['schedule']) if isinstance(js,dict) else j['schedule'])
def _pl_detail(p,j):
 m=p['m']; parts=[f"From the plugin {m.get('name',p['id'])} ({m.get('version','')}), job {j['key']}."]
 if j['agent']:
  a=next((a for a in m['agents'] if a['key']==j['agent']),None)
  if a and 'agents' in p['approved']: parts.append(f"Work as {a['name']}:\n{a['instructions']}")
 if j['detail']: parts.append(j['detail'])
 return '\n\n'.join(parts)[:PL_DETAIL_MAX]
def _pl_add(p,j,project,by):
 return _pl_board.board_add('plugin:'+p['id'],j['title'],_pl_detail(p,j),project,j['size'] if j['kind']=='task' else 'small',2,None,j['kind'],None,None,
  _pl_job_id(p['id'],j['key']),j['use_tools'])
def plugins_tick(now=None):
 """Maintenance (every 30 seconds, beside routines): add each due board job of each plugin that is on with board approved, once per picked
 project. A run whose previous task is still open is skipped (and planned again). The first look only plans: nothing runs at once."""
 now=now or time.time(); due=[]
 if not _PL_TICK.acquire(blocking=False): return 0
 try:
  with connect() as c:
   c.execute('BEGIN IMMEDIATE'); h=_pl_hub(c)
   if not h['on']: return 0
   for p in (_pl_load(r) for r in c.execute("SELECT * FROM plugins WHERE state='on'").fetchall()):
    if not _pl_active(c,p,'board',h): continue
    s=_pl_settings(p); zone,_,_=_pl_zone(s['tz'],None)
    for j in p['m'].get('jobs',[]):
     try: sched=_pl_job_sched(s,j)
     except ValueError: continue
     if not sched or sched[0]=='': continue
     for t in _pl_targets(c,s,j):
      r=c.execute('SELECT * FROM plugin_runs WHERE plugin=? AND job=? AND project=?',(p['id'],j['key'],t)).fetchone()
      if not r or r['next'] is None:
       nxt=_pl_next(sched,zone,now)
       c.execute('INSERT INTO plugin_runs(plugin,job,project,next) VALUES(?,?,?,?) ON CONFLICT(plugin,job,project) DO UPDATE SET next=excluded.next',(p['id'],j['key'],t,nxt))
       continue
      if r['next']>now: continue
      nxt=_pl_next(sched,zone,now,r['next'])
      if r['task']:
       st=c.execute('SELECT status FROM board_tasks WHERE id=?',(r['task'],)).fetchone()
       if st and st[0] in _pl_board.OPEN:
        c.execute("UPDATE plugin_runs SET next=?,note=? WHERE plugin=? AND job=? AND project=?",(nxt,'Skipped: the previous run is still on the board',p['id'],j['key'],t)); continue
      c.execute('UPDATE plugin_runs SET next=?,last=?,note=? WHERE plugin=? AND job=? AND project=?',(nxt,now,'',p['id'],j['key'],t))
      due.append((p,j,t))
  for p,j,t in due:
   try: task=_pl_add(p,j,t,'the hub')['id']; note=''
   except (ValueError,Forbidden) as e: task=''; note=f'Not added: {e}'[:300]
   with connect() as c:
    c.execute('UPDATE plugin_runs SET task=?,note=? WHERE plugin=? AND job=? AND project=?',(task,note,p['id'],j['key'],t))
  return len(due)
 finally: _PL_TICK.release()
def plugin_job_run_now(id: str,job: str,project_id: str='',_actor=None):
 """Admin (portal), owners: add one run of a plugin's board job now (in project_id, one of the projects picked for it; '' for a job that runs
 in no project). The plugin must be on with board approved."""
 _owner_actor(_actor)
 with connect() as c:
  p=_pl_load(_pl_row(c,id))
  if not _pl_active(c,p,'board'): raise ValueError('Turn the plugin on (and plugins on hub-wide) to run its jobs')
  j=next((x for x in p['m'].get('jobs',[]) if x['key']==job),None)
  if not j: raise ValueError('The plugin has no such job')
  if project_id not in _pl_targets(c,_pl_settings(p),j): raise ValueError('Pick that project in the plugin\'s settings first' if j['project']=='each' else 'This job runs in no project')
 out=_pl_add(p,j,project_id,_pl_by(_actor))
 with connect() as c:
  c.execute('INSERT INTO plugin_runs(plugin,job,project,next,last,task,note) VALUES(?,?,?,NULL,?,?,?) ON CONFLICT(plugin,job,project) DO UPDATE SET last=excluded.last,task=excluded.task,note=excluded.note',
   (id,job,project_id,time.time(),out['id'],'Run by hand'))
  _pl_log(c,id,'job run',f"{j['title']}"+(f' in {project_id}' if project_id else ''),_pl_by(_actor))
 return dict(task=out['id'],title=out['title'])
def plugin_agent_task(id: str,agent: str,title: str,detail: str='',project_id: str='',kind: str='item',_actor=None):
 """Admin (portal), owners: send work to the board as one of a plugin's agents: its instructions go first in the item's detail. kind item (the
 leader breaks it into tasks) or task."""
 _owner_actor(_actor)
 with connect() as c:
  p=_pl_load(_pl_row(c,id))
  if not _pl_active(c,p,'agents'): raise ValueError('Turn the plugin on (and plugins on hub-wide) to use its agents')
 a=next((x for x in p['m'].get('agents',[]) if x['key']==agent),None)
 if not a: raise ValueError('The plugin has no such agent')
 if not isinstance(detail,str): raise ValueError('detail must be text')
 full=f"Work as {a['name']} (from the plugin {p['m'].get('name',id)}):\n{a['instructions']}"+(f'\n\n{detail.strip()}' if detail.strip() else '')
 if len(full)>PL_DETAIL_MAX: raise ValueError(f'The agent\'s instructions and your detail together are longer than {PL_DETAIL_MAX} characters')
 out=_pl_board.board_add('web',title,full,project_id,'small',2,None,kind)
 with connect() as c: _pl_log(c,id,'agent used',f"{a['name']}: {out['title']}",_pl_by(_actor))
 return dict(task=out['id'],title=out['title'])

# ---- widgets (hubstore/widgets.py asks these) --------------------------------------------------------------------------------------------------
def plugin_widget_rows(c,ctx=None):
 """The widgets of plugins that are on with widgets approved, as widget rows (owner '', plugin, plugin_name). With ctx, only the ones this
 viewer may place: on a hub for more than one person, owners and the groups the plugin's widgets_for names (or everyone)."""
 try: h=_pl_hub(c); rows=c.execute("SELECT * FROM plugins WHERE state='on' ORDER BY installed,id").fetchall()
 except Exception: return []
 if not h['on']: return []
 out=[]; groups=None
 for p in (_pl_load(r) for r in rows):
  if not _pl_active(c,p,'widgets',h): continue
  s=_pl_settings(p)
  if ctx is not None and ctx.get('mode')=='multi' and not ctx.get('owner') and s['widgets_for']!='everyone':
   if groups is None: groups={r[0] for r in c.execute('SELECT grp FROM group_members WHERE user=?',(ctx.get('person') or '',))}
   if not groups.intersection(s['widgets_for'] or []): continue
  for w in p['m'].get('widgets',[]):
   out.append(dict(id=_pl_wid(p['id'],w['key']),owner='',spec=w['spec'],shared=True,created=p['installed'],updated=p['updated'],plugin=p['id'],
    plugin_name=p['m'].get('name',p['id'])))
 return out
def plugin_label(c,pid):
 r=c.execute('SELECT manifest FROM plugins WHERE id=?',(pid,)).fetchone()
 return 'The '+(_pl_j(r[0],{}).get('name') or pid)+' plugin' if r else 'A removed plugin'
def plugin_job_label(c,job):
 """The board's name for a plugin job's runs (pl-<plugin>-<job>), or ''."""
 for r in c.execute('SELECT id,manifest FROM plugins'):
  m=_pl_j(r[1],{})
  for j in m.get('jobs',[]):
   if _pl_job_id(r[0],j.get('key','')) == job: return f"{j.get('title','')} ({m.get('name',r[0])})"
 return ''

# ---- computers (the Agent Kit) --------------------------------------------------------------------------------------------------------------
def _pl_files(d):
 base=(PL_ROOT/d).resolve()
 if not str(base).startswith(str((PL_ROOT/'builtin').resolve())+'/') or not base.is_dir(): raise ValueError('The plugin\'s folder is not in this hub')
 files={}; total=0
 for f in sorted(base.rglob('*')):
  if f.is_symlink() or not f.is_file() or '__pycache__' in f.parts or f.suffix=='.pyc': continue
  data=f.read_bytes(); total+=len(data)
  if total>PL_FILES_MAX: raise ValueError('The plugin\'s files are larger than a computer is handed')
  files[f.relative_to(base).as_posix()]=dict(hash=hashlib.sha256(data).hexdigest(),data=base64.b64encode(data).decode('ascii'))
 return files
def plugin_computer_get(device_id,id: str='agent-kit',files: bool=True):
 """Device: what a plugin that comes with the hub puts on this computer (client aihub-1.40.0, `aihub.py update`). Answers on (and why not),
 source bundled (files: {path: {hash, data base64}} and run, its installer) or project (the hub project the owner points it at, which the
 client pulls as before), version and digest (one hash over every file's hash, so a computer sees a change). files false leaves the files
 out (a check)."""
 with connect() as c:
  r=c.execute('SELECT * FROM plugins WHERE id=?',(id,)).fetchone() if isinstance(id,str) else None
  if not r: return dict(on=False,why='This hub has no such plugin')
  p=_pl_load(r); m=p['m']; s=_pl_settings(p); h=_pl_hub(c)
  if not m.get('computer') or p['origin']!='bundled': return dict(on=False,why='This plugin puts nothing on computers')
  out=dict(id=id,name=m.get('name',id),version=m.get('version',''),run=m['computer']['run'])
  if not h['on']: return dict(out,on=False,why="Plugins are off on this hub (Settings, Plugins)")
  if p['state']!='on': return dict(out,on=False,why=f"{out['name']} is turned off on this hub (Settings, Plugins)")
  if 'computers' not in p['approved']: return dict(out,on=False,why=f"{out['name']} waits for an owner to approve putting files on computers (Settings, Plugins)")
  if s['computers']!='all':
   t=c.execute('SELECT fingerprint FROM tokens WHERE id=?',(device_id,)).fetchone()
   mine={device_id}|({_pc(t[0])} if t and t[0] else set())
   if not mine.intersection(s['computers']): return dict(out,on=False,why=f"{out['name']} is not set for this computer (Settings, Plugins)")
  if s['kit_source']!='bundled':
   if c.execute('SELECT 1 FROM projects WHERE id=?',(s['kit_source'],)).fetchone(): return dict(out,on=True,source='project',project=s['kit_source'])
 fs=_pl_files(m['computer']['dir'])
 out.update(on=True,source='bundled',digest=hashlib.sha256(json.dumps({k:v['hash'] for k,v in fs.items()},sort_keys=True).encode()).hexdigest())
 if files: out['files']=fs
 return out
