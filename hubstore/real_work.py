"""The newest real work of a project (hub 1.307.0, docs/start-pages.md, "Which save counts"): what "Continue this project", the project cards, brief_me
and project_state say was done last and what comes next.

The hub saves by itself too: it brings the start page up to date, merges pending notes, and has an agent refresh the README after a version rise. Such a
save is the newest revision, but it is not where the work stands: it says nothing about the work and names no next step. They are told apart by fields
and never by their words: the hub's own saves by the device and the event id they are written with (HOUSEKEEPING in hubstore/revisions.py), a README
refresh by the board task its save came from, which was put on the board by the README refresh itself (board_tasks.created_by)."""
import json

RW_LOOK=60   # how many revisions back are looked at
def rw_hub_own(meta):
 """A save the hub made by itself on top of someone's: its start page, or merged notes."""
 from hubstore.revisions import HOUSEKEEPING
 return meta.get('device')=='AI Hub' and str(meta.get('event_id') or '').startswith(HOUSEKEEPING)
def _rw_readme(c,meta):
 """Did this save come from a board task the README refresh put there? By the hand-off its event id names, or the worker's change that landed."""
 ev=str(meta.get('event_id') or ''); kind,_,rest=ev.partition('-'); hid=rest.split('/',1)[0]
 if kind not in ('task','worker','change') or not hid: return False
 try:
  if kind=='change':
   r=c.execute('SELECT id FROM prompt_handoffs WHERE worker_proposal=? LIMIT 1',(hid,)).fetchone()
   if not r: return False
   hid=r[0]
  from hubstore.work_log import _task_of_handoff
  t=_task_of_handoff(c,hid); r=t and c.execute('SELECT created_by FROM board_tasks WHERE id=?',(t['id'],)).fetchone()
  return bool(r and r[0]=='readme-refresh')
 except Exception: return False   # a hub whose board is not there: the save counts as work
def rw_is_undo(meta):
 """The portal's own Undo (1.312.6): its save is called "Undo: " and the title of the save it undoes, and its event id says that the portal made it."""
 ev=str(meta.get('event_id') or ''); return ev.startswith('portal-') and not ev.startswith('portal-edit-') and str(meta.get('summary') or '').startswith('Undo: ')   # not a save from the editor, whose words are a person's
def rw_undone(undo,meta):
 """Does this save count for nothing: an Undo, or what one undid? Ask for each save, newest first; `undo` is a dict of the caller's, empty at the start, that remembers what is still
 to be found. The title of an Undo is cut at 300 letters, so a long one is known by its first 294."""
 said=str(meta.get('summary') or '')
 if rw_is_undo(meta): undo[said[6:]]=undo.get(said[6:],0)+1; return True
 title=said if said in undo else said[:294] if len(said)>294 else ''
 if not undo.get(title): return False
 undo[title]-=1; return True
def rw_upkeep(c,meta): return rw_hub_own(meta) or _rw_readme(c,meta)
def real_work(c,project_id,revision):
 """What was done last and what comes next as of `revision`: {'done','prompt','next'}, each {'revision','created','text','meta'} or None. done is the newest save that
 is real work; prompt and next come from the newest such save that has one (a save that names no next step does not take the last one away)."""
 out=dict(done=None,prompt=None,next=None); undo={}
 for r in c.execute('SELECT revision,created,metadata FROM checkpoints WHERE project=? AND revision<=? ORDER BY revision DESC LIMIT ?',(project_id,revision,RW_LOOK)):
  m=json.loads(r['metadata'])
  if rw_undone(undo,m) or rw_upkeep(c,m): continue
  for k,text in (('done',str(m.get('summary') or '')),('prompt',str(m.get('prompt') or '')),('next',str(m.get('next_steps') or ''))):
   if out[k] is None and (k=='done' or text.strip()): out[k]=dict(revision=r['revision'],created=r['created'],text=text,meta=m)
  if all(out.values()): break
 return out
