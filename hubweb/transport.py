"""Encryption in transit (hub 1.102.0, docs/encryption.md): whether a request crossed the network unencrypted, and what the hub does about it.

The hub itself speaks plain HTTP inside its container; HTTPS ends at the proxy in front of it (SWAG, Caddy or nginx), which says so in the
X-Forwarded-Proto header. A computer's or a connector's key that reaches the hub over plain HTTP from another machine has crossed the network
in the clear. The owner picks what happens (Settings, Security, Encryption; hubstore/atrest.py atrest_set plain_http):
- allow   nothing
- warn    (the default) the key is remembered (its id, never the key) and the transport-plain alert says so; the request goes through
- refuse  the request is turned away with 403. The portal, people's own pages and sign-in are never refused here, so nobody is locked out
          of the place where this is changed; this computer itself (loopback) is never refused either.
HSTS (opt-in): browsers are told to use only HTTPS for the hub's address. It covers the whole host name, every other site on it included, so
it is off until the owner turns it on, and it is only sent on HTTPS requests.

Nothing here changes how a computer or a connector talks to the hub: a client that already uses https:// (every address the setup guide
gives) sees no difference."""
import ipaddress

HSTS_VALUE=b'max-age=31536000'
def _ip(text):
 try: return ipaddress.ip_address(str(text).split('%')[0])
 except ValueError: return None
def forwarded_proto(headers):
 """The scheme the proxy says the caller used ('' when no proxy said)."""
 return headers.get(b'x-forwarded-proto',b'').decode('ascii','replace').split(',')[0].strip().lower()
def is_https(scope,headers):
 return forwarded_proto(headers)=='https' or (not forwarded_proto(headers) and scope.get('scheme')=='https')
def is_plain(scope,headers):
 """True when the request crossed a network unencrypted: neither the proxy nor the server saw HTTPS, and it came from another machine. A
 caller whose address the hub cannot read (a test client, a socket) counts as not plain: the hub only reports what it can see."""
 if is_https(scope,headers): return False
 client=scope.get('client'); ip=_ip(client[0]) if client else None
 if ip is None: return False
 if ip.version==6 and ip.ipv4_mapped: ip=ip.ipv4_mapped
 return not ip.is_loopback
def with_hsts(message):
 """An http.response.start message with Strict-Transport-Security added (unless the answer already has one)."""
 headers=list(message.get('headers') or [])
 if any(k.lower()==b'strict-transport-security' for k,_ in headers): return message
 return dict(message,headers=headers+[(b'strict-transport-security',HSTS_VALUE)])
REFUSED='This hub takes computer and app keys only over HTTPS: use the https:// address (the owner set this in Settings, Security, Encryption)'
