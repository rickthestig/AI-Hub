import base64, difflib, hashlib, json, os, re, secrets, shutil, sqlite3, time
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
 # New features live in their own tables: `projects` and `checkpoints` are written with positional INSERTs, so adding a column there would break the
 # previous release after a rollback. project_flags: archived projects. pruned: the one-line digest kept when an old checkpoint is pruned.
 # handoffs: "continue this on another computer" requests; they carry text only, the receiving computer decides what to run.
 c.executescript('''
 CREATE TABLE IF NOT EXISTS project_flags(project TEXT PRIMARY KEY,archived REAL);
 CREATE TABLE IF NOT EXISTS pruned(project TEXT NOT NULL,revision INTEGER NOT NULL,created REAL NOT NULL,summary TEXT NOT NULL,model TEXT NOT NULL,device TEXT NOT NULL,PRIMARY KEY(project,revision));
 CREATE TABLE IF NOT EXISTS handoffs(id TEXT PRIMARY KEY,project TEXT NOT NULL,revision INTEGER NOT NULL,from_device TEXT NOT NULL,to_device TEXT NOT NULL,note TEXT NOT NULL,agent TEXT NOT NULL,created REAL NOT NULL,status TEXT NOT NULL,claimed_by TEXT,claimed REAL);
 CREATE INDEX IF NOT EXISTS handoffs_status ON handoffs(status,to_device);
 ''')
STARTED=time.time()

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

def _cut(text,limit):
 text=text if isinstance(text,str) else ''
 return text if len(text)<=limit else text[:limit].rstrip()+'…'
def _brief(meta,limit=300):
 """The short form of a checkpoint's metadata used in lists: who, what, and the ids clients match on. Never the full prompt or notes."""
 out=dict(summary=_cut(meta.get('summary',''),limit),model=meta.get('model',''),device=meta.get('device',''),event_id=meta.get('event_id',''))
 for k in ('auth','restored_from'):
  if meta.get(k): out[k]=meta[k]
 return out
def list_projects():
 """Every project, newest first, in summary form: id, name, a short description, revision, whether it is archived, and one line about the latest checkpoint."""
 with connect() as c:
  out=[]
  for r in c.execute('SELECT p.*,f.archived AS flag,k.metadata AS meta FROM projects p LEFT JOIN project_flags f ON f.project=p.id LEFT JOIN checkpoints k ON k.project=p.id AND k.revision=p.revision ORDER BY p.updated DESC'):
   meta=json.loads(r['meta']) if r['meta'] else {}
   out.append(dict(id=r['id'],name=r['name'],description=_cut(r['description'],400),revision=r['revision'],updated=r['updated'],archived=bool(r['flag']),
    last=dict(summary=_cut(meta.get('summary',''),200),model=meta.get('model',''),device=meta.get('device',''))))
  return out

def create_project(name: str, description: str=''):
 """Create a shared project and return its identifier."""
 if not isinstance(name,str) or not name.strip() or len(name)>120: raise ValueError('Name required (up to 120 characters)')
 p=re.sub('[^a-z0-9]+','-',name.lower()).strip('-')[:60] or 'project'
 p+='-'+secrets.token_hex(3)
 with connect() as c:
  c.execute('INSERT INTO projects VALUES(?,?,?,0,?)',(p,name,description[:10000],time.time()))
  return project(c,p)

def get_project(project_id: str, revision: int | None=None, history: bool=True, history_limit: int=20, full_history: bool=False):
 """Read project state, the current (or a historical) file manifest, and the saved handoff context in `checkpoint`. `history` is a summary list: the newest
 history_limit revisions (default 20, up to 500) with a one-line summary, model and device each. Pass full_history=true for every checkpoint's complete prompt
 and notes (large), or history=false to skip the list. Revisions that were pruned appear with pruned=true and only their summary."""
 with connect() as c:
  p=project(c,project_id)
  rev=p['revision'] if revision is None else int(revision)
  r=c.execute('SELECT * FROM checkpoints WHERE project=? AND revision=?',(project_id,rev)).fetchone()
  if rev and not r:
   if c.execute('SELECT 1 FROM pruned WHERE project=? AND revision=?',(project_id,rev)).fetchone(): raise ValueError('Revision was pruned: only its summary is kept')
   raise ValueError('Revision not found')
  p.update(selected_revision=rev,manifest=json.loads(r['manifest']) if r else {},checkpoint=json.loads(r['metadata']) if r else {})
  p['archived']=bool(c.execute('SELECT archived FROM project_flags WHERE project=?',(project_id,)).fetchone())
  p['history_total']=c.execute('SELECT count(*) FROM checkpoints WHERE project=?',(project_id,)).fetchone()[0]
  p['pruned_total']=c.execute('SELECT count(*) FROM pruned WHERE project=?',(project_id,)).fetchone()[0]
  p['history']=[]
  if history:
   limit=max(1,min(int(history_limit),500))
   for x in c.execute('SELECT revision,created,metadata FROM checkpoints WHERE project=? ORDER BY revision DESC LIMIT ?',(project_id,limit)):
    meta=json.loads(x['metadata']); p['history'].append(dict(revision=x['revision'],created=x['created'],metadata=meta if full_history else _brief(meta)))
   for x in c.execute('SELECT * FROM pruned WHERE project=? ORDER BY revision DESC LIMIT ?',(project_id,limit-len(p['history']))):
    p['history'].append(dict(revision=x['revision'],created=x['created'],pruned=True,metadata=dict(summary=x['summary'],model=x['model'],device=x['device'],event_id='')))
  return p

def read_file(project_id: str,path: str,revision: int | None=None,include_text: bool=True,include_base64: bool=True):
 """Retrieve a versioned file as text and base64 bytes. For a text file pass include_base64=false to get only `text` (half the size);
 pass include_text=false to get only the bytes. A binary file always returns base64."""
 with connect() as c:
  p=project(c,project_id); path=clean_path(path)
  rev=p['revision'] if revision is None else int(revision)
  h=_manifest(c,project_id,rev).get(path)  # manifest only: get_project would also load the history; says so if the revision was pruned
  if not h: raise ValueError('File not found')
  data=bytes(c.execute('SELECT data FROM blobs WHERE hash=?',(h,)).fetchone()[0])
 text=None
 if include_text:
  try: text=data.decode('utf-8')
  except UnicodeDecodeError: pass
 out=dict(path=path,hash=h,size=len(data),text=text)
 if include_base64 or text is None: out['content_base64']=base64.b64encode(data).decode()
 return out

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

def checkpoint(project_id: str,base_revision: int,summary: str,prompt: str='',next_steps: str='',model: str='',device: str='',files: dict[str,str] | None=None,deleted: list[str] | None=None,event_id: str='',hashes: dict[str,str] | None=None,auth: str=''):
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
  rev=base_revision+1; _commit(c,project_id,rev,metadata,manifest,auth)
 return {'revision':rev,'files':len(manifest)}

def _commit(c,project_id,rev,metadata,manifest,auth=''):
 """Write one checkpoint row inside the caller's transaction. `auth` is the key that was authenticated (set by the server, never by the caller):
 its device name is recorded next to the free-text `device` the client reported, so history shows who really wrote a revision."""
 if auth:
  r=c.execute('SELECT label FROM tokens WHERE id=?',(auth,)).fetchone()
  metadata=dict(metadata,auth=r[0] if r else ('web' if auth=='web' else 'unknown key'))
 now=time.time()
 c.execute('INSERT INTO checkpoints VALUES(?,?,?,?,?)',(project_id,rev,now,json.dumps(metadata),json.dumps(manifest)))
 c.execute('UPDATE projects SET revision=?,updated=? WHERE id=?',(rev,now,project_id))
 for (home,) in c.execute('SELECT device FROM homes WHERE project=?',(project_id,)).fetchall(): _queue(c,project_id,home,'sync','',rev,'checkpoint')  # home devices apply the update themselves

def _manifest(c,project_id,revision):
 """The file manifest of one revision ({} for revision 0). Says so when the revision was pruned."""
 if not isinstance(revision,int) or isinstance(revision,bool) or revision<0: raise ValueError('Integer revision required')
 if revision==0: return {}
 r=c.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision=?',(project_id,revision)).fetchone()
 if r: return json.loads(r[0])
 if c.execute('SELECT 1 FROM pruned WHERE project=? AND revision=?',(project_id,revision)).fetchone(): raise ValueError(f'Revision {revision} was pruned: only its summary is kept')
 raise ValueError('Revision not found')

MAX_DIFF_FILE=512*1024; MAX_DIFF_TEXT=200000
def diff_revisions(project_id: str,a: int,b: int | None=None,path: str='',context: int=3):
 """Compare two revisions of a project (b defaults to the latest; a=0 is the empty project). Returns the paths added, removed and changed going from a to b.
 Pass `path` to also get a unified text diff of that one file."""
 with connect() as c:
  p=project(c,project_id); b=p['revision'] if b is None else b
  old=_manifest(c,project_id,a); new=_manifest(c,project_id,b)
  out=dict(project=project_id,a=a,b=b,added=sorted(set(new)-set(old)),removed=sorted(set(old)-set(new)),changed=sorted(n for n in set(old)&set(new) if old[n]!=new[n]))
  out['unchanged']=len(set(old)&set(new))-len(out['changed'])
  if path:
   path=clean_path(path)
   if path not in old and path not in new: raise ValueError('File is in neither revision')
   sides=[]
   for manifest in (old,new):
    h=manifest.get(path); text=''
    if h:
     size=c.execute('SELECT length(data) FROM blobs WHERE hash=?',(h,)).fetchone()[0]
     if size>MAX_DIFF_FILE: text=None
     else:
      try: text=bytes(c.execute('SELECT data FROM blobs WHERE hash=?',(h,)).fetchone()[0]).decode('utf-8')
      except UnicodeDecodeError: text=None
    sides.append(text)
   out['file']=dict(path=path,old_hash=old.get(path),new_hash=new.get(path))
   if None in sides: out['file']['binary']=True  # binary, or too large to diff as text
   else:
    lines=difflib.unified_diff(sides[0].splitlines(),sides[1].splitlines(),f'{path} (revision {a})',f'{path} (revision {b})',n=max(0,min(int(context),20)),lineterm='')
    text='\n'.join(lines); out['file']['truncated']=len(text)>MAX_DIFF_TEXT; out['file']['diff']=text[:MAX_DIFF_TEXT]
  return out

def restore_revision(project_id: str,revision: int,base_revision: int,summary: str='',model: str='',device: str='',auth: str=''):
 """Bring back the files of an earlier revision by saving them as a NEW checkpoint on top of the latest one. Nothing is deleted: the revisions in between
 stay in the history, so a restore can itself be undone. base_revision must be the current revision (get it first); a stale one is rejected as a conflict."""
 if not isinstance(base_revision,int) or isinstance(base_revision,bool): raise ValueError('Integer base_revision required')
 if any(not isinstance(v,str) or len(v)>200000 for v in (summary,model,device)): raise ValueError('Invalid checkpoint text')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=project(c,project_id)
  if p['revision']!=base_revision: raise ValueError(f"Conflict: server revision is {p['revision']}; pull and reconcile before saving")
  manifest=_manifest(c,project_id,revision)
  if revision==base_revision or manifest==_manifest(c,project_id,base_revision): return {'revision':base_revision,'unchanged':True,'files':len(manifest)}
  old=c.execute('SELECT metadata FROM checkpoints WHERE project=? AND revision=?',(project_id,revision)).fetchone()
  old=json.loads(old[0]) if old else {}
  metadata=dict(summary=summary.strip() or f'Restored the files of revision {revision}',prompt=old.get('prompt',''),next_steps=old.get('next_steps',''),model=model,device=device,event_id='',restored_from=revision)
  rev=base_revision+1; _commit(c,project_id,rev,metadata,manifest,auth)
 return {'revision':rev,'restored_from':revision,'files':len(manifest)}

def _unreferenced(c,hashes):
 """Of these blob hashes, the ones no remaining checkpoint in any project uses."""
 hashes=set(hashes)
 if hashes:
  for (m,) in c.execute('SELECT manifest FROM checkpoints'):
   hashes.difference_update(json.loads(m).values())
   if not hashes: break
 return hashes
def _drop_blobs(c,hashes,delete):
 total=0; hashes=sorted(hashes)
 for i in range(0,len(hashes),500):
  part=hashes[i:i+500]; marks=','.join('?'*len(part))
  total+=c.execute('SELECT coalesce(sum(length(data)),0) FROM blobs WHERE hash IN (%s)'%marks,part).fetchone()[0]
  if delete: c.execute('DELETE FROM blobs WHERE hash IN (%s)'%marks,part)
 return total

def checkpoints_prune(project_id: str,keep_last: int=30,keep_days: float=0,dry_run: bool=True):
 """Admin: thin out a project's old history. The newest keep_last revisions (at least 1, always including the current one) and anything saved in the last
 keep_days days are kept in full. Older revisions are reduced to a one-line digest (summary, model, device, date): their file lists and full notes are
 deleted, and so are stored files that no remaining revision of any project uses. Pruned revisions can no longer be opened, compared or restored.
 Defaults to a dry run that reports what would go."""
 keep_last=max(1,int(keep_last)); cutoff=time.time()-max(0.0,float(keep_days))*86400
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=project(c,project_id)
  rows=c.execute('SELECT revision,created,metadata,manifest FROM checkpoints WHERE project=? AND revision<=? AND revision<? AND created<? ORDER BY revision',(project_id,p['revision']-keep_last,p['revision'],cutoff)).fetchall()
  out=dict(project=project_id,revisions=len(rows),first=rows[0]['revision'] if rows else None,last=rows[-1]['revision'] if rows else None,pruned=False,bytes=0)
  if not rows: return out
  hashes=set()
  for r in rows: hashes.update(json.loads(r['manifest']).values())
  if dry_run:
   # What would remain: every checkpoint except these rows.
   gone={r['revision'] for r in rows}
   for proj,rev,m in c.execute('SELECT project,revision,manifest FROM checkpoints'):
    if proj==project_id and rev in gone: continue
    hashes.difference_update(json.loads(m).values())
   out['bytes']=_drop_blobs(c,hashes,False); return out
  for r in rows:
   meta=json.loads(r['metadata'])
   c.execute('INSERT OR REPLACE INTO pruned VALUES(?,?,?,?,?,?)',(project_id,r['revision'],r['created'],_cut(meta.get('summary',''),300),str(meta.get('model',''))[:200],str(meta.get('auth') or meta.get('device',''))[:200]))
  c.execute('DELETE FROM checkpoints WHERE project=? AND revision<=?',(project_id,rows[-1]['revision']))
  out['bytes']=_drop_blobs(c,_unreferenced(c,hashes),True); out['pruned']=True
  return out

def project_archive(project_id: str,archived: bool=True):
 """Admin: mark a project archived (hidden from the default portal view; everything is kept and it still syncs) or bring it back."""
 with connect() as c:
  project(c,project_id)
  if archived: c.execute('INSERT OR IGNORE INTO project_flags VALUES(?,?)',(project_id,time.time()))
  else: c.execute('DELETE FROM project_flags WHERE project=?',(project_id,))
 return {'archived':bool(archived)}

def project_delete(project_id: str,confirm: str=''):
 """Admin: permanently delete a project, its whole history and any stored files nothing else uses. `confirm` must repeat the project id."""
 if confirm!=project_id: raise ValueError('To delete a project, pass its id again as confirm')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); project(c,project_id); hashes=set()
  for (m,) in c.execute('SELECT manifest FROM checkpoints WHERE project=?',(project_id,)): hashes.update(json.loads(m).values())
  for table in ('checkpoints','pruned','project_flags','homes','tasks','handoffs'): c.execute(f'DELETE FROM {table} WHERE project=?',(project_id,))
  c.execute('DELETE FROM projects WHERE id=?',(project_id,))
  return {'deleted':True,'bytes':_drop_blobs(c,_unreferenced(c,hashes),True)}

def project_stats(project_id: str):
 """Size of a project: revisions kept and pruned, files and bytes in the latest revision, and bytes of all stored file versions its history uses."""
 with connect() as c:
  p=project(c,project_id); current=set(); every=set(); oldest=None; kept=0
  for rev,created,m in c.execute('SELECT revision,created,manifest FROM checkpoints WHERE project=? ORDER BY revision',(project_id,)):
   values=set(json.loads(m).values()); every|=values; kept+=1; oldest=created if oldest is None else oldest
   if rev==p['revision']: current=values
  return dict(project=project_id,revision=p['revision'],revisions=kept,pruned=c.execute('SELECT count(*) FROM pruned WHERE project=?',(project_id,)).fetchone()[0],
   files=len(_manifest(c,project_id,p['revision'])),bytes_current=_drop_blobs(c,current,False),bytes_history=_drop_blobs(c,every,False),oldest=oldest)

def health():
 """Cheap liveness check used by /healthz: can the database answer?"""
 with connect() as c: return c.execute('SELECT 1').fetchone()[0]==1
LOW_DISK=int(os.environ.get('AI_LOW_DISK_BYTES',2*1024**3))
def hub_status():
 """State of the hub itself: database size, free disk space, how much is stored, device and task activity, and any warnings."""
 size=sum(f.stat().st_size for f in (DB,DB.with_name(DB.name+'-wal')) if f.exists()); free=shutil.disk_usage(DATA).free; now=time.time()
 with connect() as c:
  one=lambda sql,*a: c.execute(sql,a).fetchone()[0]
  out=dict(db_bytes=size,free_bytes=free,uptime=round(now-STARTED),projects=one('SELECT count(*) FROM projects'),archived=one('SELECT count(*) FROM project_flags'),
   checkpoints=one('SELECT count(*) FROM checkpoints'),pruned=one('SELECT count(*) FROM pruned'),blobs=one('SELECT count(*) FROM blobs'),
   devices=one('SELECT count(*) FROM tokens'),devices_seen_24h=one('SELECT count(*) FROM tokens WHERE last_seen>?',now-86400),
   tasks_pending=one("SELECT count(*) FROM tasks WHERE status IN ('pending','running')"),tasks_failed_7d=one("SELECT count(*) FROM tasks WHERE status='failed' AND finished>?",now-7*86400),
   handoffs_pending=one("SELECT count(*) FROM handoffs WHERE status='pending'"),skills=one('SELECT count(*) FROM skills'))
 out['warnings']=[w for w in (f'Low disk space: {free>>20} MiB free' if free<LOW_DISK else '',
  f"{out['tasks_failed_7d']} device task(s) failed in the last 7 days" if out['tasks_failed_7d'] else '') if w]
 return out

def search_context(query: str,project_id: str='',limit: int=50):
 """Search the summary, prompt and handoff notes of saved checkpoints (the 2000 most recent, or of one project if project_id is given). Every word of
 the query must appear. Each hit has the project, revision, a one-line summary and a `snippet` of the matching text; open the revision with get_project for the rest."""
 words=[w for w in str(query).casefold().split() if w] if isinstance(query,str) else []
 if not words: return []
 limit=max(1,min(int(limit),200)); result=[]
 with connect() as c:
  for r in c.execute("SELECT project,revision,created,metadata FROM checkpoints WHERE (?='' OR project=?) ORDER BY created DESC LIMIT 2000",(project_id,project_id)):
   meta=json.loads(r['metadata'])
   text='\n'.join(str(meta.get(k,'')) for k in ('summary','prompt','next_steps','model','device','auth')); folded=text.casefold()
   if not all(w in folded for w in words): continue
   at=max(0,folded.find(words[0])-80) if len(folded)==len(text) else 0  # casefolding can change length; then start at the top
   result.append(dict(project=r['project'],revision=r['revision'],created=r['created'],metadata=_brief(meta),snippet=('…' if at else '')+_cut(' '.join(text[at:at+260].split()),240)))
   if len(result)==limit: break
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

# ---- Handoffs: continue a project on another computer ---------------------------------------------------------------------------------
def _handoff(c,r):
 d=dict(r); d['from_label']='Web portal' if d['from_device']=='web' else _label(c,d['from_device']); d['to_label']=_label(c,d['to_device']) if d['to_device'] else 'any device'
 d['claimed_label']=_label(c,d['claimed_by']) if d['claimed_by'] else ''
 name=c.execute('SELECT name FROM projects WHERE id=?',(d['project'],)).fetchone(); d['project_name']=name[0] if name else d['project']
 return d
def handoff_create(device_id,project_id,to='',note='',agent=''):
 """Device: ask for a project to be continued on another computer. `to` is a device id or name, or empty for whichever computer picks it up first.
 The request holds the project, its current revision, a note and an optional preferred agent name. It is data: the receiving computer's own
 `pickup` command decides what to open. A newer request for the same project replaces an unclaimed older one."""
 if not isinstance(note,str) or len(note)>4000: raise ValueError('The note is limited to 4000 characters')
 if not isinstance(agent,str) or (agent and not NAME_RE.fullmatch(agent)): raise ValueError('agent must be a short name such as codex')
 if not isinstance(to,str): raise ValueError('Invalid target device')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=project(c,project_id); target=''
  if not p['revision']: raise ValueError('Nothing to hand off: the project has no checkpoint yet')
  if to.strip():
   rows=c.execute('SELECT id FROM tokens WHERE id=? OR lower(label)=lower(?)',(to.strip(),to.strip())).fetchall()
   if len(rows)!=1: raise ValueError('No device with that id or name' if not rows else 'Several devices have that name: use the device id')
   target=rows[0][0]
   if target==device_id: raise ValueError('That is this computer')
  now=time.time(); id=secrets.token_hex(8)
  c.execute("UPDATE handoffs SET status='superseded' WHERE project=? AND status='pending'",(project_id,))
  c.execute("DELETE FROM handoffs WHERE status!='pending' AND created<?",(now-30*86400,))
  c.execute("INSERT INTO handoffs VALUES(?,?,?,?,?,?,?,?,'pending',NULL,NULL)",(id,project_id,p['revision'],device_id,target,note,agent,now))
  return _handoff(c,c.execute('SELECT * FROM handoffs WHERE id=?',(id,)).fetchone())
def handoffs_pending(device_id):
 """Device: handoffs waiting for this computer (addressed to it, or to any device), newest first. Its own requests are left out."""
 with connect() as c: return [_handoff(c,r) for r in c.execute("SELECT * FROM handoffs WHERE status='pending' AND to_device IN ('',?) AND from_device!=? ORDER BY created DESC",(device_id,device_id)).fetchall()]
def handoff_claim(device_id,handoff_id):
 """Device: take a pending handoff so no other computer picks it up as well."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if c.execute("UPDATE handoffs SET status='claimed',claimed_by=?,claimed=? WHERE id=? AND status='pending' AND to_device IN ('',?) AND from_device!=?",(device_id,time.time(),handoff_id,device_id,device_id)).rowcount!=1: raise ValueError('That handoff is no longer waiting for this computer')
  return _handoff(c,c.execute('SELECT * FROM handoffs WHERE id=?',(handoff_id,)).fetchone())
def handoffs_list(project_id: str='',limit: int=30):
 """Recent handoffs between computers (pending, claimed, superseded or cancelled), newest first."""
 with connect() as c: return [_handoff(c,r) for r in c.execute("SELECT * FROM handoffs WHERE ?='' OR project=? ORDER BY created DESC LIMIT ?",(project_id,project_id,max(1,min(int(limit),200)))).fetchall()]
def handoff_cancel(handoff_id: str):
 """Admin: withdraw a pending handoff."""
 with connect() as c:
  if c.execute("UPDATE handoffs SET status='cancelled' WHERE id=? AND status='pending'",(handoff_id,)).rowcount!=1: raise ValueError('No such pending handoff')
 return {'cancelled':True}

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
