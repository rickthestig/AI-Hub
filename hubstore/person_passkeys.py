"""Passkeys of people who came with an invite link (hub 1.332.0; docs/invite-links.md, hubstore/invites.py, hubweb/invite_web.py): on a hub for more
than one person, somebody without a sign-in provider signs in with a passkey they made themselves. This module keeps what is stored and says who may;
the links are hubstore/invites.py, the browser's side and the signatures are hubweb/person_keys.py and hubweb/invite_web.py.

- Off until the hub's own account turns it on (meta invite_links_on). Off means off: no link opens, no such passkey signs in, and a browser that is
  signed in with one is out at its next request. The passkeys are kept for turning it on again.
- person_passkeys: per person the public key, the browser's id for it, a name and its use. Never a secret: the private key stays on their device.
- One way in per person: somebody a sign-in provider signs in, or a provisioning client (SCIM) made, comes in through that provider alone. Their
  passkeys here are forgotten then (pk_moved) and none works (pk_refusal), so a group taken away or an account closed there is not walked around.
- The session is an ordinary team session (hubstore/sso.py) whose provider is PASSKEY, so the member check, roles, session times, sign-in rules, the
  stop switch, offboarding and the audit trail treat the browser as any other person's. PASSKEY has a colon, which no provider's id can have.
- person_ceremonies: a passkey question asked and not answered yet, once and for five minutes. Only a hash of its id is kept.

The hub's own account keeps its own passkeys (login_passkeys) and its own sign-in page; nothing here reads or changes them, except that a passkey
that signs in the one can never be registered for the other. New tables only."""
import hashlib, secrets, sqlite3, time
from hubstore.db import connect
from hubstore.teamwork import hub_mode

PASSKEY='hub:passkey'
PASSKEY_NAME='Passkey'
PK_META='invite_links_on'
PK_MAX=10             # passkeys one person may have
PK_ASK_SECONDS=300    # how long the browser may take to answer
PK_ASKS_MAX=2000      # questions kept at once; the oldest go first, as for the hub's other sign-in requests
PK_LABEL_MAX=80
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS person_passkeys(id TEXT PRIMARY KEY,user TEXT NOT NULL,label TEXT NOT NULL,cred_id TEXT NOT NULL UNIQUE,public_key TEXT NOT NULL,counter INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL,last_used REAL);
 CREATE INDEX IF NOT EXISTS person_passkeys_user ON person_passkeys(user);
 CREATE TABLE IF NOT EXISTS person_ceremonies(id_hash TEXT PRIMARY KEY,challenge TEXT NOT NULL,purpose TEXT NOT NULL,user TEXT NOT NULL DEFAULT '',ref TEXT NOT NULL DEFAULT '',expires REAL NOT NULL);
 ''')
def _pk_hash(v): return hashlib.sha256(str(v).encode('utf-8','replace')).hexdigest()
def pk_on(c):
 r=c.execute('SELECT value FROM meta WHERE key=?',(PK_META,)).fetchone()
 return bool(r) and r[0]=='1'
def pk_elsewhere(c,user):
 """Why this person signs in somewhere else and not with a passkey here, or ''. A table that cannot be read is an error, never a yes."""
 if c.execute('SELECT 1 FROM scim_users WHERE user=?',(user,)).fetchone(): return 'comes from your identity provider'
 if c.execute('SELECT 1 FROM sso_identities WHERE user=?',(user,)).fetchone(): return 'signs in with your sign-in provider'
 return ''
def pk_refusal(c,user):
 """Why this person may not sign in with a passkey now, or '' when they may. Asked before every sign-in and at every request of such a session."""
 if hub_mode(c)!='multi': return 'a one-person hub'
 if not pk_on(c): return 'invite links are off'
 r=c.execute('SELECT disabled FROM users WHERE id=?',(user,)).fetchone()
 if not r: return 'no longer on this hub'
 if r['disabled']: return 'turned off on this hub'
 return pk_elsewhere(c,user)
def pk_can(c,user):
 """Whether a passkey signs this person in now (hubstore/admins.py: who of the admins still can)."""
 return bool(c.execute('SELECT 1 FROM person_passkeys WHERE user=? LIMIT 1',(user,)).fetchone()) and not pk_refusal(c,user)
def pk_offered(c):
 """Whether the sign-in page offers it: on, and somebody has one."""
 return hub_mode(c)=='multi' and pk_on(c) and bool(c.execute('SELECT 1 FROM person_passkeys LIMIT 1').fetchone())
def pk_list(c,user):
 return [dict(id=r['id'],label=r['label'],created=r['created'],last_used=r['last_used']) for r in c.execute('SELECT id,label,created,last_used FROM person_passkeys WHERE user=? ORDER BY created',(user,))]
def pk_identity(c,user):
 """For a person's own page: the passkey as one more way they sign in (none when they have none)."""
 k=pk_list(c,user)
 return [dict(provider=PASSKEY,name=PASSKEY_NAME,email='',last=max((x['last_used'] or x['created']) for x in k))] if k else []

# ---- a question to the browser ----------------------------------------------------------------------------------------------------------------
def pk_ask(purpose,user='',ref=''):
 """Ask for a passkey: (id, challenge). The id goes to the page, the challenge into the browser's passkey window."""
 ask,challenge=secrets.token_urlsafe(24),secrets.token_urlsafe(32); now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); c.execute('DELETE FROM person_ceremonies WHERE expires<?',(now,))
  kin="IN ('portal','connector')" if purpose in ('portal','connector') else "NOT IN ('portal','connector')"   # anyone may ask to sign in: their questions never push out one that a link or a session stands behind
  c.execute(f'DELETE FROM person_ceremonies WHERE id_hash IN (SELECT id_hash FROM person_ceremonies WHERE purpose {kin} ORDER BY expires DESC LIMIT -1 OFFSET ?)',(PK_ASKS_MAX-1,))
  c.execute('INSERT INTO person_ceremonies VALUES(?,?,?,?,?,?)',(_pk_hash(ask),challenge,purpose,user,str(ref)[:400],now+PK_ASK_SECONDS))
 return ask,challenge
def pk_answered(ask,purposes):
 """The question this answer belongs to, used up as it is read; None when unknown, answered, too late or asked for something else."""
 if not isinstance(ask,str) or not ask: return None
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT * FROM person_ceremonies WHERE id_hash=?',(_pk_hash(ask),)).fetchone()
  c.execute('DELETE FROM person_ceremonies WHERE id_hash=?',(_pk_hash(ask),))
 return dict(r) if r and r['expires']>=time.time() and r['purpose'] in purposes else None

# ---- the passkeys themselves -----------------------------------------------------------------------------------------------------------------
def pk_label(v):
 v=' '.join(v.split()) if isinstance(v,str) else ''
 return ''.join(ch for ch in v if ch.isprintable())[:PK_LABEL_MAX] or 'Passkey'
def pk_add_in(c,user,label,cred_id,public_key):
 """Keep a new passkey, in the caller's transaction. One that is known already, here or for the hub's own account, is refused."""
 if c.execute('SELECT COUNT(*) FROM person_passkeys WHERE user=?',(user,)).fetchone()[0]>=PK_MAX: raise ValueError(f'At most {PK_MAX} passkeys: remove one first')
 try: own=c.execute('SELECT cred_id FROM login_passkeys').fetchall()
 except sqlite3.OperationalError: own=[]   # made by hubweb/login_creds.py
 if any(r[0].rstrip('=')==cred_id for r in own) or c.execute('SELECT 1 FROM person_passkeys WHERE cred_id=?',(cred_id,)).fetchone(): raise ValueError('That passkey is already used on this hub')
 id=secrets.token_hex(8); c.execute('INSERT INTO person_passkeys(id,user,label,cred_id,public_key,created) VALUES(?,?,?,?,?,?)',(id,user,pk_label(label),cred_id,public_key,time.time()))
 return id
def pk_creds(user):
 with connect() as c: return [r[0] for r in c.execute('SELECT cred_id FROM person_passkeys WHERE user=? ORDER BY created',(user,))]
def pk_find(cred_id):
 with connect() as c: r=c.execute('SELECT * FROM person_passkeys WHERE cred_id=?',(cred_id if isinstance(cred_id,str) else '',)).fetchone()
 return dict(r) if r else None
def pk_person(user):
 with connect() as c: r=c.execute('SELECT name FROM users WHERE id=?',(user,)).fetchone()
 return r['name'] if r else 'A removed person'
def pk_used(id,counter):
 """Count a good signature: False when the passkey went meanwhile, or its counter did not go up (a copied key), decided in one statement."""
 with connect() as c:
  return c.execute('UPDATE person_passkeys SET counter=?,last_used=? WHERE id=? AND ((counter=0 AND ?=0) OR counter<?)',(counter,time.time(),id,counter,counter)).rowcount==1
def pk_end_sessions(c,user='',keep=''):
 """Sign out the browsers that came in with a passkey: one person's or everyone's. keep: the hash of a session that stays."""
 return c.execute('DELETE FROM sso_sessions WHERE provider=? AND hash<>?'+(' AND user=?' if user else ''),(PASSKEY,keep,*((user,) if user else ()))).rowcount
def person_codes_gone(c,user):
 """Apps this person approved that have not fetched their key yet get none. The code goes with the note whose it is: a code without that note would become a key of
 the hub's own account (hubweb/oauth_store.py exchange_code), which is what offboarding left for a minute before 1.332.0."""
 for sql in ('DELETE FROM oauth_codes WHERE hash IN (SELECT hash FROM oauth_person_codes WHERE user=?)','DELETE FROM oauth_person_codes WHERE user=?'):
  try: c.execute(sql,(user,))
  except sqlite3.OperationalError: pass   # made by hubweb/oauth_store.py
def pk_shut(c,user):
 """Whoever is in with a passkey of this person's is out, in the caller's transaction: their browsers, the app approvals that wait, and the key their page works with, so
 that a call which was already on its way when this happened finds nobody (the next sign-in makes a new one). Returns how many browsers."""
 from hubstore.tokens import tokens_revoke_in   # here: it comes later (store.py MODULES)
 n=pk_end_sessions(c,user); person_codes_gone(c,user)
 for r in c.execute("SELECT t.id FROM tokens t JOIN token_users u ON u.token=t.id WHERE u.user=? AND t.id LIKE 'ps\\_%' ESCAPE '\\'",(user,)).fetchall(): tokens_revoke_in(c,r['id'])
 return n
def pk_moved(c,user):
 """This person signs in with a provider from now on (hubstore/sso.py, scim.py): their passkeys and an open invite are over for good, and do not come back when the
 provider's link is taken away again."""
 from hubstore.invites import inv_end
 inv_end(c,user,why='they sign in with your sign-in provider now')
 if pk_drop(c,user): pk_shut(c,user)
def pk_drop(c,user,id=''):
 """Forget one of a person's passkeys, or all of them; their unanswered questions go too. Returns how many. The caller shuts out who is in with one (pk_shut)."""
 n=c.execute('DELETE FROM person_passkeys WHERE user=?'+(' AND id=?' if id else ''),(user,*((id,) if id else ()))).rowcount
 c.execute('DELETE FROM person_ceremonies WHERE user=?',(user,))
 return n
