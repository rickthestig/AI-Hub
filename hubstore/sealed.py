"""Secrets sealed in the database (hub 1.59.0): the chat apps' signing secrets and each event webhook's address and signing secret.

The database is not encrypted (docs/security-overview.md), and copies of it end up in backups and off-disk copies. So these secrets are kept
sealed: AES-256-GCM (AES-256-CCM in FIPS mode, hubstore/fips.py) with a key derived (HKDF-SHA256) from the hub's web token, which lives on the secrets volume, never in the database, a
backup or a project. A copy of the database alone cannot open them. Each value is bound to what it is for (`purpose`, such as
"webhook-secret:wh_..."), so a sealed value moved to another row does not open there. Sealed text starts with "sealed:v1:".

If the web token is replaced, values sealed with the old one no longer open: the portal says so, and the owner enters them again (a chat app's
secret) or makes a new one (a webhook's secret). Nothing here ever logs or returns a secret except to the code that asked to open it."""
import json, os, threading
from pathlib import Path
from hubstore.fips import box_open, box_seal, hkdf

SEAL_PREFIX='sealed:v1:'
_SEAL=[None,None]   # (the token's mtime and size, the derived key)
_SEAL_LOCK=threading.Lock()

class SealError(ValueError):
 """A sealed value could not be opened: the web token changed, or the value was not sealed for this purpose."""

def _seal_key():
 path=Path(os.environ.get('WEB_TOKEN_FILE','/run/secrets/web_token'))
 try:
  st=path.stat(); stamp=(st.st_mtime_ns,st.st_size)
  with _SEAL_LOCK:
   if _SEAL[0]!=stamp:
    token=path.read_text().strip().encode()
    if not token: raise OSError('empty')
    _SEAL[1]=hkdf(token,b'aihub-sealed-v1',b'chat and webhook secrets'); _SEAL[0]=stamp
   return _SEAL[1]
 except OSError: raise SealError('The hub cannot read its web token file, so it cannot keep this secret sealed') from None

def seal(text,purpose):
 """Seal a secret for one purpose. Returns text to store."""
 if not isinstance(text,str) or not text: raise ValueError('Nothing to seal')
 return SEAL_PREFIX+box_seal(_seal_key(),text.encode('utf-8'),purpose.encode('utf-8'))   # the key first: no web token, no secret

def unseal(stored,purpose):
 """Open a sealed secret, or raise SealError. '' stays ''."""
 if not stored: return ''
 if not isinstance(stored,str) or not stored.startswith(SEAL_PREFIX): raise SealError('This secret was not sealed by this hub: enter it again')
 body=stored[len(SEAL_PREFIX):]
 try: return box_open(_seal_key(),body,purpose.encode('utf-8')).decode('utf-8')
 except SealError: raise
 except Exception: pass
 for key in _carried_keys():   # sealed by the hub this one started from (hub 1.106.0)
  try: return box_open(key,body,purpose.encode('utf-8')).decode('utf-8')
  except Exception: pass
 raise SealError('This secret was sealed with another web token (the hub\'s token was replaced, or the database came from another hub): enter it again')

def sealed_ok(stored,purpose):
 """Whether a sealed value opens (for the portal's view: set, or needs entering again). Never returns the secret."""
 try: return bool(unseal(stored,purpose))
 except SealError: return False

# ---- keys carried from another hub (hub 1.106.0, hubstore/start_from.py) -------------------------------------------------------------
# A hub that started from a backup which carried its old hub's sealed-secrets key keeps that key in meta('sealed_carried'): a JSON list,
# each entry wrapped with this hub's own seal key, so the database alone still opens nothing. unseal tries them when this hub's key fails.
CARRIED_ROW='sealed_carried'
CARRIED_AAD=b'aihub-sealed-carried-v1'
_CARRIED=[None,None]   # (this hub's seal key, the row's text), the opened keys

def carried_wrap(key,seal_key=None):
 """Wrap another hub's seal key with this hub's own (or seal_key), for the meta row sealed_carried."""
 return box_seal(seal_key or _seal_key(),key,CARRIED_AAD)
def carried_open(text,seal_key=None):
 """The other hub's seal key from one wrapped entry, or raises."""
 return box_open(seal_key or _seal_key(),text,CARRIED_AAD)
def _carried_keys():
 try:
  from hubstore.db import connect   # here: importing this module opens no database
  with connect() as c: r=c.execute('SELECT value FROM meta WHERE key=?',(CARRIED_ROW,)).fetchone()
 except Exception: return []
 if not r: return []
 key=_seal_key()
 with _SEAL_LOCK:
  if _CARRIED[0]==(key,r[0]): return _CARRIED[1]
 try: entries=[e for e in json.loads(r[0]) if isinstance(e,str)]
 except ValueError: entries=[]
 keys=[]
 for e in entries:
  try: keys.append(carried_open(e,key))
  except Exception: pass   # wrapped under an earlier web token: no longer opens
 with _SEAL_LOCK: _CARRIED[0]=(key,r[0]); _CARRIED[1]=keys
 return keys
