"""Per-file versions and partial sync (docs/design-teamwork.md, subtask 1): which revisions changed each file, and reading only what changed.

file_versions holds one row per file a revision changed (op add, change or delete; hash '' when deleted), written by an after-save hook in the save's
own transaction (hubstore/save_hooks.py), so every way of saving records it. Revisions saved before this table existed, or while an older hub ran
(a rollback), are filled in by file_versions_backfill from the saved manifests: hubweb/maintenance.py runs it in the background, a batch of
revisions per transaction. meta('file_versions_backfill') maps each project to the highest revision recorded with no gap below it; the hook moves
that mark only when it saves the very next revision, so a gap is always noticed and filled. Pruned revisions keep no manifest: the backfill then
compares the nearest revisions that do, and the changes made in the pruned ones show under the next revision that was kept.

Reads: file_history (the revisions that changed one file, with who saved them), file_versions (each file's hash and the revision that last changed
it: a cheap "did anything I care about change?") and changes_since (what changed since a revision, as unified diffs, within a size budget)."""
import json
from hubstore.blobs import _sizes
from hubstore.db import connect
from hubstore.formats import clean_path
from hubstore.holders import _key_label
from hubstore.lookups import _manifest, project
from hubstore.revisions import _diff_side
from hubstore.save_hooks import register_after
from hubstore.textpatch import unified_lines

MARK_KEY='file_versions_backfill'; BACKFILL_BATCH=50; BACKFILL_MAX=5000
MAX_HISTORY=500; MAX_CHANGES=1024*1024; MAX_CHANGES_CAP=4*1024*1024; MAX_PATHS=1000

def _marks(c):
 r=c.execute('SELECT value FROM meta WHERE key=?',(MARK_KEY,)).fetchone()
 try: marks=json.loads(r[0]) if r else {}
 except ValueError: marks={}
 return {k:v for k,v in marks.items() if isinstance(k,str) and isinstance(v,int) and not isinstance(v,bool)} if isinstance(marks,dict) else {}
def _marks_set(c,marks): c.execute('INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)',(MARK_KEY,json.dumps(marks,sort_keys=True)))
def _rows(c,project_id,revision,old,new,key,session,created):
 """The file_versions rows for one revision: every path whose hash differs between the two manifests."""
 changed=sorted(path for path in set(old)|set(new) if old.get(path)!=new.get(path))
 sizes=_sizes(c,[new[path] for path in changed if path in new])
 return [(project_id,path,revision,new.get(path,''),sizes.get(new[path]) if path in new else None,'add' if path not in old else 'delete' if path not in new else 'change',key,session,created) for path in changed]

@register_after
def _record(c,project_id,revision,old,new,holder):
 """After-save hook: record the files this revision changed, with who saved it, and move the backfill mark when there is no gap below."""
 created=c.execute('SELECT created FROM checkpoints WHERE project=? AND revision=?',(project_id,revision)).fetchone()[0]
 if revision==1: c.execute('DELETE FROM file_versions WHERE project=?',(project_id,))   # a new project: nothing older can be left under its id
 c.executemany('INSERT OR REPLACE INTO file_versions VALUES(?,?,?,?,?,?,?,?,?)',_rows(c,project_id,revision,old,new,holder.get('key',''),holder.get('session',''),created))
 marks=_marks(c)
 if marks.get(project_id,0)==revision-1 or revision==1:
  marks[project_id]=revision; _marks_set(c,marks)

def file_versions_backfill(max_revisions: int=BACKFILL_MAX):
 """Fill in file_versions for revisions saved before the table existed or while an older hub ran. Works through at most max_revisions revisions,
 BACKFILL_BATCH per transaction, so saves are never held up for long; the background tick calls it again until every project is done.
 Returns {'revisions': how many it went through, 'done': true when nothing is left}."""
 seen=0
 with connect() as c: ids=[r[0] for r in c.execute('SELECT id FROM projects ORDER BY id')]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); marks=_marks(c); kept={k:v for k,v in marks.items() if k in set(ids)}
  if kept!=marks: _marks_set(c,kept)   # a deleted project's mark goes with it
 left=False
 for pid in ids:
  while True:
   if seen>=max_revisions: left=True; break
   with connect() as c:
    c.execute('BEGIN IMMEDIATE')
    head=c.execute('SELECT revision FROM projects WHERE id=?',(pid,)).fetchone()
    if not head: break
    marks=_marks(c); mark=marks.get(pid,0); current=head[0]
    if mark>current:   # the project was deleted and made again under the same id: start over
     c.execute('DELETE FROM file_versions WHERE project=? AND revision>?',(pid,current)); mark=0
    if mark>=current:
     if marks.get(pid)!=current: marks[pid]=current; _marks_set(c,marks)
     break
    last=min(current,mark+BACKFILL_BATCH,mark+max_revisions-seen)
    prev=c.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision<=? ORDER BY revision DESC LIMIT 1',(pid,mark)).fetchone()
    old=json.loads(prev[0]) if prev else {}
    for rev,created,manifest in c.execute('SELECT revision,created,manifest FROM checkpoints WHERE project=? AND revision>? AND revision<=? ORDER BY revision',(pid,mark,last)).fetchall():
     new=json.loads(manifest)
     # A row the hook wrote stays (it knows who saved); a row left by a project of the same id that was deleted is corrected.
     c.executemany('INSERT INTO file_versions VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(project,path,revision) DO UPDATE SET hash=excluded.hash,size=excluded.size,op=excluded.op,key=excluded.key,session=excluded.session,created=excluded.created WHERE file_versions.hash!=excluded.hash OR file_versions.op!=excluded.op',_rows(c,pid,rev,old,new,'','',created))
     old=new
    seen+=last-mark; marks[pid]=last; _marks_set(c,marks)
  if left: break
 return {'revisions':seen,'done':not left}

def _complete(c,project_id,revision):
 return _marks(c).get(project_id,0)>=revision
def _who(c,meta,key):
 """Who saved a revision: the key's label (the hub's own record) or, for a revision saved before file versions, the label the save recorded."""
 if key: return _key_label(c,key)
 return str(meta.get('auth') or meta.get('device') or '')
def _paths(paths):
 if paths is None: return []
 if not isinstance(paths,list) or len(paths)>MAX_PATHS or any(not isinstance(p,str) for p in paths): raise ValueError(f'paths is a list of at most {MAX_PATHS} file paths (a folder ends with /)')
 return [clean_path(p.rstrip('/'))+'/' if p.endswith('/') else clean_path(p) for p in paths]
def _wanted(path,paths): return not paths or any(path==p or (p.endswith('/') and path.startswith(p)) for p in paths)

def file_history(project_id: str,path: str,limit: int=50):
 """The revisions that changed one file, newest first: op (add, change, delete), hash ('' when deleted), size, time, the save's summary, and who
 saved it (the key's label, the agent session it sent, model and device); moved_from or moved_to names the other path when a save moved the file. complete=false while older history is still being filled in."""
 path=clean_path(path); limit=max(1,min(int(limit),MAX_HISTORY))
 with connect() as c:
  p=project(c,project_id)
  rows=c.execute('SELECT revision,hash,size,op,key,session,created FROM file_versions WHERE project=? AND path=? ORDER BY revision DESC LIMIT ?',(project_id,path,limit)).fetchall()
  versions=[]
  for rev,h,size,op,key,session,created in rows:
   m=c.execute('SELECT metadata FROM checkpoints WHERE project=? AND revision=?',(project_id,rev)).fetchone()
   if m: meta=json.loads(m[0]); pruned=False
   else:
    r=c.execute('SELECT summary,model,device FROM pruned WHERE project=? AND revision=?',(project_id,rev)).fetchone()
    meta=dict(summary=r[0],model=r[1],device=r[2]) if r else {}; pruned=True
   versions.append(dict(revision=rev,op=op,hash=h,size=size,created=created,summary=str(meta.get('summary',''))[:300],by=_who(c,meta,key),
    session=session or str(meta.get('session','')),model=str(meta.get('model','')),device=str(meta.get('device','')),**({'pruned':True} if pruned else {})))
  from hubstore.provenance import pv_brief_for   # 1.128.0: whether each version's save is signed (hubstore/provenance.py)
  signed=pv_brief_for(c,project_id,[v['revision'] for v in versions])
  for v in versions:
   if v['revision'] in signed: v['provenance']=signed[v['revision']]
  from hubstore.file_moves import fm_note   # 1.299.0: where a moved file came from, or went (hubstore/file_moves.py)
  fm_note(c,project_id,path,versions)
  return dict(project=project_id,path=path,revision=p['revision'],complete=_complete(c,project_id,p['revision']),versions=versions)

def file_versions(project_id: str,paths: list[str] | None=None,revision: int | None=None):
 """For each file (every file, or the paths given; a path ending in / means every file under that folder): its hash at the revision (default the
 latest) and changed, the revision that last changed it. Compare with the hashes you hold to see which files you need to read again. A path
 that is not there has hash null. complete=false while older history is still being filled in (changed may then be missing)."""
 paths=_paths(paths)
 with connect() as c:
  p=project(c,project_id); rev=p['revision'] if revision is None else revision
  manifest=_manifest(c,project_id,rev)
  last=dict(c.execute('SELECT path,MAX(revision) FROM file_versions WHERE project=? AND revision<=? GROUP BY path',(project_id,rev)).fetchall())
  names=sorted({path for path in manifest if _wanted(path,paths)}|{x for x in paths if not x.endswith('/')})
  files={path:dict(hash=manifest.get(path),changed=last.get(path)) for path in names}
  return dict(project=project_id,revision=rev,complete=_complete(c,project_id,rev),files=files)

def _unified(path,before,after):
 out=[]
 for line in unified_lines(before.splitlines(True),after.splitlines(True),'a/'+path,'b/'+path):
  out.append(line)
  if not line.endswith('\n'): out.append('\n\\ No newline at end of file\n')
 return ''.join(out)
def changes_since(project_id: str,since_revision: int,paths: list[str] | None=None,max_bytes: int=MAX_CHANGES):
 """What changed since a revision, file by file, to bring a copy up to date without reading whole files: op (add, change, delete), old and new
 hash, the revisions that changed it, and a unified diff (diff), the whole text of a new file (text), or binary=true for a binary or very large
 file (read it with read_file). paths limits it to those files or folders (ending in /). When the diffs pass max_bytes (default 1 MiB, at most
 4 MiB), the rest are left out and listed in truncated: read those with read_file, or ask again for just those paths."""
 if not isinstance(since_revision,int) or isinstance(since_revision,bool): raise ValueError('Integer since_revision required')
 paths=_paths(paths); budget=max(1000,min(int(max_bytes),MAX_CHANGES_CAP))
 with connect() as c:
  p=project(c,project_id)
  if since_revision>p['revision']: raise ValueError(f"since_revision {since_revision} is after the latest revision ({p['revision']})")
  try: old=_manifest(c,project_id,since_revision)
  except ValueError as e: raise ValueError(f'{e}; read the files you need with read_file, or start from a later revision') from None
  new=_manifest(c,project_id,p['revision'])
  changed=sorted(path for path in set(old)|set(new) if old.get(path)!=new.get(path) and _wanted(path,paths))
  revs={}; wanted=set(changed)
  for path,rev in c.execute('SELECT path,revision FROM file_versions WHERE project=? AND revision>? AND revision<=? ORDER BY revision',(project_id,since_revision,p['revision'])):
   if path in wanted: revs.setdefault(path,[]).append(rev)
  out=[]; truncated=[]; used=0
  for path in changed:
   item=dict(path=path,op='add' if path not in old else 'delete' if path not in new else 'change',old_hash=old.get(path),new_hash=new.get(path),revisions=revs.get(path,[]))
   if item['op']!='delete':
    before,after=_diff_side(c,old.get(path)),_diff_side(c,new.get(path))
    if before is None or after is None: item['binary']=True
    else:
     body=after if item['op']=='add' else _unified(path,before,after)
     size=len(body.encode('utf-8'))
     if used+size>budget: truncated.append(path); item['left_out']=True
     else: used+=size; item['text' if item['op']=='add' else 'diff']=body
   out.append(item)
  return dict(project=project_id,since_revision=since_revision,revision=p['revision'],complete=_complete(c,project_id,p['revision']),changes=out,truncated=truncated)
