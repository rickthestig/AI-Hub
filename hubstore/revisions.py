"""Checkpoints (new revisions), diffs, restore, pruning, project archive and delete."""
import base64, hashlib, json, sqlite3, time
from hubstore.answers_store import answers_project_gone
from hubstore.blobs import _b64_size, _check_hash, _drop_blobs, _sizes, _unreferenced
from hubstore.db import connect
from hubstore.deploys import _forget
from hubstore.formats import _cut, clean_path
from hubstore.holds import hold_refuse, project_held
from hubstore.holders import _key_label, holder as _holder
from hubstore.lookups import _manifest, project
from hubstore.revision_names import rev_names
from hubstore.removal_guard import removal_gate, removal_what_checkpoint
from hubstore.save_hooks import Refused, answer_details, kept_clash, run_after, run_checks
from hubstore.secret_checks import secret_gate, with_secrets
from hubstore.search import _index_files
from hubstore.settings import MAX_CHECKPOINT, MAX_DIFF_FILE, MAX_DIFF_TEXT, MAX_FILE, MAX_FILES
from hubstore.tasks import _queue
from hubstore.teamwork import _teamwork_values as _teamwork
from hubstore.textpatch import merge3, unified_lines

def checkpoint(project_id: str,base_revision: int,summary: str,prompt: str='',next_steps: str='',model: str='',device: str='',files: dict[str,str] | None=None,deleted: list[str] | None=None,event_id: str='',hashes: dict[str,str] | None=None,merge: bool=False,dry_run: bool=False,session: str='',auth: str=''):
 """Save an atomic checkpoint. Get current revision first. files maps relative paths to base64 content; deleted lists removed files; hashes (used by the sync client for larger files) maps paths to SHA-256 of blobs already uploaded with the blob endpoint. Rejects stale revisions. For enrolled local projects prefer the completion hook, to avoid duplicate or conflicting checkpoints.
 merge=true: when the project moved on since base_revision, merge instead of refusing: files nobody else changed save as usual, a text file both
 changed is merged line by line (it fails when both changed the same lines), and a deleted or binary file someone else changed is refused. All or
 nothing; the answer adds merged_over (revisions saved since your base) and others_changed (their files, to pull with changes_since).
 dry_run=true checks it all and saves nothing. session: your agent session id (the one you give agent_status), recorded with the save.
 When project_rule says removals_need_yes, a key's save with `deleted` files is refused until the owner allows removals in the portal.
 Possible secrets in the files it adds or changes, or in summary, prompt and next_steps, are warned about (`secrets` in the answer) or refused,
 by the hub's secret checks (project_rule says which: secret_checks)."""
 if not isinstance(summary,str) or not summary.strip(): raise ValueError('A checkpoint summary is required')
 if not isinstance(base_revision,int) or isinstance(base_revision,bool): raise ValueError('Integer base_revision required')
 if not isinstance(merge,bool) or not isinstance(dry_run,bool): raise ValueError('merge and dry_run must be true or false')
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
 removal_gate(project_id,auth,removal_what_checkpoint(deleted),dry_run)   # removals may need the owner's yes (hubstore/removal_guard.py)
 noted=secret_gate('saves',auth,dict(summary=summary,prompt=prompt,next_steps=next_steps),project_id) if auth else {}   # its notes (hubstore/secret_checks.py); the files are checked in _commit
 try: return _checkpoint(project_id,base_revision,metadata,files,deleted,hashes,merge,dry_run,session,auth,unlimited,total,noted)
 except Refused as e: raise kept_clash(e) from None   # a merged save refused on clashing lines may be kept for a person to settle (1.96.0)
def _checkpoint(project_id,base_revision,metadata,files,deleted,hashes,merge,dry_run,session,auth,unlimited,total,noted):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=project(c,project_id); who=_holder(auth,session,c=c)
  dup=None if dry_run else _duplicate(c,project_id,metadata['event_id'])
  if dup: return dup
  base,manifest,others=_merge_base(c,p,base_revision,merge,'pull and reconcile before saving')
  manifest=dict(manifest); conflicts=[]; merged=[]; touched=set(files)|set(hashes)|set(deleted)
  sent=dict(files) if others and not dry_run else None   # kept by reference while merging, in case it clashes (1.96.0, hubstore/clashes.py)
  for path in deleted:
   if path in others and path in manifest: conflicts.append(_conflict(path,'changed by others since your base; deleting it would drop their change',base,manifest))
   else: manifest.pop(path,None)
  sizes=_sizes(c,hashes.values())
  absent=[path for path,h in hashes.items() if h not in sizes]
  if absent: raise ValueError('Blobs not uploaded yet: '+', '.join(sorted(absent)[:20]))
  total+=sum(sizes[h] for h in set(hashes.values()))
  if not unlimited and (any(sizes[h]>MAX_FILE for h in set(hashes.values())) or total>MAX_CHECKPOINT): raise ValueError(f'Limit: {MAX_FILE>>20} MiB per file, {MAX_CHECKPOINT>>20} MiB per checkpoint')
  for path,h in hashes.items():
   if path not in others or h==manifest.get(path): manifest[path]=h
   elif h!=base.get(path): conflicts.append(_conflict(path,'changed by others since your base, and a file sent by hash (binary or stored in parts) is not merged',base,manifest))
   # else: unchanged by this save, so the newer version stays
  while files:  # one file at a time: each base64 string is released as soon as it is stored
   path,encoded=files.popitem(); data=base64.b64decode(encoded,validate=True); del encoded
   h=hashlib.sha256(data).hexdigest()
   if path in others and h!=manifest.get(path):
    if h==base.get(path): continue   # this save did not change it: the newer version stays
    text,why=_merged(c,path,base,manifest,data)
    if why: conflicts.append(_conflict(path,why,base,manifest)); continue
    data=text.encode('utf-8'); h=hashlib.sha256(data).hexdigest(); merged.append(path)
   if not dry_run: c.execute('INSERT OR IGNORE INTO blobs(hash,data,created) VALUES(?,?,?)',(h,data,time.time()))
   manifest[path]=h; del data
  info=_merge_info(p,base_revision,others,touched,merged)
  if conflicts:
   if dry_run: return {'dry_run':True,'would_merge':False,'conflicts':conflicts,**info}
   err=_merge_refused(p['revision'],base_revision,conflicts)
   err.keep=_clash_sent(c,sent,hashes,deleted,base,dict(project=project_id,base_rev=base_revision,against_rev=p['revision'],auth=auth,session=session,metadata=metadata,source='save'))
   raise err
  _check_manifest(manifest)
  if dry_run: return {'dry_run':True,'would_be_revision':p['revision']+1,'files':len(manifest),**({'would_merge':True} if info else {}),**info}
  if info: metadata=dict(metadata,merged_base=base_revision)
  rev=p['revision']+1; warnings=_commit(c,project_id,rev,metadata,manifest,auth,holder=who)
 return with_secrets({'revision':rev,'files':len(manifest),**info,**answer_details(warnings)},noted)
def _clash_sent(c,sent,hashes,deleted,base,ctx):
 """What a checkpoint that clashed meant to save, for hubstore/clashes.py: each file as sent (bytes, None when deleted), with its base hash.
 None when a file sent by hash is stored in parts."""
 if sent is None: return None
 try:
  files={path:base64.b64decode(enc,validate=True) for path,enc in sent.items()}
  for path,h in hashes.items():
   row=c.execute('SELECT data FROM blobs WHERE hash=?',(h,)).fetchone()
   if not row: return None
   files[path]=bytes(row[0])
  for path in deleted: files.setdefault(path,None)
  return dict(ctx,files=files,base={path:base.get(path) for path in files})
 except ValueError: return None
def _duplicate(c,project_id,event_id):
 """The earlier answer when a checkpoint with this event_id was already saved (a client retrying after a lost reply), else None."""
 if event_id:
  for r in c.execute('SELECT revision,metadata FROM checkpoints WHERE project=? ORDER BY revision DESC LIMIT 100',(project_id,)):
   if json.loads(r['metadata']).get('event_id')==event_id: return {'revision':r['revision'],'duplicate':True}
 return None
HOUSEKEEPING=('start-page-','notes-merge-','docs-tidy-')   # event_id starts of the hub's own follow-up revisions (hubstore/start_page.py, project_state.py)
def _only_hub_since(c,project_id,base_revision,latest):
 """1.123.0: are all revisions after base_revision (up to 5) the hub's own start page or notes merge follow-ups? Then a save made on base_revision
 merges onto them by itself: they only touch the state page and archive, and must never make an agent's next save stale."""
 if not 0<=base_revision<latest or latest-base_revision>5: return False
 for r in c.execute('SELECT metadata FROM checkpoints WHERE project=? AND revision>? AND revision<=?',(project_id,base_revision,latest)).fetchall():
  m=json.loads(r['metadata'])
  if m.get('device')!='AI Hub' or not str(m.get('event_id','')).startswith(HOUSEKEEPING): return False
 return True
def _merge_base(c,p,base_revision,merge,advice):
 """(base manifest, current manifest, paths others changed since the base). The base is the latest revision, unless merge=true lets a save made
 on an older revision merge onto it (the hub's merge_saves setting allows it, and the base was not pruned). Otherwise refused as before."""
 project_id=p['id']; current=_manifest(c,project_id,p['revision'])
 if p['revision']==base_revision: return current,current,set()
 hub_only=isinstance(base_revision,int) and _only_hub_since(c,project_id,base_revision,p['revision'])
 if not merge and not hub_only: raise ValueError(f"Conflict: server revision is {p['revision']}; {advice}")
 if base_revision<0 or base_revision>p['revision']: raise ValueError(f"base_revision {base_revision} is not a revision of this project (latest is {p['revision']})")
 if not hub_only and _teamwork(c)['merge_saves']=='never': raise ValueError(f"Conflict: server revision is {p['revision']}, and this hub does not merge saves made on an older revision (Settings, Teamwork); {advice}")
 try: base=_manifest(c,project_id,base_revision)
 except ValueError as e: raise ValueError(f"Conflict: server revision is {p['revision']}, and your base revision cannot be merged ({e}); {advice}") from None
 return base,current,{path for path in set(base)|set(current) if base.get(path)!=current.get(path)}
def _conflict(path,reason,base,current,edit=None):
 out=dict(path=path,reason=reason,current_hash=current.get(path),base_hash=base.get(path))
 if edit is not None: out['edit']=edit
 return out
def _merge_info(p,base_revision,others,touched,merged):
 """What a merged save adds to its answer: the revisions it was merged over, the files others changed that it left alone, and the files merged."""
 if p['revision']==base_revision: return {}
 return dict(merged_over=list(range(base_revision+1,p['revision']+1))[-500:],others_changed=sorted(others-set(touched)),merged=sorted(merged))
def _merge_refused(current,base_revision,conflicts):
 """Nothing saved: the conflicts, each with the file's current hash, so the caller reads just those files again and redoes their changes."""
 listed='; '.join(f"{x['path']}{' (edit '+str(x['edit'])+')' if 'edit' in x else ''}: {x['reason']} (now {x['current_hash'] or 'deleted'})" for x in conflicts[:20])
 more=f'; and {len(conflicts)-20} more' if len(conflicts)>20 else ''
 return Refused(f'Conflict: nothing saved. {len(conflicts)} file(s) could not be merged onto revision {current} (your base was {base_revision}): {listed}{more}. '
  f'Read those files again at revision {current}, redo just their changes and save with base_revision {current}; the other files merged cleanly.',
  dict(conflicts=conflicts,current_revision=current,base_revision=base_revision))
def _stored_text(c,h):
 """A stored file's text ('' when absent), or None when it is binary or stored in parts."""
 if not h: return ''
 row=c.execute('SELECT data FROM blobs WHERE hash=?',(h,)).fetchone()
 if not row or b'\x00' in bytes(row[0]): return None
 try: return bytes(row[0]).decode('utf-8')
 except UnicodeDecodeError: return None
def _merged(c,path,base,current,new):
 """Merge one file both sides changed: (text, '') or (None, why not). `new` is this save's text (str) or bytes."""
 if path in base and path not in current: return None,'deleted by others since your base'
 if isinstance(new,bytes):
  try: new=None if b'\x00' in new else new.decode('utf-8')
  except UnicodeDecodeError: new=None
 old,cur=_stored_text(c,base.get(path)),_stored_text(c,current.get(path))
 if None in (new,old,cur): return None,'changed by others since your base, and binary files (or files stored in parts) are not merged'
 text,clash=merge3(old,cur,new)
 if clash: return None,'changed by others since your base on the same lines ('+', '.join(f'after line {a-1}' if b<a else f'line {a}' if a==b else f'lines {a}-{b}' for a,b in clash[:10])+' of your base)'
 return text,''
def _check_manifest(manifest):
 """Refuse a file list the sync clients cannot write back: paths that differ only in case, a file that is also a directory, too many files."""
 names=set()
 for path in manifest:
  if path.casefold() in names: raise ValueError('Case-colliding file paths are not supported')
  names.add(path.casefold())
 for path in names:
  if any('/'.join(path.split('/')[:i]) in names for i in range(1,len(path.split('/')))): raise ValueError('A file cannot also be a directory')
 if len(manifest)>MAX_FILES: raise ValueError(f'Project exceeds {MAX_FILES} files')
LEASE_GONE='Task lease expired or revoked'
def _lease_fence(c,event,project_id,auth,rev):
 """Board leases (hub 1.103.1): fence a leased worker's saves in the same transaction as the save, and remember the first one even if the
 reply never arrives (the board then stops for review instead of retrying over it). A repeat of the same event_id never gets here: _duplicate
 answers it with the earlier revision.
 task-<handoff>: the client's own save of the patch a run left. Accepted while the run holds its lease, and after its reply ("answered") too,
 for the `aihub.py task save --id` recovery that the answer points to when the automatic save failed.
 worker-<handoff>/<n>: a save the worker agent made itself through this computer's AI Hub MCP bridge, which tags every save of a task run
 (client aihub-1.53.1). Accepted only while the lease is held.
 Either is refused once the lease expired, was revoked or went to another key. A worker's save to another project is not fenced."""
 if event.startswith('task-'): attempt,worker=event[5:],False
 elif event.startswith('worker-'): attempt,worker=event[7:].split('/',1)[0],True
 else: return
 lease=c.execute('SELECT project,claimed_by,status,lease_until,lease_saved FROM prompt_handoffs WHERE id=?',(attempt,)).fetchone()
 if not lease or not lease['lease_until']: return   # unknown, or a claim with no lease
 if worker and lease['project']!=project_id: return
 held=lease['status']=='claimed' and lease['lease_until']>time.time()
 if lease['project']!=project_id or lease['claimed_by']!=auth: raise ValueError(LEASE_GONE)
 if not held and (worker or lease['status']!='answered'):
  raise ValueError(LEASE_GONE+(': this worker no longer holds the task, so its save was refused' if worker else ''))
 if not lease['lease_saved']: c.execute('UPDATE prompt_handoffs SET lease_saved=? WHERE id=?',(rev,attempt))
def _commit(c,project_id,rev,metadata,manifest,auth='',holder=None):
 """Write one checkpoint row inside the caller's transaction. `auth` is the key that was authenticated (set by the server, never by the caller):
 its device name is recorded next to the free-text `device` the client reported, so history shows who really wrote a revision.
 `holder` (hubstore/holders.py) is who saved, with their agent session. Every way of saving comes through here, so the teamwork save checks run
 first (a check may refuse the save) and the after-save hooks run in the same transaction (hubstore/save_hooks.py). Returns the checks' warnings."""
 if auth:
  metadata=dict(metadata,auth=_key_label(c,auth))   # the key's name; another person's key also names them (hubstore/holders.py)
 _lease_fence(c,metadata.get('event_id',''),project_id,auth,rev)
 if holder is None: holder=_holder(auth,c=c)
 if holder.get('session'): metadata=dict(metadata,session=holder['session'])
 old=c.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision=?',(project_id,rev-1)).fetchone()
 old=json.loads(old[0]) if old else {}
 warnings=run_checks(c,project_id,old,manifest,holder,_teamwork(c))
 now=time.time()
 c.execute('INSERT INTO checkpoints VALUES(?,?,?,?,?)',(project_id,rev,now,json.dumps(metadata),json.dumps(manifest)))
 c.execute('UPDATE projects SET revision=?,updated=? WHERE id=?',(rev,now,project_id))
 _index_files(c,project_id,rev,manifest)
 for (home,) in c.execute('SELECT device FROM homes WHERE project=?',(project_id,)).fetchall(): _queue(c,project_id,home,'sync','',rev,'checkpoint',auth)  # home devices apply the update themselves (held when the deploy setting says so)
 run_after(c,project_id,rev,old,manifest,holder)
 return warnings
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
 lines=unified_lines(sides[0].splitlines(),sides[1].splitlines(),f'{path} (revision {a})',f'{path} (revision {b})',n=max(0,min(int(context),20)),lineterm='')
 text='\n'.join(lines); out['truncated']=len(text)>MAX_DIFF_TEXT; out['diff']=text[:MAX_DIFF_TEXT]
 return out
def _restore_pick(paths):
 """The files a per-file restore names (1.68.0): None for a whole-revision restore, else the sorted, de-duplicated clean paths."""
 if paths is None: return None
 if not isinstance(paths,list) or not paths or len(paths)>MAX_FILES: raise ValueError(f'paths must list 1 to {MAX_FILES} files')
 return sorted({clean_path(x) for x in paths})
def _restore_plan(old,new,picked):
 """A per-file restore's new manifest (the latest one, with each picked file as it was in the old revision, or gone when that revision did not
 have it) and the picked files that actually change. A path that is in neither revision is refused."""
 missing=[x for x in picked if x not in old and x not in new]
 if missing: raise ValueError(_cut('Not in either revision: '+', '.join(missing[:3])+(f' and {len(missing)-3} more' if len(missing)>3 else ''),400))
 out=dict(new); changed=[]
 for x in picked:
  if old.get(x)==new.get(x): continue
  changed.append(x)
  if x in old: out[x]=old[x]
  else: out.pop(x,None)
 return out,changed
def _restore_what(revision,paths):
 """What a restore tries, for the removal guard's ask and its refusal: the whole revision, or the files it brings back."""
 if paths is None: return f'restore revision {revision}'
 if len(paths)==1: return f'restore {paths[0]} from revision {revision}'
 return f"restore {len(paths)} files ({', '.join(paths[:3])}{' and more' if len(paths)>3 else ''}) from revision {revision}"
def restore_revision(project_id: str,revision: int,base_revision: int,summary: str='',model: str='',device: str='',session: str='',auth: str='',paths: list[str] | None=None):
 """Bring back the files of an earlier revision by saving them as a NEW checkpoint on top of the latest one. Nothing is deleted: the revisions in between
 stay in the history, so a restore can itself be undone. base_revision must be the current revision (get it first); a stale one is rejected as a conflict.
 paths: restore only these files from that revision (the restore preview's per-file Restore): each comes back as it was there, one that revision did
 not have is removed, and every other file stays as it is in the latest revision. Leave it out to restore the whole revision.
 session: your agent session id (the one you give agent_status), recorded with the save. When project_rule says removals_need_yes, a key's restore
 is refused until the owner allows removals in the portal."""
 if not isinstance(base_revision,int) or isinstance(base_revision,bool): raise ValueError('Integer base_revision required')
 if any(not isinstance(v,str) or len(v)>200000 for v in (summary,model,device)): raise ValueError('Invalid checkpoint text')
 picked=_restore_pick(paths)
 if picked is not None and revision!=base_revision:
  with connect() as c:   # check the files first, so a mistyped path or a no-op does not ask the owner for a yes
   project(c,project_id); _,changed=_restore_plan(_manifest(c,project_id,revision),_manifest(c,project_id,base_revision),picked)
  if changed: removal_gate(project_id,auth,_restore_what(revision,changed))
 elif revision!=base_revision: removal_gate(project_id,auth,_restore_what(revision,None))
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=project(c,project_id); who=_holder(auth,session,c=c)
  if p['revision']!=base_revision: raise ValueError(f"Conflict: server revision is {p['revision']}; pull and reconcile before saving")
  manifest=_manifest(c,project_id,revision)
  if picked is not None:
   latest=_manifest(c,project_id,base_revision); manifest,changed=_restore_plan(manifest,latest,picked)
   if not changed: return {'revision':base_revision,'unchanged':True,'files':len(latest),'restored_paths':[]}
   now=c.execute('SELECT metadata FROM checkpoints WHERE project=? AND revision=?',(project_id,base_revision)).fetchone()
   now=json.loads(now[0]) if now else {}   # a few files change: the latest revision's notes still describe the project
   default=f'Restored {changed[0]} from revision {revision}' if len(changed)==1 else f'Restored {len(changed)} files from revision {revision}'
   metadata=dict(summary=summary.strip() or default,prompt=now.get('prompt',''),next_steps=now.get('next_steps',''),model=model,device=device,event_id='',
                 restored_from=revision,restored_files=len(changed),restored_paths=changed[:50])
   rev=base_revision+1; warnings=_commit(c,project_id,rev,metadata,manifest,auth,holder=who)
   return {'revision':rev,'restored_from':revision,'restored_paths':changed,'files':len(manifest),**answer_details(warnings)}
  if revision==base_revision or manifest==_manifest(c,project_id,base_revision): return {'revision':base_revision,'unchanged':True,'files':len(manifest)}
  old=c.execute('SELECT metadata FROM checkpoints WHERE project=? AND revision=?',(project_id,revision)).fetchone()
  old=json.loads(old[0]) if old else {}
  metadata=dict(summary=summary.strip() or f'Restored the files of revision {revision}',prompt=old.get('prompt',''),next_steps=old.get('next_steps',''),model=model,device=device,event_id='',restored_from=revision)
  rev=base_revision+1; warnings=_commit(c,project_id,rev,metadata,manifest,auth,holder=who)
 return {'revision':rev,'restored_from':revision,'files':len(manifest),**answer_details(warnings)}
def checkpoints_prune(project_id: str,keep_last: int=30,keep_days: float=0,dry_run: bool=True,weekly: bool=False):
 """Admin: thin out a project's old history. The newest keep_last revisions (at least 1, always including the current one) and anything saved in the last
 keep_days days are kept in full. Older revisions are reduced to a one-line digest (summary, model, device, date): their file lists and full notes are
 deleted, and so are stored files that no remaining revision of any project uses. Pruned revisions can no longer be opened, compared or restored.
 A named revision (revision_name_set) is kept whole. Defaults to a dry run that reports what would go."""
 keep_last=max(1,int(keep_last)); cutoff=time.time()-max(0.0,float(keep_days))*86400
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=project(c,project_id)
  if project_held(c,project_id):   # hub 1.55.0: a legal hold stops pruning (hubstore/holds.py); a dry run and the weekly pass just say so
   if weekly or dry_run: return dict(project=project_id,revisions=0,first=None,last=None,pruned=False,bytes=0,held=True)
   hold_refuse(c,project_id,'pruned')
  rows=c.execute('SELECT revision,created,metadata,manifest FROM checkpoints WHERE project=? AND revision<=? AND revision<? AND created<? ORDER BY revision',(project_id,p['revision']-keep_last,p['revision'],cutoff)).fetchall()
  if weekly:
   if not c.execute('SELECT 1 FROM retention WHERE project=?',(project_id,)).fetchone(): rows=[]
   preserved={}
   for row in rows: preserved[int((row['created']+3*86400)//604800)]=row['revision']
   anchors=set(preserved.values())
   rows=[r for r in rows if r['revision'] not in anchors]
  names=rev_names(c,project_id); kept=[r['revision'] for r in rows if r['revision'] in names]; rows=[r for r in rows if r['revision'] not in names]   # 1.243.0: a named revision is never pruned
  out=dict(project=project_id,revisions=len(rows),first=rows[0]['revision'] if rows else None,last=rows[-1]['revision'] if rows else None,pruned=False,bytes=0)
  if kept: out['named_kept']=len(kept)
  if not rows: return out
  hashes=set()
  for r in rows: hashes.update(json.loads(r['manifest']).values())
  if dry_run:
   # What would remain: every checkpoint except these rows.
   gone={r['revision'] for r in rows}
   for proj,rev,m in c.execute('SELECT project,revision,manifest FROM checkpoints UNION ALL SELECT project,revision,manifest FROM project_bin_history'):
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
PROJECT_TABLES=('checkpoints','pruned','project_flags','homes','tasks','handoffs','protected','grants','project_limits','deploy_rules','file_versions','locks','scratch','project_members','group_projects','removal_guard','removal_asks','secret_check_projects','approval_grants','approval_decisions','revision_names','review_reads','review_notes')   # the last three: 1.243.0 (hubstore/revision_names.py, review_guide.py)
# Not usage_tokens or hold_copies: past usage totals outlive the project, and copies kept for a legal hold (a person's hold covers their keys'
# rows in any project) stay until an owner clears them (legal_hold_copies_clear) or deletes the project's data (project_data_delete).
_PROJECT_MAYBE=('save_sessions','first_plans','experiments','exp_trials','plugin_items','plugin_asks','alert_faults','project_state_settings','sso_members','agent_status','agent_save_problems','provenance_records','event_rules','event_rule_runs','planted_items','rule_misses','flow_start_log','task_templates','git_work','git_work_items','preview_openings','preview_open_projects','cloud_projects','lesson_more','session_looks','cloud_runs','hh_quiet','hh_asked','hh_seen','again','agent_asks','ready_marks','project_copies','outside_calls','outside_doors','local_undo_folders','local_undo_asks','dm_decisions','board_lessons','board_plans','board_assumed','take_outs','np_looks','np_fine','np_base','look_limits','look_told','unsaved_folders','unsaved_asks','app_error_watch','app_error_looks','app_errors','bi_projects','bi_runs','bi_holes','project_looks','write_ups','pl_leads','pl_says','pl_turns','pl_work','pl_notes','pl_asks','pl_helps','pl_stuck','at_settings','at_runs','at_finds','project_tools','project_tools_off')   # at_settings, at_runs, at_finds: 1.322.0 (hubstore/app_tester.py); project_looks: 1.295.0 (hubstore/project_groups.py); write_ups: 1.297.0 (hubstore/write_ups_store.py); app_error_watch, app_error_looks, app_errors: 1.278.0 (hubstore/app_errors.py); unsaved_folders, unsaved_asks: 1.277.0 (hubstore/unsaved.py); look_limits, look_told: 1.273.0 (hubstore/look_limit.py); np_looks, np_fine, np_base: 1.272.0 (hubstore/new_packages.py); take_outs: 1.271.0 (hubstore/take_out.py); board_plans and board_assumed: 1.264.0; dm_decisions and board_lessons: 1.263.0, they stayed behind before   # outside_calls and outside_doors: 1.261.0 (hubstore/outside_store.py); project_copies: 1.255.0 (hubstore/project_copy.py); ready_marks: 1.254.0 (hubstore/project_ready.py); agent_asks: 1.251.0 (hubstore/agent_asks.py); provenance_records: 1.128.0 (hubstore/provenance.py); event_rules: 1.233.0; planted_items: 1.234.0; rule_misses and flow_start_log: 1.242.0; task_templates: 1.244.0; git_work: 1.245.0; cloud_projects and cloud_runs: 1.247.0; hh_quiet, hh_asked and hh_seen: 1.248.0 (hubstore/hub_health.py); again: 1.249.0 (hubstore/again.py)
def _del_maybe(c,sql,args):
 try: c.execute(sql,args)
 except sqlite3.OperationalError: pass
def _project_delete_in(c,project_id):
 """Delete a project inside the caller's transaction; returns the stored files its history used, for _drop_blobs. A legal hold refuses it."""
 hold_refuse(c,project_id,'deleted'); hashes=set()
 for (m,) in c.execute('SELECT manifest FROM checkpoints WHERE project=?',(project_id,)): hashes.update(json.loads(m).values())
 c.execute('DELETE FROM handoff_reports WHERE handoff IN (SELECT id FROM handoffs WHERE project=?)',(project_id,))
 _del_maybe(c,"DELETE FROM blank_answers WHERE what IN (SELECT 'template:'||id FROM task_templates WHERE project=?)",(project_id,))   # 1.244.0: what people answered to its templates' blanks (hubstore/prompt_blanks.py), before the templates go
 _del_maybe(c,'DELETE FROM again_runs WHERE problem IN (SELECT id FROM again WHERE project=?)',(project_id,))   # 1.249.0: the runs of its problems, before those go
 from hubstore.people_store import pt_forget
 from hubstore.progress_store import pp_forget
 pp_forget(c,'project=?',(project_id,))   # 1.260.0: its pages for people outside (hubstore/progress_store.py): their addresses open nothing any more
 from hubstore.online_store import on_forget
 on_forget(c,'project=?',(project_id,))   # 1.333.0: its pages online (hubstore/online_store.py): gone with it
 pt_forget(c,'project=?',(project_id,))   # 1.259.0: its tasks for people (hubstore/people_store.py); work elsewhere that waited for one stays held
 from hubstore.quick_notes import qn_project_gone
 qn_project_gone(c,project_id)   # 1.292.0: a person's note stays theirs, without the project
 for table in PROJECT_TABLES: c.execute(f'DELETE FROM {table} WHERE project=?',(project_id,))
 for table in _PROJECT_MAYBE: _del_maybe(c,f'DELETE FROM {table} WHERE project=?',(project_id,))
 _del_maybe(c,'DELETE FROM memory_marks WHERE scope=?',(project_id,))
 for table in ('memory_versions','memory_writers'): _del_maybe(c,f'DELETE FROM {table} WHERE scope=?',(project_id,))   # 1.229.0 (hubstore/memory_versions.py)
 _del_maybe(c,"DELETE FROM ask_files WHERE place IN (SELECT 'b:'||id FROM board_tasks WHERE project=?)",(project_id,))   # 1.241.0: files that came with its board items (hubstore/ask_files.py)
 answers_project_gone(c,project_id)   # 1.252.0 (hubstore/answers_store.py): questions asked in it, and its words among the sources of others
 _del_maybe(c,'DELETE FROM undo_bin WHERE project=?',(project_id,))   # 1.214.0: what a delete kept for Undo (hubstore/undo.py)
 _del_maybe(c,"DELETE FROM usage_budget_alerts WHERE budget IN (SELECT id FROM usage_budgets WHERE scope='project' AND target=?)",(project_id,))
 _del_maybe(c,"DELETE FROM usage_budgets WHERE scope='project' AND target=?",(project_id,))
 _del_maybe(c,"DELETE FROM storage_alerts WHERE target=? OR quota IN (SELECT id FROM storage_quotas WHERE scope='project' AND target=?)",(project_id,project_id))
 _del_maybe(c,"DELETE FROM storage_quotas WHERE scope='project' AND target=?",(project_id,))
 _del_maybe(c,"DELETE FROM storage_measure WHERE scope='project' AND target=?",(project_id,))
 c.execute('DELETE FROM search_files WHERE project=?',(project_id,))
 c.execute('DELETE FROM search_heads WHERE project=?',(project_id,))
 c.execute('DELETE FROM projects WHERE id=?',(project_id,)); _forget(c)   # its full task logs and deploy record
 return hashes
def project_delete(project_id: str,confirm: str='',bin: bool=False,_actor=None):
 """Admin: delete a project, its whole history and any stored files nothing else uses. `confirm` must repeat the project id. bin=true (what the portal asks
 for, hub 1.328.0) keeps it in the bin for 30 days, where project_bin_back brings it back; without it the delete is final.
 Refused while a legal hold covers the project (hub 1.55.0)."""
 if confirm!=project_id: raise ValueError('To delete a project, pass its id again as confirm')
 if not isinstance(bin,bool): raise ValueError('bin must be true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=project(c,project_id)
  if bin:
   from hubstore.admins import admin_name   # here, not at the top: both come later (store.py MODULES)
   from hubstore.project_bin import bin_put
   return bin_put(c,p,admin_name(_actor))
  hashes=_project_delete_in(c,project_id)
  return {'deleted':True,'bytes':_drop_blobs(c,_unreferenced(c,hashes),True)}
