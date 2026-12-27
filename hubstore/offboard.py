"""One-click offboarding (hub 1.46.0) on a multi-user hub: someone leaves, and one press takes away everything they could still use, while
everything they made stays.

person_offboard without confirm changes nothing and lists what would go; with confirm, in one transaction, it:
- disables the person (people_list shows them as offboarded, when and by whom),
- revokes every key they hold: their computers' keys, the Claude and other apps they connected (with the app's renewal grant), and their
  team sign-in portal key, which signs every browser of theirs out (each key's locks and open intents end as for any revoked key),
- ends their team sign-in sessions and drops sign-in invites and app approvals still waiting for them,
- turns down a computer sign-in approved for them that has not collected its key yet,
- withdraws handoffs and quick tasks still waiting that they sent or that were addressed to them,
- takes away a hub admin role (an admin_change audit trail entry and an alert every destination gets, hubstore/admins.py).
Kept: their projects and every save, memory and note in them, their memberships and groups (so enabling them again gives them the same access
once they have keys again), and their team sign-in links (so they can sign in again only if someone enables them).

Who: the hub's own account, a co-owner or a people admin (a people admin never offboards an admin: admins.admin_preflight). Nobody offboards
themselves. The last owner who can sign in is never offboarded: a co-owner may be offboarded only while another co-owner or the hub's own
account can still sign in. Every offboarding is an audit trail entry and the 'people' alert; a provider's deprovisioning (SCIM,
hubstore/scim.py) runs the same steps."""
import json, sqlite3, time
from hubstore.admins import ROLE_LABELS, _hub_account_can, _owners_who_can, _stored_role
from hubstore.db import connect
from hubstore.formats import _pc
from hubstore.notify_events import alert_people
from hubstore.people_store import pt_person_gone
from hubstore.policy import Forbidden
from hubstore.teamwork import hub_mode
from hubstore.tokens import tokens_revoke_in
from hubstore.users import RANK, _audit, _effective, _row

def _kind(key): return 'app' if key.startswith('oc_') else 'portal' if key.startswith('ps_') else 'computer'
def _held(c,user):
 """What a person still holds: keys by kind (id and name), sessions, invites, approvals and pending work."""
 keys=[dict(id=r['id'],label=r['label'],kind=_kind(r['id']),fingerprint=r['fingerprint']) for r in
  c.execute('SELECT t.id,t.label,t.fingerprint FROM tokens t JOIN token_users u ON u.token=t.id WHERE u.user=? ORDER BY t.label',(user,))]
 ids=[k['id'] for k in keys]; pcs=sorted({_pc(k['fingerprint']) for k in keys if k['fingerprint']})
 marks=','.join('?'*len(ids)) or "''"
 def count(sql,args=()):
  try: return c.execute(sql,args).fetchone()[0]
  except sqlite3.OperationalError: return 0   # a table made by a hubweb module (OAuth, device sign-in) that is not loaded
 return dict(keys=keys,ids=ids,pcs=pcs,
  sessions=count('SELECT COUNT(*) FROM sso_sessions WHERE user=?',(user,)),
  invites=count('SELECT COUNT(*) FROM sso_invites WHERE user=?',(user,)),
  approvals=count('SELECT COUNT(*) FROM oauth_person_codes WHERE user=?',(user,)),
  passkeys=count('SELECT COUNT(*) FROM person_passkeys WHERE user=?',(user,)),
  links=count("SELECT COUNT(*) FROM invite_links WHERE user=? AND state='open'",(user,)),
  signins=count("SELECT COUNT(*) FROM token_users k JOIN device_requests r ON 'req:'||r.device_hash=k.token WHERE k.user=? AND r.state IN ('pending','approved')",(user,)),
  handoffs=count(f"SELECT COUNT(*) FROM handoffs WHERE status='pending' AND (from_device IN ({marks}) OR to_device IN ({marks}))",(*ids,*ids)),
  tasks=count(f"SELECT COUNT(*) FROM prompt_handoffs WHERE status IN ('pending','claimed') AND (from_device IN ({marks}) OR to_device IN ({marks}) OR claimed_by IN ({marks}) OR routed_to IN ({marks}))",(*ids,*ids,*ids,*ids)))
def _alone(c,user):
 """The projects where this person is the only enabled maintainer besides the owner: after offboarding only the owner and admins manage them."""
 out=[]
 person=_row(c,user)
 for r in c.execute('SELECT id,name FROM projects ORDER BY name COLLATE NOCASE'):
  if _effective(c,person,r['id'])!='maintainer': continue
  others=[u for u in c.execute('SELECT id,name,role,disabled FROM users WHERE id<>? AND disabled IS NULL',(user,)) if _effective(c,dict(u),r['id'])=='maintainer']
  if not others: out.append(r['name'] or r['id'])
 return out
def _last_owner(c,user):
 """'' when offboarding this person keeps an owner who can sign in; else why it may not go ahead."""
 if _stored_role(c,user)!='owner' or user not in _owners_who_can(c) or _owners_who_can(c,without=user): return ''
 if _hub_account_can(c): return 'last co-owner'
 return 'last owner'
def _plan(c,user):
 h=_held(c,user)
 kinds={k:[x['label'] for x in h['keys'] if x['kind']==k] for k in ('computer','app','portal')}
 return dict(computers=kinds['computer'],apps=kinds['app'],portal_key=bool(kinds['portal']),sessions=h['sessions'],invites=h['invites'],
  app_approvals=h['approvals'],computer_signins=h['signins'],handoffs=h['handoffs'],quick_tasks=h['tasks'],admin_role=_stored_role(c,user),
  left_without_maintainer=_alone(c,user),**{k:h[k] for k in ('passkeys','links') if h[k]}),h   # 1.332.0: passkeys they made from an invite link, and one still open
def offboard_in(c,user,by,why=''):
 """Offboard inside the caller's transaction (the portal's person_offboard and SCIM's deprovisioning). Returns the summary of what was done.
 Raises ValueError when they are the last owner who can sign in and the hub's own account has no way in either."""
 person=_row(c,user)
 if _last_owner(c,user)=='last owner':
  raise ValueError(f"{person['name']} is the last owner who can sign in, and the hub's own account has no sign-in set up: offboarding them would lock everyone out. Make someone else a co-owner, or set up the hub account's sign-in, first")
 plan,h=_plan(c,user); now=time.time()
 if not person['disabled']: c.execute('UPDATE users SET disabled=? WHERE id=?',(now,user))
 ids=h['ids']; marks=','.join('?'*len(ids))
 if ids:   # pending work first, while their keys still name it
  c.execute(f"UPDATE handoffs SET status='cancelled' WHERE status='pending' AND (from_device IN ({marks}) OR to_device IN ({marks}))",(*ids,*ids))
  c.execute(f"UPDATE prompt_handoffs SET status='cancelled',finished=? WHERE status IN ('pending','claimed') AND (from_device IN ({marks}) OR to_device IN ({marks}) OR claimed_by IN ({marks}) OR routed_to IN ({marks}))",(now,*ids,*ids,*ids,*ids))
 for k in h['keys']:
  try: c.execute('DELETE FROM oauth_grants WHERE token_id=?',(k['id'],))   # the app's renewal grant (hubweb/oauth_store.py)
  except sqlite3.OperationalError: pass
  tokens_revoke_in(c,k['id'])
 for pc in h['pcs']:   # work addressed to a computer of theirs that no key reaches any more
  if not c.execute("SELECT 1 FROM tokens WHERE fingerprint IS NOT NULL AND 'pc-'||substr(fingerprint,1,12)=?",(pc,)).fetchone():
   c.execute("UPDATE handoffs SET status='cancelled' WHERE status='pending' AND to_device=?",(pc,))
   c.execute("UPDATE prompt_handoffs SET status='cancelled',finished=? WHERE status IN ('pending','claimed') AND to_device=?",(now,pc))
 for sql in ("UPDATE device_requests SET state='denied' WHERE state IN ('pending','approved') AND 'req:'||device_hash IN (SELECT token FROM token_users WHERE user=?)",):
  try: c.execute(sql,(user,))
  except sqlite3.OperationalError: pass   # made by hubweb modules: none of these exist without them
 c.execute("DELETE FROM token_users WHERE user=? AND token LIKE 'req:%'",(user,))
 c.execute('DELETE FROM sso_sessions WHERE user=?',(user,)); c.execute('DELETE FROM sso_invites WHERE user=?',(user,))
 c.execute('DELETE FROM hub_admins WHERE user=?',(user,))
 from hubstore.invites import inv_end
 from hubstore.person_passkeys import person_codes_gone, pk_drop
 person_codes_gone(c,user)   # 1.332.0: an app approval of theirs goes with its code
 inv_end(c,user,why='the person was offboarded'); pk_drop(c,user)   # hub 1.332.0: their invite link and the passkeys they made from it (docs/invite-links.md)
 from hubstore.calendar_feed import cf_forget_person
 cf_forget_person(c,user)   # hub 1.255.0: their calendar address (hubstore/calendar_feed.py)
 pt_person_gone(c,user,person['name'],now)   # hub 1.259.0: their open tasks go back to who gave them (hubstore/people_store.py)
 from hubstore.outside_store import od_person_gone
 od_person_gone(c,user,time.time())   # hub 1.261.0: the addresses for work from outside that stood on their word (hubstore/outside.py)
 c.execute('DELETE FROM notify_person_targets WHERE user=?',(user,))   # hub 1.49.0: their own alert destinations (hubstore/notify_people.py)
 summary=dict(plan,keys_revoked=len(plan['computers'])+len(plan['apps'])+int(plan['portal_key']))
 summary.pop('admin_role',None)
 if plan['admin_role']: summary['admin_role_removed']=plan['admin_role']
 c.execute('INSERT INTO person_offboards(user,at,by,detail) VALUES(?,?,?,?)',(user,now,str(by)[:120],json.dumps(dict(summary,why=str(why)[:200]),sort_keys=True)))
 _audit(c,'person_offboard',f"{person['name']}: {summary['keys_revoked']} key{'s' if summary['keys_revoked']!=1 else ''} revoked",str(by)[:120])
 return summary
def offboard_alert(name,summary,by):
 bits=[f"{summary['keys_revoked']} key{'s' if summary['keys_revoked']!=1 else ''} and apps revoked"]
 if summary.get('admin_role_removed'): bits.append(f"no longer a {ROLE_LABELS.get(summary['admin_role_removed'],'hub admin').lower()}")
 if summary.get('left_without_maintainer'): bits.append(f"{len(summary['left_without_maintainer'])} project{'s' if len(summary['left_without_maintainer'])!=1 else ''} left without a maintainer")
 alert_people('Person offboarded',f"{name} was offboarded by {by}: "+', '.join(bits)+'. Their projects and work are kept.')

def person_offboard(id: str,confirm: bool=False,_actor=None):
 """Admin (portal), multi-user hubs, owners and people admins: offboard a person in one step. Without confirm it changes nothing and lists
 what would go (preview): their computers, apps, team sign-in, invites, waiting work, an admin role, and the projects left with no other
 maintainer. With confirm true it disables them and revokes all of that at once; their projects, saves and memberships are kept, so you can
 enable them again later (Settings, People). Nobody offboards themselves, and the last owner who can sign in is never offboarded."""
 if not isinstance(confirm,bool): raise ValueError('confirm must be true or false')
 by='the hub account' if not _actor else f"{_actor['name']} ({ROLE_LABELS.get(_actor['role'],'admin').lower()})"
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if hub_mode(c)!='multi': raise ValueError('Offboarding is for a hub for more than one person (Settings, Teamwork, Hub mode)')
  person=_row(c,id)
  if _actor and _actor.get('user')==id: raise Forbidden('You cannot offboard yourself: ask an owner')
  last=_last_owner(c,id)
  if not confirm:
   plan,_=_plan(c,id); warnings=[]
   if last=='last owner': warnings.append(f"{person['name']} is the last owner who can sign in, and the hub's own account has no sign-in: they cannot be offboarded until someone else is a co-owner.")
   elif last: warnings.append(f"{person['name']} is the last co-owner who can sign in: afterwards only the hub's own account is an owner.")
   if plan['left_without_maintainer']: warnings.append(f"{len(plan['left_without_maintainer'])} project{'s' if len(plan['left_without_maintainer'])!=1 else ''} will have no maintainer but you and the hub admins.")
   return dict(state='preview',id=id,name=person['name'],disabled=bool(person['disabled']),plan=plan,warnings=warnings,blocked=last=='last owner')
  summary=offboard_in(c,id,by)
 offboard_alert(person['name'],summary,by)
 return dict(state='offboarded',id=id,name=person['name'],revoked=summary['keys_revoked'],cancelled=summary['handoffs']+summary['quick_tasks'],summary=summary)
