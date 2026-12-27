"""Read the public key out of a WebAuthn attestation object (the data every browser and password manager returns when a passkey is created).
Needed because some providers (password managers such as LastPass) do not implement AuthenticatorAttestationResponse.getPublicKey().
Only what registration needs: a tiny CBOR reader, the authenticator data layout, and the COSE key types for ES256, RS256 and Ed25519."""
import hashlib, struct
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa
def _cbor(data,i=0,depth=0):
 """Decode one CBOR item from data[i:]: returns (value, next index). Unsigned/negative ints, byte and text strings, arrays and maps only."""
 if depth>8 or i>=len(data): raise ValueError('Bad attestation data')
 kind,info=data[i]>>5,data[i]&31; i+=1
 if info<24: n=info
 elif info in (24,25,26,27):
  size={24:1,25:2,26:4,27:8}[info]
  if i+size>len(data): raise ValueError('Bad attestation data')
  n=int.from_bytes(data[i:i+size],'big'); i+=size
 else: raise ValueError('Unsupported attestation encoding')
 if kind==0: return n,i
 if kind==1: return -1-n,i
 if kind in (2,3):
  if i+n>len(data): raise ValueError('Bad attestation data')
  raw=data[i:i+n]; return (raw if kind==2 else raw.decode('utf-8')),i+n
 if kind==4:
  out=[]
  for _ in range(n): item,i=_cbor(data,i,depth+1); out.append(item)
  return out,i
 if kind==5:
  out={}
  for _ in range(n): k,i=_cbor(data,i,depth+1); v,i=_cbor(data,i,depth+1); out[k]=v
  return out,i
 raise ValueError('Unsupported attestation encoding')
def _spki(key): return key.public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
def cose_to_spki(cose):
 kty=cose.get(1)
 if kty==2 and cose.get(-1)==1: return _spki(ec.EllipticCurvePublicNumbers(int.from_bytes(cose[-2],'big'),int.from_bytes(cose[-3],'big'),ec.SECP256R1()).public_key())
 if kty==3: return _spki(rsa.RSAPublicNumbers(int.from_bytes(cose[-2],'big'),int.from_bytes(cose[-1],'big')).public_key())
 if kty==1 and cose.get(-1)==6: return _spki(ed25519.Ed25519PublicKey.from_public_bytes(cose[-2]))
 raise ValueError('This passkey uses a key type the hub does not support (use ES256, RS256 or Ed25519)')
def key_from_attestation(attestation_object,rp_id):
 """(credential_id, SPKI DER) from an attestationObject; checks the relying party and that the authenticator attested a credential."""
 obj,_=_cbor(attestation_object); auth=obj.get('authData') if isinstance(obj,dict) else None
 if not isinstance(auth,bytes) or len(auth)<55: raise ValueError('Attestation data is missing')
 if auth[:32]!=hashlib.sha256(rp_id.encode()).digest(): raise ValueError('Passkey was created for a different site')
 if not auth[32]&1 or not auth[32]&0x40: raise ValueError('The passkey response carries no credential')
 n=struct.unpack('>H',auth[53:55])[0]; cred=auth[55:55+n]; cose,_=_cbor(auth,55+n)
 if len(cred)!=n or not isinstance(cose,dict): raise ValueError('Attestation data is malformed')
 return cred,cose_to_spki(cose)
def flags(attestation_object):
 """The authenticator's flags in an attestationObject key_from_attestation took (hub 1.332.0): 1 present, 4 verified, 64 a credential follows."""
 obj,_=_cbor(attestation_object); return obj['authData'][32]
