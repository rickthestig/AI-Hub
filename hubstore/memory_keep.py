"""Memory housekeeping (hub 1.215.0; docs/pending/memory-housekeeping-1.215.0-2026-12-21.md, static/js/memory-keep.js): what the portal's
Memories page needs to keep hundreds of memories in order. All four are portal operations (owners'), run as the portal (author web), and
written to the audit log like memory_save and memory_delete. Agents' own tools (memory_save, memory_delete, memory_search) are unchanged.

- memory_rename: a memory under a new name in the same scope, keeping its text, its date, its author and its freshness marks (how often a
  search found it, when someone last confirmed it). A name already in use in that scope is refused. Before this, saving under a new name
  made a second memory.
- memory_move: a memory between hub-wide and a project, or between projects, keeping the same things. A name already in use where it
  goes is refused. Moving it out of a project a legal hold covers is refused like a delete; the text is put through the secret checks of
  where it goes, because a project may have its own rule and a hub-wide memory reaches every project.
- memory_batch: delete, mark as still true, or move up to MK_BATCH_MAX memories in one call. Each memory is decided by itself: the ones
  that cannot be done (a legal hold, a name in use, not found) are named with the reason and the rest are done, in one transaction. A
  delete with undo=true keeps them all under ONE undo value (hubstore/undo.py), so one Undo brings the batch back.
- memory_import: add memories from an exported file. dry_run says, for each, whether it would be added, would replace a memory that is
  there with other text, is the same already, or is refused and why; nothing is written. Without dry_run, a memory that would replace one
  is only written when the caller names it in `replace` (what the person saw and ticked), so nothing is replaced without having been
  shown. Every memory written goes through memory_save, so the secret checks, legal holds' kept copies and the limits apply as for any save.

A kept lesson (hubstore/lessons.py) names its memory, so a rename or a move is followed there and the lesson keeps counting. The meaning
index and the tidy-up queue read the live tables and follow by themselves. Earlier versions (hub 1.229.0, hubstore/memory_versions.py) follow a
rename and stay behind on a move. Plain SQL that runs on SQLite and PostgreSQL; no new table."""
import sqlite3
from hubstore.db import connect
from hubstore.holds import hold_refuse
from hubstore.lookups import project
from hubstore.memory import _mark, _memory_base, _memory_drop, _memory_name, _memory_scope, memory_save
from hubstore.memory_versions import mv_move, mv_rename
from hubstore.policy import Forbidden
from hubstore.secret_checks import secret_gate, with_secrets

MK_BATCH_MAX=500      # memories one memory_batch or memory_import call may name
MK_ACTIONS=('delete','review','move')
MK_BODY_MAX=12000

def _mk_scope(project_id,hub_wide): return '*' if hub_wide else project_id
def _mk_where(c,project_id,hub_wide):
 """Where a memory lives, in words for a message."""
 if hub_wide: return 'the hub-wide memories'
 r=c.execute('SELECT name FROM projects WHERE id=?',(project_id,)).fetchone()
 return f"the project {r[0]}" if r else 'that project'
def _mk_row(c,project_id,name,hub_wide):
 return (c.execute('SELECT * FROM hub_memories WHERE name=?',(name,)) if hub_wide else c.execute('SELECT * FROM memories WHERE project=? AND name=?',(project_id,name))).fetchone()
def _mk_taken(c,project_id,name,hub_wide):
 if _mk_row(c,project_id,name,hub_wide): raise ValueError(f'A memory named "{name}" already exists in {_mk_where(c,project_id,hub_wide)}. Pick another name, or delete that one first')
def _mk_marks_move(c,old_scope,old_name,new_scope,new_name):
 """The freshness marks follow the memory. Marks left under the new name by a memory that is gone are dropped first."""
 c.execute('DELETE FROM memory_marks WHERE scope=? AND name=?',(new_scope,new_name))
 c.execute('UPDATE memory_marks SET scope=?,name=? WHERE scope=? AND name=?',(new_scope,new_name,old_scope,old_name))
def _mk_lessons_follow(c,old,new):
 """Lessons kept as this memory (hubstore/lessons.py) keep naming it. old and new: (project_id, name, hub_wide)."""
 where,args=("target='hub_memory' AND name=?",(old[1],)) if old[2] else ("target='memory' AND project=? AND name=?",(old[0],old[1]))
 try:
  if new[2]: c.execute(f"UPDATE board_lessons SET name=?,target='hub_memory' WHERE state='accepted' AND {where}",(new[1],*args))
  else: c.execute(f"UPDATE board_lessons SET name=?,target='memory',project=? WHERE state='accepted' AND {where}",(new[1],new[0],*args))
 except sqlite3.OperationalError: pass   # a hub without the lessons module
def _mk_item(i):
 """One memory named in a list: {project_id, name, hub_wide}. Returns (project_id, name, hub_wide) or raises ValueError."""
 if not isinstance(i,dict): raise ValueError('Each memory is named as {project_id, name, hub_wide}')
 hub_wide=i.get('hub_wide',False); project_id=i.get('project_id','')
 name=_memory_name(i.get('name')); _memory_scope(project_id,hub_wide)
 return project_id,name,hub_wide
def _mk_ref(m): return dict(project_id=m[0],name=m[1],hub_wide=m[2])

def memory_rename(project_id: str,name: str,new_name: str,hub_wide: bool=False):
 """Admin (portal): give a memory another name in the same scope. Its text, its date, its author and how often it was found or confirmed
 stay. A name already in use in that scope is refused: pick another, or delete that memory first."""
 name=_memory_name(name); new_name=_memory_name(new_name); _memory_scope(project_id,hub_wide)
 if new_name==name: raise ValueError('That is already its name')
 found=secret_gate('memories','web',dict(name=new_name),'' if hub_wide else project_id)   # only the name is new; the text was checked when it was saved
 with connect() as c:
  if not hub_wide: project(c,project_id)
  c.execute('BEGIN IMMEDIATE')
  if not _mk_row(c,project_id,name,hub_wide): raise ValueError('Memory not found')
  _mk_taken(c,project_id,new_name,hub_wide)
  if hub_wide: c.execute('UPDATE hub_memories SET name=? WHERE name=?',(new_name,name))
  else: c.execute('UPDATE memories SET name=? WHERE project=? AND name=?',(new_name,project_id,name))   # a legal hold's trigger keeps the row as it was (hubstore/data_rules.py)
  scope=_mk_scope(project_id,hub_wide); _mk_marks_move(c,scope,name,scope,new_name); mv_rename(c,scope,name,new_name)
  _mk_lessons_follow(c,(project_id,name,hub_wide),(project_id,new_name,hub_wide))
 return with_secrets(dict(renamed=True,name=new_name,was=name,project_id=project_id,hub_wide=hub_wide,changed=f'{name} to {new_name}'[:80]),found)

def _mk_move_in(c,src,dst,body=None):
 """Move one memory inside the caller's transaction. src: (project_id, name, hub_wide); dst: (project_id, hub_wide). body: the text the
 secret checks saw; when the memory's text is no longer that, it is not moved. Checks first, writes last."""
 pid,name,hub=src; to_pid,to_hub=dst
 r=_mk_row(c,pid,name,hub)
 if not r: raise ValueError('Memory not found')
 if body is not None and r['body']!=body: raise ValueError('It was changed while this ran: try again')
 if not to_hub and not c.execute('SELECT 1 FROM projects WHERE id=?',(to_pid,)).fetchone(): raise ValueError('Project not found')
 if not hub: hold_refuse(c,pid,'moved out of it')   # leaving a held project is a delete there
 _mk_taken(c,to_pid,name,to_hub); mv_move(c,_mk_scope(pid,hub),name,r,_mk_scope(to_pid,to_hub),'web')
 if to_hub: c.execute('INSERT INTO hub_memories(name,body,updated,author) VALUES(?,?,?,?)',(name,r['body'],r['updated'],r['author'] if hub else 'web'))
 else: c.execute('INSERT INTO memories(project,name,body,updated) VALUES(?,?,?,?)',(to_pid,name,r['body'],r['updated']))
 if hub: c.execute('DELETE FROM hub_memories WHERE name=?',(name,))
 else: c.execute('DELETE FROM memories WHERE project=? AND name=?',(pid,name))
 _mk_marks_move(c,_mk_scope(pid,hub),name,_mk_scope(to_pid,to_hub),name)
 _mk_lessons_follow(c,(pid,name,hub),(to_pid,name,to_hub))
def _mk_body(project_id,name,hub_wide):
 with connect() as c:
  r=_mk_row(c,project_id,name,hub_wide)
  if not r: raise ValueError('Memory not found')
  return r['body']
def memory_move(project_id: str,name: str,hub_wide: bool=False,to_project_id: str='',to_hub_wide: bool=False):
 """Admin (portal): move a memory to another scope: from a project to the hub-wide memories (to_project_id "" and to_hub_wide true),
 from hub-wide to a project, or from one project to another. Its name, text, date and how often it was found or confirmed stay. A name
 already in use where it goes is refused, and so is moving it out of a project a legal hold covers. The text goes through the secret
 checks of where it goes."""
 name=_memory_name(name); _memory_scope(project_id,hub_wide); _memory_scope(to_project_id,to_hub_wide)
 if (project_id,hub_wide)==(to_project_id,to_hub_wide): raise ValueError('It is already there')
 body=_mk_body(project_id,name,hub_wide)
 found=secret_gate('memories','web',dict(name=name,body=body),'' if to_hub_wide else to_project_id)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _mk_move_in(c,(project_id,name,hub_wide),(to_project_id,to_hub_wide),body)
 return with_secrets(dict(moved=True,name=name,project_id=to_project_id,hub_wide=to_hub_wide,was=dict(project_id=project_id,hub_wide=hub_wide)),found)

def memory_batch(action: str,items: list,to_project_id: str='',to_hub_wide: bool=False,undo: bool=False):
 """Admin (portal): one action on several memories. action delete, review (mark each as still true) or move (to to_project_id, or
 hub-wide with to_project_id "" and to_hub_wide true). items: up to 500 of {project_id, name, hub_wide}. Each memory is decided by
 itself: `done` lists the ones it was done to and `failed` the rest, each with `why` (a legal hold, a name already in use there, not
 found, the secret checks). delete with undo=true keeps all of them under one `undo` value for undo_restore (hub 1.214.0)."""
 if action not in MK_ACTIONS: raise ValueError(f"action is one of {', '.join(MK_ACTIONS)}")
 if not isinstance(items,list) or not items or len(items)>MK_BATCH_MAX: raise ValueError(f'Name 1 to {MK_BATCH_MAX} memories')
 if not isinstance(undo,bool): raise ValueError('undo must be true or false')
 want=list(dict.fromkeys(_mk_item(i) for i in items)); done=[]; failed=[]; token=''; warned=[]
 fail=lambda m,why: failed.append(dict(_mk_ref(m),why=str(why)))
 bodies={}
 if action=='move':
  _memory_scope(to_project_id,to_hub_wide)
  for m in want:   # the secret checks run before the transaction (they read their own settings), on the text as it is now
   if (m[0],m[2])==(to_project_id,to_hub_wide): fail(m,'It is already there'); continue
   try:
    bodies[m]=_mk_body(*m); got=secret_gate('memories','web',dict(name=m[1],body=bodies[m]),'' if to_hub_wide else to_project_id)
    if got: warned.append(got)
   except ValueError as e: fail(m,e)
  want=[m for m in want if m in bodies]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  for m in want:
   pid,name,hub=m
   try:
    if action=='move': _mk_move_in(c,m,(to_project_id,to_hub_wide),bodies[m])
    else:
     if not _mk_row(c,pid,name,hub): raise ValueError('Memory not found')
     if action=='review': _mark(c,_mk_scope(pid,hub),[name],'reviewed')
     else:
      if not hub: hold_refuse(c,pid,'deleted')   # 1.55.0: legal holds, as memory_delete
      _,token=_memory_drop(c,pid,name,hub,'web',undo,token)
   except ValueError as e: fail(m,e); continue   # Held is a ValueError; each check comes before the first write
   done.append(_mk_ref(m))
 words={'delete':'deleted','review':'marked still true','move':'moved'}[action]
 out=dict(action=action,done=done,failed=failed,count=len(done),changed=(f"{words} {len(done)}: "+', '.join(d['name'] for d in done))[:80] if done else '')
 if token and done: out['undo']=token
 for got in warned: out=with_secrets(out,got)
 return out

def _mk_import_item(i):
 if not isinstance(i,dict): raise ValueError('Each memory is {name, body, hub_wide, project_id}')
 project_id,name,hub_wide=_mk_item(i); body=i.get('body')
 if not isinstance(body,str) or not body.strip() or len(body)>MK_BODY_MAX: raise ValueError(f'Its text must be 1 to {MK_BODY_MAX} characters')
 return project_id,name,hub_wide,body
def memory_import(items: list,replace: list | None=None,dry_run: bool=False):
 """Admin (portal): add memories from a file exported on the Memories page. items: up to 500 of {name, body, hub_wide, project_id}.
 Each answer row says what happens to it: add (new), replace (a memory with that name is there with other text), same (it is there with
 this text), or refused with `why` (a bad name or text, an unknown project, the secret checks). dry_run true writes nothing and only
 says so: show that to the person. Without it, a memory that would replace one is written only when `replace` names it ({project_id,
 name, hub_wide}); otherwise it is left as it is and answered as kept. dry_run gives each such memory's `base`; named with it in `replace`,
 it is refused when it changed after the preview. Every memory written is saved like any other (memory_save)."""
 if not isinstance(items,list) or not items or len(items)>MK_BATCH_MAX: raise ValueError(f'A file holds 1 to {MK_BATCH_MAX} memories')
 if not isinstance(dry_run,bool): raise ValueError('dry_run must be true or false')
 if replace is not None and (not isinstance(replace,list) or len(replace)>MK_BATCH_MAX): raise ValueError('replace is a list of the memories to replace')
 over={_mk_item(i):i.get('base') for i in (replace or [])}
 rows=[]; seen=set()
 for n,i in enumerate(items):
  ref=dict(name=str(i.get('name') or '')[:160] if isinstance(i,dict) else '',project_id=i.get('project_id','') if isinstance(i,dict) and isinstance(i.get('project_id',''),str) else '',
   hub_wide=bool(i.get('hub_wide')) if isinstance(i,dict) else False)
  try:
   pid,name,hub,body=_mk_import_item(i); ref=dict(name=name,project_id=pid,hub_wide=hub)
   if (pid,name,hub) in seen: raise ValueError('The file has this memory twice: the first one counts')
   seen.add((pid,name,hub))
   with connect() as c:
    if not hub and not c.execute('SELECT 1 FROM projects WHERE id=?',(pid,)).fetchone(): raise ValueError('This hub has no such project')
    old=_mk_row(c,pid,name,hub)
   plan='add' if not old else 'same' if old['body']==body else 'replace'
   if dry_run:
    got=secret_gate('memories','web',dict(name=name,body=body),'' if hub else pid) if plan!='same' else {}   # raises when the checks would refuse it
    rows.append(dict(ref,outcome=plan,**({'base':_memory_base((old['body'],))} if plan=='replace' else {}),**({'warnings':got['warnings']} if got else {}))); continue
   if plan=='same': rows.append(dict(ref,outcome='same')); continue
   if plan=='replace' and (pid,name,hub) not in over: rows.append(dict(ref,outcome='kept',why='A memory with this name is there with other text, and it was not ticked to be replaced')); continue
   seen_base=over.get((pid,name,hub)) if plan=='replace' else None   # what the preview showed; without it, what is there now
   got=memory_save(pid,name,body,hub,'web',base=seen_base if seen_base is not None else _memory_base((old['body'],) if old else None))
   rows.append(dict(ref,outcome='added' if plan=='add' else 'replaced',**({'warnings':got['warnings'],'secrets':got['secrets']} if got.get('secrets') else {})))
  except (ValueError,Forbidden) as e: rows.append(dict(ref,outcome='refused',why=str(e)))
 counts={}
 for r in rows: counts[r['outcome']]=counts.get(r['outcome'],0)+1
 out=dict(dry_run=dry_run,items=rows,counts=counts,changed='' if dry_run else f"added {counts.get('added',0)}, replaced {counts.get('replaced',0)}")
 secrets=[s for r in rows for s in r.get('secrets',())]
 if secrets: out['secrets']=secrets[:20]; out['warnings']=[w for r in rows for w in r.get('warnings',())][:20]
 return out
