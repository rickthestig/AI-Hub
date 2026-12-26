"""Skill and memory review in the approvals inbox (hub 1.52.0; docs/pending/ai-context-content-review.md). The rules and the queue are in
hubstore/review_rules.py; this module puts each waiting change in the approvals inbox (kinds skill and memory), shows what approving it would
change, applies it on a yes and sends the approvals alert when something new waits.

- Items: a skill version says which version it would become (or that it is a new skill), its changelog, how many files, and stale when another
  version was published after it was proposed. A hub-wide memory change says whether it adds, changes or deletes the memory, and stale when the
  memory changed after it was proposed. Either way the diff is worked out when it is asked for, against what is there now, so it always shows
  exactly what a yes would do.
- review_diff (portal) and review_diff_mine (a hub maintainer's own page): per file, added, removed or changed with a unified diff.
- A yes: a skill version is stored as the next version, with the key that proposed it as its author, so skill sync then delivers it; a memory
  change is saved or deleted with the proposing key as its author. A no drops the change. Both are kept in approval_decisions and, through
  /api/rpc, in the audit trail.
- Who decides: the owner, a co-owner and a security admin in the portal (approval_approve, a fresh sign-in); on a multi-user hub whose
  approvals_by is maintainers, a person whose hub-wide role is maintainer on their own page, never for their own change.
- The alert: the approvals alert, once per new waiting change (a change proposed again replaces the waiting one quietly). It names who asked
  and the skill or memory, never its text."""
import difflib, json, time
from hubstore.approvals import _gone, approvals_decider, approvals_mine, approvals_mine_source, approvals_source
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.holders import _key_label
from hubstore.lookups import _key_person
from hubstore.memory import _memory_base, _memory_drop, _memory_row, _memory_write
from hubstore.notify import notify_wanted, notify_wanted_people
from hubstore.notify_send import notify_event
from hubstore.places import place_decision
from hubstore.planted_marks import planted_approved, planted_new, planted_plain, planted_ready, planted_skill
from hubstore.policy import Forbidden
from hubstore.review_rules import ITEM_KINDS, REVIEW_HOOKS
from hubstore.skills import _skill_blob, _skill_store
from hubstore.teamwork import _teamwork_values

DIFF_MAX_LINES=3000    # per file; a longer diff is cut (truncated)
REVIEW_WHERE={'skill':'Skill store','memory':'Hub-wide memories'}
DIFF_SOURCES={}   # hub 1.93.0: kind -> function(ref) giving the same diff shape for another kind of waiting change (hubstore/proposals.py: change)

def _review_latest(c,name):
 r=c.execute('SELECT latest FROM skills WHERE name=?',(name,)).fetchone()
 return r[0] if r else 0
def _memory_now(c,name):
 r=c.execute('SELECT body FROM hub_memories WHERE name=?',(name,)).fetchone()
 return r
def _review_item(c,r):
 """(inbox item, the key that proposed it) for one content_reviews row."""
 name=r['name']
 if r['kind']=='skill':
  body=json.loads(r['body']); latest=_review_latest(c,name); base=int(r['base'] or 0)
  what=f'publish version {latest+1} of the skill {name}' if latest else f'publish the new skill {name}'
  extra=dict(name=name,action='publish',based_on=base,latest=latest,stale=base!=latest,files=len(body.get('files') or {}))
  summary=body.get('changelog') or body.get('description') or ''
  found=_review_marks(c,name,latest,body)
 else:
  now=_memory_now(c,name)
  what=(f'delete the hub-wide memory {name}' if r['action']=='delete' else f'change the hub-wide memory {name}' if now else f'add the hub-wide memory {name}')
  extra=dict(name=name,action=r['action'],stale=_memory_base(now)!=r['base'],exists=bool(now))
  summary='' if r['action']=='delete' else ' '.join(r['body'].split())
  found=planted_new(c,{name:r['body']},{name:now[0]} if now else {},'memory') if r['action']!='delete' else []
 if found:   # 1.234.0: signs of planted instructions in what a yes would bring (hubstore/planted_marks.py), named on every screen that asks
  extra['planted']=planted_plain(found); what+=f" (marked: {', '.join(dict.fromkeys(f['why'] for f in found))})"
 return dict(id=f"{r['kind']}:{r['id']}",project='',project_name=REVIEW_WHERE[r['kind']],what=what,asked_by=_key_label(c,r['key']),at=r['at'],
             summary=_cut(summary,200),decide=['approve','decline'],**extra),r['key']
def _review_marks(c,name,latest,body):
 r=c.execute('SELECT files,changelog FROM skill_versions WHERE name=? AND version=?',(name,latest)).fetchone() if latest else None
 return planted_new(c,planted_skill(body.get('files') or {},body.get('changelog')),planted_skill(json.loads(r['files']),r['changelog']) if r else {},'skill',notes=True)
def _review_rows(c,kind): return c.execute('SELECT * FROM content_reviews WHERE kind=? ORDER BY at,id',(kind,)).fetchall()
def _review_items(kind):
 with connect() as c: return [_review_item(c,r)[0] for r in _review_rows(c,kind)]
def _review_mine(kind):
 def items(c,person,keys):
  """A hub maintainer decides other people's skill and memory changes, never their own."""
  if person['role']!='maintainer': return []
  return [item for item,key in (_review_item(c,r) for r in _review_rows(c,kind)) if key not in keys]
 return items

# ---- what a yes would change --------------------------------------------------------------------------------------------------------------
def _udiff(old,new,path):
 lines=list(difflib.unified_diff(old.splitlines(),new.splitlines(),'a/'+path,'b/'+path,n=3,lineterm=''))
 cut=len(lines)>DIFF_MAX_LINES
 return '\n'.join(lines[:DIFF_MAX_LINES])+'\n' if lines else '',cut
def _review_sides(c,r):
 """({path: text} now, {path: text} a yes would leave) of one waiting skill version or memory change."""
 if r['kind']=='skill':
  body=json.loads(r['body']); latest=_review_latest(c,r['name'])
  return json.loads(_skill_blob(c,r['name'],latest) or '{}') if latest else {},body.get('files') or {}
 now=_memory_now(c,r['name'])
 return {r['name']:now[0]} if now else {},{} if r['action']=='delete' else {r['name']:r['body']}
def _review_diff(c,r):
 item,_=_review_item(c,r); old,new=_review_sides(c,r)
 files=[]; out=dict(added=[],removed=[],changed=[])
 for path in sorted(set(old)|set(new)):
  if old.get(path)==new.get(path): continue
  status='added' if path not in old else 'removed' if path not in new else 'changed'
  diff,cut=_udiff(old.get(path,''),new.get(path,''),path)
  out[status].append(path); files.append(dict(path=path,status=status,diff=diff,truncated=cut))
 if item.get('planted'): item['planted']=planted_plain(item['planted'],planted_skill(new,json.loads(r['body']).get('changelog')) if r['kind']=='skill' else new)   # with what is hidden made visible, for whoever decides
 return dict(item,**out,unchanged=sum(1 for p in old if p in new and old[p]==new[p]),files=files,
             changelog=json.loads(r['body']).get('changelog','') if r['kind']=='skill' else '')
def _review_ref(id):
 if not isinstance(id,str) or ':' not in id: raise ValueError('Name a skill or memory change from the approvals inbox (its id, such as skill:… or memory:…)')
 kind,ref=id.split(':',1)
 if kind not in ITEM_KINDS or not ref: raise ValueError('Name a skill or memory change from the approvals inbox (its id, such as skill:… or memory:…)')
 return kind,ref
def review_diff(id: str):
 """Admin (portal): what approving one waiting skill version or hub-wide memory change would change, against what is there now: the item
 (with stale when something changed after it was proposed), the paths added, removed and changed, and files: each changed path with its
 status and a unified diff (truncated when cut). A memory change has one path, the memory's name. A proposed change to a project (change:…,
 hub 1.93.0) is shown against the project's latest revision, with conflicts when it no longer applies there."""
 if isinstance(id,str) and id.split(':',1)[0] in DIFF_SOURCES and ':' in id and id.split(':',1)[1]: return DIFF_SOURCES[id.split(':',1)[0]](id.split(':',1)[1])
 kind,ref=_review_ref(id)
 with connect() as c:
  r=c.execute('SELECT * FROM content_reviews WHERE id=? AND kind=?',(ref,kind)).fetchone()
  if not r: raise _gone()
  return _review_diff(c,r)
def review_diff_mine(key,id):
 """A hub maintainer's own page: the same diff, for a change they may decide (approvals_mine); a project maintainer's, for a proposed change."""
 if not (isinstance(id,str) and id.split(':',1)[0] in DIFF_SOURCES): kind,ref=_review_ref(id)
 mine=approvals_mine(key)
 if not mine['allowed']: raise Forbidden(mine['why'])
 if not any(i['id']==id for i in mine['waiting']): raise ValueError('No such request waiting for your yes: it may have been decided already, or it is not yours to decide')
 return review_diff(id)

# ---- deciding -----------------------------------------------------------------------------------------------------------------------------
def review_decide(ref,decision,by,actor=None):
 """approvals._approve and _decline: a yes stores the change as the key that proposed it; a no drops it. The roles that may call this are
 the owner, co-owners and security admins (hubstore/admins.py ROLE_OPS), and hub maintainers through approval_decide_mine."""
 with connect() as c:   # what it brings is looked at before the write lock is taken (hubstore/planted_marks.py)
  r=c.execute('SELECT * FROM content_reviews WHERE id=?',(ref,)).fetchone()
  if r: _review_item(c,r)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT * FROM content_reviews WHERE id=?',(ref,)).fetchone()
  if not r: raise _gone()
  item,key=_review_item(c,r); done={}
  if decision=='approved':
   if r['kind']=='skill':
    body=json.loads(r['body']); planted_approved(c,_review_marks(c,r['name'],_review_latest(c,r['name']),body),by)   # 1.234.0: a yes to a marked version says that its marks are fine
    got=_skill_store(c,r['name'],body['files'],body.get('changelog',''),body.get('description',''),key)
    done=dict(version=got['version'],unchanged=bool(got.get('unchanged')))
   elif r['action']=='delete':
    n,_=_memory_drop(c,'',r['name'],True,key)   # 1.229.0: kept as an earlier version, as every delete is (hubstore/memory_versions.py)
    done=dict(deleted=bool(n))
   else:
    done=dict(saved=True,**_memory_write(c,'',r['name'],r['body'],True,key,_memory_row(c,'',r['name'],True)))
  c.execute('DELETE FROM content_reviews WHERE id=?',(ref,))
 return dict(item,kind=r['kind'],done=done)
def _review_decider(kind):
 def decide(ref,decision,by,actor=None):
  with connect() as c: row=c.execute('SELECT kind FROM content_reviews WHERE id=?',(ref,)).fetchone()
  if not row or row[0]!=kind: raise _gone()
  return review_decide(ref,decision,by,actor)
 return decide

# ---- the alert ----------------------------------------------------------------------------------------------------------------------------
def _review_deciders(c,key):
 """Hub maintainers who decide on their own page and want their own approvals alert, except the one who asked."""
 if not notify_wanted_people('approvals') or _teamwork_values(c).get('approvals_by')!='maintainers': return set()
 me=_key_person(c,key)
 return {r[0] for r in c.execute("SELECT id FROM users WHERE role='maintainer' AND disabled IS NULL") if r[0]!=me}
def alert_review_waiting(kind,rid,name,key,replaced=False):
 """A skill version or hub-wide memory change started waiting for a yes (review_rules.review_queued). Quiet when it replaced one."""
 if replaced or not notify_wanted('approvals'): return
 try:
  with connect() as c: who=_key_label(c,key); people=_review_deciders(c,key)
  if kind=='skill': title,body=f'Skill waits for your yes: {name}',f'{who} proposed a version of the skill {name}.'
  else: title,body=f'Memory change waits for your yes: {name}',f'{who} proposed a change to the hub-wide memory {name}.'
  notify_event('approvals',title,body+' Open Settings, Approvals in the hub to see the changes and approve or decline it.',people=people,open=place_decision(f'{kind}:{rid}'))
 except Exception: pass

for _rk in ITEM_KINDS:
 approvals_source(_rk,(lambda k: lambda: _review_items(k))(_rk))
 approvals_decider(_rk,_review_decider(_rk))
 approvals_mine_source(_rk,_review_mine(_rk))
if alert_review_waiting not in REVIEW_HOOKS: REVIEW_HOOKS.append(alert_review_waiting)
