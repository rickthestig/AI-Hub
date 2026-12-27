"""The WebAuthn side of people's own passkeys (hub 1.332.0; stored by hubstore/person_passkeys.py, used by hubweb/invite_web.py and invite_ops.py). The signature, client
data and attestation checks are the ones the hub's own account uses (hubweb/login_creds.py, webauthn_cose.py). Every answer needs the device's own check of the person
(user verification: a fingerprint, face or PIN), the hub's exact address, and a question asked once in the last five minutes."""
import hashlib, struct
import store
from hubweb import login_creds as lc, webauthn_cose

class PasskeyRefused(Exception):
 """An answer the hub turns away: the message is for the page, `why` for the audit trail."""
 def __init__(self,message,why=''): super().__init__(message); self.why=why or message
AGAIN='That passkey did not work here. Try again.'
def handle(user): return lc.b64u(('p:'+user).encode())   # what the passkey remembers whom it is for; never the hub account's
def create_options(ask,challenge,user,name):
 """What navigator.credentials.create needs (static/js/person-passkey.js). exclude: passkeys this person has, so the device that holds one says so."""
 return dict(ask=ask,challenge=challenge,rp_id=lc.RP_ID,rp_name=store.hub_name(),user_id=handle(user),user_name=name,exclude=store.pk_creds(user))
def get_options(ask,challenge,user=''):
 """What navigator.credentials.get needs. No user: the device offers what it has for this hub, and the page learns nothing about who is on it."""
 return dict(ask=ask,challenge=challenge,rp_id=lc.RP_ID,allow=store.pk_creds(user) if user else [])
def _raw(data,key):
 v=data.get(key) if isinstance(data,dict) else None
 if not isinstance(v,str) or not v: raise ValueError('missing '+key)
 return lc.unb64u(v)
def asked(data,*purposes):
 """The question this answer belongs to, used up now, whatever comes of it."""
 q=store.pk_answered(data.get('ask') if isinstance(data,dict) else '',purposes)
 if not q: raise PasskeyRefused('That took too long, or the page was open twice. Try again.','passkey question unknown, answered or expired')
 return q
def new_passkey(question,data):
 """(credential id, public key) of the passkey the browser just made for this question."""
 try:
  lc._client_data(_raw(data,'client_data_json'),'webauthn.create',question['challenge'])
  raw=_raw(data,'attestation_object'); cred,spki=webauthn_cose.key_from_attestation(raw,lc.RP_ID)   # this hub's address, a person present, a key it knows how to check
  if not webauthn_cose.flags(raw)&4: raise PasskeyRefused('Your device did not check that it is you. Use one with a fingerprint, face or PIN.','no user verification')
  if cred!=_raw(data,'id') or not 16<=len(cred)<=1023: raise ValueError('the id does not match')
  lc.serialization.load_der_public_key(spki)
 except (ValueError,KeyError,TypeError,IndexError,AttributeError,RecursionError) as e: raise PasskeyRefused('The passkey could not be kept. Try again, or use another device or password manager.','bad registration: '+str(e)[:120]) from None
 return lc.b64u(cred),lc.b64u(spki)
def signed_by(question,data):
 """The passkey row whose signature this answer carries, checked and counted. Who may sign in with it is asked by the caller (store.pk_refusal)."""
 try:
  cred=lc.b64u(_raw(data,'id')); row=store.pk_find(cred)
  if not row: raise PasskeyRefused('This hub does not know that passkey. Ask the hub\'s owner for a new invite link.','unknown passkey')
  if question['user'] and row['user']!=question['user']: raise PasskeyRefused('That is somebody else\'s passkey.','the passkey of another person')
  raw=_raw(data,'client_data_json'); auth=_raw(data,'authenticator_data'); lc._client_data(raw,'webauthn.get',question['challenge'])
  if len(auth)<37 or auth[:32]!=hashlib.sha256(lc.RP_ID.encode()).digest(): raise ValueError('wrong relying party')
  if not auth[32]&1 or not auth[32]&4: raise ValueError('no user presence or verification')
  if data.get('user_handle') and data['user_handle'].rstrip('=')!=handle(row['user']): raise ValueError('the passkey names another person')
  if not lc._verify_signature(lc.unb64u(row['public_key']),_raw(data,'signature'),auth+hashlib.sha256(raw).digest()): raise ValueError('bad signature')
  counter=struct.unpack('>I',auth[33:37])[0]
 except (ValueError,KeyError,TypeError,AttributeError,RecursionError) as e: raise PasskeyRefused(AGAIN,'bad passkey answer: '+str(e)[:120]) from None
 if not store.pk_used(row['id'],counter): raise PasskeyRefused(AGAIN,'the passkey was removed, or its counter did not go up (a copied key?)')
 return row
