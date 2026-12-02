"""Checkpoints (new revisions), diffs, restore, pruning, project archive and delete."""
import base64, difflib, hashlib, json, time
from hubstore.blobs import _b64_size, _check_hash, _drop_blobs, _sizes, _unreferenced
from hubstore.db import connect
from hubstore.deploys import _forget
from hubstore.formats import _cut, clean_path
from hubstore.lookups import _manifest, project
from hubstore.search import _index_files
from hubstore.settings import MAX_CHECKPOINT, MAX_DIFF_FILE, MAX_DIFF_TEXT, MAX_FILE, MAX_FILES
from hubstore.tasks import _queue

def checkpoint(project_id: str,base_revision: int,summary: str,prompt: str='',next_steps: str='',model: str='',device: str='',files: dict[str,str] | None=None,deleted: list[str] | None=None,event_id: str='',hashes: dict[str,str] | None=None,auth: str=''):
 """Save an atomic checkpoint. Get current revision first. files maps relative paths to base64 content; deleted lists removed files; hashes (used by the sync client for larger files) maps paths to SHA-256 of blobs already uploaded with the blob endpoint. Rejects stale revisions. For enrolled local projects prefer the completion hook, to avoid duplicate or conflicting checkpoints."""
 if not isinstance(summary,str) or not summary.strip(): raise ValueError('A checkpoint summary is required')
 if not isinstance(base_revision,int) or isinstance(base_revision,bool): raise ValueError('Integer base_revision required')
 metadata=dict(summary=summary,prompt=prompt,next_steps=next_steps,model=model,device=device,event_id=event_id)
 if any(not isinstance(v,str) or len(v)>200000 for v in metadata.values()): raise ValueError('Invalid checkpoint text')
 files=files or {}; deleted=deleted or []; hashes=hashes or {}
 if len(files)+len(hashes)>MAX_FILES or len(deleted)>MAX_FILES: raise ValueError('Too many files')
 if set(files)&set(hashes): raise ValueError('A path cannot appear in both files and hashes')
 with connect() as c: unlimited=bool(c.execute('SELECT 1 FROM project_limits WHERE project=?',(project_id,)).fetchone())  # a per-project portal rule can exempt this project from the size limits
 # Validate everything that needs no decoding first, so oversized or malformed requests are rejected before any work.
 total=0
 for path,encoded in files.items():
  clean_path(path); size=_b64_size(encoded); total+=size
  if not unlimited and (size>MAX_FILE or total>MAX_CHECKPOINT): raise ValueError(f'Limit: {MAX_FILE>>20} MiB per file, {MAX_CHECKPOINT>>20} MiB per checkpoint')
 for path,h in hashes.items(): clean_path(path); _check_hash(h)
 for path in deleted: clean_path(path)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=project(c,project_id)
  dup=_duplicate(c,project_id,event_id)
  if dup: return dup
  if p['revision']!=base_revision: raise ValueError(f"Conflict: server revision is {p['revision']}; pull and reconcile before saving")
  old=c.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision=?',(project_id,base_revision)).fetchone()
  manifest=json.loads(old[0]) if old else {}
  for path in deleted: manifest.pop(path,None)
  sizes=_sizes(c,hashes.values())
  absent=[path for path,h in hashes.items() if h not in sizes]
  if absent: raise ValueError('Blobs not uploaded yet: '+', '.join(sorted(absent)[:20]))
  total+=sum(sizes[h] for h in set(hashes.values()))
  if not unlimited and total>MAX_CHECKPOINT: raise ValueError(f'Limit: {MAX_FILE>>20} MiB per file, {MAX_CHECKPOINT>>20} MiB per checkpoint')
  manifest.update(hashes)
  while files:  # one file at a time: each base64 string is released as soon as it is stored
   path,encoded=files.popitem(); data=base64.b64decode(encoded,validate=True); del encoded
   h=hashlib.sha256(data).hexdigest(); c.execute('INSERT OR IGNORE INTO blobs(hash,data,created) VALUES(?,?,?)',(h,data,time.time())); manifest[path]=h; del data
  _check_manifest(manifest)
  rev=base_revision+1; _commit(c,project_id,rev,metadata,manifest,auth)
 return {'revision':rev,'files':len(manifest)}
def _duplicate(c,project_id,event_id):
 """The earlier answer when a checkpoint with this event_id was already saved (a client retrying after a lost reply), else None."""
 if event_id:
  for r in c.execute('SELECT revision,metadata FROM checkpoints WHERE project=? ORDER BY revision DESC LIMIT 100',(project_id,)):
   if json.loads(r['metadata']).get('event_id')==event_id: return {'revision':r['revision'],'duplicate':True}
 return None
def _check_manifest(manifest):
 """Refuse a file list the sync clients cannot write back: paths that differ only in case, a file that is also a directory, too many files."""
 names=set()
 for path in manifest:
  if path.casefold() in names: raise ValueError('Case-colliding file paths are not supported')
  names.add(path.casefold())
 for path in names:
  if any('/'.join(path.split('/')[:i]) in names for i in range(1,len(path.split('/')))): raise ValueError('A file cannot also be a directory')
 if len(manifest)>MAX_FILES: raise ValueError(f'Project exceeds {MAX_FILES} files')
def _commit(c,project_id,rev,metadata,manifest,auth=''):
 """Write one checkpoint row inside the caller's transaction. `auth` is the key that was authenticated (set by the server, never by the caller):
 its device name is recorded next to the free-text `device` the client reported, so history shows who really wrote a revision."""
 if auth:
  r=c.execute('SELECT label FROM tokens WHERE id=?',(auth,)).fetchone()
  metadata=dict(metadata,auth=r[0] if r else ('web' if auth=='web' else 'unknown key'))
 now=time.time()
 c.execute('INSERT INTO checkpoints VALUES(?,?,?,?,?)',(project_id,rev,now,json.dumps(metadata),json.dumps(manifest)))
 c.execute('UPDATE projects SET revision=?,updated=? WHERE id=?',(rev,now,project_id))
 _index_files(c,project_id,rev,manifest)
 for (home,) in c.execute('SELECT device FROM homes WHERE project=?',(project_id,)).fetchall(): _queue(c,project_id,home,'sync','',rev,'checkpoint',auth)  # home devices apply the update themselves (held when the deploy setting says so)
def diff_revisions(project_id: str,a: int,b: int | None=None,path: str='',context: int=3):
 """Compare two revisions of a project (b defaults to the latest; a=0 is the empty project). Returns the paths added, removed and changed going from a to b.
 Pass `path` to also get a unified text diff of that one file."""
 with connect() as c:
  p=project(c,project_id); b=p['revision'] if b is None else b
  old=_manifest(c,project_id,a); new=_manifest(c,project_id,b)
  out=dict(project=project_id,a=a,b=b,added=sorted(set(new)-set(old)),removed=sorted(set(old)-set(new)),changed=sorted(n for n in set(old)&set(new) if old[n]!=new[n]))
  out['unchanged']=len(set(old)&set(new))-len(out['changed'])
  if path: out['file']=_file_diff(c,clean_path(path),old,new,a,b,context)
  return out
def _diff_side(c,h):
 """One side of a file diff: its text, '' when the file is absent, None when binary, too large or stored in parts."""
 if not h: return ''
 size=c.execute('SELECT length(data) FROM blobs WHERE hash=?',(h,)).fetchone()
 if not size or size[0]>MAX_DIFF_FILE: return None  # too large to diff as text, or stored in parts
 try: return bytes(c.execute('SELECT data FROM blobs WHERE hash=?',(h,)).fetchone()[0]).decode('utf-8')
 except UnicodeDecodeError: return None
def _file_diff(c,path,old,new,a,b,context):
 """The unified text diff of one file between two manifests (or binary=True when either side is not diffable text)."""
 if path not in old and path not in new: raise ValueError('File is in neither revision')
 sides=[_diff_side(c,manifest.get(path)) for manifest in (old,new)]
 out=dict(path=path,old_hash=old.get(path),new_hash=new.get(path))
 if None in sides:
  out['binary']=True  # binary, or too large to diff as text
  return out
 lines=difflib.unified_diff(sides[0].splitlines(),sides[1].splitlines(),f'{path} (revision {a})',f'{path} (revision {b})',n=max(0,min(int(context),20)),lineterm='')
 text='\n'.join(lines); out['truncated']=len(text)>MAX_DIFF_TEXT; out['diff']=text[:MAX_DIFF_TEXT]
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
def checkpoints_prune(project_id: str,keep_last: int=30,keep_days: float=0,dry_run: bool=True,weekly: bool=False):
 """Admin: thin out a project's old history. The newest keep_last revisions (at least 1, always including the current one) and anything saved in the last
 keep_days days are kept in full. Older revisions are reduced to a one-line digest (summary, model, device, date): their file lists and full notes are
 deleted, and so are stored files that no remaining revision of any project uses. Pruned revisions can no longer be opened, compared or restored.
 Defaults to a dry run that reports what would go."""
 keep_last=max(1,int(keep_last)); cutoff=time.time()-max(0.0,float(keep_days))*86400
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=project(c,project_id)
  rows=c.execute('SELECT revision,created,metadata,manifest FROM checkpoints WHERE project=? AND revision<=? AND revision<? AND created<? ORDER BY revision',(project_id,p['revision']-keep_last,p['revision'],cutoff)).fetchall()
  if weekly:
   if not c.execute('SELECT 1 FROM retention WHERE project=?',(project_id,)).fetchone(): rows=[]
   preserved={}
   for row in rows: preserved[int((row['created']+3*86400)//604800)]=row['revision']
   anchors=set(preserved.values())
   rows=[r for r in rows if r['revision'] not in anchors]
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
  c.executemany('DELETE FROM checkpoints WHERE project=? AND revision=?',[(project_id,r['revision']) for r in rows])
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
  c.execute('DELETE FROM handoff_reports WHERE handoff IN (SELECT id FROM handoffs WHERE project=?)',(project_id,))
  for table in ('checkpoints','pruned','project_flags','homes','tasks','handoffs','protected','grants','project_limits'): c.execute(f'DELETE FROM {table} WHERE project=?',(project_id,))
  c.execute('DELETE FROM search_files WHERE project=?',(project_id,))
  c.execute('DELETE FROM search_heads WHERE project=?',(project_id,))
  c.execute('DELETE FROM projects WHERE id=?',(project_id,)); _forget(c)   # its full task logs and deploy record
  return {'deleted':True,'bytes':_drop_blobs(c,_unreferenced(c,hashes),True)}
