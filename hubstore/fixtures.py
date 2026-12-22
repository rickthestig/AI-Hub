"""Data environments for tests (hub 1.186.0, client aihub-1.88.0; FIXTURES of the roadmap's longer-term features,
docs/orchestration-roadmap.md; docs/fixtures.md).

A project declares test fixtures in its own files, so they are versioned with it, travel with its setup package (hubstore/setup_package.py)
and come with a project made from it: fixtures/<name>/fixture.json names the fixture's version and its disposable services (a database, a
queue: an image, plain settings, where the service keeps its data), and the other files in fixtures/<name>/ are the synthetic dataset.

An INSTANCE is one private copy of a fixture for one piece of work: its dataset as at a revision, its own changes to that dataset, and one
Docker volume per service named for the instance alone (aihub-fx-<instance>-<service>). Two workers testing two migrations each get their
own instance, so neither writes where the other reads. fixture_test runs the project's scheduled test with an instance (a scheduled-test run
of kind 'fixture'): the computer lays the dataset into the revision, starts the services on an internal network with no way out (no production
connection), runs the test there and stops the services; their volumes keep the instance's state for its next run.

fixture_instance_reset takes one instance back to its fixture: its dataset changes go and its volumes are removed on its computer; no other
instance is touched. When an instance expires (default 24 hours) its volumes are removed the same way. Settings that look like secrets are
refused: fixtures hold synthetic data only. New table only; plain SQL."""
import hashlib, json, re, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut, clean_path
from hubstore.lookups import _manifest, project

FX_HOURS=(1,168); FX_SERVICES=4; FX_DATA_MAX=8*1024*1024; FX_KEEP=200
NAME=re.compile(r'^[a-z0-9][a-z0-9-]{0,30}$')
IMAGE=re.compile(r'^[a-z0-9][a-z0-9._/-]{0,120}(:[A-Za-z0-9._-]{1,60})?(@sha256:[0-9a-f]{64})?$')
ENV_KEY=re.compile(r'^[A-Z_][A-Z0-9_]{0,60}$')
DATA_PATH=re.compile(r'^/(var|data|srv|opt)(/[A-Za-z0-9._-]+){0,6}$')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS fx_instances(id TEXT PRIMARY KEY,project TEXT NOT NULL,name TEXT NOT NULL,version TEXT NOT NULL,revision INTEGER NOT NULL,
  data TEXT NOT NULL,writes TEXT NOT NULL DEFAULT '{}',services TEXT NOT NULL,host TEXT NOT NULL,owner TEXT NOT NULL DEFAULT '',state TEXT NOT NULL,
  resets INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL,expires REAL NOT NULL,updated REAL NOT NULL,by TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS fx_instances_project ON fx_instances(project,created);
 ''')

def _text(c,h):
 from hubstore.blobs import iter_blob
 return b''.join(iter_blob(h)).decode('utf-8')
def _parse(c,pid,rev,man,name):
 """One fixture of a revision: {name, version, services, data {path: hash}} or ValueError with why."""
 base=f'fixtures/{name}/'
 if base+'fixture.json' not in man: raise ValueError(f'No fixture {name} in revision {rev} (fixtures/{name}/fixture.json)')
 try: d=json.loads(_text(c,man[base+'fixture.json']))
 except (ValueError,UnicodeDecodeError): raise ValueError(f'fixtures/{name}/fixture.json is not JSON') from None
 if not isinstance(d,dict): raise ValueError(f'fixtures/{name}/fixture.json is an object')
 version=str(d.get('version') or '1')[:40]
 services=[]
 for s in d.get('services') or []:
  if not isinstance(s,dict) or not NAME.match(str(s.get('name') or '')): raise ValueError(f'{name}: each service has a name (lower case, digits, -)')
  if not IMAGE.match(str(s.get('image') or '')): raise ValueError(f"{name}: service {s['name']} needs an image by name, such as postgres:16")
  env=s.get('env') or {}
  if not isinstance(env,dict) or not all(ENV_KEY.match(str(k)) and isinstance(v,(str,int)) for k,v in env.items()): raise ValueError(f"{name}: service {s['name']}'s env is NAME: value")
  if any(_real_secret(str(v)) for v in env.values()): raise ValueError(f"{name}: service {s['name']}'s settings look like they hold a real secret: fixtures hold synthetic data only")
  dp=str(s.get('data_path') or '/data')
  if not DATA_PATH.match(dp): raise ValueError(f"{name}: service {s['name']}'s data_path is a folder in the container, such as /var/lib/postgresql/data")
  if set(s)-{'name','image','env','data_path'}: raise ValueError(f"{name}: service {s['name']} takes name, image, env and data_path only (no ports, host paths or privileges)")
  services.append(dict(name=s['name'],image=s['image'],env={k:str(v) for k,v in env.items()},data_path=dp))
 if len(services)>FX_SERVICES: raise ValueError(f'{name}: up to {FX_SERVICES} services')
 if len({s['name'] for s in services})!=len(services): raise ValueError(f'{name}: service names must differ')
 data={p:h for p,h in man.items() if p.startswith(base) and p!=base+'fixture.json'}
 return dict(name=name,version=version,services=services,data=data,files=len(data))

def _real_secret(v):
 """A value that looks like a real key rather than a fixture's throwaway setting: a known key format, or a long random string."""
 from hubstore.redact import KNOWN_FORMATS
 if any(p.search(v) for _k,_n,p in KNOWN_FORMATS): return True
 return len(v)>=24 and sum(bool(re.search(x,v)) for x in (r'[a-z]',r'[A-Z]',r'[0-9]'))>=3 and not re.search(r'\s',v)

def fixtures_list(project_id: str,revision: int=0):
 """Admin: the fixtures a revision of the project declares (fixtures/<name>/fixture.json and its dataset files), each checked."""
 with connect() as c:
  p=project(c,project_id); rev=revision or p['revision']
  man=_manifest(c,project_id,rev) or {}
  names=sorted({path.split('/')[1] for path in man if path.startswith('fixtures/') and path.count('/')>=2 and path.endswith('/fixture.json') and path.count('/')==2})
  out=[]
  for n in names:
   try: f=_parse(c,project_id,rev,man,n); out.append(dict(name=n,version=f['version'],services=f['services'],files=f['files']))
   except ValueError as e: out.append(dict(name=n,error=str(e)))
 return dict(project=project_id,revision=rev,fixtures=out)

def _volumes(iid,services): return [f"aihub-fx-{iid}-{s['name']}" for s in services]
def _instance(c,id):
 r=c.execute('SELECT * FROM fx_instances WHERE id=?',(id,)).fetchone()
 if not r: raise ValueError('No such fixture instance')
 return dict(r)
def _view(r):
 svc=json.loads(r['services']); iid=r['id']
 return dict(id=iid,project=r['project'],name=r['name'],version=r['version'],revision=r['revision'],host=r['host'],owner=r['owner'],state=r['state'],
             services=[s['name'] for s in svc],volumes=_volumes(iid[3:],svc),files=len(json.loads(r['data'])),changed=sorted(json.loads(r['writes'])),
             resets=r['resets'],created=r['created'],expires=r['expires'])

def fixture_instance_create(project_id: str,name: str,host: str,owner: str='',hours: int=24,revision: int=0,by: str='web'):
 """Admin: a private copy of a fixture for one piece of work (owner: a board task or a note), on the computer that will run its tests
 (host). Its dataset is the fixture's at the revision; its services get volumes of their own. It expires after `hours` (1 to 168)."""
 if not isinstance(hours,int) or isinstance(hours,bool) or not FX_HOURS[0]<=hours<=FX_HOURS[1]: raise ValueError('hours is 1 to 168')
 now=time.time()
 with connect() as c:
  p=project(c,project_id); rev=revision or p['revision']
  man=_manifest(c,project_id,rev) or {}
  f=_parse(c,project_id,rev,man,str(name))
  if not c.execute('SELECT 1 FROM grants WHERE device=? AND project=?',(host,project_id)).fetchone(): raise ValueError('Pick a computer that holds the project')
  iid=secrets.token_hex(5)
  c.execute('INSERT INTO fx_instances(id,project,name,version,revision,data,services,host,owner,state,created,expires,updated,by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            ('fx_'+iid,project_id,f['name'],f['version'],rev,json.dumps(f['data']),json.dumps(f['services']),host,_cut(str(owner),120),'ready',now,now+hours*3600,now,str(by)[:64]))
  old=[r['id'] for r in c.execute("SELECT id FROM fx_instances WHERE state<>'ready' ORDER BY created DESC").fetchall()[FX_KEEP:]]
  for i in old: c.execute('DELETE FROM fx_instances WHERE id=?',(i,))
  r=_instance(c,'fx_'+iid)
 return _view(r)

def fixture_instance_write(id: str,path: str,content: str | None=None):
 """Admin: change one dataset file of this instance only (content null takes it back to the fixture's), such as the data a migration
 left. The fixture and every other instance stay as they are."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_instance(c,id)
  if r['state']!='ready': raise ValueError('This instance has expired')
  clean_path(path)
  base=f"fixtures/{r['name']}/"
  if not path.startswith(base) or path==base+'fixture.json': raise ValueError(f'An instance changes its dataset only: a file under {base}')
  writes=json.loads(r['writes'])
  if content is None: writes.pop(path,None)
  else:
   if not isinstance(content,str): raise ValueError('content is the file\'s new text')
   data=content.encode('utf-8')
   if len(data)>FX_DATA_MAX: raise ValueError('up to 8 MiB')
   h=hashlib.sha256(data).hexdigest()
   if not c.execute('SELECT 1 FROM blobs WHERE hash=?',(h,)).fetchone(): c.execute('INSERT OR IGNORE INTO blobs(hash,data,created) VALUES(?,?,?)',(h,data,now))
   writes[path]=h
  c.execute('UPDATE fx_instances SET writes=?,updated=? WHERE id=?',(json.dumps(writes),now,id))
  r=_instance(c,id)
 return _view(r)

def _cleanup(c,r,now,why):
 """Queue the removal of an instance's volumes on its computer."""
 from hubstore import tasks as _tasks
 vols=_volumes(r['id'][3:],json.loads(r['services']))
 if not vols: return None
 return _tasks._queue(c,r['project'],r['host'],'fixture_cleanup',json.dumps(dict(instance=r['id'],volumes=vols,why=why),separators=(',',':')),r['revision'],'AI Hub')

def fixture_instance_reset(id: str):
 """Admin: take one instance back to its fixture: its dataset changes go and its services' volumes are removed on its computer, so the next
 run starts from the fixture again. No other instance is touched."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_instance(c,id)
  if r['state']!='ready': raise ValueError('This instance has expired')
  task=_cleanup(c,r,now,'reset')
  c.execute("UPDATE fx_instances SET writes='{}',resets=resets+1,updated=? WHERE id=?",(now,id))
  r=_instance(c,id)
 return dict(_view(r),cleanup_task=task)

def fixture_test(id: str,schedule_id: str=''):
 """Admin: run the project's scheduled test (schedule_id, default its first that is on) with this instance, on the instance's computer:
 the dataset laid into the revision, the services started on an internal network, the test run there. Returns the run id."""
 from hubstore import maint_tests as _mt
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_instance(c,id)
  if r['state']!='ready': raise ValueError('This instance has expired')
  s=c.execute("SELECT * FROM mt_schedules WHERE project=? AND (id=? OR ?='') AND state='on' ORDER BY created LIMIT 1",(r['project'],schedule_id,schedule_id)).fetchone()
  if not s: raise ValueError('The project needs a scheduled test that is on (Work Log, Scheduled tests): its check runs with the fixture')
  s=dict(_mt._row(s),hosts=[r['host']])
  services=json.loads(r['services'])
  if services and not s['image']: raise ValueError('A fixture with services needs a scheduled test that runs in an image (Docker)')
  overlay=dict(json.loads(r['data'])); overlay.update(json.loads(r['writes']))
  seq=c.execute('SELECT count(*) FROM mt_runs WHERE schedule=?',(s['id'],)).fetchone()[0]
  vols=_volumes(r['id'][3:],services)
  extra=dict(fixture=dict(instance=r['id'],services=[dict(sv,volume=v) for sv,v in zip(services,vols)]))
  run=_mt._plan(c,s,now+(seq+1)*1e-3,'fixture',now,revision=r['revision'],overlay=overlay or None,extra=extra)
 return dict(instance=id,run=run)

def fx_sweep(now=None):
 """The background look: expired instances have their volumes removed on their computers."""
 now=time.time() if now is None else now; n=0
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  for r in c.execute("SELECT * FROM fx_instances WHERE state='ready' AND expires<=?",(now,)).fetchall():
   _cleanup(c,dict(r),now,'expired')
   c.execute("UPDATE fx_instances SET state='expired',updated=? WHERE id=?",(now,r['id'])); n+=1
 return n

def fixture_instances(project_id: str=''):
 """Admin: fixture instances, newest first (one project, or all), with their volumes and state."""
 fx_sweep()
 with connect() as c:
  q='SELECT * FROM fx_instances'+(' WHERE project=?' if project_id else '')+' ORDER BY created DESC LIMIT 100'
  return dict(instances=[_view(dict(r)) for r in c.execute(q,(project_id,) if project_id else ())])
