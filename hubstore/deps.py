"""The dependency tracker (hub 1.90.0, docs/dependencies.md): each project's list of dependencies and the versions it uses, checked for newer
versions and known security issues after a save or on a schedule.

The list lives in the project's Settings tab, Dependencies. Entries come from three places: typed in by hand (source hand: the hub never
changes them), read from the project's own files (source file: requirements*.txt, package.json, pyproject.toml, go.mod, Cargo.toml and
composer.json; read again at each check, so a save that bumps a version updates the list), or found by an agent (source agent: "Find them
on the board" puts a task on the agent board, and the agent that takes it reads the manifests, lockfiles, Dockerfiles and the rest, and
answers with a BEGIN DEPENDENCIES block that replaces the earlier agent entries). A typed entry wins over a found one.

A check looks up the newest version of each dependency in its registry and asks OSV for the advisories that affect the version in use
(hubstore/dep_remote.py, the only part that talks out). Each entry then shows its latest version, how far behind it is (patch, minor,
major) and its known issues with their severity and the first version that fixes them; an issue can be muted for that entry. When a check
finds an issue that was not there before (or, with alert "all", a newer version), the hub sends the dependencies alert (Settings, Alerts;
on a multi-user hub also the project's maintainers' own destinations), and the hub's alerts list names the projects with open issues.

When it runs (settings check): save (after a save, once the project has been quiet for `quiet` minutes, so a save in parts is checked once),
schedule (a routine-style schedule such as "daily 06:00" or "every 12h" in the owner's time zone), both, or manual (Check now only). It is off
for every project until its owner turns it on: nothing leaves the hub before that, and AI_DEP_LOOKUPS=0 keeps every lookup off hub-wide."""
import fnmatch, json, re, secrets, threading, time
from hubstore.blobs import iter_blob
from hubstore.db import connect
from hubstore.dep_remote import (ECO_WORDS, ECOSYSTEMS, OSV_NAMES, DepError, dep_ecosystem, dep_fixed_for, dep_latest, dep_lookups_on, dep_osv_ids,
 dep_osv_vuln, dep_pinned, dep_update_kind)
from hubstore.formats import _cut
from hubstore.lookups import _manifest, _multi_user, project
from hubstore.notify_send import notify_event
from hubstore.places import place_project

DEP_CHECKS=('save','schedule','both','manual'); DEP_ALERTS=('security','all','off')
DEP_DEFAULTS=dict(on=False,check='save',schedule='daily 06:00',tz='',utc_offset=None,quiet=5,alert='security',from_files=True)
DEP_ENTRIES_MAX=2000; DEP_CHECKS_KEPT=30; DEP_CHECKS_SHOWN=10
DEP_LATEST_TTL=6*3600; DEP_OSV_TTL=6*3600; DEP_ADVISORY_TTL=7*86400   # cached answers, shared by every project
DEP_LOOKUPS_MAX=400    # registry lookups in one check; the rest are looked up at the next one (each answer is kept DEP_LATEST_TTL)
DEP_MIN_EVERY=60       # minutes: a schedule checks at most once an hour
DEP_FILE_MAX=1024*1024; DEP_FILES_MAX=60
DEP_SKIP_DIRS=('node_modules/','vendor/','.venv/','venv/','.git/','dist/','build/','target/','__pycache__/','site-packages/','.tox/')
DEP_FIND_SIZE='small'
DEP_BLOCK=re.compile(r'^[\s>*_`#-]*BEGIN DEPENDENCIES[\s*_`:]*$\n(.*?)\n[\s>*_`#-]*END DEPENDENCIES[\s*_`]*$',re.I|re.M|re.S)
DEP_TEXT_RE=re.compile(r'[\x00-\x08\x0b-\x1f\x7f]')
DEPS_WAKE=threading.Event()   # set to look at once (a save, Check now, a finished scan); hubweb/maintenance._deps waits on it
_DP_TICK=threading.Lock()

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS dep_projects(project TEXT PRIMARY KEY,settings TEXT NOT NULL DEFAULT '{}',last_check REAL NOT NULL DEFAULT 0,
  last_rev INTEGER NOT NULL DEFAULT 0,next_check REAL NOT NULL DEFAULT 0,due REAL NOT NULL DEFAULT 0,due_why TEXT NOT NULL DEFAULT '',
  find_task TEXT NOT NULL DEFAULT '',find_state TEXT NOT NULL DEFAULT '',find_why TEXT NOT NULL DEFAULT '',find_at REAL NOT NULL DEFAULT 0,
  checking REAL NOT NULL DEFAULT 0,updated REAL NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS dep_entries(id TEXT PRIMARY KEY,project TEXT NOT NULL,ecosystem TEXT NOT NULL,name TEXT NOT NULL,version TEXT NOT NULL DEFAULT '',
  path TEXT NOT NULL DEFAULT '',source TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',latest TEXT NOT NULL DEFAULT '',kind TEXT NOT NULL DEFAULT '',
  vulns TEXT NOT NULL DEFAULT '[]',muted TEXT NOT NULL DEFAULT '[]',told TEXT NOT NULL DEFAULT '[]',told_latest TEXT NOT NULL DEFAULT '',
  error TEXT NOT NULL DEFAULT '',checked REAL NOT NULL DEFAULT 0,added REAL NOT NULL,updated REAL NOT NULL);
 CREATE UNIQUE INDEX IF NOT EXISTS dep_entries_key ON dep_entries(project,ecosystem,name,path);
 CREATE TABLE IF NOT EXISTS dep_checks(id TEXT PRIMARY KEY,project TEXT NOT NULL,at REAL NOT NULL,why TEXT NOT NULL,rev INTEGER NOT NULL DEFAULT 0,
  total INTEGER NOT NULL DEFAULT 0,outdated INTEGER NOT NULL DEFAULT 0,vulnerable INTEGER NOT NULL DEFAULT 0,issues INTEGER NOT NULL DEFAULT 0,
  summary TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS dep_checks_project ON dep_checks(project,at);
 CREATE TABLE IF NOT EXISTS dep_cache(kind TEXT NOT NULL,key TEXT NOT NULL,data TEXT NOT NULL,fetched REAL NOT NULL,PRIMARY KEY(kind,key));
 ''')

# ---- settings --------------------------------------------------------------------------------------------------------------------------
def _dp_row(c,project_id): return c.execute('SELECT * FROM dep_projects WHERE project=?',(project_id,)).fetchone()
def _dp_settings(row):
 try: saved=json.loads(row['settings'] if row else '{}') or {}
 except (TypeError,ValueError): saved={}
 out=dict(DEP_DEFAULTS); out.update({k:v for k,v in saved.items() if k in DEP_DEFAULTS})
 return out
def _dp_schedule(s):
 """(parsed schedule, zone, zone name) of the settings; parsed is ('',) when the schedule does not run."""
 from hubstore.routines import _parse, _zone
 try: p=_parse(s['schedule']) if s['check'] in ('schedule','both') else ('',)
 except ValueError: p=('',)
 zone,name,_=_zone(s['tz'],s['utc_offset'])
 return p,zone,name
def _dp_next(s,after):
 from hubstore.routines import _next
 p,zone,_=_dp_schedule(s)
 return _next(p,zone,after) or 0
def _dp_clean(given,old):
 if not isinstance(given,dict): raise ValueError('settings must be an object')
 bad=set(given)-set(DEP_DEFAULTS)
 if bad: raise ValueError('Unknown setting: '+', '.join(sorted(bad)))
 s=dict(old)
 for k in ('on','from_files'):
  if k in given:
   if not isinstance(given[k],bool): raise ValueError(f'{k} must be true or false')
   s[k]=given[k]
 if 'check' in given:
  if given['check'] not in DEP_CHECKS: raise ValueError('check is save, schedule, both or manual')
  s['check']=given['check']
 if 'alert' in given:
  if given['alert'] not in DEP_ALERTS: raise ValueError('alert is security, all or off')
  s['alert']=given['alert']
 if 'quiet' in given:
  q=given['quiet']
  if not isinstance(q,int) or isinstance(q,bool) or not 0<=q<=120: raise ValueError('quiet is 0 to 120 minutes')
  s['quiet']=q
 if 'tz' in given:
  from hubstore.routines import TZ_RE
  tz=given['tz'] or ''
  if not isinstance(tz,str) or (tz and not TZ_RE.fullmatch(tz)): raise ValueError('tz is a time zone name such as Europe/Berlin or America/New_York')
  s['tz']=tz
 if 'utc_offset' in given:
  o=given['utc_offset']
  if o is not None and (not isinstance(o,int) or isinstance(o,bool) or not -840<=o<=840): raise ValueError('utc_offset is minutes from UTC')
  s['utc_offset']=o
 if 'schedule' in given:
  from hubstore.routines import _canon, _parse
  if not isinstance(given['schedule'],str): raise ValueError('schedule must be text')
  p=_parse(given['schedule'])
  if p[0]=='every' and p[1]<DEP_MIN_EVERY: raise ValueError('A dependency check runs at most once an hour')
  s['schedule']=_canon(p)
 if s['check'] in ('schedule','both') and not s['schedule']: raise ValueError('Give a schedule such as "daily 06:00" or "every 12h", or check after each save')
 return s

# ---- the list ---------------------------------------------------------------------------------------------------------------------------
def _dp_text(v,most):
 if v is None: return ''
 if not isinstance(v,(str,int,float)) or isinstance(v,bool): raise ValueError('Each field is text')
 return _cut(DEP_TEXT_RE.sub('',str(v)).strip(),most)
def _dp_entry(eco,name,version,path,note=''):
 """One entry checked: (ecosystem, name, version, path, note); ValueError with a plain reason."""
 eco=dep_ecosystem(eco); name=_dp_text(name,200); version=_dp_text(version,80); path=_dp_text(path,300).lstrip('/'); note=_dp_text(note,300)
 if not name: raise ValueError('Each dependency needs a name')
 if '..' in path.split('/'): raise ValueError('path is a file in the project')
 if eco in ('pypi',): name=re.sub(r'[-_.]+','-',name).lower()   # PyPI names compare this way
 if eco=='npm' or eco=='composer': name=name.lower()
 return eco,name,version,path,note
def _dp_entries(c,project_id):
 return c.execute('SELECT * FROM dep_entries WHERE project=? ORDER BY name,path',(project_id,)).fetchall()
def _dp_count(c,project_id): return c.execute('SELECT count(*) FROM dep_entries WHERE project=?',(project_id,)).fetchone()[0]
def _dp_upsert(c,project_id,e,source,now,hand_wins=True):
 """Add one entry, or update the version of the same dependency at the same path. A hand entry is never changed by a file or an agent.
 Returns 'added', 'changed', 'same' or 'kept' (a hand entry stayed)."""
 eco,name,version,path,note=e
 old=c.execute('SELECT * FROM dep_entries WHERE project=? AND ecosystem=? AND name=? AND path=?',(project_id,eco,name,path)).fetchone()
 if old:
  if hand_wins and old['source']=='hand' and source!='hand': return 'kept'
  if source=='hand':
   c.execute("UPDATE dep_entries SET version=?,note=?,source='hand',updated=? WHERE id=?",(version,note,now,old['id']))
   return 'changed' if (old['version'],old['note'])!=(version,note) else 'same'
  if old['version']==version: return 'same'
  c.execute("UPDATE dep_entries SET version=?,source=?,kind='',vulns='[]',error='',checked=0,updated=? WHERE id=?",
   (version,old['source'] if old['source']=='file' else source,now,old['id']))
  return 'changed'
 if _dp_count(c,project_id)>=DEP_ENTRIES_MAX: raise ValueError(f'A project lists at most {DEP_ENTRIES_MAX} dependencies')
 c.execute('INSERT INTO dep_entries(id,project,ecosystem,name,version,path,source,note,added,updated) VALUES(?,?,?,?,?,?,?,?,?,?)',
  ('dep_'+secrets.token_hex(8),project_id,eco,name,version,path,source,note,now,now))
 return 'added'

# ---- reading the project's own files ----------------------------------------------------------------------------------------------------
REQ_LINE=re.compile(r'^([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?\s*((?:===|==|~=|!=|>=|<=|>|<)[^;#\s]*(?:\s*,\s*(?:===|==|~=|!=|>=|<=|>|<)[^;#\s]*)*)?')
GO_REQ=re.compile(r'^\s*(?:require\s+)?([A-Za-z0-9._~\-]+(?:/[A-Za-z0-9._~\-]+)+)\s+(v[0-9][^\s/]*)')
def _dp_req(text):
 for line in text.splitlines():
  line=line.split(' #',1)[0].strip()
  if not line or line.startswith(('#','-','git+','http:','https:','.','/')): continue
  m=REQ_LINE.match(line)
  if m: yield 'pypi',m.group(1),(m.group(2) or '').replace(' ','')
def _dp_pep508(items):
 for spec in items or []:
  if isinstance(spec,str):
   m=REQ_LINE.match(spec.strip())
   if m: yield 'pypi',m.group(1),(m.group(2) or '').replace(' ','')
def _dp_toml(text):
 try:
  import tomllib
  return tomllib.loads(text)
 except Exception: return None
def _dp_pyproject(text):
 t=_dp_toml(text)
 if not isinstance(t,dict): return
 proj=t.get('project') or {}
 yield from _dp_pep508(proj.get('dependencies'))
 for group in (proj.get('optional-dependencies') or {}).values(): yield from _dp_pep508(group)
 poetry=(t.get('tool') or {}).get('poetry') or {}
 tables=[poetry.get('dependencies') or {},poetry.get('dev-dependencies') or {}]+[(g or {}).get('dependencies') or {} for g in (poetry.get('group') or {}).values()]
 for table in tables:
  for name,v in table.items():
   if name.lower()=='python': continue
   ver=v if isinstance(v,str) else (v.get('version') or '') if isinstance(v,dict) else ''
   yield 'pypi',name,str(ver)
def _dp_package_json(text):
 try: j=json.loads(text)
 except ValueError: return
 if not isinstance(j,dict): return
 for key in ('dependencies','devDependencies','optionalDependencies'):
  for name,v in (j.get(key) or {}).items():
   if isinstance(v,str): yield 'npm',name,v
def _dp_composer(text):
 try: j=json.loads(text)
 except ValueError: return
 if not isinstance(j,dict): return
 for key in ('require','require-dev'):
  for name,v in (j.get(key) or {}).items():
   if '/' in name and isinstance(v,str): yield 'composer',name,v
def _dp_cargo(text):
 t=_dp_toml(text)
 if not isinstance(t,dict): return
 for key in ('dependencies','dev-dependencies','build-dependencies'):
  for name,v in (t.get(key) or {}).items():
   ver=v if isinstance(v,str) else (v.get('version') or '') if isinstance(v,dict) else ''
   if isinstance(v,dict) and (v.get('path') or v.get('git')) and not ver: continue
   yield 'cargo',(v.get('package') if isinstance(v,dict) and v.get('package') else name),str(ver)
def _dp_gomod(text):
 block=False
 for line in text.splitlines():
  s=line.split('//',1)[0].strip()
  if s.startswith('require ('): block=True; continue
  if block and s==')': block=False; continue
  if block or s.startswith('require '):
   m=GO_REQ.match(s)
   if m: yield 'go',m.group(1),m.group(2)
DEP_READERS=(('requirements*.txt',_dp_req),('pyproject.toml',_dp_pyproject),('package.json',_dp_package_json),('composer.json',_dp_composer),
 ('Cargo.toml',_dp_cargo),('go.mod',_dp_gomod))
def _dp_reader(path):
 base=path.rsplit('/',1)[-1]
 if any(('/'+path).find('/'+d)>=0 for d in DEP_SKIP_DIRS): return None
 for pattern,fn in DEP_READERS:
  if fnmatch.fnmatchcase(base,pattern): return fn
 return None
def _dp_blob(h):
 data=b''
 for part in iter_blob(h):
  data+=part
  if len(data)>DEP_FILE_MAX: return None
 try: return data.decode('utf-8')
 except UnicodeDecodeError: return None
def dep_files_read(man):
 """What the project's own files list, as {path: [(ecosystem, name, version), ...]}, for the manifests the hub reads itself."""
 out={}
 for path in sorted(man):
  fn=_dp_reader(path)
  if not fn or not isinstance(man[path],str): continue
  if len(out)>=DEP_FILES_MAX: break
  text=_dp_blob(man[path])
  if text is None: continue
  try: found=list(fn(text))
  except Exception: found=[]
  out[path]=found
 return out
def _dp_from_files(c,project_id,now):
 """Bring the file entries in line with the project's latest revision: add what the files list, update versions, drop what they no longer
 list. Returns (added, changed, removed)."""
 rev=project(c,project_id)['revision']
 man=_manifest(c,project_id,rev) if rev else {}
 read=dep_files_read(man); added=changed=removed=0; seen=set()
 for path,found in read.items():
  for eco,name,version in found:
   try: e=_dp_entry(eco,name,version,path)
   except ValueError: continue
   if (e[0],e[1],e[3]) in seen: continue
   seen.add((e[0],e[1],e[3]))
   try: r=_dp_upsert(c,project_id,e,'file',now)
   except ValueError: break
   added+=r=='added'; changed+=r=='changed'
 for r in c.execute("SELECT id,ecosystem,name,path FROM dep_entries WHERE project=? AND source='file'",(project_id,)).fetchall():
  if (r['ecosystem'],r['name'],r['path']) not in seen:
   c.execute('DELETE FROM dep_entries WHERE id=?',(r['id'],)); removed+=1
 return added,changed,removed

# ---- the board scan ---------------------------------------------------------------------------------------------------------------------
def _dp_name(c,project_id):
 r=c.execute('SELECT name FROM projects WHERE id=?',(project_id,)).fetchone()
 return r[0] if r else project_id
def _dp_find_detail(name,project_id):
 return (f"Find every dependency of the project {name} (hub project {project_id}) and the version it uses now.\n\n"
  "Read its manifests and lockfiles (requirements*.txt, pyproject.toml, setup.py or setup.cfg, Pipfile, poetry.lock, package.json and its lockfile, "
  "go.mod, Cargo.toml and Cargo.lock, Gemfile and Gemfile.lock, composer.json and composer.lock, *.csproj or packages.config, pom.xml, build.gradle), "
  "and what Dockerfiles, compose files, CI workflows and install scripts pin (base images, tools). Where a lockfile resolves a version, give that "
  "version; where only a range is given, give the range. Leave out the project's own packages. Do not change any file.\n\n"
  "End your answer with this block, one dependency a line, as ecosystem | name | version | the file that declares it:\n"
  "BEGIN DEPENDENCIES\npypi | requests | 2.32.3 | requirements.txt\nnpm | react | ^18.3.1 | web/package.json\n"
  "other | postgres (Docker image) | 16 | docker-compose.yml\nEND DEPENDENCIES\n\n"
  "Ecosystems: pypi, npm, cargo, go, rubygems, composer, nuget, maven, or other for anything else (Docker images, system packages, tools). "
  "Maven names are group:artifact and Packagist names vendor/package. List each dependency once for each file that declares it.")
def dep_parse_block(text):
 """The dependencies in an agent's BEGIN DEPENDENCIES block: a list of checked entries (ecosystem, name, version, path, note), or None when the
 answer has no block."""
 m=None
 for m in DEP_BLOCK.finditer(text or ''): pass   # the last block is the answer
 if not m: return None
 out=[]; seen=set()
 for line in m.group(1).splitlines():
  bits=[b.strip().strip('`') for b in line.strip().strip('-*').split('|')]
  if len(bits)<2 or not bits[1] or bits[0].lower()=='ecosystem': continue
  try: e=_dp_entry(bits[0],bits[1],bits[2] if len(bits)>2 else '',bits[3] if len(bits)>3 else '')
  except ValueError: continue
  if (e[0],e[1],e[3]) in seen: continue
  seen.add((e[0],e[1],e[3])); out.append(e)
  if len(out)>=DEP_ENTRIES_MAX: break
 return out
def _dp_board_task(c,id):
 if not id: return None
 return c.execute('SELECT status,result FROM board_tasks WHERE id=?',(id,)).fetchone()
def _dp_follow_find(c,project_id,row,now):
 """A scan on the board ended: take its list (agent entries replaced, hand entries kept). Returns a line for the owner, or ''."""
 t=_dp_board_task(c,row['find_task'])
 if t is not None and t['status'] not in ('done','cancelled'): return ''
 if t is None or t['status']=='cancelled':
  c.execute("UPDATE dep_projects SET find_state='cancelled',find_why=?,find_task='',updated=? WHERE project=?",
   ('Its board task was '+('cancelled' if t else 'removed'),now,project_id))
  return ''
 found=dep_parse_block(t['result'])
 if found is None:
  c.execute("UPDATE dep_projects SET find_state='failed',find_why=?,find_task='',updated=? WHERE project=?",
   ('The agent answered without a BEGIN DEPENDENCIES block, so nothing was changed',now,project_id))
  return ''
 c.execute("DELETE FROM dep_entries WHERE project=? AND source='agent'",(project_id,))
 n=0
 for e in found:
  try:
   if _dp_upsert(c,project_id,e,'agent',now)!='kept': n+=1
  except ValueError: break
 c.execute("UPDATE dep_projects SET find_state='done',find_why=?,find_task='',updated=? WHERE project=?",
  (f'Found {n} dependenc{"y" if n==1 else "ies"}',now,project_id))
 return 'scan'

# ---- checks ----------------------------------------------------------------------------------------------------------------------------
def _dp_cache_get(c,kind,key,ttl,now):
 r=c.execute('SELECT data,fetched FROM dep_cache WHERE kind=? AND key=?',(kind,key)).fetchone()
 if not r or now-r['fetched']>ttl: return None
 try: return json.loads(r['data'])
 except ValueError: return None
def _dp_cache_put(kind,key,data,now):
 with connect() as c:
  c.execute('INSERT OR REPLACE INTO dep_cache(kind,key,data,fetched) VALUES(?,?,?,?)',(kind,key,json.dumps(data),now))
def _dp_lookup(entries,now):
 """The network part of a check, outside any write lock. Returns {entry id: (latest, error, [advisory dicts])} and a note for the whole
 check (lookups off, OSV unreachable), or ''."""
 out={e['id']:['','',[]] for e in entries}; note=''
 if not dep_lookups_on(): return out,'Lookups are turned off on this hub (AI_DEP_LOOKUPS=0): the list is kept, nothing was looked up'
 with connect() as c:
  latest_cache={}; asked=0
  for e in entries:
   if e['ecosystem'] not in OSV_NAMES:
    out[e['id']][1]='Listed only: the hub checks no registry for this kind'; continue
   key=e['ecosystem']+'|'+e['name']
   if key not in latest_cache:
    hit=_dp_cache_get(c,'latest',key,DEP_LATEST_TTL,now)
    if hit is None and asked<DEP_LOOKUPS_MAX:
     asked+=1
     try: hit=dict(v=dep_latest(e['ecosystem'],e['name']),err='')
     except DepError as x:
      hit=dict(v='',err=str(x))
      if x.kind=='off': return out,'Lookups are turned off on this hub (AI_DEP_LOOKUPS=0)'
     except Exception as x: hit=dict(v='',err=f'Lookup failed: {type(x).__name__}')
     _dp_cache_put('latest',key,hit,now)
    latest_cache[key]=hit or dict(v='',err='Not looked up yet: the next check does it')
   out[e['id']][0]=latest_cache[key]['v']; out[e['id']][1]=latest_cache[key]['err']
  ask=[]; ids_for={}
  for e in entries:
   v=dep_pinned(e['version'])
   if e['ecosystem'] not in OSV_NAMES: continue
   if not v:
    out[e['id']][1]=out[e['id']][1] or 'No version given, so known issues were not checked'; continue
   key=f"{e['ecosystem']}|{e['name']}|{v}"
   hit=_dp_cache_get(c,'osv',key,DEP_OSV_TTL,now)
   if hit is None: ask.append((e['ecosystem'],e['name'],v,key))
   else: ids_for[key]=hit
 if ask:
  try:
   got=dep_osv_ids([(a,b,v) for a,b,v,_ in ask])
   for (_,_,_,key),ids in zip(ask,got): ids_for[key]=ids; _dp_cache_put('osv',key,ids,now)
  except DepError as x: note=f'Known issues were not checked this time: OSV {x}'
  except Exception as x: note=f'Known issues were not checked this time: {type(x).__name__}'
 advisories={}
 with connect() as c:
  for ids in ids_for.values():
   for vid in ids:
    if vid not in advisories: advisories[vid]=_dp_cache_get(c,'advisory',vid,DEP_ADVISORY_TTL,now)
 for vid,adv in list(advisories.items()):
  if adv is None:
   try: adv=dep_osv_vuln(vid)
   except Exception: adv=dict(id=vid,aliases=[],summary='',severity='unknown',fixed={},link='https://osv.dev/vulnerability/'+vid)
   advisories[vid]=adv; _dp_cache_put('advisory',vid,adv,now)
 for e in entries:
  v=dep_pinned(e['version'])
  ids=ids_for.get(f"{e['ecosystem']}|{e['name']}|{v}") if v else None
  for vid in ids or []:
   a=advisories.get(vid) or {}
   out[e['id']][2].append(dict(id=vid,aliases=a.get('aliases') or [],summary=a.get('summary') or '',severity=a.get('severity') or 'unknown',
    fixed=dep_fixed_for(a,e['ecosystem'],e['name'],v),link=a.get('link') or ''))
 return out,note
SEV_RANK=dict(critical=4,high=3,moderate=2,low=1,unknown=0)
def _dp_open(vulns,muted): return [v for v in vulns if v['id'] not in muted]
def dep_check(project_id,why='web',now=None):
 """Check one project now: read its files (when from_files is on), look up latest versions and known issues, record the result and send the
 alerts it calls for. Returns the check's summary. The background look and Check now call this; tests call it with fake registries."""
 now=time.time() if now is None else now
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  row=_dp_row(c,project_id); s=_dp_settings(row); rev=project(c,project_id)['revision']
  if not row: c.execute('INSERT INTO dep_projects(project,updated) VALUES(?,?)',(project_id,now))
  c.execute('UPDATE dep_projects SET checking=?,due=0 WHERE project=?',(now,project_id))
  files=_dp_from_files(c,project_id,now) if s['from_files'] else (0,0,0)
  entries=[dict(r) for r in _dp_entries(c,project_id)]
 try: found,note=_dp_lookup(entries,now)
 except Exception as x: found,note={e['id']:['','',[]] for e in entries},f'The check stopped: {type(x).__name__}'
 tell_vulns=[]; tell_new=[]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  row=_dp_row(c,project_id); s=_dp_settings(row); name=_dp_name(c,project_id)
  total=outdated=vulnerable=issues=0; worst=0
  for e in entries:
   cur=c.execute('SELECT * FROM dep_entries WHERE id=?',(e['id'],)).fetchone()
   if not cur: continue
   latest,err,vulns=found.get(e['id'],['','',[]])
   if cur['version']!=e['version']: continue   # changed while it was being checked: the next check takes it
   try: muted=set(json.loads(cur['muted']))
   except ValueError: muted=set()
   try: told=set(json.loads(cur['told']))
   except ValueError: told=set()
   kind=dep_update_kind(dep_pinned(cur['version']),latest) if latest else ''
   opened=_dp_open(vulns,muted); total+=1; outdated+=bool(kind); vulnerable+=bool(opened); issues+=len(opened)
   for v in opened:
    worst=max(worst,SEV_RANK.get(v['severity'],0))
    if v['id'] not in told: tell_vulns.append((cur,v))
   if kind and latest!=cur['told_latest'] and s['alert']=='all': tell_new.append((cur,latest,kind))
   c.execute('UPDATE dep_entries SET latest=?,kind=?,vulns=?,error=?,checked=?,told=?,told_latest=? WHERE id=?',
    (latest or cur['latest'],kind if latest else cur['kind'],json.dumps(vulns),_cut(err,240),now,json.dumps(sorted(told|{v['id'] for v in opened})),
     latest if kind else cur['told_latest'],e['id']))
  words=[f'{total} dependenc{"y" if total==1 else "ies"}']
  if outdated: words.append(f'{outdated} with a newer version')
  if issues: words.append(f'{issues} known issue{"" if issues==1 else "s"} in {vulnerable}')
  if any(files): words.append('from files: '+', '.join(f'{n} {w}' for n,w in zip(files,('added','updated','removed')) if n))
  if note: words.append(note)
  summary=_cut('; '.join(words),400)
  c.execute('INSERT INTO dep_checks(id,project,at,why,rev,total,outdated,vulnerable,issues,summary) VALUES(?,?,?,?,?,?,?,?,?,?)',
   ('dck_'+secrets.token_hex(8),project_id,now,why,rev,total,outdated,vulnerable,issues,summary))
  old=[r[0] for r in c.execute('SELECT id FROM dep_checks WHERE project=? ORDER BY at DESC LIMIT -1 OFFSET ?',(project_id,DEP_CHECKS_KEPT))]
  for i in old: c.execute('DELETE FROM dep_checks WHERE id=?',(i,))
  nxt=_dp_next(s,now) if s['on'] else 0
  c.execute('UPDATE dep_projects SET last_check=?,last_rev=?,next_check=?,checking=0,updated=? WHERE project=?',(now,rev,nxt,now,project_id))
  people=_dp_people(c,project_id)
 if s['alert']!='off' and tell_vulns:
  tell_vulns.sort(key=lambda x:-SEV_RANK.get(x[1]['severity'],0))
  lines=[f"{e['name']} {e['version']}: {v['id']}"+(f" ({v['severity']})" if v['severity']!='unknown' else '')+(f", fixed in {v['fixed']}" if v['fixed'] else '')
   for e,v in tell_vulns[:6]]
  more=len(tell_vulns)-len(lines)
  notify_event('dependencies',f'Security issue{"s" if len(tell_vulns)>1 else ""} in the dependencies of {_cut(name,60)}',
   '; '.join(lines)+(f'; and {more} more' if more>0 else '')+". Open the project's Settings tab, Dependencies.",people=people,open=place_project(project_id,'settings','deps-panel'))
 if tell_new:
  lines=[f"{e['name']} {e['version']} -> {v} ({k})" for e,v,k in tell_new[:6]]
  more=len(tell_new)-len(lines)
  notify_event('dependencies',f'Newer versions for {_cut(name,60)}','; '.join(lines)+(f'; and {more} more' if more>0 else '')+".",people=people,open=place_project(project_id,'settings','deps-panel'))
 return dict(project=project_id,why=why,at=now,total=total,outdated=outdated,vulnerable=vulnerable,issues=issues,summary=summary,worst=worst)
def _dp_people(c,project_id):
 """A multi-user hub: the project's maintainers, whose own destinations get the dependencies alert when they chose it."""
 try:
  if not _multi_user(c): return set()
  from hubstore.notify_events import _nt_people_in
  return _nt_people_in(c,'dependencies',project_id,'maintainer')
 except Exception: return set()

# ---- the background look ---------------------------------------------------------------------------------------------------------------
def _dp_due(c,row,s,now):
 """Why this project is checked now ('' for not now)."""
 if row['due'] and row['due']<=now: return row['due_why'] or 'web'
 if not s['on']: return ''
 if s['check'] in ('save','both'):
  r=c.execute('SELECT revision FROM projects WHERE id=?',(row['project'],)).fetchone()
  if r and r[0]>row['last_rev']:
   if not row['last_rev'] and not row['last_check']: return 'on'
   at=c.execute('SELECT created FROM checkpoints WHERE project=? AND revision=?',(row['project'],r[0])).fetchone()
   if not at or now-at[0]>=s['quiet']*60: return 'save'
 if s['check'] in ('schedule','both') and row['next_check'] and row['next_check']<=now: return 'schedule'
 return ''
def deps_tick(now=None):
 """The background look (hubweb/maintenance._deps; tests call it): follow board scans and run the checks that are due. Returns how many
 projects were checked."""
 if not _DP_TICK.acquire(timeout=30): return 0
 try:
  now=time.time() if now is None else now; due=[]
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   for t in ('dep_entries','dep_checks','dep_projects'): c.execute(f'DELETE FROM {t} WHERE project NOT IN (SELECT id FROM projects)')
   c.execute('DELETE FROM dep_cache WHERE fetched<?',(now-DEP_ADVISORY_TTL,))
   for row in c.execute('SELECT * FROM dep_projects ORDER BY project').fetchall():
    p=row['project']
    if row['find_task'] and _dp_follow_find(c,p,row,now)=='scan':
     row=_dp_row(c,p)
     if _dp_settings(row)['on'] or row['last_check']:
      c.execute("UPDATE dep_projects SET due=?,due_why='scan' WHERE project=?",(now,p)); row=_dp_row(c,p)
    s=_dp_settings(row)
    if s['on'] and s['check'] in ('schedule','both') and not row['next_check']:
     c.execute('UPDATE dep_projects SET next_check=? WHERE project=?',(_dp_next(s,now),p)); row=_dp_row(c,p)
    why=_dp_due(c,row,s,now)
    if why: due.append((p,why))
  for p,why in due:
   try: dep_check(p,why,now)
   except Exception:
    with connect() as c: c.execute('UPDATE dep_projects SET checking=0,due=0 WHERE project=?',(p,))
  return len(due)
 finally: _DP_TICK.release()
def deps_alerts(c):
 """For the hub's alerts list (hubstore/alerts.py): the projects whose dependencies have open known issues, when their alerts are on."""
 names=[]
 for r in c.execute("SELECT d.project,d.settings,p.name FROM dep_projects d JOIN projects p ON p.id=d.project ORDER BY p.name").fetchall():
  s=_dp_settings(r)
  if not s['on'] or s['alert']=='off': continue
  for e in c.execute("SELECT vulns,muted FROM dep_entries WHERE project=? AND vulns<>'[]'",(r['project'],)):
   try:
    if _dp_open(json.loads(e['vulns']),set(json.loads(e['muted']))): names.append(r['name']); break
   except ValueError: continue
 return names
def deps_open_issues(c):
 """How many open known issues those projects have together (hubstore/hub_health.py: whether a line somebody left has more under it now)."""
 n=0
 for r in c.execute('SELECT d.project,d.settings FROM dep_projects d JOIN projects p ON p.id=d.project').fetchall():
  s=_dp_settings(r)
  if not s['on'] or s['alert']=='off': continue
  for e in c.execute("SELECT vulns,muted FROM dep_entries WHERE project=? AND vulns<>'[]'",(r['project'],)):
   try: n+=len(_dp_open(json.loads(e['vulns']),set(json.loads(e['muted']))))
   except ValueError: continue
 return n

# ---- views and the owner's controls -----------------------------------------------------------------------------------------------------
def _dp_entry_view(r):
 try: vulns=json.loads(r['vulns'])
 except ValueError: vulns=[]
 try: muted=set(json.loads(r['muted']))
 except ValueError: muted=set()
 for v in vulns: v['muted']=v['id'] in muted
 vulns.sort(key=lambda v:(v['muted'],-SEV_RANK.get(v['severity'],0),v['id']))
 return dict(id=r['id'],ecosystem=r['ecosystem'],name=r['name'],version=r['version'],path=r['path'] or None,source=r['source'],note=r['note'] or None,
  latest=r['latest'] or None,update=r['kind'] or None,vulns=vulns,open_issues=sum(1 for v in vulns if not v['muted']),error=r['error'] or None,
  checked=r['checked'] or None)
def deps_get(project_id: str):
 """Admin: one project's dependency tracker: settings, when it checks next, the scan on the board, the list with each dependency's latest
 version, how far behind it is and its known issues, and the latest checks."""
 if not isinstance(project_id,str): raise ValueError('project_id must be text')
 with connect() as c:
  project(c,project_id); row=_dp_row(c,project_id); s=_dp_settings(row)
  p,_,zone_name=_dp_schedule(s)
  from hubstore.routines import _when
  entries=[_dp_entry_view(r) for r in _dp_entries(c,project_id)]
  entries.sort(key=lambda e:(-e['open_issues'],{'major':0,'minor':1,'patch':2,'newer':3}.get(e['update'],4),e['name'].lower(),e['path'] or ''))
  checks=[dict(r) for r in c.execute('SELECT at,why,rev,total,outdated,vulnerable,issues,summary FROM dep_checks WHERE project=? ORDER BY at DESC LIMIT ?',(project_id,DEP_CHECKS_SHOWN))]
  t=_dp_board_task(c,row['find_task']) if row else None
  return dict(project=project_id,settings=s,on=bool(s['on']),schedule_words=_when(p,zone_name) if p[0] else None,
   next_check=(row['next_check'] or None) if row and s['on'] else None,last_check=(row['last_check'] or None) if row else None,
   checked_revision=(row['last_rev'] or None) if row else None,checking=bool(row and row['checking']),queued=bool(row and row['due']),
   find=dict(state=(row['find_state'] or None) if row else None,why=(row['find_why'] or None) if row else None,
    task=dict(id=row['find_task'],status=t['status']) if t else None,at=(row['find_at'] or None) if row else None),
   entries=entries,checks=checks,counts=dict(total=len(entries),outdated=sum(1 for e in entries if e['update']),
    vulnerable=sum(1 for e in entries if e['open_issues']),issues=sum(e['open_issues'] for e in entries)),
   lookups=dep_lookups_on(),ecosystems=[dict(id=k,name=ECO_WORDS[k]) for k in ECOSYSTEMS],
   readable=['requirements*.txt','pyproject.toml','package.json','composer.json','Cargo.toml','go.mod'])
def _dp_ensure(c,project_id,now):
 if not _dp_row(c,project_id): c.execute('INSERT INTO dep_projects(project,updated) VALUES(?,?)',(project_id,now))
def deps_set(project_id: str,settings: dict):
 """Admin: change one project's dependency tracker. settings (only those given change): on, check (save, schedule, both or manual),
 schedule ("daily 06:00", "every 12h", "mon,thu 18:00"), tz and utc_offset (the schedule's clock), quiet (minutes after a save before it
 checks), alert (security: new known issues; all: also newer versions; off) and from_files (read the project's manifests at each check).
 Turning it on checks at once."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  project(c,project_id); _dp_ensure(c,project_id,now); row=_dp_row(c,project_id); old=_dp_settings(row)
  s=_dp_clean(settings,old)
  saved={k:v for k,v in s.items() if v!=DEP_DEFAULTS[k]}
  nxt=_dp_next(s,now) if s['on'] else 0
  c.execute('UPDATE dep_projects SET settings=?,next_check=?,updated=? WHERE project=?',(json.dumps(saved,sort_keys=True),nxt,now,project_id))
  if s['on'] and not old['on']: c.execute("UPDATE dep_projects SET due=?,due_why='on' WHERE project=?",(now,project_id))
 DEPS_WAKE.set()
 return deps_get(project_id)
def deps_entry_set(project_id: str,entry: dict):
 """Admin: add a dependency by hand, or change one (give its id): ecosystem (pypi, npm, cargo, go, rubygems, composer, nuget, maven or other),
 name, version (the one in use: 1.2.3, or a range such as ^1.2), path (the file that declares it, optional) and note. A dependency you change
 becomes yours: files and scans no longer change it."""
 if not isinstance(entry,dict): raise ValueError('entry must be an object')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  project(c,project_id); _dp_ensure(c,project_id,now)
  if entry.get('id'):
   old=c.execute('SELECT * FROM dep_entries WHERE id=? AND project=?',(entry['id'],project_id)).fetchone()
   if not old: raise ValueError('That dependency is not on the list')
   e=_dp_entry(entry.get('ecosystem',old['ecosystem']),entry.get('name',old['name']),entry.get('version',old['version']),
    entry.get('path',old['path']),entry.get('note',old['note']))
   clash=c.execute('SELECT id FROM dep_entries WHERE project=? AND ecosystem=? AND name=? AND path=? AND id<>?',(project_id,e[0],e[1],e[3],old['id'])).fetchone()
   if clash: raise ValueError('That dependency is already on the list for that file')
   same=(old['ecosystem'],old['name'],old['version'])==(e[0],e[1],e[2])
   c.execute("UPDATE dep_entries SET ecosystem=?,name=?,version=?,path=?,note=?,source='hand',updated=?"+('' if same else ",latest='',kind='',vulns='[]',error='',checked=0")+' WHERE id=?',
    (e[0],e[1],e[2],e[3],e[4],now,old['id']))
  else:
   e=_dp_entry(entry.get('ecosystem'),entry.get('name'),entry.get('version'),entry.get('path'),entry.get('note'))
   _dp_upsert(c,project_id,e,'hand',now)
 return deps_get(project_id)
def deps_entry_remove(project_id: str,entry_id: str):
 """Admin: take one dependency off the list. One read from a file comes back at the next check while the file still lists it (turn off
 reading files to keep it off)."""
 with connect() as c:
  if not c.execute('DELETE FROM dep_entries WHERE id=? AND project=?',(entry_id,project_id)).rowcount: raise ValueError('That dependency is not on the list')
 return deps_get(project_id)
def deps_mute(project_id: str,entry_id: str,vuln_id: str,muted: bool=True):
 """Admin: mute one known issue for one dependency (it no longer counts or alerts), or bring it back."""
 if not isinstance(muted,bool): raise ValueError('muted must be true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT muted FROM dep_entries WHERE id=? AND project=?',(entry_id,project_id)).fetchone()
  if not r: raise ValueError('That dependency is not on the list')
  try: m=set(json.loads(r['muted']))
  except ValueError: m=set()
  if not isinstance(vuln_id,str) or not vuln_id or len(vuln_id)>80: raise ValueError('Name the issue')
  m=(m|{vuln_id}) if muted else (m-{vuln_id})
  c.execute('UPDATE dep_entries SET muted=?,updated=? WHERE id=?',(json.dumps(sorted(m)),time.time(),entry_id))
 return deps_get(project_id)
def deps_read_files(project_id: str):
 """Admin: read the project's own manifests now (no lookups): file entries are added, updated or dropped to match its latest revision."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  project(c,project_id); _dp_ensure(c,project_id,now)
  a,ch,rm=_dp_from_files(c,project_id,now)
 out=deps_get(project_id); out['read']=dict(added=a,changed=ch,removed=rm)
 return out
def deps_find(project_id: str):
 """Admin: put a task on the agent board to find the project's dependencies. The agent that takes it answers with the list; it replaces the
 earlier entries found by an agent (yours stay), and a check follows when the tracker is on."""
 now=time.time()
 with connect() as c:
  project(c,project_id); row=_dp_row(c,project_id)
  if row and row['find_task']:
   t=_dp_board_task(c,row['find_task'])
   if t and t['status'] not in ('done','cancelled'): raise ValueError('A scan for this project is already on the board')
  name=_dp_name(c,project_id)
 from hubstore.board import BOARD_WAKE, board_add
 tid=board_add('dependency-scan',f'Find the dependencies of {_cut(name,80)}',_dp_find_detail(name,project_id),project_id,DEP_FIND_SIZE,2,None,'task')['id']
 with connect() as c:
  _dp_ensure(c,project_id,now)
  c.execute("UPDATE dep_projects SET find_task=?,find_state='on_board',find_why='',find_at=?,updated=? WHERE project=?",(tid,now,now,project_id))
 BOARD_WAKE.set()
 return deps_get(project_id)
def deps_check_now(project_id: str):
 """Admin: check the project now (in the background: the page shows the result when it is done)."""
 now=time.time()
 with connect() as c:
  project(c,project_id); _dp_ensure(c,project_id,now)
  c.execute("UPDATE dep_projects SET due=?,due_why='web' WHERE project=?",(now,project_id))
 DEPS_WAKE.set()
 return deps_get(project_id)
def project_deps_get(device_id='web',project_id: str=''):
 """The dependencies of a project, as its tracker lists them: each with its version, its latest version and its open known issues (muted
 ones left out), and when it was last checked. Any key that may read the project."""
 if not isinstance(project_id,str) or not project_id: raise ValueError('Name the project')
 with connect() as c:
  project(c,project_id)
  if device_id and device_id!='web':
   from hubstore.access import _readable
   mine=_readable(c,device_id)
   if mine is not None and project_id not in mine: raise ValueError('Project not found')
 d=deps_get(project_id)
 return dict(project=project_id,on=d['on'],last_check=d['last_check'],counts=d['counts'],
  dependencies=[dict(ecosystem=e['ecosystem'],name=e['name'],version=e['version'],path=e['path'],latest=e['latest'],update=e['update'],
   issues=[dict(id=v['id'],severity=v['severity'],summary=v['summary'],fixed=v['fixed'] or None) for v in e['vulns'] if not v['muted']])
   for e in d['entries']])
