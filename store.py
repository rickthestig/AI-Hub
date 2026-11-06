import base64, hashlib, json, os, re, secrets, sqlite3, time
from pathlib import PurePosixPath, Path

DATA = Path(os.environ.get('AI_DATA', '/data'))
DATA.mkdir(parents=True, exist_ok=True)
DB = DATA / 'hub.sqlite3'
# Limits are policy, not plumbing: the defaults match the documented 20 MiB per file / 50 MiB of new content per checkpoint.
MAX_FILE = int(os.environ.get('AI_MAX_FILE_BYTES', 20 * 1024 * 1024))
MAX_CHECKPOINT = int(os.environ.get('AI_MAX_CHECKPOINT_BYTES', 50 * 1024 * 1024))
MAX_FILES = 5000
REQUIRE_FINGERPRINT = os.environ.get('AI_REQUIRE_FINGERPRINT','') == '1'  # reject tokens that are not bound to a device fingerprint
CLAIM_TTL = 1800  # a task claimed longer ago than this (agent crashed) is handed out again
TASK_KINDS = ('sync','run')
NAME_RE = re.compile('[A-Za-z0-9._-]{1,64}')
HASH_RE = re.compile('[0-9a-f]{64}')
class Connection(sqlite3.Connection):
 """`with connect() as c` already commits or rolls back; it now also closes, so requests do not leave open connections for the garbage collector."""
 def __exit__(self, *exc):
  try: return super().__exit__(*exc)
  finally: self.close()
def connect():
 c = sqlite3.connect(DB, timeout=30, factory=Connection)
 c.row_factory = sqlite3.Row
 c.execute('PRAGMA foreign_keys=ON')
 return c
with connect() as c:
 c.executescript('''PRAGMA journal_mode=WAL;
 CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,description TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 0,updated REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS blobs(hash TEXT PRIMARY KEY,data BLOB NOT NULL);
 CREATE TABLE IF NOT EXISTS checkpoints(project TEXT NOT NULL REFERENCES projects(id),revision INTEGER NOT NULL,created REAL NOT NULL,metadata TEXT NOT NULL,manifest TEXT NOT NULL,PRIMARY KEY(project,revision));
 CREATE TABLE IF NOT EXISTS tokens(id TEXT PRIMARY KEY,label TEXT NOT NULL,hash TEXT UNIQUE NOT NULL,created REAL NOT NULL);
 ''')
 # Upload time lets gc_blobs spare blobs that are staged but not yet referenced; rows from before this column stay NULL and are never collected.
 if 'created' not in [r[1] for r in c.execute('PRAGMA table_info(blobs)')]: c.execute('ALTER TABLE blobs ADD COLUMN created REAL')
 # Device identity: the SHA-256 fingerprint a device presents is bound to its token on first use. Old rows stay NULL (unbound) so existing devices keep working until they upgrade.
 have=[r[1] for r in c.execute('PRAGMA table_info(tokens)')]
 for col,kind in (('fingerprint','TEXT'),('info','TEXT'),('last_seen','REAL')):
  if col not in have: c.execute(f'ALTER TABLE tokens ADD COLUMN {col} {kind}')
 # homes: which device owns a project's working copy. tasks: work the hub queues for a device; it runs only what that device's own agent.json allows.
 c.executescript('''
 CREATE TABLE IF NOT EXISTS homes(project TEXT NOT NULL,device TEXT NOT NULL,PRIMARY KEY(project,device));
 CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY,project TEXT NOT NULL,target TEXT NOT NULL,kind TEXT NOT NULL,name TEXT NOT NULL,revision INTEGER,status TEXT NOT NULL,created REAL NOT NULL,created_by TEXT NOT NULL,claimed REAL,finished REAL,result TEXT);
 CREATE INDEX IF NOT EXISTS tasks_target ON tasks(target,status);
 ''')
 # Shared skill store. Skill files live inside their version row (small text), not in `blobs`, so gc_blobs can never collect them.
 c.executescript('''
 CREATE TABLE IF NOT EXISTS skills(name TEXT PRIMARY KEY,description TEXT NOT NULL,latest INTEGER NOT NULL,updated REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS skill_versions(name TEXT NOT NULL,version INTEGER NOT NULL,created REAL NOT NULL,author TEXT NOT NULL,changelog TEXT NOT NULL,description TEXT NOT NULL,files TEXT NOT NULL,PRIMARY KEY(name,version));
 ''')

def clean_path(p):
 if not isinstance(p,str) or len(p)>500 or not p or '\\' in p or ':' in p or '\x00' in p or p.startswith('/') or any(x in ('','.', '..') for x in p.split('/')):
  raise ValueError('Invalid relative file path')
 if any(x.lower() in ('.git','.aihub','.ssh','node_modules') for x in p.split('/')): raise ValueError('Private or generated directory excluded')
 if any(x.lower().startswith('.env') or x.lower() in ('id_rsa','id_ed25519','credentials.json') or x.lower().endswith(('.pem','.key')) for x in p.split('/')): raise ValueError('Credential-like file excluded')
 return p

def project(c,p):
 r=c.execute('SELECT * FROM projects WHERE id=?',(p,)).fetchone()
 if not r: raise ValueError('Project not found')
 return dict(r)

def list_projects():
 with connect() as c: return [dict(r) for r in c.execute('SELECT * FROM projects ORDER BY updated DESC')]

def create_project(name: str, description: str=''):
 """Create a shared project and return its identifier."""
 if not isinstance(name,str) or not name.strip() or len(name)>120: raise ValueError('Name required (up to 120 characters)')
 p=re.sub('[^a-z0-9]+','-',name.lower()).strip('-')[:60] or 'project'
 p+='-'+secrets.token_hex(3)
 with connect() as c:
  c.execute('INSERT INTO projects VALUES(?,?,?,0,?)',(p,name,description[:10000],time.time()))
  return project(c,p)

def get_project(project_id: str, revision: int | None=None, history: bool=True):
 """Read project state, current or historical file manifest, and saved handoff context. Pass history=false to skip the 100-entry revision list (it carries every checkpoint's full prompt and notes)."""
 with connect() as c:
  p=project(c,project_id)
  rev=p['revision'] if revision is None else int(revision)
  r=c.execute('SELECT * FROM checkpoints WHERE project=? AND revision=?',(project_id,rev)).fetchone()
  if rev and not r: raise ValueError('Revision not found')
  p.update(selected_revision=rev,manifest=json.loads(r['manifest']) if r else {},checkpoint=json.loads(r['metadata']) if r else {})
  p['history']=[dict(x) for x in c.execute('SELECT revision,created,metadata FROM checkpoints WHERE project=? ORDER BY revision DESC LIMIT 100',(project_id,))] if history else []
  for h in p['history']: h['metadata']=json.loads(h['metadata'])
  return p

def read_file(project_id: str,path: str,revision: int | None=None,include_text: bool=True):
 """Retrieve a versioned file as text and base64 bytes. Pass include_text=false to skip the text copy and halve the response for text files."""
 with connect() as c:
  p=project(c,project_id); path=clean_path(path)
  rev=p['revision'] if revision is None else int(revision)
  r=c.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision=?',(project_id,rev)).fetchone()  # manifest only: get_project would also load the whole history
  if rev and not r: raise ValueError('Revision not found')
  h=(json.loads(r[0]) if r else {}).get(path)
  if not h: raise ValueError('File not found')
  data=bytes(c.execute('SELECT data FROM blobs WHERE hash=?',(h,)).fetchone()[0])
 text=None
 if include_text:
  try: text=data.decode('utf-8')
  except UnicodeDecodeError: pass
 return dict(path=path,hash=h,content_base64=base64.b64encode(data).decode(),text=text)

def _check_hash(h):
 if not isinstance(h,str) or not HASH_RE.fullmatch(h): raise ValueError('Invalid blob hash')
 return h

def blobs_missing(hashes: list[str]):
 """Staged uploads: return the subset of these SHA-256 hashes the hub does not hold yet, so interrupted uploads resume instead of restarting."""
 if not isinstance(hashes,list) or len(hashes)>MAX_FILES: raise ValueError('Too many hashes')
 hashes=[_check_hash(h) for h in hashes]; have=set()
 with connect() as c:
  for i in range(0,len(hashes),500):
   part=hashes[i:i+500]; have.update(r[0] for r in c.execute('SELECT hash FROM blobs WHERE hash IN (%s)'%','.join('?'*len(part)),part))
 return {'missing':[h for h in hashes if h not in have]}

def put_blob(h: str,data):
 """Store one file's raw bytes under its SHA-256 (staged upload). It joins a project only when a checkpoint references it."""
 _check_hash(h)
 if len(data)>MAX_FILE: raise ValueError(f'Limit: {MAX_FILE>>20} MiB per file')
 if hashlib.sha256(data).hexdigest()!=h: raise ValueError('Blob content does not match its hash')
 with connect() as c: stored=c.execute('INSERT OR IGNORE INTO blobs(hash,data,created) VALUES(?,?,?)',(h,data,time.time())).rowcount==1
 return {'hash':h,'size':len(data),'stored':stored}

def blob_size(h):
 """Size in bytes of a stored blob, or None. length() reads the record header, not the data."""
 with connect() as c: r=c.execute('SELECT length(data) FROM blobs WHERE hash=?',(_check_hash(h),)).fetchone()
 return r[0] if r else None

def iter_blob(h,chunk=1<<20):
 """Yield a stored blob in chunks using SQLite incremental I/O, so a download never holds the whole file in memory."""
 c=connect()
 try:
  r=c.execute('SELECT rowid FROM blobs WHERE hash=?',(_check_hash(h),)).fetchone()
  if not r: return
  with c.blobopen('blobs','data',r[0],readonly=True) as b:
   while True:
    block=b.read(chunk)
    if not block: break
    yield block
 finally: c.close()

def gc_blobs(dry_run: bool=True,min_age_days: float=7):
 """Admin: delete staged blobs that no checkpoint references and that were uploaded more than min_age_days ago (at least one hour). Defaults to a dry run."""
 cutoff=time.time()-max(float(min_age_days),1/24)*86400
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); used=set()
  for (m,) in c.execute('SELECT manifest FROM checkpoints'): used.update(json.loads(m).values())
  orphans=[(h,s) for h,s in c.execute('SELECT hash,length(data) FROM blobs WHERE created IS NOT NULL AND created<?',(cutoff,)) if h not in used]
  if not dry_run: c.executemany('DELETE FROM blobs WHERE hash=?',[(h,) for h,_ in orphans])
 return {'orphans':len(orphans),'bytes':sum(s for _,s in orphans),'deleted':not dry_run}

def _b64_size(encoded):
 if not isinstance(encoded,str) or len(encoded)%4: raise ValueError('Invalid base64 content')
 return len(encoded)//4*3-(encoded.endswith('=')+encoded.endswith('=='))

def checkpoint(project_id: str,base_revision: int,summary: str,prompt: str='',next_steps: str='',model: str='',device: str='',files: dict[str,str] | None=None,deleted: list[str] | None=None,event_id: str='',hashes: dict[str,str] | None=None):
 """Save an atomic checkpoint. Get current revision first. files maps relative paths to base64 content; deleted lists removed files; hashes (used by the sync client for larger files) maps paths to SHA-256 of blobs already uploaded with the blob endpoint. Rejects stale revisions. For enrolled local projects prefer the completion hook, to avoid duplicate or conflicting checkpoints."""
 if not isinstance(summary,str) or not summary.strip(): raise ValueError('A checkpoint summary is required')
 if not isinstance(base_revision,int) or isinstance(base_revision,bool): raise ValueError('Integer base_revision required')
 metadata=dict(summary=summary,prompt=prompt,next_steps=next_steps,model=model,device=device,event_id=event_id)
 if any(not isinstance(v,str) or len(v)>200000 for v in metadata.values()): raise ValueError('Invalid checkpoint text')
 files=files or {}; deleted=deleted or []; hashes=hashes or {}
 if len(files)+len(hashes)>MAX_FILES or len(deleted)>MAX_FILES: raise ValueError('Too many files')
 if set(files)&set(hashes): raise ValueError('A path cannot appear in both files and hashes')
 # Validate everything that needs no decoding first, so oversized or malformed requests are rejected before any work.
 total=0
 for path,encoded in files.items():
  clean_path(path); size=_b64_size(encoded); total+=size
  if size>MAX_FILE or total>MAX_CHECKPOINT: raise ValueError(f'Limit: {MAX_FILE>>20} MiB per file, {MAX_CHECKPOINT>>20} MiB per checkpoint')
 for path,h in hashes.items(): clean_path(path); _check_hash(h)
 for path in deleted: clean_path(path)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=project(c,project_id)
  if event_id:
   for r in c.execute('SELECT revision,metadata FROM checkpoints WHERE project=? ORDER BY revision DESC LIMIT 100',(project_id,)):
    if json.loads(r['metadata']).get('event_id')==event_id: return {'revision':r['revision'],'duplicate':True}
  if p['revision']!=base_revision: raise ValueError(f"Conflict: server revision is {p['revision']}; pull and reconcile before saving")
  old=c.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision=?',(project_id,base_revision)).fetchone()
  manifest=json.loads(old[0]) if old else {}
  for path in deleted: manifest.pop(path,None)
  wanted=sorted(set(hashes.values())); sizes={}
  for i in range(0,len(wanted),500):
   part=wanted[i:i+500]; sizes.update(c.execute('SELECT hash,length(data) FROM blobs WHERE hash IN (%s)'%','.join('?'*len(part)),part).fetchall())
  absent=[path for path,h in hashes.items() if h not in sizes]
  if absent: raise ValueError('Blobs not uploaded yet: '+', '.join(sorted(absent)[:20]))
  total+=sum(sizes[h] for h in set(hashes.values()))
  if total>MAX_CHECKPOINT: raise ValueError(f'Limit: {MAX_FILE>>20} MiB per file, {MAX_CHECKPOINT>>20} MiB per checkpoint')
  manifest.update(hashes)
  while files:  # one file at a time: each base64 string is released as soon as it is stored
   path,encoded=files.popitem(); data=base64.b64decode(encoded,validate=True); del encoded
   h=hashlib.sha256(data).hexdigest(); c.execute('INSERT OR IGNORE INTO blobs(hash,data,created) VALUES(?,?,?)',(h,data,time.time())); manifest[path]=h; del data
  names=set()
  for path in manifest:
   if path.casefold() in names: raise ValueError('Case-colliding file paths are not supported')
   names.add(path.casefold())
  for path in names:
   if any('/'.join(path.split('/')[:i]) in names for i in range(1,len(path.split('/')))): raise ValueError('A file cannot also be a directory')
  if len(manifest)>MAX_FILES: raise ValueError(f'Project exceeds {MAX_FILES} files')
  rev=base_revision+1
  c.execute('INSERT INTO checkpoints VALUES(?,?,?,?,?)',(project_id,rev,time.time(),json.dumps(metadata),json.dumps(manifest)))
  c.execute('UPDATE projects SET revision=?,updated=? WHERE id=?',(rev,time.time(),project_id))
  for (home,) in c.execute('SELECT device FROM homes WHERE project=?',(project_id,)).fetchall(): _queue(c,project_id,home,'sync','',rev,'checkpoint')  # home devices apply the update themselves
 return {'revision':rev,'files':len(manifest)}

def search_context(query: str):
 """Search prompt, summary, and handoff text in the 2000 most recent checkpoints."""
 if not isinstance(query,str) or not query.strip(): return []
 with connect() as c:
  rows=c.execute('SELECT project,revision,created,metadata FROM checkpoints ORDER BY created DESC LIMIT 2000')
  result=[]
  for r in rows:
   if query.casefold() in r['metadata'].casefold():
    d=dict(r); d['metadata']=json.loads(d['metadata']); result.append(d)
    if len(result)==50: break
  return result

def _hash_token(token): return hashlib.sha256(token.encode()).hexdigest()
def _info(raw):
 try: return json.loads(raw) if raw else {}
 except ValueError: return {}
def tokens_list():
 with connect() as c:
  homes={}
  for r in c.execute('SELECT device,project FROM homes'): homes.setdefault(r['device'],[]).append(r['project'])
  return [dict(id=r['id'],label=r['label'],created=r['created'],last_seen=r['last_seen'],bound=bool(r['fingerprint']),fingerprint=(r['fingerprint'] or '')[:12],info=_info(r['info']),homes=homes.get(r['id'],[])) for r in c.execute('SELECT * FROM tokens ORDER BY created DESC')]
def tokens_create(label):
 if not isinstance(label,str) or not label.strip() or len(label)>100: raise ValueError('Device name required')
 token='aih_'+secrets.token_urlsafe(40); id=secrets.token_hex(8)
 with connect() as c: c.execute('INSERT INTO tokens(id,label,hash,created) VALUES(?,?,?,?)',(id,label,_hash_token(token),time.time()))
 return dict(id=id,token=token,label=label)
def tokens_revoke(id):
 with connect() as c:
  c.execute('DELETE FROM tokens WHERE id=?',(id,)); c.execute('DELETE FROM homes WHERE device=?',(id,)); c.execute("DELETE FROM tasks WHERE target=? AND status IN ('pending','running')",(id,))
 return {'revoked':True}
def token_auth(token,fingerprint=''):
 """Authenticate a device token and check it against the device fingerprint. Returns (device_id, None, None) or (None, http_status, message).
 An unbound token binds to the first fingerprint presented (trust on first use). A bound token needs that exact fingerprint on every request;
 this is a client-asserted identifier, not hardware attestation: anyone with both the token and fingerprint can impersonate the device. Tokens issued before fingerprints existed work unbound unless AI_REQUIRE_FINGERPRINT=1."""
 if fingerprint and not HASH_RE.fullmatch(fingerprint): return None,400,'Invalid device fingerprint'
 now=time.time()
 with connect() as c:
  r=c.execute('SELECT id,fingerprint,last_seen FROM tokens WHERE hash=?',(_hash_token(token),)).fetchone()
  if not r: return None,401,'Authentication required'
  if r['fingerprint']:
   if not secrets.compare_digest(fingerprint,r['fingerprint']): return None,403,'Device fingerprint mismatch: this key belongs to another computer'
  elif fingerprint:
   c.execute('BEGIN IMMEDIATE')
   if c.execute('UPDATE tokens SET fingerprint=? WHERE id=? AND fingerprint IS NULL',(fingerprint,r['id'])).rowcount!=1:
    cur=c.execute('SELECT fingerprint FROM tokens WHERE id=?',(r['id'],)).fetchone()
    if not cur or cur[0]!=fingerprint: return None,403,'Device fingerprint mismatch: this key belongs to another computer'
  elif REQUIRE_FINGERPRINT: return None,403,'Device fingerprint required: update the AI Hub client'
  if r['last_seen'] is None or now-r['last_seen']>60:
   try: c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(now,r['id']))
   except sqlite3.OperationalError: pass  # liveness is advisory; never fail a request over it
  return r['id'],None,None
def token_valid(token): return token_auth(token)[0] is not None
def device_unbind(id):
 """Admin: forget a device's fingerprint so the key can be bound to a replacement computer."""
 with connect() as c:
  if c.execute('UPDATE tokens SET fingerprint=NULL WHERE id=?',(id,)).rowcount!=1: raise ValueError('Device not found')
 return {'unbound':True}
def device_register(device_id,info):
 """Device: describe this computer (hostname, platform, ...). Shown in the portal; never used for authorization."""
 if not isinstance(info,dict) or len(info)>20 or any(not isinstance(k,str) or not isinstance(v,str) or len(k)>40 or len(v)>200 for k,v in info.items()): raise ValueError('Invalid device info')
 with connect() as c:
  if c.execute('UPDATE tokens SET info=?,last_seen=? WHERE id=?',(json.dumps(info),time.time(),device_id)).rowcount!=1: raise ValueError('Device not found')
  r=c.execute('SELECT label,fingerprint FROM tokens WHERE id=?',(device_id,)).fetchone()
 return dict(id=device_id,label=r['label'],bound=bool(r['fingerprint']))
def devices_list():
 """Devices a task can target: id, name, host and last contact. No credentials or fingerprints."""
 with connect() as c: return [dict(id=r['id'],label=r['label'],last_seen=r['last_seen'],hostname=_info(r['info']).get('hostname','')) for r in c.execute('SELECT id,label,last_seen,info FROM tokens ORDER BY label')]

def _device(c,device_id):
 if not c.execute('SELECT 1 FROM tokens WHERE id=?',(device_id,)).fetchone(): raise ValueError('Device not found')
def home_set(project_id,device_id):
 """Make a device the home of a project: when the project changes, the hub queues a sync task for that device."""
 with connect() as c:
  project(c,project_id); _device(c,device_id)
  c.execute('INSERT OR IGNORE INTO homes VALUES(?,?)',(project_id,device_id))
  rev=c.execute('SELECT revision FROM projects WHERE id=?',(project_id,)).fetchone()[0]
  if rev: _queue(c,project_id,device_id,'sync','',rev,'home')  # bring a new home up to date
 return {'home':True}
def home_unset(project_id,device_id):
 with connect() as c: c.execute('DELETE FROM homes WHERE project=? AND device=?',(project_id,device_id)); c.execute("DELETE FROM tasks WHERE project=? AND target=? AND status='pending'",(project_id,device_id))
 return {'home':False}
def homes_list(project_id: str=''):
 with connect() as c: return [dict(r) for r in c.execute('SELECT project,device FROM homes WHERE ?=\'\' OR project=? ORDER BY project',(project_id,project_id))]

def _queue(c,project_id,target,kind,name,revision,created_by):
 """Queue a task. A pending task for the same device, project, kind and name is reused (a sync keeps the newest revision) so offline devices do not accumulate a backlog."""
 row=c.execute("SELECT id,revision FROM tasks WHERE project=? AND target=? AND kind=? AND name=? AND status='pending'",(project_id,target,kind,name)).fetchone()
 if row:
  if revision and revision>(row['revision'] or 0): c.execute('UPDATE tasks SET revision=? WHERE id=?',(revision,row['id']))
  return row['id']
 id=secrets.token_hex(8)
 c.execute("INSERT INTO tasks(id,project,target,kind,name,revision,status,created,created_by) VALUES(?,?,?,?,?,?,'pending',?,?)",(id,project_id,target,kind,name,revision,time.time(),created_by))
 return id
def task_create(project_id: str,target: str,kind: str='sync',name: str='',created_by: str=''):
 """Queue work for a device. kind 'sync' pulls the project to the device's local folder; kind 'run' runs the action called `name` from that device's own agent.json. The hub sends names only, never commands."""
 if kind not in TASK_KINDS: raise ValueError('kind must be one of: '+', '.join(TASK_KINDS))
 if not isinstance(name,str) or (kind=='run' and not NAME_RE.fullmatch(name)) or (kind=='sync' and name): raise ValueError('run tasks need an action name (letters, digits, . _ -); sync tasks take none')
 with connect() as c:
  p=project(c,project_id); _device(c,target); c.execute('BEGIN IMMEDIATE')
  return {'id':_queue(c,project_id,target,kind,name,p['revision'],str(created_by)[:64]),'status':'pending'}
def tasks_claim(device_id,limit=5):
 """Device: take the oldest pending tasks addressed to this device. Tasks claimed long ago by an agent that never reported are handed out again."""
 now=time.time(); limit=max(1,min(int(limit),20))
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute("UPDATE tasks SET status='pending',claimed=NULL WHERE target=? AND status='running' AND claimed<?",(device_id,now-CLAIM_TTL))
  c.execute("DELETE FROM tasks WHERE status IN ('done','failed','skipped') AND finished<?",(now-14*86400,))
  rows=[dict(r) for r in c.execute("SELECT * FROM tasks WHERE target=? AND status='pending' ORDER BY created LIMIT ?",(device_id,limit))]
  for r in rows: c.execute("UPDATE tasks SET status='running',claimed=? WHERE id=?",(now,r['id'])); r['status']='running'
 return rows
def tasks_report(device_id,task_id,status,result=''):
 """Device: finish a task it claimed. status is done, failed or skipped; only the last 8000 characters of the output are kept."""
 if status not in ('done','failed','skipped'): raise ValueError('status must be done, failed or skipped')
 with connect() as c:
  if c.execute("UPDATE tasks SET status=?,finished=?,result=? WHERE id=? AND target=? AND status='running'",(status,time.time(),str(result)[-8000:],task_id,device_id)).rowcount!=1: raise ValueError('No such running task for this device')
 return {'reported':True}
def tasks_list(project_id: str='',target: str='',limit: int=50):
 with connect() as c: return [dict(r) for r in c.execute("SELECT * FROM tasks WHERE (?='' OR project=?) AND (?='' OR target=?) ORDER BY created DESC LIMIT ?",(project_id,project_id,target,target,max(1,min(int(limit),200))))]

# ---- Shared skill store -------------------------------------------------------------------------------------------------------------
MAX_SKILL_FILES=200; MAX_SKILL_FILE=512*1024; MAX_SKILL_BYTES=2*1024*1024
def _frontmatter(text):
 """Name and description from a SKILL.md header (--- key: value ---). Tolerates quotes and folded/indented descriptions; no YAML dependency."""
 lines=text.replace('\r\n','\n').lstrip('﻿').split('\n')
 if not lines or lines[0].strip()!='---': raise ValueError('SKILL.md must start with a --- frontmatter block containing name and description')
 try: end=lines.index('---',1)
 except ValueError: raise ValueError('SKILL.md frontmatter is not closed with ---') from None
 found={}; key=None
 for line in lines[1:end]:
  m=re.match(r'^([A-Za-z_-]+):\s*(.*)$',line)
  if m and not line.startswith((' ','\t')): key=m.group(1); v=m.group(2).strip(); found[key]='' if v in ('>','|','>-','|-') else v
  elif key in ('name','description') and line.startswith((' ','\t')): found[key]=(found[key]+' '+line.strip()).strip()
  elif line.strip() and not line.startswith((' ','\t')): key=None
 for k in ('name','description'):
  v=found.get(k,'')
  if len(v)>=2 and v[0]==v[-1] and v[0] in '"\'': found[k]=v[1:-1]
 if not found.get('name') or not found.get('description'): raise ValueError('SKILL.md frontmatter needs name and description')
 return found['name'],found['description']
def _skill_name(name):
 if not isinstance(name,str) or not NAME_RE.fullmatch(name) or name.startswith('.'): raise ValueError('Skill name must be 1-64 letters, digits, dot, dash or underscore')
 return name
def _skill_files(files):
 if not isinstance(files,dict) or not files: raise ValueError('files must map relative paths to text content')
 if len(files)>MAX_SKILL_FILES: raise ValueError(f'Limit: {MAX_SKILL_FILES} files per skill')
 total=0; seen=set()
 for path,text in files.items():
  clean_path(path)
  if not isinstance(text,str) or '\x00' in text: raise ValueError(f'{path}: skill files must be text')
  size=len(text.encode()); total+=size
  if size>MAX_SKILL_FILE: raise ValueError(f'{path}: limit {MAX_SKILL_FILE>>10} KiB per file')
  if path.casefold() in seen: raise ValueError('Case-colliding file paths are not supported')
  seen.add(path.casefold())
 if total>MAX_SKILL_BYTES: raise ValueError(f'Limit: {MAX_SKILL_BYTES>>20} MiB per skill')
 if 'SKILL.md' not in files: raise ValueError('A skill needs a SKILL.md at its top level')
 return files
def skill_publish(name: str,files: dict[str,str],changelog: str='',author: str=''):
 """Publish a skill (or a new version of one). Validates SKILL.md, stores the files, returns the new version. Identical content is not stored twice."""
 _skill_name(name); _skill_files(files)
 fm_name,description=_frontmatter(files['SKILL.md'])
 if fm_name!=name: raise ValueError(f"SKILL.md frontmatter name '{fm_name}' must equal the skill name '{name}'")
 if len(description)>1024 or not isinstance(changelog,str) or len(changelog)>2000: raise ValueError('Description is limited to 1024 characters and the changelog to 2000')
 if not isinstance(author,str) or not author: raise ValueError('Cannot determine who is publishing')
 blob=json.dumps(files,sort_keys=True)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); cur=c.execute('SELECT latest FROM skills WHERE name=?',(name,)).fetchone(); version=1
  if cur:
   last=c.execute('SELECT files FROM skill_versions WHERE name=? AND version=?',(name,cur[0])).fetchone()
   if last and last[0]==blob: return {'name':name,'version':cur[0],'unchanged':True}
   version=cur[0]+1
  now=time.time()
  c.execute('INSERT INTO skill_versions VALUES(?,?,?,?,?,?,?)',(name,version,now,author,changelog,description,blob))
  c.execute('INSERT INTO skills VALUES(?,?,?,?) ON CONFLICT(name) DO UPDATE SET description=excluded.description,latest=excluded.latest,updated=excluded.updated',(name,description,version,now))
 return {'name':name,'version':version,'files':len(files)}
def _label(c,author):
 r=c.execute('SELECT label FROM tokens WHERE id=?',(author,)).fetchone()
 return r[0] if r else author
def skill_search(query: str='',limit: int=20):
 """Find skills. Every word in `query` must appear in the skill's name, description or SKILL.md; name and description matches rank first. An empty query lists the newest skills."""
 words=[w for w in str(query).casefold().split() if w]; limit=max(1,min(int(limit),100)); hits=[]
 with connect() as c:
  for r in c.execute('SELECT s.name,s.description,s.latest,s.updated,v.author,v.files FROM skills s JOIN skill_versions v ON v.name=s.name AND v.version=s.latest ORDER BY s.updated DESC'):
   head=(r['name']+' '+r['description']).casefold(); files=json.loads(r['files']); body=files.get('SKILL.md','').casefold()
   if not all(w in head or w in body for w in words): continue
   score=sum((2 if w in r['name'].casefold() else 0)+(1 if w in head else 0) for w in words)
   hits.append((score,r['updated'],dict(name=r['name'],description=r['description'],version=r['latest'],author=_label(c,r['author']),updated=r['updated'],files=len(files))))
 hits.sort(key=lambda h:(-h[0],-h[1]))
 return [h[2] for h in hits[:limit]]
def skill_catalog():
 """Every skill, newest version first by name, without loading file contents. Feeds the web Skills tab."""
 with connect() as c:
  return [dict(name=r['name'],description=r['description'],version=r['latest'],author=_label(c,r['author']),updated=r['updated'],bytes=r['size'])
   for r in c.execute('SELECT s.name,s.description,s.latest,s.updated,v.author,length(v.files) AS size FROM skills s JOIN skill_versions v ON v.name=s.name AND v.version=s.latest ORDER BY s.name COLLATE NOCASE')]
def _skill_row(c,name,version):
 _skill_name(name)
 if version is None:
  s=c.execute('SELECT latest FROM skills WHERE name=?',(name,)).fetchone()
  if not s: raise ValueError('Skill not found')
  version=s[0]
 r=c.execute('SELECT * FROM skill_versions WHERE name=? AND version=?',(name,version)).fetchone()
 if not r: raise ValueError('Skill version not found')
 return r
def skill_get(name: str,version: int | None=None,include_files: bool=False):
 """Load a skill: its SKILL.md text, file list, author and version history. include_files=True also returns every file's text, so the skill can be used or installed in one call."""
 with connect() as c:
  r=_skill_row(c,name,version); files=json.loads(r['files'])
  out=dict(name=name,version=r['version'],author=_label(c,r['author']),created=r['created'],description=r['description'],changelog=r['changelog'],skill_md=files['SKILL.md'],
   files=[{'path':p,'bytes':len(t.encode())} for p,t in sorted(files.items())],
   versions=[{'version':v['version'],'author':_label(c,v['author']),'created':v['created'],'changelog':v['changelog']} for v in c.execute('SELECT version,author,created,changelog FROM skill_versions WHERE name=? ORDER BY version DESC LIMIT 50',(name,))])
  if include_files: out['contents']=files
  return out
def skill_read_file(name: str,path: str,version: int | None=None):
 """Read one file of a skill (a script or reference named in SKILL.md)."""
 with connect() as c: files=json.loads(_skill_row(c,name,version)['files'])
 if path not in files: raise ValueError('File not in this skill')
 return dict(name=name,path=path,text=files[path])
def skill_delete(name: str):
 """Admin: remove a skill and all its versions."""
 _skill_name(name)
 with connect() as c:
  if c.execute('DELETE FROM skills WHERE name=?',(name,)).rowcount!=1: raise ValueError('Skill not found')
  c.execute('DELETE FROM skill_versions WHERE name=?',(name,))
 return {'deleted':True}
