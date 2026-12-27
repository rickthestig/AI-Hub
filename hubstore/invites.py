"""Invite someone with a link (hub 1.332.0; docs/invite-links.md): on a hub for more than one person, an owner adds a person with a role and
projects and gets an address to send them. Whoever opens it makes one passkey for that person, on the device in their hand, and signs in with it
from then on (hubstore/person_passkeys.py). No sign-in provider is needed, and the hub sends nothing itself.

- Off until the hub's own account turns it on. Off ends every open link for good, and every sign-in with such a passkey.
- What a link is worth: one passkey for the one person it was made for, once, until it ends (an hour to a week; a day unless you choose). The
  person, their role and their projects are set before it is made, as Settings, People has them: nothing in the link says or changes them.
- 256 random bits, of which only a hash is kept: the address is shown once. A new link for the same person replaces the one before.
- The code: six digits the owner tells the person another way, asked for before a passkey can be made, so a link that was passed on or read by
  somebody else is not enough. On unless the owner says otherwise. The fifth wrong code ends the link and the owners are told.
- A link is dead while links are off, on a one-person hub, for somebody turned off or signed in elsewhere (their provider, SCIM), and once the
  co-owner who made it is no owner any more.
- Lost passkey: an owner makes a link for a person who has one. That forgets their passkeys and signs those browsers out at once, so a lost phone
  is shut out before the link is even sent, and it is the owner who makes sure that it is really them. There is no other way back in.
Making a link is the owners' alone; owners, people admins and security admins may take one back. New tables only."""
import hashlib, hmac, secrets, time
from hubstore.db import connect
from hubstore.admins import _role as _admin_role_now, _stored_role, admin_name
from hubstore.lookups import project
from hubstore.notify_events import alert_people, alert_person_new
from hubstore.person_passkeys import PK_META, pk_add_in, pk_drop, pk_elsewhere, pk_end_sessions, pk_list, pk_on, pk_refusal, pk_shut
from hubstore.policy import Forbidden
from hubstore.teamwork import hub_mode
from hubstore.users import PERSON_ROLES, _audit, _person_new, _person_projects_view, _role as _role_ok, _row

INV_HOURS=(1,24,72,168)
INV_HOURS_DEFAULT=24
INV_OPEN_MAX=50        # links waiting at once
INV_TRIES=5            # wrong codes before a link ends
INV_KEEP=90*86400      # how long an ended link stays in the list
INV_PROJECTS_MAX=100
INV_GONE='This invite does not work any more. Ask the person who sent it for a new one.'
INV_STATES=('open','used','withdrawn','replaced','locked','refused','ended')
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS invite_links(id TEXT PRIMARY KEY,hash TEXT NOT NULL UNIQUE,user TEXT NOT NULL,kind TEXT NOT NULL,created REAL NOT NULL,by_name TEXT NOT NULL DEFAULT '',by_user TEXT NOT NULL DEFAULT '',
  expires REAL NOT NULL,code TEXT NOT NULL DEFAULT '',fails INTEGER NOT NULL DEFAULT 0,state TEXT NOT NULL DEFAULT 'open',ended REAL,why TEXT NOT NULL DEFAULT '',opened REAL,used_from TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS invite_links_user ON invite_links(user);
 ''')
class InviteRefused(Exception):
 """An invite the hub turns away: the message is for the page, `why` for the audit trail."""
 def __init__(self,message=INV_GONE,why=''): super().__init__(message); self.why=why or message
def _inv_hash(token): return hashlib.sha256(token.encode('utf-8','replace')).hexdigest()
def _inv_code(token,code): return hmac.new(token.encode(),code.encode(),hashlib.sha256).hexdigest()   # the link's own bits are the salt, and the hub does not keep them
def inv_end(c,user='',id='',by='',state='ended',why=''):
 """End open links, in the caller's transaction: one (id), a person's (user), those a co-owner made (by), or every one. They never open again."""
 where,args=("AND id=?",(id,)) if id else ("AND user=?",(user,)) if user else ("AND by_user=?",(by,)) if by else ('',())
 return c.execute("UPDATE invite_links SET state=?,ended=?,why=?,code='' WHERE state='open' "+where,(state,time.time(),str(why)[:200],*args)).rowcount
def _inv_dead(c,r,now):
 """Why this link opens nothing now, or ''."""
 if r['state']!='open': return 'the link is '+r['state']
 if r['expires']<=now: return 'the link ended'
 no=pk_refusal(c,r['user'])
 if no: return no
 if r['by_user'] and _admin_role_now(c,r['by_user'])!='owner': return 'whoever made the link is no owner any more'
 return ''
def _inv_row(c,token):
 r=c.execute('SELECT * FROM invite_links WHERE hash=?',(_inv_hash(token),)).fetchone() if isinstance(token,str) and 20<=len(token)<=100 else None
 if not r: raise InviteRefused(why='no such invite link')
 dead=_inv_dead(c,r,time.time())
 if dead: raise InviteRefused(why=dead)
 return r

# ---- the owner's side (Settings, People, Invite links) ------------------------------------------------------------------------------------------
def _inv_view(c,r,now):
 u=c.execute('SELECT name FROM users WHERE id=?',(r['user'],)).fetchone(); dead=_inv_dead(c,r,now) if r['state']=='open' else ''
 state='expired' if r['state']=='open' and r['expires']<=now else r['state']
 return dict(id=r['id'],user=r['user'],name=u['name'] if u else 'A removed person',kind=r['kind'],created=r['created'],by=r['by_name'],expires=r['expires'],code=bool(r['code']),fails=r['fails'],
  state=state,works=not dead and state=='open',why=r['why'] or (dead if state=='open' else ''),opened=r['opened'],ended=r['ended'],used_from=r['used_from'])
def _inv_people(c):
 out=[]
 for r in c.execute('SELECT id,name,role,disabled FROM users ORDER BY name COLLATE NOCASE'):
  if r['disabled']: continue
  out.append(dict(id=r['id'],name=r['name'],role=r['role'],passkeys=pk_list(c,r['id']),elsewhere=pk_elsewhere(c,r['id'])))
 return out
def invites_get():
 """Admin (portal), read: whether invite links are on, every link that is open or ended lately (never its address or code), and the people with the passkeys
 they made (names and times). elsewhere: why somebody signs in another way and gets no link."""
 now=time.time()
 with connect() as c:
  multi=hub_mode(c)=='multi'
  return dict(on=pk_on(c),multi=multi,hours=list(INV_HOURS),default_hours=INV_HOURS_DEFAULT,roles=list(PERSON_ROLES),tries=INV_TRIES,
   links=[_inv_view(c,r,now) for r in c.execute('SELECT * FROM invite_links WHERE created>? ORDER BY created DESC LIMIT 200',(now-INV_KEEP,)).fetchall()] if multi else [],people=_inv_people(c) if multi else [])
def inv_set(on):
 """Turn invite links on or off (hubweb/invite_ops.py asks first whether the portal's own sign-in is on). Off ends open links and passkey sign-ins."""
 if not isinstance(on,bool): raise ValueError('on must be true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); ended=out=0
  if on:
   if hub_mode(c)!='multi': raise ValueError('Invite links are for a hub for more than one person: switch it first (Settings, Teamwork, Hub mode)')
   c.execute('INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)',(PK_META,'1'))
  else:
   c.execute('DELETE FROM meta WHERE key=?',(PK_META,)); ended=inv_end(c,why='invite links were turned off'); out=pk_end_sessions(c); c.execute('DELETE FROM person_ceremonies')
 return dict(invites_get(),ended=ended,signed_out=out)
def _inv_projects(c,projects):
 if projects in (None,''): return []
 if not isinstance(projects,list) or len(projects)>INV_PROJECTS_MAX: raise ValueError(f'projects: up to {INV_PROJECTS_MAX}, each {{"project": id, "role": role}}')
 out={}
 for p in projects:
  if not isinstance(p,dict) or not isinstance(p.get('project'),str): raise ValueError('Each project is {"project": id, "role": role}')
  project(c,p['project']); out[p['project']]=_role_ok(p.get('role') or 'member')
 return sorted(out.items())
def _inv_keeps_owner(c,p):
 """Refuse to take the last way in from the last owner who can sign in, as offboarding does (hubstore/offboard.py)."""
 from hubstore.offboard import _last_owner   # here: it comes later (store.py MODULES)
 if _last_owner(c,p['id'])=='last owner': raise ValueError(f"{p['name']} is the last owner who can sign in, and the hub's own account has no sign-in set up: this would lock everyone out. Set that up, or make someone else a co-owner, first")
def inv_make(name='',user='',role='member',projects=None,hours=INV_HOURS_DEFAULT,code=True,confirm=False,actor=None):
 """Make a link: for a new person (name, role, projects), or for one who is on the hub (user). Returns the view with token and code, once. For somebody who has
 passkeys nothing happens without confirm: the answer says how many would be forgotten (state confirm)."""
 if actor and actor.get('role')!='owner': raise Forbidden('Only an owner makes an invite link')
 if isinstance(hours,bool) or hours not in INV_HOURS: raise ValueError('hours must be 1, 24, 72 or 168')
 if not isinstance(code,bool) or not isinstance(confirm,bool): raise ValueError('code and confirm are true or false')
 if not isinstance(name,str) or not isinstance(user,str) or bool(name.strip())==bool(user): raise ValueError('Give the name of a new person, or choose somebody who is on this hub')
 now=time.time(); new=not user; by=admin_name(actor); dropped=0
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if hub_mode(c)!='multi' or not pk_on(c): raise ValueError('Invite links are off (Settings, People, Invite links)')
  c.execute("DELETE FROM invite_links WHERE created<? AND (state<>'open' OR expires<?)",(now-INV_KEEP,now))
  if c.execute("SELECT COUNT(*) FROM invite_links WHERE state='open' AND expires>? AND user<>?",(now,user)).fetchone()[0]>=INV_OPEN_MAX: raise ValueError(f'{INV_OPEN_MAX} invite links are open: take some back first')
  if new:
   chosen=_inv_projects(c,projects); user=_person_new(c,name,role)
   for pid,r in chosen: c.execute('INSERT OR REPLACE INTO project_members VALUES(?,?,?,?)',(pid,user,r,now))
  else:
   if projects: raise ValueError('A link for somebody who is on the hub changes nothing about their projects: do that in Settings, People')
   if actor and actor.get('user')==user: raise Forbidden("Not for yourself: add a passkey on your own page, or ask the hub's own account or another owner")
   p=_row(c,user)
   if p['disabled']: raise ValueError(f"{p['name']} is turned off: turn them on first")
   no=pk_elsewhere(c,user)
   if no: raise ValueError(f"{p['name']} {no}, and comes back in there. To let them in with a link instead, take that away first (Team sign-in and groups)")
   if not code and _stored_role(c,user): raise ValueError(f"{p['name']} is a hub admin: a link for them always asks for the code")
   _inv_keeps_owner(c,p)
   had=len(pk_list(c,user)); keys=c.execute("SELECT COUNT(*) FROM token_users u JOIN tokens t ON t.id=u.token WHERE u.user=? AND t.id NOT LIKE 'ps\\_%' ESCAPE '\\'",(user,)).fetchone()[0]
   if had and not confirm:
    return dict(state='confirm',user=user,name=p['name'],passkeys=had,
     confirm=f"{p['name']} has {had} passkey{'s' if had!=1 else ''}. {'They are' if had!=1 else 'It is'} forgotten now and every browser of theirs is signed out, before you send the link. "
      +(f"{keys} of their computers and apps keep{'s' if keys==1 else ''} working: if a device was stolen, revoke those too, on their row under People. " if keys else '')+("They are a hub admin here, so the link is worth that too. " if _stored_role(c,user) else '')+f"Do this only when you are sure that it is really {p['name']} who asks.")
   dropped=pk_drop(c,user)
   if dropped: pk_shut(c,user)
  inv_end(c,user,state='replaced',why='a newer link was made')
  token=secrets.token_urlsafe(32); digits=f'{secrets.randbelow(10**6):06d}' if code else ''; id=secrets.token_hex(8); person=_row(c,user)
  c.execute('INSERT INTO invite_links(id,hash,user,kind,created,by_name,by_user,expires,code) VALUES(?,?,?,?,?,?,?,?,?)',
   (id,_inv_hash(token),user,'join' if new else 'passkey',now,by,(actor or {}).get('user') or '',now+hours*3600,_inv_code(token,digits) if code else ''))
  out=dict(_inv_view(c,c.execute('SELECT * FROM invite_links WHERE id=?',(id,)).fetchone(),now),token=token,digits=digits,forgotten=dropped,person_role=person['role'])
 if new: alert_person_new(person['name'],person['role'],'with an invite link')
 else: alert_people('Invite link made',f"{by} made a link that lets {person['name']} make a new passkey."+(f" The {dropped} they had {'are' if dropped!=1 else 'is'} forgotten." if dropped else ''))
 return out
def invite_link_withdraw(id: str):
 """Admin (portal), owners, people and security admins: take an open invite link back. It never opens again. The person stays on the hub, without a way in until they
 get a new link: turn them off or offboard them in Settings, People when they are not to come at all."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not isinstance(id,str) or not c.execute('SELECT 1 FROM invite_links WHERE id=?',(id,)).fetchone(): raise ValueError('No such invite link')
  if not inv_end(c,id=id,state='withdrawn'): raise ValueError('That invite link is not open any more')
 return invites_get()
def inv_person_of(id):
 """Whose link this is ('' for none), for the rule that a narrower admin never acts on an admin (hubstore/admins.py)."""
 with connect() as c: r=c.execute('SELECT user FROM invite_links WHERE id=?',(id if isinstance(id,str) else '',)).fetchone()
 return r['user'] if r else ''
def person_passkey_remove(user: str,id: str='',_actor=None):
 """Admin (portal), owners and people admins: forget one of a person's passkeys (id), or all of them. Every browser of theirs that came in with a passkey signs out now.
 Their computers and apps keep their keys: Offboard ends those too."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=_row(c,user)
  if not isinstance(id,str): raise ValueError('id must be text')
  if _actor and _actor.get('user')==user: raise Forbidden('Your own passkeys are on your own page')
  if not id or len(pk_list(c,user))<2: _inv_keeps_owner(c,p)
  if not pk_drop(c,user,id): raise ValueError(f"{p['name']} has no such passkey")
  pk_shut(c,user)
 return invites_get()

# ---- the invited person's side (hubweb/invite_web.py) --------------------------------------------------------------------------------------------
def invite_look(token):
 """What the page shows whoever opens the link: whom it is for, who made it, until when, and whether a code is asked for. Uses nothing up."""
 now=time.time()
 with connect() as c:
  r=_inv_row(c,token); p=_row(c,r['user'])
  if not r['opened']: c.execute('UPDATE invite_links SET opened=? WHERE id=?',(now,r['id']))
  return dict(id=r['id'],user=p['id'],name=p['name'],by=r['by_name'],role=p['role'],projects=len(_person_projects_view(c,p['id'],p['role'])),expires=r['expires'],code=bool(r['code']),kind=r['kind'])
def invite_code(token,code=''):
 """Check the code. Returns {id, user, name}; a wrong one is counted, and the last ends the link and tells the owners."""
 code=''.join(ch for ch in code if ch in '0123456789') if isinstance(code,str) and len(code)<=40 else ''; bad=0
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_inv_row(c,token); p=_row(c,r['user'])
  if r['code'] and not hmac.compare_digest(r['code'],_inv_code(token,code)):
   bad=r['fails']+1; c.execute('UPDATE invite_links SET fails=? WHERE id=?',(bad,r['id']))
   if bad>=INV_TRIES: inv_end(c,id=r['id'],state='locked',why=f'{INV_TRIES} wrong codes')
 if not bad: return dict(id=r['id'],user=p['id'],name=p['name'])
 if bad>=INV_TRIES:
  alert_people('Invite link ended',f"Somebody entered {INV_TRIES} wrong codes on {p['name']}'s invite link, so it does not work any more. Ask {p['name']} whether it was them before you make a new one.")
  raise InviteRefused('That code is wrong, and it was the last try. Ask the person who sent the invite for a new one.',f"wrong code for {p['name']}'s invite, the last try: the link ended")
 left=INV_TRIES-bad
 raise InviteRefused(f"That code is wrong. {left} {'tries' if left!=1 else 'try'} left.",f"wrong code for {p['name']}'s invite ({bad} of {INV_TRIES})")
def invite_join(token,link_id,label,cred_id,public_key,address=''):
 """The passkey was made: keep it and use the link up, both or neither. Returns {user, name, passkey}."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_inv_row(c,token); p=_row(c,r['user'])
  if r['id']!=link_id: raise InviteRefused(why='the passkey was made for another invite')
  try: made=pk_add_in(c,p['id'],label,cred_id,public_key)
  except ValueError as e: raise InviteRefused(str(e))
  if c.execute("UPDATE invite_links SET state='used',ended=?,used_from=?,code='' WHERE id=? AND state='open'",(now,str(address)[:80],r['id'])).rowcount!=1: raise InviteRefused(why='the link was used meanwhile')
  _audit(c,'invite_joined',f"{p['name']}: signs in with a passkey",'Invite link')
 alert_people('Invite accepted',f"{p['name']} opened the invite link"+(f' from {address}' if address else '')+' and made a passkey. Not them? Offboard them in Settings, People.')
 return dict(user=p['id'],name=p['name'],passkey=made)
def invite_refuse(token):
 """Whoever opened the link says that it is not for them: it ends, and the owners are told."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_inv_row(c,token); p=_row(c,r['user']); inv_end(c,id=r['id'],state='refused',why='opened by somebody else, who said so')
 alert_people('Invite went to the wrong person',f"Somebody opened {p['name']}'s invite link and said that it is not for them. The link does not work any more. Make a new one and send it another way.")
 return dict(name=p['name'])
