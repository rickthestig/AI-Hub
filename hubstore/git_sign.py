"""SSH signing of the Git link's commits (hub 1.86.0; docs/git-link.md, Signing).

The Git link makes commits through GitHub's API, so no git program signs them: the hub writes the commit object itself, exactly as Git
stores it, signs it as an SSH signature (the SSHSIG format `git commit -S` with gpg.format ssh makes, namespace "git") and hands GitHub the
signature with the commit. GitHub stores it in the commit's gpgsig header and shows Verified when the public key is one of the account's
signing keys. GitLab's API takes no signature, so signing is for GitHub links only.

The private key never leaves the hub's database (sealed like the link's token) or the file the owner points the link at (a Docker secret,
for example). Nothing here logs a key, and errors never quote one. Ed25519, ECDSA (P-256, P-384, P-521) and RSA keys work; a key with a
passphrase does not, since nobody is there to type it."""
import base64, calendar, hashlib, struct, time
from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

NAMESPACE=b'git'; HASH_ALG=b'sha512'; KEY_MAX=16384
ARMOR_BEGIN='-----BEGIN SSH SIGNATURE-----'; ARMOR_END='-----END SSH SIGNATURE-----'
_EC_HASH={'nistp256':hashes.SHA256,'nistp384':hashes.SHA384,'nistp521':hashes.SHA512}

def _string(b): return struct.pack('>I',len(b))+b
def _mpint(n):
 if n==0: return _string(b'')
 data=n.to_bytes((n.bit_length()+8)//8,'big')   # one spare bit keeps a positive number's top bit clear
 return _string(data)

class Signer:
 """One loaded private key. public: its OpenSSH public key line (what the owner adds to GitHub as a signing key); fingerprint: SHA256:..."""
 def __init__(self,key):
  self.key=key
  line=key.public_key().public_bytes(serialization.Encoding.OpenSSH,serialization.PublicFormat.OpenSSH).decode('ascii')
  self.public=line; self.blob=base64.b64decode(line.split()[1]); self.kind=line.split()[0]
  self.fingerprint='SHA256:'+base64.b64encode(hashlib.sha256(self.blob).digest()).decode('ascii').rstrip('=')
 def _raw(self,data):
  """(signature algorithm, signature blob) of data with this key."""
  k=self.key
  if isinstance(k,ed25519.Ed25519PrivateKey): return b'ssh-ed25519',k.sign(data)
  if isinstance(k,rsa.RSAPrivateKey): return b'rsa-sha2-512',k.sign(data,padding.PKCS1v15(),hashes.SHA512())
  if isinstance(k,ec.EllipticCurvePrivateKey):
   curve=self.kind.rsplit('-',1)[-1]
   r,s=decode_dss_signature(k.sign(data,ec.ECDSA(_EC_HASH[curve]())))
   return self.kind.encode('ascii'),_mpint(r)+_mpint(s)
  raise ValueError('signing key: use an Ed25519, ECDSA or RSA key')
 def sign(self,message,namespace=NAMESPACE):
  """The armored SSH signature of message (bytes), namespace git unless another is named (hub 1.128.0: signed provenance signs with
  aihub-provenance, hubstore/provenance.py), as ssh-keygen -Y sign makes it."""
  digest=hashlib.sha512(message).digest()
  signed=b'SSHSIG'+_string(namespace)+_string(b'')+_string(HASH_ALG)+_string(digest)
  alg,sig=self._raw(signed)
  blob=b'SSHSIG'+struct.pack('>I',1)+_string(self.blob)+_string(namespace)+_string(b'')+_string(HASH_ALG)+_string(_string(alg)+_string(sig))
  text=base64.b64encode(blob).decode('ascii')
  return '\n'.join([ARMOR_BEGIN]+[text[i:i+70] for i in range(0,len(text),70)]+[ARMOR_END])+'\n'

def load_key(text):
 """A Signer for an OpenSSH private key (the file ssh-keygen writes, such as id_ed25519). ValueError, never quoting the key, when it is
 not one, has a passphrase or is a kind Git cannot sign with."""
 if isinstance(text,bytes):
  try: text=text.decode('ascii')
  except UnicodeDecodeError: raise ValueError('signing key: not an OpenSSH private key (it is not text)') from None
 if not isinstance(text,str) or not text.strip(): raise ValueError('signing key: empty')
 if len(text)>KEY_MAX: raise ValueError('signing key: too long for a private key')
 text=text.strip().replace('\r\n','\n')+'\n'
 if 'PRIVATE KEY' not in text: raise ValueError('signing key: paste the private key file (it starts with -----BEGIN OPENSSH PRIVATE KEY-----), not the .pub file')
 locked='signing key: it has a passphrase. Make a key for the hub without one (ssh-keygen -t ed25519 -N "" -f hub_signing)'
 if text.startswith('-----BEGIN OPENSSH PRIVATE KEY-----'):
  try: head=base64.b64decode(''.join(text.split('\n')[1:-2]))[:64]
  except ValueError: head=b''
  if b'bcrypt' in head: raise ValueError(locked)   # openssh-key-v1 names its KDF up front: none when unlocked
 if 'ENCRYPTED' in text.split('\n',1)[0]: raise ValueError(locked)
 try:
  if text.startswith('-----BEGIN OPENSSH PRIVATE KEY-----'): key=serialization.load_ssh_private_key(text.encode('ascii'),password=None)
  else: key=serialization.load_pem_private_key(text.encode('ascii'),password=None)
 except TypeError: raise ValueError(locked) from None
 except (ValueError,UnsupportedAlgorithm): raise ValueError('signing key: not an OpenSSH private key the hub can read') from None
 if not isinstance(key,(ed25519.Ed25519PrivateKey,rsa.RSAPrivateKey,ec.EllipticCurvePrivateKey)): raise ValueError('signing key: use an Ed25519, ECDSA or RSA key')
 if isinstance(key,ec.EllipticCurvePrivateKey) and key.curve.name not in ('secp256r1','secp384r1','secp521r1'): raise ValueError('signing key: ECDSA keys must be P-256, P-384 or P-521')
 if isinstance(key,rsa.RSAPrivateKey) and key.key_size<2048: raise ValueError('signing key: an RSA key needs at least 2048 bits')
 return Signer(key)

def _when(date):
 """Git's '<seconds> +0000' for an ISO date like 2026-12-08T05:39:00Z (the only form the link sends)."""
 return '%d +0000'%calendar.timegm(time.strptime(date,'%Y-%m-%dT%H:%M:%SZ'))
def _person(p): return f"{' '.join(str(p['name']).replace('<','').replace('>','').split())} <{str(p['email']).replace('<','').replace('>','').strip()}> {_when(p['date'])}"
def commit_object(tree,parents,author,committer,message,signature=''):
 """The commit as Git stores it: what is signed (without signature) and what its id is the SHA-1 of (with it)."""
 head=f'tree {tree}\n'+''.join(f'parent {p}\n' for p in parents)+f'author {_person(author)}\ncommitter {_person(committer)}\n'
 if signature: head+='gpgsig '+signature.rstrip('\n').replace('\n','\n ')+'\n'
 return (head+'\n'+message).encode('utf-8')
def commit_id(obj): return hashlib.sha1(b'commit %d\x00'%len(obj)+obj).hexdigest()
