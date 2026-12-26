"""Web Push for phone and desktop alerts: VAPID sender keys (RFC 8292) and the aes128gcm message encryption (RFC 8291), built on the
cryptography package the hub already uses. No other dependency and no outside service but the browser's own push service. hubstore/notify_send.py
sends; this module only builds the request."""
import base64, json, secrets, struct, time
from urllib.parse import urlsplit
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from hubstore.fips import refuse

WP_REFUSED='Web Push fixes AES-GCM with a nonce the FIPS module does not make, so alerts do not go to phones and browsers'
WP_RECORD=4096  # one record holds the whole message
def wp_b64(data): return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')
def wp_unb64(text):
 text=str(text or '').strip()
 return base64.urlsafe_b64decode(text+'='*(-len(text)%4))
def _wp_point(key): return key.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
def _wp_private(secret): return ec.derive_private_key(int.from_bytes(wp_unb64(secret),'big'),ec.SECP256R1())
def vapid_new():
 """A new sender key pair: (secret, public key), both base64url. The secret stays in the hub's database; browsers get the public key."""
 key=ec.generate_private_key(ec.SECP256R1())
 return wp_b64(key.private_numbers().private_value.to_bytes(32,'big')),wp_b64(_wp_point(key))
def vapid_public(secret): return wp_b64(_wp_point(_wp_private(secret)))
def vapid_auth(endpoint,secret,subject,now=None):
 """The Authorization header for one push service: a JWT signed with the sender key (ES256), valid for 12 hours, naming who to contact."""
 parts=urlsplit(endpoint); key=_wp_private(secret)
 enc=lambda d: wp_b64(json.dumps(d,separators=(',',':')).encode())
 signing=enc({'typ':'JWT','alg':'ES256'})+'.'+enc({'aud':f'{parts.scheme}://{parts.netloc}','exp':int((now or time.time())+12*3600),'sub':subject})
 r,s=decode_dss_signature(key.sign(signing.encode(),ec.ECDSA(hashes.SHA256())))
 return f'vapid t={signing}.{wp_b64(r.to_bytes(32,"big")+s.to_bytes(32,"big"))}, k={wp_b64(_wp_point(key))}'
def _wp_hkdf(salt,ikm,info,length): return HKDF(algorithm=hashes.SHA256(),length=length,salt=salt,info=info).derive(ikm)
def wp_encrypt(plaintext,p256dh,auth,salt=None,sender=None):
 """The aes128gcm body of one push message for a browser's subscription keys (p256dh, auth). salt and sender (an EC private key) are random
 unless given, which only the RFC 8291 test vector does."""
 refuse(WP_REFUSED)
 ua=wp_unb64(p256dh); secret=wp_unb64(auth)
 if len(ua)!=65 or ua[0]!=4 or len(secret)!=16: raise ValueError('That is not a browser push subscription (its keys are wrong)')
 if len(plaintext)+17>WP_RECORD: raise ValueError('The alert is too long to send')
 sender=sender or ec.generate_private_key(ec.SECP256R1()); salt=salt or secrets.token_bytes(16); mine=_wp_point(sender)
 shared=sender.exchange(ec.ECDH(),ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),ua))
 ikm=_wp_hkdf(secret,shared,b'WebPush: info\x00'+ua+mine,32)
 cek=_wp_hkdf(salt,ikm,b'Content-Encoding: aes128gcm\x00',16); nonce=_wp_hkdf(salt,ikm,b'Content-Encoding: nonce\x00',12)
 return salt+struct.pack('>IB',WP_RECORD,len(mine))+mine+AESGCM(cek).encrypt(nonce,plaintext+b'\x02',None)
