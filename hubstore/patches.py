"""patch_files: save a new revision that changes PART of some files (exact replacements or unified diffs) instead of resending them whole.
Same rules as checkpoint: the base revision must still be the latest (two saves can never overlap or undo each other), unless merge=true merges
the edits onto the latest revision (docs/design-teamwork.md, subtask 1); sizes and paths are checked the same way, and home devices are told about
the new revision."""
import hashlib, json, time
from hubstore.blobs import _check_hash, _sizes
from hubstore.db import connect
from hubstore.formats import clean_path
from hubstore.lookups import project
from hubstore.removal_guard import removal_gate, removal_what_patch
from hubstore.holders import holder as _holder
from hubstore.save_hooks import Refused, answer_details, kept_clash
from hubstore.secret_checks import secret_gate, with_secrets
from hubstore.revisions import _check_manifest, _commit, _conflict, _duplicate, _merge_base, _merge_info, _merge_refused, _merged
from hubstore.settings import MAX_CHECKPOINT, MAX_FILE, MAX_FILES
from hubstore.textpatch import PatchError, apply_diff, deletes_file, replace, unified_lines

MAX_EDITS=500; MAX_PREVIEW=60000
MAX_GROWTH=MAX_CHECKPOINT   # characters all the replacements of one save may add together: "all": true over a short `old` cannot fill the hub's memory
KINDS=(('old','replace'),('diff','diff'),('content','content'),('hash','hash'),('delete','delete'))
def _kind(i,edit):
 if not isinstance(edit,dict): raise ValueError(f'Edit {i}: each edit is an object with a path')
 clean_path(edit.get('path'))
 found=[name for key,name in KINDS if key in edit]
 if len(found)!=1: raise ValueError(f"Edit {i} ({edit.get('path')}): give exactly one of old (with new), diff, content, hash or delete")
 kind=found[0]
 if kind=='replace' and 'new' not in edit: raise ValueError(f"Edit {i} ({edit['path']}): old needs new (\"\" deletes the text)")
 if kind=='content' and not isinstance(edit['content'],str): raise ValueError(f"Edit {i} ({edit['path']}): content is the whole file as text")
 if kind=='hash': _check_hash(edit['hash'])
 if kind=='delete' and edit['delete'] is not True: raise ValueError(f"Edit {i} ({edit['path']}): delete must be true")
 return kind
def _text(c,h,path):
 """The current text of a stored file. Binary files and files stored in parts cannot be patched."""
 row=c.execute('SELECT data FROM blobs WHERE hash=?',(h,)).fetchone()
 if not row: raise ValueError(f'{path}: stored in parts (too large to patch); replace it with upload_part and a hash edit')
 data=bytes(row[0])
 try:
  if b'\x00' in data: raise UnicodeDecodeError('utf-8',b'',0,1,'NUL byte')
  return data.decode('utf-8')
 except UnicodeDecodeError: raise ValueError(f'{path}: not a UTF-8 text file; send it whole (content, or upload_part and a hash edit)') from None
def _apply(c,manifest,edits,base=None,others=frozenset()):
 """Apply every edit in order to a copy of the manifest. Returns (manifest, {path: new text}, {path: what was done}, conflicts, merged paths).
 `base` and `others` come with merge=true: `manifest` is then the latest revision, `base` the caller's, and `others` the paths someone else
 changed since. An edit to one of those applies to the newer text when it still fits there (an exact text that still occurs once, diff hunks
 that still match, a whole new text merged line by line) and otherwise becomes a conflict; delete and hash edits to them always do."""
 manifest=dict(manifest); texts={}; done={}; conflicts=[]; merged=set(); stuck=set(); room=[MAX_GROWTH]   # characters replacements may still add
 def clash(i,path,why): conflicts.append(_conflict(path,why,base,manifest,i)); stuck.add(path)
 for i,edit in enumerate(edits,1):
  kind=_kind(i,edit); path=edit['path']
  if path in stuck: continue
  theirs=path in others
  try:
   if kind=='delete':
    if theirs:
     if path in manifest: clash(i,path,'changed by others since your base; deleting it would drop their change')
     else: done[path]='already deleted by others'
     continue
    if path not in manifest: raise ValueError(f'{path}: not in this revision, nothing to delete')
    manifest.pop(path); texts.pop(path,None); done[path]='deleted'; continue
   if kind=='hash':
    if theirs and edit['hash']!=manifest.get(path): clash(i,path,'changed by others since your base, and a file sent by hash (binary or stored in parts) is not merged'); continue
    manifest[path]=edit['hash']; texts.pop(path,None); done[path]='replaced (uploaded file)'; continue
   if kind=='content':
    text=edit['content']
    if theirs:   # merged against their newer text, so a whole new text never drops their change
     text,why=_merged(c,path,base,manifest,text)
     if why: clash(i,path,why); continue
     merged.add(path)
    texts[path]=text; done.setdefault(path,'written' if path in manifest else 'added'); continue
   if path not in texts:
    if theirs and path not in manifest: clash(i,path,'deleted by others since your base'); continue
    if path not in manifest: raise ValueError(f'{path}: not in this revision; add it with content')
    texts[path]=_text(c,manifest[path],path)
   if theirs and kind=='replace' and edit.get('all',False): clash(i,path,'changed by others since your base; "all": true is not merged (send each replacement on its own)'); continue
   try:
    if kind=='replace':
     before=len(texts[path]); texts[path],n=replace(texts[path],edit['old'],edit['new'],edit.get('all',False),limit=before+room[0]); what=f'{n} replacement(s)'
     room[0]-=max(0,len(texts[path])-before)
    else:
     texts[path],n=apply_diff(texts[path],edit['diff']); what=f'{n} hunk(s)'
     if deletes_file(edit['diff']):   # 1.154.0: a diff to /dev/null removes the file; only a real deletion counts as removed
      if texts[path]: raise PatchError('the diff removes the file (+++ /dev/null) but leaves lines in it: send {"delete": true} or a diff of every line')
      if theirs: clash(i,path,'changed by others since your base; deleting it would drop their change'); continue
      manifest.pop(path,None); texts.pop(path,None); done[path]='deleted'; continue
   except PatchError as e:
    if not theirs: raise
    clash(i,path,f'changed by others since your base, and this edit no longer fits their version: {e}'); continue
   if theirs: merged.add(path)
   done[path]=what if path not in done else done[path]+', '+what
  except PatchError as e: raise ValueError(f'Edit {i} ({path}): {e}') from None
  except ValueError as e:
   if theirs and not str(e).startswith('Edit '): clash(i,path,str(e)); continue
   raise
 for path in stuck: texts.pop(path,None)
 return manifest,texts,done,conflicts,sorted(merged-stuck)
def _preview(c,old_manifest,texts,limit=MAX_PREVIEW):
 """Unified diff of the text changes, for dry_run (cut at `limit` characters)."""
 out=[]
 for path in sorted(texts):
  try: before=_text(c,old_manifest[path],path) if path in old_manifest else ''
  except ValueError: before=''   # a binary file rewritten as text: show only the new text
  out+=unified_lines(before.splitlines(True),texts[path].splitlines(True),'a/'+path,'b/'+path)
  if out and not out[-1].endswith('\n'): out.append('\n')
 text=''.join(out)
 return text if len(text)<=limit else text[:limit]+f'\n… diff cut at {limit} characters'
def patch_files(project_id: str,base_revision: int,summary: str,edits: list[dict],prompt: str='',next_steps: str='',model: str='',device: str='',event_id: str='',dry_run: bool=False,merge: bool=False,session: str='',auth: str=''):
 """Save a new revision that changes only PART of some files, so a small change is not resent whole. Get the current revision first (get_project);
 the save is refused when the project moved on since base_revision, so saves never overlap. `edits` is a list applied in order, each with a `path` and one of:
 {"old": exact text, "new": replacement} (old must occur once; add "all": true to replace every one), {"diff": unified diff of this file (diff -u /
 git diff format)}, {"content": the whole file as text} (new or rewritten text file), {"hash": SHA-256 of a file sent with upload_part} (large or
 binary file), {"delete": true}. Several edits may change the same file. dry_run=true checks every edit and returns the resulting diff without saving.
 merge=true: when the project moved on since base_revision, apply the edits to the latest revision instead of refusing: files nobody else changed
 save as usual; for a file someone else changed, "old" must still occur exactly once, a diff's hunks must still match and "content" is merged line
 by line; delete and hash edits to such a file are refused. All or nothing: a conflict saves nothing and lists each file with its current hash.
 The answer adds merged_over and others_changed (pull those with changes_since). session: your agent session id (the one you give agent_status).
 Text files must be UTF-8. Returns the new revision and what changed in each file. When project_rule says removals_need_yes, a key's
 {"delete": true} edit is refused until the owner allows removals in the portal. Possible secrets the edits add, or in summary, prompt and
 next_steps, are warned about (`secrets` in the answer) or refused, by the hub's secret checks (project_rule says which: secret_checks)."""
 if not isinstance(summary,str) or not summary.strip(): raise ValueError('A summary is required')
 if not isinstance(base_revision,int) or isinstance(base_revision,bool): raise ValueError('Integer base_revision required')
 if not isinstance(edits,list) or not edits or len(edits)>MAX_EDITS: raise ValueError(f'edits must list 1 to {MAX_EDITS} edits')
 if not isinstance(merge,bool) or not isinstance(dry_run,bool): raise ValueError('merge and dry_run must be true or false')
 metadata=dict(summary=summary,prompt=prompt,next_steps=next_steps,model=model,device=device,event_id=event_id)
 if any(not isinstance(v,str) or len(v)>200000 for v in metadata.values()): raise ValueError('Invalid checkpoint text')
 removal_gate(project_id,auth,removal_what_patch(edits),dry_run)   # removals may need the owner's yes (hubstore/removal_guard.py)
 noted=secret_gate('saves',auth,dict(summary=summary,prompt=prompt,next_steps=next_steps),project_id) if auth else {}   # its notes; the files are checked in _commit
 try: return _patch_files(project_id,base_revision,edits,metadata,noted,dry_run,merge,session,auth)
 except Refused as e: raise kept_clash(e) from None   # a merged save refused on clashing lines may be kept for a person to settle (1.96.0)
def _clash_payload(c,base,edits,ctx):
 """What a merged save that clashed meant to save, for hubstore/clashes.py: each file it touched as these edits leave it on top of its own base
 revision (bytes, or None when deleted), with the base's hash. None when the edits do not apply to their own base either, or a file is stored
 in parts: then there is nothing a person could settle."""
 try:
  manifest,texts,done,_,_=_apply(c,base,edits)
  files={}
  for path in done:
   if path in texts: files[path]=texts[path].encode('utf-8')
   elif path not in manifest: files[path]=None
   else:
    row=c.execute('SELECT data FROM blobs WHERE hash=?',(manifest[path],)).fetchone()
    if not row: return None
    files[path]=bytes(row[0])
  return dict(ctx,files=files,base={path:base.get(path) for path in files})
 except (ValueError,PatchError): return None
def _patch_files(project_id,base_revision,edits,metadata,noted,dry_run,merge,session,auth):
 with connect() as c:
  unlimited=bool(c.execute('SELECT 1 FROM project_limits WHERE project=?',(project_id,)).fetchone())
  if not dry_run: c.execute('BEGIN IMMEDIATE')
  p=project(c,project_id); who=_holder(auth,session,c=c)
  dup=None if dry_run else _duplicate(c,project_id,metadata['event_id'])
  if dup: return dup
  base,current,others=_merge_base(c,p,base_revision,merge,'read the files again at that revision and redo the edits')
  manifest,texts,done,conflicts,merged=_apply(c,current,edits,base,others)
  info=_merge_info(p,base_revision,others,{e.get('path') for e in edits},merged)
  if conflicts:
   if dry_run: return {'dry_run':True,'would_merge':False,'conflicts':conflicts,'changed':done,**info}
   err=_merge_refused(p['revision'],base_revision,conflicts)
   err.keep=_clash_payload(c,base,edits,dict(project=project_id,base_rev=base_revision,against_rev=p['revision'],auth=auth,session=session,metadata=metadata,source='save'))
   raise err
  data={path:text.encode('utf-8') for path,text in texts.items()}
  uploaded={path:h for path,h in manifest.items() if path in done and path not in data and done[path].startswith('replaced')}
  sizes=_sizes(c,uploaded.values())
  missing=sorted(path for path,h in uploaded.items() if h not in sizes)
  if missing: raise ValueError('Files not uploaded yet (finish upload_part first): '+', '.join(missing[:20]))
  total=sum(len(b) for b in data.values())+sum(sizes[h] for h in set(uploaded.values()))
  if not unlimited and (any(len(b)>MAX_FILE for b in data.values()) or any(sizes[h]>MAX_FILE for h in set(uploaded.values())) or total>MAX_CHECKPOINT): raise ValueError(f'Limit: {MAX_FILE>>20} MiB per file, {MAX_CHECKPOINT>>20} MiB per checkpoint')
  for path,b in data.items(): manifest[path]=hashlib.sha256(b).hexdigest()
  _check_manifest(manifest)
  if len(manifest)>MAX_FILES: raise ValueError(f'Project exceeds {MAX_FILES} files')
  if dry_run: return {'dry_run':True,'would_be_revision':p['revision']+1,'files':len(manifest),'changed':done,'diff':_preview(c,current,texts),**({'would_merge':True} if info else {}),**info}
  for path,b in data.items(): c.execute('INSERT OR IGNORE INTO blobs(hash,data,created) VALUES(?,?,?)',(manifest[path],b,time.time()))
  if info: metadata=dict(metadata,merged_base=base_revision)
  rev=p['revision']+1; warnings=_commit(c,project_id,rev,metadata,manifest,auth,holder=who)
 return with_secrets({'revision':rev,'files':len(manifest),'changed':done,'hashes':{path:manifest[path] for path in done if path in manifest},**info,**answer_details(warnings)},noted)
def _load(row): return json.loads(row[0]) if row else {}
