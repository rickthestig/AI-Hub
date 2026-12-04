"""The networks each key is used from (hub 1.49.0), for the networks alert: a key used from a network it had not used before.

A network is an IPv4 /24 or an IPv6 /48. Every address on the local network (private, loopback, link-local and shared address space, such
as Tailscale's) counts as one network, and so do the outbound addresses Anthropic publishes for Claude's connectors, so a connector that
calls from many of them is one network. Behind Cloudflare the caller's own address (CF-Connecting-IP) counts, and only when the request came
from one of Cloudflare's published addresses. The address is the one the audit trail records (hubweb/audit_web.Call: the proxy's X-Real-IP,
else the socket's).

A key's first network is learned quietly (every key starts somewhere, and a key used before this version has none recorded yet); each new
network after that raises the networks alert (hubstore/notify_events.alert_key_network) for the owner and, on a multi-user hub, the key's
person, and adds a key_new_network entry to the audit trail. Nothing is ever refused here: it only tells. A network unused for KN_KEEP days is
forgotten, and so are the networks of a revoked key. The Guard (server.py) checks each key and network once an hour at most (the cache
here), so a busy key costs no database work."""
import ipaddress, threading, time
from hubstore.audit_trail import audit_trail_record
from hubstore.db import connect
from hubstore.notify_events import alert_key_network

KN_V4=24; KN_V6=48; KN_KEEP=180*86400; KN_PER_KEY=100; KN_TOUCH=3600; KN_CACHE_MAX=20000
_nets=lambda *names: tuple(ipaddress.ip_network(n) for n in names)
# Cloudflare's published addresses (https://www.cloudflare.com/ips/): a request from one of these came through Cloudflare's proxy.
CLOUDFLARE=_nets('173.245.48.0/20','103.21.244.0/22','103.22.200.0/22','103.31.4.0/22','141.101.64.0/18','108.162.192.0/18','190.93.240.0/20',
 '188.114.96.0/20','197.234.240.0/22','198.41.128.0/17','162.158.0.0/15','104.16.0.0/13','104.24.0.0/14','172.64.0.0/13','131.0.72.0/22',
 '2400:cb00::/32','2606:4700::/32','2803:f800::/32','2405:b500::/32','2405:8100::/32','2a06:98c0::/29','2c0f:f248::/32')
# Services that call from many published addresses: each is one network. Anthropic's outbound addresses (its API documentation, IP addresses).
SERVICES=(('anthropic','Anthropic\'s servers (Claude connectors)',_nets('160.79.104.0/21','153.61.208.0/20')),)
# The local network: private (RFC 1918 and IPv6 unique local), shared address space (carrier NAT, Tailscale), loopback and link-local.
LOCAL=_nets('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','100.64.0.0/10','127.0.0.0/8','169.254.0.0/16','fc00::/7','fe80::/10','::1/128')
with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS key_networks(key TEXT NOT NULL,net TEXT NOT NULL,first REAL NOT NULL,last REAL NOT NULL,PRIMARY KEY(key,net))')
_KN={}; _KN_LOCK=threading.Lock()

def _ip(text):
 try: ip=ipaddress.ip_address(str(text or '').strip().split('%')[0])
 except ValueError: return None
 return ip.ipv4_mapped if ip.version==6 and ip.ipv4_mapped else ip
def _within(ip,nets): return any(ip.version==n.version and ip in n for n in nets)
def key_network_of(address,forwarded=''):
 """(net, shown) for a request's address: net is what is kept, shown is how an alert names it. ('', '') for an address that is not an IP
 (a test client, a socket). forwarded: the CF-Connecting-IP header, used only when the address is Cloudflare's."""
 ip=_ip(address)
 if ip is None: return '',''
 if _within(ip,CLOUDFLARE):
  real=_ip(forwarded)
  if real is None: return 'cloudflare','Cloudflare'
  ip=real
 for name,shown,nets in SERVICES:
  if _within(ip,nets): return 'service:'+name,shown
 if _within(ip,LOCAL): return 'local','the local network'
 net=str(ipaddress.ip_network(f'{ip}/{KN_V4 if ip.version==4 else KN_V6}',strict=False))
 return net,'the network '+net
def key_network_known(key,net):
 """Whether this key's use from this network was recorded within the hour: the Guard's check, with no database work."""
 t=_KN.get((key,net))
 return t is not None and time.monotonic()-t<KN_TOUCH
def key_network_seen(key,net,shown,address=''):
 """Record that a key was used from a network. Returns 'first' (its first network, learned quietly), 'new' (a network new to a key that has
 used others: the networks alert and an audit trail entry) or 'known'. Never raises: a failure here must not stop the request."""
 if not isinstance(key,str) or not key or key=='web' or not net: return 'known'
 state='known'; now=time.time()
 try:
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   if not c.execute('SELECT 1 FROM tokens WHERE id=?',(key,)).fetchone(): return 'known'
   if c.execute('UPDATE key_networks SET last=? WHERE key=? AND net=?',(now,key,net)).rowcount==0:
    c.execute('DELETE FROM key_networks WHERE last<? OR key NOT IN (SELECT id FROM tokens)',(now-KN_KEEP,))   # rare (a new network): tidy then
    had=c.execute('SELECT COUNT(*) FROM key_networks WHERE key=?',(key,)).fetchone()[0]
    if had>=KN_PER_KEY: c.execute('DELETE FROM key_networks WHERE key=? AND net=(SELECT net FROM key_networks WHERE key=? ORDER BY last LIMIT 1)',(key,key))
    c.execute('INSERT INTO key_networks(key,net,first,last) VALUES(?,?,?,?)',(key,net,now,now))
    state='new' if had else 'first'
  with _KN_LOCK:
   if len(_KN)>=KN_CACHE_MAX: _KN.clear()
   _KN[(key,net)]=time.monotonic()
  if state=='new':
   audit_trail_record('key_new_network',kind='sign-in',key=key,target=shown,address=address,detail={'network':net})
   alert_key_network(key,shown)
 except Exception: pass
 return state
def key_networks_forget():
 """Forget the cache (the tests)."""
 with _KN_LOCK: _KN.clear()
