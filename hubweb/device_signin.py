"""Device sign-in (the RFC 8628 device flow, for client/aihub.py): a new computer asks the hub for its own key instead of a key pasted from the portal.
The computer gets a long device code, which it keeps to itself, and a short user code, which it shows on its screen. The owner types the user code
into the portal (Connect devices), signed in and freshly so (step-up), checks the computer's name and signature, and approves. The computer's next
poll creates its key, already bound to its signature, and returns it once. Codes live 10 minutes, are stored only as SHA-256 hashes and work once;
neither code is ever logged. The portal never lists the codes, so the only way to approve is to read the code off the computer itself.
New table only, so a rollback to the previous release is safe (the old hub ignores it)."""
import hashlib, json, secrets, time
import store
from hubstore.computers import _info_ok
from hubstore import hosted_limits
from hubstore.formats import _pc
from hubstore.settings import HASH_RE
from hubstore.tokens import _hash_token
from hubweb import oauth_store as o

CODE_SECONDS, PICKUP_SECONDS = 600, 120          # how long a code waits for approval; how long an approved computer has to collect its key
INTERVAL, SLOW_STEP, MAX_INTERVAL = 5, 5, 60     # seconds between polls; RFC 8628 slow_down adds 5 each time a computer polls too fast
PER_ADDRESS, MAX_LIVE = 5, 20                    # code requests per address per 10 minutes; requests alive at once across the whole hub
ALPHABET = 'BCDFGHJKLMNPQRSTVWXZ'                # RFC 8628 section 6.1: no vowels (no words), no digits to confuse with letters
MODES = {'read-only': (1, 1), 'write': (0, 1), 'publish': (0, 0)}   # (read_only, no_publish), as the portal's Key permissions sets them
with store.connect() as _c:
 _c.executescript('''
 CREATE TABLE IF NOT EXISTS device_requests(device_hash TEXT PRIMARY KEY,user_hash TEXT UNIQUE NOT NULL,name TEXT NOT NULL,info TEXT NOT NULL,
  fingerprint TEXT NOT NULL,address TEXT NOT NULL,created REAL NOT NULL,expires REAL NOT NULL,interval REAL NOT NULL,last_poll REAL,
  state TEXT NOT NULL,label TEXT,mode TEXT,approved REAL);
 CREATE INDEX IF NOT EXISTS device_requests_address ON device_requests(address,created);
 ''')
def _h(value): return hashlib.sha256(value.encode()).hexdigest()
def _norm(text): return ''.join(ch for ch in str(text or '').upper() if ch.isascii() and ch.isalnum())   # dashes, spaces and case do not matter
def _shown(code): return code[:4]+'-'+code[4:]
def _name(info):
 name=' '.join(str(info.get('hostname') or '').split())[:64]
 if not name: raise o.OAuthError('invalid_request','The computer must send its name (hostname)')
 return name
# ---- the computer's side (public endpoints, see device_signin_web.py) ----------------------------------------------------------------------
def request_code(info,fingerprint,address):
 """A computer asks to be connected. Returns its device code (kept by the computer) and the user code to show on its screen."""
 if not isinstance(fingerprint,str) or not HASH_RE.fullmatch(fingerprint): raise o.OAuthError('invalid_request','A device fingerprint is required')
 try: _info_ok(info)   # raises ValueError
 except ValueError: raise o.OAuthError('invalid_request','Invalid computer details')
 name=_name(info); now=time.time(); device=secrets.token_urlsafe(32)
 with store.connect() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('DELETE FROM device_requests WHERE expires<?',(now,))   # used or not, a request stays until it expires so the limits below count it
  c.execute("DELETE FROM token_users WHERE token LIKE 'req:%' AND substr(token,5) NOT IN (SELECT device_hash FROM device_requests WHERE state='approved')")   # a person chosen for a request that ended
  if (c.execute('SELECT COUNT(*) FROM device_requests WHERE address=? AND created>?',(address,now-CODE_SECONDS)).fetchone()[0]>=PER_ADDRESS
      or c.execute('SELECT COUNT(*) FROM device_requests').fetchone()[0]>=MAX_LIVE):   # whatever their state: a forged address cannot grow the table
   raise o.OAuthError('temporarily_unavailable','Too many sign-in requests; try again in a few minutes',429)
  user=''.join(secrets.choice(ALPHABET) for _ in range(8))
  while c.execute('SELECT 1 FROM device_requests WHERE user_hash=?',(_h(user),)).fetchone(): user=''.join(secrets.choice(ALPHABET) for _ in range(8))
  c.execute("INSERT INTO device_requests(device_hash,user_hash,name,info,fingerprint,address,created,expires,interval,state) VALUES(?,?,?,?,?,?,?,?,?,'pending')",
   (_h(device),_h(user),name,json.dumps(info),fingerprint,address,now,now+CODE_SECONDS,INTERVAL))
 return dict(device_code=device,user_code=_shown(user),verification_uri=o.ISSUER+'/',expires_in=CODE_SECONDS,interval=INTERVAL)
def _issue(c,r):
 """Create the approved computer's key inside the caller's transaction: bound to its signature from the start, with the permissions chosen."""
 token='aih_'+secrets.token_urlsafe(40); key_id=secrets.token_hex(8); read_only,no_publish=MODES[r['mode']]
 c.execute('INSERT INTO tokens(id,label,hash,created,fingerprint,read_only,no_publish) VALUES(?,?,?,?,?,?,?)',(key_id,r['label'],_hash_token(token),time.time(),r['fingerprint'],read_only,no_publish))
 store._new_key(c,key_id,chosen=True)   # permissions were chosen at approval; the owner's project scope still applies (Access settings)
 c.execute('UPDATE token_users SET token=? WHERE token=?',(key_id,'req:'+r['device_hash']))   # the person chosen at approval, if any (hubstore/users.py)
 c.execute("UPDATE device_requests SET state='done' WHERE device_hash=?",(r['device_hash'],))
 return dict(access_token=token,token_type='Bearer',device_id=key_id,label=r['label'],mode=r['mode'])
def poll(device_code,fingerprint):
 """The computer's poll. RFC 8628 answers until approval (authorization_pending, slow_down, access_denied, expired_token), then its key, once.
 A poll from another signature ends the request: the device code never leaves the computer that asked, so that is not the same computer."""
 now=time.time(); failure=None; key=None
 with store.connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT * FROM device_requests WHERE device_hash=?',(_h(str(device_code or '')),)).fetchone()
  if not r or r['state']=='done': failure=('invalid_grant','Unknown or already used device code')
  elif r['expires']<now: failure=('expired_token','The code expired before it was approved')
  elif not secrets.compare_digest(str(fingerprint or ''),r['fingerprint']):
   c.execute("UPDATE device_requests SET state='denied' WHERE device_hash=?",(r['device_hash'],)); failure=('access_denied','This request belongs to another computer')
  elif r['state']=='denied': failure=('access_denied','The request was denied in the portal')
  elif r['state']=='approved': key=_issue(c,r)
  elif r['last_poll'] and now-r['last_poll']<r['interval']-1:
   c.execute('UPDATE device_requests SET interval=MIN(interval+?,?),last_poll=? WHERE device_hash=?',(SLOW_STEP,MAX_INTERVAL,now,r['device_hash'])); failure=('slow_down','Polling too fast')
  else:
   c.execute('UPDATE device_requests SET last_poll=? WHERE device_hash=?',(now,r['device_hash'])); failure=('authorization_pending','Waiting for approval in the portal')
 if failure: raise o.OAuthError(*failure)
 store.alert_key_new(key['device_id'],'computer')   # hub 1.49.0: the keys alert, once the computer has its key
 return key
# ---- the portal's side (admin operations; approving needs a fresh sign-in, see portal_login.STEPUP) ----------------------------------------
def _waiting(c,user_code):
 r=c.execute('SELECT * FROM device_requests WHERE user_hash=?',(_h(_norm(user_code)),)).fetchone()
 if not r or r['state']!='pending' or r['expires']<time.time(): raise ValueError('No computer is waiting with that code. Check the code, or run setup on that computer again.')
 return r
def _describe(c,r):
 info=json.loads(r['info'])
 keys=[dict(id=k['id'],label=k['label']) for k in c.execute('SELECT id,label FROM tokens WHERE fingerprint=? ORDER BY created',(r['fingerprint'],))]
 return dict(name=r['name'],computer=_pc(r['fingerprint']),fingerprint=r['fingerprint'][:12],platform=str(info.get('platform',''))[:200],client=str(info.get('client',''))[:200],
  address=r['address'],asked=r['created'],expires_in=max(0,int(r['expires']-time.time())),keys=keys)
def device_code_lookup(user_code: str):
 """Admin (portal): which computer is showing this code, to check before approving it. `keys` lists the keys already bound to that computer."""
 with store.connect() as c: return _describe(c,_waiting(c,user_code))
def device_code_approve(user_code: str, name: str='', mode: str='write', user: str=''):
 """Admin (portal), fresh sign-in only: approve the computer showing this code. Its key, named `name` (default: the computer's name), is created
 when the computer next polls. mode: read-only, write (sync, the default) or publish (also publish skills and change hub-wide memories). On a
 multi-user hub `user` makes the key another person's (Settings, People); without it the key is the owner's."""
 if mode not in MODES: raise ValueError('Permission must be read-only, write or publish')
 now=time.time()
 with store.connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_waiting(c,user_code)
  hosted_limits.check(c,'keys')   # hub 1.135.0: a hosted team's plan (off on every other hub)
  label=' '.join(str(name or '').split())[:100] or r['name']
  if user: store._key_for_person(c,'req:'+r['device_hash'],user)   # held until the key exists (_issue moves it to the key)
  c.execute("UPDATE device_requests SET state='approved',label=?,mode=?,approved=?,expires=MAX(expires,?) WHERE device_hash=?",(label,mode,now,now+PICKUP_SECONDS,r['device_hash']))
 pc=_pc(r['fingerprint'])   # the id of the computer acted on: the result's `id`, so an agent can check which one it was and the audit log names it
 return dict(approved=True,id=pc,name=label,mode=mode,computer=pc)
def device_code_deny(user_code: str):
 """Admin (portal): refuse the computer showing this code. It stops waiting at its next poll."""
 with store.connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_waiting(c,user_code)
  c.execute("UPDATE device_requests SET state='denied' WHERE device_hash=?",(r['device_hash'],))
 pc=_pc(r['fingerprint']); return dict(denied=True,id=pc,computer=pc)
def device_codes_waiting():
 """Admin (portal): computers waiting for approval, without their codes (the code is read off the computer's own screen)."""
 with store.connect() as c:
  rows=c.execute("SELECT * FROM device_requests WHERE state='pending' AND expires>? ORDER BY created",(time.time(),)).fetchall()
  return [_describe(c,r) for r in rows]
OPS={f.__name__:f for f in (device_code_lookup,device_code_approve,device_code_deny,device_codes_waiting)}
def _waiting_for_inbox():
 """Computers asking to sign in, for the approvals inbox (hubstore/approvals.py): names only, never a code; approved with the code they show."""
 return [dict(id='signin:'+d['fingerprint'],project='',project_name='',what=f"sign in as a new computer: {d['name']} ({d['computer']})",asked_by=d['name'],
              at=d['asked'],decide=[],expires_in=d['expires_in']) for d in device_codes_waiting()]
store.approvals_source('signin',_waiting_for_inbox)
