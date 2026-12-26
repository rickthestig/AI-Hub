"""Signed event webhooks (hub 1.59.0; docs/chat-and-webhooks.md): the hub posts a small JSON event to the owner's own HTTPS addresses when
something happens, so other tools (a SIEM, n8n, Zapier, a team bot) can act on it. Off until the owner adds a webhook in Settings, Integrations.

What can be sent, by category (a webhook picks the categories it wants, and optionally only some projects):
- saves:     project.saved (a save or a merged save), project.restored (a restored revision)
- handoffs:  handoff.sent, handoff.updated (opened, done or failed), task.sent (a quick task), task.answered
- approvals: approval.waiting (something new waits for a yes), approval.decided (a yes or a no, from the portal, a person's page or chat)
- locks:     lock.taken, lock.released, lock.broken, lock.refused (a lock_files call refused, or a save refused by someone else's lock)
- signins:   signin.allowed, signin.refused (the portal, a person's page, an app or a computer signing in; the chat apps' signature checks)
- usage:     usage.alert (1.71.0: an admin's usage alert crossed its line, hubstore/usage_alerts.py; a project's alert names its project, the
             hub's or a person's none, so a webhook limited to some projects gets only theirs; a person's own alerts are never sent here)
- memories:  memory.check (1.80.0: the weekly memory check ran, hubstore/memory_check.py; the owner's check only, counts only, never a
             memory's name or text, and no project, so a webhook limited to some projects does not get it)
- weekly:    digest.weekly (1.114.0: the weekly digest was made, hubstore/weekly_digest.py; counts only, no project, no title of a task)
- detections: detection.opened (1.126.0: a detection rule opened a case, or an acknowledged one matched again, hubstore/detections.py)
Every event but approval.waiting, usage.alert, memory.check, digest.weekly and detection.opened comes from the audit trail (hubstore/audit_trail.py): webhooks_tick reads the entries added since its last
look, so nothing here sits in the path of a request, and an event is only sent for something the trail recorded. approval.waiting comes from
the approvals inbox (hubstore/approvals.py), looked at every WH_WAITING_EVERY seconds while a webhook wants approvals.

The format is Standard Webhooks (standardwebhooks.com): a POST with Content-Type application/json, the body {"type", "timestamp", "data"}, and
the headers webhook-id (the same on every retry of one event), webhook-timestamp (Unix seconds) and webhook-signature ("v1,<base64 HMAC-SHA256
of '<id>.<timestamp>.<body>' with the secret's bytes>"). The secret is whsec_<base64>, shown once when made. A replaced secret keeps signing too,
as a second signature, for the hours the owner chose, so the receiver can switch over. Data carries names and states only (a project, a
revision, a state, an item that waits): never a file, a prompt, a reply, a summary or a key. Who did it (the person, key, agent and computer)
is in data.by only for a webhook whose people setting is on; it is on by default on a one-person hub and off on a hub for more than one person.

Safety: each webhook's address and secret are sealed (hubstore/sealed.py), never plain in the database, a backup or a log; the portal shows the
host and the last characters only. An address must be https (http only with allow_local). Before each send the host is looked up and every
address it gives is checked: loopback, link-local (cloud metadata), multicast and reserved addresses are always refused, private and shared
(carrier NAT, Tailscale) addresses only with allow_local (a homelab's own service). The connection goes to the address that was checked, so a
name that changes between the check and the send cannot point it elsewhere; redirects are never followed. Retries back off (WH_BACKOFF); after
WH_FAIL_LIMIT failures in a row a webhook is paused and the owner gets an alert ('alerts'). A 410 answer pauses it at once.
Hub 1.238.0: an event the receiver itself refuses (WH_REFUSED: 400, 413 or 422) WH_REFUSED_TRIES times is skipped and counted as missed, so one
event it cannot handle no longer holds up every later one. After WH_SKIP_ROW skipped in a row with none taken between, the receiver refuses
everything rather than one event: nothing more is skipped, and it is retried and paused as for any other failure.
New tables only (webhooks, webhook_events, webhook_refused); the state is the meta row webhooks_state."""
import base64, hashlib, hmac, http.client, ipaddress, json, secrets, socket, ssl, threading, time
from urllib.parse import urlsplit
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.identity import hub_name
from hubstore.notify_send import notify_event
from hubstore.redact import redact
from hubstore.sealed import SealError, seal, sealed_ok, unseal
from hubstore.teamwork import hub_mode

WH_EVENTS={'saves':'A project got a new revision: a save, a merged save or a restored revision',
 'handoffs':'A handoff or quick task was sent, opened, answered, done or failed',
 'approvals':'Something new waits for a yes, or a yes or no was given (in the portal, on a person\'s page or from chat)',
 'locks':'A lock was taken, released, broken or refused',
 'signins':'A sign-in to the portal, a person\'s page, an app or a computer, allowed or refused, and chat requests with a bad signature',
 'usage':'A usage alert crossed its line: usage left low, tokens or cost over an amount, a computer gone quiet or a busy day (Status, Usage alerts)',   # 1.71.0
 'memories':'The weekly memory check ran: how many memories may be stale, unused or doubled up (counts only, never a memory\'s name or text)',   # 1.80.0
 'weekly':'The weekly digest was made: saves, board work, hand-offs, what needs you and what looks stuck (counts only, never a title or text)',   # 1.114.0
 'detections':'A detection rule opened a case, or an acknowledged case matched again (rule, severity, count and project; never a key, a person or an address)'}   # 1.126.0
WH_TYPES={'project.saved':'saves','project.restored':'saves','handoff.sent':'handoffs','handoff.updated':'handoffs','task.sent':'handoffs',
 'task.answered':'handoffs','approval.waiting':'approvals','approval.decided':'approvals','lock.taken':'locks','lock.released':'locks',
 'lock.broken':'locks','lock.refused':'locks','signin.allowed':'signins','signin.refused':'signins','usage.alert':'usage','memory.check':'memories','digest.weekly':'weekly','detection.opened':'detections','webhook.test':''}
# Audit trail operations and the event each becomes (outcome ok). Refusals are events only where named below (lock.refused, signin.refused).
WH_OPS={'checkpoint':'project.saved','patch_files':'project.saved','restore_revision':'project.restored',
 'handoff_create':'handoff.sent','handoff_send':'handoff.sent','handoff_report':'handoff.updated',
 'prompt_handoff_create':'task.sent','prompt_handoff_send':'task.sent','chat_task':'task.sent','talk_send':'task.sent','me_talk_send':'task.sent','prompt_handoff_reply':'task.answered',
 'approval_approve':'approval.decided','approval_decline':'approval.decided','me_approval_decide':'approval.decided','deploy_approve':'approval.decided',
 'deploy_reject':'approval.decided','chat_approve':'approval.decided','chat_decline':'approval.decided',
 'approval_link_allow':'approval.decided','approval_link_dismiss':'approval.decided','me_approval_link_decide':'approval.decided',   # 1.72.0: an alert's Allow link
 'lock_files':'lock.taken','unlock_files':'lock.released','lock_break':'lock.broken'}
WH_DETAIL=('revision','result_revision','state','decision','kind','status','merged','held','to','id','result_id','path','paths')   # what an event may copy from an entry's detail
WH_MAX=20; WH_NAME_MAX=60; WH_URL_MAX=2000; WH_PROJECTS_MAX=50
WH_TIMEOUT=10; WH_ANSWER_MAX=65536
WH_BACKOFF=(30,120,600,1800,3600,3*3600,6*3600,12*3600)   # seconds before each retry; after the last, the webhook is paused
WH_FAIL_LIMIT=len(WH_BACKOFF)+1   # the first try and one retry after each wait
WH_REFUSED=(400,413,422); WH_REFUSED_TRIES=3; WH_SKIP_ROW=3   # 1.238.0: when one event is skipped
WH_KEEP=3*86400; WH_KEEP_ROWS=20000   # events kept for webhooks that are behind
WH_BATCH=500                          # audit trail entries read per tick
WH_SEND_MAX=100; WH_TICK_SECONDS=20   # sends per tick, and the time one tick may spend sending
WH_WAITING_EVERY=15; WH_WAITING_KEPT=500
WH_ROTATE_HOURS=(0,1,24,72,168)       # how long a replaced secret keeps signing
WH_SHARED=ipaddress.ip_network('100.64.0.0/10')   # carrier NAT and Tailscale: local, like the private ranges
_WH_LOCK=threading.Lock()
with connect() as c:
 c.execute('''CREATE TABLE IF NOT EXISTS webhooks(id TEXT PRIMARY KEY,name TEXT NOT NULL,host TEXT NOT NULL,tail TEXT NOT NULL DEFAULT '',url TEXT NOT NULL,
  secret TEXT NOT NULL,old_secret TEXT NOT NULL DEFAULT '',old_until REAL NOT NULL DEFAULT 0,events TEXT NOT NULL,projects TEXT NOT NULL DEFAULT '[]',
  people INTEGER NOT NULL DEFAULT 0,allow_local INTEGER NOT NULL DEFAULT 0,enabled INTEGER NOT NULL DEFAULT 1,paused TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL,cursor INTEGER NOT NULL DEFAULT 0,next_try REAL NOT NULL DEFAULT 0,fails INTEGER NOT NULL DEFAULT 0,last_ok REAL,
  last_status INTEGER NOT NULL DEFAULT 0,last_error TEXT NOT NULL DEFAULT '',sent INTEGER NOT NULL DEFAULT 0,missed INTEGER NOT NULL DEFAULT 0)''')
 # 1.238.0: for each webhook the event it refuses now and how often, how many were skipped since it last took one, and the last skipped (its kind and time only)
 c.execute('''CREATE TABLE IF NOT EXISTS webhook_refused(webhook TEXT PRIMARY KEY,event INTEGER NOT NULL DEFAULT 0,times INTEGER NOT NULL DEFAULT 0,
  in_row INTEGER NOT NULL DEFAULT 0,skipped INTEGER NOT NULL DEFAULT 0,last_type TEXT NOT NULL DEFAULT '',last_at REAL,last_status INTEGER NOT NULL DEFAULT 0)''')
 c.execute('CREATE TABLE IF NOT EXISTS webhook_events(id INTEGER PRIMARY KEY AUTOINCREMENT,at REAL NOT NULL,type TEXT NOT NULL,project TEXT NOT NULL DEFAULT \'\',data TEXT NOT NULL)')

# ---- state -----------------------------------------------------------------------------------------------------------------------------
def _wh_state(c):
 r=c.execute("SELECT value FROM meta WHERE key='webhooks_state'").fetchone()
 try: s=json.loads(r[0]) if r else {}
 except ValueError: s={}
 return s if isinstance(s,dict) else {}
def _wh_state_set(c,s): c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('webhooks_state',?)",(json.dumps(s,sort_keys=True),))
def _wh_prefix(c):
 """A random part of every webhook-id, made once per hub, so ids from two hubs never collide at one receiver."""
 s=_wh_state(c)
 if not s.get('prefix'): s['prefix']=secrets.token_hex(4); _wh_state_set(c,s)
 return s['prefix']

# ---- checks ----------------------------------------------------------------------------------------------------------------------------
def _wh_name(name,default):
 name=' '.join(str(name or '').split()) if isinstance(name,str) else ''
 if len(name)>WH_NAME_MAX: raise ValueError(f'name: at most {WH_NAME_MAX} characters')
 return name or default
def _wh_events(events):
 if events is None: return list(WH_EVENTS)
 if not isinstance(events,list) or not events or any(not isinstance(e,str) for e in events): raise ValueError('events: a list of '+', '.join(WH_EVENTS))
 bad=[e for e in events if e not in WH_EVENTS]
 if bad: raise ValueError('events: unknown '+', '.join(sorted(bad)[:3])+' (choose from '+', '.join(WH_EVENTS)+')')
 return [e for e in WH_EVENTS if e in events]
def _wh_projects(c,projects):
 if projects is None: return []
 if not isinstance(projects,list) or len(projects)>WH_PROJECTS_MAX or any(not isinstance(p,str) for p in projects): raise ValueError(f'projects: a list of up to {WH_PROJECTS_MAX} project ids (empty for every project)')
 for p in projects:
  if not c.execute('SELECT 1 FROM projects WHERE id=?',(p,)).fetchone(): raise ValueError('projects: no such project '+_cut(p,40))
 return sorted(set(projects))
def _wh_bool(v,name):
 if not isinstance(v,bool): raise ValueError(f'{name} must be true or false')
 return v
def _wh_url(url,allow_local):
 """(url, host, tail) for an address the owner gave, or ValueError. The host is checked again, by its addresses, before every send."""
 if not isinstance(url,str) or not url.strip() or len(url)>WH_URL_MAX: raise ValueError(f'url: an https address of up to {WH_URL_MAX} characters')
 url=url.strip()
 try: u=urlsplit(url); port=u.port
 except ValueError: raise ValueError('url: not a valid address') from None
 if u.scheme not in ('https','http') or not u.hostname: raise ValueError('url: an https address, such as https://example.com/hooks/ai-hub')
 if u.scheme=='http' and not allow_local: raise ValueError('url: use https (plain http only for an address on your own network: turn on "Allow my own network")')
 if u.username or u.password or '@' in u.netloc: raise ValueError('url: put no user name or password in the address; the signature proves the hub sent it')
 if any(ch.isspace() for ch in url) or not url.isprintable(): raise ValueError('url: no spaces or control characters')
 if u.fragment: raise ValueError('url: no #fragment')
 if port is not None and not 1<=port<=65535: raise ValueError('url: not a valid port')
 host=u.hostname.lower().rstrip('.')
 try: ip=ipaddress.ip_address(host)
 except ValueError: ip=None
 if ip is not None:
  why=_wh_blocked(ip,allow_local)
  if why: raise ValueError('url: '+why)
 elif host=='localhost' or host.endswith('.localhost'): raise ValueError('url: that is this computer itself, which a webhook may never reach')
 elif host.endswith(('.internal','.local','.lan','.home.arpa')) and not allow_local: raise ValueError('url: a name on your own network: turn on "Allow my own network" if you mean it')
 path=(u.path or '/')+('?'+u.query if u.query else '')
 return url,host,(path[-4:] if len(path)>4 else '')
def _wh_blocked(ip,allow_local):
 """Why the hub must not post to this address, or ''."""
 if ip.version==6 and ip.ipv4_mapped: ip=ip.ipv4_mapped
 if ip.is_loopback or ip.is_unspecified: return 'that is this computer itself, which a webhook may never reach'
 if ip.is_link_local: return 'that is a link-local address (such as a cloud metadata service), which a webhook may never reach'
 if ip.is_multicast or ip.is_reserved: return 'that address is reserved and cannot be reached'
 local=ip.is_private or (ip.version==4 and ip in WH_SHARED)
 if local or not ip.is_global:
  return '' if allow_local else 'that address is on a private network: turn on "Allow my own network" if it is your own service'
 return ''
def _wh_address(host,port,allow_local):
 """The one address to connect to: every address the name gives must pass, so a name cannot mix a public address with a private one."""
 try: infos=socket.getaddrinfo(host,port,type=socket.SOCK_STREAM)
 except (socket.gaierror,UnicodeError) as e: raise ValueError(f'could not look up {host}') from None
 ips=[]
 for info in infos:
  ip=ipaddress.ip_address(info[4][0].split('%')[0])
  why=_wh_blocked(ip,allow_local)
  if why: raise ValueError(f'{host} points to a refused address: {why}')
  if str(ip) not in ips: ips.append(str(ip))
 if not ips: raise ValueError(f'could not look up {host}')
 return ips[0]

class _PinnedHTTPS(http.client.HTTPSConnection):
 def __init__(self,host,ip,port,timeout):
  super().__init__(host,port,timeout=timeout,context=ssl.create_default_context()); self._ip=ip
 def connect(self):
  sock=socket.create_connection((self._ip,self.port),self.timeout)
  self.sock=self._context.wrap_socket(sock,server_hostname=self.host)
class _PinnedHTTP(http.client.HTTPConnection):
 def __init__(self,host,ip,port,timeout): super().__init__(host,port,timeout=timeout); self._ip=ip
 def connect(self): self.sock=socket.create_connection((self._ip,self.port),self.timeout)
def _wh_post(url,body,headers,allow_local):
 """POST once, to the address that was checked; returns the HTTP status. Never follows a redirect. The tests replace this."""
 u=urlsplit(url); port=u.port or (443 if u.scheme=='https' else 80)
 ip=_wh_address(u.hostname,port,allow_local)
 conn=(_PinnedHTTPS if u.scheme=='https' else _PinnedHTTP)(u.hostname,ip,port,WH_TIMEOUT)
 try:
  conn.request('POST',(u.path or '/')+('?'+u.query if u.query else ''),body=body,headers={**headers,'User-Agent':'AI-Hub-Webhooks/1'})
  r=conn.getresponse(); r.read(WH_ANSWER_MAX); return r.status
 finally: conn.close()

# ---- signing ---------------------------------------------------------------------------------------------------------------------------
def _wh_secret_new(): return 'whsec_'+base64.b64encode(secrets.token_bytes(32)).decode('ascii')
def webhook_sign(secret,msg_id,timestamp,body):
 """The v1 signature of one message, as Standard Webhooks defines it (also what a receiver computes to check it)."""
 key=base64.b64decode(secret[6:] if secret.startswith('whsec_') else secret)
 return 'v1,'+base64.b64encode(hmac.new(key,f'{msg_id}.{int(timestamp)}.'.encode()+body,hashlib.sha256).digest()).decode('ascii')
def _wh_open(r,field):
 return unseal(r[field],f'webhook-{field}:{r["id"]}') if r[field] else ''

# ---- the owner's operations -------------------------------------------------------------------------------------------------------------
def _wh_view(c,r,newest):
 behind=c.execute('SELECT count(*) FROM webhook_events WHERE id>?',(r['cursor'],)).fetchone()[0] if newest>r['cursor'] else 0
 now=time.time(); x=c.execute('SELECT * FROM webhook_refused WHERE webhook=?',(r['id'],)).fetchone()
 return dict(id=r['id'],name=r['name'],shown=r['host']+(f'/…{r["tail"]}' if r['tail'] else ''),
  host=r['host'],events=json.loads(r['events']),projects=json.loads(r['projects']),people=bool(r['people']),allow_local=bool(r['allow_local']),
  enabled=bool(r['enabled']),paused=r['paused'],created=r['created'],last_ok=r['last_ok'],last_status=r['last_status'],last_error=r['last_error'],
  fails=r['fails'],next_try=r['next_try'] if r['fails'] else None,sent=r['sent'],missed=r['missed'],waiting=behind,
  skipped=dict(count=x['skipped'],type=x['last_type'],at=x['last_at'],status=x['last_status']) if x and x['skipped'] else None,   # 1.238.0
  secret_ok=sealed_ok(r['secret'],f'webhook-secret:{r["id"]}') and sealed_ok(r['url'],f'webhook-url:{r["id"]}'),
  old_secret_until=r['old_until'] if r['old_secret'] and r['old_until']>now else None)
def webhooks_list():
 """Admin (portal): the event webhooks (never their addresses or secrets: the host and the last characters only), the event categories, and
 whether this is a hub for more than one person (where events name people only for webhooks whose people setting is on)."""
 with connect() as c:
  newest=c.execute('SELECT coalesce(max(id),0) FROM webhook_events').fetchone()[0]
  rows=[_wh_view(c,r,newest) for r in c.execute('SELECT * FROM webhooks ORDER BY created')]
  multi=hub_mode(c)=='multi'
 return dict(webhooks=rows,events=WH_EVENTS,types=sorted(t for t in WH_TYPES if t!='webhook.test'),multi=multi,max=WH_MAX,rotate_hours=list(WH_ROTATE_HOURS))
def webhook_add(url: str,name: str='',events: list | None=None,projects: list | None=None,people: bool | None=None,allow_local: bool=False):
 """Admin (portal): add an event webhook. url: the receiver's https address (http only with allow_local). events: categories (saves, handoffs,
 approvals, locks, signins; default all). projects: only these projects' events (default every project). people: name who did it in each
 event (default on for a one-person hub, off for a hub for more than one person). allow_local: allow an address on your own network.
 Returns the webhook and its signing secret (whsec_...), shown only this once: put it in the receiver to check each event's signature.
 Events start from now: nothing that happened before is sent."""
 allow_local=_wh_bool(allow_local,'allow_local')
 url,host,tail=_wh_url(url,allow_local); events=_wh_events(events)
 secret=_wh_secret_new(); id='wh_'+secrets.token_hex(6); now=time.time()
 with connect() as c: others=c.execute('SELECT count(*) FROM webhooks').fetchone()[0]
 if others: _wh_collect(now)   # what happened before now becomes events for the other webhooks first, so the new one starts after it
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if c.execute('SELECT count(*) FROM webhooks').fetchone()[0]>=WH_MAX: raise ValueError(f'At most {WH_MAX} webhooks: remove one first')
  projects=_wh_projects(c,projects)
  people=(hub_mode(c)!='multi') if people is None else _wh_bool(people,'people')
  head=c.execute('SELECT coalesce(max(id),0) FROM webhook_events').fetchone()[0]
  if not c.execute('SELECT count(*) FROM webhooks').fetchone()[0]: _wh_catch_up(c)   # the first webhook: the trail's cursor moves to now
  c.execute('INSERT INTO webhooks(id,name,host,tail,url,secret,events,projects,people,allow_local,created,cursor) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
   (id,_wh_name(name,host),host,tail,seal(url,f'webhook-url:{id}'),seal(secret,f'webhook-secret:{id}'),json.dumps(events),json.dumps(projects),int(people),int(allow_local),now,head))
  view=_wh_view(c,c.execute('SELECT * FROM webhooks WHERE id=?',(id,)).fetchone(),head)
 return dict(view,secret=secret)
def _wh_row(c,id):
 r=c.execute('SELECT * FROM webhooks WHERE id=?',(id,)).fetchone() if isinstance(id,str) else None
 if not r: raise ValueError('No such webhook')
 return r
def webhook_set(id: str,name: str | None=None,url: str | None=None,events: list | None=None,projects: list | None=None,people: bool | None=None,
                allow_local: bool | None=None,enabled: bool | None=None):
 """Admin (portal): change a webhook. Leave out what stays. enabled false pauses it (events wait, up to 3 days); enabled true resumes a
 paused one, retrying at once. A new url keeps the secret."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_wh_row(c,id); sets={}
  local=bool(r['allow_local']) if allow_local is None else _wh_bool(allow_local,'allow_local')
  if url is not None:
   u,host,tail=_wh_url(url,local); sets.update(url=seal(u,f'webhook-url:{id}'),host=host,tail=tail)
  elif allow_local is False and r['allow_local']:
   u=_wh_open(r,'url'); _wh_url(u,False)   # turning it off must not leave an address that now needs it
  if allow_local is not None: sets['allow_local']=int(local)
  if name is not None: sets['name']=_wh_name(name,r['host'])
  if events is not None: sets['events']=json.dumps(_wh_events(events))
  if projects is not None: sets['projects']=json.dumps(_wh_projects(c,projects))
  if people is not None: sets['people']=int(_wh_bool(people,'people'))
  if enabled is not None:
   sets['enabled']=int(_wh_bool(enabled,'enabled'))
   if enabled: sets.update(paused='',fails=0,next_try=0)
   else: sets['paused']='Paused by you'
  if enabled: c.execute('UPDATE webhook_refused SET event=0,times=0,in_row=0 WHERE webhook=?',(id,))
  if sets: c.execute(f"UPDATE webhooks SET {','.join(k+'=?' for k in sets)} WHERE id=?",(*sets.values(),id))
  newest=c.execute('SELECT coalesce(max(id),0) FROM webhook_events').fetchone()[0]
  return _wh_view(c,_wh_row(c,id),newest)
def webhook_secret_rotate(id: str,keep_old_hours: int=24):
 """Admin (portal): make a new signing secret for a webhook, shown only this once. The old one keeps signing too (a second signature) for
 keep_old_hours (0, 1, 24, 72 or 168), so the receiver can switch over without missing an event."""
 if keep_old_hours not in WH_ROTATE_HOURS or isinstance(keep_old_hours,bool): raise ValueError('keep_old_hours: one of '+', '.join(map(str,WH_ROTATE_HOURS)))
 secret=_wh_secret_new()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_wh_row(c,id)
  try: old=_wh_open(r,'secret')
  except SealError: old=''
  until=time.time()+keep_old_hours*3600 if old and keep_old_hours else 0
  c.execute('UPDATE webhooks SET secret=?,old_secret=?,old_until=? WHERE id=?',(seal(secret,f'webhook-secret:{id}'),seal(old,f'webhook-old_secret:{id}') if until else '',until,id))
  newest=c.execute('SELECT coalesce(max(id),0) FROM webhook_events').fetchone()[0]
  return dict(_wh_view(c,_wh_row(c,id),newest),secret=secret)
def webhook_remove(id: str):
 """Admin (portal): remove a webhook; nothing more is sent to it."""
 with connect() as c:
  if not c.execute('DELETE FROM webhooks WHERE id=?',(id,)).rowcount: raise ValueError('No such webhook')
  c.execute('DELETE FROM webhook_refused WHERE webhook=?',(id,))
 return dict(removed=id)
def webhook_test(id: str):
 """Admin (portal): send a webhook.test event to one webhook now and say how it went (the receiver should answer 2xx). It does not count
 towards the failures that pause a webhook."""
 with connect() as c: r=_wh_row(c,id); prefix=_wh_prefix(c)
 data=dict(hub=hub_name(),note='A test event from your AI Hub. Check its signature with your secret; nothing else happened.')
 ok,status,error=_wh_send(r,f'msg_{prefix}_test_{secrets.token_hex(6)}','webhook.test',time.time(),data)
 return dict(ok=ok,status=status,error=error)

# ---- events ----------------------------------------------------------------------------------------------------------------------------
def _wh_wanted(c):
 """The categories some webhook wants, or an empty set when there is none. A paused webhook counts: its events wait (WH_KEEP) for it."""
 out=set()
 for r in c.execute('SELECT events FROM webhooks'):
  try: out.update(json.loads(r[0]))
  except ValueError: pass
 return out
def _wh_catch_up(c):
 s=_wh_state(c); s['audit']=c.execute('SELECT coalesce(max(id),0) FROM audit_trail').fetchone()[0]; _wh_state_set(c,s)
def _wh_detail(e):
 try: d=json.loads(e['detail']) if e['detail'] else {}
 except ValueError: d={}
 return d if isinstance(d,dict) else {}
def _wh_type(e,d):
 op=e['op']
 if e['kind']=='sign-in' or op=='chat_signature': return 'signin.allowed' if e['outcome']=='ok' else 'signin.refused'
 if e['outcome']=='refused':
  if op=='lock_files' or (op in ('checkpoint','patch_files') and str(d.get('why','')).startswith('Locked')): return 'lock.refused'
  return None
 if e['outcome']!='ok': return None
 t=WH_OPS.get(op)
 if op=='handoff_report' and d.get('state') not in ('opened','done','failed'): return None
 if op=='me_approval_decide' or op in ('approval_approve','approval_decline'): return t
 if t=='project.saved' and d.get('duplicate'): return None   # the same save sent twice changes nothing
 return t
def _wh_plain(v):
 if isinstance(v,bool) or isinstance(v,(int,float)): return v
 if isinstance(v,str): return _cut(redact(v),200)
 if isinstance(v,list): return [_wh_plain(x) for x in v[:5] if isinstance(x,(str,int,float,bool))]
 return None
def _wh_event(c,e,names):
 d=_wh_detail(e); t=_wh_type(e,d)
 if not t: return None
 data={'op':e['op'],'outcome':e['outcome'],'via':e['via'] or 'hub','at':e['at']}
 if e['project']:
  data['project']=e['project']
  if e['project'] not in names:
   r=c.execute('SELECT name FROM projects WHERE id=?',(e['project'],)).fetchone(); names[e['project']]=r[0] if r else ''
  if names[e['project']]: data['project_name']=names[e['project']]
 if e['target'] and e['target']!=e['project']: data['target']=_cut(redact(e['target']),200)
 for k in WH_DETAIL:
  if k in d and _wh_plain(d[k]) not in (None,'',[]): data[k.replace('result_','')]=_wh_plain(d[k])
 if e['outcome']!='ok' and d.get('why'): data['why']=_cut(redact(str(d['why'])),200)
 by={k:e[k] for k in ('person','key_label','agent','computer') if e[k]}
 if by: data['by']=by
 return t,e['project'] or '',data
def _wh_inbox(now):
 """The approvals inbox's waiting items when it is time to look again (every WH_WAITING_EVERY seconds), else None. Read before
 _wh_collect's write transaction, since the inbox opens its own connection."""
 with connect() as c: s=_wh_state(c)
 if now-float(s.get('waiting_at') or 0)<WH_WAITING_EVERY: return None
 from hubstore.approvals import approvals_inbox
 try: return approvals_inbox()['waiting']
 except Exception: return None
def _wh_waiting(c,now,items):
 """approval.waiting for each item in the approvals inbox that was not waiting at the last look."""
 if items is None: return []
 s=_wh_state(c)
 seen=set(s.get('waiting') or []); first='waiting' not in s; out=[]
 for i in items:
  if i.get('id') in seen or first: continue
  data={'id':i.get('id'),'kind':i.get('kind'),'what':_cut(redact(str(i.get('what') or '')),200),'at':i.get('at')}
  for k in ('project','project_name','revision','computer'):
   if i.get(k) not in (None,''): data[k]=_wh_plain(i[k])
  if i.get('asked_by'): data['by']={'key_label':_cut(str(i['asked_by']),120)}
  out.append(('approval.waiting',i.get('project') or '',data))
 s['waiting']=[i['id'] for i in items if isinstance(i.get('id'),str)][-WH_WAITING_KEPT:]; s['waiting_at']=now; _wh_state_set(c,s)
 return out
def _wh_collect(now):
 """Turn new audit trail entries (and newly waiting approvals) into events for the categories some webhook wants."""
 with connect() as c:
  wanted=_wh_wanted(c)
  if not wanted:   # nobody listens and the cursor is already at the end of the trail: nothing to write
   s=_wh_state(c)
   if 'waiting' not in s and int(s.get('audit') or 0)==c.execute('SELECT coalesce(max(id),0) FROM audit_trail').fetchone()[0]: return 0
 items=_wh_inbox(now) if 'approvals' in wanted else None
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  wanted=_wh_wanted(c)
  if not wanted:   # nobody listens: keep up with the trail, so turning a webhook on later does not send the past
   s=_wh_state(c)
   s['audit']=c.execute('SELECT coalesce(max(id),0) FROM audit_trail').fetchone()[0]; s.pop('waiting',None); _wh_state_set(c,s); return 0
  s=_wh_state(c); cursor=int(s.get('audit') or 0)
  rows=c.execute('SELECT * FROM audit_trail WHERE id>? ORDER BY id LIMIT ?',(cursor,WH_BATCH)).fetchall()
  names={}; made=[]
  for e in rows:
   ev=_wh_event(c,e,names)
   if ev and WH_TYPES[ev[0]] in wanted: made.append((e['at'],)+ev)
  if rows: s['audit']=rows[-1]['id']; _wh_state_set(c,s)
  if 'approvals' in wanted: made+=[(now,)+ev for ev in _wh_waiting(c,now,items)]
  else: s=_wh_state(c); s.pop('waiting',None); _wh_state_set(c,s)
  for at,t,project,data in made:
   c.execute('INSERT INTO webhook_events(at,type,project,data) VALUES(?,?,?,?)',(at,t,project,json.dumps(data,sort_keys=True,ensure_ascii=False,default=str)))
  return len(made)

# ---- sending ---------------------------------------------------------------------------------------------------------------------------
def _wh_body(t,at,data):
 return json.dumps({'type':t,'timestamp':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(at)),'data':data},sort_keys=True,ensure_ascii=False,separators=(',',':')).encode('utf-8')
def _wh_send(r,msg_id,t,at,data):
 """(ok, status, error) for one event to one webhook. Who did it stays out unless the webhook's people setting is on."""
 if not r['people']: data={k:v for k,v in data.items() if k!='by'}
 try:
  url=_wh_open(r,'url'); secret=_wh_open(r,'secret')
  old=_wh_open(r,'old_secret') if r['old_secret'] and r['old_until']>time.time() else ''
 except SealError as e: return False,0,str(e)
 body=_wh_body(t,at,data); ts=int(time.time())
 sig=' '.join(webhook_sign(s,msg_id,ts,body) for s in (secret,old) if s)
 try: status=_wh_post(url,body,{'Content-Type':'application/json','webhook-id':msg_id,'webhook-timestamp':str(ts),'webhook-signature':sig},bool(r['allow_local']))
 except ValueError as e: return False,0,_cut(str(e),200)
 except (OSError,http.client.HTTPException) as e: return False,0,_cut('Could not connect: '+(str(e) or type(e).__name__),200)
 except Exception as e: return False,0,type(e).__name__
 return (True,status,'') if 200<=status<300 else (False,status,f'HTTP {status}')
def _wh_deliver(now,budget):
 sent=0; end=time.monotonic()+WH_TICK_SECONDS
 with connect() as c:
  hooks=c.execute('SELECT * FROM webhooks WHERE enabled=1 AND next_try<=? ORDER BY created',(now,)).fetchall()
  prefix=_wh_prefix(c)
  oldest=c.execute('SELECT coalesce(min(id),0) FROM webhook_events').fetchone()[0]
 for r in hooks:
  events=json.loads(r['events']); projects=set(json.loads(r['projects'])); cursor=r['cursor']; fails=r['fails']; done=0; missed=0   # missed: counted in _wh_prune
  if oldest and cursor<oldest-1: cursor=oldest-1   # what it had not had was forgotten (WH_KEEP) before it caught up
  with connect() as c: rows=c.execute('SELECT * FROM webhook_events WHERE id>? ORDER BY id LIMIT ?',(cursor,WH_BATCH)).fetchall(); x=c.execute('SELECT * FROM webhook_refused WHERE webhook=?',(r['id'],)).fetchone()
  x=dict(x) if x else dict(webhook=r['id'],event=0,times=0,in_row=0,skipped=0,last_type='',last_at=None,last_status=0); was=dict(x)   # 1.238.0
  ok=True; status=0; good=0; error=''; last_ok=None
  for e in rows:
   if sent>=budget or time.monotonic()>end: break
   if WH_TYPES.get(e['type']) not in events or (projects and e['project'] not in projects): cursor=e['id']; continue
   ok,status,error=_wh_send(r,f"msg_{prefix}_{e['id']}",e['type'],e['at'],json.loads(e['data'])); sent+=1
   if not ok and status in WH_REFUSED:   # 1.238.0: this event, not the line
    x.update(event=e['id'],times=x['times']+1 if x['event']==e['id'] else 1)
    if x['times']>=WH_REFUSED_TRIES and x['in_row']<WH_SKIP_ROW:
     x.update(event=0,times=0,in_row=x['in_row']+1,skipped=x['skipped']+1,last_type=e['type'],last_at=e['at'],last_status=status)
     cursor=e['id']; missed+=1; fails=0; ok=True; continue
   if not ok: break
   cursor=e['id']; done+=1; last_ok=time.time(); good=status; fails=0; x.update(event=0,times=0,in_row=0)
  pause=''
  with connect() as c:
   if ok:
    c.execute('UPDATE webhooks SET cursor=?,fails=0,next_try=0,sent=sent+?,missed=missed+?,last_ok=coalesce(?,last_ok),last_status=CASE WHEN ? THEN ? ELSE last_status END,last_error=CASE WHEN ? THEN \'\' ELSE last_error END WHERE id=? AND cursor=?',
              (cursor,done,missed,last_ok,done>0,good,done>0,r['id'],r['cursor']))
   else:
    fails+=1; pause='' if status!=410 and fails<WH_FAIL_LIMIT else ('The receiver answered 410 Gone' if status==410 else f'Paused after {fails} failed tries in a row')
    c.execute('UPDATE webhooks SET cursor=?,fails=?,next_try=?,sent=sent+?,missed=missed+?,last_status=?,last_error=?,enabled=CASE WHEN ? THEN 0 ELSE enabled END,paused=CASE WHEN ? THEN ? ELSE paused END,last_ok=coalesce(?,last_ok) WHERE id=? AND cursor=?',
              (cursor,fails,now+WH_BACKOFF[min(fails,len(WH_BACKOFF))-1],done,missed,status,error,bool(pause),bool(pause),pause,last_ok,r['id'],r['cursor']))
  if x!=was:
   with connect() as c:
    if c.execute('SELECT 1 FROM webhooks WHERE id=?',(r['id'],)).fetchone(): c.execute('INSERT INTO webhook_refused(webhook,event,times,in_row,skipped,last_type,last_at,last_status) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(webhook) DO UPDATE SET '
     'event=excluded.event,times=excluded.times,in_row=excluded.in_row,skipped=excluded.skipped,last_type=excluded.last_type,last_at=excluded.last_at,last_status=excluded.last_status',tuple(x[k] for k in ('webhook','event','times','in_row','skipped','last_type','last_at','last_status')))
  if pause: notify_event('alerts',f"Webhook paused: {r['name']}",f"{pause} ({error or 'no answer'}). Events wait for 3 days: fix the receiver, then resume it in Settings, Integrations.",open='#settings/integrations/chat')
 return sent
def _wh_prune(now):
 """Forget events older than WH_KEEP (or past WH_KEEP_ROWS), counting on each webhook that had not had them yet the ones it wanted
 (missed), then the events every webhook has had."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  top=c.execute('SELECT coalesce(max(id),0) FROM webhook_events').fetchone()[0]
  old=c.execute('SELECT id,type,project FROM webhook_events WHERE at<? OR id<=? ORDER BY id',(now-WH_KEEP,top-WH_KEEP_ROWS)).fetchall()
  if old:
   for w in c.execute('SELECT id,cursor,events,projects FROM webhooks WHERE cursor<?',(old[-1]['id'],)).fetchall():
    want=set(json.loads(w['events'])); only=set(json.loads(w['projects']))
    n=sum(1 for e in old if e['id']>w['cursor'] and WH_TYPES.get(e['type']) in want and (not only or e['project'] in only))
    if n: c.execute('UPDATE webhooks SET missed=missed+? WHERE id=?',(n,w['id']))
   c.execute('DELETE FROM webhook_events WHERE at<? OR id<=?',(now-WH_KEEP,top-WH_KEEP_ROWS))
  low=c.execute('SELECT min(cursor) FROM webhooks').fetchone()[0]
  if low is None: c.execute('DELETE FROM webhook_events')   # no webhook: nothing to keep
  else: c.execute('DELETE FROM webhook_events WHERE id<=?',(low,))
def webhooks_tick(now=None):
 """Background (hubweb/maintenance._integrations, every 5 seconds): turn new audit trail entries into events, send what each webhook is due,
 and forget events every webhook has. Returns how many events were sent. Never raises for a receiver's fault: it is recorded on the webhook."""
 now=time.time() if now is None else now
 if not _WH_LOCK.acquire(blocking=False): return 0
 try:
  _wh_collect(now)
  _wh_prune(now)   # first, so an event older than WH_KEEP is counted as missed rather than sent late
  return _wh_deliver(now,WH_SEND_MAX)
 finally: _WH_LOCK.release()
