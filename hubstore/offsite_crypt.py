"""Encryption for off-disk backup copies (hubstore/offsite.py), and the recovery key the owner keeps.

A copy is the verified backup file, encrypted with AES-256-GCM in 1 MiB chunks so a file of any size streams through memory. Each chunk's nonce
is a random 8-byte prefix plus the chunk's number, and its authenticated data is the file header plus the chunk's number and a last-chunk flag:
a chunk that is changed, moved, dropped or cut off makes the whole copy fail to open.

File layout: b'AIHB', version 1 (2 with AES-256-CCM, from a hub in FIPS mode), key id (8 bytes: the start of SHA-256 of the key, so a wrong recovery key is named as such), nonce prefix
(8 bytes), chunk size (4 bytes, big-endian); then each chunk as last flag (1 byte), length (4 bytes), ciphertext with its 16-byte tag.

The key is 32 random bytes kept in the hub's database. The owner keeps it as a recovery key: base32 in groups of four, which they need to open a
copy when the hub's own disk is gone (deploy/restore_backup.py). Pure functions only: this module imports nothing from the hub but hubstore/fips.py, which opens nothing, so the restore
tool can use it on a computer without the hub.
"""
import base64, hashlib, os, secrets, struct
from cryptography.hazmat.primitives.ciphers.aead import AESCCM, AESGCM
from hubstore.fips import enforced

MAGIC=b'AIHB'; VERSION=1; CHUNK=1<<20
VERSION_CCM=2   # hub 1.281.0: the same layout with AES-256-CCM, which a hub in FIPS mode writes (hubstore/fips.py); every hub from then on opens both
CCM_CHUNK_MAX=(1<<24)-1   # what AES-CCM takes at once with a 12-byte nonce
HEADER=struct.Struct('>4sB8s8sI'); FRAME=struct.Struct('>BI'); TAG=16
SUFFIX='.aihb'   # copies are named after the backup they hold: hub-YYYYmmdd-HHMMSS.sqlite3.aihb

def new_key(): return secrets.token_bytes(32)
def key_id(key): return hashlib.sha256(key).digest()[:8]
def recovery_text(key):
    """The key as the owner writes it down: 52 base32 letters and digits in groups of four."""
    text=base64.b32encode(key).decode().rstrip('=')
    return '-'.join(text[i:i+4] for i in range(0,len(text),4))
def parse_recovery(text):
    """A recovery key as typed (any case, spaces or dashes) back to the 32-byte key."""
    clean=''.join(ch for ch in str(text).upper() if ch.isalnum())
    try: key=base64.b32decode(clean+'='*(-len(clean)%8))
    except ValueError: key=b''
    if len(key)!=32: raise ValueError('That is not a recovery key: it should be 52 letters and digits (13 groups of four)')
    return key

def _aad(header,index,last): return header+struct.pack('>IB',index,last)
def _nonce(header,index): return header[13:21]+struct.pack('>I',index)   # the header's nonce prefix, then the chunk number
def encrypt_file(src,dst,key):
    """Encrypt the file at src into dst. Returns (sha256 of src, sha256 of dst)."""
    with open(src,'rb') as f, open(dst,'wb') as out:
        result=encrypt_stream(f,out,key)
        out.flush(); os.fsync(out.fileno())
    return result
def encrypt_stream(f,out,key):
    """Encrypt what the readable binary f holds into the writable binary out (hub 1.102.0: a deploy backup is piped through the hub this way,
    deploy/home-deploy.py). Returns (sha256 of what was read, sha256 of what was written)."""
    version,cipher=(VERSION_CCM,AESCCM) if enforced() else (VERSION,AESGCM)
    header=HEADER.pack(MAGIC,version,key_id(key),secrets.token_bytes(8),CHUNK); box=cipher(key)
    plain=hashlib.sha256(); sealed=hashlib.sha256(header)
    out.write(header); block=_fill(f,CHUNK); index=0
    while True:
        following=_fill(f,CHUNK); last=0 if following else 1
        plain.update(block)
        ct=box.encrypt(_nonce(header,index),block,_aad(header,index,last))
        frame=FRAME.pack(last,len(ct))+ct; out.write(frame); sealed.update(frame)
        if last: break
        block=following; index+=1
        if index>=1<<32: raise ValueError('file too large to encrypt')
    return plain.hexdigest(),sealed.hexdigest()
def _fill(f,size):
    """Up to size bytes: a pipe can hand back less than asked before its end, so read until full or the end."""
    parts=[]; got=0
    while got<size:
        data=f.read(size-got)
        if not data: break
        parts.append(data); got+=len(data)
    return b''.join(parts)

def _read(f,size,what):
    data=_fill(f,size)
    if len(data)!=size: raise ValueError(f'the copy is cut short ({what} missing)')
    return data
def read_header(f):
    """The header of an open copy: (header bytes, key id, chunk size). Raises ValueError for a file that is not a copy."""
    header=_fill(f,HEADER.size)
    if len(header)!=HEADER.size: raise ValueError('not an AI Hub backup copy (too short)')
    magic,version,kid,_,chunk=HEADER.unpack(header)
    if magic!=MAGIC: raise ValueError('not an AI Hub backup copy')
    if version not in (VERSION,VERSION_CCM): raise ValueError(f'backup copy format {version} is newer than this tool understands')
    if not 0<chunk<=(CCM_CHUNK_MAX if version==VERSION_CCM else 64<<20): raise ValueError('damaged backup copy header')
    return header,kid,chunk
def decrypt_file(src,dst,key):
    """Decrypt the copy at src into dst. Returns the sha256 of what it wrote. Raises ValueError for a wrong key or a damaged or cut-short copy."""
    with open(src,'rb') as f, open(dst,'wb') as out: return decrypt_stream(f,out,key)
def decrypt_stream(f,out,key):
    """Decrypt the copy that the readable binary f holds into out (None: check it only). Returns the sha256 of the plain bytes."""
    plain=hashlib.sha256()
    header,kid,chunk=read_header(f)
    if kid!=key_id(key): raise ValueError('this recovery key does not match the copy (the copy was made with key '+kid.hex()[:8]+', this key is '+key_id(key).hex()[:8]+')')
    box=(AESCCM if header[4]==VERSION_CCM else AESGCM)(key); index=0
    while True:
        last,size=FRAME.unpack(_read(f,FRAME.size,'a chunk header'))
        if last not in (0,1) or not TAG<=size<=chunk+TAG: raise ValueError('the copy is damaged (bad chunk header)')
        sealed=_read(f,size,'chunk data')
        try: block=box.decrypt(_nonce(header,index),sealed,_aad(header,index,last))
        except Exception: raise ValueError(f'the copy is damaged or was changed (chunk {index} does not check out)') from None
        if out is not None: out.write(block)
        plain.update(block)
        if last: break
        index+=1
    if f.read(1): raise ValueError('the copy has extra data after its last chunk')
    return plain.hexdigest()
