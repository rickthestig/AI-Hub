"""Secrets sealed in the database (hub 1.59.0): the chat apps' signing secrets and each event webhook's address and signing secret.

The database is not encrypted (docs/security-overview.md), and copies of it end up in backups and off-disk copies. So these secrets are kept
sealed: AES-256-GCM with a key derived (HKDF-SHA256) from the hub's web token, which lives on the secrets volume, never in the database, a
backup or a project. A copy of the database alone cannot open them. Each value is bound to what it is for (`purpose`, such as
"webhook-secret:wh_..."), so a sealed value moved to another row does not open there. Sealed text starts with "sealed:v1:".

If the web token is replaced, values sealed with the old one no longer open: the portal says so, and the owner enters them again (a chat app's
secret) or makes a new one (a webhook's secret). Nothing here ever logs or returns a secret except to the code that asked to open it."""
import base64, os, secrets, threading
from pathlib import Path
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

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
    _SEAL[1]=HKDF(algorithm=hashes.SHA256(),length=32,salt=b'aihub-sealed-v1',info=b'chat and webhook secrets').derive(token); _SEAL[0]=stamp
   return _SEAL[1]
 except OSError: raise SealError('The hub cannot read its web token file, so it cannot keep this secret sealed') from None

def seal(text,purpose):
 """Seal a secret for one purpose. Returns text to store."""
 if not isinstance(text,str) or not text: raise ValueError('Nothing to seal')
 nonce=secrets.token_bytes(12)
 box=AESGCM(_seal_key()).encrypt(nonce,text.encode('utf-8'),purpose.encode('utf-8'))
 return SEAL_PREFIX+base64.urlsafe_b64encode(nonce+box).decode('ascii')

def unseal(stored,purpose):
 """Open a sealed secret, or raise SealError. '' stays ''."""
 if not stored: return ''
 if not isinstance(stored,str) or not stored.startswith(SEAL_PREFIX): raise SealError('This secret was not sealed by this hub: enter it again')
 try:
  raw=base64.urlsafe_b64decode(stored[len(SEAL_PREFIX):].encode('ascii'))
  return AESGCM(_seal_key()).decrypt(raw[:12],raw[12:],purpose.encode('utf-8')).decode('utf-8')
 except SealError: raise
 except Exception: raise SealError('This secret was sealed with another web token (the hub\'s token was replaced, or the database came from another hub): enter it again') from None

def sealed_ok(stored,purpose):
 """Whether a sealed value opens (for the portal's view: set, or needs entering again). Never returns the secret."""
 try: return bool(unseal(stored,purpose))
 except SealError: return False
