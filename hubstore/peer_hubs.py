"""Sharing a project between two hubs (hub 1.101.0; docs/peer-hubs.md). Off until an owner shares a project or links one.

Two separate AI Hubs keep one project in step. The hub that has the project (the host) makes a share for it: a key of its own, limited to that
one project, read-only when the other hub may only receive, and a share code that carries the host's address, the project and that key. The
code is shown once. The other hub (the guest) pastes the code into one of its own projects, Settings tab, Share with another hub, and from then
on the guest does all the work: it reads the host's project over the host's own /api/rpc and /api/blob, compares both sides with what they last
agreed on, file by file, brings the host's changes in as one revision, and sends its own as one save on the host.

- Host side. Everything the guest sends is a save by the share's key, so the host's own rules apply to it unchanged: the project's protection
  and members, guardrails, secret checks, the removal guard, deploy rules, the audit trail. Removing the share revokes the key, and the link on
  the guest stops working at its next look. A share made for a person (a hub for more than one person) also follows that person's role.
- Guest side. The host's changes are saved here as the hub itself, so this hub's own rules about keys do not stop them; what controls them is
  the link's settings:
  direction  both (default), receive (never send) or send (never take the host's changes in);
  incoming   apply (default on a hub for one person) or review (default on a hub for more than one person): the host's changes wait in
             Settings, Approvals (kind peer) until someone with the right says yes, and a no leaves them out until the host changes again;
  hold_deploys  what the host's changes send to this hub's home computers waits for a yes in Approvals (default on for more than one person);
  on_conflict   pause (default), mine or theirs: a file both sides changed is merged line by line, and when the same lines changed the link
             pauses with the files listed until the owner keeps one side (peer_link_resolve), unless one side is set to win;
  A host that was restored from a backup (hub 1.237.0): its project is at an older revision than the one last seen, or it holds another save
  under a number this link has seen. Its old files are not changes, so nothing crosses: the link pauses (why rewound), alerts, and the owner
  sends this hub's version or takes the host's, for every file the restore moved (peer_link_resolve). Files of the host's that this hub never had
  are not part of it: they stay there (peer_gone tells them from a file this hub deleted, which the restore brought back);
  exclude    path patterns that never cross (docs/*.pdf, build/); poll  seconds between looks (30 to 3600).
- What never crosses: the paths the Git link keeps private (.git, .env*, keys, credentials, the AI Hub client's own files, archives and
  databases) and the link's own exclude patterns. Files over this hub's file size limit stay on the host.
- Loops cannot happen: after a round both sides hold the same file and the link remembers that as agreed, so only a new change moves again.
- The key in the code is sealed here (hubstore/sealed.py, 'peer-token:<project>') and never shown again. A random fingerprint, made when the
  link is made, binds the key to this hub the way a computer's key is bound to it. Addresses are checked like a webhook's (no private network
  unless "Allow my own network", never this computer itself) unless AI_PEER_LOOPBACK=1, which is for two test hubs on one computer.

The background thread (hubweb/maintenance._peers) calls peer_links_tick; a save on a linked project wakes it. New tables only (peer_shares,
peer_links, peer_link_files, peer_conflicts, peer_holds, peer_marks, peer_rewinds, peer_gone, peer_taken)."""
import base64, contextvars, hashlib, http.client, ipaddress, json, os, re, secrets, socket, threading, time
from urllib.parse import quote, urlsplit
from hubstore import tasks as _tasks, deploys as _deploys
from hubstore.approvals import DEPLOY_NOTES, _gone, approvals_decider, approvals_source
from hubstore.blobs import _sizes, iter_blob, put_blob
from hubstore.db import connect
from hubstore.formats import _cut, clean_path
from hubstore.git_link import _gl_excluded, _gl_private
from hubstore.identity import ORIGIN, hub_name
from hubstore.lookups import _manifest, _multi_user, project
from hubstore.notify import NT_EVENTS
from hubstore.notify_send import notify_event
from hubstore.places import place_decision, place_project
from hubstore.save_hooks import register_after
from hubstore.sealed import SealError, seal, unseal
from hubstore.settings import HASH_RE, MAX_FILE, MAX_FILES
from hubstore.textpatch import merge3
from hubstore.tokens import key_policy, tokens_create, tokens_revoke, tokens_revoke_in
from hubstore.access import access_grant, device_restrict

CODE_PREFIX='aihub-share-1.'
PEER_DEFAULTS=dict(direction='both',incoming=None,hold_deploys=None,on_conflict='pause',exclude=[],poll=60)   # None: decided by the hub's mode
PEER_CHOICES=dict(direction=('both','receive','send'),incoming=('apply','review'),on_conflict=('pause','mine','theirs'))
PEER_POLL=(30,3600); EXCLUDE_MAX=50; NAME_MAX=60; URL_MAX=500
BACKOFF=(30,60,300,900,1800,3600)   # seconds after each failure in a row
ALERT_AFTER=3           # failures in a row before the owner is alerted (a key that stopped working alerts at once)
HISTORY_READ=50         # the host's newest revisions read for the summary of what came in
TIMEOUT=60; ANSWER_MAX=MAX_FILE+(64<<20)   # a manifest of many files, or one file at the size limit
PENDING_FILES=200       # files a waiting review lists
NT_EVENTS.setdefault('peers','A project shared with another hub paused on a conflict, cannot reach the other hub, or has changes waiting for your yes')
_LOCK=threading.Lock(); PEER_WAKE=threading.Event()
_IMPORTING=contextvars.ContextVar('peer_importing',default=None)   # (project, hold deploys?) while the host's changes are saved here
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS peer_shares(id TEXT PRIMARY KEY,project TEXT NOT NULL,key TEXT NOT NULL,name TEXT NOT NULL,can_send INTEGER NOT NULL DEFAULT 1,
  url TEXT NOT NULL DEFAULT '',created REAL NOT NULL,by TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS peer_links(project TEXT PRIMARY KEY,name TEXT NOT NULL,url TEXT NOT NULL,remote TEXT NOT NULL,token TEXT NOT NULL,fingerprint TEXT NOT NULL,
  settings TEXT NOT NULL DEFAULT '{}',allow_local INTEGER NOT NULL DEFAULT 0,state TEXT NOT NULL DEFAULT 'on',why TEXT NOT NULL DEFAULT '',
  remote_rev INTEGER NOT NULL DEFAULT 0,local_rev INTEGER NOT NULL DEFAULT 0,can_send INTEGER NOT NULL DEFAULT 1,pending TEXT NOT NULL DEFAULT '',
  approved INTEGER NOT NULL DEFAULT -1,declined INTEGER NOT NULL DEFAULT -1,created REAL NOT NULL,by TEXT NOT NULL DEFAULT '',next_try REAL NOT NULL DEFAULT 0,
  last_try REAL,last_ok REAL,last_error TEXT NOT NULL DEFAULT '',fails INTEGER NOT NULL DEFAULT 0,alerted INTEGER NOT NULL DEFAULT 0,skipped TEXT NOT NULL DEFAULT '[]',
  remote_name TEXT NOT NULL DEFAULT '',sent INTEGER NOT NULL DEFAULT 0,received INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS peer_link_files(project TEXT NOT NULL,path TEXT NOT NULL,hash TEXT NOT NULL,PRIMARY KEY(project,path));
 CREATE TABLE IF NOT EXISTS peer_conflicts(project TEXT NOT NULL,path TEXT NOT NULL,why TEXT NOT NULL,keep TEXT NOT NULL DEFAULT '',at REAL NOT NULL,PRIMARY KEY(project,path));
 CREATE TABLE IF NOT EXISTS peer_marks(project TEXT PRIMARY KEY,rev INTEGER NOT NULL,mark TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS peer_rewinds(project TEXT PRIMARY KEY,kind TEXT NOT NULL,seen INTEGER NOT NULL,rev INTEGER NOT NULL,mark TEXT NOT NULL DEFAULT '',
  files TEXT NOT NULL DEFAULT '[]',count INTEGER NOT NULL DEFAULT 0,keep TEXT NOT NULL DEFAULT '',at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS peer_gone(project TEXT NOT NULL,path TEXT NOT NULL,at REAL NOT NULL,PRIMARY KEY(project,path));
 CREATE TABLE IF NOT EXISTS peer_taken(project TEXT PRIMARY KEY,rev INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS peer_holds(task TEXT PRIMARY KEY,project TEXT NOT NULL,name TEXT NOT NULL DEFAULT '',since REAL NOT NULL);
 ''')

class PeerError(Exception):
 """The other hub could not be reached or turned a call away. kind: auth (the key stopped working), moved (the host's project moved on
 while this hub was saving), limit (too many calls), net, refused (the host's rules said no) or other."""
 def __init__(self,message,kind='other'): super().__init__(message); self.kind=kind

# ---- text checks --------------------------------------------------------------------------------------------------------------------------
def _line(v,name,limit):
 if not isinstance(v,str) or not v.strip() or len(v)>limit or any(ch in v for ch in '\r\n<>'+chr(0)) or not v.isprintable(): raise ValueError(f'{name}: text of 1 to {limit} characters, on one line')
 return v.strip()
def _loopback_ok(): return os.environ.get('AI_PEER_LOOPBACK','')=='1'
def _blocked(ip,allow_local):
 """Why this hub must not call that address, or ''."""
 if ip.version==6 and ip.ipv4_mapped: ip=ip.ipv4_mapped
 if ip.is_loopback: return '' if _loopback_ok() else 'that is this computer itself, which a link may never reach'
 if ip.is_unspecified: return 'that address cannot be reached'
 if ip.is_link_local: return 'that is a link-local address (such as a cloud metadata service), which a link may never reach'
 if ip.is_multicast or ip.is_reserved: return 'that address is reserved and cannot be reached'
 if ip.is_private or not ip.is_global: return '' if allow_local else 'that address is on a private network: turn on "Allow my own network" if the other hub is yours'
 return ''
def _peer_url(url,allow_local):
 """The other hub's address as the code gives it (https://host/ai), checked; ValueError when it may not be used."""
 if not isinstance(url,str) or not url.strip() or len(url)>URL_MAX: raise ValueError(f'The other hub\'s address is missing or longer than {URL_MAX} characters')
 url=url.strip().rstrip('/')
 try: u=urlsplit(url); port=u.port
 except ValueError: raise ValueError('The other hub\'s address is not a valid address') from None
 if u.scheme not in ('https','http') or not u.hostname: raise ValueError('The other hub\'s address must start with https://')
 if u.scheme=='http' and not (allow_local or _loopback_ok()): raise ValueError('The other hub\'s address must use https (plain http only on your own network: turn on "Allow my own network")')
 if u.username or u.password or '@' in u.netloc or u.query or u.fragment: raise ValueError('The other hub\'s address takes no user name, ?query or #fragment')
 if any(ch.isspace() for ch in url) or not url.isprintable(): raise ValueError('The other hub\'s address has spaces or control characters')
 if port is not None and not 1<=port<=65535: raise ValueError('The other hub\'s address has a port that is not valid')
 host=u.hostname.lower().rstrip('.')
 try: ip=ipaddress.ip_address(host)
 except ValueError: ip=None
 if ip is not None:
  why=_blocked(ip,allow_local)
  if why: raise ValueError('The other hub\'s address: '+why)
 elif (host=='localhost' or host.endswith('.localhost')) and not _loopback_ok(): raise ValueError('The other hub\'s address is this computer itself, which a link may never reach')
 return url
def _address(host,port,allow_local):
 """The one address to connect to: every address the name gives must pass."""
 try: infos=socket.getaddrinfo(host,port,type=socket.SOCK_STREAM)
 except (socket.gaierror,UnicodeError): raise PeerError(f'Could not look up {host}','net') from None
 ips=[]
 for info in infos:
  ip=ipaddress.ip_address(info[4][0].split('%')[0])
  why=_blocked(ip,allow_local)
  if why: raise PeerError(f'{host} points to a refused address: {why}','refused')
  if str(ip) not in ips: ips.append(str(ip))
 if not ips: raise PeerError(f'Could not look up {host}','net')
 return ips[0]
def _peer_http(method,url,headers,body,allow_local):
 """One request to the other hub, to the address that was checked. Returns (status, body bytes). Never follows a redirect. The tests
 replace this."""
 from hubstore.webhooks import _PinnedHTTP, _PinnedHTTPS
 u=urlsplit(url); port=u.port or (443 if u.scheme=='https' else 80)
 ip=_address(u.hostname,port,allow_local)
 conn=(_PinnedHTTPS if u.scheme=='https' else _PinnedHTTP)(u.hostname,ip,port,TIMEOUT)
 try:
  conn.request(method,(u.path or '/')+('?'+u.query if u.query else ''),body=body,headers={**headers,'User-Agent':'AI-Hub-Peer/1'})
  r=conn.getresponse(); data=r.read(ANSWER_MAX+1)
  if len(data)>ANSWER_MAX: raise PeerError('The other hub\'s answer was too large','other')
  return r.status,data
 except OSError as e: raise PeerError(f'Could not reach {u.hostname}: {e.__class__.__name__}','net') from None
 finally: conn.close()

class Peer:
 """The other hub, called with the share's key and this link's fingerprint."""
 def __init__(self,url,token,fingerprint,allow_local):
  self.url=url; self.token=token; self.fingerprint=fingerprint; self.allow_local=allow_local
 def _call(self,method,path,body=b'',kind='application/json'):
  headers={'Authorization':'Bearer '+self.token,'X-AIHub-Fingerprint':self.fingerprint,'Accept':'application/json, application/octet-stream'}
  if method in ('POST','PUT'): headers.update({'Content-Type':kind,'Content-Length':str(len(body))})
  status,data=_peer_http(method,self.url+path,headers,body if method in ('POST','PUT') else None,self.allow_local)
  if status<300: return data
  try: why=json.loads(data).get('error') or ''
  except (ValueError,AttributeError): why=''
  why=_cut(str(why or f'HTTP {status}'),300)
  if status==401 or (status==403 and ('paused' in why or 'fingerprint' in why.lower() or 'Authentication' in why)): raise PeerError(f'The other hub no longer accepts this link\'s key: {why}','auth')
  if status==403: raise PeerError(f'The other hub refused it: {why}','refused')
  if status==409: raise PeerError(f'The other hub\'s project moved on meanwhile: {why}','moved')
  if status==429: raise PeerError(f'The other hub asked this hub to slow down: {why}','limit')
  if status in (502,503,504): raise PeerError(f'The other hub is busy or down: {why}','net')
  raise PeerError(f'The other hub answered {status}: {why}','refused' if status==400 else 'other')
 def rpc(self,op,args):
  data=self._call('POST','/api/rpc',json.dumps(dict(op=op,args=args)).encode())
  try: return json.loads(data)
  except ValueError: raise PeerError('The other hub\'s answer was not readable','other') from None
 def blob(self,h):
  data=self._call('GET','/api/blob/'+h)
  if hashlib.sha256(data).hexdigest()!=h: raise PeerError('A file from the other hub did not match its hash','other')
  return data
 def put(self,h,data,remote): self._call('PUT',f'/api/blob/{h}?project={quote(remote,safe="")}',data,'application/octet-stream')

# ---- settings -----------------------------------------------------------------------------------------------------------------------------
def _settings(c,row):
 try: saved=json.loads(row['settings'] if row else '{}') or {}
 except (TypeError,ValueError): saved={}
 out=dict(PEER_DEFAULTS,exclude=[]); out.update({k:v for k,v in saved.items() if k in PEER_DEFAULTS})
 multi=_multi_user(c)
 if out['incoming'] is None: out['incoming']='review' if multi else 'apply'
 if out['hold_deploys'] is None: out['hold_deploys']=bool(multi)
 return out
def _clean_settings(given,old):
 if given is None: return old
 if not isinstance(given,dict): raise ValueError('settings must be an object')
 out=dict(old)
 for k,v in given.items():
  if k not in PEER_DEFAULTS: raise ValueError(f'settings: unknown setting {k!r}')
  if v is None: out.pop(k,None); continue
  if k in PEER_CHOICES:
   if v not in PEER_CHOICES[k]: raise ValueError(f'settings: {k} must be one of '+', '.join(PEER_CHOICES[k]))
  elif k=='hold_deploys':
   if not isinstance(v,bool): raise ValueError('settings: hold_deploys must be true or false')
  elif k=='poll':
   if isinstance(v,bool) or not isinstance(v,int) or not PEER_POLL[0]<=v<=PEER_POLL[1]: raise ValueError(f'settings: poll is {PEER_POLL[0]} to {PEER_POLL[1]} seconds')
  elif k=='exclude':
   if not isinstance(v,list) or len(v)>EXCLUDE_MAX or not all(isinstance(p,str) and 0<len(p)<=200 and chr(0) not in p for p in v):
    raise ValueError(f'settings: exclude is a list of up to {EXCLUDE_MAX} path patterns (docs/*.pdf, build/)')
   v=sorted(set(p.strip() for p in v if p.strip()))
  out[k]=v
 return out
def _scope(path,s): return not _gl_private(path) and not _gl_excluded(path,s['exclude'])

# ---- the host's side: shares --------------------------------------------------------------------------------------------------------------
def _hub_address(): return ORIGIN.rstrip('/')+os.environ.get('PUBLIC_PREFIX','/ai').rstrip('/')
def _share_view(c,r):
 k=c.execute('SELECT label,last_seen,read_only,expires FROM tokens WHERE id=?',(r['key'],)).fetchone()
 return dict(id=r['id'],project=r['project'],name=r['name'],can_send=bool(k and not k['read_only']),created=r['created'],by=r['by'],
  key=r['key'],key_label=k['label'] if k else '',last_used=k['last_seen'] if k else None,revoked=k is None,url=r['url'] or _hub_address())
def peer_share_create(project_id: str,name: str,can_send: bool=True,url: str='',person: str='',_actor=None):
 """Admin (portal): share a project with another hub. Makes a key limited to this one project (read-only when can_send is false: the other
 hub then only receives), and answers a share code to paste into the other hub's project, Settings tab, Share with another hub. The code holds
 the key: it is shown once, here, and never again. url: the address the other hub reaches this hub at, when it is not this hub's public
 address. person (a hub for more than one person): the key is that person's, so their membership and role apply to what the other hub sends."""
 name=_line(name,'name',NAME_MAX)
 if not isinstance(can_send,bool): raise ValueError('can_send must be true or false')
 address=_peer_url(url,True) if url else _hub_address()
 with connect() as c:
  p=project(c,project_id)
  if c.execute('SELECT 1 FROM peer_links WHERE project=?',(project_id,)).fetchone(): raise ValueError('This project is itself linked to a project on another hub: share it from that hub instead, so one hub holds the project')
 key=tokens_create(_cut(f'Other hub: {name}',100),user=person or '')
 try:
  device_restrict(key['id'],True); access_grant(project_id,key['id']); key_policy(key['id'],read_only=not can_send,can_publish=False)
 except Exception:
  tokens_revoke(key['id']); raise
 sid='ps_'+secrets.token_hex(6)
 with connect() as c:
  c.execute('INSERT INTO peer_shares(id,project,key,name,can_send,url,created,by) VALUES(?,?,?,?,?,?,?,?)',(sid,project_id,key['id'],name,int(can_send),url and address,time.time(),_admins.admin_name(_actor) if _actor else 'the hub account'))   # by: for Open to the outside (hubstore/open_doors.py)
 payload=json.dumps(dict(u=address,p=project_id,k=key['token'],n=_cut(hub_name(),60),pn=_cut(p['name'],100)),separators=(',',':')).encode()
 code=CODE_PREFIX+base64.urlsafe_b64encode(payload).decode('ascii').rstrip('=')
 return dict(id=sid,key=key['id'],name=name,project=project_id,can_send=can_send,url=address,code=code,
  note='Copy the code now: it holds a key and is not shown again. Paste it into a project on the other hub, Settings tab, Share with another hub.')
def peer_shares_list(project_id: str=''):
 """Admin (portal): this hub's shares (all, or one project's): who it is shared with, whether they may send changes, and when their key was
 last used. A share whose key was revoked elsewhere says so (revoked)."""
 with connect() as c:
  rows=c.execute("SELECT * FROM peer_shares WHERE ?='' OR project=? ORDER BY created",(project_id,project_id)).fetchall()
  return [_share_view(c,r) for r in rows]
def peer_keys(c,key):
 """The key and every key that replaces it but has not taken its place yet (key_rotate_own): whoever holds the code could have made one, so
 what ends or limits a share or a job is done to them all (1.329.0)."""
 out=[key]
 for k in out: out+=[r[0] for r in c.execute('SELECT r.new FROM key_rotations r JOIN tokens t ON t.id=r.new WHERE r.old=?',(k,)) if r[0] not in out]
 return out
def _share(c,id):
 r=c.execute('SELECT * FROM peer_shares WHERE id=?',(id,)).fetchone()
 if not r: raise ValueError('No such share')
 return r
def peer_share_set(id: str,can_send: bool):
 """Admin (portal): whether the other hub may send changes (false: its key becomes read-only, and it only receives)."""
 if not isinstance(can_send,bool): raise ValueError('can_send must be true or false')
 with connect() as c:
  r=_share(c,id); k=c.execute('SELECT expires FROM tokens WHERE id=?',(r['key'],)).fetchone()
  if not k: raise ValueError('That share\'s key was revoked: remove the share and make a new one')
  keys=peer_keys(c,r['key'])
 for key in keys: key_policy(key,read_only=not can_send,can_publish=False,expires=k['expires'])
 with connect() as c:
  c.execute('UPDATE peer_shares SET can_send=? WHERE id=?',(int(can_send),id))
  return _share_view(c,_share(c,id))
def peer_share_remove(id: str):
 """Admin (portal): stop sharing: the share's key is revoked, so the other hub's link stops working at its next look (its copy of the
 project stays there)."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_share(c,id)
  keys=[k for k in peer_keys(c,r['key']) if c.execute('SELECT 1 FROM tokens WHERE id=?',(k,)).fetchone()]
  for k in keys: tokens_revoke_in(c,k)
  c.execute('DELETE FROM peer_shares WHERE id=?',(id,))
 return {'removed':True,'id':id}

# ---- the guest's side: links --------------------------------------------------------------------------------------------------------------
def _row(c,project_id): return c.execute('SELECT * FROM peer_links WHERE project=?',(project_id,)).fetchone()
def _parse_code(code):
 if not isinstance(code,str) or not code.strip().startswith(CODE_PREFIX) or len(code)>4000:
  raise ValueError('That is not a share code: it starts with '+CODE_PREFIX+' (the other hub shows it once, when the project is shared)')
 raw=code.strip()[len(CODE_PREFIX):]
 try: data=json.loads(base64.urlsafe_b64decode(raw+'='*(-len(raw)%4)))
 except (ValueError,TypeError): raise ValueError('That share code is damaged: copy it again from the other hub') from None
 if not isinstance(data,dict) or not all(isinstance(data.get(k),str) and data.get(k) for k in ('u','p','k')): raise ValueError('That share code is damaged: copy it again from the other hub')
 if not re.fullmatch(r'[A-Za-z0-9_.:-]{1,100}',data['p']) or not re.fullmatch(r'aih_[A-Za-z0-9_-]{20,100}',data['k']): raise ValueError('That share code is damaged: copy it again from the other hub')
 return data
def _token(row):
 try: return unseal(row['token'],'peer-token:'+row['project'])
 except SealError: raise PeerError('The link\'s key can no longer be read on this hub (its sealing key changed): paste the share code again','auth') from None
def _peer(row): return Peer(row['url'],_token(row),row['fingerprint'],bool(row['allow_local']))
def _view(c,row):
 s=_settings(c,row)
 try: pending=json.loads(row['pending']) if row['pending'] else None
 except ValueError: pending=None
 conflicts=[dict(path=r['path'],why=r['why'],keep=r['keep']) for r in c.execute('SELECT path,why,keep FROM peer_conflicts WHERE project=? ORDER BY path',(row['project'],))]
 return dict(linked=True,project=row['project'],name=row['name'],url=row['url'],remote=row['remote'],remote_name=row['remote_name'],settings=s,
  allow_local=bool(row['allow_local']),state=row['state'],why=row['why'],remote_rev=row['remote_rev'],local_rev=row['local_rev'],can_send=bool(row['can_send']),
  pending=pending,conflicts=conflicts,created=row['created'],last_try=row['last_try'],last_ok=row['last_ok'],last_error=row['last_error'],fails=row['fails'],
  next_try=row['next_try'],sent=row['sent'],received=row['received'],skipped=json.loads(row['skipped'] or '[]'),rewound=_rewind_view(c,row,s),
  held=[r[0] for r in c.execute("SELECT h.task FROM peer_holds h JOIN tasks t ON t.id=h.task WHERE h.project=? AND t.status='held'",(row['project'],))])
def _rewind_view(c,row,s):
 """What the owner is asked when the other hub went back to an older state (1.237.0), or None. mine, theirs: whether this link may send or take in."""
 w=c.execute('SELECT * FROM peer_rewinds WHERE project=?',(row['project'],)).fetchone() if row['why']=='rewound' else None
 return dict(kind=w['kind'],seen=w['seen'],rev=w['rev'],files=json.loads(w['files']),count=w['count'],at=w['at'],
  mine=s['direction']!='receive' and bool(row['can_send']),theirs=s['direction']!='send') if w else None
def _choices(c):
 return dict(direction=list(PEER_CHOICES['direction']),incoming=list(PEER_CHOICES['incoming']),on_conflict=list(PEER_CHOICES['on_conflict']),poll=list(PEER_POLL),
  multi=_multi_user(c),loopback=_loopback_ok())
def peer_link_get(project_id: str):
 """Admin (portal): the project's link to a project on another hub (linked false when it has none), with the shares this hub made of it."""
 with connect() as c:
  project(c,project_id); row=_row(c,project_id)
  out=_view(c,row) if row else dict(linked=False,project=project_id,settings=_settings(c,None))
  out['choices']=_choices(c)
  out['shares']=[_share_view(c,r) for r in c.execute('SELECT * FROM peer_shares WHERE project=? ORDER BY created',(project_id,))]
  return out
def peer_links_list():
 """Admin (portal): every project linked to another hub, with its state."""
 with connect() as c:
  out=[]
  for row in c.execute('SELECT l.*,p.name AS project_name FROM peer_links l JOIN projects p ON p.id=l.project ORDER BY p.name').fetchall():
   v=_view(c,row); v['project_name']=row['project_name']; out.append(v)
  return out
def peer_link_set(project_id: str,code: str='',name: str='',settings: dict | None=None,allow_local: bool | None=None):
 """Admin (portal): link this project to a project on another hub with the share code that hub showed, or change the link's settings.
 The first look checks the code against the other hub before anything is kept. A new code replaces the key of a link (the same project on
 the same hub only). The project on this hub is brought in step at the first look: files on one side only cross, the same file on both
 sides is agreed, and a file that differs on both sides pauses the link until you keep one side (or set on_conflict)."""
 if allow_local is not None and not isinstance(allow_local,bool): raise ValueError('allow_local must be true or false')
 with connect() as c:
  project(c,project_id); old=_row(c,project_id)
  if c.execute('SELECT 1 FROM peer_shares WHERE project=?',(project_id,)).fetchone() and not old:
   raise ValueError('This project is shared with another hub from here: a project is either shared from this hub or linked to another hub\'s, not both')
  saved=json.loads(old['settings']) if old else {}
 new_settings=_clean_settings(settings,saved)
 local=bool(allow_local) if allow_local is not None else bool(old['allow_local']) if old else False
 if name: name=_line(name,'name',NAME_MAX)
 if not old and not code: raise ValueError('Paste the share code the other hub showed when the project was shared')
 now=time.time()
 if code:
  data=_parse_code(code); url=_peer_url(data['u'],local)
  if old and (old['remote']!=data['p'] or old['url']!=url): raise ValueError('That code is for another project or another hub: unlink this one first')
  fingerprint=old['fingerprint'] if old else secrets.token_hex(32)
  peer=Peer(url,data['k'],fingerprint,local)
  try: got=peer.rpc('get_project',dict(project_id=data['p'],history=False))
  except PeerError as e: raise ValueError(f'Could not open the shared project with that code: {e}') from None
  remote_name=_cut(str(got.get('name') or data.get('pn') or ''),100)
  name=name or (old['name'] if old else _cut(str(data.get('n') or 'Other hub'),NAME_MAX))
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   if old:
    c.execute("UPDATE peer_links SET token=?,name=?,settings=?,allow_local=?,remote_name=?,state=CASE WHEN why='key' THEN 'on' ELSE state END,"
              "why=CASE WHEN why='key' THEN '' ELSE why END,fails=0,alerted=0,next_try=0,can_send=1 WHERE project=?",
              (seal(data['k'],'peer-token:'+project_id),name,json.dumps(new_settings),int(local),remote_name,project_id))
   else:
    c.execute('INSERT INTO peer_links(project,name,url,remote,token,fingerprint,settings,allow_local,created,by,remote_name) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
              (project_id,name,url,data['p'],seal(data['k'],'peer-token:'+project_id),fingerprint,json.dumps(new_settings),int(local),now,'',remote_name))
 else:
  with connect() as c:
   if old['allow_local'] and not local: _peer_url(old['url'],False)   # turning "Allow my own network" off must not leave a private address linked
   c.execute('UPDATE peer_links SET name=?,settings=?,allow_local=?,next_try=0,can_send=1 WHERE project=?',(name or old['name'],json.dumps(new_settings),int(local),project_id))
 PEER_WAKE.set()
 return peer_link_get(project_id)
def peer_link_remove(project_id: str):
 """Admin (portal): unlink. This hub keeps its copy of the project as it is; the other hub keeps its own, and its share (and key) stays until
 it is removed there."""
 with connect() as c:
  if not _row(c,project_id): raise ValueError('This project is not linked to another hub')
  c.execute('BEGIN IMMEDIATE')
  for t in ('peer_links','peer_link_files','peer_conflicts','peer_marks','peer_rewinds','peer_gone','peer_taken'): c.execute(f'DELETE FROM {t} WHERE project=?',(project_id,))
 return {'removed':True,'project':project_id}
def peer_link_pause(project_id: str,paused: bool=True):
 """Admin (portal): pause the link (nothing crosses) or start it again."""
 if not isinstance(paused,bool): raise ValueError('paused must be true or false')
 with connect() as c:
  row=_row(c,project_id)
  if not row: raise ValueError('This project is not linked to another hub')
  if paused: c.execute("UPDATE peer_links SET state='paused',why='owner' WHERE project=?",(project_id,))
  elif row['why']=='conflict' and c.execute("SELECT 1 FROM peer_conflicts WHERE project=? AND keep=''",(project_id,)).fetchone():
   raise ValueError('Files changed on both sides wait for your choice: keep this hub\'s or the other hub\'s first')
  else: c.execute("UPDATE peer_links SET state='on',why='',next_try=0,fails=0 WHERE project=?",(project_id,))
 if not paused and row['why']=='rewound': peer_links_tick(project_id=project_id)   # 1.237.0: look at once, so the answer says whether the other hub is back where it was
 PEER_WAKE.set()
 return peer_link_get(project_id)
def peer_link_sync_now(project_id: str):
 """Admin (portal): look now instead of at the next poll; answers the link as it is afterwards."""
 with connect() as c:
  if not _row(c,project_id): raise ValueError('This project is not linked to another hub')
 peer_links_tick(project_id=project_id)
 return peer_link_get(project_id)
def peer_link_resolve(project_id: str,keep: str,paths: list | None=None):
 """Admin (portal): settle files changed on both sides: keep 'mine' (this hub's, sent to the other hub) or 'theirs' (the other hub's, saved
 here), for the paths given or all of them. The link starts again and they cross at once. On a link that paused because the other hub was
 restored from a backup (why rewound, 1.237.0) the answer covers every file the restore moved: mine sends this hub's version of them (files that
 are only there and that this hub never had stay there), theirs takes the other hub's in as a new revision (this hub's stays in its history). When the other hub changed again since it was shown, the link
 stays paused and shows the files anew."""
 if keep not in ('mine','theirs'): raise ValueError("keep must be 'mine' or 'theirs'")
 if paths is not None and (not isinstance(paths,list) or not all(isinstance(p,str) for p in paths)): raise ValueError('paths must be a list of paths')
 with connect() as c:
  row=_row(c,project_id)
  if not row: raise ValueError('This project is not linked to another hub')
  c.execute('BEGIN IMMEDIATE')
  back=_rewind_view(c,row,_settings(c,row))
  if back:   # 1.237.0
   if paths is not None: raise ValueError('The other hub went back to an older version: keep one side for all of its files')
   if not back[keep]: raise ValueError('This link only takes changes in, so it cannot send this hub\'s version' if keep=='mine' else 'This link only sends, so it cannot take the other hub\'s version in')
   c.execute('UPDATE peer_rewinds SET keep=? WHERE project=?',(keep,project_id))
   c.execute("UPDATE peer_links SET state='on',why='',next_try=0 WHERE project=?",(project_id,))
  elif paths is None: c.execute('UPDATE peer_conflicts SET keep=? WHERE project=?',(keep,project_id))
  else: c.executemany('UPDATE peer_conflicts SET keep=? WHERE project=? AND path=?',[(keep,project_id,p) for p in paths])
  if not c.execute("SELECT 1 FROM peer_conflicts WHERE project=? AND keep=''",(project_id,)).fetchone():
   c.execute("UPDATE peer_links SET state='on',why='',next_try=0 WHERE project=? AND why='conflict'",(project_id,))
 peer_links_tick(project_id=project_id)
 return peer_link_get(project_id)

# ---- one look ------------------------------------------------------------------------------------------------------------------------------
def _local_bytes(h): return b''.join(iter_blob(h))
def _utf8(data):
 if b'\0' in data: return None   # 1.329.0: a binary file whose bytes happen to read as text is never merged by lines
 try: return data.decode('utf-8')
 except UnicodeDecodeError: return None
def _base(c,pid): return {r['path']:r['hash'] for r in c.execute('SELECT path,hash FROM peer_link_files WHERE project=?',(pid,))}
def _base_set(c,pid,path,h):
 if h is None:
  if c.execute('SELECT 1 FROM peer_link_files WHERE project=? AND path=?',(pid,path)).fetchone(): c.execute('INSERT OR REPLACE INTO peer_gone(project,path,at) VALUES(?,?,?)',(pid,path,time.time()))   # both sides had it: a restore there may bring it back
  c.execute('DELETE FROM peer_link_files WHERE project=? AND path=?',(pid,path))
 else:
  c.execute('DELETE FROM peer_gone WHERE project=? AND path=?',(pid,path))
  c.execute('INSERT INTO peer_link_files(project,path,hash) VALUES(?,?,?) ON CONFLICT(project,path) DO UPDATE SET hash=excluded.hash',(pid,path,h))
def _alert(title,body,project='',open=''):
 try: notify_event('peers',_cut(title,120),_cut(body,600),also=('alerts',),open=open or place_project(project,'settings','peer-hubs-panel'))
 except Exception: pass
def _problem(row,op,why,outcome='failed',**detail):
 try:
  from hubstore.audit_trail import audit_trail_problem
  audit_trail_problem(op,outcome,'peer',why,target=row['name'],project=row['project'],via='peer',key_label='Other hub: '+row['name'],detail=dict(detail,hub=row['name']))
 except Exception: pass
def _summaries(history,since,own):
 """The other hub's revisions after `since`, newest last, leaving out the ones this link sent (their event id starts with `own`)."""
 out=[]
 for x in sorted(history or [],key=lambda x:x.get('revision') or 0):
  meta=x.get('metadata') or {}
  if (x.get('revision') or 0)<=since or str(meta.get('event_id') or '').startswith(own): continue
  out.append((x.get('revision'),_cut(str(meta.get('summary') or '').split('\n')[0],200),_cut(str(meta.get('device') or ''),80)))
 return out
def _local_summaries(c,pid,since,upto,theirs):
 out=[]
 for r in c.execute('SELECT revision,metadata FROM checkpoints WHERE project=? AND revision>? AND revision<=? ORDER BY revision',(pid,since,upto)):
  try: meta=json.loads(r['metadata'])
  except ValueError: meta={}
  if str(meta.get('event_id') or '').startswith(theirs): continue   # what this link brought in from the other hub
  out.append((r['revision'],_cut(str(meta.get('summary') or '').split('\n')[0],200),_cut(str(meta.get('device') or ''),80)))
 return out
def _in(c,sql,pid,paths):
 paths=list(paths)
 for i in range(0,len(paths),500):
  part=paths[i:i+500]; c.execute(sql%','.join('?'*len(part)),(pid,*part))
def _skipped(row):
 try: return {(p,h) for p,h in json.loads(row['skipped'] or '[]')}
 except (TypeError,ValueError): return set()
def _mark(history,rev):
 """What tells the other hub's save `rev` from another save under the same number: when it was made. '' when the history does not reach it."""
 return next((f"{x['created']:.3f}" for x in history or [] if x.get('revision')==rev and isinstance(x.get('created'),(int,float))),'')
def _went_back(row,mark,R,history):
 """Whether the other hub was put back to an older state since the last look (1.237.0): 'older' (its newest revision is below the one last
 seen), 'other' (the revision last seen is another save there now), '' (no), or None when its history does not reach that far."""
 if R<row['remote_rev']: return 'older'
 if not mark or mark['rev']!=row['remote_rev'] or not row['remote_rev']: return None
 was=mark['mark']
 if was.startswith('peer:'):   # this link's own save: known by its event id
  now=next((str((x.get('metadata') or {}).get('event_id') or '') for x in history or [] if x.get('revision')==mark['rev'] and not x.get('pruned')),None)
 else: now=_mark(history,mark['rev']) or None
 return None if now is None else '' if now==was else 'other'
def _pause_back(row,pid,kind,R,mark,files,first):
 """Pause a link whose other hub went back: nothing crosses until the owner keeps one side. first: say so with an alert; not when the owner is
 looking right now (an answer, or Look again, that got through at once)."""
 seen=row['remote_rev']
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('INSERT OR REPLACE INTO peer_rewinds(project,kind,seen,rev,mark,files,count,keep,at) VALUES(?,?,?,?,?,?,?,?,?)',
   (pid,kind,seen,R,mark,json.dumps(files[:PENDING_FILES]),len(files),'',time.time()))
  c.execute("UPDATE peer_links SET state='paused',why='rewound',pending='',last_error='',fails=0,last_try=? WHERE project=?",(time.time(),pid))
 if not first: return 'rewound'
 what=f'it is at revision {R}, and this hub had already seen its revision {seen}' if kind=='older' else f'its revision {seen} is not the save this hub had seen under that number'
 _problem(row,'peer_link_paused',f'The other hub went back to an older version: {what}',outcome='refused',files=len(files))
 _alert(f"Shared project paused: {row['name']} went back to an older version",
  f"{row['name']} looks restored from a backup: {what}. Its older files were not taken in, and nothing crosses. Open the project's Settings tab, "
  "Share with another hub, and send this hub's version or take theirs.",pid)
 return 'rewound'
def _push(peer,row,pid,remote,R,Rm,pushes,upto,them,me,again=''):
 """This hub's changes as one save on the other hub, by the share's key (that hub's rules apply)."""
 ups=sorted({h for h in pushes.values() if h})
 missing=set()
 for i in range(0,len(ups),MAX_FILES): missing|=set(peer.rpc('blobs_missing',dict(hashes=ups[i:i+MAX_FILES])).get('missing') or [])
 for h in sorted(missing): peer.put(h,_local_bytes(h),remote)
 with connect() as c: found=_local_summaries(c,pid,row['local_rev'],upto,f'peer:{remote}:')
 summary=f"From {hub_name()}: "+('; '.join(x[1] for x in found[-5:] if x[1]) if found else f'{len(pushes)} file(s) changed there')
 if len(found)>5: summary+=f' and {len(found)-5} more'
 prompt='\n'.join(f'r{r} {d}: {t}' for r,t,d in found)
 digest=hashlib.sha256(json.dumps(sorted(pushes.items(),key=lambda x:x[0])).encode()).hexdigest()[:16]
 args=dict(project_id=remote,base_revision=R,summary=_cut(summary,900),prompt=_cut(prompt,20000),device=me,hashes={p:h for p,h in pushes.items() if h},
  deleted=[p for p,h in pushes.items() if h is None and p in Rm],merge=False,event_id=f"peer:{row['fingerprint'][:12]}:{upto}:{digest}{again}")
 return dict(peer.rpc('checkpoint',args),sent_as=args['event_id'])
def _sync(pid):
 """One look at one link: read the other hub's project, compare both sides with what they last agreed on, take its changes in (one revision
 here) and send this hub's (one save there). Returns a short word for what happened."""
 with connect() as c:
  row=_row(c,pid)
  if not row or row['state']!='on': return 'off'
  s=_settings(c,row); L=project(c,pid)['revision']; Lm=_manifest(c,pid,L); B=_base(c,pid)
  keep={r['path']:r['keep'] for r in c.execute('SELECT path,keep FROM peer_conflicts WHERE project=?',(pid,))}
  mark=c.execute('SELECT * FROM peer_marks WHERE project=?',(pid,)).fetchone(); asked=c.execute('SELECT * FROM peer_rewinds WHERE project=?',(pid,)).fetchone()
  taken=c.execute('SELECT rev FROM peer_taken WHERE project=?',(pid,)).fetchone(); since=taken[0] if taken else row['remote_rev']   # 1.329.0: how far the other hub's saves were taken in, while some wait for a yes or were declined
 peer=_peer(row); remote=row['remote']; me=f'Hub: {hub_name()}'; them=_cut(f"Hub: {row['name']}",200)
 got=peer.rpc('get_project',dict(project_id=remote,history=True,history_limit=HISTORY_READ))
 R=got.get('revision'); Rm=got.get('manifest') or {}
 if not isinstance(R,int) or not isinstance(Rm,dict): raise PeerError('The other hub\'s answer was not a project','other')
 shown=_cut(str(got.get('name') or ''),100)   # 1.218.0: the other hub renamed its project: this hub's link shows the new name from the next look on
 if shown and shown!=row['remote_name']:
  with connect() as c: c.execute('UPDATE peer_links SET remote_name=? WHERE project=?',(shown,pid))
 receive=s['direction']!='send'; send=s['direction']!='receive' and bool(row['can_send']); skipped=_skipped(row)
 # 1.237.0: a hub restored from a backup shows old files as if they were new changes, and taking them in would undo this hub's work.
 history=got.get('history'); back=_went_back(row,mark,R,history); now_mark=_mark(history,R); side=''; again=''; own=set()
 if back is None and asked: back=asked['kind']   # asked before, and its history cannot say it is back where it was
 if back:
  if asked and asked['keep'] and (asked['rev'],asked['mark'])==(R,now_mark) and (send if asked['keep']=='mine' else receive): side=asked['keep']; again=f":again{int(asked['at'])}"   # a revision number that comes round again must not count as a save already made
  with connect() as c:   # the other hub's own files, which this one never had: not a file both had and deleted, brought back by the restore in a version this hub knows
   gone={r[0] for r in c.execute('SELECT path FROM peer_gone WHERE project=?',(pid,))}
   own={p for p in Rm if p not in B and p not in Lm and not (p in gone and c.execute('SELECT 1 FROM file_versions WHERE project=? AND path=? AND hash=?',(pid,p,Rm[p])).fetchone())}
  for p in sorted({p for p,_ in skipped}):   # left out for its size: the version that came back is another one, and may be too large as well
   t=Rm.get(p)
   if _scope(p,s) and isinstance(t,str) and HASH_RE.fullmatch(t) and t not in (B.get(p),Lm.get(p)) and (p,t) not in skipped and len(peer.blob(t))>MAX_FILE: skipped.add((p,t))
  if not side:
   files=[[p,'not there any more' if Rm.get(p) is None else 'only there' if p in own else 'deleted here' if p not in Lm else 'different there'] for p in sorted(set(Rm)|set(B))
    if _scope(p,s) and Rm.get(p)!=B.get(p) and Rm.get(p)!=Lm.get(p) and (p,Rm.get(p)) not in skipped and (receive or p not in own)]
   if any(what!='only there' for _,what in files): return _pause_back(row,pid,back,R,now_mark,files,not asked or bool(row['fails']))   # an answer that did not get through at once: the owner is told again
 imports={}; pushes={}; merged={}; agreed={}; clashes=[]
 for path in sorted(set(Rm)|set(Lm)|set(B)):
  if not _scope(path,s): continue
  t,o,b=Rm.get(path),Lm.get(path),B.get(path)
  if t is not None and not (isinstance(t,str) and HASH_RE.fullmatch(t)): continue   # not a file this hub could read
  if (path,t) in skipped: continue   # too large for this hub: stays on the other hub until it changes there
  t_moved=t!=b; o_moved=o!=b
  if not t_moved and not o_moved: continue
  if t==o: agreed[path]=t; continue
  if side and t_moved:
   if side=='mine':
    if path not in own: pushes[path]=o   # its own files stay there; where this link takes changes in, the next look does so as ever
   else: imports[path]=t
   continue   # 1.237.0: the owner's answer for what the restore moved
  choice=keep.get(path) or {'mine':'mine','theirs':'theirs'}.get(s['on_conflict'],'')
  if t_moved and not o_moved:
   if receive: imports[path]=t
   continue
  if o_moved and not t_moved:
   if send: pushes[path]=o
   continue
  # both moved
  if choice=='mine' and send: pushes[path]=o; continue
  if choice=='theirs' and receive: imports[path]=t; continue
  why=''
  if b is None: why='added on both hubs with different contents'
  elif t is None or o is None: why='deleted on one hub and changed on the other'
  else:
   try: base=_local_bytes(b)
   except Exception: base=None
   theirs=peer.blob(t); ours=_local_bytes(o)
   old,mine,their=(_utf8(base) if base is not None else None),_utf8(ours),_utf8(theirs)
   if None in (old,mine,their): why='a binary file changed on both hubs' if base is not None else 'changed on both hubs, and the version both had is gone here'
   else:
    text,clash=merge3(old,mine,their)
    if clash: why='the same lines changed on both hubs ('+', '.join(f'line {x}' if x>=y else f'lines {x}-{y}' for x,y in clash[:5])+')'
    elif receive: merged[path]=(text.encode('utf-8'),t); continue   # taken in here, and sent back when this hub may send
    else: why='changed on both hubs, and this link only sends'
  clashes.append((path,why))
 if clashes:
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   _in(c,"DELETE FROM peer_conflicts WHERE project=? AND keep='' AND path NOT IN (%s)",pid,[p for p,_ in clashes])
   for p,why in clashes:
    c.execute('INSERT INTO peer_conflicts(project,path,why,at) VALUES(?,?,?,?) ON CONFLICT(project,path) DO UPDATE SET why=excluded.why,keep=\'\'',(pid,p,why,time.time()))
   c.execute("UPDATE peer_links SET state='paused',why='conflict' WHERE project=?",(pid,))
  _problem(row,'peer_link_paused',f'{len(clashes)} file(s) changed on both hubs: '+'; '.join(f'{p}: {w}' for p,w in clashes[:5]),outcome='refused',files=len(clashes))
  _alert(f"Shared project paused: {len(clashes)} file(s) changed on both hubs",
   f"This hub and {row['name']} both changed {', '.join(p for p,_ in clashes[:5])}{' and more' if len(clashes)>5 else ''}. Open the project's Settings tab, "
   'Share with another hub, and keep one side.',pid)
  return 'conflict'
 # Review: the other hub's changes wait for a yes (incoming review), unless this very revision was approved.
 incoming=sorted(set(imports)|set(merged)); waiting=False; left=False
 if incoming and s['incoming']=='review' and row['approved']!=R and not side:
  waiting=row['declined']!=R; left=True
  with connect() as c: c.execute('INSERT OR IGNORE INTO peer_taken(project,rev) VALUES(?,?)',(pid,since))   # their summaries are still to be shown, and written on the save that takes them in
  if waiting:
   files=[[p,'removed' if p in imports and imports[p] is None else 'added' if p not in Lm else 'changed'] for p in incoming]
   old=json.loads(row['pending']) if row['pending'] else {}
   pending=dict(rev=R,files=files[:PENDING_FILES],count=len(files),summaries=[list(x) for x in _summaries(got.get('history'),since,f"peer:{row['fingerprint'][:12]}:")[-10:]],
    at=old.get('at') if old.get('rev')==R else time.time())
   with connect() as c: c.execute('UPDATE peer_links SET pending=? WHERE project=?',(json.dumps(pending),pid))
   if old.get('rev')!=R:
    _alert(f"Changes from {row['name']} wait for your yes",f"{len(files)} file(s) changed on {row['name']} in the project linked to this hub. Settings, Approvals shows them.",open=place_decision(f'peer:{pid}:{R}'))
  imports={}; merged={}
 # 1. The other hub's side into this hub: one revision.
 new_local=None; too_big=set()
 if imports or merged:
  hashes={}; deleted=[]
  with connect() as c: have=_sizes(c,[h for h in imports.values() if h])
  for path,h in imports.items():
   if h is None:
    if path in Lm: deleted.append(path)
    continue
   if h not in have:
    data=peer.blob(h)
    if len(data)>MAX_FILE: too_big.add((path,h)); continue
    put_blob(h,data)
   hashes[path]=h
  for path,(data,t) in merged.items():
   h=hashlib.sha256(data).hexdigest(); put_blob(h,data); hashes[path]=h
  if hashes or deleted:
   from hubstore.revisions import checkpoint   # here, not at the top: revisions comes before this module
   found=_summaries(got.get('history'),since,f"peer:{row['fingerprint'][:12]}:")
   summary=f"From {row['name']}: "+('; '.join(x[1] for x in found[-5:] if x[1]) if found else f'{len(hashes)+len(deleted)} file(s) changed there')
   if len(found)>5: summary+=f' and {len(found)-5} more'
   if side: summary=f"From {row['name']}: its version after it went back to revision {R}, {len(hashes)+len(deleted)} file(s). This hub's version is the revision before this one"
   prompt='\n'.join(f'r{r} {d}: {t}' for r,t,d in found)
   digest=hashlib.sha256(json.dumps([sorted(hashes.items()),sorted(deleted),now_mark]).encode()).hexdigest()[:16]   # now_mark (1.237.0): a restored hub uses its revision numbers again
   token=_IMPORTING.set((pid,bool(s['hold_deploys']),row['name']))
   try:
    res=checkpoint(pid,L,_cut(summary,900),prompt=_cut(prompt,20000),device=them,hashes=hashes,deleted=deleted,merge=False,event_id=f"peer:{remote}:{R}:{digest}{again}")
   except ValueError as e:
    if str(e).startswith('Conflict'): raise PeerError('This project changed here while the other hub\'s changes came in','moved') from None
    raise
   finally: _IMPORTING.reset(token)
   new_local=res['revision']
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   for path,h in imports.items():
    if (path,h) not in too_big: _base_set(c,pid,path,h)
   for path,(data,t) in merged.items(): _base_set(c,pid,path,t)   # what the other hub holds; the merged text goes there below
   c.execute('UPDATE peer_links SET received=received+1 WHERE project=?',(pid,))
   _in(c,'DELETE FROM peer_conflicts WHERE project=? AND path IN (%s)',pid,list(imports)+list(merged))
 still=sorted([p,h] for p,h in skipped|too_big if Rm.get(p)==h)[:200]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  for path,h in agreed.items(): _base_set(c,pid,path,h)
  c.execute('UPDATE peer_links SET skipped=? WHERE project=?',(json.dumps(still),pid))
 # 2. This hub's side into the other hub: one save there, by the share's key, so that hub's rules apply.
 if send:
  for path,(data,t) in merged.items(): pushes[path]=hashlib.sha256(data).hexdigest()
 R2=R; sent_as=''
 if pushes:
  try: res=_push(peer,row,pid,remote,R,Rm,pushes,new_local or L,them,me,again)
  except PeerError as e:
   if e.kind=='refused' and 'read-only' in str(e):   # the other hub lets this one receive only
    if side:   # 1.237.0: its older files must not come in as changes at the next look: ask again, with theirs as the only answer
     with connect() as c: c.execute('UPDATE peer_links SET can_send=0 WHERE project=?',(pid,))
     return _pause_back(row,pid,back,R,now_mark,json.loads(asked['files']),bool(row['fails']))
    with connect() as c:
     c.execute('UPDATE peer_links SET can_send=0,remote_rev=?,local_rev=? WHERE project=?',(R,new_local or L,pid))
     if not left: c.execute('DELETE FROM peer_taken WHERE project=?',(pid,))
    return 'receive only'
   raise
  R2=res.get('revision') if isinstance(res.get('revision'),int) else R; sent_as=res['sent_as']
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   for path,h in pushes.items(): _base_set(c,pid,path,h)
   c.execute('UPDATE peer_links SET sent=sent+1 WHERE project=?',(pid,))
   _in(c,'DELETE FROM peer_conflicts WHERE project=? AND path IN (%s)',pid,pushes)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); row2=_row(c,pid)
  if not c.execute("SELECT 1 FROM peer_conflicts WHERE project=? AND keep=''",(pid,)).fetchone(): c.execute('DELETE FROM peer_conflicts WHERE project=?',(pid,))
  pending=''; approved=row2['approved']; declined=row2['declined']
  if waiting and row2['pending']:
   pend=json.loads(row2['pending']); pend['rev']=R2; pending=json.dumps(pend)   # this hub's own save there adds nothing to review
  if approved==R: approved=-1
  if declined==R and R2!=R: declined=R2
  c.execute('UPDATE peer_links SET remote_rev=?,local_rev=?,approved=?,declined=?,pending=? WHERE project=?',(R2,new_local or L,approved,declined,pending,pid))
  c.execute('INSERT OR REPLACE INTO peer_marks(project,rev,mark) VALUES(?,?,?)',(pid,R2,sent_as if sent_as and R2!=R else now_mark))
  c.execute('DELETE FROM peer_rewinds WHERE project=?',(pid,))
  if not left: c.execute('DELETE FROM peer_taken WHERE project=?',(pid,))
 return 'sent' if pushes else 'received' if new_local else 'in step'
def _ok(pid,now):
 with connect() as c:
  row=_row(c,pid)
  if not row: return
  s=_settings(c,row)
  c.execute("UPDATE peer_links SET fails=0,alerted=0,last_error='',last_ok=?,last_try=?,next_try=? WHERE project=?",(now,now,now+s['poll'],pid))
 if row['alerted']: _alert(f"Shared project working again: {row['name']}",'This hub reached the other hub again and the project is in step.',pid)
def _failed(pid,e,now):
 kind=getattr(e,'kind','other')
 with connect() as c:
  row=_row(c,pid)
  if not row: return
  fails=row['fails']+1
  wait=5 if kind=='moved' and fails<3 else BACKOFF[min(fails-1,len(BACKOFF)-1)]
  if kind=='limit': wait=max(wait,300)
  alert=not row['alerted'] and (kind=='auth' or fails>=ALERT_AFTER)
  c.execute('UPDATE peer_links SET fails=?,last_error=?,last_try=?,next_try=?,alerted=? WHERE project=?',(fails,_cut(str(e),400),now,now+wait,int(row['alerted'] or alert),pid))
 if alert: _alert(f"Shared project not working: {row['name']}",f"{_cut(str(e),300)} This hub keeps trying; the project's Settings tab, Share with another hub, shows it.",pid)
 if fails==1 or alert: _problem(row,'peer_link_failed',str(e),kind=kind,fails=fails)
def peer_links_tick(now=None,project_id=''):
 """The background thread's work (hubweb/maintenance._peers; tests call it): every link that is due looks at the other hub once. A link
 that fails waits longer each time (BACKOFF) and alerts the owner after ALERT_AFTER failures in a row, or at once when the key stopped
 working. Returns the number of links that looked."""
 if not _LOCK.acquire(timeout=60 if project_id else 0): return 0
 try:
  now=time.time() if now is None else now; looked=0
  with connect() as c:
   rows=c.execute('SELECT project,state,next_try FROM peer_links'+(' WHERE project=?' if project_id else ''),(project_id,) if project_id else ()).fetchall()
  for r in rows:
   if r['state']!='on' or not (project_id or r['next_try']<=now): continue
   looked+=1
   try:
    if _sync(r['project'])!='rewound': _ok(r['project'],time.time())   # 1.237.0: a link that waits for the owner after a restore is not in step
   except PeerError as e: _failed(r['project'],e,time.time())
   except ValueError as e: _failed(r['project'],PeerError(f'This hub refused the other hub\'s changes: {_cut(str(e),250)}','moved' if str(e).startswith('Conflict') else 'other'),time.time())
   except Exception as e: _failed(r['project'],PeerError(f'{type(e).__name__}: {_cut(str(e),250)}'),time.time())
  _prune()
  return looked
 finally: _LOCK.release()
def _prune():
 with connect() as c:
  c.execute('DELETE FROM peer_links WHERE project NOT IN (SELECT id FROM projects)')
  for t in ('peer_link_files','peer_conflicts','peer_marks','peer_rewinds','peer_gone','peer_taken'): c.execute(f'DELETE FROM {t} WHERE project NOT IN (SELECT project FROM peer_links)')
  c.execute('DELETE FROM peer_shares WHERE project NOT IN (SELECT id FROM projects)')
  c.execute("DELETE FROM peer_holds WHERE task NOT IN (SELECT id FROM tasks WHERE status='held')")

@register_after
def _peer_after(c,project_id,revision,old,new,holder):
 """After a save on a linked project (not one this link made): look at once, so the change reaches the other hub within seconds."""
 cur=_IMPORTING.get()
 if cur and cur[0]==project_id: return
 if c.execute("UPDATE peer_links SET next_try=0 WHERE project=? AND state='on'",(project_id,)).rowcount: PEER_WAKE.set()

# ---- deploys of the other hub's changes wait for a yes (hold_deploys) ---------------------------------------------------------------------
def _gate(c,project_id):
 cur=_IMPORTING.get()
 return bool(cur and cur[0]==project_id and cur[1])
def _gated(c,task_id,project_id,owner_hold,was_held,gate):
 cur=_IMPORTING.get()
 if not (cur and cur[0]==project_id and cur[1]): return
 if c.execute('INSERT OR IGNORE INTO peer_holds(task,project,name,since) VALUES(?,?,?,?)',(task_id,project_id,_cut(cur[2],60),time.time())).rowcount:
  _alert(f'A deploy of changes from {cur[2]} waits for your yes','Settings, Approvals: a home computer gets them once you approve.',open=place_decision('deploy:'+task_id))
_tasks.GATES.append(_gate); _tasks.GATED.append(_gated)
_tasks.GATE_HOLDS['peer']=lambda c,task_id:bool(c.execute('SELECT 1 FROM peer_holds WHERE task=?',(task_id,)).fetchone())
def _hold_note(c,task):
 r=c.execute('SELECT name FROM peer_holds WHERE task=?',(task['id'],)).fetchone()
 return dict(peer=dict(name=r['name'],note=f"It holds changes from {r['name']}, which wait for a yes before a home computer gets them")) if r else {}
DEPLOY_NOTES.append(lambda c,item,task:_hold_note(c,task)); _deploys.HELD_NOTES.append(_hold_note)

# ---- the approvals inbox: the other hub's changes that wait for review (kind peer) --------------------------------------------------------
def _items():
 out=[]
 with connect() as c:
  for row in c.execute("SELECT l.*,p.name AS project_name FROM peer_links l JOIN projects p ON p.id=l.project WHERE l.pending<>''").fetchall():
   try: pend=json.loads(row['pending'])
   except ValueError: continue
   if pend.get('rev')==row['declined']: continue
   out.append(dict(id=f"peer:{row['project']}:{pend.get('rev')}",project=row['project'],project_name=row['project_name'],
    what=f"take in {pend.get('count',0)} changed file(s) from {row['name']}",asked_by=row['name'],at=pend.get('at') or time.time(),
    files=pend.get('files') or [],summaries=pend.get('summaries') or [],count=pend.get('count',0),hub=row['name'],decide=['approve','decline']))
 return out
def _decide(ref,decision,by,actor):
 """approved: the waiting revision is taken in at the next look (at once); declined: it stays out until the other hub changes again."""
 try: pid,rev=ref.rsplit(':',1); rev=int(rev)
 except ValueError: raise _gone() from None
 item=next((dict(i,kind='peer') for i in _items() if i['id']==f'peer:{ref}'),None)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); row=_row(c,pid)
  if not row or not row['pending'] or not item: raise _gone()
  pend=json.loads(row['pending'])
  if pend.get('rev')!=rev: raise ValueError(f"Conflict: {row['name']} changed again since (revision {pend.get('rev')}); review the newer changes")
  if decision=='approved': c.execute('UPDATE peer_links SET approved=?,declined=-1,next_try=0 WHERE project=?',(rev,pid))
  else: c.execute("UPDATE peer_links SET declined=?,pending='' WHERE project=?",(rev,pid))
 PEER_WAKE.set()
 return dict(item,done=dict(revision=rev))
approvals_source('peer',_items); approvals_decider('peer',_decide)

# ---- who may read it: auditors and security admins see shares and links; changing them is owners' (hubstore/admins.py) ---------------------
from hubstore import admins as _admins
for _role in ('auditor','security'): _admins.ROLE_OPS[_role]=_admins.ROLE_OPS[_role]|frozenset({'peer_shares_list','peer_links_list','peer_link_get'})
