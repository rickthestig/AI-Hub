"""Setup packages (hub 1.180.0; P2 PORTABLE of the ranked proposals, docs/orchestration-roadmap.md; docs/setup-packages.md).

A setup package carries one configured project to another hub, for open-source users and teams: the project's files at its latest revision,
its own setup as a project template (checks, routing, environment: hubstore/project_templates.py), its active decisions for agents, its
automation policy and, when asked, the hub's profile (board, routing and local AI settings: hubstore/profiles.py), together with what the
setup needs from a computer (agents, Docker, a browser) so an install rehearsal (hubstore/install_check.py) can check a computer first.

What never goes in: credentials (files and texts that look like keys or passwords are left out and listed), machine ids (no key, device or
computer id; profiles name hosts as host:<name>), and private history (no older revisions, memories, audit, usage, people or tokens).

On the other hub: setup_package_preview reads it without changing anything (the files, the template's changes on a new project, the
decisions, the policy, the profile's changes with a host map, the computers' fit), setup_package_import creates the project from it, and
setup_package_undo takes the import back (the project it made is deleted, a loaded profile rolled back). New tables only; plain SQL."""
import base64, hashlib, json, re, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _manifest, project

FORMAT='aihub-setup-package'
SCHEMA=1
FILES_MAX=8*1024*1024   # bytes of file content in one package
TEXT_MAX=16*1024*1024
SECRET_NAMES=re.compile(r'(^|/)(\.env(\..*)?|id_[rd]sa\w*|.*\.(pem|key|p12|pfx|keystore|jks)|credentials(\.json)?|secrets?\.(json|ya?ml|toml))$',re.I)

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS sp_imports(id TEXT PRIMARY KEY,project TEXT NOT NULL,revision INTEGER NOT NULL,at REAL NOT NULL,by TEXT NOT NULL DEFAULT '',
  sha256 TEXT NOT NULL,name TEXT NOT NULL,profile_version INTEGER,template_apply INTEGER,state TEXT NOT NULL DEFAULT 'imported',undone REAL,note TEXT NOT NULL DEFAULT '');
 ''')

def _sha(doc): return hashlib.sha256(json.dumps(doc,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def _blob(h):
 from hubstore.blobs import iter_blob
 return b''.join(iter_blob(h))

def setup_package_export(project_id: str,include_profile: bool=False,include_files: bool=True):
 """Admin: one project as a setup package (JSON text): its files at the latest revision (include_files), its setup as a project template,
 its active decisions for agents, its automation policy and, with include_profile, this hub's profile. Files and texts that look like
 credentials are left out and listed; no machine ids and no history go in. Returns {text, sha256, size, files, left_out, warnings}."""
 from hubstore.secret_checks import find
 from hubstore.project_templates import project_template_export
 if not isinstance(include_profile,bool) or not isinstance(include_files,bool): raise ValueError('include_profile and include_files are true or false')
 warnings=[]; left_out=[]; files={}; size=0
 with connect() as c:
  p=project(c,project_id); man=_manifest(c,project_id,p['revision']) if p['revision'] else {}
  if include_files:
   for path,h in sorted(man.items()):
    if not isinstance(h,str): continue
    if SECRET_NAMES.search(path): left_out.append(dict(path=path,why='its name is a credentials file')); continue
    try: data=_blob(h)
    except Exception: left_out.append(dict(path=path,why='its contents could not be read')); continue
    if size+len(data)>FILES_MAX: left_out.append(dict(path=path,why='the package is full (8 MiB of files)')); continue
    try:
     text=data.decode('utf-8')
     got=find(text,prose=False)
     if got: left_out.append(dict(path=path,why=f'it looks like it holds a key or password (line {got[0][1]})')); continue
    except UnicodeDecodeError: pass
    files[path]=base64.b64encode(data).decode(); size+=len(data)
  decisions=[]
  try:
   for r in c.execute("SELECT * FROM dm_decisions WHERE project=? AND state='active' ORDER BY created",(project_id,)):
    if r['expires'] and r['expires']<=time.time(): continue
    if find(r['text'],prose=True): warnings.append('A decision that looks like it holds a key was left out'); continue
    ev=[e for e in json.loads(r['evidence']) if e.get('kind')!='revision']   # revision numbers belong to this hub's history
    decisions.append(dict(text=r['text'],evidence=ev,owner=r['owner'],expires_days=round((r['expires']-time.time())/86400,2) if r['expires'] else 0))
  except Exception: pass
  pol=None
  try:
   r=c.execute('SELECT policy FROM ac_policies WHERE project=?',(project_id,)).fetchone()
   if r: pol=json.loads(r['policy'])
  except Exception: pass
 tpl=project_template_export(project_id=project_id)
 warnings+=list(tpl.get('warnings') or [])
 prof=None
 if include_profile:
  from hubstore.profiles import profile_export
  got=profile_export(); prof=got['text']; warnings+=list(got.get('warnings') or [])
 doc=dict(format=FORMAT,schema=SCHEMA,name=p['name'],description=_cut(p.get('description') or '',2000),files=files,template=tpl['text'],
          decisions=decisions,policy=pol,profile=prof,needs=_needs(tpl['text'],prof,files),exported_at=time.strftime('%Y-%m-%d'))
 doc['sha256']=_sha({k:v for k,v in doc.items() if k!='sha256'})
 text=json.dumps(doc,separators=(',',':'))
 _guard_ids(text)
 return dict(text=text,sha256=doc['sha256'],size=len(text),files=len(files),left_out=left_out,warnings=warnings,decisions=len(decisions),
             profile=bool(prof),policy=pol is not None)
def _needs(tpl_text,prof_text,files):
 """What the setup asks of a computer, from the template, the profile and the files: Docker, agents, a browser."""
 need=dict(docker=False,agents=[],browser=False)
 try:
  t=json.loads(tpl_text); env=((t.get('settings') or {}).get('environment') or {})
  need['docker']=bool(env.get('enabled') or env.get('profile'))
 except Exception: pass
 if any(p.split('/')[-1] in ('Dockerfile','compose.yaml','docker-compose.yml','compose.yml') for p in files): need['docker']=True
 if prof_text:
  try:
   s=json.loads(prof_text).get('settings') or {}
   b=s.get('board') or {}
   if b.get('ui_review') or b.get('ui_shots'): need['browser']=True
   agents=set(re.findall(r'any:([a-z0-9_-]+)@',json.dumps(s.get('routing') or {})))
   need['agents']=sorted(agents)
  except Exception: pass
 return need
def _guard_ids(text):
 """A package names no key, device or computer of this hub."""
 with connect() as c:
  ids=[r['id'] for r in c.execute('SELECT id FROM tokens')]
 bad=[i for i in ids if len(i)>=8 and i in text]
 if bad: raise ValueError('The package would name a key or computer of this hub: nothing was exported (report this)')
 if re.search(r'\bpc-[0-9a-f]{12}\b',text): raise ValueError('The package would name a computer of this hub: nothing was exported (report this)')

def _parse(text):
 if not isinstance(text,str) or not text.strip(): raise ValueError('text is a setup package (JSON)')
 if len(text)>TEXT_MAX: raise ValueError('The package is larger than 16 MiB')
 try: doc=json.loads(text)
 except ValueError: raise ValueError('The package is not JSON')
 if not isinstance(doc,dict) or doc.get('format')!=FORMAT: raise ValueError(f'Not a setup package (format {FORMAT})')
 if doc.get('schema')!=SCHEMA: raise ValueError(f'This hub reads setup packages of schema {SCHEMA}')
 extra=set(doc)-{'format','schema','name','description','files','template','decisions','policy','profile','needs','exported_at','sha256'}
 if extra: raise ValueError('Unknown field in the package: '+sorted(extra)[0])
 if doc.get('sha256')!=_sha({k:v for k,v in doc.items() if k!='sha256'}): raise ValueError('The package was changed after it was made (its sha256 does not match)')
 if not isinstance(doc.get('files'),dict) or not isinstance(doc.get('decisions'),list): raise ValueError('The package is damaged')
 for path,b in doc['files'].items():
  if not isinstance(path,str) or not isinstance(b,str): raise ValueError('The package is damaged')
  if SECRET_NAMES.search(path): raise ValueError(f'The package carries a credentials file ({path}): refused')
 return doc
def _fits(c,need):
 """Which computers of this hub have what the package needs: agents (from what each computer reports) and Docker (allowed for deploys)."""
 from hubstore.install_check import _computer
 from hubstore.deploy_targets import _report
 now=time.time(); out=[]
 rows=c.execute('SELECT id FROM tokens WHERE last_seen IS NOT NULL ORDER BY last_seen DESC LIMIT 20').fetchall()
 for r in rows:
  try: comp=_computer(c,r['id'])
  except Exception: continue
  agents={a.lower() for a in comp['agents']}
  try: dep=_report(c,r['id'],now)
  except Exception: dep=None
  docker=bool(dep and dep.get('allowed') and not dep.get('stale'))
  missing=[a for a in need.get('agents',[]) if a.lower() not in agents]
  if need.get('docker') and not docker: missing.append('docker')
  if agents or dep: out.append(dict(computer=comp['label'] or comp['hostname'],missing=missing,fits=not missing,docker=docker,agents=sorted(agents)))
 return out
def setup_package_preview(text: str,name: str='',map: dict | None=None):
 """Admin: read a setup package without changing anything: the project it would make (name, files, size), the template's changes on a new
 project, the decisions and the policy it carries, the profile's changes on this hub (map renames its hosts: {"old": "new"}), what it needs
 from a computer and which of this hub's computers fit. Returns sha256 to pass to setup_package_import."""
 doc=_parse(text)
 nm=_name(name or doc.get('name') or 'Imported project')
 out=dict(sha256=doc['sha256'],name=nm,files=len(doc['files']),bytes=sum(len(b)*3//4 for b in doc['files'].values()),decisions=len(doc['decisions']),
          policy=doc.get('policy'),needs=doc.get('needs') or {},exported_at=doc.get('exported_at',''))
 from hubstore.project_templates import tp_parse
 try:
  t=tp_parse(doc['template']) if doc.get('template') else None
  out['template']=dict(sections=sorted(((t or {}).get('settings') or {}).keys()) if isinstance(t,dict) else [])
 except Exception as e: out['template']=dict(error=_cut(str(e),200))
 if doc.get('profile'):
  from hubstore.profiles import profile_check
  try:
   pc=profile_check(text=doc['profile'],map=map)
   out['profile']=dict(changes=pc.get('changes',[]),warnings=pc.get('warnings',[])+[dict(section='routing',text=x) for x in pc.get('refused',[])],missing_hosts=pc.get('missing_hosts',[]),hosts=pc.get('hosts',[]))
  except Exception as e: out['profile']=dict(error=_cut(str(e),200))
 with connect() as c: out['computers']=_fits(c,doc.get('needs') or {})
 out['rehearse']='Run an install rehearsal on the computer you mean to use first (Settings, install checks), with this package\'s profile.'
 return out
def _owner(actor,what):
 from hubstore.lookups import _multi_user
 with connect() as c:
  if _multi_user(c) and actor and (actor.get('role') or '')!='owner': raise PermissionError(f'Only an owner {what}')
def _name(n):
 n=' '.join(str(n).split())[:110]
 if not n: raise ValueError('name is required')
 with connect() as c:
  base=n; i=2
  while c.execute('SELECT 1 FROM projects WHERE name=?',(n,)).fetchone(): n=f'{base} ({i})'; i+=1
 return n

def setup_package_import(text: str,expect_sha256: str,name: str='',apply_profile: bool=False,map: dict | None=None,by: str='web',_actor=None):
 """Admin: make a project from a setup package (preview it first: expect_sha256 must match). Its files become revision 1, then its template,
 decisions and policy are set on it. apply_profile=true also loads the package's profile on this hub (with map), kept for rollback. If a
 step fails, what was made is taken back. setup_package_undo takes the whole import back later."""
 from hubstore.projects import create_project
 from hubstore.revisions import checkpoint, project_delete
 doc=_parse(text)
 _owner(_actor,'imports a setup package')
 if expect_sha256!=doc['sha256']: raise ValueError('Preview the package first (expect_sha256 does not match)')
 if not isinstance(apply_profile,bool): raise ValueError('apply_profile is true or false')
 nm=_name(name or doc.get('name') or 'Imported project')
 p=create_project(nm,doc.get('description') or '')
 pid=p['id']; tpl_apply=None; prof_version=None
 try:
  rev=0
  if doc['files']:
   got=checkpoint(pid,0,f"Imported from a setup package ({doc.get('exported_at') or 'undated'})",files=dict(doc['files']),device='Setup package')
   rev=got.get('revision',1) if isinstance(got,dict) else 1
  if doc.get('template'):
   from hubstore.project_templates import project_template_preview, project_template_apply
   pv=project_template_preview(pid,text=doc['template'])
   if pv.get('changes'):
    done=project_template_apply(pid,text=doc['template'],expect_sha256=pv['sha256'],note='From a setup package',_actor=_actor)
    tpl_apply=done.get('apply') if isinstance(done,dict) else None
  for d in doc['decisions']:
   from hubstore.decision_memory import decision_add
   decision_add(pid,str(d.get('text') or ''),d.get('evidence') or [],owner=str(d.get('owner') or ''),expires_days=float(d.get('expires_days') or 0))
  if isinstance(doc.get('policy'),dict):
   from hubstore.automation_control import control_set
   control_set(pid,doc['policy'],by='Setup package')
  if apply_profile and doc.get('profile'):
   from hubstore.profiles import profile_check, profile_apply
   pc=profile_check(text=doc['profile'],map=map)
   prof_version=profile_apply(text=doc['profile'],map=map,expect_sha256=pc['sha256'],note='From a setup package',_actor=_actor).get('version')
 except Exception:
  try: project_delete(pid,pid)
  except Exception: pass
  raise
 iid='spi_'+secrets.token_hex(6)
 with connect() as c:
  rev=project(c,pid)['revision']
  c.execute('INSERT INTO sp_imports(id,project,revision,at,by,sha256,name,profile_version,template_apply) VALUES(?,?,?,?,?,?,?,?,?)',
            (iid,pid,rev,time.time(),str(by)[:64],doc['sha256'],nm,prof_version,tpl_apply if isinstance(tpl_apply,int) else None))
 return dict(id=iid,project=pid,name=nm,revision=rev,files=len(doc['files']),decisions=len(doc['decisions']),policy=isinstance(doc.get('policy'),dict),
             profile_version=prof_version)
def setup_package_imports():
 """Admin: the imports on this hub, newest first."""
 with connect() as c: return dict(imports=[dict(r) for r in c.execute('SELECT * FROM sp_imports ORDER BY at DESC LIMIT 50')])
def setup_package_undo(id: str,confirm: str='',by: str='web',_actor=None):
 """Admin: take an import back: the project it made is deleted and a profile it loaded is rolled back. When the project was changed after
 the import, confirm must repeat the project id (its later work goes too)."""
 from hubstore.revisions import project_delete
 _owner(_actor,'takes an import back')
 with connect() as c:
  r=c.execute('SELECT * FROM sp_imports WHERE id=?',(id,)).fetchone()
  if not r: raise ValueError('No such import')
  if r['state']!='imported': raise ValueError('This import was already taken back')
  pr=c.execute('SELECT revision FROM projects WHERE id=?',(r['project'],)).fetchone()
 if pr and pr['revision']!=r['revision'] and confirm!=r['project']:
  raise ValueError(f"The project was changed after the import (revision {pr['revision']}): to delete it with that work, pass its id as confirm")
 note=[]
 if r['profile_version']:
  from hubstore.profiles import profile_rollback
  profile_rollback(r['profile_version'],note='Undo of a setup package import',_actor=_actor); note.append('profile rolled back')
 if pr:
  project_delete(r['project'],r['project']); note.append('project deleted')
 with connect() as c:
  c.execute("UPDATE sp_imports SET state='undone',undone=?,note=? WHERE id=?",(time.time(),', '.join(note)+f' by {str(by)[:40]}',id))
 return dict(id=id,undone=True,what=note)
