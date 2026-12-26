"""Several small things of the Approvals inbox decided at once (hub 1.263.0, docs/decision-inbox.md): lessons and suggestions (kind lesson) and changes to hub-wide
memories (kind memory). Everything else there, a deploy, a change, a removal, a person, stays one at a time.

One request with the items; each is decided by the function that decides a single one (approvals._approve and _decline), so rights, checks, the audit and the
Recently decided list are the same, and one that fails leaves the others alone and says why. A Keep holds for what was on the screen: an item that changed since
(another `at`) is left out. So is one that looks like planted instructions, one that would replace a memory which changed meanwhile, and one that deletes a memory:
those are looked at by themselves. What is dropped together comes back with one Undo, for as long as a single one does; a dropped memory change has none, as a
single one has none, and neither has a Keep."""
from hubstore.approvals import _approve, _decline, _decided, approvals_inbox
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.undo import undo_token

AM_KINDS=('lesson','memory')
AM_MOST=100

def am_why_not(c,item):
 """Why this waiting item is not kept together with others, or ''."""
 if item['kind']=='lesson':
  from hubstore.planted_marks import planted_look
  found=planted_look(c,[('',(item.get('name') or '')+'\n'+(item.get('text') or ''))],'memory')
  return 'It looks like planted instructions ('+', '.join(dict.fromkeys(f['why'] for f in found))+'). Look at it by itself' if found else ''
 if item.get('planted'): return 'It is marked as possible planted instructions. Look at it by itself'
 if item.get('action')=='delete': return 'It deletes a memory. Look at it by itself'
 return 'The memory changed after this was proposed. Look at it by itself' if item.get('stale') else ''
def _am_items(items):
 if not isinstance(items,list) or not 1<=len(items)<=AM_MOST: raise ValueError(f'items is a list of 1 to {AM_MOST} items from the approvals inbox')
 out=[]
 for x in items:
  x=dict(id=x) if isinstance(x,str) else x
  if not isinstance(x,dict) or not isinstance(x.get('id'),str): raise ValueError('Each item has its id from the approvals inbox')
  if x['id'].partition(':')[0] not in AM_KINDS: raise ValueError('Only lessons, suggestions and memory changes are decided together')
  if x['id'] not in (y['id'] for y in out): out.append(x)
 return out
def _am_who(actor):
 from hubstore.admins import ROLE_LABELS
 return 'You (portal)' if not actor else f"{actor['name']} ({ROLE_LABELS.get(actor['role'],'admin').lower()})"
def _am_run(items,decide,look):
 waiting={i['id']:i for i in approvals_inbox()['waiting'] if i['kind'] in AM_KINDS}; done=[]; failed=[]
 for x in items:
  item=waiting.get(x['id']); why=''
  if not item: why='It no longer waits: it was decided already, or it changed since'
  elif look:
   if x.get('at') is not None and x['at']!=item['at']: why='It changed since the list was loaded. Look at it again'
   else:
    with connect() as c: why=am_why_not(c,item)
  if not why:
   try: decide(x['id'],item)
   except (ValueError,PermissionError) as e: why=_cut(str(e),300)
  if why: failed.append(dict(id=x['id'],what=_cut((item or {}).get('name') or (item or {}).get('what') or '',160),why=why))
  else: done.append(x['id'])
 return dict(done=done,failed=failed)
def approvals_keep_many(items: list,_actor=None):
 """Admin (portal), fresh sign-in only: say yes to several lessons, suggestions and hub-wide memory changes of the approvals inbox at once (1 to 100 items, each
 {id, at} as approvals_inbox gave it). Each is kept as approval_approve keeps it. Answers which ones were (done) and which not, each with why (failed)."""
 by=_am_who(_actor)
 return _am_run(_am_items(items),lambda id,item: _approve(id,0,by,_actor),True)
def approvals_drop_many(items: list,_actor=None):
 """Admin (portal): say no to several of them at once. undo: the one value that undo_restore takes within an hour for every lesson and suggestion among them;
 a declined memory change is gone, as after approval_decline (no_undo: how many)."""
 from hubstore.lessons import _decide
 by=_am_who(_actor); token=undo_token('many'); kept=[]; gone=[]
 def drop(id,item):
  if item['kind']!='lesson': _decline(id,by,_actor); gone.append(id); return
  _decided(_decide(id.partition(':')[2],'declined',by,_actor,token),'declined',by); kept.append(id)
 out=_am_run(_am_items(items),drop,False)
 return dict(out,no_undo=len(gone),**({'undo':token} if kept and (not _actor or _actor.get('role')=='owner') else {}))   # an Undo is the owners', as for one lesson
