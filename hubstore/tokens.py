"""Client keys: create, revoke, authenticate, list, policy."""
import hashlib, secrets, sqlite3, time
from hubstore.db import connect
from hubstore import hosted_limits
from hubstore.formats import _info, _pc
from hubstore.guardrails import key_turned_away as _guardrail_away
from hubstore.key_life import _hygiene_view, _life_refusal
from hubstore.lookups import _granted, _modes
from hubstore.policy import _new_key, _paused, _policy, _signature_required
from hubstore.settings import HASH_RE
from hubstore.users import _end_work, _key_turned_away, _row as _person_row

def _hash_token(token): return hashlib.sha256(token.encode()).hexdigest()
def tokens_list():
 with connect() as c:
  homes={}; p=_policy(c); now=time.time()
  for r in c.execute('SELECT device,project FROM homes'): homes.setdefault(r['device'],[]).append(r['project'])
  people={r['token']:(r['user'],r['name']) for r in c.execute('SELECT k.token,k.user,u.name FROM token_users k JOIN users u ON u.id=k.user')}   # another person's keys (hubstore/users.py)
  rows=c.execute('SELECT * FROM tokens ORDER BY created DESC').fetchall()
  hygiene=_hygiene_view(c,[r['id'] for r in rows],now)   # 1.51.0: last use, when to replace it, its networks (hubstore/key_life.py)
  return [dict(id=r['id'],label=r['label'],created=r['created'],last_seen=r['last_seen'],read_only=bool(r['read_only']),can_publish=not bool(r['no_publish']),expires=r['expires'],bound=bool(r['fingerprint']),fingerprint=(r['fingerprint'] or '')[:12],info=_info(r['info']),homes=homes.get(r['id'],[]),
   enrolled=bool(r['enrolled']),computer=_pc(r['fingerprint']),restricted=bool(r['restricted']),grants=sorted(_granted(c,r['id'])),modes=_modes(c,r['id']),paused=_paused(p,r,now),
   **(dict(user=people[r['id']][0],person=people[r['id']][1]) if r['id'] in people else {}),**hygiene.get(r['id'],{})) for r in rows]
def key_policy(id: str, read_only: bool, can_publish: bool, expires: float | None=None):
 if not isinstance(read_only,bool) or not isinstance(can_publish,bool): raise ValueError('Expected boolean permissions')
 if expires is not None and not 0<float(expires)<253402300800: raise ValueError('Invalid expiry')
 with connect() as c:
  if id.startswith('oc_'): rows=c.execute('UPDATE tokens SET read_only=?,no_publish=? WHERE id=?',(read_only,not can_publish,id)).rowcount   # an approved app's expiry is its short access lifetime, renewed by the hub: never set or cleared here
  else: rows=c.execute('UPDATE tokens SET read_only=?,no_publish=?,expires=? WHERE id=?',(read_only,not can_publish,expires,id)).rowcount
  if not rows: raise ValueError('Unknown key')
 return {'saved':True}
def _key_for_person(c,key_id,user):
 """Tie a new key to another person (hubstore/users.py), inside the caller's transaction. No person ('') leaves it the owner's."""
 if not user: return
 if not isinstance(user,str): raise ValueError('user must be a person id')
 r=_person_row(c,user)
 if r['disabled']: raise ValueError(f"{r['name']} is disabled: enable them first (Settings, People)")
 c.execute('INSERT OR REPLACE INTO token_users VALUES(?,?,?)',(key_id,user,time.time()))
def tokens_create(label,user=''):
 """Admin (portal): a new key named `label`. On a multi-user hub `user` makes it another person's (Settings, People); otherwise it is the owner's."""
 if not isinstance(label,str) or not label.strip() or len(label)>100: raise ValueError('Device name required')
 token='aih_'+secrets.token_urlsafe(40); id=secrets.token_hex(8)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  hosted_limits.check(c,'keys')   # hub 1.135.0: a hosted team's plan (off on every other hub)
  c.execute('INSERT INTO tokens(id,label,hash,created) VALUES(?,?,?,?)',(id,label,_hash_token(token),time.time())); _new_key(c,id)   # the owner's starting permissions (Access settings)
  _key_for_person(c,id,user)
 from hubstore.notify_events import alert_key_new   # here, not at the top: notify_events comes later (store.py MODULES)
 alert_key_new(id,'made')   # hub 1.49.0: the keys alert, once the key exists
 return dict(id=id,token=token,label=label,**(dict(user=user) if user else {}))
def tokens_revoke(id):
 with connect() as c: tokens_revoke_in(c,id)
 return {'revoked':True}
def tokens_revoke_in(c,id):
 """Delete a key and everything that points at it, inside the caller's transaction. Its locks and open intents end
 (hubstore/users.py), since nobody could release them any more."""
 _end_work(c,[id],'its key was revoked'); was=c.execute('SELECT fingerprint FROM tokens WHERE id=?',(id,)).fetchone()
 c.execute('DELETE FROM tokens WHERE id=?',(id,)); c.execute('DELETE FROM token_users WHERE token=?',(id,)); c.execute('DELETE FROM homes WHERE device=?',(id,)); c.execute('DELETE FROM grants WHERE device=?',(id,)); c.execute('DELETE FROM client_modes WHERE device=?',(id,)); c.execute('DELETE FROM staged_by WHERE device=?',(id,)); c.execute("DELETE FROM tasks WHERE target=? AND status IN ('pending','running','held')",(id,))
 c.execute('DELETE FROM key_rotations WHERE old=? OR new=?',(id,id))   # 1.51.0: key hygiene's rows for this key (hubstore/key_life.py)
 for table in ('key_net_limits','key_use','key_life'): c.execute(f'DELETE FROM {table} WHERE key=?',(id,))
 from hubstore.agent_keys import _agent_keys_drop
 _agent_keys_drop(c,id)   # 1.115.0: its agents' own keys go with it
 from hubstore.wake_up import wu_forget_key
 wu_forget_key(c,id)   # 1.258.0: its card's hardware address (hubstore/wake_up.py)
 from hubstore.computer_use import cu_forget_key
 cu_forget_key(c,id,(was['fingerprint'] or '') if was else '')   # 1.262.0: how it was used, with the computer's last key
 from hubstore.client_rounds import cr_forget_key
 cr_forget_key(c,id,(was['fingerprint'] or '') if was else '')   # 1.265.0
 from hubstore.local_undo import lu_forget_key
 lu_forget_key(c,id)   # 1.266.0: what it said of the moments it keeps, and what was asked of it (hubstore/local_undo.py)
 from hubstore.unsaved import uns_forget_key
 uns_forget_key(c,id)   # 1.277.0: what it said was not saved (hubstore/unsaved.py)
 from hubstore.app_errors import ae_forget_key
 ae_forget_key(c,id)   # 1.278.0: what the log of the apps it deployed said (hubstore/app_errors.py)
 from hubstore.app_tester import at_forget_key
 at_forget_key(c,id)   # 1.322.0: a run it was on ends (hubstore/app_tester.py)
 from hubstore.tool_list import tl_forget_key
 tl_forget_key(c,id)   # 1.279.0: how the list of tools stood there (hubstore/tool_list.py)
 return {'revoked':True}
def token_auth(token,fingerprint=''):
 """(device_id, None, None) or (None, http_status, message): token_auth_full without the agent."""
 return token_auth_full(token,fingerprint)[:3]
def token_auth_full(token,fingerprint=''):
 """Authenticate a device token and check it against the device fingerprint. Returns (device_id, None, None) or (None, http_status, message).
 An unbound token binds to the first fingerprint presented (trust on first use). A bound token needs that exact fingerprint on every request;
 this is a client-asserted identifier, not hardware attestation: anyone with both the token and fingerprint can impersonate the device. Tokens issued before fingerprints existed work unbound unless AI_REQUIRE_FINGERPRINT=1 or the owner requires signatures (Access settings)."""
 if fingerprint and not HASH_RE.fullmatch(fingerprint): return None,400,'Invalid device fingerprint',''
 now=time.time()
 with connect() as c:
  h=_hash_token(token); agent=''
  r=c.execute('SELECT id,fingerprint,last_seen,created FROM tokens WHERE hash=? AND (expires IS NULL OR expires>?)',(h,now)).fetchone()
  if not r:   # 1.115.0: an agent's own key acts as its computer's key, under every rule of that key (hubstore/agent_keys.py)
   from hubstore.agent_keys import _agent_key_auth   # agent_keys loads after tokens (store.py MODULES)
   found=_agent_key_auth(c,h,now)
   if not found: return None,401,'Authentication required',''
   r,agent,_kid=found
   if not r['fingerprint']: return None,403,"Agent keys need their computer's key bound first: run aihub.py enroll",''
  if _paused(_policy(c),r,now): return None,401,'This key is paused because it was not used for a while: wake it in the portal (Connections)',''
  late=_life_refusal(c,r,now)   # 1.51.0: past the longest life the owner set (Settings, Security, Key hygiene)
  if late: return None,401,late,''
  away=_key_turned_away(c,r['id'])   # another person's key: only on a multi-user hub, and only while they are enabled (hubstore/users.py)
  if away: return None,403,away,''
  stopped=_guardrail_away(c,r['id'])   # 1.42.0: the stop switch's pause, or this key paused by the owner (hubstore/guardrails.py)
  if stopped: return None,403,stopped,''
  if r['id'].startswith('oc_'): pass  # OAuth connector (Claude Duet and similar): a cloud service with no computer to fingerprint; the Guard limits it to /mcp
  elif r['fingerprint']:
   if not secrets.compare_digest(fingerprint,r['fingerprint']): return None,403,'Device fingerprint mismatch: this key belongs to another computer',''
  elif fingerprint:
   c.execute('BEGIN IMMEDIATE')
   if c.execute('UPDATE tokens SET fingerprint=? WHERE id=? AND fingerprint IS NULL',(fingerprint,r['id'])).rowcount!=1:
    cur=c.execute('SELECT fingerprint FROM tokens WHERE id=?',(r['id'],)).fetchone()
    if not cur or cur[0]!=fingerprint: return None,403,'Device fingerprint mismatch: this key belongs to another computer',''
  elif _signature_required(c): return None,403,'Device fingerprint required: update the AI Hub client',''
  if r['last_seen'] is None or now-r['last_seen']>60:
   try: c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(now,r['id']))
   except sqlite3.OperationalError: pass  # liveness is advisory; never fail a request over it
  return r['id'],None,None,agent
def token_valid(token): return token_auth(token)[0] is not None
def device_unbind(id):
 """Admin: forget a device's fingerprint so the key can be bound to a replacement computer."""
 from hubstore.wake_up import wu_forget_key
 from hubstore.computer_use import cu_forget_key
 from hubstore.local_undo import lu_forget_key
 from hubstore.unsaved import uns_forget_key
 with connect() as c:
  was=c.execute('SELECT fingerprint FROM tokens WHERE id=?',(id,)).fetchone()
  if c.execute('UPDATE tokens SET fingerprint=NULL,enrolled=NULL WHERE id=?',(id,)).rowcount!=1: raise ValueError('Device not found')  # the replacement computer enrolls again
  wu_forget_key(c,id)   # 1.258.0: the hardware address was the old computer's
  cu_forget_key(c,id,was['fingerprint'] or '')   # 1.262.0
  from hubstore.client_rounds import cr_forget_key
  cr_forget_key(c,id,was['fingerprint'] or '')   # 1.265.0
  lu_forget_key(c,id)   # 1.266.0: so were the moments
  uns_forget_key(c,id)   # 1.277.0
  from hubstore.tool_list import tl_forget_key
  tl_forget_key(c,id)   # 1.279.0
 return {'unbound':True}
